"""musik_quick.py – Fenster für Songwünsche (/musik) in Qt Quick; Aussehen in ui/qml/MusikFenster.qml.

Gleicher Ablauf wie musik_fenster.py: Wunsch → „Ausarbeiten“ (die KI der Sitzung liefert Stil, Liedtext, Tempo,
Tonart) → Felder anpassen → „Komponieren“ (Musik-Motor in der Sitzung) → abspielen; Cover aus einem Song der Liste
oder aus einer Datei. Geöffnet werden nur Klangdateien. Rückfall auf das bisherige Fenster: Config
`musik_fenster_alt` oder ein QML-Fehler.
"""
from __future__ import annotations

from pathlib import Path

import quickbasis
from musik_fenster import MusikFenster
from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

QML_DATEI = "MusikFenster.qml"
TITEL = "NemiCLI – Musik"
# Pflicht-Hinweis der Lizenz von ACE Music V1 Flash (musik.auswahl; das Fenster lädt die Motoren nicht)
HINWEIS_TEXT, HINWEIS_LINK = "ACE Music", "https://acemusic.ai"


def _zahl(text) -> int | None:
    text = str(text or "").strip()
    return int(text) if text else None


class Bruecke(QObject):
    geaendert = Signal()
    entwurfNeu = Signal("QVariant")

    def __init__(self, leitung, datei_waehlen=None):
        super().__init__()
        self.leitung = leitung
        self.datei_waehlen = datei_waehlen or (lambda: "")
        self.laeuft = False
        self._haelt = False                    # Stopp gedrückt, der Motor hält beim nächsten Schritt an
        self._status, self._farbe = "", "dim"
        self._kopf = "🎵 Musik"
        self.songs: list[str] = []
        self.gewaehlt = -1
        self.modelle: list[dict] = []
        self.modell = ""

    def _stand(self) -> dict:
        return {"kopf": self._kopf, "status": "⏹ halte an …" if self._haelt else self._status,
                "status_farbe": self._farbe, "laeuft": self.laeuft, "stopp_an": self.laeuft and not self._haelt,
                "songs": [{"name": Path(p).stem, "pfad": p} for p in self.songs], "gewaehlt": self.gewaehlt,
                "modelle": self.modelle, "modell": self.modell, "laenge_max": int(self._modell().get("max", 240)),
                "planer_da": bool(self._modell().get("planer", True)), "hinweis_text": HINWEIS_TEXT,
                "hinweis_link": HINWEIS_LINK}

    def _modell(self) -> dict:
        return next((m for m in self.modelle if m.get("id") == self.modell), {})

    stand = Property("QVariant", _stand, notify=geaendert)

    def _melden(self, text: str, farbname: str, laeuft: bool) -> None:
        self.laeuft = laeuft
        self._status, self._farbe = text, farbname
        if not laeuft:
            self._haelt = False
        self.geaendert.emit()

    @staticmethod
    def _entwurf(f: dict) -> dict:
        return {k: str(f.get(k) or "").strip() for k in ("titel", "stil", "text", "sprache", "bpm", "tonart")}

    @Slot("QVariantMap")
    def ausarbeiten(self, f: dict) -> None:
        wunsch = str(f.get("wunsch") or "").strip()
        if not wunsch or self.laeuft:
            return
        entwurf = self._entwurf(f) if str(f.get("stil") or "").strip() else None
        self._melden("✨ sende den Wunsch …", "dim", True)
        self.leitung.senden({"op": "ausarbeiten", "wunsch": wunsch, "sekunden": int(f.get("sekunden") or 60),
                             "gesang": bool(f.get("gesang")), "entwurf": entwurf})

    @Slot("QVariantMap")
    def komponieren(self, f: dict) -> None:
        if self.laeuft:
            return
        e = self._entwurf(f)
        if not e["stil"]:
            self._melden("Erst einen Stil eintragen – oder „Ausarbeiten“ drücken.", "warn", False)
            return
        try:
            bpm, seed = _zahl(e["bpm"]), _zahl(f.get("seed"))
        except ValueError:
            self._melden("Tempo und Seed sind Zahlen.", "warn", False)
            return
        text = e["text"] if f.get("gesang") else "[Instrumental]"
        self._melden("🎵 starte …", "dim", True)
        self.leitung.senden({"op": "komponieren", "titel": e["titel"], "stil": e["stil"], "text": text,
                             "sekunden": int(f.get("sekunden") or 60), "bpm": bpm, "tonart": e["tonart"],
                             "sprache": e["sprache"], "seed": seed, "planen": bool(f.get("planer")),
                             "modell": self.modell})

    @Slot(str)
    def modellWaehlen(self, kennung: str) -> None:  # noqa: N802 – Name in QML
        if kennung != self.modell and not self.laeuft:
            self.leitung.senden({"op": "modell", "id": kennung})

    @Slot()
    def hinweisOeffnen(self) -> None:  # noqa: N802 – Name in QML
        QDesktopServices.openUrl(QUrl(HINWEIS_LINK))

    @Slot("QVariantMap", str)
    def covern(self, f: dict, vorlage: str) -> None:
        if self.laeuft:
            return
        if not vorlage:
            if not 0 <= self.gewaehlt < len(self.songs):
                self._melden("Erst einen Song in der Liste markieren.", "warn", False)
                return
            vorlage = self.songs[self.gewaehlt]
        e = self._entwurf(f)
        if not e["stil"]:
            self._melden("Erst den neuen Stil oben eintragen.", "warn", False)
            return
        try:
            seed = _zahl(f.get("seed"))
        except ValueError:
            self._melden("Seed ist eine Zahl.", "warn", False)
            return
        self._melden(f"🎙 Cover von {Path(vorlage).stem} …", "dim", True)
        self.leitung.senden({"op": "covern", "vorlage": vorlage, "stil": e["stil"], "titel": e["titel"],
                             "naehe": int(f.get("naehe") or 0) / 100, "seed": seed,
                             "text": None if f.get("gesang") else "[Instrumental]"})

    @Slot("QVariantMap")
    def coverDatei(self, f: dict) -> None:  # noqa: N802 – Name in QML
        pfad = self.datei_waehlen()
        if pfad:
            self.covern(f, pfad)

    @Slot()
    def stoppen(self) -> None:
        if not self.laeuft:
            return
        self._haelt = True
        self.geaendert.emit()
        self.leitung.senden({"op": "stopp"})

    @Slot(int)
    def waehlen(self, i: int) -> None:
        self.gewaehlt = i if 0 <= i < len(self.songs) else -1
        self.geaendert.emit()

    def _markiert(self) -> str:
        if 0 <= self.gewaehlt < len(self.songs):
            return self.songs[self.gewaehlt]
        return self.songs[0] if self.songs else ""

    @Slot()
    def abspielen(self) -> None:
        MusikFenster._oeffnen(self._markiert())

    @Slot(int)
    def oeffnen(self, i: int) -> None:
        if 0 <= i < len(self.songs):
            MusikFenster._oeffnen(self.songs[i])

    @Slot()
    def ordner(self) -> None:
        pfad = self._markiert()
        if pfad:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(pfad).parent)))

    def ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        if t == "status":
            self._melden(str(ev.get("text") or ""), "dim", bool(ev.get("laeuft")))
        elif t == "fehler":
            self._melden("⚠ " + str(ev.get("text") or ""), "fehler", False)
        elif t == "angehalten":
            self._melden(str(ev.get("text") or "⏹ Angehalten."), "warn", False)
        elif t == "entwurf":
            werte = {k: str(ev.get(k) or "") for k in ("titel", "stil", "text", "sprache", "bpm", "tonart")}
            try:
                if ev.get("sekunden"):
                    werte["sekunden"] = int(float(str(ev["sekunden"]).rstrip("s ")))
            except (TypeError, ValueError):
                pass                                    # „60s“ o. ä. vom Entwurf: Länge bleibt
            self.entwurfNeu.emit(werte)
            self._melden("✨ Entwurf da – anpassen oder gleich komponieren.", "ok", False)
        elif t == "fertig":
            pfad = str(ev.get("pfad") or "")
            self.songs.insert(0, pfad)
            self.gewaehlt = 0
            self._melden(f"✅ fertig: {ev.get('sekunden')} s Musik in {ev.get('rechnen')} s gerechnet "
                         f"(Seed {ev.get('seed')})", "ok", False)
            MusikFenster._oeffnen(pfad)
        elif t == "modelle":
            self.modelle = [m for m in ev.get("liste") or [] if isinstance(m, dict) and m.get("id")]
            self.modell = str(ev.get("gewaehlt") or "")
            self.geaendert.emit()
        elif t == "songs":
            if ev.get("name"):
                self._kopf = f"🎵 Musik mit {ev['name']}"
            self.songs = [str(p) for p in ev.get("liste") or []]
            self.gewaehlt = -1
            self.geaendert.emit()

    def getrennt(self) -> None:
        self._melden("Verbindung zur Sitzung getrennt – /musik neu öffnen.", "fehler", False)


