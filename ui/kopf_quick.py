"""kopf_quick.py – Kopf-Editor (/charakter kopf) in Qt Quick; Aussehen in ui/qml/KopfFenster.qml.

Gleiche Arbeitsweise wie kopf_fenster.py: Wünsche eintippen → „Gesichter erschaffen“; die KI der Sitzung schreibt
Varianten des Kerns (nur das Gesicht anders), der Bild-Motor malt jede als Nahaufnahme. Ein Klick auf ein Gesicht
übernimmt Kern und Seed nach Rückfrage. Mit „Gesichts-Korrektur“ schaltet jede Karte zwischen vorher und nachher um.
Rückfall auf das bisherige Fenster: Config `kopf_fenster_alt` oder ein QML-Fehler.
"""
from __future__ import annotations

from pathlib import Path

import quickbasis
from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot

QML_DATEI = "KopfFenster.qml"
ANZAHL = 6
TITEL = "NemiCLI – Gesicht finden"


def _png(pfad: str) -> bool:
    return bool(pfad) and Path(pfad).suffix.lower() == ".png" and Path(pfad).is_file()


def _url(pfad: str) -> str:
    return QUrl.fromLocalFile(pfad).toString() if pfad else ""


class Bruecke(QObject):
    geaendert = Signal()

    def __init__(self, leitung, frage=None):
        super().__init__()
        self.leitung = leitung
        self.frage = frage or (lambda _text, _ja, _nein: True)
        self.name = ""
        self.nr = 0                       # Runde der Sitzung: Bilder alter Runden zählen nicht
        self.varianten: list[dict] = []
        self.laeuft = False
        self.verbunden = True
        self.kern_da = True
        self._kern = ""
        self._hinweis = ""
        self._korrektur = False
        self._status, self._farbe = "", "dim"
        self._karten = [self._leere_karte() for _ in range(ANZAHL)]
        self.karten_modell = quickbasis.ListenModell(["nr", "titel", "kern", "zustand", "pfad", "besser", "gewaehlt"],
                                                     self)
        self.karten_modell.setzen(self._karten_zeilen())

    def _karten_zeilen(self) -> list[dict]:
        return [{**k, "nr": i} for i, k in enumerate(self._karten)]

    def _neu(self) -> None:
        """Karten angleichen (QML behält die Karten und ihr Vorher/Nachher), dann den Stand melden."""
        self.karten_modell.angleichen(self._karten_zeilen(), "nr")
        self.geaendert.emit()

    @staticmethod
    def _leere_karte(titel: str = "", kern: str = "") -> dict:
        return {"titel": titel, "kern": kern, "zustand": "wartet" if titel else "leer", "pfad": "", "besser": "",
                "gewaehlt": False}

    def _stand(self) -> dict:
        return {"kopf": f"🙂 Gesicht für {self.name}" if self.name else "🙂 Gesicht finden",
                "kern": self._kern, "hinweis": self._hinweis, "korrektur": self._korrektur,
                "status": self._status, "status_farbe": self._farbe,
                "erschaffen_an": self.verbunden and self.kern_da and not self.laeuft, "laeuft": self.laeuft,
                "karten": [dict(k) for k in self._karten],
                "umschalter": any(k["besser"] for k in self._karten)}

    stand = Property("QVariant", _stand, notify=geaendert)
    kartenModell = Property(QObject, lambda self: self.karten_modell, constant=True)

    def _melden(self, text: str, farbname: str, laeuft: bool) -> None:
        self.laeuft = laeuft
        self._status, self._farbe = text, farbname
        self._neu()

    @Slot(str, bool)
    def erschaffen(self, wunsch: str, korrektur: bool) -> None:
        if self.laeuft or not self.verbunden or not self.kern_da:
            return
        self._korrektur = bool(korrektur)
        self._melden("✨ Die KI denkt sich Gesichter aus …", "dim", True)
        self.leitung.senden({"op": "erschaffen", "wunsch": wunsch.strip(), "korrektur": bool(korrektur)})

    @Slot(int)
    def waehlen(self, i: int) -> None:
        if not self.verbunden or not 0 <= i < len(self.varianten) or not self._karten[i]["pfad"]:
            return
        self._markieren(i)
        nr = self.nr                      # die Rückfrage lässt Ereignisse durch: eine neue Runde kann ankommen
        titel = self.varianten[i].get("titel") or "dieses Gesicht"
        if self.frage(f"„{titel}“ übernehmen?\n\nKern und Seed werden ersetzt, Haare und Körper bleiben. Der alte Kern "
                      "bleibt gemerkt (/kern zurueck).", "Übernehmen", "Abbrechen"):
            self._melden("💾 übernehme …", "dim", self.laeuft)
            self.leitung.senden({"op": "uebernehmen", "nr": nr, "i": i})
        else:
            self._markieren(-1)

    @Slot()
    def stoppen(self) -> None:
        """ESC: die laufende Runde anhalten – fertige Gesichter bleiben, nichts wird gelöscht."""
        if self.laeuft and self.verbunden:
            self.leitung.senden({"op": "stopp"})
            self._melden("⏹ hält an …", "dim", self.laeuft)

    def _markieren(self, i: int) -> None:
        for n, k in enumerate(self._karten):
            k["gewaehlt"] = n == i
        self._neu()

    def ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        if t == "start":
            self.name = str(ev.get("name") or "")
            self._korrektur = bool(ev.get("korrektur"))
            self._kern = "Kern jetzt: " + (str(ev.get("kern") or "") or "– noch keiner –")
            self._hinweis = "\n".join(str(ev[k]) for k in ("malen", "lora") if ev.get(k))
            self.kern_da = bool(ev.get("kern"))
            if not self.kern_da:
                self._melden("Erst einen Kern eintragen (/kern → Kern ändern).", "warn", False)
            else:
                self._neu()
        elif t == "status":
            self._melden(str(ev.get("text") or ""), "dim", bool(ev.get("laeuft")))
        elif t == "fehler":
            self._melden("⚠ " + str(ev.get("text") or ""), "fehler", False)
        elif t == "varianten":
            self.nr = int(ev.get("nr") or 0)
            self.varianten = [d for d in ev.get("liste") or [] if isinstance(d, dict)]
            self._karten = [self._leere_karte(str(d.get("titel") or ""), str(d.get("kern") or ""))
                            for d in (self.varianten + [{}] * ANZAHL)[:ANZAHL]]
            self._neu()
        elif t == "malt" and ev.get("nr") == self.nr:
            i = int(ev.get("i", -1))
            if 0 <= i < ANZAHL and not self._karten[i]["pfad"]:
                self._karten[i]["zustand"] = "malt"
                self._neu()
        elif t == "bild" and ev.get("nr") == self.nr:
            i, pfad, besser = int(ev.get("i", -1)), str(ev.get("pfad") or ""), str(ev.get("besser") or "")
            if 0 <= i < ANZAHL and _png(pfad):
                self._karten[i].update(zustand="fertig", pfad=_url(pfad), besser=_url(besser) if _png(besser) else "")
                self._neu()
        elif t == "hinweis":
            self._melden("⚠ " + str(ev.get("text") or ""), "warn", self.laeuft)
        elif t == "uebernommen":
            self._kern = "Kern jetzt: " + str(ev.get("kern") or "")
            self._melden(f"✅ „{ev.get('titel') or 'Gesicht'}“ übernommen (Seed {ev.get('seed')}).", "ok", self.laeuft)
        elif t == "vorne":
            if ev.get("name") and ev.get("name") != self.name and not self.laeuft:
                self.leitung.senden({"op": "start"})

    def getrennt(self) -> None:
        self.verbunden = False
        self._melden("Verbindung zur Sitzung getrennt – im Terminal /charakter kopf neu öffnen.", "fehler", False)


