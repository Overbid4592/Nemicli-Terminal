"""office_datenbank.py – 🗃 Datenbank in Nemi Office: Liste mit Suche, Filter und Sortierung, Formular je Eintrag.

Jede Änderung landet sofort in der Datei (buero/datenbank.py, SQLite); Speichern gibt es nicht, Rückgängig schon.
Eigene Felder (Text, Notiz, Zahl, Datum, Ja/Nein, Auswahl, Bild), Vorlagen, Import aus Tabellen, Export nach
CSV, Excel, OpenDocument, Markdown und HTML.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QBuffer, QIODevice, QModelIndex, Qt, Signal
from PySide6.QtGui import QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCalendarWidget, QCheckBox, QComboBox, QDialog, QFileDialog,
                               QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QPlainTextEdit,
                               QScrollArea, QStackedWidget, QStyledItemDelegate, QTableView, QToolButton, QVBoxLayout,
                               QWidget, QWidgetAction)

from fehlertext import klar
from buero import ablage
from buero import datenbank as D
from buero.tabelle import Blatt, Mappe
from design import FARBE, schrift
from office_teile import Band, Werkzeugknopf, editor_uebernehmen, ja_nein, melden, werkzeug_stil

MAX_BILD_SEITE = 1600                 # Bilder werden vor dem Speichern höchstens so groß
VORSCHAU_ZEILE = 24                   # Bildchen in der Liste
ART_ZEICHEN = {"text": "Aa", "notiz": "¶", "zahl": "#", "datum": "📅", "janein": "☑", "auswahl": "▾", "bild": "🖼"}
EXPORT = {".csv": "CSV (;)", ".xlsx": "Excel", ".ods": "OpenDocument-Tabelle", ".md": "Markdown-Tabelle",
          ".html": "HTML"}
TABELLEN_STIL = (
    "QTableView#dbliste { background: #fdfdfb; color: #1f1f24; gridline-color: #dcdce3; border: none;"
    " selection-background-color: rgba(139, 92, 246, 60); selection-color: #1f1f24; }"
    "QTableView QLineEdit, QTableView QComboBox { background: #ffffff; color: #1f1f24; border: 2px solid #8b5cf6; }")


def _eingabe_stil() -> str:
    return (f"QLineEdit, QPlainTextEdit, QComboBox {{ background: {FARBE['flaeche']}; color: {FARBE['text']}; "
            f"border: 1px solid {FARBE['rand']}; border-radius: 7px; padding: 4px 8px; }}"
            f"QLineEdit:focus, QPlainTextEdit:focus {{ border: 1px solid {FARBE['cyan']}; }}"
            f"QCheckBox {{ color: {FARBE['text']}; }}"
            f"QCheckBox::indicator {{ width: 15px; height: 15px; border-radius: 4px; border: 1px solid "
            f"{FARBE['dim']}; background: {FARBE['flaeche_hell']}; }}"
            f"QCheckBox::indicator:checked {{ background: {FARBE['lila']}; border: 1px solid {FARBE['lila']}; }}")


def bild_bytes(pfad: str) -> bytes:
    """Bilddatei lesen, auf MAX_BILD_SEITE verkleinern, als JPEG (Fotos) oder PNG (mit Transparenz) zurückgeben."""
    bild = QImage(pfad)
    if bild.isNull():
        raise D.WertFehler("Das Bild lässt sich nicht lesen")
    if max(bild.width(), bild.height()) > MAX_BILD_SEITE:
        bild = bild.scaled(MAX_BILD_SEITE, MAX_BILD_SEITE, Qt.AspectRatioMode.KeepAspectRatio,
                           Qt.TransformationMode.SmoothTransformation)
    puffer = QBuffer()
    puffer.open(QIODevice.OpenModeFlag.WriteOnly)
    bild.save(puffer, "PNG" if bild.hasAlphaChannel() else "JPEG", 90)
    return bytes(puffer.data())


# ---------------------------------------------------------------------------
# Dialoge (eigene Funktionen, damit Tests sie ersetzen können)
# ---------------------------------------------------------------------------

def _dialog(parent, titel: str) -> tuple[QDialog, QVBoxLayout]:
    d = QDialog(parent)
    d.setWindowTitle(titel)
    d.setStyleSheet(f"QDialog {{ background: {FARBE['grund']}; }}" + _eingabe_stil() + werkzeug_stil())
    v = QVBoxLayout(d)
    v.setContentsMargins(24, 20, 24, 18)
    v.setSpacing(12)
    return d, v


def neu_dialog(parent) -> tuple[str, str] | None:
    """Vorlage und Name einer neuen Datenbank wählen – (vorlage, name) oder None."""
    from gui_fenster import Knopf, _dunkler_rahmen, label
    d, v = _dialog(parent, "Neue Datenbank")
    v.addWidget(label("Womit fangen wir an?", 13, "text", fett=True))
    name = QLineEdit()
    name.setPlaceholderText("Name (z. B. Meine Rezepte)")
    v.addWidget(name)
    wahl: dict = {}
    reihe = QHBoxLayout()
    for schluessel, (zeichen, titel, felder) in D.VORLAGEN.items():
        k = Knopf(f"{zeichen}  {titel}", mitte=True)
        k.setToolTip("Felder: " + ", ".join(f[0] for f in felder))
        k.clicked.connect(lambda _=False, s=schluessel: (wahl.__setitem__("v", s), d.accept()))
        reihe.addWidget(k)
    v.addLayout(reihe)
    v.addWidget(label("Felder kannst du jederzeit ändern, dazunehmen oder löschen.", 9.5, "blass"))
    _dunkler_rahmen(d)
    if d.exec() != QDialog.DialogCode.Accepted or "v" not in wahl:
        return None
    return wahl["v"], name.text().strip() or D.VORLAGEN[wahl["v"]][1]


def feld_dialog(parent, feld: D.Feld | None = None) -> dict | None:
    """Neues Feld (name, art, optionen) oder ein vorhandenes umbenennen/Auswahl-Werte ändern."""
    from gui_fenster import Knopf, _dunkler_rahmen, label
    d, v = _dialog(parent, "Feld")
    v.addWidget(label("Feld bearbeiten" if feld else "Neues Feld", 13, "text", fett=True))
    form = QFormLayout()
    name = QLineEdit(feld.name if feld else "")
    art = QComboBox()
    for k, t in D.ARTEN.items():
        art.addItem(f"{ART_ZEICHEN[k]}  {t}", k)
    if feld:
        art.setCurrentIndex(list(D.ARTEN).index(feld.art))
        art.setEnabled(False)
    optionen = QLineEdit(", ".join(feld.optionen) if feld else "")
    optionen.setPlaceholderText("Werte mit Komma getrennt, z. B. klein, mittel, groß")
    form.addRow(label("Name", 10), name)
    form.addRow(label("Art", 10), art)
    zeile_opt = label("Auswahl", 10)
    form.addRow(zeile_opt, optionen)
    v.addLayout(form)

    def art_gewechselt():
        an = art.currentData() == "auswahl"
        optionen.setVisible(an)
        zeile_opt.setVisible(an)
    art.currentIndexChanged.connect(art_gewechselt)
    art_gewechselt()
    h = QHBoxLayout()
    h.addStretch(1)
    ok = Knopf("Übernehmen", mitte=True)
    ok.akzent = True
    ok.clicked.connect(d.accept)
    ab = Knopf("Abbrechen", mitte=True)
    ab.clicked.connect(d.reject)
    h.addWidget(ab)
    h.addWidget(ok)
    v.addLayout(h)
    _dunkler_rahmen(d)
    if d.exec() != QDialog.DialogCode.Accepted:
        return None
    return {"name": name.text(), "art": art.currentData(), "optionen": optionen.text()}


def bild_waehlen(parent) -> str:
    pfad, _ = QFileDialog.getOpenFileName(parent, "Bild wählen", "", ablage.filter_text(ablage.BILD_OEFFNEN))
    return pfad


# ---------------------------------------------------------------------------
# Liste
# ---------------------------------------------------------------------------

class EintraegeModell(QAbstractTableModel):
    def __init__(self, seite: "DatenbankSeite"):
        super().__init__()
        self.seite = seite
        self.felder: list[D.Feld] = []
        self.zeilen: list[tuple[int, dict]] = []
        self.sortierung: tuple[int, bool] | None = None
        self._bilder: dict[int, QPixmap] = {}

    def setzen(self, felder: list[D.Feld], zeilen: list[tuple[int, dict]]) -> None:
        self.beginResetModel()
        self.felder, self.zeilen = felder, zeilen
        self.endResetModel()

    def zeile_neu(self, nr: int, werte: dict) -> None:
        for i, (n, _w) in enumerate(self.zeilen):
            if n == nr:
                self.zeilen[i] = (nr, werte)
                self.dataChanged.emit(self.index(i, 0), self.index(i, max(0, len(self.felder) - 1)))
                return

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.zeilen)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.felder)

    def _vorschau(self, bild_id) -> QPixmap | None:
        if bild_id not in self._bilder:
            daten = self.seite.db.bild(bild_id) if self.seite.db else None
            pix = QPixmap()
            if daten and pix.loadFromData(daten):
                pix = pix.scaledToHeight(VORSCHAU_ZEILE, Qt.TransformationMode.SmoothTransformation)
            self._bilder[bild_id] = pix
        pix = self._bilder[bild_id]
        return pix if not pix.isNull() else None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self.zeilen) or index.column() >= len(self.felder):
            return None
        f = self.felder[index.column()]
        wert = self.zeilen[index.row()][1].get(f.id)
        if role == Qt.ItemDataRole.DisplayRole:
            if f.art in ("janein", "bild"):
                return None
            t = D.anzeige(f, wert)
            return t.replace("\n", " ⏎ ")[:200] if f.art == "notiz" else t
        if role == Qt.ItemDataRole.EditRole:
            return D.anzeige(f, wert)
        if role == Qt.ItemDataRole.CheckStateRole and f.art == "janein":
            return Qt.CheckState.Checked if wert else Qt.CheckState.Unchecked
        if role == Qt.ItemDataRole.DecorationRole and f.art == "bild" and wert:
            return self._vorschau(wert)
        if role == Qt.ItemDataRole.ToolTipRole and f.art == "notiz" and wert:
            return str(wert)[:1500]
        if role == Qt.ItemDataRole.TextAlignmentRole and f.art == "zahl":
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return None

    def headerData(self, nr, ausrichtung, role=Qt.ItemDataRole.DisplayRole):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if ausrichtung == Qt.Orientation.Horizontal and nr < len(self.felder):
            f = self.felder[nr]
            pfeil = ""
            if self.sortierung and self.sortierung[0] == f.id:
                pfeil = " ▼" if self.sortierung[1] else " ▲"
            return f"{ART_ZEICHEN[f.art]}  {f.name}{pfeil}"
        if ausrichtung == Qt.Orientation.Vertical and nr < len(self.zeilen):
            return str(self.zeilen[nr][0])
        return None

    def flags(self, index):
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        f = self.felder[index.column()]
        basis = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if f.art == "janein":
            return basis | Qt.ItemFlag.ItemIsUserCheckable
        if f.art in ("notiz", "bild"):
            return basis                                   # im Formular bearbeiten (Doppelklick)
        return basis | Qt.ItemFlag.ItemIsEditable

    def setData(self, index, wert, role=Qt.ItemDataRole.EditRole):
        if not index.isValid():
            return False
        nr = self.zeilen[index.row()][0]
        f = self.felder[index.column()]
        if role == Qt.ItemDataRole.CheckStateRole and f.art == "janein":
            wert = Qt.CheckState(wert) == Qt.CheckState.Checked if not isinstance(wert, bool) else wert
            return self.seite.wert_setzen(nr, f, bool(wert))
        if role == Qt.ItemDataRole.EditRole:
            return self.seite.wert_setzen(nr, f, wert)
        return False


class FeldDelegat(QStyledItemDelegate):
    """Auswahl-Felder bekommen eine Klappliste, alles andere ein Textfeld."""

    def __init__(self, modell: EintraegeModell):
        super().__init__()
        self.modell = modell

    def createEditor(self, parent, option, index):
        f = self.modell.felder[index.column()]
        if f.art == "auswahl":
            box = QComboBox(parent)
            box.addItem("")
            box.addItems(f.optionen)
            return box
        e = super().createEditor(parent, option, index)
        if isinstance(e, QLineEdit) and f.art == "datum":
            e.setPlaceholderText("TT.MM.JJJJ")
        return e

    def setEditorData(self, editor, index):
        if isinstance(editor, QComboBox):
            editor.setCurrentText(str(index.data(Qt.ItemDataRole.EditRole) or ""))
            editor.showPopup()
            return
        super().setEditorData(editor, index)

    def setModelData(self, editor, model, index):
        if isinstance(editor, QComboBox):
            model.setData(index, editor.currentText(), Qt.ItemDataRole.EditRole)
            return
        super().setModelData(editor, model, index)


# ---------------------------------------------------------------------------
# Formular
# ---------------------------------------------------------------------------

class _Notiz(QPlainTextEdit):
    fertig = Signal()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.fertig.emit()


class FormularAnsicht(QScrollArea):
    """Ein Eintrag zum Ausfüllen: je Feld ein passendes Eingabefeld, gespeichert beim Verlassen des Feldes."""

    def __init__(self, seite: "DatenbankSeite"):
        super().__init__()
        self.seite = seite
        self.nr: int | None = None
        self.felder: list[D.Feld] = []
        self.eingaben: dict[int, QWidget] = {}
        self._fuellen = False
        self.setWidgetResizable(True)
        self.setObjectName("formular")
        self.setStyleSheet(f"QScrollArea#formular {{ background: {FARBE['grund']}; border: none; }}"
                           + _eingabe_stil() + werkzeug_stil())
        self.innen = QWidget()
        self.innen.setObjectName("formular_innen")
        self.innen.setStyleSheet(f"QWidget#formular_innen {{ background: {FARBE['grund']}; }}")
        self.setWidget(self.innen)
        aussen = QHBoxLayout(self.innen)
        aussen.setContentsMargins(40, 18, 40, 24)
        karte = QWidget()
        karte.setMaximumWidth(900)                 # lesbare Zeilenlänge, auch im breiten Fenster
        aussen.addStretch(1)
        aussen.addWidget(karte, 8)
        aussen.addStretch(1)
        self.v = QVBoxLayout(karte)
        self.v.setContentsMargins(0, 0, 0, 0)
        self.v.setSpacing(10)
        nav = QHBoxLayout()
        self.k_zurueck = Werkzeugknopf("◀", "Voriger Eintrag (Bild auf)")
        self.k_zurueck.clicked.connect(lambda: self.seite.blaettern(-1))
        self.k_vor = Werkzeugknopf("▶", "Nächster Eintrag (Bild ab)")
        self.k_vor.clicked.connect(lambda: self.seite.blaettern(1))
        from gui_fenster import label
        self.stelle = label("", 11, "text", fett=True)
        nav.addWidget(self.k_zurueck)
        nav.addWidget(self.stelle)
        nav.addWidget(self.k_vor)
        nav.addStretch(1)
        self.v.addLayout(nav)
        self.form = QFormLayout()
        self.form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
        self.form.setHorizontalSpacing(16)
        self.form.setVerticalSpacing(10)
        self.v.addLayout(self.form)
        self.leer = label("Noch kein Eintrag – ➕ Neu legt einen an.", 10.5, "blass")
        self.v.addWidget(self.leer)
        self.v.addStretch(1)

    def aufbauen(self, felder: list[D.Feld]) -> None:
        if [(f.id, f.name, f.art, f.optionen) for f in felder] == [(f.id, f.name, f.art, f.optionen)
                                                                    for f in self.felder]:
            return
        from gui_fenster import label
        while self.form.rowCount():
            self.form.removeRow(0)
        self.felder, self.eingaben = felder, {}
        for f in felder:
            w = self._eingabe(f)
            self.eingaben[f.id] = w
            self.form.addRow(label(f.name, 10.5, "dim"), w)

    def _eingabe(self, f: D.Feld) -> QWidget:
        if f.art == "notiz":
            e = _Notiz()
            e.setFixedHeight(110)
            e.fertig.connect(lambda f=f, e=e: self._notiz_fertig(f, e))
            return e
        if f.art == "janein":
            e = QCheckBox("Ja")
            e.toggled.connect(lambda an, f=f: self._uebernehmen(f, an))
            return e
        if f.art == "auswahl":
            e = QComboBox()
            e.addItem("")
            e.addItems(f.optionen)
            e.activated.connect(lambda _i, f=f, e=e: self._uebernehmen(f, e.currentText()))
            return e
        if f.art == "bild":
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 0, 0, 0)
            bild = QLabel()
            bild.setObjectName("bild")
            bild.setMinimumSize(120, 90)
            bild.setAlignment(Qt.AlignmentFlag.AlignCenter)
            bild.setStyleSheet(f"QLabel#bild {{ border: 1px dashed {FARBE['rand']}; border-radius: 8px; "
                               f"color: {FARBE['blass']}; }}")
            h.addWidget(bild)
            k = QVBoxLayout()
            waehlen = Werkzeugknopf("🖼 Bild wählen …", "Ein Bild vom PC in diesen Eintrag legen")
            waehlen.clicked.connect(lambda _=False, f=f: self.seite.bild_setzen(self.nr, f))
            weg = Werkzeugknopf("✕ Entfernen", "Das Bild aus dem Eintrag nehmen")
            weg.clicked.connect(lambda _=False, f=f: self._uebernehmen(f, None))
            k.addWidget(waehlen)
            k.addWidget(weg)
            k.addStretch(1)
            h.addLayout(k)
            h.addStretch(1)
            w.bild = bild
            return w
        e = QLineEdit()
        e.setPlaceholderText({"zahl": "Zahl", "datum": "TT.MM.JJJJ"}.get(f.art, ""))
        e.editingFinished.connect(lambda f=f, e=e: self._zeile_fertig(f, e))
        if f.art != "datum":
            return e
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(e, 1)
        k = QToolButton()
        k.setText("📅")
        k.setStyleSheet(werkzeug_stil())
        menue = QMenu(k)
        kal = QCalendarWidget()
        kal.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
        kal.setGridVisible(True)
        aktion = QWidgetAction(menue)
        aktion.setDefaultWidget(kal)
        menue.addAction(aktion)
        kal.clicked.connect(lambda tag, f=f, e=e: (menue.close(), e.setText(tag.toString("dd.MM.yyyy")),
                                                   self._uebernehmen(f, e.text())))
        k.setMenu(menue)
        k.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        h.addWidget(k)
        w.feld = e
        return w

    def _zeile_fertig(self, f: D.Feld, e: QLineEdit) -> None:
        """Getipptes einmal übernehmen; zurückgesetzt wird vorher, sonst schriebe festschreiben() es erneut."""
        if e.isModified():
            text = e.text()
            e.setModified(False)
            if not self._uebernehmen(f, text) and e.text() == text:
                e.setModified(True)                        # Datei nicht beschreibbar: beim nächsten Mal erneut

    def _notiz_fertig(self, f: D.Feld, e: _Notiz) -> None:
        """Nur Getipptes schreiben: ein bloßer Fokuswechsel überschriebe sonst neuere Werte mit dem alten Text."""
        if e.document().isModified():
            text = e.toPlainText()
            e.document().setModified(False)
            if not self._uebernehmen(f, text) and e.toPlainText() == text:
                e.document().setModified(True)

    def _uebernehmen(self, f: D.Feld, wert) -> bool:
        if self._fuellen or self.nr is None:
            return True
        return self.seite.wert_setzen(self.nr, f, wert)

    def festschreiben(self) -> None:
        """Was gerade im Fokus getippt wurde, sofort übernehmen (vor dem Blättern, Schließen, Wechsel)."""
        w = self.innen.focusWidget()
        if isinstance(w, _Notiz):
            w.fertig.emit()
        elif isinstance(w, QLineEdit) and w.isModified():
            w.editingFinished.emit()

    def zeigen(self, nr: int | None, werte: dict | None, stelle: int, anzahl: int) -> None:
        self.festschreiben()
        self.nr = nr if werte is not None else None
        self.leer.setVisible(self.nr is None)
        self.stelle.setText(f"Eintrag {stelle + 1} von {anzahl}  ·  #{nr}" if self.nr is not None else "")
        self.k_zurueck.setEnabled(self.nr is not None and stelle > 0)
        self.k_vor.setEnabled(self.nr is not None and stelle < anzahl - 1)
        self._fuellen = True
        try:
            for f in self.felder:
                w = self.eingaben.get(f.id)
                if w is None:
                    continue
                w.setEnabled(self.nr is not None)
                wert = (werte or {}).get(f.id)
                if f.art == "notiz":
                    w.setPlainText(str(wert or ""))
                    w.document().setModified(False)
                elif f.art == "janein":
                    w.setChecked(bool(wert))
                elif f.art == "auswahl":
                    w.setCurrentText(str(wert or ""))
                elif f.art == "bild":
                    daten = self.seite.db.bild(wert) if wert else None
                    pix = QPixmap()
                    if daten and pix.loadFromData(daten):
                        w.bild.setPixmap(pix.scaled(320, 220, Qt.AspectRatioMode.KeepAspectRatio,
                                                    Qt.TransformationMode.SmoothTransformation))
                    else:
                        w.bild.setPixmap(QPixmap())
                        w.bild.setText("kein Bild")
                else:
                    e = getattr(w, "feld", w)
                    e.setText(D.anzeige(f, wert))
                    e.setModified(False)
        finally:
            self._fuellen = False


# ---------------------------------------------------------------------------
# Die Seite
# ---------------------------------------------------------------------------

class DatenbankSeite(QWidget):
    titel_geaendert = Signal(str)
    gespeichert = Signal(str)

    app = "datenbank"

    def __init__(self, ordner: str, parent=None):
        super().__init__(parent)
        self.ordner = ordner
        self.pfad: str | None = None
        self.vereinfacht = None
        self.db: D.Datenbank | None = None
        self._veraendert = False                 # gibt es hier nicht (alles sofort gespeichert) – für das Fenster
        self._abgelehnt = ""                     # warum die letzte Eingabe nicht in die Datei kam
        self._gewarnt = False                    # Schließen deshalb schon einmal angehalten
        self.suche_text = ""
        self.filter: tuple[int, str, str] | None = None
        self.nr: int | None = None               # aktueller Eintrag

        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.band = Band()
        v.addWidget(self.band)
        self._knoepfe()

        zeile = QWidget()
        zeile.setObjectName("dbsuche")
        zeile.setStyleSheet(f"QWidget#dbsuche {{ background: {FARBE['leiste']}; border-bottom: 1px solid "
                            f"{FARBE['rand']}; }}" + _eingabe_stil() + werkzeug_stil())
        h = QHBoxLayout(zeile)
        h.setContentsMargins(10, 6, 10, 6)
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("🔍 In allen Feldern suchen …")
        self.suche.setClearButtonEnabled(True)
        self.suche.textChanged.connect(self._suche_geaendert)
        h.addWidget(self.suche, 2)
        h.addSpacing(10)
        self.f_feld = QComboBox()
        self.f_feld.setToolTip("Filter: nur Einträge, bei denen dieses Feld …")
        self.f_bed = QComboBox()
        for k, t in D.BEDINGUNGEN.items():
            self.f_bed.addItem(t, k)
        self.f_wert = QLineEdit()
        self.f_wert.setPlaceholderText("Wert")
        for w in (self.f_feld, self.f_bed):
            w.currentIndexChanged.connect(self._filter_geaendert)
        self.f_wert.textChanged.connect(self._filter_geaendert)
        self.f_feld.setMinimumWidth(150)
        self.f_feld.setMaximumWidth(240)
        self.f_wert.setMaximumWidth(240)
        h.addWidget(self.f_feld)
        h.addWidget(self.f_bed)
        h.addWidget(self.f_wert)
        from gui_fenster import label
        self.zahl = label("", 9.5, "dim", umbruch=False)
        h.addSpacing(8)
        h.addWidget(self.zahl)
        v.addWidget(zeile)

        self.stapel = QStackedWidget()
        self.modell = EintraegeModell(self)
        self.liste = QTableView()
        self.liste.setObjectName("dbliste")
        self.liste.setModel(self.modell)
        self.liste.setItemDelegate(FeldDelegat(self.modell))
        self.liste.setFont(schrift(10.5))
        self.liste.setStyleSheet(TABELLEN_STIL)
        self.liste.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.liste.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.liste.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked
                                   | QAbstractItemView.EditTrigger.EditKeyPressed
                                   | QAbstractItemView.EditTrigger.AnyKeyPressed)
        self.liste.horizontalHeader().setDefaultSectionSize(150)
        self.liste.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.liste.horizontalHeader().setSectionsClickable(True)
        self.liste.horizontalHeader().sectionClicked.connect(self._sortieren_nach)
        self.liste.horizontalHeader().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.liste.horizontalHeader().customContextMenuRequested.connect(self._feld_menue)
        self.liste.verticalHeader().setDefaultSectionSize(30)
        self.liste.doubleClicked.connect(self._doppelklick)
        self.liste.selectionModel().currentRowChanged.connect(lambda i, _a: self._aktuell_aus_liste(i))
        self.stapel.addWidget(self.liste)
        self.formular = FormularAnsicht(self)
        self.stapel.addWidget(self.formular)
        v.addWidget(self.stapel, 1)
        self.status = melden(self)
        v.addWidget(self.status)
        for kurz, fn in (("Ctrl+Z", self.rueckgaengig), ("Ctrl+Y", self.wiederholen),
                         ("Ctrl+F", lambda: self.suche.setFocus()), ("Ctrl+Shift+N", self.neuer_eintrag),
                         ("PgUp", lambda: self.blaettern(-1)), ("PgDown", lambda: self.blaettern(1))):
            QShortcut(QKeySequence(kurz), self, fn, context=Qt.ShortcutContext.WidgetWithChildrenShortcut)
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self.liste, self.loeschen,
                  context=Qt.ShortcutContext.WidgetShortcut)

    def _knoepfe(self) -> None:
        L = self.band.leiste("Start")
        L.knopf("➕", "Neuer Eintrag (Strg+Umschalt+N)", self.neuer_eintrag, wort="Neu")
        L.knopf("🗑", "Markierte Einträge löschen (Entf) – Rückgängig holt sie zurück", self.loeschen, wort="Löschen")
        L.trenner()
        L.knopf("↶", "Rückgängig (Strg+Z)", self.rueckgaengig, wort="Zurück")
        L.knopf("↷", "Wiederholen (Strg+Y)", self.wiederholen, wort="Wieder")
        L.trenner()
        self.k_liste = L.knopf("📋", "Alle Einträge als Liste", lambda: self.ansicht("liste"), wort="Liste")
        self.k_formular = L.knopf("📝", "Ein Eintrag zum Ausfüllen", lambda: self.ansicht("formular"), wort="Formular")
        for k in (self.k_liste, self.k_formular):
            k.setCheckable(True)
        self.k_liste.setChecked(True)
        L.trenner()
        L.knopf("📥", "Tabelle oder CSV anhängen – passende Spalten füllen die Felder, neue Spalten werden neue Felder",
                self.importieren_dialog, wort="Import")
        L.knopf("📤", "Als CSV, Excel, OpenDocument, Markdown oder HTML speichern (gezeigte Einträge)",
                self.exportieren_dialog, wort="Export")
        L = self.band.leiste("Felder")
        L.knopf("➕", "Neues Feld", self.feld_neu, wort="Feld")
        L.knopf("✏️", "Feld der aktuellen Spalte umbenennen oder Auswahl-Werte ändern", self.feld_bearbeiten,
                wort="Ändern")
        L.knopf("◀", "Feld nach links", lambda: self.feld_schieben(-1), wort="Links")
        L.knopf("▶", "Feld nach rechts", lambda: self.feld_schieben(1), wort="Rechts")
        L.trenner()
        L.knopf("🗑", "Feld der aktuellen Spalte löschen (mit allen Werten – Rückgängig holt es zurück)",
                self.feld_loeschen, wort="Löschen")
        L = self.band.leiste("Ansicht")
        for modus in ("hell", "dunkel", "system"):
            zeichen, wort = {"hell": ("☀", "Hell"), "dunkel": ("🌙", "Dunkel"), "system": ("🖥", "System")}[modus]
            L.knopf(zeichen, f"Office in {wort}", lambda m=modus: self._aussehen(modus=m), wort=wort)

    def _aussehen(self, **wahl) -> None:
        fenster = self.window()
        if hasattr(fenster, "aussehen_setzen"):
            fenster.aussehen_setzen(**wahl)

    # -- Datei -----------------------------------------------------------------------------
    def laden(self, pfad: str) -> None:
        db = D.Datenbank.oeffnen(pfad)
        if self.db is not None:
            self.db.schliessen()
        self.db = db
        self.pfad = pfad
        self.neu_laden()
        kopf = self.liste.horizontalHeader()
        for s in range(self.modell.columnCount()):          # so breit wie der Inhalt, lange Texte begrenzt
            kopf.resizeSection(s, max(110, min(340, max(self.liste.sizeHintForColumn(s), kopf.sectionSizeHint(s)) + 18)))
        self._titel()

    def ungespeichert(self) -> bool:
        return False

    def speichern(self, unter: bool = False) -> bool:
        if not self.festschreiben():
            return False                         # der Grund steht schon unten
        self.status.zeigen("✓ Alles ist schon gespeichert – jede Änderung landet sofort in der Datei.", "ok")
        return True

    def festschreiben(self) -> bool:
        """Offenen Zelleditor und Formularfeld übernehmen; False, wenn ein Wert nicht gespeichert werden konnte."""
        self._abgelehnt = ""
        editor_uebernehmen(self.liste)
        self.formular.festschreiben()
        return not self._abgelehnt

    def name(self) -> str:
        return Path(self.pfad).stem if self.pfad else "Neue Datenbank"

    def _titel(self) -> None:
        self.titel_geaendert.emit(self.name())

    def schliessen_ok(self) -> bool:
        if self.festschreiben() or self._gewarnt:
            return True
        self._gewarnt = True
        self.status.zeigen(f"⚠ Noch offen: Die letzte Eingabe wurde nicht gespeichert ({self._abgelehnt}). "
                           "Noch einmal schließen verwirft sie.", "warn", 15)
        return False

    def beenden(self) -> None:
        """Beim Schließen des Reiters: verwaiste Bilder entfernen und die Datei freigeben."""
        if self.db is not None:
            try:
                self.db.aufraeumen()
            except Exception:
                pass
            self.db.schliessen()
            self.db = None

    # -- Anzeigen --------------------------------------------------------------------------
    def _filter_liste(self) -> list[tuple]:
        if self.filter is None:
            return []
        fid, bed, wert = self.filter
        if bed not in D.OHNE_WERT and not str(wert).strip():
            return []
        return [(fid, bed, wert)]

    def neu_laden(self) -> None:
        if self.db is None:
            return
        felder = self.db.felder()
        alle = self.db.eintraege()
        sortierung = self.modell.sortierung
        if sortierung and not any(f.id == sortierung[0] for f in felder):
            sortierung = self.modell.sortierung = None
        try:
            zeilen = self.db.auswahl(self.suche_text, self._filter_liste(), sortierung, eintraege=alle)
        except D.WertFehler as e:
            self.status.zeigen(str(e), "warn")
            zeilen = alle
        self.modell._bilder.clear()
        self.modell.setzen(felder, zeilen)
        self._filter_felder(felder)
        self.formular.aufbauen(felder)
        gefiltert = bool(self.suche_text.strip() or self._filter_liste())
        self.zahl.setText(f"{len(zeilen)} von {len(alle)}" if gefiltert else f"{len(alle)} Einträge")
        self.status.rechts(f"{len(felder)} Felder · {len(alle)} Einträge")
        ids = [n for n, _w in zeilen]
        if self.nr not in ids:
            self.nr = ids[0] if ids else None
        self._auswahl_zeigen()

    def _filter_felder(self, felder: list[D.Feld]) -> None:
        jetzt = self.f_feld.currentData()
        self.f_feld.blockSignals(True)
        self.f_feld.clear()
        self.f_feld.addItem("Filter: –", None)
        for f in felder:
            if f.art != "bild":
                self.f_feld.addItem(f.name, f.id)
        i = self.f_feld.findData(jetzt)
        self.f_feld.setCurrentIndex(max(0, i))
        self.f_feld.blockSignals(False)
        self._filter_sichtbar()

    def _filter_sichtbar(self) -> None:
        an = self.f_feld.currentData() is not None
        self.f_bed.setVisible(an)
        self.f_wert.setVisible(an and self.f_bed.currentData() not in D.OHNE_WERT)

    def _suche_geaendert(self, text: str) -> None:
        self.suche_text = text
        self.neu_laden()

    def _filter_geaendert(self, *_a) -> None:
        self._filter_sichtbar()
        fid = self.f_feld.currentData()
        self.filter = (fid, self.f_bed.currentData(), self.f_wert.text()) if fid is not None else None
        self.neu_laden()

    def _sortieren_nach(self, spalte: int) -> None:
        if spalte >= len(self.modell.felder):
            return
        fid = self.modell.felder[spalte].id
        alt = self.modell.sortierung
        self.modell.sortierung = (fid, not alt[1]) if alt and alt[0] == fid else (fid, False)
        self.neu_laden()

    def _stelle(self) -> int:
        return next((i for i, (n, _w) in enumerate(self.modell.zeilen) if n == self.nr), -1)

    def _auswahl_zeigen(self) -> None:
        i = self._stelle()
        if i >= 0:
            aktuell = self.liste.currentIndex()
            if not aktuell.isValid() or aktuell.row() != i:
                self.liste.selectionModel().blockSignals(True)
                self.liste.setCurrentIndex(self.modell.index(i, max(0, aktuell.column())))
                self.liste.selectionModel().blockSignals(False)
        werte = self.modell.zeilen[i][1] if i >= 0 else None
        self.formular.zeigen(self.nr, werte, i, len(self.modell.zeilen))

    def _aktuell_aus_liste(self, index: QModelIndex) -> None:
        if index.isValid() and index.row() < len(self.modell.zeilen):
            self.nr = self.modell.zeilen[index.row()][0]
            self.formular.zeigen(self.nr, self.modell.zeilen[index.row()][1], index.row(), len(self.modell.zeilen))

    def ansicht(self, art: str) -> None:
        self.formular.festschreiben()
        self.stapel.setCurrentWidget(self.formular if art == "formular" else self.liste)
        self.k_liste.setChecked(art != "formular")
        self.k_formular.setChecked(art == "formular")
        self._auswahl_zeigen()

    def _doppelklick(self, index: QModelIndex) -> None:
        if index.isValid() and self.modell.felder[index.column()].art in ("notiz", "bild"):
            self.ansicht("formular")

    def blaettern(self, schritt: int) -> None:
        i = self._stelle() + schritt
        if 0 <= i < len(self.modell.zeilen):
            self.formular.festschreiben()
            self.nr = self.modell.zeilen[i][0]
            self._auswahl_zeigen()

    # -- Ändern ----------------------------------------------------------------------------
    def wert_setzen(self, nr: int, f: D.Feld, wert) -> bool:
        if self.db is None:
            return False
        try:
            self.db.eintrag_setzen(nr, {f.id: wert})
        except D.WertFehler as e:
            self._abgelehnt = klar(e)
            self.status.zeigen(f"⚠ {self._abgelehnt}", "warn", 8)
            self._auswahl_zeigen()
            return False
        except (sqlite3.Error, OSError) as e:              # gesperrt, voll, Laufwerk weg: Eingabe bleibt stehen
            self._abgelehnt = klar(e)
            self.status.zeigen(f"⚠ Nicht gespeichert: {self._abgelehnt}", "fehler", 12)
            return False
        self._gewarnt = False
        werte = self.db.eintrag(nr) or {}
        self.modell.zeile_neu(nr, werte)
        if self.nr == nr and self.stapel.currentWidget() is self.liste:
            self.formular.zeigen(nr, werte, self._stelle(), len(self.modell.zeilen))
        self.status.zeigen("✓ Gespeichert", "ok", 2)
        return True

    def bild_setzen(self, nr: int | None, f: D.Feld) -> None:
        if self.db is None or nr is None:
            return
        pfad = bild_waehlen(self)
        if not pfad:
            return
        try:
            bild_id = self.db.bild_dazu(bild_bytes(pfad))
        except (D.WertFehler, OSError) as e:
            self.status.zeigen(f"⚠ {klar(e)}", "warn")
            return
        self.wert_setzen(nr, f, bild_id)
        self._auswahl_zeigen()

    def neuer_eintrag(self, werte: dict | None = None) -> int | None:
        if self.db is None:
            return None
        try:
            nr = self.db.eintrag_dazu(werte or {})
        except D.WertFehler as e:
            self.status.zeigen(f"⚠ {klar(e)}", "warn")
            return None
        self.suche.blockSignals(True)          # ein neuer, leerer Eintrag soll sichtbar sein
        self.suche.clear()
        self.suche.blockSignals(False)
        self.suche_text, self.filter = "", None
        self.f_feld.setCurrentIndex(0)
        self.nr = nr
        self.neu_laden()
        if self.stapel.currentWidget() is self.formular:
            felder = [f for f in self.modell.felder if f.art not in ("bild",)]
            if felder and (w := self.formular.eingaben.get(felder[0].id)) is not None:
                getattr(w, "feld", w).setFocus()
        else:
            i = self._stelle()
            if i >= 0:
                self.liste.scrollTo(self.modell.index(i, 0))
        return nr

    def _markierte(self) -> list[int]:
        reihen = sorted({i.row() for i in self.liste.selectionModel().selectedRows()})
        if not reihen and self.nr is not None:
            return [self.nr]
        return [self.modell.zeilen[r][0] for r in reihen if r < len(self.modell.zeilen)]

    def loeschen(self) -> None:
        if self.db is None:
            return
        nummern = self._markierte() if self.stapel.currentWidget() is self.liste else (
            [self.nr] if self.nr is not None else [])
        if not nummern:
            return
        text = "diesen Eintrag" if len(nummern) == 1 else f"diese {len(nummern)} Einträge"
        if not ja_nein(self, f"Wirklich {text} löschen? (Rückgängig holt sie zurück.)", "Löschen", "Behalten"):
            return
        i = self._stelle()
        n = self.db.eintraege_loeschen(nummern)
        rest = [z for z, _w in self.modell.zeilen if z not in nummern]
        self.nr = rest[min(max(0, i), len(rest) - 1)] if rest else None
        self.neu_laden()
        self.status.zeigen(f"🗑 {n} Eintrag gelöscht" if n == 1 else f"🗑 {n} Einträge gelöscht", "ok")

    def rueckgaengig(self) -> None:
        if self.db is not None and self.db.rueckgaengig():
            self.neu_laden()
            self.status.zeigen("↶ Rückgängig", "dim", 2)

    def wiederholen(self) -> None:
        if self.db is not None and self.db.wiederholen():
            self.neu_laden()
            self.status.zeigen("↷ Wiederholt", "dim", 2)

    # -- Felder ----------------------------------------------------------------------------
    def _aktuelles_feld(self) -> D.Feld | None:
        i = self.liste.currentIndex()
        felder = self.modell.felder
        if i.isValid() and i.column() < len(felder):
            return felder[i.column()]
        return felder[0] if felder else None

    def _feld_menue(self, punkt) -> None:
        spalte = self.liste.horizontalHeader().logicalIndexAt(punkt)
        if 0 <= spalte < len(self.modell.felder):
            i = self.liste.currentIndex()
            self.liste.setCurrentIndex(self.modell.index(max(0, i.row()), spalte))
        menue = QMenu(self)
        menue.setStyleSheet(werkzeug_stil())
        menue.addAction("➕ Neues Feld", self.feld_neu)
        menue.addAction("✏️ Ändern", self.feld_bearbeiten)
        menue.addAction("◀ Nach links", lambda: self.feld_schieben(-1))
        menue.addAction("▶ Nach rechts", lambda: self.feld_schieben(1))
        menue.addSeparator()
        menue.addAction("🗑 Löschen", self.feld_loeschen)
        menue.exec(self.liste.horizontalHeader().mapToGlobal(punkt))

    def feld_neu(self) -> None:
        if self.db is None:
            return
        wahl = feld_dialog(self)
        if not wahl:
            return
        try:
            f = self.db.feld_dazu(wahl["name"], wahl["art"], wahl.get("optionen"))
        except D.WertFehler as e:
            self.status.zeigen(f"⚠ {klar(e)}", "warn")
            return
        self.neu_laden()
        self.status.zeigen(f"✓ Neues Feld „{f.name}“", "ok")

    def feld_bearbeiten(self) -> None:
        f = self._aktuelles_feld()
        if self.db is None or f is None:
            return
        wahl = feld_dialog(self, f)
        if not wahl:
            return
        try:
            self.db.feld_aendern(f.id, name=wahl["name"], optionen=wahl.get("optionen"))
        except D.WertFehler as e:
            self.status.zeigen(f"⚠ {klar(e)}", "warn")
            return
        self.neu_laden()

    def feld_schieben(self, richtung: int) -> None:
        f = self._aktuelles_feld()
        if self.db is None or f is None:
            return
        self.db.feld_verschieben(f.id, richtung)
        self.neu_laden()
        neu = next((i for i, x in enumerate(self.modell.felder) if x.id == f.id), 0)
        self.liste.setCurrentIndex(self.modell.index(max(0, self._stelle()), neu))

    def feld_loeschen(self) -> None:
        f = self._aktuelles_feld()
        if self.db is None or f is None:
            return
        if not ja_nein(self, f"Feld „{f.name}“ mit allen Werten löschen? (Rückgängig holt es zurück.)",
                       "Löschen", "Behalten"):
            return
        self.db.feld_loeschen(f.id)
        self.neu_laden()
        self.status.zeigen(f"🗑 Feld „{f.name}“ gelöscht", "ok")

    # -- Austausch -------------------------------------------------------------------------
    def importieren_dialog(self) -> None:
        pfad, _ = QFileDialog.getOpenFileName(self, "Tabelle anhängen", self.ordner,
                                              ablage.filter_text(ablage.TABELLE_OEFFNEN))
        if pfad:
            self.importieren(pfad)

    def importieren(self, pfad: str) -> bool:
        if self.db is None:
            return False
        try:
            mappe = ablage.tabelle_laden(pfad)
            blatt = mappe.blaetter[0]
            z, s = blatt.groesse()
            zeilen = [[mappe.anzeige(blatt, i, j) for j in range(s)] for i in range(z)]
            n, neu, weg = self.db.importieren(zeilen)
        except Exception as e:
            self.status.zeigen(f"⚠ Nicht übernommen: {klar(e)}", "warn", 10)
            return False
        self.neu_laden()
        text = f"✓ {n} Einträge aus {Path(pfad).name} angehängt"
        if neu:
            text += f" · neue Felder: {', '.join(neu)}"
        if weg:
            text += f" · {weg} Werte passten nicht und blieben leer"
        self.status.zeigen(text, "ok", 12)
        return True

    def exportieren_dialog(self) -> None:
        vorschlag = str(ablage.neuer_pfad(self.ordner, self.name(), ".xlsx"))
        pfad, _ = QFileDialog.getSaveFileName(self, "Exportieren", vorschlag, ablage.filter_text(EXPORT, alle=False))
        if pfad:
            self.exportieren(pfad if Path(pfad).suffix else pfad + ".xlsx")

    def exportieren(self, pfad: str) -> bool:
        if self.db is None:
            return False
        if Path(pfad).suffix.lower() not in EXPORT:
            self.status.zeigen(f"⚠ Als {Path(pfad).suffix or '(ohne Endung)'} kann ich nicht exportieren.", "warn")
            return False
        from buero.tabformate import _text_eingabe
        blatt = Blatt(self.name()[:31] or "Datenbank")
        arten = [f.art for f in self.db.felder() if f.art != "bild"]        # Spalten wie in als_zeilen
        for i, zeile in enumerate(self.db.als_zeilen(self.modell.zeilen)):
            for j, wert in enumerate(zeile):
                if wert != "":
                    text = i == 0 or (arten[j] if j < len(arten) else "text") in ("text", "notiz", "auswahl")
                    blatt.zellen[(i, j)] = _text_eingabe(wert) if text else (
                        wert if not wert.startswith("=") else "'" + wert)
        for j in range(len(self.modell.felder)):
            blatt.formate[(0, j)] = {"fett": True, "hg": "#e4dfec"}
        try:
            ablage.tabelle_speichern(pfad, Mappe([blatt]))
        except Exception as e:
            self.status.zeigen(f"⚠ Nicht exportiert: {klar(e)}", "fehler")
            return False
        self.status.zeigen(f"✓ Exportiert: {Path(pfad).name} ({len(self.modell.zeilen)} Einträge)", "ok")
        return True

    # -- für die OfficeAI ------------------------------------------------------------------
    def _felder_text(self) -> str:
        teile = []
        for f in self.modell.felder:
            t = f"{f.name} ({f.art}"
            if f.optionen:
                t += ": " + " | ".join(f.optionen)
            teile.append(t + ")")
        return ", ".join(teile)

    def kontext(self, grenze: int = 24000) -> dict:
        if self.db is None:
            return {"app": self.app, "name": self.name(), "kontext": "", "auswahl": ""}
        text = self.db.als_markdown(self.modell.zeilen, max_zeichen=grenze)
        gesamt = self.db.anzahl()
        lage = []
        if self.suche_text.strip():
            lage.append(f"Suche: „{self.suche_text.strip()}“")
        if self._filter_liste():
            fid, bed, wert = self._filter_liste()[0]
            f = next((x for x in self.modell.felder if x.id == fid), None)
            lage.append(f"Filter: {f.name if f else fid} {D.BEDINGUNGEN[bed]} {wert}".rstrip())
        auswahl = f"Aktueller Eintrag: #{self.nr}" if self.nr is not None else "Kein Eintrag gewählt."
        if lage:
            auswahl += " · " + " · ".join(lage)
        return {"app": self.app,
                "name": f"{self.name()} · {len(self.modell.zeilen)} von {gesamt} Einträgen gezeigt · "
                        f"Felder: {self._felder_text()}",
                "kontext": text, "auswahl": auswahl}

    def ki_aktion(self, a: dict) -> tuple[bool, str]:
        """Werkzeuge der OfficeAI (buero/werkzeuge.py: datenbank) – jede Änderung mit Rückgängig."""
        if self.db is None:
            return False, "Keine Datenbank offen."
        name = a.get("tool")
        try:
            if name == "ansehen":
                k = self.kontext()
                return True, f"{k['name']}\n{k['auswahl']}\n{k['kontext'][:6000]}"
            if name == "suchen":
                self.suche.setText(str(a.get("suche") or ""))
                feld = a.get("feld")
                if feld:
                    f = self.db.feld(feld)
                    bed = str(a.get("bedingung") or "enthaelt")
                    if f is None or bed not in D.BEDINGUNGEN:
                        return False, (f"Feld „{feld}“ oder Bedingung „{bed}“ gibt es nicht – Felder: "
                                       f"{self._felder_text()}; Bedingungen: {', '.join(D.BEDINGUNGEN)}.")
                    self.f_feld.setCurrentIndex(max(0, self.f_feld.findData(f.id)))
                    self.f_bed.setCurrentIndex(max(0, self.f_bed.findData(bed)))
                    self.f_wert.setText(str(a.get("wert") if a.get("wert") is not None else ""))
                else:
                    self.f_feld.setCurrentIndex(0)
                n = len(self.modell.zeilen)
                return True, f"{n} Treffer.\n" + self.db.als_markdown(self.modell.zeilen, max_zeilen=30)
            if name == "eintragen":
                liste = a.get("eintraege") if isinstance(a.get("eintraege"), list) else [a.get("werte") or {}]
                if not all(isinstance(w, dict) for w in liste):
                    return False, "werte bzw. eintraege: Objekte {Feldname: Wert}."
                ids = self.db.eintraege_dazu(liste)
                self.nr = ids[-1] if ids else self.nr
                self.neu_laden()
                return True, f"{len(ids)} Eintrag/Einträge angelegt: " + ", ".join(f"#{n}" for n in ids)
            if name == "aendern":
                nr = int(a.get("nr"))
                self.db.eintrag_setzen(nr, a.get("werte") or {})
                self.nr = nr
                self.neu_laden()
                return True, f"Eintrag #{nr} geändert."
            if name == "loeschen":
                roh = a.get("nr")
                nummern = [int(x) for x in (roh if isinstance(roh, list) else [roh])]
                n = self.db.eintraege_loeschen(nummern)
                self.neu_laden()
                return (n > 0), f"{n} Eintrag/Einträge gelöscht." if n else "Diese Nummern gibt es nicht."
            if name == "feld":
                f = self.db.feld(a.get("name"))
                if f is None:
                    f = self.db.feld_dazu(a.get("name"), str(a.get("art") or "text"), a.get("optionen"))
                    text = f"Feld „{f.name}“ ({f.art}) angelegt."
                else:
                    self.db.feld_aendern(f.id, name=a.get("neu_name"), optionen=a.get("optionen"))
                    text = f"Feld „{f.name}“ geändert."
                self.neu_laden()
                return True, text
            if name == "sortieren":
                f = self.db.feld(a.get("feld"))
                if f is None:
                    return False, f"Feld „{a.get('feld')}“ gibt es nicht – Felder: {self._felder_text()}."
                self.modell.sortierung = (f.id, bool(a.get("absteigend")) and str(a.get("absteigend")).lower()
                                          not in ("false", "nein", "0"))
                self.neu_laden()
                return True, f"Nach „{f.name}“ sortiert."
        except D.WertFehler as e:
            return False, str(e)
        except (TypeError, ValueError):
            return False, "nr: Nummer eines Eintrags (siehe Spalte #)."
        return False, f"Unbekannt: {name}"
