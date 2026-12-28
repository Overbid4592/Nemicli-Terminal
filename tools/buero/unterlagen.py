"""unterlagen.py – verschlüsseltes Fach und Rechnung für Briefe, Rechnungen und Überweisungen (🤝 Assistenz).

Fach: Jede Datei ist mit AES-256-GCM verschlüsselt (Verfahren aus core/tresor.py). Den Schlüssel öffnet das
Windows-Konto von selbst, ein anderes Konto kann es nicht öffnen. Anders als der Tresor löscht das Fach nie von
selbst etwas: Unlesbares bleibt liegen und wird gemeldet.

Rechnung: Gespeichert werden nur die Belege. Offene und bezahlte Beträge rechnet `auswerten` jedes Mal neu daraus aus,
in ganzen Cent. Die KI liest vor, gerechnet und geprüft wird hier.
"""
from __future__ import annotations

import base64
import calendar
import contextlib
import datetime as _dt
import hashlib
import json
import re
import secrets
from pathlib import Path

from buero.datenbank import datum_iso

MAGIE = b"NUF1"
NONCE, TAG = 12, 16
SCHLUESSEL_DATEI, STAND_DATEI, BILDER = "fach.schluessel", "stand.nfach", "bilder"
MAX_BILD = 40 * 1024 * 1024
MAX_GESPRAECH = 200

ARTEN = {"rechnung": "Rechnung", "mahnung": "Mahnung", "ratenplan": "Ratenplan", "ueberweisung": "Überweisung",
         "brief": "Brief", "sonstiges": "Unterlage"}
FORDERUNG = ("rechnung", "mahnung", "ratenplan")
GELD_FELDER = ("offen", "gesamt", "gezahlt", "betrag", "rate")
DATUM_FELDER = ("datum", "faellig", "antwort_bis")
KONTAKT_FELDER = ("anschrift", "telefon", "email", "kontoinhaber", "iban", "bic", "bank", "zweck")
TEXT_FELDER = ("empfaenger", "absender", "aktenzeichen", "bezug", "betreff", "inhalt", *KONTAKT_FELDER)
KREUZ_TAGE = 14                # Zahlung kurz vor einem Brief: dort oft noch nicht berücksichtigt


class Unlesbar(RuntimeError):
    """Das Fach ist da, lässt sich aber nicht öffnen. Es wird dann nichts überschrieben."""


# --- Fach ----------------------------------------------------------------------------------------
def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


