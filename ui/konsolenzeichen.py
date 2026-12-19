"""konsolenzeichen.py – zusammengesetzte Emojis vor der Konsole glätten, damit nichts verrutscht.

Windows' Pseudokonsole (ConPTY – darunter das eigene Terminal-Fenster und Windows Terminal) zählt manche
Zeichenfolgen breiter als rich/Textual: Flaggen (zwei Regional-Indikatoren), Folgen mit Verbinder (👩\u200d💻), Hauttöne
(👍🏻), Ziffern-Tasten (1️\u20e3) und Tag-Folgen. Füllt so eine Zeile die Breite aus, bricht sie in der Konsole um – in
der letzten Zeile rollt dann die ganze Ansicht eine Zeile hoch, und die Leisten stehen doppelt.

Dazu U+FE0F: Die Konsole zählt jedes Zeichen mit U+FE0F eine Zelle breiter als ohne – rich nur bei Emoji, die
dadurch breit werden (❤️, ⚙️). Hinter einem schon breiten Emoji (☕️ = 3 statt 2) oder einem Zeichen ohne Emoji-Form
(⇒️ = 2 statt 1) fällt es weg. Umgekehrt zählt die Konsole einige Zeichen schmaler als rich (☰, ⚊, Emoji aus
Unicode 16); sie bekommen einen gleich breiten Ersatz.

glaetten() ersetzt genau diese Gruppen breitengleich (nach rich gezählt): Flagge → Ländercode („DE“), Verbinder-Folge
→ ihr erstes Zeichen, Hautton und Tasten-Kappe weg; fehlt Breite, füllen Leerzeichen auf. Alles andere bleibt Byte
für Byte gleich.
"""
from __future__ import annotations

import functools
import re

_HEIKEL = re.compile(r"[\U0001F1E6-\U0001F1FF\u200d\U0001F3FB-\U0001F3FF\u20e3\U000E0020-\U000E007F]")
_FLAGGE = re.compile(r"[\U0001F1E6-\U0001F1FF]")
_STEUERZEICHEN = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_WEG = re.compile(r"[\U0001F3FB-\U0001F3FF\u20e3\U000E0020-\U000E007F]")
_VS16 = re.compile("([^\ufe0f])\ufe0f+")
# rich: zwei Zellen, Konsole: eine. Ersatz ist überall zwei Zellen breit.
_SCHMAL_ERSATZ = {**{chr(c): "≡ " for c in (*range(0x2630, 0x2638), *range(0x268A, 0x2690))},
                  **{chr(c): "□ " for c in (0x1FA89, 0x1FA8F, 0x1FABE, 0x1FAC6, 0x1FADC, 0x1FADF, 0x1FAE9)}}
_SCHMAL = re.compile("[" + "".join(_SCHMAL_ERSATZ) + "]")


@functools.lru_cache(maxsize=4096)
def _fe0f_weg(zeichen: str) -> bool:
    """Zählt die Konsole zeichen+U+FE0F anders als rich? (Konsole: Breite des Zeichens + 1)"""
    from rich.cells import cell_len
    return cell_len(zeichen + "\ufe0f") != cell_len(zeichen) + 1


def _vs16(m: re.Match) -> str:
    zeichen = m.group(1)
    return zeichen if _fe0f_weg(zeichen) else zeichen + "\ufe0f"


def _buchstabe(m: re.Match) -> str:
    return chr(ord(m.group(0)) - 0x1F1E6 + ord("A"))


def _ersatz(gruppe: str, breite: int) -> str:
    from rich.cells import cell_len
    if "\u20e3" in gruppe:                                    # Tasten-Kappe: nur das Zeichen auf der Taste
        neu = gruppe[0]
    else:
        neu = _WEG.sub("", gruppe.split("\u200d")[0])
        neu = _FLAGGE.sub(_buchstabe, neu)
    neu = neu or "?"
    w = cell_len(neu)
    if w > breite:
        neu = "?" * breite
    elif w < breite:
        neu += " " * (breite - w)
    return neu


def glaetten(text: str) -> str:
    """Text für die Konsole – nur heikle Gruppen geändert, breitengleich."""
    if not text:
        return text
    if _HEIKEL.search(text):
        text = _gruppen_glaetten(text)
    if "️" in text:
        text = _VS16.sub(_vs16, text)
    if _SCHMAL.search(text):
        text = _SCHMAL.sub(lambda m: _SCHMAL_ERSATZ[m.group(0)], text)
    return text


def _gruppen_glaetten(text: str) -> str:
    """Flaggen, Verbinder-Folgen, Hauttöne, Tasten-Kappen und Tag-Folgen breitengleich ersetzen."""
    try:
        from rich.cells import split_graphemes
        spannen, _ = split_graphemes(text)
    except Exception:
        return text
    teile: list[str] = []
    ende = 0
    for a, e, w in spannen:
        if steuer := _STEUERZEICHEN.search(text, a, e):      # rich zählt das ESC dahinter zur Gruppe
            e = steuer.start()
        gruppe = text[a:e]
        if _HEIKEL.search(gruppe):
            teile.append(text[ende:a])
            teile.append(_ersatz(gruppe, w))
            ende = e
    teile.append(text[ende:])
    return "".join(teile)


def treiber_glaetten() -> None:
    """Die Ausgabe des Textual-Treibers unter Windows über glaetten() leiten (einmal je Prozess)."""
    try:
        from textual.drivers import windows_driver as W
    except Exception:
        return
    alt = W.WindowsDriver.write
    if getattr(alt, "_glatt", False):
        return

    def write(self, data: str) -> None:
        alt(self, glaetten(data))

    write._glatt = True
    W.WindowsDriver.write = write
