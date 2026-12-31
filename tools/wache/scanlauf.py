"""Bedienung von Schnell- und Vollscan für die Fenster der Wache: starten, pausieren, weiter, anhalten.

Pause hält den Scan-Prozess an (Windows: alle Threads stehen) und lässt ihn später genau dort weiterlaufen. Ein
Merkzettel im Wache-Ordner sagt, dass er pausiert ist – der angehaltene Prozess kann es selbst nicht schreiben.
NemiCLI startet keine Scans; es liest nur Stand und Berichte.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

from . import ORDNER, ordner_anlegen

ARTEN = ("schnell", "voll")


def modul(art: str):
    from . import schnellscan, vollscan
    return schnellscan if art == "schnell" else vollscan


def _merkzettel(art: str) -> Path:
    return ORDNER / f"{'schnellscan' if art == 'schnell' else 'vollscan'}_pause"


def _prozess(art: str):
    z = modul(art).laeuft()
    if not z:
        return None
    try:
        import psutil
        return psutil.Process(int(z["pid"]))
    except Exception:
        return None


def _sperrdatei(art: str) -> Path:
    return ORDNER / f"{'schnellscan' if art == 'schnell' else 'vollscan'}.lock"


def _sperre_lebt(datei: Path) -> bool:
    """Gehört die Sperre einem laufenden Prozess? Eine halb geschriebene Datei gilt einige Sekunden als belegt."""
    try:
        pid, start = datei.read_text(encoding="utf-8").split()[:2]
        import psutil
        p = psutil.Process(int(pid))
        return p.is_running() and p.create_time() <= float(start) + 2.0
    except FileNotFoundError:
        return False
    except ValueError:
        try:
            return time.time() - datei.stat().st_mtime < 10
        except OSError:
            return False
    except Exception:                              # Prozess weg (psutil.NoSuchProcess) oder psutil fehlt
        return False


def sperre_nehmen(art: str) -> bool:
    """Nur ein Lauf je Scan-Art: Sperrdatei exklusiv anlegen (O_EXCL). Zwei fast gleichzeitige Starts (Termin und
    Klick, zwei Fenster) laufen sonst beide, weil der Stand mit der PID erst Sekunden später geschrieben wird."""
    ordner_anlegen()
    datei = _sperrdatei(art)
    for _ in range(3):
        try:
            fd = os.open(datei, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if _sperre_lebt(datei):
                return False
            datei.unlink(missing_ok=True)          # Sperre eines beendeten Laufs
            continue
        except OSError:
            return True                            # Ordner nicht beschreibbar: ohne Sperre weiter wie bisher
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(f"{os.getpid()} {time.time()}")
        return True
    return False


def sperre_lassen(art: str) -> None:
    datei = _sperrdatei(art)
    try:
        if datei.read_text(encoding="utf-8").split()[0] == str(os.getpid()):
            datei.unlink(missing_ok=True)
    except (OSError, IndexError):
        pass


def pausiert(art: str) -> bool:
    if not _merkzettel(art).exists():
        return False
    if modul(art).laeuft() is None:              # Prozess weg: der Zettel gilt nicht mehr
        _merkzettel(art).unlink(missing_ok=True)
        return False
    return True


def starten(art: str, install: Path | None = None) -> str:
    if install is None:
        import paths
        install = Path(paths.INSTALL)
    _merkzettel(art).unlink(missing_ok=True)
    return modul(art).starten(install)


def pause_grund(art: str) -> str:
    """Warum pausiert: "" = vom Nutzer, sonst der Grund aus pausieren()."""
    try:
        return "".join(_merkzettel(art).read_text(encoding="utf-8").split()[1:2])
    except OSError:
        return ""


def pausieren(art: str, an: bool, grund: str = "") -> str:
    name = "Schnellscan" if art == "schnell" else "Vollscan"
    p = _prozess(art)
    if p is None:
        _merkzettel(art).unlink(missing_ok=True)
        return f"Es läuft kein {name}."
    try:
        if an:
            p.suspend()
            ordner_anlegen()
            _merkzettel(art).write_text(f"{time.time()} {grund}".strip(), encoding="utf-8")
            return f"{name} pausiert."
        p.resume()
        _merkzettel(art).unlink(missing_ok=True)
        return f"{name} läuft weiter."
    except Exception as exc:
        return f"⚠ {exc}"


def anhalten(art: str) -> str:
    if pausiert(art):                            # ein angehaltener Prozess sähe den Stopp nie
        pausieren(art, False)
    return modul(art).stoppen()
