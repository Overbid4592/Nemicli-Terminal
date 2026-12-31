"""control_fenster.py – 🎛 Nemi Controllcenter (/control): alle Befehle und Einstellungen an einem Ort.

Oben die Kopfleiste mit der Suche über alle Befehle, links die Bereiche in Gruppen
(kontrollzentrum.LEISTE; zusammengehörige Seiten als Reiter über dem Inhalt), rechts ein Bereich als Karten: je Befehl Zeichen, Titel, Befehlsname und ein
Satz, rechts die Bedienung (Schalter, Auswahl oder Ausführen); ein Klick klappt weitere Knöpfe, eigene Eingabe,
Hilfe, Favorit und das Ergebnis auf. Ein Sammelbefehl wird zum Abschnitt mit seinen Unterbefehlen. Zu Beginn die
KI mit großem Eingabefeld und Kacheln; beim ersten Klick fliegt das Feld als Kugel nach unten rechts.

Eigener Prozess an der Sitzung (Leitung wie gui_fenster). Ausgeführt wird nur, was hier angeklickt wird; fragt ein
Befehl nach, erscheint die Frage hier (FrageDialog), seine Ausgabe steht an der Karte. Die KI schlägt vor (Ja/Nein
in der Blase) und bewegt den lila Zeiger nur, um etwas zu zeigen.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from PySide6.QtCore import QByteArray, QEasingCurve, QPoint, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout, QPushButton,
                               QHBoxLayout, QLayout,
                               QInputDialog, QLabel, QLineEdit, QPlainTextEdit, QProgressBar,
                               QScrollArea, QSizePolicy, QSlider, QSpinBox,
                               QStackedWidget, QStyle, QStyledItemDelegate, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from fehlertext import klar
import controlstart
import design
import rueckfrage
import suchnah
from design import FARBE, schrift
from gui_fenster import Knopf, _dunkler_rahmen, app_vorbereiten, label
from office_agent import FLUG_MS, Geistzeiger
from einricht_seite import EinrichtSeite
from netz_seite import NetzSeite
from office_kugel import LICHTHOF, OfficeAI

ROLLE_ID = Qt.ItemDataRole.UserRole
ROLLE_ART = Qt.ItemDataRole.UserRole + 1          # gruppe · ast (Thema) · seite · befehl
ROLLE_NAME = Qt.ItemDataRole.UserRole + 2
ROLLE_KURZ = Qt.ItemDataRole.UserRole + 3
ROLLE_ZAHL = Qt.ItemDataRole.UserRole + 4
KACHELN = controlstart.STANDARD        # bis die Sitzung den gelernten Schnellzugriff schickt
START_TAKT_MS = 10_000                 # so oft holt die offene Startseite ihre lebenden Werte neu
LAGE_ZEILEN = 4                        # so viele Aufgaben stehen höchstens auf der Startseite
LAGE_WARTET = {"stufe": "", "titel": "Ich schaue kurz nach …", "satz": "", "punkte": []}
SCHRIFT_SCHRITT = 2                    # A−/A+ ändern die Schrift um so viele px
SCHRIFT_MIN, SCHRIFT_MAX = 12, 28
_OFFEN: list = []                      # das aktuelle Fenster (nach dem Neuaufbau ein neues Objekt)
SEITEN = {"start": 0, "befehl": 1, "gesundheit": 2, "system": 3, "modelle": 4, "terminal": 5, "tresor": 6, "sd": 7,
          "hub": 8, "rangliste": 9, "gesetzbuch": 10, "krea": 11, "loras": 12, "bereich": 13, "bild": 14,
          "kennzeichnung": 15, "nachbearbeitung": 16, "motoren": 17, "privatschutz": 18, "ressourcen": 19,
          "office": 20, "freigaben": 21, "guthaben": 22, "krea_raw": 23, "wissen": 24, "passt": 25, "netz": 26,
          "einrichten": 27}
EINSTELL_SEITEN = {"bild": "⚙️ Bilder allgemein", "kennzeichnung": "🏷 Kennzeichnung",
                   "nachbearbeitung": "✨ Nachbearbeitung", "motoren": "🧪 Weitere Motoren",
                   "privatschutz": "🕶 Privatschutz", "ressourcen": "🧮 Speicher & Ressourcen",
                   "office": "🗂 Nemi Office", "freigaben": "✅ Freigaben",
                   "guthaben": "🎁 Guthaben", "krea_raw": "🎞 Krea 2 Raw", "wissen": "📇 Wissenskarten"}
# Seiten, die beim Öffnen ihre Daten von der Sitzung holen ({"op": <id>})
SEITEN_LADEN = ("gesundheit", "system", "modelle", "tresor", "sd", "hub", "rangliste", "gesetzbuch", "krea", "loras",
                "passt", "netz", "einrichten")
BEREICH_SATZ = {"favoriten": "Deine Favoriten – die Befehle, die du im Terminal oft brauchst.",
                "suche": "Treffer in allen Bereichen."}
HUB_ALS_MODELL = {"chat": "/model", "bild": "/bildmodel", "sehen": "/vision"}    # „Als Modell wählen“ je Art
HUB_FRAGE = ("NemiCLI verbindet sich jetzt mit huggingface.co, damit du Modelle suchen und laden kannst.\n\n"
             "Die Verbindung bleibt nur offen, solange das Controllcenter offen ist – oder bis du sie schließt.")
SD_VORLAGEN_ZEIGEN = 60                # so viele Vorlagen stehen auf einmal in der Liste (Suche grenzt ein)
ZEICHEN = {"ok": "✅", "warn": "⚠️", "fehler": "❌"}
NUR_TERMINAL = frozenset({"/control", "/exit", "/quit", "/restart", "/neustart"})   # lehnt die Sitzung hier ab
SCHALTER_AN, SCHALTER_AUS = "✔️", "🛑"            # so markiert _menue_aufbereiten einen umgeschalteten An/Aus-Eintrag
_SCHALTER_ZUSATZ = re.compile(r"(?:(.*) )?(an|aus|on|off)")
_GEGENTEIL = {"an": "aus", "aus": "an", "on": "off", "off": "on"}
AUFTRAEGE = [
    ("🩺", "Alles prüfen", "Mach eine Selbstdiagnose (Werkzeug pruefen) und erkläre mir kurz, was gut ist und was "
                          "ich tun sollte."),
    ("💡", "Was ist das?", "Erkläre mir einfach, was ich gerade ausgewählt habe und was die Knöpfe bewirken."),
    ("⭐", "Favoriten", "Welche Befehle sollte ich als Favoriten im Terminal haben? Frag mich kurz, wofür ich "
                       "NemiCLI am meisten nutze."),
]


def _feld_stil() -> str:
    return (f"QPlainTextEdit, QLineEdit, QSpinBox, QDoubleSpinBox {{ background: {FARBE['flaeche']}; "
            f"color: {FARBE['text']}; border: 1px solid {FARBE['rand']}; border-radius: 8px; padding: 4px 6px; }}")


def _stil_rahmen(name: str, rund: int = 16, hell: bool = False) -> str:
    return (f"QFrame#{name} {{ background: {FARBE['flaeche_hell' if hell else 'flaeche']}; "
            f"border: 1px solid {FARBE['rand']}; border-radius: {rund}px; }}")


def _groesser(f: QFont, faktor: float) -> QFont:
    """Schrift um `faktor` größer oder kleiner – egal, ob sie in Punkt oder Pixel angegeben ist."""
    f = QFont(f)
    if f.pixelSize() > 0:
        f.setPixelSize(max(6, round(f.pixelSize() * faktor)))
    else:
        f.setPointSizeF(max(5.0, f.pointSizeF() * faktor))
    return f


class _BaumZeichner(QStyledItemDelegate):
    """Zeichnet den Baum modern: Gruppen als kleine Überschrift, Themen mit Zähler, Befehle zweizeilig (Name fett,
    Kurztext gedämpft darunter), die Auswahl als runde Fläche mit lila Strich."""

    def sizeHint(self, option, index):
        h = QFontMetrics(option.font).height()
        art = index.data(ROLLE_ART)
        hoehe = {"gruppe": h * 2.0, "befehl": h * 2.75}.get(art, h * 2.05)
        return QSize(super().sizeHint(option, index).width(), int(hoehe))

    def paint(self, p: QPainter, option, index) -> None:
        art = index.data(ROLLE_ART)
        r = QRectF(option.rect)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        gewaehlt = bool(option.state & QStyle.StateFlag.State_Selected)
        drueber = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if art != "gruppe" and (gewaehlt or drueber):
            box = r.adjusted(2, 2, -6, -2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(FARBE["flaeche_hoch" if gewaehlt else "flaeche_hell"]))
            p.drawRoundedRect(box, 10, 10)
            if gewaehlt:
                p.setBrush(QColor(FARBE["lila"]))
                p.drawRoundedRect(QRectF(box.left() + 3, box.top() + 9, 3.5, box.height() - 18), 1.75, 1.75)
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        links = r.adjusted(14, 0, -12, 0)
        if art == "gruppe":
            f = _groesser(option.font, 0.78)
            f.setBold(True)
            f.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 112)
            p.setFont(f)
            p.setPen(QColor(FARBE["blass"]))
            p.drawText(r.adjusted(6, 0, -8, -5), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                       text.upper())
        elif art == "befehl":
            name, kurz = str(index.data(ROLLE_NAME) or text), str(index.data(ROLLE_KURZ) or "")
            oben, unten = QRectF(links.left(), r.top() + 5, links.width(), r.height() / 2 - 3), \
                QRectF(links.left(), r.top() + r.height() / 2, links.width(), r.height() / 2 - 5)
            f = QFont(option.font)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(FARBE["text"] if gewaehlt else FARBE["cyan"]))
            p.drawText(oben, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, name)
            klein = _groesser(option.font, 0.86)
            p.setFont(klein)
            p.setPen(QColor(FARBE["dim"]))
            p.drawText(unten, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                       QFontMetrics(klein).elidedText(kurz, Qt.TextElideMode.ElideRight, int(unten.width())))
        else:
            f = QFont(option.font)
            f.setBold(True)
            p.setFont(f)
            zahl = index.data(ROLLE_ZAHL)
            platz = 0
            if zahl:
                klein = _groesser(option.font, 0.8)
                fm = QFontMetrics(klein)
                breit = fm.horizontalAdvance(str(zahl)) + 16
                pille = QRectF(links.right() - breit, r.center().y() - fm.height() / 2 - 2, breit, fm.height() + 4)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(FARBE["flaeche_hell"] if not gewaehlt else FARBE["flaeche"]))
                p.drawRoundedRect(pille, pille.height() / 2, pille.height() / 2)
                p.setFont(klein)
                p.setPen(QColor(FARBE["blass"]))
                p.drawText(pille, Qt.AlignmentFlag.AlignCenter, str(zahl))
                p.setFont(f)
                platz = breit + 8
            p.setPen(QColor(FARBE["text"]))
            p.drawText(links.adjusted(0, 0, -platz, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       QFontMetrics(f).elidedText(text, Qt.TextElideMode.ElideRight, int(links.width() - platz)))
        p.restore()


class _Kachel(QFrame):
    """Kachel für den Schnellzugriff: Zeichen, Titel, eine Zeile Beschreibung; leuchtet unter der Maus."""
    geklickt = Signal()

    def __init__(self, zeichen: str, titel: str, text: str):
        super().__init__()
        self.setObjectName("kachel")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(f"QFrame#kachel {{ background: {FARBE['flaeche']}; border: 1px solid {FARBE['rand']}; "
                           f"border-radius: 16px; }} QFrame#kachel:hover {{ border: 1px solid {FARBE['lila']}; "
                           f"background: {FARBE['flaeche_hell']}; }}")
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 12, 16, 12)
        h.setSpacing(12)
        symbol = QLabel(zeichen)
        symbol.setFont(schrift(16))
        symbol.setFixedSize(44, 44)
        symbol.setAlignment(Qt.AlignmentFlag.AlignCenter)
        symbol.setStyleSheet(f"background: {FARBE['flaeche_hoch']}; border-radius: 12px; border: none;")
        h.addWidget(symbol)
        texte = QVBoxLayout()
        texte.setSpacing(1)
        t = label(titel, 11, "text", fett=True)
        t.setStyleSheet("border: none; background: transparent;")
        self.satz = label(text, 9.5, "dim")
        self.satz.setStyleSheet("border: none; background: transparent;")
        texte.addWidget(t)
        texte.addWidget(self.satz)
        self.balken = QProgressBar()
        self.balken.setRange(0, 1000)
        self.balken.setTextVisible(False)
        self.balken.setFixedHeight(5)
        self.balken.setStyleSheet(f"QProgressBar {{ background: {FARBE['flaeche_hoch']}; border: none; border-radius: 2px; }} "
                                  f"QProgressBar::chunk {{ background: {FARBE['lila']}; border-radius: 2px; }}")
        self.balken.hide()
        texte.addWidget(self.balken)
        h.addLayout(texte, 1)

    def wert(self, w: dict) -> None:
        """Lebender Text und Balken (0–1, negativ = keiner)."""
        self.satz.setText(str(w.get("text") or ""))
        anteil = float(w.get("balken", -1))
        self.balken.setVisible(anteil >= 0)
        self.balken.setValue(int(max(0.0, anteil) * 1000))

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.geklickt.emit()
        super().mouseReleaseEvent(e)


def suchform(text: str) -> str:
    """Für die Suche im Baum: klein, Umlaute ausgeschrieben („Größe“ findet „groesse“)."""
    t = text.casefold()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    return t


def schalter_teilen(auswahl: list[dict]) -> tuple[list[dict], list[dict]]:
    """(Schalter, übrige Auswahl): ein Schalter ist ein An/Aus-Eintrag mit ✔️/🛑, dessen Gegenstück fehlt – die Wahl
    schaltet um. Stufen-Menüs (an · knopf · aus) behalten beide Einträge und bleiben Auswahl."""
    werte = {a.get("zusatz", "") for a in auswahl}
    schalter, rest = [], []
    for a in auswahl:
        m = _SCHALTER_ZUSATZ.fullmatch(a.get("zusatz", ""))
        if (m and a.get("text", "").rstrip().endswith((SCHALTER_AN, SCHALTER_AUS))
                and f"{m.group(1) or ''} {_GEGENTEIL[m.group(2)]}".strip() not in werte):
            schalter.append(a)
        else:
            rest.append(a)
    return schalter, rest


def schalter_text(text: str) -> tuple[str, bool]:
    """(Beschriftung ohne Marke, an?) eines Schalters."""
    t = text.rstrip()
    return t.removesuffix(SCHALTER_AN).removesuffix(SCHALTER_AUS).rstrip(), t.endswith(SCHALTER_AN)


class _Wahl(Knopf):
    """Auswahl-Knopf als Karte: immer mit Fläche und Rand, die aktive Wahl mit lila Rand."""

    def sizeHint(self) -> QSize:
        s = super().sizeHint()
        return QSize(s.width() + 12, max(s.height(), 44))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        p.setPen(QPen(QColor(FARBE["lila" if self.aktiv else "rand"]), 1.6 if self.aktiv else 1.0))
        p.setBrush(QColor(FARBE["flaeche_hoch" if self.aktiv else "flaeche"]))
        p.drawRoundedRect(r, 11, 11)
        p.end()
        super().paintEvent(e)


class _Schalter(_Wahl):
    """Schalter als Karte: Beschriftung links, Kippschalter rechts (lila = an)."""
    BREIT, HOCH = 40, 22

    def __init__(self, text: str, an: bool):
        super().__init__(text, "", klein=False)
        self.an = an

    def sizeHint(self) -> QSize:
        s = super().sizeHint()
        return QSize(s.width() + self.BREIT + 16, s.height())

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        drueber = self.underMouse()
        p.setPen(QPen(QColor(FARBE["lila" if drueber else "rand"]), 1.0))
        p.setBrush(QColor(FARBE["flaeche_hell" if drueber else "flaeche"]))
        p.drawRoundedRect(r, 11, 11)
        b, h = self.BREIT, self.HOCH
        bahn = QRectF(r.right() - b - 12, r.center().y() - h / 2, b, h)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(FARBE["lila" if self.an else "flaeche_hoch"]))
        p.drawRoundedRect(bahn, h / 2, h / 2)
        d = h - 6
        p.setBrush(QColor("#ffffff" if self.an else FARBE["dim"]))
        p.drawEllipse(QRectF(bahn.right() - d - 3 if self.an else bahn.left() + 3, bahn.top() + 3, d, d))
        p.setPen(QColor(FARBE["text"]))
        p.setFont(self.font())
        rt = r.adjusted(14, 0, -(b + 24), 0)
        p.drawText(rt, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                   self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, int(rt.width())))
        p.end()


class ControlAI(OfficeAI):
    """Die Kugel des Controllcenters: wie die OfficeAI, mit eigenen Aufträgen und Vorschlägen (Ja/Nein)."""

    def __init__(self, fenster: QWidget, kontext_fn, ja_fn):
        super().__init__(fenster, kontext_fn)
        self.ja_fn = ja_fn
        self.offener_vorschlag = ""

    def antwort(self, nr: int, text: str, geaendert: bool = False) -> None:
        """Steht noch ein Vorschlag mit Ja/Nein aus, bleibt er unter der Antwort sichtbar (und die Blase offen)."""
        if self.offener_vorschlag:
            text = f"{text}\n\n💡 **Vorschlag:** `{self.offener_vorschlag}` – unten mit Ja oder Nein entscheiden."
        super().antwort(nr, text, geaendert)
        if self.offener_vorschlag:
            self._blase_uhr.stop()

    def fragen(self, auftrag: str | None = None, anzeige: str | None = None) -> None:
        if self.offener_vorschlag:                     # neue Frage: der alte Vorschlag gilt nicht mehr
            self.offener_vorschlag = ""
            self.app_setzen(self.app)
        super().fragen(auftrag, anzeige)

    def stand(self, name: str, modell: bool, gesichter: dict | None = None) -> None:
        super().stand(name, modell, gesichter)
        self.blase.titel.setText(f"{self.name} · Controllcenter")
        self.kugel.setToolTip(f"{self.name} – fragen, prüfen, einstellen: drüberfahren oder klicken")

    def app_setzen(self, app: str) -> None:
        self.app = app
        knoepfe = []
        for zeichen, text, auftrag in AUFTRAEGE:
            k = Knopf(text, zeichen, klein=True)
            k.setToolTip(auftrag)
            k.clicked.connect(lambda _=False, a=auftrag, t=text: self.fragen(a, t))
            knoepfe.append(k)
        self.blase.chips_setzen(knoepfe)
        self.feld.eingabe.setPlaceholderText("z. B. „Warum malt NemiCLI so langsam?“ oder „Mach es heller“")

    def _begruessung(self) -> str:
        if not self.modell:
            return "Kein Modell verbunden – im Terminal mit /model eins wählen."
        return ("Ich helfe, berate und stelle ein. Frag mich alles rund um deine Einstellungen – Änderungen schlage "
                "ich vor, du sagst Ja. ESC hält mich an.")

    def ausklappen(self, fokus: bool = False) -> None:
        if not self.offen and not self.blase.isVisible() and not self.laufend:
            self.blase.zeigen(status="", text=self._begruessung())
            self.blase.show()
        super().ausklappen(fokus)

    def vorschlag(self, befehl: str, zusatz: str, grund: str) -> None:
        """Vorschlag der KI: in der Blase mit „Ja, einstellen“ und „Nein“ – erst das Ja führt aus."""
        zeile = f"{befehl} {zusatz}".strip()
        self.offener_vorschlag = zeile
        self.blase.zeigen(status="", text=f"💡 **Vorschlag:** `{zeile}`" + (f"\n\n{grund}" if grund else ""))
        ja = Knopf("Ja, einstellen", "✔", klein=True)
        ja.akzent = True
        nein = Knopf("Nein", "✕", klein=True)

        def fertig(an: bool) -> None:
            self.offener_vorschlag = ""
            if an:
                self.ja_fn(befehl, zusatz)
                self.blase.zeigen(status=f"✓ eingestellt: {zeile}", text="")
            else:
                self.blase.zeigen(status="", text="Okay, nichts geändert.")
            self.app_setzen(self.app)
            self.anordnen()

        ja.clicked.connect(lambda: fertig(True))
        nein.clicked.connect(lambda: fertig(False))
        self.blase.chips_setzen([ja, nein])
        self.blase.show()
        self.anordnen()


# ---------------------------------------------------------------------------
# Seiten der Mitte
# ---------------------------------------------------------------------------

class _Seite(QScrollArea):
    """Scrollbare Seite mit Rand; Inhalt in self.lay."""

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet("QScrollArea { background: transparent; } QScrollArea > QWidget > QWidget "
                           "{ background: transparent; }")
        innen = QWidget()
        self.lay = QVBoxLayout(innen)
        self.lay.setContentsMargins(36, 26, 36, 110)
        self.lay.setSpacing(10)
        self.setWidget(innen)

    def leeren(self, ab: int = 0) -> None:
        while self.lay.count() > ab:
            teil = self.lay.takeAt(ab)
            w = teil.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
            elif teil.layout() is not None:
                _layout_leeren(teil.layout())


def _layout_leeren(lay) -> None:
    while lay.count():
        teil = lay.takeAt(0)
        if teil.widget() is not None:
            teil.widget().hide()
            teil.widget().deleteLater()
        elif teil.layout() is not None:
            _layout_leeren(teil.layout())


class StartSeite(QWidget):
    """Am Anfang: die KI in der Mitte mit großem Eingabefeld."""

    def __init__(self, fenster: "ControlFenster"):
        super().__init__()
        self.fenster = fenster
        v = QVBoxLayout(self)
        v.addStretch(2)
        self.gruss = label("Hallo! Frag mich alles rund um deine Einstellungen.", 17, "text", fett=True)
        self.gruss.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.gruss)
        hinweis = label("Ich helfe, berate und stelle ein – oder wähle links einen Bereich.",
                        11, "dim")
        hinweis.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(hinweis)
        v.addSpacing(18)
        zeile = QHBoxLayout()
        zeile.addStretch(1)
        self.pille = QFrame()
        self.pille.setObjectName("startpille")
        self.pille.setStyleSheet(f"QFrame#startpille {{ background: {FARBE['flaeche']}; border: 1px solid "
                                 f"{FARBE['lila']}; border-radius: 28px; }} QLineEdit {{ background: transparent; "
                                 f"border: none; color: {FARBE['text']}; }}")
        self.pille.setFixedSize(660, 58)
        h = QHBoxLayout(self.pille)
        h.setContentsMargins(24, 6, 8, 6)
        self.eingabe = QLineEdit()
        self.eingabe.setFont(schrift(12))
        self.eingabe.setPlaceholderText("z. B. „Prüf mal, ob alles okay ist“ oder „Wie mache ich das Terminal heller?“")
        self.eingabe.returnPressed.connect(self._senden)
        h.addWidget(self.eingabe, 1)
        k = Knopf("", "➤")
        k.akzent = True
        k.clicked.connect(self._senden)
        h.addWidget(k)
        zeile.addWidget(self.pille)
        zeile.addStretch(1)
        v.addLayout(zeile)
        chips = QHBoxLayout()
        chips.addStretch(1)
        for zeichen, text, auftrag in AUFTRAEGE:
            c = Knopf(text, zeichen, klein=True)
            c.setToolTip(auftrag)
            c.clicked.connect(lambda _=False, a=auftrag, t=text: self.fenster.erste_frage(a, t))
            chips.addWidget(c)
        chips.addStretch(1)
        v.addLayout(chips)
        v.addSpacing(20)
        self.lage_rahmen = QFrame()
        self.lage_rahmen.setObjectName("lage")
        self.lage_rahmen.setFixedWidth(820)
        self.lage_rahmen.setStyleSheet(_stil_rahmen("lage"))
        self.lage_lay = QVBoxLayout(self.lage_rahmen)
        mitte = QHBoxLayout()
        mitte.addStretch(1)
        mitte.addWidget(self.lage_rahmen)
        mitte.addStretch(1)
        v.addLayout(mitte)
        v.addSpacing(20)
        titel = label("Schnellzugriff", 10, "blass", fett=True)
        titel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(titel)
        v.addSpacing(6)
        breite = QHBoxLayout()
        breite.addStretch(1)
        kasten = QWidget()
        kasten.setFixedWidth(820)
        self.raster = QGridLayout(kasten)
        self.raster.setContentsMargins(0, 0, 0, 0)
        self.raster.setHorizontalSpacing(12)
        self.raster.setVerticalSpacing(12)
        self.kacheln: dict[str, _Kachel] = {}
        self.setzen(LAGE_WARTET, "", [dict(zip(("id", "zeichen", "titel", "text"), k)) for k in KACHELN], [], {})
        breite.addWidget(kasten)
        breite.addStretch(1)
        v.addLayout(breite)
        v.addStretch(3)

    def _senden(self) -> None:
        text = self.eingabe.text().strip()
        if text:
            self.eingabe.clear()
            self.fenster.erste_frage(text)

    def setzen(self, lage: dict, meldung: str, kacheln: list[dict], fakten: list[dict], werte: dict) -> None:
        _layout_leeren(self.lage_lay)
        kopf = " · ".join(t for t in (f"{ZEICHEN.get(lage['stufe'], '⏳')}  {lage['titel']}", lage["satz"]) if t)
        self.lage_lay.addWidget(label(kopf, 12.5, "text", fett=True))
        for i, p in enumerate(lage["punkte"][:LAGE_ZEILEN]):
            zeile = QHBoxLayout()
            text = label(f"{p['bereich']}: {p['text']}", 10.5, "dim")
            text.setWordWrap(True)
            zeile.addWidget(text, 1)
            if p["loesung"]["knopf"]:
                k = Knopf(p["loesung"]["knopf"], "", klein=True)
                k.akzent = True
                k.clicked.connect(lambda _=False, i=i: self.fenster.beheben(i))
                zeile.addWidget(k)
            self.lage_lay.addLayout(zeile)
        for text in (meldung, "   ".join(f"{f['zeichen']} {f['text']}" for f in fakten)):
            if text:
                self.lage_lay.addWidget(label(text, 10, "dim"))
        if list(self.kacheln) != [k["id"] for k in kacheln]:
            _layout_leeren(self.raster)
            self.kacheln = {}
            for i, k in enumerate(kacheln):
                kachel = _Kachel(k["zeichen"], k["titel"], k["text"])
                kachel.geklickt.connect(lambda kennung=k["id"]: self.fenster.nutzer_waehlt(kennung))
                self.raster.addWidget(kachel, i // 3, i % 3)
                self.kacheln[k["id"]] = kachel
        for kennung, w in werte.items():
            if kennung in self.kacheln:
                self.kacheln[kennung].wert(w)

    def gruss_setzen(self, name: str) -> None:
        self.gruss.setText(f"Hallo, ich bin {name}! Frag mich alles rund um deine Einstellungen.")

    def fokus(self) -> None:
        self.eingabe.setFocus()

    def pille_bild(self) -> tuple[QPixmap, QRect] | None:
        """Bild und Lage (im Fenster) des Eingabefelds – es fliegt beim ersten Klick als Kugel nach unten rechts."""
        if not self.pille.isVisible():
            return None
        return self.pille.grab(), QRect(self.pille.mapTo(self.window(), QPoint(0, 0)), self.pille.size())


class BefehlSeite(_Seite):
    """Ein Befehl: Erklärung, Auswahl als Knöpfe (mit Stand), Favorit, Ausführen."""

    def __init__(self, fenster: "ControlFenster"):
        super().__init__()
        self.fenster = fenster
        self.e: dict = {}

    def zeigen(self, e: dict) -> None:
        self.e = e
        self.leeren()
        karte = QFrame()
        karte.setObjectName("befehlkopf")
        karte.setStyleSheet(f"QFrame#befehlkopf {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 "
                            f"{FARBE['flaeche_hoch']}, stop:1 {FARBE['flaeche']}); border: 1px solid {FARBE['rand']}; "
                            f"border-left: 4px solid {FARBE['lila']}; border-radius: 16px; }}")
        kv = QVBoxLayout(karte)
        kv.setContentsMargins(20, 14, 20, 14)
        kv.setSpacing(4)
        titel = label(e["name"], 20, "text", fett=True)
        kv.addWidget(titel)
        kv.addWidget(label(e.get("kurz", ""), 12, "dim"))
        if e.get("aufruf", e["name"]) != e["name"]:
            aufruf = label(f"⌨  {e['aufruf']}", 9.5, "blass")
            f = QFont(aufruf.font())
            f.setFamilies(["Cascadia Mono", "Consolas"])
            aufruf.setFont(f)
            aufruf.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            kv.addWidget(aufruf)
        marken = [m for m in (e.get("thema", ""), "🔒 gesperrter Bereich – nur du schaltest das" if e.get("gesperrt")
                              else "", "⭐ Favorit im Terminal" if e.get("favorit") else "") if m]
        if marken:
            reihe = QHBoxLayout()
            reihe.setSpacing(6)
            for m in marken:
                pille = label(m, 9.5, "text", umbruch=False)
                pille.setStyleSheet(f"background: {FARBE['flaeche_hell']}; border-radius: 10px; padding: 3px 10px;")
                reihe.addWidget(pille)
            reihe.addStretch(1)
            kv.addLayout(reihe)
        self.lay.addWidget(karte)
        knoepfe = QHBoxLayout()
        fav = Knopf("Favorit entfernen" if e.get("favorit") else "Als Favorit ins Terminal", "★" if e.get("favorit")
                    else "⭐", klein=True)
        fav.clicked.connect(lambda: self.fenster.senden({"op": "favorit", "befehl": e["name"],
                                                         "an": not e.get("favorit")}))
        knoepfe.addWidget(fav)
        frag = Knopf("Frag die KI dazu", "💬", klein=True)
        frag.clicked.connect(lambda: self.fenster.erste_frage(
            f"Erkläre mir {e['name']} einfach: wofür ist das, und was bewirken die Knöpfe?", f"💬 {e['name']}"))
        knoepfe.addWidget(frag)
        knoepfe.addStretch(1)
        self.lay.addLayout(knoepfe)
        text = QLabel(e.get("lang", ""))
        text.setWordWrap(True)
        text.setFont(schrift(10.5))
        text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        text.setStyleSheet(f"color: {FARBE['text']}; padding: 12px; background: {FARBE['flaeche']}; "
                           f"border: 1px solid {FARBE['rand']}; border-radius: 12px;")
        self.lay.addWidget(text)
        self.zusatz = None
        schalter, auswahl = schalter_teilen(e.get("auswahl") or [])
        if schalter:
            self.lay.addWidget(label("Schalter", 12, "text", fett=True))
            raster = QGridLayout()
            raster.setHorizontalSpacing(8)
            raster.setVerticalSpacing(6)
            for i, a in enumerate(schalter):
                text, an = schalter_text(a.get("text", ""))
                k = _Schalter(text, an)
                k.setToolTip(f"{'An' if an else 'Aus'} – ein Klick schaltet {'aus' if an else 'ein'}  "
                             f"({e['name']} {a.get('zusatz', '')})")
                k.clicked.connect(lambda _=False, a=a: self._waehlen(a))
                raster.addWidget(k, i // 2, i % 2)
            self.lay.addLayout(raster)
        if auswahl:
            self.lay.addWidget(label("Auswahl", 12, "text", fett=True))
            raster = QGridLayout()
            raster.setHorizontalSpacing(8)
            raster.setVerticalSpacing(6)
            for i, a in enumerate(auswahl):
                eingabe = "{}" in a.get("zusatz", "")
                k = _Wahl(a.get("text", "").strip() + ("  ✎" if eingabe else ""), "", klein=False)
                k.setToolTip(f"{e['name']} {a.get('zusatz', '')}".strip()
                             + (f"\n✎ fragt nach: {a['frage']}" if eingabe and a.get("frage") else ""))
                k.aktiv = SCHALTER_AN in a.get("text", "")
                k.clicked.connect(lambda _=False, a=a: self._waehlen(a))
                raster.addWidget(k, i // 2, i % 2)
            self.lay.addLayout(raster)
        if e["name"] in NUR_TERMINAL:
            self.lay.addWidget(self._pille(f"⌨  Das geht nur im Terminal – dort {e['name']} tippen.", "blass"))
        elif e.get("aufruf", e["name"]) != e["name"]:      # mit Zusatz: auch frei eintippen
            if schalter or auswahl:
                self.lay.addSpacing(4)
                self.lay.addWidget(label("Selbst eingeben", 10, "dim", fett=True))
            zeile = QHBoxLayout()
            self.zusatz = QLineEdit()
            self.zusatz.setFont(schrift(10.5))
            self.zusatz.setPlaceholderText(f"Zusatz – {e.get('aufruf', '')}")
            self.zusatz.setStyleSheet(f"QLineEdit {{ background: {FARBE['flaeche']}; color: {FARBE['text']}; "
                                      f"border: 1px solid {FARBE['rand']}; border-radius: 10px; padding: 6px 10px; }}"
                                      f"QLineEdit:focus {{ border: 1px solid {FARBE['lila']}; }}")
            self.zusatz.returnPressed.connect(self._ausfuehren)
            zeile.addWidget(self.zusatz, 1)
            k = Knopf("Ausführen", "▶")
            k.akzent = not (schalter or auswahl)
            k.clicked.connect(self._ausfuehren)
            zeile.addWidget(k)
            self.lay.addLayout(zeile)
        elif not (schalter or auswahl):                   # ohne Zusatz: ein Knopf genügt
            zeile = QHBoxLayout()
            k = Knopf(f"{e['name']} ausführen", "▶")
            k.akzent = True
            k.clicked.connect(self._ausfuehren)
            zeile.addWidget(k)
            zeile.addStretch(1)
            self.lay.addLayout(zeile)
        self.ergebnis = self._pille("", "rand")
        self.ergebnis.hide()
        self.lay.addWidget(self.ergebnis)
        self.lay.addStretch(1)

    @staticmethod
    def _pille(text: str, farbname: str) -> QLabel:
        lb = label(text, 10, "text")
        lb.setStyleSheet(f"background: {FARBE['flaeche']}; border: 1px solid {FARBE['rand']}; "
                         f"border-left: 4px solid {FARBE[farbname]}; border-radius: 10px; padding: 8px 12px;")
        return lb

    def _waehlen(self, a: dict) -> None:
        zusatz = a.get("zusatz", "")
        if "{}" in zusatz:
            wert, ok = QInputDialog.getText(self, self.e.get("name", ""), a.get("frage") or "Angabe?")
            if not ok or not wert.strip():
                return
            zusatz = zusatz.replace("{}", " ".join(wert.split()))
        self.fenster.ausfuehren(self.e["name"], zusatz)

    def _ausfuehren(self) -> None:
        self.fenster.ausfuehren(self.e["name"], self.zusatz.text().strip() if self.zusatz is not None else "")

    def ergebnis_setzen(self, text: str) -> None:
        """Rückmeldung als farbige Pille: ✓ grün, ⚠ gelb, ⏳ lila."""
        if getattr(self, "ergebnis", None) is None:
            return
        farbname = {"✓": "ok", "⚠": "warn", "⏳": "lila"}.get(text[:1], "rand")
        try:
            self.ergebnis.setText(text)
            self.ergebnis.setStyleSheet(f"background: {FARBE['flaeche']}; border: 1px solid {FARBE['rand']}; "
                                        f"border-left: 4px solid {FARBE[farbname]}; border-radius: 10px; "
                                        "padding: 8px 12px;")
            self.ergebnis.setVisible(bool(text))
        except RuntimeError:                     # Seite gerade neu aufgebaut
            pass


class GesundheitSeite(_Seite):
    def __init__(self, fenster: "ControlFenster"):
        super().__init__()
        self.fenster = fenster
        self.lay.addWidget(label("🩺 Gesundheit", 20, "text", fett=True))
        self.lay.addWidget(label("Feste Prüfungen – die KI erklärt sie und behebt nach deinem Ja.", 11, "dim"))
        knoepfe = FlussLayout()                              # bricht im schmalen Fenster um
        neu = Knopf("Neu prüfen", "🔄", klein=True)
        neu.clicked.connect(lambda: self.fenster.senden({"op": "gesundheit"}))
        knoepfe.addWidget(neu)
        ki = Knopf("Selbstdiagnose durch die KI", "🤖", klein=True)
        ki.clicked.connect(lambda: self.fenster.erste_frage(AUFTRAEGE[0][2], "🩺 Selbstdiagnose"))
        knoepfe.addWidget(ki)
        self.test = Knopf("Regenbogen-Testbild", "🌈", klein=True)
        self.test.clicked.connect(self._testbild)
        knoepfe.addWidget(self.test)
        self.tempo = Knopf("Tempo-Test", "⏱", klein=True)
        self.tempo.setToolTip("Zwei feste Aufgaben an das aktive Chat-Modell: Schreib- und Lesetempo, Grafikspeicher "
                              "und der Vergleich zur letzten Messung. Bei Cloud-Modellen kostet das ein paar Token.")
        self.tempo.clicked.connect(self._tempotest)
        knoepfe.addWidget(self.tempo)
        self.doktor = Knopf("Nemi-Doktor: an", "🩺", klein=True)
        self.doktor.setToolTip("Zwei kleine lernende Modelle merken, wenn Speicher, Tempo oder Abläufe von NemiCLI anders "
                               "sind als sonst. Sie ändern nichts und speichern nur Zahlen und Schrittnamen auf diesem PC.")
        self.doktor_an = True
        self.doktor.clicked.connect(lambda: self.fenster.senden({"op": "doktor", "an": not self.doktor_an}))
        knoepfe.addWidget(self.doktor)
        self.lay.addLayout(knoepfe)
        self.liste = QVBoxLayout()
        self.liste.setSpacing(6)
        self.lay.addLayout(self.liste)
        self.bild = QLabel()
        self.bild.hide()
        self.lay.addWidget(self.bild)
        self.bild_text = label("", 10, "dim")
        self.lay.addWidget(self.bild_text)
        self.tempo_text = label("", 10.5, "text")
        self.tempo_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.tempo_text.hide()
        self.lay.addWidget(self.tempo_text)
        self.lay.addStretch(1)
        self.zeilen([{"bereich": "…", "stufe": "", "text": "wird geprüft"}])

    def doktor_stand(self, an: bool) -> None:
        self.doktor_an = an
        self.doktor.setText(f"Nemi-Doktor: {'an' if an else 'aus'}")

    def _tempotest(self) -> None:
        self.fenster.senden({"op": "tempotest"})

    def tempotest(self, ev: dict) -> None:
        """„tempotest_laeuft“ (ohne Text) sperrt den Knopf, das Ergebnis gibt ihn wieder frei."""
        laeuft = ev.get("t") == "tempotest_laeuft"
        self.tempo.setEnabled(not laeuft)
        self.tempo_text.setText("⏱ misst … (zwei feste Aufgaben)" if laeuft else str(ev.get("text") or ""))
        self.tempo_text.show()

    def _testbild(self) -> None:
        self.test.setEnabled(False)
        self.fenster.senden({"op": "testbild"})

    def testbild_moeglich(self, an: bool) -> None:
        self.test.setEnabled(an)
        self.test.setToolTip("Malt einmal ein festes Regenbogen-Testbild und misst Zeit und Grafikspeicher."
                             if an else "Das Testbild ist in diesem Controllcenter schon gemacht.")

    def zeilen(self, befunde: list[dict]) -> None:
        _layout_leeren(self.liste)
        for b in befunde:
            rahmen = QFrame()
            rahmen.setObjectName("befund")
            rahmen.setStyleSheet(_stil_rahmen("befund", 12))
            h = QHBoxLayout(rahmen)
            h.setContentsMargins(14, 8, 10, 8)
            h.addWidget(label(ZEICHEN.get(b.get("stufe", ""), "•"), 12))
            h.addWidget(label(b.get("bereich", ""), 10.5, "text", fett=True))
            t = label(b.get("text", ""), 10.5, "dim")
            t.setWordWrap(True)
            h.addWidget(t, 1)
            if b.get("zusatz") is not None and b.get("befehl"):
                tun = Knopf(b.get("knopf") or "Jetzt ausführen", "", klein=True)
                tun.akzent = True
                tun.setToolTip(f"{b['befehl']} {b['zusatz']}".strip())
                tun.clicked.connect(lambda _=False, n=b["befehl"], z=b["zusatz"]: self.fenster.ausfuehren(n, z))
                h.addWidget(tun)
            if b.get("befehl"):
                k = Knopf(b["befehl"], "↗", klein=True)
                k.setToolTip("Im Baum zeigen")
                k.clicked.connect(lambda _=False, n=b["befehl"]: self.fenster.waehlen_id(f"befehl:{n}"))
                h.addWidget(k)
            self.liste.addWidget(rahmen)

    def testbild(self, ev: dict) -> None:
        pfad = str(ev.get("pfad") or "")
        bild = QPixmap(pfad) if pfad and Path(pfad).is_file() else QPixmap()
        if not bild.isNull():
            self.bild.setPixmap(bild.scaled(320, 320, Qt.AspectRatioMode.KeepAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation))
            self.bild.show()
        self.bild_text.setText(f"🌈 Testbild in {ev.get('sekunden', '?')} s" +
                               (f" · Grafikspeicher danach: {ev['vram']}" if ev.get("vram") else ""))


class SystemSeite(_Seite):
    def __init__(self, fenster: "ControlFenster"):
        super().__init__()
        self.fenster = fenster
        self.lay.addWidget(label("💻 System", 20, "text", fett=True))
        k = Knopf("Aktualisieren", "🔄", klein=True)
        k.clicked.connect(lambda: self.fenster.senden({"op": "system"}))
        zeile = QHBoxLayout()
        zeile.addWidget(k)
        zeile.addStretch(1)
        self.lay.addLayout(zeile)
        self.raster = QGridLayout()
        self.raster.setHorizontalSpacing(18)
        self.raster.setVerticalSpacing(8)
        self.lay.addLayout(self.raster)
        self.lay.addStretch(1)

    def werte(self, liste: list) -> None:
        _layout_leeren(self.raster)
        for i, paar in enumerate(liste):
            if not isinstance(paar, (list, tuple)) or len(paar) != 2:
                continue
            self.raster.addWidget(label(str(paar[0]), 10.5, "dim"), i, 0, Qt.AlignmentFlag.AlignTop)
            wert = label(str(paar[1]), 10.5, "text")
            wert.setWordWrap(True)
            wert.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.raster.addWidget(wert, i, 1)


class ModelleSeite(_Seite):
    def __init__(self, fenster: "ControlFenster"):
        super().__init__()
        self.fenster = fenster
        self.lay.addWidget(label("📦 Heruntergeladenes", 20, "text", fett=True))
        self.lay.addWidget(label("Was unter KI-Modelle/ liegt – Doppelklick öffnet den Ordner.", 11, "dim"))
        self.baum = QTreeWidget()
        self.baum.setHeaderLabels(["Modell", "Größe", "Bereich"])
        self.baum.setRootIsDecorated(False)
        self.baum.setMinimumHeight(420)
        self.baum.setStyleSheet(f"QTreeWidget {{ background: {FARBE['flaeche']}; color: {FARBE['text']}; border: "
                                f"1px solid {FARBE['rand']}; border-radius: 10px; }} QHeaderView::section {{ "
                                f"background: {FARBE['flaeche_hell']}; color: {FARBE['dim']}; border: none; "
                                f"padding: 4px; }}")
        self.baum.itemDoubleClicked.connect(self._oeffnen)
        self.lay.addWidget(self.baum)
        self.summe = label("", 10, "dim")
        self.lay.addWidget(self.summe)

    def liste(self, eintraege: list[dict]) -> None:
        self.baum.clear()
        gesamt = 0.0
        for m in eintraege:
            it = QTreeWidgetItem([m.get("name", ""), f"{m.get('gb', 0):.2f} GB", m.get("bereich", "")])
            it.setData(0, ROLLE_ID, m.get("ordner", ""))
            self.baum.addTopLevelItem(it)
            gesamt += float(m.get("gb") or 0)
        for i in range(3):
            self.baum.resizeColumnToContents(i)
        self.summe.setText(f"{len(eintraege)} Modellordner · zusammen {gesamt:.1f} GB")

    def _oeffnen(self, it: QTreeWidgetItem, _spalte: int) -> None:
        pfad = it.data(0, ROLLE_ID)
        if pfad:
            self.fenster.senden({"op": "ordner", "pfad": pfad})


class TerminalSeite(_Seite):
    def __init__(self, fenster: "ControlFenster"):
        super().__init__()
        self.fenster = fenster
        self.lay.addWidget(label("⌨ Terminal-Befehle", 20, "text", fett=True))
        self.lay.addWidget(label("Welche /befehle kannst du im Terminal tippen? /control ist immer da.", 11, "dim"))
        zeile = QHBoxLayout()
        self.nur = Knopf("Nur /control und Favoriten", "⭐")
        self.nur.clicked.connect(lambda: self.fenster.senden({"op": "modus", "modus": "favoriten"}))
        self.alle = Knopf("Alle Befehle", "📋")
        self.alle.clicked.connect(lambda: self.fenster.senden({"op": "modus", "modus": "alle"}))
        zeile.addWidget(self.nur)
        zeile.addWidget(self.alle)
        zeile.addStretch(1)
        self.lay.addLayout(zeile)
        self.lay.addWidget(label("⭐ Deine Favoriten", 12, "text", fett=True))
        self.favs = QVBoxLayout()
        self.lay.addLayout(self.favs)
        self.lay.addWidget(label("Favoriten fügst du bei jedem Befehl im Baum mit ⭐ hinzu.", 10, "blass"))
        self.lay.addStretch(1)

    def setzen(self, modus: str, favoriten: list[str]) -> None:
        self.nur.aktiv, self.alle.aktiv = modus != "alle", modus == "alle"
        self.nur.update()
        self.alle.update()
        _layout_leeren(self.favs)
        if not favoriten:
            self.favs.addWidget(label("– noch keine –", 10.5, "dim"))
        for n in favoriten:
            h = QHBoxLayout()
            h.addWidget(label(n, 11, "text"))
            weg = Knopf("", "✕", klein=True)
            weg.setToolTip("Aus den Favoriten nehmen")
            weg.clicked.connect(lambda _=False, n=n: self.fenster.senden({"op": "favorit", "befehl": n, "an": False}))
            h.addWidget(weg)
            h.addStretch(1)
            self.favs.addLayout(h)


class TresorSeite(_Seite):
    """🔐 Tresor: alle Schlüssel nach Anbieter. Hier sieht man nur, ob einer gesetzt ist – nie den Wert. Eingaben
    gehen direkt an die Sitzung (in den Tresor, neues Siegel); dieses Fenster behält keinen Wert."""

    def __init__(self, fenster: "ControlFenster"):
        super().__init__()
        self.fenster = fenster
        self.wunsch = ""
        self.leeren()
        self.lay.addWidget(label("🔐 Tresor", 20, "text", fett=True))
        self.lay.addWidget(label("wird geöffnet …", 11, "dim"))

    def setzen(self, daten: dict) -> None:
        self.leeren()
        self.lay.addWidget(label("🔐 Tresor", 20, "text", fett=True))
        info = label("Alle Schlüssel verschlüsselt (AES-256 und das Windows-Schloss). Jede Änderung bekommt ein neues "
                     "Siegel; wird der Tresor von außen verändert, vernichtet der Wächter sofort alle Schlüssel. "
                     "Die KI sieht hier nichts.", 10.5, "dim")
        info.setWordWrap(True)
        self.lay.addWidget(info)
        st = daten.get("stand") or {}
        if st.get("vernichtet"):
            warn = label(f"🚨 Vernichtet: {st['vernichtet']} – bitte die Schlüssel neu eintragen.", 11, "fehler",
                         fett=True)
            warn.setWordWrap(True)
            self.lay.addWidget(warn)
        elif not st.get("verfuegbar", True):
            self.lay.addWidget(label("⚠ Ohne Windows-Kryptografie: Schlüssel gelten nur bis zum Beenden.", 10.5, "warn"))
        else:
            self.lay.addWidget(label(f"🔒 Siegel {st.get('siegel') or '–'} · {st.get('schluessel', 0)} Schlüssel"
                                     + (f" · geändert {st['geaendert']}" if st.get("geaendert") else ""), 10, "blass"))
        cg = daten.get("chatgpt") or {}
        self.lay.addWidget(label("🤖 ChatGPT-Konto", 12, "text", fett=True))
        zeile = QHBoxLayout()
        zeile.addWidget(label(("✅ angemeldet" + (f" ({cg['email']})" if cg.get("email") else "")
                               + ("" if cg.get("plan") else " · Plan-Nutzung nicht freigegeben"))
                              if cg.get("angemeldet") else "– nicht angemeldet", 10.5, "text"))
        zeile.addStretch(1)
        k = Knopf("Abmelden" if cg.get("angemeldet") else "Im Browser anmelden", "🚪" if cg.get("angemeldet") else "🌐",
                  klein=True)
        k.clicked.connect(lambda: self.fenster.senden({"op": "chatgpt_konto",
                                                       "was": "abmelden" if cg.get("angemeldet") else "anmelden"}))
        zeile.addWidget(k)
        self.lay.addLayout(zeile)
        for g in daten.get("gruppen") or []:
            self.lay.addWidget(label(g.get("titel", ""), 12, "text", fett=True))
            for e in g.get("eintraege") or []:
                self.lay.addWidget(self._zeile(e))
        unten = QHBoxLayout()
        eigen = Knopf("Eigenen Schlüssel eintragen", "➕", klein=True)
        eigen.clicked.connect(self._eigener)
        unten.addWidget(eigen)
        unten.addStretch(1)
        weg = Knopf("Alle Schlüssel vernichten", "🧨", klein=True)
        weg.clicked.connect(self._vernichten)
        unten.addWidget(weg)
        self.lay.addLayout(unten)
        self.lay.addStretch(1)
        if self.wunsch:
            name, self.wunsch = self.wunsch, ""
            treffer = next((e for g in daten.get("gruppen") or [] for e in g.get("eintraege") or []
                            if e.get("name") == name), None)
            if treffer is not None:
                QTimer.singleShot(250, lambda: self._eintragen(treffer))

    def _zeile(self, e: dict) -> QFrame:
        rahmen = QFrame()
        rahmen.setObjectName("tresorzeile")
        rahmen.setStyleSheet(_stil_rahmen("tresorzeile", 12))
        h = QHBoxLayout(rahmen)
        h.setContentsMargins(14, 6, 10, 6)
        text = QVBoxLayout()
        text.setSpacing(0)
        text.addWidget(label(e.get("titel", ""), 10.5, "text", fett=True))
        text.addWidget(label(e.get("name", ""), 9, "blass"))
        h.addLayout(text, 1)
        h.addWidget(label("🔑 gesetzt" if e.get("gesetzt") else "– leer", 10, "ok" if e.get("gesetzt") else "dim"))
        if str(e.get("url") or "").startswith("https://"):
            link = Knopf("", "🔗", klein=True)
            link.setToolTip(f"Schlüssel holen: {e['url']}")
            link.clicked.connect(lambda _=False, u=e["url"]: QDesktopServices.openUrl(QUrl(u)))
            h.addWidget(link)
        rein = Knopf("Ändern" if e.get("gesetzt") else "Eintragen", "✏️", klein=True)
        rein.clicked.connect(lambda _=False, e=e: self._eintragen(e))
        h.addWidget(rein)
        if e.get("gesetzt"):
            raus = Knopf("", "🗑", klein=True)
            raus.setToolTip("Entfernen")
            raus.clicked.connect(lambda _=False, e=e: self._entfernen(e))
            h.addWidget(raus)
        return rahmen

    def _eintragen(self, e: dict) -> None:
        wert, ok = QInputDialog.getText(self, f"🔐 {e.get('titel', '')}", "Schlüssel einfügen (wird verschlüsselt):",
                                        QLineEdit.EchoMode.Password)
        if ok and wert.strip():
            self.fenster.senden({"op": "tresor_setzen", "name": e["name"], "wert": wert.strip()})

    def _entfernen(self, e: dict) -> None:
        if rueckfrage.fragen(self, "🔐 Tresor", f"{e.get('titel', '')} aus dem Tresor entfernen?", "Entfernen"):
            self.fenster.senden({"op": "tresor_setzen", "name": e["name"], "wert": ""})

    def _eigener(self) -> None:
        name, ok = QInputDialog.getText(self, "🔐 Eigener Schlüssel", "Name (z. B. MEINDIENST_API_KEY):")
        name = name.strip().upper()
        if ok and name:
            self._eintragen({"name": name, "titel": name})

    def _vernichten(self) -> None:
        if rueckfrage.fragen(self, "🧨 Tresor", "Wirklich ALLE Schlüssel und das ChatGPT-Konto vernichten? Das "
                                               "lässt sich nicht rückgängig machen.", "Alles vernichten"):
            self.fenster.senden({"op": "tresor_vernichten"})


def _zahlfeld(lay, titel: str, wert, lo, hi, schritt, widget: QWidget | None = None):
    """Beschriftetes Zahlenfeld (Komma-Schritt -> QDoubleSpinBox) oder ein anderes Feld unter einer Überschrift."""
    box = QVBoxLayout()
    box.setSpacing(2)
    box.addWidget(label(titel, 9.5, "blass"))
    if widget is None:
        widget = QDoubleSpinBox() if isinstance(schritt, float) else QSpinBox()
        widget.setRange(lo, hi)
        widget.setSingleStep(schritt)
        widget.setValue(wert)
    widget.setFont(schrift(10.5))
    widget.setMinimumWidth(110)
    widget.setStyleSheet(_feld_stil())
    box.addWidget(widget)
    lay.addLayout(box)
    return widget


class KreaSeite(_Seite):
    """🎛 Krea 2: CFG, fester Gegen-Prompt, Sampler, Verschiebung und Schritte – zum Ausprobieren."""

    def __init__(self, fenster: "ControlFenster"):
        super().__init__()
        self.fenster = fenster
        self.daten: dict = {}
        self.lay.addWidget(label("🎛 Krea 2", 20, "text", fett=True))
        self.lay.addWidget(label("wird geladen …", 11, "dim"))

    def setzen(self, daten: dict) -> None:
        self.daten = daten
        self.leeren()
        self.lay.addWidget(label("🎛 Krea 2", 20, "text", fett=True))
        modelle = daten.get("modelle") or []
        if modelle:
            stand = (f"✅ malt gerade mit {daten.get('gewaehlt')}" if daten.get("aktiv")
                     else f"– gewählt ist {daten.get('gewaehlt')}, gerade malt ein anderer Bild-Motor (/bildmodel)")
            text = f"Gefunden: {' · '.join(modelle)}\n{stand}"
            if daten.get("raw"):
                text += ("\nRaw-Modell: Schritte und CFG kommen aus seinen eigenen Einstellungen, der Gegen-Prompt "
                         "wirkt trotzdem.")
            info = label(text, 10.5, "dim")
        else:
            info = label("Noch kein Krea-2-Modell im Bildordner (KI-Modelle/KI-Bild/BildgenKI/Krea2/).", 10.5, "warn")
        info.setWordWrap(True)
        self.lay.addWidget(info)

        b = daten.get("bereich") or {}
        self.lay.addWidget(label("🚫 Gegen-Prompt (fest, für jedes Krea-Bild)", 12, "text", fett=True))
        self.negativ = QPlainTextEdit(str(daten.get("negativ") or ""))
        self.negativ.setPlaceholderText("englisch, mit Kommas – z. B. worst quality, low quality, text, watermark, "
                                        "mutant hands, malformed limbs")
        self.negativ.setFixedHeight(110)
        self.negativ.setFont(schrift(10.5))
        self.negativ.setStyleSheet(_feld_stil())
        self.negativ.textChanged.connect(self._hinweis)
        self.lay.addWidget(self.negativ)

        self.detail = QCheckBox("✨ Detail-Satz anhängen (Bilder mit Person, nicht bei gezeichneten Stilen)")
        self.detail.setChecked(bool(daten.get("detail", True)))
        self.detail.setFont(schrift(10.5))
        self.detail.setStyleSheet(f"QCheckBox {{ color: {FARBE['text']}; }}")
        self.lay.addWidget(self.detail)
        self.detail_satz = QPlainTextEdit(str(daten.get("detail_satz") or ""))
        self.detail_satz.setPlaceholderText("englisch, als Satz – z. B. Sharp focus on the face and eyes, natural skin "
                                            "texture with visible pores, no smoothing or retouching.")
        self.detail_satz.setFixedHeight(80)
        self.detail_satz.setFont(schrift(10.5))
        self.detail_satz.setStyleSheet(_feld_stil())
        self.detail.toggled.connect(self.detail_satz.setEnabled)
        self.detail_satz.setEnabled(self.detail.isChecked())
        self.lay.addWidget(self.detail_satz)

        werte = QHBoxLayout()
        lo, hi = b.get("cfg", (1.0, 5.0))
        self.cfg = _zahlfeld(werte, "CFG (1 = aus)", float(daten.get("cfg") or 1.0), float(lo), float(hi), 0.1)
        self.cfg.valueChanged.connect(self._hinweis)
        self.sampler = QComboBox()
        for s in daten.get("sampler_liste") or ["euler_ancestral", "euler"]:
            self.sampler.addItem(s)
        self.sampler.setCurrentText(str(daten.get("sampler") or "euler_ancestral"))
        _zahlfeld(werte, "Sampler", None, 0, 0, 0, widget=self.sampler)
        self.zeitplan = QComboBox()
        for z in daten.get("zeitplan_liste") or ["simple", "beta"]:
            self.zeitplan.addItem(z)
        self.zeitplan.setCurrentText(str(daten.get("zeitplan") or "simple"))
        _zahlfeld(werte, "Zeitplan", None, 0, 0, 0, widget=self.zeitplan)
        lo, hi = b.get("shift", (0.5, 3.0))
        self.shift = _zahlfeld(werte, "Verschiebung", float(daten.get("shift") or 1.15), float(lo), float(hi), 0.05)
        lo, hi = b.get("schritte", (8, 16))
        self.schritte = _zahlfeld(werte, "Schritte", int(daten.get("schritte") or 14), int(lo), int(hi), 1)
        werte.addStretch(1)
        self.lay.addLayout(werte)

        knoepfe = QHBoxLayout()
        atelier = Knopf("Atelier öffnen", "🎨", klein=True)
        atelier.setToolTip("Das Krea-Atelier: alle Einstellungen, großes Bild, Galerie und A/B-Vergleich (/atelier)")
        atelier.clicked.connect(lambda: self.fenster.senden({"op": "atelier"}))
        knoepfe.addWidget(atelier)
        knoepfe.addStretch(1)
        standard = Knopf("Standard", "↺", klein=True)
        standard.setToolTip("Alles auf die Vorgabe zurück (CFG 1, kein Gegen-Prompt) – noch nicht gespeichert")
        standard.clicked.connect(self._standard)
        knoepfe.addWidget(standard)
        speichern = Knopf("Speichern", "💾", klein=True)
        speichern.clicked.connect(self._speichern)
        knoepfe.addWidget(speichern)
        self.lay.addLayout(knoepfe)

        self.warnung = label("", 10.5, "warn")
        self.warnung.setWordWrap(True)
        self.lay.addWidget(self.warnung)
        erklaerung = label(
            "CFG 1 malt wie bisher mit einem Durchlauf je Schritt – der Gegen-Prompt ruht. Ab 1,1 rechnet Krea gegen "
            "den Gegen-Prompt (dazu immer der feste Teil der Bildsperre): jeder Schritt dauert etwa doppelt so lange. "
            "Für Turbo-Modelle 1,3–1,8 probieren; höher wird es kontrastreich und hart. Das Gesicht kann sich dabei "
            "auch bei gleichem Seed ändern.\n"
            "Sampler: euler_ancestral gibt je Schritt etwas frisches Rauschen dazu (lebendiger), euler rechnet ruhig "
            "und gleichmäßig.\n"
            "Zeitplan: simple verteilt die Schritte gleichmäßig, beta legt mehr an den Anfang (Bildaufbau) und ans "
            "Ende (feine Einzelheiten).\n"
            "Verschiebung: höher legt mehr Gewicht auf den groben Bildaufbau, niedriger auf feine Einzelheiten.\n"
            "Detail-Satz: kommt ans Ende des Prompts. Gesicht und Augen daraus gelten nur bei Nahaufnahmen, Haut nicht bei Ganzkörper. Was schon im Prompt steht, fällt weg; passt er nicht mehr "
            "in die 512 Token von Krea, bleibt er weg und die Szene geht vor.", 10,
            "dim")
        erklaerung.setWordWrap(True)
        self.lay.addWidget(erklaerung)
        self._hinweis()
        self.lay.addStretch(1)

    def _hinweis(self) -> None:
        cfg, neg = self.cfg.value(), self.negativ.toPlainText().strip()
        if neg and cfg <= 1.0:
            text = "⚠ Der Gegen-Prompt wirkt erst ab CFG über 1."
        elif cfg > 1.0 and not neg:
            text = "Ohne eigenen Gegen-Prompt rechnet Krea nur gegen den festen Teil der Bildsperre."
        else:
            text = ""
        self.warnung.setText(text)
        self.warnung.setVisible(bool(text))

    def _standard(self) -> None:
        s = self.daten.get("standard") or {}
        self.negativ.setPlainText(str(s.get("negativ") or ""))
        self.cfg.setValue(float(s.get("cfg") or 1.0))
        self.sampler.setCurrentText(str(s.get("sampler") or "euler_ancestral"))
        self.zeitplan.setCurrentText(str(s.get("zeitplan") or "simple"))
        self.shift.setValue(float(s.get("shift") or 1.15))
        self.schritte.setValue(int(s.get("schritte") or 14))
        self.detail.setChecked(bool(s.get("detail", True)))
        self.detail_satz.setPlainText(str(s.get("detail_satz") or ""))

    def _speichern(self) -> None:
        self.fenster.senden({"op": "krea_setzen", "negativ": self.negativ.toPlainText(), "cfg": self.cfg.value(),
                             "sampler": self.sampler.currentText(), "zeitplan": self.zeitplan.currentText(),
                             "shift": self.shift.value(),
                             "schritte": self.schritte.value(), "detail": self.detail.isChecked(),
                             "detail_satz": self.detail_satz.toPlainText()})


class Kippschalter(QCheckBox):
    """An/Aus-Schalter: das Kästchen der Vorlage „Fusion“ ist auf dunklem Grund kaum zu sehen."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(44, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def hitButton(self, pos) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        an = self.isChecked()
        bahn = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        rand = QColor(FARBE["cyan"]) if self.hasFocus() or self.underMouse() else QColor(FARBE["lila" if an else "dim"])
        p.setPen(QPen(rand, 1.4))
        p.setBrush(QColor(FARBE["lila"]) if an else QColor(FARBE["flaeche_hell"]))
        p.drawRoundedRect(bahn, bahn.height() / 2, bahn.height() / 2)
        d = bahn.height() - 7
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("white") if an else QColor(FARBE["dim"]))
        p.drawEllipse(QRectF(bahn.right() - d - 3.5 if an else bahn.left() + 3.5, bahn.top() + 3.5, d, d))


