"""gruppe_quick.py – Fenster der Gruppenrunde (/gruppe) in Qt Quick; Aussehen in ui/qml/GruppeFenster.qml.

Erst wählt der Nutzer 2–4 Persönlichkeiten (und auf Wunsch ein Thema), dann läuft der Gruppenchat: Blasen mit
Porträt, Name und Rolle, Bilder direkt im Verlauf, „Passen“ lässt die Runde ohne ihn weiterreden, ⏹ Stopp (ESC)
hält an. Die Beiträge kommen als eigenes Modell in QML an – neue hängen sich an, der Verlauf springt nicht.
"""
from __future__ import annotations

from pathlib import Path

import quickbasis
from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

QML_DATEI = "GruppeFenster.qml"
TITEL = "NemiCLI – Gruppenrunde"
FARBEN = ("#c084fc", "#22d3ee", "#f472b6", "#facc15")       # je Platz in der Runde eine Namensfarbe
ROLLEN_WAHL = (("", "keine Rolle"), ("ideen", "💡 Ideen"), ("kritik", "🤔 Kritik"), ("plan", "📋 Plan"),
               ("protokoll", "✍ Protokoll"))
MAX_TEILNEHMER = 4


def _url(pfad: str) -> str:
    return QUrl.fromLocalFile(pfad).toString() if pfad else ""


class Bruecke(QObject):
    geaendert = Signal()
    beitragNeu = Signal("QVariant")
    verlaufLeeren = Signal()

    def __init__(self, leitung=None):
        super().__init__()
        self.leitung = leitung
        self.phase = "auswahl"
        self.liste: list[dict] = []
        self.gewaehlt: list[str] = []
        self.teilnehmer: list[dict] = []
        self.laeuft = False
        self.schreibt = ""
        self.malt = ""
        self.status = ""
        self.modell = True
        self.nutzer = ""

    def senden(self, auftrag: dict) -> None:
        if self.leitung is not None:
            self.leitung.senden(auftrag)

    def _farbe(self, name: str) -> str:
        namen = [t["name"] for t in self.teilnehmer]
        return FARBEN[namen.index(name) % len(FARBEN)] if name in namen else ""

    def _stand(self) -> dict:
        return {
            "phase": self.phase, "laeuft": self.laeuft, "schreibt": self.schreibt, "malt": self.malt,
            "status": self.status, "modell": self.modell, "nutzer": self.nutzer, "max": MAX_TEILNEHMER,
            "liste": [{"key": p["key"], "name": p["name"], "kurz": p.get("kurz") or "", "url": _url(p.get("bild") or ""),
                       "platz": self.gewaehlt.index(p["key"]) + 1 if p["key"] in self.gewaehlt else 0}
                      for p in self.liste],
            "anzahl": len(self.gewaehlt),
            "teilnehmer": [{"name": t["name"], "url": _url(t.get("bild") or ""), "rolle": t.get("rolle") or "",
                            "farbe": self._farbe(t["name"])} for t in self.teilnehmer],
            "rollen": [{"key": k, "text": v} for k, v in ROLLEN_WAHL],
        }

    stand = Property("QVariant", _stand, notify=geaendert)

    # ---------------------------------------------------------------- Klicks aus QML
    @Slot(str)
    def waehlen(self, key: str) -> None:
        if key in self.gewaehlt:
            self.gewaehlt.remove(key)
        elif len(self.gewaehlt) < MAX_TEILNEHMER and any(p["key"] == key for p in self.liste):
            self.gewaehlt.append(key)
        self.geaendert.emit()

    @Slot(str)
    def beginnen(self, thema: str) -> None:
        if 2 <= len(self.gewaehlt) <= MAX_TEILNEHMER:
            self.senden({"op": "beginnen", "teilnehmer": list(self.gewaehlt), "thema": str(thema or "").strip()})

    @Slot(str)
    def schreiben(self, text: str) -> None:
        text = str(text or "").strip()
        if text and not self.laeuft:
            self.senden({"op": "nachricht", "text": text})

    @Slot()
    def passen(self) -> None:
        if not self.laeuft:
            self.senden({"op": "passen"})

    @Slot()
    def stoppen(self) -> None:
        if self.laeuft:
            self.status = "⏹ halte an …"
            self.geaendert.emit()
            self.senden({"op": "stopp"})

    @Slot(str, str)
    def rolle(self, name: str, key: str) -> None:
        self.senden({"op": "rolle", "name": name, "rolle": key})

    @Slot()
    def neu(self) -> None:
        if self.laeuft:
            self.senden({"op": "stopp"})
        self.phase, self.teilnehmer, self.status = "auswahl", [], ""
        self.verlaufLeeren.emit()
        self.geaendert.emit()
        self.senden({"op": "start"})

    @Slot(str)
    def oeffnen(self, pfad: str) -> None:
        if pfad and Path(pfad).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") and Path(pfad).is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(pfad))

    # ---------------------------------------------------------------- Ereignisse der Sitzung
    def ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        if t == "auswahl":
            self.liste = [p for p in ev.get("liste") or [] if isinstance(p, dict) and p.get("key")]
            keys = {p["key"] for p in self.liste}
            self.gewaehlt = [k for k in self.gewaehlt if k in keys]
            self.modell, self.nutzer = bool(ev.get("modell", True)), str(ev.get("nutzer") or "")
            self.status = "" if self.modell else "Kein Modell verbunden – im Terminal erst ein Modell wählen."
        elif t == "runde":
            self.teilnehmer = [x for x in ev.get("teilnehmer") or [] if isinstance(x, dict)]
            self.phase, self.status = "runde", ""
            self.verlaufLeeren.emit()
        elif t == "teilnehmer":
            self.teilnehmer = [x for x in ev.get("liste") or [] if isinstance(x, dict)]
        elif t == "beitrag":
            wer = str(ev.get("wer") or "")
            self.beitragNeu.emit({
                "wer": wer, "text": str(ev.get("text") or ""), "zeit": str(ev.get("zeit") or ""),
                "nutzer": bool(ev.get("nutzer")), "hinweis": bool(ev.get("hinweis")),
                "pfad": str(ev.get("bild") or ""), "bild": _url(str(ev.get("bild") or "")),
                "mit": str(ev.get("mit") or ""), "portraet": _url(str(ev.get("portraet") or "")),
                "namensfarbe": self._farbe(wer)})
            return
        elif t == "schreibt":
            self.schreibt = str(ev.get("name") or "")
        elif t == "malt":
            self.malt = str(ev.get("name") or "")
        elif t == "laeuft":
            self.laeuft = bool(ev.get("an"))
            if not self.laeuft:
                self.schreibt = self.malt = self.status = ""
        elif t in ("hinweis", "error"):
            self.status = str(ev.get("text") or "")
        else:
            return
        self.geaendert.emit()

    def getrennt(self) -> None:
        self.laeuft = False
        self.status = "Verbindung zur Sitzung getrennt – /gruppe neu öffnen."
        self.geaendert.emit()


