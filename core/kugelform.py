"""kugelform.py – das Terminal-Fenster und die Kugel als zwei Formen derselben Sitzung.

Fenster und Kugel sind zwei Prozesse. Sie verständigen sich über kleine Dateien im Programm-Ordner, jede hat genau
einen Schreiber:
  .nemicli.form    Fenster: {pid, zeit, form: fenster|kugel, arbeitet, frage}
  .nemicli.kugel   Kugel:   {pid, zeit, x, y, d} – Mitte und Durchmesser in Qt-Koordinaten
  .nemicli.holen   Kugel:   {pid, zeit} – dieses Fenster soll aufgehen (pid 0: das nächste, das startet)
Einträge beendeter Prozesse gelten nicht: Nach einem Absturz bleibt keine Seite hängen.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from paths import INSTALL

FORM = INSTALL / ".nemicli.form"
KUGEL = INSTALL / ".nemicli.kugel"
HOLEN = INSTALL / ".nemicli.holen"
HOLEN_MAX_S = 10.0                 # ältere Wünsche verfallen
START_MAX_S = 60.0                 # so lange darf ein neues Fenster zum Starten brauchen


def _schreiben(pfad: Path, d: dict) -> bool:
    tmp = pfad.with_name(f"{pfad.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(d), encoding="utf-8")
        os.replace(tmp, pfad)
        return True
    except OSError:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        return False


def _lesen(pfad: Path) -> dict | None:
    try:
        d = json.loads(pfad.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _lebt(d: dict | None) -> bool:
    """Läuft der Prozess des Eintrags noch? Startete er erst danach, trägt heute ein anderer seine Nummer."""
    try:
        import psutil
        return psutil.Process(int(d["pid"])).create_time() <= float(d["zeit"]) + 1
    except Exception:
        return False


def _weg(pfad: Path) -> None:
    """Den eigenen Eintrag löschen, nie den eines anderen Fensters."""
    d = _lesen(pfad)
    if d is not None and d.get("pid") == os.getpid():
        try:
            pfad.unlink()
        except OSError:
            pass


# --- Fenster
def fenster_melden(form: str, arbeitet: bool = False, frage: bool = False) -> bool:
    return _schreiben(FORM, {"pid": os.getpid(), "zeit": time.time(), "form": form, "arbeitet": bool(arbeitet),
                             "frage": bool(frage)})


def fenster_weg() -> None:
    _weg(FORM)


def fenster() -> dict | None:
    """Das zuletzt gemeldete Terminal-Fenster, solange es läuft."""
    d = _lesen(FORM)
    return d if _lebt(d) else None


def ist_kugel() -> bool:
    """Ist das Terminal gerade zur Kugel geworden?"""
    d = _lesen(FORM)
    return d is not None and d.get("form") == "kugel" and _lebt(d)


# --- Kugel
def kugel_melden(x: int, y: int, d: int) -> bool:
    return _schreiben(KUGEL, {"pid": os.getpid(), "zeit": time.time(), "x": int(x), "y": int(y), "d": int(d)})


def kugel_weg() -> None:
    _weg(KUGEL)


def kugel_ort() -> dict | None:
    """Wo die Kugel sitzt – None, wenn es gerade keine gibt."""
    d = _lesen(KUGEL)
    return d if _lebt(d) and all(isinstance(d.get(k), int) for k in ("x", "y", "d")) else None


# --- Wunsch der Kugel an das Fenster
def holen(pid: int = 0) -> bool:
    return _schreiben(HOLEN, {"pid": int(pid), "zeit": time.time()})


def geholt(pid: int | None = None) -> bool:
    """Gilt ein frischer Wunsch diesem Fenster (Vorgabe: eigener Prozess; 0 = einem startenden)? Verbraucht ihn."""
    pid = os.getpid() if pid is None else pid
    if (d := _lesen(HOLEN)) is None or d.get("pid") != pid:
        return False
    try:
        HOLEN.unlink()
        return 0 <= time.time() - float(d["zeit"]) <= (HOLEN_MAX_S if pid else START_MAX_S)
    except (OSError, KeyError, TypeError, ValueError):
        return False
