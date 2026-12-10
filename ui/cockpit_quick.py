"""cockpit_quick.py – 🧭 Cockpit als eigenes Fenster (`--cockpit`, F3) in Qt Quick; Aussehen in
ui/qml/CockpitFenster.qml.

Gleiches Verhalten wie cockpit_fenster.py: die Sitzung schickt einmal je Sekunde die Werte (Grafikkarte, Tempo,
Kontext, Hintergrund-Aufgaben, Todo, Wache); das Fenster nimmt beim Öffnen nicht den Fokus; Position, Größe und
„immer im Vordergrund“ merkt sich die Sitzung. Neu: VRAM und Last als runde Anzeigen, alle Werte gleiten weich.
Rückfall auf das bisherige Fenster: Config `cockpit_fenster_alt` oder ein QML-Fehler.
"""
from __future__ import annotations

import cockpit_fenster as CF
import quickbasis
from PySide6.QtCore import Property, QObject, QRect, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from design import FARBE

QML_DATEI = "CockpitFenster.qml"


def ansicht(d: dict) -> dict:
    """Werte eines „stand“ für QML: Anteile 0..1, Farben, fertige Texte."""
    raus: dict = {}
    g = d.get("gpu")
    if g:
        vram = g["belegt"] / max(1, g["gesamt"])
        raus["gpu"] = {"da": True, "vram": vram, "vram_farbe": CF.ampel(vram),
                       "vram_text": f"{g['belegt'] / 2**30:.1f} / {g['gesamt'] / 2**30:.0f} GB".replace(".", ","),
                       "last": max(0.0, min(1.0, g["last"] / 100)), "last_text": f"{g['last']} %",
                       "temp": f"{g['temp']}°", "name": str(g.get("name") or "")}
    else:
        raus["gpu"] = {"da": False, "name": "keine NVIDIA-Karte erkannt", "vram": 0, "last": 0}
    tempo = d.get("tempo") or {}
    teile = []
    if tempo.get("jetzt"):
        teile.append(f"jetzt {tempo['jetzt']:.0f}")
    if tempo.get("zuletzt") is not None:
        teile.append(f"zuletzt {tempo['zuletzt']:.0f} · Mittel {tempo['mittel']:.0f}")
    werte = [max(0.0, float(w)) for w in (tempo.get("verlauf") or [])][-14:]
    oben = max(werte) if werte and max(werte) > 0 else 1.0
    raus["tempo"] = {"text": " · ".join(teile) + " tok/s" if teile else "noch keine Antwort",
                     "verlauf": [w / oben for w in werte]}
    k = d.get("kontext") or {}
    if k.get("gesamt"):
        anteil = k["voll"] / k["gesamt"]
        raus["kontext"] = {"da": True, "anteil": anteil, "farbe": CF.ampel(anteil),
                           "text": f"{CF.tokens(k['voll'])} / {CF.tokens(k['gesamt'])}", "modell": k.get("modell") or ""}
    else:
        raus["kontext"] = {"da": False, "anteil": 0, "farbe": CF.GRUEN, "text": "–", "modell": k.get("modell") or ""}
    aufgaben = d.get("aufgaben") or []
    raus["hg"] = {"sichtbar": bool(aufgaben), "text": "\n".join(f"#{a.get('nr')} {a.get('titel')}" for a in aufgaben),
                  "stand": str(d.get("fortschritt") or ""),
                  "anteil": float(d["anteil"]) if d.get("anteil") is not None else -1.0}
    todo = d.get("todo") or {}
    raus["todo"] = {"sichtbar": bool(todo.get("punkte")),
                    "titel": f"📋 Todo  {todo.get('erledigt', 0)}/{todo.get('gesamt', 0)}" if todo.get("punkte") else "📋 Todo",
                    "text": "\n".join(([f"🎯 {todo['ziel']}"] if todo.get("ziel") else [])
                                      + [f"{p['zeichen']} {p['text']}" for p in todo.get("punkte") or []])}
    raus["wache"] = {"sichtbar": bool(d.get("wache")), "text": str(d.get("wache") or "")}
    return raus


