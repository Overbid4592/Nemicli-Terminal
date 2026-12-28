"""office_quick.py – 🗂 Nemi Office (/office) mit Kopfleiste und Startseite in Qt Quick (ui/qml/OfficeKopf.qml,
ui/qml/OfficeStart.qml).

Alles andere erbt es von office_fenster.OfficeFenster: die Dokument-Seiten (Schreiben, Tabelle, Malen, Datenbank,
Planer) bleiben Widgets, die OfficeAI arbeitet darin wie bisher, Kugel und Geist-Zeiger liegen darüber, ESC hält an.
Die Reiter verwaltet ReiterLeiste mit denselben Aufrufen wie eine QTabBar. Hell/Dunkel und die Farbschemas gelten
auch für die QML-Teile (farben_neu). Rückfall: Config `office_fenster_alt` oder ein QML-Fehler.
"""
from __future__ import annotations

import base64
import datetime as _dt
from pathlib import Path

from PySide6.QtCore import Property, QBuffer, QIODevice, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QVBoxLayout, QWidget

import office_assistenz as AS
import office_aussehen as OA
import office_fenster as OF
import office_sicherung as SI
import quickbasis
from buero import ablage
from office_malen import mal_icon
from office_teile import APP_FARBEN

KOPF_QML, START_QML = "OfficeKopf.qml", "OfficeStart.qml"
KOPF_HOEHE = 50
KACHELN = (("✍️", "Schreiben", "Briefe, Texte, Notizen · Markdown, Word, OpenDocument", "schreiben"),
           ("📊", "Tabelle", "Listen, Formeln, Haushalt · Excel, OpenDocument, CSV", "tabelle"),
           ("", "Malen", "Zeichnen, malen, Bilder bearbeiten · PNG, JPEG, WebP", "malen"),
           ("🗃", "Datenbank", "Kontakte, Rezepte, Sammlungen · Liste, Formular, Suche, Filter", "datenbank"),
           ("📅", "Planer", "Kalender mit Terminen, Erinnerungen und Aufgaben", "planer"),
           ("📂", "Öffnen", "Datei vom PC öffnen – alle unterstützten Formate", "oeffnen"))
VORSCHAU_ZEILEN, VORSCHAU_TEXT = 8, 420


def _png_url(pixmap) -> str:
    """Bild als data:-URL – für selbst gezeichnete Symbole ohne Datei."""
    puffer = QBuffer()
    puffer.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(puffer, "PNG")
    return "data:image/png;base64," + base64.b64encode(bytes(puffer.data())).decode("ascii")


def _datei_url(pfad: str) -> str:
    """file:-URL mit Dateistand – ein neu gespeichertes Bild wird neu geladen."""
    try:
        stand = int(Path(pfad).stat().st_mtime)
    except OSError:
        return ""
    return QUrl.fromLocalFile(pfad).toString() + f"#{stand}"


def karte(e: dict) -> dict:
    """Ein Eintrag „zuletzt benutzt“ als fertige Karte: Mini-Seite (Bild, Tabelle, Text oder Linien), Abzeichen."""
    pfad = str(e.get("pfad") or "")
    app = e.get("app") or "schreiben"
    endung = Path(pfad).suffix.lower().lstrip(".") or "?"
    zeit = e.get("zeit") or 0
    k = {"pfad": pfad, "app": app, "name": Path(pfad).stem,
         "wann": _dt.datetime.fromtimestamp(zeit).strftime("%d.%m.%Y %H:%M") if zeit else "",
         "endung": {"nemidb": "DB"}.get(endung, endung).upper()[:5],
         "abzeichen": APP_FARBEN.get(app, APP_FARBEN["schreiben"])[0],
         "art": "leer", "text": "", "zeilen": [], "spalten": 0, "bild": ""}
    vorschau = e.get("vorschau")
    if app == "malen" and pfad:
        k.update(art="bild", bild=_datei_url(pfad))
    elif isinstance(vorschau, list) and vorschau:
        zeilen = [[str(c) for c in z] if isinstance(z, list) else [str(z)] for z in vorschau[:VORSCHAU_ZEILEN]]
        spalten = max(len(z) for z in zeilen) or 1
        k.update(art="tabelle", spalten=spalten, zeilen=[z + [""] * (spalten - len(z)) for z in zeilen])
    elif isinstance(vorschau, str) and vorschau.strip():
        k.update(art="text", text=vorschau[:VORSCHAU_TEXT])
    return k


