"""datenbank.py – 🗃 Datenbank in Nemi Office: eigene Felder, Einträge, Suche, Filter, Sortierung.

Eine Datenbank ist eine SQLite-Datei (.nemidb). Felder stehen in `felder`, jeder Eintrag in `eintraege` als JSON
(Feld-id -> Wert) – so kostet ein neues, umbenanntes oder verschobenes Feld keinen Umbau der Tabelle. Bilder liegen
als Bytes in `bilder`, der Eintrag merkt sich nur deren id.

Werte je Art: text/notiz -> str, zahl -> float, datum -> "JJJJ-MM-TT", janein -> bool, auswahl -> str (eine der
Optionen), bild -> int (id in `bilder`). Leere Werte werden nicht gespeichert.
"""
from __future__ import annotations

import datetime as _dt
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from buero import formel as F
from buero.sicher import FormatFehler
from buero.sqlablage import SqlDatei

ENDUNG = ".nemidb"
OEFFNEN = {ENDUNG: "Nemi-Datenbank"}
ARTEN = {"text": "Text", "notiz": "Notiz (mehrzeilig)", "zahl": "Zahl", "datum": "Datum", "janein": "Ja/Nein",
         "auswahl": "Auswahl", "bild": "Bild"}
BEDINGUNGEN = {"enthaelt": "enthält", "gleich": "ist gleich", "nicht": "ist nicht", "groesser": "größer als",
               "kleiner": "kleiner als", "leer": "ist leer", "nicht_leer": "ist nicht leer"}
OHNE_WERT = ("leer", "nicht_leer")
MAX_FELDER = 60
MAX_EINTRAEGE = 100_000
MAX_TEXT = 2_000
MAX_NOTIZ = 20_000
MAX_OPTIONEN = 50
MAX_BILD = 8 * 2**20
MAX_NAME = 60
JA = ("ja", "j", "true", "wahr", "1", "x", "✓", "✔", "yes", "y")
NEIN = ("nein", "n", "false", "falsch", "0", "no", "")
RATEN_JANEIN = ("ja", "nein", "true", "false", "wahr", "falsch", "yes", "no", "x", "✓", "✔")   # beim Import

VORLAGEN: dict[str, tuple[str, str, list[tuple]]] = {
    "kontakte": ("👥", "Kontakte", [("Name", "text"), ("Telefon", "text"), ("E-Mail", "text"), ("Adresse", "notiz"),
                                   ("Geburtstag", "datum"), ("Notiz", "notiz")]),
    "rezepte": ("🍲", "Rezepte", [("Name", "text"),
                                 ("Kategorie", "auswahl", ["Frühstück", "Vorspeise", "Hauptgericht", "Dessert",
                                                           "Getränk", "Snack"]),
                                 ("Portionen", "zahl"), ("Zeit (Minuten)", "zahl"), ("Zutaten", "notiz"),
                                 ("Zubereitung", "notiz"), ("Lieblingsrezept", "janein"), ("Foto", "bild")]),
    "medien": ("📚", "Bücher & Filme", [("Titel", "text"),
                                       ("Art", "auswahl", ["Buch", "Film", "Serie", "Spiel", "Musik"]),
                                       ("Von", "text"), ("Jahr", "zahl"),
                                       ("Bewertung", "auswahl", ["★", "★★", "★★★", "★★★★", "★★★★★"]),
                                       ("Fertig", "janein"), ("Notiz", "notiz")]),
    "leer": ("🗃", "Datenbank", [("Name", "text"), ("Notiz", "notiz")]),
}


@dataclass
class Feld:
    id: int
    name: str
    art: str
    optionen: list[str] = field(default_factory=list)
    pos: int = 0


class WertFehler(ValueError):
    """Ein Wert passt nicht zur Art des Feldes."""


# ---------------------------------------------------------------------------
# Werte
# ---------------------------------------------------------------------------

