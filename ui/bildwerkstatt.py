"""bildwerkstatt.py – 🎨 Bild-Werkstatt (/pic, /atelier, /lora, /kugel motive): ein Fenster mit den Reitern 🎨 Malen,
🖼 Galerie, 🔮 Motive, 🧬 LoRA und 📸 LoRA-Bilder.

Malen ist das Krea-Atelier (atelier_quick), Galerie das Raster aller Bilder (galerie_quick), Motive die Kugel-Motive
(motive_quick), LoRA die LoRA-Werkstatt (lora_quick), LoRA-Bilder die Serien zum Trainieren (serie_quick); sie liegen übereinander in einem Stapel. Es gibt einen Prozess und eine Leitung zur Sitzung: jede Seite bekommt eine
Weiche, die ihre Aufträge mit {"bereich": …} etikettiert und nur die Ereignisse ihres Bereichs weitergibt.
Ereignisse ohne Etikett gelten dem ganzen Fenster („vorne“ mit Reiter). Fällt das Qt-Quick-Fenster einer Seite aus
(Config `atelier_fenster_alt` / `galerie_fenster_alt` / `motive_fenster_alt` / `lora_fenster_alt` oder QML-Fehler), steht dort das bisherige
Widget.
"""
from __future__ import annotations

import quickbasis
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from design import FARBE

REITER = ("malen", "galerie", "motive", "lora", "serie")
TITEL = "NemiCLI – Bild-Werkstatt"
REITER_TEXT = {"malen": ("Malen", "🎨"), "galerie": ("Galerie", "🖼"), "motive": ("Motive", "🔮"), "lora": ("LoRA", "🧬"),
               "serie": ("LoRA-Bilder", "📸")}


class Weiche(QObject):
    """Leitung einer Seite: gleiche Schnittstelle wie gui_fenster.Leitung, aber nur für einen Bereich."""
    ereignis = Signal(object)
    getrennt = Signal()

    def __init__(self, leitung, name: str):
        super().__init__()
        self.leitung = leitung
        self.name = name

    def senden(self, auftrag: dict) -> None:
        self.leitung.senden({**auftrag, "bereich": self.name})


def _malen_bauen(weiche):
    import atelier_fenster as AF
    import atelier_quick as AQ
    if not quickbasis.rueckfall_gewuenscht("atelier_fenster_alt"):
        try:
            neu = AQ.AtelierQuick()
            if not neu.warnungen:
                neu.verbinden(weiche)
                return neu
            quickbasis.vermerken("Bild-Werkstatt Malen: Qt Quick nicht geladen, bisheriges: "
                                 + " | ".join(neu.warnungen)[:800])
            neu.deleteLater()
        except Exception as e:
            quickbasis.vermerken(f"Bild-Werkstatt Malen: Qt-Quick-Fehler, bisheriges: {e}")
    return AF.AtelierFenster(weiche)


def _galerie_bauen(weiche):
    import galerie_quick as GQ
    if not quickbasis.rueckfall_gewuenscht("galerie_fenster_alt"):
        try:
            neu, warnungen = GQ.bauen(weiche)
            if not warnungen:
                return neu
            quickbasis.vermerken("Bild-Werkstatt Galerie: Qt Quick nicht geladen, bisheriges: "
                                 + " | ".join(warnungen)[:800])
            neu.deleteLater()
        except Exception as e:
            quickbasis.vermerken(f"Bild-Werkstatt Galerie: Qt-Quick-Fehler, bisheriges: {e}")
    return GQ.GalerieWidget(weiche)


def _motive_bauen(weiche):
    import motive_quick as MQ
    if not quickbasis.rueckfall_gewuenscht("motive_fenster_alt"):
        try:
            neu, warnungen = MQ.bauen(weiche)
            if not warnungen:
                return neu
            quickbasis.vermerken("Bild-Werkstatt Motive: Qt Quick nicht geladen, bisheriges: "
                                 + " | ".join(warnungen)[:800])
            neu.deleteLater()
        except Exception as e:
            quickbasis.vermerken(f"Bild-Werkstatt Motive: Qt-Quick-Fehler, bisheriges: {e}")
    return MQ.MotiveWidget(weiche)


def _lora_bauen(weiche):
    import lora_quick as LQ
    from lora_fenster import LoraFenster
    if not quickbasis.rueckfall_gewuenscht("lora_fenster_alt"):
        try:
            neu, warnungen = LQ.fenster_bauen(weiche)
            if not warnungen:
                return neu
            quickbasis.vermerken("Bild-Werkstatt LoRA: Qt Quick nicht geladen, bisheriges: "
                                 + " | ".join(warnungen)[:800])
            neu.deleteLater()
        except Exception as e:
            quickbasis.vermerken(f"Bild-Werkstatt LoRA: Qt-Quick-Fehler, bisheriges: {e}")
    return LoraFenster(weiche)


def _serie_bauen(weiche):
    import serie_quick as SQ
    try:
        neu, warnungen = SQ.bauen(weiche)
        if not warnungen:
            return neu
        quickbasis.vermerken("Bild-Werkstatt LoRA-Bilder: Qt Quick nicht geladen: " + " | ".join(warnungen)[:800])
        neu.deleteLater()
    except Exception as e:
        quickbasis.vermerken(f"Bild-Werkstatt LoRA-Bilder: Qt-Quick-Fehler: {e}")
    return SQ.ersatz()


