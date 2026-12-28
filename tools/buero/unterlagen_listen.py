"""unterlagen_listen.py – die gelesenen Belege als Excel-Liste (.xlsx) und Datenbank (.nemidb).

Beide Dateien entstehen immer ganz neu aus den Belegen. Hat jemand eine davon von Hand geändert, bleibt diese Fassung
unter eigenem Namen daneben liegen. Anders als das Fach sind die Dateien nicht verschlüsselt.
"""
from __future__ import annotations

import contextlib
import datetime as _dt
import hashlib
import json
import time
from pathlib import Path

from buero import ablage
from buero import datenbank as D
from buero import unterlagen as U
from buero.tabelle import Blatt, Mappe

ORDNER = "Listen"
XLSX, NEMIDB = "Gläubiger.xlsx", "Gläubiger.nemidb"
KOPF = {"hg": "#4c1d95", "fg": "#ffffff", "fett": True}

# Spalte -> (Art in der Datenbank, Breite in px)
GLAEUBIGER = {"Gläubiger": ("text", 210), "Aktenzeichen": ("text", 170), "Anschrift": ("text", 300),
              "Telefon": ("text", 140), "E-Mail": ("text", 210), "Kontoinhaber": ("text", 200), "IBAN": ("text", 230),
              "BIC": ("text", 120), "Bank": ("text", 170), "Verwendungszweck": ("text", 230), "Geschafft": ("zahl", 110),
              "Noch offen": ("zahl", 110), "Rate": ("zahl", 90), "Nächster Termin": ("datum", 130),
              "Antwort bis": ("datum", 110), "Hinweis": ("notiz", 420)}
UEBERSICHT = ("Gläubiger", "Aktenzeichen", "Geschafft", "Noch offen", "Rate", "Nächster Termin", "Antwort bis")
KONTAKT = ("Gläubiger", "Aktenzeichen", "Anschrift", "Telefon", "E-Mail", "Kontoinhaber", "IBAN", "BIC", "Bank",
           "Verwendungszweck", "Hinweis")
BELEGE = {"Nr.": 50, "Datum": 100, "Art": 110, "Von / an": 210, "Aktenzeichen": 170, "Betrag": 110, "Betreff": 240,
          "Inhalt": 420}


def _geld(c: int | None) -> float | None:
    return None if c is None else c / 100


def zeilen(belege: list[dict], heute: _dt.date | None = None) -> list[dict]:
    """Je Forderung eine Zeile mit allen Spalten aus GLAEUBIGER."""
    raus = []
    for p in U.auswerten(belege, heute)["posten"]:
        k = p["kontakt"]
        raus.append({"Gläubiger": p["name"], "Aktenzeichen": p["aktenzeichen"], "Anschrift": k["anschrift"],
                     "Telefon": k["telefon"], "E-Mail": k["email"], "Kontoinhaber": k["kontoinhaber"],
                     "IBAN": U.iban_text(k["iban"]), "BIC": k["bic"], "Bank": k["bank"], "Verwendungszweck": k["zweck"],
                     "Geschafft": _geld(p["geschafft"]), "Noch offen": _geld(p["offen"]), "Rate": _geld(p["rate"]),
                     "Nächster Termin": p["termin"], "Antwort bis": p["antwort_bis"], "Hinweis": U.kontakt_hinweis(p)})
    return raus


# --- Excel ---------------------------------------------------------------------------------------
def _zelle(wert) -> tuple[str, dict]:
    """(Eingabe, Format); Text bekommt ein ' davor, damit nichts aus einem Brief zur Formel oder Zahl wird."""
    if wert is None or wert == "":
        return "", {}
    if isinstance(wert, float):
        return f"{wert:.2f}".replace(".", ","), {"zahl": "euro"}
    if isinstance(wert, _dt.date):
        return wert.strftime("%d.%m.%Y"), {"zahl": "datum"}
    return "'" + str(wert), {}


def _blatt(m: Mappe, name: str, spalten: dict[str, int], daten: list[list]) -> Blatt:
    b = m.blatt_dazu(name)
    for s, (titel, breite) in enumerate(spalten.items()):
        b.breiten[s] = breite
        m.setzen(b, 0, s, "'" + titel)
        m.format_setzen(b, 0, s, KOPF)
    for z, reihe in enumerate(daten, 1):
        for s, wert in enumerate(reihe):
            roh, form = _zelle(wert)
            m.setzen(b, z, s, roh)
            m.format_setzen(b, z, s, form)
    return b


def _tag(iso: str | None) -> _dt.date | None:
    return _dt.date.fromisoformat(iso) if iso else None


