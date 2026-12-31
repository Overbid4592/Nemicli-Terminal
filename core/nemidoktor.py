"""Nemi-Doktor: zwei kleine lernende Modelle merken, wenn NemiCLI sich anders verhält als sonst.

  Werte-Doktor    Abstand zu gewohnten Minuten (Nachbarn) über Speicher, Fäden, Fehler, Tempo, Startzeit
  Ablauf-Doktor   zählt, welcher Schritt auf welche zwei davor folgt (Laden, Runde, Werkzeug, Stille …)

Beide ergänzen die festen Prüfungen (fehlerwaechter, kontrollzentrum.befunde) und ändern nichts selbst. Gespeichert
werden nur Zahlen und die festen Schrittnamen aus SCHRITTE, keine Texte: eine Datei je Start unter
Debugbericht/doktor. Gelernt wird aus früheren Starts, nie aus dem laufenden – ein schleichender Fehler würde sonst
zum Normalbild. Läuft nur im Hauptprogramm und nur mit Debugbericht; Config `nemidoktor` false schaltet ab.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

import debugbericht as D

TAKT_S = 60
LERNEN_NACH_S = 180                   # erst nach dem Start, damit er nicht bremst
LERNEN_ALLE_S = 6 * 3600
STARTS_MAX = 80                       # so viele Dateien (Starts) bleiben
MINUTEN_AB, STARTS_AB, TAGE_AB = 600, 5, 3      # vorher urteilt der Werte-Doktor nicht
SCHRITTE_AB = 300                     # vorher urteilt der Ablauf-Doktor nicht
UPDATE_MINUTEN = 60                   # so lange nach einem Versionswechsel nur mitlernen
SPERRE_TAGE = 3                       # auffällige Minuten lernt er erst danach mit – dann ist es das neue Normal
RANG_WERTE, RANG_ABLAUF = 0.99, 0.995
P_SELTEN = 0.02
DAUER_MIN = 3                         # so viele Minuten hintereinander auffällig
SELTENE_MAX, SELTENE_S = 3, 600       # so viele seltene Schritte in dieser Zeit = auffällig
NACHKLANG_S = 1800                    # so lange bleibt ein Hinweis nach dem letzten Auftreten stehen
FRISCH_S = 600                        # Tempo- und Startwerte gelten so lange
STILL_S = 300                         # Runde oder Laden ohne weiteren Schritt
FENSTER_S = 1800                      # Zeitraum für das Speicher-Wachstum
VERGLEICH_AB = 30                     # so viele Vergleichswerte braucht ein Grund

# (Muster im Debugbericht, Schritt, Anzeige). Der erste Treffer gilt; anderes bleibt unbeachtet.
SCHRITTE = tuple((re.compile(m), s, t) for m, s, t in (
    (r"^Start fertig", "gestartet", "Start fertig"),
    (r"^Modellwechsel", "modellwechsel", "Modellwechsel"),
    (r"^Modell laden", "modell_laden", "Modell wird geladen"),
    (r"^Modell geladen", "modell_da", "Modell geladen"),
    (r"^(Modell|llama\.cpp) entladen", "modell_weg", "Modell entladen"),
    (r"^Sprachmodell für das Bild in den RAM", "modell_ram", "Modell in den Arbeitsspeicher"),
    (r"^Sprachmodell zurück auf die GPU", "modell_gpu", "Modell zurück auf die Grafikkarte"),
    (r"^Anfrage:", "anfrage", "Anbieter antwortet"),
    (r"^Gedächtnissuche fertig", "suche", "Gedächtnissuche fertig"),
    (r"^Gedächtnissuche läuft noch", "suche_langsam", "Gedächtnissuche dauert"),
    (r"^Werkzeug .* …$", "werkzeug", "Werkzeug beginnt"),
    (r"^Werkzeug .* fertig \(", "werkzeug_fertig", "Werkzeug fertig"),
    (r"^FEHLER Werkzeug", "werkzeug_fehler", "Fehler in einem Werkzeug"),
    (r"^Hintergrund-Aufgabe .* fertig", "aufgabe_fertig", "Hintergrund-Aufgabe fertig"),
    (r"^Hintergrund-Aufgabe .* gescheitert", "aufgabe_fehler", "Hintergrund-Aufgabe gescheitert"),
    (r"^Bildmotor: .* von der Platte", "bild_laden", "Bildmodell wird geladen"),
    (r"^Bildmotoren entladen", "bild_weg", "Bildmodell entladen"),
    (r"^Bildbeschreiber geladen", "auge_da", "Bildbeschreiber geladen"),
    (r"^Bildbeschreiber entladen", "auge_weg", "Bildbeschreiber entladen"),
    (r"^Stimme geladen", "stimme_da", "Stimme geladen"),
    (r"^Stimme freigegeben", "stimme_weg", "Stimme freigegeben"),
    (r"^Embedding-Modell geladen", "suchmodell_da", "Such-Modell geladen"),
    (r"^Embedding-Modell entladen", "suchmodell_weg", "Such-Modell entladen"),
    (r"^⚠ Bremse", "bremse", "Oberfläche hakt"),
    (r"^⚠ BEFUND", "befund", "Befund des Fehler-Wächters"),
    (r"^FEHLER", "fehler", "Fehler"),
    (r"^@runde an", "runde", "Runde beginnt"),
    (r"^@runde aus", "runde_ende", "Runde fertig"),
    (r"^@stopp", "stopp", "Runde abgebrochen"),
    (r"^@still runde", "runde_still", "minutenlang nichts, obwohl eine Runde läuft"),
    (r"^@still laden", "laden_still", "Laden kommt nicht zum Ende"),
))
NAMEN = [s for _, s, _ in SCHRITTE]
ANZEIGE = {s: t for _, s, t in SCHRITTE}
NUMMER = {s: i for i, s in enumerate(NAMEN)}
UNGUT = {"werkzeug_fehler", "aufgabe_fehler", "bremse", "befund", "fehler", "runde_still", "laden_still"}

# Messwert: (Name, Anzeige, Einheit, Richtung, Abstand absolut, Abstand anteilig, nur gleiches Modell vergleichen)
WERTE = (
    ("privat", "Arbeitsspeicher", "MB", 1, 500, 0.15, False),
    ("wachstum", "Speicher wächst in 30 Minuten um", "MB", 1, 300, 0.25, False),
    ("vram", "Grafikspeicher", "MB", 1, 500, 0.10, True),
    ("faeden", "Hintergrund-Fäden", "", 1, 20, 0.25, False),
    ("griffe", "offene Windows-Griffe", "", 1, 500, 0.25, False),
    ("fehler", "Fehler in 10 Minuten", "", 1, 2, 0.5, False),
    ("bremsen", "Haken der Oberfläche in 10 Minuten", "", 1, 2, 0.5, False),
    ("start", "Startzeit", "s", 1, 3, 0.5, False),
    ("antwort", "Wartezeit auf den Anbieter", "s", 1, 3, 0.5, True),
    ("tempo", "Schreibtempo", "Token/s", -1, 2, 0.25, True),
)
ACHSEN = [w[0] for w in WERTE] + ["geladen"]


def schritt(text: str) -> str | None:
    zeile = text.split("\n", 1)[0]
    return next((s for m, s, _ in SCHRITTE if m.search(zeile)), None)


def an() -> bool:
    try:
        import config
        return D.an() and bool(config.load().get("nemidoktor", True))
    except Exception:
        return False


def ordner() -> Path:
    return D.ordner() / "doktor"


# ---------------------------------------------------------------------------
# Werte-Doktor
# ---------------------------------------------------------------------------

def _matrix(zeilen: list[dict], mitte=None):
    """Zeilen → Zahlen; fehlende Werte werden zur Mitte der Achse und sind damit unauffällig."""
    import numpy as np
    X = np.array([[float("nan") if z.get(a) is None else float(z[a]) for a in ACHSEN] for z in zeilen], dtype=np.float64)
    if mitte is None:
        mitte = np.array([float(np.median(s[~np.isnan(s)])) if (~np.isnan(s)).any() else 0.0 for s in X.T])
    return np.where(np.isnan(X), mitte, X), mitte


class WerteDoktor:
    """Nachbarn statt Isolation Forest: Der Wald trennt nur innerhalb des Gelernten, ein Wert weit jenseits davon
    fällt bei ihm ins selbe Blatt wie der bisher höchste."""

    def __init__(self) -> None:
        self._stand = None

    @property
    def bereit(self) -> bool:
        return self._stand is not None

    def lernen(self, zeilen: list[dict]) -> None:
        from wache.nachbarn import Nachbarn
        from wache.wald import Skalierer
        X, mitte = _matrix(zeilen)
        sk = Skalierer().anpassen(X)
        self._stand = (sk, Nachbarn().anpassen(sk.anwenden(X)), mitte, list(zeilen))

    def rang(self, zeile: dict) -> float:
        sk, nachbarn, mitte, _ = self._stand
        return float(nachbarn.rang(sk.anwenden(_matrix([zeile], mitte)[0]))[0])

    def gruende(self, zeile: dict) -> list[tuple[str, str]]:
        """[(Achse, Satz)]: Werte, die in die schlechte Richtung deutlich über alles Gewohnte hinausgehen."""
        import numpy as np
        raus = []
        for achse, anzeige, einheit, richtung, absolut, anteil, je_modell in WERTE:
            wert = zeile.get(achse)
            if wert is None:
                continue
            alt = [z[achse] for z in self._stand[3] if z.get(achse) is not None and z.get("geladen") == zeile.get("geladen")
                   and (not je_modell or z.get("modell") == zeile.get("modell"))]
            if len(alt) < VERGLEICH_AB:
                continue
            rand = float(np.quantile(alt, 0.995 if richtung > 0 else 0.005))
            if richtung * (wert - rand) > max(absolut, anteil * abs(rand)):
                raus.append((achse, f"{anzeige} {wert:.0f} {einheit}".rstrip()
                             + f" (sonst um {float(np.median(alt)):.0f}, {'höchstens' if richtung > 0 else 'mindestens'} {rand:.0f})"))
        return raus

    def pruefen(self, zeile: dict) -> list[tuple[str, str]]:
        return self.gruende(zeile) if self.bereit and self.rang(zeile) >= RANG_WERTE else []


# ---------------------------------------------------------------------------
# Ablauf-Doktor
# ---------------------------------------------------------------------------

class AblaufDoktor:
    def __init__(self) -> None:
        self._z = None
        self._h: tuple[int, ...] = ()
        self._seltene: deque[tuple[float, str]] = deque()

    @property
    def bereit(self) -> bool:
        return self._z is not None

    def lernen(self, folgen: list[list[str]]) -> None:
        """Der jüngste Teil der Starts dient nur zum Eichen."""
        from wache.schrittzaehler import Zaehler
        roh = [[NUMMER[s] for s in f if s in NUMMER] for f in folgen]
        paare = [(ids, [True] * len(ids)) for ids in roh if len(ids) > 1]
        eichen = max(1, len(paare) // 5)
        self._z = Zaehler(len(NAMEN)).lernen(paare[:-eichen]).eichen(paare[-eichen:])

    def weiter(self, name: str, jetzt: float) -> list[tuple[str, str]]:
        """Ein Schritt weiter; auffällig ist ein seltener unguter Schritt oder eine Häufung seltener."""
        nr, h = NUMMER[name], self._h
        self._h = (*h, nr)[-2:]
        if not self.bereit or not h:
            return []
        if self._z.p(h, nr) > P_SELTEN or self._z.rang(h, nr) < RANG_ABLAUF:
            return []
        if name in UNGUT:
            return [("schritt:" + name, f"nach „{ANZEIGE[NAMEN[h[-1]]]}“ kam „{ANZEIGE[name]}“ – das ist sonst fast nie so")]
        if not self._z.allgemein.get(nr):                    # zum ersten Mal benutzt, z. B. eine neue Funktion
            return []
        self._seltene.append((jetzt, name))
        while self._seltene and jetzt - self._seltene[0][0] > SELTENE_S:
            self._seltene.popleft()
        if len(self._seltene) < SELTENE_MAX:
            return []
        namen = ", ".join(dict.fromkeys(f"„{ANZEIGE[n]}“" for _, n in self._seltene))
        self._seltene.clear()
        return [("haeufung", f"mehrere ungewohnte Schritte kurz nacheinander: {namen}")]


# ---------------------------------------------------------------------------
# Gespeicherte Starts
# ---------------------------------------------------------------------------

def lesen(pfad: Path) -> dict:
    """{"minuten": [...], "schritte": [...]} eines Starts; kaputte Zeilen (Absturz beim Schreiben) fallen weg."""
    minuten, schritte = [], []
    try:
        for z in pfad.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(z)
            except ValueError:
                continue
            if isinstance(e, dict) and isinstance(e.get("w"), dict):
                minuten.append(e["w"])
            elif isinstance(e, dict) and e.get("s") in NUMMER:
                schritte.append(e["s"])
    except OSError:
        pass
    return {"minuten": minuten, "schritte": schritte}


def _starts(ausser: Path | None = None) -> list[Path]:
    try:
        return sorted(p for p in ordner().glob("start_*.jsonl") if p != ausser)
    except OSError:
        return []


class Doktor:
    def __init__(self, pfad: Path | None = None) -> None:
        self.werte, self.ablauf = WerteDoktor(), AblaufDoktor()
        self.pfad = pfad or ordner() / f"start_{datetime.now():%Y-%m-%d_%H-%M-%S}_{os.getpid()}.jsonl"
        self._eingang: deque[tuple[float, str]] = deque(maxlen=5000)
        self._tempo: tuple[float, float] | None = None
        self._antwort: tuple[float, float] | None = None
        self._start: tuple[float, float] | None = None
        self._fehler: deque[float] = deque(maxlen=500)
        self._bremsen: deque[float] = deque(maxlen=500)
        self._verlauf: deque[tuple[float, float]] = deque(maxlen=120)
        self._runde = self._laden = self._geladen = False
        self._letzter, self._letzter_schritt = 0.0, ""
        self._folge: dict[str, int] = {}
        self.hinweise: dict[str, dict] = {}
        self.gelernt = {"minuten": 0, "starts": 0, "tage": 0, "schritte": 0}
        self._version_minuten = 0
        self._gelesen = False                                # frühere Starts schon angesehen
        self._sperre = threading.RLock()

    # -- Zuhören: läuft in fremden Fäden, deshalb nur ablegen ------------------------------------

    def hoeren(self, text: str) -> None:
        if not text.startswith("Takt"):
            self._eingang.append((time.time(), text[:300]))

    def tempo(self, token: int, sekunden: float) -> None:
        if token >= 30 and sekunden > 0.5:
            self._tempo = (time.time(), token / sekunden)

    # -- Auswerten -------------------------------------------------------------------------------

    def _schreiben(self, eintraege: list[dict]) -> None:
        if not eintraege:
            return
        try:
            self.pfad.parent.mkdir(parents=True, exist_ok=True)
            with open(self.pfad, "a", encoding="utf-8") as f:
                f.write("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in eintraege))
        except OSError:
            pass

    def _schritt(self, name: str, jetzt: float) -> list[dict]:
        if name in ("fehler", "werkzeug_fehler", "aufgabe_fehler"):
            self._fehler.append(jetzt)
        elif name == "bremse":
            self._bremsen.append(jetzt)
        if name in ("runde", "runde_ende"):
            self._runde = name == "runde"
        if name in ("modell_laden", "modell_da", "modell_weg", "modell_ram", "modell_gpu"):
            self._laden = name == "modell_laden"
            self._geladen = name in ("modell_da", "modell_gpu") or (self._geladen and name == "modell_laden")
        if name not in UNGUT and name not in ("suche", "suche_langsam"):
            self._verlauf_neu(name)
        self._letzter = jetzt
        if name == self._letzter_schritt:                    # Wiederholungen sagen nichts über die Reihenfolge
            return []
        self._letzter_schritt = name
        for kennung, satz in self.ablauf.weiter(name, jetzt):
            self._hinweis("ablauf", kennung, satz, jetzt)
        return [{"s": name}]

    def _verlauf_neu(self, name: str) -> None:
        """Laden und Entladen verändern den Speicher gewollt: das Wachstum zählt danach neu."""
        if name.endswith(("_da", "_weg", "_laden", "_ram", "_gpu")) or name == "modellwechsel":
            self._verlauf.clear()

    def verarbeiten(self, jetzt: float | None = None) -> None:
        jetzt = jetzt or time.time()
        neu = []
        while self._eingang:
            zeit, text = self._eingang.popleft()
            if m := re.search(r"Anbieter antwortet (\d+(?:\.\d+)?) s", text):
                self._antwort = (zeit, float(m[1]))
            if m := re.match(r"Start fertig: (\d+(?:\.\d+)?) s", text):
                self._start = (zeit, float(m[1]))
            if name := schritt(text):
                neu += self._schritt(name, zeit)
        if (self._runde or self._laden) and self._letzter and jetzt - self._letzter >= STILL_S:
            neu += self._schritt("laden_still" if self._laden else "runde_still", jetzt)
        self._schreiben(neu)

    def _frisch(self, wert: tuple[float, float] | None, jetzt: float) -> float | None:
        return round(wert[1], 2) if wert and jetzt - wert[0] <= FRISCH_S else None

    def messen(self, jetzt: float) -> dict:
        import hashlib

        import config
        import psutil
        import version
        p = psutil.Process()
        info = p.memory_info()
        privat = getattr(info, "private", info.rss) // 2 ** 20
        while self._verlauf and jetzt - self._verlauf[0][0] > FENSTER_S:
            self._verlauf.popleft()
        self._verlauf.append((jetzt, privat))
        grafik = D.torch_speicher()
        ref = str(config.load().get("model") or "")
        return {"zeit": round(jetzt), "version": version.VERSION, "modell": hashlib.sha256(ref.encode()).hexdigest()[:10],
                "geladen": int(self._geladen), "privat": privat, "wachstum": privat - self._verlauf[0][1],
                "vram": int(grafik["belegt"]) if grafik else 0, "faeden": p.num_threads(),
                "griffe": p.num_handles() if hasattr(p, "num_handles") else None,
                "fehler": sum(jetzt - t <= 600 for t in self._fehler),
                "bremsen": sum(jetzt - t <= 600 for t in self._bremsen),
                "start": self._frisch(self._start, jetzt), "antwort": self._frisch(self._antwort, jetzt),
                "tempo": self._frisch(self._tempo, jetzt)}

    def minute(self, zeile: dict) -> None:
        """Eine Messung beurteilen und ablegen. Erst mehrere auffällige Minuten hintereinander sind ein Hinweis."""
        treffer = dict(self.werte.pruefen(zeile))
        self._folge = {a: self._folge.get(a, 0) + 1 for a in treffer}
        for achse, satz in treffer.items():
            if self._folge[achse] >= DAUER_MIN:
                self._hinweis("werte", achse, satz, zeile["zeit"])
        self._version_minuten += 1
        self._schreiben([{"w": {**zeile, **({"auffaellig": 1} if treffer else {})}}])

    def _hinweis(self, wer: str, kennung: str, satz: str, jetzt: float) -> None:
        if self.nach_update():
            return
        with self._sperre:
            neu = kennung not in self.hinweise or jetzt - self.hinweise[kennung]["zeit"] > NACHKLANG_S
            self.hinweise[kennung] = {"zeit": jetzt, "wer": wer, "text": satz}
        if neu:
            D.ereignis(f"🩺 Nemi-Doktor ({'Werte' if wer == 'werte' else 'Ablauf'}): {satz}", speicher=False)

    def nach_update(self) -> bool:
        return self._version_minuten < UPDATE_MINUTEN

    # -- Lernen ----------------------------------------------------------------------------------

    def lernen(self) -> None:
        import version
        alt = _starts(self.pfad)
        for p in alt[:-STARTS_MAX]:
            try:
                p.unlink()
            except OSError:
                pass
        daten = [lesen(p) for p in alt[-STARTS_MAX:]]
        grenze = time.time() - SPERRE_TAGE * 86400
        alle = [z for d in daten for z in d["minuten"]]
        minuten = [z for z in alle if not (z.get("auffaellig") and z.get("zeit", 0) > grenze)]
        folgen = [d["schritte"] for d in daten if len(d["schritte"]) > 1]
        self.gelernt = {"minuten": len(minuten), "starts": len(folgen), "schritte": sum(map(len, folgen)),
                        "tage": len({datetime.fromtimestamp(z.get("zeit", 0)).date() for z in minuten})}
        eigene = lesen(self.pfad)["minuten"]
        self._version_minuten = sum(z.get("version") == version.VERSION for z in alle + eigene)
        self._gelesen = True
        g = self.gelernt
        if g["minuten"] >= MINUTEN_AB and g["tage"] >= TAGE_AB and g["starts"] >= STARTS_AB:
            neu = WerteDoktor()
            neu.lernen(minuten)
            self.werte = neu
        if g["schritte"] >= SCHRITTE_AB and g["starts"] >= STARTS_AB:
            neu = AblaufDoktor()
            neu.lernen(folgen)
            neu._h, neu._seltene = self.ablauf._h, self.ablauf._seltene
            self.ablauf = neu

    # -- Auskunft --------------------------------------------------------------------------------

    def aktive(self, jetzt: float | None = None) -> list[dict]:
        jetzt = jetzt or time.time()
        with self._sperre:
            return sorted((h for h in self.hinweise.values() if jetzt - h["zeit"] <= NACHKLANG_S), key=lambda h: -h["zeit"])

    def lauf(self) -> None:
        beginn = time.monotonic()
        lernen_ab, zuletzt = beginn + LERNEN_NACH_S, time.time()
        while _doktor is self and D.laeuft():
            time.sleep(TAKT_S)
            try:
                if time.time() - zuletzt > 3 * TAKT_S:       # Standby: die Pause ist keine Stille
                    self._letzter = time.time()
                zuletzt = time.time()
                self.verarbeiten()
                self.minute(self.messen(time.time()))
                if time.monotonic() >= lernen_ab and not _spielt():
                    lernen_ab = time.monotonic() + LERNEN_ALLE_S
                    self.lernen()
            except Exception as e:                           # die Diagnose darf nie selbst stören
                D.ereignis(f"Nemi-Doktor: Runde übersprungen ({type(e).__name__}: {e})", speicher=False)


def _spielt() -> bool:
    try:
        from wache.lebendig import spiel_im_vordergrund
        return bool(spiel_im_vordergrund())
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Für das Programm
# ---------------------------------------------------------------------------

_doktor: Doktor | None = None


def starten() -> bool:
    global _doktor
    if _doktor is not None or not D.laeuft() or not an():
        return _doktor is not None
    _doktor = Doktor()
    D.beobachter = _doktor.hoeren
    threading.Thread(target=_doktor.lauf, name="nemidoktor", daemon=True).start()
    return True


def beenden() -> None:
    global _doktor
    _doktor = None
    D.beobachter = None


def schalten(wert: bool) -> None:
    import config
    config.update(nemidoktor=bool(wert))
    starten() if wert else beenden()


def melden(text: str) -> None:
    """Schritte, die nicht im Debugbericht stehen („@runde an“)."""
    if _doktor is not None:
        _doktor.hoeren(text)


def tempo(token: int, sekunden: float) -> None:
    if _doktor is not None:
        _doktor.tempo(token, sekunden)


def _hart() -> str:
    """Feste Regel statt Modell: Absturz oder Hänger, den der Fehler-Wächter in diesem Start gemeldet hat."""
    import fehlerwaechter as FW
    b = next((b for b in reversed(FW.befunde()) if b.get("pid") == os.getpid() and b.get("art") in ("absturz", "haenger")), None)
    return FW.kurz_text(b) if b else ""


def lage() -> dict:
    """{"stufe": aus|lernt|gut|anders|fehler, "text", "hinweise": [Satz]}"""
    if not an():
        return {"stufe": "aus", "text": "ausgeschaltet", "hinweise": []}
    d = _doktor
    if d is None:
        return {"stufe": "aus", "text": "läuft in diesem Fenster nicht", "hinweise": []}
    if hart := _hart():
        return {"stufe": "fehler", "text": f"🔴 da stimmt etwas nicht: {hart}", "hinweise": [hart]}
    saetze = [h["text"] for h in d.aktive()]
    if saetze:
        return {"stufe": "anders", "text": "🟡 etwas ist anders als sonst: " + " · ".join(saetze[:3]), "hinweise": saetze}
    if not d._gelesen:
        return {"stufe": "lernt", "text": "🌱 sieht sich nach dem Start erst die früheren Starts an", "hinweise": []}
    g = d.gelernt
    if not d.werte.bereit and not d.ablauf.bereit:
        return {"stufe": "lernt", "hinweise": [], "text": (
            f"🌱 lernt noch: {g['starts']} von {STARTS_AB} Starts, {g['minuten']} von {MINUTEN_AB} Minuten, "
            f"{g['tage']} von {TAGE_AB} Tagen")}
    if d.nach_update():
        return {"stufe": "lernt", "hinweise": [],
                "text": f"🌱 lernt die neue Version kennen: {d._version_minuten} von {UPDATE_MINUTEN} Minuten"}
    fehlt = "" if d.werte.bereit and d.ablauf.bereit else (
        " (Messwerte lernen noch)" if d.ablauf.bereit else " (Abläufe lernen noch)")
    return {"stufe": "gut", "text": "🟢 alles wie immer" + fehlt, "hinweise": []}


def bericht() -> list[str]:
    """Zeilen für die Selbstdiagnose."""
    s = lage()
    zeilen = [f"- Stand: {s['text']}"]
    if (d := _doktor) is not None:
        g = d.gelernt
        zeilen.append(f"- Gelernt aus {g['starts']} früheren Starts, {g['minuten']} Minuten und {g['schritte']} Schritten; "
                      f"Werte-Doktor {'urteilt' if d.werte.bereit else 'lernt noch'}, "
                      f"Ablauf-Doktor {'urteilt' if d.ablauf.bereit else 'lernt noch'}")
    zeilen.append("- „Anders als sonst“ ist ein Hinweis, kein Beweis für einen Fehler.")
    return zeilen