class Fach:
    def __init__(self, ordner: str | Path):
        self.ordner = Path(ordner)
        self._schluessel: bytes | None = None
        self._sperre = None

    # Öffnen
    def vorhanden(self) -> bool:
        return (self.ordner / SCHLUESSEL_DATEI).is_file() or (self.ordner / STAND_DATEI).is_file()

    def anlegen(self) -> None:
        """Neues Fach für dieses Windows-Konto."""
        import tresor
        if self.vorhanden():
            raise Unlesbar("Hier liegt schon ein Fach.")
        if not tresor.verfuegbar():
            raise Unlesbar("Die Windows-Verschlüsselung ist nicht verfügbar – ohne sie wird nichts abgelegt.")
        self.ordner.mkdir(parents=True, exist_ok=True)
        self._schluessel = secrets.token_bytes(32)
        try:
            self._schluessel_schreiben()
        except BaseException:
            self._schluessel = None
            raise
        self.speichern(leerer_stand())

    def _schluessel_schreiben(self) -> None:
        import atomar
        import tresor
        atomar.text_schreiben(self.ordner / SCHLUESSEL_DATEI, json.dumps(
            {"version": 1, "windows": _b64(tresor._dpapi(self._offen(), True))}))

    def _schluessel_lesen(self) -> dict:
        try:
            d = json.loads((self.ordner / SCHLUESSEL_DATEI).read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except (OSError, ValueError):
            pass
        raise Unlesbar("Die Schlüsseldatei des Fachs fehlt oder ist beschädigt.")

    def oeffnen(self) -> None:
        """Mit dem Windows-Konto öffnen. Unlesbar: anderes Konto oder anderer PC."""
        import tresor
        d = self._schluessel_lesen()
        try:
            k = tresor._dpapi(base64.b64decode(d["windows"]), False)
        except Exception as e:
            raise Unlesbar("Dieses Fach gehört zu einem anderen Windows-Konto oder PC.") from e
        if len(k) != 32:
            raise Unlesbar("Die Schlüsseldatei des Fachs ist beschädigt.")
        self._schluessel = k

    def _offen(self) -> bytes:
        if self._schluessel is None:
            raise Unlesbar("Das Fach ist nicht geöffnet.")
        return self._schluessel

    def belegen(self) -> bool:
        """Nur ein Fenster arbeitet im Fach. False: Ein anderes hat es offen."""
        import atomar
        if self._sperre is not None:
            return True
        self.ordner.mkdir(parents=True, exist_ok=True)
        sperre = atomar.dateisperre(self.ordner / "sperre", 0.5)
        if not sperre.__enter__():
            sperre.__exit__(None, None, None)
            return False
        self._sperre = sperre
        return True

    def freigeben(self) -> None:
        if self._sperre is not None:
            with contextlib.suppress(OSError):
                self._sperre.__exit__(None, None, None)
            self._sperre = None

    # Dateien
    def _zu(self, name: str, daten: bytes) -> bytes:
        """Verschließen; der Name steckt mit im Inhalt, vertauschte Dateien fallen so auf."""
        import tresor
        nonce = secrets.token_bytes(NONCE)
        chiffre, tag = tresor._aes_gcm(self._offen(), nonce, name.encode("utf-8") + b"\0" + daten)
        return MAGIE + nonce + tag + chiffre

    def _auf(self, name: str, roh: bytes) -> bytes:
        import tresor
        k = self._offen()
        if roh[:4] != MAGIE or len(roh) < 4 + NONCE + TAG:
            raise Unlesbar(f"„{name}“ ist beschädigt.")
        try:
            klar, _ = tresor._aes_gcm(k, roh[4:4 + NONCE], roh[4 + NONCE + TAG:], roh[4 + NONCE:4 + NONCE + TAG])
        except Exception as e:
            raise Unlesbar(f"„{name}“ ließ sich nicht öffnen.") from e
        kopf, _, daten = klar.partition(b"\0")
        if kopf != name.encode("utf-8"):
            raise Unlesbar(f"„{name}“ gehört zu einer anderen Datei.")
        return daten

    def lesen(self) -> dict:
        """Der Stand; ist die Datei beschädigt, die vorige Fassung (.bak)."""
        p = self.ordner / STAND_DATEI
        fehler: Exception | None = None
        for q in (p, p.with_name(p.name + ".bak")):
            try:
                d = json.loads(self._auf(STAND_DATEI, q.read_bytes()).decode("utf-8"))
                if isinstance(d, dict) and isinstance(d.get("belege"), list):
                    return {**leerer_stand(), **d}
            except (OSError, ValueError, Unlesbar) as e:
                fehler = fehler or e
        raise Unlesbar("Der Inhalt des Fachs ließ sich nicht lesen. Es wurde nichts verändert.") from fehler

    def speichern(self, stand: dict) -> None:
        import atomar
        p = self.ordner / STAND_DATEI
        stand = {**stand, "gespraech": list(stand.get("gespraech") or [])[-MAX_GESPRAECH:]}
        neu = self._zu(STAND_DATEI, json.dumps(stand, ensure_ascii=False).encode("utf-8"))
        with contextlib.suppress(OSError, Unlesbar):
            alt = p.read_bytes()
            self._auf(STAND_DATEI, alt)                    # nur eine lesbare Fassung wird zur Sicherung
            atomar.bytes_schreiben(p.with_name(p.name + ".bak"), alt)
        atomar.bytes_schreiben(p, neu)

    def json_schreiben(self, name: str, wert: dict) -> None:
        import atomar
        ziel = self.ordner / f"{name}.nfach"
        ziel.parent.mkdir(parents=True, exist_ok=True)
        atomar.bytes_schreiben(ziel, self._zu(name, json.dumps(wert, ensure_ascii=False).encode("utf-8")))

    def json_lesen(self, name: str) -> dict:
        try:
            d = json.loads(self._auf(name, (self.ordner / f"{name}.nfach").read_bytes()).decode("utf-8"))
        except (OSError, ValueError) as e:
            raise Unlesbar(f"„{name}“ ließ sich nicht lesen.") from e
        if not isinstance(d, dict):
            raise Unlesbar(f"„{name}“ ist beschädigt.")
        return d

    def bild_ablegen(self, daten: bytes) -> str:
        """Foto unverändert ablegen; dasselbe Foto bekommt dieselbe Kennung."""
        import atomar
        if len(daten) > MAX_BILD:
            raise ValueError("Das Foto ist zu groß (höchstens 40 MB).")
        nr = hashlib.sha256(daten).hexdigest()[:32]
        ziel = self.ordner / BILDER / f"{nr}.nfach"
        if not ziel.is_file():
            ziel.parent.mkdir(parents=True, exist_ok=True)
            atomar.bytes_schreiben(ziel, self._zu(nr, daten))
        return nr

    def bild(self, nr: str) -> bytes:
        if not re.fullmatch(r"[0-9a-f]{32}", str(nr)):
            raise Unlesbar("Unbekanntes Foto.")
        try:
            return self._auf(nr, (self.ordner / BILDER / f"{nr}.nfach").read_bytes())
        except OSError as e:
            raise Unlesbar("Das Foto fehlt im Fach.") from e


def leerer_stand() -> dict:
    return {"version": 1, "belege": [], "gespraech": []}


# --- Werte ---------------------------------------------------------------------------------------
def cent(roh) -> int | None:
    """„1.836,45 €“, „1600.00“, „50“ → Cent; None, wenn es kein eindeutiger Betrag ist."""
    if isinstance(roh, bool) or roh is None:
        return None
    if isinstance(roh, (int, float)):
        roh = f"{roh:.2f}"
    t = re.sub(r"(?i)eur(o)?|€|\s|\u00a0|'", "", str(roh)).lstrip("+-−–")
    if m := re.fullmatch(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}|-+|–))?", t):
        ganz, rest = m.group(1).replace(".", ""), m.group(2) or ""
    elif m := re.fullmatch(r"(\d{1,3}(?:,\d{3})+|\d+)\.(\d{1,2})", t):
        ganz, rest = m.group(1).replace(",", ""), m.group(2)
    else:
        return None
    rest = rest if rest.isdigit() else ""
    return int(ganz) * 100 + int((rest + "00")[:2]) if len(ganz) <= 9 else None


