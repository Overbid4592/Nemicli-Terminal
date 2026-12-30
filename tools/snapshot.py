"""
snapshot.py - Sicherung vor jeder Änderung: der Papierkorb von NemiCLI.

Vor jeder verändernden Datei-Aktion landet der alte Stand
in `Papierkorb/` (im Daten-Ordner, neben chats/ und learned/):

  loeschen          Datei/Ordner wird NICHT gelöscht, sondern in den Papierkorb
                    verschoben (schnell, auch bei großen Ordnern).
  datei_schreiben   Gab es die Datei schon: Kopie vom alten Inhalt.
  datei_bearbeiten  Kopie vom alten Inhalt.
  verschieben       Wird am Ziel etwas überschrieben: Kopie davon. Die Quelle
                    selbst ist nicht weg – sie liegt am neuen Ort.

Jeder Eintrag steht in `Papierkorb/_index.jsonl` (eine JSON-Zeile pro
Sicherung: Zeit, Werkzeug, Original, Kopie). `/undo` zeigt die letzten und
stellt auf Wunsch wieder her. Nach AUFBEWAHRUNG_TAGE räumt sich der Papierkorb
beim Start selbst auf.

Grenzen: Einzeldateien über MAX_KOPIE_BYTES werden nicht kopiert (das Ergebnis
sagt es dann deutlich – "kein Undo möglich"). Was schon im Papierkorb liegt,
wird beim Löschen wirklich gelöscht, sonst dreht es sich im Kreis.
"""

from __future__ import annotations

import json
import os
import shutil
import stat
import time
from datetime import datetime
from pathlib import Path

try:                                     # exe-Modus: Daten liegen neben der exe
    from paths import ROOT as _ROOT
except Exception:                        # Selbsttest ohne Bootstrap
    _ROOT = Path(__file__).resolve().parent.parent

ORDNER = _ROOT / "Papierkorb"
INDEX_NAME = "_index.jsonl"
MAX_KOPIE_BYTES = 200 * 1024 * 1024      # größere Einzeldateien: kein Snapshot
AUFBEWAHRUNG_TAGE = 30


def _index() -> Path:
    return ORDNER / INDEX_NAME


def im_papierkorb(pfad: str | Path) -> bool:
    try:
        Path(pfad).resolve().relative_to(ORDNER.resolve())
        return True
    except (ValueError, OSError):
        return False


