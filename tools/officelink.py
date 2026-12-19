"""officelink.py – Nemi Office als eigene Verknüpfung auf dem Desktop (freiwillig).

Anlegen und entfernen kann sie nur der Nutzer: über die einmalige Frage, /office verknuepfung an|aus oder den
Schalter im Controllcenter. Der Desktop selbst ist die Wahrheit – es gibt keinen gespeicherten Schalterstand.
Entfernt wird nur eine Verknüpfung, die auf das Office dieses Programms zeigt.

Das Office öffnet immer ein Prozess mit Modell, damit die OfficeAI dabei ist: die Wache im Hintergrund, zu der auch die
Schwebekugel gehört (sie startet dafür bei Bedarf). So bleibt die OfficeAI da, wenn das Terminal schließt. Das offene
Terminal öffnet es selbst, wenn die Wache ausgeschaltet ist oder ein lokales Modell läuft (sonst läge es doppelt im
Grafikspeicher). Ist beides nicht da, startet ein Klick NemiCLI minimiert; scheitert auch das, öffnet sich das Office
allein.
"""
from __future__ import annotations

import contextlib
import os
import subprocess
import sys
import time
from pathlib import Path

import paths

NAME = "Nemi Office"
SCHALTER = "--office"
FRAGE_AB = 5                                # beim wievielten /office einmalig gefragt wird
WUNSCH_DATEI = paths.INSTALL / ".nemicli.office"            # holt das Terminal ab
WUNSCH_WACHE = paths.INSTALL / ".nemicli.office.wache"      # holt die Wache ab
WUNSCH_MAX_S = 20                           # älter: verworfen
WARTEN_S = 4.0                              # so lange wartet der Klick auf eine laufende Sitzung
WACHE_WARTEN_S = 10.0                       # … auf die Wache
START_WARTEN_S = 90.0                       # … und auf eine Sitzung, die erst startet
NACHLAUF_S = 3.0                            # bis das Fenster steht, zählt ein weiterer Klick nicht
KLEIN = "NEMICLI_KLEIN"                     # "1": Terminal-Fenster startet minimiert


# --- Verknüpfung -------------------------------------------------------------
def _start() -> tuple[Path, str]:
    """(Programm, Argumente) für den Start des Office ohne Konsolenfenster."""
    if getattr(sys, "frozen", False):
        return paths.exe_ohne_fenster(), SCHALTER
    py = Path(sys.executable)
    fensterlos = py.with_name("pythonw.exe")
    return (fensterlos if fensterlos.is_file() else py,
            subprocess.list2cmdline([str(paths.INSTALL / "main.py"), SCHALTER]))


def _symbol() -> Path | None:
    for ort in (Path(getattr(sys, "_MEIPASS", "") or paths.INSTALL), paths.INSTALL):
        if (ort / "office.ico").is_file():
            return ort / "office.ico"
    return None


def _ordner() -> Path:
    import shelllink
    return shelllink.desktop()


def _gleich(a: str, b: str) -> bool:
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def _eigene(datei: Path) -> bool:
    """Zeigt diese .lnk auf das Office dieses Programms?"""
    from wache import verknuepfung
    d = verknuepfung.lesen(str(datei))
    exe, argumente = _start()
    return bool(d) and _gleich(d["ziel"], str(exe)) and str(d.get("argumente") or "").strip() == argumente


def vorhanden() -> Path | None:
    """Die eigene Verknüpfung auf dem Desktop, auch umbenannt."""
    try:
        alle = sorted(_ordner().glob("*.lnk"))
    except OSError:
        return None
    return next((p for p in alle if _eigene(p)), None)


def anlegen() -> Path:
    """Verknüpfung anlegen; eine fremde Datei mit demselben Namen bleibt unangetastet (ValueError)."""
    import shelllink
    gefragt_merken()
    if (da := vorhanden()) is not None:
        return da
    ziel = _ordner() / f"{NAME}.lnk"
    if ziel.exists() and not _verwaist(ziel):
        raise ValueError(f"auf dem Desktop liegt schon etwas mit dem Namen „{NAME}“")
    exe, argumente = _start()
    return shelllink.schreiben(ziel, exe, argumente, "Nemi Office – Schreiben, Tabelle, Malen", _symbol(),
                               paths.INSTALL)


def _verwaist(datei: Path) -> bool:
    """Office-Verknüpfung eines NemiCLI, das es an diesem Ort nicht mehr gibt: darf ersetzt werden."""
    from wache import verknuepfung
    d = verknuepfung.lesen(str(datei))
    return bool(d) and str(d.get("argumente") or "").strip().endswith(SCHALTER) and not Path(d["ziel"]).exists()


def entfernen() -> bool:
    """Die eigene Verknüpfung vom Desktop nehmen; False, wenn keine da ist."""
    gefragt_merken()
    if (da := vorhanden()) is None:
        return False
    da.unlink()
    return True


def setzen(an: bool) -> None:
    anlegen() if an else entfernen()


def befehl(arg: str) -> str | None:
    """/office verknuepfung [an|aus]: Antwort, oder None, wenn `arg` etwas anderes ist."""
    teile = arg.strip().lower().replace("ü", "ue").split()
    if not teile or teile[0] not in ("verknuepfung", "desktop-verknuepfung"):
        return None
    wahl = teile[1] if len(teile) > 1 else ""
    if wahl == "an":
        return f"„{anlegen().stem}“ liegt auf dem Desktop."
    if wahl == "aus":
        return "Die Verknüpfung ist weg." if entfernen() else "Es gab keine Verknüpfung."
    return ("Verknüpfung auf dem Desktop: " + ("an" if vorhanden() else "aus") + " · /office verknuepfung an|aus")