def euro(c: int | None) -> str:
    if c is None:
        return "?"
    text = f"{abs(c) // 100:,}".replace(",", ".")
    return ("-" if c < 0 else "") + text + (f",{abs(c) % 100:02d}" if c % 100 else "") + " €"


def datum_text(iso: str | None) -> str:
    try:
        return _dt.date.fromisoformat(str(iso)).strftime("%d.%m.%Y")
    except ValueError:
        return ""


def _kern(t) -> str:
    return "".join(c for c in str(t or "").casefold() if c.isalnum())


def _name(t) -> str:
    return _kern(re.sub(r"(?i)\b(gmbh|mbh|ag|kg|kgaa|se|ohg|ug|gbr|e\.?\s?v|co|inkasso)\b\.?|&", " ", str(t or "")))


_FORM = r"(?i)\b(gmbh|mbh|ag|kg|kgaa|se|ohg|ug|gbr|e\.?\s?v|co|und|der|die|das|für|von|im|in)\b\.?"


def _verwandt(a, b) -> bool:
    """Derselbe Gläubiger: gleicher Name oder einer ist die Abkürzung des anderen („MWG“, „MWG Musterstädter
    Wohnungs-Gesellschaft“ und „Musterstädter Wohnungs-Gesellschaft mbH“)."""
    if not _name(a) or not _name(b):
        return False
    if _name(a) == _name(b):
        return True
    worte = [re.findall(r"\w+", re.sub(_FORM, " ", str(x))) for x in (a, b)]
    for w in {w for ws in worte for w in ws if w.isupper() and w.isalpha() and 3 <= len(w) <= 7}:
        if all(w in ws and (len(ws) == 1 or not all(x.isupper() for x in ws))
               or "".join(x[0] for x in ws if x != w).casefold().startswith(w.casefold()) for ws in worte):
            return True
    return False


