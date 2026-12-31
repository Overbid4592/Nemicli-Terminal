"""Detektor: Merkmale + Skalierer + Isolation Forest + Kaltstart + Perzentil + Feedback.

Der Score ist ein PERZENTIL gegen die gelernte Baseline: 0,98 heißt „auffälliger
als 98 % aller Ereignisse, die das Modell als normal kennt“. Der rohe Wald-Wert
spannt nur wenige Hundertstel und wäre als Schwelle ein Ratespiel; das Perzentil
macht die Schwelle direkt zur Stellschraube für die Alarmrate.

`side="right"` beim Einordnen ist kein Detail: identische Ereignisse erzeugen
identische Rohwerte. Mit "left" bekäme so eine Gruppe den Rang ihres ersten
Elements – ein Muster, das 20 % der Baseline ausmacht, gälte als maximal
auffällig.

Zwei Instanzen laufen nebeneinander: Prozesse/Netz und Dateien.

Jedes Training legt das vorige Modell als Vorversion ab (`prozesse.v1.json` … `v3`).
`zurueckdrehen` holt die vorige zurück und setzt eine Pause-Marke: Bis der Nutzer selbst
trainiert, lernt das Modell nicht automatisch nach – sonst wäre das Zurückdrehen beim
nächsten Takt wieder weg.
"""

from __future__ import annotations

import copy
import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from . import TRAINING_LOG, ausweis
from .ereignisse import Ereignis
from .nachbarn import Nachbarn
from .nachbilder import Nachbilder
from .wald import IsolationForest, Skalierer

VERSIONEN = 3                  # so viele Vorversionen bleiben
REFERENZ_MAX = 8192            # Stützpunkte der Rang-Tabelle (Auflösung ~0,0001 – fein genug für Schwelle 0,995)
NIE_GESEHEN = "im Training nie gesehen"
AUSREISSER = 0.995             # ab hier dämpft kein „harmlos“-Urteil mehr
DAEMPFUNG = 0.35
UHR = ("stunde_sin", "stunde_cos", "wochenende", "nacht")
UHR_AB_TAGEN = 5


def _skript_host(e: Ereignis) -> bool:
    from .speicher import _SKRIPT_HOSTS
    return os.path.basename(str(e.exe or e.prozess or "")).lower() in _SKRIPT_HOSTS


def _stand_wie_beurteilt(exe: str, gedaempft: dict) -> bool:
    """Ist die Datei im Stand des harmlos-Urteils? Ohne gemerkten Stand (ältere Alarme) zählt der Pfad.
    Im Motor-Faden: kein neuer SHA-256, nur Größe/Änderungszeit oder der zwischengespeicherte Hash."""
    stand = gedaempft.get(exe.lower())
    if not stand:
        return True
    try:
        from .herkunft import stand_gleich
        return stand_gleich(exe, stand, rechnen=False)
    except Exception:
        return False


def uhr_belegt(ereignisse: list[Ereignis]) -> bool:
    """Reicht das Gelernte, um Uhrzeit und Wochentag zu beurteilen? Aus ein, zwei Tagen gelernt wäre jeder
    andere Wochentag für sich schon auffällig."""
    tage = {datetime.fromtimestamp(e.zeit).date() for e in ereignisse}
    return len(tage) >= UHR_AB_TAGEN and len({t.weekday() >= 5 for t in tage}) == 2