class BildWerkstatt(QWidget):
    def __init__(self, leitung, reiter: str = "malen"):
        super().__init__()
        from gui_fenster import Knopf
        self.setObjectName("bildwerkstatt")
        self.setWindowTitle(TITEL)
        self.setStyleSheet(f"QWidget#bildwerkstatt {{ background: {FARBE['grund']}; }}")
        self.resize(1600, 1020)
        self.weichen = {name: Weiche(leitung, name) for name in REITER}
        leitung.ereignis.connect(self._verteilen)                    # vor den Seiten: ihr Start-Auftrag antwortet
        leitung.getrennt.connect(self._getrennt)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        kopf = QHBoxLayout()
        kopf.setContentsMargins(14, 8, 14, 4)
        kopf.setSpacing(6)
        self.knoepfe = {}
        for name in REITER:
            text, symbol = REITER_TEXT[name]
            k = Knopf(text, symbol)
            k.clicked.connect(lambda _=False, n=name: self.zeigen(n))
            kopf.addWidget(k)
            self.knoepfe[name] = k
        kopf.addStretch(1)
        lay.addLayout(kopf)

        self.stapel = QStackedWidget()
        self.seiten = {"malen": _malen_bauen(self.weichen["malen"]), "galerie": _galerie_bauen(self.weichen["galerie"]),
                       "motive": _motive_bauen(self.weichen["motive"]), "lora": _lora_bauen(self.weichen["lora"]),
                       "serie": _serie_bauen(self.weichen["serie"])}
        for name in REITER:
            self.stapel.addWidget(self.seiten[name])
        lay.addWidget(self.stapel, 1)
        motive = getattr(self.seiten["motive"], "bruecke", None)
        if motive is not None and hasattr(self.seiten["malen"], "angehalten"):
            self.seiten["malen"].angehalten.connect(motive.anhalten)
        for name in ("galerie", "serie"):
            seite = getattr(self.seiten[name], "bruecke", None)
            if seite is not None and hasattr(seite, "loraGewuenscht"):
                seite.loraGewuenscht.connect(self._lora_aus)
        self.zeigen(reiter)

    def _lora_aus(self, pfade: list) -> None:
        """Ausgewählte Bilder (Galerie, LoRA-Bilder) werden die Auswahl im Reiter LoRA."""
        seite = getattr(self.seiten["lora"], "bruecke", self.seiten["lora"])
        if hasattr(seite, "nur_diese"):
            seite.nur_diese(pfade)
        elif hasattr(seite, "dazu"):
            seite.dazu(pfade)
        self.zeigen("lora")

    def zeigen(self, reiter: str) -> None:
        reiter = reiter if reiter in REITER else "malen"
        if reiter in ("galerie", "motive") and self.stapel.currentWidget() is not self.seiten[reiter]:
            self.weichen[reiter].senden({"op": "liste"})           # neu Gemaltes, Urteile, Änderungen aus dem Chat
        self.stapel.setCurrentWidget(self.seiten[reiter])
        self.seiten[reiter].setFocus()
        for name, k in self.knoepfe.items():
            k.aktiv = name == reiter
            k.update()

    def reiter(self) -> str:
        return next(n for n, s in self.seiten.items() if s is self.stapel.currentWidget())

    def _verteilen(self, ev: dict) -> None:
        weiche = self.weichen.get(ev.get("bereich"))
        if weiche is not None:
            weiche.ereignis.emit(ev)
        elif "bereich" not in ev and ev.get("t") == "vorne":
            self.zeigen(str(ev.get("reiter") or ""))
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def _getrennt(self) -> None:
        for weiche in self.weichen.values():
            weiche.getrennt.emit()

    def keyPressEvent(self, e):  # noqa: N802
        """ESC aus dem LoRA-, Galerie- oder Motive-Reiter hält das Malen an, auch das der Motive (im Malen-Reiter fängt das Atelier ESC
        selbst; die Galerie nimmt ESC zuerst für Großansicht und Auswahl)."""
        if e.key() == Qt.Key.Key_Escape and self.reiter() == "serie" and hasattr(self.seiten["serie"], "bruecke"):
            self.seiten["serie"].bruecke.stoppen()
            return
        if e.key() == Qt.Key.Key_Escape and hasattr(self.seiten["malen"], "_anhalten"):
            self.seiten["malen"]._anhalten()
            return
        super().keyPressEvent(e)


def starten(argumente: list[str] | None = None) -> int:
    from gui_fenster import _dunkler_rahmen, app_vorbereiten, leitung_oeffnen
    app = app_vorbereiten("NemiCLI.Bildwerkstatt")
    leitung = leitung_oeffnen("/pic")
    if leitung is None:
        return 1
    reiter = next((a for a in argumente or [] if a in REITER), "malen")
    fenster = BildWerkstatt(leitung, reiter)
    import fensterlage
    fensterlage.anwenden(fenster, "NemiCLI.Bildwerkstatt")
    _dunkler_rahmen(fenster)
    fenster.show()
    return app.exec()
