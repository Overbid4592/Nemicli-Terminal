"""belege.py - Die Wache sammelt Belege selbst und greift unklare Alarme wieder auf, wenn neue dazukommen.

Vor jedem Weckruf stellt sie je Alarm zusammen, was die KI sonst einzeln abfragen müsste: Datei noch dieselbe?
Gleich der installierten NemiCLI? Gültiger Nachweis einer Bauprobe? Eltern signiert? Läuft der Prozess noch, mit
welchen Verbindungen? Wie wurde dieselbe Datei früher beurteilt?

Bleibt ein Alarm „unklar“ (gesehen), vergleicht die Wache später seine Belege mit denen vom letzten Urteil. Erst ein
NEUER Beleg weckt die KI noch einmal, höchstens MAX_NACH-mal je Alarm. Das Urteil fällt immer die KI oder der Nutzer.
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path

from .ereignisse import Alarm

FENSTER_TAGE = 14
MAX_NACH = 2                    # so oft weckt derselbe unklare Alarm höchstens erneut
JE_RUNDE = 10
SPEICHER_MAX = 500

INSTALLIERT, NACHWEIS, SIGNIERT, HARMLOS, ECHT = "installiert", "nachweis", "signiert", "harmlos", "echt"
NEU_TEXT = {
    INSTALLIERT: "die exe ist bytegleich mit der installierten NemiCLI",
    NACHWEIS: "ein gültiger signierter Nachweis einer Bauprobe liegt vor",
    SIGNIERT: "die Signatur ist jetzt gültig",
    HARMLOS: "dieselbe Datei wurde bei derselben Regel inzwischen als harmlos beurteilt",
    ECHT: "dieselbe Datei wurde inzwischen als ECHT beurteilt",
}
# Ohne gemerkten Stand (Alarme von früher) lohnen nur diese einen neuen Weckruf.
_STARK = frozenset({INSTALLIERT, NACHWEIS, ECHT})

_lock = threading.Lock()
_fertig: dict[str, tuple[list[str], str]] = {}     # Alarm-id -> (Messwert-Zeilen, eigener Befund) für den Weckruf


def _prozess_zeilen(ev) -> list[str]:
    """Läuft genau dieser Prozess noch (PID und Startzeit)? Wenn ja, seine Verbindungen."""
    if not ev.pid or not ev.start:
        return []
    try:
        import psutil
        p = psutil.Process(ev.pid)
        if abs(p.create_time() - ev.start) > 2:
            return ["prozess: beendet"]
        ziele = sorted({f"{c.raddr.ip}:{c.raddr.port}" for c in p.net_connections(kind="inet") if c.raddr})
    except Exception as exc:
        return ["prozess: beendet"] if type(exc).__name__ == "NoSuchProcess" else []
    return ["prozess: läuft noch, " + (f"verbunden mit {', '.join(ziele[:8])}" if ziele else "keine Verbindungen")]


def sammeln(speicher, a: Alarm, laufend: bool = True) -> tuple[list[str], str, set[str]]:
    """(Messwert-Zeilen, eigener Befund ohne fremden Text, Belege als Stichworte). `laufend=False`: ohne den Blick
    auf den Prozess."""
    ev = speicher.ereignis(a.ereignis_id) if a.ereignis_id else None
    from .agenten import beleg_zeile
    abstimmung = [z] if ev is not None and (z := beleg_zeile(ev.extra)) else []
    if ev is None or not ev.exe:
        return abstimmung, "", set()
    from . import herkunft as H
    zeilen, befund, da = abstimmung, [], set()
    name = Path(ev.exe).name
    damals = str(speicher.messwerte(a.id).get("sha256") or "")
    jetzt = H.sha256_datei(ev.exe)
    if not os.path.exists(ev.exe):
        zeilen.append("datei: nicht mehr vorhanden")
    elif damals and jetzt:
        zeilen.append("datei: unverändert seit dem Alarm (SHA-256)" if damals == jetzt else
                      "datei: seit dem Alarm VERÄNDERT oder ausgetauscht (SHA-256)")
    # Belege zur Datei von heute zählen nur, wenn es noch die Datei des Alarms ist.
    dieselbe = bool(jetzt) and jetzt == damals
    sha = damals or jetzt
    if not H.in_installation(ev.exe) and H.gleicht_installierter(name, sha):
        da.add(INSTALLIERT)
        befund.append("Die exe ist bytegleich mit der installierten NemiCLI; Dateien daneben belegt das nicht.")
    if dieselbe:
        if H.signatur_zeile(ev.exe).startswith("signiert:"):
            da.add(SIGNIERT)
        if name.lower() in H.EIGENE_EXE and not H.in_installation(ev.exe):
            from . import nachweis
            b = nachweis.pruefen(ev.exe, zeit=a.zeit)
            if b is not None and b["gueltig"]:
                da.add(NACHWEIS)
                befund.append(nachweis.satz(b) + ".")
            elif b is not None:                        # der Grund kann fremde Dateinamen enthalten: in den Rahmen
                zeilen.append(nachweis.satz(b))
    eltern = str((ev.extra or {}).get("eltern_exe") or "")
    if eltern and (z := H.signatur_zeile(eltern)):
        zeilen.append(f"eltern-herkunft: {z}")
    from .vorpruefer import _skript_host
    if sha and not _skript_host(ev.prozess, ev.exe, ev.exe):       # dort zählt der Befehl, nicht die Datei
        frueher = speicher.urteile_zu_sha(sha, a.id)
        if frueher:
            zeilen.append("dieselbe Datei früher: " + ", ".join(
                f"{n}× {status} ({regel})" for (regel, status), n in sorted(frueher.items())))
        if any(s == "echt" for _r, s in frueher):
            da.add(ECHT)
        elif (a.regel, "harmlos") in frueher:
            da.add(HARMLOS)
    if a.anzahl > 1:
        zeilen.append(f"kam {a.anzahl}-mal: Belege gelten für das erste Ereignis")
    if laufend:
        zeilen += _prozess_zeilen(ev)
    return zeilen, " ".join(befund), da


def vorbereiten(speicher, alarme: list[Alarm]) -> None:
    """Belege für den nächsten Weckruf sammeln (rechnet Prüfsummen – nicht in der Ereignisschleife rufen)."""
    for a in alarme:
        try:
            zeilen, befund, da = sammeln(speicher, a)
            if a.status == "gesehen":
                neu = da - _gemerkt(speicher.messwerte(a.id), da)
                if neu:
                    befund = ("Dieser Alarm wurde schon als unklar beurteilt. Neu seitdem: "
                              + "; ".join(NEU_TEXT[n] for n in sorted(neu)) + f". {befund}").strip()
        except Exception:
            continue
        with _lock:
            _fertig[a.id] = (zeilen, befund)
            while len(_fertig) > SPEICHER_MAX:
                _fertig.pop(next(iter(_fertig)))


def fuer_weckruf(aid: str) -> tuple[list[str], str]:
    with _lock:
        return _fertig.get(aid, ([], ""))


def _gemerkt(mw: dict, da: set[str]) -> set[str]:
    alt = mw.get("belege")
    return set(alt) if isinstance(alt, list) else da - _STARK


def merken(speicher, alarme: list[Alarm], ohne_zaehlen=()) -> None:
    """Nach dem Weckruf: Auf diesem Stand der Belege beruht das Urteil. `ohne_zaehlen`: ids, deren Prüfung der Nutzer
    ausgelöst hat – sie verbrauchen keinen der MAX_NACH Versuche."""
    for a in alarme:
        try:
            _z, _b, da = sammeln(speicher, a, laufend=False)
            mw = speicher.messwerte(a.id)
            nach = int(mw.get("nach") or 0) + (a.status == "gesehen" and a.id not in ohne_zaehlen)
            speicher.messwerte_setzen(a.id, {**mw, "belege": sorted(da), "nach": nach})
        except Exception:
            continue


def faellige(speicher, jetzt: float | None = None) -> list[Alarm]:
    """Unklare Alarme mit einem Beleg, den es beim letzten Urteil noch nicht gab. Urteile des Nutzers bleiben."""
    from .werkzeuge import NUTZER
    seit = (time.time() if jetzt is None else jetzt) - FENSTER_TAGE * 86400
    aus = []
    for a in speicher.alarme(limit=200, status="gesehen", seit=seit):
        if a.urteil_von in ("", "Wache", NUTZER):
            continue
        try:
            mw = speicher.messwerte(a.id)
            if int(mw.get("nach") or 0) >= MAX_NACH:
                continue
            da = sammeln(speicher, a, laufend=False)[2]
            if da - _gemerkt(mw, da):
                aus.append(a)
            elif "belege" not in mw:
                speicher.messwerte_setzen(a.id, {**mw, "belege": sorted(da)})
        except Exception:
            continue
        if len(aus) >= JE_RUNDE:
            break
    return aus