def datum_iso(roh) -> str | None:
    """"28.11.2026", "28.11.26", "2026-11-28" (auch date) -> "2026-11-28"; None = kein Datum."""
    if isinstance(roh, _dt.date):
        return roh.strftime("%Y-%m-%d")
    d = F.datum_aus_text(str(roh or "").strip())
    return d.datum().strftime("%Y-%m-%d") if d is not None and d.datum() else None


def wert_sauber(f: Feld, roh):
    """Eingabe -> gespeicherter Wert (None = leer). WertFehler, wenn sie nicht zur Art passt."""
    if roh is None or (isinstance(roh, str) and not roh.strip() and f.art != "janein"):
        return None
    if f.art in ("text", "notiz"):
        t = str(roh).strip() if f.art == "text" else str(roh).rstrip()
        grenze = MAX_TEXT if f.art == "text" else MAX_NOTIZ
        if len(t) > grenze:
            raise WertFehler(f"{f.name}: höchstens {grenze} Zeichen")
        return t.replace("\n", " ") if f.art == "text" else t
    if f.art == "zahl":
        if isinstance(roh, bool):
            raise WertFehler(f"{f.name}: Zahl erwartet")
        if isinstance(roh, (int, float)):
            v = float(roh)
        else:
            v = F.zahl_aus_text(str(roh))
            if v is None or isinstance(v, F.Datum):
                raise WertFehler(f"{f.name}: „{str(roh)[:30]}“ ist keine Zahl")
        if v != v or v in (float("inf"), float("-inf")):
            raise WertFehler(f"{f.name}: keine gültige Zahl")
        return float(v)
    if f.art == "datum":
        if (d := datum_iso(roh)) is None:
            raise WertFehler(f"{f.name}: „{str(roh)[:30]}“ ist kein Datum (TT.MM.JJJJ)")
        return d
    if f.art == "janein":
        if isinstance(roh, bool):
            return roh
        t = str(roh).strip().lower()
        if t in JA:
            return True
        if t in NEIN:
            return False
        raise WertFehler(f"{f.name}: ja oder nein")
    if f.art == "auswahl":
        t = str(roh).strip()
        treffer = next((o for o in f.optionen if o.casefold() == t.casefold()), None)
        if treffer is None:
            raise WertFehler(f"{f.name}: „{t[:30]}“ gibt es nicht – möglich: {', '.join(f.optionen) or '(keine)'}")
        return treffer
    if f.art == "bild":
        if isinstance(roh, int) and not isinstance(roh, bool) and roh > 0:
            return roh
        raise WertFehler(f"{f.name}: Bilder kommen nur über „Bild wählen“")
    raise WertFehler(f"{f.name}: unbekannte Art {f.art}")


def anzeige(f: Feld, wert) -> str:
    if wert is None:
        return ""
    if f.art == "zahl" and isinstance(wert, (int, float)):
        return F.zahl_text(float(wert))
    if f.art == "datum":
        try:
            return _dt.date.fromisoformat(str(wert)).strftime("%d.%m.%Y")
        except ValueError:
            return str(wert)
    if f.art == "janein":
        return "✓" if wert else ""
    if f.art == "bild":
        return "🖼"
    return str(wert)


def _sortier_schluessel(f: Feld | None, wert):
    """Leere Werte immer ans Ende (das erste Element), sonst nach Art: Zahl, Datum, Text ohne Groß/Klein."""
    if wert is None or wert == "":
        return (1, 0, "")
    if f is not None and f.art == "zahl" and isinstance(wert, (int, float)):
        return (0, float(wert), "")
    if f is not None and f.art == "janein":
        return (0, 0 if wert else 1, "")
    return (0, 0, str(wert).casefold())


