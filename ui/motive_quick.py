"""motive_quick.py – 🔮 Motive, Reiter der Bild-Werkstatt (bildwerkstatt.py); Aussehen in ui/qml/MotiveFenster.qml.

Die Kugel-Motive der aktiven Persönlichkeit nach Bereichen (kugelmotive.py): ein Klick schaltet ein Motiv an oder
aus, „Alle an/aus“ gilt für das, was gerade zu sehen ist; die Suche geht über alle Bereiche. Gemalte Motive zeigen
ihr Bild. „Fehlende malen“ malt die eingeschalteten ohne Bild in der Sitzung (wie /kugel motive <bereich>).
Gespeichert wird in der Sitzung (motive.json); gelöscht wird nichts.
Rückfall ohne Qt Quick: MotiveWidget (Config `motive_fenster_alt` oder ein QML-Fehler).
"""
from __future__ import annotations

import quickbasis
from PySide6.QtCore import Property, QObject, Qt, QUrl, Signal, Slot
from PySide6.QtWidgets import QWidget

QML_DATEI = "MotiveFenster.qml"
ROLLEN = ["key", "name", "url", "an", "eigen", "tipp", "index"]


def _url(pfad: str) -> str:
    return QUrl.fromLocalFile(pfad).toString() if pfad.lower().endswith(".png") else ""


def _passt(m: dict, suche: str) -> bool:
    s = suche.casefold()
    return s in str(m.get("name") or "").casefold() or s in str(m.get("bild") or "").casefold()


