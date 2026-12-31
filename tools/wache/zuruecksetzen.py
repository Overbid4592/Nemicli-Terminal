"""Wache zurücksetzen – nur der Nutzer, nie die KI (es gibt dafür kein Werkzeug und keine Aktion).

Bestätigung: Ein Klick allein reicht nicht. Der Nutzer tippt „Confirm“ und das heutige Datum (TTMMJJJJ), z. B.
Confirm30112026. Groß/klein, Leerzeichen und ein Unterstrich zählen nicht.

  teil  Nur die ML-Modelle (Prozesse, Dateien, Netz, KI, Folgen-Netz, Netz-Folgen) samt ihrem Trainingsstand.
        Sie lernen aus den gespeicherten Ereignissen neu. Die bisherigen Modelle wandern nach MODELL_SICHERUNG
        (eine Sicherung, die nächste ersetzt sie). Pausen-Marken und Schatten-Protokolle bleiben.
  voll  Die Wache auf null: Ereignisse, Alarme, Urteile, bekannte Programme, Profile, Inventar, Dämpfung, Siegel,
        Modelle samt allen Fassungen und der Sicherung, Schatten-Protokolle, Vollscan-Stand, gelernter Vorprüfer,
        Gefahren-Runde, eigene Namensauflösungen, Trainings-Protokoll.
        Bleiben: Einstellungen, die Kugel (Gespräche, Verläufe, Erinnerungen, Grüße), Aufträge je Programm, das
        Grundmodell des Vorprüfers, das Dienst-Protokoll und die Lesestellen in den KI-Protokollen.

Läuft die Wache, wird sie vorher beendet und danach wieder gestartet; beendet sie sich nicht, bleibt alles, wie es ist.
"""
from __future__ import annotations

import shutil
import sqlite3
import time
from pathlib import Path

from . import DB_PFAD, MODELL_ORDNER, ORDNER, TRAINING_LOG

WORT = "Confirm"
ARTEN = ("teil", "voll")
MODELL_SICHERUNG = ORDNER / "modelle_sicherung"
FOLGEN_ORDNER = ("folgen", "netzfolgen", "kifolgen")
# Dateien im Wache-Ordner, die zur Wache gehören (voll) – alles andere dort (Kugel, Erinnerungen, Aufträge) bleibt.
VOLL_DATEIEN = ("vollscan.db", "vollscan.db-wal", "vollscan.db-shm", "vollscan.json", "vollscan_starts.json",
                "eigene_namen.jsonl", "kev_bereiche.json", "paket_funde.json", "gefahrenrunde.json",
                "ki_server_luecken.json")


def erwartet(jetzt: float | None = None) -> str:
    return WORT + time.strftime("%d%m%Y", time.localtime(time.time() if jetzt is None else jetzt))


def bestaetigt(eingabe: str, jetzt: float | None = None) -> bool:
    norm = "".join(str(eingabe or "").split()).replace("_", "").lower()
    return norm == erwartet(jetzt).lower()


def beschreibung(art: str) -> str:
    if art == "teil":
        return ("Nur die ML-Modelle werden zurückgesetzt und lernen aus den gespeicherten Ereignissen neu. Alarme, "
                "Urteile, bekannte Programme und alles andere bleiben. Die bisherigen Modelle kommen in eine "
                "Sicherung.")
    return ("Die Wache wird komplett auf null gesetzt: Ereignisse, Alarme, Urteile, bekannte Programme, Profile, "
            "Inventar, alle Modelle und alle Sicherungen, Vollscan-Stand und der gelernte Vorprüfer – sie fängt ganz "
            "von vorne an. Bleiben: deine Einstellungen und die Kugel (Gespräche, Erinnerungen).")


# ---------------------------------------------------------------- Teil

def _modell_dateien() -> list[Path]:
    dateien = [p for p in MODELL_ORDNER.glob("*.json")]
    for unter in FOLGEN_ORDNER:
        ordner = MODELL_ORDNER / unter
        dateien += [*ordner.glob("*.json"), ordner / "aktuell.txt"]
    return [p for p in dateien if p.is_file()]


