"""office_diagramm.py – 📊 Diagramme aus einer Tabelle: Balken, Linie, Torte.

Aus der Markierung: erste Spalte die Namen (Beschriftung der Achse bzw. der Tortenstücke), jede weitere Spalte eine
Datenreihe; steht in der ersten Zeile Text, sind das die Namen der Reihen (Legende). Gezeichnet wird mit QPainter
als Bild – im Fenster mit Titel, als PNG zu speichern oder in die Zwischenablage (dann in ✍️ Schreiben einfügbar).
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen

from buero import formel as F

ARTEN = ("balken", "linie", "torte")
FARBEN = ("#7c3aed", "#0e9fb8", "#f59e0b", "#db2777", "#10b981", "#3b82f6", "#ef4444", "#84cc16")
MAX_PUNKTE = 200
MAX_REIHEN = 8


def daten_aus(zeilen: list[list]) -> tuple[list[str], dict[str, list[float]]]:
    """(Namen, {Reihe: Werte}) aus einer Markierung: Zeilen aus Werten (Zahl, Text, None). Was keine Zahl ist (leer,
    Text, Fehler), wird eine Lücke (NaN); gleiche Spaltennamen bekommen eine Nummer."""
    if not zeilen:
        return [], {}
    kopf = zeilen[0]
    hat_kopf = any(isinstance(v, str) and v.strip() for v in kopf[1:])
    reihen_namen = [str(v).strip() if hat_kopf and isinstance(v, str) and str(v).strip() else f"Reihe {i}"
                    for i, v in enumerate(kopf[1:], 1)] if len(kopf) > 1 else ["Werte"]
    koerper = zeilen[1:] if hat_kopf else zeilen
    namen, reihen = [], {}
    for n in reihen_namen[:MAX_REIHEN]:
        eindeutig, i = n, 2
        while eindeutig in reihen:
            eindeutig, i = f"{n} ({i})", i + 1
        reihen[eindeutig] = []
    for z in koerper[:MAX_PUNKTE]:
        if not z:
            continue
        werte = z[1:] if len(z) > 1 else z[:1]
        if not any(isinstance(v, float) and not isinstance(v, bool) for v in werte):
            continue
        namen.append("" if z[0] is None or len(z) == 1 else
                     (str(z[0]) if not isinstance(z[0], float) else F.zahl_text(z[0])))   # Datum als TT.MM.JJJJ
        for n, v in zip(reihen, werte):
            reihen[n].append(float(v) if isinstance(v, float) and not isinstance(v, bool) and math.isfinite(v)
                             else math.nan)
    return namen, {n: w for n, w in reihen.items() if any(math.isfinite(x) for x in w)}


def hinweis(art: str, reihen: dict[str, list[float]]) -> str:
    """Was das Diagramm nicht zeigt – steht klein darunter, damit nichts still fehlt."""
    gezeigt = list(reihen.values())[:1] if art == "torte" else list(reihen.values())
    teile = []
    if art == "torte" and len(reihen) > 1:
        teile.append(f"nur die Reihe „{next(iter(reihen))}“")
    if art == "torte" and (n := sum(1 for w in gezeigt[0] if w < 0)):
        teile.append(f"{n} negative{'r Wert' if n == 1 else ' Werte'} nicht darstellbar")
    if (n := sum(1 for ws in gezeigt for w in ws if math.isnan(w))):
        teile.append(f"{n} Feld{'' if n == 1 else 'er'} ohne Zahl ausgelassen")
    return "Hinweis: " + "; ".join(teile) if teile else ""


def _zahl(v: float) -> str:
    t = f"{v:,.2f}".rstrip("0").rstrip(".") if abs(v) < 1e6 else f"{v:.3g}"
    return t.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def zeichnen(art: str, namen: list[str], reihen: dict[str, list[float]], titel: str = "", breite: int = 960,
             hoehe: int = 560) -> QImage:
    """Das Diagramm als Bild (weißer Grund, gut zum Drucken und Einfügen)."""
    bild = QImage(breite, hoehe, QImage.Format.Format_ARGB32)
    bild.fill(QColor("#ffffff"))
    p = QPainter(bild)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    schrift = QFont("Segoe UI")
    oben = 18
    if titel:
        schrift.setPixelSize(22)
        schrift.setBold(True)
        p.setFont(schrift)
        p.setPen(QColor("#1f1b2e"))
        p.drawText(QRectF(0, 10, breite, 34), int(Qt.AlignmentFlag.AlignCenter), titel)
        oben = 54
    schrift.setBold(False)
    schrift.setPixelSize(13)
    p.setFont(schrift)
    if not reihen or not namen:
        p.setPen(QColor("#6b657e"))
        p.drawText(QRectF(0, 0, breite, hoehe), int(Qt.AlignmentFlag.AlignCenter),
                   "Keine Zahlen in der Markierung – erste Spalte Namen, daneben Zahlen.")
        p.end()
        return bild
    if (text := hinweis(art, reihen)):
        hoehe -= 22
        p.setPen(QColor("#6b657e"))
        p.drawText(QRectF(20, hoehe - 2, breite - 40, 20), int(Qt.AlignmentFlag.AlignCenter), text)
    legende_h = 28 if len(reihen) > 1 or art == "torte" else 0
    if art == "torte":
        _torte(p, namen, next(iter(reihen.values())), QRectF(30, oben, breite - 60, hoehe - oben - 20))
    else:
        _achsen(p, art, namen, reihen, QRectF(70, oben + 6, breite - 100, hoehe - oben - 56 - legende_h))
        if legende_h:
            _legende(p, list(reihen), QRectF(70, hoehe - legende_h - 6, breite - 100, legende_h))
    p.end()
    return bild


def _achsen(p: QPainter, art: str, namen, reihen, r: QRectF) -> None:
    werte = [w for ws in reihen.values() for w in ws if math.isfinite(w)] or [0.0]
    lo, hi = min(0.0, min(werte)), max(0.0, max(werte))
    if hi == lo:
        hi = lo + 1
    schritt = 10 ** math.floor(math.log10((hi - lo) / 5 or 1))
    for f in (1, 2, 2.5, 5, 10):
        if (hi - lo) / (schritt * f) <= 6:
            schritt *= f
            break
    lo, hi = math.floor(lo / schritt) * schritt, math.ceil(hi / schritt) * schritt

    def y(v: float) -> float:
        return r.bottom() - (v - lo) / (hi - lo) * r.height()

    p.setPen(QPen(QColor("#e6e2ef"), 1))
    v = lo
    while v <= hi + schritt / 2:
        p.drawLine(QPointF(r.left(), y(v)), QPointF(r.right(), y(v)))
        p.setPen(QColor("#6b657e"))
        p.drawText(QRectF(r.left() - 66, y(v) - 9, 60, 18), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                   _zahl(v))
        p.setPen(QPen(QColor("#e6e2ef"), 1))
        v += schritt
    p.setPen(QPen(QColor("#9a94ab"), 1.2))
    p.drawLine(QPointF(r.left(), y(0)), QPointF(r.right(), y(0)))
    n = len(namen)
    feld = r.width() / max(1, n)
    k = len(reihen)
    for i, name in enumerate(namen):
        if n <= 30 or i % math.ceil(n / 30) == 0:
            p.setPen(QColor("#4a4558"))
            p.drawText(QRectF(r.left() + i * feld, r.bottom() + 6, feld, 34),
                       int(Qt.AlignmentFlag.AlignHCenter | Qt.TextFlag.TextWordWrap), name[:24])
    for j, (_reihe, ws) in enumerate(reihen.items()):
        farbe = QColor(FARBEN[j % len(FARBEN)])
        if art == "balken":
            breite = feld * 0.72 / k
            for i, w in enumerate(ws):
                if math.isnan(w):
                    continue
                x = r.left() + i * feld + feld * 0.14 + j * breite
                rect = QRectF(x, min(y(w), y(0)), breite - 2, abs(y(w) - y(0)))
                pfad = QPainterPath()
                pfad.addRoundedRect(rect, 3, 3)
                p.fillPath(pfad, farbe)
        else:
            punkte = [None if math.isnan(w) else QPointF(r.left() + (i + 0.5) * feld, y(w)) for i, w in enumerate(ws)]
            p.setPen(QPen(farbe, 2.6))
            for a, b in zip(punkte, punkte[1:]):
                if a is not None and b is not None:           # an einer Lücke bricht die Linie ab
                    p.drawLine(a, b)
            p.setBrush(farbe)
            for q in filter(None, punkte):
                p.drawEllipse(q, 3.5, 3.5)
            p.setBrush(Qt.BrushStyle.NoBrush)


def _torte(p: QPainter, namen, werte, r: QRectF) -> None:
    paare = [(n, w) for n, w in zip(namen, werte) if w >= 0]    # ohne Lücken (NaN) und negative Werte, siehe hinweis()
    namen, werte = [n for n, _ in paare], [w for _, w in paare]
    summe = sum(werte) or 1.0
    d = min(r.height(), r.width() * 0.55)
    kreis = QRectF(r.left() + 10, r.top() + (r.height() - d) / 2, d, d)
    winkel = 90.0
    for i, w in enumerate(werte):
        anteil = w / summe * 360
        p.setBrush(QColor(FARBEN[i % len(FARBEN)]))
        p.setPen(QPen(QColor("#ffffff"), 2))
        p.drawPie(kreis, int(winkel * 16), int(-anteil * 16))
        winkel -= anteil
    x = kreis.right() + 36
    for i, (name, w) in enumerate(zip(namen, werte)):
        if i >= 16:
            break
        yy = r.top() + 20 + i * 26
        p.setBrush(QColor(FARBEN[i % len(FARBEN)]))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(x, yy, 16, 16), 3, 3)
        p.setPen(QColor("#1f1b2e"))
        p.drawText(QRectF(x + 24, yy - 2, r.right() - x - 24, 20), int(Qt.AlignmentFlag.AlignVCenter),
                   f"{name[:30]}  ·  {_zahl(w)}  ({w / summe * 100:.0f} %)")


def _legende(p: QPainter, reihen: list[str], r: QRectF) -> None:
    x = r.left()
    for j, name in enumerate(reihen):
        p.setBrush(QColor(FARBEN[j % len(FARBEN)]))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(x, r.top() + 6, 14, 14), 3, 3)
        p.setPen(QColor("#1f1b2e"))
        breite = p.fontMetrics().horizontalAdvance(name[:30]) + 34
        p.drawText(QRectF(x + 20, r.top(), breite, 26), int(Qt.AlignmentFlag.AlignVCenter), name[:30])
        x += breite


class DiagrammFenster:
    """Fenster mit dem Diagramm: Art umschalten, Titel (Beschriftung), PNG speichern, kopieren."""

    def __init__(self, eltern, art: str, namen: list[str], reihen: dict[str, list[float]], ordner: str):
        from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
                                       QLineEdit, QPushButton, QVBoxLayout)
        from design import FARBE
        self.namen, self.reihen, self.ordner = namen, reihen, ordner
        d = self.dialog = QDialog(eltern)
        d.setWindowTitle("📊 Diagramm")
        d.setStyleSheet(f"QDialog {{ background: {FARBE['grund']}; color: {FARBE['text']}; }}"
                        f"QLabel {{ color: {FARBE['text']}; }}"
                        f"QLineEdit, QComboBox {{ background: {FARBE['flaeche']}; color: {FARBE['text']}; border: 1px "
                        f"solid {FARBE['rand']}; border-radius: 7px; padding: 4px 8px; }}"
                        f"QPushButton {{ background: {FARBE['flaeche_hell']}; color: {FARBE['text']}; border: 1px "
                        f"solid {FARBE['rand']}; border-radius: 7px; padding: 6px 14px; }}")
        v = QVBoxLayout(d)
        oben = QHBoxLayout()
        self.art = QComboBox()
        for a, t in (("balken", "📊 Balken"), ("linie", "📈 Linie"), ("torte", "🥧 Torte")):
            self.art.addItem(t, a)
        self.art.setCurrentIndex(max(0, ARTEN.index(art) if art in ARTEN else 0))
        self.titel = QLineEdit()
        self.titel.setPlaceholderText("Titel (Beschriftung), z. B. Ausgaben im November")
        oben.addWidget(self.art)
        oben.addWidget(self.titel, 1)
        v.addLayout(oben)
        self.bild = QLabel()
        self.bild.setMinimumSize(640, 380)
        v.addWidget(self.bild, 1)
        unten = QHBoxLayout()
        self.meldung = QLabel("")
        unten.addWidget(self.meldung, 1)
        kopieren, speichern, zu = QPushButton("📋 Kopieren"), QPushButton("💾 Als PNG speichern"), QPushButton("Schließen")
        kopieren.setToolTip("In die Zwischenablage – in ✍️ Schreiben mit Strg+V einfügen")
        for k in (kopieren, speichern, zu):
            unten.addWidget(k)
        v.addLayout(unten)
        self.art.currentIndexChanged.connect(lambda _i: self.zeigen())
        self.titel.textChanged.connect(lambda _t: self.zeigen())
        kopieren.clicked.connect(lambda: QApplication.clipboard().setImage(self.aktuell()))
        zu.clicked.connect(d.close)

        def png():
            from pathlib import Path
            pfad, _ = QFileDialog.getSaveFileName(d, "Diagramm speichern", str(Path(self.ordner) / "Diagramm.png"),
                                                  "PNG (*.png)")
            if pfad:
                self.speichern(pfad if pfad.lower().endswith(".png") else pfad + ".png")
        speichern.clicked.connect(png)
        self.zeigen()
        d.resize(1000, 680)

    def speichern(self, pfad: str) -> bool:
        ok = self.aktuell().save(pfad, "PNG")
        self.meldung.setText("✓ Gespeichert" if ok else
                             "⚠ Nicht gespeichert – ist der Ordner beschreibbar und die Datei nirgends geöffnet?")
        return ok

    def aktuell(self) -> QImage:
        return zeichnen(self.art.currentData(), self.namen, self.reihen, " ".join(self.titel.text().split())[:120])

    def zeigen(self) -> None:
        from PySide6.QtGui import QPixmap
        pm = QPixmap.fromImage(self.aktuell())
        self.bild.setPixmap(pm.scaled(self.bild.width() or 900, self.bild.height() or 520,
                                      Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def oeffnen(self) -> None:
        self.dialog.show()
        self.zeigen()