def iban_kern(t) -> str:
    return "".join(str(t or "").split()).upper().removeprefix("IBAN").lstrip(":")


def iban_gueltig(t) -> bool:
    """Prüfziffer nach ISO 13616: Ein verlesenes Zeichen fällt damit auf."""
    k = iban_kern(t)
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", k) or (k[:2] == "DE" and not re.fullmatch(r"DE\d{20}", k)):
        return False
    return int("".join(str(int(c, 36)) for c in k[4:] + k[:4])) % 97 == 1


def iban_text(t) -> str:
    k = iban_kern(t)
    return " ".join(k[i:i + 4] for i in range(0, len(k), 4))


def beleg(werte: dict, bild: str = "", eingang: str | None = None) -> dict:
    """Gelesene Felder prüfen und als Beleg fassen. `unklar`: was für die Rechnung fehlt oder nicht zusammenpasst."""
    b: dict = {"bild": bild, "eingang": eingang or _dt.date.today().isoformat()}
    art = _kern(werte.get("art")).replace("ü", "ue")
    b["art"] = art if art in ARTEN else "sonstiges"
    for f in TEXT_FELDER:
        w = werte.get(f)
        w = ", ".join(str(x) for x in w) if isinstance(w, list) else str(w or "")
        w = " ".join(w.split())[:300]
        b[f] = "" if _kern(w) in ("unleserlich", "none", "null", "leer") else w
    for f in GELD_FELDER:
        b[f] = cent(werte.get(f))
    for f in DATUM_FELDER:
        b[f] = datum_iso(werte.get(f)) if werte.get(f) else None
    b["unklar"] = unklares(b)
    return b


def fordert(b: dict) -> bool:
    """Nennt der Beleg eine offene Forderung? Auch ein einfacher Brief kann das."""
    return b["art"] in FORDERUNG or (b["art"] in ("brief", "sonstiges") and bool(b.get("offen")))


def unklares(b: dict) -> list[str]:
    raus = []
    if fordert(b):
        g, z, o = b.get("gesamt"), b.get("gezahlt"), b.get("offen")
        if o is None or (g is not None and z is not None and g - z != o):
            raus.append("offen")
    if b["art"] == "ueberweisung" and not b.get("betrag"):
        raus.append("betrag")
    if (fordert(b) or b["art"] == "ueberweisung") and not b.get("absender"):
        raus.append("absender")
    if b.get("iban") and not iban_gueltig(b["iban"]):
        raus.append("iban")
    return raus


def berichtigen(b: dict, feld: str, wert) -> str | None:
    """Ein Feld ändern. Rückgabe: Grund, wenn es nicht geht."""
    if feld == "art":
        if wert not in ARTEN:
            return f"art: nur {', '.join(ARTEN)}"
        b["art"] = wert
    elif feld in GELD_FELDER:
        if (c := cent(wert)) is None:
            return f"„{wert}“ ist kein eindeutiger Betrag"
        b[feld] = c
        if feld == "offen" and None not in (b.get("gesamt"), b.get("gezahlt")) and b["gesamt"] - b["gezahlt"] != c:
            b["gesamt"] = b["gezahlt"] = None              # die Angabe des Nutzers gilt, die Teilbeträge nicht mehr
    elif feld in DATUM_FELDER:
        if (d := datum_iso(wert)) is None:
            return f"„{wert}“ ist kein Datum"
        b[feld] = d
    elif feld == "iban" and wert and not iban_gueltig(wert):
        return f"die IBAN „{wert}“ stimmt nicht, die Prüfziffer passt nicht"
    elif feld in TEXT_FELDER:
        b[feld] = " ".join(str(wert or "").split())[:300]
    else:
        return f"unbekanntes Feld „{feld}“"
    b["unklar"] = unklares(b)
    return None


# --- Rechnung ------------------------------------------------------------------------------------
def _tag(b: dict) -> _dt.date:
    return _dt.date.fromisoformat(b.get("datum") or b["eingang"])