class ReiterLeiste(QObject):
    """Die Reiter des Office ohne eigene Darstellung – dieselben Aufrufe und Signale wie eine QTabBar
    (inkl. Auswahl rechts beim Schließen), gezeigt von OfficeKopf.qml."""

    currentChanged = Signal(int)
    tabCloseRequested = Signal(int)
    geaendert = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._reiter: list[dict] = []
        self._aktuell = -1

    def count(self) -> int:
        return len(self._reiter)

    def currentIndex(self) -> int:  # noqa: N802 – Name wie QTabBar
        return self._aktuell

    def addTab(self, text: str) -> int:  # noqa: N802
        self._reiter.append({"titel": text, "tipp": "", "bild": False})
        nr = len(self._reiter) - 1
        self.geaendert.emit()
        if self._aktuell < 0:
            self.setCurrentIndex(nr)
        return nr

    def setCurrentIndex(self, nr: int) -> None:  # noqa: N802
        if 0 <= nr < len(self._reiter) and nr != self._aktuell:
            self._aktuell = nr
            self.geaendert.emit()
            self.currentChanged.emit(nr)

    def removeTab(self, nr: int) -> None:  # noqa: N802
        if not 0 <= nr < len(self._reiter):
            return
        del self._reiter[nr]
        if nr == self._aktuell:
            self._aktuell = -1
            neu = nr if nr < len(self._reiter) else len(self._reiter) - 1
            if neu >= 0:
                self.setCurrentIndex(neu)
            else:
                self.currentChanged.emit(-1)
        elif nr < self._aktuell:
            self._aktuell -= 1
            self.currentChanged.emit(self._aktuell)
        self.geaendert.emit()

    def tabText(self, nr: int) -> str:  # noqa: N802
        return self._reiter[nr]["titel"] if 0 <= nr < len(self._reiter) else ""

    def tabToolTip(self, nr: int) -> str:  # noqa: N802
        return self._reiter[nr]["tipp"] if 0 <= nr < len(self._reiter) else ""

    def setTabText(self, nr: int, text: str) -> None:  # noqa: N802
        self._setzen(nr, titel=text)

    def setTabToolTip(self, nr: int, text: str) -> None:  # noqa: N802
        self._setzen(nr, tipp=text)

    def setTabIcon(self, nr: int, _icon) -> None:  # noqa: N802 – das einzige Symbol ist das von 🎨 Malen
        self._setzen(nr, bild=True)

    def setTabButton(self, *_):  # noqa: N802 – „Start“ hat ohnehin kein ✕
        pass

    def _setzen(self, nr: int, **werte) -> None:
        if 0 <= nr < len(self._reiter):
            self._reiter[nr].update(werte)
            self.geaendert.emit()

    def ansicht(self) -> list[dict]:
        return [{**r, "schliessbar": i > 0} for i, r in enumerate(self._reiter)]


