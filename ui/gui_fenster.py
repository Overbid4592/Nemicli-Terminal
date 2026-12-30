"""gui_fenster.py – NemiCLIs Desktop-Oberfläche (PySide6, selbst gezeichnet).

Ein eigener Prozess, gestartet mit /gui aus einer laufenden Sitzung. Er verbindet
sich über die Named Pipe aus NEMICLI_GUI_PIPE / NEMICLI_GUI_KEY (gui_bruecke.py);
Chat, Modell, Werkzeuge und Gedächtnis bleiben in der Sitzung – das Fenster zeigt
nur an und schickt Eingaben. Nachrichten sind JSON.

Oben „Chat | Work“: Chat nur mit Bildern und Gedächtnis, Work mit allen Werkzeugen
(Nachfragen erscheinen als Karte). Farben liegen in FARBE, gezeichnet wird mit QPainter.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from multiprocessing.connection import Client
from pathlib import Path

from PySide6.QtCore import (QEasingCurve, QObject, QPoint, QPointF, QPropertyAnimation, QRectF, QSize, Qt, QTimer,
                            QUrl, Signal)
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QIcon, QImageReader, QKeySequence, QMovie, QShortcut,
                           QLinearGradient, QPainter, QPainterPath, QPalette, QPen, QPixmap, QRadialGradient,
                           QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument, QTextFormat,
                           QTextFrameFormat, QTextTable)
from PySide6.QtWidgets import (QAbstractButton, QApplication, QDialog, QFileDialog, QFrame, QGraphicsDropShadowEffect,
                               QGraphicsOpacityEffect,
                               QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QProgressBar, QScrollArea, QScrollBar,
                               QSizePolicy,
                               QStackedWidget, QStyle, QStyleOptionSlider, QTextBrowser, QVBoxLayout, QWidget)

MAX_NACHRICHT = 48 * 1024 * 1024
SPALTE = 760                                  # Breite der Chat-Spalte
ZITAT_MAX = 1500                              # so viel markierter Text geht in eine Nachfrage
BEFEHL_WARTEN_MS = 120                        # so lange nach dem Tippen, bis die /-Liste nachgefragt wird
RASTER_SPALTEN = 5                            # Bilder je Zeile in der Vorschau einer Serie
RASTER_SEITE = 136                            # Kantenlänge einer Vorschau im Raster

# Farben und Schrift kommen aus dem gemeinsamen Design (design.py) – hier für die Fenster, die sie von hier holen.
from design import FARBE, farbe, schrift, schrift_rolle, verlauf_farbe  # noqa: E402,F401

import antwortknoepfe  # noqa: E402

# Vorschläge des leeren Chats: (Zeichen, Text für die Eingabe, Titel, Linien-Symbol aus Nemi/Ikon.qml)
VORSCHLAEGE = {
    "chat": [("🎨", "Male mir ein Bild von einem Sonnenuntergang am Meer", "Mal mir ein Bild", "image"),
             ("🧠", "Woran erinnerst du dich von unserem letzten Gespräch?", "Weißt du noch?", "brain"),
             ("✦", "Erzähl mir etwas über dich", "Erzähl von dir", "spark"),
             ("💡", "Erklär mir etwas Spannendes, das ich noch nicht weiß", "Erklär mir etwas", "bulb")],
    "work": [("📂", "Schau dir den Arbeitsordner an und fasse ihn kurz zusammen", "Ordner ansehen", "archive"),
             ("🔎", "Suche in meinen Dateien nach Notizen zu einem Thema", "Notizen finden", "search"),
             ("🛡", "Wie geht es meinem System gerade?", "System prüfen", "gauge"),
             ("⌨", "Hilf mir, einen Fehler in meinem Code zu finden", "Hilf mir beim Code", "code")],
}

_BILDPFAD = re.compile(r"[A-Za-z]:\\[^\n\"<>|*?]+?\.(?:png|jpe?g|webp)", re.IGNORECASE)


def label(text: str = "", groesse: float = 10.5, farbname: str = "text", fett: bool = False,
          umbruch: bool = True) -> QLabel:
    lb = QLabel(text)
    lb.setFont(schrift(groesse, fett))
    pal = lb.palette()
    pal.setColor(QPalette.ColorRole.WindowText, farbe(farbname))
    lb.setPalette(pal)
    lb.setWordWrap(umbruch)
    lb.setTextFormat(Qt.TextFormat.PlainText)
    return lb


def vorschau(pfad: str, max_seite: int) -> QPixmap:
    """Bild verkleinert laden (liest nur so viel, wie nötig)."""
    leser = QImageReader(pfad)
    leser.setAutoTransform(True)
    groesse = leser.size()
    if groesse.isValid() and max(groesse.width(), groesse.height()) > max_seite:
        leser.setScaledSize(groesse.scaled(max_seite, max_seite, Qt.AspectRatioMode.KeepAspectRatio))
    return QPixmap.fromImage(leser.read())


# ---------------------------------------------------------------------------
# Verbindung zur Sitzung
# ---------------------------------------------------------------------------

class Leitung(QObject):
    ereignis = Signal(object)
    getrennt = Signal()

    def __init__(self, adresse: str, schluessel: bytes):
        super().__init__()
        self.conn = Client(adresse, family="AF_PIPE", authkey=schluessel)
        self._lock = threading.Lock()
        threading.Thread(target=self._lesen, name="gui-lesen", daemon=True).start()

    def _lesen(self) -> None:
        try:
            while True:
                roh = self.conn.recv_bytes(MAX_NACHRICHT)
                try:
                    ev = json.loads(roh.decode("utf-8"))
                except ValueError:
                    continue
                if isinstance(ev, dict):
                    self.ereignis.emit(ev)
        except (EOFError, OSError):
            self.getrennt.emit()

    def senden(self, auftrag: dict) -> None:
        daten = json.dumps(auftrag, ensure_ascii=False).encode("utf-8")
        with self._lock:
            try:
                self.conn.send_bytes(daten)
            except (OSError, ValueError):
                self.getrennt.emit()


# ---------------------------------------------------------------------------
# Bausteine
# ---------------------------------------------------------------------------

class Knopf(QAbstractButton):
    """Flacher Knopf: Symbol + Text, runder Hover-Hintergrund."""

    def __init__(self, text: str, symbol: str = "", parent=None, *, klein: bool = False, mitte: bool = False):
        super().__init__(parent)
        self.setText(text)
        self.symbol = symbol
        self.aktiv = False
        self.akzent = False
        self.klein = klein
        self.mitte = mitte
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(schrift(9.5 if klein else 10.5))
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def sizeHint(self) -> QSize:
        fm = self.fontMetrics()
        breite = fm.horizontalAdvance(self._anzeige())
        return QSize(breite + 26, 28 if self.klein else 34)

    def _anzeige(self) -> str:
        if self.symbol and self.text():
            return f"{self.symbol}   {self.text()}"
        return self.symbol or self.text()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(Qt.PenStyle.NoPen)
        if self.akzent and self.isEnabled():
            p.setBrush(verlauf_farbe(r))
            p.drawRoundedRect(r, 9, 9)
        elif self.aktiv or self.isDown() or (self.underMouse() and self.isEnabled()):
            p.setBrush(farbe("flaeche_hell" if (self.aktiv or self.isDown()) else "flaeche"))
            p.drawRoundedRect(r, 9, 9)
        hell = self.isEnabled() and (self.aktiv or self.akzent or self.underMouse())
        p.setPen(farbe("text") if hell else farbe("dim" if self.isEnabled() else "blass"))
        p.setFont(self.font())
        mitte = self.mitte or not self.text()
        rt = r.adjusted(4 if mitte else 12, 0, -6, 0)
        text = self.fontMetrics().elidedText(self._anzeige(), Qt.TextElideMode.ElideRight, int(rt.width()))
        ausricht = Qt.AlignmentFlag.AlignCenter if mitte else \
            (Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        p.drawText(rt, int(ausricht), text)


class RundKnopf(QAbstractButton):
    """Runder Knopf: „senden“ (Verlauf Cyan→Lila mit Pfeil) oder „plus“."""

    def __init__(self, art: str, parent=None):
        super().__init__(parent)
        self.art = art
        self.setFixedSize(34, 34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        m = r.center()
        if self.art == "senden":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(verlauf_farbe(r) if self.isEnabled() else farbe("flaeche_hell"))
            p.drawEllipse(r)
            stift = QPen(QColor("#ffffff") if self.isEnabled() else farbe("blass"), 2.2)
            stift.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(stift)
            p.drawLine(QPointF(m.x(), m.y() + 7), QPointF(m.x(), m.y() - 7))
            p.drawLine(QPointF(m.x() - 6, m.y() - 1), QPointF(m.x(), m.y() - 7))
            p.drawLine(QPointF(m.x() + 6, m.y() - 1), QPointF(m.x(), m.y() - 7))
            return
        if self.underMouse():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(farbe("flaeche_hell"))
            p.drawEllipse(r)
        stift = QPen(farbe("text"), 1.8)
        stift.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(stift)
        p.drawLine(QPointF(m.x() - 7, m.y()), QPointF(m.x() + 7, m.y()))
        p.drawLine(QPointF(m.x(), m.y() - 7), QPointF(m.x(), m.y() + 7))


class DuenneLeiste(QScrollBar):
    """Schmale Bildlaufleiste: nur ein runder Griff."""

    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Vertical, parent)
        self.setFixedWidth(10)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def paintEvent(self, _):
        if self.maximum() <= self.minimum():
            return
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        griff = self.style().subControlRect(QStyle.ComplexControl.CC_ScrollBar, opt,
                                            QStyle.SubControl.SC_ScrollBarSlider, self)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(farbe("rand" if not self.underMouse() else "blass"))
        r = QRectF(griff).adjusted(3, 2, -3, -2)
        p.drawRoundedRect(r, r.width() / 2, r.width() / 2)


class SanfterBereich(QScrollArea):
    """Rollbereich mit gleitendem Mausrad; Touchpads (Pixel-Schritte) scrollen direkt."""
    nutzer_ziel = Signal(int)                      # wohin der Nutzer gescrollt hat

    SCHRITT = 110                                  # Pixel je Rasterstufe des Mausrads

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setVerticalScrollBar(DuenneLeiste())
        self._anim = QPropertyAnimation(self.verticalScrollBar(), b"value", self)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def sanft_zu(self, ziel: int, dauer: int = 170) -> None:
        leiste = self.verticalScrollBar()
        ziel = max(leiste.minimum(), min(leiste.maximum(), int(ziel)))
        if self._anim.state() == QPropertyAnimation.State.Running:
            if self._anim.endValue() == ziel:
                return
            self._anim.stop()
        if ziel == leiste.value():
            return
        self._anim.setDuration(dauer)
        self._anim.setStartValue(leiste.value())
        self._anim.setEndValue(ziel)
        self._anim.start()

    def wheelEvent(self, e):
        leiste = self.verticalScrollBar()
        pixel = e.pixelDelta().y()
        if pixel:
            self._anim.stop()
            leiste.setValue(leiste.value() - pixel)
            ziel = leiste.value()
        else:
            laeuft = self._anim.state() == QPropertyAnimation.State.Running
            basis = int(self._anim.endValue()) if laeuft else leiste.value()
            ziel = max(leiste.minimum(), min(leiste.maximum(),
                                              int(basis - e.angleDelta().y() / 120 * self.SCHRITT)))
            self.sanft_zu(ziel)
        self.nutzer_ziel.emit(ziel)
        e.accept()


def rollbereich(inhalt: QWidget) -> SanfterBereich:
    s = SanfterBereich()
    s.setWidget(inhalt)
    s.setWidgetResizable(True)
    s.setFrameShape(QFrame.Shape.NoFrame)
    s.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    s.viewport().setAutoFillBackground(False)
    inhalt.setAutoFillBackground(False)
    return s


class Flaeche(QWidget):
    """Runde Fläche als Hintergrund für Karten und die Eingabe."""

    def __init__(self, parent=None, *, radius: float = 14, farbname: str = "flaeche", rand: bool = True):
        super().__init__(parent)
        self.radius = radius
        self.farbname = farbname
        self.rand = rand
        self.leuchten = False

    def paintEvent(self, _):
        # Glas: oben etwas heller als unten, feiner Rand, oben ein Lichtstreif
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        glas = QLinearGradient(r.topLeft(), r.bottomLeft())
        glas.setColorAt(0.0, farbe("flaeche_hell" if self.farbname == "flaeche" else self.farbname, 240))
        glas.setColorAt(1.0, farbe(self.farbname, 248))
        p.setBrush(glas)
        if self.leuchten:
            p.setPen(QPen(verlauf_farbe(r), 1.4))
        elif self.rand:
            p.setPen(QPen(farbe("rand"), 1))
        else:
            p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(r, self.radius, self.radius)
        if self.rand and r.width() > 2 * self.radius:
            p.setPen(QPen(QColor(255, 255, 255, 18), 1))
            p.drawLine(QPointF(r.left() + self.radius, r.top() + 1.0), QPointF(r.right() - self.radius, r.top() + 1.0))


class Logo(QWidget):
    """„NemiCLI“ in Cyan→Lila."""

    def __init__(self, groesse: float = 15, parent=None):
        super().__init__(parent)
        self.f = schrift(groesse, fett=True)
        self.setFixedHeight(int(groesse * 2.4))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pfad = QPainterPath()
        pfad.addText(QPointF(2, self.height() * 0.72), self.f, "NemiCLI")
        r = pfad.boundingRect()
        p.fillPath(pfad, verlauf_farbe(QRectF(r.left(), r.top(), r.width(), r.height() * 0.2)))


class Avatar(QWidget):
    """Runder Verlauf mit Anfangsbuchstaben."""

    def __init__(self, groesse: int = 30, parent=None):
        super().__init__(parent)
        self.setFixedSize(groesse, groesse)
        self.buchstabe = "N"

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(verlauf_farbe(r))                   # Verlauf-Ring, innen die Fläche
        p.drawEllipse(r)
        ring = max(2.0, self.width() / 14)
        p.setBrush(farbe("flaeche_hoch"))
        p.drawEllipse(r.adjusted(ring, ring, -ring, -ring))
        p.setPen(farbe("text"))
        p.setFont(schrift(self.width() / 2.8, fett=True))
        p.drawText(r, int(Qt.AlignmentFlag.AlignCenter), self.buchstabe)


class Umschalter(QWidget):
    """Pille mit zwei Hälften: Chat | Work."""
    gewechselt = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.teile = [("chat", "Chat"), ("work", "Work")]
        self.wert = "chat"
        self.setFixedSize(190, 36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def setzen(self, wert: str) -> None:
        if wert != self.wert:
            self.wert = wert
            self.update()
            self.gewechselt.emit(wert)

    def mousePressEvent(self, e):
        self.setzen(self.teile[0 if e.position().x() < self.width() / 2 else 1][0])

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(farbe("flaeche"))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        halb = r.width() / 2
        for i, (wert, text) in enumerate(self.teile):
            teil = QRectF(r.left() + i * halb, r.top(), halb, r.height()).adjusted(3, 3, -3, -3)
            gewaehlt = wert == self.wert
            if gewaehlt:
                p.setBrush(farbe("flaeche_hell"))
                p.setPen(QPen(verlauf_farbe(teil), 1))
                p.drawRoundedRect(teil, teil.height() / 2, teil.height() / 2)
            p.setPen(farbe("text" if gewaehlt else "dim"))
            p.setFont(schrift(10, fett=gewaehlt))
            p.drawText(teil, int(Qt.AlignmentFlag.AlignCenter), text)


class Tippen(QWidget):
    """Drei pulsierende Punkte, solange die KI arbeitet."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(56, 22)
        self.phase = 0
        self.uhr = QTimer(self)
        self.uhr.timeout.connect(self._weiter)

    def start(self):
        self.show()
        self.uhr.start(160)

    def stop(self):
        self.uhr.stop()
        self.hide()

    def _weiter(self):
        self.phase = (self.phase + 1) % 6
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(3):
            an = (self.phase // 2) == i
            p.setBrush(farbe("cyan" if an else "blass") if i < 2 else farbe("lila" if an else "blass"))
            d = 7 if an else 5
            p.drawEllipse(QPointF(10 + i * 16, 11), d / 2, d / 2)


# ---------------------------------------------------------------------------
# Inhalt der Chat-Spalte
# ---------------------------------------------------------------------------

class Markdown(QTextBrowser):
    """Antworttext: Markdown von Qt dargestellt, Höhe wächst mit dem Inhalt.

    Der Text kommt vom Modell und kann fremde Inhalte enthalten: kein HTML, keine
    nachgeladenen Ressourcen (ein file://-Pfad auf einen Netzrechner würde eine
    Windows-Anmeldung auslösen), Links öffnen nur mit http/https.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setOpenLinks(False)
        self.anchorClicked.connect(self._link)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFont(schrift_rolle("ki"))            # /schriftgröße ki
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Base, QColor(0, 0, 0, 0))
        pal.setColor(QPalette.ColorRole.Text, farbe("text"))
        pal.setColor(QPalette.ColorRole.Link, farbe("cyan"))
        self.setPalette(pal)
        self.viewport().setAutoFillBackground(False)
        self.document().setDocumentMargin(0)
        self.document().setUndoRedoEnabled(False)
        self.roh = ""
        self.selectionChanged.connect(self._auswahl_geaendert)

    def _chat_seite(self):
        """Die Chat-Seite darüber (zeigt die Markier-Leiste), sonst None."""
        w = self.parentWidget()
        while w is not None and not hasattr(w, "markiert_zeigen"):
            w = w.parentWidget()
        return w

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        cursor = self.textCursor()
        if cursor.hasSelection() and (chat := self._chat_seite()) is not None:
            ende = self.viewport().mapTo(chat, self.cursorRect(cursor).topLeft())
            chat.markiert_zeigen(cursor.selectedText().replace("\u2029", "\n"), ende, self)

    def _auswahl_geaendert(self) -> None:
        if not self.textCursor().hasSelection() and (chat := self._chat_seite()) is not None:
            chat.markiert_weg(self)

    def setzen(self, text: str) -> None:
        self.roh = text
        import pfadschutz                                # Windows-Pfade nicht als Markdown lesen
        self.document().setMarkdown(pfadschutz.schuetzen(text), QTextDocument.MarkdownFeature(
            QTextDocument.MarkdownFeature.MarkdownDialectGitHub.value
            | QTextDocument.MarkdownFeature.MarkdownNoHTML.value))
        markdown_gestalten(self.document())
        self._hoehe()

    def loadResource(self, typ, name):
        return None

    @staticmethod
    def _link(url: QUrl) -> None:
        if url.scheme().lower() in ("http", "https") and url.host():
            QDesktopServices.openUrl(url)

    def _hoehe(self):
        self.document().setTextWidth(max(50, self.viewport().width()))
        self.setFixedHeight(int(self.document().size().height()) + 6)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._hoehe()


def markdown_gestalten(doc: QTextDocument) -> None:
    """Abstände, Codeblöcke, Zitate, Code im Text und Tabellen in den Farben der Oberfläche – Qt setzt Markdown
    sonst ohne Luft und ohne Hintergründe. Ändert nur Formate, nie den Text."""
    cursor = QTextCursor(doc)
    cursor.beginEditBlock()
    fence = QTextFormat.Property.BlockCodeFence
    zitat = QTextFormat.Property.BlockQuoteLevel
    blk = doc.begin()
    while blk.isValid():
        alt = blk.blockFormat()
        fmt = QTextBlockFormat(alt)
        zeichen = None
        if alt.hasProperty(fence):
            fmt.setBackground(farbe("flaeche_hell"))
            fmt.setLeftMargin(0)
            fmt.setTextIndent(10)                     # je Codezeile ein Block: rückt jede Zeile ein
            fmt.setTopMargin(0 if blk.previous().blockFormat().hasProperty(fence) else 6)
            fmt.setBottomMargin(0 if blk.next().blockFormat().hasProperty(fence) else 8)
            zeichen = QTextCharFormat()
            zeichen.setForeground(farbe("cyan"))
        elif alt.hasProperty(zitat):
            fmt.setBackground(farbe("flaeche"))
            fmt.setLeftMargin(12)
            fmt.setTopMargin(4)
            fmt.setBottomMargin(6)
            zeichen = QTextCharFormat()
            zeichen.setForeground(farbe("dim"))
            zeichen.setFontItalic(True)
        elif alt.headingLevel():
            fmt.setTopMargin(10)
            fmt.setBottomMargin(4)
        elif blk.textList() is not None:
            fmt.setBottomMargin(2)
        elif QTextCursor(blk).currentTable() is None:
            fmt.setBottomMargin(6)
        if fmt != alt:
            cursor.setPosition(blk.position())
            cursor.setBlockFormat(fmt)
        if zeichen is not None:
            cursor.setPosition(blk.position())
            cursor.setPosition(blk.position() + blk.length() - 1, QTextCursor.MoveMode.KeepAnchor)
            cursor.mergeCharFormat(zeichen)
        else:                                          # `Code` im Fließtext
            it = blk.begin()
            while not it.atEnd():
                teil = it.fragment()
                if teil.isValid() and teil.charFormat().fontFixedPitch():
                    code = QTextCharFormat()
                    code.setBackground(farbe("flaeche_hell"))
                    code.setForeground(farbe("cyan"))
                    cursor.setPosition(teil.position())
                    cursor.setPosition(teil.position() + teil.length(), QTextCursor.MoveMode.KeepAnchor)
                    cursor.mergeCharFormat(code)
                it += 1
        blk = blk.next()
    for rahmen in doc.rootFrame().childFrames():
        if not isinstance(rahmen, QTextTable):
            continue
        tf = rahmen.format()
        tf.setBorder(1)
        tf.setBorderBrush(farbe("rand"))
        tf.setBorderStyle(QTextFrameFormat.BorderStyle.BorderStyle_Solid)
        tf.setBorderCollapse(True)
        tf.setCellPadding(6)
        tf.setCellSpacing(0)
        tf.setTopMargin(4)
        tf.setBottomMargin(8)
        rahmen.setFormat(tf)
        for z in range(rahmen.rows()):
            for s in range(rahmen.columns()):
                zelle = rahmen.cellAt(z, s)
                cf = zelle.format().toTableCellFormat()
                cf.setVerticalAlignment(QTextCharFormat.VerticalAlignment.AlignMiddle)
                if z == 0:
                    cf.setBackground(farbe("flaeche_hell"))
                zelle.setFormat(cf)
    cursor.endEditBlock()


class NutzerBlase(QWidget):
    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        zeile = QHBoxLayout(self)
        zeile.setContentsMargins(0, 6, 0, 6)
        zeile.addStretch(1)
        self.blase = QWidget()
        self.blase.paintEvent = self._malen
        innen = QVBoxLayout(self.blase)
        innen.setContentsMargins(16, 10, 16, 10)
        lb = label(text, 11, "text")
        lb.setFont(schrift_rolle("du"))                 # /schriftgröße du
        lb.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lb.setMaximumWidth(int(SPALTE * 0.68))
        innen.addWidget(lb)
        zeile.addWidget(self.blase)

    def _malen(self, _):
        p = QPainter(self.blase)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.blase.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(verlauf_farbe(r, "blase_a", "blase_b"))
        p.drawRoundedRect(r, 18, 18)


class KiBlock(QWidget):
    """Eine Antwort: aufklappbare Gedanken, Text, Antworten zum Anklicken, darunter Kopieren und Vorlesen."""
    vorlesen_wunsch = Signal(object)
    antwort_wahl = Signal(str)
    stimme_da = True                               # Stimme nicht „aus“ und ein Modell vorhanden

    def __init__(self, parent=None):
        super().__init__(parent)
        self.fertig = False
        self.gedanken_text = ""
        self.antwort = ""
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 8, 0, 8)
        v.setSpacing(6)
        self.gedanken_knopf = Knopf("Gedanken", "💭", klein=True)
        self.gedanken_knopf.clicked.connect(self._gedanken_umschalten)
        self.gedanken_knopf.hide()
        kopf = QHBoxLayout()
        kopf.setContentsMargins(0, 0, 0, 0)
        kopf.addWidget(self.gedanken_knopf)
        kopf.addStretch(1)
        v.addLayout(kopf)
        self.gedanken = label("", 9.5, "blass")
        self.gedanken.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.gedanken.hide()
        v.addWidget(self.gedanken)
        self.text = Markdown()
        v.addWidget(self.text)
        self.knoepfe_w = QWidget()                     # Antworten zum Anklicken (antwortknoepfe); Tippen bleibt
        self.knoepfe = QHBoxLayout(self.knoepfe_w)
        self.knoepfe.setContentsMargins(0, 2, 0, 2)
        self.knoepfe.setSpacing(8)
        self.knoepfe_w.hide()
        v.addWidget(self.knoepfe_w)
        self.leiste = QHBoxLayout()
        self.leiste.setContentsMargins(0, 0, 0, 0)
        self.kopieren = Knopf("Kopieren", "⧉", klein=True)
        self.kopieren.clicked.connect(self._kopieren)
        self.kopieren.hide()
        self.leiste.addWidget(self.kopieren)
        self.vorlesen = Knopf("Vorlesen", "🔊", klein=True)
        self.vorlesen.clicked.connect(lambda: self.vorlesen_wunsch.emit(self))
        self.vorlesen.hide()
        self.leiste.addWidget(self.vorlesen)
        self.leiste.addStretch(1)
        v.addLayout(self.leiste)
        self._uhr = QTimer(self)
        self._uhr.setSingleShot(True)
        self._uhr.timeout.connect(self._zeichnen)
        self._takt = 80                            # ms; wächst mit der Zeichendauer langer Antworten

    def denken(self, delta: str) -> None:
        self.gedanken_text += delta
        self.gedanken_knopf.show()
        self._planen()

    def schreiben(self, delta: str) -> None:
        self.antwort += delta
        self._planen()

    def _planen(self) -> None:
        if not self._uhr.isActive():
            self._uhr.start(self._takt)

    def _zeichnen(self) -> None:
        """Neu setzen, was seit dem letzten Takt kam. Dauert das Setzen länger (lange
        Antworten), wird seltener gezeichnet – das Fenster bleibt flüssig."""
        t0 = time.perf_counter()
        if self.gedanken.isVisible():
            self.gedanken.setText(self.gedanken_text[-4000:])
        if self.antwort:
            self.text.setzen(antwortknoepfe.ohne(self.antwort))
        dauer_ms = (time.perf_counter() - t0) * 1000
        self._takt = int(min(400, max(80, dauer_ms * 4)))

    def abschliessen(self, sauber: str | None) -> None:
        self._uhr.stop()
        self.fertig = True
        if sauber is not None:
            self.antwort = sauber
        self.antwort, knoepfe = antwortknoepfe.trennen(self.antwort)
        self.knoepfe_setzen(knoepfe)
        self.text.setzen(self.antwort)
        self.text.setVisible(bool(self.antwort.strip()))
        self.kopieren.setVisible(bool(self.antwort.strip()))
        self.vorlesen.setVisible(bool(self.antwort.strip()) and KiBlock.stimme_da)
        if self.gedanken_text:
            self.gedanken.setText(self.gedanken_text[-4000:])
            self.gedanken_knopf.setText(f"Gedanken ({len(self.gedanken_text) // 4} Token)")

    def knoepfe_setzen(self, texte: list[str]) -> None:
        """Antworten zum Anklicken unter der Nachricht; leer: keine. Ein Klick schickt den Text wie getippt."""
        while self.knoepfe.count():
            if (w := self.knoepfe.takeAt(0).widget()) is not None:
                w.deleteLater()
        for t in texte:
            k = self._antwort_knopf(t)
            k.clicked.connect(lambda _=False, t=t: self._knopf_gewaehlt(t))
            self.knoepfe.addWidget(k)
        self.knoepfe.addStretch(1)
        self.knoepfe_w.setVisible(bool(texte))

    def _antwort_knopf(self, text: str) -> QAbstractButton:
        k = Knopf(text, "💬", klein=True)
        k.akzent = True
        return k

    def _knopf_gewaehlt(self, text: str) -> None:
        self.knoepfe_setzen([])
        self.antwort_wahl.emit(text)

    def _gedanken_umschalten(self):
        if not self.gedanken.isVisible():
            self.gedanken.setText(self.gedanken_text[-4000:])
        self.gedanken.setVisible(not self.gedanken.isVisible())

    def liest(self, an: bool) -> None:
        self.vorlesen.setText("Stopp" if an else "Vorlesen")
        self.vorlesen.symbol = "⏹" if an else "🔊"
        self.vorlesen.update()

    def _kopieren(self):
        QApplication.clipboard().setText(self.antwort)
        self.kopieren.setText("Kopiert")
        QTimer.singleShot(1500, lambda: self.kopieren.setText("Kopieren"))


FILM_MS = 8000                  # so lange spielt ein bewegtes Bild im Chat, dann bleibt es stehen


class BildKachel(QLabel):
    geklickt = Signal(str)

    def __init__(self, pfad: str, seite: int, parent=None):
        super().__init__(parent)
        self.pfad = pfad
        self.seite = seite
        self.bild = vorschau(pfad, seite)
        self.film: QMovie | None = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if not self.bild.isNull():
            self.setFixedSize(self.bild.size())
            if Path(pfad).suffix.lower() in (".webp", ".gif"):
                self._film_laden()

    def _film_laden(self) -> None:
        """Bewegte Bilder spielen FILM_MS lang und bleiben dann stehen; Überfahren mit der Maus startet neu."""
        film = QMovie(self.pfad, parent=self)
        if film.frameCount() < 2:
            film.deleteLater()
            return
        self.film = film
        film.setScaledSize(self.bild.size())
        film.frameChanged.connect(self._film_bild)
        self.film_uhr = QTimer(self)
        self.film_uhr.setSingleShot(True)
        self.film_uhr.timeout.connect(film.stop)
        self._film_start()

    def _film_start(self) -> None:
        self.film.start()
        self.film_uhr.start(FILM_MS)

    def _film_bild(self, _nr: int) -> None:
        self.bild = self.film.currentPixmap()
        self.update()

    def enterEvent(self, e):
        if self.film is not None and self.film.state() == QMovie.MovieState.NotRunning:
            self._film_start()
        super().enterEvent(e)

    def paintEvent(self, _):
        if self.bild.isNull():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pfad = QPainterPath()
        pfad.addRoundedRect(QRectF(self.rect()), 12, 12)
        p.setClipPath(pfad)
        p.drawPixmap(0, 0, self.bild)

    def mousePressEvent(self, _):
        self.geklickt.emit(self.pfad)


class MarkierLeiste(Flaeche):
    """Schwebende Leiste über markiertem Antworttext: nachfragen, erklären lassen, darüber sprechen."""
    gewaehlt = Signal(str)                             # "fragen" · "erklaeren" · "sprechen"

    def __init__(self, parent=None):
        super().__init__(parent, radius=14, farbname="flaeche_hoch")
        h = QHBoxLayout(self)
        h.setContentsMargins(6, 4, 6, 4)
        h.setSpacing(2)
        self.fragen = Knopf("Frag NemiCLI", "💬", klein=True)
        self.erklaeren = Knopf("Erklären lassen", "💡", klein=True)
        self.sprechen = Knopf("Drüber sprechen", "🗨", klein=True)
        for k, art in ((self.fragen, "fragen"), (self.erklaeren, "erklaeren"), (self.sprechen, "sprechen")):
            k.clicked.connect(lambda _=False, a=art: self.gewaehlt.emit(a))
            h.addWidget(k)
        self.quelle = None                             # das Textfeld mit der Auswahl
        self.zitat = ""
        self.hide()

    def name_setzen(self, name: str) -> None:
        self.fragen.setText(f"Frag {name}")
        self.adjustSize()


class BefehlListe(Flaeche):
    """Klick-Liste der /-Befehle über dem Eingabefeld: Befehl und kurze Beschreibung je Zeile."""
    gewaehlt = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent, radius=14, farbname="flaeche_hoch")
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(6, 6, 6, 6)
        self.v.setSpacing(2)
        self.hide()

    def fuellen(self, eintraege: list[tuple[str, str]]) -> None:
        while self.v.count():
            if (w := self.v.takeAt(0).widget()) is not None:
                w.deleteLater()
        for befehl, beschreibung in eintraege:
            k = Knopf(f"{befehl}   {beschreibung}" if beschreibung else befehl, "⌨")
            k.setToolTip(beschreibung)
            k.clicked.connect(lambda _=False, b=befehl: self.gewaehlt.emit(b))
            self.v.addWidget(k)
        self.adjustSize()


class Karte(Flaeche):
    """Aktion, Ergebnis oder Nachfrage der KI."""
    antwort = Signal(object, str)

    def __init__(self, titel: str, symbol: str = "⚙", parent=None):
        super().__init__(parent, radius=16)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(14, 10, 14, 10)
        self.v.setSpacing(6)
        self.kopf = label(f"{symbol}  {titel}", 10, "dim")
        self.kopf.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.v.addWidget(self.kopf)

    def ergebnis(self, text: str, ok) -> list[str]:
        zeichen = {True: "✓", False: "✗"}.get(ok, "•")
        farbname = {True: "ok", False: "fehler"}.get(ok, "dim")
        kurz = text.strip()
        if len(kurz) > 900:
            kurz = kurz[:900] + " …"
        lb = label(f"{zeichen}  {kurz}" if kurz else zeichen, 9.5, farbname)
        lb.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.v.addWidget(lb)
        return [m.group(0) for m in _BILDPFAD.finditer(text or "") if Path(m.group(0)).is_file()]

    def frage(self, fid, optionen: list, vorschau_text: str | None) -> None:
        self.leuchten = True
        self.update()
        if vorschau_text:                              # vollständig wie im Terminal – nie gekürzt freigeben
            vs = QPlainTextEdit()
            vs.setReadOnly(True)
            vs.setFrameShape(QFrame.Shape.NoFrame)
            vs.setFont(QFont("Consolas", 9))
            vs.setVerticalScrollBar(DuenneLeiste())
            pal = vs.palette()
            pal.setColor(QPalette.ColorRole.Base, farbe("grund"))
            pal.setColor(QPalette.ColorRole.Text, farbe("dim"))
            vs.setPalette(pal)
            vs.setPlainText(vorschau_text)
            zeilen = len(vorschau_text.splitlines()) or 1
            vs.setFixedHeight(int(min(360, zeilen * vs.fontMetrics().lineSpacing() + 16)))
            self.v.addWidget(vs)
        zeile = QHBoxLayout()
        zeile.setContentsMargins(0, 4, 0, 0)
        self.knoepfe = []
        for i, (wert, text) in enumerate(optionen):
            k = Knopf(text, mitte=True, klein=True)
            k.akzent = i == 0
            k.clicked.connect(lambda _=False, w=wert, t=text: self._gewaehlt(fid, w, t))
            zeile.addWidget(k)
            self.knoepfe.append(k)
        zeile.addStretch(1)
        self.v.addLayout(zeile)

    def _gewaehlt(self, fid, wert: str, text: str) -> None:
        for k in self.knoepfe:
            k.setEnabled(False)
            k.akzent = False
            k.aktiv = k.text() == text
            k.update()
        self.leuchten = False
        self.update()
        self.antwort.emit(fid, wert)


class Fortschritt(Flaeche):
    def __init__(self, titel: str, parent=None):
        super().__init__(parent, radius=16)
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 10, 14, 12)
        self.text = label(titel, 10, "dim")
        v.addWidget(self.text)
        self.balken = QWidget()
        self.balken.setFixedHeight(6)
        self.balken.paintEvent = self._malen
        v.addWidget(self.balken)
        self.anteil = 0.0

    def setzen(self, text: str, anteil: float | None) -> None:
        self.text.setText(text)
        if anteil is not None:
            self.anteil = max(0.0, min(1.0, anteil))
        self.balken.update()

    def _malen(self, _):
        p = QPainter(self.balken)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.balken.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(farbe("flaeche_hell"))
        p.drawRoundedRect(r, 3, 3)
        if self.anteil > 0:
            voll = QRectF(r.left(), r.top(), r.width() * self.anteil, r.height())
            p.setBrush(verlauf_farbe(r))
            p.drawRoundedRect(voll, 3, 3)


EINBLENDEN_MS = 240


def einblenden(w: QWidget) -> None:
    """Neuer Eintrag im Chat blendet weich ein. Widgets mit eigenem Effekt (Schatten) bleiben, wie sie sind."""
    if w.graphicsEffect() is not None:
        return
    effekt = QGraphicsOpacityEffect(w)
    effekt.setOpacity(0.0)
    w.setGraphicsEffect(effekt)
    anim = QPropertyAnimation(effekt, b"opacity", w)
    anim.setDuration(EINBLENDEN_MS)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    anim.finished.connect(lambda: w.setGraphicsEffect(None))       # danach ohne Effekt: zeichnet schneller
    anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)


class AufgabenKarte(Fortschritt):
    """Laufende Hintergrund-Aufgabe: Titel, Stand und Balken, rechts ⏹ zum Anhalten."""
    anhalten = Signal(int)

    def __init__(self, nr: int, parent=None):
        super().__init__("", parent)
        self.nr = nr
        zeile = QHBoxLayout()
        zeile.setContentsMargins(0, 0, 0, 0)
        self.layout().removeWidget(self.text)
        zeile.addWidget(self.text, 1)
        self.halt = Knopf("Anhalten", "⏹", klein=True)
        self.halt.setToolTip("Aufgabe anhalten – Fertiges bleibt")
        self.halt.clicked.connect(lambda: self.anhalten.emit(self.nr))
        zeile.addWidget(self.halt)
        self.layout().insertLayout(0, zeile)

    def anhaltbar(self, ja: bool) -> None:
        self.halt.setVisible(ja)


class TodoKarte(Flaeche):
    """Todo-Liste der Runde wie der gelbe Kasten im Terminal: Ziel, Punkte, der aktuelle mit ▶."""

    def __init__(self, parent=None):
        super().__init__(parent, radius=16)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(14, 10, 14, 12)
        self.v.setSpacing(4)
        self.kopf = label("", 10, "warn", fett=True)
        self.v.addWidget(self.kopf)
        self.ziel = label("", 10, "text")
        self.v.addWidget(self.ziel)
        self.punkte = label("", 10, "dim")
        self.punkte.setTextFormat(Qt.TextFormat.RichText)
        self.v.addWidget(self.punkte)
        self.schluessel = ""

    def setzen(self, d: dict) -> None:
        import html
        self.kopf.setText(f"🟨  Todo · {d.get('erledigt', 0)}/{d.get('gesamt', 0)} erledigt")
        self.ziel.setText(f"🎯  {d['ziel']}" if d.get("ziel") else "")
        self.ziel.setVisible(bool(d.get("ziel")))
        zeilen = []
        for p in d.get("punkte") or []:
            text = html.escape(f"{p.get('zeichen', '')} {p.get('nr')}. {p.get('text', '')}")
            if p.get("gestrichen"):
                text = f"<s>{text}</s>"
            if p.get("dran"):
                text = f"<b style='color:{FARBE['warn']}'>▶ {text}</b>"
            else:
                text = f"&nbsp;&nbsp;&nbsp;{text}"
            zeilen.append(text)
        self.punkte.setText("<br>".join(zeilen))


_AMPEL_FARBE = {"gruen": "ok", "gelb": "warn", "grau": "blass", "warn": "fehler"}


class WebKarte(Flaeche):
    """Suche oder Lesen im Netz: erst eine lebendige Zeile (Radar, Sekunden), dann Treffer-Karten bzw. die Seite.
    Alle Texte kommen bereinigt aus webanzeige und werden nur als reiner Text gesetzt (label: PlainText)."""

    def __init__(self, info: dict, parent=None):
        super().__init__(parent, radius=16)
        import webanzeige
        self.WA = webanzeige
        self.info = info
        self.beginn = time.monotonic()
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(14, 10, 14, 10)
        self.v.setSpacing(6)
        self.kopf = label("", 10, "cyan", fett=True, umbruch=False)
        self.v.addWidget(self.kopf)
        self.leuchten = True
        self._uhr = QTimer(self)
        self._uhr.timeout.connect(self._ticken)
        self._uhr.start(150)
        self._ticken()

    def _ticken(self) -> None:
        s = time.monotonic() - self.beginn
        zusatz = f"  ·  {self.info['zusatz']}" if self.info.get("zusatz") else ""
        self.kopf.setText(f"{self.info.get('symbol') or '🌐'}  {self.info.get('verb') or ''}   "
                          f"{self.WA.radar(s)}   {self.info.get('ziel') or ''}{zusatz}  ·  {_sek_text(s)}")

    def _stopp(self) -> None:
        self._uhr.stop()
        self.leuchten = False
        self.update()

    def fertig(self, daten: dict, sekunden) -> None:
        self._stopp()
        zeit = f"  ·  {_sek_text(sekunden)}" if isinstance(sekunden, (int, float)) else ""
        if daten.get("art") == "lesen":
            self.kopf.setText(f"📖  gelesen  ·  {self.WA.lese_zeile(daten)}{zeit}")
            zeile = QHBoxLayout()
            zeile.setSpacing(8)
            punkt = label(self.WA.AMPEL.get(daten.get("ampel"), self.WA.AMPEL["grau"])[0], 9.5,
                          _AMPEL_FARBE.get(daten.get("ampel"), "blass"), umbruch=False)
            zeile.addWidget(punkt)
            text = f"„{daten['titel']}“" if daten.get("titel") else self.WA.AMPEL.get(daten.get("ampel"),
                                                                                     self.WA.AMPEL["grau"])[1]
            zeile.addWidget(label(text, 9.5, "dim"), 1)
            self.v.addLayout(zeile)
            return
        self.kopf.setText(f"🔎  {self.WA.kopf(daten)}   „{daten.get('suche', '')}“{zeit}")
        if not daten.get("treffer"):
            self.v.addWidget(label("keine Treffer", 9.5, "dim"))
            return
        for z in daten["treffer"]:
            self.v.addWidget(self._treffer(z))
        if (leg := self.WA.legende(daten)):
            self.v.addWidget(label(leg, 8.5, "blass"))

    def _treffer(self, z: dict) -> QWidget:
        w = Flaeche(radius=12, farbname="flaeche_hell", rand=False)
        h = QHBoxLayout(w)
        h.setContentsMargins(10, 6, 10, 6)
        h.setSpacing(10)
        nr = label(str(z["nr"]), 9, "blass", umbruch=False)
        nr.setFixedWidth(14)
        h.addWidget(nr, 0, Qt.AlignmentFlag.AlignTop)
        h.addWidget(label(self.WA.AMPEL.get(z["ampel"], self.WA.AMPEL["grau"])[0], 9.5,
                          _AMPEL_FARBE.get(z["ampel"], "blass"), umbruch=False), 0, Qt.AlignmentFlag.AlignTop)
        spalte = QVBoxLayout()
        spalte.setSpacing(1)
        spalte.addWidget(label(z["titel"], 10, "text", fett=True))
        unten = z["host"]
        if z["ampel"] in ("gelb", "warn"):
            unten += f"  ·  {self.WA.AMPEL[z['ampel']][1]}"
        spalte.addWidget(label(unten, 9, _AMPEL_FARBE["warn"] if z["ampel"] == "warn" else "cyan"))
        if z["auszug"]:
            spalte.addWidget(label(f"„{z['auszug']}“", 9, "dim"))
        h.addLayout(spalte, 1)
        return w

    def fehler(self, text: str, ok) -> None:
        """Ohne Anzeige-Daten (Fehler, gesperrt): die Meldung wie bei jeder anderen Aktion."""
        self._stopp()
        self.kopf.setText(f"{self.info.get('symbol') or '🌐'}  {self.info.get('verb') or ''}   "
                          f"{self.info.get('ziel') or ''}")
        kurz = (text or "").strip()
        kurz = kurz[:900] + " …" if len(kurz) > 900 else kurz
        self.v.addWidget(label(f"{'✗' if ok is False else '•'}  {kurz}", 9.5, "fehler" if ok is False else "dim"))


def _sek_text(s: float) -> str:
    s = max(0.0, float(s))
    if s < 10:
        return f"{s:.1f} s".replace(".", ",")
    return f"{int(s)} s" if s < 60 else f"{int(s) // 60}m {int(s) % 60:02d}s"


class RechercheLeiste(Flaeche):
    """Schritt-Leiste der Recherche: Plan · Suchen · Lesen · Bericht, mit Zählern, Radar und Zeit."""

    def __init__(self, parent=None):
        super().__init__(parent, radius=16)
        import webanzeige
        self.WA = webanzeige
        self.stand: dict = {"phase": "plan"}
        self.beginn = time.monotonic()
        self.ende: float | None = None
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 10, 14, 12)
        v.setSpacing(6)
        self.kopf = label("🧭  Recherche", 10, "cyan", fett=True, umbruch=False)
        v.addWidget(self.kopf)
        self.punkte = QWidget()
        self.punkte.setFixedHeight(16)
        self.punkte.paintEvent = self._malen
        v.addWidget(self.punkte)
        self.namen = label("", 9, "dim", umbruch=False)
        v.addWidget(self.namen)
        self.leuchten = True
        self._uhr = QTimer(self)
        self._uhr.timeout.connect(self._zeigen)
        self._uhr.start(200)
        self._zeigen()

    def setzen(self, stand: dict) -> None:
        self.stand = dict(stand or {})
        if self.stand.get("phase") == "fertig":
            self.ende = time.monotonic()
            self._uhr.stop()
            self.leuchten = False
            self.update()
        self._zeigen()

    def _zeigen(self) -> None:
        s = (self.ende or time.monotonic()) - self.beginn
        rest = f"  ·  {self.stand.get('quellen', 0)} Quellen" if self.stand.get("phase") == "fertig" else ""
        self.kopf.setText(f"🧭  Recherche{rest}  ·  {_sek_text(s)}")
        self.namen.setText("   ·   ".join(f"{n} {z}".strip() for n, _zu, z in self.WA.schritt_zustand(self.stand)))
        self.punkte.update()

    def _malen(self, _):
        p = QPainter(self.punkte)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        schritte = self.WA.schritt_zustand(self.stand)
        r = QRectF(self.punkte.rect())
        n = len(schritte)
        abstand = (r.width() - 16) / max(1, n - 1)
        mitte = r.center().y()
        puls = 0.5 + 0.5 * abs(((time.monotonic() * 1.6) % 2) - 1)
        for i, (_n, zustand, _z) in enumerate(schritte):
            x = 8 + i * abstand
            if i:
                p.setPen(QPen(farbe("ok") if zustand == "fertig" else farbe("rand"), 2))
                p.drawLine(QPointF(x - abstand + 8, mitte), QPointF(x - 8, mitte))
            p.setPen(Qt.PenStyle.NoPen)
            if zustand == "fertig":
                p.setBrush(farbe("ok"))
            elif zustand == "laeuft":
                p.setBrush(farbe("cyan", int(120 + 135 * puls)))
            else:
                p.setBrush(farbe("flaeche_hoch"))
            p.drawEllipse(QPointF(x, mitte), 6, 6)


class BildDialog(QDialog):
    """Bild groß ansehen; Klick oder Esc schließt. Mit `bewerten` darunter 👍/👎 wie im Atelier (/pic): Gründe zum
    Anklicken und eine eigene Beschreibung, dann geht {"op": "urteil", …} an die Sitzung."""

    def __init__(self, pfad: str, parent=None, bewerten=None):
        super().__init__(parent)
        self.pfad = pfad
        self.bewerten = bewerten
        self.wertung = ""
        self.setWindowTitle(Path(pfad).name)
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Window, farbe("grund"))
        self.setPalette(pal)
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 12, 12, 12)
        bildschirm = QApplication.primaryScreen().availableGeometry()
        anteil = 0.68 if bewerten else 0.8
        bild = BildKachel(pfad, int(min(bildschirm.width(), bildschirm.height()) * anteil))
        bild.geklickt.connect(lambda _: self.accept())
        v.addWidget(bild, alignment=Qt.AlignmentFlag.AlignCenter)
        if bewerten is not None:
            self._bewerten_bauen(v)
        _dunkler_rahmen(self)

    def _bewerten_bauen(self, v: QVBoxLayout) -> None:
        import atelier
        daumen = QHBoxLayout()
        daumen.addStretch(1)
        self.gut = Knopf("Gefällt mir", "👍")
        self.schlecht = Knopf("Gefällt mir nicht", "👎")
        for k, wert in ((self.gut, "gut"), (self.schlecht, "schlecht")):
            k.clicked.connect(lambda _=False, w=wert: self._waehlen(w))
            daumen.addWidget(k)
        daumen.addStretch(1)
        v.addLayout(daumen)
        self.grund_w = QWidget()
        g = QVBoxLayout(self.grund_w)
        g.setContentsMargins(0, 4, 0, 0)
        self.frage = label("", 10.5, "text", fett=True)
        g.addWidget(self.frage)
        raster = QGridLayout()
        raster.setSpacing(6)
        self.gruende: list[Knopf] = []
        for i, grund in enumerate(atelier.URTEIL_GRUENDE):
            k = Knopf(grund, klein=True, mitte=True)
            k.clicked.connect(lambda _=False, k=k: self._grund(k))
            raster.addWidget(k, i // 6, i % 6)
            self.gruende.append(k)
        g.addLayout(raster)
        self.beschreibung = QLineEdit()
        self.beschreibung.setFont(schrift(10.5))
        self.beschreibung.setMinimumHeight(34)
        self.beschreibung.setMaxLength(atelier.URTEIL_TEXT_MAX)
        self.beschreibung.returnPressed.connect(lambda: self._fertig(True))
        g.addWidget(self.beschreibung)
        unten = QHBoxLayout()
        unten.addStretch(1)
        abbruch = Knopf("Abbrechen", mitte=True)
        abbruch.clicked.connect(self.grund_w.hide)
        self.nur = Knopf("", mitte=True)
        self.nur.clicked.connect(lambda: self._fertig(False))
        speichern = Knopf("Speichern", "💾", mitte=True)
        speichern.akzent = True
        speichern.clicked.connect(lambda: self._fertig(True))
        for k in (abbruch, self.nur, speichern):
            unten.addWidget(k)
        g.addLayout(unten)
        self.grund_w.hide()
        v.addWidget(self.grund_w)

    def _waehlen(self, wertung: str) -> None:
        self.wertung = wertung
        gut = wertung == "gut"
        self.gut.aktiv, self.schlecht.aktiv = gut, not gut
        self.gut.update()
        self.schlecht.update()
        self.frage.setText("👍  Was gefällt dir?" if gut else "👎  Was gefällt dir nicht?")
        self.beschreibung.setPlaceholderText("Eigene Beschreibung, z. B. das Licht auf der Haut" if gut
                                             else "Eigene Beschreibung, z. B. die Hand hat sechs Finger")
        self.nur.setText("Nur 👍" if gut else "Nur 👎")
        self.grund_w.show()
        self.beschreibung.setFocus()

    @staticmethod
    def _grund(k: "Knopf") -> None:
        k.aktiv = not k.aktiv
        k.update()

    def _fertig(self, mit_grund: bool) -> None:
        if not self.wertung or self.bewerten is None:
            return
        gruende = [k.text() for k in self.gruende if k.aktiv] if mit_grund else []
        text = self.beschreibung.text().strip() if mit_grund else ""
        self.bewerten({"op": "urteil", "pfad": self.pfad, "wertung": self.wertung, "gruende": gruende, "text": text})
        self.accept()


# ---------------------------------------------------------------------------
# Eingabe
# ---------------------------------------------------------------------------

class Textfeld(QPlainTextEdit):
    abschicken = Signal()
    hoehe_neu = Signal()                               # Zeilenzahl geändert: Umgebung muss mitwachsen

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFont(schrift(11))
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Base, QColor(0, 0, 0, 0))
        pal.setColor(QPalette.ColorRole.Text, farbe("text"))
        pal.setColor(QPalette.ColorRole.PlaceholderText, farbe("blass"))
        self.setPalette(pal)
        self.viewport().setAutoFillBackground(False)
        self.document().setDocumentMargin(4)
        self.textChanged.connect(self._hoehe)
        self._hoehe()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if e.size().width() != e.oldSize().width():    # neuer Umbruch erst nach diesem Ereignis bekannt
            QTimer.singleShot(0, self, self._hoehe)

    def _hoehe(self):
        zeilen = max(1, min(8, int(self.document().size().height())))
        hoehe = int(zeilen * self.fontMetrics().lineSpacing() + 14)
        if hoehe != self.maximumHeight():
            self.setFixedHeight(hoehe)
            self.hoehe_neu.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (e.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.abschicken.emit()
            return
        super().keyPressEvent(e)


class Eingabe(QWidget):
    """Runde Eingabe mit +, Textfeld und Senden; darunter (Work) Ordner und Dateien."""
    senden = Signal(str)
    warnung = Signal(str)

    abgeschickt: dict | None = None                    # gesendeter Entwurf, bis die Sitzung den Zug annimmt

    def __init__(self, parent=None):
        super().__init__(parent)
        self.anhaenge: list[str] = []
        self.setAcceptDrops(True)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        self.chips = QHBoxLayout()
        self.chips.setContentsMargins(6, 0, 0, 0)
        self.chips.addStretch(1)
        v.addLayout(self.chips)
        self.pille = Flaeche(radius=24)
        schatten = QGraphicsDropShadowEffect(self.pille)   # schwebt über dem Chat
        schatten.setBlurRadius(36)
        schatten.setOffset(0, 10)
        schatten.setColor(QColor(0, 0, 0, 150))
        self.pille.setGraphicsEffect(schatten)
        zeile = QHBoxLayout(self.pille)
        zeile.setContentsMargins(10, 7, 8, 7)
        zeile.setSpacing(8)
        self.plus = RundKnopf("plus")
        self.plus.setToolTip("Bilder oder Dateien anhängen")
        self.plus.clicked.connect(self._waehlen)
        self.feld = Textfeld()
        self.feld.abschicken.connect(self._abschicken)
        self.feld.installEventFilter(self)
        self.knopf = RundKnopf("senden")
        self.knopf.clicked.connect(self._abschicken)
        zeile.addWidget(self.plus, alignment=Qt.AlignmentFlag.AlignBottom)
        zeile.addWidget(self.feld, 1)
        zeile.addWidget(self.knopf, alignment=Qt.AlignmentFlag.AlignBottom)
        v.addWidget(self.pille)
        self.extra = QHBoxLayout()
        self.extra.setContentsMargins(10, 0, 10, 0)
        self.ordner = Knopf("", "📁", klein=True)
        self.ordner.setEnabled(False)
        self.dateien = Knopf("Dateien", "📎", klein=True)
        self.dateien.clicked.connect(self._waehlen)
        self.extra.addWidget(self.ordner)
        self.extra.addWidget(self.dateien)
        self.extra.addStretch(1)
        self.extra_w = QWidget()
        self.extra_w.setLayout(self.extra)
        v.addWidget(self.extra_w)
        self.modus("chat")

    def eventFilter(self, obj, e):
        if obj is self.feld and e.type() in (e.Type.FocusIn, e.Type.FocusOut):
            self.pille.leuchten = e.type() == e.Type.FocusIn
            self.pille.update()
        return False

    def modus(self, wert: str, ordner: str = "", name: str = "NemiCLI") -> None:
        self.feld.setPlaceholderText(f"Mit {name} arbeiten …" if wert == "work" else f"Frag {name} …")
        self.extra_w.setVisible(wert == "work")
        if ordner:
            self.ordner.setText(Path(ordner).name or ordner)
            self.ordner.setToolTip(ordner)
            self.ordner.updateGeometry()

    def beschaeftigt(self, an: bool) -> None:
        self.knopf.setEnabled(not an)

    # -- Anhänge -------------------------------------------------------------
    def _waehlen(self):
        dateien, _ = QFileDialog.getOpenFileNames(self, "Anhängen")
        for d in dateien:
            self._anhaengen(d)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for url in e.mimeData().urls():
            if url.isLocalFile():
                self._anhaengen(url.toLocalFile())

    def _anhaengen(self, pfad: str) -> None:
        if pfad in self.anhaenge:
            return
        self.anhaenge.append(pfad)
        chip = Knopf(Path(pfad).name, "✕", klein=True)
        chip.aktiv = True
        chip.setToolTip("Entfernen")
        chip.clicked.connect(lambda _=False, c=chip, p=pfad: self._entfernen(c, p))
        self.chips.insertWidget(self.chips.count() - 1, chip)

    def _entfernen(self, chip, pfad):
        if pfad in self.anhaenge:
            self.anhaenge.remove(pfad)
        chip.deleteLater()

    def _abschicken(self):
        if not self.knopf.isEnabled():
            return
        text = self.feld.toPlainText().strip()
        # Anhänge gehen als Pfad wie beim Drag & Drop ins Terminal: die Sitzung liest
        # Text/PDF, wandelt Bildformate und nutzt bei Bedarf den Bildbeschreiber.
        pfade = [f'"{os.path.normpath(p)}"' for p in self.anhaenge if os.path.exists(p)]
        if len(pfade) < len(self.anhaenge):
            weg = ", ".join(Path(p).name for p in self.anhaenge if not os.path.exists(p))
            self.warnung.emit(f"Nicht mitgeschickt, die Datei gibt es nicht mehr: {weg}")
        if pfade:
            text = (text + "\n" + " ".join(pfade)).strip()
        if not text:
            return
        self.abgeschickt = self.entwurf()
        self.senden.emit(text)
        self._leeren()

    def entwurf(self) -> dict:
        """Was gerade in der Eingabe steht – zum Zurücklegen oder Mitnehmen in ein neues Fenster."""
        return {"text": self.feld.toPlainText(), "anhaenge": list(self.anhaenge)}

    def entwurf_setzen(self, e: dict) -> None:
        """Entwurf einsetzen; schon Getipptes bleibt dahinter stehen."""
        text = "\n".join(t for t in (e["text"], self.feld.toPlainText()) if t)
        if text != self.feld.toPlainText():
            self.feld.setPlainText(text)
            self.feld.moveCursor(QTextCursor.MoveOperation.End)
        for pfad in e["anhaenge"]:
            self._anhaengen(pfad)

    def angenommen(self) -> None:
        self.abgeschickt = None

    def zug_ende(self) -> None:
        """Zug zu Ende, ohne dass er je lief (z. B. kein Modell aktiv): die Nachricht kommt zurück."""
        e, self.abgeschickt = self.abgeschickt, None
        if e is not None:
            self.entwurf_setzen(e)

    def _leeren(self) -> None:
        self.feld.clear()
        for i in reversed(range(self.chips.count() - 1)):
            w = self.chips.itemAt(i).widget()
            if w is not None:
                w.deleteLater()
        self.anhaenge.clear()


# ---------------------------------------------------------------------------
# Seiten
# ---------------------------------------------------------------------------

class ChatSeite(QWidget):
    def __init__(self, fenster: "Fenster"):
        super().__init__()
        self.fenster = fenster
        self.aktuell: KiBlock | None = None
        self.karten: dict = {}
        self.fortschritt: Fortschritt | None = None
        self.aufgaben_karten: dict[int, Fortschritt] = {}   # laufende Hintergrund-Aufgaben nach Nummer
        self.todo: TodoKarte | None = None                  # Todo-Liste der laufenden Runde
        self._still = False                                 # True: neue Einträge ohne Einblenden (Verlauf laden)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 12)
        v.setSpacing(10)

        self.oben = QWidget()                       # Platzhalter: leerer Chat -> Eingabe mittig
        v.addWidget(self.oben, 1)
        self.gruss = self._gruss_bauen()
        v.addWidget(self.gruss)

        self.spalte = QWidget()
        self.liste = QVBoxLayout(self.spalte)
        self.liste.setContentsMargins(0, 18, 0, 18)
        self.liste.setSpacing(4)
        self.liste.addStretch(1)
        self.tippen = Tippen()
        self.tippen.hide()
        huelle = QWidget()
        h = QHBoxLayout(huelle)
        h.setContentsMargins(24, 0, 24, 0)
        h.addStretch(1)
        self.spalte.setMaximumWidth(SPALTE)
        self.spalte.setMinimumWidth(min(SPALTE, 420))
        h.addWidget(self.spalte, 10)
        h.addStretch(1)
        self.rollen = rollbereich(huelle)
        v.addWidget(self.rollen, 20)
        self._folgen = True
        leiste = self.rollen.verticalScrollBar()
        leiste.rangeChanged.connect(self._bereich_gewachsen)
        leiste.sliderMoved.connect(self._folgen_setzen)
        leiste.actionTriggered.connect(lambda _a: QTimer.singleShot(0, lambda: self._folgen_setzen(leiste.value())))
        self.rollen.nutzer_ziel.connect(self._folgen_setzen)

        self.eingabe = self._eingabe_bauen()
        self.eingabe.senden.connect(self.fenster.senden)
        self.eingabe.warnung.connect(lambda text: self.hinweis_zeile("⚠  " + text, "warn"))
        v.addWidget(self._mittig(self.eingabe))
        self.markier_leiste = MarkierLeiste(self)      # über markiertem Antworttext
        self.markier_leiste.gewaehlt.connect(self._markiert_gewaehlt)
        self.rollen.verticalScrollBar().valueChanged.connect(lambda _w: self.markier_leiste.hide())
        self.befehl_liste = BefehlListe(self)          # /-Befehle zum Anklicken über dem Eingabefeld
        self.befehl_liste.gewaehlt.connect(self._befehl_gewaehlt)
        self._befehl_uhr = QTimer(self)
        self._befehl_uhr.setSingleShot(True)
        self._befehl_uhr.timeout.connect(self._befehle_fragen)
        self.eingabe.feld.textChanged.connect(lambda: self._befehl_uhr.start(BEFEHL_WARTEN_MS))

        self.vorschlaege = self._vorschlaege_bauen()
        v.addWidget(self._mittig(self.vorschlaege))
        self.unten = QWidget()
        v.addWidget(self.unten, 1)
        # Ohne Umbruch: Mit heightForWidth hielte das Layout alte Höhen fest, und die wachsende Eingabe ragte
        # unten aus dem Fenster, statt den Chat nach oben zu schieben.
        self.hinweis = label("NemiCLI kann Fehler machen. Prüfe wichtige Infos.", 8.5, "blass", umbruch=False)
        self.hinweis.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.hinweis)
        self.leer(True)

    def _eingabe_bauen(self) -> Eingabe:
        return Eingabe()

    def _gruss_bauen(self) -> QWidget:
        gruss = QWidget()
        g = QHBoxLayout(gruss)
        g.addStretch(1)
        self.gruss_text = label("", 20, "text", umbruch=False)
        g.addWidget(self.gruss_text)
        g.addStretch(1)
        return gruss

    def _vorschlaege_bauen(self) -> QWidget:
        vorschlaege = QWidget()
        vv = QVBoxLayout(vorschlaege)
        vv.setContentsMargins(0, 8, 0, 0)
        vv.setSpacing(2)
        self.vorschlag_knoepfe = [Knopf("", "") for _ in range(3)]
        for k in self.vorschlag_knoepfe:
            k.clicked.connect(lambda _=False, k=k: self._vorschlag(k))
            vv.addWidget(k)
        return vorschlaege

    def _mittig(self, w: QWidget) -> QWidget:
        huelle = QWidget()
        h = QHBoxLayout(huelle)
        h.setContentsMargins(24, 0, 24, 0)
        h.addStretch(1)
        w.setMaximumWidth(SPALTE)
        h.addWidget(w, 10)
        h.addStretch(1)
        return huelle

    def _vorschlag(self, k: Knopf):
        self.vorschlag_nehmen(k.text())

    def vorschlag_nehmen(self, text: str) -> None:
        self.eingabe.feld.setPlainText(text)
        self.eingabe.feld.setFocus()

    @staticmethod
    def gruss_fuer(modus: str, name: str) -> str:
        return "Woran sollen wir arbeiten?" if modus == "work" else f"Bereit, wenn du es bist – {name} hört zu."

    def begruessung(self, modus: str, name: str) -> None:
        self.gruss_text.setText(self.gruss_fuer(modus, name))
        for k, (sym, text, *_) in zip(self.vorschlag_knoepfe, VORSCHLAEGE[modus]):
            k.setText(text)
            k.symbol = sym
            k.update()

    def leer(self, ja: bool) -> None:
        for w in (self.oben, self.unten, self.gruss, self.vorschlaege):
            w.setVisible(ja)
        self.rollen.setVisible(not ja)
        self.hinweis.setVisible(not ja)

    # -- Einträge -------------------------------------------------------------
    def _folgen_setzen(self, wert: int) -> None:
        """Der Nutzer hat gescrollt: unten = mitgleiten, weiter oben = stehen bleiben."""
        self._folgen = wert >= self.rollen.verticalScrollBar().maximum() - 60

    def _bereich_gewachsen(self, _unten: int, oben: int) -> None:
        if self._folgen:
            self.rollen.sanft_zu(oben, 140)

    def _hinzu(self, w: QWidget) -> None:
        self.leer(False)
        self.liste.insertWidget(self.liste.count() - 1, w)
        self.liste.removeWidget(self.tippen)
        self.liste.insertWidget(self.liste.count() - 1, self.tippen)
        if not self._still:
            einblenden(w)

    def ans_ende(self):
        """Sofort ans Ende und ab jetzt mitgleiten (Chat öffnen, Nachfrage)."""
        self._folgen = True
        leiste = self.rollen.verticalScrollBar()
        leiste.setValue(leiste.maximum())

    def leeren(self) -> None:
        while self.liste.count() > 1:
            w = self.liste.takeAt(0).widget()
            if w is not None and w is not self.tippen:
                w.deleteLater()
        self.liste.insertWidget(0, self.tippen)
        self.aktuell = None
        self.karten.clear()
        self.fortschritt = None
        self.aufgaben_karten.clear()
        self.todo = None

    def nutzer(self, text: str) -> None:
        if self.aktuell is not None:                   # Antworten zum Anklicken gelten nur bis zur nächsten Nachricht
            self.aktuell.knoepfe_setzen([])
        self.aktuell = None
        self._hinzu(self._nutzer_blase_bauen(text))

    def _nutzer_blase_bauen(self, text: str) -> QWidget:
        return NutzerBlase(text)

    def _ki_block_bauen(self) -> KiBlock:
        return KiBlock()

    def hinweis_zeile(self, text: str, farbname: str = "blass") -> None:
        lb = label(text, 9.5, farbname)
        lb.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._hinzu(lb)

    def ki(self) -> KiBlock:
        if self.aktuell is None or self.aktuell.fertig:
            self.aktuell = self._ki_block_bauen()
            self.aktuell.vorlesen_wunsch.connect(self.fenster.vorlesen)
            self.aktuell.antwort_wahl.connect(self.fenster.senden)
            self._hinzu(self.aktuell)
        return self.aktuell

    def bilder_zeigen(self, pfade: list[str]) -> None:
        for pfad in pfade[:4]:
            kachel = BildKachel(pfad, 360)
            kachel.geklickt.connect(self.fenster.bild_gross)
            self._hinzu(kachel)

    # -- Markierter Antworttext --------------------------------------------------
    def markiert_zeigen(self, zitat: str, punkt: QPoint, quelle=None) -> None:
        """Über der Auswahl die Leiste zeigen; `punkt`: Anfang der letzten markierten Zeile in Seitenkoordinaten,
        `quelle`: das Textfeld mit der Auswahl."""
        zitat = " ".join(zitat.split())[:ZITAT_MAX]
        if not zitat:
            return
        leiste = self.markier_leiste
        leiste.zitat = zitat
        leiste.quelle = quelle
        leiste.name_setzen(self.fenster.persona_name)
        leiste.adjustSize()
        x = max(8, min(punkt.x(), self.width() - leiste.width() - 8))
        y = punkt.y() - leiste.height() - 6
        leiste.move(x, y if y > 8 else punkt.y() + 28)
        leiste.show()
        leiste.raise_()

    def markiert_weg(self, quelle=None) -> None:
        if quelle is None or self.markier_leiste.quelle in (None, quelle):
            self.markier_leiste.hide()

    def _markiert_gewaehlt(self, art: str) -> None:
        """Nachfragen: Zitat ins Eingabefeld, weiter tippt der Nutzer. Erklären und Sprechen gehen gleich los."""
        zitat = self.markier_leiste.zitat
        self.markier_leiste.hide()
        if art == "fragen":
            feld = self.eingabe.feld
            feld.setPlainText(f"„{zitat}“\n")
            feld.moveCursor(QTextCursor.MoveOperation.End)
            feld.setFocus()
        elif art == "erklaeren":
            self.fenster.senden(f"Erklär mir das genauer: „{zitat}“")
        else:
            self.fenster.senden(f"Lass uns darüber sprechen: „{zitat}“")

    # -- /-Befehle ------------------------------------------------------------
    def _befehle_fragen(self) -> None:
        text = self.eingabe.feld.toPlainText()
        if text.startswith("/") and "\n" not in text and len(text) <= 200:
            self.fenster.leitung.senden({"op": "befehle", "text": text})
        else:
            self.befehl_liste.hide()

    def befehle_zeigen(self, ev: dict) -> None:
        """Vorschläge der Sitzung – nur, solange sie noch zum Getippten passen."""
        liste = [e for e in ev.get("liste") or [] if isinstance(e, list) and len(e) == 2]
        if ev.get("text") != self.eingabe.feld.toPlainText() or not liste:
            self.befehl_liste.hide()
            return
        self.befehl_liste.fuellen([(str(b).strip(), str(d)) for b, d in liste])
        unten = self.eingabe.mapTo(self, QPoint(0, 0))
        breite = min(self.eingabe.width() - 28, SPALTE)
        hoehe = self.befehl_liste.sizeHint().height()
        self.befehl_liste.setGeometry(unten.x() + 14, unten.y() - hoehe + 4, breite, hoehe)
        self.befehl_liste.show()
        self.befehl_liste.raise_()

    def _befehl_gewaehlt(self, befehl: str) -> None:
        """Ein Klick führt den Befehl gleich aus, wie getippt und gesendet."""
        self.befehl_liste.hide()
        self.eingabe.feld.clear()
        self.fenster.senden(befehl)

    def befehl_ausgabe(self, ev: dict) -> None:
        """Was ein /-Befehl gemeldet hat, als Karte im Chat."""
        ok = bool(ev.get("ok"))
        karte = Karte(str(ev.get("zeile") or ""), "⌨")
        text = str(ev.get("ausgabe") or "").strip()
        lb = label(text if text else ("Erledigt." if ok else "Hat nicht geklappt."), 10, "text" if ok else "fehler")
        lb.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        karte.v.addWidget(lb)
        self._hinzu(karte)

    def bilder_raster(self, pfade: list[str]) -> None:
        """Alle Bilder einer Serie als Raster kleiner Vorschauen; ein Klick zeigt das Bild groß."""
        raster = QWidget()
        g = QGridLayout(raster)
        g.setContentsMargins(0, 2, 0, 2)
        g.setSpacing(8)
        for i, pfad in enumerate(pfade):
            kachel = BildKachel(pfad, RASTER_SEITE)
            kachel.geklickt.connect(self.fenster.bild_gross)
            g.addWidget(kachel, i // RASTER_SPALTEN, i % RASTER_SPALTEN)
        g.setColumnStretch(RASTER_SPALTEN, 1)
        self._hinzu(raster)

    def aufgaben(self, liste: list) -> None:
        """Stand laufender Hintergrund-Aufgaben: je Aufgabe eine Karte mit Balken, die mitläuft."""
        da = set()
        for a in liste:
            if not isinstance(a, dict) or not isinstance(a.get("nr"), int):
                continue
            nr = a["nr"]
            da.add(nr)
            karte = self.aufgaben_karten.get(nr)
            if karte is None:
                karte = self.aufgaben_karten[nr] = AufgabenKarte(nr)
                karte.anhalten.connect(lambda n: self.fenster.leitung.senden({"op": "aufgabe_anhalten", "nr": n}))
                self._hinzu(karte)
            karte.anhaltbar(bool(a.get("anhaltbar")))
            anteil = a.get("anteil")
            text = f"{a.get('symbol') or '⏳'}  {a.get('titel') or 'Aufgabe'}"
            karte.setzen(text + (f"  ·  {a['stand']}" if a.get("stand") else ""),
                         float(anteil) if isinstance(anteil, (int, float)) else None)
        for nr in [n for n in self.aufgaben_karten if n not in da]:   # ohne Fertig-Meldung beendet
            karte = self.aufgaben_karten.pop(nr)
            karte.anhaltbar(False)
            karte.setzen("Beendet", 1.0)

    def plan_zeigen(self, d) -> None:
        """Todo-Liste der Runde: eine Karte, die mitläuft; eine neue Liste (anderes Ziel) bekommt eine neue."""
        if not isinstance(d, dict):
            self.todo = None                           # Liste verworfen: die letzte Karte bleibt stehen
            return
        schluessel = str(d.get("ziel") or "") + "|" + str((d.get("punkte") or [{}])[0].get("text", ""))
        if self.todo is None or self.todo.schluessel != schluessel:
            self.todo = TodoKarte()
            self.todo.schluessel = schluessel
            self._hinzu(self.todo)
        self.todo.setzen(d)

    def erinnerung(self, text: str) -> None:
        """Fällige Erinnerung als Karte; die Taskleiste blinkt, wenn das Fenster nicht vorn ist."""
        karte = Karte("Erinnerung", "⏰")
        lb = label(str(text), 10.5, "text")
        lb.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        karte.v.addWidget(lb)
        karte.leuchten = True
        self._hinzu(karte)
        QApplication.alert(self.window(), 0)

    def aufgabe_fertig(self, ev: dict) -> None:
        """Fertig-Meldung einer Hintergrund-Aufgabe: Karte abschließen, kurze Zeile, Vorschau aller Bilder."""
        titel, ok = str(ev.get("titel") or "Aufgabe"), bool(ev.get("ok"))
        wie = f"fertig nach {ev['dauer']}" if ok and ev.get("dauer") else "fertig" if ok else "nicht fertig geworden"
        if (karte := self.aufgaben_karten.pop(ev.get("nr"), None)) is not None:
            karte.anhaltbar(False)
            karte.setzen(f"{'✅' if ok else '⚠'}  {titel}  ·  {wie}", 1.0 if ok else None)
        else:
            self.hinweis_zeile(f"{'✅' if ok else '⚠'}  {titel}  ·  {wie}", "ok" if ok else "warn")
        pfade = list(dict.fromkeys(m.group(0) for m in _BILDPFAD.finditer(str(ev.get("ergebnis") or ""))))
        pfade = [p for p in pfade if Path(p).is_file()]
        if pfade:
            self.bilder_raster(pfade)
        elif not ok and ev.get("ergebnis"):
            self.hinweis_zeile(" ".join(str(ev["ergebnis"]).split())[:300], "warn")

    def verlauf(self, eintraege: list) -> None:
        self._still = True                             # ein ganzer Verlauf erscheint ohne Einblenden
        try:
            self._verlauf_zeigen(eintraege)
        finally:
            self._still = False

    def _verlauf_zeigen(self, eintraege: list) -> None:
        self.leeren()
        for e in eintraege:
            rolle, text = e.get("rolle"), str(e.get("text") or "")
            if rolle == "nutzer":
                self.nutzer(text)
            elif rolle == "ki":
                block = self.ki()
                block.abschliessen(text)
                block.knoepfe_setzen([])
            elif rolle == "aktion":
                self.hinweis_zeile(f"⚙  {text}")
            elif rolle == "werkzeug":
                pfade = [m.group(0) for m in _BILDPFAD.finditer(text) if Path(m.group(0)).is_file()]
                if pfade:
                    self.bilder_zeigen(pfade)
        self.leer(not eintraege)
        QTimer.singleShot(60, self.ans_ende)


class GalerieSeite(QWidget):
    def __init__(self, fenster: "Fenster"):
        super().__init__()
        self.fenster = fenster
        v = QVBoxLayout(self)
        v.setContentsMargins(32, 16, 32, 16)
        v.addWidget(label("Galerie", 18, "text", fett=True))
        self.info = label("", 9.5, "blass")
        v.addWidget(self.info)
        self.innen = QWidget()
        self.raster = QGridLayout(self.innen)
        self.raster.setSpacing(12)
        self.raster.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        v.addWidget(rollbereich(self.innen), 1)

    def fuellen(self, bilder: list[str]) -> None:
        while self.raster.count():
            w = self.raster.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        self._lauf = getattr(self, "_lauf", 0) + 1                 # ältere Ladeläufe brechen ab
        self._stueck(self._lauf, list(bilder), 0, max(2, (self.width() - 64) // 232))
        self.info.setText(f"{len(bilder)} Bilder aus dem Ordner „Bilder“" if bilder else
                          "Noch keine Bilder – im Chat „Male mir …“ schreiben.")

    def _stueck(self, lauf: int, bilder: list[str], ab: int, spalten: int) -> None:
        """Je Takt ein paar Vorschaubilder – das Fenster bleibt bedienbar."""
        if lauf != self._lauf:
            return
        for i in range(ab, min(ab + 8, len(bilder))):
            kachel = BildKachel(bilder[i], 220)
            kachel.geklickt.connect(self.fenster.bild_gross)
            self.raster.addWidget(kachel, i // spalten, i % spalten)
        if ab + 8 < len(bilder):
            QTimer.singleShot(0, lambda: self._stueck(lauf, bilder, ab + 8, spalten))


class PersonaKarte(Flaeche):
    geklickt = Signal(str)

    def __init__(self, daten: dict, parent=None):
        super().__init__(parent, radius=14)
        self.key = daten.get("key", "")
        self.leuchten = bool(daten.get("aktiv"))
        self.setFixedSize(250, 120)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        kopf = QHBoxLayout()
        av = Avatar(34)
        av.buchstabe = (daten.get("name") or "?")[:1].upper()
        kopf.addWidget(av)
        kopf.addWidget(label(daten.get("name") or self.key, 12, "text", fett=True, umbruch=False), 1)
        v.addLayout(kopf)
        v.addWidget(label(daten.get("kurz") or "", 9.5, "dim"), 1)

    def mousePressEvent(self, _):
        self.geklickt.emit(self.key)


class PersonaSeite(QWidget):
    def __init__(self, fenster: "Fenster"):
        super().__init__()
        self.fenster = fenster
        v = QVBoxLayout(self)
        v.setContentsMargins(32, 16, 32, 16)
        v.addWidget(label("Persönlichkeiten", 18, "text", fett=True))
        v.addWidget(label("Wer dir antwortet. Ein Klick wechselt – für Terminal und Fenster.", 9.5, "blass"))
        self.innen = QWidget()
        self.raster = QGridLayout(self.innen)
        self.raster.setSpacing(12)
        self.raster.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        v.addWidget(rollbereich(self.innen), 1)

    def fuellen(self, personas: list) -> None:
        while self.raster.count():
            w = self.raster.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        spalten = max(1, (self.width() - 64) // 262)
        for i, d in enumerate(personas):
            k = PersonaKarte(d)
            k.geklickt.connect(lambda key: self.fenster.leitung.senden({"op": "persona", "key": key}))
            self.raster.addWidget(k, i // spalten, i % spalten)


class SkillKarte(Flaeche):
    geklickt = Signal(str)

    def __init__(self, daten: dict, parent=None):
        super().__init__(parent, radius=14)
        self.kennung = str(daten.get("kennung") or "")
        self.setFixedWidth(360)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(4)
        v.addWidget(label("🧩  " + str(daten.get("name") or self.kennung)
                          + ("   · für alle" if daten.get("fuer_alle") else ""), 12, "text", fett=True))
        v.addWidget(label(str(daten.get("beschreibung") or ""), 9.5, "dim"))
        v.addWidget(label("Wann: " + str(daten.get("wann") or "–"), 9, "blass"))
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Maximum)

    def mousePressEvent(self, _):
        self.geklickt.emit(self.kennung)


class SkillSeite(QWidget):
    """Freigegebene Skills; neue entstehen im Gespräch und gehen durchs Prüffenster."""

    def __init__(self, fenster: "Fenster"):
        super().__init__()
        self.fenster = fenster
        v = QVBoxLayout(self)
        v.setContentsMargins(32, 16, 32, 16)
        kopf = QHBoxLayout()
        kopf.addWidget(label("Skills", 18, "text", fett=True), 1)
        neu = Knopf("Neuen Skill besprechen", "✎", mitte=True)
        neu.akzent = True
        neu.clicked.connect(self._neu)
        kopf.addWidget(neu)
        v.addLayout(kopf)
        v.addWidget(label("Anleitungen, die NemiCLI bei Bedarf lädt. Neue entstehen im Gespräch – "
                          "du siehst jeden Skill im Prüffenster und gibst ihn frei.", 9.5, "blass"))
        self.status = label("", 9, "blass")
        v.addWidget(self.status)
        self.innen = QWidget()
        self.raster = QGridLayout(self.innen)
        self.raster.setSpacing(12)
        self.raster.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        v.addWidget(rollbereich(self.innen), 1)

    def _neu(self):
        self.fenster.skill_neu()

    def fuellen(self, skills: list, selbst: bool) -> None:
        while self.raster.count():
            w = self.raster.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        self.status.setText(("Selbst anlegen: an – ohne Prüffenster, der Skill-Wächter passt auf"
                             if selbst else "Selbst anlegen: aus – jeder Skill geht durchs Prüffenster")
                            + "   ·   im Terminal: /skills selbst an|aus")
        if not skills:
            self.raster.addWidget(label("Noch keine Skills.", 10, "dim"), 0, 0)
            return
        spalten = max(1, (self.width() - 64) // 372)
        for i, d in enumerate(skills):
            k = SkillKarte(d)
            k.geklickt.connect(lambda kennung: self.fenster.leitung.senden({"op": "skill", "kennung": kennung}))
            self.raster.addWidget(k, i // spalten, i % spalten)


class EinstellKarte(Flaeche):
    """Eine Einstellung: Titel, ein Satz Erklärung, die Wahlmöglichkeiten als Knöpfe (aktiv = hervorgehoben)."""
    gewaehlt = Signal(str, str)                      # Befehl, Wert

    def __init__(self, eintrag: dict, parent=None):
        super().__init__(parent)
        self.setMaximumWidth(780)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(6)
        v.addWidget(label(str(eintrag.get("titel") or ""), 11, "text", fett=True))
        if eintrag.get("erklaerung"):
            v.addWidget(label(str(eintrag["erklaerung"]), 9.5, "blass"))
        raster = QGridLayout()
        raster.setSpacing(6)
        self.knoepfe = []
        for i, o in enumerate(eintrag.get("optionen") or []):
            k = Knopf(str(o.get("text") or o.get("wert")) + ("  ✔️" if o.get("aktiv") else ""), klein=True,
                      mitte=True)
            k.akzent = bool(o.get("aktiv"))
            k.setToolTip(f"{eintrag.get('befehl')} {o.get('wert')}")
            befehl, wert = str(eintrag.get("befehl")), str(o.get("wert"))
            k.clicked.connect(lambda _=False, b=befehl, w=wert: self.gewaehlt.emit(b, w))
            raster.addWidget(k, i // 3, i % 3)
            self.knoepfe.append(k)
        v.addLayout(raster)


class EinstellSeite(QWidget):
    """Die wichtigsten Schalter auf einen Blick, der Rest unter „Für Profis“. Jede Wahl führt die Sitzung
    als Befehl aus – wie im Terminal."""

    def __init__(self, fenster: "Fenster"):
        super().__init__()
        self.fenster = fenster
        self.profi_offen = False
        self._eintraege: list = []
        v = QVBoxLayout(self)
        v.setContentsMargins(32, 16, 32, 16)
        v.addWidget(label("Einstellungen", 18, "text", fett=True))
        v.addWidget(label("Ein Klick genügt – die Wahl gilt sofort und bleibt gespeichert. Was hier fehlt, "
                          "kannst du der KI sagen.", 9.5, "blass"))
        self.status = label("", 9.5, "dim")
        v.addWidget(self.status)
        self.innen = QWidget()
        self.liste = QVBoxLayout(self.innen)
        self.liste.setSpacing(10)
        self.liste.setAlignment(Qt.AlignmentFlag.AlignTop)
        v.addWidget(rollbereich(self.innen), 1)

    def fuellen(self, eintraege: list, gemeldet: str = "") -> None:
        self._eintraege = list(eintraege or [])
        self.status.setText(gemeldet)
        while self.liste.count():
            w = self.liste.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        einfach = [e for e in self._eintraege if e.get("bereich") != "profi"]
        profi = [e for e in self._eintraege if e.get("bereich") == "profi"]
        for e in einfach:
            self._karte(e)
        if profi:
            schalter = Knopf(f"Für Profis ({len(profi)})", "▾" if self.profi_offen else "▸")
            schalter.clicked.connect(self._profi_umschalten)
            self.liste.addWidget(schalter)
            if self.profi_offen:
                for e in profi:
                    self._karte(e)
        if not self._eintraege:
            self.liste.addWidget(label("Die Sitzung hat noch keine Einstellungen geschickt.", 10, "dim"))

    def _karte(self, eintrag: dict) -> None:
        k = EinstellKarte(eintrag)
        k.gewaehlt.connect(self._waehlen)
        self.liste.addWidget(k)

    def _profi_umschalten(self) -> None:
        self.profi_offen = not self.profi_offen
        self.fuellen(self._eintraege, self.status.text())

    def _waehlen(self, befehl: str, wert: str) -> None:
        self.status.setText(f"⏳ {befehl} {wert} …")
        self.fenster.leitung.senden({"op": "einstellung", "befehl": befehl, "wert": wert})


class SkillDialog(QDialog):
    """Einen Skill ganz lesen (nur ansehen – geändert wird im Gespräch)."""

    def __init__(self, name: str, wann: str, text: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Skill: {name}")
        self.resize(760, 640)
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Window, farbe("grund"))
        self.setPalette(pal)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 20)
        v.addWidget(label("🧩  " + name, 15, "text", fett=True))
        v.addWidget(label("Wann: " + (wann or "–"), 9.5, "blass"))
        inhalt = Markdown()
        inhalt.setzen(text)
        huelle = QWidget()
        h = QVBoxLayout(huelle)
        h.setContentsMargins(0, 8, 0, 8)
        h.addWidget(inhalt)
        h.addStretch(1)
        v.addWidget(rollbereich(huelle), 1)
        zu = Knopf("Schließen", mitte=True)
        zu.clicked.connect(self.accept)
        v.addWidget(zu, alignment=Qt.AlignmentFlag.AlignRight)
        _dunkler_rahmen(self)


# ---------------------------------------------------------------------------
# Seitenleiste und Fenster
# ---------------------------------------------------------------------------

class Klickflaeche(QWidget):
    """Bereich, der als Ganzes anklickbar ist (Hover-Hintergrund)."""
    geklickt = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def mousePressEvent(self, _):
        self.geklickt.emit()

    def paintEvent(self, _):
        if self.underMouse():
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(farbe("flaeche"))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 10, 10)


class ProfilDialog(QDialog):
    """„Über dich“: Name, Wunsch-Anrede, freie Beschreibung – gilt ab der ersten Nachricht."""

    def __init__(self, profil: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Über dich")
        self.resize(620, 560)
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Window, farbe("grund"))
        self.setPalette(pal)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(6)
        v.addWidget(label("👤  Über dich", 15, "text", fett=True))
        v.addWidget(label("Das liest jede Persönlichkeit ab der ersten Nachricht. Nur du kannst es ändern.",
                          9.5, "blass"))
        self.name = self._zeile(v, "Name", profil.get("name"), "z. B. Alex")
        self.anrede = self._zeile(v, "So möchtest du genannt werden (mehrere mit Komma)",
                                  profil.get("anrede"), "z. B. Alex, Kumpel")
        v.addSpacing(6)
        v.addWidget(label("Über dich – was du magst, was nicht, was die KI wissen soll", 9.5, "dim"))
        self.ueber = QPlainTextEdit()
        self.ueber.setFont(schrift(10.5))
        pal = self.ueber.palette()
        pal.setColor(QPalette.ColorRole.Base, farbe("flaeche"))
        pal.setColor(QPalette.ColorRole.Text, farbe("text"))
        self.ueber.setPalette(pal)
        self.ueber.setPlainText(str(profil.get("ueber") or ""))
        self.ueber.setPlaceholderText("z. B. Ich mag kurze Antworten und Listen. Ich programmiere gern in Python.")
        v.addWidget(self.ueber, 1)
        knoepfe = QHBoxLayout()
        knoepfe.addStretch(1)
        abbruch = Knopf("Abbrechen", mitte=True)
        abbruch.clicked.connect(self.reject)
        ok = Knopf("Speichern", mitte=True)
        ok.akzent = True
        ok.clicked.connect(self.accept)
        knoepfe.addWidget(abbruch)
        knoepfe.addWidget(ok)
        v.addLayout(knoepfe)
        _dunkler_rahmen(self)

    @staticmethod
    def _zeile(v: QVBoxLayout, titel: str, wert, platzhalter: str) -> QLineEdit:
        v.addSpacing(6)
        v.addWidget(label(titel, 9.5, "dim"))
        feld = QLineEdit(str(wert or ""))
        feld.setFont(schrift(10.5))
        feld.setPlaceholderText(platzhalter)
        feld.setMinimumHeight(34)
        v.addWidget(feld)
        return feld

    def werte(self) -> dict:
        return {"name": self.name.text().strip(), "anrede": self.anrede.text().strip(),
                "ueber": self.ueber.toPlainText().strip()}


class Seitenleiste(QWidget):
    def __init__(self, fenster: "Fenster"):
        super().__init__()
        self.fenster = fenster
        self.setFixedWidth(264)
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 12, 10, 10)
        v.setSpacing(2)
        kopf = QHBoxLayout()
        kopf.setContentsMargins(6, 0, 0, 6)
        kopf.addWidget(Logo(15), 1)
        zu = Knopf("", "⟨", klein=True, mitte=True)
        zu.setFixedWidth(30)
        zu.setToolTip("Seitenleiste einklappen")
        zu.clicked.connect(lambda: self.fenster.leiste_umschalten(False))
        kopf.addWidget(zu)
        v.addLayout(kopf)
        self.neu = Knopf("Neuer Chat", "✎")
        self.neu.clicked.connect(lambda: self.fenster.seite("chat", neu=True))
        self.galerie = Knopf("Galerie", "🖼")
        self.galerie.clicked.connect(lambda: self.fenster.seite("galerie"))
        self.skills = Knopf("Skills", "🧩")
        self.skills.clicked.connect(lambda: self.fenster.seite("skills"))
        self.personas = Knopf("Persönlichkeiten", "✦")
        self.personas.clicked.connect(lambda: self.fenster.seite("personas"))
        self.einstellungen = Knopf("Einstellungen", "⚙")
        self.einstellungen.clicked.connect(lambda: self.fenster.seite("einstellungen"))
        for k, kuerzel in ((self.neu, "Strg+N"), (self.galerie, "Strg+2"), (self.skills, "Strg+4"),
                           (self.personas, "Strg+3"), (self.einstellungen, "Strg+,")):
            k.setToolTip(kuerzel)
            v.addWidget(k)
        v.addSpacing(10)
        oeffnen = label("ÖFFNEN", 8, "blass", fett=True, umbruch=False)
        oeffnen.setContentsMargins(12, 0, 0, 2)
        v.addWidget(oeffnen)
        for titel, zeichen, was in (("Musik", "🎵", "musik"), ("Charaktere", "🎭", "charaktere"),
                                    ("Apps", "🛍", "apps")):
            k = Knopf(titel, zeichen)
            k.setToolTip(f"{titel}-Fenster öffnen")
            k.clicked.connect(lambda _=False, w=was: self.fenster.leitung.senden({"op": "oeffnen", "was": w}))
            v.addWidget(k)
        v.addStretch(1)                          # keine Chat-Liste: das Gespräch geht von selbst weiter
        self.tasten = label("Strg+N neu · Strg+1–4 Seiten · Strg+, ⚙", 8, "blass", umbruch=True)
        self.tasten.setContentsMargins(12, 0, 6, 6)
        v.addWidget(self.tasten)
        self.unten = Klickflaeche()
        self.unten.setToolTip("Über dich – Name, Anrede und was die KI wissen soll")
        self.unten.geklickt.connect(lambda: self.fenster.profil_oeffnen())
        unten = QHBoxLayout(self.unten)
        unten.setContentsMargins(8, 8, 8, 8)
        self.avatar = Avatar(32)
        unten.addWidget(self.avatar)
        namen = QVBoxLayout()
        namen.setSpacing(0)
        self.name = label("NemiCLI", 10.5, "text", fett=True, umbruch=False)
        self.modell = label("", 8.5, "blass", umbruch=False)
        namen.addWidget(self.name)
        namen.addWidget(self.modell)
        unten.addLayout(namen, 1)
        unten.addWidget(label("👤 Über dich", 8.5, "blass", umbruch=False))
        v.addWidget(self.unten)

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), farbe("leiste"))
        p.setPen(farbe("rand"))
        p.drawLine(self.width() - 1, 0, self.width() - 1, self.height())

    def zustand(self, z: dict) -> None:
        persona = z.get("persona") or {}
        self.name.setText(persona.get("name") or "NemiCLI")
        self.avatar.buchstabe = (persona.get("name") or "N")[:1].upper()
        self.avatar.update()
        self.modell.setText(str(z.get("model") or ""))


class Fenster(QWidget):
    def __init__(self, leitung: Leitung):
        super().__init__()
        self.leitung = leitung
        self.modus_wert = "chat"
        self.persona_name = "NemiCLI"
        self.ordner = ""
        self.beschaeftigt = False
        self.kugelform = None                          # kugelknopf.Kugelform, über kugel_anhaengen()
        self.umbau = False                             # wird durch ein neu gebautes Fenster ersetzt
        self._liest: KiBlock | None = None             # Antwort, die gerade vorgelesen wird
        self.setWindowTitle("NemiCLI")
        self.resize(1320, 840)
        self.setMinimumSize(900, 600)
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Window, farbe("grund"))
        self.setPalette(pal)
        self.setAutoFillBackground(True)

        self.seite_name = "chat"
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.leiste = self._leiste_bauen()
        h.addWidget(self.leiste)
        rechts = QVBoxLayout()
        rechts.setContentsMargins(0, 0, 0, 0)
        rechts.addWidget(self._kopf_bauen())
        self.stapel = QStackedWidget()
        self.chat = self._chat_bauen()
        self.stapel.addWidget(self.chat)
        for s in self._seiten_bauen():
            self.stapel.addWidget(s)
        rechts.addWidget(self.stapel, 1)
        h.addLayout(rechts, 1)
        self._letzter_zustand: dict = {}

        leitung.ereignis.connect(self.ereignis)
        leitung.getrennt.connect(self.getrennt)
        for taste, tun in (("Ctrl+N", lambda: self.seite("chat", neu=True)), ("Ctrl+1", lambda: self.seite("chat")),
                           ("Ctrl+2", lambda: self.seite("galerie")), ("Ctrl+3", lambda: self.seite("personas")),
                           ("Ctrl+4", lambda: self.seite("skills")), ("Ctrl+,", lambda: self.seite("einstellungen"))):
            QShortcut(QKeySequence(taste), self, activated=tun)
        self.modus("chat")
        leitung.senden({"op": "zustand"})

    # -- Bau-Haken (gui_quick.GuiQuick ersetzt sie) ------------------------------
    def _leiste_bauen(self) -> QWidget:
        return Seitenleiste(self)

    def _kopf_bauen(self) -> QWidget:
        kopf = QWidget()
        oben = QHBoxLayout(kopf)
        oben.setContentsMargins(12, 10, 16, 4)
        self.auf = Knopf("", "☰", klein=True, mitte=True)
        self.auf.setFixedWidth(34)
        self.auf.clicked.connect(lambda: self.leiste_umschalten(True))
        self.auf.hide()
        oben.addWidget(self.auf)
        oben.addStretch(1)
        self.umschalter = Umschalter()
        self.umschalter.gewechselt.connect(self.modus)
        self.umschalter.hide()                      # immer alle Werkzeuge: kein Chat | Work mehr
        oben.addWidget(self.umschalter)
        oben.addStretch(1)
        self.status = label("", 9, "blass", umbruch=False)
        oben.addWidget(self.status)
        self.speicher = QProgressBar()              # Einlese-Speicher: Aufschrift mittig, Farbe nach Füllstand
        import einlesen
        self.speicher.setRange(0, einlesen.VOLL)
        self.speicher.setFormat(einlesen.AUFSCHRIFT)
        self.speicher.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.speicher.setFixedSize(104, 18)
        self.speicher.hide()
        oben.addWidget(self.speicher)
        return kopf

    def _chat_bauen(self) -> "ChatSeite":
        return ChatSeite(self)

    def _seiten_bauen(self) -> list[QWidget]:
        """Galerie, Skills, Persönlichkeiten, Einstellungen – je mit fuellen(…)."""
        self.galerie = GalerieSeite(self)
        self.skills = SkillSeite(self)
        self.personas = PersonaSeite(self)
        self.einstellungen = EinstellSeite(self)
        return [self.galerie, self.skills, self.personas, self.einstellungen]

    def _seite_zeigen(self, name: str) -> None:
        self.stapel.setCurrentWidget({"chat": self.chat, "galerie": self.galerie, "skills": self.skills,
                                      "personas": self.personas, "einstellungen": self.einstellungen}[name])
        for k, seite in ((self.leiste.galerie, "galerie"), (self.leiste.skills, "skills"),
                         (self.leiste.personas, "personas"), (self.leiste.einstellungen, "einstellungen")):
            k.aktiv = name == seite
            k.update()

    def _status_setzen(self, text: str) -> None:
        self.status.setText(text)

    @property
    def leiste_dunkel(self) -> bool:
        """Titelleiste dunkel (siehe _dunkler_rahmen): Der Kugel-Knopf zeichnet dann hell."""
        return farbe("leiste").lightness() <= 128

    def closeEvent(self, e):
        super().closeEvent(e)
        # War das Fenster einmal Kugel, beendet das letzte geschlossene Fenster den Prozess nicht mehr von selbst.
        if e.isAccepted() and self.kugelform is not None and not self.umbau:
            QTimer.singleShot(0, QApplication.quit)

    def paintEvent(self, _):
        # sanftes Leuchten oben rechts in der Akzentfarbe (Grund kommt aus der Palette)
        p = QPainter(self)
        w, h = self.width(), self.height()
        licht = QRadialGradient(QPointF(w * 0.78, -h * 0.12), max(w, h) * 0.62)
        licht.setColorAt(0.0, farbe("cyan", 30))
        licht.setColorAt(0.5, farbe("lila", 12))
        licht.setColorAt(1.0, farbe("grund", 0))
        p.fillRect(self.rect(), licht)

    # -- Aktionen --------------------------------------------------------------
    def leiste_umschalten(self, auf: bool) -> None:
        self.leiste.setVisible(auf)
        self.auf.setVisible(not auf)

    def modus(self, wert: str) -> None:
        self.modus_wert = wert
        self.chat.eingabe.modus(wert, self.ordner, self.persona_name)
        self.chat.begruessung(wert, self.persona_name)

    def seite(self, name: str, neu: bool = False) -> None:
        self._seite_zeigen(name)
        self.seite_name = name
        if name == "galerie":
            self.leitung.senden({"op": "galerie"})
        elif name == "skills":
            self.skills.fuellen(self._letzter_zustand.get("skills") or [],
                                bool(self._letzter_zustand.get("skills_selbst")))
        elif name == "personas":
            self.personas.fuellen(self._letzter_zustand.get("personas") or [])
        elif name == "einstellungen":
            self.leitung.senden({"op": "einstellungen"})
        if neu:
            self.leitung.senden({"op": "neu"})

    def skill_neu(self) -> None:
        """Ins Gespräch: neue Skills entstehen dort und gehen durchs Prüffenster."""
        self.seite("chat")
        feld = self.chat.eingabe.feld
        feld.setPlainText("Lass uns einen Skill machen: ")
        feld.moveCursor(QTextCursor.MoveOperation.End)
        feld.setFocus()

    def profil_oeffnen(self) -> None:
        dialog = ProfilDialog(self._letzter_zustand.get("profil") or {}, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.leitung.senden({"op": "profil", **dialog.werte()})

    def senden(self, text: str) -> None:
        self.seite("chat")
        self.leitung.senden({"op": "senden", "text": text, "modus": self.modus_wert})

    def bild_gross(self, pfad: str) -> None:
        """Bild groß, darunter 👍/👎 mit Gründen – gemerkt wie im Atelier (/pic)."""
        BildDialog(pfad, self, bewerten=self.leitung.senden).exec()

    def getrennt(self) -> None:
        """Die Sitzung ist der Motor: ohne sie schließt sich das Fenster."""
        self._status_setzen("● NemiCLI wurde beendet")
        self.chat.eingabe.beschaeftigt(True)
        self.chat.tippen.stop()
        QTimer.singleShot(1500, QApplication.quit)

    # -- Vorlesen ---------------------------------------------------------------
    def vorlesen(self, block: "KiBlock") -> None:
        """Antwort vorlesen lassen; ein zweiter Klick auf dieselbe hält an."""
        if self._liest is block:
            self.leitung.senden({"op": "vorlesen_stopp"})
            self._liest_aus()
            return
        self._liest_aus()
        self._liest = block
        block.liest(True)
        self.leitung.senden({"op": "vorlesen", "text": block.antwort})

    def _liest_aus(self) -> None:
        try:
            if self._liest is not None:
                self._liest.liest(False)
        except RuntimeError:                       # Block schon gelöscht (neuer Chat, Verlauf neu)
            pass
        self._liest = None

    def _stimme_zeigen(self, stimme) -> None:
        """Ohne Stimme (aus oder kein Modell) keine Vorlese-Knöpfe."""
        if not isinstance(stimme, dict):
            return
        KiBlock.stimme_da = stimme.get("modus") != "aus" and bool(stimme.get("modell"))
        for block in self.findChildren(KiBlock):
            block.vorlesen.setVisible(block.fertig and bool(block.antwort.strip()) and KiBlock.stimme_da)

    def _speicher_zeigen(self, token) -> None:
        """Balken des Einlese-Speichers; ohne Embedding-Modell (None) unsichtbar."""
        self.speicher.setVisible(token is not None)
        if token is None:
            return
        import einlesen
        self.speicher.setValue(min(int(token), einlesen.VOLL))
        self.speicher.setFormat(einlesen.zeichen(int(token)).strip())
        self.speicher.setToolTip(f"Einlese-Speicher: {einlesen.kurz(int(token))}. /einlesen arbeitet ihn ab.")
        self.speicher.setStyleSheet(
            "QProgressBar { background: #3a3a3a; color: #ffffff; border: none; border-radius: 4px; font-weight: bold; }"
            f"QProgressBar::chunk {{ background: {einlesen.farbe(int(token))}; border-radius: 4px; }}")

    # -- Ereignisse der Sitzung -------------------------------------------------
    def ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        c = self.chat
        if t == "speicher":
            self._speicher_zeigen(ev.get("token"))
        elif t == "state":
            self._speicher_zeigen(ev.get("speicher"))
            self._letzter_zustand = ev
            self._stimme_zeigen(ev.get("stimme"))
            self.leiste.zustand(ev)
            self.persona_name = (ev.get("persona") or {}).get("name") or "NemiCLI"
            self.ordner = str(ev.get("ordner") or "")
            self._status_setzen(f"{ev.get('model') or ''}  ·  {ev.get('modus') or ''}")
            self.modus(self.modus_wert)
            if self.seite_name == "personas":
                self.personas.fuellen(ev.get("personas") or [])
            elif self.seite_name == "skills":
                self.skills.fuellen(ev.get("skills") or [], bool(ev.get("skills_selbst")))
        elif t == "verlauf":
            c.verlauf(ev.get("eintraege") or [])
        elif t == "einstellungen":
            self.einstellungen.fuellen(ev.get("eintraege") or [], str(ev.get("gemeldet") or ""))
        elif t == "vorlesen_ende":
            self._liest_aus()
            if ev.get("hinweis"):
                c.hinweis_zeile(str(ev["hinweis"]))
        elif t == "nutzer":
            c.nutzer(str(ev.get("text") or ""))
        elif t == "busy":
            self.beschaeftigt = bool(ev.get("on"))
            c.eingabe.beschaeftigt(self.beschaeftigt)
            if self.kugelform is not None:
                self.kugelform.stand_setzen("arbeitet", self.beschaeftigt)
            if self.beschaeftigt:
                c.eingabe.angenommen()
                c.leer(False)
                c.tippen.start()
            else:
                c.tippen.stop()
        elif t == "turn_end":
            c.eingabe.zug_ende()
        elif t == "thinking":
            c.ki().denken(str(ev.get("delta") or ""))
        elif t == "answer":
            c.ki().schreiben(str(ev.get("delta") or ""))
        elif t == "answer_end":
            if c.aktuell is not None and not c.aktuell.fertig:
                c.aktuell.abschliessen(ev.get("clean"))
                if not c.aktuell.antwort.strip() and not c.aktuell.gedanken_text:
                    c.aktuell.hide()
        elif t == "action":
            if isinstance(ev.get("web"), dict):
                karte = WebKarte(ev["web"])
            else:
                karte = Karte(str(ev.get("desc") or ""), "⚠" if ev.get("risiko") else "⚙")
            c.karten["letzte"] = karte
            c._hinzu(karte)
        elif t == "action_result":
            karte = c.karten.pop("letzte", None)
            if isinstance(karte, WebKarte):
                if isinstance(ev.get("web"), dict):
                    karte.fertig(ev["web"], ev.get("sekunden"))
                else:
                    karte.fehler(str(ev.get("text") or ""), ev.get("ok"))
                return
            if karte is None:
                karte = Karte("Ergebnis")
                c._hinzu(karte)
            bilder = karte.ergebnis(str(ev.get("text") or ""), ev.get("ok"))
            if bilder:
                c.bilder_zeigen(bilder)
        elif t == "recherche":
            stand = ev.get("stand") if isinstance(ev.get("stand"), dict) else {}
            leiste = c.karten.get("recherche")
            if leiste is None or stand.get("phase") == "plan":
                leiste = RechercheLeiste()
                c.karten["recherche"] = leiste
                c._hinzu(leiste)
            leiste.setzen(stand)
            if stand.get("phase") == "fertig":
                c.karten.pop("recherche", None)
        elif t == "confirm":
            karte = Karte(str(ev.get("question") or "Freigeben?"), "❓")
            karte.frage(ev.get("id"), [tuple(o) for o in ev.get("options") or []], ev.get("preview"))
            karte.antwort.connect(lambda fid, wahl: self.leitung.senden({"op": "antwort", "id": fid, "wahl": wahl}))
            c._hinzu(karte)
            QTimer.singleShot(80, c.ans_ende)                  # Knöpfe immer sichtbar
            self.raise_()
            self.activateWindow()
        elif t == "progress":
            if c.fortschritt is None:
                c.fortschritt = Fortschritt(str(ev.get("title") or ""))
                c._hinzu(c.fortschritt)
            pct = ev.get("pct")
            c.fortschritt.setzen(str(ev.get("msg") or ""), pct / 100 if isinstance(pct, (int, float)) else None)
        elif t == "plan":
            c.plan_zeigen(ev.get("daten"))
        elif t == "erinnerung":
            c.erinnerung(str(ev.get("text") or ""))
        elif t == "befehle":
            c.befehle_zeigen(ev)
        elif t == "befehl_aus":
            c.befehl_ausgabe(ev)
        elif t == "aufgaben":
            c.aufgaben(ev.get("liste") if isinstance(ev.get("liste"), list) else [])
        elif t == "aufgabe_fertig":
            c.aufgabe_fertig(ev)
        elif t == "progress_end":
            if c.fortschritt is not None:
                c.fortschritt.setzen("fertig", 1.0)
            c.fortschritt = None
        elif t in ("note", "info"):
            c.hinweis_zeile(str(ev.get("text") or ""))
        elif t == "warn":
            c.hinweis_zeile("⚠  " + str(ev.get("text") or ""), "warn")
        elif t == "error":
            c.hinweis_zeile("✗  " + str(ev.get("text") or ""), "fehler")
        elif t == "skill":
            SkillDialog(str(ev.get("name") or ""), str(ev.get("wann") or ""), str(ev.get("text") or ""),
                        self).exec()
        elif t == "vorne":
            import fensterlage
            fensterlage.nach_vorne(self)
        elif t == "galerie":
            self.galerie.fuellen([b for b in ev.get("bilder") or [] if isinstance(b, str)])


# ---------------------------------------------------------------------------
# Start
# ---------------------------------------------------------------------------

def _dunkler_rahmen(fenster: QWidget) -> None:
    """Titelleiste in der Farbe der Seitenleiste (Windows 11), dunkel oder hell wie das Farbschema."""
    if os.name != "nt":
        return
    try:
        import ctypes
        from ctypes import wintypes as w
        dwm = ctypes.WinDLL("dwmapi")
        dwm.DwmSetWindowAttribute.argtypes = [w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD]
        hwnd = int(fenster.winId())
        an = ctypes.c_int(0 if farbe("leiste").lightness() > 128 else 1)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(an), 4)         # DWMWA_USE_IMMERSIVE_DARK_MODE
        c = farbe("leiste")
        ref = ctypes.c_uint(c.red() | (c.green() << 8) | (c.blue() << 16))
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(ref), 4)        # DWMWA_CAPTION_COLOR
        dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(ref), 4)        # DWMWA_BORDER_COLOR
    except Exception:
        pass


def app_vorbereiten(kennung: str = "NemiCLI.GUI") -> QApplication:
    """QApplication mit der Palette des Farbschemas, Schrift und Symbol."""
    import taskleiste
    taskleiste.prozess_kennung(kennung)                       # vor dem ersten Fenster
    app = QApplication.instance() or QApplication(sys.argv[:1])
    taskleiste.installieren(app, kennung)                     # Symbol in der Taskleiste auch ohne Verknüpfung
    app.setStyle("Fusion")
    app_farben(app)
    app.setFont(schrift(10.5))
    for icon in (Path(getattr(sys, "_MEIPASS", "")) / "nemicli.ico", Path(__file__).resolve().parent.parent / "nemicli.ico"):
        if icon.is_file():
            app.setWindowIcon(QIcon(str(icon)))
            break
    return app


def app_farben(app: QApplication) -> None:
    """Palette der Anwendung (Dialoge, Tooltips, Platzhalter) aus FARBE."""
    pal = app.palette()
    for rolle, name in ((QPalette.ColorRole.Window, "grund"), (QPalette.ColorRole.Base, "flaeche"),
                        (QPalette.ColorRole.Text, "text"), (QPalette.ColorRole.WindowText, "text"),
                        (QPalette.ColorRole.Button, "flaeche"), (QPalette.ColorRole.ButtonText, "text"),
                        (QPalette.ColorRole.Highlight, "lila"), (QPalette.ColorRole.ToolTipBase, "flaeche"),
                        (QPalette.ColorRole.ToolTipText, "text"), (QPalette.ColorRole.PlaceholderText, "blass")):
        pal.setColor(rolle, farbe(name))
    app.setPalette(pal)


def leitung_oeffnen(befehl: str = "/gui") -> Leitung | None:
    """Verbindung zur Sitzung aus NEMICLI_GUI_PIPE/-KEY – ohne sie ein Hinweis und None."""
    adresse = os.environ.pop("NEMICLI_GUI_PIPE", "")       # pop: nicht an geöffnete Programme vererben
    schluessel = os.environ.pop("NEMICLI_GUI_KEY", "")
    try:
        return Leitung(adresse, bytes.fromhex(schluessel))
    except Exception:
        hinweis = QDialog()
        hinweis.setWindowTitle("NemiCLI")
        v = QVBoxLayout(hinweis)
        v.setContentsMargins(24, 20, 24, 20)
        v.addWidget(label("Das Fenster startet aus einer laufenden NemiCLI-Sitzung:\n"
                          f"im Terminal  {befehl}  eingeben.", 11))
        ok = Knopf("OK", mitte=True)
        ok.akzent = True
        ok.clicked.connect(hinweis.accept)
        v.addWidget(ok)
        _dunkler_rahmen(hinweis)
        hinweis.exec()
        return None


def starten() -> int:
    app = app_vorbereiten()
    leitung = leitung_oeffnen()
    if leitung is None:
        return 1
    fenster = Fenster(leitung)
    _dunkler_rahmen(fenster)
    kugel_anhaengen(fenster)
    fenster.show()
    return app.exec()


def kugel_anhaengen(fenster: "Fenster") -> None:
    """Knopf „Zur Kugel werden“ neben den Fenster-Knöpfen, wie im Terminal. Erst beim echten Start: Das Fenster
    meldet sich dann bei der Kugel an."""
    import kugelknopf
    fenster.kugelform = kugelknopf.Kugelform(fenster, farbe("grund").name(), farbe("cyan").name(),
                                             farbe("lila").name())
