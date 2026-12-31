"""einricht_seite.py – 🧭 Einrichten im Controllcenter: sechs Schritte, Fortschritt und alle Modelle zum Laden.

Die Daten kommen aus der Sitzung (Ereignis „einrichten“, tools/einrichtseite.py); auch die Arbeit läuft dort und geht
weiter, wenn das Fenster zugeht. Die Seite schickt nur bestätigte Klicks. Fertige Schritte klappen sich klein zusammen.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QMessageBox, QProgressBar, QScrollArea, QVBoxLayout, QWidget)

from design import FARBE, schrift
from gui_fenster import DuenneLeiste, Flaeche, Knopf, label

ZIELE = {"sprache": "befehl:/model", "persona": "befehl:/charakter"}   # Schritte mit eigener Seite
BASIS = ("venv", "torch", "pakete")


def _balken(hoehe: int = 10) -> QProgressBar:
    b = QProgressBar()
    b.setTextVisible(False)
    b.setFixedHeight(hoehe)
    b.setRange(0, 1000)
    r = hoehe // 2
    b.setStyleSheet(f"QProgressBar {{ background: {FARBE['flaeche_hell']}; border: none; border-radius: {r}px; }}"
                    f"QProgressBar::chunk {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {FARBE['lila']}, "
                    f"stop:1 {FARBE['cyan']}); border-radius: {r}px; }}")
    return b


def _leeren(lay) -> None:
    while lay.count():
        teil = lay.takeAt(0)
        if teil.widget() is not None:
            teil.widget().hide()
            teil.widget().deleteLater()
        elif teil.layout() is not None:
            _leeren(teil.layout())


class EinrichtSeite(QScrollArea):
    def __init__(self, fenster):
        super().__init__()
        self.fenster = fenster
        self.daten: dict = {}
        self.laeuft = False
        self.knoepfe: list[Knopf] = []                 # während einer Installation gesperrt
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBar(DuenneLeiste(self))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet("QScrollArea { background: transparent; } QScrollArea > QWidget > QWidget "
                           "{ background: transparent; }")
        innen = QWidget()
        lay = QVBoxLayout(innen)
        lay.setContentsMargins(36, 26, 36, 110)
        lay.setSpacing(12)
        self.setWidget(innen)

        kopf = QHBoxLayout()
        kopf.addWidget(label("🧭 Einrichten", 20, "text", fett=True, umbruch=False))
        kopf.addStretch(1)
        self.neu = Knopf("Neu prüfen", "🔄", klein=True)
        self.neu.clicked.connect(self._neu_pruefen)
        kopf.addWidget(self.neu)
        lay.addLayout(kopf)
        self.satz = label("Ich schaue nach, was auf diesem PC schon da ist …", 11, "dim")
        lay.addWidget(self.satz)
        self.gesamt = _balken()
        lay.addWidget(self.gesamt)

        self.alles = Knopf("Alles Empfohlene einrichten", "✨", mitte=True)
        self.alles.akzent = True
        self.alles.setFont(schrift(12, True))
        self.alles.setFixedHeight(48)
        self.alles.clicked.connect(self._alles)
        self.alles.hide()
        lay.addWidget(self.alles)

        self.arbeit = Flaeche()                        # die Karte der laufenden Aufgabe
        self.arbeit.leuchten = True
        av = QVBoxLayout(self.arbeit)
        av.setContentsMargins(20, 16, 20, 16)
        av.setSpacing(8)
        oben = QHBoxLayout()
        self.arbeit_titel = label("", 12, "text", fett=True)
        self.stopp = Knopf("Anhalten", "⏸", klein=True)
        self.stopp.clicked.connect(self._anhalten)
        oben.addWidget(self.arbeit_titel, 1)
        oben.addWidget(self.stopp)
        av.addLayout(oben)
        self.arbeit_balken = _balken()
        av.addWidget(self.arbeit_balken)
        self.arbeit_text = label("", 10, "dim")
        av.addWidget(self.arbeit_text)
        self.arbeit.hide()
        lay.addWidget(self.arbeit)

        self.meldung = label("", 10.5, "text")
        self.meldung.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.meldung.hide()
        lay.addWidget(self.meldung)
        self.neustart = Knopf("NemiCLI neu starten", "🔄", mitte=True)
        self.neustart.akzent = True
        self.neustart.setFixedHeight(40)
        self.neustart.clicked.connect(self._neustart)
        self.neustart.hide()
        lay.addWidget(self.neustart)

        self.schritte = QVBoxLayout()
        self.schritte.setSpacing(8)
        lay.addLayout(self.schritte)
        self.modell_titel = label("🧠 Modelle", 15, "text", fett=True)
        self.modell_satz = label("Alles freiwillig. Geladen wird aus der offiziellen Quelle, jede Datei wird geprüft.", 10.5, "dim")
        self.modell_titel.hide()
        self.modell_satz.hide()
        lay.addSpacing(10)
        lay.addWidget(self.modell_titel)
        lay.addWidget(self.modell_satz)
        self.modelle = QVBoxLayout()
        self.modelle.setSpacing(8)
        lay.addLayout(self.modelle)
        lay.addStretch(1)

    # -- Aufbau ---------------------------------------------------------------------------
    def setzen(self, daten: dict) -> None:
        self.daten = daten
        self.knoepfe = []
        liste = daten["schritte"]
        fertig = sum(bool(s["ok"]) for s in liste)
        self.gesamt.setValue(round(1000 * fertig / max(1, len(liste))))
        self.satz.setText("Alles ist eingerichtet. Du kannst loslegen! 🎉" if fertig == len(liste) else
                          f"{fertig} von {len(liste)} Schritten sind fertig.")
        _leeren(self.schritte)
        for nr, s in enumerate(liste, 1):
            self.schritte.addWidget(self._schritt(nr, s))
        _leeren(self.modelle)
        for m in sorted(daten.get("modelle") or [], key=lambda m: (m["da"], not m["empfohlen"])):
            self.modelle.addWidget(self._modell(m))
        self.modell_titel.show()
        self.modell_satz.show()
        self.neustart.setVisible(bool(daten.get("neustart")))
        lauf = daten.get("lauf")
        self._laeuft_setzen(bool(lauf))
        if lauf:
            self.lauf(lauf)

    def _schritt(self, nr: int, s: dict) -> QWidget:
        karte = Flaeche()
        h = QHBoxLayout(karte)
        ok = bool(s["ok"])
        h.setContentsMargins(20, 8 if ok else 14, 16, 8 if ok else 14)
        h.setSpacing(14)
        zeichen = label("✅" if ok else str(nr), 12, "text" if ok else "cyan", fett=True, umbruch=False)
        zeichen.setFixedWidth(30)
        h.addWidget(zeichen)
        if ok:
            h.addWidget(label(s["titel"], 11, "text", fett=True, umbruch=False))
            text = label(s["text"], 10, "dim")
            text.setToolTip(str(s.get("detail") or ""))
            h.addWidget(text, 1)
        else:
            v = QVBoxLayout()
            v.setSpacing(3)
            v.addWidget(label(s["titel"], 12, "text", fett=True))
            v.addWidget(label(s["text"], 10.5, "dim"))
            if s.get("detail"):
                v.addWidget(label(s["detail"], 9.5, "blass"))
            h.addLayout(v, 1)
        if s["id"] in ZIELE:
            k = Knopf("Ändern" if ok else s["knopf"], klein=ok)
            k.clicked.connect(lambda _=False, z=ZIELE[s["id"]]: self.fenster.nutzer_waehlt(z))
            h.addWidget(k)
        elif s["id"] == "modelle" and not ok:
            k = Knopf("Ansehen", "↓", klein=True)
            k.clicked.connect(lambda: self.verticalScrollBar().setValue(self.modell_titel.y() - 20))
            h.addWidget(k)
        elif s["id"] in BASIS and not ok:
            if s["id"] == "torch" and not s.get("wartet"):
                hand = Knopf("Von Hand", "🪟", klein=True)
                hand.setToolTip("Öffnet ein Fenster, in dem du den Befehl selbst eingibst – falls es hier nicht klappt")
                hand.clicked.connect(lambda: self.fenster.senden({"op": "einrichten_fenster"}))
                h.addWidget(hand)
            k = Knopf(s.get("wartet") or s["knopf"], "" if s.get("wartet") else "⬇")
            k.akzent = not s.get("wartet")
            k.setProperty("wartet", bool(s.get("wartet")))
            k.clicked.connect(lambda _=False, i=s["id"]: self._einzeln(i))
            self.knoepfe.append(k)
            h.addWidget(k)
        return karte

    def _modell(self, m: dict) -> QWidget:
        karte = Flaeche()
        h = QHBoxLayout(karte)
        h.setContentsMargins(20, 10, 16, 10)
        h.setSpacing(14)
        zeichen = label("✅" if m["da"] else "⬜", 12, umbruch=False)
        zeichen.setFixedWidth(30)
        h.addWidget(zeichen)
        v = QVBoxLayout()
        v.setSpacing(2)
        v.addWidget(label(m["titel"] + ("  ·  ⭐ empfohlen" if m["empfohlen"] and not m["da"] else ""), 11, "text", fett=True))
        v.addWidget(label(m["wozu"], 10, "dim"))
        v.addWidget(label("  ·  ".join(x for x in (m["groesse"], m["lizenz"]) if x), 9.5, "blass"))
        h.addLayout(v, 1)
        lizenz = Knopf("Lizenz", "📜", klein=True)
        lizenz.setToolTip(m["lizenz_link"])
        lizenz.clicked.connect(lambda _=False, u=m["lizenz_link"]: self._link(u))
        h.addWidget(lizenz)
        if m["da"]:
            h.addWidget(label("ist da", 10, "dim", umbruch=False))
        elif m["ladbar"]:
            k = Knopf("Laden", "⬇", klein=True)
            k.akzent = True
            k.clicked.connect(lambda _=False, i=m["id"]: self._einzeln(i))
            self.knoepfe.append(k)
            h.addWidget(k)
        else:
            k = Knopf("Zur Seite", "🔗", klein=True)
            k.setToolTip(f"Selbst laden und hier ablegen: {m['ziel']}")
            k.clicked.connect(lambda _=False, u=m["link"]: self._link(u))
            h.addWidget(k)
        return karte

    # -- Ablauf ---------------------------------------------------------------------------
    def lauf(self, ev: dict) -> None:
        if not self.laeuft:
            self._laeuft_setzen(True)
        von = int(ev.get("von") or 1)
        self.arbeit_titel.setText(str(ev.get("titel") or "") + (f"   ({ev.get('nr')} von {von})" if von > 1 else ""))
        self.arbeit_text.setText(str(ev.get("text") or ""))
        anteil = float(ev.get("anteil", -1))
        if anteil < 0:
            self.arbeit_balken.setRange(0, 0)              # ohne Zahl: laufender Balken
        else:
            self.arbeit_balken.setRange(0, 1000)
            self.arbeit_balken.setValue(round(1000 * anteil))

    def ende(self, ev: dict) -> None:
        self._laeuft_setzen(False)
        fertig = [str(x) for x in ev.get("fertig") or []]
        zeilen = [f"✅ Fertig: {', '.join(fertig)}"] if fertig else []
        if ev.get("fehler"):
            zeilen.append(f"⚠ {ev['fehler']}\nNoch einmal klicken macht dort weiter.")
        elif ev.get("angehalten"):
            zeilen.append("⏸ Angehalten. Noch einmal klicken macht dort weiter.")
        if ev.get("neustart"):
            zeilen.append("🔄 Nach einem Neustart benutzt NemiCLI die neuen Bausteine.")
        self.hinweis("\n".join(zeilen))
        self.neustart.setVisible(bool(ev.get("neustart")))
        self.fenster.senden({"op": "einrichten"})

    def hinweis(self, text: str) -> None:
        self.meldung.setText(text)
        self.meldung.setVisible(bool(text))

    def _laeuft_setzen(self, an: bool) -> None:
        self.laeuft = an
        self.arbeit.setVisible(an)
        self.stopp.setEnabled(True)
        self.stopp.setText("Anhalten")
        self.alles.setVisible(not an and bool(self.daten.get("empfohlen")))
        for k in self.knoepfe:
            k.setEnabled(not an and not k.property("wartet"))

    def _anhalten(self) -> None:
        self.stopp.setEnabled(False)
        self.stopp.setText("hält an …")
        self.fenster.senden({"op": "einrichten_stopp"})

    def _neu_pruefen(self) -> None:
        self.hinweis("")
        self.satz.setText("Ich schaue nach …")
        self.fenster.senden({"op": "einrichten"})

    # -- Klicks mit Bestätigung -------------------------------------------------------------
    def zeilen(self, ids: list[str]) -> list[str]:
        """Was geladen wird: je Teil eine Zeile mit Größe und Lizenz."""
        schritt = {s["id"]: s for s in self.daten.get("schritte") or []}
        modell = {m["id"]: m for m in self.daten.get("modelle") or []}
        raus = []
        for i in ids:
            if i in modell:
                raus.append(f"{modell[i]['titel']}  ·  {modell[i]['groesse']}  ·  Lizenz: {modell[i]['lizenz']}")
            elif i in schritt:
                raus.append(schritt[i]["titel"] + (f"  ·  {self.daten.get('torch_groesse')}" if i == "torch" else ""))
        return raus

    def _fragen(self, titel: str, text: str, ja: str) -> bool:
        box = QMessageBox(QMessageBox.Icon.Question, titel, text, parent=self)
        knopf = box.addButton(ja, QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Abbrechen", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return box.clickedButton() is knopf

    def _los(self, ids: list[str], titel: str) -> None:
        if self.laeuft or not ids:
            return
        text = "Das wird aus den offiziellen Quellen geholt:\n\n" + "\n".join(f"•  {z}" for z in self.zeilen(ids))
        if any(m["id"] in ids for m in self.daten.get("modelle") or []):
            text += "\n\nMit „Laden“ stimmst du den Lizenzen zu. Lesen kannst du sie unten über 📜 Lizenz."
        if self._fragen(titel, text, "Laden"):
            self.hinweis("")
            self.verticalScrollBar().setValue(0)           # dort steht der Fortschritt
            self.fenster.senden({"op": "einrichten_los", "ids": ids})

    def _alles(self) -> None:
        self._los(list(self.daten.get("empfohlen") or []), "Alles Empfohlene einrichten")

    def _einzeln(self, id_: str) -> None:
        self._los([id_], "Einrichten")

    def _neustart(self) -> None:
        if self._fragen("Neu starten", "NemiCLI und die Wache starten neu. Danach kannst du hier weitermachen.", "Neu starten"):
            self.fenster.senden({"op": "einrichten_neustart"})

    def _link(self, adresse: str) -> None:
        if adresse.startswith("https://"):
            QDesktopServices.openUrl(QUrl(adresse))