def _nach_vorne(fenster) -> None:
    fenster.showNormal()
    fenster.raise_()
    fenster.activateWindow()


def fenster_bauen(leitung=None):
    from PySide6.QtWidgets import QFileDialog
    bruecke = Bruecke(leitung)
    fenster, warnungen = quickbasis.huelle(quickbasis.qml_ordner() / QML_DATEI, {"musik": bruecke}, TITEL, (860, 960))
    fenster.bruecke = bruecke
    bruecke.datei_waehlen = lambda: QFileDialog.getOpenFileName(
        fenster, "Vorlage für das Cover", "", "Audio (*.wav *.mp3 *.m4a *.aac *.flac *.wma *.ogg *.opus)")[0]
    if leitung is not None and not warnungen:
        leitung.ereignis.connect(bruecke.ereignis)
        leitung.ereignis.connect(lambda ev: ev.get("t") == "vorne" and _nach_vorne(fenster))
        leitung.getrennt.connect(bruecke.getrennt)
        leitung.senden({"op": "songs"})
    return fenster, warnungen


def starten() -> int:
    from gui_fenster import leitung_oeffnen
    halter: dict = {}

    def vorher() -> bool:
        halter["leitung"] = leitung_oeffnen("/musik")
        return halter["leitung"] is not None

    return quickbasis.starten("NemiCLI.Musik", lambda: fenster_bauen(halter["leitung"]),
                              lambda: MusikFenster(halter["leitung"]), "musik_fenster_alt", vorher)
