"""assistenz.py – 🤝 Assistenz in Nemi Office: Aufgaben, die eine KI selbstständig erledigt, und ihre Werkzeuge.

Aufgaben, Fotos und Gespräche liegen verschlüsselt in <DATEN>/Assistenz (Verfahren: buero/unterlagen.Fach, geöffnet
vom Windows-Konto). Ergebnisse sind normale Dateien im Office-Ordner. Die Werkzeuge legen an und ergänzen; sie
löschen nichts, und eine Datei, die nicht aus derselben Aufgabe stammt oder seitdem geändert wurde, wird nie
überschrieben. Der Ablauf steht in assistenz_lauf.py.
"""
from __future__ import annotations

import contextlib
import datetime as _dt
import hashlib
import json
import re
import secrets
import shutil
from pathlib import Path

from buero import ablage
from buero import datenbank as D
from buero import formel as F
from buero import unterlagen as U
from buero import unterlagen_ki as UK
from buero import unterlagen_listen as L
from buero.tabelle import Blatt, Mappe

AUFGABEN = "aufgaben"
STATUS = ("laeuft", "fertig", "angehalten", "fehler")
MAX_LISTE = 200
TEIL = 12_000                  # Zeichen je Leseschritt
ERGEBNIS_MAX = 14_000          # Zeichen eines Werkzeug-Ergebnisses für die KI
MAX_ORDNER = 400               # Einträge je Blick in einen Ordner
MAX_HOLEN = 50
MAX_ZEILEN, MAX_SPALTEN, MAX_BLAETTER = 5_000, 60, 12
TEXT_ENDUNGEN = (".docx", ".odt", ".rtf", ".md", ".txt")
KOPF = {"hg": "#4c1d95", "fg": "#ffffff", "fett": True}

# Werkzeug -> (Pflichtfelder, Beschreibung für die KI)
WERKZEUGE = {
    "titel": (("text",), 'gibt der Aufgabe einen kurzen Namen (höchstens 6 Wörter)'),
    "dateien": ((), "zeigt Anhänge, Dateien dieser Aufgabe und den Office-Ordner"),
    "lesen": (("datei",), 'liest eine davon als Text, auch "Ordnername/Datei.docx"; optional "teil": 2'),
    "ordner": (("name",), 'zeigt, was in einem mitgegebenen Ordner liegt; optional "unter": "Unterordner"'),
    "holen": (("dateien",), 'nimmt Fotos und Dateien aus einem mitgegebenen Ordner dazu: ["Ordnername/Foto.jpg"]; Fotos '
                            "werden danach gelesen"),
    "frueher": ((), 'zeigt frühere Aufgaben; mit "aufgabe" (Kennung daraus) das ganze Gespräch von damals'),
    "foto": (("bild", "frage"), 'schaut ein angehängtes Foto noch einmal genau an ("bild": Name des Anhangs)'),
    "schreiben": (("datei", "text"), "Brief oder Text als Datei (.docx, .odt, .rtf, .md, .txt); text ist Markdown, immer "
                                     "der ganze Text"),
    "tabelle": (("datei", "blaetter"), 'Tabelle .xlsx oder .ods; "blaetter": [{"name": "…", "zeilen": [["Kopf", "Kopf"], '
                                       '["Text", "12,50"]]}]; Zahlen und Daten deutsch, Formeln deutsch (=SUMME(B2:B9)); '
                                       "die erste Zeile ist der Kopf"),
    "zellen": (("datei", "zellen"), 'einzelne Zellen setzen: "zellen": {"B2": "12,50"}, optional "blatt"'),
    "datenbank": (("datei", "eintraege"), 'Datenbank .nemidb anlegen oder ergänzen: "eintraege": [{"Name": "…"}]; beim '
                                          'Anlegen "felder": [{"name": "Name", "art": "text"}] (text, notiz, zahl, datum, '
                                          "janein)"),
    "termin": (("titel", "datum"), 'in den Planer: optional von, bis (HH:MM), ort, notiz, wiederholung (taeglich, '
                                   'woechentlich, monatlich, jaehrlich), erinnern (Minuten vorher; ganztägig zählt ab 8 Uhr)'),
    "aufgabe": (("titel",), "Merkzettel in den Planer: optional faellig, wichtig (0–2), notiz"),
    "planer": ((), "zeigt Termine und Merkzettel: optional von, bis (Datum)"),
    "bild": (("prompt",), 'malt ein Bild; prompt ausführlich auf Englisch, optional "datei"'),
    "suchen": (("text",), "sucht im Internet"),
    "seite": (("url",), 'liest eine Internetseite aus den Suchtreffern; optional "teil": 2'),
    "akte": ((), "zeigt alle bisher gelesenen Briefe, Rechnungen und Überweisungen mit gerechnetem Stand"),
    "berichtigen": (("beleg", "feld", "wert"), "korrigiert einen gelesenen Beleg, wenn der Nutzer es sagt; ein "
                                                 "Guthaben ist offen mit Minus"),
    "zuordnen": (("beleg", "zu_beleg"), "Beleg gehört zur selben Forderung wie ein anderer. Bei zwei Rechnungen nur, wenn der "
                                        'Nutzer das sagt: "nutzer_sagt" ist dann sein Satz, wörtlich'),
    "trennen": (("beleg",), "Brief ist eine eigene Forderung und gehört zu keiner anderen"),
    "weglegen": (("beleg",), "Beleg zählt nicht mehr mit"),
    "notiz": (("id", "text"), 'schreibt eine Notiz zu einer Forderung (id aus dem Stand, z. B. "2.1") in Excel-Liste und '
                              'Datenbank; "ersetzen": true statt anhängen'),
}


