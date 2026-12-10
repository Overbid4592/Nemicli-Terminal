"""cockpit_fenster.py – 🧭 Cockpit als eigenes Fenster (`--cockpit`, F3 im Terminal).

Startet aus der Sitzung (ui/cockpit.py) und verbindet sich über gui_bruecke. Die Sitzung schickt einmal je Sekunde
die Werte (Grafikkarte, Tempo, Kontext, Hintergrund-Aufgaben, Todo, Wache). Das Fenster nimmt beim Öffnen nicht den
Fokus – im Terminal wird einfach weitergetippt. Position, Größe und „immer im Vordergrund“ merkt sich die Sitzung.
"""
from __future__ import annotations

from gui_fenster import FARBE, _dunkler_rahmen, app_vorbereiten, label, leitung_oeffnen, schrift
from PySide6.QtCore import QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QPushButton, QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

GRUEN, GELB, ROT = "#5fd38d", "#ffb454", "#ff6b6b"
TUERKIS, ORANGE, PINK, GOLD, BLAU = "#3ddbc8", "#f5a54a", "#f472b6", "#f2c94c", "#60a5fa"
GROESSE = (420, 780)
MERKEN_MS = 1500                     # so lange nach dem letzten Verschieben wird die Lage gemerkt


def ampel(anteil: float) -> str:
    return GRUEN if anteil < 0.6 else GELB if anteil < 0.85 else ROT


def tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M".replace(".", ",")
    return f"{n / 1000:.1f}k".replace(".", ",")


class Balken(QWidget):
    """Runder Fortschrittsbalken (0..1) in einer Farbe."""

    def __init__(self, farbe_: str = TUERKIS):
        super().__init__()
        self.anteil, self.farbe = 0.0, farbe_
        self.setFixedHeight(12)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def setzen(self, anteil: float, farbe_: str | None = None) -> None:
        self.anteil = max(0.0, min(1.0, float(anteil)))
        if farbe_:
            self.farbe = farbe_
        self.update()

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        r = QRectF(self.rect())
        p.setBrush(QColor(FARBE["flaeche_hell"]))
        p.drawRoundedRect(r, 5, 5)
        if self.anteil > 0:
            p.setBrush(QColor(self.farbe))
            p.drawRoundedRect(QRectF(r.x(), r.y(), max(r.height(), r.width() * self.anteil), r.height()), 5, 5)


class Kurve(QWidget):
    """Kleine Säulen für das Tempo der letzten Antworten."""

    def __init__(self):
        super().__init__()
        self.werte: list[float] = []
        self.setFixedSize(110, 26)

    def setzen(self, werte: list) -> None:
        self.werte = [max(0.0, float(w)) for w in werte][-14:]
        self.update()

    def paintEvent(self, _ev) -> None:
        if not self.werte:
            return
        p = QPainter(self)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(TUERKIS))
        oben = max(self.werte) or 1.0
        breite = self.width() / 14
        for i, w in enumerate(self.werte):
            h = max(2.0, w / oben * self.height())
            p.drawRect(QRectF(i * breite + 1, self.height() - h, breite - 3, h))


class Karte(QFrame):
    """Abgerundete Karte mit farbigem Titel; `klick` macht sie anklickbar."""

    def __init__(self, titel: str, farbe_: str, klick=None):
        super().__init__()
        self.setObjectName("karte")
        self.klick = klick
        if klick is not None:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(14, 10, 14, 12)
        self.lay.setSpacing(6)
        kopf = label(titel, 11.5, "text", fett=True)
        kopf.setStyleSheet(f"color: {farbe_};")
        self.lay.addWidget(kopf)

    def mousePressEvent(self, ev) -> None:
        if self.klick is not None and ev.button() == Qt.MouseButton.LeftButton:
            self.klick()
        super().mousePressEvent(ev)


def _zeile(*widgets) -> QHBoxLayout:
    z = QHBoxLayout()
    z.setSpacing(10)
    for w in widgets:
        if w is None:
            z.addStretch(1)
        else:
            z.addWidget(w)
    return z


def _stil() -> str:
    return f"""
QWidget#cockpit {{ background: {FARBE['grund']}; }}
QFrame#karte {{ background: {FARBE['flaeche']}; border: 1px solid {FARBE['rand']}; border-radius: 10px; }}
QFrame#karte QLabel {{ background: transparent; border: none; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}
QPushButton#pin {{ background: transparent; border: 1px solid {FARBE['rand']}; border-radius: 8px;
    color: {FARBE['dim']}; padding: 3px 9px; }}
QPushButton#pin:checked {{ border-color: {FARBE['cyan']}; color: {FARBE['cyan']}; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: {FARBE['rand']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
"""


