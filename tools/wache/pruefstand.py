"""Prüfstand: Findet das Gelernte überhaupt etwas – und welches Modell besser?

Echte Vorfälle gibt es auf einem gesunden Rechner nicht; „alles harmlos“ sagt deshalb nichts über die Erkennung.
Nach jedem Training lernen beide Verfahren (Isolation Forest, Nachbilder) aus den älteren 80 % und werden an den
neuesten 20 % geprüft: einmal unverändert (Fehlalarme) und einmal mit nachgestellten Auffälligkeiten. Nachgestellt
werden nur Merkmale vorhandener Ereignisse im Speicher (fremder Ort, fremder Elternprozess, fremder Port) – es wird
nichts gestartet, geschrieben oder verbunden. Verglichen wird bei gleicher Fehlalarmrate (FEHLALARM).
"""

from __future__ import annotations

import copy
import random

import numpy as np

from .ereignisse import NETZ, PROZESS, Ereignis
from .nachbarn import Nachbarn
from .nachbilder import Nachbilder
from .wald import IsolationForest, Skalierer

FEHLALARM = 0.01
MINDESTENS = 500                       # Ereignisse, darunter sagt das Ergebnis nichts
HOECHSTENS = 20_000
JE_FALL = 200
_ORT = "C:\\Users\\Public\\pruefstand\\pruefstand_fremd.exe"


def _fremder_ort(e: Ereignis) -> None:
    e.prozess, e.exe = "pruefstand_fremd.exe", _ORT


def _fremde_eltern(e: Ereignis) -> None:
    e.eltern = "pruefstand_eltern.exe"


def _beides(e: Ereignis) -> None:
    _fremder_ort(e)
    _fremde_eltern(e)


def _fremder_port(e: Ereignis) -> None:
    e.zielport = 47123


FAELLE = {"fremder Ort": (PROZESS, "process_start", _fremder_ort),
          "fremde Eltern": (PROZESS, "process_start", _fremde_eltern),
          "Ort und Eltern": (PROZESS, "process_start", _beides),
          "fremder Port": (NETZ, "conn_open", _fremder_port)}


def nachstellen(ereignisse: list[Ereignis], zufall: int = 7) -> dict[str, list[Ereignis]]:
    r = random.Random(zufall)
    out: dict[str, list[Ereignis]] = {}
    for name, (kategorie, aktion, aendern) in FAELLE.items():
        passend = [e for e in ereignisse if e.kategorie == kategorie and e.aktion == aktion]
        liste = []
        for e in r.sample(passend, min(JE_FALL, len(passend))):
            neu = copy.copy(e)
            aendern(neu)
            liste.append(neu)
        if liste:
            out[name] = liste
    return out


def messen(ereignisse: list[Ereignis], vektoren) -> dict:
    """`ereignisse` nach Zeit sortiert, `vektoren(liste)` → Merkmalsmatrix. {ok, wald, netz, nachbarn, mehrheit: {gefunden, faelle}}"""
    if len(ereignisse) < MINDESTENS:
        return {"ok": False, "grund": f"nur {len(ereignisse)} Ereignisse, {MINDESTENS} nötig"}
    if len(ereignisse) > HOECHSTENS:
        schritt = len(ereignisse) / HOECHSTENS
        ereignisse = [ereignisse[int(i * schritt)] for i in range(HOECHSTENS)]
    schnitt = len(ereignisse) * 4 // 5
    neu = ereignisse[schnitt:]
    faelle = nachstellen(neu)
    if not faelle:
        return {"ok": False, "grund": "keine passenden Ereignisse zum Nachstellen"}
    X = vektoren(ereignisse[:schnitt])
    sk = Skalierer().anpassen(X)
    X = sk.anwenden(X)
    normal = sk.anwenden(vektoren(neu))
    gestellt = {name: sk.anwenden(vektoren(liste)) for name, liste in faelle.items()}
    wald = IsolationForest(baeume=100, stichprobe=256, zufall=42).anpassen(X)
    netz = Nachbilder().anpassen(X)
    nachbarn = Nachbarn().anpassen(X)
    stimmen: dict[str, list] = {name: [] for name in ("", *gestellt)}        # "" = unverändert
    out: dict = {"ok": True, "gelernt": schnitt, "geprueft": len(neu)}
    for name, wert in (("wald", lambda M: -wald.rohwert(M)), ("netz", netz.fehler), ("nachbarn", nachbarn.abstand)):
        grenze = float(np.quantile(wert(normal), 1.0 - FEHLALARM))
        for fall, M in (("", normal), *gestellt.items()):
            stimmen[fall].append(wert(M) > grenze)
        je = {fall: round(float(stimmen[fall][-1].mean()), 3) for fall in gestellt}
        out[name] = {"gefunden": round(sum(je.values()) / len(je), 3), "faelle": je}
    einig = {fall: round(float((np.sum(s, axis=0) >= 2).mean()), 4) for fall, s in stimmen.items()}
    fehl = einig.pop("")
    out["mehrheit"] = {"gefunden": round(sum(einig.values()) / len(einig), 3), "faelle": einig, "fehlalarm": fehl}
    return out


def zeile(r: dict | None) -> str:
    if not r:
        return "Prüfstand: noch nicht gelaufen (nach dem nächsten Training)"
    if not r.get("ok"):
        return f"Prüfstand: {r.get('grund', '?')}"
    return (f"Prüfstand (nachgestellte Auffälligkeiten, bei {FEHLALARM:.0%} Fehlalarm gefunden): "
            f"Isolation Forest {r['wald']['gefunden']:.0%}, Nachbilder {r['netz']['gefunden']:.0%} (im Schatten)"
            + (f", Nachbarn {r['nachbarn']['gefunden']:.0%}, zwei von drei einig {r['mehrheit']['gefunden']:.0%} bei "
               f"{r['mehrheit']['fehlalarm']:.1%} Fehlalarm" if "mehrheit" in r else "") + " · "
            + ", ".join(f"{f} {w:.0%}/{r['netz']['faelle'].get(f, 0):.0%}" for f, w in r["wald"]["faelle"].items()))
