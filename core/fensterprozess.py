"""fensterprozess.py – Fenster als eigenen Prozess starten, ohne Leitung ins Terminal.

Ohne eigene Handles erbt ein Kindprozess unter Windows die Konsole des Terminals; Qt-Meldungen eines Fensters
(z. B. „qt.qpa.mime: Retrying to obtain clipboard.“) landen dann mitten in der Eingabe. Fenster bekommen deshalb
kein stdin, und ihre Ausgaben gehen in eine Logdatei im Debug-Ordner – Fehler bleiben für die Fehlersuche erhalten.
"""
from __future__ import annotations

import subprocess
import time
from pathlib import Path

LOG_NAME = "fenster.log"
LOG_MAX = 1_000_000          # Bytes; darüber beginnt das Log neu


def log_datei() -> Path | None:
    try:
        import debugbericht
        ordner = debugbericht.ordner()
        ordner.mkdir(parents=True, exist_ok=True)
        return ordner / LOG_NAME
    except Exception:  # noqa: BLE001 – ohne Debug-Ordner verworfen statt ins Terminal
        return None


def starten(befehl: list[str], *, env: dict | None = None, cwd: str | None = None) -> subprocess.Popen:
    """Startet `befehl` mit stdin = nichts, stdout/stderr = fenster.log (oder verworfen)."""
    log = None
    if (pfad := log_datei()) is not None:
        try:
            modus = "w" if pfad.is_file() and pfad.stat().st_size > LOG_MAX else "a"
            log = pfad.open(modus, encoding="utf-8", errors="replace")
            schalter = " ".join(a for a in befehl[1:] if a.startswith("--"))
            log.write(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')} {schalter}\n")
            log.flush()
        except OSError:
            log = None
    ziel = log if log is not None else subprocess.DEVNULL
    try:
        return subprocess.Popen(befehl, env=env, cwd=cwd, stdin=subprocess.DEVNULL, stdout=ziel, stderr=ziel)
    finally:
        if log is not None:
            log.close()          # das Kind hat seinen eigenen Handle
