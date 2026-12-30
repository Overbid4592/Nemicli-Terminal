"""markdown_dok.py – Markdown → textmodell.Dokument ohne Oberfläche (für .docx/.odt/.rtf aus einer Aufgabe)."""
from __future__ import annotations

import re

from buero.textmodell import Absatz, Dokument, Lauf, Linie, Tabelle

_STIL = re.compile(r"\*\*(.+?)\*\*|__(.+?)__|(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])|`([^`]+)`|\[([^\]]+)\]\((https://[^)\s]+)\)")
_LISTE = re.compile(r"^(\s*)(?:[-*+•]|(\d{1,9})[.)])\s+(?:\[([ xX])\]\s+)?(.*)$")
_MONAT = re.compile(r"(?i)(?:januar|jänner|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember)\b")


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
    bei Briefen zählen Adresse und Absätze; eine leere Zeile bleibt als leerer Absatz.

    Eine Nummer wird nur zur Liste, wenn sie bei 1 beginnt oder weiterzählt: Die Schreiber nummerieren selbst neu, aus
    „28. Dezember“ würde sonst „1. Dezember“."""
    bloecke: list = []
    zeilen = str(md or "").replace("\r\n", "\n").strip("\n").split("\n")
    nummern: dict[int, int] = {}                           # Ebene -> letzte Nummer der laufenden Liste
    leer = 0                                               # Leerzeilen in ihr: Geht sie weiter, fallen sie weg
    i = 0
    while i < len(zeilen):
        z = zeilen[i]
        if nummern and not z.strip():
            leer, i = leer + 1, i + 1
            continue
        punkt = _LISTE.match(z)
        if punkt and re.fullmatch(r"\s*([-*_])(\s*\1){2,}\s*", z):
            punkt = None                                   # Trennlinie
        ebene = min(5, len(punkt.group(1).expandtabs(4)) // 2) if punkt else 0
        if punkt and punkt.group(2):
            n = int(punkt.group(2))
            weiter = n == nummern.get(ebene, 0) + 1 and ebene in nummern
            if not weiter and (n != 1 or _MONAT.match(punkt.group(4))):
                punkt = None
        else:
            n, weiter = 0, False
        if not (punkt and nummern and (weiter or ebene > min(nummern))):
            if leer or not punkt:
                nummern.clear()
            bloecke += [Absatz([]) for _ in range(leer)]
        leer = 0
        if punkt:
            nummern = {e: k for e, k in nummern.items() if e < ebene or (e == ebene and not n)}
            nummern |= {ebene: n} if n else {}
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
        elif m := punkt:
            bloecke.append(Absatz(laeufe(m.group(4)), liste="zahl" if m.group(2) else "punkt", ebene=ebene,
                                  aufgabe="" if m.group(3) is None else "offen" if m.group(3) == " " else "erledigt"))
        elif z.startswith(">"):
            bloecke.append(Absatz(laeufe(z.lstrip("> ")), zitat=True))
        else:
            bloecke.append(Absatz(laeufe(z.rstrip())))
        i += 1
    return Dokument(bloecke)