def mappe(belege: list[dict], heute: _dt.date | None = None) -> Mappe:
    alle, m = zeilen(belege, heute), Mappe([])

    def reihe(z: dict, spalten) -> list:
        return [_tag(z[s]) if GLAEUBIGER[s][0] == "datum" else z[s] for s in spalten]
    b = _blatt(m, "Übersicht", {s: GLAEUBIGER[s][1] for s in UEBERSICHT}, [reihe(z, UEBERSICHT) for z in alle])
    if alle:
        ende = len(alle) + 1
        m.setzen(b, ende, 0, "'Zusammen")
        m.format_setzen(b, ende, 0, {"fett": True})
        for s in (2, 3):
            buchstabe = "ABCD"[s]
            m.setzen(b, ende, s, f"=SUMME({buchstabe}2:{buchstabe}{ende})")
            m.format_setzen(b, ende, s, {"fett": True, "zahl": "euro"})
    _blatt(m, "Adresse und Bank", {s: GLAEUBIGER[s][1] for s in KONTAKT}, [reihe(z, KONTAKT) for z in alle])
    aktiv = sorted((x for x in belege if not x.get("weg")), key=lambda x: (x.get("datum") or x["eingang"], x["nr"]))
    _blatt(m, "Belege", BELEGE, [
        [str(x["nr"]), _tag(x.get("datum")), U.ARTEN[x["art"]], x["absender"], x["aktenzeichen"],
         _geld(x.get("betrag") if x["art"] == "ueberweisung" else x.get("offen")), x["betreff"], x["inhalt"]]
        for x in aktiv])
    return m


# --- Schreiben -----------------------------------------------------------------------------------
def _db_schreiben(pfad: Path, alle: list[dict]) -> None:
    db = D.Datenbank.anlegen(pfad, name="Gläubiger")
    try:
        for name, (art, _breite) in GLAEUBIGER.items():
            db.feld_dazu(name, art)
        db.eintraege_dazu(alle)
    finally:
        db.schliessen()


def _db_auffrischen(pfad: Path, alle: list[dict]) -> None:
    """Einträge in der vorhandenen Datei ersetzen, in einem Zug; das geht auch, während ein Reiter sie zeigt."""
    db = D.Datenbank.oeffnen(pfad)
    try:
        neu = [("eintraege", None, {"daten": db._json(db._werte(z)), "geaendert": time.time()}) for z in alle]
        db.aendern([("eintraege", nr, None) for nr, _w in db.eintraege()] + neu)
    finally:
        db.schliessen()


def _marke(pfad: Path) -> str:
    """Fingerabdruck einer Datei; bei der Datenbank zählt der Inhalt, denn schon das Öffnen kann Bytes ändern."""
    if pfad.suffix == D.ENDUNG:
        with contextlib.suppress(Exception):
            db = D.Datenbank.oeffnen(pfad)
            try:
                roh = json.dumps([[f.name for f in db.felder()], [w for _nr, w in db.eintraege()]],
                                 ensure_ascii=False, sort_keys=True)
            finally:
                db.schliessen()
            return hashlib.sha256(roh.encode("utf-8")).hexdigest()
    return hashlib.sha256(pfad.read_bytes()).hexdigest()


def schreiben(ordner: str | Path, belege: list[dict], marken: dict | None = None,
              heute: _dt.date | None = None) -> tuple[dict, list[str]]:
    """Beide Dateien auf den Stand der Belege bringen. Rückgabe: neue Marken für den nächsten Aufruf, Hinweise."""
    ordner, marken, hinweise = Path(ordner), dict(marken or {}), []
    heute = heute or _dt.date.today()
    alle, m = zeilen(belege, heute), mappe(belege, heute)
    stand = hashlib.sha256(json.dumps([alle, [sorted((*k, v) for k, v in b.zellen.items()) for b in m.blaetter]],
                                      ensure_ascii=False).encode("utf-8")).hexdigest()
    ordner.mkdir(parents=True, exist_ok=True)
    for name in (XLSX, NEMIDB):
        ziel, alt = ordner / name, marken.get(name) or {}
        if ziel.is_file() and alt.get("stand") == stand:
            continue
        neu = ziel.with_name(f"neu-{ziel.name}")
        try:
            if name == NEMIDB and ziel.is_file() and _marke(ziel) == alt.get("datei"):
                _db_auffrischen(ziel, alle)
                marken[name] = {"stand": stand, "datei": _marke(ziel)}
                continue
            neu.unlink(missing_ok=True)
            if name == XLSX:
                ablage.tabelle_speichern(neu, m)
            else:
                _db_schreiben(neu, alle)
            if ziel.is_file() and _marke(ziel) != alt.get("datei"):
                eigen = ablage.neuer_pfad(ordner, f"{ziel.stem} (eigene Fassung {heute:%d.%m.%Y})", ziel.suffix)
                ziel.rename(eigen)
                hinweise.append(f"Deine geänderte Liste liegt jetzt als „{eigen.name}“ daneben.")
            neu.replace(ziel)
            marken[name] = {"stand": stand, "datei": _marke(ziel)}
        except PermissionError:
            hinweise.append(f"„{name}“ ist gerade offen. Schließ sie kurz, dann bringe ich sie auf den neuesten Stand.")
        finally:
            with contextlib.suppress(OSError):
                neu.unlink(missing_ok=True)
    return marken, hinweise