def _nach_vorne(fenster) -> None:
    fenster.showNormal()
    fenster.raise_()
    fenster.activateWindow()


def fenster_bauen(leitung=None):
    bruecke = Bruecke(leitung)
    fenster, warnungen = quickbasis.huelle(quickbasis.qml_ordner() / QML_DATEI, {"gruppe": bruecke}, TITEL,
                                           (1100, 900), (760, 600))
    fenster.bruecke = bruecke
    if leitung is not None and not warnungen:
        leitung.ereignis.connect(bruecke.ereignis)
        leitung.ereignis.connect(lambda ev: ev.get("t") == "vorne" and _nach_vorne(fenster))
        leitung.getrennt.connect(bruecke.getrennt)
        leitung.senden({"op": "start"})
    return fenster, warnungen


def _ohne_quick():
    """Ersatz, wenn Qt Quick nicht lädt: ein Hinweis statt eines leeren Fensters."""
    from PySide6.QtWidgets import QLabel
    hinweis = QLabel("Die Gruppenrunde braucht Qt Quick – das Fenster konnte nicht geladen werden.\n"
                     "Einzelheiten stehen im Debugbericht.")
    hinweis.setWindowTitle(TITEL)
    hinweis.setMargin(30)
    return hinweis


def starten() -> int:
    from gui_fenster import leitung_oeffnen
    halter: dict = {}

    def vorher() -> bool:
        halter["leitung"] = leitung_oeffnen("/gruppe")
        return halter["leitung"] is not None

    return quickbasis.starten("NemiCLI.Gruppe", lambda: fenster_bauen(halter["leitung"]), _ohne_quick,
                              "gruppe_fenster_alt", vorher)