class Cockpit(QWidget):
    def __init__(self, leitung=None):
        super().__init__(None, Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setObjectName("cockpit")
        self.setWindowTitle("🧭 NemiCLI Cockpit")
        self.setStyleSheet(_stil())
        self.resize(*GROESSE)
        self.leitung = leitung
        self._lage_da = False
        self._merken = QTimer(self, singleShot=True, interval=MERKEN_MS, timeout=self._lage_senden)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 10)
        lay.setSpacing(10)
        self.pin = QPushButton("📌 oben")
        self.pin.setObjectName("pin")
        self.pin.setCheckable(True)
        self.pin.setChecked(True)
        self.pin.setFont(schrift(9.5))
        self.pin.setToolTip("Immer im Vordergrund")
        self.pin.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.pin.toggled.connect(self._oben_setzen)
        lay.addLayout(_zeile(label("🧭 NemiCLI Cockpit", 14, "text", fett=True), None, self.pin))

        flaeche = QScrollArea()
        flaeche.setWidgetResizable(True)
        flaeche.setFrameShape(QFrame.Shape.NoFrame)
        flaeche.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        innen = QWidget()
        self.karten = QVBoxLayout(innen)
        self.karten.setContentsMargins(0, 0, 4, 0)
        self.karten.setSpacing(10)
        flaeche.setWidget(innen)
        lay.addWidget(flaeche, 1)

        # Grafikkarte
        self.k_gpu = Karte("🎮 Grafikkarte", TUERKIS)
        self.vram, self.last = Balken(), Balken(TUERKIS)
        self.vram_text, self.last_text = label("", 10, umbruch=False), label("", 10, umbruch=False)
        self.gpu_name = label("", 9, "dim")
        for name, balken, text in (("VRAM", self.vram, self.vram_text), ("Last", self.last, self.last_text)):
            vorne = label(name, 10, "dim", umbruch=False)
            vorne.setFixedWidth(42)                                # beide Balken beginnen bündig
            self.k_gpu.lay.addLayout(_zeile(vorne, balken, text))
        self.k_gpu.lay.addWidget(self.gpu_name)
        # Tempo
        self.k_tempo = Karte("⚡ Tempo", ORANGE)
        self.tempo_text, self.kurve = label("noch keine Antwort", 10, umbruch=False), Kurve()
        self.k_tempo.lay.addLayout(_zeile(self.tempo_text, None, self.kurve))
        # Kontext
        self.k_kontext = Karte("🧠 Kontext", PINK)
        self.kontext, self.kontext_text = Balken(GRUEN), label("–", 10, umbruch=False)
        self.modell = label("", 9, "dim")
        self.k_kontext.lay.addLayout(_zeile(self.kontext, self.kontext_text))
        self.k_kontext.lay.addWidget(self.modell)
        # Hintergrund
        self.k_hg = Karte("⏳ Im Hintergrund", GOLD)
        self.hg_text, self.hg_stand, self.hg_balken = label("", 10), label("", 9, "dim"), Balken(FARBE["lila"])
        for w in (self.hg_text, self.hg_stand, self.hg_balken):
            self.k_hg.lay.addWidget(w)
        # Todo
        self.k_todo = Karte("📋 Todo", FARBE["lila"])
        self.todo_text = label("", 10)
        self.k_todo.lay.addWidget(self.todo_text)
        # Wache
        self.k_wache = Karte("🛡 Wache", BLAU, klick=lambda: self._klick("wache"))
        self.wache_text = label("", 10)
        self.k_wache.lay.addWidget(self.wache_text)
        self.k_wache.lay.addWidget(label("Klick öffnet das Wache-Fenster", 9, "dim"))

        for k in (self.k_gpu, self.k_tempo, self.k_kontext, self.k_hg, self.k_todo, self.k_wache):
            self.karten.addWidget(k)
        self.karten.addStretch(1)
        for k in (self.k_hg, self.k_todo, self.k_wache):
            k.hide()
        lay.addWidget(label("F3 im Terminal öffnet und schließt das Fenster", 9, "blass"))

        if leitung is not None:
            leitung.ereignis.connect(self._ereignis)
            leitung.getrennt.connect(QApplication.quit)
            leitung.senden({"op": "laden"})

    # -- Sitzung ---------------------------------------------------------------------
    def _ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        if t == "stand":
            self.zeigen(ev)
        elif t == "lage":
            self._lage_setzen(ev.get("lage"), bool(ev.get("oben", True)))
        elif t == "schliessen":
            self.close()

    def _klick(self, ziel: str) -> None:
        if self.leitung is not None:
            self.leitung.senden({"op": "klick", "ziel": ziel})

    # -- Anzeige ---------------------------------------------------------------------
    def zeigen(self, d: dict) -> None:
        g = d.get("gpu")
        if g:
            anteil = g["belegt"] / max(1, g["gesamt"])
            self.vram.setzen(anteil, ampel(anteil))
            self.vram_text.setText(f"{g['belegt'] / 2**30:.1f} / {g['gesamt'] / 2**30:.0f} GB".replace(".", ","))
            self.last.setzen(g["last"] / 100)
            self.last_text.setText(f"{g['last']} %  {g['temp']}°")
            self.gpu_name.setText(str(g.get("name") or ""))
        else:
            self.gpu_name.setText("keine NVIDIA-Karte erkannt")

        tempo = d.get("tempo") or {}
        teile = []
        if tempo.get("jetzt"):
            teile.append(f"jetzt {tempo['jetzt']:.0f}")
        if tempo.get("zuletzt") is not None:
            teile.append(f"zuletzt {tempo['zuletzt']:.0f} · Mittel {tempo['mittel']:.0f}")
        self.tempo_text.setText(" · ".join(teile) + " tok/s" if teile else "noch keine Antwort")
        self.kurve.setzen(tempo.get("verlauf") or [])

        k = d.get("kontext") or {}
        if k.get("gesamt"):
            anteil = k["voll"] / k["gesamt"]
            self.kontext.setzen(anteil, ampel(anteil))
            self.kontext_text.setText(f"{tokens(k['voll'])} / {tokens(k['gesamt'])}")
        self.modell.setText(k.get("modell") or "")

        aufgaben = d.get("aufgaben") or []
        self.k_hg.setVisible(bool(aufgaben))
        if aufgaben:
            self.hg_text.setText("\n".join(f"#{a.get('nr')} {a.get('titel')}" for a in aufgaben))
            self.hg_stand.setText(d.get("fortschritt") or "")
            self.hg_stand.setVisible(bool(d.get("fortschritt")))
            self.hg_balken.setVisible(d.get("anteil") is not None)
            if d.get("anteil") is not None:
                self.hg_balken.setzen(d["anteil"])

        todo = d.get("todo") or {}
        self.k_todo.setVisible(bool(todo.get("punkte")))
        if todo.get("punkte"):
            self.k_todo.lay.itemAt(0).widget().setText(f"📋 Todo  {todo['erledigt']}/{todo['gesamt']}")
            self.todo_text.setText("\n".join(([f"🎯 {todo['ziel']}"] if todo.get("ziel") else [])
                                             + [f"{p['zeichen']} {p['text']}" for p in todo["punkte"]]))

        self.k_wache.setVisible(bool(d.get("wache")))
        self.wache_text.setText(d.get("wache") or "")

    # -- Lage ------------------------------------------------------------------------
    def _lage_setzen(self, lage, oben: bool) -> None:
        self.pin.blockSignals(True)
        self.pin.setChecked(oben)
        self.pin.blockSignals(False)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, oben)
        rechteck = QRect(*lage) if lage else None
        if rechteck is None or not any(s.availableGeometry().intersects(rechteck)
                                       for s in QGuiApplication.screens()):
            frei = QGuiApplication.primaryScreen().availableGeometry()
            rechteck = QRect(frei.right() - GROESSE[0] - 16, frei.top() + 40, *GROESSE)
        self.setGeometry(rechteck)
        self._lage_da = True
        self.show()

    def _oben_setzen(self, an: bool) -> None:
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, an)
        self.show()
        self._lage_senden()

    def _lage_senden(self) -> None:
        if self.leitung is None or not self._lage_da:
            return
        r = self.geometry()
        self.leitung.senden({"op": "lage", "x": r.x(), "y": r.y(), "breite": r.width(), "hoehe": r.height(),
                             "oben": self.pin.isChecked()})

    def moveEvent(self, ev) -> None:
        super().moveEvent(ev)
        if self._lage_da:
            self._merken.start()

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        if self._lage_da:
            self._merken.start()

    def closeEvent(self, ev) -> None:
        self._lage_senden()
        super().closeEvent(ev)
        QTimer.singleShot(200, QApplication.quit)          # die Lage geht noch über die Leitung


def starten() -> int:
    app = app_vorbereiten("NemiCLI.Cockpit")
    leitung = leitung_oeffnen("F3")
    if leitung is None:
        return 1
    fenster = Cockpit(leitung)
    _dunkler_rahmen(fenster)
    QTimer.singleShot(1500, lambda: fenster._lage_da or fenster._lage_setzen(None, True))   # Sitzung antwortet nicht
    return app.exec()
