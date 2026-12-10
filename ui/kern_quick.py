"""kern_quick.py – Kern-Fenster (/kern → ändern) in Qt Quick; Aussehen in ui/qml/KernFenster.qml.

Gleiche Arbeitsweise wie kern_fenster.py: der ganze Kern-Stand der aktiven Persönlichkeit als JSON, direkt
bearbeitbar; „Speichern“ (Strg+S) schickt den Text an die Sitzung, die ihn prüft und mit Sicherung schreibt. Keine KI
dazwischen. Neu: das JSON ist eingefärbt (Schlüssel, Texte, Zahlen, true/false/null). Rückfall auf das bisherige
Fenster: Config `kern_fenster_alt` oder ein QML-Fehler.
"""
from __future__ import annotations

import json
import re

import quickbasis
from PySide6.QtCore import Property, QObject, Signal, Slot
from PySide6.QtGui import QColor, QFont, QKeySequence, QShortcut, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import QWidget

from design import FARBE

QML_DATEI = "KernFenster.qml"
HILFE = ("„kern“: alles am Körper, englisch – Gesicht, Augenfarbe, Haarfarbe und -länge, Haut, Körperform (Brust, "
         "Po, Taille, Statur), Tattoos, Piercings, Narben, Schmuck. Keine Kleidung (wird nicht gespeichert) und keine "
         "Frisur – die legt die Persönlichkeit je Bild mit dir fest.  ·  „sprechweise“: wie die Persönlichkeit redet.  ·  "
         "„gesperrt“: true = eine KI ändert nur nach deinem Ja.  ·  „vorher“: frühere Kerne für /kern zurueck.")
TITEL = "NemiCLI – Kern"


class JsonFarben(QSyntaxHighlighter):
    """Färbt JSON: Schlüssel, Texte, Zahlen, true/false/null und Klammern – Farben aus design.py."""

    _REGELN = (
        (re.compile(r'"(?:[^"\\]|\\.)*"(?=\s*:)'), "cyan", True),
        (re.compile(r'(?<=:)\s*"(?:[^"\\]|\\.)*"|(?<=[\[,])\s*"(?:[^"\\]|\\.)*"|^\s*"(?:[^"\\]|\\.)*"(?!\s*:)'), "ok", False),
        (re.compile(r"-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b"), "warn", False),
        (re.compile(r"\b(?:true|false|null)\b"), "lila", True),
        (re.compile(r"[{}\[\]]"), "dim", False),
    )

    def __init__(self, dokument):
        super().__init__(dokument)
        self._formate = []
        for muster, farbname, fett in self._REGELN:
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(FARBE[farbname]))
            if fett:
                fmt.setFontWeight(QFont.Weight.DemiBold)
            self._formate.append((muster, fmt))

    def highlightBlock(self, text: str) -> None:  # noqa: N802 – Qt-Name
        for muster, fmt in self._formate:
            for m in muster.finditer(text):
                self.setFormat(m.start(), m.end() - m.start(), fmt)