class Bruecke(QObject):
    geaendert = Signal()
    obenGeaendert = Signal()

    def __init__(self, fenster):
        super().__init__()
        self.fenster = fenster
        self._werte = ansicht({})
        self._oben = True

    def _hol_werte(self):
        return self._werte

    def _hol_oben(self):
        return self._oben

    werte = Property("QVariant", _hol_werte, notify=geaendert)
    oben = Property(bool, _hol_oben, notify=obenGeaendert)

    def zeigen(self, d: dict) -> None:
        self._werte = ansicht(d)
        self.geaendert.emit()

    def oben_setzen(self, an: bool) -> None:
        self._oben = an
        self.obenGeaendert.emit()

    @Slot(str)
    def klick(self, ziel: str) -> None:
        self.fenster.klick(ziel)

    @Slot(bool)
    def obenUmschalten(self, an: bool) -> None:  # noqa: N802 – Name in QML
        self.oben_setzen(an)
        self.fenster.oben_anwenden(an)


class CockpitQuick(QWidget):
    def __init__(self, leitung=None):
        super().__init__(None, Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setObjectName("cockpit")
        self.setWindowTitle("🧭 NemiCLI Cockpit")
        self.setStyleSheet(f"QWidget#cockpit {{ background: {FARBE['grund']}; }}")
        self.resize(*CF.GROESSE)
        self.leitung = leitung
        self._lage_da = False
        self._merken = QTimer(self, singleShot=True, interval=CF.MERKEN_MS, timeout=self._lage_senden)
        self.bruecke = Bruecke(self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.ansicht, self.warnungen = quickbasis.widget(quickbasis.qml_ordner() / QML_DATEI,
                                                         {"cockpit": self.bruecke}, self)
        self.ansicht.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        lay.addWidget(self.ansicht)
        if leitung is not None and not self.warnungen:
            leitung.ereignis.connect(self._ereignis)
            leitung.getrennt.connect(QApplication.quit)
            leitung.senden({"op": "laden"})

    def _ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        if t == "stand":
            self.bruecke.zeigen(ev)
        elif t == "lage":
            self._lage_setzen(ev.get("lage"), bool(ev.get("oben", True)))
        elif t == "schliessen":
            self.close()

    def klick(self, ziel: str) -> None:
        if self.leitung is not None:
            self.leitung.senden({"op": "klick", "ziel": ziel})

    def _lage_setzen(self, lage, oben: bool) -> None:
        self.bruecke.oben_setzen(oben)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, oben)
        rechteck = QRect(*lage) if lage else None
        if rechteck is None or not any(s.availableGeometry().intersects(rechteck) for s in QGuiApplication.screens()):
            frei = QGuiApplication.primaryScreen().availableGeometry()
            rechteck = QRect(frei.right() - CF.GROESSE[0] - 16, frei.top() + 40, *CF.GROESSE)
        self.setGeometry(rechteck)
        self._lage_da = True
        self.show()

    def oben_anwenden(self, an: bool) -> None:
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, an)
        self.show()
        self._lage_senden()

    def _lage_senden(self) -> None:
        if self.leitung is None or not self._lage_da:
            return
        r = self.geometry()
        self.leitung.senden({"op": "lage", "x": r.x(), "y": r.y(), "breite": r.width(), "hoehe": r.height(),
                             "oben": self.bruecke.oben})

    def moveEvent(self, ev) -> None:  # noqa: N802
        super().moveEvent(ev)
        if self._lage_da:
            self._merken.start()

    def resizeEvent(self, ev) -> None:  # noqa: N802
        super().resizeEvent(ev)
        if self._lage_da:
            self._merken.start()

    def closeEvent(self, ev) -> None:  # noqa: N802
        self._lage_senden()
        super().closeEvent(ev)
        QTimer.singleShot(200, QApplication.quit)          # die Lage geht noch über die Leitung


def starten() -> int:
    from gui_fenster import _dunkler_rahmen, app_vorbereiten, leitung_oeffnen
    app = app_vorbereiten("NemiCLI.Cockpit")
    leitung = leitung_oeffnen("F3")
    if leitung is None:
        return 1
    fenster = None
    if not quickbasis.rueckfall_gewuenscht("cockpit_fenster_alt"):
        try:
            neu = CockpitQuick(leitung)
            if neu.warnungen:
                quickbasis.vermerken("Cockpit: Qt-Quick-Fenster nicht geladen, bisheriges: " + " | ".join(neu.warnungen)[:800])
                neu.deleteLater()
            else:
                fenster = neu
        except Exception as e:
            quickbasis.vermerken(f"Cockpit: Qt-Quick-Fenster Fehler, bisheriges: {e}")
    if fenster is None:
        fenster = CF.Cockpit(leitung)
    _dunkler_rahmen(fenster)
    QTimer.singleShot(1500, lambda: fenster._lage_da or fenster._lage_setzen(None, True))   # Sitzung antwortet nicht
    return app.exec()
