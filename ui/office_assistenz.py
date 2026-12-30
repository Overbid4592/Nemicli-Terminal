"""office_assistenz.py – 🤝 Assistenz in Nemi Office: ein Gespräch je Aufgabe.

Die Seite zeigt nur: Gespräch, Schritte und Ergebnisse kommen aus der Sitzung (wunsch → empfangen), dort läuft die
Aufgabe auch ohne Fenster weiter. Fotos der Vorschau werden erst zum Zeigen entschlüsselt, nur im Speicher.
"""
from __future__ import annotations

import base64
import datetime as _dt
import html
import re
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QImageReader, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QMenu, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from buero import ablage
from buero import assistenz as A
from buero import unterlagen as U
from buero import unterlagen_ki as UK
from design import FARBE, schrift
from fehlertext import klar
from gui_fenster import label
from office_teile import werkzeug_stil

MINI = QSize(110, 78)
SEITE, MAX_BYTES = 2_200, 2_700_000              # eingefügte Bilder: als Base64 passen sie in eine Nachricht (4 MB)
SYMBOLE = {"schreiben": "✍️", "tabelle": "📊", "malen": "🎨", "datenbank": "🗃"}
ARTEN = {".xlsx": " (Excel)", ".nemidb": " (Datenbank)", ".docx": " (Word)"}
ROLLEN = {"m": "Assistent", "n": "Assistenz"}


def rolle(geschlecht: str) -> str:
    return ROLLEN.get(geschlecht, "Assistentin")


def einladung(geschlecht: str) -> str:
    return {"m": "Gib ihm eine Aufgabe, er erledigt den Rest.", "n": "Gib eine Aufgabe ab, der Rest wird erledigt."}.get(
        geschlecht, "Gib ihr eine Aufgabe, sie erledigt den Rest.")


def wann_text(iso: str, heute: _dt.date | None = None) -> str:
    try:
        z = _dt.datetime.fromisoformat(iso)
    except ValueError:
        return ""
    tage = ((heute or _dt.date.today()) - z.date()).days
    if tage == 0:
        return f"heute, {z:%H:%M}"
    if tage == 1:
        return "gestern"
    if 1 < tage < 7:
        return ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")[z.weekday()]
    return f"{z:%d.%m.%Y}"


def zeile(a: dict) -> dict:
    """Eine Aufgabe als fertige Zeile der Startseite."""
    laeuft = a.get("status") == "laeuft"
    dateien = [*a.get("dateien", []), *(["Planer"] if a.get("planer") else [])]
    unter = (f"{a.get('wer') or ''} {a.get('macht') or 'arbeitet …'}".strip() if laeuft else
             {"angehalten": "angehalten – anklicken und weitermachen", "fehler": "hat nicht geklappt – anklicken"}.get(
                 a.get("status"), " · ".join(dateien[:4]) + (" …" if len(dateien) > 4 else "") or a.get("zuletzt") or ""))
    return {"id": a["id"], "titel": a.get("titel") or "Neue Aufgabe", "unter": unter, "laeuft": laeuft,
            "zeichen": {"laeuft": "⏳", "fertig": "✅", "angehalten": "⏸", "fehler": "⚠️"}.get(a.get("status"), "✅"),
            "wann": "läuft" if laeuft else wann_text(a.get("geaendert") or "")}


def bild_lesen(daten: bytes, seite: int) -> QImage:
    """Foto aufrecht und höchstens `seite` Pixel groß laden (leer, wenn es keins ist)."""
    puffer = QBuffer()
    puffer.setData(QByteArray(daten))
    puffer.open(QIODevice.OpenModeFlag.ReadOnly)
    leser = QImageReader(puffer)
    leser.setAutoTransform(True)
    g = leser.size()
    if g.isValid() and max(g.width(), g.height()) > seite:
        leser.setScaledSize(g.scaled(seite, seite, Qt.AspectRatioMode.KeepAspectRatio))
    return leser.read()


