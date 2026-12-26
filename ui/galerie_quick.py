"""galerie_quick.py – 🖼 Galerie, Reiter der Bild-Werkstatt (bildwerkstatt.py); Aussehen in ui/qml/GalerieFenster.qml.

Alle Bilder der aktiven Persönlichkeit als Raster, je Motiv eine Karte (atelier.galerie_karten: das nachgemalte
Gesicht statt des Originals, Kugel-Bilder und Porträts als eigene Art). Markieren wie im Explorer – Klick,
Strg+Klick, Umschalt+Klick, Haken, Strg+A –, 👍/👎 für ein Bild oder alle markierten, Großansicht mit ← →.
Filter: Art, Urteil, Reihenfolge. Gelöscht wird nichts. Bewertet wird in der Sitzung (Prompt-Schmied).
Rückfall ohne Qt Quick: GalerieWidget (Config `galerie_fenster_alt` oder ein QML-Fehler).
"""
from __future__ import annotations

from pathlib import Path

import quickbasis
from PySide6.QtCore import Property, QObject, QSize, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QIcon, QImageReader, QPixmap
from PySide6.QtWidgets import QWidget

QML_DATEI = "GalerieFenster.qml"
TITEL = "NemiCLI – Galerie"
ARTEN = (("bild", "🖼 Bilder"), ("kugel", "🔮 Kugel & Porträts"),
         ("serie", "🧬 LoRA-Serien"), ("alle", "Alle"))
URTEILE = (("alle", "Alle"), ("gut", "👍"), ("schlecht", "👎"), ("ohne", "ohne Urteil"))
URTEIL_ZEICHEN = {"gut": "👍", "schlecht": "👎", "gemischt": "🤔"}
ROLLEN = ["pfad", "url", "zeit", "zeichen", "gesicht", "markiert", "tipp"]


def _url(pfad: str) -> str:
    return QUrl.fromLocalFile(pfad).toString() if pfad.lower().endswith(".png") else ""


