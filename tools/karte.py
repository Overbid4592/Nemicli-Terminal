"""
karte.py - Karten aus OpenStreetMap für das Desktop-Fenster, ohne API-Schlüssel.

  Markierung  [[karte: Ort | ZOOM]] in einer Antwort; das Fenster zeigt dort eine Karte.
  Ortssuche   nominatim.openstreetmap.org/search    höchstens 1 Anfrage je Sekunde, Treffer im Speicher
  Kacheln     tile.openstreetmap.org/{z}/{x}/{y}.png auf der Platte zwischengespeichert (Cache/Kacheln, 14 Tage)

Jeder Abruf läuft in der Sitzung über webfetch._check (Allowlist, nur https) und den Netz-Zwang.
OSM-Nutzungsrichtlinie: eigener User-Agent, Zwischenspeicher, kein Massenabruf, Quellenangabe (zeigt das Fenster).
Markierung und Kartenrechnung brauchen kein Netz; httpx wird erst beim Abruf geladen.
"""

from __future__ import annotations

import math
import re
import threading
import time
from pathlib import Path

SUCHE_URL = "https://nominatim.openstreetmap.org/search"
KACHEL_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
OSM_SEITE = "https://www.openstreetmap.org/"
QUELLE = "© OpenStreetMap-Mitwirkende"
QUELLE_URL = "https://www.openstreetmap.org/copyright"
KACHEL = 256
MIN_ZOOM, MAX_ZOOM = 2, 19
KACHEL_ALTER_S = 14 * 86400
KACHELN_JE_AUFTRAG = 48                 # mehr fordert ein Fenster nie auf einmal an
FRAGE_MAX = 300
FRIST_S = 15.0
_TREFFER_MAX = 500

MARKE = re.compile(r"\[\[\s*karte\s*:\s*+([^\]\s][^\]\n]{0,299}?|(?<=\s))\s*\]\]", re.I)
_MARKE_OFFEN = re.compile(r"\[\[(?:[^\]\n]{0,300})\]?$")          # beim Streamen: noch unvollständig
_ZOOM = re.compile(r"^(.+?)\s*\|\s*(\d{1,2})\s*$", re.S)

# Wann die Anweisung zur Markierung mitgeht: nur bei Nachrichten, die nach Ort oder Karte klingen
WINK = re.compile(r"(?i)(\b(?:land|stadt|straßen|welt|wander)?karten?\b|\bmaps?\b|stadtplan|\blage\b|\badresse|"
                  r"\bwo (?:liegt|ist|sind|befindet|finde)|\broute\b|\bweg (?:nach|zu)|\bwie komme ich|"
                  r"\bin der nähe|\bumgebung)")
AUFTRAG = ("\n\n🗺 Karten: Möchte der Nutzer einen Ort, eine Adresse oder Gegend sehen, schreib ganz am "
           "Ende in eine eigene Zeile [[karte: Ort oder Adresse, so genau wie möglich | ZOOM]]. ZOOM ist "
           "optional: 5 Land, 8 Region, 11 Stadt, 14 Stadtteil, 16 Straße, 18 Haus. Höchstens eine Karte je "
           "Antwort, nie eine gemalte Karte. Die Markierung sieht der Nutzer nicht, er sieht die Karte.")


# --- Markierung ----------------------------------------------------------------------------------

def markierung(text: str) -> tuple[str, int | None] | None:
    """(Ort, Zoom oder None) der ersten Markierung."""
    m = MARKE.search(text or "")
    if not m:
        return None
    frage, zoom = m.group(1).strip(), None
    if (z := _ZOOM.match(frage)):
        frage, zoom = z.group(1).strip(), max(MIN_ZOOM, min(MAX_ZOOM, int(z.group(2))))
    frage = " ".join(frage.split())[:FRAGE_MAX]
    return (frage, zoom) if frage else None


def ohne_markierung(text: str, streamt: bool = False) -> str:
    """Text ohne Markierungen; beim Streamen fällt auch ein angefangenes „[[…“ am Ende weg."""
    t = MARKE.sub("", text or "")
    if streamt:
        t = _MARKE_OFFEN.sub("", t)
    return re.sub(r"\n{3,}", "\n\n", t).rstrip()


def lesbar(text: str) -> str:
    """Für das Terminal: Markierung als kurze Zeile."""
    def zeile(m: re.Match) -> str:
        k = markierung(m.group(0))
        return f"🗺 Karte: {k[0]}" if k else ""
    return MARKE.sub(zeile, text or "")


def auftrag(text: str) -> str:
    return AUFTRAG if WINK.search(text or "") else ""


# --- Kartenrechnung (Web-Mercator) ---------------------------------------------------------------

def welt(z: int) -> float:
    return KACHEL * 2 ** z


