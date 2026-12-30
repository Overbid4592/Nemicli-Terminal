"""office_fenster.py – 🗂 Nemi Office (/office): Startseite mit App-Kacheln, Reiter für offene Dokumente und die
OfficeAI-Kugel unten rechts, die selbst im geöffneten Dokument arbeitet (office_kugel.py, office_agent.py). Eigener Prozess an der laufenden Sitzung (Leitung wie gui_fenster); Schreiben und Tabelle laufen auch
ohne Verbindung, nur Nemi braucht die Sitzung.

Dokumente liegen standardmäßig in Profile/<Persönlichkeit>/Office/; geöffnet wird nur, was der Nutzer selbst wählt
(Dialog, Ziehen, Liste „zuletzt benutzt“).
"""
from __future__ import annotations

import datetime as _dt
import os
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QIcon, QImageReader, QKeySequence, QPainter, QPainterPath,
                           QPen, QPixmap, QShortcut)
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QMenu,
                               QStackedWidget, QStyle, QStyledItemDelegate, QTabBar, QVBoxLayout, QWidget)

from fehlertext import klar
from buero import ablage
from design import FARBE, farbe, schrift
from gui_fenster import Logo, _dunkler_rahmen, app_vorbereiten, label
from office_agent import Ausfuehrer, Geistzeiger
import office_assistenz as AS
from office_datenbank import DatenbankSeite
from office_kugel import OfficeAI
from office_malen import MalSeite, mal_icon
from office_planer import PlanerSeite
from office_schreiben import SchreibSeite
from office_tabelle import TabellenSeite
from office_teile import APP_FARBEN, AppKachel, FlussLayout, ja_nein, werkzeug_stil, Werkzeugknopf
import office_aussehen as OA
import office_datenbank as DB
import office_sicherung as SI

ROLLE_EINTRAG = Qt.ItemDataRole.UserRole
SYMBOL = {"schreiben": "✍️ ", "tabelle": "📊 ", "malen": "", "datenbank": "🗃 ", "planer": "📅 ",
          "assistenz": "🤝 "}
SEITEN = {"schreiben": SchreibSeite, "tabelle": TabellenSeite, "malen": MalSeite, "datenbank": DatenbankSeite}
ERINNERUNG_TAKT_S = 30                 # so oft schaut das Fenster nach fälligen Erinnerungen des Planers
_MINIATUREN: dict[str, tuple[float, QPixmap]] = {}              # Vorschaubilder der Liste „zuletzt“


def miniatur(pfad: str, groesse: QSize) -> QPixmap | None:
    """Verkleinertes Bild für die Karte (gelesen nur in Kartengröße, je Dateistand einmal)."""
    try:
        stand = Path(pfad).stat().st_mtime
    except OSError:
        return None
    alt = _MINIATUREN.get(pfad)
    if alt is not None and alt[0] == stand:
        return alt[1]
    leser = QImageReader(pfad)
    leser.setAutoTransform(True)
    g = leser.size()
    if g.isValid() and g.width() > 0 and g.height() > 0:
        leser.setScaledSize(g.scaled(groesse, Qt.AspectRatioMode.KeepAspectRatio))
    bild = leser.read()
    pm = None if bild.isNull() else QPixmap.fromImage(bild)
    _MINIATUREN[pfad] = (stand, pm)
    return pm


def standard_ordner() -> str:
    try:
        import profilordner
        return str(profilordner.ordner("Office"))
    except Exception:
        return str(Path.home() / "Documents")


# ---------------------------------------------------------------------------
# Zuletzt benutzt: Karten mit Mini-Seite
# ---------------------------------------------------------------------------

class _KartenMaler(QStyledItemDelegate):
    BREITE, HOEHE = 172, 236

    def sizeHint(self, *_):
        return QSize(self.BREITE, self.HOEHE)

    def paint(self, p: QPainter, opt, index):
        e = index.data(ROLLE_EINTRAG) or {}
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(opt.rect).adjusted(6, 6, -6, -6)
        hover = bool(opt.state & QStyle.StateFlag.State_MouseOver)
        gewaehlt = bool(opt.state & QStyle.StateFlag.State_Selected)
        if hover or gewaehlt:
            karte = QPainterPath()
            karte.addRoundedRect(r, 14, 14)
            p.fillPath(karte, farbe("flaeche_hell" if hover else "flaeche"))
        # Mini-Seite
        seite = QRectF(r.left() + 22, r.top() + 10, r.width() - 44, 150)
        pfad = QPainterPath()
        pfad.addRoundedRect(seite, 6, 6)
        p.fillPath(pfad, QColor("#fdfdfb"))
        vorschau = e.get("vorschau")
        bild = miniatur(e["pfad"], seite.size().toSize()) if e.get("app") == "malen" and e.get("pfad") else None
        if bild is not None:
            ziel = QRectF(0, 0, bild.width(), bild.height())
            ziel.moveCenter(seite.center())
            p.save()
            p.setClipPath(pfad)
            p.drawPixmap(ziel, bild, QRectF(bild.rect()))
            p.restore()
            vorschau = None
        p.setPen(QColor("#6b6b78"))
        f = QFont(schrift(5.2))
        p.setFont(f)
        if isinstance(vorschau, list) and vorschau:
            zeilen = vorschau[:8]
            spalten = max(len(z) for z in zeilen) or 1
            zb, zh = (seite.width() - 12) / spalten, 14
            p.setPen(QPen(QColor("#d6d6de"), 0.6))
            for i in range(len(zeilen) + 1):
                y = seite.top() + 8 + i * zh
                p.drawLine(int(seite.left() + 6), int(y), int(seite.right() - 6), int(y))
            for j in range(spalten + 1):
                x = seite.left() + 6 + j * zb
                p.drawLine(int(x), int(seite.top() + 8), int(x), int(seite.top() + 8 + len(zeilen) * zh))
            p.setPen(QColor("#4a4a55"))
            for i, z in enumerate(zeilen):
                for j, c in enumerate(z):
                    p.drawText(QRectF(seite.left() + 8 + j * zb, seite.top() + 8 + i * zh, zb - 4, zh),
                               Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, str(c))
        elif bild is not None:
            pass
        elif isinstance(vorschau, str) and vorschau.strip():
            p.drawText(seite.adjusted(9, 9, -9, -9), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop |
                       Qt.TextFlag.TextWordWrap, vorschau[:420])
        else:
            p.setPen(QPen(QColor("#d6d6de"), 2))
            for i in range(7):
                y = seite.top() + 22 + i * 15
                p.drawLine(int(seite.left() + 14), int(y), int(seite.right() - 14 - (30 if i % 3 == 2 else 0)), int(y))
        # Abzeichen mit Endung
        app = e.get("app") or "schreiben"
        endung = Path(e.get("pfad") or "").suffix.lower().lstrip(".") or "?"
        endung = {"nemidb": "DB"}.get(endung, endung)
        von, _ = APP_FARBEN.get(app, APP_FARBEN["schreiben"])
        abz = QRectF(seite.left() - 6, seite.bottom() - 24, 46, 20)
        ap = QPainterPath()
        ap.addRoundedRect(abz, 6, 6)
        p.fillPath(ap, QColor(von))
        p.setPen(QColor("#ffffff"))
        p.setFont(schrift(7.5, True))
        p.drawText(abz, Qt.AlignmentFlag.AlignCenter, endung.upper()[:5])
        # Name und Datum
        p.setPen(farbe("text"))
        p.setFont(schrift(9.5, True))
        name = Path(e.get("pfad") or "").stem
        fm = p.fontMetrics()
        p.drawText(QRectF(r.left() + 8, seite.bottom() + 10, r.width() - 16, 20), Qt.AlignmentFlag.AlignHCenter,
                   fm.elidedText(name, Qt.TextElideMode.ElideMiddle, int(r.width() - 16)))
        p.setPen(farbe("blass"))
        p.setFont(schrift(8.5))
        zeit = e.get("zeit") or 0
        wann = _dt.datetime.fromtimestamp(zeit).strftime("%d.%m.%Y %H:%M") if zeit else ""
        p.drawText(QRectF(r.left() + 8, seite.bottom() + 30, r.width() - 16, 18), Qt.AlignmentFlag.AlignHCenter, wann)
        p.restore()