def _log(text: str) -> None:
    try:
        TRAINING_LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(TRAINING_LOG, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | {text}\n")
    except OSError:
        pass


def _version(pfad: Path, n: int) -> Path:
    return pfad.with_name(f"{pfad.stem}.v{n}{pfad.suffix}")


def pause_marke(pfad: Path) -> Path:
    return Path(pfad).with_suffix(".pause")


def zurueckdrehen(pfad: Path) -> str:
    """Vorige Version wird aktiv (die aktuelle fällt weg), danach lernt das Modell erst nach einem
    Training durch den Nutzer wieder automatisch. Gibt den Text für den Nutzer zurück."""
    pfad = Path(pfad)
    if not _version(pfad, 1).exists():
        return f"{pfad.stem}: keine ältere Version vorhanden."
    os.replace(_version(pfad, 1), pfad)
    for n in range(2, VERSIONEN + 1):
        if _version(pfad, n).exists():
            os.replace(_version(pfad, n), _version(pfad, n - 1))
    ausweis.marke_setzen(pause_marke(pfad))
    _log(f"{pfad.stem}: auf die vorige Version zurückgedreht, automatisches Lernen pausiert")
    return f"{pfad.stem}: vorige Version aktiv – lernt erst nach deinem nächsten Training (Tray „Modell jetzt trainieren“ oder /wache training) wieder von selbst."


# Messwerte (nicht ja/nein), die ein Mensch versteht: weit über dem Gelernten -> eigener Grund am Alarm.
MESSWERTE = {"cpu": "CPU-Last", "mem": "Speicherverbrauch", "cmd_laenge": "Länge der Kommandozeile",
             "cmd_entropie": "Zufälligkeit der Kommandozeile", "name_entropie": "Zufälligkeit des Namens",
             "pfad_tiefe": "Tiefe des Pfads", "burst": "Ereignisse pro Minute", "name_laenge": "Länge des Dateinamens",
             "ziffern_anteil": "Ziffern im Namen"}
MESSWERT_AB = 3.0              # so viele Standardabweichungen über dem Mittel des Trainings


def messwert_gruende(namen: list[str], v: list[float], sk) -> list[str]:
    """„weit über dem Gewohnten: CPU-Last, Länge der Kommandozeile“ – höchstens drei, stärkste zuerst."""
    if sk is None or sk.mittel is None:
        return []
    z = (np.asarray(v, dtype=np.float64) - sk.mittel) / sk.streuung
    treffer = sorted(((z[i], MESSWERTE[n]) for i, n in enumerate(namen)
                      if n in MESSWERTE and z[i] >= MESSWERT_AB
                      and not (sk.konstant is not None and sk.konstant[i])), reverse=True)
    return ["weit über dem Gewohnten: " + ", ".join(t for _z, t in treffer[:3])] if treffer else []


class Detektor:
    """`siegel` (siegel.Siegel): SHA-256 der selbst geschriebenen Stände – ein fremd getauschter Stand wird
    nicht geladen, `bei_fremd(pfad)` meldet ihn (einmal je fremdem Stand)."""

    def __init__(self, pfad: Path, merkmale, *, schwelle: float = 0.97,
                 kontamination: float = 0.02, label: str = "Prozesse & Netz", siegel=None, bei_fremd=None,
                 schatten: bool = False):
        self.schatten = schatten                      # Nachbilder und Nachbarn mitlernen und mitbewerten (nur Beleg)
        self._netz: Nachbilder | None = None
        self._nachbarn: Nachbarn | None = None
        self.uhr = True                               # False: Uhrzeit und Wochentag bleiben außen vor
        self.siegel = siegel
        self.bei_fremd = bei_fremd
        self._fremd = ""                              # SHA-256 des zuletzt abgewiesenen fremden Stands
        self.pfad = Path(pfad)
        self.merkmale = merkmale                      # ProzessMerkmale oder DateiMerkmale
        self.schwelle = schwelle
        self.kontamination = kontamination
        self.label = label
        self._lock = threading.RLock()
        self._wald: IsolationForest | None = None
        self._skalierer: Skalierer | None = None
        self._referenz: np.ndarray | None = None     # sortierte Rohwerte des Trainings
        self.trainiert = False
        self.trainings = 0
        self.stichprobe = 0
        self.zuletzt = 0.0
        self.dauer = 0.0
        self.bewertet = 0
        self.anomalien = 0
        # Programmpfade (klein) mit „harmlos“-Urteil → Stand der Datei beim Urteil (None: nur am Pfad)
        self.gedaempft: dict[str, dict | None] = {}
        self.fehler = ""                              # letzter Speicher-/Ladefehler, für stand()
        self._geladen_mtime = 0.0
        self.laden()

    @property
    def pausiert(self) -> bool:
        """Nach einem Zurückdrehen: kein automatisches Nachtrainieren."""
        return ausweis.marke_gilt(pause_marke(self.pfad))

    def pause_aufheben(self) -> None:
        pause_marke(self.pfad).unlink(missing_ok=True)

    def _fehler(self, text: str) -> None:
        self.fehler = text
        _log(f"Modell {self.label}: {text}")

    # -------------------------------------------------------------- Training

    def _ohne_uhr(self, X: np.ndarray, uhr: bool) -> np.ndarray:
        if not uhr:
            X[:, [i for i, n in enumerate(self.merkmale.namen) if n in UHR]] = 0.0
        return X

    def vektoren(self, ereignisse: list[Ereignis]) -> np.ndarray:
        """Merkmalsmatrix mit dem Stand des letzten Trainings (für den Prüfstand)."""
        with self._lock:
            merkmale, uhr = copy.copy(self.merkmale), self.uhr
        return self._ohne_uhr(np.array([merkmale.vektor(e) for e in ereignisse], dtype=np.float64), uhr)

    def trainieren(self, ereignisse: list[Ereignis]) -> dict:
        if len(ereignisse) < 20:
            return {"ok": False, "grund": f"zu wenige Ereignisse ({len(ereignisse)})"}
        start = time.perf_counter()
        # Gelernt wird an einer Kopie der Merkmale (Profil-Abbild von jetzt): die Bewertung läuft derweil mit
        # dem alten Wald weiter. `anpassen` ersetzt die Normalbild-Tabellen nur in der Kopie; danach kommen
        # neuer Zustand und neuer Wald zusammen unter dem Lock – nie ein neuer Zustand mit altem Wald.
        with self._lock:
            arbeit = copy.copy(self.merkmale)
        if hasattr(arbeit, "anpassen"):
            arbeit.anpassen(ereignisse)
        uhr = uhr_belegt(ereignisse)
        X = self._ohne_uhr(np.array([arbeit.vektor(e) for e in ereignisse], dtype=np.float64), uhr)
        sk = Skalierer().anpassen(X)
        Xs = sk.anwenden(X)
        wald = IsolationForest(baeume=100, stichprobe=256, zufall=42).anpassen(Xs)
        referenz = np.sort(wald.rohwert(Xs))
        if len(referenz) > REFERENZ_MAX:              # feste Stützpunkte statt aller Werte: gleicher Rang, kleine Datei
            referenz = np.quantile(referenz, np.linspace(0.0, 1.0, REFERENZ_MAX))
        netz = Nachbilder().anpassen(Xs) if self.schatten else None
        nachbarn = Nachbarn().anpassen(Xs) if self.schatten else None
        with self._lock:
            self._netz, self._nachbarn, self.uhr = netz, nachbarn, uhr
            if hasattr(arbeit, "anpassen"):
                if hasattr(self.merkmale, "zustand_laden"):
                    self.merkmale.zustand_laden(arbeit.zustand())
                else:
                    self.merkmale.__dict__.update(arbeit.__dict__)
            self._wald, self._skalierer, self._referenz = wald, sk, referenz
            self.trainiert = True
            self.stichprobe = len(ereignisse)
            self.trainings += 1
            self.zuletzt = time.time()
            self.dauer = time.perf_counter() - start
        self.speichern(neue_version=True)
        return {"ok": True, "ereignisse": len(ereignisse), "merkmale": len(self.merkmale.namen),
                "label": self.label, "sekunden": round(self.dauer, 2), "laeufe": self.trainings}

    # -------------------------------------------------------------- Bewerten

    def bewerten(self, e: Ereignis) -> tuple[float, list[str]]:
        with self._lock:
            v = self.merkmale.vektor(e)
            if not self.uhr:
                v = [0.0 if n in UHR else w for n, w in zip(self.merkmale.namen, v)]
            wald, sk, ref = self._wald, self._skalierer, self._referenz
        if wald is None or sk is None or ref is None or not len(ref):
            return self._kaltstart(v), self.merkmale.erklaeren(v)
        try:
            roh = float(wald.rohwert(sk.anwenden(np.array([v], dtype=np.float64)))[0])
        except Exception:
            return self._kaltstart(v), self.merkmale.erklaeren(v)
        rang = float(np.searchsorted(ref, roh, side="right")) / len(ref)
        score = float(np.clip(1.0 - rang, 0.0, 1.0))
        gruende = self.merkmale.erklaeren(v)
        # Achsen, die im Training nie variierten, kann der Wald nicht sehen –
        # weicht ein Ereignis genau dort ab, hat das Modell so etwas noch nie
        # gesehen. Jede solche Achse hebt den Score: 1 → 0,40 · 3 → 0,78 · 5 → 0,92.
        gruende += messwert_gruende(self.merkmale.namen, v, sk)
        unbekannt = sk.unbekannte_achsen(np.array(v, dtype=np.float64))
        if len(unbekannt):
            neuheit = 1.0 - 0.6 ** len(unbekannt)
            if neuheit > score:
                score = neuheit
                namen = [self.merkmale.namen[i] for i in unbekannt[:4]]
                gruende = [f"{NIE_GESEHEN}: {', '.join(namen)}"] + gruende
        self.bewertet += 1
        # Gedämpft wird nur dasselbe Programm (Pfad) und nur unterhalb der Ausreißer-Grenze:
        # nie Gesehenes und extreme Abweichungen melden auch nach einem „harmlos“.
        # Skript-Hosts (Shells, Python …) nie: ein „harmlos“ zu einem Skript dämpfte sonst jedes andere.
        # Gedämpft wird nur der Stand der Datei, der beurteilt wurde: eine getauschte Datei am selben Pfad nicht.
        if (e.exe and e.exe.lower() in self.gedaempft and score < AUSREISSER
                and not len(unbekannt) and not _skript_host(e) and _stand_wie_beurteilt(e.exe, self.gedaempft)):
            score *= DAEMPFUNG
        return score, gruende

    def schatten_rang(self, e: Ereignis) -> float | None:
        """Rang des Nachbilders für dieses Ereignis – None ohne Schattenmodell."""
        return self.schatten_raenge(e)[0]

    def schatten_raenge(self, e: Ereignis) -> tuple[float | None, float | None]:
        """Ränge von Nachbildern und Nachbarn – je None, solange das Modell nicht gelernt hat oder aus ist."""
        with self._lock:
            modelle, sk, uhr = (self._netz, self._nachbarn), self._skalierer, self.uhr
            if not self.schatten or sk is None or modelle == (None, None):
                return None, None
            v = np.array([self.merkmale.vektor(e)], dtype=np.float64)
        x = sk.anwenden(self._ohne_uhr(v, uhr))
        # Achsen, die beim Lernen immer gleich waren, haben keinen Maßstab: Schon ein Hauch Abweichung ließe beide
        # zugleich anschlagen. „Nie gesehen“ meldet dort der Wald (bewerten).
        if sk.konstant is not None:
            x[:, sk.konstant] = 0.0
        return tuple(None if m is None else float(m.rang(x)[0]) for m in modelle)

    @property
    def agenten_bereit(self) -> bool:
        return bool(self.schatten and self.trainiert and self._netz is not None and self._nachbarn is not None)

    def ist_anomalie(self, score: float) -> bool:
        return score >= self.schwelle

    def _kaltstart(self, v: list[float]) -> float:
        idx = {n: i for i, n in enumerate(self.merkmale.namen)}
        s = sum(v[idx[k]] * w for k, w in self.merkmale.kaltstart.items() if k in idx)
        return float(min(s, 1.0))

    def feedback(self, pfade) -> None:
        """Programmpfade mit „harmlos“-Urteil: Speicher.fehlalarm_staende() (Pfad → Stand) oder eine Menge
        von Pfaden (nur am Pfad)."""
        werte = pfade if isinstance(pfade, dict) else dict.fromkeys(pfade or ())
        self.gedaempft = {p.lower(): s for p, s in werte.items() if p}

    # ------------------------------------------------------------ Persistenz

    def speichern(self, neue_version: bool = False) -> None:
        """`neue_version`: nach einem Training – das bisherige Modell wird Vorversion. Sonst bleibt eine
        Datei, die ein anderer Prozess seit dem Laden getauscht hat (/wache ml zurueck), unangetastet."""
        try:
            if (not neue_version and self.pfad.exists()
                    and self.pfad.stat().st_mtime != self._geladen_mtime):
                return
            with self._lock:
                z = {"wald": self._wald.zustand() if self._wald else None,
                     "skalierer": self._skalierer.zustand() if self._skalierer else None,
                     "referenz": self._referenz.tolist() if self._referenz is not None else None,
                     "merkmale": list(self.merkmale.namen),
                     "merkmale_zustand": self.merkmale.zustand() if hasattr(self.merkmale, "zustand") else None,
                     "netz": self._netz.zustand() if self._netz else None,
                     "nachbarn": self._nachbarn.zustand() if self._nachbarn else None, "uhr": self.uhr,
                     "stichprobe": self.stichprobe, "trainings": self.trainings,
                     "zuletzt": self.zuletzt, "kontamination": self.kontamination}
            self.pfad.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.pfad.with_suffix(".tmp")
            daten = json.dumps(z).encode("utf-8")
            tmp.write_bytes(daten)
            if self.siegel is not None:                # vor dem Einsetzen: der Hot-Reload sieht nie einen ungesiegelten Stand
                from .siegel import sha256
                self.siegel.merken(sha256(daten))
            if neue_version and self.pfad.exists():
                for n in range(VERSIONEN, 1, -1):
                    if _version(self.pfad, n - 1).exists():
                        os.replace(_version(self.pfad, n - 1), _version(self.pfad, n))
                os.replace(self.pfad, _version(self.pfad, 1))
            tmp.replace(self.pfad)
            self._geladen_mtime = self.pfad.stat().st_mtime
            self.fehler = ""
        except Exception as exc:
            self._fehler(f"Speichern fehlgeschlagen: {type(exc).__name__}: {exc}")

    def neu_laden_wenn_geaendert(self) -> bool:
        """Hat ein anderer Prozess die Modelldatei getauscht (/wache ml zurueck)? Dann neu laden."""
        try:
            mtime = self.pfad.stat().st_mtime
        except OSError:
            return False
        if mtime != self._geladen_mtime:
            return self.laden()
        return False

    def laden(self) -> bool:
        if not self.pfad.exists():
            return False
        try:
            self._geladen_mtime = self.pfad.stat().st_mtime
            daten = self.pfad.read_bytes()
            if self.siegel is not None and not self._siegel_ok(daten):
                return False
            z = json.loads(daten.decode("utf-8"))
            if z.get("merkmale") != list(self.merkmale.namen):
                self._fehler("gespeichertes Modell passt nicht zu den Merkmalen – lernt neu")
                return False
            if z.get("merkmale_zustand") and hasattr(self.merkmale, "zustand_laden"):
                self.merkmale.zustand_laden(z["merkmale_zustand"])
            with self._lock:
                self._wald = IsolationForest.aus_zustand(z["wald"]) if z.get("wald") else None
                self._skalierer = Skalierer.aus_zustand(z["skalierer"]) if z.get("skalierer") else None
                self._referenz = np.asarray(z["referenz"], dtype=np.float64) if z.get("referenz") else None
                self._netz = Nachbilder.aus_zustand(z["netz"]) if self.schatten and z.get("netz") else None
                self._nachbarn = (Nachbarn.aus_zustand(z["nachbarn"]) if self.schatten and z.get("nachbarn")
                                  else None)
                self.uhr = bool(z.get("uhr", True))
                self.stichprobe = int(z.get("stichprobe", 0))
                self.trainings = int(z.get("trainings", 0))
                self.zuletzt = float(z.get("zuletzt", 0.0))
                self.trainiert = (self._wald is not None and self._referenz is not None
                                  and len(self._referenz) > 0)
            return self.trainiert
        except Exception as exc:
            self._fehler(f"Laden fehlgeschlagen ({type(exc).__name__}: {exc}) – Kaltstart")
            return False

    def _siegel_ok(self, daten: bytes) -> bool:
        """Stammt der Stand von der Wache selbst? Fremd: nicht laden (der bisherige Stand im Speicher bleibt),
        einmal je fremdem Stand melden. Ohne gemerkten Stand wird der vorhandene übernommen."""
        from .siegel import sha256
        digest = sha256(daten)
        stand = self.siegel.pruefen(digest)
        if stand == "neu":
            self.siegel.merken(digest)
            return True
        if stand == "ok":
            self._fremd = ""
            return True
        if stand == "ohne":
            self._fehler("Schlüssel der Wache nicht lesbar – Modelldatei nicht bestätigt und nicht geladen")
            return False
        self._fehler("Modelldatei von außen verändert (SHA-256 unbekannt) – nicht geladen")
        if digest != self._fremd:
            self._fremd = digest
            if self.bei_fremd is not None:
                try:
                    self.bei_fremd(self.pfad)
                except Exception:
                    pass
        return False

    def zuruecksetzen(self) -> None:
        with self._lock:
            self._wald = self._skalierer = self._referenz = self._netz = self._nachbarn = None
            self.uhr = True
            self.trainiert = False
            self.stichprobe = self.trainings = 0
            self.zuletzt = 0.0
            self.bewertet = self.anomalien = 0
            if hasattr(self.merkmale, "zustand_laden"):
                self.merkmale.zustand_laden({})
        for p in [self.pfad, pause_marke(self.pfad)] + [_version(self.pfad, n) for n in range(1, VERSIONEN + 1)]:
            try:
                p.unlink(missing_ok=True)
            except OSError:
                pass

    def stand(self) -> dict:
        return {"label": self.label, "trainiert": self.trainiert, "ereignisse": self.stichprobe,
                "laeufe": self.trainings, "zuletzt": self.zuletzt, "sekunden": round(self.dauer, 2),
                "bewertet": self.bewertet, "anomalien": self.anomalien, "schwelle": self.schwelle,
                "merkmale": len(self.merkmale.namen), "gedaempft": len(self.gedaempft),
                "uhr": self.uhr, "pausiert": self.pausiert, "fehler": self.fehler,
                "versionen": sum(_version(self.pfad, n).exists() for n in range(1, VERSIONEN + 1))}