class Bruecke(QObject):
    geaendert = Signal()

    def __init__(self, leitung=None):
        super().__init__()
        self.leitung = leitung
        self.bereiche: list[dict] = []            # [{id, titel, motive: [{key, name, bild, an, pfad, eigen}]}]
        self.aktiv = ""
        self.suche = ""
        self.name = ""
        self.figur = True
        self.malt = False
        self.hinweis = ""
        self.laedt = True
        self.wunsch = {"oberteil": "", "unten": "", "schuhe": ""}    # Outfit-Wunsch, wie die Sitzung ihn kennt
        self.wunsch_an = False                                        # trägt sie ihn gerade?
        self.modell = quickbasis.ListenModell(ROLLEN, self)

    # -- Ansicht -------------------------------------------------------------------------
    def sichtbar(self) -> list[dict]:
        if self.suche.strip():
            return [m for b in self.bereiche for m in b["motive"] if _passt(m, self.suche.strip())]
        b = next((b for b in self.bereiche if b["id"] == self.aktiv), None)
        return list(b["motive"]) if b else []

    def _zeile(self, m: dict, i: int) -> dict:
        tipp = str(m.get("bild") or "") + ("\n✨ eigenes Motiv" if m.get("eigen") else "") + (
            "" if m.get("pfad") else "\nnoch nicht gemalt")
        return {"key": m["key"], "name": str(m.get("name") or m["key"]), "url": _url(str(m.get("pfad") or "")),
                "an": bool(m.get("an")), "eigen": bool(m.get("eigen")), "tipp": tipp, "index": i}

    def _neu(self) -> None:
        self.modell.angleichen([self._zeile(m, i) for i, m in enumerate(self.sichtbar())], "key")
        self.geaendert.emit()

    def _stand(self) -> dict:
        liste = self.sichtbar()
        leiste = [{"id": b["id"], "titel": b["titel"], "an": sum(1 for m in b["motive"] if m.get("an")),
                   "gesamt": len(b["motive"]), "gemalt": sum(1 for m in b["motive"] if m.get("an") and m.get("pfad"))}
                  for b in self.bereiche]
        titel = (f"Suche: „{self.suche.strip()}“" if self.suche.strip()
                 else next((b["titel"] for b in self.bereiche if b["id"] == self.aktiv), ""))
        an = [m for m in liste if m.get("an")]
        alle = [m for b in self.bereiche for m in b["motive"]]
        if self.laedt:
            leer = "⏳ Motive werden gelesen …"
        elif self.suche.strip():
            leer = "Kein Motiv passt zur Suche."
        elif self.aktiv == "eigene":
            leer = (f"Noch keine eigenen Motive. Sag {self.name or 'deiner Persönlichkeit'} im Chat, was du dir "
                    "wünschst – sie legt es an.")
        else:
            leer = "Hier ist nichts."
        return {"name": self.name, "figur": self.figur, "malt": self.malt, "hinweis": self.hinweis,
                "laedt": self.laedt, "leiste": leiste, "aktiv": self.aktiv, "suche": self.suche, "titel": titel,
                "anzahl": len(liste), "an": len(an), "fehlend": sum(1 for m in an if not m.get("pfad")),
                "gesamt_an": sum(1 for m in alle if m.get("an")), "gesamt": len(alle),
                "malbar": bool(self.figur and not self.malt and not self.suche.strip()), "leer": leer,
                "wunsch": dict(self.wunsch), "wunsch_an": self.wunsch_an}

    stand = Property("QVariant", _stand, notify=geaendert)
    motive_modell = Property(QObject, lambda self: self.modell, constant=True)

    # -- Bedienung -----------------------------------------------------------------------
    @Slot(str)
    def bereichWaehlen(self, bereich: str) -> None:  # noqa: N802 – Name in QML
        if any(b["id"] == bereich for b in self.bereiche):
            self.aktiv, self.suche = bereich, ""
            self._neu()

    @Slot(str)
    def suchen(self, text: str) -> None:
        self.suche = str(text)[:80]
        self._neu()

    def _schalten(self, motive: list[dict], an: bool) -> None:
        keys = [m["key"] for m in motive if bool(m.get("an")) != an]
        if not keys or self.leitung is None:
            return
        for m in motive:                              # sofort zeigen; die Sitzung schickt danach die Liste
            m["an"] = an
        self._neu()
        self.leitung.senden({"op": "schalten", "keys": keys, "an": an})

    @Slot(int)
    def umschalten(self, i: int) -> None:
        liste = self.sichtbar()
        if 0 <= i < len(liste):
            self._schalten([liste[i]], not liste[i].get("an"))

    @Slot(bool)
    def alleSchalten(self, an: bool) -> None:  # noqa: N802
        self._schalten(self.sichtbar(), an)

    @Slot()
    def fehlendeMalen(self) -> None:  # noqa: N802
        if self.leitung is not None and self._stand()["malbar"] and self._stand()["fehlend"]:
            self.malt = True
            self.geaendert.emit()
            self.leitung.senden({"op": "malen", "bereich": self.aktiv})

    @Slot(str, str, str)
    def einkleiden(self, oberteil: str, unten: str, schuhe: str) -> None:
        """👗 Outfit-Wunsch speichern und als eigenes Outfit malen – leere Teile wählt die Persönlichkeit."""
        if self.leitung is None or self.malt or not self.figur:
            return
        self.wunsch = {"oberteil": " ".join(str(oberteil).split())[:120], "unten": " ".join(str(unten).split())[:120],
                       "schuhe": " ".join(str(schuhe).split())[:120]}
        self.malt = True
        self.geaendert.emit()
        self.leitung.senden({"op": "einkleiden", "wunsch": dict(self.wunsch)})

    @Slot()
    def anhalten(self) -> None:
        """⏹ oder ESC: hält „Fehlende malen“ und „Einkleiden“ an."""
        if self.leitung is not None and self.malt:
            self.leitung.senden({"op": "stopp"})

    @Slot()
    def grundkleidung(self) -> None:
        if self.leitung is not None and not self.malt:
            self.leitung.senden({"op": "grundkleidung"})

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
            self.bereiche = [{"id": str(b.get("id")), "titel": str(b.get("titel") or ""),
                              "motive": [m for m in b.get("motive") or [] if isinstance(m, dict) and m.get("key")]}
                             for b in ev.get("bereiche") or [] if isinstance(b, dict) and b.get("id")]
            self.name, self.figur = str(ev.get("name") or ""), bool(ev.get("figur"))
            self.malt, self.laedt = bool(ev.get("malt")), False
            if isinstance(ev.get("wunsch"), dict):
                self.wunsch = {k: str(ev["wunsch"].get(k) or "") for k in ("oberteil", "unten", "schuhe")}
            self.wunsch_an = bool(ev.get("wunsch_an"))
            if not any(b["id"] == self.aktiv for b in self.bereiche):
                self.aktiv = self.bereiche[0]["id"] if self.bereiche else ""
            self._neu()
        elif t == "hinweis":
            self.hinweis = str(ev.get("text") or "")
            self.geaendert.emit()

    def getrennt(self) -> None:
        self.hinweis = "Verbindung zur Sitzung getrennt – /kugel motive neu öffnen."
        self.geaendert.emit()


