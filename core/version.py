"""
version.py - Welche NemiCLI läuft hier eigentlich?  (/version, --version)

    VERSION     <Haupt>.<Neben>, von Hand: jede neue Funktion und jede ausgelieferte exe zählt eins weiter.
                Nach x.99 folgt die nächste Hauptnummer mit .00. Eine weitere Build-Nummer gibt es nicht.
    STAND       Datum des Codes (Jahr.Monat.Tag)
    ERSCHAFFEN  Projektbeginn; steht in /version und im Systemprompt

Aus dem Quelltext gestartet, steht der kurze Commit-Hash daneben.
"""

from __future__ import annotations

import datetime as _dt
import platform
import subprocess
import sys
from pathlib import Path

VERSION = "11.99 Alpha"
STAND = "2026.12.31"
ERSCHAFFEN = _dt.date(2026, 6, 19)
AUTHOR = "D. Hoffmann (Vibecoder)"
BUILT_WITH = "Claude Opus 5.5 · Anthropic"

try:                                     # exe-Modus: Daten liegen neben der exe
    from paths import ROOT as _ROOT, INSTALL as _INSTALL, FROZEN as _FROZEN, ASSETS as _ASSETS
except Exception:                        # Selbsttest ohne Bootstrap
    _ROOT = _INSTALL = _ASSETS = Path(__file__).resolve().parent.parent
    _FROZEN = bool(getattr(sys, "frozen", False))

_GIT_CACHE: dict | None = None


def _git(*args: str) -> str:
    """Ein Git-Befehl im Projektordner, leerer String bei jedem Problem."""
    try:
        from prozesslauf import programm           # voller Pfad; ein git im aktuellen Ordner zählt nicht
        r = subprocess.run([programm("git"), *args], cwd=_INSTALL, capture_output=True, text=True,
                           timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def git_info() -> dict:
    """{"hash", "date", "branch", "dirty"} – alles leer, wenn kein Git-Repo da ist."""
    global _GIT_CACHE
    if _GIT_CACHE is None:
        info = {"hash": "", "date": "", "branch": "", "dirty": False}
        if not _FROZEN and (_INSTALL / ".git").exists():
            info["hash"] = _git("rev-parse", "--short", "HEAD")
            info["date"] = _git("log", "-1", "--format=%cd", "--date=format:%d.%m.%Y %H:%M")
            info["branch"] = _git("rev-parse", "--abbrev-ref", "HEAD")
            info["dirty"] = bool(_git("status", "--porcelain"))
        _GIT_CACHE = info
    return _GIT_CACHE


def nummer() -> str:
    """'11.04': Haupt- und Nebennummer aus VERSION, ohne „Alpha“."""
    return ".".join((VERSION.split()[0].split(".") + ["0"])[:2])


def kurz() -> str:
    """'v11.04': so zeigen Oberflächen die Version."""
    return f"v{nummer()}"


def entwicklung_tage(heute: _dt.date | None = None) -> int:
    """Tage seit ERSCHAFFEN."""
    return ((heute or _dt.date.today()) - ERSCHAFFEN).days


def entwicklung_text(heute: _dt.date | None = None) -> str:
    """'19.06.2026 · seit 111 Tagen in Entwicklung'."""
    n = entwicklung_tage(heute)
    return f"{ERSCHAFFEN:%d.%m.%Y} · seit {n} {'Tag' if n == 1 else 'Tagen'} in Entwicklung"


def label() -> str:
    """Version mit Herkunft: '11.04 Alpha (a4f25d1)' aus dem Quelltext, '11.04 Alpha (exe)' gepackt."""
    g = git_info()
    if g["hash"]:
        return f"{VERSION} ({g['hash']}{'*' if g['dirty'] else ''})"
    return f"{VERSION} ({'exe' if _FROZEN else 'Skript'})"


def report(model: str | None = None, persona: str | None = None) -> list[tuple[str, str]]:
    """Zeilen für /version: (Bezeichnung, Wert)."""
    g = git_info()
    rows = [("Version", VERSION), ("Stand", STAND),
            ("Erschaffen", entwicklung_text()),
            ("Entwickelt von", AUTHOR),
            ("Gebaut mit", BUILT_WITH)]
    if g["hash"]:
        rows.append(("Commit", f"{g['hash']} · {g['branch']} · {g['date']}"
                              + ("  (lokale Änderungen)" if g["dirty"] else "")))
    else:
        rows.append(("Commit", "exe (PyInstaller)" if _FROZEN else "Skript, kein Git-Repo"))
    rows.append(("Python", f"{sys.version.split()[0]} · {sys.executable}"))
    rows.append(("System", f"{platform.system()} {platform.release()} ({platform.machine()})"))
    rows.append(("Datenordner", str(_ROOT)))
    if model:
        rows.append(("Modell", model))
    if persona:
        rows.append(("Persönlichkeit", persona))
    return rows
