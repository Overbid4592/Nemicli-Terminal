"""ausweis.py - Woran die Wache Eigenes erkennt: Unterschrift und Anmeldung statt Name und Ort.

Der Schlüssel (32 zufällige Bytes) entsteht beim ersten Lauf im Schlüsselordner von NemiCLI (termin.ordner()),
den die Werkzeuge und Befehle der KI nicht erreichen. In den Datenordner wird er nie geschrieben.

- Unterschrift: HMAC-SHA256 über Zweck und Inhalt. Der Zweck gehört dazu, damit eine Unterschrift nicht an
  anderer Stelle gilt.
- Anmeldung: Jeder NemiCLI-Prozess trägt sich beim Start mit PID und Startzeit ein. Einträge beendeter Prozesse
  bleiben VERFALL_S liegen: Ereignisse werden oft erst nach dem Ende des Elternprozesses bewertet, und PID
  samt Startzeit kehrt nicht wieder.

Ohne lesbaren Schlüssel gilt nichts als unterschrieben; die Wache läuft weiter und meldet es einmal.
Grenze: Programme unter demselben Benutzerkonto können den Schlüsselordner lesen.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path

SCHLUESSEL_NAME = "wache_schluessel"
ANMELDUNG = "wache_anmeldung"
LAENGE = 32
FELD = "unterschrift"
VERFALL_S = 2 * 86400

_lock = threading.RLock()
_schluessel: dict[str, bytes] = {}
_gemeldet = False


def _ordner() -> Path:
    from .termin import ordner
    return ordner()


def _melden(text: str) -> None:
    global _gemeldet
    if _gemeldet:
        return
    _gemeldet = True
    try:
        import protokoll
        protokoll.schreibe("wache_schluessel", text, "error", veraendernd=False, wer="Wache")
    except Exception:
        pass


def schluessel() -> bytes | None:
    """Der Schlüssel, beim ersten Mal neu erzeugt. None: nicht lesbar oder beschädigt."""
    try:
        pfad = _ordner() / SCHLUESSEL_NAME
        with _lock:
            if (k := _schluessel.get(str(pfad))) is not None and pfad.exists():
                return k
            if not pfad.exists():
                pfad.parent.mkdir(parents=True, exist_ok=True)
                tmp = pfad.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
                tmp.write_bytes(secrets.token_bytes(LAENGE))
                try:
                    os.rename(tmp, pfad)               # unter Windows nie über einen vorhandenen Schlüssel
                except FileExistsError:                # ein anderer Prozess war schneller: seiner gilt
                    tmp.unlink(missing_ok=True)
            k = pfad.read_bytes()
            if len(k) != LAENGE:
                raise ValueError("unerwartete Länge")
            _schluessel[str(pfad)] = k
            return k
    except (OSError, ValueError, ImportError) as exc:
        _melden(f"Schlüssel der Wache nicht lesbar ({type(exc).__name__}) – Unterschriften gelten als nicht bestätigt")
        return None


def unterschrift(zweck: str, text: str) -> str:
    """Unterschrift über Zweck und Text, "" ohne Schlüssel."""
    k = schluessel()
    return hmac.new(k, f"{zweck}\0{text}".encode("utf-8"), hashlib.sha256).hexdigest() if k else ""


def gilt(zweck: str, text: str, wert) -> bool:
    soll = unterschrift(zweck, text)
    return bool(soll) and hmac.compare_digest(soll.encode(), str(wert or "").encode("utf-8", "replace"))


def _text(daten: dict) -> str:
    return json.dumps({k: v for k, v in daten.items() if k != FELD}, ensure_ascii=False, sort_keys=True)


def unterschreiben(zweck: str, daten: dict) -> dict:
    """Kopie von `daten` mit Unterschrift (ohne Schlüssel: ohne Unterschrift)."""
    neu = {k: v for k, v in daten.items() if k != FELD}
    u = unterschrift(zweck, _text(neu))
    return {**neu, FELD: u} if u else neu


def bestaetigt(zweck: str, daten) -> bool:
    return isinstance(daten, dict) and gilt(zweck, _text(daten), daten.get(FELD))


def lesen(pfad: Path) -> dict:
    try:
        d = json.loads(Path(pfad).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def schreiben(pfad: Path, zweck: str, daten: dict) -> None:
    """Unterschrieben und in einem Zug ersetzen."""
    pfad = Path(pfad)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_name(f"{pfad.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(unterschreiben(zweck, daten), ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, pfad)


# ---------------------------------------------------------------- Pause-Marken der Modelle

def _marken_zweck(pfad: Path) -> str:
    pfad = Path(pfad)
    return f"pause:{pfad.parent.name}/{pfad.name}"


def marke_setzen(pfad: Path) -> None:
    schreiben(pfad, _marken_zweck(pfad), {"zeit": time.time()})


def marke_gilt(pfad: Path) -> bool:
    return Path(pfad).exists() and bestaetigt(_marken_zweck(pfad), lesen(pfad))


# ---------------------------------------------------------------- Steuerdateien ohne gültige Unterschrift

def _steuerdateien() -> list[tuple[Path, str, str]]:
    """(Datei, Zweck, Beschreibung) aller vorhandenen Pause-Marken und Aufträge."""
    from . import MODELL_ORDNER, absolvierung
    raus = []
    if MODELL_ORDNER.is_dir():
        for p in sorted(MODELL_ORDNER.rglob("*.pause")):
            raus.append((p, _marken_zweck(p), f"Pause: {p.relative_to(MODELL_ORDNER).as_posix()} lernt nicht von selbst"))
    if absolvierung.ORDNER.is_dir():
        for p in sorted(absolvierung.ORDNER.glob("*.auftrag.json")):
            d = lesen(p)
            erlaubt = ", ".join(str(x) for x in d.get("erlaubt") or [])
            raus.append((p, absolvierung.zweck(p.name.removesuffix(".auftrag.json")),
                         f"Auftrag: {p.name.removesuffix('.auftrag.json')}"
                         + (" (beendet)" if d.get("aus") else "") + f", angelegt von {d.get('von') or 'unbekannt'}"
                         + (f", erlaubt: {erlaubt}" if erlaubt else "")))
    return raus


def unbestaetigte() -> list[str]:
    """Was die Wache nicht beachtet, weil die Unterschrift fehlt oder nicht passt."""
    return [text for p, zweck, text in _steuerdateien() if not bestaetigt(zweck, lesen(p))]


def bestaetigen() -> list[str]:
    """Alle unbestätigten Steuerdateien unterschreiben – nur auf ausdrückliche Bestätigung des Nutzers."""
    raus = []
    for p, zweck, text in _steuerdateien():
        d = lesen(p)
        if bestaetigt(zweck, d) or schluessel() is None:
            continue
        schreiben(p, zweck, d or {"zeit": p.stat().st_mtime})
        raus.append(text)
    return raus


# ---------------------------------------------------------------- Eigene Prozesse

def _eintrag(pid: int) -> dict:
    d = lesen(_ordner() / ANMELDUNG / f"{int(pid)}.json")
    return d if bestaetigt("prozess", d) and d.get("pid") == int(pid) else {}


def anmelden() -> bool:
    """Diesen Prozess als NemiCLI eintragen; verfallene Einträge aufräumen."""
    try:
        import sys

        import psutil
        pid = os.getpid()
        schreiben(_ordner() / ANMELDUNG / f"{pid}.json", "prozess",
                  {"pid": pid, "start": psutil.Process(pid).create_time(), "exe": sys.executable or ""})
        _aufraeumen()
        return True
    except Exception:
        return False


def _aufraeumen() -> None:
    import psutil
    grenze = time.time() - VERFALL_S
    for p in (_ordner() / ANMELDUNG).glob("*"):
        try:
            if p.stat().st_mtime < grenze and not (p.stem.isdigit() and psutil.pid_exists(int(p.stem))):
                p.unlink()
        except OSError:
            continue


def angemeldet(pid, start) -> bool:
    """Hat sich genau dieser Prozess (PID und Startzeit) als NemiCLI angemeldet?"""
    if not pid or not start:
        return False
    try:
        d = _eintrag(int(pid))
        return bool(d) and abs(float(d.get("start") or 0) - float(start)) < 0.5
    except (OSError, TypeError, ValueError):
        return False


def angemeldete_exe(pfad: str) -> bool:
    """Lief diese Datei zuletzt als angemeldetes NemiCLI (Test-Fassung an einem anderen Ort)?"""
    ziel = os.path.normcase(os.path.abspath(str(pfad or "")))
    try:
        return any(d and os.path.normcase(os.path.abspath(str(d.get("exe") or "."))) == ziel
                   for p in (_ordner() / ANMELDUNG).glob("*.json") if p.stem.isdigit()
                   for d in (_eintrag(int(p.stem)),))
    except OSError:
        return False
