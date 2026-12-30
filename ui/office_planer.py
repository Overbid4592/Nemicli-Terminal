"""office_planer.py – 📅 Planer in Nemi Office: Monat und Woche mit Terminen, daneben der Tag und die Aufgaben.

Ein Planer je Office-Ordner (buero/planer.py, Planer.nemiplan). Jede Änderung wird sofort gespeichert,
Rückgängig gibt es trotzdem. Erinnerungen meldet das Office-Fenster und die laufende Sitzung.
"""
from __future__ import annotations

import datetime as _dt
from pathlib import Path

from PySide6.QtCore import QDate, QRectF, Qt, QTime, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QPainterPath, QPen, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QFormLayout, QHBoxLayout, QLineEdit,
                               QListWidget, QListWidgetItem, QPlainTextEdit, QStackedWidget, QTimeEdit, QVBoxLayout,
                               QWidget)

from fehlertext import klar
from buero import planer as PL
from buero.datenbank import WertFehler
from design import FARBE, schrift
from office_teile import Band, Werkzeugknopf, ja_nein, melden, werkzeug_stil

TAGE = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
TAGE_LANG = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
MONATE = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
          "November", "Dezember")
ROLLE = Qt.ItemDataRole.UserRole
KONTEXT_ZEILEN = 300


def tag_text(d: _dt.date) -> str:
    return f"{TAGE[d.weekday()]} {d:%d.%m.%Y}"


def _stil() -> str:
    return (f"QLineEdit, QPlainTextEdit, QComboBox, QDateEdit, QTimeEdit {{ background: {FARBE['flaeche']}; "
            f"color: {FARBE['text']}; border: 1px solid {FARBE['rand']}; border-radius: 7px; padding: 4px 8px; }}"
            f"QLineEdit:focus, QPlainTextEdit:focus {{ border: 1px solid {FARBE['cyan']}; }}"
            f"QCheckBox {{ color: {FARBE['text']}; }}"
            f"QListWidget {{ background: {FARBE['flaeche']}; color: {FARBE['text']}; border: 1px solid "
            f"{FARBE['rand']}; border-radius: 10px; padding: 4px; }}"
            f"QListWidget::item {{ padding: 5px 6px; border-radius: 6px; }}"
            f"QListWidget::item:selected {{ background: {FARBE['flaeche_hoch']}; color: {FARBE['text']}; }}"
            f"QListWidget::indicator, QCheckBox::indicator {{ width: 15px; height: 15px; border-radius: 4px; "
            f"border: 1px solid {FARBE['dim']}; background: {FARBE['flaeche_hell']}; }}"
            f"QListWidget::indicator:checked, QCheckBox::indicator:checked {{ background: {FARBE['lila']}; "
            f"border: 1px solid {FARBE['lila']}; }}")


# ---------------------------------------------------------------------------
# Dialoge (eigene Funktionen, damit Tests sie ersetzen können)
# ---------------------------------------------------------------------------

def _knoepfe(d: QDialog, v: QVBoxLayout, loeschen: bool) -> dict:
    from gui_fenster import Knopf
    wahl = {"w": None}
    h = QHBoxLayout()
    if loeschen:
        weg = Knopf("🗑 Löschen", mitte=True)
        weg.clicked.connect(lambda: (wahl.__setitem__("w", "loeschen"), d.accept()))
        h.addWidget(weg)
    h.addStretch(1)
    ab = Knopf("Abbrechen", mitte=True)
    ab.clicked.connect(d.reject)
    ok = Knopf("Speichern", mitte=True)
    ok.akzent = True
    ok.clicked.connect(lambda: (wahl.__setitem__("w", "ok"), d.accept()))
    h.addWidget(ab)
    h.addWidget(ok)
    v.addLayout(h)
    return wahl


