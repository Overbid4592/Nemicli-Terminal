"""auswahl.py – welches Musikmodell spielt: ACE Music V1 Flash (flash.py) oder ACE-Step 1.5 (motor.py).

Beide Module haben dieselbe Oberfläche: fehlt(), komponieren(), INSTRUMENTAL, MAX_SEKUNDEN, VORGABE_SEKUNDEN. Ohne Wahl
(Config `musik_modell`) gilt das erste vorhandene. Cover kann nur ACE-Step 1.5.
"""
from __future__ import annotations

SCHLUESSEL = "musik_modell"
MODELLE = {"flash": "ACE Music V1 Flash", "acestep": "ACE-Step 1.5"}
# Die Lizenz von ACE Music V1 Flash verlangt diesen Hinweis dort, wo Musik entsteht
HINWEIS_TEXT, HINWEIS_LINK = "ACE Music", "https://acemusic.ai"


def _modul(kennung: str):
    from . import flash, motor
    return flash if kennung == "flash" else motor


def erkennen(name) -> str | None:
    """Kennung zu einer freien Angabe („Flash“, „ACE-Step 1.5“) – None, wenn keins gemeint ist."""
    t = "".join(c for c in str(name or "").lower() if c.isalnum())
    if "flash" in t:
        return "flash"
    if "step" in t or "15" in t:                    # vor „v1“: „ACE-Step v1.5“ enthält beides
        return "acestep"
    return "flash" if "v1" in t else None


def vorhanden() -> list[str]:
    return [k for k in MODELLE if _modul(k).fehlt() is None]


def gewaehlt() -> str:
    """Das gewählte Modell, wenn es da ist, sonst das erste vorhandene."""
    try:
        import config
        wahl = config.load().get(SCHLUESSEL)
    except Exception:
        wahl = None
    da = vorhanden()
    return wahl if wahl in da else (da[0] if da else "acestep")


def waehlen(kennung: str) -> bool:
    if kennung not in vorhanden():
        return False
    import config
    config.update(**{SCHLUESSEL: kennung})
    return True


def motor_fuer(name=None):
    """Das Modul des genannten Modells; ohne (vorhandenes) Modell das gewählte."""
    k = erkennen(name)
    return _modul(k if k and _modul(k).fehlt() is None else gewaehlt())


def fehlt() -> str | None:
    """None, sobald eines der Modelle vollständig ist."""
    return None if vorhanden() else _modul("acestep").fehlt()


def liste() -> list[dict]:
    """Für die Auswahl im Musik-Fenster."""
    return [{"id": k, "name": MODELLE[k], "max": _modul(k).MAX_SEKUNDEN, "planer": k == "acestep"} for k in vorhanden()]
