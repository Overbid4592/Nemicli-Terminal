"""treiberliste.py - Laufende Treiber gegen bekannte Prüfsummen halten.

Zwei mitgelieferte Listen (daten/treiber_*.txt) aus dem Projekt LOLDrivers (Apache 2.0, siehe
daten/LIZENZ_LOLDrivers.txt): SHA-256 bösartiger Treiber und SHA-256 echter Treiber mit Sicherheitslücke.
Übernommen sind nur die Prüfsummen, sortiert – keine Treiber, keine Erkennungsregeln.

Nur Abgleich und Meldung: Die Wache sperrt, löscht und lädt hier nichts. Eine Liste, die nicht zu ihrer
festgehaltenen Prüfsumme passt, gilt als unbrauchbar (LISTEN).
"""

from __future__ import annotations

import hashlib
import threading
import time
from pathlib import Path

DATEN = Path(__file__).resolve().parent / "daten"
QUELLE = "LOLDrivers"
STAND = "18.12.2026"
COMMIT = "59c904e1c3f7b6cc4bc600e96950f980a91bd8c5"

BOESARTIG, LUECKE = "treiber_boesartig", "treiber_luecke"      # zugleich Schlüssel in systemstand.PUNKTE
LISTEN = {
    BOESARTIG: ("treiber_boesartig.txt", "d64991526a7ac497970a0d9c23cdcfc9a1a6a81df11247926d86061fdee933ec"),
    LUECKE: ("treiber_luecken.txt", "2ae7b96aca8ac285afd889640b2589060c3924d1763bcd67c774bbc475f4d42a"),
}

NOCHMAL_NACH_S = 1.0

_lock = threading.Lock()
_geladen: dict[str, frozenset[str]] | None = None


def laden() -> dict[str, frozenset[str]]:
    """{Art: Prüfsummen}. ValueError oder OSError, wenn eine Liste fehlt oder verändert ist."""
    global _geladen
    with _lock:
        if _geladen is None:
            neu = {}
            for art, (name, soll) in LISTEN.items():
                roh = (DATEN / name).read_bytes().replace(b"\r\n", b"\n")
                if hashlib.sha256(roh).hexdigest() != soll:
                    raise ValueError(f"{name} passt nicht zu ihrer Prüfsumme")
                neu[art] = frozenset(roh.decode("ascii").split())
            _geladen = neu
        return _geladen


def art_von(sha256: str) -> str:
    """BOESARTIG, LUECKE oder "" (steht auf keiner Liste)."""
    sha = str(sha256 or "").lower()
    return next((art for art, summen in laden().items() if sha in summen), "")


def abgleichen(eintraege: list[dict]) -> list[str]:
    """Setzt `liste` und `sha256` an den Treibern des Systemstands. Rückgabe: Hinweise auf Lücken im Abgleich."""
    from .herkunft import sha256_datei
    treiber = [e for e in eintraege if e.get("art") == "treiber" and e.get("pfad")]
    if not treiber:
        return []
    try:
        laden()
    except (OSError, ValueError) as exc:
        return [f"Treiberliste nicht nutzbar, kein Abgleich: {exc}"[:200]]
    ohne = treiber
    for pause in (0, NOCHMAL_NACH_S):                  # eine kurz gesperrte Datei ist beim zweiten Mal meist frei
        if not ohne:
            break
        time.sleep(pause)
        offen = []
        for e in ohne:
            sha = sha256_datei(e["pfad"])
            if sha:
                e["sha256"], e["liste"] = sha, art_von(sha)
            else:
                offen.append(e)
        ohne = offen
    if not ohne:
        return []
    return [f"Treiberliste: {len(ohne)} von {len(treiber)} Treibern nicht lesbar, ohne Abgleich ("
            + ", ".join(e["name"] for e in ohne[:5]) + (" …" if len(ohne) > 5 else "") + ")"]


def zeile() -> str:
    """Eine Zeile für Bericht und Status."""
    try:
        summen = laden()
    except (OSError, ValueError) as exc:
        return f"Treiberliste nicht nutzbar: {exc}"
    return (f"Treiberliste ({QUELLE}, Stand {STAND}): {len(summen[BOESARTIG])} bösartige, "
            f"{len(summen[LUECKE])} mit Sicherheitslücke")