class Bruecke(QObject):
    kopfGeaendert = Signal()
    startGeaendert = Signal()
    zuletztGeaendert = Signal()
    assistenzGeaendert = Signal()

    def __init__(self, fenster):
        super().__init__()
        self.fenster = fenster
        self.kugel_an = True
        self.gruss = "Was möchtest du machen?"
        self.eintraege: list[dict] = []
        self.suche = ""
        self.rettung = ""
        self._gesicht: tuple = (None, "")
        self._mal = _png_url(mal_icon(108))
        self._mal_klein = _png_url(mal_icon(32))

    # -- Eigenschaften für QML -----------------------------------------------------------
    def _kopf(self) -> dict:
        f = self.fenster
        return {"reiter": f.reiter.ansicht(), "aktuell": f.reiter.currentIndex(),
                "modus": getattr(f, "modus", "system"), "kugel": self.kugel_an,
                "modi": [{"key": m, "titel": OA.MODUS_TEXT[m]} for m in OA.MODI], "mal": self._mal_klein}

    def _start(self) -> dict:
        return {"gruss": self.gruss, "rettung": self.rettung, "leer": not self.eintraege}

    def _zuletzt(self) -> list:
        f = self.suche.strip().lower()
        return [karte(e) for e in self.eintraege if not f or f in Path(e["pfad"]).name.lower()]

    def _kacheln(self) -> list:
        return [{"app": app, "zeichen": z, "bild": self._mal if app == "malen" else "", "titel": t, "unter": u,
                 "von": APP_FARBEN[app][0], "bis": APP_FARBEN[app][1]} for z, t, u, app in KACHELN]

    def _assistenz(self) -> dict:
        p = getattr(self.fenster, "person", {})
        g, bild = p.get("geschlecht", ""), (p.get("bild", ""), p.get("name", ""))
        if bild != self._gesicht[0]:
            self._gesicht = (bild, _png_url(AS.gesicht(*bild, 62)))
        return {"titel": AS.rolle(g), "text": AS.einladung(g), "bild": self._gesicht[1]}

    def _aufgaben(self) -> list:
        return [AS.zeile(a) for a in getattr(self.fenster, "aufgaben", [])]

    assistenz = Property("QVariant", _assistenz, notify=assistenzGeaendert)
    aufgaben = Property("QVariant", _aufgaben, notify=assistenzGeaendert)
    kopf = Property("QVariant", _kopf, notify=kopfGeaendert)
    start = Property("QVariant", _start, notify=startGeaendert)
    zuletzt = Property("QVariant", _zuletzt, notify=zuletztGeaendert)
    kacheln = Property("QVariant", _kacheln, constant=True)

    def kopf_neu(self) -> None:
        self.kopfGeaendert.emit()

    # -- Kopfleiste ----------------------------------------------------------------------
    @Slot(int)
    def reiterWaehlen(self, nr: int) -> None:  # noqa: N802 – Name in QML
        self.fenster.reiter.setCurrentIndex(nr)

    @Slot(int)
    def reiterSchliessen(self, nr: int) -> None:  # noqa: N802
        self.fenster.reiter_schliessen(nr)

    @Slot(str)
    def modusSetzen(self, modus: str) -> None:  # noqa: N802
        self.fenster.aussehen_setzen(modus=modus)

    @Slot()
    def kugelUmschalten(self) -> None:  # noqa: N802
        self.kugel_an = not self.kugel_an
        self.fenster._kugel_zeigen(self.kugel_an)
        self.kopf_neu()

    # -- Startseite ----------------------------------------------------------------------
    def name_setzen(self, name: str) -> None:
        self.gruss = "Hey 😊 Was machen wir heute?" if not name else f"Was machen wir heute? · {name} ist dabei 💜"
        self.startGeaendert.emit()

    def auffrischen(self) -> None:
        try:
            self.eintraege = ablage.zuletzt(self.fenster.ordner)
        except Exception:
            self.eintraege = []
        self.zuletztGeaendert.emit()
        self.sicherungen_zeigen()

    def sicherungen_zeigen(self) -> None:
        f = self.fenster
        offen = {getattr(s, "_sicherung_id", None) for s in f._seiten()} if hasattr(f, "stapel") else set()
        try:
            alle = [e for e in SI.vorhanden(f.ordner) if Path(e["datei"]).stem not in offen]
        except OSError:
            alle = []
        self.rettung = ""
        if alle:
            namen = ", ".join(f"„{e.get('titel') or 'Dokument'}“" for e in alle[:3]) + (" …" if len(alle) > 3 else "")
            self.rettung = (f"🛟 Nicht gespeicherte Arbeit vom letzten Mal: {namen} – automatisch gesichert. "
                            "Wiederherstellen?")
        self.startGeaendert.emit()

    @Slot(str)
    def kachel(self, app: str) -> None:
        f = self.fenster
        if app == "planer":
            f.planer_oeffnen()
        elif app == "oeffnen":
            f.oeffnen_dialog()
        elif app in ("schreiben", "tabelle", "malen", "datenbank"):
            f.neu(app)

    @Slot()
    def aufgabeGeben(self) -> None:  # noqa: N802
        self.fenster.assistenz_oeffnen()

    @Slot(str)
    def aufgabeOeffnen(self, nr: str) -> None:  # noqa: N802
        self.fenster.assistenz_oeffnen(nr)

    @Slot(str)
    def aufgabeLoeschen(self, nr: str) -> None:  # noqa: N802
        self.fenster.aufgabe_loeschen(nr)

    @Slot(str)
    def suchen(self, text: str) -> None:
        self.suche = text
        self.zuletztGeaendert.emit()

    def _bekannt(self, pfad: str) -> dict | None:
        return next((e for e in self.eintraege if e["pfad"] == pfad), None)

    @Slot(str)
    def karteOeffnen(self, pfad: str) -> None:  # noqa: N802
        if (e := self._bekannt(pfad)) is not None:
            self.fenster.oeffnen(e["pfad"], e.get("app"))

    @Slot(str)
    def karteOrdner(self, pfad: str) -> None:  # noqa: N802
        if (e := self._bekannt(pfad)) is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(e["pfad"]).parent)))

    @Slot(str)
    def karteVergessen(self, pfad: str) -> None:  # noqa: N802
        if self._bekannt(pfad) is not None:
            try:
                ablage.vergessen(self.fenster.ordner, pfad)
            except Exception:
                pass
            self.auffrischen()

    @Slot()
    def ordnerOeffnen(self) -> None:  # noqa: N802
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.fenster.ordner))

    @Slot()
    def wiederherstellen(self) -> None:
        self.fenster.wiederherstellen()

    @Slot()
    def verwerfen(self) -> None:
        from office_fenster import sicherungen_verwerfen
        sicherungen_verwerfen(self.fenster)
        self.sicherungen_zeigen()

    @Slot("QVariantList")
    def ablegen(self, urls: list) -> None:
        """Hineingezogene Dateien öffnen – nur lokale, keine Netzwerkadressen."""
        for u in urls or []:
            url = u if isinstance(u, QUrl) else QUrl(str(u))
            if url.isLocalFile() and not url.host():
                self.fenster.oeffnen(url.toLocalFile())


