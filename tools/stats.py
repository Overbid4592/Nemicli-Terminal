"""
stats.py - NemiCLI merkt sich, was du mit ihr machst (/statistik).

Sammelt über ALLE Sitzungen hinweg Nutzungs-Zahlen in learned/stats.json –
lokal, privat, wächst mit. KEINE Chat-Inhalte oder Prompts (die liegen ohnehin
vollständig in chats/); auch keine Bilddateien (die liegen in Bilder/). Hier
stehen nur Zahlen und Namen: wie oft welcher Befehl, welches Werkzeug (mit
Erfolg/Fehler), welches Modell, welche Persönlichkeit, welcher Modus, Tokens,
Kosten, gemalte Bilder, aktivste Stunde/Wochentag, Sitzungen und Gesamtzeit.

Robust: Jede Aufzeichnung ist in try/except gekapselt und darf den Chat NIE
stören. Gespeichert wird gedrosselt (höchstens alle paar Sekunden) plus einmal
am Sitzungsende. Mehrere Prozesse (Sitzungen, Wache) zählen in dieselbe Datei:
jeder addiert unter einer Dateisperre nur seinen eigenen Zuwachs.
"""

from __future__ import annotations

import copy
import json
import time
from datetime import datetime
from pathlib import Path

try:
    from paths import ROOT as _ROOT
except Exception:
    _ROOT = Path(__file__).resolve().parent.parent
_FILE = _ROOT / "learned" / "stats.json"

_SAVE_EVERY = 5.0            # Sekunden: nicht bei jedem Ereignis auf die Platte
SPERRE_WARTEN_S = 0.5        # belegt: die Zahlen bleiben im Speicher und kommen beim nächsten Mal dazu
SPERRE_WARTEN_ENDE_S = 3.0   # am Sitzungsende gibt es kein nächstes Mal
_data: dict | None = None
_basis: dict = {}            # Stand beim letzten Abgleich mit der Datei; _data minus _basis = eigener Zuwachs
_dirty = False
_last_save = 0.0
_session_start: float | None = None


# ---------------------------------------------------------------------------
# Laden / Speichern
# ---------------------------------------------------------------------------

def _fresh() -> dict:
    return {
        "version": 1,
        "first_seen": datetime.now().isoformat(timespec="seconds"),
        "last_seen": None,
        "sessions": 0,
        "total_seconds": 0.0,
        "messages": 0,              # Chat-Runden (Nutzer schickt etwas)
        "commands_total": 0,
        "tokens_in": 0,
        "tokens_out": 0,
        "cost": 0.0,
        "images": 0,
        "commands": {},             # "/model": 12
        "tools": {},                # "datei_lesen": {"ok": 40, "fail": 1, "unverified": 0}
        "models": {},               # ref: {"turns", "tokens_in", "tokens_out", "cost"}
        "personas": {},             # Name: turns
        "modes": {},                # "auto": turns
        "hours": [0] * 24,          # aktivste Tageszeit (nach Nachrichten)
        "weekdays": [0] * 7,        # Mo=0 … So=6
        "pages": {},                # Controllcenter je Monat: {"2026-12": {"system": 4}}
    }


def _ergaenzt(d: dict) -> dict:
    """Fehlende Felder aus einer älteren Version ergänzen."""
    for k, v in _fresh().items():
        d.setdefault(k, v)
    if len(d.get("hours", [])) != 24:
        d["hours"] = [0] * 24
    if len(d.get("weekdays", [])) != 7:
        d["weekdays"] = [0] * 7
    return d


def _plus_zuwachs(datei, neu, basis):
    """`datei` plus das, was seit `basis` in `neu` dazukam. Texte: der neue, wenn er sich geändert hat."""
    if isinstance(neu, dict):
        d, b = (x if isinstance(x, dict) else {} for x in (datei, basis))
        return {**d, **{k: _plus_zuwachs(d.get(k), v, b.get(k)) for k, v in neu.items()
                        if k in d or v != b.get(k)}}
    if isinstance(neu, list):
        d, b = (x if isinstance(x, list) and len(x) == len(neu) else [0] * len(neu) for x in (datei, basis))
        return [_plus_zuwachs(*x) for x in zip(d, neu, b)]
    if isinstance(neu, (int, float)):
        summe = (datei or 0) + neu - (basis or 0)
        return round(summe, 6) if isinstance(summe, float) else summe
    return datei if neu == basis else neu