def _zielname(original: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    ziel = ORDNER / f"{stamp}_{original.name}"
    n = 1
    while ziel.exists():                 # zwei Sicherungen in derselben Sekunde
        ziel = ORDNER / f"{stamp}_{n}_{original.name}"
        n += 1
    return ziel


def _eintragen(eintrag: dict) -> bool:
    """False, wenn der Index nicht schreibbar ist – /undo kennt die Sicherung dann nicht."""
    try:
        with open(_index(), "a", encoding="utf-8") as f:
            f.write(json.dumps(eintrag, ensure_ascii=False) + "\n")
        return True
    except (OSError, UnicodeError):
        return False


def _eintrag(original: Path, kopie: Path, werkzeug: str, art: str, ziel: str) -> bool:
    try:                                 # Kopie und Umbenennung behalten die alte Änderungszeit –
        os.utime(kopie, None)            # aufraeumen() soll ab HEUTE zählen
    except OSError:
        pass
    return _eintragen({"zeit": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "werkzeug": werkzeug,
                       "original": ziel, "kopie": str(kopie), "art": art, "ordner": kopie.is_dir()})


def _wegwerfen(pfad: Path) -> None:
    """Entfernt so viel wie möglich; schreibgeschützte Einträge werden dafür freigegeben."""
    def frei(fn, p, _fehler):
        try:
            os.chmod(p, stat.S_IWRITE)
            fn(p)
        except OSError:
            pass                         # geöffnet: bleibt liegen, der Aufrufer sieht es am Pfad
    if pfad.is_dir():
        shutil.rmtree(pfad, onexc=frei)
        return
    try:
        pfad.unlink(missing_ok=True)
    except OSError:
        frei(os.unlink, pfad, None)


def _in_den_papierkorb(original: Path, kopie: Path, werkzeug: str) -> str | None:
    """Umbenennen, sonst (anderes Laufwerk, Datei darin geöffnet) vollständig kopieren, eintragen und erst dann
    entfernen. None: das Original ist unverändert. Bleibt von einem Ordner etwas liegen, ist die Kopie trotzdem
    vollständig – ob noch etwas da ist, sieht der Aufrufer am Original."""
    if original.resolve() in ORDNER.resolve().parents:
        return None                      # enthält den Papierkorb selbst
    verknuepfung = original.is_symlink() or original.is_junction()
    ziel = str(original.parent.resolve() / original.name if verknuepfung else original.resolve())
    try:
        os.rename(original, kopie)
    except OSError:
        if verknuepfung:
            return None                  # kopiert würde das Ziel der Verknüpfung, nicht sie selbst
    else:
        if _eintrag(original, kopie, werkzeug, "verschoben", ziel):
            return str(kopie)
        os.rename(kopie, original)       # ohne Eintrag fände /undo die Sicherung nicht
        return None
    try:
        if original.is_dir():
            shutil.copytree(original, kopie, symlinks=True)
        else:
            shutil.copy2(original, kopie)
    except (OSError, shutil.Error):
        _wegwerfen(kopie)                # unvollständige Kopie
        return None
    if not _eintrag(original, kopie, werkzeug, "verschoben", ziel):
        _wegwerfen(kopie)
        return None
    war_ordner = original.is_dir()
    _wegwerfen(original)
    if not war_ordner and original.exists():
        _wegwerfen(kopie)
        return None
    return str(kopie)


def sichern(pfad: str | Path, werkzeug: str, *, verschieben: bool = False) -> str | None:
    """Sichert `pfad` in den Papierkorb. Gibt den Pfad der Kopie zurück –
    oder None, wenn es nichts zu sichern gab (Pfad fehlt) bzw. nicht ging.

    verschieben=True: das Original wandert in den Papierkorb (für loeschen),
    sonst wird kopiert (für Überschreiben/Bearbeiten). Ist in einem Ordner etwas geöffnet, kann ein Rest
    davon liegen bleiben; die Sicherung ist dann vollständig.
    Fehler werden nie zur Aktion durchgereicht – der Aufrufer prüft None."""
    original = Path(pfad)
    if not original.exists() or im_papierkorb(original):
        return None
    try:
        ORDNER.mkdir(parents=True, exist_ok=True)
        if original.is_file() and not verschieben \
                and original.stat().st_size > MAX_KOPIE_BYTES:
            return None
        kopie = _zielname(original)
        if verschieben:
            return _in_den_papierkorb(original, kopie, werkzeug)
        try:
            if original.is_dir():
                shutil.copytree(original, kopie)
            else:
                shutil.copy2(original, kopie)
        except (OSError, shutil.Error):
            _wegwerfen(kopie)            # halbe Kopie (Speicher voll) nicht liegen lassen
            return None
        return str(kopie) if _eintrag(original, kopie, werkzeug, "kopiert", str(original.resolve())) else None
    except (OSError, shutil.Error):
        return None


def letzte(n: int = 10) -> list[dict]:
    """Die letzten n Sicherungen, neueste zuerst – nur die, deren Kopie noch da ist."""
    try:
        zeilen = _index().read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for z in reversed(zeilen):
        try:
            e = json.loads(z)
        except json.JSONDecodeError:
            continue
        if Path(e.get("kopie", "")).exists():
            out.append(e)
        if len(out) >= n:
            break
    return out


def _netzpfad_grund(pfad: str) -> str | None:
    """actions.pfad_vorpruefen: Freigabe eines anderen Rechners oder Gerätepfad – vor jedem Dateizugriff."""
    try:
        import actions
    except ImportError:
        s = pfad.strip().replace("/", "\\")
        return "Netzwerkpfad – nichts zurückgeholt." if s.startswith(("\\\\", "\\??\\")) else None
    return actions.pfad_vorpruefen(pfad)


def wiederherstellen(eintrag: dict) -> str:
    """Bringt eine Sicherung an ihren Ursprungsort zurück. Liegt dort inzwischen
    wieder etwas, wird DAS vorher gesichert – ein Undo darf nichts vernichten."""
    kopie = Path(eintrag["kopie"])
    original = Path(eintrag["original"])
    # Der Index ist eine Datei: zurück kommt nur, was wirklich im Papierkorb liegt, und nie auf eine Freigabe.
    if (grund := _netzpfad_grund(str(kopie)) or _netzpfad_grund(str(original))):
        raise OSError(grund)
    if not im_papierkorb(kopie) or kopie.name == INDEX_NAME or kopie.resolve() == ORDNER.resolve():
        raise OSError(f"Die Sicherung liegt nicht im Papierkorb: {kopie} – nichts zurückgeholt.")
    if not kopie.exists():
        raise FileNotFoundError(f"Die Sicherung fehlt: {kopie}")
    if original.exists():
        if sichern(original, "undo") is None:
            raise OSError(f"Der jetzige Stand von {original} ließ sich nicht sichern – nichts zurückgeholt.")
        if original.exists():            # sichern() kopiert bei Dateien nur
            if original.is_dir():
                shutil.rmtree(original)
            else:
                original.unlink()
    original.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(kopie), str(original))
    try:                                 # zurückgenommener Code zählt in der Coding-Sammlung nicht mehr
        import codesammlung
        codesammlung.verwerfen(original, eintrag.get("zeit", ""), str(kopie))
    except Exception:
        pass
    return str(original)


