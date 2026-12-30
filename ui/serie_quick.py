"""serie_quick.py – 📸 LoRA-Bilder, Reiter der Bild-Werkstatt (bildwerkstatt.py); Aussehen in ui/qml/SerienFenster.qml.

Frei beschreiben, was eine LoRA lernen soll → Bilder malen (in der Sitzung) → die guten anklicken → „Damit trainieren“
legt sie in den Reiter LoRA. Neue Bilder sind gewählt; ein Klick nimmt sie heraus, Doppelklick öffnet sie.
"""
from __future__ import annotations

from pathlib import Path

import loraserie as LS
import quickbasis
from PySide6.QtCore import Property, QObject, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QLabel

QML_DATEI = "SerienFenster.qml"
ROLLEN = ["pfad", "url", "an"]


def _url(pfad: str) -> str:
    return QUrl.fromLocalFile(pfad).toString() if pfad.lower().endswith(".png") else ""


class Bruecke(QObject):
    geaendert = Signal()
    loraGewuenscht = Signal(list)                  # gewählte Bilder für den Reiter LoRA (bildwerkstatt)

    def __init__(self, leitung=None):
        super().__init__()
        self.leitung = leitung
        self.bilder: list[dict] = []               # {pfad, an}
        self.modelle: list[str] = []
        self.formate: list[dict] = []
        self.modell, self.format = "", ""
        self.anzahl = LS.ANZAHL
        self.laeuft = False
        self.fertig, self.von = 0, 0
        self._status, self._farbe = "", "dim"
        self.modellliste = quickbasis.ListenModell(ROLLEN, self)

    def _stand(self) -> dict:
        n = len(self.gewaehlt())
        return {"modelle": list(self.modelle), "modell": self.modell, "formate": list(self.formate), "format": self.format,
                "anzahl": self.anzahl, "laeuft": self.laeuft, "fertig": self.fertig, "von": self.von,
                "status": self._status, "farbe": self._farbe, "bilder": len(self.bilder), "gewaehlt": n}

    stand = Property("QVariant", _stand, notify=geaendert)
    bilderModell = Property(QObject, lambda self: self.modellliste, constant=True)

    def _neu(self) -> None:
        self.modellliste.angleichen([{**b, "url": _url(b["pfad"])} for b in self.bilder], "pfad")
        self.geaendert.emit()

    def melden(self, text: str, farbname: str = "dim") -> None:
        self._status, self._farbe = text, farbname
        self.geaendert.emit()

    def gewaehlt(self) -> list[str]:
        return [b["pfad"] for b in self.bilder if b["an"]]

    # -- Einstellungen -------------------------------------------------------------------
    @Slot(int)
    def anzahlSetzen(self, n: int) -> None:  # noqa: N802 – Name in QML
        self.anzahl = max(LS.ANZAHL_MIN, min(LS.ANZAHL_MAX, n))
        self.geaendert.emit()

    @Slot(str)
    def modellSetzen(self, name: str) -> None:  # noqa: N802
        if name in self.modelle:
            self.modell = name
            self.geaendert.emit()

    @Slot(str)
    def formatSetzen(self, name: str) -> None:  # noqa: N802
        if name in [f["name"] for f in self.formate]:
            self.format = name
            self.geaendert.emit()

    # -- Malen ---------------------------------------------------------------------------
    @Slot(str, str)
    def malen(self, was: str, aussehen: str) -> None:
        if self.laeuft or self.leitung is None:
            return
        if not was.strip():
            self.melden("Schreib zuerst, was die LoRA lernen soll.", "warn")
            return
        self.laeuft, self.fertig, self.von = True, 0, self.anzahl
        self.melden("Auftrag gesendet …")
        self.leitung.senden({"op": "malen", "was": was, "aussehen": aussehen, "anzahl": self.anzahl,
                             "modell": self.modell, "format": self.format})

    @Slot()
    def stoppen(self) -> None:
        if self.laeuft and self.leitung is not None:
            self.melden("Wird angehalten …")
            self.leitung.senden({"op": "stopp"})

    # -- Auswahl -------------------------------------------------------------------------
    @Slot(int)
    def umschalten(self, i: int) -> None:
        if 0 <= i < len(self.bilder):
            self.bilder[i]["an"] = not self.bilder[i]["an"]
            self._neu()

    @Slot(bool)
    def alle(self, an: bool) -> None:
        for b in self.bilder:
            b["an"] = an
        self._neu()

    @Slot()
    def leeren(self) -> None:
        """Nur die Ansicht: die Bilder bleiben in der Galerie unter LoRA-Serien."""
        if not self.laeuft:
            self.bilder = []
            self._neu()

    @Slot(int)
    def oeffnen(self, i: int) -> None:
        if 0 <= i < len(self.bilder) and Path(self.bilder[i]["pfad"]).is_file() and _url(self.bilder[i]["pfad"]):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.bilder[i]["pfad"]))

    @Slot()
    def trainieren(self) -> None:
        pfade = self.gewaehlt()
        if pfade:
            self.loraGewuenscht.emit(pfade)
        else:
            self.melden("Klick zuerst die Bilder an, die die LoRA lernen soll.", "warn")

    # -- Ereignisse ----------------------------------------------------------------------
    def ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        if t == "stand":
            self.modelle = [str(m) for m in ev.get("modelle") or []]
            self.formate = [f for f in ev.get("formate") or [] if isinstance(f, dict) and f.get("name")]
            if self.modell not in self.modelle:
                self.modell = str(ev.get("modell") or "")
            if self.format not in [f["name"] for f in self.formate]:
                self.format = str(ev.get("format") or "")
            if ev.get("fehlt"):
                self.melden(str(ev["fehlt"]), "warn")
            if ev.get("laeuft") and not self.laeuft:       # Fenster neu geöffnet, die Serie malt noch
                self.laeuft = True
                self.melden("Eine Serie wird gerade gemalt …")
            self.geaendert.emit()
        elif t == "fortschritt":
            self.laeuft = True
            self.fertig, self.von = int(ev.get("fertig") or 0), int(ev.get("von") or self.von)
            self.melden(str(ev.get("text") or ""))
        elif t == "bild" and ev.get("pfad"):
            self.bilder.append({"pfad": str(ev["pfad"]), "an": True})
            self._neu()
        elif t == "fertig":
            self.laeuft = False
            self.melden(str(ev.get("text") or ""), "ok" if ev.get("ok") else "warn")

    def getrennt(self) -> None:
        self.laeuft = False
        self.melden("Verbindung zur Sitzung getrennt – /pic neu öffnen.", "fehler")


def bauen(leitung):
    """(Seite, Warnungen) – Qt Quick mit der Brücke."""
    bruecke = Bruecke(leitung)
    seite, warnungen = quickbasis.widget(quickbasis.qml_ordner() / QML_DATEI, {"serie": bruecke})
    seite.bruecke = bruecke
    if leitung is not None and not warnungen:
        leitung.ereignis.connect(bruecke.ereignis)
        leitung.getrennt.connect(bruecke.getrennt)
        leitung.senden({"op": "stand"})
    return seite, warnungen


def ersatz() -> QLabel:
    """Ohne Qt Quick gibt es diesen Reiter nicht; die übrigen laufen weiter."""
    w = QLabel("LoRA-Bilder brauchen Qt Quick, das hier nicht geladen werden konnte.\n"
               "Bilder lassen sich weiter im Reiter Malen erzeugen und im Reiter LoRA auswählen.")
    w.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return w
