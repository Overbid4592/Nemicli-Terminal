"""unterlagen_listen.py – die gelesenen Belege als Excel-Liste (.xlsx) und Datenbank (.nemidb).

Beträge und Termine kommen aus den Belegen. Notiz und Kontaktdaten (FREI) darf der Nutzer in jeder der beiden Dateien
ändern: Beim Abgleich findet die ID (Kennung der Forderung) die Zeile, und die Änderung gilt für beide. Hat er anderes
geändert, bleibt diese Fassung unter eigenem Namen daneben liegen. Die Dateien sind nicht verschlüsselt.
"""
from __future__ import annotations

import contextlib
import datetime as _dt
import hashlib
import json
import shutil
import sqlite3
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
GLAEUBIGER = {"ID": ("text", 60), "Gläubiger": ("text", 210), "Aktenzeichen": ("text", 170), "Anschrift": ("text", 300),
              "Telefon": ("text", 140), "E-Mail": ("text", 210), "Kontoinhaber": ("text", 200), "IBAN": ("text", 230),
              "BIC": ("text", 120), "Bank": ("text", 170), "Verwendungszweck": ("text", 230), "Geschafft": ("zahl", 110),
              "Noch offen": ("zahl", 110), "Rate": ("zahl", 90), "Nächster Termin": ("datum", 130),
              "Antwort bis": ("datum", 110), "Bearbeitet am": ("datum", 120),
              "Notiz": ("notiz", 300), "Hinweis": ("notiz", 420)}
FREI = {"Notiz": "notiz"} | {n: f for f, n in U.KONTAKT_NAMEN.items()}      # hier zählt, was der Nutzer einträgt
WANDERT = ("Bearbeitet am", "Nächster Termin", "Antwort bis", "Rate", "Hinweis")      # ändert sich von selbst
STAND_TEXT, BASEN, MAX_NOTIZ = "Stand: ", 5, 4_000
UEBERSICHT = ("ID", "Gläubiger", "Aktenzeichen", "Geschafft", "Noch offen", "Rate", "Nächster Termin", "Antwort bis",
              "Bearbeitet am", "Notiz", "Hinweis")
KONTAKT = ("ID", "Gläubiger", "Aktenzeichen", "Anschrift", "Telefon", "E-Mail", "Kontoinhaber", "IBAN", "BIC", "Bank",
           "Verwendungszweck")
BELEGE = {"Nr.": 60, "ID": 60, "Datum": 100, "Art": 110, "Von / an": 210, "Aktenzeichen": 170, "Betrag": 110, "Betreff": 240,
          "Inhalt": 420}


def _geld(c: int | None) -> float | None:
    return None if c is None else c / 100


def zeilen(belege: list[dict], heute: _dt.date | None = None, angaben: dict | None = None) -> list[dict]:
    """Je Forderung eine Zeile mit allen Spalten aus GLAEUBIGER."""
    raus = []
    for p in U.auswerten(belege, heute, angaben)["posten"]:
        k = p["kontakt"]
        raus.append({"ID": p["kennung"], "Gläubiger": p["name"], "Aktenzeichen": p["aktenzeichen"], "Anschrift": k["anschrift"],
                     "Telefon": k["telefon"], "E-Mail": k["email"], "Kontoinhaber": k["kontoinhaber"],
                     "IBAN": U.iban_text(k["iban"]), "BIC": k["bic"], "Bank": k["bank"], "Verwendungszweck": k["zweck"],
                     "Geschafft": _geld(p["geschafft"]), "Noch offen": _geld(p["offen"]), "Rate": _geld(p["rate"]),
                     "Nächster Termin": p["termin"], "Antwort bis": p["antwort_bis"], "Notiz": p["notiz"],
                     "Bearbeitet am": None, "Hinweis": U.kontakt_hinweis(p)})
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


def _reihen(m: Mappe, b: Blatt, ab: int, spalten: dict[str, int], daten: list[list]) -> int:
    """Kopf und Zeilen ab Zeile `ab` eintragen; Rückgabe: erste freie Zeile danach."""
    for s, (titel, breite) in enumerate(spalten.items()):
        b.breiten[s] = max(breite, b.breiten.get(s, 0))
        m.setzen(b, ab, s, "'" + titel)
        m.format_setzen(b, ab, s, KOPF)
    for z, reihe in enumerate(daten, ab + 1):
        for s, wert in enumerate(reihe):
            roh, form = _zelle(wert)
            m.setzen(b, z, s, roh)
            m.format_setzen(b, z, s, form)
    return ab + 1 + len(daten)