# --- Ablage --------------------------------------------------------------------------------------
def standard_ordner() -> Path:
    from paths import DATEN
    return Path(DATEN) / "Assistenz"


def jetzt() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


class Ablage:
    """Alle Aufgaben und die Akte (gelesene Belege) im verschlüsselten Fach."""

    def __init__(self, ordner: str | Path | None = None):
        self.fach = U.Fach(ordner if ordner is not None else standard_ordner())
        self._offen = False

    @property
    def ordner(self) -> Path:
        return self.fach.ordner

    def oeffnen(self) -> None:
        if self._offen:
            return
        if self.fach.vorhanden():
            self.fach.oeffnen()
        else:
            self.fach.anlegen()
        self._offen = True

    def neu_anfangen(self) -> Path:
        """Ein Fach eines anderen Windows-Kontos beiseitelegen (nichts wird gelöscht) und ein leeres beginnen."""
        ziel = self.ordner.with_name(f"{self.ordner.name} (früher {_dt.datetime.now():%Y-%m-%d %H%M%S})")
        self.ordner.rename(ziel)
        self._offen = False
        self.oeffnen()
        return ziel

    @staticmethod
    def _name(nr: str) -> str:
        if not re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{6}", str(nr)):
            raise U.Unlesbar("Diese Aufgabe gibt es nicht.")
        return f"{AUFGABEN}/{nr}"

    def neu(self, wer: str) -> dict:
        nr = f"{_dt.datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
        return {"id": nr, "titel": "", "erstellt": jetzt(), "geaendert": jetzt(), "status": "laeuft", "wer": wer,
                "gespraech": [], "anhaenge": [], "ordner": [], "dateien": [], "verlauf": [], "planer": False}

    def speichern(self, a: dict) -> None:
        self.oeffnen()
        a["geaendert"] = jetzt()
        self.fach.json_schreiben(self._name(a["id"]), a)

    def laden(self, nr: str) -> dict:
        self.oeffnen()
        return self.fach.json_lesen(self._name(nr))

    def liste(self) -> list[dict]:
        """Kurzfassung aller Aufgaben, neueste zuerst; Unlesbares wird ausgelassen und bleibt liegen."""
        self.oeffnen()
        raus = []
        for p in sorted((self.ordner / AUFGABEN).glob("*.nfach"), reverse=True)[:MAX_LISTE]:
            with contextlib.suppress(U.Unlesbar, KeyError):
                a = self.laden(p.stem)
                raus.append(kurz(a))
        return sorted(raus, key=lambda a: a["geaendert"], reverse=True)

    def loeschen(self, nr: str) -> None:
        """Nur auf Klick des Nutzers: die Aufgabe und Anhänge, die sonst niemand braucht. Ergebnisse bleiben."""
        a = self.laden(nr)
        (self.ordner / f"{self._name(nr)}.nfach").unlink(missing_ok=True)
        gebraucht = {b.get("bild") for b in self.akte()["belege"]}
        for p in (self.ordner / AUFGABEN).glob("*.nfach"):
            try:
                gebraucht |= {x["nr"] for x in self.laden(p.stem)["anhaenge"]}
            except (U.Unlesbar, KeyError):
                return                                     # unklar, was noch gebraucht wird: Anhänge behalten
        for x in a["anhaenge"]:
            if x["nr"] not in gebraucht:
                (self.ordner / U.BILDER / f"{x['nr']}.nfach").unlink(missing_ok=True)

    def akte(self) -> dict:
        self.oeffnen()
        return self.fach.lesen()

    def akte_speichern(self, akte: dict) -> None:
        self.fach.speichern(akte)


def kurz(a: dict) -> dict:
    """Eine Zeile für „Bisherige Aufgaben“."""
    return {k: a[k] for k in ("id", "titel", "geaendert", "status", "wer", "planer")} | {
        "dateien": [Path(d["pfad"]).name for d in a["dateien"]], "zuletzt": letzter_schritt(a)}


def letzter_schritt(a: dict) -> str:
    for g in reversed(a["gespraech"]):
        if g["von"] == "schritte" and g["schritte"]:
            return g["schritte"][-1]["text"]
    return ""


def fuers_fenster(a: dict) -> dict:
    """Was die Oberfläche zeigt – ohne die Werkzeug-Ergebnisse der KI."""
    return {k: a[k] for k in ("id", "titel", "status", "wer", "gespraech", "planer", "geaendert")} | {
        "anhaenge": [{k: x[k] for k in ("name", "nr", "art")} for x in a["anhaenge"]], "fehler": a.get("fehler", ""),
        "ordner": [o["name"] for o in a.get("ordner") or []], "dateien": [d["pfad"] for d in a["dateien"]]}