def termin_dialog(parent, termin: dict | None = None, tag: _dt.date | None = None) -> dict | None:
    """Felder für Planer.termin_dazu/termin_setzen, {"loeschen": True} oder None (abgebrochen)."""
    from gui_fenster import _dunkler_rahmen, label
    d = QDialog(parent)
    d.setWindowTitle("Termin")
    d.setStyleSheet(f"QDialog {{ background: {FARBE['grund']}; }}" + _stil() + werkzeug_stil())
    v = QVBoxLayout(d)
    v.setContentsMargins(24, 20, 24, 18)
    v.setSpacing(12)
    v.addWidget(label("Termin bearbeiten" if termin else "Neuer Termin", 13, "text", fett=True))
    form = QFormLayout()
    titel = QLineEdit((termin or {}).get("titel", ""))
    titel.setPlaceholderText("z. B. Zahnarzt")
    start, ganz = PL._zeitpunkt(termin["beginn"]) if termin else (
        _dt.datetime.combine(tag or _dt.date.today(), _dt.time(9, 0)), False)
    ende = PL._zeitpunkt(termin["ende"])[0] if termin and termin.get("ende") else start + _dt.timedelta(hours=1)
    datum = QDateEdit(QDate(start.year, start.month, start.day))
    datum.setCalendarPopup(True)
    datum.setDisplayFormat("dd.MM.yyyy")
    ganztags = QCheckBox("Ganztägig")
    ganztags.setChecked(bool(termin) and ganz)
    von = QTimeEdit(QTime(start.hour, start.minute))
    bis = QTimeEdit(QTime(ende.hour, ende.minute))
    for t in (von, bis):
        t.setDisplayFormat("HH:mm")
    zeiten = QWidget()
    hz = QHBoxLayout(zeiten)
    hz.setContentsMargins(0, 0, 0, 0)
    hz.addWidget(von)
    hz.addWidget(label("bis", 10, "dim", umbruch=False))
    hz.addWidget(bis)
    hz.addStretch(1)
    ganztags.toggled.connect(lambda an: zeiten.setEnabled(not an))
    zeiten.setEnabled(not ganztags.isChecked())
    ort = QLineEdit((termin or {}).get("ort", ""))
    wdh = QComboBox()
    for k, t in PL.WIEDERHOLUNG.items():
        wdh.addItem(t, k)
    wdh.setCurrentIndex(max(0, wdh.findData((termin or {}).get("wiederholung", ""))))
    erinnern = QComboBox()
    for k, t in PL.ERINNERUNG.items():
        erinnern.addItem(t, k)
    minuten = int((termin or {}).get("erinnern", 15 if not termin else -1))
    if erinnern.findData(minuten) < 0:                     # von der KI gesetzter Wert: sonst ginge er beim Speichern verloren
        erinnern.addItem(f"{minuten} Minuten vorher", minuten)
    erinnern.setCurrentIndex(erinnern.findData(minuten))
    notiz = QPlainTextEdit((termin or {}).get("notiz", ""))
    notiz.setFixedHeight(80)
    for name, w in (("Titel", titel), ("Tag", datum), ("", ganztags), ("Zeit", zeiten), ("Ort", ort),
                    ("Wiederholen", wdh), ("Erinnern", erinnern), ("Notiz", notiz)):
        form.addRow(label(name, 10, "dim"), w)
    v.addLayout(form)
    wahl = _knoepfe(d, v, loeschen=termin is not None)
    _dunkler_rahmen(d)
    titel.setFocus()
    if d.exec() != QDialog.DialogCode.Accepted or wahl["w"] is None:
        return None
    if wahl["w"] == "loeschen":
        return {"loeschen": True}
    return {"titel": titel.text(), "datum": datum.date().toString("dd.MM.yyyy"),
            "von": "" if ganztags.isChecked() else von.time().toString("HH:mm"),
            "bis": "" if ganztags.isChecked() else bis.time().toString("HH:mm"),
            "ort": ort.text(), "wiederholung": wdh.currentData(), "erinnern": erinnern.currentData(),
            "notiz": notiz.toPlainText()}


def aufgabe_dialog(parent, aufgabe: dict) -> dict | None:
    from gui_fenster import _dunkler_rahmen, label
    d = QDialog(parent)
    d.setWindowTitle("Aufgabe")
    d.setStyleSheet(f"QDialog {{ background: {FARBE['grund']}; }}" + _stil() + werkzeug_stil())
    v = QVBoxLayout(d)
    v.setContentsMargins(24, 20, 24, 18)
    v.setSpacing(12)
    v.addWidget(label("Aufgabe bearbeiten", 13, "text", fett=True))
    form = QFormLayout()
    titel = QLineEdit(aufgabe.get("titel", ""))
    mit_datum = QCheckBox("Fällig am")
    mit_datum.setChecked(bool(aufgabe.get("faellig")))
    tag = _dt.date.fromisoformat(aufgabe["faellig"]) if aufgabe.get("faellig") else _dt.date.today()
    datum = QDateEdit(QDate(tag.year, tag.month, tag.day))
    datum.setCalendarPopup(True)
    datum.setDisplayFormat("dd.MM.yyyy")
    datum.setEnabled(mit_datum.isChecked())
    mit_datum.toggled.connect(datum.setEnabled)
    reihe = QWidget()
    hr = QHBoxLayout(reihe)
    hr.setContentsMargins(0, 0, 0, 0)
    hr.addWidget(mit_datum)
    hr.addWidget(datum)
    hr.addStretch(1)
    wichtig = QComboBox()
    for k, t in PL.WICHTIG.items():
        wichtig.addItem(t, k)
    wichtig.setCurrentIndex(int(aufgabe.get("wichtig", 0)))
    notiz = QPlainTextEdit(aufgabe.get("notiz", ""))
    notiz.setFixedHeight(80)
    for name, w in (("Titel", titel), ("", reihe), ("Wichtig", wichtig), ("Notiz", notiz)):
        form.addRow(label(name, 10, "dim"), w)
    v.addLayout(form)
    wahl = _knoepfe(d, v, loeschen=True)
    _dunkler_rahmen(d)
    if d.exec() != QDialog.DialogCode.Accepted or wahl["w"] is None:
        return None
    if wahl["w"] == "loeschen":
        return {"loeschen": True}
    return {"titel": titel.text(), "faellig": datum.date().toString("dd.MM.yyyy") if mit_datum.isChecked() else "",
            "wichtig": wichtig.currentData(), "notiz": notiz.toPlainText()}