def als_jpeg(bild: QImage) -> bytes:
    """Eingefügtes Bild klein genug für eine Nachricht."""
    if max(bild.width(), bild.height()) > SEITE:
        bild = bild.scaled(SEITE, SEITE, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    grund = QImage(bild.size(), QImage.Format.Format_RGB32)
    grund.fill(Qt.GlobalColor.white)
    p = QPainter(grund)
    p.drawImage(0, 0, bild)
    p.end()
    for guete in (90, 75, 55, 35):
        puffer = QBuffer()
        puffer.open(QIODevice.OpenModeFlag.WriteOnly)
        grund.save(puffer, "JPEG", guete)
        if puffer.size() <= MAX_BYTES:
            break
    return bytes(puffer.data())


def gesicht(pfad: str, name: str, groesse: int) -> QPixmap:
    """Rundes Gesicht; ohne Bild der Anfangsbuchstabe."""
    faktor = 2
    n = groesse * faktor
    pm = QPixmap(n, n)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    kreis = QPainterPath()
    kreis.addEllipse(0, 0, n, n)
    p.setClipPath(kreis)
    bild = QImage(pfad) if pfad else QImage()
    if bild.isNull():
        from PySide6.QtGui import QColor
        p.fillRect(0, 0, n, n, QColor("#a855f7"))
        p.setPen(QColor("white"))
        p.setFont(schrift(groesse * 0.36 * faktor, True))
        p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, (name or "N")[:1].upper())
    else:
        b = bild.scaled(n, n, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
        p.drawImage((n - b.width()) // 2, min(0, (n - b.height()) // 4), b)
    p.end()
    pm.setDevicePixelRatio(faktor)
    return pm


def _html(text: str) -> str:
    """Antworttext mit **fett**, Überschriften, Punkten und https-Links; alles andere bleibt Text."""
    t = html.escape(text)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?m)^#{1,6}\s+(.+)$", r"<b>\1</b>", t)
    t = re.sub(r"(?m)^(\s*)[-*]\s+", r"\1• ", t)
    t = re.sub(r"\[([^\]\n]+)\]\((https://[^\s)<>]+)\)|(?<![\w/\"])(https://[^\s<>)]+[^\s<>).,;:!?])",
               lambda m: f'<a href="{m.group(2) or m.group(3)}" style="color:{FARBE["cyan"]}">{m.group(1) or m.group(3)}</a>', t)
    return t.replace("\n", "<br>")


_ANGABE = re.compile(r"^\s*(?:[-*•]\s+)?\*\*([^*\n]{2,48}?):?\*\*:?[ \t]*(\S.{0,159})$")


_FREI = re.compile(r"^\s*(?:[-*•]\s+)?\**([^*:\n]{2,48}):\**[ \t]*(\S.*)$")
_AUF, _ZU = "<kopieren>", "</kopieren>"                # Marken der KI, nie sichtbar


def abschnitte(text: str) -> list[tuple[str, object]]:
    """Antwort in Teile zerlegen: ("text", str) und zum Kopieren ("angaben", [(Name, Wert)]) oder ("block", str).
    Zum Kopieren ist, was zwischen den Marken oder ```-Zeilen steht, dazu Zeilen wie „**IBAN:** DE…“ auch ohne Marke."""
    raus: list[tuple[str, object]] = []

    def dazu(art: str, wert) -> None:
        if art == "angaben" and len(raus) > 1 and raus[-1][0] == "text" and not raus[-1][1].strip() and raus[-2][0] == art:
            raus.pop()                                 # nur Leerzeilen dazwischen: ein gemeinsamer Rahmen
        if art != "block" and raus and raus[-1][0] == art:
            raus[-1] = (art, raus[-1][1] + ("\n" + wert if art == "text" else wert))
        else:
            raus.append((art, wert))

    def angabe(m) -> tuple[str, str]:
        return m.group(1).strip(), m.group(2).replace("**", "").strip().strip("`")
    text = UK.ohne_aufrufreste(text)
    text = re.sub(r"(?:(?<![ \t])[ \t]++)?(?:\n[ \t]*+)?(</?kopieren>)[ \t]*\n?", lambda m: f"\n{m.group(1).lower()}\n", text,
                  flags=re.IGNORECASE)
    zeilen, i = text.split("\n"), 0
    while i < len(zeilen):
        z = zeilen[i]
        schluss = "```" if z.startswith("```") else _ZU if z == _AUF else None
        ende = next((j for j in range(i + 1, len(zeilen)) if zeilen[j].strip() == schluss), None) if schluss else None
        m = _ANGABE.match(z)
        if ende is not None:
            innen = [x for x in zeilen[i + 1:ende] if x.strip()]
            treffer = [_FREI.match(x) for x in innen]
            if schluss == _ZU and innen and all(treffer):
                dazu("angaben", [angabe(t) for t in treffer])
            elif innen:
                dazu("block", "\n".join(zeilen[i + 1:ende]).strip("\n").replace("**", ""))
            i = ende
        elif z in (_AUF, _ZU):
            pass
        elif m and ":" in z[:m.start(2)]:
            dazu("angaben", [angabe(m)])
        else:
            dazu("text", z)
        i += 1
    return [(a, w.strip("\n") if a == "text" else w) for a, w in raus if a != "text" or w.strip()]


def _knopf(text: str, fn, haupt: bool = False) -> QPushButton:
    k = QPushButton(text)
    k.setFont(schrift(10.5, True))
    k.setCursor(Qt.CursorShape.PointingHandCursor)
    grund, farbe = (FARBE["lila"], FARBE["grund"]) if haupt else (FARBE["flaeche_hoch"], FARBE["text"])
    k.setStyleSheet(f"QPushButton {{ background: {grund}; color: {farbe}; border: 1px solid {FARBE['lila']};"
                    f" border-radius: 11px; padding: 7px 15px; }}"
                    f"QPushButton:hover {{ border-color: {FARBE['cyan']}; }}"
                    f"QPushButton:disabled {{ color: {FARBE['blass']}; border-color: {FARBE['rand']}; }}")
    k.clicked.connect(lambda _=False: fn())
    return k


def _karte(grund: str = "flaeche", rand: str = "rand", rund: int = 15) -> QFrame:
    w = QFrame()
    w.setObjectName("karte")
    w.setStyleSheet(f"QFrame#karte {{ background: {FARBE[grund]}; border: 1px solid {FARBE[rand]};"
                    f" border-radius: {rund}px; }}")
    return w


def _weg(lay, ab: int = 0) -> None:
    """Alles ab Position `ab` aus dem Layout nehmen."""
    while lay.count() > ab:
        it = lay.takeAt(ab)
        if (w := it.widget()) is not None:
            w.hide()
            w.deleteLater()
        elif it.layout() is not None:
            _weg(it.layout())


class _Eingabe(QPlainTextEdit):
    """Enter schickt ab, Umschalt+Enter macht eine neue Zeile; eingefügte Bilder und Dateien gehen an die Seite."""
    abgeschickt = Signal()
    material = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(False)
        self.setFont(schrift(12))
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet(f"QPlainTextEdit {{ background: transparent; color: {FARBE['text']}; }}")
        self.textChanged.connect(self._hoehe)
        self._hoehe()

    def _hoehe(self) -> None:
        zeilen = min(6, max(1, int(self.document().size().height())))
        self.setFixedHeight(zeilen * self.fontMetrics().lineSpacing() + 14)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.abgeschickt.emit()
            return
        super().keyPressEvent(e)

    def insertFromMimeData(self, quelle):
        if quelle.hasUrls() and any(u.isLocalFile() for u in quelle.urls()) or (quelle.hasImage() and not quelle.hasText()):
            self.material.emit(quelle)
        else:
            super().insertFromMimeData(quelle)


class AssistenzSeite(QWidget):
    titel_geaendert = Signal(str)
    gespeichert = Signal(str)
    wunsch = Signal(object)
    oeffnen = Signal(str)                     # Ergebnis zeigen: Dateipfad oder „planer“
    gewaehlt = Signal(str)                    # Verlauf: diese Aufgabe zeigen, "" = neue

    app = "assistenz"
    _marken = 0

    def __init__(self, ordner: str = "", person: dict | None = None, aufgabe: str = "", parent=None):
        super().__init__(parent)
        self.ordner = ordner
        self.pfad: str | None = None
        self.vereinfacht = None
        self._veraendert = False
        AssistenzSeite._marken += 1
        self.marke = f"neu-{AssistenzSeite._marken}"           # bis die Sitzung der Aufgabe eine Nummer gibt
        self.nr = aufgabe
        self.a: dict = {}
        self.macht = ""
        self.aufgaben: list[dict] = []
        self.verbunden = True
        self.wartet = False                                    # erste Nachricht ist unterwegs, noch ohne Nummer
        self.material: list = []                               # Dateipfade und eingefügte Bilder (bytes)
        self._gezeigt: list[str] = []                          # Schlüssel der gezeigten Einträge
        self._erlauben: dict | None = None
        self._fach: U.Fach | None = None
        self._zurueck: tuple | None = None                     # (Text, Material), bis die Nachricht angekommen ist
        self._spaeter: list[str] = []                          # weitere eingefügte Bilder, je eine Nachricht
        self._hinweis: tuple[str, bool] | None = None
        self.setObjectName("assistenz")
        self.setAcceptDrops(True)
        self.setStyleSheet(f"QWidget#assistenz {{ background: {FARBE['grund']}; }}")
        self._bauen()
        self.person_setzen(person or {})
        self._zeichnen()
        self._knopf_neu()
        if aufgabe:
            QTimer.singleShot(0, self, lambda: self._senden("oeffnen"))

    # -- Aufbau ----------------------------------------------------------------------------
    def _bauen(self) -> None:
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 16, 28, 20)
        v.setSpacing(12)
        kopf = QHBoxLayout()
        kopf.setSpacing(13)
        self.bild = QLabel()
        self.bild.setFixedSize(48, 48)
        kopf.addWidget(self.bild)
        namen = QVBoxLayout()
        namen.setSpacing(0)
        self.l_name = label("", 16, "text", fett=True, umbruch=False)
        self.l_rolle = label("", 10.5, "dim", umbruch=False)
        namen.addWidget(self.l_name)
        namen.addWidget(self.l_rolle)
        kopf.addLayout(namen)
        kopf.addStretch(1)
        self.k_sichern = _knopf("💾 Sichern", self._sichern_menue)
        self.k_sichern.setToolTip("Dieses Gespräch als PDF oder MD speichern")
        kopf.addWidget(self.k_sichern)
        v.addLayout(kopf)
        mitte = QHBoxLayout()
        mitte.setSpacing(14)
        v.addLayout(mitte, 1)

        links = _karte()                                       # 🕘 Verlauf: alle Gespräche mit ihr
        links.setFixedWidth(250)
        vl = QVBoxLayout(links)
        vl.setContentsMargins(12, 14, 12, 12)
        vl.setSpacing(9)
        vl.addWidget(_knopf("＋ Neue Aufgabe", lambda: self.gewaehlt.emit("")))
        vl.addWidget(label("🕘 Verlauf", 11, "dim", fett=True))
        self.l_verlauf = QListWidget()
        self.l_verlauf.setFrameShape(QFrame.Shape.NoFrame)
        self.l_verlauf.setFont(schrift(10.5))
        self.l_verlauf.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.l_verlauf.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.l_verlauf.setStyleSheet(f"QListWidget {{ background: transparent; color: {FARBE['text']}; }}"
                                     f"QListWidget::item {{ padding: 8px 6px; border-radius: 9px; }}"
                                     f"QListWidget::item:hover {{ background: {FARBE['flaeche_hell']}; }}"
                                     f"QListWidget::item:selected {{ background: {FARBE['flaeche_hoch']};"
                                     f" color: {FARBE['text']}; }}")
        self.l_verlauf.itemClicked.connect(lambda it: self.gewaehlt.emit(it.data(Qt.ItemDataRole.UserRole)))
        vl.addWidget(self.l_verlauf, 1)
        mitte.addWidget(links)

        feld = _karte()
        lv = QVBoxLayout(feld)
        lv.setContentsMargins(20, 16, 20, 18)
        lv.setSpacing(10)
        self.rolle = QScrollArea()
        self.rolle.setWidgetResizable(True)
        self.rolle.setFrameShape(QFrame.Shape.NoFrame)
        self.rolle.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rolle.setStyleSheet("QScrollArea, QWidget#rollinhalt { background: transparent; }")
        inhalt = QWidget()
        inhalt.setObjectName("rollinhalt")
        self.verlauf = QVBoxLayout(inhalt)
        self.verlauf.setContentsMargins(0, 0, 6, 0)
        self.verlauf.setSpacing(12)
        self.verlauf.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.rolle.setWidget(inhalt)
        lv.addWidget(self.rolle, 1)

        zeile_ = _karte("grund", "lila", 14)
        zv = QVBoxLayout(zeile_)
        zv.setContentsMargins(10, 7, 8, 7)
        self.leiste = QHBoxLayout()                            # was gleich mitgeht
        self.leiste.setAlignment(Qt.AlignmentFlag.AlignLeft)
        zv.addLayout(self.leiste)
        zh = QHBoxLayout()
        self.k_datei = QPushButton("📎")
        self.k_datei.setFont(schrift(14))
        self.k_datei.setToolTip("Fotos, Dateien oder einen Ordner mitgeben")
        self.k_datei.setCursor(Qt.CursorShape.PointingHandCursor)
        self.k_datei.setStyleSheet(f"QPushButton {{ background: transparent; border: none; color: {FARBE['text']};"
                                   f" padding: 4px 8px; border-radius: 8px; }}"
                                   f"QPushButton:hover {{ background: {FARBE['flaeche_hoch']}; }}")
        self.k_datei.clicked.connect(self._waehlen)
        self.eingabe = _Eingabe()
        self.eingabe.abgeschickt.connect(self.abschicken)
        self.eingabe.material.connect(self._material_dazu)
        self.eingabe.textChanged.connect(self._knopf_neu)
        self.k_senden = _knopf("Senden", self._senden_oder_stopp, haupt=True)
        zh.addWidget(self.k_datei)
        zh.addWidget(self.eingabe, 1)
        zh.addWidget(self.k_senden)
        zv.addLayout(zh)
        lv.addWidget(zeile_)
        mitte.addWidget(feld, 1)

    # -- Verlauf aller Gespräche -------------------------------------------------------------
    def aufgaben_setzen(self, aufgaben: list[dict]) -> None:
        self.aufgaben = aufgaben
        self.l_verlauf.clear()
        for z in map(zeile, aufgaben):
            it = QListWidgetItem(f"{z['zeichen']}  {z['titel']}\n      {z['wann']}")
            it.setData(Qt.ItemDataRole.UserRole, z["id"])
            it.setToolTip(z["titel"])
            self.l_verlauf.addItem(it)
            if z["id"] == self.nr:
                self.l_verlauf.setCurrentItem(it)

    def zeigen(self, nr: str) -> None:
        """In diesem Reiter zu einem anderen Gespräch wechseln; was in der Eingabe steht, bleibt."""
        AssistenzSeite._marken += 1
        self.marke = f"neu-{AssistenzSeite._marken}"
        self.nr, self.a, self.macht = nr, {}, ""
        self._erlauben = self._hinweis = self._zurueck = None
        self._spaeter = []
        self._zeichnen()
        self._knopf_neu()
        self.aufgaben_setzen(self.aufgaben)
        self.titel_geaendert.emit(self.name())
        if nr:
            self._senden("oeffnen")
        self.eingabe.setFocus()

    # -- Sichern ---------------------------------------------------------------------------
    def _sichern_menue(self) -> None:
        m = QMenu(self)
        m.setStyleSheet(werkzeug_stil())
        m.addAction("📄 PDF zum Nachlesen", lambda: self.sichern("pdf"))
        m.addAction("🔎 MD zur Fehlersuche, private Angaben verdeckt", lambda: self.sichern("md-verdeckt"))
        m.addAction("🔎 MD zur Fehlersuche, alles lesbar", lambda: self.sichern("md"))
        m.exec(self.k_sichern.mapToGlobal(self.k_sichern.rect().bottomLeft()))

    def sichern(self, art: str, pfad: str = "") -> None:
        """Gespräch als Datei speichern; gelesen wird es frisch aus der Ablage (dort stehen auch die Aufrufe)."""
        from buero import assistenz_export as AE
        end = ".pdf" if art == "pdf" else ".md"
        try:
            ab = A.Ablage()
            a = ab.laden(self.nr)
            if not pfad:
                stamm = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", a["titel"] or "Aufgabe").strip(" .") or "Aufgabe"
                vorschlag = ablage.neuer_pfad(self.ordner or str(Path.home()), f"Gespräch {stamm}", end)
                pfad, _ = QFileDialog.getSaveFileName(self, "Gespräch sichern", str(vorschlag), f"{end[1:].upper()} (*{end})")
                if not pfad:
                    return
            if art == "pdf":
                from PySide6.QtGui import QTextDocument
                from office_schreiben import pdf_schreiben
                doc = QTextDocument()
                doc.setDefaultFont(schrift(11))
                doc.setHtml(AE.als_html(a))
                pdf_schreiben(doc, pfad)
            else:
                import atomar
                from version import VERSION
                text = AE.als_markdown(a, VERSION)
                atomar.text_schreiben(pfad, AE.verdecken(text, U.privates(ab.akte())) if art == "md-verdeckt" else text)
            self._hinweis = (f"💾 Gesichert als „{Path(pfad).name}“. Die Datei ist nicht verschlüsselt.", False)
        except (OSError, U.Unlesbar) as e:
            self._hinweis = (f"Das ließ sich nicht sichern: {klar(e)}", False)
        self._zeichnen()
        self._nach_unten()

    def person_setzen(self, person: dict) -> None:
        self.person = person
        name, g = str(person.get("name") or "Nemi"), str(person.get("geschlecht") or "")
        self.l_name.setText(name)
        self.l_rolle.setText(f"dein {rolle(g)}" if g == "m" else f"deine {rolle(g)}")
        self.bild.setPixmap(gesicht(str(person.get("bild") or ""), name, 48))
        wen = {"m": "ihm", "n": "hier"}.get(g, "ihr")
        self.eingabe.setPlaceholderText(f"Schreib {wen} oder schieb etwas hier rein …")

    # -- Verlauf ---------------------------------------------------------------------------
    def _zeichnen(self) -> None:
        """Nur ab dem ersten geänderten Eintrag neu aufbauen."""
        g = str(self.person.get("geschlecht") or "")
        teile: list[tuple[str, object]] = []
        if not self.nr and not self.wartet:
            teile.append(("start", lambda: self._blase({"von": "ki", "text": "Hallo! 💜 Was soll ich für dich machen? "
                                                        "Schreib es einfach hin oder schieb Fotos und Dateien hier rein."})))
        eintraege = self.a.get("gespraech") or []
        for i, e in enumerate(eintraege):
            if e["von"] == "schritte":
                offen = self.a.get("status") == "laeuft" and i == len(eintraege) - 1
                teile.append((f"{e}{offen}", lambda e=e, offen=offen: self._schritte(e["schritte"], offen, g)))
            else:
                teile.append((str(e), lambda e=e: self._blase(e)))
        if self._laeuft():
            teile.append((f"macht {self.macht}", lambda: self._zeile(f"⏳ {self.a.get('wer') or self.person.get('name') or ''} "
                                                                    f"{self.macht or 'arbeitet …'}")))
        elif self._erlauben:
            teile.append((str(self._erlauben), self._erlaubnis))
        elif self.a.get("status") in ("angehalten", "fehler"):
            text = self.a.get("fehler") or "Angehalten. Alles bis hierher ist gespeichert."
            teile.append((f"weiter {text}", lambda: self._karte_mit(text, ("Weitermachen", lambda: self._senden("weiter")))))
        if self._hinweis:
            text, neu = self._hinweis
            knopf = [("Neu anfangen (das Alte bleibt liegen)", lambda: self._senden("neu_anfangen"))] if neu else []
            teile.append((f"hinweis {text}", lambda: self._karte_mit(text, *knopf)))
        gleich = 0
        while gleich < min(len(teile), len(self._gezeigt)) and teile[gleich][0] == self._gezeigt[gleich]:
            gleich += 1
        if gleich == len(teile) == len(self._gezeigt):
            return
        leiste = self.rolle.verticalScrollBar()
        unten = leiste.value() >= leiste.maximum() - 60
        _weg(self.verlauf, gleich)
        for _k, bauen in teile[gleich:]:
            self.verlauf.addWidget(bauen())
        self._gezeigt = [k for k, _b in teile]
        if unten:
            self._nach_unten()

    def _laeuft(self) -> bool:
        return self.wartet or self.a.get("status") == "laeuft"

    def _blase(self, e: dict) -> QWidget:
        ich, text = e["von"] == "du", e.get("text") or ""
        reihe = QWidget()
        h = QHBoxLayout(reihe)
        h.setContentsMargins(0, 0, 0, 0)
        b = _karte("blase_a" if ich else "flaeche_hell")
        v = QVBoxLayout(b)
        v.setContentsMargins(15, 10, 15, 11)
        if e.get("anhaenge"):
            minis = QHBoxLayout()
            for name in e["anhaenge"][:4]:
                minis.addWidget(self._mini(name))
            if len(e["anhaenge"]) > 4:
                minis.addWidget(label(f"+ {len(e['anhaenge']) - 4}", 13, "text", fett=True))
            minis.addStretch(1)
            v.addLayout(minis)
        kurz = len(text) < 46 and "\n" not in text
        teile = abschnitte(text) if not ich else [("text", text)] if text else []
        kurz = kurz and all(art == "text" for art, _w in teile)
        for art, wert in teile:
            if art != "text":
                v.addWidget(self._zum_kopieren(wert if art == "angaben" else [("", wert)]))
                continue
            lb = label("", 12, umbruch=not kurz)
            lb.setTextFormat(Qt.TextFormat.RichText)
            lb.setText(html.escape(wert).replace("\n", "<br>") if ich else _html(wert))
            lb.setOpenExternalLinks(True)
            lb.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
            v.addWidget(lb)
        if e.get("hinweis"):
            v.addWidget(label("⚠ " + e["hinweis"], 10.5, "warn"))
        if e.get("dateien"):
            v.addLayout(self._ergebnisse(e["dateien"]))
        seite = Qt.AlignmentFlag.AlignRight if ich else Qt.AlignmentFlag.AlignLeft
        if ich and not kurz:
            h.addStretch(1)
        h.addWidget(b, 0 if kurz else 2, seite if kurz else Qt.AlignmentFlag(0))
        if not ich and not kurz:
            h.addStretch(1)
        return reihe

    def _zum_kopieren(self, angaben: list[tuple[str, str]]) -> QWidget:
        """Ein Rahmen um alle Angaben, rechts daneben ein Knopf: er kopiert genau den Inhalt des Rahmens."""
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 4, 0, 4)
        h.setSpacing(12)
        rahmen = _karte("grund", "lila", 12)
        v = QVBoxLayout(rahmen)
        v.setContentsMargins(15, 11, 15, 12)
        v.setSpacing(5)
        for name, wert in angaben:
            lb = label("", 12.5)
            lb.setTextFormat(Qt.TextFormat.RichText)
            inhalt = html.escape(wert).replace("\n", "<br>")
            lb.setText(f'<span style="color:{FARBE["cyan"]}">{html.escape(name)}:</span> <b>{inhalt}</b>' if name else inhalt)
            lb.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            v.addWidget(lb)
        alles = "\n".join(f"{n}: {x}" if n else x for n, x in angaben) if len(angaben) > 1 else angaben[0][1]
        knopf = _knopf("📋 Kopieren", lambda: None)
        knopf.setMinimumWidth(130)
        knopf.setToolTip("Nur den Inhalt des Rahmens kopieren")
        knopf.clicked.connect(lambda _=False: self._kopieren(alles, knopf))
        h.addWidget(rahmen, 1)
        h.addWidget(knopf, 0, Qt.AlignmentFlag.AlignBottom)
        return w

    @staticmethod
    def _kopieren(wert: str, knopf: QPushButton) -> None:
        QApplication.clipboard().setText(wert)
        knopf.setText("✓ Kopiert")
        QTimer.singleShot(1_400, knopf, lambda: knopf.setText("📋 Kopieren"))

    def _ergebnisse(self, dateien: list[str]) -> QVBoxLayout:
        """Knöpfe zum Öffnen, höchstens drei nebeneinander."""
        v = QVBoxLayout()
        v.setContentsMargins(0, 4, 0, 0)
        for i in range(0, len(dateien), 3):
            h = QHBoxLayout()
            for ziel in dateien[i:i + 3]:
                p = Path(ziel)
                text = "📅 Planer" if ziel == "planer" else f"{SYMBOLE.get(ablage.app_fuer(p) or '', '📄')} {p.stem}{ARTEN.get(p.suffix.lower(), '')}"
                k = _knopf(text if len(text) < 38 else text[:36] + " …", lambda z=ziel: self.oeffnen.emit(z))
                k.setToolTip("" if ziel == "planer" else p.name)
                h.addWidget(k)
            h.addStretch(1)
            v.addLayout(h)
        return v

    def _schritte(self, schritte: list[dict], offen: bool, g: str) -> QWidget:
        k = _karte("grund")
        v = QVBoxLayout(k)
        v.setContentsMargins(17, 12, 17, 13)
        v.setSpacing(5)
        wer = {"m": "er", "n": "die Assistenz"}.get(g, "sie")
        v.addWidget(label(f"Was {wer} gerade macht" if offen else f"Was {wer} gemacht hat", 10.5, "dim", fett=True))
        for s in schritte:
            h = QHBoxLayout()
            h.setSpacing(9)
            h.addWidget(label("✓", 11.5, "ok", fett=True, umbruch=False), 0, Qt.AlignmentFlag.AlignTop)
            h.addWidget(label(s["text"], 11.5), 1)
            v.addLayout(h)
        return k

    def _zeile(self, text: str) -> QWidget:
        return label(text, 11, "cyan")

    def _karte_mit(self, text: str, *knoepfe) -> QWidget:
        k = _karte("flaeche_hell", "lila")
        v = QVBoxLayout(k)
        v.setContentsMargins(17, 13, 17, 13)
        v.addWidget(label(text, 11.5))
        h = QHBoxLayout()
        for i, (t, fn) in enumerate(knoepfe):
            h.addWidget(_knopf(t, fn, haupt=i == 0))
        h.addStretch(1)
        v.addLayout(h)
        return k

    def _erlaubnis(self) -> QWidget:
        e = self._erlauben

        def ja() -> None:
            self._erlauben = None
            self._senden("erlauben", anbieter=e["anbieter"])

        def nein() -> None:
            self._erlauben = None
            self._zeichnen()
        return self._karte_mit(f"Zum Lesen schicke ich deine Fotos an {e['name']}, dort läuft das Modell. Hier auf dem PC "
                               "bleiben sie verschlüsselt. Ist das in Ordnung? Ich frage nur dieses eine Mal.",
                               ("Ja, ist ok", ja), ("Lieber nicht", nein))

    def _mini(self, name: str) -> QWidget:
        lb = QLabel()
        lb.setFixedSize(MINI)
        lb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lb.setToolTip(name)
        lb.setFont(schrift(9))
        lb.setWordWrap(True)
        lb.setStyleSheet(f"QLabel {{ background: {FARBE['flaeche_hoch']}; color: {FARBE['dim']}; border-radius: 9px; }}")
        lb.setText(f"{'📁' if name in (self.a.get('ordner') or []) else '📄'}\n{name if len(name) < 16 else name[:14] + ' …'}")
        x = next((x for x in self.a.get("anhaenge") or [] if x["name"] == name), None)
        if x is not None and x["art"] == "bild":
            try:
                if self._fach is None:
                    self._fach = U.Fach(A.standard_ordner())
                    self._fach.oeffnen()
                bild = bild_lesen(self._fach.bild(x["nr"]), 260)
                if not bild.isNull():
                    lb.setPixmap(QPixmap.fromImage(bild).scaled(MINI, Qt.AspectRatioMode.KeepAspectRatio,
                                                                Qt.TransformationMode.SmoothTransformation))
            except (U.Unlesbar, OSError):
                self._fach = None
        return lb

    def _nach_unten(self) -> None:
        leiste = self.rolle.verticalScrollBar()
        for ms in (0, 60):                       # erst nach dem Umbruch steht die Höhe fest
            QTimer.singleShot(ms, leiste, lambda: leiste.setValue(leiste.maximum()))

    # -- Mitgeben --------------------------------------------------------------------------
    def _waehlen(self) -> None:
        m = QMenu(self)
        m.setStyleSheet(werkzeug_stil())
        m.addAction("📄 Fotos und Dateien", self._dateien_waehlen)
        m.addAction("📁 Ganzer Ordner", self._ordner_waehlen)
        m.exec(self.k_datei.mapToGlobal(self.k_datei.rect().topLeft()))

    def _ordner_waehlen(self) -> None:
        if pfad := QFileDialog.getExistingDirectory(self, "Ordner mitgeben", str(Path.home())):
            self.dazu([pfad])

    def _dateien_waehlen(self) -> None:
        pfade, _ = QFileDialog.getOpenFileNames(self, "Mitgeben", str(Path.home()), "Alle Dateien (*)")
        self.dazu(pfade)

    def _material_dazu(self, quelle) -> None:
        urls = [u.toLocalFile() for u in quelle.urls() if u.isLocalFile() and not u.host()]
        if urls:
            self.dazu(urls)
        elif quelle.hasImage():
            bild = QImage(quelle.imageData())
            if not bild.isNull():
                self.dazu([als_jpeg(bild)])

    def dazu(self, neu: list) -> None:
        for x in neu:
            if x not in self.material and len(self.material) < 50:
                self.material.append(x)
        self._leiste_neu()
        self.eingabe.setFocus()

    def _leiste_neu(self) -> None:
        _weg(self.leiste)
        for x in self.material[:6]:
            name = "Bild" if isinstance(x, bytes) else ("📁 " if Path(x).is_dir() else "") + (Path(x).name or x)
            k = _knopf(f"{name if len(name) < 24 else name[:22] + ' …'}  ✕", lambda x=x: self._nicht_mit(x))
            k.setToolTip("Doch nicht mitgeben")
            self.leiste.addWidget(k)
        if len(self.material) > 6:
            self.leiste.addWidget(label(f"+ {len(self.material) - 6}", 12, "text", fett=True))
        self._knopf_neu()

    def _nicht_mit(self, x) -> None:
        if x in self.material:
            self.material.remove(x)
        self._leiste_neu()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() or e.mimeData().hasImage():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self._material_dazu(e.mimeData())
        e.acceptProposedAction()

    # -- Mit der Sitzung reden ---------------------------------------------------------------
    def _senden(self, art: str, **felder) -> None:
        self.wunsch.emit({"op": "assistenz", "art": art, "aufgabe": self.nr, "marke": self.marke, **felder})

    def _knopf_neu(self) -> None:
        etwas = bool(self.material or self.eingabe.toPlainText().strip())
        self.k_senden.setText("Senden" if etwas or not self._laeuft() else "⏹ Stopp")
        self.k_senden.setEnabled(not self.wartet)
        self.k_sichern.setEnabled(bool(self.nr))

    def _senden_oder_stopp(self) -> None:
        if self._laeuft() and not (self.material or self.eingabe.toPlainText().strip()):
            self._senden("stopp")
        else:
            self.abschicken()

    def abschicken(self) -> None:
        text = self.eingabe.toPlainText().strip()
        if self.wartet or not (text or self.material):
            return
        dateien = [x for x in self.material if isinstance(x, str)]
        bilder = [base64.b64encode(x).decode("ascii") for x in self.material if isinstance(x, bytes)]
        self._zurueck, self._hinweis = (text, self.material), None
        self._erlauben = None
        self.wartet = True
        self._spaeter += bilder[1:]              # ein Bild je Nachricht: jede bleibt unter der Grenze der Leitung
        self.material = []
        self.eingabe.clear()
        self._leiste_neu()
        self._zeichnen()
        self._nach_unten()
        self._senden("senden", text=text, dateien=dateien, bilder=bilder[:1])

    def empfangen(self, ev: dict) -> None:
        art = ev.get("art")
        if art == "getrennt":
            self.verbunden = False
            self._nicht_gesendet("Die Verbindung zu NemiCLI fehlt gerade. Schließ Nemi Office und öffne es neu, dann geht es "
                                 "hier weiter.")
            return
        nr = (ev.get("aufgabe") or {}).get("id") if art == "aufgabe" else ev.get("aufgabe")
        meins = bool(nr and nr == self.nr) or (not self.nr and ev.get("marke") == self.marke)
        if not meins:
            return
        if art == "aufgabe":
            alt = self.a.get("titel")
            self.nr, self.a, self.macht = nr, ev["aufgabe"], str(ev.get("macht") or "")
            if ev.get("marke") == self.marke:
                self.wartet = False
                self._zurueck = None
                if self._spaeter:
                    self.wartet = True
                    self._senden("senden", text="", dateien=[], bilder=[self._spaeter.pop(0)])
            if self.a["status"] == "laeuft":
                self._erlauben = None
            if self.a["titel"] and self.a["titel"] != alt:
                self.titel_geaendert.emit(self.name())
        elif art == "erlauben":
            self._erlauben = ev
        elif art == "hinweis":
            self._nicht_gesendet(str(ev.get("text") or ""), bool(ev.get("neu_anfangen")))
        self._knopf_neu()
        self._zeichnen()

    def _nicht_gesendet(self, text: str, neu_anfangen: bool = False) -> None:
        """Hinweis zeigen; was nicht ankam, steht wieder in der Eingabe."""
        self.wartet, self._spaeter = False, []
        alt, self._zurueck = self._zurueck, None
        self._hinweis = (text, neu_anfangen)
        if alt:
            if not self.eingabe.toPlainText():
                self.eingabe.setPlainText(alt[0])
            self.material = alt[1] + self.material
            self._leiste_neu()
        self._zeichnen()
        self._nach_unten()
        self._knopf_neu()

    # -- Schnittstelle der Seiten --------------------------------------------------------------
    def name(self) -> str:
        t = self.a.get("titel") or rolle(str(self.person.get("geschlecht") or ""))
        return t if len(t) <= 28 else t[:26] + " …"

    def ungespeichert(self) -> bool:
        return False

    def speichern(self, *_a, **_k) -> bool:
        return True

    def schliessen_ok(self) -> bool:
        return True

    def beenden(self) -> None:
        self._fach = None

    def kontext(self) -> dict | None:
        return None