class Bruecke(QObject):
    geaendert = Signal()
    loraGewuenscht = Signal(list)                 # markierte Bilder für den Reiter LoRA (bildwerkstatt)

    def __init__(self, leitung=None):
        super().__init__()
        self.leitung = leitung
        self.karten: list[dict] = []              # alle Karten der Sitzung: {pfad, original, gesicht, art, zeit, urteil}
        self.art, self.urteil, self.neueste = "bild", "alle", True
        self.markiert: set[str] = set()
        self.anker = -1                           # letzter Klick ohne Umschalt (für Umschalt+Klick)
        self.gross = -1                           # Großansicht: Index in sichtbar(), -1 = zu
        self.name = ""
        self.hinweis = ""
        self.laedt = True
        self.modell = quickbasis.ListenModell(ROLLEN, self)

    # -- Ansicht -------------------------------------------------------------------------
    def sichtbar(self) -> list[dict]:
        raus = [k for k in self.karten if self.art in ("alle", k.get("art"))
                and (self.urteil == "alle" or (self.urteil == "ohne" and not k.get("urteil"))
                     or k.get("urteil") == self.urteil)]
        return raus if self.neueste else raus[::-1]

    def _zeile(self, k: dict) -> dict:
        zeichen = URTEIL_ZEICHEN.get(str(k.get("urteil") or ""), "")
        return {"pfad": k["pfad"], "url": _url(k["pfad"]), "zeit": str(k.get("zeit") or ""), "zeichen": zeichen,
                "gesicht": bool(k.get("gesicht")), "markiert": k["pfad"] in self.markiert,
                "tipp": f"{Path(k['pfad']).name}  ·  {k.get('zeit') or ''}"
                        + ("  ·  ✨ Gesicht nachgemalt" if k.get("gesicht") else "")}

    def _neu(self) -> None:
        self.modell.angleichen([self._zeile(k) for k in self.sichtbar()], "pfad")
        self.geaendert.emit()

    def _stand(self) -> dict:
        liste = self.sichtbar()
        zahl = {a: sum(1 for k in self.karten if a in ("alle", k.get("art"))) for a, _t in ARTEN}
        gross = {}
        if 0 <= self.gross < len(liste):
            k = liste[self.gross]
            gross = {"url": _url(k["pfad"]), "zeit": str(k.get("zeit") or ""), "index": self.gross,
                     "von": len(liste), "zeichen": URTEIL_ZEICHEN.get(str(k.get("urteil") or ""), ""),
                     "gesicht": bool(k.get("gesicht")), "name": Path(k["pfad"]).name}
        n = len([k for k in liste if k["pfad"] in self.markiert])
        return {"arten": [{"id": a, "text": f"{t}  {zahl[a]}"} for a, t in ARTEN], "art": self.art,
                "urteile": [{"id": u, "text": t} for u, t in URTEILE], "urteil": self.urteil,
                "neueste": self.neueste, "anzahl": len(liste), "markiert": n, "name": self.name,
                "hinweis": self.hinweis, "laedt": self.laedt, "gross": gross,
                "leer": "⏳ Bilder werden gelesen …" if self.laedt else (
                    "Hier ist noch nichts." if not self.karten else "Kein Bild passt zum Filter.")}

    stand = Property("QVariant", _stand, notify=geaendert)
    karten_modell = Property(QObject, lambda self: self.modell, constant=True)

    # -- Filter --------------------------------------------------------------------------
    @Slot(str)
    def artSetzen(self, art: str) -> None:  # noqa: N802 – Name in QML
        if art in dict(ARTEN):
            self.art, self.gross, self.anker = art, -1, -1
            self._neu()

    @Slot(str)
    def urteilSetzen(self, urteil: str) -> None:  # noqa: N802
        if urteil in dict(URTEILE):
            self.urteil, self.gross, self.anker = urteil, -1, -1
            self._neu()

    @Slot()
    def umdrehen(self) -> None:
        self.neueste, self.gross, self.anker = not self.neueste, -1, -1
        self._neu()

    # -- Markieren -----------------------------------------------------------------------
    @Slot(int, bool, bool)
    def klick(self, i: int, strg: bool, umschalt: bool) -> None:
        """Wie im Explorer: Klick markiert nur dieses, Strg+Klick schaltet es um, Umschalt+Klick markiert bis hierher."""
        liste = self.sichtbar()
        if not 0 <= i < len(liste):
            return
        pfad = liste[i]["pfad"]
        if umschalt and 0 <= self.anker < len(liste):
            von, bis = sorted((self.anker, i))
            if not strg:
                self.markiert = set()
            self.markiert |= {k["pfad"] for k in liste[von:bis + 1]}
        elif strg:
            self.markiert ^= {pfad}
            self.anker = i
        else:
            self.markiert = set() if self.markiert == {pfad} else {pfad}
            self.anker = i
        self._neu()

    @Slot(int)
    def haken(self, i: int) -> None:
        """Haken an der Kachel: umschalten, ohne die anderen zu verlieren."""
        self.klick(i, True, False)

    @Slot()
    def alle(self) -> None:
        self.markiert = {k["pfad"] for k in self.sichtbar()}
        self._neu()

    @Slot()
    def keine(self) -> None:
        self.markiert, self.anker = set(), -1
        self._neu()

    # -- Bewerten ------------------------------------------------------------------------
    def _bewerten(self, pfade: list[str], wertung: str) -> None:
        if pfade and wertung in ("gut", "schlecht") and self.leitung is not None:
            self.hinweis = "⏳ wird bewertet …"
            self.geaendert.emit()
            self.leitung.senden({"op": "urteil", "pfade": pfade, "wertung": wertung})

    @Slot(str)
    def bewerten(self, wertung: str) -> None:
        """👍/👎 für alle markierten Bilder, die gerade zu sehen sind."""
        self._bewerten([k["pfad"] for k in self.sichtbar() if k["pfad"] in self.markiert], wertung)

    @Slot()
    def loraDaraus(self) -> None:  # noqa: N802
        """Die markierten Bilder in den Reiter 🧬 LoRA legen."""
        pfade = [k["pfad"] for k in self.sichtbar() if k["pfad"] in self.markiert]
        if pfade:
            self.loraGewuenscht.emit(pfade)

    @Slot(int, str)
    def bewertenEins(self, i: int, wertung: str) -> None:  # noqa: N802
        liste = self.sichtbar()
        if 0 <= i < len(liste):
            self._bewerten([liste[i]["pfad"]], wertung)

    # -- Großansicht ---------------------------------------------------------------------
    @Slot(int)
    def oeffnen(self, i: int) -> None:
        self.gross = i if 0 <= i < len(self.sichtbar()) else -1
        self.geaendert.emit()

    @Slot(int)
    def weiter(self, schritt: int) -> None:
        n = len(self.sichtbar())
        if n and self.gross >= 0:
            self.gross = (self.gross + schritt) % n
            self.geaendert.emit()

    @Slot()
    def schliessen(self) -> None:
        if self.gross >= 0:
            self.gross = -1
            self.geaendert.emit()

    @Slot(str)
    def grossBewerten(self, wertung: str) -> None:  # noqa: N802
        self.bewertenEins(self.gross, wertung)

    @Slot()
    def ordner(self) -> None:
        """Ordner des großen Bildes im Explorer öffnen."""
        liste = self.sichtbar()
        if 0 <= self.gross < len(liste) and Path(liste[self.gross]["pfad"]).parent.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(liste[self.gross]["pfad"]).parent)))

    @Slot()
    def neuLaden(self) -> None:  # noqa: N802
        if self.leitung is not None:
            self.laedt = True
            self.geaendert.emit()
            self.leitung.senden({"op": "liste"})

    # -- Ereignisse ----------------------------------------------------------------------
    def ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        if t == "liste":
            alt = self.sichtbar()[self.gross]["pfad"] if 0 <= self.gross < len(self.sichtbar()) else ""
            self.karten = [k for k in ev.get("karten") or [] if isinstance(k, dict) and k.get("pfad")]
            self.name, self.laedt = str(ev.get("name") or ""), False
            pfade = {k["pfad"] for k in self.karten}
            self.markiert &= pfade
            liste = self.sichtbar()
            self.gross = next((i for i, k in enumerate(liste) if k["pfad"] == alt), -1) if alt else -1
            self.anker = -1
            self._neu()
        elif t == "bewertet":
            fertig = {str(p) for p in ev.get("pfade") or []}
            for k in self.karten:
                if k["pfad"] in fertig:
                    k["urteil"] = str(ev.get("urteil") or "")
            self._neu()
        elif t == "hinweis":
            self.hinweis = str(ev.get("text") or "")
            self.geaendert.emit()

    def getrennt(self) -> None:
        self.hinweis = "Verbindung zur Sitzung getrennt – /pic neu öffnen."
        self.geaendert.emit()