class StempelVorschau(QFrame):
    """Live-Vorschau des Bildstempels: ganzes Beispielbild und der Stempel in Originalgröße. Die Sitzung malt sie aus
    den Werten der Seite, auch den noch nicht gespeicherten; bei schnellen Änderungen zählt nur die letzte."""
    WARTEN_MS = 120

    def __init__(self, fenster: "ControlFenster", f: dict, werte, form: str = ""):
        super().__init__()
        self.fenster, self.werte, self.nr = fenster, werte, 0
        self.setObjectName("feld")
        self.setStyleSheet(_stil_rahmen("feld", 12))
        self.uhr = QTimer(self)
        self.uhr.setSingleShot(True)
        self.uhr.setInterval(self.WARTEN_MS)
        self.uhr.timeout.connect(self.holen)
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 10, 14, 12)
        kopf = QHBoxLayout()
        kopf.addWidget(label(str(f.get("titel") or ""), 10.5, "text", fett=True), 1)
        self.form = _wahlliste([{"text": str(t), "zusatz": str(w)} for w, t in f.get("optionen") or []])
        self.form.setAccessibleName("Bildformat der Vorschau")
        self.form.setCurrentIndex(max(0, self.form.findData(form)))
        self.form.currentIndexChanged.connect(self.anstossen)
        kopf.addWidget(self.form)
        v.addLayout(kopf)
        v.addWidget(label(str(f.get("hilfe") or ""), 9.5, "dim"))
        reihe = QHBoxLayout()
        reihe.setSpacing(16)
        self.ganz, self.nah = QLabel(), QLabel()
        self.ganz.setMinimumHeight(300)                       # die Felder darunter springen beim Formatwechsel nicht
        reihe.addWidget(self.ganz, 0, Qt.AlignmentFlag.AlignTop)
        rechts = QVBoxLayout()
        self.titel = label("", 9.5, "dim")
        rechts.addWidget(self.titel)
        rechts.addSpacing(6)
        rechts.addWidget(label("Stempel in Originalgröße", 9.5, "dim"))
        rechts.addWidget(self.nah)
        rechts.addStretch(1)
        reihe.addLayout(rechts, 1)
        v.addLayout(reihe)

    def anstossen(self, *_args) -> None:
        self.uhr.start()

    def holen(self) -> None:
        self.nr += 1
        self.fenster.senden({"op": "stempel_vorschau", "nr": self.nr, "werte": self.werte(),
                             "form": str(self.form.currentData() or "")})

    def zeigen(self, ev: dict) -> None:
        if ev.get("nr") != self.nr:                           # überholt
            return
        if ev.get("fehler"):
            self.titel.setText(f"⚠ {ev['fehler']}")
            return
        self.titel.setText(f"Ganzes Bild, verkleinert: {ev.get('titel') or ''}")
        for feld, schluessel in ((self.ganz, "ganz"), (self.nah, "nah")):
            bild = QPixmap()
            if bild.loadFromData(QByteArray.fromBase64(str(ev.get(schluessel) or "").encode("ascii"))):
                feld.setPixmap(bild)


