"""wiedererkennung.py - Ein Fall, der genau so schon mehrfach harmlos war, schließt die Wache selbst.

Muster-Regeln (R001, R003, R011 …) werden nie gedämpft: jeder Treffer ist eine eigene Frage. Dieselbe Frage kommt
aber oft wörtlich wieder – dasselbe signierte Programm, vom selben Elternprozess, mit demselben Befehl. Dafür
bekommt jeder Alarm einen Fingerabdruck (SHA-256 über alles, was den Fall ausmacht):

  Regel · Ereignisart · Prozess · Elternprozess samt Pfad · Programmpfad samt SHA-256 der Datei ·
  Befehlszeile (wechselnde Nummern geglättet, ein verschlüsselter Teil als Prüfsumme seines Klartexts) ·
  Ziel und Port · Datei samt SHA-256 · bei Inventar-Einträgen der geglättete Text.

Die Urteile zählt der Speicher je Fingerabdruck (Speicher._wk_urteil). Vertraut ist ein Fall nach AB_URTEILE
getrennten harmlos-Urteilen an mindestens AB_TAGE Kalendertagen; automatische Urteile (Vorprüfer, diese
Wiedererkennung) zählen nicht. Ein „echt“ sperrt den Fingerabdruck für immer, „gesehen“ oder „unprüfbar“ setzt
die Zählung zurück. Kritische Alarme schließt die Wiedererkennung nie.

Die Wache zählt gleiche Alarme (Regel und Subjekt) in einem zusammen. Geschlossen wird so ein Alarm nur, wenn jede
Wiederholung nachweislich denselben Fingerabdruck hat – sonst entscheidet die KI über alle.

Ohne lesbare Datei (kein SHA-256) entsteht kein Fingerabdruck – solche Alarme gehen wie bisher an die KI.
"""

from __future__ import annotations

import hashlib
import os
import threading

from .ereignisse import DATEI, Alarm, Schwere
from .speicher import WIEDERERKANNT as WER

AB_URTEILE = 3
AB_TAGE = 2
GESCHLOSSEN_MAX = 500
WIEDERHOLUNGEN_MAX = 200                          # mehr in einem Alarm prüft die Wiedererkennung nicht

_lock = threading.Lock()
_geschlossen: list[tuple[str, str]] = []          # (Alarm-id, kurzer Satz) seit dem letzten Weckruf


def geeignet(a: Alarm) -> bool:
    """Nur Muster-Regeln unter kritisch: Mengen-Regeln und ML haben ihre eigene Dämpfung."""
    from .regeln import MENGENREGELN, NIE_GEDAEMPFT
    return (a.quelle == "regel" and bool(a.regel) and a.regel not in MENGENREGELN
            and a.regel not in NIE_GEDAEMPFT and int(a.schwere) < Schwere.KRITISCH)


def _pfad(p) -> str:
    p = str(p or "")
    return os.path.normcase(p) if p else ""


def befehl(cmdline: str) -> str:
    """Befehlszeile für den Fingerabdruck: ein verschlüsselter Teil wird durch die Prüfsumme seines Klartexts
    ersetzt, wechselnde Nummern geglättet, Leerraum vereinheitlicht."""
    from .kitracker import _KODIERT
    from .regeln import glaetten, kodiert_pruefen
    cmd = str(cmdline or "")
    m = _KODIERT.search(cmd)
    if not m:
        return " ".join(glaetten(cmd).lower().split())
    k = kodiert_pruefen(cmd)
    teile = (glaetten(cmd[:m.start(1)]), f"<kodiert {k['sha256'] if k else 'unlesbar'}>", glaetten(cmd[m.end(1):]))
    return " ".join(" ".join(teile).lower().split())                      # die Prüfsumme selbst bleibt ungeglättet


def kennung(a: Alarm, ev, sha_exe: str = "", sha_datei: str | None = None) -> str:
    """Fingerabdruck des Falls – "" wenn der Alarm nicht geeignet ist oder eine Datei nicht belegbar ist.
    `sha_datei` None: bei Datei-Ereignissen selbst rechnen."""
    if ev is None or not geeignet(a):
        return ""
    from .regeln import glaetten
    x = ev.extra or {}
    if ev.exe and not sha_exe:
        return ""
    if ev.kategorie == DATEI and ev.datei:
        if sha_datei is None:
            from .herkunft import fingerabdruck
            sha_datei = str((fingerabdruck(ev.datei) or {}).get("sha256") or "")
        if not sha_datei:
            return ""
    text = "" if ev.prozess else " ".join(glaetten(ev.text).lower().split())
    teile = [a.regel, ev.kategorie, ev.aktion, (ev.prozess or "").lower(), (ev.eltern or "").lower(),
             _pfad(x.get("eltern_exe")), _pfad(ev.exe), sha_exe or "", befehl(ev.cmdline),
             befehl(x.get("befehl") or ""), str(ev.ziel or "").lower(), str(ev.zielport or ""),
             _pfad(ev.datei), sha_datei or "", text]
    return hashlib.sha256("\x1f".join(teile).encode("utf-8", "replace")).hexdigest()


