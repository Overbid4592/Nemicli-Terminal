"""kugelknopf.py – Knopf „zur Kugel“ in der Titelleiste (Terminal und /gui) und die Verwandlung hin und zurück.

Die Titelleiste zeichnet Windows. Der Knopf ist deshalb ein eigenes kleines Fenster links neben den
Fenster-Knöpfen, das dem Terminal gehört und mitwandert. Beim Verwandeln bewegt sich nur ein Abbild; das Fenster
wird dahinter versteckt, auch in der Taskleiste. Ist keine Kugel mehr da, erscheint es dort von selbst wieder.
"""
from __future__ import annotations

import ctypes
import math
import os
from ctypes import wintypes

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPointF, QRect, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QToolTip, QWidget

import kugelform

DAUER_MS = 620
UEBERGABE = 0.7                    # ab diesem Anteil meldet sich das Fenster als Kugel: sie erscheint unter dem Abbild
NACHKLANG_MS = 320                 # so lange liegt das Abbild noch über der Kugel
TAKT_MS = 150
KUGEL_PRUEFEN_TAKTE = 14           # etwa alle 2 s: gibt es die Kugel noch?
RAND = 40                          # Platz für den Lichthof
TIPP = "Zur Kugel werden"
KEINE_KUGEL = ("Die Kugel ist gerade nicht da.\n"
               "Rechtsklick auf das Wache-Symbol neben der Uhr › „Kugel zeigen“.")
_DWM_UEBERGANG_AUS, _DWM_KNOEPFE = 3, 5       # DWMWA_TRANSITIONS_FORCEDISABLED, DWMWA_CAPTION_BUTTON_BOUNDS


def _dwm():
    d = ctypes.WinDLL("dwmapi")
    for f in (d.DwmGetWindowAttribute, d.DwmSetWindowAttribute):
        f.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        f.restype = ctypes.c_long
    return d


def _windows() -> bool:
    return os.name == "nt" and QGuiApplication.platformName() == "windows"


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD)]


def _schirm_oben(u, hwnd: int) -> int:
    u.MonitorFromWindow.argtypes, u.MonitorFromWindow.restype = [wintypes.HWND, wintypes.DWORD], wintypes.HMONITOR
    u.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MONITORINFO)]
    info = _MONITORINFO(cbSize=ctypes.sizeof(_MONITORINFO))
    return info.rcWork.top if u.GetMonitorInfoW(u.MonitorFromWindow(hwnd, 2), ctypes.byref(info)) else -10 ** 6


def knopf_platz(hwnd: int) -> tuple[int, int, int, int] | None:
    """(x, y, Breite, Höhe) links neben den drei Fenster-Knöpfen, in Bildschirm-Pixeln."""
    if not _windows():
        return None
    try:
        knoepfe, ganz = wintypes.RECT(), wintypes.RECT()
        if _dwm().DwmGetWindowAttribute(hwnd, _DWM_KNOEPFE, ctypes.byref(knoepfe), ctypes.sizeof(knoepfe)) != 0:
            return None
        u = ctypes.WinDLL("user32")
        u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        if not u.GetWindowRect(hwnd, ctypes.byref(ganz)):
            return None
        oben = ganz.top + knoepfe.top
        u.IsZoomed.argtypes = [wintypes.HWND]
        if u.IsZoomed(hwnd):                        # maximiert ragt der Rahmen oben aus dem Bildschirm
            oben = max(oben, _schirm_oben(u, hwnd))
    except (OSError, AttributeError):
        return None
    breite, hoehe = (knoepfe.right - knoepfe.left) // 3, knoepfe.bottom - knoepfe.top
    if breite <= 0 or hoehe <= 0:
        return None
    return ganz.left + knoepfe.left - breite, oben, breite, hoehe


def uebergang(hwnd: int, an: bool) -> None:
    """Die Windows-Animation beim Minimieren: aus, solange die eigene läuft."""
    if _windows():
        try:
            aus = ctypes.c_int(0 if an else 1)
            _dwm().DwmSetWindowAttribute(hwnd, _DWM_UEBERGANG_AUS, ctypes.byref(aus), ctypes.sizeof(aus))
        except (OSError, AttributeError):
            pass


