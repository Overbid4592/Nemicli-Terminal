"""lora_quick.py – LoRA-Werkstatt, Reiter LoRA der Bild-Werkstatt (bildwerkstatt.py); Aussehen in
ui/qml/LoraFenster.qml.

Gleicher Ablauf wie lora_fenster.py: Bilder hineinziehen oder wählen → 🔍 prüfen → auswählen → Name, Schritte,
Testbilder, Probebilder, Charakter → trainieren mit Fortschritt, ⏸ Pause / ▶ Weiter → fertig mit SHA-256, Probebildern
und Bindung. Trainiert wird in der Sitzung (Krea 2); das Fenster zeigt nur. Angezeigt und geöffnet werden nur
Bilddateien. Rückfall auf das bisherige Fenster: Config `lora_fenster_alt` oder ein QML-Fehler.
"""
from __future__ import annotations

from pathlib import Path

import quickbasis
from lora_fenster import NICHT_BINDEN, LoraFenster, _uhr
from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

QML_DATEI = "LoraFenster.qml"
TITEL = "NemiCLI – LoRA-Werkstatt"
BILD_ENDUNGEN = (".png", ".jpg", ".jpeg", ".webp")


def _bild_url(pfad: str) -> str:
    """Nur echte Bilddateien als URL für QML, sonst leer."""
    if pfad and Path(pfad).suffix.lower() in BILD_ENDUNGEN + (".bmp",) and Path(pfad).is_file():
        return QUrl.fromLocalFile(pfad).toString()
    return ""


