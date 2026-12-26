"""scan_fenster.py – eigenes Fenster der Wache für Schnell- und Vollscan (`--scanfenster schnell|voll`).

Eigener Prozess: läuft weiter, wenn NemiCLI oder das Wache-Fenster zu sind. Zeigt den Stand aus dem Wache-Ordner und
bedient den Scan über wache.scanlauf (Starten, Pause, Weiter, Stopp). Je Scan-Art gibt es höchstens ein Fenster;
ein zweiter Aufruf holt das offene nach vorn. Aussehen in ui/qml/ScanFenster.qml.
"""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path
from fehlertext import klar

QML_DATEI = "ScanFenster.qml"
TAKT_MS = 700
TITEL = {"schnell": ("⚡", "Schnellscan"), "voll": ("🔍", "Vollscan")}
SCHRITTE = {"prozesse": "Laufende Programme", "system": "Autostart, Dienste, Aufgaben, Treiber, Netz",
            "dateien": "Startbares in Temp, Downloads und Autostart-Ordnern"}


def _dauer(sekunden: float) -> str:
    s = max(0, int(sekunden))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


def _zahl(wert) -> int:
    try:
        return int(wert or 0)
    except (TypeError, ValueError):
        return 0


def _tausend(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def ansicht(art: str, z: dict, laeuft: bool, pausiert: bool, jetzt: float | None = None, anzeige=None) -> dict:
    """Alles, was das Fenster zeigt – reine Daten, ohne Qt."""
    jetzt = time.time() if jetzt is None else jetzt
    zeichen, titel = TITEL[art]
    phase = str(z.get("phase") or "")
    zustand = ("pausiert" if pausiert else "laeuft") if laeuft else (
        phase if phase in ("fertig", "abgebrochen", "fehler") else "bereit")
    kopf = {"laeuft": "Scan läuft …", "pausiert": "Pausiert", "fertig": "Fertig ✓", "abgebrochen": "Angehalten",
            "fehler": "Fehler", "bereit": "Bereit"}[zustand]
    start = float(z.get("start") or 0)
    ende = float(z.get("ende") or 0) if zustand not in ("laeuft", "pausiert") else jetzt
    zeit = _dauer(ende - start) if start and ende else "–"
    e = z.get("ergebnis") or {}
    anteil = -1.0
    if art == "schnell":
        gerade = (f"Schritt {_zahl(z.get('schritt')) or 1} von 3: {SCHRITTE.get(phase, phase)}"
                  + (f" · {z['teil']}" if z.get("teil") else "")) if laeuft else ""
        if laeuft:
            anteil = ((_zahl(z.get("schritt")) or 1) - 1) / 3
        zahlen = [("Geprüft", _tausend(_zahl(z.get("geprueft"))), "text"), ("Vergangene Zeit", zeit, "text")]
        if zustand == "fertig":
            zahlen += [("🔴 Rot", str(_zahl(e.get("rot"))), "fehler" if _zahl(e.get("rot")) else "text"),
                       ("🟡 Gelb", str(_zahl(e.get("gelb"))), "warn" if _zahl(e.get("gelb")) else "text"),
                       ("Neue Alarme", str(_zahl(e.get("alarme"))), "text")]
    else:
        gerade = (anzeige(z) if anzeige else "") if laeuft else ""
        if laeuft and phase == "liste" and z.get("belegt"):
            anteil = min(0.99, _zahl(z.get("bytes")) / max(1, _zahl(z.get("belegt"))))
        elif laeuft and phase == "code" and z.get("code_gesamt"):
            anteil = _zahl(z.get("code_fertig")) / max(1, _zahl(z.get("code_gesamt")))
        zahlen = [("Dateien", _tausend(_zahl(z.get("dateien"))), "text"),
                  ("Fingerabdrücke", f"{_tausend(_zahl(z.get('code_fertig')))} von "
                                     f"{_tausend(_zahl(z.get('code_gesamt')))}" if z.get("code_gesamt") else "–", "text"),
                  ("Vergangene Zeit", zeit, "text")]
    if zustand == "fertig" and start:
        unter = f"Fertig am {time.strftime('%d.%m. um %H:%M', time.localtime(ende))}."
    elif zustand == "abgebrochen":
        unter = "Angehalten." + (" „Starten“ macht dort weiter." if art == "voll" else "")
    elif zustand == "fehler":
        unter = f"⚠ {z.get('fehlertext', '')}"[:200]
    elif zustand == "bereit":
        unter = ("Prüft in Sekunden bis Minuten, wo sich Schadcode gern festsetzt." if art == "schnell" else
                 "Liest jede Datei auf allen Laufwerken – dauert Stunden, läuft leise im Hintergrund.")
    else:
        unter = gerade
    funde = []
    if art == "schnell" and zustand == "fertig":
        for f in (e.get("funde") or [])[:6]:
            funde.append({"text": f"{'🔴' if f.get('ampel') == 'rot' else '🟡'} {f.get('art', '')} „{f.get('name', '')}“",
                          "unter": f"{f.get('pfad', '')} – {f.get('grund', '')}"})
    knoepfe = ([("pause", "⏸  Pause"), ("stopp", "⏹  Stopp")] if zustand == "laeuft" else
               [("weiter", "▶  Weiter"), ("stopp", "⏹  Stopp")] if zustand == "pausiert" else
               [("starten", "▶  Starten")] + ([("bericht", "📄  Bericht öffnen")] if z.get("bericht") else []))
    return {"art": art, "zeichen": zeichen, "titel": titel, "zustand": zustand, "kopf": kopf, "unter": unter,
            "anteil": anteil, "zahlen": [{"titel": t, "wert": w, "farbe": f} for t, w, f in zahlen],
            "funde": funde, "mehr": max(0, len(e.get("funde") or []) - len(funde)) if funde else 0,
            "knoepfe": [{"was": w, "text": t} for w, t in knoepfe], "bericht": str(z.get("bericht") or "")}


def _bruecke_klasse():
    from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

    class Bruecke(QObject):
        geaendert = Signal()

        def __init__(self, art: str):
            super().__init__()
            self.art = art
            self._stand: dict = {}
            self._meldung = self._gezeigt = ""
            self.neu()
            self._takt = QTimer(self)
            self._takt.timeout.connect(self.neu)
            self._takt.start(TAKT_MS)

        def _hol(self):
            return {**self._stand, "meldung": self._meldung}

        stand = Property("QVariant", _hol, notify=geaendert)

        @Slot()
        def neu(self) -> None:
            from wache import scanlauf
            m = scanlauf.modul(self.art)
            neu = ansicht(self.art, m.stand_lesen(), m.laeuft() is not None, scanlauf.pausiert(self.art),
                          anzeige=getattr(m, "anzeige", None))
            if neu != self._stand or self._meldung != self._gezeigt:      # Meldung kann aus einem Faden kommen
                self._stand, self._gezeigt = neu, self._meldung
                self.geaendert.emit()

        def _melden(self, text: str) -> None:
            self._meldung = self._gezeigt = text
            self.geaendert.emit()

        @Slot(str)
        def knopf(self, was: str) -> None:
            from wache import scanlauf
            if was == "starten":
                self._melden("⏳ Startet …")

                def los():
                    try:
                        self._meldung = scanlauf.starten(self.art)
                    except Exception as exc:
                        self._meldung = f"⚠ Start fehlgeschlagen: {klar(exc)}"
                threading.Thread(target=los, daemon=True, name=f"scan-{self.art}").start()
            elif was in ("pause", "weiter"):
                self._melden(scanlauf.pausieren(self.art, was == "pause"))
            elif was == "stopp":
                self._melden(scanlauf.anhalten(self.art))
            elif was == "bericht" and self._stand.get("bericht") and os.path.isfile(self._stand["bericht"]):
                os.startfile(self._stand["bericht"])          # noqa: S606 – eigener Bericht, Standardprogramm
            self.neu()

    return Bruecke


def fenster_bauen(art: str):
    import quickbasis
    bruecke = _bruecke_klasse()(art)
    zeichen, titel = TITEL[art]
    fenster, warnungen = quickbasis.huelle(quickbasis.qml_ordner() / QML_DATEI, {"scan": bruecke},
                                           f"Nemi Wache – {titel}", (860, 560), (760, 500))
    fenster.bruecke = bruecke
    return fenster, warnungen


def _einzeln(art: str, fenster) -> object | None:
    """Ein Fenster je Scan-Art: läuft schon eins, holt es sich nach vorn, und dieses endet (None)."""
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    name = f"NemiCLI.Scan.{art}"
    s = QLocalSocket()
    s.connectToServer(name)
    if s.waitForConnected(300):
        s.write(b"vorne")
        s.waitForBytesWritten(300)
        s.disconnectFromServer()
        return None
    QLocalServer.removeServer(name)
    server = QLocalServer()
    server.listen(name)

    def vorne():
        while (v := server.nextPendingConnection()) is not None:
            v.disconnectFromServer()
        fenster.showNormal()
        fenster.raise_()
        fenster.activateWindow()
    server.newConnection.connect(vorne)
    return server


def starten(art: str) -> int:
    if art not in TITEL:
        return 2
    from gui_fenster import _dunkler_rahmen, app_vorbereiten
    app = app_vorbereiten(f"NemiCLI.Scan.{art}")
    fenster, warnungen = fenster_bauen(art)
    if warnungen:
        import quickbasis
        quickbasis.vermerken("Scan-Fenster nicht geladen: " + " | ".join(warnungen)[:800])
        return 1
    server = _einzeln(art, fenster)
    if server is None:
        return 0
    fenster._einzeln = server
    import fensterlage
    fensterlage.anwenden(fenster, f"NemiCLI.Scan.{art}")
    _dunkler_rahmen(fenster)
    fenster.show()
    return app.exec()


def oeffnen(art: str) -> None:
    """Scan-Fenster als eigenen Prozess öffnen (oder das offene nach vorn holen)."""
    import fensterprozess
    import paths
    if getattr(sys, "frozen", False):
        befehl = [str(paths.exe_ohne_fenster()), "--scanfenster", art]
    else:
        py = Path(sys.executable)
        fensterlos = py.with_name("pythonw.exe")
        befehl = [str(fensterlos if fensterlos.is_file() else py), str(Path(paths.INSTALL) / "main.py"),
                  "--scanfenster", art]
    fensterprozess.starten(befehl, cwd=str(paths.INSTALL))
