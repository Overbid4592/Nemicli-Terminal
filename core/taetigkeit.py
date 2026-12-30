"""Was die Persönlichkeit in diesem Prozess gerade tut, als kurzer Text für die Anzeige der Kugel („malt gerade“).
Werkzeuge melden sich über `waehrend`; läuft keines mit eigenem Text, gilt die Vorgabe der Anzeige."""

from __future__ import annotations

import contextlib
import threading

ALARME = "alarme"
_TEXTE = {
    ALARME: "prüft gerade Alarme der Wache",
    "bild_malen": "malt gerade", "bild_serie": "malt gerade", "comic_malen": "malt einen Comic",
    "kugel_anziehen": "malt gerade", "bild_ansehen": "schaut sich ein Bild an", "bild_fragen": "schaut sich ein Bild an",
    "bildschirm_ansehen": "schaut auf den Bildschirm", "portraet_bewegen": "bewegt ihr Porträt",
    "web_suche": "sucht im Netz", "web_lesen": "liest im Netz", "web_wiki": "liest im Netz",
    "fach_suche": "sucht im Netz", "recherche": "recherchiert", "musik_machen": "macht Musik",
    "code_ausfuehren": "führt Code aus", "befehl": "führt einen Befehl aus",
    "datei_lesen": "liest eine Datei", "datei_schreiben": "schreibt eine Datei",
    "datei_bearbeiten": "bearbeitet eine Datei", "dateien_suchen": "sucht Dateien",
    "gedaechtnis_suchen": "sucht im Gedächtnis", "netz_suchen": "sucht im Wissensnetz",
}
_lock = threading.Lock()
_laufend: list[tuple[object, str]] = []


@contextlib.contextmanager
def waehrend(was: str):
    marke = (object(), was)
    with _lock:
        _laufend.append(marke)
    try:
        yield
    finally:
        with _lock:
            _laufend.remove(marke)


_bild_nr = 0


def bilder_neu() -> None:
    """Beginn und Ende einer Kugel-Runde: Zähler der gemalten Bilder auf null."""
    global _bild_nr
    _bild_nr = 0


@contextlib.contextmanager
def bild():
    """Ein Bild wird gemalt – scheitert es, zählt es nicht."""
    global _bild_nr
    _bild_nr += 1
    try:
        yield
    except BaseException:
        _bild_nr = max(0, _bild_nr - 1)
        raise


def bilder_text(gesamt: int = 0) -> str:
    """Ziffer für die Kugel: „2/5“, bei einem einzelnen Bild „1“, ohne Bild leer."""
    if _bild_nr <= 0:
        return ""
    gesamt = max(gesamt, _bild_nr)
    return f"{_bild_nr}/{gesamt}" if gesamt > 1 else str(_bild_nr)


def aktuell(vorgabe: str = "denkt nach") -> str:
    """Text zur jüngsten bekannten Tätigkeit; ein Weckruf der Wache geht vor, auch während seiner Werkzeuge."""
    with _lock:
        namen = [was for _, was in _laufend]
    if ALARME in namen:
        return _TEXTE[ALARME]
    return next((_TEXTE[n] for n in reversed(namen) if n in _TEXTE), vorgabe)
