"""nachweis.py - Signierter Nachweis für Bauproben: eine NemiCLI-Kopie außerhalb der Installation belegen.

Neben der exe liegt NemiCLI-Nachweis.psd1 mit Version, Zweck, Ordner, Ablauf und Prüfsummen, signiert mit dem
Zertifikat, das auch die exe trägt (bauprobe.py). Gültig ist er nur, wenn alles zusammenpasst:

  * Signatur unverändert und vertraut, Zertifikat gleich dem der laufenden Wache (Fingerabdruck, nicht Name);
  * die exe trägt dasselbe Zertifikat und ihre SHA-256 steht im Nachweis;
  * der Programmordner (exe, DLLs, NemiCLIT2) ist unverändert: keine Datei mehr, keine weniger;
  * der Ordner ist der, für den er ausgestellt wurde, und die Frist (höchstens HOECHSTENS_S) läuft noch.

Der Nachweis ist ein Beleg für das Urteil der KI. Er unterdrückt und schließt keinen Alarm.
Grenze: Programme unter demselben Windows-Konto könnten den Signaturschlüssel ebenfalls benutzen.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

DATEI_NAME = "NemiCLI-Nachweis.psd1"
ART = "nemicli-bauprobe-1"
BEIWERK = "NemiCLIT2"
HOECHSTENS_S = 48 * 3600
MAX_BYTES = 200_000
_PROGRAMM = (".exe", ".dll", ".pyd")
_FELD = re.compile(r"Nachweis\s*=\s*'((?:[^']|'')*)'")
_SIGNATURBLOCK = "# SIG # Begin signature block"
_VERSION = re.compile(r"\d{1,4}(\.\d{1,4}){1,3}")
_REPARSE = 0x400


def _ist_verweis(p: Path) -> bool:
    return p.is_symlink() or bool(getattr(p.lstat(), "st_file_attributes", 0) & _REPARSE)


def programmdateien(ordner: Path) -> list[Path]:
    """Alles, woraus die exe Code lädt: Programmdateien im Ordner und der ganze Beiwerk-Ordner.
    ValueError bei Verknüpfungen – ihr Ziel ließe sich nachträglich austauschen."""
    ordner = Path(ordner)
    liste = [p for p in ordner.iterdir() if p.suffix.lower() in _PROGRAMM]
    if (ordner / BEIWERK).exists():
        if _ist_verweis(ordner / BEIWERK):
            raise ValueError(f"{BEIWERK} ist eine Verknüpfung")
        for wurzel, unter, dateien in os.walk(ordner / BEIWERK):
            for name in unter:
                if _ist_verweis(Path(wurzel, name)):
                    raise ValueError(f"Verknüpfung im Programmordner: {name}")
            liste += [Path(wurzel, n) for n in dateien]
    for p in liste:
        if _ist_verweis(p):
            raise ValueError(f"Verknüpfung im Programmordner: {p.name}")
    return sorted(liste, key=lambda p: p.relative_to(ordner).as_posix().lower())


def ordner_summe(ordner: Path) -> str:
    """Eine SHA-256 über Pfad und Prüfsumme jeder Programmdatei."""
    from .herkunft import sha256_datei
    h = hashlib.sha256()
    for p in programmdateien(ordner):
        summe = sha256_datei(str(p))
        if not summe:
            raise ValueError(f"nicht lesbar: {p.name}")
        h.update(f"{Path(p).relative_to(ordner).as_posix().lower()}\0{summe}\n".encode("utf-8"))
    return h.hexdigest()


def _normal(pfad) -> str:
    return os.path.normcase(os.path.realpath(str(pfad)))


def inhalt(ordner: Path, version: str, zweck: str, stunden: float = 24, jetzt: float | None = None) -> str:
    """Text der Nachweis-Datei, noch unsigniert."""
    from .herkunft import EIGENE_EXE, sha256_datei
    ordner, jetzt = Path(ordner), time.time() if jetzt is None else jetzt
    daten = {"art": ART, "version": version, "zweck": " ".join(zweck.split())[:120], "ordner": _normal(ordner),
             "von": int(jetzt), "bis": int(jetzt + min(stunden * 3600, HOECHSTENS_S)),
             "exe": {p.name.lower(): sha256_datei(str(p)) for p in ordner.iterdir() if p.name.lower() in EIGENE_EXE},
             "ordner_sha256": ordner_summe(ordner)}
    if not daten["exe"]:
        raise ValueError("keine NemiCLI-exe im Ordner")
    text = json.dumps(daten, ensure_ascii=True, sort_keys=True).replace("'", "''")
    return f"@{{\r\n    Nachweis = '{text}'\r\n}}\r\n"


def _lesen(datei: Path) -> tuple[dict, str]:
    """(Daten, Zertifikat-Fingerabdruck). ValueError, wenn Signatur oder Aufbau nicht stimmen."""
    from .herkunft import _pruefen
    if datei.stat().st_size > MAX_BYTES or _ist_verweis(datei):
        raise ValueError("Datei hat nicht die erwartete Form")
    roh = datei.read_bytes()
    s = _pruefen(str(datei), 12.0)                     # ohne Zwischenspeicher
    if not s["gueltig"]:
        raise ValueError(f"Signatur nicht gültig ({s['status']})")
    if datei.read_bytes() != roh:
        raise ValueError("Datei änderte sich während der Prüfung")
    treffer = _FELD.findall(roh.decode("utf-8-sig").split(_SIGNATURBLOCK, 1)[0])
    if len(treffer) != 1:
        raise ValueError("Aufbau unbekannt")
    d = json.loads(treffer[0].replace("''", "'"))
    if not isinstance(d, dict) or d.get("art") != ART or not isinstance(d.get("exe"), dict):
        raise ValueError("Aufbau unbekannt")
    return d, str(s.get("abdruck") or "")


def eigener_abdruck() -> str:
    """Zertifikat der laufenden Wache. "" beim Lauf aus dem Quelltext – dann gilt kein Nachweis."""
    if not getattr(sys, "frozen", False):
        return ""
    from .herkunft import signatur
    s = signatur(sys.executable)
    return str(s.get("abdruck") or "") if s["gueltig"] else ""


def pruefen(exe: str, zeit: float | None = None, abdruck: str | None = None) -> dict | None:
    """None ohne Nachweis-Datei, sonst {gueltig, grund, version, bis, venv}. `zeit`: Zeitpunkt, für den die Frist
    gilt (Zeit des Alarms), sonst jetzt."""
    p = Path(str(exe or ""))
    datei = p.parent / DATEI_NAME
    try:
        if not datei.is_file():
            return None
    except OSError:
        return None
    aus = {"gueltig": False, "grund": "", "version": "", "bis": 0, "venv": False}
    try:
        from .herkunft import sha256_datei, signatur
        d, von_datei = _lesen(datei)
        soll = eigener_abdruck() if abdruck is None else abdruck
        if not soll:
            raise ValueError("Zertifikat dieser Wache nicht feststellbar")
        s = signatur(str(p))
        if von_datei != soll or not s["gueltig"] or s.get("abdruck") != soll:
            raise ValueError("anderes Zertifikat als das dieser NemiCLI")
        if d.get("ordner") != _normal(p.parent):
            raise ValueError("für einen anderen Ordner ausgestellt")
        von, bis = int(d["von"]), int(d["bis"])
        if not 0 < bis - von <= HOECHSTENS_S:
            raise ValueError("Frist unzulässig")
        version = str(d.get("version") or "")
        aus.update(version=version if _VERSION.fullmatch(version) else "", bis=bis)
        if not von - 300 <= (time.time() if zeit is None else zeit) <= bis:
            raise ValueError(f"nicht im Zeitraum (galt bis {_wann(bis)})")
        if not (ist := sha256_datei(str(p))) or d["exe"].get(p.name.lower()) != ist:
            raise ValueError("SHA-256 der exe weicht ab")
        if ordner_summe(p.parent) != d.get("ordner_sha256"):
            raise ValueError("Programmordner verändert")
        aus.update(gueltig=True, venv=(p.parent / "venv").exists())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        aus["grund"] = " ".join(str(exc).split())[:160] or type(exc).__name__
    return aus


def _wann(t: float) -> str:
    return time.strftime("%d.%m.%Y %H:%M", time.localtime(t))


def satz(b: dict) -> str:
    """Ein Satz ohne Text aus der Datei – nur geprüfte Werte."""
    if not b["gueltig"]:
        return f"Nachweis UNGÜLTIG: {b['grund']}"
    return (f"Bauprobe{' ' + b['version'] if b['version'] else ''}, signierter Nachweis gültig bis {_wann(b['bis'])} "
            "(Zertifikat, exe und Programmordner stimmen)"
            + (" – das venv daneben ist nicht mitgeprüft" if b["venv"] else ""))
