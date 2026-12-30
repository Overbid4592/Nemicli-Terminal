"""netz_seite.py – 🕸 Wissensnetz im Controllcenter: Sternenkarte der Notizen mit Lesen, Schreiben und Suchen.

Die Daten kommen aus der Sitzung (Ereignis „netz“, tools/wissensnetz.py). Gezeichnet wird mit QPainter; die Karte
ordnet sich mit Kräften und steht dann still – ohne Bewegung wird nichts neu gezeichnet.
"""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLineEdit, QMessageBox, QPlainTextEdit, QVBoxLayout, QWidget,
                               QScrollArea, QFrame)

from design import FARBE, schrift
from gui_fenster import Knopf, label

FARBEN = {"werkzeug": "#22d3ee", "bild": "#f472b6", "loesung": "#34d399", "fehler": "#fb923c", "anleitung": "#a78bfa",
          "wissen": "#60a5fa"}
STERNE_MAX = 600                       # so viele Notizen zeigt die Karte auf einmal (meistgenutzte und neueste)
SCHRITTE = 170                         # Schritte, bis sich die Karte geordnet hat
ZOOM_MIN, ZOOM_MAX = 0.25, 4.0


class Sternenkarte(QWidget):
    """Notizen als Sterne, Verbindungen als Linien. Ziehen verschiebt, das Mausrad vergrößert, ein Klick wählt."""
    gewaehlt = Signal(int)

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setMinimumSize(320, 320)
        self.notizen: dict[int, dict] = {}
        self.kanten: list[tuple[int, int, float]] = []
        self.ort: dict[int, list[float]] = {}
        self.auswahl, self.unter_maus = 0, 0
        self.treffer: set[int] | None = None               # Suche: diese leuchten, der Rest tritt zurück
        self.zoom, self.schub = 1.0, QPointF(0, 0)
        self._griff: QPointF | None = None
        self._gezogen = False
        self._selbst = False                               # der Nutzer hat die Ansicht selbst gewählt
        self._schritt = SCHRITTE
        self._uhr = QTimer(self)
        self._uhr.setInterval(16)
        self._uhr.timeout.connect(self._bewegen)
        zufall = random.Random(7)
        self._himmel = [(zufall.random(), zufall.random(), zufall.uniform(0.4, 1.3), zufall.randint(25, 110))
                        for _ in range(170)]

    # -- Daten und Ordnung ----------------------------------------------------------------
    def setzen(self, notizen: list[dict], kanten: list) -> None:
        zeigen = sorted(notizen, key=lambda n: (-(n.get("genutzt") or 0), -(n.get("geaendert") or 0)))[:STERNE_MAX]
        neu = {int(n["id"]): n for n in zeigen}
        gewachsen = neu.keys() != self.notizen.keys()
        self.notizen = neu
        self.kanten = [(a, b, s) for a, b, s in kanten if a in neu and b in neu]
        self.ort = {i: o for i, o in self.ort.items() if i in neu}
        for i in neu:
            if i not in self.ort:                             # neben einem Nachbarn auftauchen, sonst im Kreis
                nachbar = next((b if a == i else a for a, b, _s in self.kanten
                                if i in (a, b) and (b if a == i else a) in self.ort), None)
                w = random.Random(i).uniform(0, math.tau)
                r = 40 if nachbar else 30 + 22 * math.sqrt(len(neu))
                x, y = self.ort[nachbar] if nachbar else (0.0, 0.0)
                self.ort[i] = [x + r * math.cos(w), y + r * math.sin(w)]
        if self.auswahl not in neu:
            self.auswahl = 0
        if gewachsen:
            self._schritt = 0
            self._uhr.start()
        self.update()

    def ordnen(self) -> None:
        """Alle Schritte auf einmal (für Tests und Fotos)."""
        while self._schritt < SCHRITTE:
            self._kraefte()
        self._uhr.stop()

    def _bewegen(self) -> None:
        if self._schritt >= SCHRITTE or not self.isVisible():
            self._uhr.stop()
            return
        self._kraefte()
        self.update()

    def showEvent(self, e):
        super().showEvent(e)
        if self._schritt < SCHRITTE:
            self._uhr.start()

    def _kraefte(self) -> None:
        import numpy as np
        if not self.ort:
            self._schritt = SCHRITTE
            return
        ids = list(self.ort)
        platz = {i: n for n, i in enumerate(ids)}
        ort = np.array([self.ort[i] for i in ids], dtype=float)
        weg = ort[:, None, :] - ort[None, :, :]                  # alle stoßen sich ab, Verbundene ziehen sich an
        d2 = (weg ** 2).sum(axis=2) + 0.01
        f = np.where(d2 > 90_000, 0.0, 2600 / d2 ** 1.5)
        kraft = (weg * f[:, :, None]).sum(axis=1) - ort * 0.006
        for a, b, s in self.kanten:
            i, j = platz[a], platz[b]
            v = ort[j] - ort[i]
            d = math.hypot(v[0], v[1]) + 0.01
            zug = v * ((d - (115 - 45 * s)) * 0.035 / d)
            kraft[i] += zug
            kraft[j] -= zug
        ruhe = 14 * (1 - self._schritt / SCHRITTE) + 0.4         # wird immer ruhiger
        laenge = np.hypot(kraft[:, 0], kraft[:, 1])
        ort += kraft * np.minimum(1.0, ruhe / np.maximum(laenge, 1e-9))[:, None]
        self.ort = dict(zip(ids, ort.tolist()))
        self._schritt += 1
        self._einpassen()

    def _einpassen(self) -> None:
        """Alles ins Fenster holen, bis der Nutzer selbst zoomt, schiebt oder einen Stern wählt."""
        if self._selbst or not self.ort:
            return
        breit = max(abs(x) for x, _y in self.ort.values()) + 60
        hoch = max(abs(y) for _x, y in self.ort.values()) + 45
        self.zoom = max(ZOOM_MIN, min(1.0, self.width() / 2 / breit, self.height() / 2 / hoch))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._einpassen()

    # -- Lage -----------------------------------------------------------------------------
    def _punkt(self, i: int) -> QPointF:
        x, y = self.ort[i]
        return QPointF(self.width() / 2 + self.schub.x() + x * self.zoom, self.height() / 2 + self.schub.y() + y * self.zoom)

    def _groesse(self, i: int) -> float:
        return (8.5 + 2.4 * math.log1p(self.notizen[i].get("genutzt") or 0)) * max(0.55, math.sqrt(self.zoom))

    def _bei(self, p: QPointF) -> int:
        bestes, nah = 0, 1e9
        for i in self.ort:
            q = self._punkt(i)
            d = math.hypot(q.x() - p.x(), q.y() - p.y())
            if d < self._groesse(i) + 9 and d < nah:
                bestes, nah = i, d
        return bestes

    def waehlen(self, i: int, mitte: bool = False) -> None:
        self.auswahl = i if i in self.ort else 0
        if mitte and self.auswahl:
            self._selbst = True
            x, y = self.ort[i]
            self.schub = QPointF(-x * self.zoom, -y * self.zoom)
        self.update()

    # -- Bedienung ------------------------------------------------------------------------
    def wheelEvent(self, e):
        self._selbst = True
        alt = self.zoom
        self.zoom = min(ZOOM_MAX, max(ZOOM_MIN, alt * (1.15 ** (e.angleDelta().y() / 120))))
        m = e.position() - QPointF(self.width() / 2, self.height() / 2)            # der Punkt unter der Maus bleibt
        self.schub = m - (m - self.schub) * (self.zoom / alt)
        self.update()
        e.accept()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._griff, self._gezogen = e.position(), False

    def mouseMoveEvent(self, e):
        if self._griff is not None:
            weg = e.position() - self._griff
            if self._gezogen or weg.manhattanLength() > 5:
                self._gezogen = self._selbst = True
                self.schub += weg
                self._griff = e.position()
                self.update()
            return
        i = self._bei(e.position())
        if i != self.unter_maus:
            self.unter_maus = i
            self.setCursor(Qt.CursorShape.PointingHandCursor if i else Qt.CursorShape.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, e):
        if self._griff is not None and not self._gezogen and (i := self._bei(e.position())):
            self.waehlen(i)
            self.gewaehlt.emit(i)
        self._griff = None

    def leaveEvent(self, _e):
        self.unter_maus = 0
        self.update()

    # -- Zeichnen -------------------------------------------------------------------------
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        flaeche = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        g = QRadialGradient(flaeche.center(), max(flaeche.width(), flaeche.height()) * 0.7)
        g.setColorAt(0, QColor("#17152b"))
        g.setColorAt(1, QColor("#08080f"))
        p.setBrush(g)
        p.drawRoundedRect(flaeche, 18, 18)
        for x, y, r, a in self._himmel:
            p.setBrush(QColor(255, 255, 255, a))
            p.drawEllipse(QPointF(x * self.width(), y * self.height()), r, r)
        if not self.notizen:
            p.setPen(QColor("#b9b6d3"))
            p.setFont(schrift(13))
            p.drawText(flaeche.adjusted(40, 0, -40, 0), int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
                       "Noch kein Stern am Himmel.\n\nSchreib rechts die erste Notiz – oder sag im Chat:\n"
                       "„Merk dir das im Wissensnetz.“")
            return
        nah = {self.auswahl or self.unter_maus}
        nah |= {b if a in nah else a for a, b, _s in self.kanten if a in nah or b in nah} if nah != {0} else set()

        def deckt(i: int) -> float:
            if self.treffer is not None:
                return 1.0 if i in self.treffer else 0.16
            return 1.0 if nah == {0} or i in nah else 0.55
        for a, b, s in self.kanten:
            wichtig = (self.auswahl or self.unter_maus) in (a, b)
            c = QColor("#c4b5fd" if wichtig else "#8b85c9")
            c.setAlphaF(min(1.0, (0.85 if wichtig else 0.4 + 0.4 * s) * min(deckt(a), deckt(b))))
            p.setPen(QPen(c, (1.8 if wichtig else 0.8) + 1.4 * s))
            p.drawLine(self._punkt(a), self._punkt(b))
        zeichen = schrift(9.5)
        masse = QFontMetrics(zeichen)
        p.setFont(zeichen)
        alle_namen = len(self.notizen) <= 40 or self.zoom >= 1.5
        for i, n in self.notizen.items():
            o, r, d = self._punkt(i), self._groesse(i), deckt(i)
            farbe = QColor(FARBEN.get(n.get("art"), FARBEN["wissen"]))
            schein = QRadialGradient(o, r * 3.4)
            hell = QColor(farbe)
            hell.setAlphaF((0.6 if i in (self.auswahl, self.unter_maus) else 0.42) * d)
            schein.setColorAt(0, hell)
            hell.setAlphaF(0)
            schein.setColorAt(1, hell)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(schein)
            p.drawEllipse(o, r * 3.4, r * 3.4)
            farbe.setAlphaF(d)
            p.setBrush(farbe)
            p.drawEllipse(o, r, r)
            p.setBrush(QColor(255, 255, 255, int(200 * d)))
            p.drawEllipse(o, r * 0.42, r * 0.42)
            if i == self.auswahl:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor("#ffffff"), 1.6))
                p.drawEllipse(o, r + 5, r + 5)
            if (alle_namen and d > 0.3) or i in (self.auswahl, self.unter_maus) or (self.treffer and i in self.treffer):
                name = masse.elidedText(n["titel"], Qt.TextElideMode.ElideRight, 170)
                p.setPen(QColor(236, 233, 254, int(235 * d)))
                p.drawText(QPointF(o.x() - masse.horizontalAdvance(name) / 2, o.y() + r + 17), name)


