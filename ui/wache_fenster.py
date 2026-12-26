"""wache_fenster.py – 🛡 Wache-Fenster (/wache fenster): Alarme sichten, Steckbrief, Urteil per Klick, Wache-KI.

Links eine schmale Leiste (Alarme · Verlauf · Vorprüfer · Zurücksetzen), daneben das Status-Schild mit dem Verlauf der letzten
Tage, Filter-Chips, Suche und die Alarme nach Programm gruppiert. Rechts der Steckbrief: der Alarm in einem Satz,
Beleg-Kacheln, der Vorschlag der Wache-KI, die Urteils-Knöpfe und Reiter für Belege, Verlauf des Programms,
ähnliche Alarme und Aufträge an die KI. Unten eine Statusleiste, unten rechts die Kugel: die Wache-KI mit eigenem
Cloud-Modell. Sie liest, prüft und schlägt vor – geurteilt wird nur mit einem Klick. ESC hält die KI an.

Die Seite „Vorprüfer“ richtet das kleine lokale Modell mit einem Knopf ein: Grundmodell laden, lernen, einschalten.
Die Seite „Zurücksetzen“: nur ML (teil) oder alles (voll), jeweils erst nach getipptem „Confirm“ + Datum.
"""
from __future__ import annotations

import os
import re

import rueckfrage
from design import FARBE, farbe, schrift
from gui_fenster import Knopf, _dunkler_rahmen, app_vorbereiten, label, rollbereich
from office_kugel import OfficeAI
from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QKeySequence, QLinearGradient, QPainter, QPainterPath, QPalette, QPen,
                           QShortcut)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QMenu,
    QProgressBar,
    QStackedWidget,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

# Ansichten (Schlüssel wie wachezentrale.FILTER) mit Text und Farbe der Chips
CHIPS = [("aktiv", "Aktiv", "cyan"), ("offen", "Offen", "orange"), ("unklar", "Unklar", "warn"),
         ("unpruefbar", "Nicht prüfbar", "blass"), ("echt", "Echt", "fehler"), ("harmlos", "Harmlos", "ok"),
         ("erledigt", "Erledigt", "dim")]
# Urteil (gespeicherter Status) · Symbol · Text · Farbe
URTEIL_KNOEPFE = [("harmlos", "🟢", "Harmlos", "ok"), ("gesehen", "🟡", "Unklar", "warn"),
                  ("unpruefbar", "🔒", "Nicht prüfbar", "blass"), ("echt", "🔴", "Echt", "fehler"),
                  ("erledigt", "✔", "Erledigt", "cyan")]
URTEIL_TEXT = {"harmlos": "🟢 harmlos", "gesehen": "🟡 unklar", "unpruefbar": "🔒 nicht prüfbar", "echt": "🔴 echt",
               "erledigt": "✔ erledigt"}
ART_FARBE = {"echt": "fehler", "offen": "orange", "unklar": "warn", "unpruefbar": "blass", "harmlos": "ok",
             "erledigt": "dim"}
ART_RANG = {"echt": 5, "offen": 4, "unklar": 3, "unpruefbar": 2, "erledigt": 1, "harmlos": 0}
AVATAR_FARBEN = ("cyan", "lila", "ok", "warn")
AUFTRAEGE = [
    ("🔎", "Diesen prüfen", "Prüf den gewählten Alarm: Belege sammeln, wenn nötig recherchieren, einordnen und "
                           "bewerten. Sag mir kurz, was es ist und warum."),
    ("📋", "Alle offenen", "Geh alle offenen Alarme durch: prüfen, wenn nötig recherchieren, die belegten bewerten. "
                          "Zum Schluss eine kurze Tabelle Alarm · Einordnung · Beleg."),
    ("🌐", "Recherchieren", "Recherchier im Netz, was das Programm des gewählten Alarms ist und wer es herstellt – "
                           "und vergleiche das mit Pfad und Signatur hier auf dem Rechner."),
    ("🔐", "Signatur prüfen", "Prüf die Signatur der Datei des gewählten Alarms und sag mir, was sie bedeutet."),
    ("🧭", "Was ist neu?", "Was hat die Wache in den letzten 24 Stunden gemeldet? Kurz, nach Einordnung sortiert."),
]
REITER = ("Belege", "Verlauf dieses Programms", "Ähnliche Alarme", "Frag die Wache-KI")
VP_SCHRITTE = (("modell", "Grundmodell laden"), ("sammeln", "Urteile sammeln"), ("lernen", "Auf diesem PC lernen"),
               ("bereit", "Einschalten"))
VP_KNOPF = {"modell": "Vorprüfer einrichten", "lernen": "Jetzt lernen", "aus": "Einschalten"}


def _farbe(name: str, alpha: int | None = None) -> QColor:
    """Farbe der Palette; „orange“ liegt zwischen Warnung und Fehler (passt zu jeder Palette)."""
    if name == "orange":
        a, b = farbe("warn"), farbe("fehler")
        c = QColor((a.red() + b.red()) // 2, (a.green() + b.green()) // 2, (a.blue() + b.blue()) // 2)
    else:
        c = farbe(name if name in FARBE else "dim")
    if alpha is not None:
        c.setAlpha(alpha)
    return c


def _rgba(name: str, alpha: int) -> str:
    c = _farbe(name)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha})"


def _karte(name: str, rand: str = "rand", grund: str = "flaeche", radius: int = 14) -> QFrame:
    k = QFrame()
    k.setObjectName(name)
    k.setStyleSheet(f"QFrame#{name} {{ background: {FARBE[grund]}; border: 1px solid "
                    f"{_rgba(rand, 255) if rand != 'rand' else FARBE['rand']}; border-radius: {radius}px; }}")
    return k


def _feld_stil() -> str:
    return (f"QLineEdit, QComboBox {{ background: {FARBE['flaeche']}; color: {FARBE['text']}; "
            f"border: 1px solid {FARBE['rand']}; border-radius: 10px; padding: 6px 10px; }}")


def _html(text) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


UMBRUCH = "​"                       # unsichtbare Umbruchstelle
_LANGES_WORT = re.compile(r"\S{48,}")
UMBRUCH_ALLE = 40


def umbrechbar(text) -> str:
    """Lange Wörter ohne Leerzeichen (kodierte Kommandozeilen, Hashes, lange Pfade) bekommen alle UMBRUCH_ALLE
    Zeichen eine unsichtbare Umbruchstelle. QLabel bricht nur an Leerzeichen um – ein einziges langes Wort machte
    die rechte Seite sonst breiter als das Fenster."""
    return _LANGES_WORT.sub(lambda m: UMBRUCH.join(m.group(0)[i:i + UMBRUCH_ALLE]
                                                   for i in range(0, len(m.group(0)), UMBRUCH_ALLE)), str(text))


def signatur_farbe(sig: str) -> str:
    """Grün nur bei gültig geprüfter Kette („signiert:“), neutral bei einem nur gelesenen Namen."""
    if sig.startswith("signiert:"):
        return "ok"
    if sig.startswith("Signierer laut Datei:"):
        return "text"
    return "fehler" if sig.startswith(("VORSICHT", "NICHT")) else "warn"


class Wert(QLabel):
    """Messwert aus dem Alarm: umbrechbar (umbrechbar) und beim Kopieren ohne die unsichtbaren Umbruchstellen."""

    def __init__(self, text, groesse: float, farbname: str, fett: bool = False, waehlbar: bool = True):
        super().__init__(umbrechbar(text))
        self.roh = str(text)
        self.setFont(schrift(groesse, fett))
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.WindowText, farbe(farbname if farbname in FARBE else "text"))
        self.setPalette(pal)
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setMinimumWidth(1)
        if waehlbar:
            self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

    def kopiertext(self, alles: bool = False) -> str:
        return self.roh if alles or not self.hasSelectedText() else self.selectedText().replace(UMBRUCH, "")

    def keyPressEvent(self, e):  # noqa: N802
        if e.matches(QKeySequence.StandardKey.Copy):
            QApplication.clipboard().setText(self.kopiertext())
            return
        super().keyPressEvent(e)

    def contextMenuEvent(self, e):  # noqa: N802
        menue = QMenu(self)
        kopieren = menue.addAction("Kopieren", lambda: QApplication.clipboard().setText(self.kopiertext()))
        kopieren.setEnabled(self.hasSelectedText())
        menue.addAction("Alles kopieren", lambda: QApplication.clipboard().setText(self.kopiertext(True)))
        menue.exec(e.globalPos())


# ---------------------------------------------------------------------------
# Bausteine
# ---------------------------------------------------------------------------