def _summe(m: Mappe, b: Blatt, zeile: int, spalten) -> None:
    m.setzen(b, zeile, 1, "'Zusammen")
    m.format_setzen(b, zeile, 1, {"fett": True})
    for name in ("Geschafft", "Noch offen"):
        s = list(spalten).index(name)
        buchstabe = chr(65 + s)
        m.setzen(b, zeile, s, f"=SUMME({buchstabe}2:{buchstabe}{zeile})")
        m.format_setzen(b, zeile, s, {"fett": True, "zahl": "euro"})


def _tag(iso: str | None) -> _dt.date | None:
    return _dt.date.fromisoformat(iso) if iso else None


def mappe(belege: list[dict], heute: _dt.date | None = None, alle: list[dict] | None = None, zeit: str = "") -> Mappe:
    """Übersicht, Adresse und Bank, Belege und je Gläubiger ein eigenes Blatt („ID 1“, „ID 2“ …)."""
    alle, m = zeilen(belege, heute) if alle is None else alle, Mappe([])

    def reihe(z: dict, spalten) -> list:
        return [_tag(z[s]) if GLAEUBIGER[s][0] == "datum" else z[s] for s in spalten]

    def blatt(name: str, spalten, daten: list[dict]) -> tuple[Blatt, int]:
        b = m.blatt_dazu(name)
        return b, _reihen(m, b, 0, {s: GLAEUBIGER[s][1] for s in spalten}, [reihe(z, spalten) for z in daten])
    b, ende = blatt("Übersicht", UEBERSICHT, alle)
    if alle:
        _summe(m, b, ende, UEBERSICHT)
    m.setzen(b, ende + 2, 1, f"'{STAND_TEXT}{zeit}")
    m.setzen(b, ende + 3, 1, "'Notiz, Adresse und Bankdaten kannst du ändern. Beträge und Termine rechnet das Programm aus den Briefen.")
    blatt("Adresse und Bank", KONTAKT, alle)
    wo = {x["nr"]: p["kennung"] for p in U.auswerten(belege, heute)["posten"] for x in p["belege"]}
    aktiv = sorted((x for x in belege if not x.get("weg")), key=lambda x: (x.get("datum") or x["eingang"], x["nr"]))
    briefe = [[str(x["nr"]), wo.get(x["nr"], ""), _tag(x.get("datum")), U.ARTEN[x["art"]], x["absender"], x["aktenzeichen"],
               _geld(x.get("betrag") if x["art"] == "ueberweisung" else x.get("offen")), x["betreff"], x["inhalt"]] for x in aktiv]
    _reihen(m, m.blatt_dazu("Belege"), 0, BELEGE, briefe)
    for vorn in dict.fromkeys(z["ID"].partition(".")[0] for z in alle):
        b, ende = blatt(f"ID {vorn}", GLAEUBIGER, [z for z in alle if z["ID"].partition(".")[0] == vorn])
        _summe(m, b, ende, GLAEUBIGER)
        _reihen(m, b, ende + 2, BELEGE, [r for r in briefe if r[1].partition(".")[0] == vorn])
    return m


# --- Lesen ---------------------------------------------------------------------------------------
def _glatt(text) -> str:
    return "\n".join(z for z in (" ".join(z.split()) for z in str(text or "").splitlines()) if z)


def _xlsx_lesen(pfad: Path) -> dict:
    """{"zeilen": {ID: {"Blatt|Spalte": Text}} für die freien Spalten, "fest": Fingerabdruck von allem anderen, "zeit"}."""
    m = ablage.tabelle_laden(pfad)
    m.berechnen()
    zeilen_, fest, zeit = {}, [], ""
    for b in m.blaetter:
        kopf = {s: m.anzeige(b, 0, s).strip() for (z, s) in b.zellen if z == 0}
        frei = {s: n for s, n in kopf.items() if n in FREI}
        id_spalte = next((s for s, n in kopf.items() if n == "ID"), None)
        ids = {z: k for (z, s) in b.zellen if s == id_spalte and z and U._teile(k := m.anzeige(b, z, s).strip())}
        for z, k in ids.items():
            zeilen_.setdefault(k, {}).update({f"{b.name}|{n}": _glatt(m.anzeige(b, z, s)) for s, n in frei.items()})
        for (z, s) in sorted(b.zellen):
            if z in ids and s in frei:
                continue
            if text := _glatt(m.anzeige(b, z, s)):
                fest.append([b.name, z, s, text])
                if b.name == m.blaetter[0].name and text.startswith(STAND_TEXT):
                    zeit = text.removeprefix(STAND_TEXT).strip()
    roh = json.dumps(fest, ensure_ascii=False)
    return {"zeilen": zeilen_, "fest": hashlib.sha256(roh.encode("utf-8")).hexdigest(), "zeit": zeit}