class NetzSeite(QWidget):
    """Links die Sternenkarte, rechts die gewählte Notiz."""

    def __init__(self, fenster, feld_stil: str):
        super().__init__()
        self.fenster = fenster
        self.notizen: dict[int, dict] = {}
        self.kanten: list = []
        self.nr = 0
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 20, 28, 24)
        v.setSpacing(10)
        kopf = QHBoxLayout()
        kopf.addWidget(label("🕸 Wissensnetz", 20, "text", fett=True))
        self.zahl = label("", 10.5, "dim")
        self.zahl.setWordWrap(False)
        kopf.addWidget(self.zahl)
        kopf.addStretch(1)
        self.k_an = Knopf("", "", klein=True)
        self.k_an.setToolTip("Aus: Keine KI liest oder schreibt im Wissensnetz. Deine Notizen bleiben.")
        self.k_an.clicked.connect(lambda: self.fenster.senden({"op": "netz_an", "an": not self.an}))
        kopf.addWidget(self.k_an)
        self.k_bilder = Knopf("Gelobte Bildprompts holen", "🎨", klein=True)
        self.k_bilder.setToolTip("Übernimmt von Bildern mit 👍 nur Licht, Kamera, Aufbau, Pose und Umgebung – nie eine Figur.")
        self.k_bilder.clicked.connect(lambda: self.fenster.senden({"op": "netz_bilder"}))
        kopf.addWidget(self.k_bilder)
        neu = Knopf("Neue Notiz", "＋", klein=True)
        neu.akzent = True
        neu.clicked.connect(self.neu)
        kopf.addWidget(neu)
        v.addLayout(kopf)
        v.addWidget(label("Was hilft, wissen hier alle KIs: Bildprompts, Werkzeuge, Lösungen. Charaktere stehen nie darin. "
                          "Verbunden wird von selbst.", 11, "dim"))
        self.suche = QLineEdit()
        self.suche.setFont(schrift(10.5))
        self.suche.setPlaceholderText("🔍 In den Notizen suchen …")
        self.suche.setClearButtonEnabled(True)
        self.suche.setStyleSheet(feld_stil)
        self.suche.textChanged.connect(self._filtern)
        v.addWidget(self.suche)
        mitte = QHBoxLayout()
        mitte.setSpacing(16)
        self.karte = Sternenkarte()
        self.karte.gewaehlt.connect(self.zeigen)
        mitte.addWidget(self.karte, 1)
        rechts = QWidget()
        rechts.setFixedWidth(340)
        r = QVBoxLayout(rechts)
        r.setContentsMargins(0, 0, 0, 80)                      # unten rechts sitzt die Kugel
        self.kopf = label("Neue Notiz", 13, "text", fett=True)
        r.addWidget(self.kopf)
        self.titel = QLineEdit()
        self.titel.setMaxLength(80)
        self.titel.setPlaceholderText("Titel")
        self.art = QComboBox()
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("Was hilft beim nächsten Mal?")
        for w in (self.titel, self.art, self.text):
            w.setFont(schrift(10.5))
            w.setStyleSheet(feld_stil + f" QComboBox {{ background: {FARBE['flaeche']}; color: {FARBE['text']}; border: 1px "
                            f"solid {FARBE['rand']}; border-radius: 8px; padding: 4px 8px; }} QComboBox QAbstractItemView "
                            f"{{ background: {FARBE['flaeche']}; color: {FARBE['text']}; }}")
            r.addWidget(w, 1 if w is self.text else 0)
        self.meldung = label("", 10, "dim")
        self.meldung.setWordWrap(True)
        r.addWidget(self.meldung)
        knoepfe = QHBoxLayout()
        self.k_speichern = Knopf("Speichern", "", klein=True)
        self.k_speichern.akzent = True
        self.k_speichern.clicked.connect(self._speichern)
        self.k_weg = Knopf("Löschen", "🗑", klein=True)
        self.k_weg.clicked.connect(self._loeschen)
        self.k_zurueck = Knopf("Rückgängig", "↶", klein=True)
        self.k_zurueck.clicked.connect(lambda: self.fenster.senden({"op": "netz_zurueck"}))
        for k in (self.k_speichern, self.k_weg, self.k_zurueck):
            knoepfe.addWidget(k)
        knoepfe.addStretch(1)
        r.addLayout(knoepfe)
        self.mit_titel = label("Verbunden mit", 10.5, "dim", fett=True)
        r.addWidget(self.mit_titel)
        rolle = QScrollArea()
        rolle.setWidgetResizable(True)
        rolle.setFrameShape(QFrame.Shape.NoFrame)
        rolle.setMaximumHeight(170)
        rolle.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        innen = QWidget()
        self.mit = QVBoxLayout(innen)
        self.mit.setContentsMargins(0, 0, 0, 0)
        self.mit.setSpacing(4)
        rolle.setWidget(innen)
        self.rolle = rolle
        r.addWidget(rolle)
        mitte.addWidget(rechts)
        v.addLayout(mitte, 1)
        self.an = True
        self.neu()
        self.k_zurueck.hide()

    # -- Daten ----------------------------------------------------------------------------
    def setzen(self, ev: dict) -> None:
        self.an = bool(ev.get("an"))
        self.k_an.setText("KIs nutzen das Netz: " + ("an ✔️" if self.an else "aus 🛑"))
        if not self.art.count():
            for k, name in (ev.get("arten") or {}).items():
                self.art.addItem(name, k)
            self.art.setCurrentIndex(max(0, self.art.findData("wissen")))
        self.notizen = {int(n["id"]): n for n in ev.get("notizen") or []}
        self.kanten = [tuple(k) for k in ev.get("kanten") or []]
        mehr = f" · {STERNE_MAX} davon als Stern" if len(self.notizen) > STERNE_MAX else ""
        self.zahl.setText(f"{len(self.notizen)} Notiz{'' if len(self.notizen) == 1 else 'en'} · "
                          f"{len(self.kanten)} Verbindung{'' if len(self.kanten) == 1 else 'en'}{mehr}")
        self.k_zurueck.setVisible(bool(ev.get("zurueck")))
        self.karte.setzen(list(self.notizen.values()), self.kanten)
        if "meldung" in ev:
            self.meldung.setText(str(ev["meldung"] or ""))
        if isinstance(ev.get("nr"), int) and ev["nr"] in self.notizen:
            self.zeigen(ev["nr"], meldung=str(ev.get("meldung") or ""))
        elif self.nr and self.nr not in self.notizen:
            self.neu(str(ev.get("meldung") or ""))
        elif self.nr:
            self._verbunden()
        self._filtern(self.suche.text())

    def neu(self, meldung: str = "") -> None:
        self.nr = 0
        self.karte.waehlen(0)
        self.kopf.setText("Neue Notiz")
        self.titel.clear()
        self.text.clear()
        self.meldung.setText(meldung if isinstance(meldung, str) else "")
        self.k_weg.hide()
        self._verbunden()

    def zeigen(self, nr: int, mitte: bool = False, meldung: str = "") -> None:
        n = self.notizen.get(nr)
        if n is None:
            return
        self.nr = nr
        self.karte.waehlen(nr, mitte)
        genutzt = n.get("genutzt") or 0
        self.kopf.setText(f"Notiz #{nr}")
        self.titel.setText(n["titel"])
        self.art.setCurrentIndex(max(0, self.art.findData(n.get("art"))))
        self.text.setPlainText(n["text"])
        self.meldung.setText(meldung or {"nutzer": "Von dir", "nemicli": "Von NemiCLI mitgebracht"}.get(n.get("von"), "Von einer KI")
                             + (f" · {genutzt}-mal gebraucht" if genutzt else ""))
        self.k_weg.show()
        self._verbunden()

    def _verbunden(self) -> None:
        while self.mit.count():
            if (w := self.mit.takeAt(0).widget()) is not None:
                w.hide()
                w.deleteLater()
        liste = sorted(((b if a == self.nr else a, s) for a, b, s in self.kanten if self.nr and self.nr in (a, b)),
                       key=lambda x: -x[1])
        for i, _s in liste:
            k = Knopf(self.notizen[i]["titel"], "✦", klein=True)
            k.clicked.connect(lambda _=False, i=i: self.zeigen(i, mitte=True))
            self.mit.addWidget(k)
        self.mit.addStretch(1)
        self.mit_titel.setVisible(bool(liste))
        self.rolle.setVisible(bool(liste))

    def _filtern(self, text: str) -> None:
        import suchnah
        from control_fenster import suchform
        frage = suchform(text).strip()
        self.karte.treffer = None if not frage else {
            i for i, n in self.notizen.items() if suchnah.naehe(frage, suchform(f"{n['titel']} {n['text']}")) > 0}
        self.karte.update()

    # -- Knöpfe ---------------------------------------------------------------------------
    def _speichern(self) -> None:
        self.meldung.setText("")
        self.fenster.senden({"op": "netz_speichern", "nr": self.nr or None, "titel": self.titel.text(),
                             "text": self.text.toPlainText(), "art": self.art.currentData() or "wissen"})

    def _loeschen(self) -> None:
        if self.nr and self._sicher(f"„{self.notizen[self.nr]['titel']}“ löschen?"):
            self.fenster.senden({"op": "netz_loeschen", "nr": self.nr})

    def _sicher(self, frage: str) -> bool:
        return QMessageBox.question(self, "Wissensnetz", frage) == QMessageBox.StandardButton.Yes
