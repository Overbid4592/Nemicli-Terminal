"""fensterlage.py – Größe und Lage der Fenster merken (Einstellungen/fensterlage.json).

`anwenden()` steht vor dem ersten show(): Es holt die gespeicherte Lage (mit Maximiert und Bildschirm; Qt rückt
Fenster von abgesteckten Bildschirmen zurück ins Bild) und merkt danach jede Änderung. Ohne gespeicherte Lage wird
nur die Startgröße auf den Bildschirm begrenzt. Ist dasselbe Fenster schon einmal offen, übernimmt das zweite nur
die Größe – sonst läge es genau auf dem ersten.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QLockFile, QObject, Qt, QTimer
from PySide6.QtGui import QGuiApplication

MERKEN_MS = 700
SPERRE_WARTEN_S = 1.0
RAND = 48                       # Platz für Titelleiste und Fensterrand
_offen: dict[str, QLockFile] = {}      # Fenster, deren Platz dieser Prozess belegt


def datei() -> Path:
    import config
    return config._FILE.with_name("fensterlage.json")


def _lesen() -> dict:
    from atomar import json_lesen
    try:
        return json_lesen(datei(), {}, dict)
    except OSError:
        return {}


def _platz_belegen(name: str) -> bool:
    """True, wenn kein anderer Prozess dieses Fenster offen hat."""
    if name in _offen:
        return True
    pfad = datei().with_name(f".{name}.offen")
    pfad.parent.mkdir(parents=True, exist_ok=True)
    sperre = QLockFile(str(pfad))
    sperre.setStaleLockTime(0)              # nur ein beendeter Prozess gibt den Platz frei, nicht die Zeit
    if not sperre.tryLock(0) and sperre.error() == QLockFile.LockError.LockFailedError:
        return False
    _offen[name] = sperre
    return True


def _begrenzen(fenster, breite: int, hoehe: int) -> None:
    schirm = fenster.screen() or QGuiApplication.primaryScreen()
    if schirm is not None:
        frei = schirm.availableGeometry()
        breite, hoehe = min(breite, frei.width() - RAND // 2), min(hoehe, frei.height() - RAND)
    fenster.resize(max(1, breite), max(1, hoehe))


class _Merker(QObject):
    def __init__(self, fenster, name: str):
        super().__init__(fenster)
        self.fenster, self.name = fenster, name
        self.takt = QTimer(self, singleShot=True, interval=MERKEN_MS, timeout=self.speichern)
        fenster.installEventFilter(self)

    def eventFilter(self, _objekt, ev) -> bool:  # noqa: N802
        t = ev.type()
        if t in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.WindowStateChange):
            if self.fenster.isVisible():
                self.takt.start()
        elif t == QEvent.Type.Close:
            self.takt.stop()
            self.speichern()
        return False

    def speichern(self) -> None:
        f = self.fenster
        if f.isMinimized() or f.isFullScreen():
            return
        g = f.normalGeometry() if f.isMaximized() else f.geometry()
        wert = {"lage": base64.b64encode(bytes(f.saveGeometry())).decode("ascii"),
                "breite": g.width(), "hoehe": g.height()}
        try:
            from atomar import dateisperre, text_schreiben
            ziel = datei()
            with dateisperre(ziel.with_name(ziel.name + ".lock"), SPERRE_WARTEN_S) as frei:
                if not frei:
                    return                      # belegt: die nächste Änderung oder das Schließen speichert
                from atomar import json_lesen
                alle = json_lesen(ziel, {}, dict)
                if alle.get(self.name) != wert:
                    text_schreiben(ziel, json.dumps({**alle, self.name: wert}, ensure_ascii=False, indent=1))
        except Exception:
            pass                                # Beigabe: ohne gemerkte Lage öffnet das Fenster wie vorgesehen


def merken(fenster, name: str) -> None:
    """Ab jetzt jede Änderung merken (auch für ein im Betrieb neu aufgebautes Fenster)."""
    if getattr(fenster, "_lage_merker", None) is None:
        fenster._lage_merker = _Merker(fenster, name)


def nach_vorne(fenster) -> None:
    """Fenster zeigen und nach vorn holen; ein maximiertes bleibt maximiert (showNormal() verkleinerte es)."""
    fenster.setWindowState(fenster.windowState() & ~Qt.WindowState.WindowMinimized)
    fenster.show()
    fenster.raise_()
    fenster.activateWindow()


def anwenden(fenster, name: str) -> None:
    """Vor dem ersten show(): gespeicherte Lage holen und ab jetzt merken."""
    try:
        wert = _lesen().get(name)
        wert = wert if isinstance(wert, dict) else {}
        allein = _platz_belegen(name)
        geholt = allein and bool(wert.get("lage")) and fenster.restoreGeometry(
            QByteArray(base64.b64decode(str(wert["lage"]))))
        if not geholt:
            _begrenzen(fenster, int(wert.get("breite") or fenster.width()), int(wert.get("hoehe") or fenster.height()))
    except Exception:
        pass
    merken(fenster, name)
