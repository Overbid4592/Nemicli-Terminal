"""Bausteine der angedockten Kugel: Knöpfe der Randleiste, Rahmen und rotes Zeichen des Auges, Bereich aufziehen.

Rahmen und Zeichen sind durchklickbar. Der Rahmen liegt auf dem Rand des Bereichs (auge.RAND_PX), den das Foto
auslässt; das Zeichen blinkt immer, solange das Auge offen ist, und hat keinen Schalter."""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QCursor, QFont, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import QAbstractButton, QWidget

from . import auge as A
from .oberflaeche import THEME

KNOPF = 34
LANG_MS = 600                    # so lange aufs Auge drücken schließt es
BLITZ_S = 1.4                    # so lange leuchtet das Zeichen nach einem Foto hell
KNOEPFE = (                      # Name, Zeichen, Tipp
    ("auge", "", "Auge auf · nochmal klicken: nächster Bereich · lang drücken oder Rechtsklick: zu"),
    ("bereich", "＋", "Bereich selbst aufziehen, den sie sehen darf"),
    ("rahmen", "", "Rahmen zeigen oder ausblenden"),
    ("chat", "💬", "Chatfenster"),
    ("foto", "📸", "Bildschirmfoto zeigen und etwas dazu fragen"),
    ("malen", "🎨", "Etwas malen lassen"),
    ("wache", "🛡", "Wache-Fenster"),
)
_OBEN = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)