def _passt(f: Feld, wert, bedingung: str, vergleich) -> bool:
    leer = wert is None or wert == "" or (f.art == "janein" and wert is False)
    if bedingung == "leer":
        return leer
    if bedingung == "nicht_leer":
        return not leer
    text = anzeige(f, wert).casefold()
    if f.art == "janein":
        soll = str(vergleich).strip().lower() in JA
        ist = bool(wert)
        return (ist == soll) if bedingung != "nicht" else (ist != soll)
    if bedingung == "enthaelt":
        return str(vergleich).casefold() in (text if f.art != "notiz" else str(wert or "").casefold())
    if bedingung in ("groesser", "kleiner"):
        if leer:
            return False
        try:
            soll = wert_sauber(f, vergleich)
        except WertFehler:
            return False
        if soll is None:
            return False
        a, b = (float(wert), float(soll)) if f.art == "zahl" else (str(wert).casefold(), str(soll).casefold())
        return a > b if bedingung == "groesser" else a < b
    try:
        soll = wert_sauber(f, vergleich) if f.art in ("zahl", "datum", "auswahl") else str(vergleich).strip()
    except WertFehler:
        soll = str(vergleich).strip()
    gleich = (str(wert).casefold() == str(soll).casefold()) if not isinstance(soll, float) else (
        isinstance(wert, (int, float)) and float(wert) == soll)
    return gleich if bedingung == "gleich" else not gleich


def name_sauber(name) -> str:
    t = re.sub(r"\s+", " ", str(name or "")).strip()
    if not t:
        raise WertFehler("Der Feldname fehlt")
    if len(t) > MAX_NAME:
        raise WertFehler(f"Feldnamen höchstens {MAX_NAME} Zeichen")
    return t


def optionen_sauber(optionen) -> list[str]:
    if isinstance(optionen, str):
        optionen = re.split(r"[,;\n]", optionen)
    raus: list[str] = []
    for o in optionen or []:
        t = re.sub(r"\s+", " ", str(o)).strip()[:MAX_NAME]
        if t and t.casefold() not in (x.casefold() for x in raus):
            raus.append(t)
    if len(raus) > MAX_OPTIONEN:
        raise WertFehler(f"Höchstens {MAX_OPTIONEN} Auswahl-Werte")
    return raus


# ---------------------------------------------------------------------------
# Die Datei
# ---------------------------------------------------------------------------

