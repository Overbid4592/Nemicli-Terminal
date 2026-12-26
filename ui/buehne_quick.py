"""buehne_quick.py – Bühne (/buehne) in Qt Quick; Aussehen in ui/qml/BuehneFenster.qml.

Die aktive Persönlichkeit steht groß in der Mitte, rund im drehenden Glut-Ring, vor einem Himmel nach Tageszeit
mit steigenden Funken. Ihr Bild wechselt mit der Stimmung der Antwort (Stimmungsbilder der Kugel), beim
Nachdenken dreht der Ring schneller, beim Sprechen wiegt sie sich, und jede Antwort schickt eine Lichtwelle.
Ihre Antwort läuft als Untertitel mit; Bilder, die sie dabei malt, liegen als Karten neben ihr. Gesten aus ihren
Kugel-Motiven (winken, nachdenken, arbeiten, Herz …) zeigen sich kurz und gehen zur Stimmung zurück. Ist es eine
Weile still, meldet das Fenster einmal je Stille einen freien Moment – dann darf sie von sich aus etwas sagen.
Jede Nachricht ist ein normaler Chat-Zug der Sitzung (main_dienste.start_buehne).
"""
from __future__ import annotations

import random
import re
from pathlib import Path

import quickbasis
from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

QML_DATEI = "BuehneFenster.qml"
TITEL = "NemiCLI – Bühne"
BILDER_MAX = 4                  # so viele frisch gemalte Bilder liegen neben ihr
HINWEIS_ARTEN = ("info", "warn", "error", "note")
GESTE_MS = 4200                 # so lange bleibt eine kurze Geste, dann wieder die Stimmung
GEFUEHL_MS = 4800               # drei Runden einer Schleife (tools/gefuehle.py: 32 × 50 ms)


_BILD = re.compile(r"!\[([^\]]*)\](?:\([^)]*\)|\[[^\]]*\])")
_TAG = re.compile(r"<(?=[A-Za-z/!?])")


def nur_text(markdown: str) -> str:
    """Untertitel ohne Bilder und ohne HTML: der Text lädt nichts nach (weder Netz-Adressen noch Freigaben)."""
    return _TAG.sub("&lt;", _BILD.sub(r"\1", markdown or ""))


def _url(pfad: str) -> str:
    return QUrl.fromLocalFile(pfad).toString() if pfad else ""


def _hell() -> bool:
    try:
        import design
        return design.ist_hell()
    except Exception:
        return False


