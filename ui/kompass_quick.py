"""kompass_quick.py – 🧭 Kompass in Qt Quick (`--kompass`); Aussehen in ui/qml/KompassFenster.qml.

Gleiches Verhalten wie kompass_fenster.py: Begleitfenster neben dem Terminal, nimmt nie den Tastatur-Fokus. Die
Sitzung schickt bei jeder Änderung der Eingabe den Text; der passende Befehl leuchtet oben auf, seine Unterpunkte
stehen als Knöpfe darunter. Ein Klick setzt den Befehl in die Eingabe – ausgeführt wird erst mit Enter im Terminal.
Rückfall auf das bisherige Fenster: Config `kompass_fenster_alt` oder ein QML-Fehler.
"""
from __future__ import annotations

import kompass_fenster as KF
import quickbasis
from PySide6.QtCore import Property, QObject, Qt, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from design import FARBE

QML_DATEI = "KompassFenster.qml"


def karte(befehl: dict, unter: list[dict], thema: tuple[str, str] | None, bester: bool) -> dict:
    eintraege = unter or [{"zusatz": "", "anzeige": f"{befehl['name']} einsetzen", "frage": None}]
    return {"name": befehl["name"], "kurz": str(befehl.get("kurz") or ""),
            "thema": f"{thema[0]} {thema[1]}" if thema else "", "saetze": KF.saetze(befehl.get("lang") or ""),
            "unter": [{"anzeige": str(u.get("anzeige") or ""), "tipp": f"{befehl['name']} {u.get('zusatz', '')}".strip()}
                      for u in eintraege],
            "spalten": 1 if max(len(str(u.get("anzeige") or "")) for u in eintraege) > 28 else 2,
            "bester": bester}


class Bruecke(QObject):
    geaendert = Signal()

    def __init__(self, leitung=None):
        super().__init__()
        self.leitung = leitung
        self.befehle = KF.Befehle({})
        self._zuletzt = None
        self._hinweis = "Tipp weiter – der passende Befehl leuchtet auf."
        self._unter: dict[str, list[dict]] = {}
        self.modell = quickbasis.ListenModell(["name", "kurz", "thema", "saetze", "unter", "spalten", "bester"], self)

    def _hol_hinweis(self) -> str:
        return self._hinweis

    def _hol_modell(self):
        return self.modell

    hinweis = Property(str, _hol_hinweis, notify=geaendert)
    karten = Property(QObject, _hol_modell, constant=True)

    def befehle_setzen(self, daten: dict) -> None:
        self.befehle = KF.Befehle(daten)
        self._zuletzt = None

    def zeigen_fuer(self, eingabe: str) -> None:
        treffer, bester = self.befehle.suchen(eingabe)
        schluessel = (tuple(b["name"] for b in treffer), bester)
        if schluessel == self._zuletzt:
            return
        self._zuletzt = schluessel
        if bester:
            treffer = [self.befehle.liste[bester]] + [b for b in treffer if b["name"] != bester]
        zeilen = []
        self._unter = {}
        for b in treffer[:KF.KARTEN_MAX]:
            unter = self.befehle.unter.get(b["name"], [])
            self._unter[b["name"]] = unter or [{"zusatz": "", "anzeige": "", "frage": None}]
            zeilen.append(karte(b, unter, self.befehle.thema_von.get(b["name"]), b["name"] == bester))
        self.modell.angleichen(zeilen, "name")
        anzahl = len(treffer)
        if not treffer:
            self._hinweis = "Kein Befehl passt dazu. Lösch ein paar Buchstaben und versuch es anders."
        elif bester:
            self._hinweis = f"{bester} leuchtet auf · {anzahl} passende" if anzahl > 1 else f"{bester} leuchtet auf"
        else:
            self._hinweis = f"Alle {anzahl} Befehle · tipp weiter, z. B. /wache"
        self.geaendert.emit()

    @Slot(str, int)
    def waehlen(self, name: str, i: int) -> None:
        """Klick: Befehl in die Eingabe. Braucht er noch etwas („{}“), bleibt ein Leerzeichen zum Weitertippen."""
        befehl = self.befehle.liste.get(name)
        unter = self._unter.get(name, [])
        if befehl is None or not 0 <= i < len(unter):
            return
        u = unter[i]
        text = f"{befehl['name']} {u.get('zusatz', '')}".strip()
        if "{}" in text:
            text = text.replace("{}", "").rstrip() + " "
            if u.get("frage"):
                self._hinweis = f"↳ {u['frage']}"
                self.geaendert.emit()
        if self.leitung is not None:
            self.leitung.senden({"op": "einsetzen", "text": text})