class FlussLayout(QLayout):
    """Reiht Widgets nebeneinander und bricht um, wenn die Breite nicht reicht (für die Chips)."""

    def __init__(self, parent=None, abstand: int = 6):
        super().__init__(parent)
        self._teile = []
        self._abstand = abstand
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):  # noqa: N802 – Qt-Name
        self._teile.append(item)

    def count(self) -> int:
        return len(self._teile)

    def itemAt(self, i):  # noqa: N802
        return self._teile[i] if 0 <= i < len(self._teile) else None

    def takeAt(self, i):  # noqa: N802
        return self._teile.pop(i) if 0 <= i < len(self._teile) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, breite: int) -> int:  # noqa: N802
        return self._ordnen(QRect(0, 0, breite, 0), nur_messen=True)

    def setGeometry(self, rect):  # noqa: N802
        super().setGeometry(rect)
        self._ordnen(rect, nur_messen=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        s = QSize()
        for t in self._teile:
            s = s.expandedTo(t.minimumSize())
        return s

    def _ordnen(self, rect: QRect, nur_messen: bool) -> int:
        x, y, zeile = rect.x(), rect.y(), 0
        for t in self._teile:
            w = t.sizeHint()
            if x + w.width() > rect.right() + 1 and zeile > 0:
                x, y, zeile = rect.x(), y + zeile + self._abstand, 0
            if not nur_messen:
                t.setGeometry(QRect(QPoint(x, y), w))
            x += w.width() + self._abstand
            zeile = max(zeile, w.height())
        return y + zeile - rect.y()


class Chip(Knopf):
    """Filter-Chip: runde Pille in der Farbe seiner Ansicht."""

    def __init__(self, text: str, farbname: str):
        super().__init__(text, klein=True, mitte=True)
        self.farbname = farbname

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 26, 28)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        hover = self.underMouse()
        p.setBrush(_farbe(self.farbname, 64 if self.aktiv else 40 if hover else 22))
        p.setPen(QPen(_farbe(self.farbname, 200 if self.aktiv else 90), 1))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        f = schrift(9.5, self.aktiv)
        p.setFont(f)
        p.setPen(farbe("text") if self.aktiv or hover else farbe("dim"))
        p.drawText(r, int(Qt.AlignmentFlag.AlignCenter), self.text())


class RandKnopf(Knopf):
    """Knopf mit farbigem Rand (Urteile) – oder voll gefüllt (`voll`, z. B. „Übernehmen“)."""

    def __init__(self, text: str, symbol: str, farbname: str, voll: bool = False):
        super().__init__(text, symbol, klein=True, mitte=True)
        self.farbname = farbname
        self.voll = voll

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.fontMetrics().horizontalAdvance(self._anzeige()) + 30, 34)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.4)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        hover = self.underMouse() and self.isEnabled()
        if self.voll:
            p.setBrush(_farbe(self.farbname, 255 if hover else 225))
            p.setPen(Qt.PenStyle.NoPen)
        else:
            p.setBrush(_farbe(self.farbname, 46) if hover or self.isDown() else farbe("flaeche"))
            p.setPen(QPen(_farbe(self.farbname, 230 if hover else 170), 1.2))
        p.drawRoundedRect(r, 10, 10)
        p.setFont(schrift(9.5, self.voll))
        p.setPen(farbe("grund") if self.voll else farbe("text"))
        p.drawText(r, int(Qt.AlignmentFlag.AlignCenter), self._anzeige())


def ruecksetz_text(art: str) -> str:
    from wache import zuruecksetzen as WR
    return WR.beschreibung(art)


class Bestaetigung(QDialog):
    """Sicherheitsfrage vor dem Zurücksetzen: Der Knopf geht erst an, wenn „Confirm“ + heutiges Datum getippt ist –
    ein Klick allein (etwa von einem Programm) reicht nicht. Die Hauptseite prüft die Eingabe noch einmal."""

    def __init__(self, eltern: QWidget | None, art: str):
        super().__init__(eltern)
        from wache import zuruecksetzen as WR
        self._wr = WR
        self.setWindowTitle("♻ Bist du sicher?")
        self.setModal(True)
        self.setMinimumWidth(520)
        self.setStyleSheet(f"QDialog {{ background: {FARBE['grund']}; }}")
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 18)
        v.setSpacing(12)
        v.addWidget(label("Bist du sicher?", 16, "text", fett=True))
        v.addWidget(label(WR.beschreibung(art), 10.5, "dim"))
        hinweis = label(f"Zum Bestätigen tippe genau: <b>{_html(WR.erwartet())}</b>", 10.5, "text")
        hinweis.setTextFormat(Qt.TextFormat.RichText)
        v.addWidget(hinweis)
        self.feld = QLineEdit()
        self.feld.setStyleSheet(_feld_stil())
        self.feld.setPlaceholderText("Confirm + heutiges Datum")
        v.addWidget(self.feld)
        zeile = QHBoxLayout()
        zeile.addStretch(1)
        abbrechen = RandKnopf("Abbrechen", "✕", "blass")
        abbrechen.clicked.connect(self.reject)
        zeile.addWidget(abbrechen)
        self.ok = RandKnopf("Zurücksetzen", "♻", "fehler" if art == "voll" else "warn", voll=True)
        self.ok.setEnabled(False)
        self.ok.clicked.connect(self.accept)
        zeile.addWidget(self.ok)
        v.addLayout(zeile)
        self.feld.textChanged.connect(lambda t: self.ok.setEnabled(WR.bestaetigt(t)))
        self.feld.returnPressed.connect(lambda: self.ok.isEnabled() and self.accept())
        self.feld.setFocus()

    def eingabe(self) -> str:
        return self.feld.text()


class Schild(QWidget):
    """Großes Status-Schild mit Zahl oder Häkchen."""

    def __init__(self):
        super().__init__()
        self.farbname, self.zeichen = "ok", "✓"
        self.setFixedSize(84, 96)

    def setzen(self, farbname: str, zeichen: str) -> None:
        self.farbname, self.zeichen = farbname, zeichen
        self.update()

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        pfad = QPainterPath()
        pfad.moveTo(w / 2, 4)
        pfad.lineTo(w - 6, 18)
        pfad.cubicTo(w - 6, 60, w / 2 + 12, 84, w / 2, h - 4)
        pfad.cubicTo(w / 2 - 12, 84, 6, 60, 6, 18)
        pfad.closeSubpath()
        c = _farbe(self.farbname)
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0, _farbe(self.farbname, 230))
        g.setColorAt(1, c.darker(260))
        p.setBrush(QBrush(g))
        p.setPen(QPen(c.lighter(130), 2))
        p.drawPath(pfad)
        p.setPen(farbe("grund"))
        p.setFont(schrift(26 if len(self.zeichen) < 3 else 18, True))
        p.drawText(QRectF(0, 6, w, h - 16), int(Qt.AlignmentFlag.AlignCenter), self.zeichen)