# ---------------------------------------------------------------------------
# Kalender-Flächen
# ---------------------------------------------------------------------------

class _Flaeche(QWidget):
    """Gemeinsam für Monat und Woche: Termine je Tag, gewählter Tag, Klicks auf Tage und Termine."""
    tag_gewaehlt = Signal(object)
    tag_doppelklick = Signal(object)
    termin_doppelklick = Signal(int)

    def __init__(self):
        super().__init__()
        self.gewaehlt = _dt.date.today()
        self.je_tag: dict[_dt.date, list[PL.Vorkommen]] = {}
        self._zellen: list[tuple[QRectF, _dt.date]] = []
        self._termine: list[tuple[QRectF, int]] = []
        self.setMinimumSize(420, 320)
        self.setMouseTracking(True)

    def zeitraum(self) -> tuple[_dt.date, _dt.date]:
        raise NotImplementedError

    def _treffer(self, pos) -> tuple[_dt.date | None, int | None]:
        nr = next((n for r, n in self._termine if r.contains(pos)), None)
        tag = next((d for r, d in self._zellen if r.contains(pos)), None)
        return tag, nr

    def mousePressEvent(self, e):
        tag, _nr = self._treffer(e.position())
        if tag is not None:
            self.tag_gewaehlt.emit(tag)

    def mouseDoubleClickEvent(self, e):
        tag, nr = self._treffer(e.position())
        if nr is not None:
            self.termin_doppelklick.emit(nr)
        elif tag is not None:
            self.tag_doppelklick.emit(tag)

    def mouseMoveEvent(self, e):
        _tag, nr = self._treffer(e.position())
        self.setCursor(Qt.CursorShape.PointingHandCursor if nr is not None else Qt.CursorShape.ArrowCursor)

    def _pille(self, p: QPainter, r: QRectF, v: PL.Vorkommen, text: str, klein: bool) -> None:
        pfad = QPainterPath()
        pfad.addRoundedRect(r, 5, 5)
        farbe = QColor(FARBE["lila"])
        farbe.setAlpha(70 if not v.ganztags else 150)
        p.fillPath(pfad, farbe)
        p.setPen(QColor(FARBE["text"]))
        p.setFont(schrift(8.5 if klein else 9.5, v.ganztags))
        p.drawText(r.adjusted(5, 0, -3, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(r.width() - 8)))
        self._termine.append((r, v.id))


