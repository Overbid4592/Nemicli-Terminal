"""suchnah.py – verzeihende Suche: findet „Wissenskarten“ auch bei „Wissenkarten“ oder „wisenskart“."""
from __future__ import annotations

import difflib
import re

NAH_AB = 0.8                           # Ähnlichkeit zweier Wörter, ab der sie als dasselbe gelten
MIN_LAENGE = 4                         # kürzere Wörter müssen genau stimmen
FUELL = frozenset("der die das den dem ein eine ich wie was wo man mein meine mir und oder ist fuer mit bei im in am an "
                  "zu auf von kann mache machen".split())


def _wort(w: str, text: str, schatz: list[str]) -> float:
    if w in text:
        return 1.0
    if len(w) < MIN_LAENGE:
        return 0.0
    bestes = 0.0
    for v in schatz:
        for ziel in ({v, v[:len(w)], v[:len(w) + 1]} if len(v) > len(w) else {v}):       # auch halb getippt
            m = difflib.SequenceMatcher(None, w, ziel)
            if m.real_quick_ratio() >= NAH_AB and m.quick_ratio() >= NAH_AB:
                bestes = max(bestes, m.ratio())
    return bestes if bestes >= NAH_AB else 0.0


def naehe(frage: str, text: str) -> float:
    """0 = passt nicht, bis 1. Beide Texte in Suchform (klein, ohne Umlaute). Füllwörter zählen nicht; von
    mehreren Wörtern muss mehr als die Hälfte passen."""
    alle = re.findall(r"[a-z0-9]+", frage)
    woerter = [w for w in alle if w not in FUELL] or alle
    if not woerter:
        return 0.0
    schatz = [v for v in re.findall(r"[a-z0-9]+", text) if len(v) >= MIN_LAENGE - 1]
    werte = [_wort(w, text, schatz) for w in woerter]
    if sum(1 for x in werte if x) * 2 <= len(werte):
        return 0.0
    return sum(werte) / len(werte)