def kennung_fuer(speicher, a: Alarm) -> str:
    """Gemerkter Fingerabdruck aus den Messwerten – sonst jetzt bilden und dort ablegen."""
    mw = speicher.messwerte(a.id)
    if mw.get("wk"):
        return str(mw["wk"])
    ev = speicher.ereignis(a.ereignis_id) if a.ereignis_id else None
    if ev is None or not geeignet(a):
        return ""
    sha = str(mw.get("sha256") or "")
    if ev.exe and not sha:
        from .herkunft import fingerabdruck
        sha = str((fingerabdruck(ev.exe) or {}).get("sha256") or "")
    k = kennung(a, ev, sha)
    if k:
        speicher.messwerte_setzen(a.id, {**mw, "wk": k})
    return k


def alles_gleich(speicher, a: Alarm, k: str) -> bool:
    """Hat jede mitgezählte Wiederholung den Fingerabdruck `k`? Fehlt eine im Speicher, gilt das als Nein."""
    weitere = a.anzahl - 1
    if weitere <= 0:
        return True
    if weitere > WIEDERHOLUNGEN_MAX:
        return False
    liste = speicher.ereignisse_zum_alarm(a, WIEDERHOLUNGEN_MAX + 1)
    if len(liste) != weitere:
        return False
    from .herkunft import fingerabdruck
    summen: dict[str, str] = {}
    for ev in liste:
        if ev.exe and ev.exe not in summen:
            summen[ev.exe] = str((fingerabdruck(ev.exe) or {}).get("sha256") or "")
        if kennung(a, ev, summen.get(ev.exe, "")) != k:
            return False
    return True


def vertraut(stand: dict | None) -> bool:
    if not stand or stand.get("gesperrt"):
        return False
    tage = [t for t in str(stand.get("tage") or "").split("|") if t]
    return int(stand.get("harmlos") or 0) >= AB_URTEILE and len(tage) >= AB_TAGE


def stand_satz(stand: dict | None) -> str:
    """Eine Zeile für den Weckruf: wie weit die Wache den Fall schon kennt."""
    if not stand:
        return ""
    if stand.get("gesperrt"):
        return "Wiedererkennung: genau dieser Fall wurde schon einmal als echt beurteilt."
    n = int(stand.get("harmlos") or 0)
    if not n:
        return ""
    tage = len([t for t in str(stand.get("tage") or "").split("|") if t])
    return (f"Wiedererkennung: genau dieser Fall (gleiche Datei, gleiche Eltern, gleicher Befehl) war schon "
            f"{n}× harmlos an {tage} Tag(en); ab {AB_URTEILE} Urteilen an {AB_TAGE} Tagen schließt die Wache ihn selbst.")


def durchgang(alarme: list, speicher) -> list:
    """Wiedererkannte Alarme schließen. Rückgabe: die übrigen."""
    zu = set()
    for a in alarme:
        if a.status != "offen" or not geeignet(a):
            continue
        try:
            k = kennung_fuer(speicher, a)
            st = speicher.wk_stand(k) if k else None
            if not vertraut(st):
                continue
            jetzt = speicher.alarm(a.id)                  # die Liste kann älter sein als der Zähler
            if jetzt is None or not geeignet(jetzt) or not alles_gleich(speicher, jetzt, k):
                continue
            tage = len([t for t in str(st.get("tage") or "").split("|") if t])
            pruefer = ", ".join(t for t in str(st.get("pruefer") or "").split("|") if t)
            begr = (f"Wiedererkannt: genau dieser Fall (gleiche Datei laut SHA-256, gleiche Eltern, gleicher Befehl) "
                    f"wurde {st['harmlos']}× an {tage} Tagen als harmlos beurteilt ({pruefer}). "
                    f"Zuletzt: {st.get('grund') or '–'}")
            if speicher.alarm_urteil(a.id, "harmlos", WER, begr, nur_bei=jetzt.anzahl):
                speicher.wk_geschlossen(k)
                zu.add(a.id)
                with _lock:
                    _geschlossen.append((a.id, f"{st['harmlos']}× harmlos an {tage} Tagen ({pruefer})"))
                    del _geschlossen[:-GESCHLOSSEN_MAX]
        except Exception as exc:
            _melden(f"Wiedererkennung: Alarm {a.id} nicht geprüft ({type(exc).__name__}: {exc})")
    if zu:
        _melden(f"Wiedererkennung: {len(zu)} Alarm(e) selbst geschlossen")
    return [a for a in alarme if a.id not in zu]


def geschlossen_abholen() -> list[tuple[str, str]]:
    with _lock:
        liste = list(_geschlossen)
        _geschlossen.clear()
    return liste


def _melden(text: str) -> None:
    try:
        import debugbericht
        debugbericht.ereignis(text)
    except Exception:
        pass