class Bruecke(QObject):
    geaendert = Signal()
    textNeu = Signal(str)
    titelNeu = Signal(str)

    def __init__(self, leitung, frage=None):
        super().__init__()
        self.leitung = leitung
        self.frage = frage or (lambda _text, _ja, _nein: True)
        self.name = ""
        self.basis: dict | None = None
        self.geladen_text = ""
        self.aktuell = ""
        self.verbunden = True
        self._gesperrt: bool | None = None
        self._status, self._farbe = "Lade den Kern …", "dim"
        self._farben = None

    def _stand(self) -> dict:
        return {"kopf": f"🧬 Kern von {self.name}" if self.name else "🧬 Kern", "hilfe": HILFE,
                "gesperrt": self._gesperrt,
                "sperre": ("eine KI ändert Kern und Sprechweise nur nach deinem Ja" if self._gesperrt
                           else "„gesperrt“: true schützt den Kern" if self._gesperrt is not None else ""),
                "status": self._status, "status_farbe": self._farbe, "verbunden": self.verbunden,
                "ungespeichert": self.ungespeichert()}

    stand = Property("QVariant", _stand, notify=geaendert)

    def ungespeichert(self) -> bool:
        return self.basis is not None and self.aktuell != self.geladen_text

    def _melden(self, text: str, farbname: str) -> None:
        self._status, self._farbe = text, farbname
        self.geaendert.emit()

    @Slot(QObject)
    def faerben(self, quick_dokument) -> None:
        self._farben = JsonFarben(quick_dokument.textDocument())

    @Slot(str)
    def textGeaendert(self, text: str) -> None:  # noqa: N802 – Name in QML
        vorher = self.ungespeichert()
        self.aktuell = text
        if self.ungespeichert() != vorher:
            self.titelNeu.emit(TITEL + (" ●" if self.ungespeichert() else ""))
            self.geaendert.emit()

    @Slot()
    def neuLaden(self) -> None:  # noqa: N802
        if not self.verbunden:
            return
        if self.ungespeichert() and not self.frage("Deine Änderungen sind noch nicht gespeichert. Verwerfen und neu "
                                                   "laden?", "Verwerfen", "Abbrechen"):
            return
        self._melden("Lade den Kern …", "dim")
        self.leitung.senden({"op": "laden"})

    @Slot()
    def speichern(self) -> None:
        if not self.verbunden or self.basis is None:
            return
        try:
            json.loads(self.aktuell)               # Tippfehler gleich hier zeigen; die Sitzung prüft alles
        except ValueError as e:
            self._melden(f"⚠ Kein gültiges JSON (Zeile {getattr(e, 'lineno', '?')}): {getattr(e, 'msg', e)}", "fehler")
            return
        self._melden("💾 speichere …", "dim")
        self.leitung.senden({"op": "speichern", "json": self.aktuell, "basis": self.basis, "name": self.name})

    def ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        if t in ("stand", "gespeichert"):
            self.name = str(ev.get("name") or "")
            self.basis = ev.get("basis") if isinstance(ev.get("basis"), dict) else {}
            self.geladen_text = str(ev.get("json") or "")
            self.aktuell = self.geladen_text
            self._gesperrt = bool(self.basis.get("gesperrt"))
            self.textNeu.emit(self.geladen_text)
            self.titelNeu.emit(TITEL)
            if (kleidung := [str(w) for w in ev.get("kleidung") or []]):
                self._melden(f"👗 Im Kern steht noch Kleidung ({', '.join(kleidung)}). Beim Malen fällt sie schon "
                             "weg – zum Speichern bitte aus dem Kern nehmen.", "warn")
            elif t == "gespeichert":
                self._melden("✅ Gespeichert – der alte Stand ist gesichert (/kern zurueck).", "ok")
            else:
                self._melden("Bearbeiten, dann „Speichern“ (Strg+S).", "dim")
        elif t == "fehler":
            self._melden("⚠ " + str(ev.get("text") or ""), "fehler")
        elif t == "vorne":
            if ev.get("name") and ev.get("name") != self.name:
                if self.ungespeichert():
                    self._melden(f"Im Terminal ist jetzt {ev['name']} aktiv – „Neu laden“ holt diesen Kern.", "warn")
                else:
                    self.leitung.senden({"op": "laden"})

    def getrennt(self) -> None:
        self.verbunden = False
        self._melden("Verbindung zur Sitzung getrennt – im Terminal /kern neu öffnen.", "fehler")


class KernQuickFenster(QWidget):
    """Fragt vor dem Schließen, wenn Änderungen nicht gespeichert sind."""

    bruecke: Bruecke | None = None

    def closeEvent(self, ev):  # noqa: N802
        b = self.bruecke
        if b is not None and b.verbunden and b.ungespeichert() and not b.frage(
                "Deine Änderungen sind noch nicht gespeichert. Fenster trotzdem schließen?", "Schließen", "Abbrechen"):
            ev.ignore()
            return
        ev.accept()


def fenster_bauen(leitung=None):
    import kern_fenster
    bruecke = Bruecke(leitung)
    fenster, warnungen = quickbasis.huelle(quickbasis.qml_ordner() / QML_DATEI, {"kern": bruecke}, TITEL,
                                           (820, 700), klasse=KernQuickFenster)
    fenster.bruecke = bruecke
    bruecke.frage = lambda text, ja, nein: kern_fenster.ja_nein(fenster, text, ja, nein)
    bruecke.titelNeu.connect(fenster.setWindowTitle)
    fenster._speichern = QShortcut(QKeySequence.StandardKey.Save, fenster, activated=bruecke.speichern)
    if leitung is not None and not warnungen:
        leitung.ereignis.connect(bruecke.ereignis)
        leitung.ereignis.connect(lambda ev: ev.get("t") == "vorne" and _nach_vorne(fenster))
        leitung.getrennt.connect(bruecke.getrennt)
        leitung.senden({"op": "laden"})
    return fenster, warnungen


def _nach_vorne(fenster) -> None:
    fenster.showNormal()
    fenster.raise_()
    fenster.activateWindow()


def starten() -> int:
    import kern_fenster
    from gui_fenster import leitung_oeffnen
    halter: dict = {}

    def vorher() -> bool:
        halter["leitung"] = leitung_oeffnen("/kern")
        return halter["leitung"] is not None

    return quickbasis.starten("NemiCLI.Kern", lambda: fenster_bauen(halter["leitung"]),
                              lambda: kern_fenster.KernFenster(halter["leitung"]), "kern_fenster_alt", vorher)