class Bruecke(QObject):
    geaendert = Signal()
    welleKommt = Signal()
    hinweisKommt = Signal(str, str)

    def __init__(self, leitung=None):
        super().__init__()
        self.leitung = leitung
        self.name = ""
        self.nutzer = ""
        self.stimmungen: dict[str, str] = {}
        self.film = ""
        self.szene = {"name": "nacht", "oben": "#070814", "unten": "#1d1840"}
        self.modell = True
        self.stimme = {"an": True, "da": False, "modus": "knopf"}
        self.stimmung = ""
        self.denkt = False
        self.spricht = False
        self.untertitel = ""
        self.du = ""
        self.du_von = ""                        # leer: der Nutzer; sonst z. B. „⏰ Wecker“
        self.aktion = ""
        self.frage: dict | None = None
        self.bilder: list[str] = []
        self.verbunden = leitung is not None
        self.gesten: dict[str, str] = {}
        self.geste = ""
        self.gefuehl = ""                       # bewegtes Gefühl (Pfad), kurz statt des Bildes
        self.moment = {"an": True, "min": 240, "max": 600}
        self.moment_frei = True                 # höchstens ein freier Moment je Stille
        self.sichtbar = lambda: True            # das Fenster setzt: nicht minimiert
        self._geste_uhr = QTimer(self)
        self._geste_uhr.setSingleShot(True)
        self._geste_uhr.timeout.connect(self._geste_vorbei)
        self._gefuehl_uhr = QTimer(self)
        self._gefuehl_uhr.setSingleShot(True)
        self._gefuehl_uhr.timeout.connect(self._gefuehl_vorbei)
        self._stille = QTimer(self)
        self._stille.setSingleShot(True)
        self._stille.timeout.connect(self._still_geworden)

    def senden(self, auftrag: dict) -> None:
        if self.leitung is not None:
            self.leitung.senden(auftrag)

    def _bild(self) -> str:
        """Gesicht für jetzt: kurze Geste, beim Nachdenken das Denk-Bild, bei einer Aktion „arbeitet“, sonst die
        Stimmung, sonst das Grundbild."""
        if self.geste in self.gesten:
            return _url(self.gesten[self.geste])
        if self.denkt:
            if self.aktion and (p := self.gesten.get("arbeiten") or self.gesten.get("pruefen")):
                return _url(p)
            if (p := self.stimmungen.get("denkt") or self.gesten.get("nachdenken")):
                return _url(p)
        return _url(self.stimmungen.get(self.stimmung) or self.stimmungen.get("") or "")

    def geste_zeigen(self, pose: str) -> None:
        if pose in self.gesten:
            self.geste = pose
            self._geste_uhr.start(GESTE_MS)

    def _geste_vorbei(self) -> None:
        self.geste = ""
        self.geaendert.emit()

    def _gefuehl_vorbei(self) -> None:
        self.gefuehl = ""
        self.geaendert.emit()

    # ---------------------------------------------------------------- Stille → freier Moment
    def stille_messen(self) -> None:
        """Stille neu messen (nach Öffnen, Antwort, Tippen); läuft nur, solange ein Moment frei ist."""
        if self.moment.get("an") and self.moment_frei:
            lo = max(30, int(self.moment.get("min") or 240))
            hi = max(lo, int(self.moment.get("max") or lo))
            self._stille.start(int(random.uniform(lo, hi) * 1000))
        else:
            self._stille.stop()

    def _still_geworden(self) -> None:
        if not (self.moment.get("an") and self.moment_frei and self.verbunden):
            return
        if self.denkt or self.spricht or self.frage is not None or not self.sichtbar():
            self.stille_messen()                       # gerade unpassend: später noch einmal
            return
        self.moment_frei = False
        self.senden({"op": "moment"})

    def _stand(self) -> dict:
        return {
            "name": self.name, "nutzer": self.nutzer, "bild": self._bild(), "film": _url(self.film),
            "szene": self.szene, "modell": self.modell, "stimme": self.stimme, "stimmung": self.stimmung,
            "denkt": self.denkt, "spricht": self.spricht, "untertitel": nur_text(self.untertitel), "du": self.du, "duVon": self.du_von,
            "aktion": self.aktion, "frage": self.frage, "verbunden": self.verbunden,
            "gefuehl": _url(self.gefuehl) if self.gefuehl else "",
            "bilder": [{"url": _url(p), "pfad": p} for p in self.bilder], "hell": _hell(),
            "vonSichAus": bool(self.moment.get("an")),
        }

    stand = Property("QVariant", _stand, notify=geaendert)

    # ---------------------------------------------------------------- Klicks aus QML
    @Slot(str)
    def sagen(self, text: str) -> None:
        text = str(text or "").strip()
        if text and not self.denkt and self.verbunden:
            self.moment_frei = True
            self._stille.stop()
            self.senden({"op": "sagen", "text": text})

    @Slot()
    def tippt(self) -> None:
        if self._stille.isActive():
            self.stille_messen()

    @Slot()
    def vonSichAusUmschalten(self) -> None:
        self.moment = {**self.moment, "an": not self.moment.get("an")}
        self.geaendert.emit()
        self.stille_messen()
        self.senden({"op": "vonsichaus", "an": self.moment["an"]})

    @Slot()
    def stoppen(self) -> None:
        if self.denkt or self.spricht:
            self.senden({"op": "stopp"})

    @Slot()
    def stimmeUmschalten(self) -> None:
        self.stimme = {**self.stimme, "an": not self.stimme.get("an")}
        self.geaendert.emit()
        self.senden({"op": "stimme", "an": self.stimme["an"]})

    @Slot(int, str)
    def antworten(self, fid: int, wahl: str) -> None:
        if self.frage is not None and self.frage.get("id") == fid:
            self.frage = None
            self.geaendert.emit()
            self.senden({"op": "antwort", "id": fid, "wahl": wahl})

    @Slot(str)
    def oeffnen(self, pfad: str) -> None:
        if pfad and Path(pfad).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") and Path(pfad).is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(pfad))

    # ---------------------------------------------------------------- Ereignisse der Sitzung
    def ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        if t == "buehne_stand":
            self.name, self.nutzer = str(ev.get("name") or ""), str(ev.get("nutzer") or "")
            st = ev.get("stimmungen")
            self.stimmungen = {str(k): str(v) for k, v in st.items()} if isinstance(st, dict) else {}
            self.film = str(ev.get("film") or "")
            if isinstance(ev.get("szene"), dict):
                self.szene = ev["szene"]
            self.modell = bool(ev.get("modell", True))
            if isinstance(ev.get("stimme"), dict):
                self.stimme = ev["stimme"]
            g = ev.get("gesten")
            self.gesten = {str(k): str(v) for k, v in g.items()} if isinstance(g, dict) else {}
            if isinstance(ev.get("moment"), dict):
                erstes = not self._stille.isActive() and self.moment_frei
                self.moment = ev["moment"]
                if erstes and not self.denkt:
                    self.stille_messen()
        elif t == "nutzer":
            self.du, self.untertitel, self.aktion, self.bilder = str(ev.get("text") or ""), "", "", []
            self.du_von = str(ev.get("von") or "")
        elif t == "busy":
            self.denkt = bool(ev.get("on"))
            if self.denkt:
                self.geste = ""
                self._stille.stop()
            else:
                self.aktion = ""
                self.stille_messen()
        elif t == "geste":
            self.geste_zeigen(str(ev.get("pose") or ""))
        elif t == "gefuehl":
            pfad = str(ev.get("pfad") or "")
            if pfad.lower().endswith(".webp") and Path(pfad).is_file():
                self.gefuehl = pfad
                self._gefuehl_uhr.start(GEFUEHL_MS)
        elif t == "answer":
            self.untertitel += str(ev.get("delta") or "")
        elif t == "untertitel":
            self.untertitel = str(ev.get("text") or "")
        elif t == "answer_end":
            if ev.get("clean"):
                self.untertitel = str(ev["clean"])
            self.welleKommt.emit()
        elif t == "stimmung":
            self.stimmung = str(ev.get("wert") or "")
        elif t == "spricht":
            self.spricht = bool(ev.get("an"))
        elif t == "action":
            self.aktion = str(ev.get("desc") or "")
        elif t == "action_result":
            self.aktion = ""
        elif t == "bilder":
            neu = [str(p) for p in ev.get("pfade") or [] if isinstance(p, str)]
            self.bilder = (self.bilder + [p for p in neu if p not in self.bilder])[-BILDER_MAX:]
        elif t == "confirm":
            optionen = [{"wert": str(o[0]), "text": str(o[1])} for o in ev.get("options") or []
                        if isinstance(o, (list, tuple)) and len(o) == 2]
            self.frage = {"id": int(ev.get("id") or 0), "text": str(ev.get("question") or "Freigeben?"),
                          "optionen": optionen, "vorschau": str(ev.get("preview") or "")}
        elif t in HINWEIS_ARTEN:
            self.hinweisKommt.emit(str(ev.get("text") or ""), t)
            return
        else:
            return
        self.geaendert.emit()

    def getrennt(self) -> None:
        self._stille.stop()
        self.verbunden = self.denkt = self.spricht = False
        self.frage = None
        self.geaendert.emit()
        self.hinweisKommt.emit("Verbindung zur Sitzung getrennt – /buehne neu öffnen.", "warn")