def _load() -> dict:
    global _data, _basis
    if _data is not None:
        return _data
    try:
        from atomar import json_lesen
        try:
            _data = json_lesen(_FILE, None, dict) or _fresh()       # kaputte Datei liegt danach beiseite
        except OSError:
            _data = _fresh()            # gerade gesperrt: ab null zählen, flush() rechnet nur den Zuwachs dazu
        _ergaenzt(_data)
    except Exception:
        _data = _fresh()
    _basis = copy.deepcopy(_data)
    return _data


def _touch(force: bool = False) -> None:
    global _dirty, _last_save
    _dirty = True
    now = time.monotonic()
    if force or now - _last_save >= _SAVE_EVERY:
        flush()


def _schreiben(d: dict) -> None:
    global _data, _basis, _dirty
    from atomar import text_schreiben
    text_schreiben(_FILE, json.dumps(d, ensure_ascii=False, indent=2))
    _data, _basis, _dirty = d, copy.deepcopy(d), False


def _sperre(warten_s: float):
    from atomar import dateisperre
    _FILE.parent.mkdir(parents=True, exist_ok=True)
    return dateisperre(_FILE.with_name(_FILE.name + ".lock"), warten_s)


def flush(warten_s: float = SPERRE_WARTEN_S) -> None:
    """Eigenen Zuwachs jetzt in die Datei übernehmen."""
    global _last_save
    if _data is None or not _dirty:
        return
    try:
        _last_save = time.monotonic()                     # auch nach einem Fehlschlag erst im nächsten Takt wieder
        with _sperre(warten_s) as gesperrt:
            if not gesperrt:
                return
            from atomar import json_lesen
            datei = json_lesen(_FILE, None, dict)
            # Fehlt die Datei oder war sie kaputt: der eigene Stand ist der vollständigste
            _schreiben(_plus_zuwachs(_ergaenzt(datei), _data, _basis) if datei else _data)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Aufzeichnen  (jede Funktion darf niemals werfen)
# ---------------------------------------------------------------------------

def start_session(model: str | None = None) -> None:
    global _session_start
    try:
        d = _load()
        d["sessions"] += 1
        _session_start = time.monotonic()
        _touch(force=True)
    except Exception:
        pass


def end_session() -> None:
    global _session_start
    try:
        d = _load()
        if _session_start is not None:
            d["total_seconds"] = round(d.get("total_seconds", 0.0)
                                       + (time.monotonic() - _session_start), 1)
            _session_start = None
        d["last_seen"] = datetime.now().isoformat(timespec="seconds")
        _touch()
        flush(SPERRE_WARTEN_ENDE_S)
    except Exception:
        pass


def record_command(cmd: str) -> None:
    try:
        d = _load()
        d["commands_total"] += 1
        d["commands"][cmd] = d["commands"].get(cmd, 0) + 1
        _touch()
    except Exception:
        pass


def record_page(seite: str) -> None:
    """Eine Seite des Controllcenters, die der Nutzer selbst geöffnet hat."""
    try:
        monat = _load()["pages"].setdefault(datetime.now().strftime("%Y-%m"), {})
        monat[seite] = monat.get(seite, 0) + 1
        _touch()
    except Exception:
        pass


def page_counts() -> dict[str, float]:
    """Nutzung je Seite: dieser Monat ganz, der vorige halb – alte Gewohnheiten verblassen."""
    try:
        jetzt = datetime.now()
        vorher = f"{jetzt.year - (jetzt.month == 1)}-{(jetzt.month - 2) % 12 + 1:02d}"
        raus: dict[str, float] = {}
        for monat, gewicht in ((jetzt.strftime("%Y-%m"), 1.0), (vorher, 0.5)):
            for seite, n in (_load()["pages"].get(monat) or {}).items():
                raus[seite] = raus.get(seite, 0.0) + n * gewicht
        return raus
    except Exception:
        return {}


