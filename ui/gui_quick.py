"""gui_quick.py – NemiCLI-Fenster (/gui) mit Seitenleiste, Kopf (Chat | Work), Begrüßung und den Seiten Galerie,
Skills, Persönlichkeiten und Einstellungen in Qt Quick (ui/qml/GuiLeiste.qml, GuiKopf.qml, GuiGruss.qml,
GuiVorschlaege.qml, GuiSeiten.qml).

Der Chatverlauf bleibt aus gui_fenster: Antworten sind Markdown aus dem Modell, das Markdown (QTextBrowser) ohne HTML
und ohne nachgeladene Ressourcen setzt; dazu die Eingabe mit Anhängen, Nachfragen, Fortschritt und Web-Karten.
Python reicht fertige Ansichten hinein, ein Klick meldet nur eine Kennung zurück, die hier gegen die gezeigten Daten
geprüft wird. Rückfall: Config `gui_fenster_alt` oder ein QML-Fehler.
"""
from __future__ import annotations

import re

from PySide6.QtCore import Property, QObject, QPointF, QUrl, Signal, Slot
from PySide6.QtGui import QPainter, QRadialGradient
from PySide6.QtWidgets import QVBoxLayout, QWidget

import design
import gui_fenster as GF
import quickbasis

LEISTE_QML, KOPF_QML, GRUSS_QML, VORSCHLAEGE_QML, SEITEN_QML = (
    "GuiLeiste.qml", "GuiKopf.qml", "GuiGruss.qml", "GuiVorschlaege.qml", "GuiSeiten.qml")
SEITEN = ("chat", "galerie", "skills", "personas", "einstellungen")
OEFFNEN = ("musik", "charaktere", "apps")
_LOKALES_BILD = re.compile(r"^[A-Za-z]:[\\/]")          # nur Laufwerkspfade: ein Netzpfad löst eine Anmeldung aus


def _buchstabe(name: str, vorgabe: str = "N") -> str:
    return (name.strip() or vorgabe)[:1].upper()


def einstell_karte(e: dict) -> dict:
    befehl = str(e.get("befehl") or "")
    return {"befehl": befehl, "titel": str(e.get("titel") or ""), "erklaerung": str(e.get("erklaerung") or ""),
            "optionen": [{"wert": str(o.get("wert")), "text": str(o.get("text") or o.get("wert")),
                          "aktiv": bool(o.get("aktiv")), "tipp": f"{befehl} {o.get('wert')}"}
                         for o in e.get("optionen") or [] if isinstance(o, dict)]}


