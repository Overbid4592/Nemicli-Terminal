"""zeitreise.py – 🕰 Zeitleiste einer Datei: alle Stände aus Papierkorb und Backups, Vergleich, Zurückholen als Kopie.

Quellen, die es schon gibt: der Papierkorb (snapshot – alter Stand vor jedem Schreiben, Bearbeiten, Löschen der KI)
und die Backups (backup – Zips mit „Daten/…“, „Programm/…“ oder „NemiCLI/…“ je nach Ordnerlage; ein Nachtrag
enthält nur, was sich geändert hatte). `staende` sammelt daraus alle Fassungen einer Datei, gleiche Inhalte nur
einmal (SHA-256). `vergleich` zeigt die Änderung zum heutigen Stand (Textdateien als Diff), `holen` legt den alten
Stand als Kopie neben die Datei – überschrieben oder gelöscht wird nie etwas.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import time
import zipfile
from pathlib import Path

DIFF_ZEILEN = 160
TEXT_MAX = 2 << 20                 # größere Dateien werden nur nach Größe und Prüfsumme verglichen


def _norm(p) -> str:
    return os.path.normcase(os.path.abspath(str(p)))


def _archivnamen(pfad: Path) -> list[str]:
    """Wie die Datei in einem Backup heißen kann (backup.sammeln: Daten/, Programm/, NemiCLI/)."""
    import paths
    raus = []
    for wurzel, praefixe in ((paths.DATEN, ("Daten", "NemiCLI")), (paths.INSTALL, ("Programm", "NemiCLI"))):
        try:
            rel = Path(os.path.abspath(pfad)).relative_to(Path(os.path.abspath(wurzel)))
        except ValueError:
            continue
        raus += [f"{p}/{rel.as_posix()}" for p in praefixe]
    return list(dict.fromkeys(raus))


def _papierkorb(pfad: Path) -> list[dict]:
    import snapshot
    try:
        zeilen = snapshot._index().read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    ziel = _norm(pfad)
    raus = []
    for z in zeilen:
        try:
            e = json.loads(z)
        except ValueError:
            continue
        kopie = Path(e.get("kopie", ""))
        if e.get("ordner") or _norm(e.get("original", "")) != ziel or not kopie.is_file():
            continue
        try:
            ts = time.mktime(time.strptime(e["zeit"], "%Y-%m-%d %H:%M:%S"))
        except (KeyError, ValueError):
            ts = kopie.stat().st_mtime
        raus.append({"quelle": "papierkorb", "ts": ts, "herkunft": f"Papierkorb (vor {e.get('werkzeug', '?')})",
                     "groesse": kopie.stat().st_size, "ref": str(kopie)})
    return raus


def _backups(pfad: Path) -> list[dict]:
    import backup
    namen = _archivnamen(pfad)
    if not namen:
        return []
    raus = []
    for b in backup.liste():
        zip_pfad = backup.ordner() / b["name"]
        try:
            with zipfile.ZipFile(zip_pfad) as zf:
                vorhanden = set(zf.namelist())
                for n in namen:
                    if n in vorhanden:
                        info = zf.getinfo(n)
                        ts = time.mktime((*info.date_time, 0, 0, -1))
                        raus.append({"quelle": "backup", "ts": ts, "herkunft": f"Backup {b['name']}",
                                     "groesse": info.file_size, "ref": f"{b['name']}|{n}"})
                        break
        except (OSError, zipfile.BadZipFile):
            continue
    return raus


def lesen(stand: dict) -> bytes:
    if stand["quelle"] == "papierkorb":
        return Path(stand["ref"]).read_bytes()
    import backup
    name, innen = stand["ref"].split("|", 1)
    if Path(name).name != name:
        raise ValueError("ungültiger Backup-Name")
    with zipfile.ZipFile(backup.ordner() / name) as zf:
        return zf.read(innen)


def staende(pfad) -> list[dict]:
    """Alle Fassungen einer Datei, neueste zuerst; gleicher Inhalt nur einmal (der älteste Fund bleibt stehen,
    damit „seit wann“ stimmt). Jede Fassung mit Nummer, Zeit, Herkunft, Größe und SHA-256."""
    p = Path(str(pfad).strip().strip('"'))
    alle = sorted(_papierkorb(p) + _backups(p), key=lambda s: s["ts"])
    gesehen: dict[str, dict] = {}
    for s in alle:
        try:
            s["sha256"] = hashlib.sha256(lesen(s)).hexdigest()
        except Exception:
            continue
        gesehen.setdefault(s["sha256"], s)
    raus = sorted(gesehen.values(), key=lambda s: s["ts"], reverse=True)
    heute = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else ""
    for i, s in enumerate(raus, 1):
        s["nr"] = i
        s["zeit"] = time.strftime("%d.%m.%Y %H:%M", time.localtime(s["ts"]))
        s["wie_heute"] = s["sha256"] == heute
    return raus


def _als_text(daten: bytes) -> str | None:
    if len(daten) > TEXT_MAX or b"\x00" in daten[:8192]:
        return None
    for kodierung in ("utf-8", "cp1252"):
        try:
            return daten.decode(kodierung)
        except UnicodeDecodeError:
            continue
    return None


def vergleich(pfad, stand: dict) -> str:
    """Was sich vom alten Stand bis heute geändert hat (- alt, + heute)."""
    p = Path(str(pfad).strip().strip('"'))
    alt = lesen(stand)
    neu = p.read_bytes() if p.is_file() else b""
    if alt == neu:
        return "Gleich wie heute – nichts geändert."
    a, b = _als_text(alt), _als_text(neu)
    if a is None or b is None:
        return (f"Keine Textdatei: damals {len(alt):,} Bytes, heute {len(neu):,} Bytes"
                + ("" if p.is_file() else " (die Datei gibt es heute nicht mehr)") + ".").replace(",", ".")
    zeilen = list(difflib.unified_diff(a.splitlines(), b.splitlines(), f"Stand {stand['zeit']}", "heute",
                                       lineterm="", n=2))
    if len(zeilen) > DIFF_ZEILEN:
        rest = len(zeilen) - DIFF_ZEILEN
        zeilen = zeilen[:DIFF_ZEILEN] + [f"… und {rest} Zeilen mehr"]
    return "\n".join(zeilen)


def holen(pfad, stand: dict) -> Path:
    """Den alten Stand als Kopie neben die Datei legen: „name (Stand 12.12.2026 14-00).ext“ – nie überschreiben."""
    p = Path(str(pfad).strip().strip('"'))
    marke = stand["zeit"].replace(":", "-")
    ziel = p.with_name(f"{p.stem} (Stand {marke}){p.suffix}")
    n = 2
    while ziel.exists():
        ziel = p.with_name(f"{p.stem} (Stand {marke}) {n}{p.suffix}")
        n += 1
    ziel.parent.mkdir(parents=True, exist_ok=True)
    with open(ziel, "xb") as f:                     # „x“: eine inzwischen entstandene Datei bleibt unberührt
        f.write(lesen(stand))
    return ziel


def text(pfad, liste: list[dict]) -> str:
    if not liste:
        return (f"Zu {pfad} gibt es keinen älteren Stand – weder im Papierkorb noch in einem Backup.\n"
                "Ein Backup legst du mit /backup an; den Papierkorb füllt NemiCLI, bevor die KI etwas ändert.")
    zeilen = [f"🕰 {pfad}"]
    for s in liste:
        zeilen.append(f"{s['nr']:>2}. {s['zeit']} · {s['herkunft']} · {s['groesse']:,} Bytes".replace(",", ".")
                      + (" · = heute" if s["wie_heute"] else ""))
    zeilen.append("Vergleich: /backup datei <pfad> vergleich <nr> · zurückholen als Kopie: /backup datei <pfad> "
                  "holen <nr>")
    return "\n".join(zeilen)
