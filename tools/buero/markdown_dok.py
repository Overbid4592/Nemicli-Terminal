"""markdown_dok.py – Markdown → textmodell.Dokument ohne Oberfläche (für .docx/.odt/.rtf aus einer Aufgabe)."""
from __future__ import annotations

import re

from buero.textmodell import Absatz, Dokument, Lauf, Linie, Tabelle

_STIL = re.compile(r"\*\*(.+?)\*\*|__(.+?)__|(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])|`([^`]+)`|\[([^\]]+)\]\((https://[^)\s]+)\)")
_LISTE = re.compile(r"^(\s*)(?:[-*+•]|(\d+)[.)])\s+(?:\[([ xX])\]\s+)?(.*)$")


def laeufe(text: str) -> list[Lauf]:
    raus, i = [], 0
    for m in _STIL.finditer(text):
        if m.start() > i:
            raus.append(Lauf(text[i:m.start()]))
        fett, fett2, kursiv, code, link, url = m.groups()
        raus.append(Lauf(fett or fett2, fett=True) if fett or fett2 else Lauf(kursiv, kursiv=True) if kursiv else
                    Lauf(code, code=True) if code else Lauf(link, link=url))
        i = m.end()
    if text[i:]:
        raus.append(Lauf(text[i:]))
    return raus


def dokument(md: str) -> Dokument:
    """Überschriften, Absätze, Listen, Checkboxen, Zitate, Tabellen, Linien. Jede Zeile bleibt eine eigene Zeile –
    bei Briefen zählen Adresse und Absätze; eine leere Zeile bleibt als leerer Absatz."""
    bloecke: list = []
    zeilen = str(md or "").replace("\r\n", "\n").strip("\n").split("\n")
    i = 0
    while i < len(zeilen):
        z = zeilen[i]
        if z.lstrip().startswith("|") and i + 1 < len(zeilen) and re.fullmatch(r"\s*\|?[\s:|-]*-[\s:|-]*", zeilen[i + 1]):
            tab = Tabelle()
            while i < len(zeilen) and zeilen[i].lstrip().startswith("|"):
                if not re.fullmatch(r"\s*\|[\s:|-]*-[\s:|-]*", zeilen[i]):
                    kopf = not tab.zeilen
                    tab.zeilen.append([[Absatz([Lauf(l.text, fett=True) for l in laeufe(c.strip())] if kopf
                                               else laeufe(c.strip()))]
                                       for c in zeilen[i].strip().strip("|").split("|")])
                i += 1
            bloecke.append(tab)
            continue
        if m := re.match(r"^(#{1,6})\s+(.*)$", z):
            bloecke.append(Absatz(laeufe(m.group(2)), stufe=len(m.group(1))))
        elif re.fullmatch(r"\s*([-*_])(\s*\1){2,}\s*", z):
            bloecke.append(Linie())
        elif m := _LISTE.match(z):
            bloecke.append(Absatz(laeufe(m.group(4)), liste="zahl" if m.group(2) else "punkt",
                                  ebene=min(5, len(m.group(1).expandtabs(4)) // 2),
                                  aufgabe="" if m.group(3) is None else "offen" if m.group(3) == " " else "erledigt"))
        elif z.startswith(">"):
            bloecke.append(Absatz(laeufe(z.lstrip("> ")), zitat=True))
        else:
            bloecke.append(Absatz(laeufe(z.rstrip())))
        i += 1
    return Dokument(bloecke)
