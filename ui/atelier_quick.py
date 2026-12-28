"""atelier_quick.py – 🎨 Krea-Atelier, Reiter Malen der Bild-Werkstatt (bildwerkstatt.py); Aussehen in
ui/qml/AtelierFenster.qml.

Gleiche Arbeitsweise wie atelier_fenster.py: links Regler in Klappgruppen, in der Mitte das große Bild (beim A/B-
Vergleich zwei), der Streifen „Gerade gemalt“ und der Prompt mit LoRA-Chips und Malen-Knopf, rechts die Galerie
(Strg+Klick wählt mehrere → Raster). Die KI bedient das Atelier sichtbar: der Geist-Zeiger (Widget über der QML-
Fläche) fliegt zum Feld, dessen Lage QML meldet, dann wird es gesetzt. Gemalt wird in der Sitzung; ESC hält an.
Die Nemi-Kugel bleibt das Widget aus office_kugel. Rückfall: Config `atelier_fenster_alt` oder ein QML-Fehler.
"""
from __future__ import annotations

import os

import atelier_fenster as AF
import quickbasis
import rueckfrage
from PySide6.QtCore import Property, QObject, QPoint, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QImageReader, QKeySequence, QShortcut
from PySide6.QtWidgets import QInputDialog, QMessageBox, QVBoxLayout, QWidget

import atelier as AT
import promptpakete as PP
from design import FARBE
from office_agent import FLUG_MS, PAUSE_MS, Geistzeiger

QML_DATEI = "AtelierFenster.qml"
TEXTFELDER = ("prompt", "negativ", "detail_satz")
KLAPP_VON = {"breite": "format", "hoehe": "format", "seed": "format", "detail": "format", "gesicht": "format",
             "figur": "format", "sampler": "rechnen", "zeitplan": "rechnen", "schritte": "rechnen", "cfg": "rechnen",
             "shift": "rechnen", "modell": "modelle", "text": "modelle", "vae": "modelle", "negativ": "gegen",
             "detail_satz": "gegen"}
VORGABE = {"prompt": "", "negativ": "", "modell": "", "text": "", "vae": "", "sampler": "", "zeitplan": "",
           "schritte": 8, "cfg": 1.0, "shift": 1.0, "breite": 1024, "hoehe": 1024, "seed": -1, "detail": False,
           "gesicht": False, "figur": False, "detail_satz": ""}

PAKETE_QML = [{"titel": p.titel, "wofuer": p.wofuer, "bausteine": [{"name": b.name, "satz": b.satz} for b in p.bausteine]}
              for p in PP.PAKETE]


def _url(pfad: str) -> str:
    return QUrl.fromLocalFile(pfad).toString() if pfad else ""