# --- Schutz im Netz ------------------------------------------------------------------------------
def geheimes(belege: list[dict]) -> set[str]:
    """Angaben aus Briefen, die in keiner Suchanfrage stehen dürfen."""
    raus = set()
    for b in belege:
        raus |= {k for f in ("aktenzeichen", "bezug", "iban", "zweck") if len(k := U._kern(b.get(f))) >= 5}
        raus |= {k for t in re.split(r"[,;\n]", str(b.get("empfaenger") or ""))
                 if len(k := U._kern(t)) >= 6 and not re.match(r"\s*\d{5}\b", t)}
        raus |= {f"{abs(b[f])} ct" for f in ("betrag", "offen", "rate") if isinstance(b.get(f), int) and b[f]}
    return raus


def netz_grund(text: str, geheim: set[str]) -> str | None:
    """Warum dieser Text nicht ins Internet darf; None, wenn nichts Privates darin steht."""
    t = str(text or "")
    if re.search(r"(?i)\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,}", t):
        return "Kontodaten gehören in keine Suche"
    if re.search(r"[\w.+-]+(?:@|%40)[\w-]+\.\w+", t):
        return "E-Mail-Adressen gehören in keine Suche"
    if any(f"{U.cent(z)} ct" in geheim for z in re.findall(r"\d[\d.]*(?:,\d{1,2})?", t) if U.cent(z)):
        return "Beträge aus Briefen gehören in keine Suche"
    kern = U._kern(t)
    if any(g in kern for g in geheim if not g.endswith(" ct")):
        return "das sind private Angaben aus einem Brief (Name, Anschrift oder Aktenzeichen)"
    return None


# --- Werkzeuge -----------------------------------------------------------------------------------
class Abgelehnt(ValueError):
    """Eine Aktion geht so nicht; der Text sagt der KI, warum."""


def aktionen_teilen(antwort: str) -> tuple[str, list[dict]]:
    """(Text für den Nutzer, Aktionen in Reihenfolge)."""
    text, aktionen = UK.antwort_teilen(antwort, WERKZEUGE, 12)
    for x in aktionen:
        if x["tool"] == "titel" and "text" not in x and x.get("titel"):
            x["text"] = x["titel"]
    if aktionen:                                           # Kopf eines Blocks ohne seine Striche
        text = re.sub(r"(?m)(?:^|(?<=[.!?:…]))[ \t]*aktion[ \t]*$", "", text).strip()
    return text, aktionen


def datei_marke(pfad: Path) -> str:
    return L._marke(pfad)