def _db_zeilen(db: D.Datenbank) -> dict[str, tuple[int, dict[str, str]]]:
    """{ID: (Eintrag, {Spalte: Text})}; Einträge ohne ID gehören dem Nutzer und fehlen hier."""
    felder = [f for f in db.felder() if f.name in GLAEUBIGER]
    raus = {}
    for nr, w in db.eintraege():
        d = {f.name: _glatt(D.anzeige(f, w.get(f.id))) for f in felder}
        if U._teile(d.get("ID")) and d["ID"] not in raus:
            raus[d["ID"]] = (nr, d)
    return raus


def _uebernehmen(gelesen: dict, basis: dict, posten: list[dict], angaben: dict, wo: str) -> list[str]:
    """Was seit dem letzten Schreiben von Hand geändert wurde, in die Angaben holen. Wurde dasselbe Feld inzwischen auch
    woanders geändert, bleiben beide Fassungen erhalten."""
    hinweise, zahl = [], 0
    for kennung, felder in gelesen.items():
        p = next((p for p in posten if kennung in p["kennungen"]), None)
        if p is None:
            continue
        for wohin, text in felder.items():
            spalte = wohin.rpartition("|")[2]
            alt = basis.get(kennung, {}).get(wohin)
            if spalte not in FREI or alt is None or text == alt:
                continue
            a = angaben.setdefault(p["kennung"], {})
            if spalte == "Notiz":
                ist = _glatt(p["notiz"])
                if text == ist:
                    continue
                zusammen = ist if text in ist else text if ist in text else f"{ist}\n{text}"
                p["notiz"] = (text if ist == alt else zusammen)[:MAX_NOTIZ]
            else:
                f = FREI[spalte]
                ist = _glatt(U.iban_text(p["kontakt"][f]) if f == "iban" else p["kontakt"][f])
                if f == "iban":
                    if text and not U.iban_gueltig(text):
                        hinweise.append(f"Die IBAN bei {kennung} in der {wo} stimmt nicht, die Prüfziffer passt nicht. Es gilt weiter die alte.")
                        continue
                    text = U.iban_text(text)
                if text == ist:
                    continue
                if ist and ist != alt:
                    p["notiz"] = f"{p['notiz']}\n{spalte} vorher: {ist}".strip()[:MAX_NOTIZ]
                wert = U.iban_kern(text) if f == "iban" else text[:300]
                a.setdefault("kontakt", {})[f] = {"wert": wert, "brief": p["aus_brief"][f]}
                p["kontakt"][f] = wert
                if f in ("anschrift", "telefon", "email"):     # gilt für alle Rechnungen dieses Gläubigers
                    for q in posten:
                        if q is not p and q["kennung"].partition(".")[0] == p["kennung"].partition(".")[0] and q["kontakt"][f] == ist:
                            angaben.setdefault(q["kennung"], {}).setdefault("kontakt", {})[f] = {"wert": wert, "brief": q["aus_brief"][f]}
                            q["kontakt"][f] = wert
            zahl += 1
            for k in p["kennungen"]:                       # die Notiz steht ab jetzt nur noch unter der gültigen ID
                if k in angaben:
                    angaben[k].pop("notiz", None)
            a["notiz"] = p["notiz"]
    return ([f"🔄 {zahl} {'Änderung' if zahl == 1 else 'Änderungen'} aus der {wo} übernommen"] if zahl else []) + hinweise


# --- Schreiben -----------------------------------------------------------------------------------
def _daneben(pfad: Path, heute: _dt.date) -> Path:
    return ablage.neuer_pfad(pfad.parent, f"{pfad.stem} (eigene Fassung {heute:%d.%m.%Y})", pfad.suffix)


