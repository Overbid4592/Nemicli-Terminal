"""fensterstart.py – reine Fenster-Prozesse (eigenes Terminal, GUI-Fenster, Charakter-Galerie) früh verzweigen.

Diese Prozesse brauchen die App selbst nicht: Sie zeigen nur ein Fenster und verbinden sich mit der Sitzung
(oder starten sie in einer Pseudokonsole). main.py ruft `frueh()` direkt nach dem Setzen des Suchpfads; ohne
Treffer läuft alles wie bisher (main_start.py verzweigt dann selbst). Der Netz-Zwang gilt auch hier.
"""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

# Aufträge ohne eigenes Fenster: NemiCLI.exe (Fenster-App) öffnet mit ihnen kein Terminal-Fenster
HINTERGRUND = ("--wache", "--vollscan", "--auftrag", "--sag", "--selftest", "--bild",
               "--systemcheck", "--kontext", "--malkind", "--bibliothekar", "--vorpruefer-lernen", "--gefahren")
# Schalter, die main_start.py vor dem jeweiligen Fenster prüft – mit ihnen verzweigt main_start.py selbst
_VOR_GUI = ("--version", "--vorpruefer-lernen", "--malkind", "--bibliothekar", "--gefahren", "--entpacken",
            "--kontext")
_VOR_CHARAKTERE = ("--nemiview", "--seitenbild", "--musik", "--office", "--bildwerkstatt", "--control",
                   "--wachefenster", "--gruppe", "--buehne")
_VOR_FENSTER = ("--termin", "--zeitplan", "--kompass", "--kern", "--kopf", "--vorschau", "--cockpit")
# Fenster an der Sitzung: bekommen den Absturz-Schutz des Debugberichts (Rolle „nebenfenster“)
NEBENFENSTER = ("--gui", "--charaktere", "--nemiview", "--musik", "--office", "--bildwerkstatt", "--control",
                "--wachefenster", "--termin", "--zeitplan", "--kompass", "--kern", "--kopf", "--cockpit", "--gruppe", "--buehne")


# So lange dürfen laufende Arbeiten (Speichern, Senden an die Sitzung) nach dem Schließen noch fertig werden.
ENDE_WARTEN_S = 3.0


def sauber_beenden(code) -> None:
    """Nebenfenster nach dem Schließen beenden, ohne dass Python die Qt-Objekte abbaut.

    Beim normalen Ende zerstören Python und PySide nach atexit die noch lebenden Qt-Objekte in beliebiger
    Reihenfolge; ein QWidget, dessen Teile schon weg sind, endet dann in abort (0xc0000409). Darum: laufende
    Nicht-Daemon-Threads kurz abwarten, den Debugbericht als sauber beendet abschließen, Ausgaben leeren und den
    Prozess direkt beenden.

    Unter Windows mit TerminateProcess statt os._exit: os._exit läuft über ExitProcess, das die DLLs noch
    abmeldet – läuft dann noch ein QThread (z. B. im Office), stürzt pyside6.abi3.dll dabei ab (0xc0000005)."""
    frist = time.monotonic() + ENDE_WARTEN_S
    for t in threading.enumerate():
        if t is threading.main_thread() or t.daemon or not t.is_alive():
            continue
        t.join(max(0.0, frist - time.monotonic()))
    try:
        import debugbericht
        debugbericht.beenden()
    except Exception:
        pass
    try:
        import logging
        logging.shutdown()
    except Exception:
        pass
    for strom in (sys.stdout, sys.stderr):
        try:
            strom.flush()
        except Exception:
            pass
    _prozess_ende(code if isinstance(code, int) else (0 if code is None else 1))


def _prozess_ende(wert: int) -> None:
    if os.name == "nt":
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            k32.TerminateProcess.argtypes = (ctypes.c_void_p, ctypes.c_uint)
            k32.TerminateProcess(k32.GetCurrentProcess(), wert & 0xFFFFFFFF)
        except Exception:
            pass
    os._exit(wert)


def ziel(argv: list[str], frozen: bool, ohne_konsole: bool) -> str | None:
    """"gui", "charaktere", "fenster" oder None – in derselben Reihenfolge wie main_start.py."""
    if any(a in argv for a in _VOR_GUI):
        return None
    if "--gui" in argv:
        return "gui"
    if any(a in argv for a in _VOR_CHARAKTERE):
        return None
    if "--charaktere" in argv:
        return "charaktere"
    if any(a in argv for a in _VOR_FENSTER):
        return None
    if "--fenster" in argv or (frozen and ohne_konsole and not any(a in argv for a in HINTERGRUND)):
        return "fenster"
    return None


def kind_befehl(argv: list[str], frozen: bool, haupt_datei: Path) -> list[str]:
    """Befehl, mit dem das Terminal-Fenster NemiCLI in seiner Pseudokonsole startet."""
    rest = [a for a in argv[1:] if a != "--fenster"]
    if frozen:
        import paths
        return [str(paths.exe_mit_fenster()), *rest]
    return [sys.executable, str(haupt_datei), *rest]


def _netz_schuetzen() -> None:
    import netzzwang                     # vor jeder Verbindung: nur https, Klartext nur zu freigegebenen lokalen Ports
    netzzwang.installieren()
    try:                                 # eigene Namensauflösungen mitschreiben (Netz-Auskunft der Wache)
        from wache import netzspur
        netzspur.installieren()
    except Exception:
        pass


def frueh(modulname: str, haupt_datei: Path) -> None:
    """Aus main.py: ist dies ein reiner Fenster-Prozess, startet er hier und endet (SystemExit)."""
    if modulname != "__main__":
        return
    art = ziel(sys.argv, bool(getattr(sys, "frozen", False)), sys.stdout is None)
    if art in ("gui", "charaktere"):
        sauber_beenden(starten(art, haupt_datei))
    if art is not None:
        raise SystemExit(starten(art, haupt_datei))


def starten(art: str, haupt_datei: Path) -> int:
    _netz_schuetzen()
    try:                                 # .env wie sonst laden (z. B. TEXTUAL_FPS); Schlüssel bleiben verschlüsselt
        from dotenv import load_dotenv
        import config
        load_dotenv(config._ENV)
    except Exception:
        pass
    if art in ("gui", "charaktere"):
        try:
            import debugbericht
            debugbericht.fenster_schutz("nebenfenster", "Nebenfenster")
        except Exception:
            pass
    if art == "gui":
        import gui_quick                      # Qt Quick; bei Fehlern das bisherige Fenster
        return gui_quick.starten()
    if art == "charaktere":
        import charakter_quick                # Qt Quick; bei Fehlern das bisherige Fenster
        return charakter_quick.starten()
    import terminal_fenster
    frozen = bool(getattr(sys, "frozen", False))
    terminal_fenster.schutz_starten()
    return terminal_fenster.starten(kind_befehl(sys.argv, frozen, haupt_datei), ordner=os.getcwd())