class Bruecke(QObject):
    einstGeaendert = Signal()
    standGeaendert = Signal()
    feldNeu = Signal(str, "QVariant")          # Python setzt ein Textfeld: QML trägt es ins Feld ein
    # Galerie als eigenes Modell in QML: Nachladen hängt an, ein Urteil ändert ein Zeichen – der Rollstand bleibt
    galerieNeu = Signal("QVariant")
    galerieDazu = Signal("QVariant")
    galerieZeichen = Signal(int, str)

    def __init__(self, fenster):
        super().__init__()
        self.fenster = fenster
        self.einst = dict(VORGABE)
        self.wahl: dict = {}
        self.vorlagen: dict = {}
        self.loras: list[dict] = []
        self.galerie: list[dict] = []
        self.galerie_mehr = False
        self._nachladen = False
        self.auswahl: list[int] = []
        self.verlauf: list[str] = []
        self.bild_a = {"pfad": "", "titel": "", "leer": "Hier erscheint dein Bild 🎨"}
        self.bild_b = {"pfad": "", "titel": "", "leer": ""}
        self.titel_ab = ""
        self.vergleich_an = False
        self.vergleich: dict = {}
        self.letztes = ""
        self.malt = False
        self.seed_zuletzt = -1
        self.figur_name = ""                                  # aktive Persönlichkeit (für den Seedkern)
        self.seedkern: int | None = None                      # ihr Referenz-Seed, wie die Sitzung ihn meldet
        self.klapp = {"format": True, "rechnen": True, "modelle": False, "ab": False, "gegen": False}
        self.ab_feld = AT.VERGLEICHBAR[0]
        self.ab_wert = ""
        self.balken = {"von": 1, "schritt": 0}
        self._status = ""
        self._token = ""
        self._funde: list[str] = []
        self._fehlt = ""
        self._vorlage = ""

    # -- Eigenschaften für QML -----------------------------------------------------------
    def _hol_einst(self):
        return dict(self.einst)

    def _stand(self) -> dict:
        motor = self.motor()
        art = AT.FELDER.get(self.ab_feld, ("text",))
        return {
            "wahl": {k: [str(x) for x in self.wahl.get(k) or []] for k in ("modelle", "text", "vae", "sampler", "zeitplan")},
            "bereich": {f: list(self._grenzen(f)) for f in ("schritte", "cfg", "shift")},
            "formate": [{"name": n, "breite": b, "hoehe": h} for n, b, h in AT.FORMATE],
            "vorlagen_chips": sorted(self.vorlagen)[:AF.VORLAGEN_CHIPS], "vorlagen_alle": sorted(self.vorlagen),
            "vorlagen_liste": len(self.vorlagen) > AF.VORLAGEN_CHIPS, "vorlage": self._vorlage,
            "loras_chips": self.lora_chips(),
            "bausteine_an": [b.name for b in PP.aktive(str(self.einst.get("prompt") or ""))],
            "loras_menue": [{"name": e["name"], "text": f"{e['name']}  ({float(e.get('staerke') or 0.8):g})",
                             "an": e["name"].lower() not in {c["name"].lower() for c in self.lora_chips()}}
                            for e in self.loras if e.get("motor", "krea") == motor],
            "galerie_mehr": self.galerie_mehr, "urteil_gruende": list(AT.URTEIL_GRUENDE),
            "auswahl_pfade": [self.galerie[i]["pfad"] for i in self.auswahl if i < len(self.galerie)],
            "auswahl_text": (f"{len(self.auswahl)} ausgewählt" if len(self.auswahl) > 1
                             else "Strg+Klick: mehrere Bilder wählen"),
            "raster_an": len(self.auswahl) > 1,
            "streifen": [{"pfad": p, "url": _url(p)} for p in self.verlauf],
            "bild_a": {**self.bild_a, "url": _url(self.bild_a["pfad"])},
            "bild_b": {**self.bild_b, "url": _url(self.bild_b["pfad"])},
            "titel_ab": self.titel_ab, "vergleich": self.vergleich_an, "figur_name": self.figur_name,
            "malt": self.malt, "balken": dict(self.balken), "status": self._status,
            "token": self._token, "funde": list(self._funde), "fehlt": self._fehlt,
            "motor": motor, "modell_chip": ("🟩 " if motor == "zimage" else "🟣 ") + AT.MOTOR_NAMEN[motor]
            + (f" · {self.einst['modell']}" if self.einst.get("modell") else ""),
            "gegen_ruht": bool(str(self.einst.get("negativ") or "").strip()) and float(self.einst.get("cfg") or 1) <= 1,
            "klapp": dict(self.klapp),
            "ab_felder": [{"feld": f, "name": AF.NAMEN.get(f, f)} for f in AT.VERGLEICHBAR],
            "ab_feld": self.ab_feld, "ab_wert": self.ab_wert,
            "ab_werte": ([str(x) for x in self.wahl.get(art[1]) or []] if art[0] == "wahl"
                         else ["true", "false"] if art[0] == "bool" else []),
        }

    einstellungen = Property("QVariant", _hol_einst, notify=einstGeaendert)
    stand = Property("QVariant", _stand, notify=standGeaendert)
    pakete = Property("QVariant", lambda self: PAKETE_QML, constant=True)

    @Slot(str)
    def baustein(self, name: str) -> None:
        """Satz eines Prompt-Bausteins einsetzen oder herausnehmen."""
        text, weg = PP.umschalten(str(self.einst.get("prompt") or ""), name)
        self._prompt_setzen(text)
        if weg:
            self.melden(f"„{name}“ ersetzt: {', '.join(weg)}")

    def _neu(self) -> None:
        self.standGeaendert.emit()

    def melden(self, text: str) -> None:
        self._status = text
        self._neu()

    # -- Felder --------------------------------------------------------------------------
    def einst_lesen(self) -> dict:
        d = dict(self.einst)
        for f in TEXTFELDER:
            d[f] = " ".join(str(d.get(f) or "").split())
        return d

    def wert_setzen(self, feld: str, wert) -> bool:
        """Wie AtelierFenster.wert_setzen: nur gültige Werte; Auswahlfelder nur mit vorhandenem Eintrag."""
        if feld not in AT.FELDER or wert is None:
            return False
        art = AT.FELDER[feld]
        try:
            if art[0] == "text":
                neu = str(wert)
            elif art[0] == "wahl":
                if str(wert) not in [str(x) for x in self.wahl.get(art[1]) or []]:
                    return False
                neu = str(wert)
            elif art[0] == "bool":
                neu = bool(wert)
            elif art[0] == "int":
                lo, hi = self._grenzen(feld)
                neu = max(int(lo), min(int(hi), int(wert)))
            else:
                lo, hi = self._grenzen(feld)
                neu = max(float(lo), min(float(hi), float(wert)))
        except (TypeError, ValueError):
            return False
        alt, self.einst[feld] = self.einst.get(feld), neu
        if feld == "modell":                                  # Krea 2 ↔ Z-Image: die Werte des anderen Motors
            for f, w in AT.beim_wechsel(self.wahl, str(alt or ""), neu).items():
                self.wert_setzen(f, w)
            self.fenster.pruefen_spaeter()
        if feld in TEXTFELDER:
            self.feldNeu.emit(feld, neu)
        self.einstGeaendert.emit()
        if feld in ("modell", "prompt", "cfg", "negativ"):
            self._neu()
        return True

    def motor(self) -> str:
        return "zimage" if self.einst.get("modell") in (self.wahl.get("zimage") or []) else "krea"

    def _grenzen(self, feld: str) -> tuple:
        if feld == "shift" and (b := (self.wahl.get("shift") or {}).get(self.motor())):
            return tuple(b)
        b = (self.wahl.get("bereich") or {}).get(feld)
        return tuple(b[:2]) if b else AT.FELDER[feld][1:3]

    def einst_setzen(self, einst: dict) -> None:
        for feld, wert in sorted((einst or {}).items(), key=lambda x: x[0] != "modell"):   # bringt eigene Werte mit
            self.wert_setzen(feld, wert)

    @Slot(str, "QVariant")
    def setzen(self, feld: str, wert) -> None:
        """Eingabe in QML: Textfelder still übernehmen (der Nutzer tippt), alles andere geprüft."""
        if feld in TEXTFELDER:
            self.einst[feld] = str(wert)
            if feld == "prompt":
                self.fenster.pruefen_spaeter()
            if feld in ("prompt", "negativ"):
                self._neu()
            return
        self.wert_setzen(feld, wert)

    @Slot(int, int)
    def format(self, breite: int, hoehe: int) -> None:
        self.wert_setzen("breite", breite)
        self.wert_setzen("hoehe", hoehe)

    @Slot()
    def seedZufall(self) -> None:  # noqa: N802 – Name in QML
        self.wert_setzen("seed", -1)

    @Slot()
    def seedHalten(self) -> None:  # noqa: N802
        if self.seed_zuletzt >= 0:
            self.wert_setzen("seed", self.seed_zuletzt)

    @Slot(str, bool)
    def klappen(self, gruppe: str, offen: bool) -> None:
        self.klapp[gruppe] = offen
        self._neu()

    # -- LoRA ----------------------------------------------------------------------------
    def lora_chips(self) -> list[dict]:
        return [{"name": m.group(1).strip(), "staerke": (m.group(2) or "").replace(".", ",")}
                for m in AF._LORA_TAG.finditer(str(self.einst.get("prompt") or ""))]

    def _prompt_setzen(self, text: str) -> None:
        self.wert_setzen("prompt", " ".join(text.split(" ")).strip())
        self.fenster.pruefen_spaeter()

    @Slot(str)
    def loraWeg(self, name: str) -> None:  # noqa: N802
        self._lora_ersetzen(name, None)

    def _lora_ersetzen(self, name: str, staerke: float | None) -> None:
        text = str(self.einst.get("prompt") or "")
        neu = f"<lora:{name}:{staerke:g}>" if staerke is not None else ""
        erledigt = []                          # nur das erste Vorkommen dieses Namens – egal, an welcher Stelle

        def tausch(m):
            if not erledigt and m.group(1).strip().lower() == name.lower():
                erledigt.append(True)
                return neu
            return m.group(0)
        self._prompt_setzen(AF._LORA_TAG.sub(tausch, text))

    @Slot(str)
    def loraStaerke(self, name: str) -> None:  # noqa: N802
        alt = next((float((m.group(2) or "0.8").replace(",", ".")) for m in AF._LORA_TAG.finditer(
            str(self.einst.get("prompt") or "")) if m.group(1).strip().lower() == name.lower()), 0.8)
        wert = self.fenster.zahl_fragen("🧩 Stärke", f"Stärke für {name}:", alt)
        if wert is not None:
            self._lora_ersetzen(name, wert)

    @Slot(str)
    def loraDazu(self, name: str) -> None:  # noqa: N802
        e = next((x for x in self.loras if x["name"] == name), None)
        if e is not None:
            text = str(self.einst.get("prompt") or "").strip()
            self._prompt_setzen(f"<lora:{e['name']}:{float(e.get('staerke') or 0.8):g}> {text}".strip())

    # -- A/B -----------------------------------------------------------------------------
    @Slot(str)
    def abFeld(self, feld: str) -> None:  # noqa: N802
        if feld in AT.VERGLEICHBAR:
            self.ab_feld = feld
            art = AT.FELDER.get(feld, ("text",))
            self.ab_wert = ""
            if art[0] == "wahl":
                werte = [str(x) for x in self.wahl.get(art[1]) or []]
                self.ab_wert = werte[0] if werte else ""
            elif art[0] == "bool":
                self.ab_wert = "true"
            self._neu()

    @Slot(str)
    def abWert(self, wert: str) -> None:  # noqa: N802
        self.ab_wert = wert

    # -- Malen ---------------------------------------------------------------------------
    @Slot()
    def malen(self) -> None:
        self._malen()

    def _malen(self, ab: dict | None = None) -> bool:
        if self.malt:
            self.melden("Es malt gerade schon – ESC hält an.")
            return False
        if not str(self.einst.get("prompt") or "").strip():
            self.melden("✍️ Erst einen Prompt schreiben.")
            return False
        auftrag = {"op": "malen", "einst": self.einst_lesen()}
        if ab:
            auftrag["ab"] = ab
        self.fenster.senden(auftrag)
        return True

    @Slot()
    def abMalen(self) -> None:  # noqa: N802
        self._ab_malen()

    def _ab_malen(self, feld: str | None = None, wert=None) -> bool:
        feld = feld or self.ab_feld
        wert = self.ab_wert if wert is None else wert
        if str(wert).strip() == "":
            self.melden("⚖️ Für B fehlt noch der Wert.")
            return False
        return self._malen({"feld": feld, "wert": wert})

    @Slot()
    def stoppen(self) -> None:
        self.fenster.senden({"op": "stopp_malen"})

    def gezeigt(self) -> str:
        return self.bild_a["pfad"] if not self.vergleich_an else (self.letztes or self.bild_a["pfad"])

    @Slot(str)
    def urteil(self, wertung: str) -> None:
        self.urteilMit(wertung, [], "")

    @Slot(str, "QVariant", str)
    def urteilMit(self, wertung: str, gruende, text: str) -> None:  # noqa: N802
        """👍/👎 für das gezeigte Bild, mit angeklickten Gründen und eigenem Text (beides freiwillig)."""
        if (pfad := self.gezeigt()):
            gruende = [str(g) for g in (gruende.toVariant() if hasattr(gruende, "toVariant") else gruende) or []]
            self.fenster.senden({"op": "urteil", "pfad": pfad, "wertung": wertung, "gruende": gruende,
                                 "text": str(text or "")})

    @Slot()
    def oeffnen(self) -> None:
        if (pfad := self.gezeigt()):
            QDesktopServices.openUrl(QUrl.fromLocalFile(pfad))

    @Slot()
    def ordner(self) -> None:
        if (pfad := self.gezeigt()):
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(pfad)))

    @staticmethod
    def _angaben(pfad: str) -> tuple[dict, dict]:
        """(Rohangaben, Felder des Ateliers) aus den Textfeldern der Bilddatei – leer, wenn keine drin sind."""
        if not pfad:
            return {}, {}
        leser = QImageReader(pfad)
        meta = {k: leser.text(k) for k in AF.BILD_ANGABEN if leser.text(k)}
        return meta, AT.angaben_lesen(meta)

    @staticmethod
    def _titel(felder: dict) -> str:
        """„Seed … · Sampler · Zeitplan · Schritte“ für die Zeile über dem Bild – nur, was das Bild trägt."""
        teile = []
        if felder.get("seed") not in (None, ""):
            teile.append(f"Seed {felder['seed']}")
        teile += [str(felder[k]) for k in ("sampler", "zeitplan") if felder.get(k)]
        if felder.get("schritte"):
            teile.append(f"{felder['schritte']} Schritte")
        return " · ".join(teile)

    def _bild_seed(self) -> tuple[str, int | None]:
        """(Pfad, Seed) des gezeigten Bildes – Seed None, wenn das Bild keinen trägt (dann ein Hinweis)."""
        pfad = self.gezeigt()
        seed = self._angaben(pfad)[1].get("seed")
        if not isinstance(seed, int) or seed < 1:
            self.melden("Dieses Bild trägt keinen Seed.")
            return pfad, None
        return pfad, seed

    @Slot()
    def seedFuerFigur(self) -> None:  # noqa: N802 – Name in QML
        """Den Seed des gezeigten Bildes sofort als Referenz-Seed der aktiven Figur übernehmen (--figur malt damit)."""
        pfad, seed = self._bild_seed()
        if seed is not None:
            self.fenster.senden({"op": "figur_seed", "seed": seed, "pfad": pfad})

    @Slot()
    def seedKern(self) -> None:  # noqa: N802 – Name in QML
        """SeedKern: wie seedFuerFigur, aber erst nach einer Rückfrage mit altem und neuem Seed."""
        pfad, seed = self._bild_seed()
        if seed is None:
            return
        name = self.figur_name or "die Figur"
        if seed == self.seedkern:                       # auch dann ein Fenster: der Klick soll sichtbar antworten
            self.fenster.hinweis_fenster("🔐 SeedKern", f"{seed} ist schon der Seedkern von {name}.\n\n"
                                         "Nichts zu überschreiben.")
            return
        frage = (f"Bist du sicher, dass du den Seedkern von {name} überschreiben willst?\n\n"
                 f"alt:  {self.seedkern}\nneu:  {seed}" if self.seedkern is not None
                 else f"{name} hat noch keinen Seedkern.\n\n{seed} als Seedkern eintragen?")
        if self.fenster.frage("🧬 Seedkern", frage):
            self.fenster.senden({"op": "figur_seed", "seed": seed, "pfad": pfad})

    @Slot()
    def uebernehmen(self) -> None:
        """Prompt und Einstellungen aus den Angaben des gezeigten Bildes eintragen."""
        pfad = self.gezeigt()
        if not pfad:
            return
        meta, felder = self._angaben(pfad)
        if not felder:
            self.melden("Dieses Bild trägt keine Angaben.")
            return
        gesetzt = [AF.NAMEN.get(f, f) for f, wert in felder.items() if self.wert_setzen(f, wert)]
        if (gegen := meta.get("negative_prompt") or meta.get("neg")):
            self.wert_setzen("negativ", gegen)
        self.melden("↩ Übernommen: " + ", ".join(gesetzt))

    def zeigen(self, pfad: str) -> None:
        self.vergleich_an = False
        self.titel_ab = ""
        self.bild_b = {"pfad": "", "titel": "", "leer": ""}
        self.bild_a = {"pfad": pfad, "titel": self._titel(self._angaben(pfad)[1]), "leer": ""}
        self.letztes = pfad
        self._neu()

    @Slot(str)
    def streifenZeigen(self, pfad: str) -> None:  # noqa: N802
        if pfad in self.verlauf:
            self.zeigen(pfad)

    def _streifen_dazu(self, pfad: str) -> None:
        if pfad and pfad not in self.verlauf:
            self.verlauf = [pfad] + self.verlauf[:AF.STREIFEN_MAX - 1]

    # -- Galerie -------------------------------------------------------------------------
    @staticmethod
    def _fuer_qml(b: dict) -> dict:
        return {"pfad": b["pfad"], "url": _url(b["pfad"]), "zeit": b["zeit"],
                "zeichen": AF.URTEIL_ZEICHEN.get(b["urteil"], "")}

    def galerie_setzen(self, bilder: list, mehr: bool = False) -> None:
        """Neue Liste: beginnt sie mit der bisherigen (Nachladen), werden nur die neuen angehängt."""
        alt = {self.galerie[i]["pfad"] for i in self.auswahl if i < len(self.galerie)}
        neu = [{"pfad": str(b.get("pfad") or ""), "zeit": str(b.get("zeit") or ""),
                "urteil": str(b.get("urteil") or "")} for b in bilder or [] if isinstance(b, dict)]
        bisher, self.galerie = self.galerie, neu
        self.galerie_mehr, self._nachladen = bool(mehr), False
        self.auswahl = [i for i, b in enumerate(self.galerie) if b["pfad"] in alt]
        if bisher and len(neu) > len(bisher) and neu[:len(bisher)] == bisher:
            self.galerieDazu.emit([self._fuer_qml(b) for b in neu[len(bisher):]])
        elif neu != bisher:
            self.galerieNeu.emit([self._fuer_qml(b) for b in neu])
        self._neu()

    @Slot()
    def galerieMehr(self) -> None:  # noqa: N802
        """Unten angekommen: die nächsten Bilder nachladen."""
        if self.galerie_mehr and not self._nachladen:
            self._nachladen = True
            self.fenster.senden({"op": "galerie", "anzahl": len(self.galerie) + AT.GALERIE_SEITE})

    @Slot(int, bool)
    def galerieKlick(self, i: int, strg: bool) -> None:  # noqa: N802
        if not 0 <= i < len(self.galerie):
            return
        if strg:
            self.auswahl = [x for x in self.auswahl if x != i] if i in self.auswahl else self.auswahl + [i]
            self._neu()
            return
        self.auswahl = [i]
        self.zeigen(self.galerie[i]["pfad"])

    @Slot()
    def raster(self) -> None:
        pfade = [self.galerie[i]["pfad"] for i in self.auswahl if i < len(self.galerie)]
        if len(pfade) > 1:
            self.melden(f"🔲 setze {len(pfade)} Bilder zusammen …")
            self.fenster.senden({"op": "raster", "pfade": pfade})

    def bewertet(self, pfad: str, urteil: str) -> None:
        for i, b in enumerate(self.galerie):
            if b["pfad"] == pfad:
                b["urteil"] = urteil
                self.galerieZeichen.emit(i, AF.URTEIL_ZEICHEN.get(urteil, ""))

    # -- Vorlagen ------------------------------------------------------------------------
    @Slot(str)
    def vorlage(self, name: str) -> None:
        if name in self.vorlagen:
            self._vorlage = name
            self.einst_setzen(self.vorlagen[name])
            self.melden(f"📋 Vorlage „{name}“ übernommen.")

    @Slot()
    def vorlageMerken(self) -> None:  # noqa: N802
        name = self.fenster.text_fragen("💾 Vorlage merken", "Name der Vorlage (z. B. „Euler fein“):")
        if name:
            self.fenster.senden({"op": "vorlage", "name": name, "einst": self.einst_lesen()})

    @Slot()
    def vorlageLoeschen(self) -> None:  # noqa: N802
        name = self._vorlage
        if name and self.fenster.frage("🗑 Vorlage löschen", f"Die Vorlage „{name}“ löschen?"):
            self.fenster.senden({"op": "vorlage", "name": name, "loeschen": True})

    @Slot()
    def alsStandard(self) -> None:  # noqa: N802
        if self.fenster.frage("⭐ Als Standard", f"Diese Einstellungen für alle Bilder mit {AT.MOTOR_NAMEN[self.motor()]} "
                                                "übernehmen – auch für die KI im Chat?"):
            self.fenster.senden({"op": "als_standard", "einst": self.einst_lesen()})

    # -- Ereignisse der Sitzung ----------------------------------------------------------
    def ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        f = self.fenster
        if t == "stand":
            self.wahl = ev.get("auswahl") or {}
            self.einst_setzen(ev.get("einst") or {})
            self.vorlagen = ev.get("vorlagen") if isinstance(ev.get("vorlagen"), dict) else {}
            self.loras = [e for e in ev.get("loras") or [] if isinstance(e, dict) and e.get("name")]
            self.figur_name = str(ev.get("name") or "")
            self.seedkern = ev.get("seedkern") if isinstance(ev.get("seedkern"), int) else None
            f.nemi.stand(self.figur_name, bool(ev.get("modell")), ev.get("gesichter"))
            self._fehlt = str(ev.get("fehlt") or "")
            self.abFeld(self.ab_feld)
            self._neu()
        elif t == "galerie":
            self.galerie_setzen(ev.get("bilder") or [], bool(ev.get("mehr")))
        elif t == "bewertet":
            self.bewertet(str(ev.get("pfad") or ""), str(ev.get("urteil") or ""))
        elif t == "vorlagen":
            self.vorlagen = ev.get("vorlagen") if isinstance(ev.get("vorlagen"), dict) else {}
            self._neu()
        elif t == "geprueft":
            zuviel = int(ev.get("zuviel") or 0)
            self._token = (f"{ev.get('token', 0)} / {ev.get('max', 512)} Token"
                           + (f" – {zuviel} fallen weg ✂" if zuviel else ""))
            self._funde = [str(x) for x in ev.get("funde") or []]
            self._neu()
        elif t == "malt":
            self._malt(bool(ev.get("an")), ev)
        elif t == "fortschritt":
            von, schritt = int(ev.get("von") or 0), int(ev.get("schritt") or 0)
            if von:
                self.balken = {"von": von, "schritt": schritt}
            self.melden(str(ev.get("text") or ""))
        elif t == "bild":
            self._bild(str(ev.get("pfad") or ""), ev.get("seite"), ev.get("einst") or {})
        elif t == "fertig":
            self.melden(str(ev.get("text") or ""))
            f.fertig(bool(ev.get("ok")), str(ev.get("text") or ""))
        elif t == "hinweis":
            self.melden(str(ev.get("text") or ""))
        elif t == "seedkern":
            self.seedkern = ev.get("seed") if isinstance(ev.get("seed"), int) else None
        elif t == "aktion":
            f.aktion(ev)
        elif t == "status":
            f.nemi.status(ev.get("id"), str(ev.get("text") or ""))
        elif t == "antwort":
            f.nemi.antwort(ev.get("id"), str(ev.get("text") or ""), geaendert=True)
        elif t == "fehler":
            f.nemi.fehler(ev.get("id"), str(ev.get("text") or ""))
            f.zeiger.ausblenden()
        elif t == "vorne":
            f.showNormal()
            f.raise_()
            f.activateWindow()

    def _malt(self, an: bool, ev: dict) -> None:
        self.malt = an
        self.fenster.nemi.kugel.arbeiten(an, "malen")        # Ring dreht, solange ein Bild entsteht
        if an:
            self.balken = {"von": 0, "schritt": 0}             # läuft, Schritte kommen gleich
            if ev.get("seed") is not None:
                self.seed_zuletzt = int(ev["seed"])
            if ev.get("vergleich"):
                self.vergleich = {}
                self.vergleich_an = True
                self.bild_a = {"pfad": "", "titel": "", "leer": "A malt …"}
                self.bild_b = {"pfad": "", "titel": "", "leer": "B wartet …"}
        else:
            self.balken = {"von": 1, "schritt": 1}
        self._neu()

    def _bild(self, pfad: str, seite, einst: dict) -> None:
        if not pfad:
            return
        self.letztes = pfad
        self._streifen_dazu(pfad)
        if seite in ("A", "B"):
            feld = self.ab_feld
            titel = f"{seite}: {AF.NAMEN.get(feld, feld)} = {einst.get(feld, '')}"
            if seite == "A":
                self.bild_a = {"pfad": pfad, "titel": "", "leer": ""}
                self.titel_ab = titel
            else:
                self.bild_b = {"pfad": pfad, "titel": titel, "leer": ""}
            self.vergleich.update({seite: pfad, "feld": feld, f"wert_{seite}": einst.get(feld)})
            self._neu()
        else:
            self.zeigen(pfad)
            self.bild_a["titel"] = (f"Seed {einst.get('seed', '')} · {einst.get('sampler', '')} · "
                                    f"{einst.get('zeitplan', '')} · {einst.get('schritte', '')} Schritte" if einst else "")
            self._neu()