class MonatsAnsicht(_Flaeche):
    def zeitraum(self) -> tuple[_dt.date, _dt.date]:
        erster = self.gewaehlt.replace(day=1)
        start = erster - _dt.timedelta(days=erster.weekday())
        return start, start + _dt.timedelta(days=41)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._zellen, self._termine = [], []
        start, _ende = self.zeitraum()
        kopf = 26
        b, h = self.width() / 7, (self.height() - kopf) / 6
        p.setFont(schrift(9, True))
        p.setPen(QColor(FARBE["dim"]))
        for i, t in enumerate(TAGE):
            p.drawText(QRectF(i * b, 0, b, kopf), Qt.AlignmentFlag.AlignCenter, t)
        heute = _dt.date.today()
        zeile_h = 17
        for k in range(42):
            tag = start + _dt.timedelta(days=k)
            r = QRectF((k % 7) * b + 2, kopf + (k // 7) * h + 2, b - 4, h - 4)
            self._zellen.append((r, tag))
            pfad = QPainterPath()
            pfad.addRoundedRect(r, 8, 8)
            grund = QColor(FARBE["flaeche_hoch"] if tag == self.gewaehlt else FARBE["flaeche"])
            if tag.month != self.gewaehlt.month:
                grund.setAlpha(110)
            p.fillPath(pfad, grund)
            if tag == heute:
                p.setPen(QPen(QColor(FARBE["cyan"]), 2))
                p.drawPath(pfad)
            p.setFont(schrift(10, tag == heute))
            p.setPen(QColor(FARBE["text"] if tag.month == self.gewaehlt.month else FARBE["blass"]))
            p.drawText(r.adjusted(7, 4, -6, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, str(tag.day))
            termine = self.je_tag.get(tag, [])
            platz = max(0, int((r.height() - 24) // zeile_h))
            zeigen = termine if len(termine) <= platz else termine[:max(0, platz - 1)]
            for n, v in enumerate(zeigen):
                zr = QRectF(r.left() + 4, r.top() + 22 + n * zeile_h, r.width() - 8, zeile_h - 2)
                text = v.termin["titel"] if v.ganztags else f"{v.start:%H:%M} {v.termin['titel']}"
                self._pille(p, zr, v, text, True)
            if len(zeigen) < len(termine):
                p.setFont(schrift(8))
                p.setPen(QColor(FARBE["dim"]))
                p.drawText(QRectF(r.left() + 6, r.top() + 22 + len(zeigen) * zeile_h, r.width() - 8, zeile_h),
                           Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                           f"+{len(termine) - len(zeigen)} weitere")


class WochenAnsicht(_Flaeche):
    def zeitraum(self) -> tuple[_dt.date, _dt.date]:
        start = self.gewaehlt - _dt.timedelta(days=self.gewaehlt.weekday())
        return start, start + _dt.timedelta(days=6)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._zellen, self._termine = [], []
        start, _ende = self.zeitraum()
        b = self.width() / 7
        heute = _dt.date.today()
        for k in range(7):
            tag = start + _dt.timedelta(days=k)
            r = QRectF(k * b + 3, 2, b - 6, self.height() - 4)
            self._zellen.append((r, tag))
            pfad = QPainterPath()
            pfad.addRoundedRect(r, 10, 10)
            p.fillPath(pfad, QColor(FARBE["flaeche_hoch"] if tag == self.gewaehlt else FARBE["flaeche"]))
            if tag == heute:
                p.setPen(QPen(QColor(FARBE["cyan"]), 2))
                p.drawPath(pfad)
            p.setPen(QColor(FARBE["text"]))
            p.setFont(schrift(10.5, True))
            p.drawText(QRectF(r.left(), r.top() + 6, r.width(), 20), Qt.AlignmentFlag.AlignCenter,
                       f"{TAGE[k]} {tag:%d.%m.}")
            y = r.top() + 34
            for v in self.je_tag.get(tag, []):
                unten = [v.zeit_text()] + (["📍 " + v.termin["ort"]] if v.termin.get("ort") else [])
                hoehe = 26 + 16 * len(unten)
                if y + hoehe > r.bottom() - 4:
                    p.setFont(schrift(8.5))
                    p.setPen(QColor(FARBE["dim"]))
                    p.drawText(QRectF(r.left() + 6, y, r.width() - 12, 18), Qt.AlignmentFlag.AlignLeft, "…")
                    break
                zr = QRectF(r.left() + 5, y, r.width() - 10, hoehe)
                self._pille(p, QRectF(zr.left(), zr.top(), zr.width(), 26), v, v.termin["titel"], False)
                p.setFont(schrift(8.5))
                p.setPen(QColor(FARBE["dim"]))
                for n, zeile in enumerate(unten):
                    p.drawText(QRectF(zr.left() + 6, zr.top() + 26 + 16 * n, zr.width() - 10, 16),
                               Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                               p.fontMetrics().elidedText(zeile, Qt.TextElideMode.ElideRight, int(zr.width() - 12)))
                y += hoehe + 6


# ---------------------------------------------------------------------------
# Die Seite
# ---------------------------------------------------------------------------

class PlanerSeite(QWidget):
    titel_geaendert = Signal(str)
    gespeichert = Signal(str)

    app = "planer"

    def __init__(self, ordner: str, parent=None):
        super().__init__(parent)
        self.ordner = ordner
        self.pfad: str | None = None
        self.vereinfacht = None
        self._veraendert = False
        self.planer: PL.Planer | None = None
        self.gewaehlt = _dt.date.today()
        self.setObjectName("planer")
        self.setStyleSheet(f"QWidget#planer {{ background: {FARBE['grund']}; }}" + _stil())

        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.band = Band()
        v.addWidget(self.band)
        self._knoepfe()

        mitte = QHBoxLayout()
        mitte.setContentsMargins(14, 10, 14, 10)
        mitte.setSpacing(14)
        links = QVBoxLayout()
        kopf = QHBoxLayout()
        from gui_fenster import label
        zurueck = Werkzeugknopf("◀", "Vorheriger Monat bzw. vorherige Woche")
        zurueck.clicked.connect(lambda: self.blaettern(-1))
        vor = Werkzeugknopf("▶", "Nächster Monat bzw. nächste Woche")
        vor.clicked.connect(lambda: self.blaettern(1))
        heute = Werkzeugknopf("Heute", "Zum heutigen Tag")
        heute.clicked.connect(lambda: self.tag_waehlen(_dt.date.today()))
        self.ueberschrift = label("", 15, "text", fett=True, umbruch=False)
        for w in (zurueck, vor, heute):
            w.setStyleSheet(werkzeug_stil())
        kopf.addWidget(zurueck)
        kopf.addWidget(vor)
        kopf.addSpacing(8)
        kopf.addWidget(self.ueberschrift)
        kopf.addStretch(1)
        kopf.addWidget(heute)
        links.addLayout(kopf)
        self.stapel = QStackedWidget()
        self.monat = MonatsAnsicht()
        self.woche = WochenAnsicht()
        for f in (self.monat, self.woche):
            f.tag_gewaehlt.connect(self.tag_waehlen)
            f.tag_doppelklick.connect(lambda tag: (self.tag_waehlen(tag), self.termin_neu()))
            f.termin_doppelklick.connect(self.termin_bearbeiten)
            self.stapel.addWidget(f)
        links.addWidget(self.stapel, 1)
        mitte.addLayout(links, 3)

        rechts = QVBoxLayout()
        rechts.setSpacing(8)
        self.tag_titel = label("", 12, "text", fett=True)
        rechts.addWidget(self.tag_titel)
        self.tagesliste = QListWidget()
        self.tagesliste.setFont(schrift(10))
        self.tagesliste.itemDoubleClicked.connect(lambda it: self.termin_bearbeiten(it.data(ROLLE)))
        rechts.addWidget(self.tagesliste, 2)
        neu_t = Werkzeugknopf("➕ Termin an diesem Tag", "Neuen Termin anlegen (Doppelklick auf einen Tag geht auch)")
        neu_t.setStyleSheet(werkzeug_stil())
        neu_t.clicked.connect(self.termin_neu)
        rechts.addWidget(neu_t)
        rechts.addSpacing(6)
        kopf_a = QHBoxLayout()
        kopf_a.addWidget(label("✅ Aufgaben", 12, "text", fett=True))
        kopf_a.addStretch(1)
        self.k_erledigte = QCheckBox("Erledigte zeigen")
        self.k_erledigte.toggled.connect(lambda _a: self.aufgaben_zeigen())
        kopf_a.addWidget(self.k_erledigte)
        rechts.addLayout(kopf_a)
        self.neue_aufgabe = QLineEdit()
        self.neue_aufgabe.setPlaceholderText("➕ Neue Aufgabe … (Enter)")
        self.neue_aufgabe.returnPressed.connect(self._aufgabe_aus_feld)
        rechts.addWidget(self.neue_aufgabe)
        self.aufgabenliste = QListWidget()
        self.aufgabenliste.setFont(schrift(10))
        self.aufgabenliste.itemChanged.connect(self._abgehakt)
        self.aufgabenliste.itemDoubleClicked.connect(lambda it: self.aufgabe_bearbeiten(it.data(ROLLE)))
        rechts.addWidget(self.aufgabenliste, 3)
        mitte.addLayout(rechts, 2)
        v.addLayout(mitte, 1)
        self.status = melden(self)
        v.addWidget(self.status)
        for kurz, fn in (("Ctrl+Z", self.rueckgaengig), ("Ctrl+Y", self.wiederholen), ("Ctrl+T", self.termin_neu),
                         ("Ctrl+Shift+N", lambda: self.neue_aufgabe.setFocus())):
            QShortcut(QKeySequence(kurz), self, fn, context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self.tagesliste, self.termin_loeschen_markiert,
                  context=Qt.ShortcutContext.WidgetShortcut)
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self.aufgabenliste, self.aufgabe_loeschen_markiert,
                  context=Qt.ShortcutContext.WidgetShortcut)

    def _knoepfe(self) -> None:
        L = self.band.leiste("Start")
        L.knopf("➕", "Neuer Termin am gewählten Tag (Strg+T)", self.termin_neu, wort="Termin")
        L.knopf("✅", "Neue Aufgabe (Strg+Umschalt+N)", lambda: self.neue_aufgabe.setFocus(), wort="Aufgabe")
        L.trenner()
        L.knopf("↶", "Rückgängig (Strg+Z)", self.rueckgaengig, wort="Zurück")
        L.knopf("↷", "Wiederholen (Strg+Y)", self.wiederholen, wort="Wieder")
        L.trenner()
        self.k_monat = L.knopf("📆", "Ganzer Monat", lambda: self.ansicht("monat"), wort="Monat")
        self.k_woche = L.knopf("🗓", "Eine Woche mit allen Terminen", lambda: self.ansicht("woche"), wort="Woche")
        for k in (self.k_monat, self.k_woche):
            k.setCheckable(True)
        self.k_monat.setChecked(True)
        L = self.band.leiste("Ansicht")
        for modus in ("hell", "dunkel", "system"):
            zeichen, wort = {"hell": ("☀", "Hell"), "dunkel": ("🌙", "Dunkel"), "system": ("🖥", "System")}[modus]
            L.knopf(zeichen, f"Office in {wort}", lambda m=modus: self._aussehen(modus=m), wort=wort)

    def _aussehen(self, **wahl) -> None:
        fenster = self.window()
        if hasattr(fenster, "aussehen_setzen"):
            fenster.aussehen_setzen(**wahl)

    # -- Datei -----------------------------------------------------------------------------
    def im_ordner_oeffnen(self) -> None:
        """Den Planer dieses Office-Ordners öffnen (beim ersten Mal anlegen)."""
        self.laden(str(Path(self.ordner) / PL.DATEI))

    def laden(self, pfad: str) -> None:
        p = Path(pfad)
        planer = PL.Planer.oeffnen(p) if p.is_file() else PL.Planer.anlegen(p)
        if self.planer is not None:
            self.planer.schliessen()
        self.planer, self.pfad = planer, str(p)
        self.auffrischen()
        self._titel()

    def ungespeichert(self) -> bool:
        return False

    def speichern(self, unter: bool = False) -> bool:
        self.status.zeigen("✓ Alles ist schon gespeichert – jede Änderung landet sofort in der Datei.", "ok")
        return True

    def name(self) -> str:
        return "Planer"

    def _titel(self) -> None:
        self.titel_geaendert.emit(self.name())

    def schliessen_ok(self) -> bool:
        return True

    def beenden(self) -> None:
        if self.planer is not None:
            self.planer.schliessen()
            self.planer = None

    # -- Anzeigen --------------------------------------------------------------------------
    def flaeche(self) -> _Flaeche:
        return self.stapel.currentWidget()

    def ansicht(self, art: str) -> None:
        self.stapel.setCurrentWidget(self.woche if art == "woche" else self.monat)
        self.k_monat.setChecked(art != "woche")
        self.k_woche.setChecked(art == "woche")
        self.auffrischen()

    def tag_waehlen(self, tag: _dt.date) -> None:
        self.gewaehlt = tag
        self.auffrischen()

    def blaettern(self, schritt: int) -> None:
        if self.flaeche() is self.woche:
            self.tag_waehlen(self.gewaehlt + _dt.timedelta(days=7 * schritt))
            return
        m = self.gewaehlt.month - 1 + schritt
        j, m = self.gewaehlt.year + m // 12, m % 12 + 1
        import calendar
        self.tag_waehlen(_dt.date(j, m, min(self.gewaehlt.day, calendar.monthrange(j, m)[1])))

    def auffrischen(self) -> None:
        if self.planer is None:
            return
        for f in (self.monat, self.woche):
            f.gewaehlt = self.gewaehlt
        von, bis = self.flaeche().zeitraum()
        je_tag: dict[_dt.date, list] = {}
        for v in self.planer.vorkommen(von, bis):
            je_tag.setdefault(v.start.date(), []).append(v)
        self.flaeche().je_tag = je_tag
        self.flaeche().update()
        if self.flaeche() is self.woche:
            ende = von + _dt.timedelta(days=6)
            self.ueberschrift.setText(f"Woche {von.isocalendar()[1]} · {von:%d.%m.} – {ende:%d.%m.%Y}")
        else:
            self.ueberschrift.setText(f"{MONATE[self.gewaehlt.month - 1]} {self.gewaehlt.year}")
        self.tag_titel.setText(f"{TAGE_LANG[self.gewaehlt.weekday()]}, {self.gewaehlt:%d.%m.%Y}")
        self.tagesliste.clear()
        for v in self.planer.vorkommen(self.gewaehlt, self.gewaehlt):
            zusatz = "  🔁" if v.termin.get("wiederholung") else ""
            zusatz += "  🔔" if int(v.termin.get("erinnern", -1)) >= 0 else ""
            ort = f"\n     📍 {v.termin['ort']}" if v.termin.get("ort") else ""
            it = QListWidgetItem(f"{v.zeit_text()}  {v.termin['titel']}{zusatz}{ort}")
            it.setData(ROLLE, v.id)
            self.tagesliste.addItem(it)
        if not self.tagesliste.count():
            it = QListWidgetItem("Keine Termine – Doppelklick auf einen Tag legt einen an.")
            it.setFlags(Qt.ItemFlag.NoItemFlags)
            self.tagesliste.addItem(it)
        self.aufgaben_zeigen()
        offen = len(self.planer.aufgaben())
        self.status.rechts(f"{offen} offene Aufgabe{'n' if offen != 1 else ''}")

    def aufgaben_zeigen(self) -> None:
        if self.planer is None:
            return
        self.aufgabenliste.blockSignals(True)
        self.aufgabenliste.clear()
        heute = _dt.date.today().isoformat()
        for a in self.planer.aufgaben(self.k_erledigte.isChecked()):
            zeichen = {2: "‼️ ", 1: "❗ "}.get(a["wichtig"], "")
            text = zeichen + a["titel"]
            if a["faellig"]:
                tag = _dt.date.fromisoformat(a["faellig"])
                text += f"   · {'heute' if a['faellig'] == heute else tag.strftime('%d.%m.')}"
                if a["faellig"] < heute and not a["erledigt"]:
                    text += " ⏰"
            it = QListWidgetItem(text)
            it.setData(ROLLE, a["id"])
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if a["erledigt"] else Qt.CheckState.Unchecked)
            if a["erledigt"]:
                f = QFont(it.font())
                f.setStrikeOut(True)
                it.setFont(f)
                it.setForeground(QColor(FARBE["blass"]))
            elif a["faellig"] and a["faellig"] < heute:
                it.setForeground(QColor(FARBE["warn"]))
            self.aufgabenliste.addItem(it)
        self.aufgabenliste.blockSignals(False)

    # -- Termine ---------------------------------------------------------------------------
    def _fehler(self, e: Exception) -> None:
        self.status.zeigen(f"⚠ {klar(e)}", "warn", 8)

    def termin_neu(self) -> None:
        if self.planer is None:
            return
        felder = termin_dialog(self, tag=self.gewaehlt)
        if not felder or felder.get("loeschen"):
            return
        try:
            self.planer.termin_dazu(**felder)
        except WertFehler as e:
            self._fehler(e)
            return
        self.tag_waehlen(_dt.date.fromisoformat(PL.datum_iso(felder["datum"]) or self.gewaehlt.isoformat()))
        self.status.zeigen(f"✓ Termin „{felder['titel'].strip()}“ eingetragen", "ok")

    def termin_bearbeiten(self, nr) -> None:
        if self.planer is None or not isinstance(nr, int):
            return
        termin = self.planer.zeile("termine", nr)
        if termin is None:
            return
        felder = termin_dialog(self, termin)
        if not felder:
            return
        if felder.get("loeschen"):
            self._termin_loeschen(nr, termin)
            return
        try:
            self.planer.termin_setzen(nr, **felder)
        except WertFehler as e:
            self._fehler(e)
            return
        self.auffrischen()

    def _termin_loeschen(self, nr: int, termin: dict) -> None:
        wdh = " (mit allen Wiederholungen)" if termin.get("wiederholung") else ""
        if ja_nein(self, f"Termin „{termin['titel']}“{wdh} löschen? (Rückgängig holt ihn zurück.)", "Löschen",
                   "Behalten"):
            self.planer.termin_loeschen(nr)
            self.auffrischen()

    def termin_loeschen_markiert(self) -> None:
        it = self.tagesliste.currentItem()
        nr = it.data(ROLLE) if it is not None else None
        termin = self.planer.zeile("termine", nr) if self.planer is not None and isinstance(nr, int) else None
        if termin is not None:
            self._termin_loeschen(nr, termin)

    # -- Aufgaben --------------------------------------------------------------------------
    def _aufgabe_aus_feld(self) -> None:
        text = self.neue_aufgabe.text().strip()
        if not text or self.planer is None:
            return
        try:
            self.planer.aufgabe_dazu(titel=text)
        except WertFehler as e:
            self._fehler(e)
            return
        self.neue_aufgabe.clear()
        self.auffrischen()

    def _abgehakt(self, it: QListWidgetItem) -> None:
        nr = it.data(ROLLE)
        if self.planer is None or not isinstance(nr, int):
            return
        self.planer.aufgabe_setzen(nr, erledigt=it.checkState() == Qt.CheckState.Checked)
        self.auffrischen()

    def aufgabe_bearbeiten(self, nr) -> None:
        if self.planer is None or not isinstance(nr, int):
            return
        a = self.planer.zeile("aufgaben", nr)
        if a is None:
            return
        felder = aufgabe_dialog(self, a)
        if not felder:
            return
        if felder.get("loeschen"):
            self.planer.aufgabe_loeschen(nr)
        else:
            try:
                self.planer.aufgabe_setzen(nr, **felder)
            except WertFehler as e:
                self._fehler(e)
                return
        self.auffrischen()

    def aufgabe_loeschen_markiert(self) -> None:
        it = self.aufgabenliste.currentItem()
        nr = it.data(ROLLE) if it is not None else None
        if self.planer is not None and isinstance(nr, int):
            self.planer.aufgabe_loeschen(nr)
            self.auffrischen()
            self.status.zeigen("🗑 Aufgabe gelöscht (Rückgängig holt sie zurück)", "ok")

    def rueckgaengig(self) -> None:
        if self.planer is not None and self.planer.rueckgaengig():
            self.auffrischen()

    def wiederholen(self) -> None:
        if self.planer is not None and self.planer.wiederholen():
            self.auffrischen()

    # -- für die OfficeAI ------------------------------------------------------------------
    def _termin_zeile(self, v: PL.Vorkommen) -> str:
        t = v.termin
        teile = [f"#{v.id}", tag_text(v.start.date()), v.zeit_text(), t["titel"]]
        if t.get("ort"):
            teile.append(f"Ort: {t['ort']}")
        if t.get("wiederholung"):
            teile.append(f"wiederholt {PL.WIEDERHOLUNG[t['wiederholung']]}")
        if int(t.get("erinnern", -1)) >= 0:
            teile.append(f"Erinnerung {PL.ERINNERUNG.get(int(t['erinnern']), str(t['erinnern']) + ' min vorher')}")
        if t.get("notiz"):
            teile.append(f"Notiz: {t['notiz'][:200]}")
        return " · ".join(teile)

    def kontext(self, grenze: int = 24000) -> dict:
        if self.planer is None:
            return {"app": self.app, "name": "Planer", "kontext": "", "auswahl": ""}
        heute = _dt.date.today()
        von, bis = self.flaeche().zeitraum()
        von, bis = min(von, heute), max(bis, heute + _dt.timedelta(days=30))
        zeilen = [f"Termine {tag_text(von)} bis {tag_text(bis)} (Nummer · Tag · Zeit · Titel …):"]
        termine = self.planer.vorkommen(von, bis)
        zeilen += [self._termin_zeile(v) for v in termine[:KONTEXT_ZEILEN]] or ["(keine)"]
        if len(termine) > KONTEXT_ZEILEN:
            zeilen.append(f"[… {len(termine) - KONTEXT_ZEILEN} weitere …]")
        zeilen.append("")
        zeilen.append("Offene Aufgaben (Nummer · Titel · fällig · Wichtigkeit):")
        aufgaben = self.planer.aufgaben()
        for a in aufgaben[:KONTEXT_ZEILEN]:
            teile = [f"#{a['id']}", a["titel"]]
            if a["faellig"]:
                teile.append(f"fällig {tag_text(_dt.date.fromisoformat(a['faellig']))}")
            if a["wichtig"]:
                teile.append(PL.WICHTIG[a["wichtig"]])
            zeilen.append(" · ".join(teile))
        if not aufgaben:
            zeilen.append("(keine)")
        text = "\n".join(zeilen)
        if len(text) > grenze:
            text = text[:grenze] + "\n[… gekürzt …]"
        art = "Woche" if self.flaeche() is self.woche else "Monat"
        return {"app": self.app, "name": f"Planer · Ansicht {art}: {self.ueberschrift.text()}",
                "kontext": text, "auswahl": f"Gewählter Tag: {tag_text(self.gewaehlt)}"}

    def ki_aktion(self, a: dict) -> tuple[bool, str]:
        """Werkzeuge der OfficeAI (buero/werkzeuge.py: planer) – jede Änderung mit Rückgängig."""
        if self.planer is None:
            return False, "Der Planer ist nicht offen."
        name = a.get("tool")
        try:
            if name == "ansehen":
                k = self.kontext()
                return True, f"{k['name']} · {k['auswahl']}\n{k['kontext'][:8000]}"
            if name == "termin":
                felder = {k: a[k] for k in ("titel", "datum", "von", "bis", "ort", "notiz", "wiederholung",
                                            "erinnern") if k in a}
                if a.get("nr") not in (None, ""):
                    nr = int(a["nr"])
                    self.planer.termin_setzen(nr, **felder)
                    text = f"Termin #{nr} geändert."
                else:
                    nr = self.planer.termin_dazu(**felder)
                    text = f"Termin #{nr} eingetragen."
                t = self.planer.zeile("termine", nr)
                self.tag_waehlen(PL._zeitpunkt(t["beginn"])[0].date())
                return True, text
            if name == "termin_loeschen":
                nr = int(a.get("nr"))
                ok = self.planer.termin_loeschen(nr)
                self.auffrischen()
                return ok, f"Termin #{nr} gelöscht." if ok else f"Termin #{nr} gibt es nicht."
            if name == "aufgabe":
                felder = {k: a[k] for k in ("titel", "faellig", "wichtig", "notiz") if k in a}
                if a.get("nr") not in (None, ""):
                    nr = int(a["nr"])
                    self.planer.aufgabe_setzen(nr, **felder)
                    text = f"Aufgabe #{nr} geändert."
                else:
                    nr = self.planer.aufgabe_dazu(**felder)
                    text = f"Aufgabe #{nr} angelegt."
                self.auffrischen()
                return True, text
            if name == "abhaken":
                nr = int(a.get("nr"))
                erledigt = str(a.get("erledigt", True)).strip().lower() not in ("false", "nein", "0")
                self.planer.aufgabe_setzen(nr, erledigt=erledigt)
                self.auffrischen()
                return True, f"Aufgabe #{nr} {'erledigt' if erledigt else 'wieder offen'}."
            if name == "aufgabe_loeschen":
                nr = int(a.get("nr"))
                ok = self.planer.aufgabe_loeschen(nr)
                self.auffrischen()
                return ok, f"Aufgabe #{nr} gelöscht." if ok else f"Aufgabe #{nr} gibt es nicht."
            if name == "zeigen":
                if a.get("ansicht") in ("monat", "woche"):
                    self.ansicht(a["ansicht"])
                if a.get("datum"):
                    d = PL.datum_iso(a["datum"])
                    if d is None:
                        return False, f"„{a['datum']}“ ist kein Datum (TT.MM.JJJJ)."
                    self.tag_waehlen(_dt.date.fromisoformat(d))
                return True, f"Zeige {self.ueberschrift.text()}."
        except WertFehler as e:
            return False, str(e)
        except (TypeError, ValueError):
            return False, "nr: Nummer eines Termins bzw. einer Aufgabe (siehe #)."
        return False, f"Unbekannt: {name}"
