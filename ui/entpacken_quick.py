"""entpacken_quick.py – Sichtbares Fenster zum Entpacken (`--entpacken`) in Qt Quick; Aussehen in
ui/qml/EntpackenFenster.qml.

Die Arbeit ist dieselbe wie in entpacken_fenster.py – die Methoden für Faden, Unpackt-Lauf, Schutzfrage, Einlesen,
Ergebnis und Schließen werden von dort übernommen, nicht nachgebaut. Neu ist nur die Anzeige: Phase, Balken mit
Schimmer, Protokoll in Farben, Ergebnis-Karte. Rückfall auf das bisherige Fenster: Config `entpacken_fenster_alt`
oder ein QML-Fehler.
"""
from __future__ import annotations

import threading
from pathlib import Path

import entpacken
import entpacken_fenster as EF
import quickbasis
from PySide6.QtCore import Property, QObject, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QMessageBox, QVBoxLayout, QWidget

from design import FARBE

QML_DATEI = "EntpackenFenster.qml"
PROTOKOLL_MAX = 5000


class Bruecke(QObject):
    geaendert = Signal()

    def __init__(self, fenster):
        super().__init__()
        self.fenster = fenster
        self._stand = {"titel": "", "ziel": "", "phase": "", "prozent": 0, "status": "Startet …", "datei": "",
                       "ende": "", "fertig": False, "ordner": False, "abbrechen_an": True}
        self._zeilen: list[str] = []
        self.protokoll = quickbasis.ListenModell(["zeile", "ton", "fett"], self)

    def _hol_stand(self):
        return self._stand

    def _hol_protokoll(self):
        return self.protokoll

    stand = Property("QVariant", _hol_stand, notify=geaendert)
    zeilen = Property(QObject, _hol_protokoll, constant=True)

    def setzen(self, **werte) -> None:
        self._stand = {**self._stand, **werte}
        self.geaendert.emit()

    def zeile(self, text: str, art: str) -> None:
        if self.protokoll.anzahl >= PROTOKOLL_MAX:
            self.protokoll.entfernen(0)
            self._zeilen.pop(0)
        self._zeilen.append(text)
        self.protokoll.einfuegen(self.protokoll.anzahl, {"zeile": text, "ton": EF.ART_FARBE.get(art, "text"),
                                                         "fett": art == "head"})

    @Slot()
    def abbrechen(self) -> None:
        self.fenster._abbrechen()

    @Slot()
    def schliessen(self) -> None:
        self.fenster.close()

    @Slot()
    def ordnerZeigen(self) -> None:  # noqa: N802 – Name in QML
        self.fenster._ordner_zeigen()

    @Slot()
    def kopieren(self) -> None:
        QGuiApplication.clipboard().setText("\n".join(self._zeilen))