class Bruecke(QObject):
    geaendert = Signal()

    def __init__(self, leitung, datei_waehlen=None):
        super().__init__()
        import lorabild
        self.lorabild = lorabild
        self.leitung = leitung
        self.datei_waehlen = datei_waehlen or (lambda: [])
        self.bilder: list[dict] = []          # {pfad, name, an, zeichen, tipp}
        self.laeuft = False
        self.krea_grund = ""
        self.schritte = 1000
        self.vorschau_an = False
        self.proben_an = True
        self.personas: list[str] = []
        self.loras: list[dict] = []
        self.modelle: list[str] = []
        self.modell = ""
        self.bib = -1
        self._name = ""
        self._pruef = ""
        self._status, self._farbe = "", "dim"
        self._prozent, self._schritt = 0.0, ""
        self._vorschau = {"url": "", "text": ""}
        self._proben = [{"url": "", "text": ""} for _ in range(3)]
        self.bild_modell = quickbasis.ListenModell(["pfad", "name", "an", "zeichen", "tipp", "url"], self)

    def _bilder_neu(self) -> None:
        """Kacheln angleichen (nur Geändertes melden: das Raster behält Rollstand und Bilder), dann den Stand."""
        self.bild_modell.angleichen([{**b, "url": _bild_url(b["pfad"])} for b in self.bilder], "pfad")
        self.geaendert.emit()

    # -- Stand für QML -----------------------------------------------------------------
    def gewaehlt(self) -> list[str]:
        return [b["pfad"] for b in self.bilder if b["an"]]

    def _stand(self) -> dict:
        n = len(self.gewaehlt())
        name = self.lorabild.name_sauber(self._name)
        return {
            "zaehler": f"{n} von {len(self.bilder)} gewählt  ·  etwa {_uhr(round(self.schritte * 5 / 60) * 60)} Training",
            "zaehler_farbe": "warn" if n < self.lorabild.MIN_BILDER else "dim",
            "pruef": self._pruef, "name_hinweis": f"→ [{name}]" if name else "",
            "schritte": self.schritte, "vorschau_an": self.vorschau_an, "proben_an": self.proben_an,
            "binden": [NICHT_BINDEN] + self.personas, "ziele": list(self.personas),
            "laeuft": self.laeuft, "start_an": not self.laeuft and not self.krea_grund,
            "prozent": self._prozent, "schritt": self._schritt,
            "status": self._status, "status_farbe": self._farbe,
            "vorschau": dict(self._vorschau), "proben": [dict(p) for p in self._proben],
            "bibliothek": [{"name": str(e.get("name") or ""),
                            "text": f"🧬 [{e.get('name')}]  ·  {', '.join(e.get('gebunden') or []) or 'nicht gebunden'}  ·  "
                                    f"{e.get('test') or ''}"} for e in self.loras],
            "modelle": list(self.modelle), "modell": self.modell,
            "phase": str(self.loras[self.bib].get("phase") or "") if 0 <= self.bib < len(self.loras) else "",
            "bib": self.bib}

    stand = Property("QVariant", _stand, notify=geaendert)
    bilderModell = Property(QObject, lambda self: self.bild_modell, constant=True)

    def _melden(self, text: str, farbname: str, laeuft: bool) -> None:
        self.laeuft = laeuft
        self._status, self._farbe = text, farbname
        self.geaendert.emit()

    # -- Bilder ------------------------------------------------------------------------
    @Slot("QVariantList")
    def dazu(self, eingang: list) -> None:
        pfade = [QUrl(str(e)).toLocalFile() if str(e).startswith("file:") else str(e) for e in eingang]
        vorhanden = {b["pfad"].lower() for b in self.bilder}
        neu = 0
        for p in self.lorabild.bilder_sammeln(pfade):
            s = str(p)
            if s.lower() in vorhanden:
                continue
            vorhanden.add(s.lower())
            self.bilder.append({"pfad": s, "name": p.name[:18], "an": True, "zeichen": "", "tipp": s})
            neu += 1
        if neu:
            self._pruef = "Neue Bilder – 🔍 Prüfen zeigt, welche taugen."
        self._bilder_neu()

    def nur_diese(self, pfade: list) -> None:
        """Auswahl aus der Galerie: ersetzt die bisherigen Kacheln (nicht während eines Trainings)."""
        if self.laeuft:
            self._melden("Es läuft gerade ein Training – die Bilder danach übernehmen.", "warn", True)
            return
        self.bilder = []
        self.dazu(pfade)

    @Slot(str)
    def modellSetzen(self, name: str) -> None:  # noqa: N802
        if name in self.modelle:
            self.modell = name
            self.geaendert.emit()

    def _bib_name(self) -> str:
        return str(self.loras[self.bib].get("name") or "") if 0 <= self.bib < len(self.loras) else ""

    @Slot(str)
    def bibAktion(self, op: str) -> None:  # noqa: N802
        """testwoche · auswahl · packen für die gewählte LoRA."""
        if not self._bib_name():
            self._melden("Erst eine fertige LoRA in der Liste wählen.", "warn", self.laeuft)
        elif op in ("testwoche", "auswahl", "packen"):
            self.leitung.senden({"op": op, "lora": self._bib_name()})

    @Slot(bool, str)
    def bibUrteil(self, bestanden: bool, notiz: str) -> None:  # noqa: N802
        if self._bib_name():
            self.leitung.senden({"op": "urteil", "lora": self._bib_name(), "bestanden": bestanden, "notiz": notiz})

    @Slot()
    def waehlen(self) -> None:
        pfade = self.datei_waehlen()
        if pfade:
            self.dazu(pfade)

    @Slot(bool)
    def alleSetzen(self, an: bool) -> None:  # noqa: N802 – Name in QML
        for b in self.bilder:
            b["an"] = an
        self._bilder_neu()

    @Slot(int)
    def bildUmschalten(self, i: int) -> None:  # noqa: N802
        if 0 <= i < len(self.bilder):
            self.bilder[i]["an"] = not self.bilder[i]["an"]
            self._bilder_neu()

    @Slot(int)
    def bildOeffnen(self, i: int) -> None:  # noqa: N802
        if 0 <= i < len(self.bilder):
            LoraFenster._oeffnen(self.bilder[i]["pfad"])

    @Slot()
    def leeren(self) -> None:
        if not self.laeuft:
            self.bilder = []
            self._pruef = ""
            self._bilder_neu()

    @Slot(str)
    def nameGeaendert(self, text: str) -> None:  # noqa: N802
        self._name = text
        self.geaendert.emit()

    @Slot(int)
    def schritteSetzen(self, n: int) -> None:  # noqa: N802
        self.schritte = max(200, min(4000, n))
        self.geaendert.emit()

    @Slot(bool)
    def vorschauSetzen(self, an: bool) -> None:  # noqa: N802
        self.vorschau_an = an

    @Slot(bool)
    def probenSetzen(self, an: bool) -> None:  # noqa: N802
        self.proben_an = an

    @Slot()
    def pruefen(self) -> None:
        pfade = [b["pfad"] for b in self.bilder]
        if pfade and not self.laeuft:
            self.leitung.senden({"op": "pruefen", "pfade": pfade})

    def _pruefung(self, liste: list, gesichter: bool) -> None:
        nach_pfad = {str(e.get("pfad")).lower(): e for e in liste if isinstance(e, dict)}
        zaehl = {"✔️": 0, "⚠": 0, "🛑": 0}
        for b in self.bilder:
            e = nach_pfad.get(b["pfad"].lower())
            if not e:
                continue
            zeichen = str(e.get("zeichen") or "")
            zaehl[zeichen] = zaehl.get(zeichen, 0) + 1
            b["zeichen"] = zeichen
            b["tipp"] = f"{b['pfad']}\n{zeichen} {e.get('hinweis') or 'passt'}"
            if not e.get("ok"):
                b["an"] = False
        teile = [f"✔️ {zaehl['✔️']} passen", f"⚠ {zaehl['⚠']} prüfen", f"🛑 {zaehl['🛑']} abgewählt"]
        self._pruef = ("  ·  ".join(teile) + ("" if gesichter else
                       "  ·  Gesichter nicht geprüft (kein Sehmodell unter KI-Modelle/KI-Vision/Sehmodell/)")
                       + "  –  Maus über ein Bild zeigt den Grund.")
        self._bilder_neu()

    # -- Training ----------------------------------------------------------------------
    @Slot(int)
    def starten(self, binden_index: int) -> None:
        if self.laeuft:
            return
        name = self.lorabild.name_sauber(self._name)
        bilder = self.gewaehlt()
        if not name:
            self._melden("Gib der LoRA zuerst einen Namen.", "warn", False)
            return
        if len(bilder) < self.lorabild.MIN_BILDER:
            self._melden(f"Mindestens {self.lorabild.MIN_BILDER} Bilder wählen (besser 15–40).", "warn", False)
            return
        ziel = self.personas[binden_index - 1] if 1 <= binden_index <= len(self.personas) else ""
        self._prozent, self._schritt = 0.0, ""
        self._melden("🧬 sende den Auftrag …", "dim", True)
        self.leitung.senden({"op": "starten", "name": name, "pfade": bilder, "schritte": self.schritte,
                             "vorschau": self.vorschau_an, "proben": self.proben_an, "binden": ziel,
                             "modell": self.modell})

    @Slot()
    def pause(self) -> None:
        self.leitung.senden({"op": "pause"})

    @Slot()
    def weiter(self) -> None:
        self.leitung.senden({"op": "weiter"})

    @Slot()
    def stoppen(self) -> None:
        """ESC: ein laufendes Training anhalten – der Stand bleibt, nichts wird verworfen."""
        if self.laeuft and self.leitung is not None:
            self.pause()

    def _fortschritt(self, ev: dict) -> None:
        if ev.get("vorschau"):
            self._vorschau = {"url": _bild_url(str(ev["vorschau"])), "text": f"nach Schritt {ev.get('schritt')}"}
            self.geaendert.emit()
            return
        try:
            self._prozent = float(ev.get("prozent") or 0.0)
        except (TypeError, ValueError):
            self._prozent = 0.0
        self._schritt = (f"Schritt {ev.get('schritt')}/{ev.get('schritte')}  ·  noch etwa {_uhr(ev.get('rest_s'))}  ·  "
                         f"Verlust {ev.get('verlust')}")
        self.laeuft = True
        self.geaendert.emit()

    def _fertig(self, ev: dict) -> None:
        self._prozent = 100.0
        for i, p in enumerate((ev.get("proben") or [])[:3]):
            self._proben[i] = {"url": _bild_url(str(p.get("pfad") or "")), "text": f"Stärke {p.get('staerke')}"}
        sha = str(ev.get("sha256") or "")
        gebunden = f" · gebunden an {ev['gebunden']}" if ev.get("gebunden") else ""
        hinweis = f"\n⚠ {ev['hinweis']}" if ev.get("hinweis") else ""
        self._melden(f"✅ „{ev.get('name')}“ fertig{gebunden} · SHA-256 {sha[:16]}… · im Prompt: [{ev.get('name')}] …"
                     + hinweis, "warn" if hinweis else "ok", False)
        self.leitung.senden({"op": "stand"})

    # -- Bibliothek --------------------------------------------------------------------
    def _stand_setzen(self, ev: dict) -> None:
        self.personas = [str(n) for n in ev.get("personas") or []]
        self.loras = [e for e in ev.get("loras") or [] if isinstance(e, dict)]
        self.bib = min(self.bib, len(self.loras) - 1)
        self.modelle = [str(m) for m in ev.get("modelle") or []]
        if self.modell not in self.modelle:
            self.modell = str(ev.get("modell") or "")
        self.krea_grund = str(ev.get("krea") or "")
        self.laeuft = bool(ev.get("laeuft")) or self.laeuft
        if self.krea_grund:
            self._melden("⚠ Krea 2 fehlt: " + self.krea_grund, "warn", False)
        else:
            self.geaendert.emit()

    @Slot(int)
    def bibWaehlen(self, i: int) -> None:  # noqa: N802
        self.bib = i if 0 <= i < len(self.loras) else -1
        self.geaendert.emit()

    @Slot(int)
    def binden(self, ziel_index: int) -> None:
        if 0 <= self.bib < len(self.loras) and 0 <= ziel_index < len(self.personas):
            self.leitung.senden({"op": "binden", "lora": str(self.loras[self.bib].get("name") or ""),
                                 "charakter": self.personas[ziel_index]})

    @Slot(int)
    def loesen(self, ziel_index: int) -> None:
        if 0 <= ziel_index < len(self.personas):
            self.leitung.senden({"op": "loesen", "charakter": self.personas[ziel_index]})

    @Slot()
    def ordner(self) -> None:
        datei = str(self.loras[self.bib].get("datei") or "") if 0 <= self.bib < len(self.loras) else ""
        if datei and Path(datei).parent.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(datei).parent)))

    # -- Ereignisse --------------------------------------------------------------------
    def ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        # neben: Binden, Packen … während eines Trainings – dessen Knöpfe bleiben
        laeuft = self.laeuft if ev.get("neben") else bool(ev.get("laeuft"))
        if t == "status":
            self._melden(str(ev.get("text") or ""), "dim", laeuft)
        elif t == "fehler":
            self._melden("⚠ " + str(ev.get("text") or ""), "fehler", laeuft)
        elif t == "pausiert":
            self._melden("⏸ angehalten – der Stand ist gesichert. ▶ Weiter macht dort weiter.", "warn", False)
        elif t == "pruefung":
            self._melden("🔍 geprüft", "ok", False)
            self._pruefung(ev.get("bilder") or [], bool(ev.get("gesichter")))
        elif t == "fortschritt":
            self._fortschritt(ev)
        elif t == "fertig":
            self._fertig(ev)
        elif t == "gebunden":
            self._melden(f"🔗 [{ev.get('lora')}] an {ev.get('charakter')} gebunden · SHA-256 "
                         f"{str(ev.get('sha256') or '')[:16]}…", "ok", self.laeuft)
        elif t == "stand":
            self._stand_setzen(ev)

    def getrennt(self) -> None:
        self._melden("Verbindung zur Sitzung getrennt – /lora neu öffnen.", "fehler", False)


def _nach_vorne(fenster) -> None:
    import fensterlage
    fensterlage.nach_vorne(fenster)


def fenster_bauen(leitung=None):
    from PySide6.QtWidgets import QFileDialog
    bruecke = Bruecke(leitung)
    fenster, warnungen = quickbasis.huelle(quickbasis.qml_ordner() / QML_DATEI, {"lora": bruecke}, TITEL, (960, 980))
    fenster.bruecke = bruecke
    bruecke.datei_waehlen = lambda: QFileDialog.getOpenFileNames(
        fenster, "Bilder für die LoRA", "", "Bilder (*.png *.jpg *.jpeg *.webp *.bmp)")[0]
    if leitung is not None and not warnungen:
        leitung.ereignis.connect(bruecke.ereignis)
        leitung.ereignis.connect(lambda ev: ev.get("t") == "vorne" and _nach_vorne(fenster))
        leitung.getrennt.connect(bruecke.getrennt)
        leitung.senden({"op": "stand"})
    return fenster, warnungen