class Knopf(QWidget):
    """Zwei kurze Striche untereinander."""

    def __init__(self, fenster: QWidget, geklickt) -> None:
        super().__init__(fenster, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setToolTip(TIPP)
        self.setAccessibleName(TIPP)
        self.resize(46, 30)
        self._geklickt, self._ueber, self._gedrueckt = geklickt, False, False

    def platzieren(self) -> None:
        f = self.parentWidget()
        if not f.isVisible() or f.isMinimized() or f.isFullScreen():
            self.hide()
            return
        platz = knopf_platz(int(f.winId()))
        if platz is None and _windows():
            self.hide()                             # Platz unbekannt: lieber kein Knopf als einer an falscher Stelle
            return
        if platz is None:
            g = f.frameGeometry()
            self.move(g.right() - 4 * self.width(), g.top())
        if not self.isVisible():
            self.show()
        if platz is not None:
            u = ctypes.WinDLL("user32")
            u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
            r = wintypes.RECT()
            if (u.GetWindowRect(int(self.winId()), ctypes.byref(r))
                    and (r.left, r.top, r.right - r.left, r.bottom - r.top) == platz):
                return
            u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [ctypes.c_uint]
            u.SetWindowPos(int(self.winId()), None, *platz, 0x0004 | 0x0010 | 0x0200)   # NOZORDER|NOACTIVATE|NOOWNERZORDER

    def _hell(self) -> bool:
        """Helle Striche auf dunkler Leiste."""
        if (dunkel := getattr(self.parentWidget(), "leiste_dunkel", None)) is not None:
            return bool(dunkel)                     # Fenster mit eigener Farbe der Titelleiste (/gui)
        if getattr(self.parentWidget(), "durchsichtig", False):
            return True                             # acrylic() stellt die Leiste dunkel
        return QGuiApplication.styleHints().colorScheme() != Qt.ColorScheme.Light

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        ton = 255 if self._hell() else 0
        p.fillRect(self.rect(), QColor(ton, ton, ton, 52 if self._gedrueckt else 30 if self._ueber else 1))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        aktiv = self._ueber or self.parentWidget().isActiveWindow()
        stift = QPen(QColor(ton, ton, ton, 235 if aktiv else 130), 1.3)
        stift.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(stift)
        m = QRectF(self.rect()).center()
        for halb, y in ((5.5, -2.2), (3.0, 2.2)):
            p.drawLine(QPointF(m.x() - halb, m.y() + y), QPointF(m.x() + halb, m.y() + y))
        p.end()

    def enterEvent(self, _ev) -> None:
        self._ueber = True
        self.update()

    def leaveEvent(self, _ev) -> None:
        self._ueber = self._gedrueckt = False
        self.update()

    def mousePressEvent(self, ev) -> None:
        self._gedrueckt = ev.button() == Qt.MouseButton.LeftButton
        self.update()

    def mouseReleaseEvent(self, ev) -> None:
        war, self._gedrueckt = self._gedrueckt, False
        self.update()
        if war and self.rect().contains(ev.position().toPoint()):
            self._geklickt()


def zwischenform(fenster: QRectF, kugel: QRectF, t: float) -> tuple[QRectF, float]:
    """(Rechteck, Eckenradius) bei t: 0 = Fenster, 1 = Kugel. Erst rund und klein, dabei im Bogen zum Ziel."""
    t = max(0.0, min(1.0, t))
    klein = t ** 0.8
    b = fenster.width() + (kugel.width() - fenster.width()) * klein
    h = fenster.height() + (kugel.height() - fenster.height()) * klein
    a, z = fenster.center(), kugel.center()
    bogen = math.sin(math.pi * t) * 0.06
    x = a.x() + (z.x() - a.x()) * t - (z.y() - a.y()) * bogen
    y = a.y() + (z.y() - a.y()) * t + (z.x() - a.x()) * bogen
    rund = 8 + (min(b, h) / 2 - 8) * min(1.0, t * 1.25)
    return QRectF(x - b / 2, y - h / 2, b, h), max(0.0, rund)


class Verwandlung(QWidget):
    """Das Abbild, das sich über allem bewegt. Nimmt keine Maus an und löscht sich am Ende."""

    def __init__(self, fenster: QRect, kugel: QRect, bild: QPixmap | None, farben: tuple[QColor, QColor, QColor]):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.NoDropShadowWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        flaeche = fenster.united(kugel).adjusted(-RAND, -RAND, RAND, RAND)
        self.setGeometry(flaeche)
        self._fenster = QRectF(fenster.translated(-flaeche.topLeft()))
        self._kugel = QRectF(kugel.translated(-flaeche.topLeft()))
        self._bild, self._farben, self.stand = bild, farben, 0.0
        self._lauf = QVariantAnimation(self)
        self._lauf.setDuration(DAUER_MS)
        self._lauf.setEasingCurve(QEasingCurve.Type.InOutCubic)

    def starten(self, zur_kugel: bool, schritt, fertig) -> None:
        """`schritt(Anteil)` bei jedem Bild, `fertig()` am Ende; geschlossen wird von außen."""
        self.stand = 0.0 if zur_kugel else 1.0
        self._lauf.setStartValue(self.stand)
        self._lauf.setEndValue(1.0 - self.stand)

        def setzen(wert) -> None:
            self.stand = float(wert)
            self.update()
            schritt(self.stand if zur_kugel else 1.0 - self.stand)
        self._lauf.valueChanged.connect(setzen)
        self._lauf.finished.connect(fertig)
        self.show()
        self.repaint()                              # liegt schon da, bevor das Fenster verschwindet
        self._lauf.start()

    def ausklingen(self) -> None:
        a = QVariantAnimation(self)
        a.setDuration(NACHKLANG_MS)
        a.setStartValue(1.0)
        a.setEndValue(0.0)
        a.valueChanged.connect(lambda w: self.setWindowOpacity(float(w)))
        a.finished.connect(self.close)
        a.start()

    def paintEvent(self, _ev) -> None:
        r, rund = zwischenform(self._fenster, self._kugel, self.stand)
        grund, akzent, akzent2 = self._farben
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        glut = max(0.0, min(1.0, self.stand * 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(5):                          # Lichthof
            f = QColor(akzent)
            f.setAlphaF(0.20 * glut * (1 - i / 5))
            p.setPen(QPen(f, 3 + i * 5))
            p.drawRoundedRect(r, rund, rund)
        form = QPainterPath()
        form.addRoundedRect(r, rund, rund)
        p.save()
        p.setClipPath(form)
        p.fillRect(r, grund)
        inhalt = max(0.0, min(1.0, (0.85 - self.stand) / 0.5))
        if self._bild is not None and inhalt > 0:
            p.setOpacity(inhalt)
            p.drawPixmap(r, self._bild, QRectF(self._bild.rect()))
            p.setOpacity(1.0)
        if inhalt < 1:
            g = QRadialGradient(r.center(), max(1.0, max(r.width(), r.height()) / 2))
            for stelle, farbe, deckung in ((0.0, akzent2, 0.75), (0.7, akzent, 0.45), (1.0, akzent, 0.15)):
                f = QColor(farbe)
                f.setAlphaF(deckung * (1 - inhalt))
                g.setColorAt(stelle, f)
            p.fillRect(r, g)
        p.restore()
        rand = QColor(akzent)
        rand.setAlphaF(0.35 + 0.65 * glut)
        p.setPen(QPen(rand, 1.5 + 1.5 * glut))
        p.drawPath(form)
        p.end()


class Kugelform(QObject):
    """Steuert Knopf und Verwandlung eines NemiCLI-Fensters (Terminal oder /gui). Hängt sich über einen
    Ereignisfilter an."""

    def __init__(self, fenster: QWidget, grund: str, akzent: str, akzent2: str) -> None:
        super().__init__(fenster)
        self.fenster = fenster
        self._farben = (QColor(grund), QColor(akzent), QColor(akzent2))
        self.form = "fenster"
        self.arbeitet = self.frage = False
        self.ruht = False                           # ein anderes Fenster (/gui) steht gerade für die Sitzung
        self._platz: QRect | None = None            # Lage des Fensters, bevor es zur Kugel wurde
        self._abbild: QPixmap | None = None
        self._lauf: Verwandlung | None = None
        self._takte = 0
        self.knopf = Knopf(fenster, self.zur_kugel)
        self._takt = QTimer(self)
        self._takt.setInterval(TAKT_MS)
        self._takt.timeout.connect(self._ticken)
        self._takt.start()
        fenster.installEventFilter(self)
        self._melden()

    # --- Meldungen
    def _melden(self) -> None:
        if not self.ruht:
            kugelform.fenster_melden(self.form, self.arbeitet, self.frage)

    def melden(self) -> None:
        """Erneut bei der Kugel melden, z. B. nachdem ein Vorgänger im selben Prozess sich abgemeldet hat."""
        self._melden()

    def stand_setzen(self, name: str, an: bool) -> None:
        """arbeitet · frage: Die Kugel dreht ihren Ring und sagt Bescheid."""
        if getattr(self, name) != an:
            setattr(self, name, an)
            self._melden()

    def ruhen(self, an: bool) -> None:
        """Solange ein anderes Fenster der Sitzung (/gui) die Kugel führt: weder melden noch holen lassen.
        Danach meldet sich dieses Fenster wieder als Fenster."""
        if self.ruht == an:
            return
        self.ruht = an
        if not an:
            self.form = "fenster"
            self._melden()

    def eventFilter(self, obj, ev) -> bool:
        art = ev.type()
        if obj is self.fenster:
            if art in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.Hide):
                self.knopf.platzieren()
                if art == QEvent.Type.Show:         # Windows ordnet das Fenster erst danach endgültig an
                    QTimer.singleShot(0, self.knopf, self.knopf.platzieren)
            elif art == QEvent.Type.WindowStateChange:
                if self.form == "kugel" and self._lauf is None and not self.fenster.isMinimized():
                    self.form = "fenster"           # auf anderem Weg zurückgeholt (Symbol im Tray)
                    self._melden()
                QTimer.singleShot(0, self.knopf, self.knopf.platzieren)
            elif art in (QEvent.Type.WindowActivate, QEvent.Type.WindowDeactivate):
                self.knopf.update()
            elif art == QEvent.Type.Close:
                self.beenden()
        return False

    def beenden(self) -> None:
        self._takt.stop()
        self.knopf.hide()
        if self._lauf is not None:
            self._lauf.close()
            self._lauf = None
        kugelform.fenster_weg()

    def _verschwinden(self) -> None:
        """Als Kugel steht das Terminal auch nicht mehr in der Taskleiste."""
        # Das letzte sichtbare Fenster ist damit weg: Schließt danach ein Hilfsfenster, liefe die Sitzung sonst aus.
        # Beendet wird ausdrücklich beim Schließen des Terminals.
        QGuiApplication.instance().setQuitOnLastWindowClosed(False)
        self.fenster.showMinimized()
        self.fenster.hide()

    def _in_die_taskleiste(self) -> None:
        """Niemand kann das versteckte Fenster mehr holen: minimiert zeigen, der Knopf blinkt."""
        self.form = "fenster"
        self._melden()
        self.fenster.showMinimized()
        QGuiApplication.instance().alert(self.fenster, 0)

    def _unerreichbar(self) -> bool:
        """Die Kugel ist weg, oder ein anderes Terminal hat sich bei ihr gemeldet."""
        if kugelform.kugel_ort() is None:
            return True
        f = kugelform.fenster()
        return f is not None and f.get("pid") != os.getpid()

    def _ticken(self) -> None:
        if self._lauf is not None or self.ruht:
            return
        self.knopf.platzieren()                     # Skalierung, Bildschirmwechsel, Vollbild
        if kugelform.geholt():
            self.zum_fenster()
            return
        self._takte += 1
        if self.form == "kugel" and self._takte % KUGEL_PRUEFEN_TAKTE == 0 and self._unerreichbar():
            self._in_die_taskleiste()

    # --- Verwandeln
    @staticmethod
    def _kreis(ort: dict) -> QRect:
        d = max(16, min(400, ort["d"]))
        return QRect(ort["x"] - d // 2, ort["y"] - d // 2, d, d)

    def _bewegt(self) -> bool:
        return bool(getattr(self.fenster, "weich", True))

    def zur_kugel(self) -> None:
        if self._lauf is not None or self.form == "kugel":
            return
        ort = kugelform.kugel_ort()
        if ort is None:
            QToolTip.showText(self.knopf.mapToGlobal(self.knopf.rect().bottomLeft()), KEINE_KUGEL, self.knopf)
            return
        f = self.fenster
        self._platz, self._abbild = QRect(f.geometry()), f.grab()
        hwnd = int(f.winId())
        if not self._bewegt():
            self.form = "kugel"
            self._melden()
            self._verschwinden()
            return
        v = self._lauf = Verwandlung(self._platz, self._kreis(ort), self._abbild, self._farben)

        def schritt(anteil: float) -> None:
            if anteil >= UEBERGABE and self.form != "kugel":
                self.form = "kugel"
                self._melden()

        def fertig() -> None:
            schritt(1.0)
            self._lauf = None
            uebergang(hwnd, True)
            v.ausklingen()
        v.starten(True, schritt, fertig)
        uebergang(hwnd, False)
        self._verschwinden()

    def _zeigen(self) -> None:
        f = self.fenster
        f.setWindowState((f.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive)
        f.show()
        f.raise_()
        f.activateWindow()
        if (neu := getattr(f, "balken_neu", None)) is not None:
            QTimer.singleShot(400, f, neu)          # der Knopf in der Taskleiste ist neu und noch ohne Fortschritt

    def zum_fenster(self) -> None:
        """Von der Kugel gerufen. War das Fenster nur minimiert oder verdeckt, kommt es ohne Verwandlung nach vorn."""
        ort = kugelform.kugel_ort() if self.form == "kugel" else None
        if self.form == "kugel":
            self.form = "fenster"
            self._melden()
        if ort is None or self._platz is None or not self._bewegt():
            self._zeigen()
            return
        self._aufgehen(ort, self._platz, self._abbild, self._zeigen)

    def _aufgehen(self, ort: dict, platz: QRect, abbild: QPixmap | None, zeigen) -> None:
        hwnd = int(self.fenster.winId())
        v = self._lauf = Verwandlung(platz, self._kreis(ort), abbild, self._farben)
        uebergang(hwnd, False)

        def fertig() -> None:
            self._lauf = None
            zeigen()
            uebergang(hwnd, True)
            self._abbild = None
            QTimer.singleShot(60, v, v.close)          # erst weg, wenn das Fenster darunter steht
        v.starten(False, lambda _a: None, fertig)

    def erster_auftritt(self) -> None:
        """Nach dem ersten Zeigen: Hat die Kugel dieses Fenster gestartet, geht es aus ihr heraus auf."""
        if not kugelform.geholt(0) or not self._bewegt() or (ort := kugelform.kugel_ort()) is None:
            return
        f = self.fenster
        deckkraft = f.windowOpacity()
        f.setWindowOpacity(0.0)
        self.knopf.hide()

        def zeigen() -> None:
            f.setWindowOpacity(deckkraft)
            self.knopf.platzieren()
            f.raise_()
            f.activateWindow()
        QTimer.singleShot(DAUER_MS * 3, f, lambda: f.setWindowOpacity(deckkraft))  # sichtbar, was auch passiert
        self._aufgehen(ort, QRect(f.geometry()), None, zeigen)