class AtelierQuick(QWidget):
    """Hülle: QML-Atelier als QQuickWidget, darüber Geist-Zeiger und Nemi-Kugel."""

    angehalten = Signal()                                    # ESC – die Bild-Werkstatt hält damit auch die Motive an

    def __init__(self, leitung=None):
        super().__init__()
        self.leitung = leitung
        self.warten: tuple | None = None                     # (Auftrag, Schritt) der KI, die auf ein Bild wartet
        self.setObjectName("atelier")
        self.setWindowTitle("Nemi Atelier")
        self.resize(1600, 980)
        self.setStyleSheet(f"QWidget#atelier {{ background: {FARBE['grund']}; }}")
        self.bruecke = Bruecke(self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.ansicht, self.warnungen = quickbasis.widget(quickbasis.qml_ordner() / QML_DATEI,
                                                         {"atelier": self.bruecke}, self)
        lay.addWidget(self.ansicht)
        self.zeiger = Geistzeiger(self)
        self.nemi = AF.AtelierAI(self, self._kontext)
        self.nemi.frage_senden.connect(self.senden)
        self.nemi.stopp.connect(lambda nr: self.senden({"op": "stopp", "id": nr}))
        self._esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self._anhalten)
        self._pruef_uhr = QTimer(self)
        self._pruef_uhr.setSingleShot(True)
        self._pruef_uhr.timeout.connect(lambda: self.senden({"op": "pruefen", "modell": self.bruecke.einst.get("modell"),
                                                             "prompt": str(self.bruecke.einst.get("prompt") or "").strip()}))

    def verbinden(self, leitung) -> None:
        self.leitung = leitung
        if leitung is not None:
            leitung.ereignis.connect(self.bruecke.ereignis)
            leitung.getrennt.connect(self._getrennt)
            leitung.senden({"op": "start"})

    # -- was die Brücke braucht ----------------------------------------------------------
    def senden(self, auftrag: dict) -> None:
        if self.leitung is None:
            self.bruecke.melden("Nicht mit NemiCLI verbunden – im Terminal /atelier eingeben.")
            return
        self.leitung.senden(auftrag)

    def pruefen_spaeter(self) -> None:
        self._pruef_uhr.start(600)

    def frage(self, titel: str, text: str) -> bool:
        return rueckfrage.fragen(self, titel, text, nein="Nein")

    def hinweis_fenster(self, titel: str, text: str) -> None:
        QMessageBox.information(self, titel, text)

    def text_fragen(self, titel: str, text: str) -> str:
        name, ok = QInputDialog.getText(self, titel, text)
        return name.strip() if ok else ""

    def zahl_fragen(self, titel: str, text: str, alt: float) -> float | None:
        wert, ok = QInputDialog.getDouble(self, titel, text, alt, -4.0, 4.0, 2)
        return wert if ok else None

    def _kontext(self) -> dict:
        b = self.bruecke
        return {"app": "atelier", "einst": b.einst_lesen(), "letztes": b.letztes, "vergleich": b.vergleich}

    def _anhalten(self) -> None:
        if self.bruecke.malt:
            self.senden({"op": "stopp_malen"})
        self.nemi.anhalten()
        self.angehalten.emit()

    def fertig(self, ok: bool, text: str) -> None:
        if self.warten is not None:
            nr, schritt = self.warten
            self.warten = None
            self.senden({"op": "ergebnis", "id": nr, "schritt": schritt, "ok": ok, "text": text,
                         "kontext": self._kontext()})

    # -- KI: bedient das Atelier sichtbar ------------------------------------------------
    def _ziel(self, name: str) -> QPoint | None:
        wurzel = self.ansicht.rootObject()
        if wurzel is None:
            return None
        punkt = wurzel.zielPunkt(name)
        try:
            p = punkt.toVariant() if hasattr(punkt, "toVariant") else punkt
            x, y = (p.x(), p.y()) if hasattr(p, "x") else (p["x"], p["y"])
        except Exception:
            return None
        if x < 0:
            return None
        return self.ansicht.mapTo(self, QPoint(int(x), int(y)))

    def _hin(self, name: str, text: str) -> None:
        punkt = self._ziel(name)
        if punkt is None:
            return
        self.zeiger.fliegen(punkt, text)
        QTimer.singleShot(FLUG_MS + 2500, self.zeiger, self.zeiger.ausblenden)

    def aktion(self, ev: dict) -> None:
        """Werkzeug der KI: erst fliegt der Geist-Zeiger zum Feld, dann wird es gesetzt (oder gemalt)."""
        b = self.bruecke
        nr, schritt = ev.get("id"), ev.get("schritt")
        aktion = ev.get("aktion") if isinstance(ev.get("aktion"), dict) else {}
        tool = aktion.get("tool")

        def melden(ok: bool, text: str) -> None:
            self.senden({"op": "ergebnis", "id": nr, "schritt": schritt, "ok": ok, "text": text,
                         "kontext": self._kontext()})

        if self.nemi.laufend != nr:
            melden(False, "Der Auftrag läuft nicht mehr.")
            return
        feld = str(aktion.get("feld") or "")
        if tool == "einstellen":
            if feld not in AT.FELDER:
                melden(False, f"Das Feld '{feld}' gibt es nicht.")
                return
            if feld in KLAPP_VON:                            # zugeklappt: erst aufklappen, dann zeigen
                b.klappen(KLAPP_VON[feld], True)
            QTimer.singleShot(60, self, lambda: self._hin(feld, f"{AF.NAMEN.get(feld, feld)} …"))
            QTimer.singleShot(60 + FLUG_MS + PAUSE_MS, self, lambda: melden(*(
                (True, f"{AF.NAMEN.get(feld, feld)} = {str(aktion.get('wert'))[:200]}")
                if b.wert_setzen(feld, aktion.get("wert")) else (False, f"{feld}: Wert passt nicht."))))
            return
        if tool in ("malen", "vergleichen"):
            if b.malt:
                melden(False, "Es malt gerade schon.")
                return
            if tool == "vergleichen":
                b.klappen("ab", True)
            QTimer.singleShot(60, self, lambda: self._hin("malen" if tool == "malen" else "ab_malen",
                                                          "malt …" if tool == "malen" else "vergleicht …"))

            def los():
                if tool == "vergleichen":
                    b.abFeld(feld)
                    b.ab_wert = str(aktion.get("wert"))
                    b._neu()
                    gestartet = b._ab_malen(feld, aktion.get("wert"))
                else:
                    gestartet = b._malen()
                if gestartet:
                    self.warten = (nr, schritt)
                else:
                    melden(False, b._status or "Malen ging nicht.")
            QTimer.singleShot(60 + FLUG_MS + PAUSE_MS, self, los)
            return
        melden(False, f"'{tool}' gibt es im Fenster nicht.")

    def _getrennt(self) -> None:
        self.leitung = None
        self.bruecke.melden("Verbindung zur Sitzung getrennt – im Terminal /atelier neu öffnen.")
        self.nemi.kugel.arbeiten(False, "malen")
        self.nemi.fehler(self.nemi.laufend, "Verbindung zur Sitzung getrennt.")

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        self.nemi.anordnen()
        self.nemi.raise_()

    def showEvent(self, e):  # noqa: N802
        super().showEvent(e)
        self.nemi.anordnen()
        self.nemi.raise_()

