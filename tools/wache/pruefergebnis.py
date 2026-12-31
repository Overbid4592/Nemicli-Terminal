"""pruefergebnis.py - „Jetzt überprüfen“ am Wache-Symbol: Das Ergebnis wartet, bis ein Chat offen ist.

Die Wache prüft still (wecker.jetzt_pruefen) und legt hier ab, wie die Alarme danach stehen. Der nächste offene Chat
holt es genau einmal ab, und die KI erzählt es dem Nutzer. In der Datei stehen nur Zahlen und Regel-Kürzel; der Text
entsteht erst beim Abholen. So kann weder ein Programmname noch eine untergeschobene Datei der KI etwas auftragen.
"""

from __future__ import annotations

import json
import os
import time

from . import ORDNER

DATEI = ORDNER / "pruefergebnis.json"
GILT_S = 7 * 86400
FELDER = (("harmlos", "harmlos"), ("gesehen", "weiter unklar"), ("unpruefbar", "nicht voll prüfbar"),
          ("echt", "ECHT"), ("offen", "ohne Urteil"))
NIEMAND, FEHLER = "niemand", "fehler"
_REST = ("Nicht alle Alarme wurden dabei neu geprüft. Offene versucht die Wache von selbst wieder; für die unklaren kann der "
         "Nutzer später noch einmal auf „Jetzt überprüfen“ klicken.")


def ablegen(speicher, ids: list[str], grund: str = "") -> dict:
    """Stand der geprüften Alarme festhalten. `grund`: NIEMAND oder FEHLER, wenn die Prüfung nicht durchlief."""
    zahl = {k: 0 for k, _ in FELDER}
    echt = set()
    for i in ids:
        a = speicher.alarm(i)
        if a is None:
            continue
        zahl[a.status if a.status in zahl else "harmlos" if a.status == "erledigt" else "offen"] += 1
        if a.status == "echt":
            echt.add(a.regel)
    d = {"zeit": time.time(), "zahl": zahl, "echt": sorted(echt), "grund": grund}
    ORDNER.mkdir(parents=True, exist_ok=True)
    tmp = DATEI.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(d), encoding="utf-8")
    os.replace(tmp, DATEI)
    return d


def abholen(jetzt: float | None = None) -> dict | None:
    """Das wartende Ergebnis, genau einmal – auch wenn mehrere Fenster fragen."""
    eigen = DATEI.with_suffix(f".{os.getpid()}.geholt")
    try:
        os.replace(DATEI, eigen)                       # wer umbenennt, hat es
    except OSError:
        return None
    try:
        roh = json.loads(eigen.read_text(encoding="utf-8"))
        zahl = {k: max(0, min(9999, int(roh["zahl"].get(k) or 0))) for k, _ in FELDER}
        zeit = float(roh["zeit"])
        from .regeln import BESCHREIBUNG
        echt = [r for r in roh.get("echt") or [] if isinstance(r, str) and r in BESCHREIBUNG][:10]
        grund = roh.get("grund") if roh.get("grund") in (NIEMAND, FEHLER) else ""
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    finally:
        eigen.unlink(missing_ok=True)
    if not 0 <= (time.time() if jetzt is None else jetzt) - zeit <= GILT_S:
        return None
    return {"zeit": zeit, "zahl": zahl, "echt": echt, "grund": grund}


def zeile(d: dict) -> str:
    """Eine Zeile für den Chat, auch ohne KI verständlich."""
    n = sum(d["zahl"].values())
    teile = [f"{d['zahl'][k]} {name}" for k, name in FELDER if d["zahl"][k]]
    return f"🛡 Überprüfung fertig: {n} Alarm{'e' if n != 1 else ''}" + (f" · {' · '.join(teile)}" if teile else "")


def auftrag(d: dict) -> str:
    """Nachricht an die KI im Chat."""
    from .regeln import BESCHREIBUNG
    z = [f"{zeile(d)} (Stand {time.strftime('%d.%m. %H:%M', time.localtime(d['zeit']))})."]
    if d["echt"]:
        z.append("Echte Auffälligkeit bei: " + ", ".join(BESCHREIBUNG[r] for r in d["echt"]) + ".")
    if d["grund"] == NIEMAND:
        z.append("Die Prüfung lief nicht durch: Kein Cloud-Modell war erreichbar. " + _REST)
    elif d["grund"] == FEHLER:
        z.append("Die Prüfung brach mit einem Fehler ab. " + _REST)
    z.append("Das ist keine neue Nachricht des Nutzers: Er hat die Überprüfung am Wache-Symbol gestartet und wartet auf "
             "das Ergebnis. Sag ihm jetzt in zwei bis vier Sätzen, ob alles in Ordnung ist oder etwas offen blieb. Nenne "
             "nur diese Zahlen und rate nichts dazu. Rufe dafür kein Werkzeug auf; Einzelheiten zeigst du mit "
             "wache_alarme, wenn er danach fragt.")
    return "\n".join(z)