class ZuletztListe(QListWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setMovement(QListWidget.Movement.Static)
        self.setUniformItemSizes(True)
        self.setSpacing(4)
        self.setMouseTracking(True)
        self.setItemDelegate(_KartenMaler(self))
        self.setGridSize(QSize(_KartenMaler.BREITE + 8, _KartenMaler.HOEHE + 8))
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet("QListWidget { background: transparent; } QListWidget::item { background: transparent; }")
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

    def fuellen(self, eintraege: list[dict], filter_text: str = "") -> None:
        self.clear()
        f = filter_text.strip().lower()
        for e in eintraege:
            if f and f not in Path(e["pfad"]).name.lower():
                continue
            it = QListWidgetItem()
            it.setData(ROLLE_EINTRAG, e)
            it.setToolTip(e["pfad"])
            it.setSizeHint(QSize(_KartenMaler.BREITE, _KartenMaler.HOEHE))
            self.addItem(it)


# ---------------------------------------------------------------------------
# Startseite
# ---------------------------------------------------------------------------

def sicherungen_verwerfen(fenster) -> None:
    """„Verwerfen“: nach Rückfrage die übrig gebliebenen Sicherungen löschen. Die offener Dokumente bleiben."""
    offen = {getattr(s, "_sicherung_id", None) for s in fenster._seiten()} if hasattr(fenster, "stapel") else set()
    weg = [e for e in SI.vorhanden(fenster.ordner) if Path(e["datei"]).stem not in offen]
    if not weg:
        return
    namen = ", ".join(f"„{e.get('titel') or 'Dokument'}“" for e in weg[:5]) + (" …" if len(weg) > 5 else "")
    if ja_nein(fenster, f"Nicht gespeicherte Arbeit endgültig löschen? {namen}\n"
                        "Das lässt sich nicht zurückholen. Schon gespeicherte Dateien bleiben, wie sie sind.",
               "Ja, endgültig löschen", "Nein, behalten"):
        for e in weg:
            SI.verwerfen(e)


class StartSeite(QWidget):
    def __init__(self, fenster: "OfficeFenster"):
        super().__init__()
        self.fenster = fenster
        self.eintraege: list[dict] = []
        self.setObjectName("start")
        self.setStyleSheet(f"QWidget#start {{ background: {FARBE['grund']}; }}"
                           f"QLineEdit {{ background: {FARBE['flaeche']}; color: {FARBE['text']}; border: 1px solid "
                           f"{FARBE['rand']}; border-radius: 9px; padding: 6px 10px; }}"
                           f"QLineEdit:focus {{ border: 1px solid {FARBE['cyan']}; }}" + werkzeug_stil())
        v = QVBoxLayout(self)
        v.setContentsMargins(40, 30, 40, 16)
        v.setSpacing(14)
        self.gruss = label("Was möchtest du machen?", 20, "text", fett=True)
        v.addWidget(self.gruss)
        v.addWidget(label("Neues Dokument anlegen, eins öffnen – oder einfach eine Datei hier hineinziehen.", 10.5, "dim"))

        karte = QFrame()                                    # 🤝 Aufgabe an die Assistenz
        karte.setObjectName("assistenzkarte")
        karte.setStyleSheet(f"QFrame#assistenzkarte {{ background: {FARBE['flaeche_hell']}; border: 1px solid "
                            f"{FARBE['lila']}; border-radius: 16px; }}")
        ha = QHBoxLayout(karte)
        ha.setContentsMargins(18, 12, 18, 12)
        self.a_titel = label("", 13, "text", fett=True)
        self.a_text = label("", 10.5, "dim")
        va = QVBoxLayout()
        va.addWidget(self.a_titel)
        va.addWidget(self.a_text)
        ha.addLayout(va, 1)
        geben = Werkzeugknopf("🤝 Aufgabe geben", "Ein Gespräch für eine neue Aufgabe öffnen")
        geben.clicked.connect(lambda: fenster.assistenz_oeffnen())
        ha.addWidget(geben)
        v.addWidget(karte)

        kachel_feld = QWidget()
        kacheln = FlussLayout(kachel_feld, abstand=16)      # bricht um, wenn das Fenster schmal ist
        kacheln.setContentsMargins(0, 0, 0, 0)
        for zeichen, titel, unter, app, fn in (
                ("✍️", "Schreiben", "Briefe, Texte, Notizen · Markdown, Word, OpenDocument", "schreiben",
                 lambda: fenster.neu("schreiben")),
                ("📊", "Tabelle", "Listen, Formeln, Haushalt · Excel, OpenDocument, CSV", "tabelle",
                 lambda: fenster.neu("tabelle")),
                (mal_icon(108), "Malen", "Zeichnen, malen, Bilder bearbeiten · PNG, JPEG, WebP", "malen",
                 lambda: fenster.neu("malen")),
                ("🗃", "Datenbank", "Kontakte, Rezepte, Sammlungen · Liste, Formular, Suche, Filter", "datenbank",
                 lambda: fenster.neu("datenbank")),
                ("📅", "Planer", "Kalender mit Terminen, Erinnerungen und Aufgaben", "planer", fenster.planer_oeffnen),
                ("📂", "Öffnen", "Datei vom PC öffnen – alle unterstützten Formate", "oeffnen", fenster.oeffnen_dialog)):
            k = AppKachel(zeichen, titel, unter, APP_FARBEN[app])
            k.clicked.connect(fn)
            kacheln.addWidget(k)
        v.addWidget(kachel_feld)

        self.a_kopf = label("Bisherige Aufgaben", 13, "text", fett=True)
        self.a_liste = QListWidget()
        self.a_liste.setFrameShape(QFrame.Shape.NoFrame)
        self.a_liste.setFont(schrift(11))
        self.a_liste.setMaximumHeight(128)
        self.a_liste.setStyleSheet(f"QListWidget {{ background: transparent; color: {FARBE['text']}; }}"
                                   f"QListWidget::item {{ padding: 6px; border-radius: 8px; }}"
                                   f"QListWidget::item:hover {{ background: {FARBE['flaeche_hell']}; }}")
        self.a_liste.itemClicked.connect(lambda it: fenster.assistenz_oeffnen(it.data(ROLLE_EINTRAG)))
        self.a_liste.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.a_liste.customContextMenuRequested.connect(self._aufgabe_menue)
        v.addWidget(self.a_kopf)
        v.addWidget(self.a_liste)
        self.assistenz_neu()

        kopf = QHBoxLayout()
        kopf.addWidget(label("Zuletzt benutzt", 13, "text", fett=True))
        kopf.addStretch(1)
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("🔍 Suchen …")
        self.suche.setFixedWidth(240)
        self.suche.textChanged.connect(lambda t: self.liste.fuellen(self.eintraege, t))
        kopf.addWidget(self.suche)
        ordner = Werkzeugknopf("📁 Ordner", "Den Office-Ordner im Explorer öffnen")
        ordner.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.fenster.ordner)))
        kopf.addWidget(ordner)
        v.addSpacing(8)
        v.addLayout(kopf)
        self.rettung = QFrame()                            # 🛟 übrig gebliebene Sicherungen (nach einem Absturz)
        self.rettung.setObjectName("rettung")
        self.rettung.setStyleSheet(f"QFrame#rettung {{ background: {FARBE['flaeche_hell']}; border: 1px solid "
                                   f"{FARBE['warn']}; border-radius: 12px; }}")
        hr = QHBoxLayout(self.rettung)
        hr.setContentsMargins(14, 8, 10, 8)
        self.rettung_text = label("", 10.5, "text")
        hr.addWidget(self.rettung_text, 1)
        holen = Werkzeugknopf("🛟 Wiederherstellen", "Die gesicherten Fassungen als neue Reiter öffnen")
        holen.clicked.connect(lambda: self.fenster.wiederherstellen())
        weg = Werkzeugknopf("Verwerfen", "Die Sicherungen löschen (die Originale bleiben, wie sie sind)")
        weg.clicked.connect(self._sicherungen_verwerfen)
        hr.addWidget(holen)
        hr.addWidget(weg)
        self.rettung.hide()
        v.addWidget(self.rettung)
        self.liste = ZuletztListe()
        self.liste.itemActivated.connect(self._oeffnen)
        self.liste.itemClicked.connect(self._oeffnen)
        self.liste.customContextMenuRequested.connect(self._menue)
        v.addWidget(self.liste, 1)
        self.leer = label("Hier erscheinen deine Dokumente, sobald du eins öffnest oder speicherst.", 10.5, "blass")
        v.addWidget(self.leer)
        self.auffrischen()

    def name_setzen(self, name: str) -> None:
        self.gruss.setText("Hey 😊 Was machen wir heute?" if not name else f"Was machen wir heute? · {name} ist dabei 💜")

    def assistenz_neu(self) -> None:
        g = self.fenster.person.get("geschlecht", "")
        self.a_titel.setText(AS.rolle(g))
        self.a_text.setText(AS.einladung(g))
        self.a_liste.clear()
        for z in map(AS.zeile, self.fenster.aufgaben):
            it = QListWidgetItem(f"{z['zeichen']}  {z['titel']}   ·   {z['unter']}   ·   {z['wann']}")
            it.setData(ROLLE_EINTRAG, z["id"])
            self.a_liste.addItem(it)
        self.a_kopf.setVisible(bool(self.fenster.aufgaben))
        self.a_liste.setVisible(bool(self.fenster.aufgaben))

    def _aufgabe_menue(self, punkt) -> None:
        if (it := self.a_liste.itemAt(punkt)) is not None:
            nr = it.data(ROLLE_EINTRAG)
            menue = QMenu(self)
            menue.setStyleSheet(werkzeug_stil())
            menue.addAction("Öffnen", lambda: self.fenster.assistenz_oeffnen(nr))
            menue.addAction("Aufgabe löschen (Ergebnisse bleiben)", lambda: self.fenster.aufgabe_loeschen(nr))
            menue.exec(self.a_liste.mapToGlobal(punkt))

    def auffrischen(self) -> None:
        try:
            self.eintraege = ablage.zuletzt(self.fenster.ordner)
        except Exception:
            self.eintraege = []
        self.liste.fuellen(self.eintraege, self.suche.text())
        self.leer.setVisible(not self.eintraege)
        self.sicherungen_zeigen()

    def sicherungen_zeigen(self) -> None:
        offen = {getattr(s, "_sicherung_id", None) for s in self.fenster._seiten()} if hasattr(
            self.fenster, "stapel") else set()
        try:
            alle = [e for e in SI.vorhanden(self.fenster.ordner) if Path(e["datei"]).stem not in offen]
        except OSError:
            alle = []
        self.rettung.setVisible(bool(alle))
        if alle:
            namen = ", ".join(f"„{e.get('titel') or 'Dokument'}“" for e in alle[:3]) + (" …" if len(alle) > 3 else "")
            self.rettung_text.setText(f"🛟 Nicht gespeicherte Arbeit vom letzten Mal: {namen} – automatisch gesichert. "
                                      "Wiederherstellen?")

    def _sicherungen_verwerfen(self) -> None:
        sicherungen_verwerfen(self.fenster)
        self.sicherungen_zeigen()

    def _oeffnen(self, it: QListWidgetItem) -> None:
        e = it.data(ROLLE_EINTRAG) or {}
        if e.get("pfad"):
            self.fenster.oeffnen(e["pfad"], e.get("app"))

    def _menue(self, punkt) -> None:
        it = self.liste.itemAt(punkt)
        if it is None:
            return
        e = it.data(ROLLE_EINTRAG) or {}
        menue = QMenu(self)
        menue.setStyleSheet(werkzeug_stil())
        menue.addAction("Öffnen", lambda: self.fenster.oeffnen(e["pfad"], e.get("app")))
        menue.addAction("Im Ordner zeigen", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(e["pfad"]).parent))))
        menue.addAction("Aus der Liste nehmen (Datei bleibt)", lambda: self._vergessen(e["pfad"]))
        menue.exec(self.liste.mapToGlobal(punkt))

    def _vergessen(self, pfad: str) -> None:
        try:
            ablage.vergessen(self.fenster.ordner, pfad)
        except Exception:
            pass
        self.auffrischen()