def _db_schreiben(pfad: Path, alle: list[dict]) -> None:
    db = D.Datenbank.anlegen(pfad, name="Gläubiger")
    try:
        for name, (art, _breite) in GLAEUBIGER.items():
            db.feld_dazu(name, art)
        db.eintraege_dazu(alle)
    finally:
        db.schliessen()


def _db_auffrischen(db: D.Datenbank, alle: list[dict], unsere: set[str]) -> None:
    """Die vorhandene Datei auf den Stand bringen; das geht auch, während ein Reiter sie zeigt. Eigene Felder und Einträge
    des Nutzers bleiben. `unsere`: IDs, die das Programm geschrieben hat und wieder entfernen darf."""
    if neue := [n for n in GLAEUBIGER if db.feld(n) is None]:
        for n in neue:
            db.feld_dazu(n, GLAEUBIGER[n][0])
        namen = [n.casefold() for n in GLAEUBIGER]
        folge = sorted(db.felder(), key=lambda f: namen.index(f.name.casefold()) if f.name.casefold() in namen else len(namen))
        db.aendern([("felder", f.id, {"pos": i}) for i, f in enumerate(folge)])
    da = _db_zeilen(db)
    schritte = [("eintraege", nr, None) for k, (nr, _d) in da.items() if k in unsere and k not in {z["ID"] for z in alle}]
    for z in alle:
        nr = da[z["ID"]][0] if z["ID"] in da else None
        alt = db.eintrag(nr) if nr is not None else {}
        neu = db._json({**alt, **db._werte(z)})
        if nr is None or neu != db._json(alt):
            schritte.append(("eintraege", nr, {"daten": neu, "geaendert": time.time()}))
    if schritte:
        db.aendern(schritte)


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


def _excel_holen(ziel: Path, alt: dict, posten: list[dict], angaben: dict) -> tuple[bool, list[str]]:
    """(Die Datei darf ersetzt werden, Hinweise). Nein, wenn mehr als die freien Spalten geändert ist."""
    if "basen" not in alt:                                 # Fassung ohne IDs
        return _marke(ziel) == alt.get("datei"), []
    try:
        g = _xlsx_lesen(ziel)
    except PermissionError:
        raise
    except Exception:                                      # nicht mehr als Tabelle lesbar: liegen lassen
        return False, []
    # Ein Fenster kann eine ältere Fassung gespeichert haben: verglichen wird mit der, aus der sie stammt.
    basis = next((b for b in alt["basen"] if b["zeit"] == g["zeit"]), None)
    if basis is None:
        return False, []
    return g["fest"] == basis["fest"], _uebernehmen(g["zeilen"], basis["zeilen"], posten, angaben, "Excel-Liste")


def _db_holen(ziel: Path, alt: dict, posten: list[dict], angaben: dict) -> tuple[bool, list[str]]:
    if "zeilen" not in alt:
        return _marke(ziel) == alt.get("datei"), []
    db = D.Datenbank.oeffnen(ziel)
    try:
        da = {k: d for k, (_nr, d) in _db_zeilen(db).items()}
    finally:
        db.schliessen()
    fest = all(d.get(s) == w for k, d in da.items() for s, w in alt["zeilen"].get(k, {}).items() if s in d and s not in FREI)
    return fest, _uebernehmen(da, alt["zeilen"], posten, angaben, "Datenbank")


def _bearbeitet(alle: list[dict], angaben: dict, heute: _dt.date) -> None:
    """„Bearbeitet am“ ist der Tag, an dem sich an der Forderung zuletzt etwas geändert hat."""
    for z in alle:
        roh = json.dumps([v for k, v in z.items() if k not in WANDERT], ensure_ascii=False)
        marke = hashlib.sha256(roh.encode("utf-8")).hexdigest()[:16]
        a = angaben.setdefault(z["ID"], {})
        if a.get("marke") != marke:
            a["marke"], a["bearbeitet"] = marke, heute.isoformat()
        z["Bearbeitet am"] = a["bearbeitet"]