class Datenbank(SqlDatei):
    ART = "datenbank"
    TABELLEN = {
        "felder": "name TEXT NOT NULL, art TEXT NOT NULL, optionen TEXT NOT NULL DEFAULT '[]', "
                  "pos INTEGER NOT NULL DEFAULT 0",
        "eintraege": "daten TEXT NOT NULL DEFAULT '{}', geaendert REAL NOT NULL DEFAULT 0",
        "bilder": "daten BLOB NOT NULL",
    }

    @classmethod
    def neu(cls, pfad: str | Path, vorlage: str = "leer", name: str | None = None) -> "Datenbank":
        _zeichen, titel, felder = VORLAGEN.get(vorlage, VORLAGEN["leer"])
        db = cls.anlegen(pfad, name=name or titel)
        with db.con:
            for pos, (fname, art, *rest) in enumerate(felder):
                db.con.execute("INSERT INTO felder (name, art, optionen, pos) VALUES (?, ?, ?, ?)",
                               (fname, art, json.dumps(rest[0] if rest else [], ensure_ascii=False), pos))
        return db

    @property
    def titel(self) -> str:
        return self.meta("name") or self.pfad.stem

    # -- Felder ----------------------------------------------------------------------------
    def felder(self) -> list[Feld]:
        raus = []
        for r in self.con.execute("SELECT * FROM felder ORDER BY pos, id"):
            try:
                optionen = [str(o) for o in json.loads(r["optionen"] or "[]")][:MAX_OPTIONEN]
            except ValueError:
                optionen = []
            art = r["art"] if r["art"] in ARTEN else "text"
            raus.append(Feld(r["id"], str(r["name"])[:MAX_NAME], art, optionen, r["pos"]))
        return raus

    def feld(self, wer) -> Feld | None:
        """Feld nach id oder Name (ohne Groß/Klein)."""
        alle = self.felder()
        if isinstance(wer, int) and not isinstance(wer, bool):
            return next((f for f in alle if f.id == wer), None)
        t = str(wer or "").strip().casefold()
        return next((f for f in alle if f.name.casefold() == t), None)

    def feld_dazu(self, name, art: str = "text", optionen=None) -> Feld:
        name = name_sauber(name)
        if art not in ARTEN:
            raise WertFehler(f"Art „{art}“ gibt es nicht – möglich: {', '.join(ARTEN)}")
        alle = self.felder()
        if len(alle) >= MAX_FELDER:
            raise WertFehler(f"Höchstens {MAX_FELDER} Felder")
        if any(f.name.casefold() == name.casefold() for f in alle):
            raise WertFehler(f"Das Feld „{name}“ gibt es schon")
        opts = optionen_sauber(optionen) if art == "auswahl" else []
        pos = max((f.pos for f in alle), default=-1) + 1
        nr = self.aendern([("felder", None, {"name": name, "art": art,
                                              "optionen": json.dumps(opts, ensure_ascii=False), "pos": pos})])[0]
        return self.feld(nr)

    def feld_aendern(self, wer, name=None, optionen=None) -> Feld:
        f = self.feld(wer)
        if f is None:
            raise WertFehler(f"Feld „{wer}“ gibt es nicht")
        neu: dict = {}
        if name is not None:
            n = name_sauber(name)
            if n.casefold() != f.name.casefold() and self.feld(n) is not None:
                raise WertFehler(f"Das Feld „{n}“ gibt es schon")
            neu["name"] = n
        if optionen is not None and f.art == "auswahl":
            neu["optionen"] = json.dumps(optionen_sauber(optionen), ensure_ascii=False)
        if neu:
            self.aendern([("felder", f.id, neu)])
        return self.feld(f.id)

    def feld_loeschen(self, wer) -> None:
        """Feld und seine Werte in allen Einträgen entfernen – ein Rückgängig-Schritt holt alles zurück."""
        f = self.feld(wer)
        if f is None:
            return
        schluessel = str(f.id)
        schritte: list[tuple] = [("felder", f.id, None)]
        for nr, daten in self._roh():
            if schluessel in daten:
                daten.pop(schluessel)
                schritte.append(("eintraege", nr, {"daten": json.dumps(daten, ensure_ascii=False)}))
        self.aendern(schritte)

    def feld_verschieben(self, wer, richtung: int) -> None:
        alle = self.felder()
        f = self.feld(wer)
        if f is None:
            return
        i = next(k for k, x in enumerate(alle) if x.id == f.id)
        j = i + (1 if richtung > 0 else -1)
        if not 0 <= j < len(alle):
            return
        alle[i], alle[j] = alle[j], alle[i]
        self.aendern([("felder", x.id, {"pos": k}) for k, x in enumerate(alle)])

    # -- Einträge --------------------------------------------------------------------------
    def _roh(self) -> list[tuple[int, dict]]:
        raus = []
        for r in self.con.execute("SELECT id, daten FROM eintraege ORDER BY id"):
            try:
                d = json.loads(r["daten"] or "{}")
            except ValueError:
                d = {}
            raus.append((r["id"], d if isinstance(d, dict) else {}))
        return raus

    def anzahl(self) -> int:
        return self.con.execute("SELECT count(*) FROM eintraege").fetchone()[0]

    def eintraege(self) -> list[tuple[int, dict[int, object]]]:
        """[(id, {feld_id: wert})] in Reihenfolge des Anlegens."""
        return [(nr, {int(k): v for k, v in d.items() if str(k).isdigit()}) for nr, d in self._roh()]

    def eintrag(self, nr: int) -> dict[int, object] | None:
        z = self.zeile("eintraege", nr)
        if z is None:
            return None
        try:
            d = json.loads(z["daten"] or "{}")
        except ValueError:
            d = {}
        return {int(k): v for k, v in d.items() if str(k).isdigit()} if isinstance(d, dict) else {}

    def _werte(self, werte: dict) -> dict[int, object]:
        """{Feldname oder id: Eingabe} -> {feld_id: Wert}; WertFehler bei unbekanntem Feld oder falschem Wert."""
        raus = {}
        for k, v in (werte or {}).items():
            f = self.feld(k)
            if f is None:
                namen = ", ".join(x.name for x in self.felder())
                raise WertFehler(f"Feld „{k}“ gibt es nicht – vorhanden: {namen}")
            raus[f.id] = wert_sauber(f, v)
        return raus

    @staticmethod
    def _json(werte: dict[int, object]) -> str:
        return json.dumps({str(k): v for k, v in werte.items() if v is not None and v != ""}, ensure_ascii=False)

    def eintrag_dazu(self, werte: dict | None = None) -> int:
        return self.eintraege_dazu([werte or {}])[0]

    def eintraege_dazu(self, liste: list[dict]) -> list[int]:
        if self.anzahl() + len(liste) > MAX_EINTRAEGE:
            raise WertFehler(f"Höchstens {MAX_EINTRAEGE} Einträge")
        jetzt = time.time()
        schritte = [("eintraege", None, {"daten": self._json(self._werte(w)), "geaendert": jetzt}) for w in liste]
        return self.aendern(schritte)

    def eintrag_setzen(self, nr: int, werte: dict) -> None:
        """Felder eines Eintrags ändern (andere bleiben); leerer Wert löscht das Feld."""
        alt = self.eintrag(nr)
        if alt is None:
            raise WertFehler(f"Eintrag #{nr} gibt es nicht")
        neu = {**alt, **self._werte(werte)}
        if self._json(neu) == self._json(alt):              # nichts geändert: kein Schreiben, kein Rückgängig-Schritt
            return
        self.aendern([("eintraege", nr, {"daten": self._json(neu), "geaendert": time.time()})])

    def eintraege_loeschen(self, nummern: list[int]) -> int:
        da = [n for n in nummern if self.zeile("eintraege", n) is not None]
        self.aendern([("eintraege", n, None) for n in da])
        return len(da)

    # -- Bilder ----------------------------------------------------------------------------
    def bild_dazu(self, daten: bytes) -> int:
        if not daten or len(daten) > MAX_BILD:
            raise WertFehler(f"Bilder höchstens {MAX_BILD // 2**20} MB")
        with self.con:
            return self.con.execute("INSERT INTO bilder (daten) VALUES (?)", (daten,)).lastrowid

    def bild(self, nr) -> bytes | None:
        if not isinstance(nr, int) or isinstance(nr, bool):
            return None
        r = self.con.execute("SELECT daten FROM bilder WHERE id = ?", (nr,)).fetchone()
        return bytes(r[0]) if r else None

    def aufraeumen(self) -> int:
        """Bilder entfernen, auf die kein Eintrag mehr zeigt (beim Schließen – danach gibt es kein Rückgängig)."""
        bild_felder = {str(f.id) for f in self.felder() if f.art == "bild"}
        benutzt = {v for _nr, d in self._roh() for k, v in d.items() if k in bild_felder and isinstance(v, int)}
        alle = {r[0] for r in self.con.execute("SELECT id FROM bilder")}
        weg = alle - benutzt
        if weg:
            with self.con:
                self.con.executemany("DELETE FROM bilder WHERE id = ?", [(n,) for n in weg])
        return len(weg)

    # -- Suchen ----------------------------------------------------------------------------
    def auswahl(self, suche: str = "", filter_: list[tuple] | None = None, sortierung: tuple | None = None,
                eintraege: list | None = None) -> list[tuple[int, dict[int, object]]]:
        """Einträge, die zur Suche (in allen Feldern) und allen Filtern [(feld, bedingung, wert)] passen,
        sortiert nach (feld, absteigend) – ohne Sortierung in Reihenfolge des Anlegens."""
        felder = {f.id: f for f in self.felder()}
        alle = self.eintraege() if eintraege is None else eintraege
        s = str(suche or "").strip().casefold()
        bedingungen = []
        for wer, bed, wert in filter_ or []:
            f = felder.get(wer) if isinstance(wer, int) else self.feld(wer)
            if f is None or bed not in BEDINGUNGEN:
                raise WertFehler(f"Filter: Feld „{wer}“ oder Bedingung „{bed}“ gibt es nicht")
            bedingungen.append((f, bed, wert))
        raus = []
        for nr, werte in alle:
            if s and not any(s in (str(werte.get(fid) or "") if f.art == "notiz" else anzeige(f, werte.get(fid))).casefold()
                             for fid, f in felder.items() if f.art != "bild"):
                continue
            if all(_passt(f, werte.get(f.id), bed, wert) for f, bed, wert in bedingungen):
                raus.append((nr, werte))
        if sortierung:
            wer, absteigend = sortierung
            f = felder.get(wer) if isinstance(wer, int) else self.feld(wer)
            if f is not None:
                voll = [x for x in raus if x[1].get(f.id) not in (None, "")]
                leer = [x for x in raus if x[1].get(f.id) in (None, "")]
                voll.sort(key=lambda x: _sortier_schluessel(f, x[1].get(f.id)), reverse=bool(absteigend))
                raus = voll + leer
        return raus

    # -- Austausch mit Tabellen --------------------------------------------------------------
    def als_markdown(self, eintraege: list, max_zeilen: int = 200, max_zeichen: int = 24_000) -> str:
        """Einträge als Markdown-Tabelle mit Nummer (#) – für die KI; Notizen gekürzt, Bilder als 🖼."""
        felder = self.felder()
        def zelle(f, w):
            t = anzeige(f, w).replace("\n", " ⏎ ").replace("|", "\\|")
            return t[:120] + "…" if len(t) > 120 else t
        zeilen = ["| # | " + " | ".join(f.name.replace("|", "\\|") for f in felder) + " |",
                  "|---" * (len(felder) + 1) + "|"]
        laenge = sum(len(z) for z in zeilen)
        for n, (nr, werte) in enumerate(eintraege):
            if n >= max_zeilen or laenge > max_zeichen:
                zeilen.append(f"[… {len(eintraege) - n} weitere Einträge …]")
                break
            z = f"| {nr} | " + " | ".join(zelle(f, werte.get(f.id)) for f in felder) + " |"
            zeilen.append(z)
            laenge += len(z)
        return "\n".join(zeilen)

    def importieren(self, zeilen: list[list[str]]) -> tuple[int, list[str], int]:
        """Tabelle anhängen: erste Zeile = Feldnamen (passend zu vorhandenen Feldern, neue Spalten werden neue
        Felder). Gibt (Einträge, neue Feldnamen, übersprungene Werte) zurück."""
        zeilen = [[str(c if c is not None else "") for c in z] for z in zeilen if any(str(c or "").strip() for c in z)]
        if len(zeilen) < 2:
            raise WertFehler("Die Tabelle braucht eine Kopfzeile und mindestens eine Zeile darunter")
        kopf, daten = zeilen[0], zeilen[1:]
        if self.anzahl() + len(daten) > MAX_EINTRAEGE:
            raise WertFehler(f"Höchstens {MAX_EINTRAEGE} Einträge")
        spalten: list[Feld | None] = []
        neu: list[str] = []
        for i, roh in enumerate(kopf[:MAX_FELDER]):
            name = re.sub(r"\s+", " ", roh).strip()[:MAX_NAME]
            f = self.feld(name) if name else None
            if f is None and name:
                f = self.feld_dazu(name, art_raten([z[i] if i < len(z) else "" for z in daten]))
                neu.append(name)
            spalten.append(f if f is not None and f.art != "bild" else None)
        uebersprungen, schritte, jetzt = 0, [], time.time()
        for z in daten:
            werte = {}
            for i, f in enumerate(spalten):
                if f is None or i >= len(z):
                    continue
                try:
                    w = wert_sauber(f, z[i])
                except WertFehler:
                    uebersprungen += 1
                    continue
                if w is not None:
                    werte[f.id] = w
            schritte.append(("eintraege", None, {"daten": self._json(werte), "geaendert": jetzt}))
        self.aendern(schritte)
        return len(schritte), neu, uebersprungen

    def als_zeilen(self, eintraege: list | None = None) -> list[list[str]]:
        """Kopfzeile + eine Zeile je Eintrag (ohne Bilder) – für CSV, xlsx, ods und die KI."""
        felder = [f for f in self.felder() if f.art != "bild"]
        zeilen = [[f.name for f in felder]]
        for _nr, werte in (self.eintraege() if eintraege is None else eintraege):
            zeile = []
            for f in felder:
                w = werte.get(f.id)
                if f.art == "janein":
                    zeile.append("ja" if w else "nein")
                else:
                    zeile.append(anzeige(f, w))
            zeilen.append(zeile)
        return zeilen