class Bruecke(QObject):
    leisteGeaendert = Signal()
    seiteGeaendert = Signal()
    kopfGeaendert = Signal()
    grussGeaendert = Signal()
    galerieGeaendert = Signal()
    skillsGeaendert = Signal()
    personasGeaendert = Signal()
    einstellungenGeaendert = Signal()

    def __init__(self, fenster):
        super().__init__()
        self.fenster = fenster
        self._leiste = {"name": "NemiCLI", "buchstabe": "N", "modell": "", "offen": True}
        self._seite = "chat"
        self._kopf = {"modus": "chat", "status": "", "speicher": {"an": False, "anteil": 0.0, "text": "",
                                                                  "farbe": "", "tipp": ""}}
        self._gruss = {"modus": "chat", "gruss": "", "name": "NemiCLI", "buchstabe": "N", "vorschlaege": []}
        self._galerie = {"bilder": [], "info": ""}
        self._skills = {"liste": [], "status": ""}
        self._personas: list[dict] = []
        self._einst_roh: list[dict] = []
        self._einst = {"status": "", "einfach": [], "profi": [], "profi_offen": False, "leer": True}

    leiste = Property("QVariant", lambda self: self._leiste, notify=leisteGeaendert)
    seite = Property(str, lambda self: self._seite, notify=seiteGeaendert)
    kopf = Property("QVariant", lambda self: self._kopf, notify=kopfGeaendert)
    gruss = Property("QVariant", lambda self: self._gruss, notify=grussGeaendert)
    galerie = Property("QVariant", lambda self: self._galerie, notify=galerieGeaendert)
    skills = Property("QVariant", lambda self: self._skills, notify=skillsGeaendert)
    personas = Property("QVariant", lambda self: self._personas, notify=personasGeaendert)
    einstellungen = Property("QVariant", lambda self: self._einst, notify=einstellungenGeaendert)

    # -- von Python ----------------------------------------------------------------------
    def leiste_setzen(self, **werte) -> None:
        self._leiste = {**self._leiste, **werte}
        self.leisteGeaendert.emit()

    def seite_setzen(self, name: str) -> None:
        if name != self._seite:
            self._seite = name
            self.seiteGeaendert.emit()

    def kopf_setzen(self, **werte) -> None:
        self._kopf = {**self._kopf, **werte}
        self.kopfGeaendert.emit()

    def gruss_setzen(self, modus: str, name: str) -> None:
        neu = {"modus": modus, "gruss": GF.ChatSeite.gruss_fuer(modus, name), "name": name,
                       "buchstabe": _buchstabe(name),
                       "vorschlaege": [{"nr": i, "zeichen": z, "text": t}
                                       for i, (z, t) in enumerate(GF.VORSCHLAEGE.get(modus, []))]}
        if neu != self._gruss:                         # jeder Zustand der Sitzung ruft das – nur Änderungen zeigen
            self._gruss = neu
            self.grussGeaendert.emit()

    def galerie_fuellen(self, bilder: list[str]) -> None:
        bilder = [b for b in bilder if isinstance(b, str) and _LOKALES_BILD.match(b)]
        self._galerie = {"bilder": [{"pfad": b, "url": QUrl.fromLocalFile(b).toString()} for b in bilder],
                         "info": (f"{len(bilder)} Bilder aus dem Ordner „Bilder“" if bilder else
                                  "Noch keine Bilder – im Chat „Male mir …“ schreiben.")}
        self.galerieGeaendert.emit()

    def skills_fuellen(self, skills: list, selbst: bool) -> None:
        self._skills = {
            "status": ("Selbst anlegen: an – ohne Prüffenster, der Skill-Wächter passt auf" if selbst
                       else "Selbst anlegen: aus – jeder Skill geht durchs Prüffenster")
            + "   ·   im Terminal: /skills selbst an|aus",
            "liste": [{"kennung": str(d.get("kennung") or ""), "name": str(d.get("name") or d.get("kennung") or ""),
                       "beschreibung": str(d.get("beschreibung") or ""), "wann": str(d.get("wann") or "–"),
                       "fuer_alle": bool(d.get("fuer_alle"))} for d in skills if isinstance(d, dict)]}
        self.skillsGeaendert.emit()

    def personas_fuellen(self, personas: list) -> None:
        self._personas = [{"key": str(d.get("key") or ""), "name": str(d.get("name") or d.get("key") or ""),
                           "kurz": str(d.get("kurz") or ""), "aktiv": bool(d.get("aktiv")),
                           "buchstabe": _buchstabe(str(d.get("name") or ""), "?")}
                          for d in personas if isinstance(d, dict)]
        self.personasGeaendert.emit()

    def einstellungen_fuellen(self, eintraege: list, gemeldet: str = "") -> None:
        self._einst_roh = [e for e in eintraege or [] if isinstance(e, dict)]
        self._einst_zeigen(gemeldet)

    def _einst_zeigen(self, status: str) -> None:
        self._einst = {**self._einst, "status": status, "leer": not self._einst_roh,
                       "einfach": [einstell_karte(e) for e in self._einst_roh if e.get("bereich") != "profi"],
                       "profi": [einstell_karte(e) for e in self._einst_roh if e.get("bereich") == "profi"]}
        self.einstellungenGeaendert.emit()

    # -- Klicks aus QML ------------------------------------------------------------------
    @Slot(str)
    def waehlen(self, name: str) -> None:
        if name in SEITEN:
            self.fenster.seite(name)

    @Slot()
    def neuerChat(self) -> None:  # noqa: N802 – Name in QML
        self.fenster.seite("chat", neu=True)

    @Slot(str)
    def oeffnen(self, was: str) -> None:
        if was in OEFFNEN:
            self.fenster.leitung.senden({"op": "oeffnen", "was": was})

    @Slot()
    def profil(self) -> None:
        self.fenster.profil_oeffnen()

    @Slot(bool)
    def leisteOffen(self, auf: bool) -> None:  # noqa: N802
        self.fenster.leiste_umschalten(bool(auf))

    @Slot(str)
    def modus(self, wert: str) -> None:
        if wert in ("chat", "work") and wert != self.fenster.modus_wert:
            self.fenster.modus(wert)

    @Slot(int)
    def vorschlag(self, nr: int) -> None:
        liste = GF.VORSCHLAEGE.get(self.fenster.modus_wert, [])
        if 0 <= nr < len(liste):
            self.fenster.chat.vorschlag_nehmen(liste[nr][1])

    @Slot(str)
    def bild(self, pfad: str) -> None:
        if any(b["pfad"] == pfad for b in self._galerie["bilder"]):
            self.fenster.bild_gross(pfad)

    @Slot(str)
    def persona(self, key: str) -> None:
        if key and any(p["key"] == key for p in self._personas):
            self.fenster.leitung.senden({"op": "persona", "key": key})

    @Slot(str)
    def skill(self, kennung: str) -> None:
        if kennung and any(s["kennung"] == kennung for s in self._skills["liste"]):
            self.fenster.leitung.senden({"op": "skill", "kennung": kennung})

    @Slot()
    def skillNeu(self) -> None:  # noqa: N802
        self.fenster.skill_neu()

    @Slot(str, str)
    def einstellung(self, befehl: str, wert: str) -> None:
        angeboten = any(e.get("befehl") == befehl and any(str(o.get("wert")) == wert for o in e.get("optionen") or []
                                                          if isinstance(o, dict))
                        for e in self._einst_roh)
        if angeboten:
            self._einst_zeigen(f"⏳ {befehl} {wert} …")
            self.fenster.leitung.senden({"op": "einstellung", "befehl": befehl, "wert": wert})

    @Slot()
    def profiUmschalten(self) -> None:  # noqa: N802
        self._einst["profi_offen"] = not self._einst["profi_offen"]
        self._einst_zeigen(self._einst["status"])


