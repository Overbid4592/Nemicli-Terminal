"""siegel.py - SHA-256 der Dateien, die die Wache selbst schreibt.

Die Wache merkt sich in ihrer Datenbank (Tabelle meta) die SHA-256 der zuletzt selbst geschriebenen Stände
einer Datei. Beim Laden zählt nur ein Stand, den sie selbst geschrieben hat; ein fremd getauschter Stand wird
nicht geladen und meldet Alarm WS-001. Die letzten MAX_STAENDE bleiben gültig, damit ein Zurückdrehen auf eine
eigene Vorversion (`/wache ml zurueck`) weiter geht.

Die Liste ist unterschrieben (ausweis.py). Im Schlüsselordner steht je Datenbank und Siegelname, dass das Siegel
eingerichtet ist: Fehlt die Liste danach oder passt ihre Unterschrift nicht, gilt jeder Stand als fremd.
Übernommen wird ein vorhandener Stand nur beim allerersten Lauf eines Siegels; eine Liste aus der Zeit vor den
Unterschriften wird dabei einmal unterschrieben. Ohne lesbaren Schlüssel ist nichts bestätigt ('ohne').
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time

from . import ausweis

REGEL = "WS-001"
MAX_STAENDE = 8
EINGERICHTET = "wache_siegel.json"
_lock = threading.RLock()


def _kennung(db) -> str:
    return hashlib.sha256(os.path.normcase(os.path.abspath(str(db or ""))).encode("utf-8")).hexdigest()[:16]


def _eingerichtet() -> dict:
    return ausweis.lesen(ausweis._ordner() / EINGERICHTET)


def _eingerichtet_schreiben(daten: dict) -> None:
    pfad = ausweis._ordner() / EINGERICHTET
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_name(f"{pfad.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(daten, indent=1), encoding="utf-8")
    os.replace(tmp, pfad)


def vergessen(db) -> None:
    """Nach einem vollen Zurücksetzen: Die Siegel dieser Datenbank beginnen von vorn."""
    with _lock:
        alt = _eingerichtet()
        neu = {k: v for k, v in alt.items() if not k.startswith(_kennung(db) + ":")}
        if neu != alt:
            _eingerichtet_schreiben(neu)


def sha256(daten: bytes) -> str:
    return hashlib.sha256(daten).hexdigest()


class Siegel:
    def __init__(self, speicher, name: str):
        self.speicher = speicher
        self.schluessel = f"siegel:{name}"

    @property
    def _eintrag(self) -> str:
        return f"{_kennung(getattr(self.speicher, 'pfad', ''))}:{self.schluessel}"

    def _einrichten(self) -> None:
        with _lock:
            d = _eingerichtet()
            if self._eintrag not in d:
                _eingerichtet_schreiben({**d, self._eintrag: time.time()})

    def _schreiben(self, liste: list[str]) -> None:
        text = json.dumps(liste[-MAX_STAENDE:])
        u = ausweis.unterschrift(self.schluessel, text)
        if u:
            self.speicher.meta_setzen(self.schluessel, json.dumps({"staende": text, "unterschrift": u}))
            self._einrichten()

    def _staende(self) -> tuple[str, list[str]]:
        """('ok' | 'neu' | 'fremd' | 'ohne', gemerkte Stände)"""
        if ausweis.schluessel() is None:
            return "ohne", []
        roh = self.speicher.meta(self.schluessel, "") or ""
        try:
            d = json.loads(roh) if roh else None
            if isinstance(d, dict) and ausweis.gilt(self.schluessel, str(d.get("staende")), d.get("unterschrift")):
                self._einrichten()
                return "ok", [str(x) for x in json.loads(d["staende"])]
        except (ValueError, TypeError):
            d = {}
        if self._eintrag in _eingerichtet() or isinstance(d, dict):
            return "fremd", []
        if d:                                          # Liste aus der Zeit vor den Unterschriften
            alt = [str(x) for x in d] if isinstance(d, list) else []
            self._schreiben(alt)
            return "ok", alt
        return "neu", []

    def merken(self, digest: str) -> None:
        """Einen selbst geschriebenen Stand festhalten (der jüngste steht hinten)."""
        self._schreiben([d for d in self._staende()[1] if d != digest] + [digest])

    def pruefen(self, digest: str) -> str:
        """'ok' (eigener Stand), 'neu' (erster Lauf, noch nichts gemerkt), 'fremd' oder 'ohne' (kein Schlüssel)."""
        stand, liste = self._staende()
        return stand if stand != "ok" else "ok" if digest in liste else "fremd"