def schreiben(ordner: str | Path, belege: list[dict], marken: dict | None = None, heute: _dt.date | None = None,
              angaben: dict | None = None) -> tuple[dict, list[str]]:
    """Beide Dateien abgleichen: erst Änderungen von Hand aus beiden holen, dann beide auf denselben Stand bringen.
    `angaben` (Notizen, Kontaktdaten) und die Kennungen an den Belegen werden dabei fortgeschrieben.
    Rückgabe: neue Marken für den nächsten Aufruf, Hinweise."""
    ordner, marken, hinweise = Path(ordner), dict(marken or {}), []
    heute, angaben = heute or _dt.date.today(), {} if angaben is None else angaben
    U.kennungen_festhalten(belege)
    posten, eigene, zu, kaputt = U.auswerten(belege, heute, angaben)["posten"], set(), set(), set()
    for name, holen in ((XLSX, _excel_holen), (NEMIDB, _db_holen)):
        ziel, alt = ordner / name, marken.get(name) or {}
        if not ziel.is_file():
            continue
        try:
            unser, h = holen(ziel, alt, posten, angaben)
            hinweise += h
            eigene |= set() if unser else {name}
        except PermissionError:
            zu.add(name)
        except Exception as e:
            if isinstance(e, sqlite3.OperationalError) or isinstance(e.__cause__, (OSError, sqlite3.OperationalError)):
                zu.add(name)                               # nur gesperrt, nicht beschädigt
            else:
                eigene.add(name)
                kaputt.add(name)
    alle = zeilen(belege, heute, angaben)
    _bearbeitet(alle, angaben, heute)
    lauf = max((int(b["zeit"].rpartition(" ")[2]) for b in (marken.get(XLSX) or {}).get("basen") or []), default=0) + 1
    zeit = f"{_dt.datetime.now():%d.%m.%Y %H:%M} Uhr, Fassung {lauf}"
    m = mappe(belege, heute, alle, zeit)
    stand = hashlib.sha256(json.dumps([list(GLAEUBIGER), alle, [sorted((*k, v) for k, v in b.zellen.items() if zeit not in v)
                                                                for b in m.blaetter]], ensure_ascii=False).encode("utf-8")).hexdigest()
    ordner.mkdir(parents=True, exist_ok=True)
    for name in (XLSX, NEMIDB):
        ziel, alt = ordner / name, marken.get(name) or {}
        neu = ziel.with_name(f"neu-{ziel.name}")
        try:
            if name in zu:
                raise PermissionError
            if ziel.is_file() and alt.get("stand") == stand and alt.get("datei") == _marke(ziel):
                continue
            if name in eigene:
                eigen = _daneben(ziel, heute)
                if name == NEMIDB and "zeilen" in alt and name not in kaputt:      # die Datei selbst bleibt, mit eigenen Feldern und Einträgen
                    shutil.copy2(ziel, eigen)
                else:
                    ziel.rename(eigen)
                hinweise.append(f"Deine geänderte Liste liegt jetzt als „{eigen.name}“ daneben. Beträge und Termine rechne ich aus "
                                "den Briefen. Sag mir, was nicht stimmt, dann ändere ich es überall.")
            neu.unlink(missing_ok=True)
            if name == XLSX:
                ablage.tabelle_speichern(neu, m)
                g = _xlsx_lesen(neu)
                neu.replace(ziel)
                marken[name] = {"stand": stand, "datei": _marke(ziel), "basen": [g, *(alt.get("basen") or [])][:BASEN]}
                continue
            if ziel.is_file():
                db = D.Datenbank.oeffnen(ziel)
                try:
                    if "zeilen" not in alt:                # Fassung ohne IDs, unverändert: ihre Einträge kommen neu
                        db.aendern([("eintraege", nr, None) for nr, _w in db.eintraege()])
                    _db_auffrischen(db, alle, set(alt.get("zeilen") or {}))
                finally:
                    db.schliessen()
            else:
                _db_schreiben(neu, alle)
                neu.replace(ziel)
            db = D.Datenbank.oeffnen(ziel)
            try:
                gelesen = {k: d for k, (_nr, d) in _db_zeilen(db).items()}
            finally:
                db.schliessen()
            marken[name] = {"stand": stand, "datei": _marke(ziel), "zeilen": gelesen}
        except PermissionError:
            hinweise.append(f"„{name}“ ist gerade offen. Speicher und schließ sie kurz, dann bringe ich sie auf den neuesten Stand.")
        except Exception as e:                             # die andere Datei, Marken und Angaben des Nutzers gehen trotzdem weiter
            hinweise.append(f"„{name}“ ließ sich nicht auf den neuesten Stand bringen ({type(e).__name__}: {str(e)[:120]}). "
                            "Ich versuche es beim nächsten Mal wieder.")
        finally:
            with contextlib.suppress(OSError):
                neu.unlink(missing_ok=True)
    return marken, hinweise