class EinstellSeite(_Seite):
    """Einstellungsseite aus kontrollzentrum.einstell_seiten(): Abschnitte mit Schaltern und Zahlenfeldern, je Feld
    ein Config-Schlüssel. Geänderte Felder tragen einen Punkt; „↺“ setzt ein Feld auf die Vorgabe."""

    def __init__(self, fenster: "ControlFenster", kennung: str, titel: str):
        super().__init__()
        self.fenster = fenster
        self.kennung = kennung
        self.daten: dict = {}
        self.felder: dict[str, tuple[dict, QWidget]] = {}
        self.vorschau: StempelVorschau | None = None
        self.lay.addWidget(label(titel, 20, "text", fett=True))
        self.lay.addWidget(label("wird geladen …", 11, "dim"))

    def setzen(self, daten: dict) -> None:
        self.daten = daten
        self.felder = {}
        self._form = str(self.vorschau.form.currentData() or "") if self.vorschau is not None else ""
        self.vorschau = None
        self.leeren()
        gruppe = self.fenster.gruppe_von.get(self.kennung, "")
        self.lay.addWidget(label("  ›  ".join(x for x in ("Controllcenter", gruppe) if x), 9, "blass", umbruch=False))
        self.lay.addWidget(label(str(daten.get("titel") or ""), 20, "text", fett=True))
        if daten.get("satz"):
            self.lay.addWidget(label(str(daten["satz"]), 10.5, "dim"))
        for abschnitt in daten.get("abschnitte") or []:
            self.lay.addSpacing(8)
            self.lay.addWidget(label(str(abschnitt.get("titel") or ""), 12, "text", fett=True))
            for f in abschnitt.get("felder") or []:
                self.lay.addWidget(self._zeile(f))
        if any(not f.get("sofort") for f, _feld in self.felder.values()) or not self.felder:
            knoepfe = QHBoxLayout()
            knoepfe.addStretch(1)
            speichern = Knopf("Speichern", "💾", klein=True)
            speichern.clicked.connect(self._speichern)
            knoepfe.addWidget(speichern)
            self.lay.addLayout(knoepfe)
        self.lay.addStretch(1)
        if self.vorschau is not None:
            for _f, feld in self.felder.values():
                signal = (feld.textChanged if isinstance(feld, QLineEdit) else feld.currentIndexChanged
                          if isinstance(feld, QComboBox) else feld.valueChanged if isinstance(feld, QSlider) else None)
                if signal is not None:
                    signal.connect(self.vorschau.anstossen)
            self.vorschau.holen()

    def _zeile(self, f: dict) -> QWidget:
        if f.get("art") == "vorschau":
            self.vorschau = StempelVorschau(self.fenster, f, self.werte, self._form)
            return self.vorschau
        rahmen = QFrame()
        rahmen.setObjectName("feld")
        rahmen.setStyleSheet(f"QFrame#feld {{ background: {FARBE['flaeche']}; border: 1px solid {FARBE['rand']}; "
                             "border-radius: 12px; }")
        h = QHBoxLayout(rahmen)
        h.setContentsMargins(14, 10, 14, 10)
        texte = QVBoxLayout()
        texte.setSpacing(2)
        titel = str(f.get("titel") or "") + ("  •" if f.get("geaendert") and not f.get("sofort") else "")
        texte.addWidget(label(titel, 10.5, "text", fett=True))
        if f.get("art") == "info" and f.get("wert"):
            texte.addWidget(label(str(f["wert"]), 18 if f.get("gross") else 10.5, "cyan", fett=bool(f.get("gross"))))
        if f.get("hilfe"):
            texte.addWidget(label(str(f["hilfe"]), 9.5, "dim"))
        h.addLayout(texte, 1)
        art = f.get("art")
        if art == "info":
            return rahmen
        if art == "knopf":
            k = Knopf(str(f.get("vorgabe") or "Los"), "", klein=True)
            k.akzent = True
            k.clicked.connect(lambda _=False, s=str(f["schluessel"]): self.fenster.senden(
                {"op": "einstell_knopf", "id": self.kennung, "knopf": s}))
            h.addWidget(k)
            return rahmen
        if art == "schalter":
            feld = Kippschalter()
            feld.setAccessibleName(str(f.get("titel") or ""))
            feld.setChecked(bool(f.get("wert")))
        elif art == "text":
            feld = QLineEdit(str(f.get("wert") or ""))
            feld.setMaxLength(int(f.get("hi") or 200))
            feld.setPlaceholderText(str(f.get("vorgabe") or ""))
            feld.setAccessibleName(str(f.get("titel") or ""))
            feld.setFont(schrift(10.5))
            feld.setMinimumWidth(380)
            feld.setStyleSheet(_feld_stil())
        elif art == "auswahl":
            feld = _wahlliste([{"text": str(t), "zusatz": str(w)} for w, t in f.get("optionen") or []])
            feld.setAccessibleName(str(f.get("titel") or ""))
            feld.setCurrentIndex(max(0, feld.findData(str(f.get("wert") or ""))))
        elif art == "regler":
            feld = QSlider(Qt.Orientation.Horizontal)
            feld.setRange(int(f.get("lo") or 0), int(f.get("hi") or 100))
            feld.setSingleStep(int(f.get("schritt") or 1))
            feld.setPageStep(int(f.get("schritt") or 1) * 4)
            feld.setAccessibleName(str(f.get("titel") or ""))
            feld.setFixedWidth(240)
            stand = label("", 10.5, "text", umbruch=False)
            stand.setMinimumWidth(52)
            feld.valueChanged.connect(lambda n, e=str(f.get("einheit") or ""): stand.setText(f"{n} {e}".strip()))
            feld.setValue(int(f["wert"] if f.get("wert") is not None else f.get("vorgabe") or 0))
            stand.setText(f"{feld.value()} {f.get('einheit') or ''}".strip())
            h.addWidget(stand)
        else:
            komma = art == "komma"
            feld = QDoubleSpinBox() if komma else QSpinBox()
            lo, hi = f.get("lo") or 0, f.get("hi") or 0
            if f.get("vorgabe") is None:                      # unter dem kleinsten Wert: „Vorgabe“
                lo = lo - (f.get("schritt") or 1)
                feld.setSpecialValueText("Vorgabe")
            feld.setRange(float(lo) if komma else int(lo), float(hi) if komma else int(hi))
            feld.setSingleStep(float(f.get("schritt") or 1) if komma else int(f.get("schritt") or 1))
            if komma:
                feld.setDecimals(2)
            if f.get("einheit"):
                feld.setSuffix(f" {f['einheit']}")
            wert = f.get("wert") if f.get("wert") is not None else f.get("vorgabe")
            feld.setValue((float(wert) if komma else int(wert)) if wert is not None else feld.minimum())
            feld.setFont(schrift(10.5))
            feld.setMinimumWidth(130)
            feld.setStyleSheet(_feld_stil())
        h.addWidget(feld)
        self.felder[str(f["schluessel"])] = (f, feld)
        if f.get("sofort"):                                   # gilt beim Klick, ohne Speichern
            feld.toggled.connect(lambda an, s=str(f["schluessel"]): self.fenster.senden(
                {"op": "einstellung_setzen", "id": self.kennung, "werte": {s: an}}))
            return rahmen
        zurueck = Knopf("", "↺", klein=True)
        zurueck.setToolTip("Auf die Vorgabe zurück (noch nicht gespeichert)")
        zurueck.clicked.connect(lambda _=False, f=f, w=feld: self._vorgabe(f, w))
        h.addWidget(zurueck)
        return rahmen

    @staticmethod
    def _vorgabe(f: dict, feld: QWidget) -> None:
        if isinstance(feld, QCheckBox):
            feld.setChecked(bool(f.get("vorgabe")))
        elif isinstance(feld, QLineEdit):
            feld.setText(str(f.get("vorgabe") or ""))
        elif isinstance(feld, QComboBox):
            feld.setCurrentIndex(max(0, feld.findData(str(f.get("vorgabe") or ""))))
        elif f.get("vorgabe") is None:
            feld.setValue(feld.minimum())
        else:
            feld.setValue(f["vorgabe"])

    def werte(self) -> dict:
        raus = {}
        for schluessel, (f, feld) in self.felder.items():
            if isinstance(feld, QCheckBox):
                raus[schluessel] = feld.isChecked()
            elif isinstance(feld, QLineEdit):
                raus[schluessel] = feld.text().strip() or None
            elif isinstance(feld, QComboBox):
                raus[schluessel] = feld.currentData()
            elif f.get("vorgabe") is None and feld.value() == feld.minimum():
                raus[schluessel] = None
            else:
                raus[schluessel] = feld.value()
        return raus

    def _speichern(self) -> None:
        self.fenster.senden({"op": "einstellung_setzen", "id": self.kennung, "werte": self.werte()})


def _mb(n: int) -> str:
    return f"{n / 2**20:.0f} MB" if n < 2**30 else f"{n / 2**30:.1f} GB"


def _basismodell_hinweis() -> QLabel:
    """Hinweis zum Basismodell – überall, wo es ums Herunterladen von Modellen und LoRAs geht."""
    import bildordner
    w = label("⚠️  " + bildordner.HINWEIS, 10.5, "warn")
    w.setWordWrap(True)
    return w


