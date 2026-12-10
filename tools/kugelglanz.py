"""kugelglanz.py – gemeinsamer Glanz der Kugeln (Desktop-Kugel der Wache, OfficeAI in den Fenstern).

Glut (weicher Lichthof, atmet), Funken (kleine Lichter auf schrägen Bahnen um die Kugel) und die Kugel ohne Bild
(räumlich schattiert statt flachem Verlauf). Gemalt mit QPainter: die Desktop-Kugel läuft dauerhaft, Qt Quick
kostete dort Grafikspeicher und ein Mehrfaches an Rechenzeit.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QRadialGradient

FUNKEN_FARBEN = ("#22d3ee", "#a855f7")
KUGEL_FARBEN = ("#fae8ff", "#c084fc", "#7c3aed", "#2e1065")     # Glanzpunkt → Rand
# (Bahn als Anteil des Spielraums, Umläufe je Sekunde in Ruhe, Startwinkel, Größe in px)
BAHNEN = ((0.35, 0.050, 0.3, 2.4), (0.85, -0.035, 1.9, 1.8), (0.55, 0.042, 3.4, 2.9), (1.0, 0.028, 4.6, 2.0),
          (0.15, -0.055, 5.5, 2.6), (0.7, 0.031, 2.6, 1.6), (0.45, -0.046, 0.9, 2.2))
NEIGUNG = 0.78                       # Bahnen sind flache Ellipsen: die Kugel wirkt räumlich
ARBEIT_TEMPO = 4.0                   # beim Arbeiten kreisen die Funken so viel schneller


def _mit(farbe, alpha: float) -> QColor:
    c = QColor(farbe)
    c.setAlphaF(max(0.0, min(1.0, alpha)))
    return c


def glut_malen(p: QPainter, mitte: QPointF, r_innen: float, r_aussen: float, farbe, staerke: float) -> None:
    """Weicher Lichthof von r_innen (voll) nach r_aussen (aus). staerke 0 … 1."""
    if staerke <= 0.0 or r_aussen <= r_innen:
        return
    hof = QRadialGradient(mitte, r_aussen)
    innen = r_innen / r_aussen
    hof.setColorAt(0.0, _mit(farbe, 0.9 * staerke))
    hof.setColorAt(innen, _mit(farbe, 0.85 * staerke))
    hof.setColorAt(innen + (1 - innen) * 0.4, _mit(farbe, 0.35 * staerke))
    hof.setColorAt(1.0, _mit(farbe, 0.0))
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(hof)
    p.drawEllipse(mitte, r_aussen, r_aussen)
    p.restore()


def funken_lagen(mitte: QPointF, r_innen: float, r_aussen: float, t: float, tempo: float = 1.0) -> list:
    """(Punkt, Größe, Farbe, Funkeln 0 … 1, vorn) je Funke. Die Bahnen liegen zwischen r_innen und r_aussen;
    `vorn` ist False für die Hälfte der Bahn hinter der Kugel."""
    lagen = []
    raum = max(0.0, r_aussen - r_innen)
    for i, (anteil, umlauf, start, groesse) in enumerate(BAHNEN):
        w = start + math.tau * umlauf * tempo * t
        r = r_innen + anteil * raum
        punkt = QPointF(mitte.x() + math.cos(w) * r, mitte.y() + math.sin(w) * r * NEIGUNG)
        funkeln = 0.5 + 0.5 * math.sin(t * (1.7 + 0.3 * i) + start * 3)
        lagen.append((punkt, groesse, FUNKEN_FARBEN[i % 2], funkeln, math.sin(w) >= -0.2))
    return lagen


def funken_malen(p: QPainter, mitte: QPointF, r_innen: float, r_aussen: float, t: float, staerke: float,
                 tempo: float = 1.0, vorn: bool | None = None) -> None:
    """Funken malen; vorn=True/False malt nur die vordere bzw. hintere Hälfte (für Funken hinter der Kugel)."""
    if staerke <= 0.0:
        return
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    for punkt, groesse, farbe, funkeln, ist_vorn in funken_lagen(mitte, r_innen, r_aussen, t, tempo):
        if vorn is not None and ist_vorn != vorn:
            continue
        a = staerke * (0.45 + 0.55 * funkeln)
        schein = QRadialGradient(punkt, groesse * 2.6)
        schein.setColorAt(0.0, _mit("#ffffff", a))
        schein.setColorAt(0.25, _mit("#ffffff", a * 0.9))
        schein.setColorAt(0.45, _mit(farbe, a * 0.8))
        schein.setColorAt(1.0, _mit(farbe, 0.0))
        p.setBrush(schein)
        p.drawEllipse(punkt, groesse * 2.6, groesse * 2.6)
    p.restore()


def kugel_malen(p: QPainter, mitte: QPointF, r: float, farben=KUGEL_FARBEN) -> None:
    """Kugel ohne Bild: Glanzpunkt oben links, zum Rand hin dunkler, unten ein schwacher Gegenschein."""
    kreis = QPainterPath()
    kreis.addEllipse(mitte, r, r)
    licht = QRadialGradient(QPointF(mitte.x() - r * 0.32, mitte.y() - r * 0.38), r * 1.45)
    for pos, c in zip((0.0, 0.22, 0.62, 1.0), farben):
        licht.setColorAt(pos, QColor(c))
    p.save()
    p.fillPath(kreis, licht)
    gegen = QRadialGradient(QPointF(mitte.x() + r * 0.25, mitte.y() + r * 0.9), r * 0.9)
    gegen.setColorAt(0.0, _mit(farben[1], 0.35))
    gegen.setColorAt(1.0, _mit(farben[1], 0.0))
    p.setClipPath(kreis)
    p.fillPath(kreis, gegen)
    p.restore()
