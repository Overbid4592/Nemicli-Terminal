"""loraserie.py – Bilderserien zum Trainieren einer LoRA, unabhängig von einem Charakter.

Der Nutzer beschreibt frei, was die LoRA lernen soll und wie es aussieht. Die KI macht daraus ein englisches Motiv und
passende Abwandlungen (Blickwinkel, Licht, Umgebung): so lernt die LoRA das Motiv und nicht das Drumherum. Ohne KI wird
der eingegebene Text mit wechselnden Seeds gemalt. Die Bilder liegen unter Profile/<Name>/Bilder/LoRA-Serien/<serie>/
(eigene Gruppe in der Galerie), daneben serie.json mit {was, rahmen, gesicht} – Prüfung, Bildtexte und Auslöser der LoRA
richten sich danach.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

ORDNER = "LoRA-Serien"
ANGABEN = "serie.json"
ANZAHL, ANZAHL_MIN, ANZAHL_MAX = 25, 4, 60
TEXT_MAX = 600
MOTIV_MAX, VARIANTE_MAX = 150, 200              # das Motiv steht im Auslöser (loraablage.AUSLOESER_MAX)

SYSTEM = """Du planst eine Bilderserie, aus der eine Bild-LoRA lernt. Antworte NUR mit einem JSON-Objekt:
{"motiv": "...", "gesicht": true, "varianten": ["...", "..."]}
- motiv: englischer Bildausschnitt mit genau dem, was der Nutzer nennt, samt Aussehen, höchstens 20 Wörter. Nichts dazuerfinden, nichts
  weglassen. Personen sind erwachsen und erfunden.
- gesicht: true nur, wenn das Gesicht zum Gewünschten gehört.
- varianten: genau so viele kurze englische Angaben, wie verlangt sind, alle verschieden. Jede ändert nur Blickwinkel,
  Abstand, Licht oder Umgebung, passend zum Motiv – nie das Motiv selbst."""


def _kurz(text, grenze: int = TEXT_MAX) -> str:
    return " ".join(str(text or "").split())[:grenze].strip(" .,;")


def frage(was: str, aussehen: str, anzahl: int) -> str:
    return f"Was die LoRA lernen soll: {_kurz(was)}\nAussehen: {_kurz(aussehen) or 'offen'}\nAnzahl Varianten: {anzahl}"


def ohne_ki(was: str, aussehen: str) -> dict:
    """Plan nur aus dem eingegebenen Text; Abwechslung kommt dann allein vom Seed."""
    return {"motiv": ", ".join(t for t in (_kurz(was), _kurz(aussehen)) if t)[:MOTIV_MAX], "gesicht": False, "varianten": []}


def plan_lesen(antwort: str) -> dict | None:
    """{motiv, gesicht, varianten} aus der Antwort der KI – None, wenn kein brauchbares JSON darin steht."""
    m = re.search(r"\{.*\}", str(antwort or ""), re.S)
    try:
        d = json.loads(m.group(0)) if m else None
    except ValueError:
        return None
    if not isinstance(d, dict) or not (motiv := _kurz(d.get("motiv"), MOTIV_MAX)):
        return None
    roh = d.get("varianten")
    varianten = [v for x in (roh if isinstance(roh, list) else []) if isinstance(x, str) and (v := _kurz(x, VARIANTE_MAX))]
    return {"motiv": motiv, "gesicht": d.get("gesicht") is True, "varianten": list(dict.fromkeys(varianten))}


def prompts(plan: dict, anzahl: int) -> list[str]:
    """`anzahl` Prompts. Gehört kein Gesicht dazu, füllt das Motiv das Bild – „a person“ holte sonst ein Porträt herbei."""
    vorn = (f"Photo of an adult person, {plan['motiv']}." if plan["gesicht"]
            else f"Detail photo of an adult, {plan['motiv']}, filling the entire frame.")
    varianten = plan["varianten"]
    return [vorn + (f" {varianten[i % len(varianten)]}." if varianten else "") for i in range(anzahl)]


def anlegen(was: str, plan: dict) -> Path:
    """Neuer Ordner der Serie mit ihren Angaben."""
    import profilordner
    name = re.sub(r"[^\w -]+", "", _kurz(was, 40)).strip() or "Serie"
    basis = profilordner.ordner("Bilder") / ORDNER
    stempel = time.strftime("%Y-%m-%d_%H-%M")
    d, n = basis / f"{name}_{stempel}", 2
    while d.exists():
        d, n = basis / f"{name}_{stempel}_{n}", n + 1
    d.mkdir(parents=True)
    (d / ANGABEN).write_text(json.dumps({"was": _kurz(was), "rahmen": plan["motiv"], "gesicht": plan["gesicht"]},
                                        ensure_ascii=False, indent=1), encoding="utf-8")
    return d


def ist_serie(pfad) -> bool:
    return ORDNER in Path(pfad).parts


def angaben(pfade) -> dict | None:
    """Angaben der Serie, wenn alle Bilder zum selben Wunsch gehören (auch aus mehreren Durchgängen) – sonst None."""
    funde = []
    for d in dict.fromkeys(Path(p).parent for p in pfade):
        try:
            a = json.loads((d / ANGABEN).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(a, dict) or not a.get("rahmen"):
            return None
        funde.append(a)
    if not funde or len({str(a.get("was") or a["rahmen"]).lower() for a in funde}) != 1:
        return None
    return {"bereich": str(funde[0].get("was") or ""), "rahmen": str(funde[0]["rahmen"]),
            "gesicht": bool(funde[0].get("gesicht", True))}