def record_turn(model: str | None, persona: str | None, mode: str | None,
                tokens_in: int, tokens_out: int, cost: float) -> None:
    """Eine abgeschlossene Chat-Runde (Nutzer → Antwort)."""
    try:
        d = _load()
        d["messages"] += 1
        d["tokens_in"] += max(0, int(tokens_in or 0))
        d["tokens_out"] += max(0, int(tokens_out or 0))
        d["cost"] = round(d.get("cost", 0.0) + max(0.0, float(cost or 0.0)), 6)
        now = datetime.now()
        d["hours"][now.hour] += 1
        d["weekdays"][now.weekday()] += 1
        if model:
            m = d["models"].setdefault(model, {"turns": 0, "tokens_in": 0,
                                               "tokens_out": 0, "cost": 0.0})
            m["turns"] += 1
            m["tokens_in"] += max(0, int(tokens_in or 0))
            m["tokens_out"] += max(0, int(tokens_out or 0))
            m["cost"] = round(m["cost"] + max(0.0, float(cost or 0.0)), 6)
        if persona:
            d["personas"][persona] = d["personas"].get(persona, 0) + 1
        if mode:
            d["modes"][mode] = d["modes"].get(mode, 0) + 1
        _touch()
    except Exception:
        pass


def record_tools(records: list) -> None:
    """Die Werkzeug-Bilanz einer Runde übernehmen (records aus dem Aktions-Loop)."""
    try:
        d = _load()
        for r in records or []:
            tool = r.get("tool")
            if not tool:
                continue
            status = r.get("status", "unverified")
            bucket = "ok" if status == "success" else (
                "fail" if status == "failed" else "unverified")
            slot = d["tools"].setdefault(tool, {"ok": 0, "fail": 0, "unverified": 0})
            slot[bucket] = slot.get(bucket, 0) + 1
            if tool == "bild_malen" and status == "success":
                d["images"] += 1
        _touch()
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Bericht  (/statistik)
# ---------------------------------------------------------------------------

def report() -> dict:
    """Aufbereitete Zahlen für die Anzeige."""
    flush()                                               # Zahlen anderer Prozesse mitnehmen
    d = _load()
    return {
        "first_seen": d.get("first_seen"),
        "last_seen": d.get("last_seen"),
        "sessions": d.get("sessions", 0),
        "total_seconds": d.get("total_seconds", 0.0),
        "messages": d.get("messages", 0),
        "commands_total": d.get("commands_total", 0),
        "tokens_in": d.get("tokens_in", 0),
        "tokens_out": d.get("tokens_out", 0),
        "cost": d.get("cost", 0.0),
        "images": d.get("images", 0),
        "top_commands": _top(d.get("commands", {}), 8),
        "top_tools": _tools_ranked(d.get("tools", {}), 10),
        "top_models": _models_ranked(d.get("models", {})),
        "top_personas": _top(d.get("personas", {}), 6),
        "modes": d.get("modes", {}),
        "hours": d.get("hours", [0] * 24),
        "weekdays": d.get("weekdays", [0] * 7),
        "file": str(_FILE),
    }


def _top(counter: dict, n: int) -> list[tuple[str, int]]:
    return sorted(counter.items(), key=lambda kv: kv[1], reverse=True)[:n]


def _tools_ranked(tools: dict, n: int) -> list[tuple[str, int, int, int]]:
    rows = []
    for name, slot in tools.items():
        ok, fail, unv = slot.get("ok", 0), slot.get("fail", 0), slot.get("unverified", 0)
        rows.append((name, ok + fail + unv, ok, fail))
    return sorted(rows, key=lambda r: r[1], reverse=True)[:n]


def _models_ranked(models: dict) -> list[tuple[str, int, int, float]]:
    rows = [(name, m.get("turns", 0), m.get("tokens_out", 0), m.get("cost", 0.0))
            for name, m in models.items()]
    return sorted(rows, key=lambda r: r[1], reverse=True)


def reset() -> None:
    """Alles auf null (für /statistik reset)."""
    global _data, _basis
    _data = _fresh()
    _basis = copy.deepcopy(_data)
    try:
        with _sperre(SPERRE_WARTEN_ENDE_S):               # auch ohne Sperre: der Nutzer hat es verlangt
            _schreiben(_data)
    except Exception:
        pass