class EntpackenQuick(QWidget):
    """Gleiche Arbeit wie EntpackenFenster; nur die Anzeige-Methoden schreiben in die Brücke."""

    # Arbeit unverändert übernommen (Faden, Unpackt, Schutzfrage, Einlesen, Ergebnis, Schließen)
    starten = EF.EntpackenFenster.starten
    _ergebnis_melden = EF.EntpackenFenster._ergebnis_melden
    _arbeit = EF.EntpackenFenster._arbeit
    _einlesen = EF.EntpackenFenster._einlesen
    _geraet_festlegen = staticmethod(EF.EntpackenFenster._geraet_festlegen)
    _frage = EF.EntpackenFenster._frage
    _frage_zeigen = EF.EntpackenFenster._frage_zeigen
    closeEvent = EF.EntpackenFenster.closeEvent

    def __init__(self, quelle: Path, ziel: Path, ergebnis: Path, profil: str | None, einlesen: bool):
        super().__init__()
        self.quelle, self.ziel, self.ergebnisdatei = quelle, ziel, ergebnis
        self.profil, self.einlesen = profil, einlesen
        self.abbruch = threading.Event()
        self.antwort_da = threading.Event()
        self.antwort = False
        self.laeuft = False
        self.schliessen_nach_ende = False
        self._box: QMessageBox | None = None
        self._gemeldet = False
        self.bote = EF.Bote()
        self.bote.protokoll.connect(self._protokoll)
        self.bote.fortschritt.connect(self._fortschritt)
        self.bote.datei.connect(self._datei)
        self.bote.phase.connect(self._phase)
        self.bote.frage.connect(self._frage_zeigen)
        self.bote.fertig.connect(self._fertig)

        self.setObjectName("entpacken")
        self.setWindowTitle(f"NemiCLI – Entpacken: {quelle.name}")
        self.setStyleSheet(f"QWidget#entpacken {{ background: {FARBE['grund']}; }}")
        self.resize(820, 680)
        self.bruecke = Bruecke(self)
        self.bruecke.setzen(titel=f"📦 {quelle.name}", ziel=f"Ziel: {ziel}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.ansicht, self.warnungen = quickbasis.widget(quickbasis.qml_ordner() / QML_DATEI,
                                                         {"entpacken": self.bruecke}, self)
        lay.addWidget(self.ansicht)
        quickbasis.esc_anbinden(self, self._abbrechen)

    # -- Anzeige (GUI-Faden) ---------------------------------------------------------
    def _protokoll(self, text: str, art: str) -> None:
        self.bruecke.zeile(text, art)

    def _fortschritt(self, erledigt: int, gesamt: int, text: str) -> None:
        werte = {"prozent": int(erledigt * 1000 / max(gesamt, 1))}
        if text:
            werte["status"] = text
        self.bruecke.setzen(**werte)

    def _datei(self, name: str, erledigt: int, gesamt: int) -> None:
        self.bruecke.setzen(prozent=int(erledigt * 1000 / max(gesamt, 1)), status=f"{erledigt} von {gesamt}",
                            datei=f"📖 {name}")

    def _phase(self, text: str) -> None:
        self.bruecke.setzen(phase=text)

    def _fertig(self, ergebnis: dict) -> None:
        self.laeuft = False
        self.antwort_da.set()
        code = ergebnis.get("code", 3)
        zeilen = [f"Dateien: {ergebnis.get('dateien', 0)} in {ergebnis.get('ordner', 0)} Ordnern"
                  + (f" · Chats: {ergebnis['chats']}" if ergebnis.get("chats") else "")]
        if ergebnis.get("fehler"):
            zeilen.append(f"Fehler: {ergebnis['fehler']} (siehe Zuordnung.csv)")
        zeilen.append("Geprüft ✓ (Größe, CRC32, SHA-256)" if ergebnis.get("geprueft") else "Geprüft: nicht vollständig")
        if self.einlesen:
            zeilen.append(f"Ins Gedächtnis eingelesen: {ergebnis.get('eingelesen', 0)}")
        zeilen.append(f"Zielordner: {ergebnis.get('ziel') or self.ziel}")
        werte = {"phase": entpacken.CODE_TEXT.get(code, f"Ende (Code {code})"), "status": "", "datei": "",
                 "ende": "\n".join(zeilen), "fertig": True, "ordner": self.ziel.is_dir(), "code": code}
        if code in (0, 1, 5):
            werte["prozent"] = 1000
        self.bruecke.setzen(**werte)
        if self.schliessen_nach_ende:
            self.close()

    def _abbrechen(self) -> None:
        if self.laeuft:
            self.abbruch.set()
            self.antwort_da.set()
            if self._box is not None:
                self._box.reject()
            self.bruecke.setzen(abbrechen_an=False, status="Wird abgebrochen …")

    def _ordner_zeigen(self) -> None:
        # Nur den Ordner zeigen – keine entpackte Datei öffnen.
        if self.ziel.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.ziel)))


def hauptprogramm(argv: list[str]) -> int:
    from gui_fenster import _dunkler_rahmen, app_vorbereiten
    try:
        a = EF.argumente(argv)
    except SystemExit:
        return 2
    app = app_vorbereiten("NemiCLI.Entpacken")
    args = (Path(a.quelle), Path(a.ziel), Path(a.ergebnis), a.profil, a.einlesen)
    fenster = None
    if not quickbasis.rueckfall_gewuenscht("entpacken_fenster_alt"):
        try:
            neu = EntpackenQuick(*args)
            if neu.warnungen:
                quickbasis.vermerken("Entpacken: Qt-Quick-Fenster nicht geladen, bisheriges: " + " | ".join(neu.warnungen)[:800])
                neu.deleteLater()
            else:
                fenster = neu
        except Exception as e:
            quickbasis.vermerken(f"Entpacken: Qt-Quick-Fenster Fehler, bisheriges: {e}")
    if fenster is None:
        fenster = EF.EntpackenFenster(*args)
    import fensterlage
    fensterlage.anwenden(fenster, "NemiCLI.Entpacken")
    _dunkler_rahmen(fenster)
    fenster.show()
    fenster.raise_()
    fenster.activateWindow()
    fenster.setWindowState(fenster.windowState() & ~Qt.WindowState.WindowMinimized)
    QTimer.singleShot(0, fenster.starten)
    app.exec()
    return 0
