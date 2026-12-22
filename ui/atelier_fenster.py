"""atelier_fenster.py – 🎨 Krea-Atelier (/atelier, /pic): eigenes Fenster mit allen Einstellungen von Krea 2.

Links Regler in Klappgruppen (Format & Seed mit Kacheln, Rechnen, Modelle, A/B, Gegen-Prompt), in der Mitte das
große Bild (beim A/B-Vergleich zwei nebeneinander) mit Werkzeugleiste und dem Streifen „Gerade gemalt“, darunter der
Prompt mit LoRA-Chips und dem großen Malen-Knopf. Rechts die Galerie: mehrere Bilder wählen -> 🔲 Raster.
Unten rechts die Kugel: die KI bedient das Atelier sichtbar – der Geist-Zeiger fliegt zum Feld, dann ändert sie es.
Gemalt wird in der Sitzung (atelier.py, imagegen.atelier); ESC hält das Bild nach dem laufenden Schritt an.
"""
from __future__ import annotations

import os
import re

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QIcon, QImageReader, QKeySequence, QPainter, QPen, QPixmap,
                           QShortcut)
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

import atelier as AT
from design import FARBE, farbe, schrift
from gui_fenster import Knopf, label, rollbereich, vorschau
from office_agent import FLUG_MS, PAUSE_MS, Geistzeiger
from office_kugel import OfficeAI

GALERIE_SEITE = 118
STREIFEN_MAX = 10                      # so viele Bilder dieser Sitzung im Streifen unter dem Bild
VORLAGEN_CHIPS = 5                     # so viele Vorlagen als Chips im Kopf, der Rest in der Liste
LADEN_JE_TAKT = 4                      # Vorschaubilder je Takt (die Galerie füllt sich, ohne das Fenster aufzuhalten)
BILD_ANGABEN = ("prompt", "model", "params", "negative_prompt", "neg")      # neg: Gegen-Prompt der Bild-Motoren
NAMEN = {"prompt": "Prompt", "negativ": "Gegen-Prompt", "modell": "Bildmodell", "text": "Text-Encoder", "vae": "VAE",
         "sampler": "Sampler", "zeitplan": "Zeitplan", "schritte": "Schritte", "cfg": "CFG", "shift": "Verschiebung",
         "breite": "Breite", "hoehe": "Höhe", "seed": "Seed", "detail": "Detail-Satz", "detail_satz": "Detail-Satz",
         "gesicht": "Gesicht nachmalen", "figur": "Figur"}


URTEIL_ROLLE = Qt.ItemDataRole.UserRole + 1
URTEIL_ZEICHEN = {"gut": "👍", "schlecht": "👎", "gemischt": "🤔"}


def mit_urteil(bild: QPixmap, urteil: str) -> QPixmap:
    """Vorschaubild mit dem Urteil (👍 · 👎) als kleines Zeichen unten rechts – ohne Urteil unverändert."""
    zeichen = URTEIL_ZEICHEN.get(urteil or "")
    if not zeichen or bild.isNull():
        return bild
    neu = QPixmap(bild)
    d = max(16, round(min(neu.width(), neu.height()) * 0.24))
    rand = max(2, d // 6)
    kreis = QRectF(neu.width() - d - rand, neu.height() - d - rand, d, d)
    p = QPainter(neu)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 0, 0, 150))
    p.drawEllipse(kreis)
    schrift_ = p.font()
    schrift_.setFamilies(["Segoe UI Emoji", schrift_.family()])
    schrift_.setPixelSize(round(d * 0.6))
    p.setFont(schrift_)
    p.setPen(QColor(255, 255, 255))
    p.drawText(kreis, Qt.AlignmentFlag.AlignCenter, zeichen)
    p.end()
    return neu


def _rahmen(name: str) -> str:
    return (f"QFrame#{name} {{ background: {FARBE['flaeche']}; border: 1px solid {FARBE['rand']}; "
            f"border-radius: 14px; }}")


def _feld_stil() -> str:
    return (f"QLineEdit, QComboBox, QPlainTextEdit, QSpinBox, QDoubleSpinBox {{ background: {FARBE['flaeche']}; "
            f"color: {FARBE['text']}; border: 1px solid {FARBE['rand']}; border-radius: 8px; padding: 4px 8px; }}")


class AtelierAI(OfficeAI):
    """Die Kugel des Ateliers: eigene schnelle Aufträge, eigener Gruß."""

    def stand(self, name: str, modell: bool, gesichter: dict | None = None) -> None:
        super().stand(name, modell, gesichter)
        self.blase.titel.setText(f"{self.name} · Atelier")
        self.kugel.setToolTip(f"{self.name} – hilft beim Prompt, stellt ein, malt und vergleicht")

    def app_setzen(self, app: str) -> None:
        self.app = app
        knoepfe = []
        for zeichen, text, auftrag in AT.AUFTRAEGE:
            k = Knopf(text, zeichen, klein=True)
            k.setToolTip(auftrag)
            k.clicked.connect(lambda _=False, a=auftrag, t=text: self.fragen(a, t))
            knoepfe.append(k)
        self.blase.chips_setzen(knoepfe)
        self.feld.eingabe.setPlaceholderText("z. B. „Mach mir ein Porträt im Abendlicht“ oder „Vergleich euler mit "
                                             "euler_ancestral“")

    def _begruessung(self) -> str:
        if not self.modell:
            return "Kein Modell verbunden – im Terminal mit /model eins wählen."
        return ("Ich helfe dir im Atelier: Prompt verbessern, passend einstellen, malen und vergleichen. Du siehst "
                "jeden Handgriff – mein Zeiger fliegt zum Feld. ESC hält mich an.")

    def ausklappen(self, fokus: bool = False) -> None:
        erster = not self.offen
        super().ausklappen(fokus)
        if erster and not self.blase.isVisible() and not self.laufend:
            self.blase.zeigen(status="", text=self._begruessung())
            self.blase.show()
            self.anordnen()


class _Bild(QLabel):
    """Das große Bild: passt sich der Fläche an und behält das Seitenverhältnis."""

    def __init__(self, leer: str):
        super().__init__(leer)
        self.pfad = ""
        self._pix: QPixmap | None = None
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.setMinimumSize(240, 240)
        self.setFont(schrift(11))
        self.setStyleSheet(f"color: {FARBE['blass']}; background: {FARBE['flaeche']}; border-radius: 14px;")

    def zeigen(self, pfad: str) -> None:
        pix = QPixmap(pfad)
        if pix.isNull():
            return
        self.pfad, self._pix = pfad, pix
        self._skalieren()

    def leeren(self, text: str) -> None:
        self.pfad, self._pix = "", None
        self.clear()
        self.setText(text)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._skalieren()

    def _skalieren(self) -> None:
        if self._pix is not None:
            self.setPixmap(self._pix.scaled(self.size() - QSize(8, 8), Qt.AspectRatioMode.KeepAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation))


