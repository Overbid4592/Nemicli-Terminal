"""Agent-Wächter: 21 kleine lernende Modelle in sieben Dreier-Gruppen, die abstimmen.

Je Bereich urteilen drei Modelle verschiedener Bauart über dasselbe Ereignis:

  Einzelnes Ereignis (Programme, Dateien, Netz, KIs)      Wald · Nachbilder · Nachbarn
  Abfolge (Programm-, Netz-, KI-Abläufe)                  Folgen-Netz · Zähler · Gewohnheit

Verschiedene Bauart heißt verschiedene Fehler: Sind zwei oder drei einig, wiegt das mehr als eine Stimme. Die
Abstimmung ist ein Beleg, kein Alarm: Sie steht am Ereignis (`extra.aw`), bei der KI im Weckruf und ab einer Mehrheit
in Wache/modelle/agent_waechter.log. Die Alarme der einzelnen Modelle und die festen Regeln bleiben davon unberührt.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

EREIGNIS = ("Wald", "Nachbilder", "Nachbarn")
ABFOLGE = ("Folgen-Netz", "Zähler", "Gewohnheit")
BEREICHE = {"programme": ("Programme", EREIGNIS), "dateien": ("Dateien", EREIGNIS), "netz": ("Netz", EREIGNIS),
            "ki": ("KIs", EREIGNIS), "ablauf": ("Programm-Abläufe", ABFOLGE),
            "netz_ablauf": ("Netz-Abläufe", ABFOLGE), "ki_ablauf": ("KI-Abläufe", ABFOLGE)}
ANZAHL = sum(len(a) for _t, a in BEREICHE.values())
MEHRHEIT = 2
AB = 0.99                      # Rang, ab dem Nachbilder und Nachbarn etwas auffällig finden
AB_ABFOLGE = 0.995             # … und Zähler und Gewohnheit
LOG = "agent_waechter.log"
LOG_MAX = 2_000_000


class Abstimmung:
    """Zählt die Stimmen seit dem Start und schreibt Mehrheiten ins Protokoll."""

    def __init__(self, ordner: Path):
        self.pfad = Path(ordner) / LOG
        self.zahl = {b: [0, 0, 0, 0] for b in BEREICHE}        # wie oft 0, 1, 2, 3 Stimmen
        self._zuletzt: dict[tuple[str, str], float] = {}

    def abstimmen(self, e, bereich: str, stimmen: tuple[bool, bool, bool]) -> int:
        n = sum(map(bool, stimmen))
        self.zahl[bereich][n] += 1
        if n:
            e.extra = {**(e.extra or {}), "aw": {**((e.extra or {}).get("aw") or {}), bereich: n}}
        if n >= MEHRHEIT:
            self._schreiben(e, bereich, stimmen)
        return n

    def _schreiben(self, e, bereich: str, stimmen) -> None:
        key, jetzt = (bereich, (e.prozess or "").lower()), time.time()
        if jetzt - self._zuletzt.get(key, 0.0) < 3600:          # je Programm und Bereich höchstens stündlich
            return
        if len(self._zuletzt) > 2000:
            self._zuletzt.clear()
        self._zuletzt[key] = jetzt
        titel, namen = BEREICHE[bereich]
        wer = " + ".join(n for n, s in zip(namen, stimmen) if s)
        try:
            self.pfad.parent.mkdir(parents=True, exist_ok=True)
            if self.pfad.exists() and self.pfad.stat().st_size > LOG_MAX:
                os.replace(self.pfad, self.pfad.with_suffix(".log.1"))
            with open(self.pfad, "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(e.zeit))} | {titel} "
                        f"{sum(map(bool, stimmen))}/3 ({wer}) | {' '.join(str(e.text or '').split())[:300]}\n")
        except OSError:
            pass


def beleg_zeile(extra: dict | None) -> str:
    """„agent-wächter: Programme 2 von 3 …“ für die KI – nur feste Namen und Zahlen."""
    aw = (extra or {}).get("aw")
    if not isinstance(aw, dict):
        return ""
    teile = [f"{BEREICHE[b][0]} {n} von 3" for b, n in aw.items() if b in BEREICHE and n in (1, 2, 3)]
    return ("agent-wächter, auffällig finden es: " + ", ".join(teile)
            + " (Hinweis der gelernten Modelle, kein Beweis)") if teile else ""


def stand_zeile(s: dict | None) -> str:
    if not s:
        return "Agent-Wächter: kein Stand"
    if not s.get("an", True):
        return "Agent-Wächter: aus"
    fertig = [b for b in BEREICHE if s["bereit"].get(b)]
    text = f"Agent-Wächter: {len(fertig) * 3} von {ANZAHL} stimmen ab (nur Beleg, kein Alarm)"
    fehlt = [BEREICHE[b][0] for b in BEREICHE if b not in fertig]
    if fehlt:
        text += "; lernen noch: " + ", ".join(fehlt)
    z = [s["zahl"][b] for b in BEREICHE]
    return text + (f" · seit Start einzelne Stimme {sum(x[1] for x in z)}×, zwei einig {sum(x[2] for x in z)}×, "
                   f"alle drei {sum(x[3] for x in z)}×")