def zu_pixel(lat: float, lon: float, z: int) -> tuple[float, float]:
    s = math.sin(max(-85.0511, min(85.0511, lat)) * math.pi / 180)
    return (lon + 180) / 360 * welt(z), (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * welt(z)


def zu_grad(x: float, y: float, z: int) -> tuple[float, float]:
    n = math.pi - 2 * math.pi * y / welt(z)
    return 180 / math.pi * math.atan(math.sinh(n)), x / welt(z) * 360 - 180


def zoom_fuer(bbox, breite: int = 520, hoehe: int = 300) -> int:
    """Größter Zoom, bei dem die Fläche des Treffers [süd, nord, west, ost] in die Karte passt."""
    if not bbox or len(bbox) < 4:
        return 14
    s, n, w, o = bbox[:4]
    for z in range(17, MIN_ZOOM - 1, -1):
        ax, ay = zu_pixel(n, w, z)
        bx, by = zu_pixel(s, o, z)
        if abs(bx - ax) < breite and abs(by - ay) < hoehe:
            return z
    return MIN_ZOOM


def osm_link(lat: float, lon: float, zoom: int) -> str:
    return f"{OSM_SEITE}?mlat={lat:.5f}&mlon={lon:.5f}#map={zoom}/{lat:.5f}/{lon:.5f}"


def kachel_gueltig(z, x, y) -> bool:
    return (all(isinstance(v, int) and not isinstance(v, bool) for v in (z, x, y))
            and MIN_ZOOM <= z <= MAX_ZOOM and 0 <= x < 2 ** z and 0 <= y < 2 ** z)


# --- Abrufe (nur in der Sitzung) -----------------------------------------------------------------

_suche_sperre = threading.Lock()
_letzte_suche = [0.0]
_treffer: dict[str, dict | None] = {}
_kachel_sperre = threading.Lock()
_client = None


def _kopf() -> dict:
    import webfetch
    return {"User-Agent": webfetch._UA["User-Agent"], "Accept-Language": "de,en"}


def _abrufen(url: str, params: dict | None = None, max_bytes: int = 1 << 20):
    global _client
    import netzhilfe
    import webfetch
    if (fehler := webfetch._check(url)):
        raise PermissionError(fehler)
    if _client is None:
        _client = netzhilfe.GeteilterClient(timeout=FRIST_S, headers=_kopf(), follow_redirects=False)
    r = netzhilfe.abrufen(_client(), "GET", url, params=params, frist_s=FRIST_S, max_bytes=max_bytes)
    r.raise_for_status()
    return r


def suchen(frage: str) -> dict | None:
    """Erster Treffer {name, lat, lon, zoom} oder None."""
    frage = " ".join(str(frage or "").split())[:FRAGE_MAX]
    if not frage:
        return None
    schluessel = frage.casefold()
    with _suche_sperre:                              # Nominatim: höchstens 1 Anfrage je Sekunde
        if schluessel in _treffer:
            return _treffer[schluessel]
        warten = 1.05 - (time.monotonic() - _letzte_suche[0])
        if warten > 0:
            time.sleep(warten)
        try:
            daten = _abrufen(SUCHE_URL, {"q": frage, "format": "jsonv2", "limit": 1}).json()
        finally:
            _letzte_suche[0] = time.monotonic()
        t = daten[0] if isinstance(daten, list) and daten and isinstance(daten[0], dict) else None
        aus = None
        if t:
            bbox = [float(v) for v in t.get("boundingbox") or []][:4]
            aus = {"name": str(t.get("display_name") or frage)[:300], "lat": float(t["lat"]), "lon": float(t["lon"]),
                   "zoom": zoom_fuer(bbox)}
        if len(_treffer) >= _TREFFER_MAX:
            _treffer.clear()
        _treffer[schluessel] = aus
        return aus


def ordner() -> Path:
    import paths
    return paths.DATEN / "Cache" / "Kacheln"


def kachel_pfad(z: int, x: int, y: int) -> Path:
    return ordner() / str(z) / str(x) / f"{y}.png"


def kachel(z: int, x: int, y: int) -> Path:
    """Pfad der Kachel: aus dem Zwischenspeicher oder frisch von OSM."""
    if not kachel_gueltig(z, x, y):
        raise ValueError("Kachel außerhalb der Karte")
    datei = kachel_pfad(z, x, y)
    if datei.is_file() and time.time() - datei.stat().st_mtime < KACHEL_ALTER_S:
        return datei
    with _kachel_sperre:                             # nacheinander: kein Massenabruf
        if datei.is_file() and time.time() - datei.stat().st_mtime < KACHEL_ALTER_S:
            return datei
        try:
            roh = _abrufen(KACHEL_URL.format(z=z, x=x, y=y), max_bytes=2 << 20).content
        except Exception:
            if datei.is_file():                      # lieber eine alte Kachel als keine
                return datei
            raise
        if not roh.startswith(b"\x89PNG"):
            raise ValueError("keine PNG-Kachel")
        datei.parent.mkdir(parents=True, exist_ok=True)
        tmp = datei.with_suffix(".tmp")
        tmp.write_bytes(roh)
        tmp.replace(datei)
        return datei


def kacheln(z, liste) -> list[list]:
    """[[x, y, pfad], …] der gültigen Kacheln (höchstens KACHELN_JE_AUFTRAG). Nach dem ersten Fehler kommen nur
    noch Kacheln aus dem Zwischenspeicher – ohne Netz wartet der Auftrag nicht auf jede Kachel einzeln."""
    aus, netz = [], True
    for xy in list(liste or [])[:KACHELN_JE_AUFTRAG]:
        if not (isinstance(xy, (list, tuple)) and len(xy) == 2 and kachel_gueltig(z, *xy)):
            continue
        datei = kachel_pfad(z, *xy)
        try:
            if netz:
                datei = kachel(z, *xy)
            elif not datei.is_file():
                continue
        except Exception:
            netz = False
            if not datei.is_file():
                continue
        aus.append([xy[0], xy[1], str(datei)])
    return aus