class _Klapp(QFrame):
    """Klappgruppe der Regler-Leiste: Kopf mit ▾/▸ und kurzem Zusatz, darunter der Inhalt."""

    def __init__(self, titel: str, zusatz: str = "", offen: bool = True):
        super().__init__()
        self.setObjectName("klapp")
        self.setStyleSheet(_rahmen("klapp").replace("14px", "12px"))
        v = QVBoxLayout(self)
        v.setContentsMargins(14, 8, 14, 10)
        v.setSpacing(6)
        self.titel = titel
        self.kopf = QPushButton()
        self.kopf.setCursor(Qt.CursorShape.PointingHandCursor)
        self.kopf.setFlat(True)
        self.kopf.setFont(schrift(11, fett=True))
        self.kopf.setStyleSheet(f"QPushButton {{ color: {FARBE['text']}; text-align: left; border: none; "
                                f"padding: 4px 0; background: transparent; }}")
        self.kopf.clicked.connect(lambda: self.oeffnen(not self.inhalt.isVisible()))
        oben = QHBoxLayout()
        oben.addWidget(self.kopf, 1)
        if zusatz:
            oben.addWidget(label(zusatz, 9, "blass", umbruch=False))
        v.addLayout(oben)
        self.inhalt = QWidget()
        self.lay = QVBoxLayout(self.inhalt)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(6)
        v.addWidget(self.inhalt)
        self.oeffnen(offen)

    def oeffnen(self, an: bool) -> None:
        self.inhalt.setVisible(an)
        self.kopf.setText(("▾   " if an else "▸   ") + self.titel)


class _Format(QAbstractButton):
    """Kachel für ein Seitenverhältnis: kleines Rechteck in der Form des Bildes, darunter der Name."""

    def __init__(self, name: str, breite: int, hoehe: int):
        super().__init__()
        self.name, self.breite, self.hoehe = name, breite, hoehe
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{breite} × {hoehe}")
        self.setFixedSize(44, 56)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        an = self.isChecked()
        p.setPen(QPen(farbe("lila" if an else "rand"), 1.2))
        p.setBrush(farbe("flaeche_hoch" if an else ("flaeche_hell" if self.underMouse() else "flaeche")))
        p.drawRoundedRect(r, 9, 9)
        s = 26 / max(self.breite, self.hoehe)
        w, h = self.breite * s, self.hoehe * s
        kasten = QRectF(r.center().x() - w / 2, r.top() + 6 + (26 - h) / 2, w, h)
        p.setPen(QPen(farbe("lila" if an else "dim"), 1.8))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(kasten, 2.5, 2.5)
        p.setPen(farbe("text" if an else "dim"))
        p.setFont(schrift(8))
        p.drawText(QRectF(r.left(), r.bottom() - 20, r.width(), 18), int(Qt.AlignmentFlag.AlignCenter), self.name)


def _chip_stil() -> str:
    """Haken als Chip: ohne Kästchen, angehakt mit Lila-Rand."""
    return (f"QCheckBox {{ color: {FARBE['text']}; background: {FARBE['flaeche_hell']}; border: 1px solid "
            f"{FARBE['rand']}; border-radius: 13px; padding: 4px 12px; spacing: 0px; }}"
            f"QCheckBox:checked {{ border: 1px solid {FARBE['lila']}; background: {FARBE['flaeche_hoch']}; }}"
            "QCheckBox::indicator { image: none; width: 0px; height: 0px; border: none; }")


_LORA_TAG = re.compile(r"<lora:([^:<>]{1,80}?)(?::\s*([-+]?(?:\d+(?:[.,]\d*)?|[.,]\d+)))?\s*>", re.IGNORECASE)


