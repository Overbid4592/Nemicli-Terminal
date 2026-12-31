"""quickbasis.py – Grundlage für Fenster mit Qt Quick / QML.

Die Bausteine liegen als QML-Modul „Nemi“ in ui/qml/Nemi (Karte, Schalter, Leiste, Statuszeile …). Farben, Schrift
und Rundungen kommen aus design.py und stehen in QML als `farbe`, `schrift` und `rund` bereit – dieselben Namen wie
in design.FARBE (z. B. farbe.flaeche_hell). Python reicht Daten über Kontext-Objekte hinein (z. B. ein ListenModell)
und empfängt Klicks über deren Slots und Signale.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QAbstractListModel, QByteArray, QModelIndex, Property, Qt, QUrl, Signal
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

import design

# Eigener Look: die nativen Windows-Stile übermalen Farben und Rundungen der Bausteine.
STIL = "Basic"
# Graustufen-Glättung für Text: Subpixel-Glättung schreibt auf durchsichtigen Teilen Farbe ohne Deckkraft,
# auf hellem Grund entstehen daraus farbige Säume. Muss vor dem ersten Qt-Quick-Fenster stehen.
os.environ.setdefault("QSG_DISTANCEFIELD_ANTIALIASING", "gray")
_ROLLE_0 = int(Qt.ItemDataRole.UserRole)


def qml_ordner() -> Path:
    """ui/qml – im Quelltext neben diesem Modul, in der exe unter NemiCLIT2 (sys._MEIPASS)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", "")) / "ui" / "qml"
    return Path(__file__).resolve().parent / "qml"


# Als Dict übergeben: QML sieht ein festes JS-Objekt (farbe.text …). Die Werte gelten ab dem Öffnen des Fensters,
# wie bei den Widget-Fenstern.
def farben() -> dict:
    return dict(design.FARBE)


def schrift() -> dict:
    """familie, px (Grundgröße der Oberfläche) und faktor – wächst mit /schriftgröße mit."""
    try:
        familie = design.familie()
    except Exception:                                  # ohne laufende Anwendung: Qt-Vorgabe
        familie = ""
    return {"familie": familie, "px": design.css_px(design.ROLLEN["fenster"][2]), "faktor": design.faktor()}


def rundungen() -> dict:
    return dict(design.RUND)


class ListenModell(QAbstractListModel):
    """Liste aus Dicts für QML: jeder Rollenname wird im Delegate eine `required property` gleichen Namens."""

    anzahlGeaendert = Signal()

    def __init__(self, rollen: list[str], parent=None):
        super().__init__(parent)
        self._rollen = list(rollen)
        self._zeilen: list[dict] = []

    def roleNames(self):
        return {_ROLLE_0 + i: QByteArray(n.encode()) for i, n in enumerate(self._rollen)}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._zeilen)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._zeilen):
            return None
        i = int(role) - _ROLLE_0
        return self._zeilen[index.row()].get(self._rollen[i]) if 0 <= i < len(self._rollen) else None

    def setzen(self, zeilen: list[dict]) -> None:
        self.beginResetModel()
        self._zeilen = [dict(z) for z in zeilen]
        self.endResetModel()
        self.anzahlGeaendert.emit()

    def angleichen(self, zeilen: list[dict], schluessel: str) -> None:
        """Wie setzen(), aber bei gleicher Reihe von Schlüsseln nur die geänderten Zeilen melden: QML behält dann
        seine Delegates (laufende Animationen, Aufklappen, Fokus) statt alles neu zu bauen."""
        neu = [dict(z) for z in zeilen]
        if [z.get(schluessel) for z in neu] != [z.get(schluessel) for z in self._zeilen]:
            self.setzen(neu)
            return
        for i, (alt, z) in enumerate(zip(self._zeilen, neu)):
            if alt != z:
                self._zeilen[i] = z
                self.dataChanged.emit(self.index(i), self.index(i))

    def einfuegen(self, pos: int, zeile: dict) -> None:
        pos = max(0, min(pos, len(self._zeilen)))
        self.beginInsertRows(QModelIndex(), pos, pos)
        self._zeilen.insert(pos, dict(zeile))
        self.endInsertRows()
        self.anzahlGeaendert.emit()

    def entfernen(self, pos: int) -> None:
        if not 0 <= pos < len(self._zeilen):
            return
        self.beginRemoveRows(QModelIndex(), pos, pos)
        del self._zeilen[pos]
        self.endRemoveRows()
        self.anzahlGeaendert.emit()

    def zeile(self, pos: int) -> dict:
        return dict(self._zeilen[pos]) if 0 <= pos < len(self._zeilen) else {}

    anzahl = Property(int, lambda self: len(self._zeilen), notify=anzahlGeaendert)


