"""autoscan.py - Die Wache scannt in Abständen von selbst: Schnellscan alle paar Stunden, Vollscan alle paar Tage.

Schalter `selbst_scannen`, Abstände `scan_schnell_h` und `scan_voll_tage` (justierung.py, nur der Nutzer). Hat der
Nutzer einen Zeitplan (termin.py), gilt für den Vollscan nur dieser. Gezählt wird ab dem letzten Start, auch ab
einem von Hand.

Nach einer Neuinstallation (Merker NEU vom Setup) oder wenn es noch keinen Vollscan gab, kommt zuerst einmalig ein
Vollscan: ohne auf Ruhe zu warten und auch mit eigenem Zeitplan. Bis er fertig ist, wartet der Schnellscan – ohne
Vollscan wäre für ihn jede Datei neu. Solange etwas eingerichtet wird, startet nichts von selbst.

Gestartet wird nie neben einem laufenden Scan und nie, während ein Bild entsteht; ein laufender Scan pausiert so lange
(mal_pause). Jeder weitere Vollscan wartet zusätzlich auf RUHE_S ohne Eingabe, höchstens UEBERFAELLIG_S lang. Hat der Nutzer ihn angehalten, bleibt er
NACH_STOPP_S ruhig; hat das Herunterfahren ihn unterbrochen, macht er bald weiter.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from . import ORDNER
from .justierung import STANDARD, einstellungen

STAND = ORDNER / "autoscan.json"
RUHE_S = 300
UEBERFAELLIG_S = 2 * 86400
NACH_STOPP_S = 86400
NACH_ABBRUCH_S = 3600
NEU = ".nemicli.neu"             # im Programmordner, vom Setup bei einer Neuinstallation (installer/aufspielen.py)
VERSUCH_S = 3600                 # Abstand zwischen zwei Startversuchen derselben Art

GRUND_MALEN = "malen"

_lock = threading.Lock()


def _zahl(wert, vorgabe: float, unten: float, oben: float) -> float:
    try:
        return min(oben, max(unten, float(wert)))
    except (TypeError, ValueError):
        return vorgabe


def abstaende(e: dict) -> tuple[float, float]:
    """(Schnellscan, Vollscan) in Sekunden."""
    s = _zahl(e.get("scan_schnell_h"), STANDARD["scan_schnell_h"], 1, 24 * 30)
    v = _zahl(e.get("scan_voll_tage"), STANDARD["scan_voll_tage"], 1, 365)
    return s * 3600, v * 86400


def _voll_ab(stand: dict, abstand: float) -> float:
    """Zeitpunkt, ab dem der nächste Vollscan fällig ist (0 = lief noch nie)."""
    start = float(stand.get("start") or 0)
    if not start:
        return 0.0
    phase = stand.get("phase")
    warten = {"fertig": abstand, "abgebrochen": NACH_STOPP_S, "fehler": NACH_STOPP_S}.get(phase, NACH_ABBRUCH_S)
    return start + min(warten, abstand)


def faellig(jetzt: float, *, schnell: dict, voll: dict, versuch: dict, abstand: tuple[float, float],
            nutzer_plan: bool, ruhe_s: float, erster: bool = False) -> str:
    """„voll“, „schnell“ oder "" – ohne Blick auf laufende Scans und Bilder (pruefen)."""
    def frei(art: str) -> bool:
        return jetzt - float(versuch.get(art) or 0) >= VERSUCH_S
    if (erster or not nutzer_plan) and frei("voll"):
        ab = _voll_ab(voll, abstand[1])
        if jetzt >= ab and (erster or ruhe_s >= RUHE_S or (ab and jetzt - ab >= UEBERFAELLIG_S)):
            return "voll"
    if erster and voll.get("phase") not in ("abgebrochen", "fehler"):
        return ""                                # erst der Vollscan; hielt der Nutzer ihn an, geht der Alltag weiter
    if frei("schnell") and jetzt - float(schnell.get("start") or 0) >= abstand[0]:
        return "schnell"
    return ""


def _versuche() -> dict:
    try:
        d = json.loads(STAND.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _malt() -> bool:
    """Entsteht gerade ein Bild oder wartet eins auf die Grafikkarte?"""
    try:
        import malsperre
        return malsperre.malt_gerade() or malsperre.fremd_will_malen()
    except Exception:
        return False


def _richtet_ein() -> bool:
    try:
        import uvsetup
        return uvsetup.wird_eingerichtet()
    except Exception:
        return False


def _merker() -> Path:
    import paths
    return Path(paths.INSTALL) / NEU


def erster_stand(voll: dict) -> tuple[bool, dict]:
    """(Steht der erste Vollscan noch aus?, Stand, der dafür zählt). Ein Vollscan von vor der Neuinstallation zählt
    nicht; ist der neue fertig, verschwindet der Merker."""
    merker = _merker()
    try:
        seit = merker.stat().st_mtime
    except OSError:
        return not voll.get("start"), voll
    if float(voll.get("start") or 0) < seit:
        return True, {}
    if voll.get("phase") == "fertig":
        try:
            merker.unlink()
        except OSError:
            pass
        return False, voll
    return True, voll


def erster_offen() -> bool:
    from . import vollscan
    return erster_stand(vollscan.stand_lesen())[0]


def mal_pause(malt: bool | None = None) -> None:
    """Laufende Scans anhalten, solange ein Bild entsteht, und danach weiterlaufen lassen. Eine Pause des Nutzers
    bleibt unberührt."""
    from . import scanlauf
    for art in scanlauf.ARTEN:
        if scanlauf.pausiert(art):
            if scanlauf.pause_grund(art) == GRUND_MALEN and not (_malt() if malt is None else malt):
                scanlauf.pausieren(art, False)
        elif scanlauf.modul(art).laeuft() and (_malt() if malt is None else malt):
            scanlauf.pausieren(art, True, GRUND_MALEN)


def _ruhe() -> float:
    try:
        from .kugel import leerlauf_s
        return float(leerlauf_s())
    except Exception:
        return 0.0


def pruefen(jetzt: float | None = None, *, starten=None) -> str:
    """Einmal prüfen und, wenn fällig, einen Scan starten. Rückgabe: seine Art oder ""."""
    e = einstellungen()
    if not e.get("selbst_scannen", True) or not _lock.acquire(blocking=False):
        return ""
    try:
        from . import scanlauf, schnellscan, termin, vollscan
        if schnellscan.laeuft() or vollscan.laeuft() or _malt() or _richtet_ein():
            return ""
        jetzt = time.time() if jetzt is None else jetzt
        versuch = _versuche()
        plan = bool(e.get("vollscan_plan", True)) and termin.aktiv(termin.plan_lesen())
        erster, voll = erster_stand(vollscan.stand_lesen())
        art = faellig(jetzt, schnell=schnellscan.stand_lesen(), voll=voll, versuch=versuch, abstand=abstaende(e),
                      nutzer_plan=plan, ruhe_s=_ruhe(), erster=erster)
        if not art:
            return ""
        ORDNER.mkdir(parents=True, exist_ok=True)
        STAND.write_text(json.dumps({**versuch, art: jetzt}), encoding="utf-8")   # vor dem Start: nie in Schleife
        text = (starten or scanlauf.starten)(art)
        try:
            import protokoll
            protokoll.schreibe("wache_autoscan", f"{'Vollscan' if art == 'voll' else 'Schnellscan'} von selbst",
                               "success", veraendernd=False, wer="Wache", ergebnis=text)
        except Exception:
            pass
        return art
    finally:
        _lock.release()


def laufende() -> list[dict]:
    """Laufende Scans für Symbol und Menü: art, name, text, pausiert."""
    from . import scanlauf, schnellscan, vollscan
    aus = []
    if (z := vollscan.laeuft()):
        aus.append({"art": "voll", "name": "Vollscan", "text": vollscan.kurzanzeige(z) or "Vollscan"})
    if (z := schnellscan.laeuft()):
        aus.append({"art": "schnell", "name": "Schnellscan", "text": f"Schnellscan Schritt {z.get('schritt', 1)}/3"})
    for s in aus:
        s["pausiert"] = scanlauf.pausiert(s["art"])
    return aus


def voll_angehalten() -> bool:
    """Wartet ein angefangener Vollscan auf seine Fortsetzung?"""
    from . import vollscan
    z = vollscan.stand_lesen()
    return bool(z.get("start")) and z.get("phase") not in ("fertig", "fehler") and vollscan.laeuft() is None
