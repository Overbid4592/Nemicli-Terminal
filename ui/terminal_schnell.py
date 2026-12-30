"""terminal_schnell.py – schnelle Wege durch pyte für das Terminal-Fenster.

pyte prüft Steuerfolgen Zeichen für Zeichen und baut für jede Zelle ein neues Objekt. Eine Oberfläche in Echtfarben
schickt vor fast jedem Wort eine Farbfolge; bei großen Fenstern hielt das Einlesen das Zeichnen auf. `Strom` erkennt
vollständige CSI-Folgen in einem Schritt, `SchnellText` schreibt einfachen Text zeilenweise mit gemerkten Zellen.
Alles andere (geteilte Folgen, private Modi, Emojis, Umbruch, Einfügemodus) geht unverändert durch pyte – das
Ergebnis ist in jedem Fall dasselbe.
"""

from __future__ import annotations

import re

import pyte
import pyte.charsets
import pyte.modes

_CSI = re.compile(r"\x1b\[([0-9;]*)([A-Za-z@`])")
# Zeichen mit genau einer Zelle, die nie Teil einer Graphem-Gruppe sind: ASCII, lateinische Buchstaben, Rahmen, Blöcke
_EINFACH = re.compile(r"[\x20-\x7e\u00c0-\u017f\u2500-\u259f]+")
STILE_MAX = 512                       # so viele Farb-Kombinationen bleiben gemerkt
FOLGEN_MAX = 4096


class SchnellText:
    """Vor den Bildschirm gemischt: `draw` für einfachen Text, der in die Zeile passt."""

    def draw(self, data: str) -> None:
        c = self.cursor
        x, n = c.x, len(data)
        if (x + n > self.columns or not n or self.charset or self.g0_charset is not pyte.charsets.LAT1_MAP
                or pyte.modes.IRM in self.mode or not _EINFACH.fullmatch(data)):
            super().draw(data)
            return
        stile = self.__dict__.setdefault("_zellen_je_stil", {})
        zellen = stile.get(c.attrs)
        if zellen is None:
            if len(stile) >= STILE_MAX:
                stile.clear()
            zellen = stile[c.attrs] = {}
        for z in data:
            if z not in zellen:
                zellen[z] = c.attrs._replace(data=z)
        self.buffer[c.y].update(zip(range(x, x + n), map(zellen.__getitem__, data)))
        c.x = x + n
        self.dirty.add(c.y)


class Strom(pyte.Stream):
    """pyte.Stream mit direktem Weg für vollständige CSI-Folgen ohne private Kennung."""

    def attach(self, screen) -> None:
        super().attach(screen)
        self._befehle = {z: getattr(screen, name) for z, name in self.csi.items()}
        self._sgr: dict[tuple, object] = {}

    def feed(self, data: str) -> None:
        if self.listener is None:
            raise RuntimeError("Listener is not set")
        send, zeichnen = self._send_to_parser, self.listener.draw
        text, folge = self._text_pattern.match, _CSI.match
        grund = self._taking_plain_text           # True: der Parser steht zwischen zwei Folgen
        laenge, ab = len(data), 0
        while ab < laenge:
            if grund:
                if (m := text(data, ab)) is not None:
                    ab = m.end()
                    zeichnen(m.group())
                    continue
                if (m := folge(data, ab)) is not None and m.group(2) in self._befehle:
                    ab = m.end()
                    self._ausfuehren(m.group(1), m.group(2))
                    continue
            grund = send(data[ab])
            ab += 1
        self._taking_plain_text = grund

    def _ausfuehren(self, roh: str, befehl: str) -> None:
        if befehl != "m":
            self._befehle[befehl](*[min(int(w or 0), 9999) for w in roh.split(";")])
            return
        c = self.listener.cursor
        k = (roh, c.attrs, self.listener.default_char)
        nachher = self._sgr.get(k)
        if nachher is None:
            self._befehle["m"](*[min(int(w or 0), 9999) for w in roh.split(";")])
            if len(self._sgr) >= FOLGEN_MAX:
                self._sgr.clear()
            self._sgr[k] = c.attrs
        else:
            c.attrs = nachher