def _nummern(b: dict) -> set[str]:
    roh = re.split(r"[,;]|\s{2,}", f"{b.get('aktenzeichen') or ''},{b.get('bezug') or ''}")
    return {n for n in map(_kern, roh) if len(n) >= 4 and any(c.isdigit() for c in n)}


def _naechste_rate(start: str | None, heute: _dt.date) -> str | None:
    """Nächster Termin einer monatlichen Rate ab dem ersten Termin."""
    if not start:
        return None
    d = _dt.date.fromisoformat(start)
    if d >= heute:
        return start
    j, m = heute.year, heute.month
    for _ in range(2):
        t = _dt.date(j, m, min(d.day, calendar.monthrange(j, m)[1]))
        if t >= heute:
            return t.isoformat()
        j, m = (j + 1, 1) if m == 12 else (j, m + 1)
    return None


def auswerten(belege: list[dict], heute: _dt.date | None = None) -> dict:
    """{"posten", "offen", "geschafft", "ohne_posten", "unklar", "doppelt", "vielleicht_gleich"} aus allen Belegen.
    Betrachtet werden nur Belege ohne `weg`; ein Posten ist eine Forderung (Gläubiger und Aktenzeichen)."""
    heute = heute or _dt.date.today()
    aktiv = sorted((b for b in belege if not b.get("weg")), key=lambda b: (_tag(b), b["nr"]))
    posten: list[dict] = []
    zu: dict[int, dict] = {}

    def dazu(p: dict, b: dict) -> None:
        zu[b["nr"]] = p
        p["belege"].append(b)

    forderungen = [b for b in aktiv if fordert(b)]
    for b in sorted(forderungen, key=lambda b: bool(b.get("gehoert_zu"))):
        nummern = _nummern(b)
        p = zu.get(b.get("gehoert_zu"))
        p = p or next((q for q in posten if nummern & q["nummern"]), None)
        if p is None and not b.get("gehoert_zu"):
            gleich = [q for q in posten if _name(q["name"]) and _name(q["name"]) == _name(b["absender"])]
            if len(gleich) == 1 and not (nummern and gleich[0]["nummern"]):
                p = gleich[0]
        if p is None:
            p = {"name": b["absender"] or "Ohne Namen", "nummern": set(), "belege": [], "aktenzeichen": ""}
            posten.append(p)
        p["nummern"] |= nummern
        dazu(p, b)

    _zusammenlegen(posten, zu)
    ohne, doppelt, gesehen = [], [], {}
    for b in aktiv:
        if b["art"] != "ueberweisung":
            continue
        marke = (b.get("betrag"), b.get("datum"), _name(b["absender"]), _kern(b["betreff"]))
        if b.get("betrag") and b.get("datum") and marke in gesehen:
            doppelt.append(b["nr"])
            continue
        gesehen[marke] = b["nr"]
        text = _kern(b["betreff"]) + "|" + _kern(b["aktenzeichen"])
        p = zu.get(b.get("gehoert_zu"))
        if p is None:
            treffer = [q for q in posten if any(n in text for n in q["nummern"])]
            if not treffer and len(n := _name(b["absender"])) >= 4:
                treffer = [q for q in posten if (m := _name(q["name"])) and len(m) >= 4 and (n in m or m in n)]
            p = treffer[0] if len(treffer) == 1 else None
        if p is None:
            ohne.append(b["nr"])
        else:
            dazu(p, b)

    for p in posten:
        _posten_rechnen(p, heute)
    gleich = [(a["name"], b["name"]) for i, a in enumerate(posten) for b in posten[i + 1:]
              if a["offen"] and a["offen"] == b["offen"]]
    return {"posten": posten, "offen": sum(p["offen"] or 0 for p in posten),
            "geschafft": sum(p["geschafft"] for p in posten), "ohne_posten": ohne, "doppelt": doppelt,
            "unklar": [(b["nr"], b["unklar"]) for b in aktiv if b.get("unklar")], "vielleicht_gleich": gleich}


