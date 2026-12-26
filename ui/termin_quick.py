"""termin_quick.py – Zeitplan für den Auto-Vollscan (/wache termin) in Qt Quick; Aussehen in ui/qml/TerminFenster.qml.

Gleiche Bedienung wie termin_fenster.py: Wochentage anklicken, Uhrzeit wählen, „bei Systemstart“ dazu – „Speichern“
schreibt den Plan in den Schlüsselordner (wache/termin.py), den die KI nicht erreicht. Rückfall auf das bisherige
Fenster: Config `termin_fenster_alt` oder ein QML-Fehler.
"""
from __future__ import annotations

import time

from fehlertext import klar
import quickbasis
from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from wache import termin as T

QML_DATEI = "TerminFenster.qml"
SCHNELL = (("Jeden Tag", tuple(range(7))), ("Werktags", tuple(range(5))), ("Wochenende", (5, 6)), ("Keinen", ()))


class Bruecke(QObject):
    geaendert = Signal()
    fertig = Signal()

    def __init__(self, plan: dict | None = None):
        super().__init__()
        plan = plan if plan is not None else T.plan_lesen()
        self._tage = [i in plan["tage"] for i in range(len(T.TAGE))]
        self._uhrzeit = str(plan["uhrzeit"])
        self._systemstart = bool(plan["systemstart"])
        self._status, self._status_farbe = "", "dim"

    # -- Stand für QML
    def _stand(self) -> dict:
        return {"namen": list(T.TAGE), "tage": list(self._tage), "stunde": int(self._uhrzeit[:2]),
                "minute": int(self._uhrzeit[3:5]), "systemstart": self._systemstart,
                "schnell": [s[0] for s in SCHNELL], "vorschau": self.vorschau(),
                "status": self._status, "status_farbe": self._status_farbe}

    stand = Property("QVariant", _stand, notify=geaendert)

    def auswahl(self) -> dict:
        return T.plan_normal({"tage": [i for i, an in enumerate(self._tage) if an], "uhrzeit": self._uhrzeit,
                              "systemstart": self._systemstart, "geaendert": time.time()})

    def vorschau(self) -> str:
        plan = self.auswahl()
        if not T.aktiv(plan):
            return "Kein Zeitplan – der Vollscan läuft nur, wenn du ihn startest."
        text = "📅 " + T.beschreibung(plan)
        n = T.naechster_termin(plan, time.time())
        if n:
            text += (f"\nNächster Scan: {T.TAGE[time.localtime(n).tm_wday]} "
                     f"{time.strftime('%d.%m. um %H:%M', time.localtime(n))}")
        return text

    # -- Klicks
    @Slot(int)
    def tagUmschalten(self, i: int) -> None:  # noqa: N802 – Name in QML
        if 0 <= i < len(self._tage):
            self._tage[i] = not self._tage[i]
            self.geaendert.emit()

    @Slot(int)
    def schnell(self, nr: int) -> None:
        if 0 <= nr < len(SCHNELL):
            self._tage = [i in SCHNELL[nr][1] for i in range(len(T.TAGE))]
            self.geaendert.emit()

    @Slot(int, int)
    def uhrzeitSetzen(self, stunde: int, minute: int) -> None:  # noqa: N802
        neu = f"{max(0, min(23, stunde)):02d}:{max(0, min(59, minute)):02d}"
        if neu != self._uhrzeit:
            self._uhrzeit = neu
            self.geaendert.emit()

    @Slot()
    def systemstartUmschalten(self) -> None:  # noqa: N802
        self._systemstart = not self._systemstart
        self.geaendert.emit()

    @Slot()
    def speichern(self) -> None:
        a = self.auswahl()
        try:
            T.plan_speichern(a["tage"], a["uhrzeit"], a["systemstart"])
        except OSError as e:
            self._status, self._status_farbe = f"⚠ Nicht gespeichert: {klar(e)}", "fehler"
            self.geaendert.emit()
            return
        self._status = "✅ Gespeichert – die laufende Wache übernimmt den Plan in spätestens einer Minute."
        self._status_farbe = "ok"
        self.geaendert.emit()
        QTimer.singleShot(1800, self.fertig.emit)

    @Slot()
    def schliessen(self) -> None:
        self.fertig.emit()


def fenster_bauen():
    bruecke = Bruecke()
    fenster, warnungen = quickbasis.huelle(quickbasis.qml_ordner() / QML_DATEI, {"termin": bruecke},
                                           "NemiCLI – Auto-Vollscan", (660, 720), (600, 640))
    fenster.bruecke = bruecke
    bruecke.fertig.connect(fenster.close)
    return fenster, warnungen


def starten() -> int:
    import termin_fenster
    return quickbasis.starten("NemiCLI.Termin", fenster_bauen, termin_fenster.TerminFenster, "termin_fenster_alt")