class KompassQuick(QWidget):
    """Begleitfenster: nimmt keinen Fokus, bleibt oben, dockt neben das Fenster, in dem getippt wird."""

    def __init__(self, leitung=None):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setObjectName("kompass")
        self.setWindowTitle("🧭 Kompass")
        self.setStyleSheet(f"QWidget#kompass {{ background: {FARBE['grund']}; }}")
        self.resize(520, 680)
        self._zu = False                   # vom Nutzer geschlossen: bis zur nächsten neuen „/“-Eingabe
        self.bruecke = Bruecke(leitung)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.ansicht, self.warnungen = quickbasis.widget(quickbasis.qml_ordner() / QML_DATEI,
                                                         {"kompass": self.bruecke}, self)
        self.ansicht.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.ansicht.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        lay.addWidget(self.ansicht)
        if leitung is not None and not self.warnungen:
            leitung.ereignis.connect(self._ereignis)
            leitung.getrennt.connect(QApplication.quit)
            leitung.senden({"op": "laden"})

    def _ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        if t == "befehle":
            self.bruecke.befehle_setzen(ev)
        elif t == "eingabe":
            if self._zu:
                return
            if not self.isVisible():
                self._andocken()
                self.show()
            self.bruecke.zeigen_fuer(str(ev.get("text") or ""))
        elif t == "verstecken":
            self._zu = False
            self.hide()

    def closeEvent(self, ev) -> None:  # noqa: N802
        ev.ignore()                        # der Prozess bleibt: das nächste „/“ öffnet sofort
        self._zu = True
        self.hide()

    def _andocken(self) -> None:
        """Rechts neben das Fenster im Vordergrund (dort wird getippt), sonst links; Höhe wie dieses Fenster."""
        r = KF._vordergrund_rechteck()
        bildschirm = QGuiApplication.screenAt(r.center()) if r is not None else None
        bildschirm = bildschirm or QGuiApplication.primaryScreen()
        frei = bildschirm.availableGeometry()
        if r is None:
            self.move(frei.right() - self.width() - 20, frei.top() + 40)
            return
        hoehe = max(420, min(r.height(), frei.height()))
        x = r.right() + 8 if r.right() + 8 + self.width() <= frei.right() else r.left() - 8 - self.width()
        x = max(frei.left(), min(x, frei.right() - self.width()))
        y = max(frei.top(), min(r.top(), frei.bottom() - hoehe))
        self.setGeometry(x, y, self.width(), hoehe)


def starten() -> int:
    """Wie kompass_fenster.starten(): das Fenster erscheint erst mit der ersten „/“-Eingabe."""
    from gui_fenster import _dunkler_rahmen, app_vorbereiten, leitung_oeffnen
    app = app_vorbereiten("NemiCLI.Kompass")
    leitung = leitung_oeffnen("/kompass an")
    if leitung is None:
        return 1
    app.setQuitOnLastWindowClosed(False)           # verstecken beendet nicht; die Sitzung trennt am Ende
    fenster = None
    if not quickbasis.rueckfall_gewuenscht("kompass_fenster_alt"):
        try:
            neu = KompassQuick(leitung)
            if neu.warnungen:
                quickbasis.vermerken("Kompass: Qt-Quick-Fenster nicht geladen, bisheriges: " + " | ".join(neu.warnungen)[:800])
                neu.deleteLater()
            else:
                fenster = neu
        except Exception as e:
            quickbasis.vermerken(f"Kompass: Qt-Quick-Fenster Fehler, bisheriges: {e}")
    if fenster is None:
        fenster = KF.Kompass(leitung)
    _dunkler_rahmen(fenster)
    return app.exec()