def _vorbereiten(engine, kontext: dict | None, warnungen: list[str]) -> None:
    engine.addImportPath(str(qml_ordner()))
    engine.warnings.connect(lambda fehler: warnungen.extend(f.toString() for f in fehler))
    halten = {"farbe": farben(), "schrift": schrift(), "rund": rundungen(), **(kontext or {})}
    for name, objekt in halten.items():
        engine.rootContext().setContextProperty(name, objekt)
    engine._nemi_halten = halten


def widget(datei: str | Path, kontext: dict | None = None, eltern=None, durchsichtig: bool = False):
    """QML in einem QQuickWidget – für Fenster, die daneben noch Widgets brauchen (z. B. die Nemi-Kugel).
    Die Wurzel der QML-Datei ist ein Item; es wächst mit dem Widget. Gibt (QQuickWidget, Warnungen) zurück.
    durchsichtig: der Fenstergrund scheint durch (Qt verlangt dafür, dass das Widget über den anderen liegt)."""
    from PySide6.QtQuickWidgets import QQuickWidget
    QQuickStyle.setStyle(STIL)
    w = QQuickWidget(eltern)
    if durchsichtig:
        w.setAttribute(Qt.WidgetAttribute.WA_AlwaysStackOnTop)
        w.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        w.setClearColor(Qt.GlobalColor.transparent)
    else:                                              # ab Werk weiß: blitzt beim Öffnen auf
        from PySide6.QtGui import QColor
        w.setClearColor(QColor(farben()["grund"]))
    warnungen: list[str] = []
    _vorbereiten(w.engine(), kontext, warnungen)
    w.setResizeMode(QQuickWidget.ResizeMode.SizeRootObjectToView)
    w.setSource(QUrl.fromLocalFile(str(datei)))
    for fehler in w.errors():
        text = fehler.toString()
        if text not in warnungen:
            warnungen.append(text)
    if w.rootObject() is None and not warnungen:
        warnungen.append(f"{Path(datei).name}: nichts geladen")
    return w, warnungen


def farben_setzen(ansicht) -> None:
    """Neue Farben (z. B. nach Hell/Dunkel im Office) in ein laufendes QQuickWidget: alle Bindungen an `farbe`
    werden neu ausgewertet."""
    neu = farben()
    halten = getattr(ansicht.engine(), "_nemi_halten", None)
    if isinstance(halten, dict):
        halten["farbe"] = neu
    if hasattr(ansicht, "setClearColor") and not ansicht.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground):
        from PySide6.QtGui import QColor
        ansicht.setClearColor(QColor(neu["grund"]))
    ansicht.rootContext().setContextProperty("farbe", neu)


def esc_anbinden(fenster, stoppen) -> None:
    """ESC hält im ganzen Fenster die laufende Arbeit an – schließt nichts und verwirft nichts. Ein Feld, das ESC
    selbst braucht (Suche leeren, Menü zu), bekommt es zuerst."""
    from PySide6.QtGui import QKeySequence, QShortcut
    fenster._esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), fenster, stoppen)