class QuickTeil(QWidget):
    """Ein QML-Teil des Office als Widget; folgt Hell/Dunkel über farben_neu (office_aussehen.anwenden)."""

    def __init__(self, datei: str, bruecke: Bruecke, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.ansicht, self.warnungen = quickbasis.widget(quickbasis.qml_ordner() / datei, {"office": bruecke}, self)
        lay.addWidget(self.ansicht)

    def farben_neu(self) -> None:
        quickbasis.farben_setzen(self.ansicht)


class StartQuick(QuickTeil):
    """Startseite: App-Kacheln, „zuletzt benutzt“ als Karten, Suche, Rettung nach einem Absturz."""

    def __init__(self, fenster, bruecke: Bruecke):
        super().__init__(START_QML, bruecke)
        self.bruecke = bruecke
        bruecke.auffrischen()

    def name_setzen(self, name: str) -> None:
        self.bruecke.name_setzen(name)

    def assistenz_neu(self) -> None:
        self.bruecke.assistenzGeaendert.emit()

    def auffrischen(self) -> None:
        self.bruecke.auffrischen()

    def sicherungen_zeigen(self) -> None:
        self.bruecke.sicherungen_zeigen()


class OfficeQuick(OF.OfficeFenster):
    """Nemi Office mit Kopfleiste und Startseite in Qt Quick."""

    def _kopf_bauen(self) -> QWidget:
        self.warnungen: list[str] = []
        self.reiter = ReiterLeiste(self)
        self.reiter.currentChanged.connect(self._reiter_gewechselt)
        self.reiter.tabCloseRequested.connect(self.reiter_schliessen)
        self.k_modus = {}                          # Hell/Dunkel/System zeigt die Kopfleiste selbst
        self.bruecke = Bruecke(self)
        self.reiter.geaendert.connect(self.bruecke.kopf_neu)
        self.kopf = QuickTeil(KOPF_QML, self.bruecke, self)
        self.kopf.setFixedHeight(KOPF_HOEHE)
        self.warnungen += self.kopf.warnungen
        return self.kopf

    def _start_bauen(self) -> QWidget:
        start = StartQuick(self, self.bruecke)
        self.warnungen += start.warnungen
        return start

    def aussehen_setzen(self, modus: str | None = None, schema: str | None = None, speichern: bool = True) -> None:
        super().aussehen_setzen(modus, schema, speichern)
        self.bruecke.kopf_neu()

    def verbinden(self, leitung) -> None:
        """Erst nach geglücktem Aufbau mit der Sitzung verbinden (sonst bliebe die Leitung am Rückfall hängen)."""
        self.leitung = leitung
        if leitung is not None:
            leitung.ereignis.connect(self._ereignis)
            leitung.getrennt.connect(self._getrennt)
            leitung.senden({"op": "stand"})


def starten(dateien: list[str] | None = None) -> int:
    from gui_fenster import _dunkler_rahmen, app_vorbereiten
    leitung = OF._leitung()
    if leitung is None and not dateien:             # Desktop-Verknüpfung: die Sitzung öffnet es, mit OfficeAI
        import officelink
        if officelink.klick():
            return 0
    app = app_vorbereiten("NemiCLI.Office")
    fenster = None
    if not quickbasis.rueckfall_gewuenscht("office_fenster_alt"):
        try:
            neu = OfficeQuick(None)
            if neu.warnungen:
                quickbasis.vermerken("Office: Qt-Quick-Fenster nicht geladen, bisheriges: " + " | ".join(neu.warnungen)[:800])
                neu.deleteLater()
            else:
                neu.verbinden(leitung)
                fenster = neu
        except Exception as e:
            quickbasis.vermerken(f"Office: Qt-Quick-Fenster Fehler, bisheriges: {e}")
    if fenster is None:
        fenster = OF.OfficeFenster(leitung)
    import fensterlage
    fensterlage.anwenden(fenster, "NemiCLI.Office")
    _dunkler_rahmen(fenster)
    fenster.show()
    for d in dateien or []:
        if Path(d).is_file():
            fenster.oeffnen(d)
    return app.exec()