class PasstSeite(_Seite):
    """🧬 Was passt?: unterstützte Bildmodelle mit Varianten, Dateiformaten, LoRA-Arten und ihrem Ordner. Alle
    Angaben kommen aus den Motoren (tools/bildpass.py)."""

    def __init__(self, fenster: "ControlFenster"):
        super().__init__()
        self.fenster = fenster
        self.lay.addWidget(label("🧬 Was passt?", 20, "text", fett=True))
        self.lay.addWidget(label("wird geladen …", 11, "dim"))

    def setzen(self, daten: dict) -> None:
        self.leeren()
        kopf = QHBoxLayout()
        kopf.addWidget(label("🧬 Was passt?", 20, "text", fett=True))
        kopf.addStretch(1)
        alle = Knopf("Alle Ordner öffnen", "📂", klein=True)
        alle.clicked.connect(lambda: self.fenster.senden({"op": "bild_ordner"}))
        kopf.addWidget(alle)
        self.lay.addLayout(kopf)
        self._zeile("Diese Bildmodelle kann NemiCLI selbst rechnen. Vor dem Herunterladen hier nachsehen.", "dim")
        self.lay.addWidget(_basismodell_hinweis())
        for f in daten.get("familien") or []:
            self.lay.addWidget(self._karte(f))
        self.lay.addWidget(label("Läuft nicht", 14, "text", fett=True))
        for titel, grund in daten.get("ohne_motor") or []:
            self._zeile(f"❌  {titel}: {grund}", "text")
        self._zeile(f"❌  LoRA-Arten: {daten.get('lora_abgelehnt', '')}", "text")
        self._zeile("Was hier nicht steht, ist nicht bestätigt.", "dim")
        if daten.get("verschoben"):
            self.lay.addWidget(label("Zuletzt einsortiert", 14, "text", fett=True))
            self._zeile("\n".join(daten["verschoben"]), "dim")
        self.lay.addStretch(1)

    def _zeile(self, text: str, farbe_: str, ziel=None) -> None:
        w = label(text, 10.5, farbe_)
        w.setWordWrap(True)
        w.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        (ziel or self.lay).addWidget(w)

    def _karte(self, f: dict) -> QFrame:
        karte = QFrame()
        karte.setObjectName("passtkarte")
        karte.setStyleSheet(_stil_rahmen("passtkarte"))
        v = QVBoxLayout(karte)
        v.setContentsMargins(16, 12, 12, 12)
        v.setSpacing(4)
        kopf = QHBoxLayout()
        kopf.addWidget(label(f"✅  {f['titel']}", 13, "text", fett=True))
        kopf.addStretch(1)
        k = Knopf("Ordner", "📂", klein=True)
        k.clicked.connect(lambda _=False, i=f["id"]: self.fenster.senden({"op": "bild_ordner", "familie": i}))
        kopf.addWidget(k)
        v.addLayout(kopf)
        for titel, wert in (("Varianten", f["varianten"]), ("Aufbau", f["aufbau"]), ("Dateien", f["formate"]),
                            ("Dazu", " · ".join(f["zubehoer"])), ("LoRAs", f["loras"]),
                            ("Ordner", f"{f['ordner']}/  ·  LoRAs in {f['ordner']}/{f['lora_ordner']}/")):
            self._zeile(f"{titel}:  {wert}", "text" if titel == "Varianten" else "dim", v)
        for text in f["unklar"]:
            self._zeile(f"⚠️  {text}", "warn", v)
        return karte


class LoraSeite(_Seite):
    """🧩 LoRAs aus der Ablage (beim Modell, z. B. Krea2/krea2lora/): je Datei eine Karte mit Bauart, Prüfsumme,
    Trainings-Tags und der Freigabe – Stärke, Slider (negative Stärke) und Auslösewörter. Freigeben kann nur der
    Nutzer hier; die Bildsperre prüft Name, Auslösewörter und Tags vorher."""

    def __init__(self, fenster: "ControlFenster"):
        super().__init__()
        self.fenster = fenster
        self.daten: dict = {}
        self.civitai: dict[str, dict] = {}             # SHA-256 -> Antwort von Civitai (bleibt beim Neuzeichnen)
        self._civitai_platz: dict[str, QVBoxLayout] = {}
        self._ausloeser_feld: dict[str, QLineEdit] = {}
        self.lay.addWidget(label("🧩 LoRAs", 20, "text", fett=True))
        self.lay.addWidget(label("wird geladen … (neue Dateien bekommen erst ihre Prüfsumme)", 11, "dim"))

    def setzen(self, daten: dict) -> None:
        self.daten = daten
        self._civitai_platz, self._ausloeser_feld = {}, {}
        self.leeren()
        kopf = QHBoxLayout()
        kopf.addWidget(label("🧩 LoRAs", 20, "text", fett=True))
        kopf.addStretch(1)
        neu = Knopf("Neu einlesen", "↻", klein=True)
        neu.clicked.connect(lambda: self.fenster.senden({"op": "loras"}))
        kopf.addWidget(neu)
        ordner = Knopf("Ablage öffnen", "📂", klein=True)
        ordner.clicked.connect(lambda: self.fenster.senden({"op": "lora_ordner", "bauart": ""}))
        kopf.addWidget(ordner)
        self.lay.addLayout(kopf)
        bauarten = daten.get("bauarten") or {}
        malt = set(daten.get("malt") or [])
        info = label(f"Ablage: {daten.get('wurzel', '')}\nJede Modellfamilie hat ihren LoRA-Ordner direkt beim Modell. "
                     "Im Prompt: <lora:name:0.8>. Klassische LoRAs, LoCon (SD), LyCORIS LoHa und LoKr. "
                     "Tempo-LoRAs (Lightning, Turbo …) bekommen eigene Schritte und CFG.", 10.5, "dim")
        info.setWordWrap(True)
        info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lay.addWidget(info)
        self.lay.addWidget(_basismodell_hinweis())
        eintraege = daten.get("eintraege") or []
        if not eintraege:
            leer = label("Noch keine LoRA in der Ablage. Lege eine .safetensors in den LoRA-Ordner beim Modell (z. B. "
                         "Krea2/krea2lora/) und klick „Neu einlesen“. Vergleich vorher die SHA-256 mit der Seite, von der sie "
                         "stammt.", 10.5, "text")
            leer.setWordWrap(True)
            self.lay.addWidget(leer)
        for bauart, titel in bauarten.items():
            liste = [e for e in eintraege if e.get("bauart") == bauart]
            if not liste:
                continue
            zeile = QHBoxLayout()
            zeile.addWidget(label(f"{titel}  ·  {bauart}lora/" + ("" if bauart in malt else "  (Motor kommt noch)"),
                                  12, "text", fett=True))
            zeile.addStretch(1)
            k = Knopf("Ordner", "📂", klein=True)
            k.clicked.connect(lambda _=False, b=bauart: self.fenster.senden({"op": "lora_ordner", "bauart": b}))
            zeile.addWidget(k)
            self.lay.addLayout(zeile)
            for e in liste:
                self.lay.addWidget(self._karte(e))
        self.lay.addStretch(1)

    def _karte(self, e: dict) -> QFrame:
        lo, hi = self.daten.get("slider_staerke" if e.get("slider") else "staerke") or (0.0, 2.0)
        karte = QFrame()
        karte.setObjectName("lorakarte")
        rand = "ok" if e.get("freigegeben") else ("fehler" if e.get("gesperrt") else "rand")
        karte.setStyleSheet(_stil_rahmen("lorakarte", 14) + f" QFrame#lorakarte {{ border-left: 4px solid "
                                                            f"{FARBE[rand]}; }}")
        v = QVBoxLayout(karte)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(6)
        oben = QHBoxLayout()
        oben.addWidget(label(e.get("name", ""), 13, "text", fett=True, umbruch=False))
        stand = (("✅ freigegeben · " + ("🤖 auch für die KI" if e.get("ki") else "🙋 nur für dich"))
                 if e.get("freigegeben") else
                 "🔒 gesperrt" if e.get("gesperrt") else "⏸ nicht freigegeben")
        art = e.get("typ") if e.get("art") == "lora" and e.get("typ") else (e.get("art") or "?")
        oben.addWidget(label(f"{stand}  ·  {_mb(int(e.get('groesse') or 0))}  ·  {art}", 10, "dim", umbruch=False))
        oben.addStretch(1)
        v.addLayout(oben)
        sha = label(f"SHA-256: {e.get('sha') or '–'}", 9, "blass")
        sha.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        sha.setToolTip("Mit der Seite vergleichen, von der die Datei stammt – erst dann freigeben.")
        v.addWidget(sha)
        for text, farbe_ in ((e.get("warnung"), "warn"), (e.get("gesperrt") and f"🔒 Bildsperre: {e['gesperrt']}",
                                                           "fehler")):
            if text:
                w = label(text, 10, farbe_)
                w.setWordWrap(True)
                v.addWidget(w)
        if e.get("tags"):
            t = label("Trainings-Tags: " + ", ".join(e["tags"]), 9.5, "dim")
            t.setWordWrap(True)
            v.addWidget(t)
        werte = QHBoxLayout()
        staerke = _zahlfeld(werte, "Stärke", float(e.get("staerke") or 0.8), float(lo), float(hi), 0.05)
        slider = QCheckBox("Slider (negative Stärke erlaubt, nur durch dich)")
        slider.setChecked(bool(e.get("slider")))
        slider.setFont(schrift(10))
        slider.setStyleSheet(f"QCheckBox {{ color: {FARBE['text']}; }}")
        slider_lo = float((self.daten.get("slider_staerke") or (-4.0, 4.0))[0])
        slider.toggled.connect(lambda an, s=staerke: s.setMinimum(slider_lo if an else 0.0))
        ausloeser = QLineEdit(str(e.get("ausloeser") or ""))
        ausloeser.setPlaceholderText("Auslösewörter (von der Seite der LoRA) – kommen von selbst in den Prompt")
        _zahlfeld(werte, "Auslösewörter", None, 0, 0, 0, widget=ausloeser)
        ausloeser.setMinimumWidth(320)
        self._ausloeser_feld[str(e.get("sha") or "")] = ausloeser
        werte.addWidget(slider)
        werte.addStretch(1)
        v.addLayout(werte)
        tempo_zeile = QHBoxLayout()
        s_hi = int((self.daten.get("tempo_schritte") or (1, 80))[1])
        c_lo, c_hi = self.daten.get("tempo_cfg") or (1.0, 20.0)
        schritte = _zahlfeld(tempo_zeile, "⚡ Schritte (0 = wie eingestellt)", int(e.get("schritte") or 0), 0, s_hi, 1)
        cfg = _zahlfeld(tempo_zeile, "⚡ CFG (0 = wie eingestellt)", float(e.get("cfg") or 0), 0.0, float(c_hi), 0.1)
        hinweis = label(f"Für Tempo-LoRAs (Lightning, Turbo, Hyper …): z. B. 4–8 Schritte, CFG {c_lo:g}. Gilt, "
                        "wenn die LoRA im Bild ist.", 9.5, "blass")
        hinweis.setWordWrap(True)
        tempo_zeile.addWidget(hinweis, 1)
        v.addLayout(tempo_zeile)
        knoepfe = QHBoxLayout()
        ki = QCheckBox("🤖 KI darf sie nutzen")
        ki.setChecked(bool(e.get("ki")) if e.get("freigegeben") else True)
        ki.setFont(schrift(10.5))
        ki.setStyleSheet(f"QCheckBox {{ color: {FARBE['text']}; }}")
        ki.setToolTip("Angehakt: die KIs sehen die LoRA und dürfen sie mit <lora:…> nutzen. Leer: nur du (/bild, "
                      "Atelier).")
        felder = (staerke, slider, ausloeser, ki, schritte, cfg)
        if e.get("freigegeben"):                     # bei einer freigegebenen gilt der Haken sofort
            ki.toggled.connect(lambda _an: self._setzen(e, True, *felder))
        knoepfe.addWidget(ki)
        knoepfe.addStretch(1)
        if e.get("sha"):
            pruef = Knopf("Bei Civitai prüfen", "🔍", klein=True)
            pruef.setToolTip("Fragt civitai.com nur mit der SHA-256 dieser Datei: Welche Modellversion ist das, "
                             "welches Grundmodell, sind die Scans sauber? Ohne Konto, ohne weitere Daten.")
            pruef.clicked.connect(lambda _=False, s=e["sha"]: self._civitai_fragen(s))
            knoepfe.addWidget(pruef)
        erkannt = e.get("erkannt") or []
        darf = (not e.get("gesperrt") and e.get("art") == "lora" and bool(e.get("sha"))
                and (not erkannt or e.get("bauart") in erkannt))
        if e.get("freigegeben"):
            speichern = Knopf("Speichern", "💾", klein=True)
            speichern.clicked.connect(lambda: self._setzen(e, True, *felder))
            knoepfe.addWidget(speichern)
            weg = Knopf("Freigabe entziehen", "⏸", klein=True)
            weg.clicked.connect(lambda: self._setzen(e, False, *felder))
            knoepfe.addWidget(weg)
        else:
            frei = Knopf("Freigeben", "✅", klein=True)
            frei.akzent = darf
            frei.setEnabled(darf)
            frei.setToolTip("Erst die SHA-256 mit der Quelle vergleichen." if darf else
                            "Geht nicht: gesperrt, falscher Ordner, Bauart nicht unterstützt oder ohne Prüfsumme.")
            frei.clicked.connect(lambda: self._setzen(e, True, *felder))
            knoepfe.addWidget(frei)
        v.addLayout(knoepfe)
        platz = QVBoxLayout()
        platz.setSpacing(2)
        v.addLayout(platz)
        if e.get("sha"):
            self._civitai_platz[e["sha"]] = platz
            if e["sha"] in self.civitai:
                self._civitai_zeigen(e["sha"], self.civitai[e["sha"]])
        return karte

    # -- Civitai -------------------------------------------------------------------------
    def _civitai_fragen(self, sha: str) -> None:
        self.civitai.pop(sha, None)
        self._civitai_zeigen(sha, {"laeuft": True})
        self.fenster.senden({"op": "lora_civitai", "sha": sha})

    def civitai_antwort(self, ev: dict) -> None:
        sha, erg = str(ev.get("sha") or ""), ev.get("ergebnis")
        if isinstance(erg, dict):
            self.civitai[sha] = erg
            self._civitai_zeigen(sha, erg)

    def _civitai_zeigen(self, sha: str, erg: dict) -> None:
        """Antwort von Civitai unter der Karte – fremder Text, darum nur als reiner Text."""
        platz = self._civitai_platz.get(sha)
        if platz is None:
            return
        _layout_leeren(platz)

        def zeile(text: str, farbe_: str = "dim") -> None:
            w = label(text, 10, farbe_)
            w.setTextFormat(Qt.TextFormat.PlainText)
            w.setWordWrap(True)
            w.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            platz.addWidget(w)

        if erg.get("laeuft"):
            zeile("🔍 frage Civitai …", "blass")
            return
        if erg.get("fehler"):
            zeile(f"🔍 {erg['fehler']}", "warn")
            return
        if not erg.get("gefunden"):
            zeile("🔍 Civitai kennt diese Datei nicht (keine Modellversion mit dieser SHA-256). Das heißt nicht, "
                  "dass sie schlecht ist – aber prüfen lässt sie sich dort nicht.", "warn")
            return
        zeile(f"🔍 Civitai: {erg.get('modell') or '?'} · {erg.get('version') or '?'}", "text")
        zeile(f"Grundmodell: {erg.get('grundmodell') or '?'} · Art: {erg.get('art') or '?'} · Datei: "
              f"{erg.get('datei') or '?'} ({_mb(int(erg.get('groesse') or 0))})")
        zeile(f"Scans: Pickle {erg.get('pickle')} · Viren {erg.get('virus')}",
              "ok" if erg.get("virus", "").startswith("✅") else "warn")
        if erg.get("seite"):
            zeile(f"Seite: {erg['seite']}", "blass")
        woerter = [w for w in erg.get("ausloeser") or [] if isinstance(w, str)]
        if woerter:
            reihe = QHBoxLayout()
            text = ", ".join(woerter)
            w = label(f"Auslösewörter laut Civitai: {text}", 10, "dim")
            w.setTextFormat(Qt.TextFormat.PlainText)
            w.setWordWrap(True)
            reihe.addWidget(w, 1)
            feld = self._ausloeser_feld.get(sha)
            if feld is not None:
                nehmen = Knopf("Übernehmen", "↩", klein=True)
                nehmen.setToolTip("Ins Feld „Auslösewörter“ – gespeichert wird erst mit Freigeben/Speichern.")
                nehmen.clicked.connect(lambda _=False, f=feld, t=text: f.setText(t[:200]))
                reihe.addWidget(nehmen)
            platz.addLayout(reihe)

    def _setzen(self, e: dict, an: bool, staerke, slider, ausloeser, ki, schritte=None, cfg=None) -> None:
        if an and not e.get("freigegeben"):
            wer = "Danach dürfen sie auch die KIs mit <lora:…> benutzen." if ki.isChecked() else \
                "Danach darfst nur du sie benutzen (die KIs nicht)."
            frage = (f"LoRA „{e.get('name')}“ freigeben?\n\nSHA-256:\n{e.get('sha')}\n\nStimmt sie mit der Seite "
                     f"überein, von der du die Datei hast? {wer}")
            if not rueckfrage.fragen(self, "LoRA freigeben", frage, "Freigeben"):
                return
        self.fenster.senden({"op": "lora_setzen", "pfad": e.get("pfad"), "an": an, "staerke": staerke.value(),
                             "slider": slider.isChecked(), "ausloeser": ausloeser.text(), "ki": ki.isChecked(),
                             "sha": e.get("sha") or "", "schritte": schritte.value() if schritte else 0,
                             "cfg": cfg.value() if cfg else 0})


class SdSeite(_Seite):
    """🟫 Stable Diffusion: festgenagelter Gegen-Prompt, CFG und Schritte, Stil-Vorlagen (aus einer styles.csv von
    Forge/A1111) zum Anschalten und was der Lerner aus den Bildurteilen je Modell behalten hat."""

    def __init__(self, fenster: "ControlFenster"):
        super().__init__()
        self.fenster = fenster
        self.filter = ""
        self.daten: dict = {}
        self.lay.addWidget(label("🟫 Stable Diffusion", 20, "text", fett=True))
        self.lay.addWidget(label("wird geladen …", 11, "dim"))

    def setzen(self, daten: dict) -> None:
        self.daten = daten
        self.leeren()
        self.lay.addWidget(label("🟫 Stable Diffusion", 20, "text", fett=True))
        modelle = daten.get("modelle") or []
        if modelle:
            namen = " · ".join(f"{m['name']} ({'SDXL' if m.get('art') == 'sdxl' else 'SD 1.5'})" for m in modelle)
            stand = (f"✅ malt gerade mit {daten['gewaehlt']}" if daten.get("aktiv")
                     else "– gerade ist ein anderer Bild-Motor gewählt (/bildmodel)")
            info = label(f"Gefunden: {namen}\n{stand}", 10.5, "dim")
        else:
            info = label("Noch kein Stable-Diffusion-Checkpoint im Bildordner (KI-Modelle/KI-Bild/BildgenKI/<Name>/).",
                         10.5, "warn")
        info.setWordWrap(True)
        self.lay.addWidget(info)

        self.lay.addWidget(label("🚫 Gegen-Prompt (gilt für jedes Bild)", 12, "text", fett=True))
        self.negativ = QPlainTextEdit(str(daten.get("negativ") or ""))
        self.negativ.setPlaceholderText("z. B. blurry, low quality, extra fingers, watermark, text")
        self.negativ.setFixedHeight(110)
        self.negativ.setFont(schrift(10.5))
        self.negativ.setStyleSheet(_feld_stil())
        self.lay.addWidget(self.negativ)

        werte = QHBoxLayout()
        self.cfg_xl = self._zahl(werte, "CFG SDXL", float(daten.get("cfg_sdxl") or 5.0), 1.0, 20.0, 0.5)
        self.cfg_15 = self._zahl(werte, "CFG SD 1.5", float(daten.get("cfg_sd15") or 7.0), 1.0, 20.0, 0.5)
        self.schritte = self._zahl(werte, f"Schritte (0 = {daten.get('schritte_vorgabe', 28)})",
                                   int(daten.get("schritte") or 0), 0, 80, 1)
        werte.addStretch(1)
        speichern = Knopf("Speichern", "💾", klein=True)
        speichern.clicked.connect(self._speichern)
        werte.addWidget(speichern)
        self.lay.addLayout(werte)

        vorlagen = daten.get("vorlagen") or []
        an = [v for v in vorlagen if v.get("an")]
        kopf = QHBoxLayout()
        kopf.addWidget(label(f"🎨 Stil-Vorlagen ({len(an)} von {len(vorlagen)} an)", 12, "text", fett=True, umbruch=False))
        kopf.addStretch(1)
        holen = Knopf("Aus Forge/A1111 übernehmen", "📥", klein=True)
        holen.setToolTip("Eine styles.csv wählen (Spalten name, prompt, negative_prompt)")
        holen.clicked.connect(self._einlesen)
        kopf.addWidget(holen)
        self.lay.addLayout(kopf)
        if vorlagen:
            hinweis = label("Eingeschaltete Vorlagen kommen bei jedem Bild dazu: ihr Prompt-Teil hinter deinen Prompt "
                            "(oder an die Stelle von {prompt}), ihr Gegen-Prompt hinter den festgenagelten.", 10, "dim")
            hinweis.setWordWrap(True)
            self.lay.addWidget(hinweis)
            self.suche = QLineEdit(self.filter)
            self.suche.setPlaceholderText("🔍 Vorlage suchen …")
            self.suche.setFont(schrift(10.5))
            self.suche.setStyleSheet(_feld_stil())
            self.suche.textChanged.connect(self._suchen)
            self.lay.addWidget(self.suche)
            self.liste = QVBoxLayout()
            self.liste.setSpacing(4)
            self.lay.addLayout(self.liste)
            self._liste_fuellen()
        else:
            self.lay.addWidget(label("Noch keine Vorlagen – mit 📥 eine styles.csv übernehmen.", 10.5, "dim"))

        self.lay.addWidget(label("🧠 Gelernt aus deinen 👍/👎", 12, "text", fett=True))
        gelernt = daten.get("gelernt") or {}
        if not gelernt:
            leer = label("Noch nichts – bewerte Bilder (👍/👎 oder der KI sagen, was gefällt). Ab drei Urteilen je "
                         "Baustein merkt sich NemiCLI, was bei welchem Modell gute Bilder bringt.", 10, "dim")
            leer.setWordWrap(True)
            self.lay.addWidget(leer)
        for name, g in gelernt.items():
            zeile = label(f"{name}\n✅ bewährt: {', '.join(g.get('gut') or []) or '–'}\n"
                          f"❌ eher schlecht: {', '.join(g.get('schlecht') or []) or '–'}", 10, "text")
            zeile.setWordWrap(True)
            self.lay.addWidget(zeile)
        self.lay.addStretch(1)

    def _zahl(self, lay, titel: str, wert, lo, hi, schritt):
        return _zahlfeld(lay, titel, wert, lo, hi, schritt)

    def _liste_fuellen(self) -> None:
        _layout_leeren(self.liste)
        such = self.filter.lower()
        treffer = [v for v in self.daten.get("vorlagen") or []
                   if not such or such in v["name"].lower() or such in str(v.get("prompt") or "").lower()]
        treffer.sort(key=lambda v: not v.get("an"))
        for v in treffer[:SD_VORLAGEN_ZEIGEN]:
            box = QCheckBox(v["name"])
            box.setChecked(bool(v.get("an")))
            box.setFont(schrift(10.5))
            tipp = "\n".join(x for x in (f"+ {v['prompt']}" if v.get("prompt") else "",
                                         f"− {v['negativ']}" if v.get("negativ") else "") if x)
            box.setToolTip(tipp[:800])
            box.setStyleSheet(f"QCheckBox {{ color: {FARBE['text']}; }}")
            box.toggled.connect(lambda an, n=v["name"]: self.fenster.senden({"op": "sd_vorlage", "name": n, "an": an}))
            self.liste.addWidget(box)
        if len(treffer) > SD_VORLAGEN_ZEIGEN:
            self.liste.addWidget(label(f"… und {len(treffer) - SD_VORLAGEN_ZEIGEN} weitere – Suche eingrenzen.", 9.5,
                                       "blass"))

    def _suchen(self, text: str) -> None:
        self.filter = text
        self._liste_fuellen()

    def _speichern(self) -> None:
        self.fenster.senden({"op": "sd_setzen", "negativ": self.negativ.toPlainText(), "cfg_sdxl": self.cfg_xl.value(),
                             "cfg_sd15": self.cfg_15.value(), "schritte": self.schritte.value()})

    def _einlesen(self) -> None:
        pfad, _ = QFileDialog.getOpenFileName(self, "styles.csv übernehmen", "", "Stil-Vorlagen (*.csv)")
        if pfad:
            self.fenster.senden({"op": "sd_vorlagen_einlesen", "pfad": pfad})


# ---------------------------------------------------------------------------
# Das Fenster
# ---------------------------------------------------------------------------

def _gb(n: int) -> str:
    return f"{n / 1e9:.2f} GB" if n >= 1e8 else f"{n / 1e6:.1f} MB" if n >= 1e5 else f"{n / 1e3:.0f} KB"


def _balken() -> QProgressBar:
    b = QProgressBar()
    b.setRange(0, 1000)
    b.setTextVisible(False)
    b.setFixedHeight(14)
    b.setStyleSheet(f"QProgressBar {{ background: {FARBE['flaeche']}; border: 1px solid {FARBE['rand']}; "
                    f"border-radius: 7px; }} QProgressBar::chunk {{ border-radius: 6px; background: "
                    f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {FARBE['lila']}, stop:1 {FARBE['cyan']}); }}")
    return b