class Verlauf(QWidget):
    """Alarme je Tag als Balken; oben orange, was davon noch wartet. Zeigt beim Drüberfahren die Zahlen."""

    def __init__(self):
        super().__init__()
        self.tage: list[dict] = []
        self.setFixedHeight(64)
        self.setMouseTracking(True)

    def setzen(self, tage: list[dict]) -> None:
        self.tage = [t for t in tage if isinstance(t, dict)]
        self.update()

    def _breite(self) -> float:
        return self.width() / max(1, len(self.tage))

    def paintEvent(self, _):  # noqa: N802
        if not self.tage:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h, b = self.height() - 14, self._breite()
        hoechst = max(1, max(int(t.get("alle", 0)) for t in self.tage))
        p.setPen(Qt.PenStyle.NoPen)
        for i, t in enumerate(self.tage):
            alle, offen = int(t.get("alle", 0)), int(t.get("offen", 0))
            hoch = max(3.0, alle / hoechst * h)
            r = QRectF(i * b + 3, h - hoch, max(2.0, b - 6), hoch)
            p.setBrush(_farbe("cyan", 150 if alle else 50))
            p.drawRoundedRect(r, 3, 3)
            if offen:
                teil = max(4.0, hoch * offen / max(alle, 1))
                p.setBrush(_farbe("orange"))
                p.drawRoundedRect(QRectF(r.x(), r.y(), r.width(), min(r.height(), teil)), 3, 3)
        p.setPen(farbe("blass"))
        p.setFont(schrift(7))
        p.drawText(QRectF(0, h + 2, self.width(), 12), int(Qt.AlignmentFlag.AlignLeft),
                   f"vor {len(self.tage)} Tagen")
        p.drawText(QRectF(0, h + 2, self.width(), 12), int(Qt.AlignmentFlag.AlignRight), "heute")

    def mouseMoveEvent(self, e):  # noqa: N802
        if not self.tage:
            return
        i = min(len(self.tage) - 1, max(0, int(e.position().x() // self._breite())))
        t = self.tage[i]
        QToolTip.showText(e.globalPosition().toPoint(),
                          f"{t.get('tag', '')}: {t.get('alle', 0)} Alarm(e), davon {t.get('offen', 0)} wartend", self)


class Avatar(QWidget):
    def __init__(self, text: str, farbname: str, groesse: int = 34):
        super().__init__()
        self.text = (str(text or "?").strip() or "?")[0].upper()
        self.farbname = farbname
        self.setFixedSize(groesse, groesse)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_farbe(self.farbname, 60))
        p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        p.setPen(_farbe(self.farbname).lighter(120))
        p.setFont(schrift(max(8.0, self.width() / 2.9), True))
        p.drawText(self.rect(), int(Qt.AlignmentFlag.AlignCenter), self.text)


def _avatar_farbe(name: str) -> str:
    return AVATAR_FARBEN[sum(map(ord, str(name).lower())) % len(AVATAR_FARBEN)]


class Klickzeile(QFrame):
    """Klickbare Zeile (Alarm in einer Gruppe, im Verlauf oder bei den ähnlichen)."""
    geklickt = Signal()

    def __init__(self, name: str = "zeile"):
        super().__init__()
        self.setObjectName(name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, e):  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.geklickt.emit()
        super().mousePressEvent(e)


class Gruppe(QFrame):
    """Ein Programm mit seinen Alarmen: Kopf (Avatar, Name, letzter Alarm, Anzahl) und aufklappbare Zeilen."""
    gewaehlt = Signal(str)

    def __init__(self, name: str, alarme: list[dict], offen: bool, gewaehlt_id: str):
        super().__init__()
        self.name, self.alarme, self.offen = name, alarme, offen
        self.ids = [a["id"] for a in alarme]
        aktiv = gewaehlt_id in self.ids
        self.setObjectName("gruppe")
        self.setStyleSheet(f"QFrame#gruppe {{ background: {FARBE['flaeche_hell' if aktiv else 'flaeche']}; "
                           f"border: 1px solid {_rgba('cyan', 255) if aktiv else FARBE['rand']}; "
                           "border-radius: 12px; }")
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 8, 12, 8)
        v.setSpacing(3)
        kopf = Klickzeile("gkopf")
        kopf.setStyleSheet("QFrame#gkopf { background: transparent; border: none; }")
        z = QHBoxLayout(kopf)
        z.setContentsMargins(0, 0, 0, 0)
        z.setSpacing(8)
        z.addWidget(label("▾" if offen else "▸", 10, "blass", umbruch=False))
        z.addWidget(Avatar(name, _avatar_farbe(name)))
        t = QVBoxLayout()
        t.setSpacing(0)
        t.addWidget(label(name, 10.5, "text", fett=True, umbruch=False))
        neu = alarme[0]
        unter = label(f"{neu.get('titel', '')} · zuletzt {neu.get('zeit', '')}", 8.5, "blass", umbruch=False)
        unter.setMinimumWidth(10)
        t.addWidget(unter)
        z.addLayout(t, 1)
        schlimmste = max((a.get("art", "offen") for a in alarme), key=lambda x: ART_RANG.get(x, 0))
        anzahl = label(str(sum(int(a.get("anzahl", 1) or 1) for a in alarme)), 9, "text", fett=True, umbruch=False)
        anzahl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        anzahl.setMinimumWidth(30)
        anzahl.setStyleSheet(f"background: {_rgba(ART_FARBE.get(schlimmste, 'dim'), 90)}; border-radius: 9px; "
                             "padding: 3px 6px;")
        anzahl.setToolTip(f"{len(alarme)} Alarm(e) · schlimmster Stand: {schlimmste}")
        z.addWidget(anzahl)
        kopf.geklickt.connect(self._kopf_klick)
        v.addWidget(kopf)
        if offen:
            for a in alarme[:30]:
                v.addWidget(self._zeile(a, a["id"] == gewaehlt_id))
            if len(alarme) > 30:
                v.addWidget(label(f"      … und {len(alarme) - 30} weitere – Suche eingrenzen", 8.5, "blass"))

    def _zeile(self, a: dict, aktiv: bool) -> QFrame:
        z = Klickzeile("gzeile")
        z.setStyleSheet(f"QFrame#gzeile {{ background: {_rgba('cyan', 40) if aktiv else 'transparent'}; "
                        "border: none; border-radius: 6px; }")
        h = QHBoxLayout(z)
        h.setContentsMargins(44, 2, 4, 2)
        h.setSpacing(6)
        punkt = label("●", 8, "dim", umbruch=False)
        WacheFenster._farbe_setzen(punkt, ART_FARBE.get(str(a.get("art") or ""), "dim"))
        h.addWidget(punkt)
        h.addWidget(label(a.get("zeit", ""), 8.5, "dim", umbruch=False))
        mal = f" ×{a['anzahl']}" if int(a.get("anzahl", 1) or 1) > 1 else ""
        titel = label(f"{a.get('titel', '')}{mal}", 8.5, "dim", umbruch=False)
        titel.setMinimumWidth(10)
        h.addWidget(titel, 1)
        h.addWidget(label(a.get("regel", ""), 8, "blass", umbruch=False))
        z.setToolTip(f"{a.get('symbol', '')} {a.get('status_text', '')} · {a.get('subjekt', '')}")
        z.geklickt.connect(lambda aid=a["id"]: self.gewaehlt.emit(aid))
        return z

    def _kopf_klick(self) -> None:
        self.gewaehlt.emit("+" + self.name)


# ---------------------------------------------------------------------------
# Kugel
# ---------------------------------------------------------------------------

class WacheAI(OfficeAI):
    """Die Kugel des Wache-Fensters: eigene schnelle Aufträge, eigener Gruß."""

    def stand(self, name: str, modell: bool, gesichter: dict | None = None) -> None:
        super().stand(name, modell, gesichter)
        self.blase.titel.setText(f"{self.name} · Wache")
        self.kugel.setToolTip(f"{self.name} – Wache-KI: Alarme erklären, prüfen, vorschlagen")

    def app_setzen(self, app: str) -> None:
        self.app = app
        knoepfe = []
        for zeichen, text, auftrag in AUFTRAEGE:
            k = Knopf(text, zeichen, klein=True)
            k.setToolTip(auftrag)
            k.clicked.connect(lambda _=False, a=auftrag, t=text: self.fragen(a, t))
            knoepfe.append(k)
        self.blase.chips_setzen(knoepfe)
        self.feld.eingabe.setPlaceholderText("z. B. „Ist dieser Alarm gefährlich?“ oder „Was war heute Nacht los?“")

    def _begruessung(self) -> str:
        return ("Ich schaue mir die Alarme mit dir an – mit Belegen, nicht mit Vermutungen. Wähl links einen Alarm "
                "oder nimm einen Knopf. Ich prüfe, recherchiere und bewerte – jedes Urteil kannst du per Knopf "
                "ändern. ESC hält mich an.")

    def ausklappen(self, fokus: bool = False) -> None:
        erster = not self.offen
        super().ausklappen(fokus)
        if erster and not self.blase.isVisible() and not self.laufend:
            self.blase.zeigen(status="", text=self._begruessung())
            self.blase.show()
            self.anordnen()


# ---------------------------------------------------------------------------
# Fenster
# ---------------------------------------------------------------------------

class WacheFenster(QWidget):
    def __init__(self, leitung=None):
        super().__init__()
        self.leitung = leitung
        self.gewaehlt = ""
        self.alarm: dict = {}
        self.vorschlag: dict = {}
        self.alarme: list[dict] = []
        self.zahl: dict = {}
        self.lage: dict = {}
        self.offene_gruppen: set[str] = set()
        self.filter = "aktiv"
        self.reiter = 0
        self.vp: dict = {}
        self._laedt = False
        self.setObjectName("wache")
        self.setWindowTitle("Nemi Wache")
        self.resize(1400, 880)
        self.setStyleSheet(f"QWidget#wache {{ background: {FARBE['grund']}; }}")

        gesamt = QVBoxLayout(self)
        gesamt.setContentsMargins(0, 0, 0, 0)
        gesamt.setSpacing(0)
        haupt = QHBoxLayout()
        haupt.setContentsMargins(0, 0, 0, 0)
        haupt.setSpacing(0)
        gesamt.addLayout(haupt, 1)
        haupt.addWidget(self._leiste_bauen())
        self.seiten = QStackedWidget()
        self.seiten.addWidget(self._alarmseite_bauen())
        self.seiten.addWidget(self._vorpruefer_seite_bauen())
        self.seiten.addWidget(self._ruecksetz_seite_bauen())
        haupt.addWidget(self.seiten, 1)
        gesamt.addWidget(self._statusleiste_bauen())
        self._leer("Wähl links einen Alarm.")

        self.nemi = WacheAI(self, self._kontext)
        self.nemi.frage_senden.connect(self.senden)
        self.nemi.stopp.connect(lambda nr: self.senden({"op": "stopp", "id": nr}))
        self._esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self.nemi.anhalten)

        if leitung is not None:
            leitung.ereignis.connect(self._ereignis)
            leitung.getrennt.connect(self._getrennt)
            leitung.senden({"op": "start"})

    # -- Aufbau ------------------------------------------------------------------------------
    def _leiste_bauen(self) -> QFrame:
        leiste = QFrame()
        leiste.setObjectName("leiste")
        leiste.setFixedWidth(64)
        leiste.setStyleSheet(f"QFrame#leiste {{ background: {FARBE['leiste']}; border-right: 1px solid "
                             f"{FARBE['rand']}; }}")
        lv = QVBoxLayout(leiste)
        lv.setContentsMargins(9, 16, 9, 16)
        lv.setSpacing(12)
        self.leiste_knoepfe = []
        for nr, (zeichen, tipp) in enumerate((("🛡", "Alarme"), ("🕓", "Verlauf – alle Alarme"),
                                              ("🧠", "Vorprüfer einrichten und lernen"),
                                              ("♻", "Wache zurücksetzen und neu anlernen"))):
            k = Knopf("", zeichen, mitte=True)
            k.setFont(schrift(15))
            k.setFixedSize(46, 46)
            k.setToolTip(tipp)
            k.clicked.connect(lambda _=False, n=nr: self._leiste_wahl(n))
            lv.addWidget(k)
            self.leiste_knoepfe.append(k)
        lv.addStretch(1)
        neu = Knopf("", "⟳", mitte=True)
        neu.setFont(schrift(15))
        neu.setFixedSize(46, 46)
        neu.setToolTip("Alarme neu laden")
        neu.clicked.connect(self._liste_holen)
        lv.addWidget(neu)
        self.leiste_knoepfe[0].aktiv = True
        return leiste

    def _alarmseite_bauen(self) -> QWidget:
        seite = QWidget()
        h = QHBoxLayout(seite)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        links = QWidget()
        links.setFixedWidth(540)
        lv = QVBoxLayout(links)
        lv.setContentsMargins(18, 18, 12, 12)
        lv.setSpacing(12)
        status = _karte("status", radius=16)
        sv = QHBoxLayout(status)
        sv.setContentsMargins(16, 14, 16, 14)
        sv.setSpacing(16)
        self.schild = Schild()
        sv.addWidget(self.schild, 0, Qt.AlignmentFlag.AlignTop)
        st = QVBoxLayout()
        st.setSpacing(2)
        self.status_titel = label("Die Wache wird gelesen …", 15, "text", fett=True)
        st.addWidget(self.status_titel)
        self.status_text = label("", 9, "dim")
        st.addWidget(self.status_text)
        st.addSpacing(6)
        self.verlauf = Verlauf()
        st.addWidget(self.verlauf)
        self.vp_hinweis = Klickzeile("vphinweis")
        self.vp_hinweis.setStyleSheet(f"QFrame#vphinweis {{ background: {_rgba('lila', 36)}; border: 1px solid "
                                      f"{_rgba('lila', 140)}; border-radius: 10px; }}")
        hv = QHBoxLayout(self.vp_hinweis)
        hv.setContentsMargins(10, 6, 10, 6)
        self.vp_hinweis_text = label("", 9, "text")
        hv.addWidget(self.vp_hinweis_text, 1)
        hv.addWidget(label("Einrichten ›", 9, "lila", fett=True, umbruch=False))
        self.vp_hinweis.geklickt.connect(lambda: self._leiste_wahl(2))
        self.vp_hinweis.hide()
        st.addSpacing(4)
        st.addWidget(self.vp_hinweis)
        sv.addLayout(st, 1)
        lv.addWidget(status)

        chips = QWidget()
        self.chips_lay = FlussLayout(chips)
        self.chips: dict[str, Chip] = {}
        for schluessel, text, fb in CHIPS:
            c = Chip(text, fb)
            c.clicked.connect(lambda _=False, s=schluessel: self._filter_setzen(s))
            self.chips_lay.addWidget(c)
            self.chips[schluessel] = c
        self.chips["aktiv"].aktiv = True
        lv.addWidget(chips)
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("🔍  Programm, Pfad oder Regel …")
        self.suche.setStyleSheet(_feld_stil())
        self.suche.returnPressed.connect(self._liste_holen)
        lv.addWidget(self.suche)
        self.liste_titel = label("NACH PROGRAMM", 8, "blass", fett=True)
        lv.addWidget(self.liste_titel)
        self.gruppen_box = QWidget()
        self.gruppen_lay = QVBoxLayout(self.gruppen_box)
        self.gruppen_lay.setContentsMargins(0, 0, 4, 0)
        self.gruppen_lay.setSpacing(8)
        self.gruppen_lay.addStretch(1)
        lv.addWidget(rollbereich(self.gruppen_box), 1)
        h.addWidget(links)

        self.rechts = QWidget()
        self.rv = QVBoxLayout(self.rechts)
        self.rv.setContentsMargins(12, 18, 22, 96)          # unten Platz für die Kugel
        self.rv.setSpacing(12)
        h.addWidget(rollbereich(self.rechts), 1)
        return seite

    def _vorpruefer_seite_bauen(self) -> QWidget:
        innen = QWidget()
        v = QVBoxLayout(innen)
        v.setContentsMargins(28, 24, 28, 96)
        v.setSpacing(14)
        v.addWidget(label("🧠 Vorprüfer – lernt deine Fehlalarme kennen", 18, "text", fett=True))
        v.addWidget(label("Ein kleines Modell (IBM Granite 4.0 H 350M, Apache 2.0) sieht einfache Alarme vor dem "
                          "Weckruf und schließt Fehlalarme selbst – nur mit gültiger Signatur und ohne Fernwartung. "
                          "Es lernt aus den Urteilen auf diesem PC; die gelernte Anpassung bleibt hier und wird nie "
                          "weitergegeben. Alles andere geht wie bisher an die Cloud-KI.", 10.5, "dim"))
        schritte = _karte("vpschritte", radius=14)
        sl = QHBoxLayout(schritte)
        sl.setContentsMargins(16, 14, 16, 14)
        sl.setSpacing(10)
        self.vp_schritte: list[tuple[QWidget, QWidget]] = []
        for nr, (_s, text) in enumerate(VP_SCHRITTE, 1):
            box = QVBoxLayout()
            box.setSpacing(2)
            punkt = label(f"{nr}", 14, "blass", fett=True, umbruch=False)
            box.addWidget(punkt)
            titel = label(text, 9.5, "dim", umbruch=False)
            box.addWidget(titel)
            sl.addLayout(box, 1)
            self.vp_schritte.append((punkt, titel))
        v.addWidget(schritte)
        self.vp_text = label("", 11, "text")
        v.addWidget(self.vp_text)
        zeile = QHBoxLayout()
        self.vp_knopf = RandKnopf("Vorprüfer einrichten", "✨", "cyan", voll=True)
        self.vp_knopf.clicked.connect(self._einrichten)
        zeile.addWidget(self.vp_knopf)
        self.vp_stopp = RandKnopf("Anhalten", "⏸", "warn")
        self.vp_stopp.clicked.connect(lambda: self.senden({"op": "einrichten_stopp"}))
        self.vp_stopp.hide()
        zeile.addWidget(self.vp_stopp)
        zeile.addStretch(1)
        v.addLayout(zeile)
        self.vp_balken = QProgressBar()
        self.vp_balken.setRange(0, 100)
        self.vp_balken.setTextVisible(False)
        self.vp_balken.setFixedHeight(8)
        self.vp_balken.setStyleSheet(f"QProgressBar {{ background: {FARBE['flaeche']}; border: none; "
                                     f"border-radius: 4px; }} QProgressBar::chunk {{ background: {FARBE['cyan']}; "
                                     "border-radius: 4px; }")
        self.vp_balken.hide()
        v.addWidget(self.vp_balken)
        self.vp_meldung = label("", 10, "dim")
        v.addWidget(self.vp_meldung)
        self.vp_details = _karte("vpdetails", radius=12)
        self.vp_details_lay = QVBoxLayout(self.vp_details)
        self.vp_details_lay.setContentsMargins(16, 12, 16, 12)
        self.vp_details_lay.setSpacing(5)
        v.addWidget(self.vp_details)
        v.addStretch(1)
        return rollbereich(innen)

    def _ruecksetz_seite_bauen(self) -> QWidget:
        innen = QWidget()
        v = QVBoxLayout(innen)
        v.setContentsMargins(28, 24, 28, 96)
        v.setSpacing(14)
        v.addWidget(label("♻ Wache zurücksetzen und neu anlernen", 18, "text", fett=True))
        v.addWidget(label("Liegt die Wache daneben, kannst du sie hier zurücksetzen. Das geht nur mit einer getippten "
                          "Bestätigung – so kann es keine KI und kein Programm für dich auslösen.", 10.5, "dim"))
        self.rs_knoepfe = {}
        for art, zeichen, titel, fb in (("teil", "🧠", "Teil: nur ML zurücksetzen", "warn"),
                                        ("voll", "🔄", "Voll: Wache komplett auf null", "fehler")):
            karte = _karte(f"rs{art}", rand=fb, radius=14)
            kl = QVBoxLayout(karte)
            kl.setContentsMargins(18, 14, 18, 14)
            kl.setSpacing(8)
            kl.addWidget(label(f"{zeichen} {titel}", 13, "text", fett=True))
            kl.addWidget(label(ruecksetz_text(art), 10, "dim"))
            zeile = QHBoxLayout()
            k = RandKnopf("Zurücksetzen …", zeichen, fb, voll=art == "voll")
            k.clicked.connect(lambda _=False, a=art: self._zuruecksetzen(a))
            zeile.addWidget(k)
            zeile.addStretch(1)
            kl.addLayout(zeile)
            self.rs_knoepfe[art] = k
            v.addWidget(karte)
        self.rs_meldung = label("", 10.5, "dim")
        v.addWidget(self.rs_meldung)
        v.addStretch(1)
        return rollbereich(innen)

    def _zuruecksetzen(self, art: str) -> None:
        dlg = Bestaetigung(self, art)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        for k in self.rs_knoepfe.values():
            k.setEnabled(False)
        self.rs_meldung.setText("⏳ Die Wache wird zurückgesetzt …")
        self._farbe_setzen(self.rs_meldung, "dim")
        self.senden({"op": "zuruecksetzen", "art": art, "bestaetigung": dlg.eingabe()})

    def _zurueckgesetzt(self, ev: dict) -> None:
        for k in self.rs_knoepfe.values():
            k.setEnabled(True)
        self.rs_meldung.setText(("✅ " if ev.get("ok") else "⚠ ") + str(ev.get("text") or "")[:600])
        self._farbe_setzen(self.rs_meldung, "ok" if ev.get("ok") else "fehler")
        if ev.get("ok"):
            self.gewaehlt, self.alarm = "", {}
            self._leer("Wähl links einen Alarm.")

    def _statusleiste_bauen(self) -> QFrame:
        unten = QFrame()
        unten.setObjectName("unten")
        unten.setFixedHeight(36)
        unten.setStyleSheet(f"QFrame#unten {{ background: {FARBE['leiste']}; border-top: 1px solid "
                            f"{FARBE['rand']}; }}")
        ul = QHBoxLayout(unten)
        ul.setContentsMargins(18, 0, 120, 0)                # rechts frei für die Kugel
        ul.setSpacing(18)
        self.leiste_wache = label("● Wache …", 8.5, "dim", umbruch=False)
        self.leiste_zahlen = label("", 8.5, "dim", umbruch=False)
        self.leiste_vp = label("", 8.5, "dim", umbruch=False)
        for w in (self.leiste_wache, self.leiste_zahlen, self.leiste_vp):
            ul.addWidget(w)
        ul.addStretch(1)
        ul.addWidget(label("Wache-KI:", 8.5, "blass", umbruch=False))
        self.modell = QComboBox()
        self.modell.setMinimumWidth(260)
        self.modell.setStyleSheet(f"QComboBox {{ background: {FARBE['flaeche']}; color: {FARBE['text']}; "
                                  f"border: 1px solid {FARBE['rand']}; border-radius: 8px; padding: 2px 8px; }}")
        self.modell.setToolTip("Eigenes Cloud-Modell für die Wache-KI – läuft neben dem Chat")
        self.modell.activated.connect(self._modell_gewaehlt)
        ul.addWidget(self.modell)
        return unten

    # -- Verbindung ------------------------------------------------------------------------
    def senden(self, auftrag: dict) -> None:
        if self.leitung is None:
            self.nemi.hinweis("Nicht mit NemiCLI verbunden – im Terminal /wache fenster eingeben.")
            return
        self.leitung.senden(auftrag)

    def _kontext(self) -> dict:
        return {"app": "wache", "gewaehlt": self.gewaehlt}

    def _liste_holen(self) -> None:
        self.senden({"op": "filtern", "filter": self.filter, "suche": self.suche.text()})

    def _modell_gewaehlt(self, _i: int) -> None:
        self.senden({"op": "modell", "ref": self.modell.currentData() or ""})

    def _leiste_wahl(self, nr: int) -> None:
        for i, k in enumerate(self.leiste_knoepfe):
            k.aktiv = i == nr
            k.update()
        if nr == 2:
            self.seiten.setCurrentIndex(1)
            self.senden({"op": "lage"})
            return
        if nr == 3:
            self.seiten.setCurrentIndex(2)
            return
        self.seiten.setCurrentIndex(0)
        self._filter_setzen("alle" if nr == 1 else "aktiv")

    def _filter_setzen(self, schluessel: str) -> None:
        self.filter = schluessel
        for s, c in self.chips.items():
            c.aktiv = s == schluessel
            c.update()
        self.liste_titel.setText("ALLE ALARME · NACH PROGRAMM" if schluessel == "alle" else "NACH PROGRAMM")
        self._liste_holen()

    # -- Kopf und Statusleiste -------------------------------------------------------------
    def _lage_setzen(self, lage: dict) -> None:
        self.lage = lage
        zahl = lage.get("zahl") or {}
        echt, warten = int(zahl.get("echt", 0)), int(lage.get("warten", 0))
        unklar, tage = int(lage.get("unklar_tage", 0)), int(lage.get("tage", 7))
        if echt:
            self.schild.setzen("fehler", str(echt))
            self.status_titel.setText(f"{echt} echte Auffälligkeit{'en' if echt != 1 else ''} – bitte ansehen")
        elif warten:
            self.schild.setzen("warn", str(warten) if warten < 1000 else "999+")
            self.status_titel.setText(f"{warten} Alarm{'e warten' if warten != 1 else ' wartet'} auf dich")
        elif unklar:
            self.schild.setzen("ok", "✓")
            self.status_titel.setText("Alles geprüft – einiges wird beobachtet")
        else:
            self.schild.setzen("ok", "✓")
            self.status_titel.setText("Alles ruhig")
        wache = {"laeuft": "Wache läuft", "still": "Wache meldet sich nicht mehr", "aus": "Wache läuft nicht"}.get(
            str(lage.get("wache")), "Wache")
        heute = lage.get("heute") or {}
        teile = [wache]
        if unklar:
            teile.append(f"{unklar} unklar in {tage} Tagen (wird beobachtet)")
        if int(heute.get("vorpruefer", 0)):
            teile.append(f"Vorprüfer hat heute {heute['vorpruefer']} Fehlalarm(e) selbst geschlossen")
        self.status_text.setText(" · ".join(teile))
        self.verlauf.setzen(lage.get("verlauf") or [])
        for s, text, _f in CHIPS:
            if s in self.chips:
                n = zahl.get(s)
                self.chips[s].setText(f"{text} {n}" if n and s not in ("harmlos", "erledigt") else text)
                self.chips[s].updateGeometry()
        self.chips_lay.invalidate()

        farbe_w = {"laeuft": "ok", "still": "warn", "aus": "fehler"}.get(str(lage.get("wache")), "dim")
        self.leiste_wache.setText(f"● {wache}")
        self._farbe_setzen(self.leiste_wache, farbe_w)
        self.leiste_zahlen.setText(f"Ereignisse heute {int(heute.get('ereignisse', 0)):,}".replace(",", ".")
                                   + f"   ·   Offen {int(zahl.get('offen', 0))}   ·   Unklar {unklar} ({tage} Tage)")
        vp = lage.get("vorpruefer") or {}
        self.leiste_vp.setText("Vorprüfer: " + {"bereit": "aktiv", "lernt": "lernt gerade", "aus": "aus",
                                                "modell": "nicht eingerichtet", "sammeln": "sammelt Urteile",
                                                "lernen": "kann lernen", "pakete": "Pakete fehlen"}.get(
            str(vp.get("schritt")), "–"))
        bereit_zum_lernen = vp.get("schritt") == "lernen" or (
            vp.get("schritt") == "modell" and int(vp.get("urteile", 0)) >= int(vp.get("noetig", 1)))
        if bereit_zum_lernen:
            self.vp_hinweis_text.setText(f"💡 Genug Urteile gesammelt ({vp.get('urteile', 0)}) – der Vorprüfer kann "
                                         "jetzt lernen und dir Fehlalarme abnehmen.")
        self.vp_hinweis.setVisible(bool(bereit_zum_lernen))
        self._vorpruefer_setzen(vp)

    @staticmethod
    def _farbe_setzen(w: QWidget, farbname: str) -> None:
        pal = w.palette()
        pal.setColor(w.foregroundRole(), _farbe(farbname))
        w.setPalette(pal)

    # -- Vorprüfer ---------------------------------------------------------------------------
    def _vorpruefer_setzen(self, vp: dict) -> None:
        self.vp = vp
        schritt = str(vp.get("schritt") or "")
        reihe = {"modell": 0, "pakete": 1, "sammeln": 1, "lernen": 2, "lernt": 2, "aus": 3, "bereit": 4}.get(schritt, 0)
        for nr, (punkt, titel) in enumerate(self.vp_schritte):
            fertig, jetzt = nr < reihe, nr == reihe
            punkt.setText("✓" if fertig else str(nr + 1))
            self._farbe_setzen(punkt, "ok" if fertig else "cyan" if jetzt else "blass")
            self._farbe_setzen(titel, "text" if fertig or jetzt else "dim")
        text = str(vp.get("text") or "")
        if schritt == "sammeln":
            text += " Jedes Urteil – von dir oder der Wache-KI – zählt. Die Wache sagt Bescheid, sobald es reicht."
        self.vp_text.setText(text)
        knopf = VP_KNOPF.get(schritt)
        self.vp_knopf.setText(knopf or "Eingerichtet")
        self.vp_knopf.setEnabled(bool(knopf) and not self._laedt)
        self.vp_knopf.setVisible(schritt not in ("bereit", "lernt"))
        self._layout_leeren(self.vp_details_lay)
        for titel, wert in vp.get("zeilen") or []:
            z = label(f"<b>{_html(titel)}:</b> {_html(wert)}", 9.5, "dim")
            z.setTextFormat(Qt.TextFormat.RichText)
            self.vp_details_lay.addWidget(z)

    def _einrichten(self) -> None:
        vp = getattr(self, "vp", {}) or {}
        schritt = str(vp.get("schritt") or "")
        groesse = int(vp.get("groesse") or 0)
        if schritt == "modell":
            frage = (f"Das Grundmodell laden? IBM Granite 4.0 H 350M · {groesse / 2**20:.0f} MB · Apache 2.0 – "
                     "aus der offiziellen Quelle, SHA-256 geprüft.\n\n")
            if int(vp.get("urteile", 0)) >= int(vp.get("noetig", 1)):
                frage += ("Danach lernt der Vorprüfer gleich aus den Urteilen zu Alarmen auf DIESEM PC (Programmnamen, "
                          "Befehlszeilen, Begründungen) – etwa eine Stunde im Hintergrund. Die Anpassung bleibt hier.")
            else:
                frage += ("Gelernt wird später, sobald genug Urteile da sind – das Fenster sagt Bescheid.")
        elif schritt == "lernen":
            frage = ("Der Vorprüfer lernt aus den Urteilen zu Alarmen auf DIESEM PC (Programmnamen, Befehlszeilen, "
                     "Begründungen). Die Anpassung bleibt im Datenordner und wird nie weitergegeben. Etwa eine Stunde "
                     "im Hintergrund; eingeschaltet wird sie nur, wenn sie in der Prüfung keinen Alarm schließt, der "
                     "nicht harmlos ist.\n\nJetzt lernen?")
        elif schritt == "aus":
            frage = "Den Vorprüfer einschalten? Er gilt ab dem nächsten Weckruf der Wache."
        else:
            return
        if not rueckfrage.fragen(self, "🧠 Vorprüfer", frage, nein="Nein"):
            return
        self.vp_knopf.setEnabled(False)
        self.vp_meldung.setText("⏳ Los geht's …")
        self.senden({"op": "einrichten"})

    def _einrichtung(self, ev: dict) -> None:
        phase, text = str(ev.get("phase") or ""), str(ev.get("text") or "")
        prozent = int(ev.get("prozent", -1) if isinstance(ev.get("prozent"), int) else -1)
        laedt = phase == "lade" and prozent < 100
        self._laedt = laedt
        self.vp_stopp.setVisible(laedt)
        self.vp_balken.setVisible(laedt or (phase == "lade" and prozent == 100))
        if prozent >= 0:
            self.vp_balken.setValue(prozent)
        zeichen = {"fehler": "⚠ ", "fertig": "✅ ", "lernt": "🧠 "}.get(phase, "")
        self.vp_meldung.setText(zeichen + text + (f" · {prozent} %" if laedt and prozent >= 0 else ""))
        self._farbe_setzen(self.vp_meldung, "fehler" if phase == "fehler" else "dim")
        if phase != "lade":
            self.vp_knopf.setEnabled(True)

    # -- Liste -----------------------------------------------------------------------------
    def _liste_setzen(self, alarme: list[dict], zahl: dict) -> None:
        self.alarme = [a for a in alarme if isinstance(a, dict) and a.get("id")]
        self.zahl = zahl
        if self.gewaehlt:
            g = next((self._gruppe_von(a) for a in self.alarme if a["id"] == self.gewaehlt), "")
            if g:
                self.offene_gruppen.add(g)
        self._gruppen_bauen()
        if not self.alarme and not self.alarm:
            self._leer("Keine Alarme in dieser Ansicht. 🎉")

    @staticmethod
    def _gruppe_von(a: dict) -> str:
        return str(a.get("programm") or a.get("subjekt") or a.get("titel") or "–").strip().lower()

    def gruppen(self) -> list[tuple[str, list[dict]]]:
        """Alarme nach Programm, in der Reihenfolge des jüngsten Alarms."""
        reihe: dict[str, tuple[str, list[dict]]] = {}
        for a in self.alarme:
            schluessel = self._gruppe_von(a)
            if schluessel not in reihe:
                reihe[schluessel] = (str(a.get("programm") or a.get("subjekt") or a.get("titel") or "–"), [])
            reihe[schluessel][1].append(a)
        return list(reihe.values())

    def _gruppen_bauen(self) -> None:
        self._layout_leeren(self.gruppen_lay)
        for name, alarme in self.gruppen():
            g = Gruppe(name, alarme, name.strip().lower() in self.offene_gruppen, self.gewaehlt)
            g.gewaehlt.connect(self._gruppe_klick)
            self.gruppen_lay.addWidget(g)
        if not self.alarme:
            self.gruppen_lay.addWidget(label("Keine Alarme in dieser Ansicht. 🎉", 10, "dim"))
        self.gruppen_lay.addStretch(1)

    def _gruppe_klick(self, wert: str) -> None:
        if wert.startswith("+"):                              # Kopf: auf- oder zuklappen, jüngsten zeigen
            schluessel = wert[1:].strip().lower()
            if schluessel in self.offene_gruppen:
                self.offene_gruppen.discard(schluessel)
                self._gruppen_bauen()
                return
            self.offene_gruppen.add(schluessel)
            erster = next((a for a in self.alarme if self._gruppe_von(a) == schluessel), None)
            if erster is not None:
                self._waehlen(erster["id"])
            else:
                self._gruppen_bauen()
            return
        self._waehlen(wert)

    def _waehlen(self, aid: str) -> None:
        self.gewaehlt = aid
        self._gruppen_bauen()
        self._leer("Steckbrief wird geladen – die Signatur wird gerade geprüft …")
        self.senden({"op": "steckbrief", "id": aid})

    def _auswaehlen(self, aid: str) -> None:
        a = next((x for x in self.alarme if x["id"] == aid), None)
        if a is not None:
            self.offene_gruppen.add(self._gruppe_von(a))
        if self.seiten.currentIndex() != 0:
            self._leiste_wahl(0)
        self._waehlen(aid)

    # -- Steckbrief ------------------------------------------------------------------------
    def _rechts_leeren(self) -> None:
        self._layout_leeren(self.rv)

    def _layout_leeren(self, lay) -> None:
        while lay.count():
            it = lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.deleteLater()
            elif it.layout() is not None:
                self._layout_leeren(it.layout())

    def _leer(self, text: str) -> None:
        self._rechts_leeren()
        self.rv.addWidget(label(text, 11, "dim"))
        self.rv.addStretch(1)

    def _steckbrief(self, a: dict) -> None:
        self.alarm = a
        self._rechts_leeren()
        name = str(a.get("programm") or a.get("subjekt") or a.get("titel") or "–")
        self.rv.addWidget(Wert(f"Alarme  ›  {name}  ›  {a.get('zeit', '')}", 9, "blass", waehlbar=False))
        kopf = QHBoxLayout()
        kopf.setSpacing(14)
        kopf.addWidget(Avatar(name, _avatar_farbe(name), 58))
        kt = QVBoxLayout()
        kt.setSpacing(2)
        kt.addWidget(Wert(name, 19, "text", fett=True, waehlbar=False))
        unter = a.get("pfad") or a.get("titel") or ""
        pfad = Wert(unter, 9, "dim")
        kt.addWidget(pfad)
        stand = f"{a.get('regel', '')} · zuletzt {a.get('zeit', '')}"
        if int(a.get("anzahl", 1) or 1) > 1:
            stand += f" · {a['anzahl']}× (zuerst {a.get('erstmals', '')})"
        kt.addWidget(label(stand, 8.5, "blass"))
        kopf.addLayout(kt, 1)
        art = str(a.get("art") or a.get("status") or "offen")
        pille = label(f"  {a.get('symbol', '')} {a.get('status_text', '')}  ", 10, "text", fett=True, umbruch=False)
        pille.setStyleSheet(f"background: {_rgba(ART_FARBE.get(art, 'dim'), 50)}; border: 1px solid "
                            f"{_rgba(ART_FARBE.get(art, 'dim'), 150)}; border-radius: 12px; padding: 6px 8px;")
        kopf.addWidget(pille, 0, Qt.AlignmentFlag.AlignTop)
        self.rv.addLayout(kopf)

        if a.get("satz"):
            satz = _karte("satz", rand="cyan")
            sl = QVBoxLayout(satz)
            sl.setContentsMargins(16, 12, 16, 12)
            sl.addWidget(label("IN EINEM SATZ", 8, "cyan", fett=True))
            s = Wert(a["satz"], 11.5, "text")
            sl.addWidget(s)
            self.rv.addWidget(satz)
        if a.get("kacheln"):
            belege = QHBoxLayout()
            belege.setSpacing(8)
            for titel, wert, fb, *zusatz in a["kacheln"][:4]:
                k = _karte("kachel", grund="flaeche_hell", radius=10)
                kv = QVBoxLayout(k)
                kv.setContentsMargins(12, 8, 12, 8)
                kv.setSpacing(1)
                kv.addWidget(label(str(titel), 8.5, "blass", umbruch=False))
                w = Wert(wert, 10, fb, fett=True, waehlbar=False)
                w.setToolTip(str(wert))
                kv.addWidget(w)
                if zusatz and zusatz[0]:
                    z = Wert(zusatz[0], 8, "blass", waehlbar=False)
                    z.setToolTip(str(zusatz[0]))
                    kv.addWidget(z)
                belege.addWidget(k, 1)
            self.rv.addLayout(belege)
        if a.get("aufgabe"):
            self._aufgabe_zeile(a)
        if self.vorschlag.get("id") == a.get("id"):
            self.rv.addWidget(self._vorschlag_karte(self.vorschlag))

        urteil = QHBoxLayout()
        urteil.setSpacing(8)
        urteil.addWidget(label("Dein Urteil:", 10, "dim", umbruch=False))
        for wert, zeichen, text, fb in URTEIL_KNOEPFE:
            if wert == "erledigt" and a.get("status") != "echt":
                continue
            k = RandKnopf(text, zeichen, fb)
            k.clicked.connect(lambda _=False, u=wert: self._urteilen(u))
            urteil.addWidget(k)
        urteil.addStretch(1)
        pruefen = Knopf("", "🔍", klein=True, mitte=True)
        pruefen.setToolTip("Steckbrief und Signatur neu laden")
        pruefen.clicked.connect(lambda: self._waehlen(self.gewaehlt) if self.gewaehlt else None)
        urteil.addWidget(pruefen)
        if a.get("exe"):
            ordner = Knopf("", "📂", klein=True, mitte=True)
            ordner.setToolTip("Die Datei im Explorer zeigen")
            ordner.clicked.connect(lambda: self.senden({"op": "ordner", "id": a.get("id")}))
            urteil.addWidget(ordner)
        weg = Knopf("Löschen", "🗑", klein=True)
        weg.setToolTip("Diesen Eintrag aus der Wache entfernen")
        weg.clicked.connect(self._loeschen)
        urteil.addWidget(weg)
        self.rv.addLayout(urteil)
        felder = QHBoxLayout()
        self.grund = QLineEdit()
        self.grund.setPlaceholderText("Warum? (freiwillig)")
        self.grund.setStyleSheet(_feld_stil())
        felder.addWidget(self.grund, 3)
        self.bezeichnung = QLineEdit()
        self.bezeichnung.setPlaceholderText("Was ist das? (bei Harmlos, freiwillig)")
        self.bezeichnung.setStyleSheet(_feld_stil())
        felder.addWidget(self.bezeichnung, 2)
        self.rv.addLayout(felder)
        self.meldung = label("", 10, "dim")
        self.rv.addWidget(self.meldung)

        reiter = QHBoxLayout()
        reiter.setSpacing(18)
        self.reiter_knoepfe = []
        zahlen = {1: len(a.get("verlauf") or []), 2: len(a.get("aehnlich") or [])}
        for nr, text in enumerate(REITER):
            k = Knopf(f"{text} ({zahlen[nr]})" if zahlen.get(nr) else text, klein=True)
            k.clicked.connect(lambda _=False, n=nr: self._reiter_wahl(n))
            reiter.addWidget(k)
            self.reiter_knoepfe.append(k)
        reiter.addStretch(1)
        self.rv.addLayout(reiter)
        self.reiter_seiten = QStackedWidget()
        for bauen in (self._belege_seite, self._verlauf_seite, self._aehnlich_seite, self._ki_seite):
            self.reiter_seiten.addWidget(bauen(a))
        self.rv.addWidget(self.reiter_seiten)
        self._reiter_wahl(self.reiter if self.reiter < len(REITER) else 0)
        self.rv.addStretch(1)

    def _reiter_wahl(self, nr: int) -> None:
        self.reiter = nr
        for i, k in enumerate(self.reiter_knoepfe):
            k.aktiv = i == nr
            k.update()
        self.reiter_seiten.setCurrentIndex(nr)
        self.reiter_seiten.setFixedHeight(self.reiter_seiten.currentWidget().sizeHint().height())

    def _belege_seite(self, a: dict) -> QFrame:
        k = _karte("belege", radius=12)
        v = QVBoxLayout(k)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(5)
        zeilen = [(t, w) for t, w in a.get("felder") or []]
        if a.get("regel_text"):
            zeilen.append(("Regel", f"{a.get('regel', '')} – {a['regel_text']}"))
        for titel, wert in zeilen:
            z = QHBoxLayout()
            t = label(str(titel), 9.5, "blass", umbruch=False)
            t.setFixedWidth(130)
            z.addWidget(t, 0, Qt.AlignmentFlag.AlignTop)
            w = Wert(wert, 9.5, "text")
            z.addWidget(w, 1)
            v.addLayout(z)
        if a.get("signatur"):
            sig = str(a["signatur"])
            v.addWidget(Wert(f"🔐 {sig}", 9.5, signatur_farbe(sig)))
        for b in a.get("bekannt") or []:
            v.addWidget(Wert(f"✅ bekannt: {b}", 9.5, "ok"))
        if a.get("einordnung"):
            v.addWidget(label(f"📊 {a['einordnung']}", 9.5, "dim"))
        if a.get("urteil_von"):
            v.addWidget(Wert(f"Urteil von {a['urteil_von']}: {a.get('begruendung') or '–'}", 9.5, "dim"))
        if not zeilen and not a.get("signatur"):
            v.addWidget(label("Keine weiteren Messwerte zu diesem Alarm.", 9.5, "dim"))
        return k

    def _zeilen_seite(self, zeilen: list[dict], leer: str) -> QFrame:
        k = _karte("zeilen", radius=12)
        v = QVBoxLayout(k)
        v.setContentsMargins(10, 8, 10, 8)
        v.setSpacing(2)
        for z in zeilen[:30]:
            zeile = Klickzeile("vzeile")
            zeile.setStyleSheet(f"QFrame#vzeile {{ border: none; border-radius: 6px; }} QFrame#vzeile:hover "
                                f"{{ background: {FARBE['flaeche_hell']}; }}")
            h = QHBoxLayout(zeile)
            h.setContentsMargins(6, 3, 6, 3)
            h.addWidget(label(str(z.get("symbol", "")), 9, "text", umbruch=False))
            h.addWidget(label(str(z.get("zeit", "")), 9, "dim", umbruch=False))
            mal = f" ×{z['anzahl']}" if int(z.get("anzahl", 1) or 1) > 1 else ""
            t = label(f"{z.get('titel', '')}{mal}", 9, "text", umbruch=False)
            t.setMinimumWidth(10)
            h.addWidget(t, 1)
            h.addWidget(label(f"{z.get('status_text', '')} · {z.get('regel', '')}", 8.5, "blass", umbruch=False))
            zeile.geklickt.connect(lambda aid=str(z.get("id")): self._auswaehlen(aid))
            v.addWidget(zeile)
        if not zeilen:
            v.addWidget(label(leer, 9.5, "dim"))
        return k

    def _verlauf_seite(self, a: dict) -> QFrame:
        return self._zeilen_seite(a.get("verlauf") or [], "Zu diesem Programm gab es noch keinen anderen Alarm.")

    def _aehnlich_seite(self, a: dict) -> QFrame:
        return self._zeilen_seite(a.get("aehnlich") or [], "Diese Regel hat sonst noch nichts gemeldet.")

    def _ki_seite(self, _a: dict) -> QFrame:
        k = _karte("kiseite", radius=12)
        v = QVBoxLayout(k)
        v.setContentsMargins(16, 12, 16, 12)
        v.addWidget(label("Die Wache-KI prüft mit Belegen und schlägt vor – entscheiden tust du.", 9.5, "dim"))
        fluss = QWidget()
        fl = FlussLayout(fluss)
        for zeichen, text, auftrag in AUFTRAEGE:
            b = Knopf(text, zeichen, klein=True)
            b.setToolTip(auftrag)
            b.clicked.connect(lambda _=False, x=auftrag, t=text: self.nemi.fragen(x, t))
            fl.addWidget(b)
        v.addWidget(fluss)
        return k

    def _vorschlag_karte(self, vs: dict) -> QFrame:
        karte = _karte("vorschlag", rand="lila")
        kv = QVBoxLayout(karte)
        kv.setContentsMargins(16, 12, 16, 12)
        kv.setSpacing(6)
        kopf = QHBoxLayout()
        kopf.addWidget(label(f"💡 Vorschlag der Wache-KI: {URTEIL_TEXT.get(vs.get('urteil'), vs.get('urteil'))}",
                             10.5, "text", fett=True, umbruch=False))
        kopf.addStretch(1)
        if vs.get("sicherheit"):
            kopf.addWidget(label(f"sicher: {vs['sicherheit']}", 8.5, "blass", umbruch=False))
        kv.addLayout(kopf)
        if vs.get("grund"):
            kv.addWidget(Wert(vs["grund"], 10, "dim"))
        if vs.get("bezeichnung"):
            kv.addWidget(Wert(f"Was es ist: {vs['bezeichnung']}", 9.5, "blass"))
        h = QHBoxLayout()
        farbe_ja = {"harmlos": "ok", "echt": "fehler", "gesehen": "warn"}.get(str(vs.get("urteil")), "cyan")
        ja = RandKnopf(f"{URTEIL_TEXT.get(vs.get('urteil'), 'Vorschlag')} übernehmen", "✓", farbe_ja, voll=True)
        ja.clicked.connect(lambda: self._urteilen(vs.get("urteil"), vs.get("grund"), vs.get("bezeichnung"),
                                                  vs.get("id")))
        nein = RandKnopf("Nein", "✕", "blass")
        nein.clicked.connect(self._vorschlag_weg)
        h.addWidget(ja)
        h.addWidget(nein)
        h.addStretch(1)
        kv.addLayout(h)
        return karte

    def _vorschlag_weg(self) -> None:
        self.vorschlag = {}
        if self.alarm:
            self._steckbrief(self.alarm)

    def _urteilen(self, urteil, grund: str | None = None, bezeichnung: str | None = None,
                  aid: str | None = None) -> None:
        aid = aid or self.alarm.get("id")
        if not aid:
            return
        if grund is None:
            grund = self.grund.text() if hasattr(self, "grund") else ""
        if bezeichnung is None:
            bezeichnung = self.bezeichnung.text() if hasattr(self, "bezeichnung") else ""
        self.vorschlag = {}
        self.senden({"op": "urteilen", "id": aid, "urteil": urteil, "grund": grund, "bezeichnung": bezeichnung})

    def _aufgabe_zeile(self, a: dict) -> None:
        """Die geplante Aufgabe des Alarms: Zustand in Windows und – solange es sie gibt – deaktivieren oder löschen."""
        zustand = a.get("aufgabe_zustand")
        text = (f"📅 Aufgabe in Windows: {a['aufgabe']} · "
                + (f"Zustand: {zustand or 'unbekannt'}" if zustand is not None else "gibt es nicht mehr"))
        self.rv.addWidget(label(text, 10.5, "text" if zustand is not None else "dim"))
        if zustand is None:
            return
        h = QHBoxLayout()
        for art, zeichen, titel in (("deaktivieren", "⏸", "Aufgabe deaktivieren"), ("loeschen", "🗑", "Aufgabe löschen")):
            if art == "deaktivieren" and "deaktiv" in str(zustand).lower():
                continue
            k = Knopf(titel, zeichen, klein=True)
            k.setToolTip("Ändert die geplante Aufgabe in Windows – vielleicht fragt Windows nach Adminrechten")
            k.clicked.connect(lambda _=False, x=art: self._aufgabe(x))
            h.addWidget(k)
        h.addStretch(1)
        self.rv.addLayout(h)

    def _aufgabe(self, art: str) -> None:
        aid, name = self.alarm.get("id"), self.alarm.get("aufgabe")
        if not aid or not name:
            return
        if art == "deaktivieren":
            frage = (f"Diese geplante Aufgabe in Windows deaktivieren?\n\n{name}\n\nSie läuft dann nicht mehr, "
                     "bleibt aber erhalten – in der Aufgabenplanung lässt sie sich wieder aktivieren.")
        else:
            frage = (f"Diese geplante Aufgabe in Windows LÖSCHEN?\n\n{name}\n\nDas lässt sich nicht rückgängig "
                     "machen. Deaktivieren wäre die vorsichtigere Wahl.")
        if not rueckfrage.fragen(self, "📅 Geplante Aufgabe", frage, nein="Nein"):
            return
        if hasattr(self, "meldung"):
            self.meldung.setText("⏳ Windows wird gefragt – vielleicht musst du die Adminrechte bestätigen …")
        self.senden({"op": "aufgabe", "id": aid, "art": art})

    def _loeschen(self) -> None:
        aid = self.alarm.get("id")
        if not aid:
            return
        frage = (f"Diesen Eintrag aus der Wache löschen?\n\n{self.alarm.get('titel', '')}\n"
                 f"{self.alarm.get('regel', '')} · {self.alarm.get('status_text', '')}\n\n"
                 "Das lässt sich nicht rückgängig machen.")
        if rueckfrage.fragen(self, "🗑 Eintrag löschen", frage, "Löschen"):
            self.vorschlag = {}
            self.senden({"op": "loeschen", "id": aid})

    # -- Ereignisse der Sitzung ------------------------------------------------------------
    def _ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        if t == "stand":
            self.nemi.stand(str(ev.get("name") or ""), True, ev.get("gesichter"))
        elif t == "modell":
            self.modell.blockSignals(True)
            self.modell.clear()
            aktiv = str(ev.get("aktiv") or "")
            self.modell.addItem(f"Wie die Wache ({aktiv or 'kein Cloud-Modell'})", "")
            for ref in ev.get("auswahl") or []:
                self.modell.addItem(ref, ref)
            i = self.modell.findData(str(ev.get("gewaehlt") or ""))
            self.modell.setCurrentIndex(max(i, 0))
            self.modell.blockSignals(False)
        elif t == "liste":
            self._liste_setzen(ev.get("alarme") or [], ev.get("zahl") or {})
        elif t == "lage":
            self._lage_setzen(ev)
        elif t == "einrichtung":
            self._einrichtung(ev)
        elif t == "zurueckgesetzt":
            self._zurueckgesetzt(ev)
        elif t == "steckbrief" and isinstance(ev.get("alarm"), dict):
            if ev["alarm"].get("id") == self.gewaehlt:
                self._steckbrief(ev["alarm"])
        elif t == "geurteilt":
            if ev.get("von_ki"):
                if self.gewaehlt and self.gewaehlt in str(ev.get("text") or "") + str(ev.get("id") or ""):
                    self.senden({"op": "steckbrief", "id": self.gewaehlt})     # neuer Stand mit dem Urteil der KI
                return
            if hasattr(self, "meldung"):
                self.meldung.setText(("✅ " if ev.get("ok") else "⚠ ") + str(ev.get("text") or "")[:400])
        elif t == "geloescht":
            if ev.get("ok") and ev.get("id") == self.gewaehlt:
                self.gewaehlt, self.alarm = "", {}
                self._leer("🗑 " + str(ev.get("text") or "Eintrag gelöscht."))
            elif hasattr(self, "meldung") and self.alarm:
                self.meldung.setText("⚠ " + str(ev.get("text") or ""))
        elif t == "zeigen":
            self._auswaehlen(str(ev.get("id") or ""))
        elif t == "vorschlag":
            self.vorschlag = {k: ev.get(k) for k in ("id", "urteil", "grund", "bezeichnung", "sicherheit")}
            if self.alarm.get("id") == self.vorschlag["id"]:
                self._steckbrief(self.alarm)
            else:
                self._auswaehlen(str(self.vorschlag["id"]))
        elif t == "status":
            self.nemi.status(ev.get("id"), str(ev.get("text") or ""))
        elif t == "antwort":
            self.nemi.antwort(ev.get("id"), str(ev.get("text") or ""))
        elif t == "fehler":
            self.nemi.fehler(ev.get("id"), str(ev.get("text") or ""))
        elif t == "hinweis":
            if hasattr(self, "meldung") and self.alarm:
                self.meldung.setText("⚠ " + str(ev.get("text") or ""))
            else:
                self.nemi.hinweis(str(ev.get("text") or ""))
        elif t == "vorne":
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def _getrennt(self) -> None:
        self.leitung = None
        self.nemi.fehler(self.nemi.laufend, "Verbindung zur Sitzung getrennt – im Terminal /wache fenster neu öffnen.")

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        self.nemi.anordnen()

    def showEvent(self, e):  # noqa: N802
        super().showEvent(e)
        self.nemi.anordnen()


def _leitung():
    adresse = os.environ.pop("NEMICLI_GUI_PIPE", "")
    schluessel = os.environ.pop("NEMICLI_GUI_KEY", "")
    if not adresse or not schluessel:
        return None
    try:
        from gui_fenster import Leitung
        return Leitung(adresse, bytes.fromhex(schluessel))
    except Exception:
        return None


def starten() -> int:
    app = app_vorbereiten("NemiCLI.Wache")
    fenster = WacheFenster(_leitung())
    _dunkler_rahmen(fenster)
    fenster.show()
    return app.exec()