class Werkstatt:
    """Führt die Datei- und Planer-Werkzeuge einer Aufgabe aus. Rückgabe je Werkzeug: (Text für die KI, Schritt)."""

    def __init__(self, ablage_: Ablage, aufgabe: dict, office: str | Path):
        self.ablage, self.a, self.office = ablage_, aufgabe, Path(office)

    # Dateien
    def _datei(self, name) -> Path:
        """Nur ein Dateiname, nie ein Pfad."""
        n = str(name or "").strip()
        if not n or n != Path(n).name or re.search(r'[<>:"/\\|?*\x00-\x1f]', n) or n.startswith(".") or len(n) > 120:
            raise Abgelehnt("„datei“ ist ein einfacher Dateiname ohne Ordner, z. B. „Liste.xlsx“")
        return self.office / n

    def _eigene(self, name) -> dict | None:
        n = Path(str(name or "")).name.casefold()
        return next((d for d in reversed(self.a["dateien"]) if Path(d["pfad"]).name.casefold() == n), None)

    def _unveraendert(self, d: dict) -> bool:
        p = Path(d["pfad"])
        try:
            return p.is_file() and datei_marke(p) == d["marke"]
        except OSError:
            return False

    def _ziel(self, name, endungen: tuple[str, ...]) -> Path:
        """Wohin geschrieben wird: die eigene, unveränderte Datei oder ein freier Name."""
        p = self._datei(name)
        if p.suffix.lower() not in endungen:
            if p.suffix and p.suffix.lower() in (*TEXT_ENDUNGEN, ".xlsx", ".ods", D.ENDUNG, ".pdf"):
                raise Abgelehnt(f"Hier gehen nur {', '.join(endungen)}")
            p = p.with_name(p.name + endungen[0])
        if (d := self._eigene(p.name)) is not None and self._unveraendert(d):
            return Path(d["pfad"])
        self.office.mkdir(parents=True, exist_ok=True)
        return ablage.neuer_pfad(self.office, p.stem, p.suffix) if p.exists() else p

    def merken(self, p: Path, vorschau=None, app: str | None = None) -> None:
        self.a["dateien"] = [d for d in self.a["dateien"] if Path(d["pfad"]) != p]
        self.a["dateien"].append({"pfad": str(p), "marke": datei_marke(p)})
        if not p.is_relative_to(self.ablage.ordner):
            with contextlib.suppress(Exception):
                ablage.merken(self.office, p, vorschau, app)

    def dateien(self, _x: dict) -> tuple[str, str]:
        z = ["Mitgegebene Ordner:"] + [f"- {o['name']}" for o in self.a.get("ordner") or []]
        z += ["Anhänge:"] + [f"- {x['name']} ({'Foto' if x['art'] == 'bild' else 'Datei'})" for x in self.a["anhaenge"]]
        z += ["Aus dieser Aufgabe:"] + [f"- {Path(d['pfad']).name}" for d in self.a["dateien"]]
        ordner = sorted((p for p in self.office.glob("*") if p.is_file() and ablage.app_fuer(p)),
                        key=lambda p: -p.stat().st_mtime)[:60] if self.office.is_dir() else []
        return "\n".join(z + ["Office-Ordner:"] + [f"- {p.name}" for p in ordner]), "📁 Dateien angesehen"

    def lesen(self, x: dict) -> tuple[str, str]:
        name = str(x["datei"])
        anhang = next((h for h in self.a["anhaenge"] if h["name"].casefold() == name.casefold()), None)
        if anhang is not None and anhang["art"] == "bild":
            text = anhang.get("inhalt") or "Noch nicht gelesen."
        elif anhang is not None:
            text = self.ablage.fach.bild(anhang["nr"]).decode("utf-8", "replace")
        else:
            d = self._eigene(name) if not re.search(r"[/\\]", name) else None
            p = Path(d["pfad"]) if d else self._im_ordner(name) or self._datei(name)
            from anhang import BILD
            if p.suffix.lower() in BILD and p.is_file():
                raise Abgelehnt("Das ist ein Foto. Nimm es mit holen dazu")
            if not p.is_file():
                raise Abgelehnt(f"„{name}“ gibt es nicht")
            text = datei_text(p)
        teile = max(1, -(-len(text) // TEIL))
        nr = min(max(1, int(F.zahl_aus_text(str(x.get("teil") or 1)) or 1)), teile)
        kopf = f"{name}, Teil {nr} von {teile}:\n" if teile > 1 else f"{name}:\n"
        return kopf + text[(nr - 1) * TEIL:nr * TEIL], f"📖 {name} gelesen"

    # Mitgegebene Ordner: nur ansehen und lesen
    def _im_ordner(self, ziel) -> Path | None:
        """„Ordnername/unter/datei“ -> Pfad; None, wenn kein mitgegebener Ordner gemeint ist."""
        kopf, _, rest = str(ziel or "").replace("\\", "/").strip("/ ").partition("/")
        o = next((o for o in self.a.get("ordner") or [] if o["name"].casefold() == kopf.casefold()), None)
        if o is None:
            return None
        try:
            basis = Path(o["pfad"]).resolve(strict=True)
            p = (basis / rest).resolve()
        except OSError as e:
            raise Abgelehnt(f"Der Ordner „{o['name']}“ ist nicht mehr da") from e
        if not p.is_relative_to(basis) or ":" in rest:
            raise Abgelehnt("Das liegt außerhalb des mitgegebenen Ordners")
        if gesperrt(p):
            raise Abgelehnt("Dieser Ort ist gesperrt")
        return p

    def ordner(self, x: dict) -> tuple[str, str]:
        import anhang
        p = self._im_ordner(f"{x['name']}/{x.get('unter') or ''}")
        if p is None or not p.is_dir():
            raise Abgelehnt("Diesen Ordner gibt es nicht")
        zeilen, mehr = [], False
        for wurzel, unter, namen in p.walk():
            unter[:] = sorted(u for u in unter if u.lower() not in anhang._LEISE_ORDNER and not gesperrt(wurzel / u)
                              and not (wurzel / u).is_junction() and not (wurzel / u).is_symlink())
            for n in sorted(namen):
                if not anhang.geheim(wurzel / n) and n.lower() not in ("desktop.ini", "thumbs.db"):
                    if len(zeilen) >= MAX_ORDNER:
                        mehr = True
                        break
                    art = " (Foto)" if (wurzel / n).suffix.lower() in anhang.BILD else ""
                    zeilen.append(f"- {(wurzel / n).relative_to(p).as_posix()}{art}")
            if mehr:
                break
        kopf = "/".join(t for t in (str(x["name"]).strip("/ "), str(x.get("unter") or "").strip("/ ")) if t)
        return (f"{kopf}/ enthält:\n" + ("\n".join(zeilen) or "nichts Lesbares")
                + ("\n(Es ist noch mehr da: mit „unter“ einen Unterordner ansehen.)" if mehr else "")), f"📁 In „{kopf}“ geschaut"

    def holen(self, x: dict) -> tuple[str, str]:
        ziele = x["dateien"] if isinstance(x["dateien"], list) else [x["dateien"]]
        if len(ziele) > MAX_HOLEN:
            raise Abgelehnt(f"Höchstens {MAX_HOLEN} auf einmal")
        da, fehlt = [], []
        for z in ziele:
            try:
                p = self._im_ordner(z)
                if p is None or not p.is_file():
                    raise Abgelehnt(f"„{z}“ gibt es nicht")
                da.append(anhang_dazu(self.ablage, self.a, p))
            except (Abgelehnt, OSError) as e:
                fehlt.append(str(e) if isinstance(e, Abgelehnt) else f"„{z}“ ist nicht lesbar")
        if not da:
            raise Abgelehnt("; ".join(fehlt) or "Keine Dateien genannt")
        return ("Dazugenommen: " + ", ".join(da) + (f". Ging nicht: {'; '.join(fehlt)}" if fehlt else ""),
                f"📎 {len(da)} {'Datei' if len(da) == 1 else 'Dateien'} aus dem Ordner dazugenommen")

    def frueher(self, x: dict) -> tuple[str, str]:
        if not x.get("aufgabe"):
            z = [f"- {a['id']}: {a['titel'] or 'ohne Namen'} ({U.datum_text(a['geaendert'][:10])})"
                 for a in self.ablage.liste() if a["id"] != self.a["id"]][:100]
            return "\n".join(z) or "Noch keine früheren Aufgaben.", "🕘 Frühere Aufgaben angesehen"
        try:
            a = self.ablage.laden(str(x["aufgabe"]))
        except U.Unlesbar as e:
            raise Abgelehnt("Diese Aufgabe gibt es nicht") from e
        z = [f"{'Nutzer' if g['von'] == 'du' else 'Assistenz'}: {g['text']}" for g in a["gespraech"] if g["von"] != "schritte"]
        z.append("Dateien: " + ", ".join(Path(d["pfad"]).name for d in a["dateien"]))
        return "\n".join(z)[-ERGEBNIS_MAX:], f"🕘 „{a['titel'] or 'Frühere Aufgabe'}“ nachgelesen"

    def schreiben(self, x: dict) -> tuple[str, str]:
        text = str(x["text"] or "")
        if not text.strip():
            raise Abgelehnt("text ist leer")
        p = self._ziel(x["datei"], TEXT_ENDUNGEN)
        end = p.suffix.lower()
        if end in (".md", ".txt"):
            ablage.text_speichern(p, "markdown" if end == ".md" else "text", text)
        else:
            from buero.markdown_dok import dokument
            ablage.text_speichern(p, end[1:], dokument(text))
        self.merken(p, text[:600], "schreiben")
        return f"Gespeichert als „{p.name}“.", f"✍️ „{p.name}“ geschrieben"

    def tabelle(self, x: dict) -> tuple[str, str]:
        blaetter = x["blaetter"]
        if not isinstance(blaetter, list) or not 0 < len(blaetter) <= MAX_BLAETTER:
            raise Abgelehnt(f"blaetter: 1 bis {MAX_BLAETTER} Blätter")
        m = Mappe([])
        for i, roh in enumerate(blaetter, 1):
            zeilen = roh.get("zeilen") if isinstance(roh, dict) else None
            if not isinstance(zeilen, list) or not zeilen or not all(isinstance(z, list) for z in zeilen):
                raise Abgelehnt(f"Blatt {i}: „zeilen“ ist eine Liste von Zeilen")
            if len(zeilen) > MAX_ZEILEN or max(map(len, zeilen)) > MAX_SPALTEN:
                raise Abgelehnt(f"Blatt {i}: höchstens {MAX_ZEILEN} Zeilen und {MAX_SPALTEN} Spalten")
            name = re.sub(r"[\[\]!:*?/\\]", " ", str(roh.get("name") or f"Tabelle{i}")).strip()[:31] or f"Tabelle{i}"
            if m.blatt(name):
                name = f"{name[:26]} {i}"
            self._fuellen(m, m.blatt_dazu(name), zeilen)
        m.berechnen()
        p = self._ziel(x["datei"], (".xlsx", ".ods"))
        ablage.tabelle_speichern(p, m)
        b = m.blaetter[0]
        self.merken(p, [[m.anzeige(b, z, s) for s in range(min(5, b.groesse()[1]))] for z in range(min(8, b.groesse()[0]))],
                    "tabelle")
        fehler = self._fehler(m)
        return (f"Gespeichert als „{p.name}“." + (f" Fehler in Formeln: {fehler}. Bitte berichtigen." if fehler else ""),
                f"📊 „{p.name}“ angelegt")

    @staticmethod
    def _eingabe(w) -> str:
        if isinstance(w, bool):
            return "ja" if w else "nein"
        if isinstance(w, (int, float)):
            return f"{w}".replace(".", ",")
        return str(w if w is not None else "")[:5_000]

    def _fuellen(self, m: Mappe, b: Blatt, zeilen: list[list]) -> None:
        for z, reihe in enumerate(zeilen):
            for s, w in enumerate(reihe):
                roh = self._eingabe(w)
                form = dict(KOPF) if z == 0 else {}
                if (g := re.fullmatch(r"(-?[\d.,]+)\s*(?:€|EUR)", roh.strip())) and (c := U.cent(g.group(1), True)) is not None:
                    roh, form = f"{'-' if c < 0 else ''}{abs(c) // 100},{abs(c) % 100:02d}", {**form, "zahl": "euro"}
                m.setzen(b, z, s, roh)
                m.format_setzen(b, z, s, form)
                b.breiten[s] = max(b.breiten.get(s, 70), min(420, 26 + 8 * (len(roh) if not roh.startswith("=") else 10)))

    @staticmethod
    def _fehler(m: Mappe) -> str:
        return ", ".join(f"{b.name}!{F.zelle_name(z, s)}" for b in m.blaetter for (z, s), roh in b.zellen.items()
                         if roh.startswith("=") and isinstance(m.wert(b, z, s), F.Fehler))[:300]

    def _bearbeitbar(self, name) -> Path:
        """Die eigene Datei – oder eine Kopie, wenn sie dem Nutzer gehört oder von ihm geändert wurde."""
        d = self._eigene(name)
        p = Path(d["pfad"]) if d else self._datei(name)
        if not p.is_file():
            raise Abgelehnt(f"„{name}“ gibt es nicht")
        if d is not None and self._unveraendert(d):
            return p
        kopie = ablage.neuer_pfad(self.office, f"{p.stem} (bearbeitet)", p.suffix)
        shutil.copy2(p, kopie)
        return kopie

    def zellen(self, x: dict) -> tuple[str, str]:
        ziele = {k: F.zelle_aus(str(k).upper()) for k in x["zellen"]} if isinstance(x["zellen"], dict) else {}
        if not ziele or None in ziele.values() or len(ziele) > 2_000:
            raise Abgelehnt('zellen: {"B2": "12,50"}')
        if Path(str(x["datei"])).suffix.lower() not in (".xlsx", ".ods"):
            raise Abgelehnt("Das geht bei .xlsx und .ods")
        p = self._bearbeitbar(x["datei"])
        m = ablage.tabelle_laden(p)
        b = m.blatt(str(x["blatt"])) if x.get("blatt") else m.blaetter[0]
        if b is None:
            raise Abgelehnt(f"Blätter: {', '.join(q.name for q in m.blaetter)}")
        for k, (z, s) in ziele.items():
            m.setzen(b, z, s, self._eingabe(x["zellen"][k]))
        ablage.tabelle_speichern(p, m)
        self.merken(p, None, "tabelle")
        fehler = self._fehler(m)
        return (f"{len(ziele)} Zellen gesetzt in „{p.name}“." + (f" Fehler in Formeln: {fehler}" if fehler else ""),
                f"📊 „{p.name}“ ergänzt")

    def datenbank(self, x: dict) -> tuple[str, str]:
        eintraege = x["eintraege"]
        if not isinstance(eintraege, list) or not all(isinstance(e, dict) for e in eintraege) or len(eintraege) > MAX_ZEILEN:
            raise Abgelehnt('eintraege: [{"Feld": "Wert"}]')
        d = self._eigene(x["datei"])
        p = Path(d["pfad"]) if d else self._datei(x["datei"])
        if p.suffix.lower() != D.ENDUNG:
            p = p.with_name(p.stem + D.ENDUNG)
        neu = not p.is_file()
        if neu:
            felder = [f for f in x.get("felder") or [] if isinstance(f, dict)] or \
                [{"name": n} for n in dict.fromkeys(k for e in eintraege for k in e)]
            if not felder:
                raise Abgelehnt("Beim Anlegen braucht es felder")
            self.office.mkdir(parents=True, exist_ok=True)
        try:
            db = D.Datenbank.anlegen(p, name=p.stem) if neu else D.Datenbank.oeffnen(p)
        except D.FormatFehler as e:
            raise Abgelehnt(str(e)) from e
        try:
            if neu:
                for f in felder:
                    db.feld_dazu(f.get("name"), str(f.get("art") or "text"), f.get("optionen"))
            db.eintraege_dazu(eintraege)
            vorschau = db.als_zeilen(db.eintraege()[:7])
        except D.WertFehler as e:
            db.schliessen()
            if neu:
                p.unlink(missing_ok=True)                  # eben erst angelegt und leer
            raise Abgelehnt(str(e)) from e
        db.schliessen()
        self.merken(p, vorschau, "datenbank")
        return (f"{len(eintraege)} Einträge in „{p.name}“.", f"🗃 „{p.stem}“ " + ("angelegt" if neu else "ergänzt"))

    # Planer
    def _planer(self, anlegen: bool = True):
        from buero.planer import Planer
        return Planer.im_ordner(self.office, anlegen)

    def termin(self, x: dict) -> tuple[str, str]:
        from buero.planer import zeit_sauber
        tag = D.datum_iso(x["datum"])
        titel = " ".join(str(x["titel"]).split())
        pl = self._planer()
        try:
            von = zeit_sauber(x.get("von"))
            if tag and any(t["titel"].casefold() == titel.casefold() and t["beginn"][:10] == tag
                           and (von is None or t["beginn"][11:] in ("", von)) for t in pl.zeilen("termine")):
                return "Diesen Termin gibt es schon.", ""
            pl.termin_dazu(**{k: x[k] for k in ("titel", "datum", "von", "bis", "ort", "notiz", "wiederholung", "erinnern")
                              if k in x})
        except D.WertFehler as e:
            raise Abgelehnt(str(e)) from e
        finally:
            pl.schliessen()
        self.a["planer"] = True
        return "Eingetragen.", f"📅 Termin „{titel}“ am {U.datum_text(tag)} eingetragen"

    def aufgabe(self, x: dict) -> tuple[str, str]:
        pl = self._planer()
        try:
            pl.aufgabe_dazu(**{k: x[k] for k in ("titel", "faellig", "wichtig", "notiz") if k in x})
        except D.WertFehler as e:
            raise Abgelehnt(str(e)) from e
        finally:
            pl.schliessen()
        self.a["planer"] = True
        return "Eingetragen.", f"✅ „{' '.join(str(x['titel']).split())}“ auf den Merkzettel gesetzt"

    def planer(self, x: dict) -> tuple[str, str]:
        pl = self._planer(False)
        if pl is None:
            return "Der Planer ist leer.", "📅 Planer angesehen"
        try:
            von = _dt.date.fromisoformat(D.datum_iso(x.get("von")) or _dt.date.today().isoformat())
            bis = _dt.date.fromisoformat(D.datum_iso(x.get("bis")) or (von + _dt.timedelta(days=60)).isoformat())
            z = [f"- {v.termin['titel']}: {v.start:%d.%m.%Y} {v.zeit_text()}".rstrip() for v in pl.vorkommen(von, bis)[:200]]
            z += [f"- Merkzettel: {a['titel']} {U.datum_text(a['faellig'])}".rstrip() for a in pl.aufgaben()[:100]]
        finally:
            pl.schliessen()
        return "\n".join(z) or "Nichts eingetragen.", "📅 Planer angesehen"

    # Sonstiges
    def titel(self, x: dict) -> tuple[str, str]:
        self.a["titel"] = " ".join(str(x["text"]).split())[:70]
        return "Gemerkt.", ""

    def akte(self, _x: dict) -> tuple[str, str]:
        belege = (akte := self.ablage.akte())["belege"]
        self.a["stand"] = bool(belege)
        return (U.uebersicht_text(belege, angaben=akte.get("angaben")) if belege else "Noch keine Briefe gelesen."), "🗂 Bisherige Briefe angesehen"

    def _vom_nutzer(self, satz) -> bool:
        k = U._kern(satz)
        return len(k) >= 2 and any(k in U._kern(g["text"]) for g in self.a["gespraech"] if g["von"] == "du")

    def _beleg(self, x: dict) -> tuple[str, str]:
        akte = self.ablage.akte()
        if x["tool"] == "zuordnen" and not self._vom_nutzer(x.get("nutzer_sagt")):
            b, ziel = (UK.finden(akte["belege"], x[f]) for f in ("beleg", "zu_beleg"))
            if b and ziel and b["art"] == ziel["art"] == "rechnung" and not U._selber_brief(b, {"belege": [ziel]}):
                raise Abgelehnt("Das sind zwei Rechnungen mit anderem Betrag oder Datum. Zusammengelegt würde nur eine zählen. Frag "
                                "den Nutzer; sagt er, sie gehören zusammen, gib seinen Satz als nutzer_sagt mit")
        if (grund := UK.ausfuehren(akte["belege"], x)) is not None:
            raise Abgelehnt(grund)
        self.ablage.akte_speichern(akte)
        self.a["briefe"] = True
        return "Geändert.\n" + U.uebersicht_text(akte["belege"], angaben=akte.get("angaben")), "✏️ Angaben berichtigt"

    berichtigen = zuordnen = trennen = weglegen = _beleg

    def notiz(self, x: dict) -> tuple[str, str]:
        akte = self.ablage.akte()
        angaben = akte.setdefault("angaben", {})
        U.kennungen_festhalten(akte["belege"])
        p = next((p for p in U.auswerten(akte["belege"], angaben=angaben)["posten"] if re.sub(r"(?i)^\s*id\s*", "", str(x["id"])).strip() in p["kennungen"]), None)
        if p is None:
            raise Abgelehnt(f"Die ID {x['id']} gibt es nicht")
        text = L._glatt(x["text"])
        neu = text if x.get("ersetzen") is True else "\n".join(z for z in (p["notiz"], text) if z)
        for k in p["kennungen"]:
            angaben.get(k, {}).pop("notiz", None)
        angaben.setdefault(p["kennung"], {})["notiz"] = neu[:L.MAX_NOTIZ]
        self.ablage.akte_speichern(akte)
        self.a["briefe"] = True
        return "Notiert.", f"📝 Notiz bei {p['kennung']} eingetragen"

    def ausfuehren(self, x: dict) -> tuple[bool, str, str]:
        """(geklappt, Text für die KI, Schritt für den Nutzer)"""
        name = x.get("tool")
        if fehlt := [f for f in WERKZEUGE[name][0] if x.get(f) in (None, "")]:
            return False, f"Es fehlt: {', '.join(fehlt)}", ""
        try:
            text, schritt = getattr(self, name)(x)
            return True, text[:ERGEBNIS_MAX], schritt
        except Abgelehnt as e:
            return False, str(e), ""
        except PermissionError:
            return False, "Die Datei ist gerade in einem anderen Programm offen. Nimm einen anderen Namen.", ""

    def listen_schreiben(self) -> list[str]:
        """Excel-Liste und Datenbank der Gläubiger auf den Stand der Akte bringen; Rückgabe: Schritte."""
        akte = self.ablage.akte()
        alt = (akte.get("listen") or {}).get("marken") or {}
        if not alt and not U.auswerten(akte["belege"])["posten"]:
            return []
        vorher = als_json(akte)
        marken, hinweise = L.schreiben(self.ablage.ordner / L.ORDNER, akte["belege"], alt, angaben=akte.setdefault("angaben", {}))
        neu = [n for n in marken if marken[n] != alt.get(n)]
        akte["listen"] = {"marken": marken}
        if als_json(akte) != vorher:
            self.ablage.akte_speichern(akte)
        for n in (L.XLSX, L.NEMIDB):
            if (neu or self.a.get("briefe")) and (p := self.ablage.ordner / L.ORDNER / n).is_file():
                self.merken(p)
        text = {L.XLSX: "📊 Excel-Liste der Gläubiger aktualisiert", L.NEMIDB: "🗃 Datenbank der Gläubiger aktualisiert"}
        return [text[n] for n in neu] + hinweise


def gesperrt(p: Path) -> bool:
    """Vom Nutzer gesperrte Orte und Bereiche anderer Persönlichkeiten – wie beim Lesen im Chat."""
    import anhang
    verbergen = anhang._sperren()[1]
    return bool(verbergen and verbergen(p))


def ordner_dazu(a: dict, p: Path) -> str:
    """Einen Ordner zum Ansehen freigeben; Rückgabe: sein Name in der Aufgabe (mehr zeigt das Fenster nie)."""
    p = p.resolve()
    if gesperrt(p):
        raise Abgelehnt(f"„{p.name}“ ist gesperrt")
    alle = a.setdefault("ordner", [])
    if (alt := next((o for o in alle if o["pfad"] == str(p)), None)) is not None:
        return alt["name"]
    stamm = name = p.name or f"Laufwerk {p.drive.rstrip(':')}"
    i = 2
    while any(o["name"].casefold() == name.casefold() for o in alle):
        name, i = f"{stamm} {i}", i + 1
    alle.append({"name": name, "pfad": str(p)})
    return name


def datei_text(p: Path) -> str:
    """Inhalt einer Datei als Text; Abgelehnt, wenn sie nicht lesbar ist."""
    import anhang
    if anhang.geheim(p):
        raise Abgelehnt("Das sieht nach Zugangsdaten aus und wird nicht gelesen")
    try:
        if p.suffix.lower() == D.ENDUNG:
            db = D.Datenbank.oeffnen(p)
            try:
                return db.als_markdown(db.eintraege(), 2_000, 200_000)
            finally:
                db.schliessen()
        art = anhang._art(p)
        if art == "pdf":
            text = anhang.lese_pdf(p, 400_000)[0]
            if not text.strip():
                raise Abgelehnt("Das PDF enthält nur Bilder. Als Foto oder Bildschirmfoto geht es.")
            return text
        if art == "office":
            return anhang.lese_office(p, 400_000)[0]
        if art == "text":
            return anhang.lese_text(p, 400_000)[0]
    except (OSError, RuntimeError, D.FormatFehler) as e:
        raise Abgelehnt(f"„{p.name}“ ließ sich nicht lesen: {e}") from e
    raise Abgelehnt(f"„{p.name}“ kann ich nicht lesen")


FOTO_SEITE, FOTO_BYTES = 2_200, 2_800_000        # so groß geht ein Foto ans Modell; im Fach bleibt das Original


def foto_jpeg(daten: bytes, seite: int = FOTO_SEITE) -> bytes:
    """Foto aufrecht als JPEG, ohne Aufnahmeort und andere Zusatzdaten. Abgelehnt, wenn es kein lesbares Bild ist."""
    import io

    import vision
    from PIL import Image
    try:
        with Image.open(io.BytesIO(daten)) as offen:
            offen.draft("RGB", (seite, seite))
            offen.load()
            bild = vision.aufrecht(offen)
    except Exception as e:
        raise Abgelehnt("Dieses Bild lässt sich nicht öffnen") from e
    bild.thumbnail((seite, seite), Image.LANCZOS)
    for guete in (88, 75, 60, 40):
        puffer = io.BytesIO()
        bild.save(puffer, "JPEG", quality=guete)
        if puffer.tell() <= FOTO_BYTES:
            break
    return puffer.getvalue()


def anhang_dazu(ab: Ablage, a: dict, p: Path) -> str:
    """Eine Datei an die Aufgabe hängen; Rückgabe: ihr Name in der Aufgabe."""
    import anhang
    if anhang.geheim(p):
        raise Abgelehnt(f"„{p.name}“ sieht nach Zugangsdaten aus und bleibt hier")
    if anhang._art(p) == "bild":
        if p.stat().st_size > U.MAX_BILD:
            raise Abgelehnt(f"„{p.name}“ ist zu groß (höchstens 40 MB)")
        daten = p.read_bytes()
        foto_jpeg(daten, 200)                              # lässt es sich überhaupt öffnen?
        return anhang_daten(ab, a, p.name, daten, "bild")
    return anhang_daten(ab, a, p.name, datei_text(p).encode("utf-8"), "text")


def anhang_daten(ab: Ablage, a: dict, name: str, daten: bytes, art: str) -> str:
    ab.oeffnen()
    nr = hashlib.sha256(daten).hexdigest()[:32]
    if (alt := next((x for x in a["anhaenge"] if x["nr"] == nr), None)) is not None:
        return alt["name"]
    stamm, end, i = Path(name).stem, Path(name).suffix, 2
    while any(x["name"].casefold() == name.casefold() for x in a["anhaenge"]):
        name, i = f"{stamm} {i}{end}", i + 1
    a["anhaenge"].append({"name": name, "nr": ab.fach.bild_ablegen(daten), "art": art})
    return name


def als_json(x: dict) -> str:
    return json.dumps(x, ensure_ascii=False)