def art_raten(werte: list[str]) -> str:
    """Art einer Spalte aus ihren Werten: zahl, datum, janein, notiz oder text."""
    voll = [w.strip() for w in werte if str(w).strip()]
    if not voll:
        return "text"
    if all(F.datum_aus_text(w) is not None for w in voll):
        return "datum"
    nummer = any(re.match(r"\+?0\d", w) or re.search(r"\d\s+\d", w) for w in voll)   # Telefon, PLZ: Text
    if not nummer and all((z := F.zahl_aus_text(w)) is not None and not isinstance(z, F.Datum) for w in voll):
        return "zahl"
    if all(w.lower() in RATEN_JANEIN for w in voll) and len({w.lower() for w in voll}) <= 2:
        return "janein"
    if any("\n" in w or len(w) > 200 for w in voll):
        return "notiz"
    return "text"


def aus_zeilen(pfad: str | Path, zeilen: list[list[str]], name: str | None = None) -> Datenbank:
    """Neue Datenbank aus einer Tabelle: erste Zeile = Feldnamen, Arten werden aus den Werten geraten."""
    zeilen = [[str(c if c is not None else "") for c in z] for z in zeilen if any(str(c or "").strip() for c in z)]
    if not zeilen:
        raise FormatFehler("Die Tabelle ist leer")
    breite = min(MAX_FELDER, max(len(z) for z in zeilen))
    kopf, daten = zeilen[0], zeilen[1:]
    if len(daten) > MAX_EINTRAEGE:
        raise FormatFehler(f"Mehr als {MAX_EINTRAEGE} Zeilen")
    namen: list[str] = []
    for i in range(breite):
        n = re.sub(r"\s+", " ", kopf[i] if i < len(kopf) else "").strip()[:MAX_NAME] or f"Feld {i + 1}"
        basis, k = n, 2
        while n.casefold() in (x.casefold() for x in namen):
            n, k = f"{basis} {k}", k + 1
        namen.append(n)
    db = Datenbank.anlegen(pfad, name=name or Path(pfad).stem)
    try:
        felder = []
        with db.con:
            for pos, n in enumerate(namen):
                spalte = [z[pos] if pos < len(z) else "" for z in daten]
                art = art_raten(spalte)
                nr = db.con.execute("INSERT INTO felder (name, art, optionen, pos) VALUES (?, ?, '[]', ?)",
                                    (n, art, pos)).lastrowid
                felder.append(Feld(nr, n, art, [], pos))
            jetzt = time.time()
            for z in daten:
                werte = {}
                for pos, f in enumerate(felder):
                    try:
                        w = wert_sauber(f, z[pos] if pos < len(z) else "")
                    except WertFehler:
                        w = (z[pos] if pos < len(z) else "")[:MAX_NOTIZ] or None
                    if w is not None and not (f.art == "janein" and w is False):
                        werte[str(f.id)] = w
                db.con.execute("INSERT INTO eintraege (daten, geaendert) VALUES (?, ?)",
                               (json.dumps(werte, ensure_ascii=False), jetzt))
    except Exception:
        db.schliessen()
        Path(pfad).unlink(missing_ok=True)
        raise
    return db