# --- Einmalige Frage ---------------------------------------------------------
def gefragt_merken() -> None:
    import config
    if not config.load().get("office_gefragt"):
        config.update(office_gefragt=True)


def frage_faellig() -> bool:
    """Ein /office zählen; True genau einmal, beim FRAGE_AB-ten Öffnen und nur ohne Verknüpfung."""
    import config
    cfg = config.load()
    if cfg.get("office_gefragt"):
        return False
    n = cfg.get("office_geoeffnet")
    n = (n if type(n) is int else 0) + 1
    config.update(office_geoeffnet=n)
    if n < FRAGE_AB:
        return False
    gefragt_merken()                        # vor der Frage: auch ein Esc gilt als Antwort
    return vorhanden() is None


# --- Klick auf die Verknüpfung -----------------------------------------------
_MUTEX = None                               # gehört diesem Prozess bis zu seinem Ende


def _klick_laeuft_schon() -> bool:
    """Wartet schon ein anderer Klick auf das Office?"""
    global _MUTEX
    if sys.platform != "win32" or _MUTEX is not None:
        return False
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.argtypes, k.CreateMutexW.restype = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR), wintypes.HANDLE
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    griff = k.CreateMutexW(None, False, "Local\\NemiCLI-Office-Klick")
    if griff and ctypes.get_last_error() == 183:                         # ERROR_ALREADY_EXISTS
        k.CloseHandle(griff)
        return True
    _MUTEX = griff or None
    return False


def klick() -> bool:
    """Die Verknüpfung wurde geöffnet. True: erledigt, die Sitzung öffnet das Office. False: allein öffnen."""
    if _klick_laeuft_schon():
        return True
    if not an_sitzung():
        return False
    time.sleep(NACHLAUF_S)
    return True


def _nemicli_klein_starten() -> subprocess.Popen:
    """NemiCLI wie gewohnt starten (mit Wache und Kugel), das Terminal-Fenster aber minimiert."""
    if getattr(sys, "frozen", False):
        befehl = [str(paths.exe_ohne_fenster()), "--fenster"]
    else:
        befehl = [str(Path(sys.executable).with_name("python.exe")), str(paths.INSTALL / "main.py"), "--fenster"]
    return subprocess.Popen(befehl, env={**os.environ, KLEIN: "1"}, cwd=str(Path.home()), close_fds=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _wache_bereit() -> bool:
    """Läuft die Wache in diesem Programmstand? Startet sie, außer der Nutzer hat sie ausgeschaltet."""
    try:
        from wache import justierung, zugang
        laeuft = zugang.laeuft()
        if laeuft and not zugang.veraltet(laeuft):
            return True
        if not justierung.einstellungen().get("aktiv", True):
            return False
        if laeuft:
            zugang.stoppen()
        zugang.starten(paths.INSTALL)
        return zugang.laeuft() is not None
    except Exception:                       # Wache nicht benutzbar: dann eben mit dem Terminal
        return False


def _modell_lokal() -> bool:
    import config
    import providers
    return providers.ist_lokal(config.load().get("model"))


def an_wache(terminal_offen: bool) -> bool:
    """Das Office von der Wache öffnen lassen. False: Sie ist aus, oder das Terminal hält ein lokales Modell."""
    if terminal_offen and _modell_lokal():
        return False
    return _wache_bereit() and _wunsch(WUNSCH_WACHE, WACHE_WARTEN_S)


def an_sitzung() -> bool:
    """Das Office von einem Prozess mit Modell öffnen lassen. True, wenn einer den Wunsch abgeholt hat."""
    import kontextmenue
    offen = kontextmenue.nemicli_laeuft()
    if an_wache(offen):
        return True
    return _wunsch(WUNSCH_DATEI, WARTEN_S) if offen else _wunsch(WUNSCH_DATEI, START_WARTEN_S, _nemicli_klein_starten)


def _wunsch(datei: Path, warten_s: float, starten=None) -> bool:
    """Wunsch hinterlegen und warten, bis er abgeholt ist. Die Datei trägt nur die Zeit und löst nie mehr aus als
    dieses Fenster."""
    try:
        datei.write_text(str(time.time()), encoding="utf-8")
        prozess = starten() if starten is not None else None
        ende = time.monotonic() + warten_s
        takt = 0
        while time.monotonic() < ende and (prozess is None or prozess.poll() is None):
            if not datei.exists():
                return True
            takt += 1
            if takt % 30 == 0:
                with contextlib.suppress(OSError):
                    os.utime(datei)  # bleibt frisch (WUNSCH_MAX_S), auch wenn der Start länger dauert
            time.sleep(0.1)
        datei.unlink()                      # nicht abgeholt: zurücknehmen, sonst öffnen sich zwei Fenster
        return False
    except FileNotFoundError:               # gerade noch abgeholt
        return True
    except OSError:
        datei.unlink(missing_ok=True)
        return False


def abholen(datei: Path | None = None) -> bool:
    """Liegt ein frischer Wunsch fürs Terminal (Vorgabe) oder in `datei`? Holt ihn ab."""
    datei = datei or WUNSCH_DATEI
    try:
        alter = time.time() - datei.stat().st_mtime
        datei.unlink()
    except OSError:
        return False
    return alter <= WUNSCH_MAX_S