class HubSeite(_Seite):
    """⬇️ Hugging Face: Verbindung erst nach dem OK, suchen, Dateien wählen, laden mit Balken – alles geprüft."""

    def __init__(self, fenster: "ControlFenster"):
        super().__init__()
        self.fenster = fenster
        self.zustand = {"offen": False, "mit_schluessel": False, "hat_schluessel": False, "laeuft": False}
        self.repo, self.art, self.ziel = "", "", ""
        self.haken: dict[str, QCheckBox] = {}
        self.groessen: dict[str, int] = {}
        self._takt = (0.0, 0)
        self.lay.addWidget(label("⬇️ Hugging Face", 20, "text", fett=True))
        self.lay.addWidget(label("Modelle suchen und laden. Die Verbindung öffnet sich erst nach deinem OK und "
                                 "schließt sich mit diesem Fenster. Jede Datei wird vor dem Ablegen geprüft.", 11, "dim"))
        self.lay.addWidget(_basismodell_hinweis())
        karte = QFrame()
        karte.setObjectName("hubstatus")
        karte.setStyleSheet(_stil_rahmen("hubstatus"))
        kh = QHBoxLayout(karte)
        kh.setContentsMargins(16, 10, 12, 10)
        self.status = label("🔒 Verbindung geschlossen", 11, "text", fett=True, umbruch=False)
        kh.addWidget(self.status, 1)
        self.k_frei = Knopf("Öffnen – nur freie Modelle", "🔓", klein=True)
        self.k_frei.clicked.connect(lambda: self._oeffnen(False))
        self.k_schluessel = Knopf("Mit meinem Schlüssel", "🔑", klein=True)
        self.k_schluessel.clicked.connect(lambda: self._oeffnen(True))
        self.k_zu = Knopf("Schließen", "🔒", klein=True)
        self.k_zu.clicked.connect(lambda: self.fenster.senden({"op": "hub_schliessen"}))
        for k in (self.k_frei, self.k_schluessel, self.k_zu):
            kh.addWidget(k)
        self.lay.addWidget(karte)
        self.schluessel_hinweis = label("Für Modelle mit Bedingungen: deinen Schlüssel als HF_TOKEN im 🔐 Tresor "
                                        "eintragen und den Bedingungen auf huggingface.co zustimmen.", 9.5, "blass")
        self.lay.addWidget(self.schluessel_hinweis)

        self.suchbereich = QWidget()
        sh = QHBoxLayout(self.suchbereich)
        sh.setContentsMargins(0, 6, 0, 0)
        self.suche = QLineEdit()
        self.suche.setFont(schrift(10.5))
        self.suche.setPlaceholderText("Modell suchen, z. B. „Qwen3“ oder „Krea“ …")
        self.suche.setStyleSheet(_feld_stil())
        self.suche.returnPressed.connect(self._suchen)
        self.art_box = QComboBox()
        self.art_box.setFont(schrift(10.5))
        self.art_box.addItem("🔎 Alle", "")
        self.art_box.setStyleSheet(_feld_stil())
        k = Knopf("Suchen", "🔍")
        k.akzent = True
        k.clicked.connect(self._suchen)
        sh.addWidget(self.suche, 1)
        sh.addWidget(self.art_box)
        sh.addWidget(k)
        self.lay.addWidget(self.suchbereich)
        self.meldung = label("", 10, "dim")
        self.lay.addWidget(self.meldung)

        self.treffer_w = QWidget()
        self.treffer_lay = QGridLayout(self.treffer_w)
        self.treffer_lay.setContentsMargins(0, 0, 0, 0)
        self.treffer_lay.setSpacing(10)
        self.lay.addWidget(self.treffer_w)

        self.dateien_w = QFrame()
        self.dateien_w.setObjectName("hubdateien")
        self.dateien_w.setStyleSheet(_stil_rahmen("hubdateien"))
        self.dateien_lay = QVBoxLayout(self.dateien_w)
        self.dateien_lay.setContentsMargins(18, 14, 18, 14)
        self.dateien_w.hide()
        self.lay.addWidget(self.dateien_w)

        self.lade_w = QFrame()
        self.lade_w.setObjectName("hublade")
        self.lade_w.setStyleSheet(_stil_rahmen("hublade", hell=True))
        lv = QVBoxLayout(self.lade_w)
        lv.setContentsMargins(18, 14, 18, 14)
        lv.setSpacing(6)
        self.datei_text = label("", 10, "text", umbruch=False)
        self.balken_datei = _balken()
        self.gesamt_text = label("", 10, "dim", umbruch=False)
        self.balken_gesamt = _balken()
        zeile = QHBoxLayout()
        zeile.addWidget(self.gesamt_text, 1)
        self.k_stopp = Knopf("Anhalten (ESC)", "⏹", klein=True)
        self.k_stopp.clicked.connect(lambda: self.fenster.senden({"op": "hub_stopp"}))
        zeile.addWidget(self.k_stopp)
        for w in (self.datei_text, self.balken_datei):
            lv.addWidget(w)
        lv.addLayout(zeile)
        lv.addWidget(self.balken_gesamt)
        self.lade_w.hide()
        self.lay.addWidget(self.lade_w)
        self.fertig_w = QWidget()
        fh = QHBoxLayout(self.fertig_w)
        fh.setContentsMargins(0, 0, 0, 0)
        self.fertig_text = label("", 10.5, "text")
        fh.addWidget(self.fertig_text, 1)
        self.k_modell = Knopf("Als Modell wählen", "✅", klein=True)
        self.k_modell.akzent = True
        self.k_modell.clicked.connect(self._als_modell)
        self.k_ordner = Knopf("Ordner öffnen", "📂", klein=True)
        self.k_ordner.clicked.connect(lambda: self.fenster.senden({"op": "ordner", "pfad": self.ziel}))
        fh.addWidget(self.k_modell)
        fh.addWidget(self.k_ordner)
        self.fertig_w.hide()
        self.lay.addWidget(self.fertig_w)
        self.lay.addStretch(1)
        self.stand({})

    # -- Verbindung ------------------------------------------------------------------------------
    def _oeffnen(self, mit_schluessel: bool) -> None:
        if rueckfrage.fragen(self, "⬇️ Hugging Face", HUB_FRAGE, nein="Nein", vorgabe_ja=True):
            self.meldung.setText("⏳ verbinde …")
            self.fenster.senden({"op": "hub_oeffnen", "mit_schluessel": mit_schluessel})

    def stand(self, ev: dict) -> None:
        self.zustand.update({k: bool(ev.get(k)) for k in self.zustand if k in ev})
        if ev.get("arten") and self.art_box.count() == 1:
            for schluessel, text in ev["arten"]:
                self.art_box.addItem(text, schluessel)
        offen, mit = self.zustand["offen"], self.zustand["mit_schluessel"]
        self.status.setText("🟢 Verbunden – mit deinem Schlüssel" if mit else "🟢 Verbunden – freie Modelle"
                            if offen else "🔒 Verbindung geschlossen")
        self.k_frei.setVisible(not offen)
        self.k_schluessel.setVisible(not offen)
        self.k_schluessel.setEnabled(self.zustand["hat_schluessel"])
        self.k_schluessel.setToolTip("" if self.zustand["hat_schluessel"] else
                                     "Erst einen Schlüssel als HF_TOKEN im 🔐 Tresor eintragen")
        self.k_zu.setVisible(offen)
        self.schluessel_hinweis.setVisible(not self.zustand["hat_schluessel"])
        self.suchbereich.setEnabled(offen)
        self.k_stopp.setEnabled(self.zustand["laeuft"])
        if not offen:
            self.meldung.setText("Erst die Verbindung öffnen – dann suchen und laden.")
        elif self.meldung.text().startswith(("⏳ verbinde", "Erst die Verbindung")):
            self.meldung.setText("Was suchst du? Tipp einen Namen und wähle die Art.")

    # -- Suchen und Dateien ------------------------------------------------------------------------
    def _suchen(self) -> None:
        if not self.zustand["offen"]:
            return
        self.meldung.setText("🔍 sucht …")
        self.fenster.senden({"op": "hub_suchen", "text": self.suche.text().strip(),
                             "art": self.art_box.currentData() or ""})

    def treffer(self, liste: list[dict]) -> None:
        _layout_leeren(self.treffer_lay)
        self.meldung.setText(f"{len(liste)} Treffer – klick eins an, um seine Dateien zu sehen." if liste else
                             "Nichts gefunden – anderer Name oder eine andere Art?")
        for i, t in enumerate(liste):
            zeile = f"⬇ {t.get('downloads', 0):,} · ♥ {t.get('likes', 0)}".replace(",", ".")
            if t.get("gated"):
                zeile += " · 🔑 mit Bedingungen"
            k = _Kachel("🤗", str(t["id"]), zeile)
            k.geklickt.connect(lambda repo=str(t["id"]): self._dateien_holen(repo))
            self.treffer_lay.addWidget(k, i // 2, i % 2)

    def _dateien_holen(self, repo: str) -> None:
        self.repo, self.art = repo, self.art_box.currentData() or ""
        self.meldung.setText(f"📄 holt die Dateien von {repo} …")
        self.fenster.senden({"op": "hub_dateien", "repo": repo, "art": self.art})

    def dateien(self, ev: dict) -> None:
        _layout_leeren(self.dateien_lay)
        self.repo, self.art, self.ziel = str(ev.get("repo") or ""), str(ev.get("art") or ""), str(ev.get("ziel") or "")
        self.haken, self.groessen = {}, {}
        self.dateien_lay.addWidget(label(f"📄 {self.repo}", 13, "text", fett=True))
        lizenz = str(ev.get("lizenz") or "keine Angabe")
        zeile = f"📜 Lizenz: {lizenz}" + (f" – {ev['hinweis']}" if ev.get("hinweis") else "")
        self.dateien_lay.addWidget(label(zeile, 10, "dim"))
        if ev.get("gated") and not self.zustand["mit_schluessel"]:
            self.dateien_lay.addWidget(label("🔑 Dieses Modell hat Bedingungen – mit deinem Schlüssel öffnen, wenn du "
                                             "ihnen auf huggingface.co zugestimmt hast.", 10, "blass"))
        for e in ev.get("eintraege") or []:
            pfad = str(e.get("pfad") or "")
            text = f"{pfad}  ·  {_gb(int(e.get('groesse') or 0))}"
            if e.get("gesperrt"):
                text += f"  ·  {e['gesperrt']}"
            h = QCheckBox(text)
            h.setFont(schrift(10))
            h.setStyleSheet(f"QCheckBox {{ color: {FARBE['text' if not e.get('gesperrt') else 'blass']}; }}")
            h.setChecked(bool(e.get("vorgewaehlt")) and not e.get("gesperrt"))
            h.setEnabled(not e.get("gesperrt"))
            h.toggled.connect(lambda _an: self._summe())
            self.dateien_lay.addWidget(h)
            if not e.get("gesperrt"):
                self.haken[pfad] = h
                self.groessen[pfad] = int(e.get("groesse") or 0)
        unten = QHBoxLayout()
        self.summe = label("", 10, "dim")
        unten.addWidget(self.summe, 1)
        k = Knopf("Laden", "⬇️")
        k.akzent = True
        k.clicked.connect(self._laden)
        unten.addWidget(k)
        self.dateien_lay.addLayout(unten)
        self.dateien_lay.addWidget(label(f"Ziel: {self.ziel}", 9.5, "blass"))
        self.dateien_w.show()
        self.fertig_w.hide()
        self._summe()
        self.meldung.setText("Häkchen setzen, was du brauchst – vorgewählt ist eine passende Auswahl.")

    def _summe(self) -> None:
        wahl = [p for p, h in self.haken.items() if h.isChecked()]
        self.summe.setText(f"Ausgewählt: {len(wahl)} Datei(en) · {_gb(sum(self.groessen[p] for p in wahl))}")

    def _laden(self) -> None:
        wahl = [p for p, h in self.haken.items() if h.isChecked()]
        if not wahl:
            self.meldung.setText("Erst mindestens eine Datei anhaken.")
            return
        self._takt = (0.0, 0)
        self.balken_datei.setValue(0)
        self.balken_gesamt.setValue(0)
        self.datei_text.setText("⏳ startet …")
        self.gesamt_text.setText("")
        self.lade_w.show()
        self.fertig_w.hide()
        self.k_stopp.setEnabled(True)
        self.fenster.senden({"op": "hub_laden", "repo": self.repo, "art": self.art, "pfade": wahl})

    # -- Fortschritt -------------------------------------------------------------------------------
    def fortschritt(self, ev: dict) -> None:
        import time
        groesse, erledigt = max(1, int(ev.get("groesse") or 0)), int(ev.get("erledigt") or 0)
        gesamt = max(1, int(ev.get("gesamt") or 0))
        fertig = int(ev.get("davor") or 0) + (erledigt if ev.get("phase") == "lade" else 0)
        phase = {"lade": "lädt", "pruefe": "prüft Angefangenes", "warte": "wartet kurz (viele Anfragen)"}.get(
            str(ev.get("phase")), "")
        name = str(ev.get("pfad") or "").rsplit("/", 1)[-1]
        self.datei_text.setText(f"Datei {ev.get('nr')} von {ev.get('anzahl')} · {name} · {phase}")
        self.balken_datei.setValue(int(1000 * min(erledigt, groesse) / groesse))
        self.balken_gesamt.setValue(int(1000 * min(fertig, gesamt) / gesamt))
        jetzt = time.monotonic()
        t0, b0 = self._takt
        if not t0:
            self._takt = (jetzt, fertig)
            tempo = ""
        else:
            rate = (fertig - b0) / max(0.5, jetzt - t0)
            rest = (gesamt - fertig) / rate if rate > 0 else 0
            tempo = f" · {rate / 1e6:.1f} MB/s · noch ~{int(rest // 60)}:{int(rest % 60):02d} min" if rate > 0 else ""
        self.gesamt_text.setText(f"Gesamt {_gb(fertig)} von {_gb(gesamt)}{tempo}")

    def fertig(self, ev: dict) -> None:
        self.lade_w.hide()
        self.k_stopp.setEnabled(False)
        self.ziel = str(ev.get("ordner") or self.ziel)
        self.fertig_text.setText(f"✅ Fertig – {ev.get('anzahl')} Datei(en) geprüft und abgelegt.")
        self.k_modell.setVisible(self.art in HUB_ALS_MODELL)
        self.fertig_w.show()

    def fehler(self, text: str) -> None:
        self.lade_w.hide()
        self.meldung.setText(f"⚠ {text}")

    def _als_modell(self) -> None:
        befehl = HUB_ALS_MODELL.get(self.art)
        if befehl:
            self.fenster.ausfuehren(befehl, "")


THEMA_ZEICHEN = {"bilder": "🎨", "coding": "💻", "internet": "🌐", "gedaechtnis": "🧠", "stimme": "🗣",
                 "wache": "🛡", "nemicli": "🎛", "allgemein": "💬"}
MEDAILLEN = ("🥇", "🥈", "🥉")


class _WertGrafik(QWidget):
    """Ein Modell als Grafik: links der ➕/➖-Balken mit Quote, rechts der Punkte-Verlauf als Kurve."""

    def __init__(self, m: dict):
        super().__init__()
        self.m = m
        self.setMinimumHeight(64)

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        plus, minus = int(self.m.get("plus") or 0), int(self.m.get("minus") or 0)
        n = max(1, plus + minus)
        breite = int(w * 0.55)
        balken = QRectF(0, h / 2 - 9, breite, 18)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(FARBE["flaeche_hoch"]))
        p.drawRoundedRect(balken, 9, 9)
        gruen = QRectF(balken.x(), balken.y(), breite * plus / n, balken.height())
        p.setBrush(QColor(FARBE["ok"]))
        if plus:
            p.drawRoundedRect(gruen, 9, 9)
        if minus:
            p.setBrush(QColor(FARBE["fehler"]))
            p.drawRoundedRect(QRectF(gruen.right(), balken.y(), breite * minus / n, balken.height()), 9, 9)
        p.setPen(QColor(FARBE["text"]))
        p.setFont(schrift(9, True))
        p.drawText(balken.adjusted(10, 0, -10, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   f"➕ {plus}")
        p.drawText(balken.adjusted(10, 0, -10, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                   f"{minus} ➖")
        verlauf = [0] + [int(v) for v in self.m.get("verlauf") or []]
        kurve = QRectF(breite + 24, 6, w - breite - 30, h - 12)
        if kurve.width() < 30:
            return
        lo, hi = min(verlauf), max(verlauf)
        spanne = max(1, hi - lo)

        def punkt(i: int, v: int) -> QPoint:
            x = kurve.x() + kurve.width() * i / max(1, len(verlauf) - 1)
            return QPoint(int(x), int(kurve.bottom() - kurve.height() * (v - lo) / spanne))
        null = punkt(0, 0).y()
        p.setPen(QPen(QColor(FARBE["rand"]), 1, Qt.PenStyle.DashLine))
        p.drawLine(int(kurve.x()), null, int(kurve.right()), null)
        stift = QPen(QColor(FARBE["ok"] if verlauf[-1] >= 0 else FARBE["fehler"]), 2.4)
        p.setPen(stift)
        for i in range(1, len(verlauf)):
            p.drawLine(punkt(i - 1, verlauf[i - 1]), punkt(i, verlauf[i]))
        p.setBrush(QColor(FARBE["lila"]))
        p.setPen(Qt.PenStyle.NoPen)
        ende = punkt(len(verlauf) - 1, verlauf[-1])
        p.drawEllipse(ende, 4, 4)
        p.end()


class RanglisteSeite(_Seite):
    """🏆 Toplist-KI: die Modelle nach den Wertungen des Nutzers (/wächter) – mit Balken, Verlauf, Themen und
    Temperatur. Die Daten kommen nur hierher, nie zur KI des Controllcenters."""

    def __init__(self, fenster: "ControlFenster"):
        super().__init__()
        self.fenster = fenster
        self.lay.addWidget(label("🏆 Toplist-KI", 20, "text", fett=True))
        self.lay.addWidget(label("So kamen die Antworten der Modelle bei dir an. Werten tust du im Terminal mit "
                                 "/wächter + oder /wächter - (gern mit Grund). Die KI sieht nur ihr ➕ oder ➖, "
                                 "nie diese Seite.", 10.5, "dim"))
        zeile = QHBoxLayout()
        self.schalter = QCheckBox("🌡 Temperatur aus meinen Wertungen wählen (nur Cloud-Modelle)")
        self.schalter.setFont(schrift(10.5))
        self.schalter.setStyleSheet(f"QCheckBox {{ color: {FARBE['text']}; }}")
        self.schalter.toggled.connect(lambda an: self.fenster.senden({"op": "rangliste_temperatur", "an": an}))
        zeile.addWidget(self.schalter)
        zeile.addStretch(1)
        k = Knopf("Aktualisieren", "🔄", klein=True)
        k.clicked.connect(lambda: self.fenster.senden({"op": "rangliste"}))
        zeile.addWidget(k)
        self.lay.addLayout(zeile)
        self.erklaerung = label("", 9.5, "blass")
        self.lay.addWidget(self.erklaerung)
        self.anfang = self.lay.count()
        self.lay.addStretch(1)

    def setzen(self, ev: dict) -> None:
        self.schalter.blockSignals(True)
        self.schalter.setChecked(bool(ev.get("temperatur_an")))
        self.schalter.blockSignals(False)
        self.erklaerung.setText(
            "An: NemiCLI probiert je Modell die Stufen 0,3 · 0,5 · 0,7 · 0,9 und nimmt immer öfter die, die die meisten "
            "➕ bekommt. Aus: jedes Modell läuft mit der Vorgabe seines Anbieters.")
        self.leeren(self.anfang)
        liste = [m for m in ev.get("liste") or [] if isinstance(m, dict)]
        if not liste:
            self.lay.addWidget(label("Noch keine Wertungen. Nach einer Antwort im Terminal /wächter + oder "
                                     "/wächter - tippen – dann erscheint das Modell hier.", 11, "dim"))
        for i, m in enumerate(liste):
            self.lay.addWidget(self._karte(i, m))
        self.lay.addStretch(1)

    def _karte(self, i: int, m: dict) -> QFrame:
        karte = QFrame()
        karte.setObjectName("wertkarte")
        rand = FARBE["lila"] if i == 0 else FARBE["rand"]
        karte.setStyleSheet(f"QFrame#wertkarte {{ background: {FARBE['flaeche']}; border: 1px solid {rand}; "
                            f"border-radius: 16px; }}")
        v = QVBoxLayout(karte)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(6)
        kopf = QHBoxLayout()
        platz = label(MEDAILLEN[i] if i < len(MEDAILLEN) else f"{i + 1}.", 16, "text", fett=True, umbruch=False)
        kopf.addWidget(platz)
        kopf.addWidget(label(str(m.get("modell") or "?"), 12.5, "text", fett=True, umbruch=False))
        kopf.addStretch(1)
        punkte = int(m.get("punkte") or 0)
        kopf.addWidget(label(f"{punkte:+d} Punkte · {round(100 * float(m.get('quote') or 0))} % ➕", 11,
                             "ok" if punkte >= 0 else "fehler", fett=True, umbruch=False))
        v.addLayout(kopf)
        v.addWidget(_WertGrafik(m))
        themen = m.get("themen") if isinstance(m.get("themen"), dict) else {}
        teile = [f"{THEMA_ZEICHEN.get(t, '•')} {t} {p}➕ {mi}➖" for t, (p, mi) in
                 sorted(themen.items(), key=lambda x: -(x[1][0] + x[1][1]))[:6]]
        if teile:
            v.addWidget(label("Themen:  " + "   ·   ".join(teile), 9.5, "dim"))
        temp = m.get("beste_temperatur")
        v.addWidget(label(f"🌡 Am besten kam an: Temperatur {temp:.1f}" if temp is not None else
                          "🌡 Temperatur: noch zu wenig Wertungen mit eingeschaltetem Schalter", 9.5, "blass"))
        return karte


GESETZ_FARBE = {1: "lila", 2: "lila", 3: "warn", 4: "fehler", 5: "fehler"}    # Rand je Gewicht


class GesetzbuchSeite(_Seite):
    """⚖️ Gesetzbuch: Richtlinien für alle KIs. Eintragen, gewichten, ändern und streichen nur hier per Klick;
    die KI hilft beim Formulieren und schlägt vor – übernehmen tut der Nutzer."""

    def __init__(self, fenster: "ControlFenster"):
        super().__init__()
        self.fenster = fenster
        self.erinnern_ab = 3
        self.lay.addWidget(label("⚖️ Gesetzbuch", 20, "text", fett=True))
        self.lay.addWidget(label("Deine Richtlinien für alle KIs von NemiCLI. Sie stehen ganz oben in jeder Anleitung "
                                 "und gehen vor allem anderen. Die KIs können sie lesen, aber nicht ändern.", 10.5,
                                 "dim"))
        self.entwurf = QPlainTextEdit()
        self.entwurf.setPlaceholderText("Neues Gesetz – einfach so schreiben, wie es dir einfällt, z. B. "
                                        "„keine bilder von der seite von der person“")
        self.entwurf.setFixedHeight(84)
        self.entwurf.setFont(schrift(11))
        self.entwurf.setStyleSheet(_feld_stil())
        self.lay.addWidget(self.entwurf)
        zeile = QHBoxLayout()
        self.formulieren = Knopf("Klarer formulieren", "✨", klein=True)
        self.formulieren.setToolTip("Die KI macht aus deinem Entwurf ein klares Gesetz – du entscheidest danach")
        self.formulieren.clicked.connect(self._formulieren)
        eintragen = Knopf("Eintragen", "➕", klein=True)
        eintragen.clicked.connect(self._eintragen)
        zeile.addWidget(self.formulieren)
        zeile.addWidget(eintragen)
        zeile.addStretch(1)
        self.vorschlag_knopf = Knopf("Vorschläge holen", "🔍", klein=True)
        self.vorschlag_knopf.setToolTip("Die KI liest neutral deine letzten Gespräche und schlägt Gesetze vor")
        self.vorschlag_knopf.clicked.connect(self._vorschlaege)
        zeile.addWidget(self.vorschlag_knopf)
        self.lay.addLayout(zeile)
        self.status = label("", 10, "cyan")
        self.lay.addWidget(self.status)
        self.vorschlag_lay = QVBoxLayout()
        self.lay.addLayout(self.vorschlag_lay)
        self.gruppen_lay = QVBoxLayout()
        self.gruppen_lay.setSpacing(8)
        self.lay.addLayout(self.gruppen_lay)
        self.lay.addWidget(label("Gesetze", 13, "text", fett=True))
        self.hinweis_gewicht = label("", 9.5, "blass")
        self.lay.addWidget(self.hinweis_gewicht)
        self.gesetze_lay = QVBoxLayout()
        self.gesetze_lay.setSpacing(8)
        self.lay.addLayout(self.gesetze_lay)
        self.lay.addStretch(1)

    # -- Eingaben ---------------------------------------------------------------------------
    def _text(self) -> str:
        return " ".join(self.entwurf.toPlainText().split())

    def _formulieren(self) -> None:
        if not self._text():
            self.status.setText("Erst etwas hineinschreiben – dann formuliere ich es klarer.")
            return
        self.status.setText("✨ Die KI formuliert …")
        self.formulieren.setEnabled(False)
        self.fenster.senden({"op": "gesetz_ki", "art": "formulieren", "text": self._text()})

    def _eintragen(self) -> None:
        if not self._text():
            self.status.setText("Das Feld ist leer.")
            return
        self.fenster.senden({"op": "gesetz_aendern", "art": "neu", "text": self._text(), "gewicht": 1})
        self.entwurf.clear()
        self.status.setText("")

    def _vorschlaege(self) -> None:
        self.status.setText("🔍 Die KI liest deine letzten Gespräche …")
        self.vorschlag_knopf.setEnabled(False)
        self.fenster.senden({"op": "gesetz_ki", "art": "vorschlaege"})

    # -- Vom Hauptprogramm -------------------------------------------------------------------
    def formuliert(self, text: str) -> None:
        self.formulieren.setEnabled(True)
        if text:
            self.entwurf.setPlainText(text)
            self.status.setText("✨ So wäre es klar. Passt es? Dann „Eintragen“ – oder vorher noch ändern.")
        else:
            self.status.setText("Die KI hatte keinen Vorschlag – schreib es gern noch etwas anders.")

    def hinweis(self, text: str) -> None:
        self.formulieren.setEnabled(True)
        self.vorschlag_knopf.setEnabled(True)
        self.status.setText(text)

    def vorschlaege(self, liste: list) -> None:
        self.vorschlag_knopf.setEnabled(True)
        _layout_leeren(self.vorschlag_lay)
        eintraege = [v for v in liste if isinstance(v, dict) and v.get("gesetz")]
        self.status.setText(f"🔍 {len(eintraege)} Vorschläge – übernimm, was dir passt." if eintraege else
                            "🔍 Keine neuen Vorschläge gefunden.")
        for v in eintraege:
            karte = QFrame()
            karte.setObjectName("vorschlag")
            karte.setStyleSheet(f"QFrame#vorschlag {{ background: {FARBE['flaeche']}; border: 1px dashed "
                                f"{FARBE['cyan']}; border-radius: 12px; }}")
            h = QHBoxLayout(karte)
            h.setContentsMargins(14, 8, 10, 8)
            texte = QVBoxLayout()
            texte.addWidget(label(str(v["gesetz"]), 11, "text", fett=True))
            if v.get("grund"):
                texte.addWidget(label(str(v["grund"]), 9.5, "dim"))
            h.addLayout(texte, 1)
            ja = Knopf("Übernehmen", "✅", klein=True)
            ja.clicked.connect(lambda _=False, t=str(v["gesetz"]), k=karte: self._uebernehmen(t, k))
            nein = Knopf("", "✖", klein=True)
            nein.setToolTip("Verwerfen")
            nein.clicked.connect(lambda _=False, k=karte: k.deleteLater())
            h.addWidget(ja)
            h.addWidget(nein)
            self.vorschlag_lay.addWidget(karte)

    def _uebernehmen(self, text: str, karte: QFrame) -> None:
        self.fenster.senden({"op": "gesetz_aendern", "art": "neu", "text": text, "gewicht": 1})
        karte.deleteLater()

    def nutzer_aktiv(self) -> None:
        """Der Nutzer hat das Gesetzbuch selbst geöffnet: jetzt darf die KI ähnliche Gesetze suchen."""
        self.fenster.senden({"op": "gesetz_vergleichen"})

    def setzen(self, ev: dict) -> None:
        self.erinnern_ab = int(ev.get("erinnern_ab") or 3)
        self.hinweis_gewicht.setText(f"− und + ändern das Gewicht (⚡ 1 bis 5). NemiCLI erinnert die KI bei jeder "
                                     f"Nachricht an alle Gesetze, die schwersten zuerst – ab {'⚡' * self.erinnern_ab} "
                                     "als ABSOLUT.")
        gruppen = [g for g in ev.get("gruppen") or [] if isinstance(g, dict) and g.get("ids")]
        self._gruppen_zeigen(gruppen, ev.get("zurueck") or [], bool(ev.get("vergleicht")))
        marke = {int(i): str(g.get("buchstabe") or "") for g in gruppen for i in g["ids"]}
        _layout_leeren(self.gesetze_lay)
        gesetze = [g for g in ev.get("liste") or [] if isinstance(g, dict)]
        if not gesetze:
            self.gesetze_lay.addWidget(label("Noch keine Gesetze. Schreib oben eins – oder lass dir Vorschläge "
                                             "holen.", 10.5, "dim"))
        for g in gesetze:
            self.gesetze_lay.addWidget(self._tag(g, marke.get(int(g.get("id") or 0), "")))

    def _gruppen_zeigen(self, gruppen: list[dict], zurueck: list, vergleicht: bool) -> None:
        """Grün markierte Gruppen ähnlicher Gesetze mit Grund, Vorschlag und der Frage ans Zusammenführen."""
        _layout_leeren(self.gruppen_lay)
        if vergleicht:
            self.gruppen_lay.addWidget(label("🔍 Die KI vergleicht deine Gesetze …", 10.5, "cyan"))
        for g in gruppen:
            karte = QFrame()
            karte.setObjectName("aehnlich")
            karte.setStyleSheet(f"QFrame#aehnlich {{ background: {FARBE['flaeche']}; border: 2px solid "
                                f"{FARBE['ok']}; border-radius: 12px; }}")
            v = QVBoxLayout(karte)
            v.setContentsMargins(14, 10, 12, 10)
            nummern = [str(n) for n in g.get("nummern") or []]
            liste_text = " und ".join([", ".join(nummern[:-1]), nummern[-1]]) if len(nummern) > 2 else " und ".join(nummern)
            v.addWidget(label(f"🟢 {g.get('buchstabe', '')} · Gesetz {liste_text} meinen fast dasselbe", 11.5, "ok",
                              fett=True))
            if g.get("grund"):
                v.addWidget(label(str(g["grund"]), 10.5, "text"))
            v.addWidget(label(f"Zusammen wäre es: {g.get('vorschlag', '')}  {'⚡' * int(g.get('gewicht') or 1)}", 10.5,
                              "dim"))
            v.addWidget(label("Soll ich sie zu einem Gesetz machen?", 10.5, "text", fett=True))
            h = QHBoxLayout()
            ja = Knopf("Ja, zusammenführen", "✅", klein=True)
            ja.clicked.connect(lambda _=False, i=int(g["id"]): self.fenster.senden(
                {"op": "gesetz_fusion", "gruppe": i, "ja": True}))
            nein = Knopf("Nein, getrennt lassen", "✖", klein=True)
            nein.clicked.connect(lambda _=False, i=int(g["id"]): self.fenster.senden(
                {"op": "gesetz_fusion", "gruppe": i, "ja": False}))
            h.addWidget(ja)
            h.addWidget(nein)
            h.addStretch(1)
            v.addLayout(h)
            self.gruppen_lay.addWidget(karte)
        if zurueck:
            h = QHBoxLayout()
            zur = Knopf("Letzte Zusammenführung zurückholen", "↩️", klein=True)
            zur.setToolTip("Holt zurück:\n" + "\n".join(f"• {t}" for t in zurueck))
            zur.clicked.connect(lambda: self.fenster.senden({"op": "gesetz_zurueck"}))
            h.addWidget(zur)
            h.addStretch(1)
            self.gruppen_lay.addLayout(h)

    def _tag(self, g: dict, gruppe: str = "") -> QFrame:
        gewicht = max(1, min(5, int(g.get("gewicht") or 1)))
        tag = QFrame()
        tag.setObjectName("gesetz")
        rand = FARBE["ok"] if gruppe else FARBE[GESETZ_FARBE[gewicht]]       # grün: ähnelt anderen Gesetzen
        breite = max(2, 1 + gewicht // 2) if gruppe else 1 + gewicht // 2
        tag.setStyleSheet(f"QFrame#gesetz {{ background: {FARBE['flaeche']}; border: {breite}px "
                          f"{'dashed' if gruppe else 'solid'} {rand}; border-radius: 14px; }}")
        h = QHBoxLayout(tag)
        h.setContentsMargins(14, 8, 10, 8)
        h.setSpacing(6)
        nr = label(f"{g.get('nr', '')}.", 12, "text", fett=True, umbruch=False)
        nr.setMinimumWidth(30)
        h.addWidget(nr)
        if gruppe:
            h.addWidget(label(f"🟢 {gruppe}", 10.5, "ok", fett=True, umbruch=False))
        text = label(f"⚖️ {g.get('text', '')}", 11, "text", fett=gewicht >= 2)
        text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        h.addWidget(text, 1)
        h.addWidget(label("⚡" * gewicht, 11, GESETZ_FARBE[gewicht], umbruch=False))
        nr = int(g.get("id") or 0)
        for zeichen, tipp, schritt in (("−", "Leichter", -1), ("+", "Schwerer – wenn es nicht eingehalten wird", 1)):
            k = Knopf("", zeichen, klein=True)
            k.setToolTip(tipp)
            k.setEnabled(1 <= gewicht + schritt <= 5)
            k.clicked.connect(lambda _=False, s=schritt: self.fenster.senden(
                {"op": "gesetz_aendern", "art": "gewicht", "id": nr, "schritt": s}))
            h.addWidget(k)
        bearbeiten = Knopf("", "✏️", klein=True)
        bearbeiten.setToolTip("Ändern")
        bearbeiten.clicked.connect(lambda: self._bearbeiten(nr, str(g.get("text") or "")))
        weg = Knopf("", "🗑", klein=True)
        weg.setToolTip("Streichen")
        weg.clicked.connect(lambda: self._streichen(nr, str(g.get("text") or "")))
        h.addWidget(bearbeiten)
        h.addWidget(weg)
        return tag

    def _bearbeiten(self, nr: int, alt: str) -> None:
        neu, ok = QInputDialog.getText(self, "Gesetz ändern", "Gesetz:", text=alt)
        if ok and " ".join(neu.split()) and neu.strip() != alt:
            self.fenster.senden({"op": "gesetz_aendern", "art": "text", "id": nr, "text": neu})

    def _streichen(self, nr: int, text: str) -> None:
        if rueckfrage.fragen(self, "Gesetz streichen", f"Dieses Gesetz streichen?\n\n{text}", "Streichen"):
            self.fenster.senden({"op": "gesetz_aendern", "art": "loeschen", "id": nr})


# ---------------------------------------------------------------------------
# Bereiche: alle Befehle eines Themas als Karten (Schalter, Auswahl, Knöpfe direkt an der Zeile)
# ---------------------------------------------------------------------------

_EMOJI = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u2B06\u2B07\u2194-\u21AA\u231A-\u23FF]\uFE0F?")
SEGMENT_MAX = 4                        # bis zu so vielen kurzen Optionen als Segment, sonst Auswahlliste
SEGMENT_ZEICHEN = 14


def karten_kopf(e: dict, zeichen_vorgabe: str = "⌘") -> tuple[str, str, str]:
    """(Zeichen, Titel, Beschreibung) aus dem Kurztext „Aussehen ✨: Farben · Emojis …“. `_titel` (Text des
    Verweises im Sammelbefehl, z. B. „🎨 Farben (Theme)“) geht vor."""
    kurz = str(e.get("kurz") or "").strip()
    titel, _, rest = kurz.partition(":")
    if not rest.strip():
        titel, rest = "", kurz
    zeichen = next(iter(_EMOJI.findall(kurz)), "")
    if e.get("_titel"):
        verweis = str(e["_titel"])
        zeichen = next(iter(_EMOJI.findall(verweis)), "") or zeichen
        titel = verweis
    titel = _EMOJI.sub("", titel).strip(" ·-") or str(e.get("name") or "").lstrip("/").capitalize()
    return zeichen or zeichen_vorgabe, titel, rest.strip()


def eintraege_ordnen(e: dict) -> dict:
    """Die Einträge eines Befehls nach Bedienung: schalter (An/Aus), optionen (eine Auswahl mit ✔️ am aktiven),
    aktionen (Knöpfe), eingaben (mit Frage), links (führen zu einem anderen Befehl)."""
    auswahl = [a for a in e.get("auswahl") or [] if isinstance(a, dict)]
    links = [a for a in auswahl if a.get("ziel")]
    schalter, rest = schalter_teilen([a for a in auswahl if not a.get("ziel")])
    eingaben = [a for a in rest if "{}" in str(a.get("zusatz") or "")]
    uebrig = [a for a in rest if "{}" not in str(a.get("zusatz") or "")]
    mit_marke = [a for a in uebrig if str(a.get("text") or "").rstrip().endswith(SCHALTER_AN)]
    optionen = [a for a in uebrig if a.get("zusatz")] if mit_marke else []
    aktionen = [a for a in uebrig if a not in optionen]
    return {"schalter": schalter, "optionen": optionen, "aktionen": aktionen, "eingaben": eingaben, "links": links}


def option_text(a: dict) -> str:
    return str(a.get("text") or "").rstrip().removesuffix(SCHALTER_AN).strip()


class _Kipp(QWidget):
    """Kippschalter (lila → cyan = an). Ein Klick meldet sich über `umschalten`."""
    umschalten = Signal()

    def __init__(self, an: bool):
        super().__init__()
        self.an = an
        self.setFixedSize(46, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(1, 1, self.width() - 2, self.height() - 2)
        p.setPen(Qt.PenStyle.NoPen if self.an else QPen(QColor(FARBE["blass"]), 1.2))
        p.setBrush(design.verlauf_farbe(r, "lila", "cyan") if self.an else QColor(FARBE["flaeche_hell"]))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = r.height() - 8
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(FARBE["grund"] if self.an else FARBE["blass"]))
        p.drawEllipse(QRectF(r.right() - d - 4 if self.an else r.left() + 4, r.top() + 4, d, d))

    def mouseReleaseEvent(self, e):  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.umschalten.emit()


class _Segment(QFrame):
    """Wenige kurze Optionen nebeneinander; die aktive ist gefüllt."""
    gewaehlt = Signal(str)

    def __init__(self, optionen: list[dict]):
        super().__init__()
        self.setObjectName("segment")
        self.setStyleSheet(f"QFrame#segment {{ background: {FARBE['grund']}; border: 1px solid {FARBE['rand']}; "
                           "border-radius: 10px; }")
        h = QHBoxLayout(self)
        h.setContentsMargins(3, 3, 3, 3)
        h.setSpacing(2)
        self.knoepfe = []
        for a in optionen:
            k = Knopf(option_text(a), klein=True, mitte=True)
            k.aktiv = str(a.get("text") or "").rstrip().endswith(SCHALTER_AN)
            k.clicked.connect(lambda _=False, z=str(a.get("zusatz") or ""): self.gewaehlt.emit(z))
            h.addWidget(k)
            self.knoepfe.append(k)


def _wahlliste(optionen: list[dict]) -> QComboBox:
    box = QComboBox()
    box.setFont(schrift(10))
    box.setStyleSheet(f"QComboBox {{ background: {FARBE['flaeche_hell']}; color: {FARBE['text']}; border: 1px solid "
                      f"{FARBE['rand']}; border-radius: 8px; padding: 4px 10px; }} QComboBox QAbstractItemView "
                      f"{{ background: {FARBE['flaeche']}; color: {FARBE['text']}; selection-background-color: "
                      f"{FARBE['flaeche_hoch']}; }}")
    for a in optionen:
        box.addItem(option_text(a), str(a.get("zusatz") or ""))
        if str(a.get("text") or "").rstrip().endswith(SCHALTER_AN):
            box.setCurrentIndex(box.count() - 1)
    breit = max((box.fontMetrics().horizontalAdvance(box.itemText(i)) for i in range(box.count())), default=100)
    box.setMinimumWidth(min(340, max(140, breit + 50)))
    return box


class FlussLayout(QLayout):
    """Reiht Widgets nebeneinander und bricht um, wenn die Breite nicht reicht."""

    def __init__(self, parent=None, abstand: int = 6):
        super().__init__(parent)
        self._teile = []
        self._abstand = abstand
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):  # noqa: N802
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


class Karte(QFrame):
    """Ein Befehl als Karte: Zeichen, Titel, Befehlsname, ein Satz – rechts die Bedienung. Ein Klick auf den Kopf
    klappt die Einzelheiten auf (weitere Schalter und Knöpfe, eigene Eingabe, Hilfe, Favorit, Ergebnis)."""

    def __init__(self, seite: "BereichSeite", e: dict):
        super().__init__()
        self.seite, self.fenster = seite, seite.fenster
        self.offen = False
        self.zusatz = None
        self.setObjectName("karte")
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(16, 10, 14, 10)
        self.v.setSpacing(8)
        self.ergebnis_text, self.ergebnis_farbe = "", "rand"
        self.aktualisieren(e)

    @property
    def name(self) -> str:
        return str(self.e.get("name") or "")

    def _stil(self, leuchten: bool = False) -> None:
        rand = FARBE["lila"] if leuchten else FARBE["rand"]
        self.setStyleSheet(f"QFrame#karte {{ background: {FARBE['flaeche']}; border: 1px solid {rand}; "
                           "border-radius: 12px; }")

    def aufleuchten(self) -> None:
        self._stil(True)
        QTimer.singleShot(2200, lambda: self._stil(False) if self.isVisible() else None)

    def aktualisieren(self, e: dict) -> None:
        self.e = e
        _layout_leeren(self.v)
        self._stil()
        self.teile = t = eintraege_ordnen(e)
        zeichen, titel, text = karten_kopf(e, self.seite.zeichen)
        kopf = QHBoxLayout()
        kopf.setSpacing(14)
        z = label(zeichen, 15, "text", umbruch=False)
        z.setFixedWidth(28)
        kopf.addWidget(z)
        tv = QVBoxLayout()
        tv.setSpacing(1)
        zeile = QHBoxLayout()
        zeile.setSpacing(8)
        zeile.addWidget(label(titel, 10.5, "text", fett=True, umbruch=False))
        chip = label(self.name, 8.5, "blass", umbruch=False)
        f = QFont(chip.font())
        f.setFamilies(["Cascadia Mono", "Consolas"])
        chip.setFont(f)
        chip.setStyleSheet(f"background: {FARBE['grund']}; border: 1px solid {FARBE['rand']}; border-radius: 6px; "
                           "padding: 1px 6px;")
        zeile.addWidget(chip)
        if e.get("gesperrt"):
            zeile.addWidget(label("🔒 nur du", 8.5, "warn", umbruch=False))
        if e.get("favorit"):
            zeile.addWidget(label("⭐", 9, "text", umbruch=False))
        zeile.addStretch(1)
        tv.addLayout(zeile)
        if text:
            tv.addWidget(label(text, 9, "dim"))
        kopf.addLayout(tv, 1)
        self.bedienung_kopf = ""
        nur_stand = all(not a.get("zusatz") for a in t["aktionen"])
        if self.name in NUR_TERMINAL:
            kopf.addWidget(label("⌨ nur im Terminal", 9, "blass", umbruch=False))
        elif len(t["schalter"]) == 1 and not (t["optionen"] or t["eingaben"] or t["links"]) and nur_stand:
            text_s, an = schalter_text(str(t["schalter"][0].get("text") or ""))
            kopf.addWidget(label("An" if an else "Aus", 9.5, "text" if an else "blass", umbruch=False))
            kipp = _Kipp(an)
            kipp.setToolTip(text_s)
            kipp.umschalten.connect(lambda a=t["schalter"][0]: self._los(str(a.get("zusatz") or "")))
            kopf.addWidget(kipp)
            self.bedienung_kopf = "schalter"
        elif t["optionen"] and not t["schalter"]:
            kopf.addWidget(self._optionen_bedienung(t["optionen"]))
            self.bedienung_kopf = "optionen"
        elif not e.get("auswahl"):
            k = Knopf("Ausführen", "▶", klein=True)
            k.clicked.connect(lambda: self._los(""))
            kopf.addWidget(k)
            self.bedienung_kopf = "knopf"
        self.mehr = label("⌃" if self.offen else "⌄", 12, "dim", umbruch=False)
        self.mehr.setToolTip("Einzelheiten")
        kopf.addWidget(self.mehr)
        self.v.addLayout(kopf)
        self.koerper = QWidget()
        self.kv = QVBoxLayout(self.koerper)
        self.kv.setContentsMargins(42, 2, 0, 2)
        self.kv.setSpacing(8)
        self._koerper_bauen()
        self.koerper.setVisible(self.offen)
        self.v.addWidget(self.koerper)

    def _optionen_bedienung(self, optionen: list[dict]) -> QWidget:
        if len(optionen) <= SEGMENT_MAX and all(len(option_text(a)) <= SEGMENT_ZEICHEN for a in optionen):
            seg = _Segment(optionen)
            seg.gewaehlt.connect(self._los)
            return seg
        box = _wahlliste(optionen)
        box.activated.connect(lambda i, b=box: self._los(str(b.itemData(i) or "")))
        return box

    def _koerper_bauen(self) -> None:
        t, e = self.teile, self.e
        if self.bedienung_kopf != "schalter":
            for a in t["schalter"]:
                text_s, an = schalter_text(str(a.get("text") or ""))
                zeile = QHBoxLayout()
                zeile.addWidget(label(text_s, 10, "text"), 1)
                zeile.addWidget(label("An" if an else "Aus", 9, "text" if an else "blass", umbruch=False))
                kipp = _Kipp(an)
                kipp.umschalten.connect(lambda a=a: self._los(str(a.get("zusatz") or "")))
                zeile.addWidget(kipp)
                self.kv.addLayout(zeile)
        if t["optionen"] and self.bedienung_kopf != "optionen":
            zeile = QHBoxLayout()
            zeile.addWidget(label("Auswahl", 10, "text"), 1)
            zeile.addWidget(self._optionen_bedienung(t["optionen"]))
            self.kv.addLayout(zeile)
        if t["aktionen"] or t["links"]:
            fluss = QWidget()
            fl = FlussLayout(fluss)
            for a in t["aktionen"]:
                k = Knopf(str(a.get("text") or "").strip() or "Stand zeigen", klein=True)
                k.setToolTip(f"{self.name} {a.get('zusatz', '')}".strip())
                k.clicked.connect(lambda _=False, z=str(a.get("zusatz") or ""): self._los(z))
                fl.addWidget(k)
            for a in t["links"]:
                k = Knopf(f"{str(a.get('text') or '').strip()}  ›", klein=True)
                k.setToolTip(f"Zu {a['ziel']}")
                k.clicked.connect(lambda _=False, ziel=str(a["ziel"]): self.fenster.waehlen_id(f"befehl:{ziel}"))
                fl.addWidget(k)
            self.kv.addWidget(fluss)
        for a in t["eingaben"]:
            zeile = QHBoxLayout()
            feld = QLineEdit()
            feld.setFont(schrift(10))
            feld.setPlaceholderText(str(a.get("frage") or a.get("text") or "Angabe"))
            feld.setStyleSheet(_feld_stil())
            zeile.addWidget(label(str(a.get("text") or "").strip(), 10, "text", umbruch=False))
            zeile.addWidget(feld, 1)
            k = Knopf("", "▶", klein=True, mitte=True)
            senden = (lambda _=False, a=a, f=feld: self._mit_angabe(a, f))
            k.clicked.connect(senden)
            feld.returnPressed.connect(senden)
            zeile.addWidget(k)
            self.kv.addLayout(zeile)
        if self.name not in NUR_TERMINAL and e.get("aufruf", self.name) != self.name:
            zeile = QHBoxLayout()
            self.zusatz = QLineEdit()
            self.zusatz.setFont(schrift(10))
            self.zusatz.setPlaceholderText(f"Selbst eingeben – {e.get('aufruf', '')}")
            self.zusatz.setStyleSheet(_feld_stil())
            self.zusatz.returnPressed.connect(lambda: self._los(self.zusatz.text().strip()))
            zeile.addWidget(self.zusatz, 1)
            k = Knopf("Ausführen", "▶", klein=True)
            k.clicked.connect(lambda: self._los(self.zusatz.text().strip()))
            zeile.addWidget(k)
            self.kv.addLayout(zeile)
        if e.get("lang"):
            hilfe = label(str(e["lang"]), 9, "dim")
            hilfe.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.kv.addWidget(hilfe)
        fuss = QHBoxLayout()
        fav = Knopf("Favorit entfernen" if e.get("favorit") else "Als Favorit ins Terminal",
                    "★" if e.get("favorit") else "⭐", klein=True)
        fav.clicked.connect(lambda: self.fenster.senden({"op": "favorit", "befehl": self.name,
                                                         "an": not e.get("favorit")}))
        fuss.addWidget(fav)
        frag = Knopf("Frag die KI dazu", "💬", klein=True)
        frag.clicked.connect(lambda: self.fenster.erste_frage(
            f"Erkläre mir {self.name} einfach: wofür ist das, und was bewirken die Knöpfe?", f"💬 {self.name}"))
        fuss.addWidget(frag)
        fuss.addStretch(1)
        self.kv.addLayout(fuss)
        self.ergebnis = label(self.ergebnis_text, 9.5, "text")
        self.ergebnis.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._ergebnis_stil()
        self.ergebnis.setVisible(bool(self.ergebnis_text))
        self.kv.addWidget(self.ergebnis)

    def _ergebnis_stil(self) -> None:
        f = QFont(self.ergebnis.font())
        f.setFamilies(["Cascadia Mono", "Consolas"])
        self.ergebnis.setFont(f)
        self.ergebnis.setStyleSheet(f"color: {FARBE['text']}; background: {FARBE['grund']}; border: 1px solid "
                                    f"{FARBE['rand']}; border-left: 3px solid {FARBE[self.ergebnis_farbe]}; "
                                    "border-radius: 8px; padding: 8px 10px;")

    def _mit_angabe(self, a: dict, feld: QLineEdit) -> None:
        wert = " ".join(feld.text().split())
        if wert:
            self._los(str(a.get("zusatz") or "").replace("{}", wert))

    def _los(self, zusatz: str) -> None:
        self.ergebnis_setzen(f"⏳ {self.name} {zusatz}".strip(), "lila")
        self.fenster.ausfuehren(self.name, zusatz)

    def ergebnis_setzen(self, text: str, farbe: str = "rand") -> None:
        self.ergebnis_text, self.ergebnis_farbe = text, farbe if farbe in FARBE else "rand"
        try:
            self.ergebnis.setText(text)
            self._ergebnis_stil()
            self.ergebnis.setVisible(bool(text))
        except RuntimeError:
            return
        if text and not self.offen:
            self.umklappen()

    def umklappen(self) -> None:
        self.offen = not self.offen
        self.koerper.setVisible(self.offen)
        self.mehr.setText("⌃" if self.offen else "⌄")

    def mouseReleaseEvent(self, e):  # noqa: N802
        kopf = self.v.itemAt(0)
        if e.button() == Qt.MouseButton.LeftButton and kopf is not None and \
                e.position().y() <= kopf.geometry().bottom() + 6:
            self.umklappen()
        super().mouseReleaseEvent(e)


def _hat_bedienung(e: dict) -> bool:
    t = eintraege_ordnen(e)
    return bool(t["schalter"] or t["optionen"] or t["eingaben"])


class BereichSeite(_Seite):
    """Ein Bereich (Thema, Häufig genutzt, Suche): Kopf mit Satz, dann die Befehle als Karten – ein Sammelbefehl
    als Abschnitt mit seinen Unterbefehlen, Einstellungen zuerst, reine Befehle im Raster dahinter."""

    def __init__(self, fenster: "ControlFenster"):
        super().__init__()
        self.fenster = fenster
        self.kennung = ""
        self.titel = self.satz = ""
        self.befehle: list[tuple[str, bool]] = []
        self.karten: dict[str, Karte] = {}
        self.fokus = ""
        self.zeichen = "⌘"
        self.spruenge: list[tuple[str, str]] = []          # Suche: Treffer auf Einstellungsseiten (Seite, Titel)
        self.lay.setContentsMargins(40, 18, 96, 110)

    def laden(self, kennung: str, titel: str, satz: str, befehle: list[tuple[str, bool]], fokus: str = "") -> None:
        neu = kennung != self.kennung or [b for b, _ in befehle] != [b for b, _ in self.befehle]
        self.kennung, self.befehle, self.fokus = kennung, befehle, fokus
        if neu:
            self.karten = {}
            self.leeren()
            self._kopf(titel, satz)
            self._spruenge_zeigen()
            if befehle or not self.spruenge:
                self.lay.addWidget(label("⏳ Einstellungen werden gelesen …" if befehle else "Hier ist noch nichts.",
                                         10, "dim"))
            self.lay.addStretch(1)
        elif fokus:
            self._fokus()
        if befehle:
            self.fenster.senden({"op": "bereich", "id": kennung, "befehle": [b for b, _ in befehle]})

    def _kopf(self, titel: str, satz: str) -> None:
        self.titel, self.satz = titel, satz
        self.zeichen = next(iter(_EMOJI.findall(titel)), "⌘")
        rein = _EMOJI.sub("", titel).strip()
        self.lay.addWidget(label(f"Controllcenter  ›  {rein}", 9, "blass", umbruch=False))
        self.lay.addWidget(label(titel, 20, "text", fett=True))
        if satz:
            self.lay.addWidget(label(satz, 10, "dim"))
        links = QHBoxLayout()
        frag = Knopf(f"Frag {self.fenster.nemi.name or 'die KI'} dazu", "💬", klein=True)
        frag.clicked.connect(lambda: self.fenster.erste_frage(
            f"Erkläre mir kurz den Bereich „{rein}“: was kann ich hier einstellen und was lohnt sich?", f"💬 {rein}"))
        links.addWidget(frag)
        links.addStretch(1)
        self.lay.addLayout(links)

    def setzen(self, kennung: str, eintraege: list[dict]) -> None:
        if kennung != self.kennung:
            return
        nach_name = {str(e.get("name")): dict(e) for e in eintraege if isinstance(e, dict)}
        for e in list(nach_name.values()):                 # Verweise im Sammelbefehl benennen die Unterbefehle
            for a in e.get("auswahl") or []:
                ziel = a.get("ziel") if isinstance(a, dict) else None
                if ziel in nach_name and not nach_name[ziel].get("_titel"):
                    nach_name[ziel]["_titel"] = str(a.get("text") or "").strip()
        offen = {n for n, k in self.karten.items() if k.offen}
        self.leeren()
        self._kopf(self.titel, self.satz)
        self._spruenge_zeigen()
        self.karten = {}
        reihe = [(nach_name[b], unter) for b, unter in self.befehle if b in nach_name]
        einstellungen: list = []
        befehle: list = []
        i = 0
        while i < len(reihe):
            e = reihe[i][0]
            kinder = []
            while i + 1 < len(reihe) and reihe[i + 1][1]:
                kinder.append(reihe[i + 1][0])
                i += 1
            if kinder:
                einstellungen.append(("abschnitt", e, kinder))
            elif _hat_bedienung(e):
                einstellungen.append(("karte", e, []))
            else:
                befehle.append(e)
            i += 1
        for art, e, kinder in einstellungen:
            if art == "abschnitt":
                zeichen, titel, text = karten_kopf(e, self.zeichen)
                self.lay.addSpacing(8)
                self.lay.addWidget(label(f"{zeichen}  {titel}", 11.5, "text", fett=True))
                if _hat_bedienung(e) or not eintraege_ordnen(e)["links"]:
                    self.lay.addWidget(self._karte(e, offen))
                elif text:
                    self.lay.addWidget(label(text, 9, "blass"))
                for k in kinder:
                    self.lay.addWidget(self._karte(k, offen))
            else:
                self.lay.addWidget(self._karte(e, offen))
        if befehle:
            self.lay.addSpacing(10)
            self.lay.addWidget(label("Befehle in diesem Bereich" if einstellungen else "Befehle", 11.5, "text",
                                     fett=True))
            raster = QGridLayout()
            raster.setHorizontalSpacing(10)
            raster.setVerticalSpacing(8)
            for n, e in enumerate(befehle):
                raster.addWidget(self._karte(e, offen), n // 2, n % 2, Qt.AlignmentFlag.AlignTop)
            self.lay.addLayout(raster)
        if not reihe and not self.spruenge:
            self.lay.addWidget(label("Keine Befehle gefunden.", 10, "dim"))
        self.lay.addStretch(1)
        self._fokus()

    def _spruenge_zeigen(self) -> None:
        if not self.spruenge:
            return
        self.lay.addSpacing(6)
        self.lay.addWidget(label("Einstellungen", 11.5, "text", fett=True))
        for seite, titel in self.spruenge:
            k = Knopf(titel, "›", klein=True)
            k.clicked.connect(lambda _=False, s=seite: self.fenster.nutzer_waehlt(s))
            zeile = QHBoxLayout()
            zeile.addWidget(k)
            zeile.addStretch(1)
            self.lay.addLayout(zeile)

    def _karte(self, e: dict, offen: set) -> Karte:
        k = Karte(self, e)
        if k.name in offen:
            k.umklappen()
        self.karten[k.name] = k
        return k

    def _fokus(self) -> None:
        k = self.karten.get(self.fokus)
        if k is None:
            return
        if not k.offen:
            k.umklappen()
        k.aufleuchten()
        QTimer.singleShot(60, lambda: self.ensureWidgetVisible(k, 40, 80))

    def eintrag(self, e: dict) -> bool:
        k = self.karten.get(str(e.get("name") or ""))
        if k is None:
            return False
        try:
            k.aktualisieren(e)
        except RuntimeError:
            return False
        return True

    def ergebnis(self, befehl: str, text: str, farbe: str) -> bool:
        k = self.karten.get(befehl)
        if k is None:
            return False
        k.ergebnis_setzen(text, farbe)
        return True


class FrageDialog(QDialog):
    """Rückfrage eines Befehls aus dem Controllcenter: Auswahl als Knöpfe oder eine Eingabe. ESC = die letzte
    (sichere) Wahl bzw. leer."""

    def __init__(self, eltern: QWidget, ev: dict):
        super().__init__(eltern)
        self.setWindowTitle("Rückfrage")
        self.setModal(True)
        self.setMinimumWidth(540)
        self.setStyleSheet(f"QDialog {{ background: {FARBE['flaeche']}; }}")
        self.optionen = [(str(o[0]), str(o[1])) for o in (ev.get("optionen") or [])
                         if isinstance(o, (list, tuple)) and len(o) == 2]
        self.wert = self.optionen[-1][0] if self.optionen else ""
        self.feld = None
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 18)
        v.setSpacing(10)
        v.addWidget(label(str(ev.get("frage") or ""), 11.5, "text", fett=True))
        if ev.get("wie") == "text":
            self.feld = QLineEdit()
            self.feld.setFont(schrift(11))
            self.feld.setStyleSheet(_feld_stil())
            if ev.get("passwort"):
                self.feld.setEchoMode(QLineEdit.EchoMode.Password)
            self.feld.returnPressed.connect(self._text_fertig)
            v.addWidget(self.feld)
            h = QHBoxLayout()
            h.addStretch(1)
            ok = Knopf("OK", "✔", klein=True)
            ok.akzent = True
            ok.clicked.connect(self._text_fertig)
            h.addWidget(ok)
            v.addLayout(h)
            return
        liste = QWidget()
        lv = QVBoxLayout(liste)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(4)
        for w, t in self.optionen:
            k = _Wahl(t, "", klein=False)
            k.clicked.connect(lambda _=False, w=w: self._gewaehlt(w))
            lv.addWidget(k)
        lv.addStretch(1)
        if len(self.optionen) > 8:
            rollen = QScrollArea()
            rollen.setWidgetResizable(True)
            rollen.setFrameShape(QFrame.Shape.NoFrame)
            rollen.setWidget(liste)
            rollen.setMinimumHeight(420)
            v.addWidget(rollen)
        else:
            v.addWidget(liste)

    def _gewaehlt(self, w: str) -> None:
        self.wert = w
        self.accept()

    def _text_fertig(self) -> None:
        self.wert = self.feld.text() if self.feld is not None else ""
        self.accept()


class ReiterLeiste(QWidget):
    """Reiter über dem Inhalt: die Seiten, die in der Leiste unter einem Eintrag stehen."""
    gewaehlt = Signal(str)

    def __init__(self):
        super().__init__()
        self.knoepfe: dict[str, QPushButton] = {}
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(36, 14, 36, 0)
        self.lay.setSpacing(8)
        self.hide()

    def zeigen(self, teile: list[tuple[str, str]], aktiv: str) -> None:
        """teile: [(Seiten-ID, Text)]; weniger als zwei = keine Reiter."""
        if [k for k, _ in teile] != list(self.knoepfe):
            while self.lay.count():
                if (w := self.lay.takeAt(0).widget()) is not None:
                    w.hide()
                    w.deleteLater()
            self.knoepfe = {}
            for kennung, text in teile:
                k = QPushButton(text)
                k.setFont(schrift(10.5))
                k.setCheckable(True)
                k.setCursor(Qt.CursorShape.PointingHandCursor)
                k.setStyleSheet(f"QPushButton {{ background: {FARBE['flaeche']}; color: {FARBE['dim']}; border: 1px solid "
                                f"{FARBE['rand']}; border-radius: 12px; padding: 7px 16px; }}"
                                f"QPushButton:hover {{ color: {FARBE['text']}; }}"
                                f"QPushButton:checked {{ color: {FARBE['text']}; border: 1px solid {FARBE['lila']}; }}")
                k.clicked.connect(lambda _an=False, i=kennung: self.gewaehlt.emit(i))
                self.lay.addWidget(k)
                self.knoepfe[kennung] = k
            self.lay.addStretch(1)
        for kennung, k in self.knoepfe.items():
            k.setChecked(kennung == aktiv)
        self.setVisible(len(teile) > 1)


class ControlFenster(QWidget):
    def __init__(self, leitung=None, fortsetzen: bool = False):
        super().__init__()
        self.leitung = leitung
        self.kugel_da = False
        self.gewaehlt = ""
        self._vor_suche = ""
        self.baum_daten: list[dict] = []
        self.bereich_daten: dict[str, dict] = {}
        self.befehl_ort: dict[str, str] = {}
        self.befehl_kurz: dict[str, str] = {}
        self.unter: dict[str, str] = {}                       # Seite mit Reiter -> ihr Eintrag in der Leiste
        self.reiter_von: dict[str, list[tuple[str, str]]] = {}
        self.gruppe_von: dict[str, str] = {}
        self.suchindex: list[dict] = []
        self.testbilder, self.testbild_max = 0, 1
        self.lage, self.lage_meldung = LAGE_WARTET, ""
        self.start_kacheln = [dict(zip(("id", "zeichen", "titel", "text"), k)) for k in KACHELN]
        self.start_fakten: list[dict] = []
        self.start_werte: dict[str, dict] = {}
        self._behebt = ""                                     # Befehl, dessen Ergebnis an der Lage erscheint
        self.setObjectName("control")
        self.setWindowTitle("Nemi Controllcenter")
        self.resize(1440, 900)
        self.setStyleSheet(f"QWidget#control {{ background: {FARBE['grund']}; }}")

        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self._kopf_bauen())
        koerper = QHBoxLayout()
        koerper.setContentsMargins(0, 0, 0, 0)
        koerper.setSpacing(0)
        koerper.addWidget(self._leiste_bauen())

        self.stapel = QStackedWidget()
        self.start = self._start_bauen()
        self.befehl = BefehlSeite(self)
        self.gesundheit = GesundheitSeite(self)
        self.system = SystemSeite(self)
        self.modelle = ModelleSeite(self)
        self.terminal = TerminalSeite(self)
        self.tresor = TresorSeite(self)
        self.sd = SdSeite(self)
        self.hub = HubSeite(self)
        self.rangliste = RanglisteSeite(self)
        self.gesetzbuch = GesetzbuchSeite(self)
        self.krea = KreaSeite(self)
        self.loras = LoraSeite(self)
        self.bereich = self._bereich_bauen()
        self.einstell = {k: EinstellSeite(self, k, t) for k, t in EINSTELL_SEITEN.items()}
        self.passt = PasstSeite(self)
        self.netz = NetzSeite(self, _feld_stil())
        self.einrichten = EinrichtSeite(self)
        for s in (self.start, self.befehl, self.gesundheit, self.system, self.modelle, self.terminal, self.tresor,
                  self.sd, self.hub, self.rangliste, self.gesetzbuch, self.krea, self.loras, self.bereich,
                  *self.einstell.values(), self.passt, self.netz, self.einrichten):
            self.stapel.addWidget(s)
        self.reiter = ReiterLeiste()
        self.reiter.gewaehlt.connect(self.nutzer_waehlt)
        rechts = QVBoxLayout()
        rechts.setContentsMargins(0, 0, 0, 0)
        rechts.setSpacing(0)
        rechts.addWidget(self.reiter)
        rechts.addWidget(self.stapel, 1)
        koerper.addLayout(rechts, 1)
        v.addLayout(koerper, 1)

        self.zeiger = Geistzeiger(self)
        self.nemi = ControlAI(self, self._kontext, self.ausfuehren)
        self.nemi.frage_senden.connect(self._frage)
        self.nemi.stopp.connect(self._anhalten)
        self._kugel_sichtbar(False)
        self._esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self._esc_gedrueckt)
        self._suchtasten = [QShortcut(QKeySequence(t), self, self._suche_fokus) for t in ("Ctrl+F", "Ctrl+K")]

        self._start_uhr = QTimer(self)
        self._start_uhr.setInterval(START_TAKT_MS)
        self._start_uhr.timeout.connect(self._start_auffrischen)
        self._start_uhr.start()

        if leitung is not None:
            self.verbinden(leitung, fortsetzen)
        else:
            self._ohne_sitzung()

    # -- Aufbau (control_quick ersetzt Kopf, Leiste, Start und Bereich) -------------------
    def _kopf_bauen(self) -> QWidget:
        """Kopfleiste: Logo, Suche (self.suche) und die Schriftgröße (A−/A+)."""
        kopf = QFrame()
        kopf.setObjectName("kopf")
        kopf.setStyleSheet(f"QFrame#kopf {{ background: {FARBE['leiste']}; border-bottom: 1px solid {FARBE['rand']}; }}")
        kh = QHBoxLayout(kopf)
        kh.setContentsMargins(18, 10, 18, 10)
        kh.setSpacing(14)
        logo = QLabel("🎛")
        logo.setFont(schrift(15))
        logo.setFixedSize(42, 42)
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setStyleSheet(f"background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {FARBE['lila']}, stop:1 "
                           f"{FARBE['cyan']}); border-radius: 15px;")
        kh.addWidget(logo)
        texte = QVBoxLayout()
        texte.setSpacing(0)
        texte.addWidget(label("Nemi Controllcenter", 14, "text", fett=True, umbruch=False))
        texte.addWidget(label("alle Befehle und Einstellungen", 9, "cyan", umbruch=False))
        kh.addLayout(texte)
        kh.addSpacing(30)
        self.suche = QLineEdit()
        self.suche.setFont(schrift(10.5))
        self.suche.setPlaceholderText("🔍  Befehl oder Einstellung suchen …  z. B. „emoji“, „/theme“, „dunkel“   "
                                      "Strg+K")
        self.suche.setStyleSheet(f"QLineEdit {{ background: {FARBE['flaeche']}; color: {FARBE['text']}; border: "
                                 f"1px solid {FARBE['rand']}; border-radius: 12px; padding: 8px 14px; }}"
                                 f"QLineEdit:focus {{ border: 1px solid {FARBE['lila']}; }}")
        self.suche.textChanged.connect(self._filtern)
        self._such_uhr = QTimer(self)
        self._such_uhr.setSingleShot(True)
        self._such_uhr.setInterval(300)
        self._such_uhr.timeout.connect(self._suchen)
        kh.addWidget(self.suche, 1)
        kh.addSpacing(30)
        schrift_pille = QFrame()
        schrift_pille.setObjectName("schriftpille")
        schrift_pille.setStyleSheet(f"QFrame#schriftpille {{ background: {FARBE['flaeche']}; border: 1px solid "
                                    f"{FARBE['rand']}; border-radius: 18px; }}")
        sp = QHBoxLayout(schrift_pille)
        sp.setContentsMargins(6, 2, 6, 2)
        sp.setSpacing(2)
        kleiner = Knopf("", "A−", klein=True)
        kleiner.setToolTip("Schrift kleiner")
        kleiner.clicked.connect(lambda: self.schrift_aendern(-SCHRIFT_SCHRITT))
        groesser = Knopf("", "A+", klein=True)
        groesser.setToolTip("Schrift größer")
        groesser.clicked.connect(lambda: self.schrift_aendern(SCHRIFT_SCHRITT))
        schrift_pille.setSizePolicy(schrift_pille.sizePolicy().horizontalPolicy(),
                                    schrift_pille.sizePolicy().Policy.Fixed)
        self.schrift_text = label(f"{design.px('control')} px", 9, "blass", umbruch=False)
        self.schrift_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sp.addWidget(kleiner)
        sp.addWidget(self.schrift_text)
        sp.addWidget(groesser)
        kh.addWidget(schrift_pille)
        return kopf

    def _leiste_bauen(self) -> QWidget:
        """Leiste links mit den Bereichen (self.baum)."""
        links = QFrame()
        links.setObjectName("links")
        links.setFixedWidth(290)
        links.setStyleSheet(f"QFrame#links {{ background: {FARBE['leiste']}; border-right: 1px solid "
                            f"{FARBE['rand']}; }}")
        lv = QVBoxLayout(links)
        lv.setContentsMargins(10, 10, 6, 10)
        lv.setSpacing(6)
        self.baum = QTreeWidget()
        self.baum.setHeaderHidden(True)
        self.baum.setFont(schrift(10.5))
        self.baum.setIndentation(16)
        self.baum.setMouseTracking(True)
        self.baum.setItemDelegate(_BaumZeichner(self.baum))
        self.baum.setStyleSheet(f"QTreeWidget {{ background: transparent; color: {FARBE['text']}; border: none; "
                                f"outline: 0; }} QTreeWidget::item {{ border: none; }}"
                                f"QTreeWidget::item:selected, QTreeWidget::item:hover {{ background: transparent; }}"
                                f"QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}"
                                f"QScrollBar::handle:vertical {{ background: {FARBE['rand']}; border-radius: 4px; "
                                f"min-height: 30px; }} QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}")
        self.baum.itemClicked.connect(lambda it, _s: self._geklickt(it))
        lv.addWidget(self.baum, 1)
        return links

    def _start_bauen(self) -> QWidget:
        return StartSeite(self)

    def _bereich_bauen(self) -> QWidget:
        return BereichSeite(self)

    def verbinden(self, leitung, fortsetzen: bool = False) -> None:
        self.leitung = leitung
        leitung.ereignis.connect(self._ereignis)
        leitung.getrennt.connect(self._getrennt)
        leitung.senden({"op": "stand" if fortsetzen else "start"})        # start: Testbild-Zähler neu
        leitung.senden({"op": "lage"})

    # -- Startseite: Lage, Beheben, lebende Werte ------------------------------------------------
    def _start_auffrischen(self) -> None:
        if self.leitung is not None and self.isActiveWindow() and self.stapel.currentIndex() == SEITEN["start"]:
            self.leitung.senden({"op": "startwerte"})

    def _start_zeigen(self) -> None:
        self.start.setzen(self.lage, self.lage_meldung, self.start_kacheln, self.start_fakten, self.start_werte)

    def beheben(self, nr: int) -> None:
        """Klick des Nutzers auf die Lösung neben einem Problem."""
        punkte = self.lage["punkte"]
        if not 0 <= nr < len(punkte) or self._behebt:
            return
        weg = punkte[nr]["loesung"]
        if weg["art"] == "ausfuehren":
            if self.leitung is None:
                return
            self._behebt = weg["befehl"]
            self.lage_meldung = f"⏳ {punkte[nr]['bereich']}: wird erledigt …"
            self._start_zeigen()
            self.ausfuehren(weg["befehl"], weg["zusatz"])
        elif weg["art"] == "seite":
            self.nutzer_waehlt(weg["seite"])
        elif weg["art"] == "frage":
            self.erste_frage(weg["frage"], f"💬 {punkte[nr]['bereich']}")

    def _behoben(self, ev: dict) -> None:
        if not self._behebt or ev.get("befehl", self._behebt) != self._behebt:
            return
        self._behebt = ""
        ausgabe = [z.strip() for z in str(ev.get("ausgabe") or "").splitlines() if z.strip()]
        rest = str(ev.get("text") or "") or (ausgabe[-1] if ausgabe else "")
        self.lage_meldung = (("✓ Erledigt" if ev.get("ok") else "⚠ Das hat nicht geklappt")
                             + (f" – {rest[:160]}" if rest else ""))
        self._start_zeigen()
        self.senden({"op": "lage"})

    def nutzer_waehlt(self, kennung: str) -> None:
        """Seite öffnen und für den Schnellzugriff zählen – nur für eigene Klicks, nicht für das „zeigen“ der KI."""
        if self.leitung is not None and kennung != "start":
            self.leitung.senden({"op": "besucht", "id": kennung})
        self.waehlen_id(kennung)

    # -- Schriftgröße ---------------------------------------------------------------------------
    def schrift_aendern(self, schritt: int) -> None:
        """A−/A+: eigene Schriftgröße des Controllcenters speichern und das Fenster darin neu aufbauen."""
        if self.nemi.laufend is not None:
            self.nemi.hinweis("Erst wenn ich fertig bin – dann passe ich die Schrift an.")
            return
        neu = max(SCHRIFT_MIN, min(SCHRIFT_MAX, design.px("control") + schritt))
        if neu == design.px("control"):
            return
        try:
            import config
            werte = dict(config.load().get("schriftgroesse") or {})
            werte["control"] = neu
            config.update(schriftgroesse=werte)
        except Exception as e:
            self.nemi.hinweis(f"Schriftgröße nicht gespeichert: {klar(e)}")
            return
        design.neu_lesen()
        self.neu_aufbauen()

    def neu_aufbauen(self) -> "ControlFenster":
        """Neues Fenster in der neuen Schriftgröße mit demselben Stand (Auswahl, Kugel, Gespräch, Leitung)."""
        leitung = self.leitung
        if leitung is not None:
            for signal, ziel in ((leitung.ereignis, self._ereignis), (leitung.getrennt, self._getrennt)):
                try:
                    signal.disconnect(ziel)
                except (RuntimeError, TypeError):
                    pass
        neu = type(self)(leitung, fortsetzen=True)
        neu.setGeometry(self.geometry())
        import fensterlage
        fensterlage.merken(neu, LAGE_NAME)
        if self.isMaximized():
            neu.showMaximized()
        else:
            neu.show()
        _dunkler_rahmen(neu)
        neu.nemi.verlauf = list(self.nemi.verlauf)
        neu.testbilder, neu.testbild_max = self.testbilder, self.testbild_max
        if self.kugel_da:
            neu.kugel_da = True
            neu._kugel_sichtbar(True)
            neu.nemi.anordnen()
        if self.gewaehlt:
            neu.waehlen_id(self.gewaehlt)
        _OFFEN[:] = [neu]
        self.leitung = None
        self.close()
        self.deleteLater()
        return neu

    # -- Sitzung ------------------------------------------------------------------------------
    def senden(self, auftrag: dict) -> None:
        if self.leitung is None:
            self.nemi.hinweis("Nicht mit NemiCLI verbunden – im Terminal /control eingeben.")
            return
        self.leitung.senden(auftrag)

    def ausfuehren(self, befehl: str, zusatz: str) -> None:
        self.befehl.ergebnis_setzen(f"⏳ {befehl} {zusatz}".strip())
        self.senden({"op": "ausfuehren", "befehl": befehl, "zusatz": zusatz})

    def _ohne_sitzung(self) -> None:
        try:
            import kontrollzentrum as KZ
            self._baum_bauen(KZ.baum())
        except Exception:
            pass
        self.nemi.stand("Nemi", False)

    # -- Baum ---------------------------------------------------------------------------------
    def _baum_bauen(self, aeste: list[dict]) -> None:
        """Leiste links in den Gruppen aus kontrollzentrum.baum(), zuerst der Überblick (Start, Häufig genutzt).
        Seiten mit „unter“ sind Reiter ihres Eintrags. Befehle stehen nicht in der Leiste, sondern als Karten im Bereich."""
        self.baum_daten = aeste
        self.bereich_daten: dict[str, dict] = {}
        self.befehl_ort: dict[str, str] = {}
        self.befehl_kurz: dict[str, str] = {}
        self.unter, self.reiter_von, self.gruppe_von = {}, {}, {}
        reihen: list[tuple[str, list]] = []
        for ast in aeste:
            kennung = str(ast.get("id") or "")
            if ast.get("gruppe"):
                titel = str(ast.get("titel") or "")
                reihen.append((titel, [("start", "🏠 Start", 0)] if titel == "Überblick" else []))
                continue
            if not reihen:
                reihen.append(("Überblick", [("start", "🏠 Start", 0)]))
            eltern = str(ast.get("unter") or "")
            self.gruppe_von[kennung] = reihen[-1][0]
            if ast.get("reiter") and (kennung in SEITEN or kennung.startswith("thema:")):
                self.reiter_von.setdefault(eltern or kennung, []).append((kennung, str(ast["reiter"])))
            if eltern:
                self.unter[kennung] = eltern
            if kennung.startswith("thema:") or kennung == "favoriten":
                befehle = []
                for kind in ast.get("kinder") or []:
                    name = str(kind.get("name") or kind.get("befehl") or "")
                    if not name:
                        continue
                    befehle.append((name, str(kind.get("titel") or "").lstrip().startswith("↳")))
                    self.befehl_kurz[name] = str(kind.get("kurz") or "")
                    if kennung != "favoriten":
                        self.befehl_ort.setdefault(name, kennung)
                titel = "⭐ Häufig genutzt" if kennung == "favoriten" else str(ast.get("titel") or "")
                self.bereich_daten[kennung] = {"titel": titel, "befehle": befehle}
                if not eltern:
                    reihen[-1][1].append((kennung, titel, len(befehle) if kennung != "favoriten" else 0))
            elif kennung in SEITEN and not eltern:
                reihen[-1][1].append((kennung, str(ast.get("titel") or kennung), 0))
        self._leiste_fuellen(reihen)
        if self.gewaehlt:
            self._markieren(self.gewaehlt)
        if self.stapel.currentIndex() == SEITEN["bereich"] and self.bereich.kennung in self.bereich_daten:
            self._bereich_zeigen(self.bereich.kennung, self.bereich.fokus)        # neuer Stand (z. B. Favoriten)
        self._reiter_zeigen(self.gewaehlt)

    def _eintrag_id(self, kennung: str) -> str:
        """Der Eintrag der Leiste zu einer Seite oder einem Befehl („befehl:/x“ -> Bereich, Reiter -> sein Eintrag)."""
        if kennung.startswith("befehl:"):
            kennung = self.befehl_ort.get(kennung[7:], "")
        return self.unter.get(kennung, kennung)

    def _reiter_zeigen(self, kennung: str) -> None:
        seite = self.befehl_ort.get(kennung[7:], "") if kennung.startswith("befehl:") else kennung
        self.reiter.zeigen(self.reiter_von.get(self._eintrag_id(kennung), []), seite)

    def _leiste_fuellen(self, reihen: list) -> None:
        """reihen: [(Gruppe, [(kennung, Text, Zahl), …]), …] als Einträge im Baum."""
        self.baum.clear()
        for titel, eintraege in reihen:
            if not eintraege:
                continue
            kopf = QTreeWidgetItem([titel])
            kopf.setData(0, ROLLE_ID, f"gruppe:{titel}")
            kopf.setData(0, ROLLE_ART, "gruppe")
            kopf.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.baum.addTopLevelItem(kopf)
            for kennung, text, zahl in eintraege:
                it = QTreeWidgetItem([text])
                it.setData(0, ROLLE_ID, kennung)
                it.setData(0, ROLLE_ART, "ast" if kennung in self.bereich_daten else "seite")
                if zahl:
                    it.setData(0, ROLLE_ZAHL, zahl)
                self.baum.addTopLevelItem(it)

    def _item(self, kennung: str) -> QTreeWidgetItem | None:
        """Eintrag der Leiste – für „befehl:/x“ der Bereich, in dem der Befehl steht."""
        kennung = self._eintrag_id(kennung)
        if kennung == "suche":
            return None
        for i in range(self.baum.topLevelItemCount()):
            it = self.baum.topLevelItem(i)
            if it.data(0, ROLLE_ID) == kennung:
                return it
        return None

    def _leiste_punkt(self, kennung: str) -> QPoint | None:
        """Wohin der Zeiger fliegt: der Eintrag der Leiste (in Fensterkoordinaten), None = nicht in der Leiste."""
        it = self._item(kennung)
        if it is None:
            return None
        self.baum.scrollToItem(it)
        r = self.baum.visualItemRect(it)
        return self.baum.viewport().mapTo(self, r.center() + QPoint(-40, -6))

    def _markieren(self, kennung: str) -> None:
        it = self._item(kennung)
        if it is not None:
            self.baum.setCurrentItem(it)
            self.baum.scrollToItem(it)
        else:
            self.baum.clearSelection()

    def _suche_fokus(self) -> None:
        self.suche.setFocus()
        self.suche.selectAll()

    def _filtern(self, text: str) -> None:
        """Suche im Kopf: nach kurzer Pause die Treffer aus allen Bereichen als Karten; leer = zurück."""
        if text.strip():
            self._such_uhr.start()
            return
        self._such_uhr.stop()
        if self.gewaehlt == "suche":
            self.waehlen_id(self._vor_suche or "start")

    def treffer(self, text: str) -> list[tuple[str, bool]]:
        """Befehle, deren Name oder Kurztext alle Wörter der Suche enthält (Umlaute egal)."""
        woerter = [w for w in suchform(text).replace("/", " ").split() if w]
        if not woerter:
            return []
        raus = []
        for name, kurz in self.befehl_kurz.items():
            heu = suchform(f"{name} {kurz}")
            if all(w in heu for w in woerter):
                raus.append((name, False))
        return raus

    def einstell_treffer(self, text: str, n: int = 8) -> list[tuple[str, str]]:
        """Einstellungen (Seite, Titel), deren Titel oder Erklärung alle Wörter der Suche enthält."""
        woerter = [w for w in suchform(text).replace("/", " ").split() if w]
        raus: list[tuple[str, str]] = []
        if not woerter:
            return raus
        for e in self.suchindex:
            seite, titel = str(e.get("seite") or ""), str(e.get("titel") or "")
            heu = suchform(f"{titel} {e.get('text') or ''}")
            if seite in SEITEN and all(w in heu for w in woerter) and (seite, titel) not in raus:
                raus.append((seite, titel))
        return raus[:n]

    def aehnliche(self, text: str, n: int = 8) -> tuple[list[tuple[str, bool]], list[tuple[str, str]]]:
        """(Befehle, Seiten) mit ähnlicher Schreibweise oder den meisten Wörtern der Suche, beste zuerst."""
        frage = suchform(text)
        befehle = sorted(((suchnah.naehe(frage, suchform(f"{name} {kurz}")), name)
                          for name, kurz in self.befehl_kurz.items()), key=lambda p: -p[0])
        seiten: dict[tuple[str, str], float] = {}
        for e in self.suchindex:
            ziel = (str(e.get("seite") or ""), str(e.get("titel") or ""))
            if ziel[0] in SEITEN:
                p = max(suchnah.naehe(frage, suchform(ziel[1])), 0.9 * suchnah.naehe(frage, suchform(str(e.get("text") or ""))))
                seiten[ziel] = max(p, seiten.get(ziel, 0.0))
        for kennung, d in self.bereich_daten.items():
            seiten[(kennung, d["titel"])] = suchnah.naehe(frage, suchform(d["titel"]))
        return ([(name, False) for p, name in befehle if p > 0][:n],
                [z for z, p in sorted(seiten.items(), key=lambda x: -x[1]) if p > 0][:n])

    def _suchen(self) -> None:
        text = self.suche.text().strip()
        if not text:
            return
        if self.gewaehlt != "suche":
            self._vor_suche = self.gewaehlt
        self.gewaehlt = "suche"
        self._zur_kugel()
        self._markieren("suche")
        self._reiter_zeigen("suche")
        self.stapel.setCurrentIndex(SEITEN["bereich"])
        liste = self.treffer(text)
        self.bereich.spruenge = self.einstell_treffer(text)
        aehnlich = not liste and not self.bereich.spruenge
        if aehnlich:
            liste, self.bereich.spruenge = self.aehnliche(text)
        anzahl = len(liste) + len(self.bereich.spruenge)
        self.bereich.laden(f"suche:{text}", f"🔍 Suche: „{text}“",
                           ("Das könntest du meinen:" if aehnlich else f"{anzahl} Treffer in allen Bereichen.")
                           if anzahl else "Nichts gefunden – anders "
                           "schreiben oder die KI fragen.", liste)

    def _geklickt(self, it: QTreeWidgetItem) -> None:
        self._leiste_klick(it.data(0, ROLLE_ID) or "")

    def _leiste_klick(self, kennung: str) -> None:
        if not kennung or kennung.startswith("gruppe:"):
            return
        self.nutzer_waehlt(kennung)
        if kennung == "gesetzbuch":          # nur der eigene Klick des Nutzers, nicht das „zeigen“ der KI
            self.gesetzbuch.nutzer_aktiv()

    def _bereich_zeigen(self, kennung: str, fokus: str = "") -> None:
        d = self.bereich_daten.get(kennung) or {}
        befehle = list(d.get("befehle") or [])
        satz = BEREICH_SATZ.get(kennung) or (f"{len(befehle)} Befehle mit ihren Einstellungen – ein Klick gilt "
                                            "sofort, das Ergebnis steht an der Karte.")
        self.stapel.setCurrentIndex(SEITEN["bereich"])
        self.bereich.spruenge = []
        self.bereich.laden(kennung, str(d.get("titel") or kennung), satz, befehle, fokus)

    def waehlen_id(self, kennung: str) -> None:
        """Eine Seite zeigen: „start“, „favoriten“, „thema:…“, „befehl:/x“ (sein Bereich, die Karte offen),
        „gesundheit“, „system“, „modelle“, „terminal“ …"""
        self.gewaehlt = kennung
        self._reiter_zeigen(kennung)
        if kennung == "start":
            self._markieren("start")
            self.stapel.setCurrentIndex(SEITEN["start"])
            if self.leitung is not None:
                self.lage_meldung = "" if not self._behebt else self.lage_meldung
                self.leitung.senden({"op": "lage"})
            return
        self._zur_kugel()
        self._markieren(kennung)
        if kennung in self.bereich_daten:
            self._bereich_zeigen(kennung)
        elif kennung.startswith("befehl:"):
            name = kennung[7:]
            if (ort := self.befehl_ort.get(name)) is not None:
                self._bereich_zeigen(ort, name)
            else:
                self.stapel.setCurrentIndex(SEITEN["befehl"])
                self.senden({"op": "eintrag", "befehl": name})
        elif kennung in SEITEN:
            self.stapel.setCurrentIndex(SEITEN[kennung])
            if kennung in SEITEN_LADEN:
                self.senden({"op": kennung})
            elif kennung in EINSTELL_SEITEN:
                self.senden({"op": "einstellungen", "id": kennung})

    # -- Vom Feld zur Kugel ----------------------------------------------------------------
    def _kugel_sichtbar(self, an: bool) -> None:
        self.nemi.kugel.setVisible(an)
        if not an:
            self.nemi.feld.hide()
            self.nemi.blase.hide()

    def _zur_kugel(self) -> None:
        """Das große Eingabefeld der Startseite fliegt als Kugel nach unten rechts (einmal)."""
        if self.kugel_da:
            return
        self.kugel_da = True
        pille = self.start.pille_bild() if self.width() >= 200 else None
        if pille is None:
            self._kugel_sichtbar(True)
            self.nemi.anordnen()
            return
        bild = QLabel(self)
        bild.setPixmap(pille[0])
        bild.setScaledContents(True)
        bild.setGeometry(pille[1])
        bild.show()
        bild.raise_()
        self.nemi.anordnen()
        rand = 6 + LICHTHOF
        ziel = self.nemi.kugel.geometry().adjusted(rand, rand, -rand, -rand)
        flug = QPropertyAnimation(bild, b"geometry", self)
        flug.setDuration(520)
        flug.setEasingCurve(QEasingCurve.Type.InOutCubic)
        flug.setStartValue(bild.geometry())
        flug.setEndValue(QRect(ziel.topLeft(), ziel.size()))

        def fertig():
            bild.deleteLater()
            self._kugel_sichtbar(True)
            self.nemi.anordnen()
        flug.finished.connect(fertig)
        flug.start()
        self._flug = flug                                 # gegen das Aufräumen durch Python halten

    def erste_frage(self, text: str, anzeige: str | None = None) -> None:
        if not self.kugel_da:
            if self.stapel.currentIndex() == SEITEN["start"]:
                self.stapel.setCurrentIndex(SEITEN["gesundheit"])
                self.gewaehlt = "gesundheit"
                self._markieren("gesundheit")
                self.senden({"op": "gesundheit"})
            self._zur_kugel()
            QTimer.singleShot(560, lambda: self.nemi.fragen(text, anzeige))
        else:
            self.nemi.fragen(text, anzeige)

    # -- KI -----------------------------------------------------------------------------------
    def _kontext(self) -> dict:
        return {"gewaehlt": self.gewaehlt}

    def _frage(self, auftrag: dict) -> None:
        self.senden(auftrag)

    def _anhalten(self, nr: int) -> None:
        self.senden({"op": "stopp", "id": nr})
        self.zeiger.ausblenden()
        self.nemi.fehler(nr, "⏹ Angehalten.")

    def _aktion(self, ev: dict) -> None:
        """„zeigen“ der KI: Zeiger fliegt zum Eintrag im Baum, dann öffnet die Mitte ihn."""
        nr, schritt = ev.get("id"), ev.get("schritt")
        aktion = ev.get("aktion") if isinstance(ev.get("aktion"), dict) else {}

        def melden(ok: bool, text: str) -> None:
            self.senden({"op": "ergebnis", "id": nr, "schritt": schritt, "ok": ok, "text": text})

        if self.nemi.laufend != nr or aktion.get("tool") != "zeigen":
            melden(False, "Der Auftrag läuft nicht mehr.")
            return
        kennung = f"befehl:{aktion['befehl']}" if aktion.get("befehl") else str(aktion.get("seite") or "")
        if kennung == "favoriten":
            kennung = "terminal"
        ziel = self._leiste_punkt(kennung)
        if ziel is None:
            melden(False, f"{kennung} steht nicht im Baum.")
            return
        self.zeiger.fliegen(ziel, f"zeigt {aktion.get('befehl') or kennung}")
        QTimer.singleShot(FLUG_MS + 150, lambda: (self.waehlen_id(kennung), melden(True, f"Gezeigt: {kennung}")))
        QTimer.singleShot(FLUG_MS + 2500, self.zeiger.ausblenden)

    # -- Ereignisse der Sitzung -------------------------------------------------------------
    def _ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        nr = ev.get("id") if isinstance(ev.get("id"), int) else None
        if t == "stand":
            name = str(ev.get("name") or "Nemi")
            self.nemi.stand(name, bool(ev.get("modell")),
                            ev.get("gesichter") if isinstance(ev.get("gesichter"), dict) else None)
            self.start.gruss_setzen(name)
            if isinstance(ev.get("suchindex"), list):
                self.suchindex = [e for e in ev["suchindex"] if isinstance(e, dict)]
            if isinstance(ev.get("baum"), list):
                self._baum_bauen(ev["baum"])
            self.terminal.setzen(str(ev.get("modus") or ""), [str(f) for f in ev.get("favoriten") or []])
            self.testbilder = int(ev.get("testbilder") or 0)
            self.testbild_max = int(ev.get("testbild_max") or 1)
            self.gesundheit.testbild_moeglich(self.testbilder < self.testbild_max)
        elif t == "eintrag" and isinstance(ev.get("eintrag"), dict):
            if not self.bereich.eintrag(ev["eintrag"]) and self.gewaehlt == f"befehl:{ev['eintrag'].get('name')}":
                self.befehl.zeigen(ev["eintrag"])
        elif t == "bereich" and isinstance(ev.get("eintraege"), list):
            self.bereich.setzen(str(ev.get("id") or ""), ev["eintraege"])
        elif t == "einstellungen" and str(ev.get("id") or "") in self.einstell:
            self.einstell[str(ev["id"])].setzen(ev)
        elif t == "stempel_vorschau":
            if (seite := self.einstell.get("kennzeichnung")) is not None and seite.vorschau is not None:
                seite.vorschau.zeigen(ev)
        elif t == "startseite":
            if isinstance(ev.get("lage"), dict):
                self.lage = ev["lage"]
            if isinstance(ev.get("kacheln"), list) and ev["kacheln"]:
                self.start_kacheln = ev["kacheln"]
            self.start_fakten, self.start_werte = list(ev.get("fakten") or []), dict(ev.get("werte") or {})
            self._start_zeigen()
        elif t == "ausgefuehrt":
            self._behoben(ev)
            text = ("✓ " if ev.get("ok") else "⚠ ") + str(ev.get("zeile") or "") + (
                f" – {ev['text']}" if ev.get("text") else "")
            ausgabe = str(ev.get("ausgabe") or "").strip()
            if not self.bereich.ergebnis(str(ev.get("befehl") or ""), text + (f"\n\n{ausgabe}" if ausgabe else ""),
                                         "ok" if ev.get("ok") else "warn"):
                self.befehl.ergebnis_setzen(text + (f"\n{ausgabe[:1500]}" if ausgabe else ""))
        elif t == "frage_fenster":
            self._rueckfrage(ev)
        elif t == "befunde" and isinstance(ev.get("befunde"), list):
            self.gesundheit.zeilen(ev["befunde"])
            self.gesundheit.doktor_stand(bool(ev.get("doktor", True)))
        elif t == "system" and isinstance(ev.get("werte"), list):
            self.system.werte(ev["werte"])
        elif t == "modelle" and isinstance(ev.get("liste"), list):
            self.modelle.liste(ev["liste"])
        elif t in ("tempotest_laeuft", "tempotest"):
            self.gesundheit.tempotest(ev)
        elif t == "testbild_laeuft":
            self.testbilder += 1
            self.gesundheit.testbild_moeglich(False)
            self.gesundheit.bild_text.setText("🌈 Testbild wird gemalt …")
        elif t == "testbild_frei":                            # nichts gemalt: noch ein Versuch
            self.testbilder = int(ev.get("testbilder") or 0)
            self.gesundheit.testbild_moeglich(self.testbilder < self.testbild_max)
            self.gesundheit.bild_text.setText("🌈 Das Testbild hat nicht geklappt.")
        elif t == "testbild":
            self.gesundheit.testbild(ev)
        elif t == "hinweis":
            self.nemi.hinweis(str(ev.get("text") or ""))
            self.gesundheit.testbild_moeglich(self.testbilder < self.testbild_max)
        elif t == "aktion":
            self._aktion(ev)
        elif t == "vorschlag":
            self.nemi.vorschlag(str(ev.get("befehl") or ""), str(ev.get("zusatz") or ""), str(ev.get("grund") or ""))
        elif t == "status":
            self.nemi.status(nr or 0, str(ev.get("text") or ""))
        elif t == "antwort":
            self.zeiger.ausblenden()
            self.nemi.antwort(nr or 0, str(ev.get("text") or ""))
        elif t == "fehler":
            self.zeiger.ausblenden()
            self.nemi.fehler(nr, str(ev.get("text") or ""))
        elif t == "tresor" and isinstance(ev.get("gruppen"), list):
            self.tresor.setzen(ev)
        elif t == "sd" and isinstance(ev.get("vorlagen"), list):
            self.sd.setzen(ev)
        elif t == "krea" and isinstance(ev.get("modelle"), list):
            self.krea.setzen(ev)
        elif t == "loras" and isinstance(ev.get("eintraege"), list):
            self.loras.setzen(ev)
        elif t == "passt" and isinstance(ev.get("familien"), list):
            self.passt.setzen(ev)
        elif t == "netz" and isinstance(ev.get("notizen"), list):
            self.netz.setzen(ev)
        elif t == "einrichten" and isinstance(ev.get("schritte"), list):
            self.einrichten.setzen(ev)
        elif t == "einrichten_lauf":
            self.einrichten.lauf(ev)
        elif t == "einrichten_ende":
            self.einrichten.ende(ev)
        elif t == "einrichten_fehler":
            self.einrichten.hinweis(str(ev.get("text") or ""))
        elif t == "seite_zeigen":
            self.waehlen_id(str(ev.get("id") or "start"))
        elif t == "netz_meldung":
            self.netz.meldung.setText(str(ev.get("text") or ""))
        elif t == "lora_civitai":
            self.loras.civitai_antwort(ev)
        elif t == "tresor_zeigen":
            self.tresor.wunsch = str(ev.get("name") or "")
            self.waehlen_id("tresor")
        elif t == "tresor_vernichtet":
            self.nemi.hinweis(f"🚨 Tresor vernichtet: {ev.get('grund') or 'Siegel verletzt'}. Bitte die Schlüssel "
                              "neu eintragen.")
            if self.gewaehlt == "tresor":
                self.senden({"op": "tresor"})
        elif t == "rangliste":
            self.rangliste.setzen(ev)
        elif t == "gesetzbuch":
            self.gesetzbuch.setzen(ev)
        elif t == "gesetz_formuliert":
            self.gesetzbuch.formuliert(str(ev.get("text") or ""))
        elif t == "gesetz_vorschlaege":
            self.gesetzbuch.vorschlaege(ev.get("liste") if isinstance(ev.get("liste"), list) else [])
        elif t == "gesetz_hinweis":
            self.gesetzbuch.hinweis(str(ev.get("text") or ""))
        elif t == "hub_stand":
            self.hub.stand(ev)
        elif t == "hub_treffer" and isinstance(ev.get("liste"), list):
            self.hub.treffer(ev["liste"])
        elif t == "hub_dateien":
            self.hub.dateien(ev)
        elif t == "hub_fortschritt":
            self.hub.fortschritt(ev)
        elif t == "hub_fertig":
            self.hub.fertig(ev)
        elif t == "hub_fehler":
            self.hub.fehler(str(ev.get("text") or ""))
        elif t == "vorne":
            import fensterlage
            fensterlage.nach_vorne(self)

    def _rueckfrage(self, ev: dict) -> None:
        """Ein Befehl aus dem Fenster fragt nach: Auswahl oder Eingabe hier zeigen und die Antwort zurückgeben."""
        import fensterlage
        fensterlage.nach_vorne(self)
        dialog = FrageDialog(self, ev)
        dialog.exec()
        self.senden({"op": "frage_antwort", "nr": ev.get("nr"), "wert": dialog.wert})

    def _esc_gedrueckt(self) -> None:
        """ESC hält alles an: die KI und einen laufenden Download (Angefangenes bleibt für später)."""
        self.nemi.anhalten()
        if self.hub.zustand.get("laeuft"):
            self.senden({"op": "hub_stopp"})

    def closeEvent(self, e):
        if self.leitung is not None and self.hub.zustand.get("offen"):
            self.leitung.senden({"op": "hub_schliessen"})           # Fenster zu: Hugging Face ist nicht erreichbar
        super().closeEvent(e)

    def _getrennt(self) -> None:
        self.leitung = None
        laufend = self.nemi.laufend
        self.nemi.fehler(laufend, "Verbindung zur Sitzung getrennt – im Terminal /control neu öffnen.")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.nemi.anordnen()

    def showEvent(self, e):
        super().showEvent(e)
        self.nemi.anordnen()
        self.start.fokus()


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


LAGE_NAME = "NemiCLI.Control"           # unter diesem Namen merkt sich das Fenster seine Lage (fensterlage.py)


def starten() -> int:
    design.flaeche_setzen("control")         # eigene Schriftgröße (A−/A+, auch /schriftgröße control)
    app = app_vorbereiten("NemiCLI.Control")
    fenster = ControlFenster(_leitung())
    _OFFEN[:] = [fenster]
    _dunkler_rahmen(fenster)
    fenster.show()
    return app.exec()
