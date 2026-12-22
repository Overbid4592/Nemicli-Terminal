"""neuigkeiten.py – nach einem Update erfährt jede Persönlichkeit, was NemiCLI jetzt neu kann.

Quelle ist die CHANGELOG.md (liegt der exe bei, paths.ASSETS): je Version die Überschrift
„### 11.39 – Datum: Titel“ und die fetten Anfänge ihrer Punkte. Welche Versionen eine Persönlichkeit
kennt, steht in der Config (`neuigkeiten_gesehen`, je Persönlichkeitskennung).
Beim ersten Mal gibt es nur die letzten ERSTE_VERSIONEN Versionen, nicht die ganze Geschichte.
Die Notiz hängt einmal an der nächsten Nutzer-Nachricht (wie lernschleife.hinweise_abholen).
"""
from __future__ import annotations

import hashlib
import re
import threading
from pathlib import Path

ERSTE_VERSIONEN = 3              # erster Kontakt: so viele Versionen
MAX_IN_NOTIZ = 12
_ALT_BEKANNT = (11, 33)          # älterer Config-Stand ohne Versionsnummern: bis hier gilt alles als bekannt
_VERSION = re.compile(r"^### (\d+\.\d+) – [\d.]+(?:: (.+))?$")
_AUSLASSEN = re.compile(r"(?i)nachbesserung")
_TITEL = re.compile(r"^- \*\*(.+?)\*\*")

_cache: dict = {"pfad": None, "mtime": None, "eintraege": []}
_lock = threading.Lock()


def _changelog() -> Path:
    import paths
    return Path(paths.ASSETS) / "CHANGELOG.md"


def _kennung(titel: str) -> str:
    return hashlib.sha256(titel.encode("utf-8")).hexdigest()[:12]


def zerlegen(text: str) -> list[tuple[str, str, list[str]]]:
    """CHANGELOG → [(Version, Titel, Punkte)] in der Reihenfolge der Datei (neueste zuerst)."""
    versionen: list[tuple[str, str, list[str]]] = []
    for zeile in text.splitlines():
        if m := _VERSION.match(zeile):
            versionen.append((m.group(1), (m.group(2) or "").strip(), []))
            continue
        if not versionen or not (m := _TITEL.match(zeile)):
            continue
        punkt = m.group(1).replace("`", "").strip().rstrip(".:").strip()
        if punkt and not _AUSLASSEN.search(punkt):
            versionen[-1][2].append(punkt)
    return versionen


def _bekannt(version: tuple[str, str, list[str]], gesehen: set[str]) -> bool:
    nummer, _titel, punkte = version
    if nummer in gesehen:
        return True
    if any("." in g for g in gesehen):
        return False
    # Stand aus der Zeit vor den Versionsnummern: Kennungen der damaligen Überschriften
    if tuple(map(int, nummer.split("."))) <= _ALT_BEKANNT:
        return True
    return any(_kennung(t) in gesehen for t in (f"✨ Version {nummer}", *punkte))


def eintraege() -> list[tuple[str, str, list[str]]]:
    """Versionen der aktuellen CHANGELOG (gelesen nur, wenn sie sich geändert hat)."""
    pfad = _changelog()
    try:
        mtime = pfad.stat().st_mtime
    except OSError:
        return []
    with _lock:
        if _cache["pfad"] != pfad or _cache["mtime"] != mtime:
            try:
                _cache["eintraege"] = zerlegen(pfad.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                _cache["eintraege"] = []
            _cache["pfad"], _cache["mtime"] = pfad, mtime
        return list(_cache["eintraege"])


def _zeile(version: tuple[str, str, list[str]]) -> str:
    nummer, titel, punkte = version
    return f"- {nummer} " + ": ".join(t for t in (titel, " · ".join(punkte)) if t)


def hinweis(wer: str) -> str:
    """Notiz mit dem, was `wer` noch nicht kennt ('' wenn nichts) – danach gilt es als bekannt."""
    import config
    alle = eintraege()
    if not alle or not wer:
        return ""
    gesehen_alle = dict(config.load().get("neuigkeiten_gesehen") or {})
    gesehen = gesehen_alle.get(wer)
    jetzt = [nummer for nummer, _titel, _punkte in alle]
    if gesehen is not None and set(jetzt) <= set(gesehen):
        return ""                                      # nichts Neues – Config bleibt unberührt
    if gesehen is None:
        neu = alle[:ERSTE_VERSIONEN]
    else:
        neu = [v for v in alle if not _bekannt(v, set(gesehen))]
    gesehen_alle[wer] = jetzt
    config.update(neuigkeiten_gesehen=gesehen_alle)
    if not neu:
        return ""
    import lernschleife
    liste = "\n".join(_zeile(v) for v in neu[:MAX_IN_NOTIZ])
    mehr = f"\n- … und {len(neu) - MAX_IN_NOTIZ} weitere Versionen" if len(neu) > MAX_IN_NOTIZ else ""
    return (lernschleife.HINWEIS_MARKE + "NemiCLI wurde aktualisiert. Neu seit deinem letzten Stand:\n"
            + liste + mehr + "\nDas kannst du jetzt. Erwähne es, wenn es passt oder der Nutzer fragt; "
            "jederzeit nachlesen, was neu ist und wie es geht: anleitung_lesen mit thema \"neu\".")


def vergessen(wer: str) -> None:
    """Persönlichkeit gelöscht: ihr Stand verfällt (eine neue gleichnamige startet frisch)."""
    import config
    gesehen_alle = dict(config.load().get("neuigkeiten_gesehen") or {})
    if gesehen_alle.pop(wer, None) is not None:
        config.update(neuigkeiten_gesehen=gesehen_alle)