# ---------------------------------------------------------------------------
# Das Fenster
# ---------------------------------------------------------------------------

class OfficeFenster(QWidget):
    def __init__(self, leitung=None):
        super().__init__()
        self.leitung = leitung
        self.ordner = standard_ordner()
        self.person: dict = {}                    # wer die Assistenz gerade ist: name, geschlecht, bild
        self.aufgaben: list[dict] = []            # „Bisherige Aufgaben“, neueste zuerst
        self.setObjectName("office")
        self.setWindowTitle("Nemi Office")
        self.setAcceptDrops(True)
        self.resize(1400, 900)
        self.setStyleSheet(f"QWidget#office {{ background: {FARBE['grund']}; }}")

        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self._kopf_bauen())

        self.stapel = QStackedWidget()
        v.addWidget(self.stapel, 1)
        self.zeiger = Geistzeiger(self)
        self.ausfuehrer = Ausfuehrer(self, self.zeiger)
        self.nemi = OfficeAI(self, self._kontext)
        self.nemi.frage_senden.connect(self._frage)
        self.nemi.stopp.connect(self._anhalten)
        self._auftrag_seite: dict[int, QWidget] = {}
        self.kugel_an = True
        self._esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self.nemi.anhalten)
        self._esc.setEnabled(False)

        self.start = self._start_bauen()
        self.stapel.addWidget(self.start)
        self.reiter.addTab("🏠 Start")
        self.reiter.setTabButton(0, QTabBar.ButtonPosition.RightSide, None)
        self.reiter.setTabButton(0, QTabBar.ButtonPosition.LeftSide, None)

        for kurz, fn in (("Ctrl+N", lambda: self.neu("schreiben")), ("Ctrl+Shift+N", lambda: self.neu("tabelle")),
                         ("Ctrl+Shift+B", lambda: self.neu("malen")),
                         ("Ctrl+O", self.oeffnen_dialog), ("Ctrl+W", lambda: self.reiter_schliessen(
                             self.reiter.currentIndex())), ("Ctrl+Tab", self._naechster_reiter)):
            QShortcut(QKeySequence(kurz), self, fn)

        if leitung is not None:
            leitung.ereignis.connect(self._ereignis)
            leitung.getrennt.connect(self._getrennt)
            leitung.senden({"op": "stand"})
        else:
            self.nemi.stand("Nemi", False)
        self.modus, self.schema = OA.laden()
        self.aussehen_setzen(speichern=False)
        self._sicherungs_uhr = QTimer(self)
        self._sicherungs_uhr.timeout.connect(self._sichern)
        self._sicherungs_uhr.start(SI.TAKT_S * 1000)
        self._erinnerungs_uhr = QTimer(self)
        self._erinnerungs_uhr.timeout.connect(self.erinnerungen_zeigen)
        self._erinnerungs_uhr.start(ERINNERUNG_TAKT_S * 1000)
        self.start.sicherungen_zeigen()
        try:
            from PySide6.QtGui import QGuiApplication
            QGuiApplication.styleHints().colorSchemeChanged.connect(
                lambda _s: self.modus == "system" and self.aussehen_setzen(speichern=False))
        except Exception:
            pass

    def _kopf_bauen(self) -> QWidget:
        """Leiste oben: Logo, Reiter (self.reiter), Hell/Dunkel/System (self.k_modus), OfficeAI (self.k_nemi)."""
        oben = QFrame()
        oben.setObjectName("oben")
        oben.setStyleSheet(f"QFrame#oben {{ background: {FARBE['leiste']}; border-bottom: 1px solid {FARBE['rand']}; }}"
                           f"QTabBar::tab {{ background: transparent; color: {FARBE['dim']}; padding: 7px 14px;"
                           f" margin: 4px 2px; border-radius: 8px; }}"
                           f"QTabBar::tab:selected {{ background: {FARBE['flaeche_hoch']}; color: {FARBE['text']}; }}"
                           f"QTabBar::tab:hover {{ background: {FARBE['flaeche_hell']}; }}" + werkzeug_stil())
        ho = QHBoxLayout(oben)
        ho.setContentsMargins(12, 2, 10, 2)
        ho.addWidget(Logo(15))
        ho.addWidget(label(" Nemi Office", 12, "text", fett=True))
        ho.addSpacing(14)
        self.reiter = QTabBar()
        self.reiter.setDrawBase(False)
        self.reiter.setExpanding(False)
        self.reiter.setTabsClosable(True)
        self.reiter.setMovable(False)
        self.reiter.setElideMode(Qt.TextElideMode.ElideMiddle)
        self.reiter.currentChanged.connect(self._reiter_gewechselt)
        self.reiter.tabCloseRequested.connect(self.reiter_schliessen)
        ho.addWidget(self.reiter, 1)
        self.k_modus: dict[str, Werkzeugknopf] = {}
        for modus in OA.MODI:
            k = Werkzeugknopf(OA.MODUS_TEXT[modus], "Office hell, dunkel oder wie Windows (System)")
            k.setCheckable(True)
            k.setFont(schrift(9.5))
            k.clicked.connect(lambda _=False, m=modus: self.aussehen_setzen(modus=m))
            self.k_modus[modus] = k
            ho.addWidget(k)
        ho.addSpacing(8)
        self.k_nemi = Werkzeugknopf("🔮 OfficeAI", "Die OfficeAI-Kugel ein- oder ausblenden")
        self.k_nemi.setCheckable(True)
        self.k_nemi.setChecked(True)
        self.k_nemi.toggled.connect(self._kugel_zeigen)
        ho.addWidget(self.k_nemi)
        return oben

    def _start_bauen(self) -> QWidget:
        return StartSeite(self)

    # -- Aussehen --------------------------------------------------------------------------
    def aussehen_setzen(self, modus: str | None = None, schema: str | None = None, speichern: bool = True) -> None:
        """Hell, Dunkel oder System und das Farbschema – für alle offenen Seiten, gemerkt fürs nächste Mal."""
        self.modus = modus if modus in OA.MODI else self.modus
        self.schema = schema if schema in OA.SCHEMAS else self.schema
        OA.anwenden(self, self.modus, self.schema)
        for m, k in self.k_modus.items():
            k.setChecked(m == self.modus)
        if speichern:
            OA.speichern(self.modus, self.schema)

    # -- Seiten ----------------------------------------------------------------------------
    def _seiten(self) -> list:
        return [self.stapel.widget(i) for i in range(1, self.stapel.count())]

    def aktuelle_seite(self):
        w = self.stapel.currentWidget()
        return None if w is self.start else w

    def _dazu(self, seite, titel: str) -> None:
        self.stapel.addWidget(seite)
        nr = self.reiter.addTab(titel)
        if seite.app == "malen":
            self.reiter.setTabIcon(nr, QIcon(mal_icon(32)))
        seite.titel_geaendert.connect(lambda t, s=seite: self._titel(s, t))
        seite.gespeichert.connect(lambda pfad, s=seite: self._gemerkt(s, pfad))
        seite.gespeichert.connect(lambda _p, s=seite: None if s.ungespeichert()     # nur PDF/HTML ausgegeben
                                  else SI.entfernen(s, self.ordner))
        if hasattr(seite, "bild_wunsch"):
            seite.bild_wunsch.connect(lambda text, s=seite: self._bild_wunsch(text, s.app))
        if hasattr(seite, "vorlesen_wunsch"):
            seite.vorlesen_wunsch.connect(lambda text, s=seite: self._vorlesen(text, s))
        self.reiter.setCurrentIndex(nr)

    def _vorlesen(self, text: str, seite) -> None:
        """🔊 an die Sitzung (eigene Stimme); "" hält an. Ohne Sitzung gibt es keine Stimme."""
        if self.leitung is None:
            seite.vorlesen_ende("🔇 Vorlesen geht nur mit NemiCLI im Hintergrund (/office im Terminal).")
            return
        self._vorleser = seite
        self._senden({"op": "vorlesen", "text": text} if text else {"op": "vorlesen_stopp"})

    def _bild_wunsch(self, text: str, app: str = "schreiben") -> None:
        """„🎨 Bild malen“: die OfficeAI schreibt den Krea-Prompt, malt und setzt das Bild an der Schreibmarke ein.
        In 🎨 Malen entscheidet sie selbst: zeichnen (Form für Form) oder – für Fotos und Realistisches – bild."""
        if app == "malen":
            self.nemi.fragen(f"Mal auf die Leinwand: {text}\nZeichne es selbst mit zeichnen (erst Hintergrund und "
                             "große Flächen, dann Formen, dann Details) – nur bei Fotos oder Realistischem nimm bild. "
                             "Prüf das Ergebnis danach mit anschauen, wenn es geht.", f"🎨 {text}")
            return
        self.nemi.fragen(f"Male ein Bild: {text}\nSchreib dafür einen genauen englischen Bild-Prompt und setz das "
                         "Bild mit dem Werkzeug bild an der Schreibmarke ein (wo: cursor). Sonst nichts ändern.",
                         f"🎨 {text}")

    def _titel(self, seite, text: str) -> None:
        i = self.stapel.indexOf(seite)
        if i > 0:
            self.reiter.setTabText(i, SYMBOL.get(seite.app, "") + text)
            self.reiter.setTabToolTip(i, seite.pfad or text)

    def neu(self, app: str) -> None:
        if app == "datenbank":
            self.datenbank_neu()
            return
        if app == "planer":
            self.planer_oeffnen()
            return
        if app == "assistenz":
            self.assistenz_oeffnen()
            return
        seite = SEITEN.get(app, SchreibSeite)(self.ordner)
        self._dazu(seite, SYMBOL.get(seite.app, "") + seite.name())
        {"schreiben": lambda: seite.feld, "tabelle": lambda: seite.raster,
         "malen": lambda: seite.leinwand}[seite.app]().setFocus()

    def datenbank_neu(self, vorlage: str | None = None, name: str | None = None) -> None:
        """Neue Datenbank aus einer Vorlage anlegen (ohne Angaben: Auswahl im Dialog) und öffnen."""
        if vorlage is None:
            wahl = DB.neu_dialog(self)
            if wahl is None:
                return
            vorlage, name = wahl
        name = (name or "").strip() or DB.D.VORLAGEN.get(vorlage, DB.D.VORLAGEN["leer"])[1]
        basis = "".join(c for c in name if c not in '<>:"/\\|?*').strip(" .") or "Datenbank"
        try:
            pfad = ablage.neuer_pfad(self.ordner, basis[:80], DB.D.ENDUNG)
            DB.D.Datenbank.neu(pfad, vorlage, name).schliessen()
        except Exception as e:
            self.nemi.hinweis(f"Die Datenbank ließ sich nicht anlegen: {klar(e)}")
            return
        self.oeffnen(str(pfad), "datenbank")

    def datenbank_aus_tabelle(self, seite) -> None:
        """Das Blatt einer Tabelle als neue Datenbank (erste Zeile = Feldnamen) anlegen und öffnen."""
        m, b = seite.modell.mappe, seite.modell.blatt
        z, s = b.groesse()
        zeilen = [[m.anzeige(b, i, j) for j in range(s)] for i in range(z)]
        basis = Path(seite.pfad).stem if seite.pfad else b.name
        try:
            pfad = ablage.neuer_pfad(self.ordner, basis[:80], DB.D.ENDUNG)
            DB.D.aus_zeilen(pfad, zeilen, basis).schliessen()
        except Exception as e:
            seite.status.zeigen(f"⚠ Keine Datenbank daraus geworden: {klar(e)}", "warn", 10)
            return
        self.oeffnen(str(pfad), "datenbank")

    def planer_oeffnen(self) -> None:
        """Den Planer des Office-Ordners zeigen – es gibt ihn nur einmal, ein offener Reiter wird nach vorn geholt."""
        for s in self._seiten():
            if s.app == "planer":
                self.reiter.setCurrentIndex(self.stapel.indexOf(s))
                return
        seite = PlanerSeite(self.ordner)
        try:
            seite.im_ordner_oeffnen()
        except Exception as e:
            seite.deleteLater()
            self.nemi.hinweis(f"Der Planer ließ sich nicht öffnen: {klar(e)}")
            return
        self._dazu(seite, SYMBOL["planer"] + seite.name())

    # -- Assistenz -------------------------------------------------------------------------
    def _assistenz_seiten(self) -> list:
        return [s for s in self._seiten() if s.app == "assistenz"]

    def assistenz_oeffnen(self, nr: str = "") -> None:
        """Eine Aufgabe zeigen, ohne Nummer eine neue; ein schon offener Reiter kommt nach vorn."""
        for s in self._assistenz_seiten():
            if s.nr == nr and not (nr == "" and s.wartet):
                self.reiter.setCurrentIndex(self.stapel.indexOf(s))
                return
        seite = AS.AssistenzSeite(self.ordner, self.person, nr)
        seite.wunsch.connect(self._assistenz_senden)
        seite.oeffnen.connect(self._ergebnis_oeffnen)
        seite.gewaehlt.connect(lambda n, s=seite: self._gespraech_wechseln(s, n))
        seite.aufgaben_setzen(self.aufgaben)
        self._dazu(seite, SYMBOL["assistenz"] + seite.name())
        seite.eingabe.setFocus()

    def _gespraech_wechseln(self, seite, nr: str) -> None:
        """Klick im Verlauf: Gespräch in diesem Reiter zeigen, ein schon offenes nach vorn holen."""
        if nr == seite.nr or seite.wartet or any(s.nr == nr for s in self._assistenz_seiten()):
            if nr != seite.nr or not nr:
                self.assistenz_oeffnen(nr)
            return
        seite.zeigen(nr)

    def _aufgaben_zeigen(self) -> None:
        self.start.assistenz_neu()
        for s in self._assistenz_seiten():
            s.aufgaben_setzen(self.aufgaben)

    def aufgabe_loeschen(self, nr: str) -> None:
        a = next((a for a in self.aufgaben if a["id"] == nr), None)
        if a is None or not ja_nein(self, f"Die Aufgabe „{a.get('titel') or 'Neue Aufgabe'}“ mit Gespräch und Fotos löschen? "
                                          "Die fertigen Dateien bleiben.", "Löschen", "Behalten"):
            return
        for s in self._assistenz_seiten():
            if s.nr == nr:
                self.reiter_schliessen(self.stapel.indexOf(s))
        self._senden({"op": "assistenz", "art": "loeschen", "aufgabe": nr})

    def _ergebnis_oeffnen(self, ziel: str) -> None:
        """Ein Ergebnis der Assistenz zeigen; ein offener Reiter ohne eigene Änderungen lädt neu."""
        if ziel == "planer":
            self.planer_oeffnen()
            return
        if not Path(ziel).is_file():
            self.sender().empfangen({"art": "hinweis", "aufgabe": self.sender().nr,
                                     "text": f"„{Path(ziel).name}“ liegt nicht mehr dort."})
            return
        self.oeffnen(ziel)
        s = self.aktuelle_seite()
        if s is not None and s.pfad and Path(s.pfad).resolve() == Path(ziel).resolve() and not s.ungespeichert():
            try:
                s.laden(ziel)
            except Exception as e:
                self.nemi.hinweis(f"{Path(ziel).name} ließ sich nicht neu laden: {klar(e)}")

    def _assistenz_senden(self, auftrag: dict) -> None:
        if self.leitung is None:
            self.sender().empfangen({"art": "getrennt"})
        else:
            self.leitung.senden(auftrag)

    def _assistenz_ereignis(self, ev: dict) -> None:
        if ev.get("art") == "liste":
            self.aufgaben = [a for a in ev.get("aufgaben") or [] if isinstance(a, dict) and a.get("id")]
            self._aufgaben_zeigen()
            return
        if isinstance(k := ev.get("kurz"), dict):
            alt = next((a for a in self.aufgaben if a["id"] == k["id"]), None)
            neu = {**k, "macht": ev.get("macht") or ""}
            if neu != alt:
                self.aufgaben = sorted([neu] + [a for a in self.aufgaben if a["id"] != k["id"]],
                                       key=lambda a: a.get("geaendert") or "", reverse=True)
        for s in self._assistenz_seiten():
            s.empfangen(ev)
        if isinstance(k, dict) and neu != alt:
            self._aufgaben_zeigen()

    def erinnerungen_zeigen(self) -> list[str]:
        """Fällige Erinnerungen des Planers melden (die Sitzung schaut auch – gemeldet wird nur einmal).
        Während die OfficeAI arbeitet, ist die Blase belegt: dann beim nächsten Takt."""
        if self.nemi.laufend is not None:
            return []
        try:
            from buero import planer as PL
            texte = PL.faellige_melden(self.ordner)
        except Exception:
            return []
        if texte:
            self.nemi.hinweis("🔔 Erinnerung\n" + "\n".join(texte), zeichen="")
            try:
                from PySide6.QtWidgets import QApplication
                QApplication.alert(self, 0)
            except Exception:
                pass
        return texte

    def oeffnen_dialog(self) -> None:
        alle = {**ablage.TEXT_OEFFNEN, **ablage.TABELLE_OEFFNEN, **ablage.BILD_OEFFNEN, **ablage.DATENBANK_OEFFNEN}
        pfade, _ = QFileDialog.getOpenFileNames(self, "Datei öffnen", self.ordner, ablage.filter_text(alle))
        for p in pfade:
            self.oeffnen(p)

    def oeffnen(self, pfad: str, app: str | None = None) -> None:
        p = Path(pfad)
        roh = str(p)
        if roh.startswith(("\\\\", "//")):
            self.nemi.hinweis("Dateien auf Netzwerkfreigaben öffne ich nicht – bitte erst lokal speichern.")
            return
        for s in self._seiten():                          # schon offen: hinwechseln
            if s.pfad and Path(s.pfad).resolve() == p.resolve():
                self.reiter.setCurrentIndex(self.stapel.indexOf(s))
                return
        app = ablage._app_eintrag(p, app)
        if app is None:
            self.nemi.hinweis(f"{p.name}: dieses Format kenne ich noch nicht.")
            return
        seite = SEITEN.get(app, SchreibSeite)(self.ordner)
        try:
            seite.laden(roh)
        except Exception as e:
            seite.deleteLater()
            self.nemi.hinweis(f"{p.name} ließ sich nicht öffnen: {klar(e)}")
            return
        self._dazu(seite, seite.name())
        seite._titel()
        self._gemerkt(seite, roh, geoeffnet=True)

    def _gemerkt(self, seite, pfad: str, geoeffnet: bool = False) -> None:
        end = Path(pfad).suffix.lower()
        if not geoeffnet and (end == ".pdf" or (end in (".html", ".htm") and seite.app == "tabelle")):
            return                                         # reine Ausgabe, kein Dokument zum Weiterbearbeiten
        from buero import assistenz as A
        if Path(pfad).resolve().is_relative_to(A.standard_ordner().resolve()):
            return                                         # Gläubiger-Listen: keine Vorschau im Ordner der Persönlichkeit
        try:
            ablage.merken(self.ordner, pfad, self._vorschau(seite), seite.app)
        except Exception:
            pass
        self.start.auffrischen()

    @staticmethod
    def _vorschau(seite):
        if seite.app == "schreiben":
            return seite.feld.toPlainText()[:600]
        if seite.app == "malen":
            return ""                                  # die Karte zeigt das Bild selbst
        if seite.app == "datenbank":
            return seite.db.als_zeilen(seite.db.eintraege()[:7]) if seite.db is not None else ""
        if seite.app != "tabelle":
            return ""
        m, b = seite.modell.mappe, seite.modell.blatt
        z, s = b.groesse()
        return [[m.anzeige(b, i, j) for j in range(min(s, 5))] for i in range(min(z, 8))]

    def reiter_schliessen(self, nr: int) -> None:
        if nr <= 0:
            return
        seite = self.stapel.widget(nr)
        if not seite.schliessen_ok():
            return
        SI.entfernen(seite, self.ordner)
        if callable(getattr(seite, "beenden", None)):
            seite.beenden()
        self.stapel.removeWidget(seite)                   # erst aus dem Stapel: removeTab meldet den neuen Index
        self.reiter.removeTab(nr)
        if 0 <= self.reiter.currentIndex() < self.stapel.count():
            self.stapel.setCurrentIndex(self.reiter.currentIndex())
        seite.deleteLater()

    def _reiter_gewechselt(self, nr: int) -> None:
        if 0 <= nr < self.stapel.count():
            self.stapel.setCurrentIndex(nr)
            seite = self.aktuelle_seite()
            self.nemi.app_setzen(seite.app if seite else "start")
            self._kugel_zeigen(self.kugel_an)             # die Assistenz hat ihr eigenes Gespräch
            if seite is None:
                self.start.auffrischen()

    def _naechster_reiter(self) -> None:
        if self.reiter.count() > 1:
            self.reiter.setCurrentIndex((self.reiter.currentIndex() + 1) % self.reiter.count())

    # -- OfficeAI --------------------------------------------------------------------------
    def _kontext(self) -> dict | None:
        seite = self.aktuelle_seite()
        return seite.kontext() if seite is not None else None

    def _kugel_zeigen(self, an: bool) -> None:
        self.kugel_an = an
        an = an and getattr(self.aktuelle_seite(), "app", "") != "assistenz"
        for w in (self.nemi.kugel, self.nemi.feld, self.nemi.blase):
            w.setVisible(an and (w is self.nemi.kugel or self.nemi.offen))
        if not an:
            self.nemi.einklappen()

    def _frage(self, auftrag: dict) -> None:
        """Frage der Kugel: das Dokument dieses Augenblicks ist das, in dem die OfficeAI arbeiten darf."""
        self._auftrag_seite[auftrag["id"]] = self.aktuelle_seite()
        self.ausfuehrer.angehalten = False
        self._esc.setEnabled(True)
        self._senden(auftrag)

    def _anhalten(self, nr: int) -> None:
        self.ausfuehrer.angehalten = True
        self._senden({"op": "stopp", "id": nr})
        self._fertig(nr)
        self.nemi.fehler(nr, "⏹ Angehalten – was schon gemacht ist, bleibt (Rückgängig holt es zurück).")

    def _fertig(self, nr: int) -> None:
        self._auftrag_seite.pop(nr, None)
        self._esc.setEnabled(False)
        self.zeiger.ausblenden()

    def _senden(self, auftrag: dict) -> None:
        if self.leitung is None:
            if auftrag.get("op") == "frage":
                self._fertig(auftrag.get("id"))
                self.nemi.fehler(auftrag.get("id"), "Nemi ist nicht verbunden – im NemiCLI-Terminal /office eingeben.")
            return
        self.leitung.senden(auftrag)

    def _aktion(self, ev: dict) -> None:
        """Eine Aktion der OfficeAI ausführen – nur im Dokument des Auftrags, nur solange er läuft."""
        nr, schritt = ev.get("id"), ev.get("schritt")
        aktion = ev.get("aktion") if isinstance(ev.get("aktion"), dict) else {}
        seite = self._auftrag_seite.get(nr)

        def melden(ok: bool, text: str, kontext: dict | None) -> None:
            self._senden({"op": "ergebnis", "id": nr, "schritt": schritt, "ok": ok, "text": text,
                          "kontext": kontext})

        if seite is None or self.stapel.indexOf(seite) < 0 or self.nemi.laufend != nr:
            melden(False, "Das Dokument ist nicht mehr offen oder der Auftrag wurde angehalten.", None)
            return
        if self.stapel.currentWidget() is not seite:          # zum Dokument des Auftrags wechseln
            self.reiter.setCurrentIndex(self.stapel.indexOf(seite))
        self.ausfuehrer.ausfuehren(seite, aktion, melden)

    def _ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        nr = ev.get("id") if isinstance(ev.get("id"), int) else None
        if t == "stand":
            name = str(ev.get("name") or "Nemi")
            self.nemi.stand(name, bool(ev.get("modell")), ev.get("gesichter") if isinstance(ev.get("gesichter"), dict)
                            else None)
            self.start.name_setzen(name)
            bilder = ev.get("gesichter") if isinstance(ev.get("gesichter"), dict) else {}
            self.person = {"name": name, "geschlecht": str(ev.get("geschlecht") or ""), "bild": str(bilder.get("") or "")}
            for s in self._assistenz_seiten():
                s.person_setzen(self.person)
            self.start.assistenz_neu()
            self._senden({"op": "assistenz", "art": "liste"})
            ordner = str(ev.get("ordner") or "")
            if ordner and Path(ordner).is_absolute():
                self.ordner = ordner
                for s in self._seiten():
                    s.ordner = ordner
                self.start.auffrischen()
        elif t == "vorlesen_ende":
            seite = getattr(self, "_vorleser", None)
            if seite is not None and seite in self._seiten():
                seite.vorlesen_ende(str(ev.get("hinweis") or ""))
        elif t == "assistenz":
            self._assistenz_ereignis(ev)
        elif t == "aktion":
            self._aktion(ev)
        elif t == "status":
            self.nemi.status(nr or 0, str(ev.get("text") or ""))
        elif t == "antwort":
            self._fertig(nr or 0)
            self.nemi.antwort(nr or 0, str(ev.get("text") or ""), bool(ev.get("geaendert")))
        elif t == "fehler":
            if nr is not None:
                self._fertig(nr)
            self.nemi.fehler(nr, str(ev.get("text") or ""))
        elif t == "vorne":
            import fensterlage
            fensterlage.nach_vorne(self)

    def _getrennt(self) -> None:
        self.leitung = None
        self._assistenz_ereignis({"art": "getrennt"})
        laufend = self.nemi.laufend
        if laufend is not None:
            self._fertig(laufend)
        self.nemi.fehler(laufend, "Die Verbindung zu NemiCLI ist weg – deine Dokumente bleiben offen. "
                                  "Speichern, Nemi Office schließen und neu öffnen: dann ist die OfficeAI wieder da.")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.nemi.anordnen()

    def showEvent(self, e):
        super().showEvent(e)
        self.nemi.anordnen()

    # -- Ziehen und Ablegen ----------------------------------------------------------------
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for url in e.mimeData().urls():
            if url.isLocalFile() and not url.host():
                self.oeffnen(url.toLocalFile())

    def closeEvent(self, e):
        for s in self._seiten():
            self.reiter.setCurrentIndex(self.stapel.indexOf(s))
            if not s.schliessen_ok():
                e.ignore()
                return
        for s in self._seiten():
            SI.entfernen(s, self.ordner)
            if callable(getattr(s, "beenden", None)):
                s.beenden()
        e.accept()

    # -- Automatisch sichern ---------------------------------------------------------------
    def _sichern(self) -> None:
        """Alle paar Minuten: ungespeicherte Dokumente als Kopie in den Ordner .sicherung."""
        for s in self._seiten():
            try:
                SI.schreiben(s, self.ordner)
            except Exception:
                pass                                       # eine Sicherung darf das Arbeiten nie stören

    def wiederherstellen(self) -> None:
        """Gesicherte Fassungen als neue, ungespeicherte Reiter öffnen (Speichern fragt nach dem Ort)."""
        offen = {getattr(s, "_sicherung_id", None) for s in self._seiten()}
        for e in SI.vorhanden(self.ordner):
            if Path(e["datei"]).stem in offen:            # Sicherung eines offenen Dokuments: bleibt, wie sie ist
                continue
            seite = SEITEN.get(e["app"], SchreibSeite)(self.ordner)
            try:
                seite.laden(str(e["datei"]))
            except Exception as fehler:
                seite.deleteLater()
                self.nemi.hinweis(f"„{e.get('titel')}“ ließ sich nicht wiederherstellen: {fehler}")
                continue
            seite.pfad, seite.vereinfacht = None, None
            if seite.app == "schreiben":
                seite.feld.document().setModified(True)
            else:
                seite._veraendert = True
            seite._sicherung_id = Path(e["datei"]).stem    # die Kopie bleibt, bis gespeichert oder geschlossen ist
            self._dazu(seite, seite.name())
            seite._titel()
        self.start.sicherungen_zeigen()


def _leitung():
    """Verbindung zur Sitzung, falls das Fenster aus /office kommt; sonst None (ohne Nemi)."""
    adresse = os.environ.pop("NEMICLI_GUI_PIPE", "")
    schluessel = os.environ.pop("NEMICLI_GUI_KEY", "")
    if not adresse or not schluessel:
        return None
    try:
        from gui_fenster import Leitung
        return Leitung(adresse, bytes.fromhex(schluessel))
    except Exception:
        return None


def starten(dateien: list[str] | None = None) -> int:
    app = app_vorbereiten("NemiCLI.Office")
    fenster = OfficeFenster(_leitung())
    _dunkler_rahmen(fenster)
    fenster.show()
    for d in dateien or []:
        if Path(d).is_file():
            fenster.oeffnen(d)
    return app.exec()
