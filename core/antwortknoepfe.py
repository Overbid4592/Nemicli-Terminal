"""antwortknoepfe.py – Antworten zum Anklicken im Desktop-Fenster (/gui).

Die Persönlichkeit darf ans Ende ihrer Antwort eine Zeile `[[Knöpfe: A | B | C]]` setzen. Das Fenster zeigt die
Antworten als Knöpfe unter der Nachricht; ein Klick schickt den Text, als wäre er getippt. Die Zeile selbst wird
nirgends angezeigt. Tippen bleibt immer möglich.
"""
from __future__ import annotations

import re

MAX = 3                                   # höchstens so viele Knöpfe
LAENGE_MAX = 60                           # Zeichen je Knopf

HINWEIS = ("\n\n[Hinweis des Fensters: Endet deine Antwort mit einer Frage, auf die es wenige klare Antworten gibt, "
           "darfst du in die letzte Zeile bis zu drei kurze Antworten aus Sicht des Nutzers setzen, in deinen eigenen "
           "Worten: [[Knöpfe: erste | zweite | dritte]]. Sonst lass die Zeile weg. Er kann immer auch selbst tippen.]")

_ZEILE = re.compile(r"\s*\[\[\s*Kn(?:ö|oe)pfe\s*:([^\]\n]*)\]\]\s*$", re.IGNORECASE)
_WOERTER = ("knöpfe:", "knoepfe:")


def trennen(text: str) -> tuple[str, list[str]]:
    """(Text ohne die Knopf-Zeile, Knöpfe). Ohne Zeile: unverändert und keine Knöpfe."""
    text = str(text or "")
    m = _ZEILE.search(text)
    if not m:
        return text, []
    knoepfe = []
    for teil in m.group(1).split("|"):
        t = " ".join(teil.split()).strip(" \"'„“")
        if t and t not in knoepfe:
            knoepfe.append(t[:LAENGE_MAX])
    return text[:m.start()].rstrip(), knoepfe[:MAX]


def ohne(text: str) -> str:
    """Für die Anzeige während des Schreibens: die Knopf-Zeile, auch eine erst halb geschriebene, ausblenden."""
    text = str(text or "")
    rest, _ = trennen(text)
    if rest != text:
        return rest
    i = text.rfind("[[")
    if i < 0:
        return text[:-1].rstrip() if text.endswith("[") else text
    kopf = text[i + 2:].lstrip().lower()
    if "]]" not in kopf and any(w.startswith(kopf) or kopf.startswith(w) for w in _WOERTER):
        return text[:i].rstrip()
    return text