def _nach_vorne(fenster) -> None:
    fenster.showNormal()
    fenster.raise_()
    fenster.activateWindow()


def fenster_bauen(leitung=None):
    bruecke = Bruecke(leitung)
    fenster, warnungen = quickbasis.huelle(quickbasis.qml_ordner() / QML_DATEI, {"bruecke": bruecke}, TITEL,
                                           (1100, 880), (760, 640))
    fenster.bruecke = bruecke
    bruecke.sichtbar = lambda: fenster.isVisible() and not fenster.isMinimized()
    if leitung is not None and not warnungen:
        leitung.ereignis.connect(bruecke.ereignis)
        leitung.ereignis.connect(lambda ev: ev.get("t") == "vorne" and _nach_vorne(fenster))
        leitung.getrennt.connect(bruecke.getrennt)
        leitung.senden({"op": "start"})
    return fenster, warnungen


def _ohne_quick():
    """Ersatz, wenn Qt Quick nicht lädt: ein Hinweis statt eines leeren Fensters."""
    from PySide6.QtWidgets import QLabel
    hinweis = QLabel("Die Bühne braucht Qt Quick – das Fenster konnte nicht geladen werden.\n"
                     "Einzelheiten stehen im Debugbericht.")
    hinweis.setWindowTitle(TITEL)
    hinweis.setMargin(30)
    return hinweis


def starten() -> int:
    import design
    from gui_fenster import leitung_oeffnen
    try:
        import config
        if config.load().get("gui_hell") and design.hell_moeglich():
            design.hell_setzen(True)
    except Exception:
        pass
    halter: dict = {}

    def vorher() -> bool:
        halter["leitung"] = leitung_oeffnen("/buehne")
        return halter["leitung"] is not None

    return quickbasis.starten("NemiCLI.Buehne", lambda: fenster_bauen(halter["leitung"]), _ohne_quick,
                              "buehne_fenster_alt", vorher)
