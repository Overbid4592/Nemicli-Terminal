"""
freisteller.py - rembg laden (Hintergrund entfernen für Kugel-Bilder und Porträt).

rembg zieht pymatting, numba und onnxruntime nach. Passt eins davon nicht zu den übrigen Paketen, scheitert schon
der Import; gemeldet wird dann der echte Grund statt „rembg fehlt“.
"""
from __future__ import annotations


def laden():
    """(new_session, remove) aus rembg. RuntimeError mit Grund, wenn es fehlt oder nicht lädt."""
    try:
        from rembg import new_session, remove
    except ModuleNotFoundError as e:
        if e.name == "rembg":
            raise RuntimeError("rembg fehlt – /update installiert es (stellt den Hintergrund frei).") from e
        raise RuntimeError(f"Freistellen lädt nicht: Das Paket {e.name} fehlt – /update prüft die Pakete.") from e
    except SystemExit as e:                      # rembg beendet das Programm, wenn onnxruntime nicht lädt
        raise RuntimeError("Freistellen lädt nicht: onnxruntime fehlt oder startet nicht – /update prüft die "
                           "Pakete.") from e
    except Exception as e:
        raise RuntimeError(f"Freistellen lädt nicht: {type(e).__name__}: {e} – /update prüft die Pakete.") from e
    return new_session, remove