class AtelierFenster(QWidget):
    """Links Klappgruppen (Format & Seed, Rechnen, Modelle, A/B, Gegen-Prompt), in der Mitte das Bild mit
    Werkzeugleiste, darunter der Prompt mit LoRA-Chips und dem Malen-Knopf, rechts die Galerie mit Raster."""

    angehalten = Signal()

    def __init__(self, leitung=None):
        super().__init__()
        self.leitung = leitung
        self.wahl: dict = {}
        self._modell_alt = ""
        self.letztes = ""
        self.vergleich: dict = {}
        self.malt = False
        self.seed_zuletzt = -1
        self.warten: tuple | None = None                   # (Auftrag, Schritt) der KI, die auf ein Bild wartet
        self.w: dict[str, QWidget] = {}
        self.vorlagen: dict = {}
        self.loras: list[dict] = []
        self.verlauf: list[str] = []                       # in dieser Sitzung gemalt (Streifen unter dem Bild)
        self._laden: list[QListWidgetItem] = []
        self._klapp: dict[str, _Klapp] = {}
        self._klapp_von: dict[str, str] = {}               # Feld -> Klappgruppe (die KI klappt sie vor dem Zeigen auf)
        self.setObjectName("atelier")
        self.setWindowTitle("Nemi Atelier")
        self.resize(1600, 980)
        self.setStyleSheet(f"QWidget#atelier {{ background: {FARBE['grund']}; }}")

        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self._kopf())
        koerper = QHBoxLayout()
        koerper.setContentsMargins(14, 12, 14, 12)
        koerper.setSpacing(12)
        links = rollbereich(self._regler())
        links.setFixedWidth(384)
        koerper.addWidget(links)
        koerper.addLayout(self._mitte(), 1)
        koerper.addWidget(self._galerie())
        v.addLayout(koerper, 1)

        self.zeiger = Geistzeiger(self)
        self.nemi = AtelierAI(self, self._kontext)
        self.nemi.frage_senden.connect(self.senden)
        self.nemi.stopp.connect(lambda nr: self.senden({"op": "stopp", "id": nr}))
        self._esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self._anhalten)
        self._pruef_uhr = QTimer(self)
        self._pruef_uhr.setSingleShot(True)
        self._pruef_uhr.timeout.connect(lambda: self.senden(
            {"op": "pruefen", "prompt": self._prompt(), "modell": self.w["modell"].currentText()}))
        self._lade_uhr = QTimer(self)
        self._lade_uhr.timeout.connect(self._vorschau_laden)

        if leitung is not None:
            leitung.ereignis.connect(self._ereignis)
            leitung.getrennt.connect(self._getrennt)
            leitung.senden({"op": "start"})

    # -- Aufbau ----------------------------------------------------------------------------
    def _kopf(self) -> QFrame:
        kopf = QFrame()
        kopf.setObjectName("kopf")
        kopf.setStyleSheet(f"QFrame#kopf {{ background: {FARBE['leiste']}; border-bottom: 1px solid {FARBE['rand']}; }}")
        k = QHBoxLayout(kopf)
        k.setContentsMargins(18, 8, 18, 8)
        k.setSpacing(8)
        k.addWidget(label("🎨 Atelier", 16, "text", fett=True, umbruch=False))
        self.modell_chip = Knopf("Krea 2", "🟣", klein=True)
        self.modell_chip.aktiv = True
        self.modell_chip.setToolTip("Bildmodell, Text-Encoder und VAE – klappt „Modelle“ auf")
        self.modell_chip.clicked.connect(lambda: self._klapp["modelle"].oeffnen(True))
        k.addWidget(self.modell_chip)
        k.addSpacing(14)
        k.addWidget(label("Vorlagen:", 9.5, "dim", umbruch=False))
        self.vorlagen_reihe = QHBoxLayout()
        self.vorlagen_reihe.setSpacing(6)
        k.addLayout(self.vorlagen_reihe)
        self.vorlagen_box = QComboBox()                    # alle Vorlagen, wenn es mehr sind als Chips Platz haben
        self.vorlagen_box.setMinimumWidth(150)
        self.vorlagen_box.setStyleSheet(_feld_stil())
        self.vorlagen_box.setToolTip("Gemerkte Einstellungen übernehmen (Prompt und Seed bleiben)")
        self.vorlagen_box.activated.connect(self._vorlage_gewaehlt)
        self.vorlagen_box.hide()
        k.addWidget(self.vorlagen_box)
        merken = Knopf("merken", "＋", klein=True)
        merken.setToolTip("Die Einstellungen unter einem Namen merken")
        merken.clicked.connect(self._vorlage_merken)
        k.addWidget(merken)
        weg = Knopf("", "🗑", klein=True)
        weg.setToolTip("Die zuletzt gewählte Vorlage löschen")
        weg.clicked.connect(self._vorlage_loeschen)
        k.addWidget(weg)
        self.zustand = label("", 10.5, "warn", umbruch=False)
        k.addWidget(self.zustand, 1)
        standard = Knopf("Als Standard", "⭐", klein=True)
        standard.setToolTip("Für alle Bilder mit diesem Motor übernehmen (auch für die KI im Chat)")
        standard.clicked.connect(self._als_standard)
        k.addWidget(standard)
        return kopf

    def _gruppe(self, lay: QVBoxLayout, schluessel: str, titel: str, zusatz: str = "",
                offen: bool = True) -> QVBoxLayout:
        klapp = _Klapp(titel, zusatz, offen)
        self._klapp[schluessel] = klapp
        lay.addWidget(klapp)
        return klapp.lay

    def _zeile(self, g: QVBoxLayout, *felder: tuple[str, QWidget]) -> None:
        h = QHBoxLayout()
        for titel, widget in felder:
            box = QVBoxLayout()
            box.setSpacing(2)
            if titel:
                box.addWidget(label(titel, 9, "blass"))
            widget.setStyleSheet(_feld_stil())
            widget.setFont(schrift(10.5))
            box.addWidget(widget)
            h.addLayout(box, 1)
        g.addLayout(h)

    def _merken(self, gruppe: str, *felder: str) -> None:
        for f in felder:
            self._klapp_von[f] = gruppe

    def _regler(self) -> QWidget:
        inhalt = QWidget()
        lay = QVBoxLayout(inhalt)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(10)

        g = self._gruppe(lay, "format", "📐  Format && Seed")
        kacheln = QHBoxLayout()
        kacheln.setSpacing(4)
        self.formate = QButtonGroup(self)
        self.formate.setExclusive(False)                   # freie Größe: dann ist keine Kachel an
        for name, b, h in AT.FORMATE:
            kachel = _Format(name, b, h)
            kachel.clicked.connect(lambda _=False, b=b, h=h: (self.w["breite"].setValue(b),
                                                               self.w["hoehe"].setValue(h)))
            self.formate.addButton(kachel)
            kacheln.addWidget(kachel)
        kacheln.addStretch(1)
        g.addLayout(kacheln)
        self.w["breite"], self.w["hoehe"], self.w["seed"] = QSpinBox(), QSpinBox(), QSpinBox()
        for feld in ("breite", "hoehe"):
            self.w[feld].setRange(256, 2048)
            self.w[feld].setSingleStep(16)
            self.w[feld].valueChanged.connect(self._formate_markieren)
        self.w["seed"].setRange(-1, AT.SEED_MAX)
        self.w["seed"].setSpecialValueText("🎲 zufällig")
        self._zeile(g, ("Breite", self.w["breite"]), ("Höhe", self.w["hoehe"]))
        seed = QHBoxLayout()
        box = QVBoxLayout()
        box.setSpacing(2)
        box.addWidget(label("Seed", 9, "blass"))
        self.w["seed"].setStyleSheet(_feld_stil())
        self.w["seed"].setFont(schrift(10.5))
        box.addWidget(self.w["seed"])
        seed.addLayout(box, 1)
        zufall = Knopf("", "🎲", klein=True)
        zufall.setToolTip("Zufälliger Seed für jedes Bild")
        zufall.clicked.connect(lambda: self.w["seed"].setValue(-1))
        halten = Knopf("", "📌", klein=True)
        halten.setToolTip("Den Seed des letzten Bildes festhalten")
        halten.clicked.connect(lambda: self.seed_zuletzt >= 0 and self.w["seed"].setValue(self.seed_zuletzt))
        seed.addWidget(zufall, 0, Qt.AlignmentFlag.AlignBottom)
        seed.addWidget(halten, 0, Qt.AlignmentFlag.AlignBottom)
        g.addLayout(seed)
        chips = QHBoxLayout()
        chips.setSpacing(6)
        for feld, text, tipp in (("detail", "✨ Detail", "Detail-Satz: Schärfe und Haut bei Bildern mit Person"),
                                 ("gesicht", "😊 Gesicht", "Gesichter danach vergrößert nachmalen"),
                                 ("figur", "🧍 Figur", "Der Kern der Persönlichkeit kommt vor den Prompt")):
            chip = QCheckBox(text)
            chip.setToolTip(tipp)
            chip.setFont(schrift(9.5))
            chip.setStyleSheet(_chip_stil())
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            self.w[feld] = chip
            chips.addWidget(chip)
        chips.addStretch(1)
        g.addLayout(chips)
        self._merken("format", "breite", "hoehe", "seed", "detail", "gesicht", "figur")

        g = self._gruppe(lay, "rechnen", "⚙  Rechnen", "je Modell")
        self.w["sampler"], self.w["zeitplan"] = QComboBox(), QComboBox()
        self._zeile(g, ("Sampler", self.w["sampler"]), ("Zeitplan", self.w["zeitplan"]))
        self.w["schritte"] = QSpinBox()
        self.w["cfg"], self.w["shift"] = QDoubleSpinBox(), QDoubleSpinBox()
        for feld, schritt in (("cfg", 0.1), ("shift", 0.05)):
            self.w[feld].setSingleStep(schritt)
        self._zeile(g, ("Schritte", self.w["schritte"]), ("CFG (1 = aus)", self.w["cfg"]),
                    ("Verschiebung", self.w["shift"]))
        self._merken("rechnen", "sampler", "zeitplan", "schritte", "cfg", "shift")

        g = self._gruppe(lay, "modelle", "🧠  Modelle", "Text-Encoder · VAE", offen=False)
        for feld in ("modell", "text", "vae"):
            self.w[feld] = QComboBox()
            self._zeile(g, (NAMEN[feld], self.w[feld]))
        self.w["modell"].currentTextChanged.connect(self._modell_gewechselt)
        self._merken("modelle", "modell", "text", "vae")

        g = self._gruppe(lay, "ab", "⚖  A/B-Vergleich", "gleicher Seed", offen=False)
        g.addWidget(label("Gleicher Seed, eine Einstellung anders – beide Bilder nebeneinander.", 9.5, "dim"))
        self.ab_feld = QComboBox()
        for feld in AT.VERGLEICHBAR:
            self.ab_feld.addItem(NAMEN[feld], feld)
        self.ab_feld.currentIndexChanged.connect(self._ab_feld_gewechselt)
        self.ab_wert = QComboBox()
        self.ab_wert.setEditable(True)
        self._zeile(g, ("Was anders?", self.ab_feld), ("B-Wert", self.ab_wert))
        self.ab_knopf = Knopf("A/B malen", "⚖️", klein=True)
        self.ab_knopf.clicked.connect(lambda: self._ab_malen())
        g.addWidget(self.ab_knopf)

        g = self._gruppe(lay, "gegen", "🚫  Gegen-Prompt && Detail-Satz", "ab CFG > 1", offen=False)
        self.w["negativ"] = QPlainTextEdit()
        self.w["negativ"].setPlaceholderText("Gegen-Prompt – wirkt erst ab CFG über 1")
        self.w["negativ"].setFixedHeight(64)
        self._zeile(g, ("Gegen-Prompt", self.w["negativ"]))
        self.w["detail_satz"] = QPlainTextEdit()
        self.w["detail_satz"].setFixedHeight(52)
        self.w["detail"].toggled.connect(self.w["detail_satz"].setEnabled)
        self._zeile(g, ("✨ Detail-Satz (mit „Detail“ an)", self.w["detail_satz"]))
        self._merken("gegen", "negativ", "detail_satz")
        lay.addStretch(1)
        hilfe = label("Erweiterte Werte bleiben zugeklappt – ein Klick auf die Überschrift öffnet sie.", 8.5,
                      "blass")
        lay.addWidget(hilfe)
        return inhalt

    def _mitte(self) -> QVBoxLayout:
        m = QVBoxLayout()
        m.setSpacing(8)
        leiste = QHBoxLayout()
        leiste.setSpacing(4)
        for text, zeichen, tipp, fn in (("", "👍", "Gefällt mir – der Prompt-Schmied lernt daraus",
                                         lambda: self._urteil("gut")),
                                        ("", "👎", "Gefällt mir nicht", lambda: self._urteil("schlecht")),
                                        ("Werte übernehmen", "↩", "Prompt und Einstellungen dieses Bildes eintragen",
                                         self._uebernehmen),
                                        ("Öffnen", "🔍", "Im Bildbetrachter öffnen", self._oeffnen),
                                        ("Ordner", "📂", "Den Ordner des Bildes öffnen", self._ordner)):
            b = Knopf(text, zeichen, klein=True)
            b.setToolTip(tipp)
            b.clicked.connect(fn)
            leiste.addWidget(b)
        leiste.addStretch(1)
        self.titel_a = label("", 9.5, "blass", umbruch=False)
        leiste.addWidget(self.titel_a)
        m.addLayout(leiste)

        flaeche = QFrame()
        flaeche.setObjectName("bildflaeche")
        flaeche.setStyleSheet(_rahmen("bildflaeche").replace("14px", "16px"))
        bilder = QHBoxLayout(flaeche)
        bilder.setContentsMargins(10, 10, 10, 10)
        self.bild_a = _Bild("Hier erscheint dein Bild 🎨")
        self.bild_b = _Bild("")
        self.bild_b.hide()
        self._b_seite = QWidget()                          # B-Spalte des Vergleichs (sonst ganz weg)
        spalte_a, spalte_b = QVBoxLayout(), QVBoxLayout(self._b_seite)
        spalte_b.setContentsMargins(0, 0, 0, 0)
        self.titel_b = label("", 10, "dim")
        self.titel_ab = label("", 10, "dim")
        self.titel_ab.hide()
        spalte_a.addWidget(self.titel_ab)
        spalte_a.addWidget(self.bild_a, 1)
        spalte_b.addWidget(self.titel_b)
        spalte_b.addWidget(self.bild_b, 1)
        bilder.addLayout(spalte_a, 1)
        bilder.addWidget(self._b_seite, 1)
        self._b_seite.hide()
        m.addWidget(flaeche, 1)

        streifen = QHBoxLayout()
        streifen.setSpacing(6)
        streifen.addWidget(label("Gerade gemalt:", 9, "blass", umbruch=False))
        self.streifen = QHBoxLayout()
        self.streifen.setSpacing(6)
        streifen.addLayout(self.streifen)
        streifen.addStretch(1)
        m.addLayout(streifen)

        karte = QFrame()
        karte.setObjectName("promptkarte")
        karte.setStyleSheet(_rahmen("promptkarte").replace("14px", "16px"))
        pk = QHBoxLayout(karte)
        pk.setContentsMargins(16, 12, 12, 12)
        pk.setSpacing(12)
        links = QVBoxLayout()
        links.setSpacing(6)
        oben = QHBoxLayout()
        oben.addWidget(label("✍️ Prompt", 11, "text", fett=True, umbruch=False))
        oben.addStretch(1)
        self.token = label("", 9, "dim", umbruch=False)
        oben.addWidget(self.token)
        links.addLayout(oben)
        self.w["prompt"] = QPlainTextEdit()
        self.w["prompt"].setPlaceholderText("Beschreib dein Bild in ganzen Sätzen (englisch) – Motiv, Details, Licht, "
                                            "Kamera …")
        self.w["prompt"].setFixedHeight(96)
        self.w["prompt"].setStyleSheet(_feld_stil())
        self.w["prompt"].setFont(schrift(10.5))
        self.w["prompt"].textChanged.connect(lambda: self._pruef_uhr.start(600))
        self.w["prompt"].textChanged.connect(self._lora_chips)
        links.addWidget(self.w["prompt"])
        self.funde = label("", 9.5, "warn")
        self.funde.hide()
        links.addWidget(self.funde)
        lora_reihe = QHBoxLayout()
        lora_reihe.setSpacing(6)
        lora_reihe.addWidget(label("🧩", 10, "text", umbruch=False))
        self.lora_reihe = QHBoxLayout()
        self.lora_reihe.setSpacing(6)
        lora_reihe.addLayout(self.lora_reihe)
        self.lora_knopf = Knopf("LoRA", "＋", klein=True)
        self.lora_knopf.setToolTip("Eine freigegebene Krea-LoRA in den Prompt setzen (<lora:name:stärke>)")
        self.lora_knopf.clicked.connect(self._lora_menue)
        lora_reihe.addWidget(self.lora_knopf)
        lora_reihe.addStretch(1)
        links.addLayout(lora_reihe)
        pk.addLayout(links, 1)

        rechts = QVBoxLayout()
        rechts.setSpacing(6)
        self.malen_knopf = Knopf("Malen", "🎨", mitte=True)
        self.malen_knopf.akzent = True
        self.malen_knopf.setFont(schrift(13, fett=True))
        self.malen_knopf.setMinimumSize(200, 52)
        self.malen_knopf.setToolTip("Mit allen Einstellungen malen (ESC hält an)")
        self.malen_knopf.clicked.connect(lambda: self._malen())
        rechts.addWidget(self.malen_knopf)
        self.balken = QProgressBar()
        self.balken.setTextVisible(False)
        self.balken.setFixedHeight(6)
        self.balken.setRange(0, 1)
        self.balken.setValue(0)
        rechts.addWidget(self.balken)
        self.status = label("", 9.5, "dim")
        self.status.setFixedWidth(200)
        rechts.addWidget(self.status)
        reihe = QHBoxLayout()
        ab = Knopf("A/B", "⚖️", klein=True, mitte=True)
        ab.setToolTip("A/B-Vergleich aufklappen: gleicher Seed, eine Einstellung anders")
        ab.clicked.connect(lambda: self._klapp["ab"].oeffnen(True))
        self.stopp_knopf = Knopf("", "⏹", klein=True, mitte=True)
        self.stopp_knopf.setToolTip("Nach dem laufenden Schritt anhalten (ESC)")
        self.stopp_knopf.clicked.connect(lambda: self.senden({"op": "stopp_malen"}))
        self.stopp_knopf.setEnabled(False)
        reihe.addWidget(ab, 1)
        reihe.addWidget(self.stopp_knopf, 1)
        rechts.addLayout(reihe)
        rechts.addStretch(1)
        pk.addLayout(rechts)
        m.addWidget(karte)
        return m

    def _galerie(self) -> QFrame:
        rahmen = QFrame()
        rahmen.setObjectName("galerie")
        rahmen.setStyleSheet(_rahmen("galerie"))
        rahmen.setFixedWidth(2 * GALERIE_SEITE + 84)
        g = QVBoxLayout(rahmen)
        g.setContentsMargins(12, 10, 12, 12)
        g.addWidget(label("🖼 Galerie", 11.5, "text", fett=True))
        self.auswahl_text = label("Strg+Klick: mehrere Bilder wählen", 9, "blass")
        g.addWidget(self.auswahl_text)
        self.raster_knopf = Knopf("Als Raster", "🔲", klein=True, mitte=True)
        self.raster_knopf.setToolTip("Die gewählten Bilder (2–16) zu einem Rasterbild zusammensetzen")
        self.raster_knopf.clicked.connect(self._raster)
        self.raster_knopf.setEnabled(False)
        g.addWidget(self.raster_knopf)
        self.galerie = QListWidget()
        self.galerie.setViewMode(QListView.ViewMode.IconMode)
        self.galerie.setIconSize(QSize(GALERIE_SEITE, GALERIE_SEITE))
        self.galerie.setResizeMode(QListView.ResizeMode.Adjust)
        self.galerie.setMovement(QListView.Movement.Static)
        self.galerie.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.galerie.setSpacing(4)
        self.galerie.setToolTip("Klick zeigt das Bild · Strg+Klick wählt mehrere (für ein Raster)")
        self.galerie.setStyleSheet(f"QListWidget {{ background: transparent; border: none; }}"
                                   f"QListWidget::item:selected {{ background: {FARBE['flaeche_hoch']}; "
                                   f"border: 2px solid {FARBE['lila']}; border-radius: 10px; }}")
        self.galerie.currentItemChanged.connect(self._galerie_gewaehlt)
        self.galerie.itemSelectionChanged.connect(self._auswahl_gewechselt)
        g.addWidget(self.galerie, 1)
        return rahmen

    # -- neue Bedienteile ------------------------------------------------------------------
    def _formate_markieren(self, _w: int = 0) -> None:
        b, h = self.w["breite"].value(), self.w["hoehe"].value()
        for k in self.formate.buttons():
            k.setChecked(k.breite == b and k.hoehe == h)

    def _lora_chips(self) -> None:
        """Chips unter dem Prompt für jede <lora:…> darin: Klick ändert die Stärke, ✕ nimmt sie heraus."""
        while self.lora_reihe.count():
            w = self.lora_reihe.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        for m in _LORA_TAG.finditer(self._prompt()):
            name, st = m.group(1).strip(), (m.group(2) or "").replace(",", ".")
            chip = Knopf(f"{name}  {st.replace('.', ',')}".strip(), "", klein=True)
            chip.aktiv = True
            chip.setToolTip("Klick: Stärke ändern")
            chip.clicked.connect(lambda _=False, n=name: self._lora_staerke(n))
            weg = Knopf("", "✕", klein=True, mitte=True)
            weg.setFixedWidth(28)
            weg.setToolTip(f"{name} aus dem Prompt nehmen")
            weg.clicked.connect(lambda _=False, n=name: self._lora_ersetzen(n, None))
            self.lora_reihe.addWidget(chip)
            self.lora_reihe.addWidget(weg)

    def _lora_ersetzen(self, name: str, staerke: float | None) -> None:
        text = self.w["prompt"].toPlainText()
        neu = f"<lora:{name}:{staerke:g}>" if staerke is not None else ""
        erledigt = []                          # nur das erste Vorkommen dieses Namens – egal, an welcher Stelle

        def tausch(m):
            if not erledigt and m.group(1).strip().lower() == name.lower():
                erledigt.append(True)
                return neu
            return m.group(0)
        text = _LORA_TAG.sub(tausch, text)
        self.w["prompt"].setPlainText(" ".join(text.split(" ")).strip())

    def _lora_staerke(self, name: str) -> None:
        alt = next((float((m.group(2) or "0.8").replace(",", ".")) for m in _LORA_TAG.finditer(self._prompt())
                    if m.group(1).strip().lower() == name.lower()), 0.8)
        wert, ok = QInputDialog.getDouble(self, "🧩 Stärke", f"Stärke für {name}:", alt, -4.0, 4.0, 2)
        if ok:
            self._lora_ersetzen(name, wert)

    def _lora_menue(self) -> None:
        menue = QMenu(self)
        drin = {m.group(1).strip().lower() for m in _LORA_TAG.finditer(self._prompt())}
        motor = "zimage" if self.w["modell"].currentText() in (self.wahl.get("zimage") or []) else "krea"
        passend = [e for e in self.loras if e.get("motor", "krea") == motor]
        for e in passend:
            aktion = menue.addAction(f"{e['name']}  ({float(e.get('staerke') or 0.8):g})")
            aktion.setEnabled(e["name"].lower() not in drin)
            aktion.triggered.connect(lambda _=False, e=e: self._lora_dazu(e))
        if not passend:
            menue.addAction("Keine freigegebene LoRA für dieses Modell – im Controllcenter 🧩 LoRAs freigeben").setEnabled(False)
        menue.exec(self.lora_knopf.mapToGlobal(QPoint(0, self.lora_knopf.height())))

    def _lora_dazu(self, e: dict) -> None:
        text = self.w["prompt"].toPlainText().strip()
        self.w["prompt"].setPlainText(f"<lora:{e['name']}:{float(e.get('staerke') or 0.8):g}> {text}".strip())

    def _auswahl_gewechselt(self) -> None:
        n = len(self.galerie.selectedItems())
        self.auswahl_text.setText(f"{n} ausgewählt" if n > 1 else "Strg+Klick: mehrere Bilder wählen")
        self.raster_knopf.setText(f"Als Raster ({n})" if n > 1 else "Als Raster")
        self.raster_knopf.akzent = n > 1
        self.raster_knopf.setEnabled(n > 1)
        self.raster_knopf.update()

    def _raster(self) -> None:
        pfade = [str(it.data(Qt.ItemDataRole.UserRole) or "") for it in self.galerie.selectedItems()]
        if len(pfade) > 1:
            self.status.setText(f"🔲 setze {len(pfade)} Bilder zusammen …")
            self.senden({"op": "raster", "pfade": pfade})

    def _streifen_dazu(self, pfad: str) -> None:
        if not pfad or pfad in self.verlauf:
            return
        self.verlauf = [pfad] + self.verlauf[:STREIFEN_MAX - 1]
        while self.streifen.count():
            w = self.streifen.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        for p in self.verlauf:
            k = QPushButton()
            k.setFixedSize(46, 60)
            k.setIconSize(QSize(42, 56))
            k.setCursor(Qt.CursorShape.PointingHandCursor)
            k.setToolTip(p)
            k.setStyleSheet(f"QPushButton {{ border: 1px solid {FARBE['rand']}; border-radius: 6px; background: "
                            f"{FARBE['flaeche']}; }} QPushButton:hover {{ border: 1px solid {FARBE['lila']}; }}")
            try:
                k.setIcon(QIcon(vorschau(p, 60)))
            except Exception:
                pass
            k.clicked.connect(lambda _=False, p=p: self._zeigen(p))
            self.streifen.addWidget(k)

    def _zeigen(self, pfad: str) -> None:
        self.bild_b.hide()
        self.titel_ab.hide()
        self.titel_b.setText("")
        self._b_seite.hide()
        self.bild_a.zeigen(pfad)
        self.letztes = pfad

    def _ordner(self) -> None:
        if (pfad := self._gezeigt()):
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(pfad)))

    # -- Felder ----------------------------------------------------------------------------
    def _prompt(self) -> str:
        return self.w["prompt"].toPlainText().strip()

    def einst_lesen(self) -> dict:
        d = {}
        for feld, w in self.w.items():
            if isinstance(w, QPlainTextEdit):
                d[feld] = " ".join(w.toPlainText().split())
            elif isinstance(w, QComboBox):
                d[feld] = w.currentText()
            elif isinstance(w, QCheckBox):
                d[feld] = w.isChecked()
            else:
                d[feld] = w.value()
        return d

    def wert_setzen(self, feld: str, wert) -> bool:
        w = self.w.get(feld)
        if w is None or wert is None:
            return False
        if isinstance(w, QPlainTextEdit):
            w.setPlainText(str(wert))
        elif isinstance(w, QComboBox):
            if w.findText(str(wert)) < 0:
                return False
            w.setCurrentText(str(wert))
        elif isinstance(w, QCheckBox):
            w.setChecked(bool(wert))
        elif isinstance(w, QSpinBox):
            w.setValue(int(wert))
        else:
            w.setValue(float(wert))
        return True

    def einst_setzen(self, einst: dict) -> None:
        for feld, wert in sorted((einst or {}).items(), key=lambda x: x[0] != "modell"):   # bringt eigene Werte mit
            self.wert_setzen(feld, wert)

    def _modell_gewechselt(self, neu: str) -> None:
        alt, self._modell_alt = self._modell_alt, neu
        motor = "zimage" if neu in (self.wahl.get("zimage") or []) else "krea"
        self.modell_chip.setText(f"{AT.MOTOR_NAMEN[motor]} · {neu}" if neu else "Krea 2")
        if (bereich := (self.wahl.get("shift") or {}).get(motor)):
            self.w["shift"].setRange(*bereich)
        for feld, wert in AT.beim_wechsel(self.wahl, alt, neu).items():
            self.wert_setzen(feld, wert)

    def _auswahl_setzen(self, wahl: dict) -> None:
        self.wahl = wahl or {}
        for feld, schluessel in (("modell", "modelle"), ("text", "text"), ("vae", "vae"), ("sampler", "sampler"),
                                 ("zeitplan", "zeitplan")):
            box = self.w[feld]
            alt = box.currentText()
            box.blockSignals(True)
            box.clear()
            box.addItems([str(x) for x in self.wahl.get(schluessel) or []])
            if alt:
                box.setCurrentText(alt)
            box.blockSignals(False)
        bereich = self.wahl.get("bereich") or {}
        for feld in ("schritte", "cfg", "shift"):
            lo, hi = (bereich.get(feld) or [0, 100])[:2]
            self.w[feld].setRange(lo, hi)
        self._modell_gewechselt(self.w["modell"].currentText())     # beim Füllen ruhte sein Signal
        self._ab_feld_gewechselt()

    def _ab_feld_gewechselt(self, _i: int = 0) -> None:
        feld = self.ab_feld.currentData()
        art = AT.FELDER.get(feld, ("text",))
        self.ab_wert.clear()
        if art[0] == "wahl":
            self.ab_wert.addItems([str(x) for x in self.wahl.get(art[1]) or []])
        elif art[0] == "bool":
            self.ab_wert.addItems(["true", "false"])
        self.ab_wert.setEditText("" if art[0] not in ("wahl", "bool") else self.ab_wert.currentText())

    # -- Malen -----------------------------------------------------------------------------
    def _malen(self, ab: dict | None = None) -> bool:
        if self.malt:
            self.status.setText("Es malt gerade schon – ESC hält an.")
            return False
        if not self._prompt():
            self.status.setText("✍️ Erst einen Prompt schreiben.")
            return False
        auftrag = {"op": "malen", "einst": self.einst_lesen()}
        if ab:
            auftrag["ab"] = ab
        self.senden(auftrag)
        return True

    def _ab_malen(self, feld: str | None = None, wert=None) -> bool:
        feld = feld or self.ab_feld.currentData()
        wert = self.ab_wert.currentText() if wert is None else wert
        if str(wert).strip() == "":
            self.status.setText("⚖️ Für B fehlt noch der Wert.")
            return False
        return self._malen({"feld": feld, "wert": wert})

    def _anhalten(self) -> None:
        if self.malt:
            self.senden({"op": "stopp_malen"})
        self.nemi.anhalten()
        self.angehalten.emit()

    def _urteil(self, wertung: str) -> None:
        pfad = self._gezeigt()
        if pfad:
            self.senden({"op": "urteil", "pfad": pfad, "wertung": wertung})

    def _gezeigt(self) -> str:
        return self.bild_a.pfad if not self.bild_b.isVisible() else (self.letztes or self.bild_a.pfad)

    def _oeffnen(self) -> None:
        if (pfad := self._gezeigt()):
            QDesktopServices.openUrl(QUrl.fromLocalFile(pfad))

    def _uebernehmen(self) -> None:
        """Prompt und Einstellungen aus den Angaben des gezeigten Bildes links eintragen."""
        pfad = self._gezeigt()
        if not pfad:
            return
        leser = QImageReader(pfad)
        meta = {k: leser.text(k) for k in BILD_ANGABEN if leser.text(k)}
        felder = AT.angaben_lesen(meta)
        if not felder:
            self.status.setText("Dieses Bild trägt keine Angaben.")
            return
        gesetzt = [NAMEN.get(f, f) for f, wert in felder.items() if self.wert_setzen(f, wert)]
        if (gegen := meta.get("negative_prompt") or meta.get("neg")):
            self.wert_setzen("negativ", gegen)
        self.status.setText("↩ Übernommen: " + ", ".join(gesetzt))

    # -- Vorlagen --------------------------------------------------------------------------
    def _vorlagen_setzen(self, vorlagen: dict) -> None:
        """Vorlagen als Chips im Kopf; sind es mehr als VORLAGEN_CHIPS, gibt es dazu die Liste mit allen."""
        self.vorlagen = vorlagen if isinstance(vorlagen, dict) else {}
        self.vorlagen_box.blockSignals(True)
        self.vorlagen_box.clear()
        self.vorlagen_box.addItem("📋 alle …", "")
        for name in sorted(self.vorlagen):
            self.vorlagen_box.addItem(name, name)
        self.vorlagen_box.blockSignals(False)
        self.vorlagen_box.setVisible(len(self.vorlagen) > VORLAGEN_CHIPS)
        while self.vorlagen_reihe.count():
            w = self.vorlagen_reihe.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        for name in sorted(self.vorlagen)[:VORLAGEN_CHIPS]:
            chip = Knopf(name, "", klein=True)
            chip.setToolTip(f"Vorlage „{name}“ übernehmen (Prompt und Seed bleiben)")
            chip.clicked.connect(lambda _=False, n=name: self._vorlage_chip(n))
            self.vorlagen_reihe.addWidget(chip)
        if not self.vorlagen:
            self.vorlagen_reihe.addWidget(label("noch keine", 9.5, "blass", umbruch=False))

    def _vorlage_chip(self, name: str) -> None:
        i = self.vorlagen_box.findData(name)
        if i >= 0:
            self.vorlagen_box.setCurrentIndex(i)
            self._vorlage_gewaehlt(i)

    def _vorlage_gewaehlt(self, _i: int) -> None:
        name = self.vorlagen_box.currentData()
        if name and name in self.vorlagen:
            self.einst_setzen(self.vorlagen[name])
            self.status.setText(f"📋 Vorlage „{name}“ übernommen.")
            for i in range(self.vorlagen_reihe.count()):
                w = self.vorlagen_reihe.itemAt(i).widget()
                if isinstance(w, Knopf):
                    w.aktiv = w.text() == name
                    w.update()

    def _vorlage_merken(self) -> None:
        name, ok = QInputDialog.getText(self, "💾 Vorlage merken", "Name der Vorlage (z. B. „Euler fein“):")
        if ok and name.strip():
            self.senden({"op": "vorlage", "name": name.strip(), "einst": self.einst_lesen()})

    def _vorlage_loeschen(self) -> None:
        name = self.vorlagen_box.currentData()
        if name and QMessageBox.question(self, "🗑 Vorlage löschen", f"Die Vorlage „{name}“ löschen?") == \
                QMessageBox.StandardButton.Yes:
            self.senden({"op": "vorlage", "name": name, "loeschen": True})

    def _als_standard(self) -> None:
        if QMessageBox.question(self, "⭐ Als Standard", "Diese Einstellungen für alle Bilder mit diesem Motor "
                                                         "übernehmen – auch für die KI im Chat?") == \
                QMessageBox.StandardButton.Yes:
            self.senden({"op": "als_standard", "einst": self.einst_lesen()})

    # -- Galerie ---------------------------------------------------------------------------
    def _galerie_setzen(self, bilder: list) -> None:
        aktuell = self.galerie.currentItem().data(Qt.ItemDataRole.UserRole) if self.galerie.currentItem() else ""
        self.galerie.blockSignals(True)
        self.galerie.clear()
        self._laden = []
        for b in bilder or []:
            it = QListWidgetItem(str(b.get("zeit") or ""))
            it.setData(Qt.ItemDataRole.UserRole, str(b.get("pfad") or ""))
            it.setData(URTEIL_ROLLE, str(b.get("urteil") or ""))
            it.setToolTip(str(b.get("pfad") or ""))
            it.setSizeHint(QSize(GALERIE_SEITE + 8, GALERIE_SEITE + 26))
            self.galerie.addItem(it)
            self._laden.append(it)
            if it.data(Qt.ItemDataRole.UserRole) == aktuell:
                self.galerie.setCurrentItem(it)
        self.galerie.blockSignals(False)
        self._lade_uhr.start(30)

    def _vorschau_laden(self) -> None:
        for _ in range(LADEN_JE_TAKT):
            if not self._laden:
                self._lade_uhr.stop()
                return
            it = self._laden.pop(0)
            try:
                it.setIcon(QIcon(mit_urteil(vorschau(it.data(Qt.ItemDataRole.UserRole), GALERIE_SEITE),
                                            it.data(URTEIL_ROLLE))))
            except RuntimeError:                           # Eintrag inzwischen weg
                pass

    def _bewertet(self, pfad: str, urteil: str) -> None:
        """Nach 👍/👎: das Zeichen auf dem Vorschaubild dieses Bildes sofort zeigen."""
        for i in range(self.galerie.count()):
            it = self.galerie.item(i)
            if it.data(Qt.ItemDataRole.UserRole) == pfad:
                it.setData(URTEIL_ROLLE, urteil)
                if it not in self._laden:              # noch nicht geladen: kommt beim Laden mit Zeichen
                    it.setIcon(QIcon(mit_urteil(vorschau(pfad, GALERIE_SEITE), urteil)))
                break

    def _galerie_gewaehlt(self, it, _alt=None) -> None:
        if it is None:
            return
        self._zeigen(str(it.data(Qt.ItemDataRole.UserRole) or ""))
        self.titel_a.setText("")

    # -- KI: bedient das Atelier sichtbar ----------------------------------------------------
    def _kontext(self) -> dict:
        return {"app": "atelier", "einst": self.einst_lesen(), "letztes": self.letztes, "vergleich": self.vergleich}

    def _aktion(self, ev: dict) -> None:
        """Werkzeug der KI: erst fliegt der Geist-Zeiger zum Feld, dann wird es gesetzt (oder gemalt)."""
        nr, schritt = ev.get("id"), ev.get("schritt")
        aktion = ev.get("aktion") if isinstance(ev.get("aktion"), dict) else {}
        tool = aktion.get("tool")

        def melden(ok: bool, text: str) -> None:
            self.senden({"op": "ergebnis", "id": nr, "schritt": schritt, "ok": ok, "text": text,
                         "kontext": self._kontext()})

        if self.nemi.laufend != nr:
            melden(False, "Der Auftrag läuft nicht mehr.")
            return
        feld = str(aktion.get("feld") or "")
        if tool == "einstellen":
            ziel = self.w.get(feld)
            if ziel is None:
                melden(False, f"Das Feld '{feld}' gibt es nicht.")
                return
            if feld in self._klapp_von:                      # zugeklappt: erst aufklappen, dann zeigen
                self._klapp[self._klapp_von[feld]].oeffnen(True)
            self._hin(ziel, f"{NAMEN.get(feld, feld)} …")
            QTimer.singleShot(FLUG_MS + PAUSE_MS, self, lambda: melden(*(
                (True, f"{NAMEN.get(feld, feld)} = {str(aktion.get('wert'))[:200]}")
                if self.wert_setzen(feld, aktion.get("wert")) else (False, f"{feld}: Wert passt nicht."))))
            return
        if tool in ("malen", "vergleichen"):
            if self.malt:
                melden(False, "Es malt gerade schon.")
                return
            if tool == "vergleichen":
                self._klapp["ab"].oeffnen(True)
            self._hin(self.malen_knopf if tool == "malen" else self.ab_knopf,
                      "malt …" if tool == "malen" else "vergleicht …")

            def los():
                if tool == "vergleichen":
                    i = self.ab_feld.findData(feld)
                    if i >= 0:
                        self.ab_feld.setCurrentIndex(i)
                    self.ab_wert.setEditText(str(aktion.get("wert")))
                    gestartet = self._ab_malen(feld, aktion.get("wert"))
                else:
                    gestartet = self._malen()
                if gestartet:
                    self.warten = (nr, schritt)
                else:
                    melden(False, self.status.text() or "Malen ging nicht.")
            QTimer.singleShot(FLUG_MS + PAUSE_MS, self, los)
            return
        melden(False, f"'{tool}' gibt es im Fenster nicht.")

    def _hin(self, ziel: QWidget, text: str) -> None:
        punkt = ziel.mapTo(self, QPoint(min(40, ziel.width() // 2), ziel.height() // 2))
        self.zeiger.fliegen(punkt, text)
        QTimer.singleShot(FLUG_MS + 2500, self.zeiger, self.zeiger.ausblenden)

    # -- Ereignisse der Sitzung ------------------------------------------------------------
    def senden(self, auftrag: dict) -> None:
        if self.leitung is None:
            self.status.setText("Nicht mit NemiCLI verbunden – im Terminal /atelier eingeben.")
            return
        self.leitung.senden(auftrag)

    def _ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        if t == "stand":
            self._auswahl_setzen(ev.get("auswahl") or {})
            self.einst_setzen(ev.get("einst") or {})
            self._vorlagen_setzen(ev.get("vorlagen") or {})
            self.loras = [e for e in ev.get("loras") or [] if isinstance(e, dict) and e.get("name")]
            self.nemi.stand(str(ev.get("name") or ""), bool(ev.get("modell")), ev.get("gesichter"))
            fehlt = str(ev.get("fehlt") or "")
            self.zustand.setText(f"⚠ {fehlt}" if fehlt else "")
            self.malen_knopf.setEnabled(not fehlt)
        elif t == "galerie":
            self._galerie_setzen(ev.get("bilder") or [])
        elif t == "bewertet":
            self._bewertet(str(ev.get("pfad") or ""), str(ev.get("urteil") or ""))
        elif t == "vorlagen":
            self._vorlagen_setzen(ev.get("vorlagen") or {})
        elif t == "geprueft":
            zuviel = int(ev.get("zuviel") or 0)
            self.token.setText(f"{ev.get('token', 0)} / {ev.get('max', 512)} Token"
                               + (f" – {zuviel} fallen weg ✂" if zuviel else ""))
            funde = [str(f) for f in ev.get("funde") or []]
            self.funde.setText("🔨 " + "\n🔨 ".join(funde) if funde else "")
            self.funde.setVisible(bool(funde))
        elif t == "malt":
            self._malt(bool(ev.get("an")), ev)
        elif t == "fortschritt":
            von, schritt = int(ev.get("von") or 0), int(ev.get("schritt") or 0)
            if von:
                self.balken.setRange(0, von)
                self.balken.setValue(schritt)
            self.status.setText(str(ev.get("text") or ""))
        elif t == "bild":
            self._bild(str(ev.get("pfad") or ""), ev.get("seite"), ev.get("einst") or {})
        elif t == "fertig":
            self.status.setText(str(ev.get("text") or ""))
            if self.warten is not None:
                nr, schritt = self.warten
                self.warten = None
                self.senden({"op": "ergebnis", "id": nr, "schritt": schritt, "ok": bool(ev.get("ok")),
                             "text": str(ev.get("text") or ""), "kontext": self._kontext()})
        elif t == "hinweis":
            self.status.setText(str(ev.get("text") or ""))
        elif t == "aktion":
            self._aktion(ev)
        elif t == "status":
            self.nemi.status(ev.get("id"), str(ev.get("text") or ""))
        elif t == "antwort":
            self.nemi.antwort(ev.get("id"), str(ev.get("text") or ""), geaendert=True)
        elif t == "fehler":
            self.nemi.fehler(ev.get("id"), str(ev.get("text") or ""))
            self.zeiger.ausblenden()
        elif t == "vorne":
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def _malt(self, an: bool, ev: dict) -> None:
        self.malt = an
        self.nemi.kugel.arbeiten(an, "malen")               # Ring dreht, solange ein Bild entsteht
        self.malen_knopf.setEnabled(not an)
        self.ab_knopf.setEnabled(not an)
        self.stopp_knopf.setEnabled(an)
        if an:
            self.balken.setRange(0, 0)                      # läuft, Schritte kommen gleich
            if ev.get("seed") is not None:
                self.seed_zuletzt = int(ev["seed"])
            if ev.get("vergleich"):
                self.vergleich = {}
                self.bild_a.leeren("A malt …")
                self.bild_b.leeren("B wartet …")
                self.bild_b.show()
                self._b_seite.show()
                self.titel_ab.show()
        else:
            self.balken.setRange(0, 1)
            self.balken.setValue(1)

    def _bild(self, pfad: str, seite, einst: dict) -> None:
        if not pfad:
            return
        self.letztes = pfad
        self._streifen_dazu(pfad)
        if seite in ("A", "B"):
            feld = self.ab_feld.currentData()
            (self.bild_a if seite == "A" else self.bild_b).zeigen(pfad)
            (self.titel_ab if seite == "A" else self.titel_b).setText(
                f"{seite}: {NAMEN.get(feld, feld)} = {einst.get(feld, '')}")
            self.vergleich[seite] = pfad
            self.vergleich["feld"] = feld
            self.vergleich[f"wert_{seite}"] = einst.get(feld)
        else:
            self._zeigen(pfad)
            self.titel_a.setText(f"Seed {einst.get('seed', '')} · {einst.get('sampler', '')} · "
                                 f"{einst.get('zeitplan', '')} · {einst.get('schritte', '')} Schritte"
                                 if einst else "")

    def _getrennt(self) -> None:
        self.leitung = None
        self.status.setText("Verbindung zur Sitzung getrennt – im Terminal /atelier neu öffnen.")
        self.nemi.kugel.arbeiten(False, "malen")
        self.nemi.fehler(self.nemi.laufend, "Verbindung zur Sitzung getrennt.")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.nemi.anordnen()

    def showEvent(self, e):
        super().showEvent(e)
        self.nemi.anordnen()