class QuickTeil(QWidget):
    """Ein QML-Teil des Fensters als Widget (Kontext `gui` = die Brücke)."""

    def __init__(self, datei: str, bruecke: Bruecke, parent=None, durchsichtig: bool = True):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.bruecke = bruecke
        self.ansicht, self.warnungen = quickbasis.widget(quickbasis.qml_ordner() / datei, {"gui": bruecke}, self,
                                                         durchsichtig=durchsichtig)
        lay.addWidget(self.ansicht)


class LeisteQuick(QuickTeil):
    def __init__(self, bruecke: Bruecke, parent=None):
        super().__init__(LEISTE_QML, bruecke, parent, durchsichtig=False)

    def zustand(self, z: dict) -> None:
        name = str((z.get("persona") or {}).get("name") or "NemiCLI")
        self.bruecke.leiste_setzen(name=name, buchstabe=_buchstabe(name), modell=str(z.get("model") or ""))


class _Seite:
    """Seite im QML-Stapel mit der Aufruf-Form der Widget-Seiten: fuellen(…)."""

    def __init__(self, fuellen):
        self.fuellen = fuellen


class ChatQuick(GF.ChatSeite):
    """Chat aus gui_fenster; Gruß und Vorschläge des leeren Chats sind QML."""

    def _gruss_bauen(self) -> QWidget:
        f = self.fenster
        teil = f._teil(QuickTeil(GRUSS_QML, f._bruecke()))
        teil.setFixedHeight(round(210 * design.faktor()))
        return teil

    def _vorschlaege_bauen(self) -> QWidget:
        f = self.fenster
        teil = f._teil(QuickTeil(VORSCHLAEGE_QML, f._bruecke()))
        teil.setFixedHeight(round(136 * design.faktor()))
        return teil

    def begruessung(self, modus: str, name: str) -> None:
        self.fenster._bruecke().gruss_setzen(modus, name)