class Knopf(QAbstractButton):
    """Runder Knopf der Randleiste. Das Auge ist gemalt: Es blinzelt und schaut zur Maus."""
    lang = Signal()                                     # lang gedrückt oder Rechtsklick (nur beim Auge benutzt)

    def __init__(self, name: str, zeichen: str, tipp: str, eltern: QWidget) -> None:
        super().__init__(eltern)
        self.name, self.zeichen = name, zeichen
        self.an = False                                 # Auge offen · Rahmen sichtbar
        self.wartet = False                             # Auge offen, gerade verdeckt
        self.deckung = 1.0
        self.farbe = QColor(THEME["pink"])
        self._hell = 0.0
        self._lid = 0.0                                 # 0 zu … 1 offen, weich
        self.setFixedSize(QSize(KNOPF, KNOPF))
        self.setToolTip(tipp)
        self.setAccessibleName(tipp)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._lange = QTimer(self)
        self._lange.setSingleShot(True)
        self._lange.setInterval(LANG_MS)
        self._lange.timeout.connect(self._war_lang)
        self._verbraucht = False

    def _war_lang(self) -> None:
        self._verbraucht = True
        self.lang.emit()

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.RightButton:
            self.lang.emit()
            return
        self._verbraucht = False
        if self.name == "auge":
            self._lange.start()
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e) -> None:
        self._lange.stop()
        if self._verbraucht:                            # der lange Druck war schon die Handlung
            self._verbraucht = False
            self.setDown(False)
            return
        super().mouseReleaseEvent(e)

    def ticken(self, dt: float) -> None:
        ziel = 1.0 if self.underMouse() else 0.0
        self._hell += (ziel - self._hell) * min(1.0, dt * 10)
        ziel = 0.0 if not self.an else 0.35 if self.wartet else 1.0
        if self.an and not self.wartet and time.monotonic() % 5.2 < 0.14:
            ziel = 0.0                                  # Blinzeln
        self._lid += (ziel - self._lid) * min(1.0, dt * 16)
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(max(0.0, min(1.0, self.deckung)))
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        grund = QColor(self.farbe if self.an else QColor(THEME["flaeche2"]))
        grund.setAlpha(int((70 if self.an else 150) + 60 * self._hell))
        p.setPen(QPen(QColor(self.farbe), 1.2 + self._hell) if self.an or self._hell > 0.05 else Qt.PenStyle.NoPen)
        p.setBrush(grund)
        p.drawEllipse(r)
        m = r.center()
        if self.name == "auge":
            self._auge(p, m, r.width() * 0.34)
        elif self.name == "rahmen":
            q = r.width() * 0.25
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(THEME["text"]), 2, Qt.PenStyle.SolidLine if self.an else Qt.PenStyle.DotLine))
            p.drawRoundedRect(QRectF(m.x() - q * 1.15, m.y() - q, q * 2.3, q * 2), 3, 3)
        else:
            f = QFont("Segoe UI Emoji" if self.name != "bereich" else "Segoe UI")
            f.setPixelSize(17 if self.name != "bereich" else 19)
            p.setFont(f)
            p.setPen(QColor(THEME["text"]))
            p.drawText(QRectF(self.rect()), Qt.AlignmentFlag.AlignCenter, self.zeichen)
        p.end()

    def _auge(self, p: QPainter, m: QPointF, b: float) -> None:
        h = b * 0.78 * self._lid
        form = QPainterPath(QPointF(m.x() - b, m.y()))
        form.quadTo(QPointF(m.x(), m.y() - 2 * h + 0.1), QPointF(m.x() + b, m.y()))
        form.quadTo(QPointF(m.x(), m.y() + 2 * h + (1 - self._lid) * b * 0.9), QPointF(m.x() - b, m.y()))
        stift = QPen(QColor(THEME["text"]), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        if self._lid < 0.12:                            # zu: ein Lid mit Wimpern
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(stift)
            lid = QPainterPath(QPointF(m.x() - b, m.y() - 1))
            lid.quadTo(QPointF(m.x(), m.y() + b * 0.9), QPointF(m.x() + b, m.y() - 1))
            p.drawPath(lid)
            for w in (-0.55, 0.0, 0.55):
                x, y = m.x() + w * b, m.y() + b * (0.42 - 0.3 * abs(w))
                p.drawLine(QPointF(x, y), QPointF(x + w * 3.5, y + 3.5))
            return
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawPath(form)
        maus = self.mapFromGlobal(QCursor.pos())
        dx, dy = maus.x() - m.x(), maus.y() - m.y()
        weit = max(1.0, math.hypot(dx, dy))
        blick = min(1.0, weit / 200)
        iris = QPointF(m.x() + dx / weit * b * 0.38 * blick, m.y() + dy / weit * b * 0.2 * blick)
        p.save()
        p.setClipPath(form)
        p.setBrush(QColor(self.farbe))
        p.drawEllipse(iris, b * 0.5, b * 0.5)
        p.setBrush(QColor("#14101f"))
        p.drawEllipse(iris, b * 0.25, b * 0.25)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(iris + QPointF(-b * 0.15, -b * 0.17), b * 0.1, b * 0.1)
        p.restore()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(stift)
        p.drawPath(form)


class _Durchklick(QWidget):
    """Einblendung über allem, die keine Maus und keinen Fokus nimmt."""

    def __init__(self) -> None:
        super().__init__(None, _OBEN | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._takt = QTimer(self)
        self._takt.setInterval(40)
        self._takt.setTimerType(Qt.TimerType.PreciseTimer)
        self._takt.timeout.connect(self.update)

    def showEvent(self, e) -> None:
        self._takt.start()
        super().showEvent(e)

    def hideEvent(self, e) -> None:
        self._takt.stop()
        super().hideEvent(e)


class Zeichen(_Durchklick):
    """Roter Punkt ganz oben rechts: blinkt, solange sie zusieht; heller Blitz bei jedem Foto."""
    FARBE = (255, 40, 50)
    RECHTS = 13                                         # Abstand der Punktmitte vom Rand
    ruht = False                                        # leiser Punkt ohne Blinken

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(44, 44)
        self._blitz = 0.0

    def zeigen(self, schirm: QRect) -> None:
        self.move(schirm.right() - self.width() + 1, schirm.top())
        if not self.isVisible():
            self.show()

    def blitz(self) -> None:
        self._blitz = time.time()
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        m = QPointF(self.width() - self.RECHTS, 13)              # neben dem Schließen-Kreuz großer Fenster, nicht darauf
        puls = 0.0 if self.ruht else 0.5 + 0.5 * math.sin(time.time() * math.tau / 1.6)
        rot, gruen, blau = self.FARBE
        t = (time.time() - self._blitz) / BLITZ_S
        hell = 1.0 - t if 0 <= t < 1 else 0.0
        weit = 12 + 18 * hell
        schein = QRadialGradient(m, weit)
        schein.setColorAt(0.0, QColor(rot, gruen, blau, int((40 if self.ruht else 130) + 60 * puls * (1 - hell) + 60 * hell)))
        schein.setColorAt(1.0, QColor(rot, gruen, blau, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(schein))
        p.drawEllipse(m, weit, weit)
        p.setPen(QPen(QColor(255, 255, 255, 220), 1.2))
        p.setBrush(QColor(*(int(k + (225 - k) * hell) if k < 225 else k for k in self.FARBE), int(120 + 135 * max(puls, hell))))
        p.drawEllipse(m, 5.5 + 1.5 * hell, 5.5 + 1.5 * hell)
        p.end()


class MikroZeichen(Zeichen):
    """Grüner Punkt links neben dem roten: blinkt, solange das Mikrofon offen ist (/voice call); leise, solange das
    Gespräch läuft, das Mikrofon aber zu ist."""
    FARBE = (40, 220, 110)
    RECHTS = 31


class Rahmen(_Durchklick):
    """Leuchtender Rand um den Bereich, den sie sieht. Er liegt innerhalb von auge.RAND_PX, also nie auf dem Foto."""

    def __init__(self) -> None:
        super().__init__()
        self.farben = ("#22d3ee", "#a855f7", "#ec4899")
        self.kraeftig_bis = 0.0

    def zeigen(self, r: QRect) -> None:
        if self.geometry() != r:
            self.setGeometry(r)
        if not self.isVisible():
            self.show()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rest = self.kraeftig_bis - time.time()
        p.setOpacity(0.55 + 0.45 * max(0.0, min(1.0, rest)))
        fluss = (time.time() * 0.12) % 1.0
        v = QLinearGradient(-fluss * self.width(), 0, (1 - fluss) * self.width(), self.height() * 0.4)
        v.setSpread(QLinearGradient.Spread.RepeatSpread)
        for pos, c in ((0.0, self.farben[0]), (0.33, self.farben[1]), (0.66, self.farben[2]), (1.0, self.farben[0])):
            v.setColorAt(pos, QColor(c))
        p.setBrush(Qt.BrushStyle.NoBrush)
        # RAND_PX sind Windows-Pixel; der breiteste Strich endet einen Punkt vor dem Bildausschnitt
        dick = max(2.0, A.RAND_PX / (self.devicePixelRatioF() or 1.0) - 1.0)
        for breite, deckung in ((dick, 0.25), (dick * 0.4, 1.0)):
            stift = QPen(QBrush(v), breite)
            stift.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
            p.save()
            p.setOpacity(p.opacity() * deckung)
            p.setPen(stift)
            h = dick / 2
            p.drawRect(QRectF(self.rect()).adjusted(h, h, -h, -h))
            p.restore()
        p.end()


class Auswahl(QWidget):
    """Bereich mit der Maus aufziehen, über den ganzen Bildschirm; Esc oder Rechtsklick bricht ab."""
    gewaehlt = Signal(QRect)                            # Qt-Koordinaten des Desktops
    abgebrochen = Signal()

    def __init__(self, schirm: QRect) -> None:
        super().__init__(None, _OBEN)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(QCursor(Qt.CursorShape.CrossCursor))
        self.setGeometry(schirm)
        self._von: QPoint | None = None
        self._bis = QPoint()

    def _wahl(self) -> QRect:
        return QRect(self._von, self._bis).normalized() if self._von is not None else QRect()

    def mousePressEvent(self, e) -> None:
        if e.button() != Qt.MouseButton.LeftButton:
            self.abgebrochen.emit()
            return
        self._von = self._bis = e.position().toPoint()
        self.update()

    def mouseMoveEvent(self, e) -> None:
        if self._von is not None:
            self._bis = e.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, e) -> None:
        if e.button() != Qt.MouseButton.LeftButton or self._von is None:
            return
        self._bis = e.position().toPoint()
        self.gewaehlt.emit(self._wahl().translated(self.geometry().topLeft()))

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Escape:
            self.abgebrochen.emit()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self._wahl()
        feld = QPainterPath()
        feld.addRect(QRectF(self.rect()))
        if not w.isEmpty():
            loch = QPainterPath()
            loch.addRect(QRectF(w))
            feld = feld.subtracted(loch)
            p.fillRect(w, QColor(0, 0, 0, 1))           # nicht ganz leer, sonst fällt die Maus hindurch
        p.fillPath(feld, QColor(12, 8, 24, 130))
        if not w.isEmpty():
            p.setPen(QPen(QColor(THEME["pink"]), 2))
            p.drawRect(w)
        f = QFont("Segoe UI", 13, QFont.Weight.DemiBold)
        p.setFont(f)
        kasten = QRectF(self.width() / 2 - 250, 40, 500, 44)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(20, 14, 34, 235))
        p.drawRoundedRect(kasten, 22, 22)
        p.setPen(QColor(THEME["text"]))
        p.drawText(kasten, Qt.AlignmentFlag.AlignCenter, "Zieh auf, was ich sehen darf  ·  Esc bricht ab")
        p.end()


def schirm_bei(punkt: QPoint) -> QRect:
    s = QGuiApplication.screenAt(punkt) or QGuiApplication.primaryScreen()
    return s.geometry()