def _nach_vorne(fenster) -> None:
    import fensterlage
    fensterlage.nach_vorne(fenster)


def fenster_bauen(leitung=None):
    from kern_fenster import ja_nein
    bruecke = Bruecke(leitung)
    fenster, warnungen = quickbasis.huelle(quickbasis.qml_ordner() / QML_DATEI, {"kopf": bruecke}, TITEL, (880, 940))
    fenster.bruecke = bruecke
    bruecke.frage = lambda text, ja, nein: ja_nein(fenster, text, ja, nein)
    if leitung is not None and not warnungen:
        leitung.ereignis.connect(bruecke.ereignis)
        leitung.ereignis.connect(lambda ev: ev.get("t") == "vorne" and _nach_vorne(fenster))
        leitung.getrennt.connect(bruecke.getrennt)
        leitung.senden({"op": "start"})
    return fenster, warnungen


def starten() -> int:
    import kopf_fenster
    from gui_fenster import leitung_oeffnen
    halter: dict = {}

    def vorher() -> bool:
        halter["leitung"] = leitung_oeffnen("/charakter kopf")
        return halter["leitung"] is not None

    return quickbasis.starten("NemiCLI.Kopf", lambda: fenster_bauen(halter["leitung"]),
                              lambda: kopf_fenster.KopfFenster(halter["leitung"]), "kopf_fenster_alt", vorher)
