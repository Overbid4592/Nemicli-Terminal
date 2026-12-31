"""entfernen.py - NemiCLI vollständig deinstallieren (ohne Oberfläche; Fenster: deinstallieren.py).

Gelöscht wird nach festen Listen, nie „alles im Ordner“: Programm- und Daten-Ordner wählt der Nutzer selbst, dort
können fremde Dateien liegen. Was übrig bleibt, nennt das Ergebnis. Registry-Einträge und Verknüpfungen gehen nur,
wenn sie in diesen Programmordner zeigen oder auf ein NemiCLI, das es nicht mehr gibt.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import shutil
import stat
import tempfile
import winreg
from dataclasses import dataclass, field
from pathlib import Path

import aufspielen as A
import windowseintrag as W

try:
    import verknuepfung                          # im Deinstallierer gebündelt (--paths tools/wache)
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "wache"))
    import verknuepfung

PROGRAMM = tuple(t for t in A.PROGRAMMTEILE if t != W.DEINSTALLIERER) + (
    "venv", ".runtime", "_netzzwang", "kennung.json", A.NEU, A.ALT, "requirements.txt", "nemicli.cmd")
EINSTELLUNGEN = ("nemicli.config.json", "Einstellungen", ".env")
MODELLE = ("KI-Modelle", "Models", "ModelGGUF", "Vision", "Sinne", "LoRA")
PRIVAT = ("chats", "Gespraeche", "learned", "Bilder", "NemiSandbox", "Persoenlichkeiten", "Agenten", "Skills", "Profile",
          "Befehle", "Vorschläge", "Zeitplan", "Berichte", "Wissen", "Papierkorb", "Wache", "Apps", "Charaktergalerie",
          "Ideenkasten", "Doku", "Export", ".cli_history", "Assistenz", "Entpackt", "Debugbericht", "Backup", "Cache")
MENUE = tuple("Software\\Classes\\" + k for k in (
    r"Directory\Background\shell\NemiCLI.Screenshot", r"DesktopBackground\Shell\NemiCLI.Screenshot",
    r"SystemFileAssociations\image\shell\NemiCLI.Ansehen",
    r"Directory\Background\shell\NemiCLI.Antwort", r"DesktopBackground\Shell\NemiCLI.Antwort",
    r"*\shell\NemiCLI.Waechterscan", r"Directory\shell\NemiCLI.Waechterscan", r"Drive\shell\NemiCLI.Waechterscan",
    r"Directory\Background\shell\NemiCLI.Waechterscan"))
AUTOSTART, AUTOSTART_NAME = r"Software\Microsoft\Windows\CurrentVersion\Run", "NemiCLI-Wache"
TEMP_ORDNER = ("NemiCLI", "NemiCLI-Stimme", "NemiCLI-Browser", "NemiCLI-Doku", "NemiCLI-Seiten")
SANDBOX = "NemiCLI.Sandbox"
EXE_NAMEN = {"nemicli.exe", "nemiclic.exe"}


@dataclass
class Orte:
    """Orte außerhalb des Programmordners (in Tests umgelenkt)."""
    lokal: Path = field(default_factory=lambda: Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local"))
    temp: Path = field(default_factory=lambda: Path(tempfile.gettempdir()))
    verknuepfungen: tuple[Path, ...] = field(default_factory=lambda: (
        A.shelllink.desktop(), Path(os.environ.get("APPDATA") or "") / "Microsoft" / "Windows" / "Start Menu" / "Programs"))
    echt: bool = True                            # Tresor und Sandbox-Profil von Windows mit entfernen


@dataclass
class Ergebnis:
    weg: list[str] = field(default_factory=list)
    fehler: list[str] = field(default_factory=list)
    bleibt: list[str] = field(default_factory=list)


@dataclass
class Plan:
    ordner: Path
    daten: Path                                  # Daten-Ordner (oft der Programmordner)
    modelle: Path                                # Ordner, in dem KI-Modelle/ liegt
    hinweis: str = ""


def planen(ordner: Path) -> Plan:
    """Daten- und Modell-Ordner aus der Konfiguration."""
    datei = next((p for p in (ordner / "nemicli.config.json", ordner / "Einstellungen" / "nemicli.config.json")
                  if p.is_file()), None)
    if datei is None:
        return Plan(ordner, ordner, ordner)
    try:
        d = json.loads(datei.read_text(encoding="utf-8"))
        def ort(name: str) -> Path:
            wert = str(d.get(name) or "").strip()
            return Path(os.path.expandvars(wert)).expanduser().resolve() if wert else ordner
        return Plan(ordner, ort("daten_ordner"), ort("modelle_ordner"))
    except (OSError, ValueError, AttributeError) as e:
        return Plan(ordner, ordner, ordner, f"Die Einstellungen sind nicht lesbar ({type(e).__name__}): "
                                            "Ein eigener Daten-Ordner bleibt deshalb stehen.")


def daten_geschuetzt(daten: Path) -> str:
    """Grund, warum in diesem Daten-Ordner nichts gelöscht wird – "" = in Ordnung. Namen wie „Bilder“ oder „Apps“ können
    auf einem ganzen Laufwerk oder im Benutzerordner dem Nutzer selbst gehören."""
    heim = Path.home()
    if daten == Path(daten.anchor) or daten in (heim, *(heim / n for n in ("Desktop", "Documents", "Pictures", "Downloads"))) \
            or daten in heim.parents:
        return "liegt direkt auf einem Laufwerk oder in einem Windows-Ordner"
    if not daten.is_dir():
        return "ist gerade nicht erreichbar"
    if not ((daten / "chats").is_dir() and (daten / "learned").is_dir()):
        return "sieht nicht wie ein Daten-Ordner von NemiCLI aus"
    return ""


# --- Dateien ----------------------------------------------------------------------------------------------

def _frei_und_nochmal(funktion, pfad, _fehler):
    os.chmod(pfad, stat.S_IWRITE)                # schreibgeschützt: Schutz weg, zweiter Versuch
    funktion(pfad)


def loeschen(pfad: Path, e: Ergebnis) -> None:
    """Datei oder Ordner; Verknüpfungen zu anderen Orten werden nur gelöst, ihr Ziel bleibt."""
    try:
        if pfad.is_junction():
            os.rmdir(pfad)
        elif pfad.is_symlink():
            os.rmdir(pfad) if pfad.is_dir() else pfad.unlink()
        elif pfad.is_dir():
            shutil.rmtree(pfad, onexc=_frei_und_nochmal)
        elif pfad.exists():
            os.chmod(pfad, stat.S_IWRITE)
            pfad.unlink()
        else:
            return
        e.weg.append(str(pfad))
    except OSError as x:
        e.fehler.append(f"{pfad}: {x.strerror or x}")


def _leer_weg(ordner: Path, e: Ergebnis) -> None:
    try:
        rest = sorted(p.name for p in ordner.iterdir())
        if rest:
            e.bleibt.append(f"{ordner}: " + ", ".join(rest[:12]) + (" …" if len(rest) > 12 else ""))
        else:
            ordner.rmdir()
            e.weg.append(str(ordner))
    except FileNotFoundError:
        pass
    except OSError as x:
        e.fehler.append(f"{ordner}: {x.strerror or x}")


# --- Registry und Verknüpfungen ---------------------------------------------------------------------------

def _gehoert(exe: str, ordner: Path) -> bool:
    if not exe:
        return False
    p = Path(os.path.normcase(os.path.normpath(exe)))
    return p.is_relative_to(os.path.normcase(os.path.normpath(ordner))) or (p.name in EXE_NAMEN and not p.exists())


def _exe_aus(befehl: str) -> str:
    m = re.match(r'\s*(?:"([^"]+)"|(\S+))', befehl)
    return (m[1] or m[2]) if m else ""


def registry_weg(ordner: Path, e: Ergebnis) -> None:
    for name in MENUE:
        voll = W.schluessel(name)
        try:
            with winreg.OpenKey(W.WURZEL, voll + r"\command") as k:
                befehl = str(winreg.QueryValueEx(k, "")[0])
            if _gehoert(_exe_aus(befehl), ordner) and W.schluessel_loeschen(voll):
                e.weg.append("Rechtsklick-Menü: " + name.rsplit("\\", 1)[1])
        except FileNotFoundError:
            continue
        except OSError as x:
            e.fehler.append(f"Registry {name}: {x.strerror or x}")
    try:
        with winreg.OpenKey(W.WURZEL, W.schluessel(AUTOSTART), 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            if _gehoert(_exe_aus(str(winreg.QueryValueEx(k, AUTOSTART_NAME)[0])), ordner):
                winreg.DeleteValue(k, AUTOSTART_NAME)
                e.weg.append("Autostart der Wache")
    except FileNotFoundError:
        pass
    except OSError as x:
        e.fehler.append(f"Autostart: {x.strerror or x}")
    try:
        if W.pfad_entfernen(ordner):
            e.weg.append("Eintrag im PATH")
    except OSError as x:
        e.fehler.append(f"PATH: {x.strerror or x}")


def verknuepfungen_weg(ordner: Path, orte: Orte, e: Ergebnis) -> None:
    for ort in orte.verknuepfungen:
        try:
            alle = sorted(ort.glob("*.lnk"))
        except OSError:
            continue
        for p in alle:
            d = verknuepfung.lesen(str(p))
            if d and _gehoert(str(d.get("ziel") or ""), ordner):
                loeschen(p, e)


# --- Alles ------------------------------------------------------------------------------------------------

def _tresor_weg(e: Ergebnis) -> None:
    """Verschlüsselte API-Schlüssel und das Siegel dazu in der Registry."""
    import tresor
    try:
        ort = tresor.ordner()
        if (ort / "inhalt").exists():
            tresor.schreddern(ort / "inhalt")
        tresor._siegel_schreiben([])
        loeschen(ort.parent, e)
    except Exception as x:
        e.fehler.append(f"Tresor: {type(x).__name__}: {x}")


def _sandbox_weg(e: Ergebnis) -> None:
    try:
        if ctypes.windll.userenv.DeleteAppContainerProfile(ctypes.c_wchar_p(SANDBOX)) == 0:
            e.weg.append("Sandbox-Profil")
    except (AttributeError, OSError) as x:
        e.fehler.append(f"Sandbox-Profil: {x}")


def entfernen(plan: Plan, privat_behalten: bool = True, modelle_behalten: bool = True, orte: Orte | None = None,
              fortschritt=lambda text: None) -> Ergebnis:
    """Deinstalliert. Der Eintrag unter „Apps“ geht erst, wenn das Programm wirklich weg ist – sonst ließe sich ein
    gescheiterter Lauf nicht wiederholen."""
    orte, e, o = orte or Orte(), Ergebnis(), plan.ordner
    fortschritt("Einträge in Windows …")
    registry_weg(o, e)
    verknuepfungen_weg(o, orte, e)
    fortschritt("Programm …")
    for name in PROGRAMM:
        loeschen(o / name, e)
    for p in sorted(o.glob(".nemicli.*")) if o.is_dir() else []:
        loeschen(p, e)
    for name in TEMP_ORDNER:
        loeschen(orte.temp / name, e)
    loeschen(orte.lokal / "NemiCLI" / "ordner.json", e)
    if orte.echt:
        _sandbox_weg(e)
    if plan.hinweis:
        e.bleibt.append(plan.hinweis)
    if privat_behalten:
        e.bleibt.append(f"Private Daten: {plan.daten}")
    if not modelle_behalten:
        fortschritt("KI-Modelle …")
        for ort in dict.fromkeys((o, plan.modelle, plan.daten)):
            for name in MODELLE if ort == o or not daten_geschuetzt(ort) else MODELLE[:1]:
                loeschen(ort / name, e)
    if not privat_behalten:
        fortschritt("Private Daten …")
        grund = "" if plan.daten == o else daten_geschuetzt(plan.daten)
        if grund:
            e.bleibt.append(f"Daten-Ordner {plan.daten} ({grund}) – bitte selbst ansehen")
        for ort in dict.fromkeys((o,) if grund else (o, plan.daten)):
            for name in PRIVAT:
                loeschen(ort / name, e)
        for name in EINSTELLUNGEN:
            loeschen(o / name, e)
        loeschen(orte.lokal / "NemiCLI", e)
        loeschen(orte.lokal / "NemiCLI-Kopien.json", e)
        if orte.echt:
            _tresor_weg(e)
        if plan.daten != o and not grund:
            _leer_weg(plan.daten, e)
    loeschen(o / W.DEINSTALLIERER, e)
    if not any((o / t).exists() for t in ("NemiCLI.exe", "NemiCLIT2")):
        if W.apps_entfernen():
            e.weg.append("Eintrag unter „Apps“")
    _leer_weg(o, e)
    return e