def _zusammenlegen(posten: list[dict], zu: dict[int, dict]) -> None:
    """Briefe desselben Gläubigers zur selben Forderung verbinden, auch wenn das Aktenzeichen anders lautet: ein
    Ratenplan über genau den offenen Betrag (auch mehrere Seiten davon), und Briefe ohne Betrag und Nummer, wenn es nur eine Forderung gibt."""
    def betrag(p: dict) -> int | None:
        return next((b["offen"] for b in reversed(p["belege"]) if b.get("offen") and "offen" not in b["unklar"]), None)

    def plan(p: dict) -> bool:
        return any(b["art"] == "ratenplan" for b in p["belege"])

    def verbinden(p: dict, q: dict) -> None:
        p["belege"] += q["belege"]
        p["nummern"] |= q["nummern"]
        zu.update({b["nr"]: p for b in q["belege"]})
        posten.remove(q)

    for q in list(posten):
        ziele = [p for p in posten if p is not q and betrag(p) and betrag(p) == betrag(q) and (plan(p) or plan(q))
                 and _verwandt(p["name"], q["name"])]
        if ziele:
            verbinden(ziele[0], q)
    for q in list(posten):
        if betrag(q) is None and not q["nummern"]:
            ziele = [p for p in posten if p is not q and _verwandt(p["name"], q["name"])]
            if len(ziele) == 1:
                verbinden(ziele[0], q)


def _posten_rechnen(p: dict, heute: _dt.date) -> None:
    briefe = sorted((b for b in p["belege"] if fordert(b)), key=lambda b: (_tag(b), b["nr"]))
    zahlungen = [b for b in p["belege"] if b["art"] == "ueberweisung" and "betrag" not in b["unklar"]]
    offen, geschafft, uebrig, gekreuzt = None, 0, list(zahlungen), False
    for b in briefe:
        if "offen" in b["unklar"]:
            continue
        davor = [z for z in uebrig if _tag(z) < _tag(b)]
        uebrig = [z for z in uebrig if z not in davor]
        summe = sum(z["betrag"] for z in davor)
        neu = b["offen"]
        # Der Brief nennt trotz frischer Zahlung den alten Betrag: Er war schon unterwegs, die Zahlung zählt noch.
        if davor and offen is not None and neu >= offen and all((_tag(b) - _tag(z)).days <= KREUZ_TAGE for z in davor):
            neu, gekreuzt = neu - summe, True
        geschafft = max(geschafft + summe, b.get("gezahlt") or 0)
        offen = neu
    rest = sum(z["betrag"] for z in uebrig)
    geschafft += rest
    p["zu_viel"] = max(0, rest - offen) if offen is not None else 0
    p["offen"] = max(0, offen - rest) if offen is not None else None
    p["geschafft"], p["gekreuzt"] = geschafft, gekreuzt
    neuester = briefe[-1]
    p["name"] = neuester["absender"] or p["name"]
    p["name"] = max([p["name"], *(b["absender"] for b in briefe if p["name"].isupper() and _verwandt(b["absender"], p["name"]))],
                    key=len)                               # ausgeschrieben statt abgekürzt
    p["aktenzeichen"] = neuester["aktenzeichen"] or next((b["aktenzeichen"] for b in briefe if b["aktenzeichen"]), "")
    plan = next((b for b in reversed(briefe) if b["art"] == "ratenplan" and b.get("rate")), None)
    offen_noch = bool(p["offen"])
    p["rate"] = min(plan["rate"], p["offen"]) if plan and offen_noch else None
    p["termin"] = (_naechste_rate(plan.get("faellig"), heute) if plan else neuester.get("faellig")) if offen_noch else None
    _kontakt(p, briefe)
    p["antwort_bis"] = next((b["antwort_bis"] for b in reversed(briefe) if b.get("antwort_bis")
                             and b["antwort_bis"] >= heute.isoformat()), None)


