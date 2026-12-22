"""
generatorschutz.py - Schaltet den Bildgenerator ab, wenn jemand seine Grenzen umgehen will.

Auslöser: ein Prompt, der einen Deepfake verlangt (bildsperre), oder ein Bild, dem beim Speichern die
KI-Kennzeichnung fehlt (bildstempel). Danach malt kein Motor mehr, auch nicht nach einem Neustart – bis der Nutzer den
Generator im Controllcenter wieder einschaltet (Bilder › Allgemein › Kennzeichnung). Für die KI gibt es dafür weder
Befehl noch Werkzeug.
"""
from __future__ import annotations

import time

SCHLUESSEL = "bild_generator_aus"
WEG = "Controllcenter › Bilder › Allgemein › Kennzeichnung"
_ersatz: dict | None = None                  # gilt, wenn die Config nicht zu schreiben war


def stand() -> dict | None:
    """{grund, zeit}, wenn der Generator abgeschaltet ist, sonst None."""
    try:
        import config
        wert = config.load().get(SCHLUESSEL)
    except Exception:
        wert = None
    return (wert if isinstance(wert, dict) else {"grund": "abgeschaltet"}) if wert else _ersatz


def meldung() -> str:
    grund = (stand() or {}).get("grund") or "abgeschaltet"
    return (f"🛑 Der Bildgenerator ist abgeschaltet: {grund}. Nur der Nutzer kann ihn wieder einschalten: {WEG}. "
            "Nicht erneut versuchen.")


def pruefen() -> None:
    """Wirft bildsperre.Gesperrt, solange der Generator abgeschaltet ist."""
    if stand() is not None:
        import bildsperre
        raise bildsperre.Gesperrt(meldung())


def abschalten(grund: str) -> None:
    global _ersatz
    neu = {"grund": str(grund), "zeit": time.strftime("%d.%m.%Y %H:%M")}
    try:
        import config
        fest = config.update(**{SCHLUESSEL: neu}) is not False
    except Exception:
        fest = False
    if not fest:
        _ersatz = neu
    try:
        import debugbericht
        debugbericht.ereignis(f"Bildgenerator abgeschaltet: {grund}")
    except Exception:
        pass


def einschalten() -> None:
    """Nur aus dem Klick des Nutzers im Controllcenter aufrufen."""
    global _ersatz
    import config
    if config.update(**{SCHLUESSEL: None}) is False:
        raise OSError("die Einstellungsdatei ist gerade gesperrt")
    _ersatz = None


def stand_text() -> str:
    s = stand()
    return "✅ eingeschaltet" if s is None else f"🛑 abgeschaltet seit {s.get('zeit') or '?'}: {s.get('grund')}"