def ml_zuruecksetzen() -> int:
    """Modelle samt Fassungen in die Sicherung verschieben, Trainingsstand vergessen. Anzahl verschobener Dateien."""
    shutil.rmtree(MODELL_SICHERUNG, ignore_errors=True)
    n = 0
    for p in _modell_dateien():
        ziel = MODELL_SICHERUNG / p.relative_to(MODELL_ORDNER)
        ziel.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), str(ziel))
        n += 1
    if DB_PFAD.exists():
        c = sqlite3.connect(str(DB_PFAD), timeout=30)
        try:
            c.execute("DELETE FROM meta WHERE schluessel LIKE 'training%'")
            c.commit()
        finally:
            c.close()
    return n


# ---------------------------------------------------------------- Voll

def _datenbank_leeren(pfad: Path) -> None:
    """Alle Tabellen leeren statt die Datei zu löschen: geht auch, wenn noch eine Verbindung offen ist."""
    if not pfad.exists():
        return
    c = sqlite3.connect(str(pfad), timeout=30)
    try:
        tabellen = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                            "AND name NOT LIKE 'sqlite_%'")]
        for t in tabellen:
            c.execute(f'DELETE FROM "{t}"')
        c.commit()
        try:
            c.execute("VACUUM")
            c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.Error:
            pass                                  # Platz kommt beim nächsten Verdichten zurück
    finally:
        c.close()


def _weg(p: Path) -> bool:
    try:
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()
        else:
            return False
        return True
    except OSError:
        return False


def voll_zuruecksetzen() -> list[str]:
    """Alles, was die Wache weiß, löschen (siehe Modulkopf). Liste dessen, was sich nicht löschen ließ."""
    from . import siegel, vorpruefer_lernen
    fehler = []
    try:
        _datenbank_leeren(DB_PFAD)
    except sqlite3.Error as exc:
        fehler.append(f"wache.db: {exc}")
    else:
        try:
            siegel.vergessen(DB_PFAD)
        except OSError as exc:
            fehler.append(f"Siegel: {exc}")
    for p in (MODELL_ORDNER, MODELL_SICHERUNG, TRAINING_LOG):
        if p.exists() and not _weg(p):
            fehler.append(p.name)
    for name in VOLL_DATEIEN:
        p = ORDNER / name
        if p.exists() and not _weg(p):
            if name == "vollscan.db":
                try:
                    _datenbank_leeren(p)
                    continue
                except sqlite3.Error:
                    pass
            fehler.append(name)
    try:
        vorpruefer_lernen.vergessen()
    except OSError as exc:
        fehler.append(f"Vorprüfer: {exc}")
    MODELL_ORDNER.mkdir(parents=True, exist_ok=True)
    return fehler


# ---------------------------------------------------------------- Ablauf

def ausfuehren(art: str, eingabe: str, install_ordner: Path | None = None, *, jetzt: float | None = None,
               zugang_modul=None) -> tuple[bool, str]:
    """Prüft die Bestätigung, beendet die Wache, setzt zurück, startet sie wieder. (ok, Text)."""
    if art not in ARTEN:
        return False, "Unbekannte Art – teil oder voll."
    if not bestaetigt(eingabe, jetzt):
        return False, f"Nicht bestätigt – nichts verändert. Zum Bestätigen genau {erwartet(jetzt)} eintippen."
    if zugang_modul is None:
        from . import zugang
        zugang_modul = zugang
    lief = bool(zugang_modul.laeuft())
    if lief:
        zugang_modul.stoppen()
        if zugang_modul.laeuft():
            return False, "Die Wache hat sich nicht beendet – nichts verändert. Bitte gleich noch einmal versuchen."
    offen = getattr(zugang_modul, "_speicher", None)
    if offen is not None and art == "voll":
        try:
            offen.schliessen()
        except Exception:
            pass
        zugang_modul._speicher = None
    if art == "teil":
        n = ml_zuruecksetzen()
        text = f"🧠 ML-Modelle zurückgesetzt ({n} Dateien in die Sicherung) – sie lernen aus den Ereignissen neu."
    else:
        fehler = voll_zuruecksetzen()
        text = "🔄 Wache auf null gesetzt – sie fängt ganz von vorne an." + (
            f" Nicht gelöscht (in Benutzung?): {', '.join(fehler)}" if fehler else "")
    if lief and install_ordner is not None:
        text += " " + zugang_modul.starten(install_ordner)
    return True, text