def _kontakt(p: dict, briefe: list[dict]) -> None:
    """Anschrift und Bankverbindung des Gläubigers: je Angabe der neueste Brief, der sie nennt. Die Bankangaben kommen
    zusammen aus einem Brief. Überweisungen zählen dafür nicht: Dort steht, wohin gezahlt wurde, nicht wohin zu zahlen ist."""
    eigene = [b for b in briefe if _verwandt(b["absender"], p["name"])]
    k = {f: next((b[f] for b in reversed(eigene) if b.get(f)), "") for f in ("anschrift", "telefon", "email")}
    konten = [b for b in eigene if b.get("iban") and iban_gueltig(b["iban"])]
    quelle = konten[-1] if konten else {}
    k |= {f: quelle.get(f) or "" for f in ("kontoinhaber", "iban", "bic", "bank", "zweck")}
    k["iban"] = iban_kern(k["iban"])
    p["kontakt"] = k
    p["konto_neu"] = len({iban_kern(b["iban"]) for b in konten[-2:]}) > 1
    p["iban_unklar"] = any("iban" in b["unklar"] for b in eigene[-1:])


def kontakt_hinweis(p: dict) -> str:
    teile = []
    if p["iban_unklar"]:
        teile.append("Die IBAN im neuesten Brief ließ sich nicht sicher lesen. Bitte dort nachsehen.")
    if p["konto_neu"]:
        teile.append("Im neuesten Brief steht ein anderes Konto als vorher. Vor dem Zahlen kurz nachfragen, mit einer "
                     "Telefonnummer aus einem älteren Brief.")
    return " ".join(teile)


def uebersicht_text(belege: list[dict], heute: _dt.date | None = None) -> str:
    """Der gerechnete Stand als Text für die KI."""
    a = auswerten(belege, heute)
    z = [f"Zusammen noch offen: {euro(a['offen'])} · schon geschafft: {euro(a['geschafft'])}"]
    for p in a["posten"]:
        teile = [f"offen {euro(p['offen'])}", f"geschafft {euro(p['geschafft'])}"]
        teile += [f"Aktenzeichen {p['aktenzeichen']}"] if p["aktenzeichen"] else []
        teile += [f"Rate {euro(p['rate'])}"] if p["rate"] else []
        teile += [f"nächster Termin {datum_text(p['termin'])}"] if p["termin"] else []
        teile += [f"Antwort erbeten bis {datum_text(p['antwort_bis'])}"] if p["antwort_bis"] else []
        teile += ["die letzte Zahlung war im neuesten Brief noch nicht berücksichtigt und ist abgezogen"] if p["gekreuzt"] else []
        teile += [f"{euro(p['zu_viel'])} zu viel überwiesen"] if p["zu_viel"] else []
        k = {**p["kontakt"], "iban": iban_text(p["kontakt"]["iban"])}
        teile += [f"{f} {w}" for f, w in k.items() if w]
        teile += [kontakt_hinweis(p)] if kontakt_hinweis(p) else []
        z.append(f"- {p['name']}: " + ", ".join(teile))
    z.append("Belege:")
    for b in belege:
        if b.get("weg"):
            continue
        werte = [f"{f} {euro(b[f])}" for f in GELD_FELDER if b.get(f) is not None]
        werte += [f"{f} {datum_text(b[f])}" for f in DATUM_FELDER if b.get(f)]
        werte += [f"Aktenzeichen {b['aktenzeichen']}"] if b["aktenzeichen"] else []
        werte += [b["inhalt"]] if b["inhalt"] else []
        z.append(f"- Beleg {b['nr']}: {ARTEN[b['art']]} von/an {b['absender'] or '?'} – " + ", ".join(werte))
    for nr, felder in a["unklar"]:
        zaehlt = "" if felder == ["iban"] else " (zählt noch nicht mit)"
        z.append(f"Unklar bei Beleg {nr}: {', '.join(felder)}{zaehlt}")
    if a["ohne_posten"]:
        z.append(f"Überweisung ohne passende Forderung (zählt noch nicht mit): Beleg {', '.join(map(str, a['ohne_posten']))}")
    if a["doppelt"]:
        z.append(f"Doppelt vorhanden, zählt nur einmal: Beleg {', '.join(map(str, a['doppelt']))}")
    for x, y in a["vielleicht_gleich"]:
        z.append(f"Gleicher Betrag bei „{x}“ und „{y}“: vielleicht dieselbe Forderung")
    return "\n".join(z)