class GalerieWidget(QWidget):
    """Rückfall ohne Qt Quick: dieselbe Brücke, Raster als QListWidget mit Mehrfachauswahl."""

    def __init__(self, leitung):
        from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QLabel, QListWidget,
                                       QPushButton, QVBoxLayout)
        super().__init__()
        self.bruecke = Bruecke(leitung)
        lay = QVBoxLayout(self)
        oben = QHBoxLayout()
        self.art = QComboBox()
        for a, t in ARTEN:
            self.art.addItem(t, a)
        self.art.currentIndexChanged.connect(lambda _i: self.bruecke.artSetzen(self.art.currentData()))
        self.urteil = QComboBox()
        for u, t in URTEILE:
            self.urteil.addItem(t, u)
        self.urteil.currentIndexChanged.connect(lambda _i: self.bruecke.urteilSetzen(self.urteil.currentData()))
        gut, schlecht = QPushButton("👍 Markierte gut"), QPushButton("👎 Markierte schlecht")
        gut.clicked.connect(lambda: self._bewerten("gut"))
        schlecht.clicked.connect(lambda: self._bewerten("schlecht"))
        neu = QPushButton("↻ Neu lesen")
        neu.clicked.connect(self.bruecke.neuLaden)
        for w in (self.art, self.urteil, gut, schlecht, neu):
            oben.addWidget(w)
        oben.addStretch(1)
        lay.addLayout(oben)
        self.liste = QListWidget()
        self.liste.setViewMode(QListWidget.ViewMode.IconMode)
        self.liste.setIconSize(QSize(180, 180))
        self.liste.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.liste.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.liste.itemDoubleClicked.connect(
            lambda it: QDesktopServices.openUrl(QUrl.fromLocalFile(it.data(Qt.ItemDataRole.UserRole))))
        lay.addWidget(self.liste, 1)
        self.text = QLabel("")
        lay.addWidget(self.text)
        self._offen: list = []
        self._uhr = QTimer(self)
        self._uhr.setInterval(15)
        self._uhr.timeout.connect(self._vorschau_laden)
        self.bruecke.geaendert.connect(self._zeigen)
        if leitung is not None:
            leitung.ereignis.connect(self.bruecke.ereignis)
            leitung.getrennt.connect(self.bruecke.getrennt)
            leitung.senden({"op": "start"})

    def _bewerten(self, wertung: str) -> None:
        pfade = [it.data(Qt.ItemDataRole.UserRole) for it in self.liste.selectedItems()]
        self.bruecke._bewerten(pfade, wertung)

    def _zeigen(self) -> None:
        from PySide6.QtWidgets import QListWidgetItem
        st = self.bruecke._stand()
        self.text.setText(st["hinweis"] or f"{st['anzahl']} Bilder")
        zeilen = [self.bruecke._zeile(k) for k in self.bruecke.sichtbar()]
        vorher = [self.liste.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.liste.count())]
        if vorher == [z["pfad"] for z in zeilen]:
            for i, z in enumerate(zeilen):
                self.liste.item(i).setText(f"{z['zeichen']} {z['zeit']}".strip())
            return
        self.liste.clear()
        self._offen = []
        for z in zeilen:
            it = QListWidgetItem(f"{z['zeichen']} {z['zeit']}".strip())
            it.setData(Qt.ItemDataRole.UserRole, z["pfad"])
            it.setToolTip(z["tipp"])
            self.liste.addItem(it)
            self._offen.append(it)
        self._uhr.start()

    def _vorschau_laden(self) -> None:
        for _ in range(4):
            if not self._offen:
                self._uhr.stop()
                return
            it = self._offen.pop(0)
            leser = QImageReader(it.data(Qt.ItemDataRole.UserRole))
            groesse = leser.size()
            if groesse.isValid():
                leser.setScaledSize(groesse.scaled(180, 180, Qt.AspectRatioMode.KeepAspectRatio))
            bild = leser.read()
            if not bild.isNull():
                try:
                    it.setIcon(QIcon(QPixmap.fromImage(bild)))
                except RuntimeError:
                    return


def bauen(leitung):
    """(Seite, Warnungen) – Qt Quick mit der Brücke; Fehler meldet der Aufrufer und nimmt GalerieWidget."""
    bruecke = Bruecke(leitung)
    seite, warnungen = quickbasis.widget(quickbasis.qml_ordner() / QML_DATEI, {"galerie": bruecke})
    seite.bruecke = bruecke
    if leitung is not None and not warnungen:
        leitung.ereignis.connect(bruecke.ereignis)
        leitung.getrennt.connect(bruecke.getrennt)
        leitung.senden({"op": "start"})
    return seite, warnungen
