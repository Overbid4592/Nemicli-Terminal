"""unterlagen.py – verschlüsseltes Fach und Rechnung für Briefe, Rechnungen und Überweisungen (🤝 Assistenz).

Fach: Jede Datei ist mit AES-256-GCM verschlüsselt (Verfahren aus core/tresor.py). Den Schlüssel öffnet das
Windows-Konto von selbst, ein anderes Konto kann es nicht öffnen. Anders als der Tresor löscht das Fach nie von
selbst etwas: Unlesbares bleibt liegen und wird gemeldet.

Rechnung: Gespeichert werden nur die Belege. Offene und bezahlte Beträge rechnet `auswerten` jedes Mal neu daraus aus,
in ganzen Cent. Die KI liest vor, gerechnet und geprüft wird hier.

Kennung: Jeder Eintrag hat eine ID wie „2.1“; Einträge desselben Absenders haben vorn dieselbe Zahl. Sie steht an den Belegen, bleibt für
immer gleich und wird nie neu vergeben. An ihr hängen Notiz und von Hand geänderte Kontaktdaten (`angaben`).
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
import time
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
GUTHABEN_FELDER = ("offen", "gesamt")                      # negativ: Der Absender schuldet dem Nutzer etwas
DATUM_FELDER = ("datum", "faellig", "antwort_bis")
KONTAKT_FELDER = ("anschrift", "telefon", "email", "kontoinhaber", "iban", "bic", "bank", "zweck")
KONTAKT_NAMEN = dict(zip(KONTAKT_FELDER, ("Anschrift", "Telefon", "E-Mail", "Kontoinhaber", "IBAN", "BIC", "Bank",
                                          "Verwendungszweck")))
TEXT_FELDER = ("empfaenger", "absender", "aktenzeichen", "bezug", "betreff", "inhalt", *KONTAKT_FELDER)
MEHR_CENT = 4000               # nennt ein Brief ohne Nummer so viel mehr, kann es eine zweite Rechnung sein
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

    @staticmethod
    def _roh(p: Path) -> bytes:
        """Eine nur kurz gesperrte Datei (Virenscanner, Sicherung) wird noch einmal versucht."""
        for versuch in range(5):
            try:
                return p.read_bytes()
            except FileNotFoundError:
                raise
            except OSError as e:
                if versuch == 4:
                    raise Unlesbar(f"„{p.name}“ ist gerade gesperrt. Es wurde nichts verändert.") from e
                time.sleep(0.1)
        raise AssertionError

    def lesen(self) -> dict:
        """Der Stand; fehlt die Datei oder ist sie beschädigt, die vorige Fassung (.bak). Ist sie nur gesperrt, gilt das
        nicht: Aus der vorigen Fassung weiterzuarbeiten, würde den neuesten Stand überschreiben."""
        p = self.ordner / STAND_DATEI
        fehler: Exception | None = None
        for q in (p, p.with_name(p.name + ".bak")):
            try:
                roh = self._roh(q)
            except FileNotFoundError as e:
                fehler = fehler or e
                continue
            try:
                d = json.loads(self._auf(STAND_DATEI, roh).decode("utf-8"))
                if isinstance(d, dict) and isinstance(d.get("belege"), list):
                    return {**leerer_stand(), **d}
            except (ValueError, Unlesbar) as e:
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
def cent(roh, guthaben: bool = False) -> int | None:
    """„1.836,45 €“, „1600.00“, „50“ → Cent; None, wenn es kein eindeutiger Betrag ist. Mit `guthaben` zählt ein Minus:
    Eine Abbuchung oder ein Abzug steht oft auch mit Minus da, ist aber kein Guthaben."""
    if isinstance(roh, bool) or roh is None:
        return None
    if isinstance(roh, (int, float)):
        roh = f"{roh:.2f}"
    t = re.sub(r"(?i)eur(o)?|€|\s|\u00a0|'", "", str(roh))
    if guthaben:
        ohne = re.sub(r"(?i)^(?:guthaben|gutschrift):?|(?:guthaben|gutschrift)$|(?<=\d)[-−–]$|^[-−–]", "", t)
        c = cent(ohne)
        return -c if c and ohne != t else c
    t = t.lstrip("+-−–")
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


def offen_text(c: int | None) -> str:
    return f"Guthaben {euro(-c)}" if c is not None and c < 0 else f"offen {euro(c)}"


def datum_text(iso: str | None) -> str:
    try:
        return _dt.date.fromisoformat(str(iso)).strftime("%d.%m.%Y")
    except ValueError:
        return ""


def _kern(t) -> str:
    return "".join(c for c in str(t or "").casefold() if c.isalnum())


def _ohne_form(t) -> str:
    return re.sub(r"(?i)\b(gmbh|mbh|ag|kg|kgaa|se|ohg|ug|gbr|e\.?\s?v|co|inkasso)\b\.?|&", " ", str(t or ""))


def _name(t) -> str:
    return _kern(_ohne_form(t))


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


def _name_passt(a, b) -> bool:
    """Empfänger einer Überweisung und Gläubiger: derselbe Name, oder der eine steht mit ganzen Wörtern im anderen."""
    if min(len(_name(a)), len(_name(b))) < 4:
        return False
    x, y = (" " + " ".join(re.findall(r"\w+", _ohne_form(t).casefold())) + " " for t in (a, b))
    return _verwandt(a, b) or x in y or y in x


def _genannt(text: str, nummern: set[str]) -> set[str]:
    """Die Nummern, die als Ganzes im Text stehen, auch mit Trennzeichen darin („R 1001“ für „r1001“, nicht „R-10012“)."""
    def muster(n: str) -> str:
        vorn, hinten = (r"\d" if c.isdigit() else r"[^\W_]" for c in (n[0], n[-1]))
        return rf"(?<!{vorn})" + r"[\W_]{0,2}".join(map(re.escape, n)) + rf"(?!{hinten})"
    return {n for n in nummern if re.search(muster(n), text.casefold())}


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
        b[f] = cent(werte.get(f), f in GUTHABEN_FELDER)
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
        if (c := cent(wert, feld in GUTHABEN_FELDER)) is None:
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


def _nummern(b: dict, felder: tuple[str, ...] = ("aktenzeichen", "bezug")) -> set[str]:
    roh = re.split(r"[,;]|\s{2,}", ",".join(str(b.get(f) or "") for f in felder))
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


def _selber_brief(b: dict, p: dict) -> bool:
    """Passt der Beleg nach Betrag (bei Rechnungen auch nach Datum) zu einem Brief dieser Forderung? Was fehlt, spricht nicht dagegen."""
    def gleich(f: str, x: dict) -> bool:
        return None in (b.get(f), x.get(f)) or b[f] == x[f]
    if b["art"] != "rechnung":
        return any(b.get("offen") and b["offen"] == x.get("offen") for x in p["belege"])
    return any(gleich("offen", x) and gleich("datum", x) for x in p["belege"])


def _andere_rechnung(b: dict, p: dict) -> bool:
    """Eine Rechnung mit eigener Nummer: Eine gemeinsame Kunden- oder Vertragsnummer macht sie nicht zur selben."""
    k = _kern(b["aktenzeichen"])
    return bool(k) and b["art"] == "rechnung" and any(
        x["art"] == "rechnung" and _kern(x["aktenzeichen"]) and _kern(x["aktenzeichen"]) != k for x in p["belege"]) and not any(
        _kern(x["aktenzeichen"]) == k for x in p["belege"])


def _nach_nummer(b: dict, posten: list[dict]) -> tuple[list[dict], bool]:
    """(Forderungen mit passender Nummer, sicher). Das eigene Aktenzeichen geht vor der genannten Rechnungsnummer, beides
    vor einer nur gemeinsamen Nummer: Eine Kundennummer steht auf allen Rechnungen."""
    eigene, alle = _nummern(b, ("aktenzeichen",)), _nummern(b)

    def nennt(q: dict, nummern: set[str]) -> bool:
        return any(nummern & _nummern(x, ("aktenzeichen",)) for x in q["belege"])
    for treffer in ([q for q in posten if nennt(q, eigene)], [q for q in posten if nennt(q, alle)],
                    [q for q in posten if eigene & q["nummern"]]):
        if treffer:
            return treffer, True
    return [q for q in posten if alle & q["nummern"]], False


def _viel_mehr(b: dict, p: dict) -> bool:
    bisher = max((x["offen"] for x in p["belege"] if x.get("offen")), default=None)
    return bool(bisher and b.get("offen") and b["offen"] - bisher > MEHR_CENT)


def _zuordnen(b: dict, posten: list[dict]) -> tuple[dict | None, dict | None, str]:
    """(Forderung, zu der der Beleg gehört; Forderung, mit der er verwechselt sein könnte; Grund dafür)."""
    nummern, rechnung = _nummern(b), b["art"] == "rechnung"
    treffer, sicher = _nach_nummer(b, [q for q in posten if not _andere_rechnung(b, q)])
    if len(treffer) > 1 and len(genau := [q for q in treffer if _selber_brief(b, q)]) == 1:
        treffer = genau
    if len(treffer) > 1:
        return None, treffer[0], "mehrere"
    if treffer:
        p = treffer[0]
        if not rechnung:
            return p, p if not sicher and _viel_mehr(b, p) else None, "mehr"
        if _selber_brief(b, p):
            return p, None, ""
        if not sicher and _nummern(b, ("aktenzeichen",)):
            return None, p, "neu"
        return p, p if any(x["art"] == "rechnung" for x in p["belege"]) else None, "nummer"
    gleich = [q for q in posten if _name(q["name"]) and _name(q["name"]) == _name(b["absender"])]
    offen = [q for q in gleich if not (nummern and q["nummern"])]
    passt = [q for q in offen if _selber_brief(b, q)]
    if len(passt) == 1:
        return passt[0], None, ""
    if len(gleich) == 1 and offen and not rechnung:
        return offen[0], offen[0] if _viel_mehr(b, offen[0]) else None, "mehr"
    return None, offen[0] if offen else None, "neu"


def _wurzel(b: dict, nach_nr: dict[int, dict], zaehlt: set[int]) -> int | None:
    """Der letzte noch zählende Beleg einer Kette aus `gehoert_zu`; None, wenn dieser Beleg selbst das Ende ist. Ein Kreis
    endet beim kleinsten seiner Belege."""
    kette = [b["nr"]]
    while (n := nach_nr[kette[-1]].get("gehoert_zu")) in nach_nr:
        if n in kette:
            ende = min((k for k in kette[kette.index(n):] if k in zaehlt), default=b["nr"])
            return ende if ende != b["nr"] else None
        kette.append(n)
    return next((k for k in reversed(kette[1:]) if k in zaehlt), None)


def _noch_unklar(b: dict, p: dict | None) -> list[str]:
    """Was an einem Beleg noch zu klären ist. Eine Seite ohne Betrag, die fest zu einem Eintrag mit Betrag gehört, ist es nicht."""
    offen = list(b.get("unklar") or [])
    if p is not None and p["offen"] is not None and b.get("offen") is None and (b.get("gehoert_zu") or b["art"] == "ratenplan"):
        offen = [f for f in offen if f not in ("offen", "absender")]
    return offen


def _teile(kennung) -> tuple[int, int] | None:
    m = re.fullmatch(r"(\d{1,6})\.(\d{1,6})", str(kennung or ""))
    return (int(m[1]), int(m[2])) if m else None


def _kennungen(posten: list[dict], belege: list[dict]) -> None:
    """Jeder Forderung ihre Kennung geben: die an ihren Belegen notierte, sonst die nächste freie."""
    vergeben: set[tuple[int, int]] = set()
    benutzt = {k for b in belege if (k := _teile(b.get("kennung")))}
    namen = [(k[0], b["absender"]) for b in belege if (k := _teile(b.get("kennung"))) and fordert(b)]
    for p in posten:
        eigene = sorted((bool(b.get("gehoert_zu")), k) for b in p["belege"] if fordert(b) and (k := _teile(b.get("kennung"))))
        p["kennungen"] = [f"{a}.{b}" for _z, (a, b) in eigene]
        k = next((k for _z, k in eigene if k not in vergeben), None)
        p["kennung"] = k
        vergeben |= {k} if k else set()
    for p in posten:
        if p["kennung"] is None:
            alle = benutzt | vergeben
            vorn = next((n for n, name in namen if _verwandt(name, p["name"])), None) or max((a for a, _b in alle), default=0) + 1
            p["kennung"] = (vorn, max((b for a, b in alle if a == vorn), default=0) + 1)
            vergeben.add(p["kennung"])
        namen.append((p["kennung"][0], p["name"]))
    posten.sort(key=lambda p: p["kennung"])
    gueltig = {"{}.{}".format(*p["kennung"]) for p in posten}
    for p in posten:                                       # Notiz und Kontakt hängen an der Kennung: jede gehört nur einer Forderung
        p["kennung"] = f"{p['kennung'][0]}.{p['kennung'][1]}"
        p["kennungen"] = list(dict.fromkeys([p["kennung"], *(k for k in p["kennungen"] if k not in gueltig)]))


def kennungen_festhalten(belege: list[dict]) -> None:
    """Die Kennungen an den Belegen notieren, damit sie auch bei neuen Briefen gleich bleiben."""
    for p in auswerten(belege)["posten"]:
        briefe = [b for b in p["belege"] if fordert(b)]
        fremd = all(b.get("kennung") != p["kennung"] for b in briefe)
        for b in briefe:
            if fremd or not b.get("kennung"):
                b["kennung"] = p["kennung"]


def privates(akte: dict) -> list[dict]:
    """Die Belege und, in derselben Form, was der Nutzer selbst eingetragen hat: nichts davon gehört nach außen."""
    return akte["belege"] + [{f: w["wert"] for f, w in (a.get("kontakt") or {}).items()} for a in (akte.get("angaben") or {}).values()] + [
        {"anschrift": a["notiz"]} for a in (akte.get("angaben") or {}).values() if a.get("notiz")]


def _angaben_dazu(p: dict, angaben: dict) -> None:
    """Notiz und von Hand geänderte Kontaktdaten. Nennt ein neuerer Brief etwas anderes, gilt der Brief."""
    p["aus_brief"], p["ersetzt"] = dict(p["kontakt"]), {}
    alle = [a for k in p["kennungen"] if (a := angaben.get(k))]
    p["notiz"] = "\n".join(dict.fromkeys(z for a in alle for z in str(a.get("notiz") or "").splitlines() if z.strip()))
    for f in KONTAKT_FELDER:
        if (w := next((a["kontakt"][f] for a in alle if f in (a.get("kontakt") or {})), None)) is None:
            continue
        if w["brief"] == p["aus_brief"][f]:
            p["kontakt"][f] = w["wert"]
        elif w["wert"] and w["wert"] != p["aus_brief"][f]:
            p["ersetzt"][f] = w["wert"]


def auswerten(belege: list[dict], heute: _dt.date | None = None, angaben: dict | None = None) -> dict:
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
    nach_nr, zaehlt = {b["nr"]: b for b in belege}, {b["nr"] for b in forderungen}
    wurzel = {b["nr"]: _wurzel(b, nach_nr, zaehlt) for b in aktiv}
    for b in sorted(forderungen, key=lambda b: wurzel[b["nr"]] is not None):
        p, fraglich, grund = zu.get(wurzel[b["nr"]]), None, ""
        if p is None and not b.get("eigen"):
            p, fraglich, grund = _zuordnen(b, posten)
        if p is None:
            p = {"name": b["absender"] or "Ohne Namen", "nummern": set(), "belege": [], "aktenzeichen": "", "pruefen": []}
            posten.append(p)
        if fraglich is not None:
            p["pruefen"].append((b["nr"], fraglich, grund))
        p["nummern"] |= _nummern(b)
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
        p = zu.get(wurzel[b["nr"]])
        if p is None:
            text = f"{b['betreff']} | {b['aktenzeichen']}"
            genannt = _genannt(text, set().union(*(q["nummern"] for q in posten)))
            genannt = {n for n in genannt if not any(n != m and n in m for m in genannt)}      # „R-1001“ steckt in „R-1001-2“
            treffer = [q for q in posten if genannt & q["nummern"]]
            if len(treffer) > 1:                           # die Rechnungsnummer geht vor der gemeinsamen Kundennummer
                treffer = [q for q in treffer if any(genannt & _nummern(x, ("aktenzeichen",)) for x in q["belege"])] or treffer
            if not treffer:
                treffer = [q for q in posten if _name_passt(b["absender"], q["name"])]
            if len(treffer) > 1:                           # mehrere Rechnungen: genau der Betrag einer davon entscheidet
                treffer = [q for q in treffer if any(x.get("offen") == b.get("betrag") for x in q["belege"] if fordert(x))]
            p = treffer[0] if len(treffer) == 1 else None
        if p is None:
            ohne.append(b["nr"])
        else:
            dazu(p, b)

    for p in posten:
        _posten_rechnen(p, heute)
    _kennungen(posten, belege)
    for p in posten:
        _angaben_dazu(p, angaben or {})
        p["pruefen"] = [(nr, q["kennung"], grund) for nr, q, grund in p["pruefen"]
                        if any(q is x for x in posten) and (q is not p or grund != "neu")]
    paare = [(a, b) for i, a in enumerate(posten) for b in posten[i + 1:] if a["offen"] and a["offen"] == b["offen"]
             and not any(x.get("eigen") for x in a["belege"] + b["belege"])]
    for a, b in paare:                                     # derselbe Absender: der Hinweis steht auch in den Listen
        if not b["pruefen"] and _verwandt(a["name"], b["name"]) and not any(_andere_rechnung(x, a) for x in b["belege"]):
            b["pruefen"].append((b["belege"][0]["nr"], a["kennung"], "betrag"))
    gleich = [(f"{a['kennung']} {a['name']}", f"{b['kennung']} {b['name']}") for a, b in paare]
    return {"posten": posten, "offen": sum(p["offen"] or 0 for p in posten),
            "geschafft": sum(p["geschafft"] for p in posten), "ohne_posten": ohne, "doppelt": doppelt,
            "unklar": [(b["nr"], u) for b in aktiv if (u := _noch_unklar(b, zu.get(b["nr"])))], "vielleicht_gleich": gleich}


def _zusammenlegen(posten: list[dict], zu: dict[int, dict]) -> None:
    """Briefe desselben Gläubigers zur selben Forderung verbinden, auch wenn das Aktenzeichen anders lautet: ein
    Ratenplan über genau den offenen Betrag (auch mehrere Seiten davon), und Briefe ohne Betrag und Nummer, wenn es nur eine Forderung gibt."""
    def betrag(p: dict) -> int | None:
        return next((b["offen"] for b in reversed(p["belege"]) if b.get("offen") and "offen" not in b["unklar"]), None)

    def plan(p: dict) -> bool:
        return any(b["art"] == "ratenplan" for b in p["belege"])

    def eigen(p: dict) -> bool:
        return any(b.get("eigen") for b in p["belege"])

    def verbinden(p: dict, q: dict) -> None:
        p["belege"] += q["belege"]
        p["nummern"] |= q["nummern"]
        zu.update({b["nr"]: p for b in q["belege"]})
        posten[:] = [x for x in posten if x is not q]

    for q in list(posten):
        ziele = [p for p in posten if p is not q and betrag(p) and betrag(p) == betrag(q) and (plan(p) or plan(q))
                 and _verwandt(p["name"], q["name"]) and not eigen(p) and not eigen(q)]
        if ziele:
            verbinden(ziele[0], q)
    for q in list(posten):
        if betrag(q) is None and not q["nummern"] and not eigen(q):
            ziele = [p for p in posten if p is not q and _verwandt(p["name"], q["name"])]
            if len(ziele) > 1 and plan(q):                 # weitere Seite eines Ratenplans: zu dem, der den Betrag nennt
                ziele = [p for p in ziele if plan(p) and betrag(p)]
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
    p["zu_viel"] = max(0, rest - max(0, offen)) if offen is not None else 0
    p["offen"] = None if offen is None else offen if offen < 0 else max(0, offen - rest)      # negativ: Guthaben laut Brief
    p["geschafft"], p["gekreuzt"] = geschafft, gekreuzt
    neuester = briefe[-1]
    p["name"] = neuester["absender"] or p["name"]
    p["name"] = max([p["name"], *(b["absender"] for b in briefe if p["name"].isupper() and _verwandt(b["absender"], p["name"]))],
                    key=len)                               # ausgeschrieben statt abgekürzt
    p["aktenzeichen"] = neuester["aktenzeichen"] or next((b["aktenzeichen"] for b in briefe if b["aktenzeichen"]), "")
    plan = next((b for b in reversed(briefe) if b["art"] == "ratenplan" and b.get("rate")), None)
    offen_noch = (p["offen"] or 0) > 0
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
    if (p["offen"] or 0) < 0:
        teile.append(f"Guthaben: Hier bekommst du {euro(-p['offen'])} zurück oder gutgeschrieben.")
    if p["iban_unklar"]:
        teile.append("Die IBAN im neuesten Brief ließ sich nicht sicher lesen. Bitte dort nachsehen.")
    if p["konto_neu"]:
        teile.append("Im neuesten Brief steht ein anderes Konto als vorher. Vor dem Zahlen kurz nachfragen, mit einer "
                     "Telefonnummer aus einem älteren Brief.")
    for f, wert in p["ersetzt"].items():
        teile.append(f"{KONTAKT_NAMEN[f]}: Ein neuerer Brief nennt etwas anderes als deine Angabe „{iban_text(wert) if f == 'iban' else wert}“.")
    for _nr, k, grund in p["pruefen"]:
        teile.append({"neu": f"Bitte prüfen: Ist das eine eigene Rechnung oder gehört sie zu {k}?",
                      "mehrere": f"Bitte prüfen: Die Nummer passt zu mehreren Forderungen, auch zu {k}. Zu welcher gehört dieser "
                                 "Brief? Bis dahin zählt er einzeln.",
                      "nummer": "Bitte prüfen: Mehrere Rechnungen haben dieselbe Nummer. Gezählt wird nur die neueste.",
                      "betrag": f"Bitte prüfen: gleicher Betrag wie bei {k}. Ist es dieselbe Forderung?",
                      "mehr": "Bitte prüfen: Der neueste Brief nennt deutlich mehr als vorher. Vielleicht ist es eine zweite "
                              "Rechnung."}[grund])
    return " ".join(dict.fromkeys(teile))


def uebersicht_text(belege: list[dict], heute: _dt.date | None = None, angaben: dict | None = None) -> str:
    """Der gerechnete Stand als Text für die KI."""
    a = auswerten(belege, heute, angaben)
    z = [f"Zusammen noch {offen_text(a['offen'])} · schon geschafft: {euro(a['geschafft'])}"]
    for p in a["posten"]:
        teile = [offen_text(p["offen"]), f"geschafft {euro(p['geschafft'])}"]
        teile += [f"Aktenzeichen {p['aktenzeichen']}"] if p["aktenzeichen"] else []
        teile += [f"Rate {euro(p['rate'])}"] if p["rate"] else []
        teile += [f"nächster Termin {datum_text(p['termin'])}"] if p["termin"] else []
        teile += [f"Antwort erbeten bis {datum_text(p['antwort_bis'])}"] if p["antwort_bis"] else []
        teile += ["die letzte Zahlung war im neuesten Brief noch nicht berücksichtigt und ist abgezogen"] if p["gekreuzt"] else []
        teile += [f"{euro(p['zu_viel'])} zu viel überwiesen"] if p["zu_viel"] else []
        k = {**p["kontakt"], "iban": iban_text(p["kontakt"]["iban"])}
        teile += [f"{f} {w}" for f, w in k.items() if w]
        teile += [kontakt_hinweis(p)] if kontakt_hinweis(p) else []
        teile += [f"Notiz des Nutzers: „{' / '.join(p['notiz'].splitlines())}“"] if p["notiz"] else []
        teile += ["Belege " + ", ".join(str(b["nr"]) for b in p["belege"])]
        z.append(f"- ID {p['kennung']} {p['name']}: " + ", ".join(teile))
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