def huelle(datei: str | Path, kontext: dict, titel: str, groesse: tuple[int, int],
           mindest: tuple[int, int] | None = None, klasse=None):
    """Fenster mit QML-Inhalt, der das ganze Fenster füllt. Gibt (Fenster, Warnungen) zurück; das QQuickWidget
    liegt in fenster.ansicht. klasse: eigene QWidget-Unterklasse (z. B. mit closeEvent), sonst QWidget.
    Weitere Widgets (z. B. eine Kugel) dürfen darüber liegen. Hat ein Kontext-Objekt `stoppen`, ruft ESC es auf."""
    from PySide6.QtWidgets import QVBoxLayout, QWidget

    import design as D
    fenster = (klasse or QWidget)()
    fenster.setObjectName("quickfenster")
    fenster.setWindowTitle(titel)
    fenster.setStyleSheet(f"QWidget#quickfenster {{ background: {D.FARBE['grund']}; }}")
    fenster.resize(*groesse)
    if mindest:
        fenster.setMinimumSize(*mindest)
    lay = QVBoxLayout(fenster)
    lay.setContentsMargins(0, 0, 0, 0)
    fenster.ansicht, warnungen = widget(datei, kontext, fenster)
    lay.addWidget(fenster.ansicht)
    stopper = next((getattr(o, "stoppen") for o in kontext.values() if callable(getattr(o, "stoppen", None))), None)
    if stopper is not None:
        esc_anbinden(fenster, stopper)
    return fenster, warnungen


def rueckfall_gewuenscht(schluessel: str) -> bool:
    """Config-Schalter für das bisherige Widgets-Fenster (z. B. `termin_fenster_alt: true`)."""
    try:
        import config
        return bool(config.load().get(schluessel))
    except Exception:
        return False


def vermerken(text: str) -> None:
    try:
        import debugbericht
        debugbericht.ereignis(text)
    except Exception:
        pass


def starten(app_name: str, neu, alt, schalter: str, vorher=None) -> int:
    """Nebenfenster starten: neu() baut das Qt-Quick-Fenster und gibt (Fenster, Warnungen) zurück, alt() das
    bisherige. Bei Config-Schalter, Warnungen oder Fehler öffnet das bisherige – nie ohne Fenster.
    vorher(): läuft nach dem Anlegen der Anwendung (z. B. Leitung zur Sitzung öffnen); False bricht mit 1 ab."""
    from gui_fenster import _dunkler_rahmen, app_vorbereiten
    app = app_vorbereiten(app_name)
    if vorher is not None and not vorher():
        return 1
    fenster = None
    if not rueckfall_gewuenscht(schalter):
        try:
            neues, warnungen = neu()
            if warnungen:
                vermerken(f"{app_name}: Qt-Quick-Fenster nicht geladen, bisheriges: " + " | ".join(warnungen)[:800])
                neues.deleteLater()
            else:
                fenster = neues
        except Exception as e:
            vermerken(f"{app_name}: Qt-Quick-Fenster Fehler, bisheriges: {e}")
    if fenster is None:
        fenster = alt()
    import fensterlage
    fensterlage.anwenden(fenster, app_name)
    _dunkler_rahmen(fenster)
    fenster.show()
    return app.exec()


def laden(datei: str | Path, kontext: dict | None = None) -> tuple[QQmlApplicationEngine, list[str]]:
    """QML-Datei laden. kontext: Name -> Python-Objekt (Modelle, Brücken), in QML unter diesem Namen sichtbar.

    Gibt die Engine und die gesammelten Warnungen zurück (leer = sauber). Die Engine muss am Leben bleiben,
    solange das Fenster offen ist; sie hält auch die Kontext-Objekte."""
    QQuickStyle.setStyle(STIL)
    engine = QQmlApplicationEngine()
    warnungen: list[str] = []
    _vorbereiten(engine, kontext, warnungen)
    engine.load(QUrl.fromLocalFile(str(datei)))
    if not engine.rootObjects():
        warnungen.append(f"{Path(datei).name}: kein Fenster geladen")
    return engine, warnungen