class MotiveWidget(QWidget):
    """Rückfall ohne Qt Quick: dieselbe Brücke, Bereiche links, Motive als Liste mit Haken."""

    def __init__(self, leitung):
        from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QPushButton, QVBoxLayout
        super().__init__()
        self.bruecke = Bruecke(leitung)
        lay = QHBoxLayout(self)
        self.leiste = QListWidget()
        self.leiste.setFixedWidth(280)
        self.leiste.currentRowChanged.connect(self._bereich)
        lay.addWidget(self.leiste)
        rechts = QVBoxLayout()
        oben = QHBoxLayout()
        for text, fn in (("✅ Alle an", lambda: self.bruecke.alleSchalten(True)),
                         ("⭕ Alle aus", lambda: self.bruecke.alleSchalten(False)),
                         ("🎨 Fehlende malen", self.bruecke.fehlendeMalen), ("⏹ Anhalten", self.bruecke.anhalten), ("↻", self.bruecke.neuLaden)):
            k = QPushButton(text)
            k.clicked.connect(fn)
            oben.addWidget(k)
        oben.addStretch(1)
        rechts.addLayout(oben)
        self.liste = QListWidget()
        self.liste.itemChanged.connect(self._haken)
        rechts.addWidget(self.liste, 1)
        self.text = QLabel("")
        rechts.addWidget(self.text)
        lay.addLayout(rechts, 1)
        self._baut = False
        self.bruecke.geaendert.connect(self._zeigen)
        if leitung is not None:
            leitung.ereignis.connect(self.bruecke.ereignis)
            leitung.getrennt.connect(self.bruecke.getrennt)
            leitung.senden({"op": "start"})

    def _bereich(self, zeile: int) -> None:
        if not self._baut and 0 <= zeile < len(self.bruecke.bereiche):
            self.bruecke.bereichWaehlen(self.bruecke.bereiche[zeile]["id"])

    def _haken(self, it) -> None:
        if not self._baut:
            i = self.liste.row(it)
            if bool(self.bruecke.sichtbar()[i].get("an")) != (it.checkState() == Qt.CheckState.Checked):
                self.bruecke.umschalten(i)

    def _zeigen(self) -> None:
        from PySide6.QtWidgets import QListWidgetItem
        st = self.bruecke._stand()
        self._baut = True
        try:
            self.leiste.clear()
            for b in st["leiste"]:
                self.leiste.addItem(f"{b['titel']}   {b['an']}/{b['gesamt']}")
            ids = [b["id"] for b in st["leiste"]]
            if st["aktiv"] in ids:
                self.leiste.setCurrentRow(ids.index(st["aktiv"]))
            self.liste.clear()
            for m in self.bruecke.sichtbar():
                it = QListWidgetItem(("✨ " if m.get("eigen") else "") + str(m.get("name"))
                                     + ("  🖼" if m.get("pfad") else ""))
                it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                it.setCheckState(Qt.CheckState.Checked if m.get("an") else Qt.CheckState.Unchecked)
                it.setToolTip(str(m.get("bild") or ""))
                self.liste.addItem(it)
        finally:
            self._baut = False
        self.text.setText(st["hinweis"] or f"{st['gesamt_an']} von {st['gesamt']} Motiven an")


def bauen(leitung):
    """(Seite, Warnungen) – Qt Quick mit der Brücke; Fehler meldet der Aufrufer und nimmt MotiveWidget."""
    bruecke = Bruecke(leitung)
    seite, warnungen = quickbasis.widget(quickbasis.qml_ordner() / QML_DATEI, {"motive": bruecke})
    seite.bruecke = bruecke
    if leitung is not None and not warnungen:
        leitung.ereignis.connect(bruecke.ereignis)
        leitung.getrennt.connect(bruecke.getrennt)
        leitung.senden({"op": "start"})
    return seite, warnungen
