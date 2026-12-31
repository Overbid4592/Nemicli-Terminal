"""windowseintrag.py - Einträge von NemiCLI in Windows (nur HKCU, ohne Admin): „Apps“ und PATH des Benutzers.

Das Setup schreibt sie, der Deinstallierer nimmt sie zurück."""
from __future__ import annotations

import ctypes
import os
import winreg
from datetime import date
from pathlib import Path

WURZEL = winreg.HKEY_CURRENT_USER
VORSATZ = ""                                     # Tests arbeiten unter einem eigenen Schlüssel
APPS = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\NemiCLI"
UMGEBUNG = "Environment"
DEINSTALLIERER = "NemiCLI-Deinstallieren.exe"
SEITE = "https://github.com/Overbid4592/Nemicli"


def schluessel(name: str) -> str:
    return VORSATZ + name


def schluessel_loeschen(name: str) -> bool:
    """Schlüssel samt Unterschlüsseln löschen; False, wenn es ihn nicht gibt."""
    try:
        with winreg.OpenKey(WURZEL, name, 0, winreg.KEY_READ) as k:
            unter = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
    except FileNotFoundError:
        return False
    for u in unter:
        schluessel_loeschen(f"{name}\\{u}")
    winreg.DeleteKey(WURZEL, name)
    return True


# --- Apps -------------------------------------------------------------------------------------------------

def apps_eintragen(ordner: Path, build: str, bytes_: int = 0) -> None:
    werte = {"DisplayName": "NemiCLI", "DisplayVersion": build, "Publisher": "NemiCLI",
             "DisplayIcon": str(ordner / "NemiCLI.exe"), "InstallLocation": str(ordner),
             "InstallDate": f"{date.today():%Y%m%d}", "UninstallString": f'"{ordner / DEINSTALLIERER}"',
             "URLInfoAbout": SEITE, "NoModify": 1, "NoRepair": 1, "EstimatedSize": min(bytes_ // 1024, 2 ** 32 - 1)}
    with winreg.CreateKey(WURZEL, schluessel(APPS)) as k:
        for name, wert in werte.items():
            winreg.SetValueEx(k, name, 0, winreg.REG_DWORD if isinstance(wert, int) else winreg.REG_SZ, wert)


def apps_ordner() -> str:
    try:
        with winreg.OpenKey(WURZEL, schluessel(APPS)) as k:
            return str(winreg.QueryValueEx(k, "InstallLocation")[0])
    except OSError:
        return ""


def apps_entfernen() -> bool:
    return schluessel_loeschen(schluessel(APPS))


# --- PATH -------------------------------------------------------------------------------------------------

def _gleich(a: str, b: str) -> bool:
    def rein(t: str) -> str:
        return os.path.normcase(os.path.normpath(os.path.expandvars(t.strip().strip('"'))))
    return bool(a.strip()) and rein(a) == rein(b)


def _pfad_lesen() -> tuple[str, int]:
    """Rohwert und Art. Nur „gibt es nicht“ gilt als leer: jeder andere Fehler bricht ab, sonst ginge PATH verloren."""
    try:
        with winreg.OpenKey(WURZEL, schluessel(UMGEBUNG)) as k:
            wert, art = winreg.QueryValueEx(k, "Path")
    except FileNotFoundError:
        return "", winreg.REG_EXPAND_SZ
    if art not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
        raise OSError("PATH des Benutzers hat eine unerwartete Art")
    return str(wert), art


def _pfad_schreiben(wert: str, art: int) -> None:
    with winreg.CreateKey(WURZEL, schluessel(UMGEBUNG)) as k:
        winreg.SetValueEx(k, "Path", 0, art, wert)
    if not VORSATZ:                                                  # neue Terminals sehen es sofort
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, ctypes.c_wchar_p("Environment"), 2, 3000, None)


def im_pfad(ordner: Path) -> bool:
    return any(_gleich(t, str(ordner)) for t in _pfad_lesen()[0].split(";"))


def pfad_eintragen(ordner: Path) -> bool:
    wert, art = _pfad_lesen()
    if any(_gleich(t, str(ordner)) for t in wert.split(";")):
        return False
    _pfad_schreiben(wert + (";" if wert and not wert.endswith(";") else "") + str(ordner), art)
    return True


def pfad_entfernen(ordner: Path) -> bool:
    """Nur der eigene Eintrag geht, alle anderen bleiben Zeichen für Zeichen."""
    wert, art = _pfad_lesen()
    teile = wert.split(";")
    rest = [t for t in teile if not _gleich(t, str(ordner))]
    if len(rest) == len(teile):
        return False
    _pfad_schreiben(";".join(rest), art)
    return True