class GuiQuick(GF.Fenster):
    """NemiCLI-Fenster: Rahmen und Seiten in Qt Quick, Chatverlauf und Eingabe aus gui_fenster."""

    def _bruecke(self) -> Bruecke:
        if not hasattr(self, "bruecke"):
            self.warnungen: list[str] = []
            self.bruecke = Bruecke(self)
        return self.bruecke

    def _teil(self, teil: QuickTeil) -> QuickTeil:
        self.warnungen += teil.warnungen
        return teil

    # -- Bau-Haken -----------------------------------------------------------------------
    def _leiste_bauen(self) -> QWidget:
        leiste = self._teil(LeisteQuick(self._bruecke(), self))
        leiste.setFixedWidth(min(360, max(250, round(264 * design.faktor()))))
        return leiste

    def _kopf_bauen(self) -> QWidget:
        self.kopf = self._teil(QuickTeil(KOPF_QML, self._bruecke(), self))
        self.kopf.setFixedHeight(round(56 * design.faktor()))
        return self.kopf

    def _chat_bauen(self) -> GF.ChatSeite:
        return ChatQuick(self)

    def _seiten_bauen(self) -> list[QWidget]:
        b = self._bruecke()
        self.seiten = self._teil(QuickTeil(SEITEN_QML, b))
        self.galerie = _Seite(b.galerie_fuellen)
        self.skills = _Seite(b.skills_fuellen)
        self.personas = _Seite(b.personas_fuellen)
        self.einstellungen = _Seite(b.einstellungen_fuellen)
        return [self.seiten]

    def _seite_zeigen(self, name: str) -> None:
        if name not in SEITEN:
            raise KeyError(name)
        self.stapel.setCurrentWidget(self.chat if name == "chat" else self.seiten)
        self._bruecke().seite_setzen(name)

    def _status_setzen(self, text: str) -> None:
        self._bruecke().kopf_setzen(status=text)

    # -- Aktionen ------------------------------------------------------------------------
    def leiste_umschalten(self, auf: bool) -> None:
        self.leiste.setVisible(auf)
        self._bruecke().leiste_setzen(offen=auf)

    def modus(self, wert: str) -> None:
        super().modus(wert)
        self._bruecke().kopf_setzen(modus=wert)

    def _speicher_zeigen(self, token) -> None:
        """Balken des Einlese-Speichers; ohne Embedding-Modell (None) unsichtbar."""
        if token is None:
            self._bruecke().kopf_setzen(speicher={"an": False, "anteil": 0.0, "text": "", "farbe": "", "tipp": ""})
            return
        import einlesen
        t = min(int(token), einlesen.VOLL)
        self._bruecke().kopf_setzen(speicher={
            "an": True, "anteil": t / einlesen.VOLL, "text": einlesen.zeichen(t).strip(), "farbe": einlesen.farbe(t),
            "tipp": f"Einlese-Speicher: {einlesen.kurz(t)}. /einlesen arbeitet ihn ab."})

    def paintEvent(self, _):
        # dasselbe Leuchten wie gui_fenster.Fenster; die QML-Teile darüber sind durchsichtig
        p = QPainter(self)
        w, h = self.width(), self.height()
        licht = QRadialGradient(QPointF(w * 0.78, -h * 0.12), max(w, h) * 0.62)
        licht.setColorAt(0.0, GF.farbe("cyan", 30))
        licht.setColorAt(0.5, GF.farbe("lila", 12))
        licht.setColorAt(1.0, GF.farbe("grund", 0))
        p.fillRect(self.rect(), licht)


def starten() -> int:
    app = GF.app_vorbereiten()
    leitung = GF.leitung_oeffnen()
    if leitung is None:
        return 1
    fenster = None
    if not quickbasis.rueckfall_gewuenscht("gui_fenster_alt"):
        try:
            neu = GuiQuick(leitung)
            if neu.warnungen:
                quickbasis.vermerken("GUI: Qt-Quick-Fenster nicht geladen, bisheriges: "
                                     + " | ".join(neu.warnungen)[:800])
                for signal, ziel in ((leitung.ereignis, neu.ereignis), (leitung.getrennt, neu.getrennt)):
                    try:
                        signal.disconnect(ziel)
                    except (RuntimeError, TypeError):
                        pass
                neu.deleteLater()
            else:
                fenster = neu
        except Exception as e:
            quickbasis.vermerken(f"GUI: Qt-Quick-Fenster Fehler, bisheriges: {e}")
    if fenster is None:
        fenster = GF.Fenster(leitung)
    GF._dunkler_rahmen(fenster)
    fenster.show()
    return app.exec()
