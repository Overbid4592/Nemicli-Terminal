"""Symbol in der Taskleiste (Infobereich) für den Hintergrund-Prozess.

Qt (QSystemTrayIcon, siehe oberflaeche.py). Das Schild wird zur Laufzeit gemalt: grün = Wache läuft, alles ruhig;
gelb = offene Alarme, noch niemand hat draufgeschaut; rot = die Persönlichkeit
hat etwas als ECHT eingestuft; grau = Wache gestoppt. Eine Zahl zeigt offene
Alarme. Läuft ein Scan, dreht sich im Schild ein Radarstrahl; der Hinweistext nennt den Fortschritt.

Menü: Status · NemiCLI öffnen · Berichte öffnen · Scans · (Kugel-Einträge) · Inventar
jetzt · Jetzt trainieren · Wache pausieren/fortsetzen · Beenden. Das Menü wird
beim Aufklappen frisch gebaut, damit Texte wie „pausieren/fortsetzen“ stimmen.
Läuft im GUI-Thread; `aktualisieren()`/`melden()` dürfen von überall kommen.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QConicalGradient, QFont, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from . import oberflaeche as O

def _system32(name: str) -> str:
    """Systemprogramm mit vollem Pfad: sonst suchte Windows zuerst im (beschreibbaren) Arbeitsordner."""
    import os
    return os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", name)


FARBEN = {"gruen": (63, 185, 80), "gelb": (210, 153, 34), "rot": (229, 72, 77), "grau": (110, 118, 129)}
STRAHL = (88, 196, 255)
BILDER = 16                      # Einzelbilder je Umdrehung
BILD_MS = 125                    # 8 Bilder je Sekunde: sichtbar, ohne die Taskleiste zu beschäftigen


def symbol(farbe: str = "gruen", zahl: int = 0, groesse: int = 64, bild: int = -1) -> QIcon:
    """Ein Schild mit Häkchen (oder Zahl) malen. `bild` ab 0: Radarstrahl in dieser Stellung (0 … BILDER-1)."""
    pix = QPixmap(groesse, groesse)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    f = QColor(*FARBEN.get(farbe, FARBEN["gruen"]))
    s = groesse / 64
    kontur = QPolygonF([QPointF(32 * s, 4 * s), QPointF(56 * s, 14 * s), QPointF(56 * s, 32 * s),
                        QPointF(50 * s, 48 * s), QPointF(32 * s, 60 * s), QPointF(14 * s, 48 * s),
                        QPointF(8 * s, 32 * s), QPointF(8 * s, 14 * s)])
    fuellung = QColor(f); fuellung.setAlpha(70)
    p.setBrush(fuellung)
    p.setPen(QPen(f, max(2.0, 4 * s), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPolygon(kontur)
    if bild >= 0:
        winkel = -360.0 * (bild % BILDER) / BILDER
        verlauf = QConicalGradient(QPointF(32 * s, 32 * s), winkel)
        for stelle, deckung in ((0.0, 255), (0.35, 60), (0.5, 0), (0.999, 0), (1.0, 255)):
            verlauf.setColorAt(stelle, QColor(*STRAHL, deckung))
        p.setBrush(verlauf)
        p.setPen(QPen(verlauf, max(2.0, 6 * s), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        p.drawPolygon(kontur)
    if zahl > 0:
        text = str(zahl) if zahl < 100 else "99+"
        p.setPen(QColor(255, 255, 255))
        p.setFont(QFont("Segoe UI", int((24 if zahl < 10 else 18) * s), QFont.Weight.Bold))
        p.drawText(QRectF(0, -2 * s, groesse, groesse), Qt.AlignmentFlag.AlignCenter, text)
    else:
        p.setPen(QPen(f, max(3.0, 6 * s), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline(QPolygonF([QPointF(21 * s, 32 * s), QPointF(29 * s, 40 * s), QPointF(44 * s, 24 * s)]))
    p.end()
    return QIcon(pix)


class Tray:
    def __init__(self, *, stand, aktion, install_ordner: Path, berichte: Path, extra_menue=None, oeffnen=None,
                 scans=None, pruefung=None):
        """stand(): dict mit farbe/zahl/text · aktion(name): Menüaktion ausführen ·
        extra_menue(): Liste (text|callable, callback) für weitere Einträge ·
        oeffnen(): NemiCLI-Fenster öffnen (auch in der exe, siehe kontextmenue.fenster_starten) ·
        scans(): dict mit laufend (Liste aus autoscan.laufende) und voll_wartet ·
        pruefung(): dict mit zahl (offene und unklare Alarme) und laeuft."""
        self._stand = stand
        self._nemicli = oeffnen
        self._aktion = aktion
        self._extra = extra_menue
        self.install = install_ordner
        self.berichte = berichte
        self._icon: QSystemTrayIcon | None = None
        self._menue: QMenu | None = None
        self._takt: QTimer | None = None
        self._letzt: tuple = ("", -1, False)
        self._scans = scans
        self._pruefung = pruefung
        self._dreh: QTimer | None = None
        self._bild = 0
        self._bilder: list[QIcon] = []

    # ------------------------------------------------------------- Menü

    def _menue_bauen(self) -> None:
        m = self._menue
        if m is None:
            return
        m.clear()
        s = self._stand()
        kopf = QAction(s.get("text", "🛡 NemiCLI-Wache"), m); kopf.setEnabled(False)
        m.addAction(kopf)
        self._pruef_menue(m)
        m.addSeparator()
        m.addAction("🛡 Wache-Fenster öffnen", lambda: self._aktion("wache_fenster"))
        m.addAction("NemiCLI öffnen", self._oeffnen)
        m.addAction("Berichte öffnen", lambda: self._ordner(self.berichte))
        if self._scans is not None:
            m.addSeparator()
            self._scan_menue(m)
        if self._extra:
            m.addSeparator()
            for text, cb in self._extra():
                m.addAction(text() if callable(text) else text, cb)
        m.addSeparator()
        m.addAction("Inventar jetzt scannen", lambda: self._aktion("inventar"))
        m.addAction("Modell jetzt trainieren", lambda: self._aktion("training"))
        m.addAction("Wache fortsetzen" if s.get("pausiert") else "Wache pausieren", lambda: self._aktion("pause"))
        m.addSeparator()
        m.addAction("Wache beenden", lambda: self._aktion("beenden"))

    def _pruef_menue(self, m: QMenu) -> None:
        """„Jetzt überprüfen“ direkt unter dem Stand – nur, wenn etwas offen oder unklar ist."""
        try:
            z = self._pruefung() if self._pruefung is not None else {}
        except Exception:
            return
        if z.get("laeuft"):
            a = QAction("⏳ Wird gerade überprüft …", m)
            a.setEnabled(False)
            m.addAction(a)
        elif z.get("zahl"):
            m.addAction(f"🔎 Jetzt überprüfen ({z['zahl']})", lambda: self._aktion("pruefen"))

    def _scan_stand(self) -> dict:
        try:
            return self._scans() if self._scans is not None else {}
        except Exception:
            return {}

    def _scan_menue(self, m: QMenu) -> None:
        z = self._scan_stand()
        laufend = {s["art"]: s for s in z.get("laufend") or []}
        for art, zeichen, name in (("voll", "🔍", "Vollscan"), ("schnell", "⚡", "Schnellscan")):
            s = laufend.get(art)
            if s is None:
                weiter = art == "voll" and z.get("voll_wartet")
                m.addAction(f"{zeichen} {name} {'fortsetzen' if weiter else 'starten'}",
                            lambda a=art: self._aktion(f"scan_start:{a}"))
                continue
            kopf = QAction(f"{zeichen} {s['text']}{' – pausiert' if s['pausiert'] else ''}", m)
            kopf.setEnabled(False)
            m.addAction(kopf)
            m.addAction(f"      {'▶ Weiter' if s['pausiert'] else '⏸ Pausieren'}",
                        lambda a=art, p=s["pausiert"]: self._aktion(f"scan_{'weiter' if p else 'pause'}:{a}"))
            m.addAction("      ⏹ Anhalten", lambda a=art: self._aktion(f"scan_stopp:{a}"))

    def _oeffnen(self) -> None:
        if self._nemicli is not None:
            self._nemicli()
            return
        cmd = self.install / "nemicli.cmd"
        try:
            if cmd.exists():
                subprocess.Popen([_system32("cmd.exe"), "/c", "start", "", str(cmd)], cwd=str(Path.home()))
            else:
                subprocess.Popen([_system32("cmd.exe"), "/c", "start", "", "python", str(self.install / "main.py")],
                                 cwd=str(Path.home()))
        except OSError:
            pass

    @staticmethod
    def _ordner(pfad: Path) -> None:
        try:
            pfad.mkdir(parents=True, exist_ok=True)
            os.startfile(str(pfad))
        except OSError:
            pass

    # ------------------------------------------------------------- Stand

    def aktualisieren(self) -> None:
        O.im_gui(self._aktualisieren)

    def _aktualisieren(self) -> None:
        if self._icon is None:
            return
        s = self._stand()
        laufend = self._scan_stand().get("laufend") or []
        dreht = any(not x["pausiert"] for x in laufend)
        key = (s.get("farbe", "gruen"), int(s.get("zahl", 0)), dreht)
        if key != self._letzt:
            self._letzt = key
            self._bilder = [symbol(*key[:2], bild=i) for i in range(BILDER)] if dreht else []
            self._icon.setIcon(self._bilder[self._bild] if dreht else symbol(*key[:2]))
        if self._dreh is not None and dreht != self._dreh.isActive():
            self._dreh.start() if dreht else self._dreh.stop()
        text = str(s.get("text", "NemiCLI-Wache"))
        if laufend:
            text = " · ".join(x["text"] + (" (pausiert)" if x["pausiert"] else "") for x in laufend) + "\n" + text
        self._icon.setToolTip(text[:127])

    def _drehen(self) -> None:
        if self._icon is not None and self._bilder:
            self._bild = (self._bild + 1) % BILDER
            self._icon.setIcon(self._bilder[self._bild])

    def melden(self, titel: str, text: str) -> None:
        def _m():
            if self._icon is not None:
                self._icon.showMessage(titel[:60], text[:250], QSystemTrayIcon.MessageIcon.Information, 6000)
        O.im_gui(_m)

    def _klick(self, grund) -> None:
        if grund == QSystemTrayIcon.ActivationReason.Trigger:      # Linksklick = Wache-Fenster
            self._aktion("wache_fenster")

    # ------------------------------------------------------------- Laufen

    def starten(self) -> None:
        """Symbol anlegen – nach oberflaeche.anwendung(), im GUI-Thread. Blockiert nicht."""
        O.anwendung()
        self._icon = QSystemTrayIcon(symbol())
        self._icon.setToolTip("NemiCLI-Wache")
        self._menue = QMenu()
        self._menue.aboutToShow.connect(self._menue_bauen)
        self._icon.setContextMenu(self._menue)
        self._icon.activated.connect(self._klick)
        self._icon.show()
        self._dreh = QTimer(); self._dreh.setInterval(BILD_MS); self._dreh.timeout.connect(self._drehen)
        self._takt = QTimer(); self._takt.setInterval(5000); self._takt.timeout.connect(self._aktualisieren)
        self._takt.start()
        self._aktualisieren()

    def stop(self) -> None:
        def _s():
            for t in (self._takt, self._dreh):
                if t is not None:
                    t.stop()
            if self._icon is not None:
                self._icon.hide()
        O.im_gui(_s)