def aufraeumen(tage: int = AUFBEWAHRUNG_TAGE) -> int:
    """Sicherungen älter als `tage` löschen. Gibt die Anzahl zurück."""
    if not ORDNER.is_dir():
        return 0
    grenze = time.time() - tage * 86400
    weg = 0
    for p in ORDNER.iterdir():
        if p.name == INDEX_NAME:
            continue
        try:
            if p.stat().st_mtime < grenze:
                shutil.rmtree(p) if p.is_dir() else p.unlink()
                weg += 1
        except OSError:
            pass
    if weg:                              # Index auf die noch vorhandenen Kopien eindampfen
        rest = [json.dumps(e, ensure_ascii=False) for e in reversed(letzte(10_000))]
        try:
            _index_schreiben(rest)
        except OSError:
            pass
    return weg


def _index_schreiben(zeilen: list[str]) -> None:
    from atomar import text_schreiben    # ein halber Index hieße: /undo findet Sicherungen nicht mehr
    text_schreiben(_index(), "\n".join(zeilen) + ("\n" if zeilen else ""))


def entfernen_aus(ordner) -> int:
    """Sicherungen, deren Original in einem der `ordner` lag, endgültig löschen (z. B. beim Leeren des
    Gedächtnisses: frühere Fassungen der Details-Dateien). Gibt die Anzahl zurück."""
    try:
        wurzeln = [Path(o).resolve() for o in ordner]
        zeilen = _index().read_text(encoding="utf-8").splitlines()
    except OSError:
        return 0
    rest, weg = [], 0
    for z in zeilen:
        try:
            e = json.loads(z)
            original = Path(e.get("original", "")).resolve()
        except (json.JSONDecodeError, OSError, ValueError):
            rest.append(z)
            continue
        if not any(original == w or w in original.parents for w in wurzeln):
            rest.append(z)
            continue
        kopie = Path(e.get("kopie", ""))
        if im_papierkorb(kopie) and kopie.name != INDEX_NAME and kopie.resolve() != ORDNER.resolve():
            try:
                shutil.rmtree(kopie) if kopie.is_dir() else kopie.unlink(missing_ok=True)
                weg += 1
            except OSError:
                rest.append(z)
                continue
    if weg:
        try:
            _index_schreiben(rest)
        except OSError:
            pass
    return weg


def groesse() -> int:
    """Belegter Platz in Bytes."""
    total = 0
    if ORDNER.is_dir():
        for root, _dirs, files in os.walk(ORDNER):
            for f in files:
                try:
                    total += (Path(root) / f).stat().st_size
                except OSError:
                    pass
    return total
