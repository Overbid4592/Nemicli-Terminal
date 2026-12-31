"""
aufspielen.py - Installieren und Aktualisieren aus einer Setup-Datei (ohne Oberfläche).

Die Setup-Datei trägt den fertigen Bau (dist/NemiCLI) als ZIP. Das Programm liegt immer im
festen Ordner `.nemicli` im Benutzerordner (eine ältere Installation in `.ncli2` dort wird weiter
aktualisiert); hat der Nutzer den Ordner umbenannt, findet das Setup ihn über die Ordnerkennung
(core/ordnerkennung.py). Den Daten-Ordner wählt der Nutzer beim ersten Start selbst. Beim Aktualisieren werden nur die Programmteile ersetzt
(PROGRAMMTEILE und was oben im ZIP liegt); venv, Modelle, Config und Daten im
Ordner bleiben unberührt. Der Tausch läuft über Umbenennen: Schlägt ein Schritt
fehl, kommen die alten Programmteile zurück. Danach verschwinden frühere Modellorte, in denen nur noch der
LIES-MICH-Zettel liegt (ALTE_ZETTELORDNER).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

try:
    import ordnerkennung                         # im Setup gebündelt (--paths core)
    import shelllink
except ImportError:                              # Entwicklung und Tests
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "core"))
    import ordnerkennung
    import shelllink

ORDNERNAME = ".nemicli"
ALTER_ORDNERNAME = ".ncli2"                    # früherer Name: eine Installation dort wird weiter aktualisiert
PROGRAMMTEILE = ("NemiCLI.exe", "NemiCLIc.exe", "NemiCLIT2", "chrome-erweiterung", "SHA256SUMS.txt",
                 "NemiCLI-Deinstallieren.exe")
BUILD_DATEI = "NemiCLIT2/build.txt"
NEU_INSTALLIERT = ".nemicli.neu"
NEU, ALT = ".setup_neu", ".setup_alt"          # Zwischenordner im Ziel, nur während des Tauschs
ALTE_ZETTELORDNER = ("ModelGGUF", "Vision")    # frühere Modellorte; heute KI-Modelle/


@dataclass
class Installation:
    ordner: Path
    build: str                                   # "" = noch kein Programm im Ordner


# --- Programmordner ---------------------------------------------------------------------------------------

def zielordner() -> Path:
    """Der feste Programmordner: `.nemicli` im Benutzerordner."""
    return Path.home() / ORDNERNAME


def ist_installation(ordner: Path) -> bool:
    return (ordner / "NemiCLI.exe").is_file() and (ordner / "NemiCLIT2").is_dir()


def build_von(ordner: Path) -> str:
    try:
        return (ordner / BUILD_DATEI).read_text(encoding="utf-8").strip() or "?"
    except OSError:
        return "?"


def _stand(ordner: Path) -> Installation:
    try:
        return Installation(ordner, build_von(ordner) if ist_installation(ordner) else "")
    except OSError:
        return Installation(ordner, "")


_SIGNATUR_OK = ("Valid", "UnknownError")      # UnknownError: eigenes Zertifikat, dessen Wurzel Windows nicht kennt


def _signatur(datei: Path) -> tuple[str, str]:
    """(Status, Fingerabdruck des Zertifikats) einer Authenticode-Signatur; ("", "") wenn nicht prüfbar."""
    befehl = ("$s = Get-AuthenticodeSignature -LiteralPath $env:NEMICLI_PRUEFDATEI; "
              "$s.Status.ToString() + '|' + $s.SignerCertificate.Thumbprint")
    umgebung = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}
    umgebung["NEMICLI_PRUEFDATEI"] = str(datei)
    try:
        powershell = os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32", "WindowsPowerShell",
                                  "v1.0", "powershell.exe")       # voller Pfad: nicht aus dem Ordner des Setups
        r = subprocess.run([powershell, "-NoProfile", "-NonInteractive", "-Command", befehl],
                           capture_output=True, text=True, timeout=30, env=umgebung,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return "", ""
    status, _, abdruck = r.stdout.strip().partition("|")
    return status, abdruck.strip()


def signatur_passt(exe: Path) -> bool:
    """Ist `exe` mit demselben Zertifikat signiert wie dieses Setup? Ein unsigniertes Setup (Entwicklung)
    kann nichts vergleichen – dann nein."""
    if not getattr(sys, "frozen", False) or not exe.is_file():
        return False
    eigen_status, eigen = _signatur(Path(sys.executable))
    ziel_status, ziel = _signatur(exe)
    return bool(eigen) and eigen == ziel and eigen_status in _SIGNATUR_OK and ziel_status in _SIGNATUR_OK


def _gemerkt() -> Optional[Installation]:
    """Der Ordner aus ordner.json – nur mit Programm, gleicher Kennung und gleichem Zertifikat."""
    gemerkt = ordnerkennung.gemerkter_ordner()
    if gemerkt is None:
        return None
    ordner, kennung = gemerkt
    stand = _stand(ordner)
    eigene = ordnerkennung.lesen(ordner)
    if not stand.build or eigene is None or eigene["kennung"] != kennung:
        return None
    if ordner in (zielordner(), Path.home() / ALTER_ORDNERNAME):
        return stand                                 # fester Ort: würde ohnehin gewählt
    return stand if signatur_passt(ordner / "NemiCLI.exe") else None


def installation(ordner: Optional[Path] = None) -> Installation:
    """Stand im Programmordner; Build "" = noch kein Programm darin. Ohne `ordner`: zielordner(), wenn dort
    ein Programm liegt; sonst der von NemiCLI gemerkte (umbenannte) Ordner, dann das frühere `.ncli2` im
    Benutzerordner. Der feste Ordner geht vor, damit eine zuletzt gestartete Kopie ihn nicht verdrängt."""
    if ordner is not None:
        return _stand(ordner)
    neu = _stand(zielordner())
    if neu.build:
        return neu
    if (gemerkt := _gemerkt()) is not None:
        return gemerkt
    alt = _stand(Path.home() / ALTER_ORDNERNAME)
    return alt if alt.build else neu


def laeuft(ordner: Path) -> list[str]:
    """Programme, die gerade aus diesem Ordner laufen (NemiCLI, Wache): Name und Prozessnummer."""
    import psutil
    try:
        wurzel = ordner.resolve()
    except OSError:
        return []
    raus = []
    for proc in psutil.process_iter(["exe", "name", "pid"]):
        exe = proc.info.get("exe")
        if not exe:
            continue
        try:
            if Path(exe).resolve().is_relative_to(wurzel):
                raus.append(f"{proc.info.get('name')} ({proc.info.get('pid')})")
        except (OSError, ValueError):
            continue
    return raus


# --- Nutzlast --------------------------------------------------------------------------------------------

def nutzlast_build(zip_pfad: Path) -> str:
    with zipfile.ZipFile(zip_pfad) as z:
        try:
            return z.read(BUILD_DATEI).decode("utf-8").strip() or "?"
        except KeyError:
            return "?"


def _teile(z: zipfile.ZipFile) -> set[str]:
    """Namen oben im ZIP (Programmteile der neuen Fassung)."""
    return {n.split("/", 1)[0] for n in z.namelist() if n.split("/", 1)[0]}


def _sicher_entpacken(z: zipfile.ZipFile, ziel: Path, fortschritt: Optional[Callable[[int, int], None]]) -> None:
    gesamt = sum(i.file_size for i in z.infolist()) or 1
    fertig = 0
    wurzel = ziel.resolve()
    for info in z.infolist():
        pfad = (ziel / info.filename).resolve()
        if not pfad.is_relative_to(wurzel):
            raise ValueError(f"ungültiger Pfad im Paket: {info.filename}")
        if info.is_dir():
            pfad.mkdir(parents=True, exist_ok=True)
            continue
        pfad.parent.mkdir(parents=True, exist_ok=True)
        with z.open(info) as quelle, open(pfad, "wb") as aus:
            shutil.copyfileobj(quelle, aus, 1 << 20)
        fertig += info.file_size
        if fortschritt is not None:
            fortschritt(fertig, gesamt)


def aufspielen(zip_pfad: Path, ziel: Path, fortschritt: Optional[Callable[[int, int], None]] = None) -> list[str]:
    """Programmteile aus dem ZIP nach `ziel` (neu oder Aktualisierung). Alles andere im Ordner bleibt.
    Gibt die ersetzten Teile zurück."""
    ziel.mkdir(parents=True, exist_ok=True)
    neu, alt = ziel / NEU, ziel / ALT
    for t in (list(alt.iterdir()) if alt.is_dir() else []):   # gescheiterter Rückweg: alte Teile zurück
        if not (ziel / t.name).exists():
            t.rename(ziel / t.name)
    for rest in (neu, alt):                          # Reste eines abgebrochenen Laufs (nur eigene Ordner)
        shutil.rmtree(rest, ignore_errors=True)
        if rest.exists():
            raise OSError(f"Reste eines früheren Laufs lassen sich nicht entfernen (Datei in Benutzung?): {rest}")
    with zipfile.ZipFile(zip_pfad) as z:
        # Nur die festen Programmteile tauschen: läge im Paket versehentlich eine Konfiguration oder ein
        # chats-Ordner, würde sonst der des Empfängers ersetzt und gelöscht.
        teile = sorted(PROGRAMMTEILE)
        if (fremd := sorted(_teile(z) - set(PROGRAMMTEILE))):
            raise ValueError("Das Paket enthält mehr als Programmteile: " + ", ".join(fremd[:5]))
        _sicher_entpacken(z, neu, fortschritt)
    if not ist_installation(neu):
        shutil.rmtree(neu, ignore_errors=True)
        raise ValueError("Das Paket enthält kein vollständiges NemiCLI")
    alt.mkdir()
    weg, rein = [], []
    try:
        for t in teile:
            if (ziel / t).exists():
                (ziel / t).rename(alt / t)
                weg.append(t)
        for t in teile:
            if (neu / t).exists():
                (neu / t).rename(ziel / t)
                rein.append(t)
    except OSError:
        for t in rein:                               # zurück: neue Teile raus, alte wieder hin
            (ziel / t).rename(neu / t)
        for t in weg:
            (alt / t).rename(ziel / t)
        raise
    finally:
        shutil.rmtree(neu, ignore_errors=True)
    shutil.rmtree(alt, ignore_errors=True)
    alte_zettelordner_entfernen(ziel)
    return rein


def alte_zettelordner_entfernen(ziel: Path) -> list[str]:
    """Frühere Modellorte entfernen, in denen nur noch der LIES-MICH-Zettel liegt. Liegt irgendetwas anderes
    darin (z. B. ein Modell), bleibt der Ordner. Verknüpfungen werden nie verfolgt. Gibt die entfernten zurück."""
    weg = []
    for name in ALTE_ZETTELORDNER:
        ordner = ziel / name
        try:
            if ordner.is_symlink() or ordner.is_junction() or not ordner.is_dir():
                continue
            inhalt = list(ordner.iterdir())
            if not all(p.name.startswith("LIES-MICH") and p.suffix.lower() == ".txt" and p.is_file()
                       and not p.is_symlink() for p in inhalt):
                continue
            for p in inhalt:
                p.unlink()
            ordner.rmdir()
            weg.append(name)
        except OSError:
            continue
    return weg


def neu_merken(ordner: Path) -> None:
    """Neuinstallation vermerken: Die Wache macht dann zuerst einmalig einen Vollscan (tools/wache/autoscan.py)."""
    try:
        (ordner / NEU_INSTALLIERT).write_text("", encoding="utf-8")
    except OSError:
        pass


def programm_bytes(ordner: Path) -> int:
    """Größe der Programmteile (für „Apps“)."""
    summe = 0
    for t in PROGRAMMTEILE:
        p = ordner / t
        for f in p.rglob("*") if p.is_dir() else (p,):
            try:
                summe += f.stat().st_size if f.is_file() else 0
            except OSError:
                continue
    return summe


# --- Desktop-Verknüpfung ------------------------------------------------------------------------------------

def verknuepfung(exe: Path, ordner: Optional[Path] = None, name: str = "NemiCLI") -> Path:
    """`name`.lnk auf `exe` (Arbeitsordner: der Programmordner, Symbol aus der exe) im Ordner
    `ordner` – ohne Angabe auf dem Desktop."""
    return shelllink.schreiben((ordner or shelllink.desktop()) / f"{name}.lnk", exe, beschreibung=name)
