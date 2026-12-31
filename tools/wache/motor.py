"""Der Motor: sammeln → anreichern → bewerten → Regeln → speichern → lernen.

Läuft in eigenen Threads, kennt keine Oberfläche. Wer wissen will, was los ist,
fragt `stand()`; wer bei Alarmen gerufen werden will, hängt sich an `bei_alarm`.

Lernen ohne Zutun: erstes Training, sobald
`min_training` Ereignisse da sind, danach nach `training_alle` neuen Ereignissen, aber höchstens
alle `training_stunden` (ein neuer Vollscan wartet nicht) – gleichmäßig verteilt über die
letzten 7 Tage, nur aus Ereignissen älter als `ml_karenz_h` und ohne
Ereignisse mit offenem, unklarem oder echtem Alarm samt ihrer Prozess-Kette
(Speicher.lern_ereignisse). Vor jedem Lauf werden die Profile in die Merkmale
gespiegelt und das „harmlos“-Feedback übernommen. Jeder Lauf steht in
Wache/training.log und im Aktions-Protokoll. Das automatische Training läuft in einem eigenen
Faden; bewertet wird derweil mit den bisherigen Modellen. Modelldateien tragen ein Siegel
(siegel.py): ein fremd getauschter Stand wird nicht geladen und meldet WS-001. Nach einem Zurückdrehen
(`/wache ml|dl zurueck`) lernt das jeweilige Modell erst nach einem Training
durch den Nutzer wieder automatisch.

Profile (Pfade, Eltern, Kinder, Ports, Uhrzeiten) werden erst nach der Bewertung
fortgeschrieben – nicht für Ereignisse mit Alarm, nicht für deren Prozess-Kette
und nicht für Programme mit unbeurteiltem Alarm. Sonst gälte ein gemeldeter
Prozess Minuten später schon als bekannt.

Folgen-Netz (folgen.py): bewertet Schritte in Prozess-Ketten. Es lernt in einem
eigenen Thread höchstens alle `dl_training_stunden` und nur aus Ereignissen,
die älter als `dl_karenz_h` sind. Solange `dl_alarm` aus ist (Schattenmodus),
landen Funde nur in Wache/modelle/folgen_schatten.log – kein Alarm, kein Weckruf.

Netzwächter (netzwaechter.py): Verbindungen nach draußen bekommen beim Aufnehmen den Namen des
Ziels (netzauskunft) und werden von einem eigenen Netz-Modell (ML-002) und Netz-Folgen (DL-002)
bewertet. Solange `netz_alarm` aus ist, landen Funde nur in Wache/modelle/netz_schatten.log.
Besitzer neuer öffentlicher Netze fragt ein eigener Thread beim Adressregister nach (höchstens
eine Anfrage alle 3 s, Ergebnis gemerkt).

Fehler in der Hauptschleife beenden den Motor nicht: sie werden protokolliert,
der Durchlauf geht weiter. Häufen sie sich (FEHLER_GRENZE in FEHLER_FENSTER
Sekunden), meldet `stand()["gestoert"]` den Grund, bis es wieder ruhig läuft.

Verdichten und Dämpfen (Schlüssel: Regel + Subjekt): Derselbe Alarm innerhalb des
Cooldowns zählt am ersten hoch („×37“), ohne neuen Weckruf – außer er ist schwerer
oder der erste schon beurteilt. Nach `daempfen_ab` harmlos-Urteilen in 30 Tagen (nie
echt) wird ein Paar nur noch gezählt, außer kritisch oder schwerer als bisher harmlos.
Bekannte Subjekte kommen eine Stufe leiser, nicht aber aus Temp oder von außerhalb
der installierten Software.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from datetime import datetime
from queue import Empty, Queue

from . import MODELL_ORDNER, ORDNER, TRAINING_LOG, ordner_anlegen
from .absolvierung import REGEL as ABSOLVIERUNG_REGEL, Absolvierung
from .agenten import AB, AB_ABFOLGE, Abstimmung
from . import detektor as _detektor_modul
from . import folgen as _folgen_modul
from .detektor import Detektor, NIE_GESEHEN
from .ereignisse import DATEI, KI, NETZ, PROZESS, SYSTEM, Alarm, Ereignis, Schwere
from .folgen import FolgenDetektor
from .inventar import Inventar, PROZESS as INV_PROZESS, neue_als_ereignisse
from .justierung import einstellungen, rueckhalt
from .kimodell import KI_FENSTER, LERNBAR as KI_LERNBAR, KiFolgen, KiMerkmale, subjekt as ki_subjekt
from .kitracker import KiBaum, KiGegencheck, KiProtokollSensor, KiProzessSensor, tat_text
from .merkmale import Burst, DateiMerkmale, ProzessMerkmale
from .netzauskunft import Auskunft
from .netzwaechter import SCHATTEN as NETZ_SCHATTEN, NetzFolgen, NetzMerkmale, SchattenLog, ZieleProMinute, domain_von
from .regeln import MENGENREGELN, Regelwerk, eigener_server, stumme_paare
from .sensoren import DateiSensor, NetzSensor, ProzessSensor, SensorThread
from .speicher import Speicher
from .vollscan import Baseline


def schnappschuss(speicher, alarme: list) -> int:
    """Signatur und Stand (SHA-256, Größe, Änderungszeit) des Programms beim Alarm festhalten – später kann die
    Datei fehlen oder getauscht sein; die Dämpfung nach „harmlos“ gilt nur für diesen Stand. Je Programmpfad
    wird einmal geprüft. Dazu der Fingerabdruck des Falls für die Wiedererkennung (`wk`)."""
    from .herkunft import eigene_summe, fingerabdruck, signatur_zeile
    from .wiedererkennung import kennung
    n = 0
    je_pfad: dict[str, dict] = {}
    for a in alarme:
        try:
            ev = speicher.ereignis(a.ereignis_id) if a.ereignis_id else None
            if ev is None:
                continue
            werte = {}
            if ev.exe:
                werte = je_pfad.get(ev.exe.lower())
                if werte is None:
                    fp = fingerabdruck(ev.exe)
                    werte = {"herkunft": " · ".join(t for t in (signatur_zeile(ev.exe), eigene_summe(ev.exe)) if t),
                             **({k: fp[k] for k in ("sha256", "groesse", "mtime")} if fp else {})}
                    je_pfad[ev.exe.lower()] = werte
            wk = kennung(a, ev, str(werte.get("sha256") or ""))
            if not werte and not wk:
                continue
            speicher.messwerte_setzen(a.id, {**werte, **({"wk": wk} if wk else {}), "zeit": time.time()})
            n += 1
        except Exception:
            continue
    return n


class _Schnappschuesse:
    """Ein dauerhafter Faden für alle Schnappschüsse: Alarm-Stapel kommen in eine begrenzte Schlange
    (bei Flut fallen Stapel weg statt Fäden zu stapeln)."""

    def __init__(self, maxsize: int = 200):
        self.queue: Queue = Queue(maxsize=maxsize)
        self._faden: threading.Thread | None = None
        self._lock = threading.Lock()
        self.verworfen = 0

    def planen(self, speicher, alarme: list) -> None:
        if not alarme:
            return
        try:
            self.queue.put_nowait((speicher, list(alarme)))
        except Exception:
            self.verworfen += len(alarme)
            return
        with self._lock:
            if self._faden is None or not self._faden.is_alive():
                self._faden = threading.Thread(target=self._lauf, daemon=True, name="wache-schnappschuss")
                self._faden.start()

    def _lauf(self) -> None:
        while True:
            try:
                speicher, alarme = self.queue.get(timeout=30)
            except Empty:
                with self._lock:
                    if self.queue.empty():
                        self._faden = None
                        return
                continue
            # Was schon in der Schlange wartet, für denselben Speicher zusammennehmen (ein Pfad, eine Prüfung).
            while True:
                try:
                    sp2, mehr = self.queue.get_nowait()
                except Empty:
                    break
                if sp2 is speicher:
                    alarme += mehr
                else:
                    schnappschuss(sp2, mehr)
            schnappschuss(speicher, alarme)


_SCHNAPPSCHUESSE = _Schnappschuesse()


def schnappschuss_planen(speicher, alarme: list) -> None:
    """Im eigenen Faden: die Signaturprüfung bremst die Ereignis-Schleife nicht."""
    _SCHNAPPSCHUESSE.planen(speicher, alarme)


FEHLER_GRENZE = 5           # so viele Fehler …
FEHLER_FENSTER = 60.0       # … in so vielen Sekunden = gestört
RUHIG_NACH = 120.0          # so lange ohne Fehler = wieder in Ordnung
MAX_STAPEL = 5000           # nicht schreibbare Ereignisse höchstens so viele zurückhalten
MAX_BELASTET = 5000         # so viele Prozess-Ketten mit Alarm merkt sich der Motor
ML_LERN_MAX = 100_000       # Isolation Forest: höchstens so viele Ereignisse, gleichmäßig über das Lern-Fenster
# Ohne Modell (Neuinstallation, Zurücksetzen) höchstens so oft ein neuer Versuch: gelernt wird nur, was älter als
# ml_karenz_h ist – vorher fände jeder Versuch nichts, und 200 neue Ereignisse kommen alle paar Minuten.
KALTSTART_ABSTAND_S = 1800.0


KI_SCHATTEN = "ki_schatten.log"


def ki_schatten(e: Ereignis, fund: str = "R024") -> None:
    """Schattenmodus des KI-Trackers: Funde des Gegenchecks (R024) und des KI-Modells (ML-003) nur ins
    Protokoll (Wache/modelle/ki_schatten.log)."""
    try:
        pfad = MODELL_ORDNER / KI_SCHATTEN
        pfad.parent.mkdir(parents=True, exist_ok=True)
        if pfad.exists() and pfad.stat().st_size > 2_000_000:
            pfad.replace(pfad.with_suffix(".log.1"))
        x = e.extra or {}
        was = f"{x.get('werkzeug', '?')}: {tat_text(e)}" if e.aktion == "ki_tat" else (e.cmdline or "")
        with open(pfad, "a", encoding="utf-8") as f:
            f.write(f"{datetime.fromtimestamp(e.zeit).strftime('%Y-%m-%d %H:%M:%S')} | {fund} | "
                    f"{(e.extra or {}).get('ki', '?')} | {e.prozess} | {' '.join(was.split())[:300]}\n")
    except OSError:
        pass


def _testlauf() -> bool:
    try:
        import paths
        return paths._testlauf()
    except Exception:
        return False


def _log(text: str) -> None:
    try:
        TRAINING_LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(TRAINING_LOG, "a", encoding="utf-8", errors="backslashreplace") as f:
            f.write(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | {text}\n")
    except OSError:
        pass


def _protokoll(tool: str, text: str, status: str = "success", ergebnis: str = "") -> None:
    try:
        import protokoll
        protokoll.schreibe(tool, text, status, veraendernd=False, wer="Wache", ergebnis=ergebnis)
    except Exception:
        pass


class Motor:
    def __init__(self, db_pfad, einstellungen_: dict | None = None):
        ordner_anlegen()
        self.e = einstellungen_ or einstellungen()
        self.speicher = Speicher(db_pfad)
        self.queue: Queue[Ereignis] = Queue(maxsize=20_000)
        # Vollscan-Stand vor dem ersten Bewerten laden: Training und Bewertung
        # müssen dieselben vollscan_*-Werte sehen.
        self.baseline = Baseline()
        self.baseline.aktualisieren()
        self._baseline_geprueft = time.time()
        self.prozess_merkmale = ProzessMerkmale(self.baseline)
        # Selbst erzeugte Alarme (WS-001: Wache-Dateien verändert) – gehen beim nächsten Takt hinaus.
        self._selbst_alarme: deque[Alarm] = deque(maxlen=50)
        self._ausweis_pruefen()
        an = bool(self.e.get("agenten", True))
        self.detektor = Detektor(MODELL_ORDNER / "prozesse.json", self.prozess_merkmale,
                                 schwelle=self.e["schwelle"], kontamination=self.e["kontamination"], schatten=True,
                                 **self._siegel("prozesse"))
        self.datei_detektor = Detektor(MODELL_ORDNER / "dateien.json", DateiMerkmale(self.baseline),
                                       schwelle=self.e["schwelle"],
                                       kontamination=self.e["kontamination"], label="Dateien", schatten=an,
                                       **self._siegel("dateien"))
        self.folgen = FolgenDetektor(MODELL_ORDNER / "folgen",
                                     schwelle=float(self.e.get("dl_schwelle", 0.995)), **self._siegel("folgen"))
        self._folgen_training = False
        self._ml_training = False
        self.dl_auffaellig = 0
        self.netz_detektor = Detektor(MODELL_ORDNER / "netz.json", NetzMerkmale(),
                                      schwelle=float(self.e.get("netz_schwelle", 0.99)),
                                      kontamination=self.e["kontamination"], label="Netz", schatten=an,
                                      **self._siegel("netz"))
        self.netz_folgen = NetzFolgen(MODELL_ORDNER / "netzfolgen",
                                      schwelle=float(self.e.get("netz_dl_schwelle", 0.995)), **self._siegel("netzfolgen"))
        self.netz_schatten = SchattenLog(MODELL_ORDNER / NETZ_SCHATTEN)
        self.auskunft = Auskunft(self.speicher, register=bool(self.e.get("netz_besitzer", True)))
        self.ziele_min = ZieleProMinute()
        self.netz_auffaellig = 0
        self._netz_training = False
        self._besitzer_offen: set[str] = set()
        self._besitzer: threading.Thread | None = None
        self.regeln = Regelwerk(stumm=set(self.e.get("stumme_regeln") or []))
        self.regeln.stumm_paare = stumme_paare(self.e)
        self.regeln.bei_fehler = self._fehler
        self.absolvierung = Absolvierung(urteile=self.speicher.urteile_zu)   # Programme auf Anweisung (R015)
        self.burst = Burst()
        self.datei_burst = Burst()
        self.inventar = Inventar(mit_aufgaben=self.e["inventar_aufgaben"])
        self.inventar_laeuft = False
        self.letztes_inventar: dict = {}

        self.prozess_sensor = ProzessSensor(self.e["prozess_intervall"])
        self.netz_sensor = NetzSensor(self.e["netz_intervall"])
        self.datei_sensor = DateiSensor(self.e.get("pfade"), self.e.get("endungen"))
        from .protokolle import ProtokollSensor
        self.protokoll_sensor = ProtokollSensor(float(self.e.get("protokoll_intervall", 30)))
        # KI-Tracker: wer ist eine KI, was startet sie (schneller Takt), was schreibt sie selbst ins Protokoll
        self.ki_baum = KiBaum()
        self.ki_gegencheck = KiGegencheck()
        self.ki_prozess_sensor = KiProzessSensor(self.ki_baum, float(self.e.get("ki_intervall", 0.5)),
                                                 gegencheck=self.ki_gegencheck)
        self.ki_protokoll_sensor = KiProtokollSensor(ORDNER / "ki_protokolle.json", gegencheck=self.ki_gegencheck)
        self.ki_detektor = Detektor(MODELL_ORDNER / "ki.json", KiMerkmale(),
                                    schwelle=float(self.e.get("ki_ml_schwelle", 0.995)),
                                    kontamination=self.e["kontamination"], label="KI", schatten=an, **self._siegel("ki"))
        self.ki_folgen = KiFolgen(MODELL_ORDNER / "kifolgen", schwelle=AB_ABFOLGE, fenster=KI_FENSTER,
                                  **self._siegel("kifolgen"))
        self.abstimmung = Abstimmung(MODELL_ORDNER)
        self._ki_folgen_training = False
        self._dl_lock = threading.Lock()                 # Abfolge-Modelle lernen nacheinander, nie gleichzeitig
        self._spiel_geprueft, self._spiel_laeuft = 0.0, False
        self._agenten_schalten()
        self.ki_burst, self.ki_burst_nach = Burst(), Burst()
        self.ki_auffaellig = 0
        self._inventar_angestossen = 0.0
        self._schutzlage_angestossen = 0.0
        self.schutzlage_laeuft = False
        self._inventar_lock = threading.Lock()           # Inventar und Schutzlage gleichen nacheinander ab
        self.sensoren: list[SensorThread] = []

        self._stopp = threading.Event()
        self._worker: threading.Thread | None = None
        self._wartung: threading.Thread | None = None
        self._lock = threading.RLock()
        # (regel, subjekt) → (alarm-id, zeit, Schwere des ersten Alarms)
        self._zuletzt: dict[tuple[str, str], tuple[str, float, int]] = {}
        self._geschrieben: set[str] = set()           # Alarm-ids, die schon in der Datenbank standen
        self._gedaempft: dict[tuple[str, str], tuple[int, int]] = {}     # → (Anzahl harmlos, höchste Schwere)
        self._belastet: dict[tuple[int, float], float] = {}             # Ketten mit Alarm (PID, Start) → Zeit
        self._offene_pfade: set[str] = set()
        self._gefahr_orte: tuple[str, ...] = ()       # Orte von Software mit offenem CVE-001: nicht lernen
        self.gedaempft_zaehler: dict[tuple[str, str], int] = {}
        self.verdichtet = 0

        self.start_zeit = 0.0
        self.verarbeitet = 0
        self.alarme = 0
        self.anomalien = 0
        self.pruefstand: dict | None = None           # Ergebnis nach dem letzten Training (pruefstand.py)
        self.ml_notiert = 0                           # auffällig, aber ohne zweite Stimme: kein Alarm
        self.neue_profile = 0
        self._seit_training = 0
        self.letztes_ereignis = 0.0
        self.sensor_fehler: list[str] = []
        self.gestoert = ""
        self._fehlerzeiten: deque[float] = deque(maxlen=FEHLER_GRENZE)
        self._letzter_fehler = 0.0
        self.verworfen = 0

        self.bei_alarm: list = []                     # Callbacks(list[Alarm])
        self.bei_training: list = []                  # Callbacks(dict)

        self._profile_spiegeln()
        self.daempfung_aktualisieren()
        self._training_zuletzt = 0.0
        self._training_sofort = False                 # neuer Vollscan: nicht auf den Zeitabstand warten
        # Was seit dem letzten Training reinkam, zählt weiter – sonst finge der
        # Trainings-Takt nach jedem Neustart bei 0 an.
        try:
            zuletzt = float(self.speicher.meta("training_zuletzt", "0") or 0)
            if zuletzt:
                self._training_zuletzt = zuletzt
                self._seit_training = self.speicher.anzahl_ereignisse_seit(zuletzt)
        except Exception:
            pass
        # Gespeichertes Modell passte nicht (z. B. neue Merkmale): beim nächsten
        # Ereignis aus den gespeicherten Ereignissen neu lernen, nicht erst nach 200 neuen.
        if not self.detektor.trainiert and self.detektor.pfad.exists():
            self._seit_training = max(self._seit_training, self.e["min_training"])
            self._training_sofort = True

    # --------------------------------------------------------------- Lebenslauf

    def start(self) -> None:
        if self._worker and self._worker.is_alive() and not self._stopp.is_set():
            return
        # stop() wartet nur kurz; steckt der alte Durchlauf noch in einem Training, erst ihn zu Ende
        # laufen lassen – sonst liefe er nach clear() weiter oder der neue Start fiele aus.
        for t in (self._worker, self._wartung, self._besitzer):
            if t is not None and t.is_alive():
                t.join()
        self._stopp.clear()
        self.start_zeit = time.time()
        self.sensoren = [SensorThread(s, self._aufnehmen, self._sensor_fehler)
                         for s in (self.prozess_sensor, self.netz_sensor, self.datei_sensor)
                         + ((self.protokoll_sensor,) if self.e.get("protokolle", True) else ())
                         + ((self.ki_prozess_sensor, self.ki_protokoll_sensor) if self.e.get("ki", True) else ())]
        for t in self.sensoren:
            t.start()
        self._worker = threading.Thread(target=self._schleife, daemon=True, name="wache-motor")
        self._worker.start()
        self._wartung = threading.Thread(target=self._wartungsschleife, daemon=True, name="wache-wartung")
        self._wartung.start()
        self._besitzer = threading.Thread(target=self._besitzer_schleife, daemon=True, name="wache-netzauskunft")
        self._besitzer.start()
        if self.e.get("vollscan_plan", True) and not _testlauf():          # Auto-Vollscan nach Zeitplan des Nutzers
            from .termin import Planer
            Planer(self._stopp, self._sensor_fehler).start()
        _protokoll("wache", "Wache gestartet", ergebnis=f"{len(self.sensoren)} Sensoren, "
                   f"Modell {'trainiert' if self.detektor.trainiert else 'Kaltstart'}")
        if self.e["inventar_beim_start"]:
            self.inventar_starten()

    def stop(self) -> None:
        self._stopp.set()
        for t in self.sensoren:
            t.stop()
        self.datei_sensor.stop()
        if self._worker:
            self._worker.join(timeout=4)
        if self._wartung:
            self._wartung.join(timeout=2)
        if self._besitzer:
            self._besitzer.join(timeout=2)
        _protokoll("wache", "Wache gestoppt",
                   ergebnis=f"{self.verarbeitet} Ereignisse, {self.alarme} Alarme")

    def beenden(self) -> None:
        self.stop()
        self.absolvierung.speichern()
        self.detektor.speichern()
        self.datei_detektor.speichern()
        self.netz_detektor.speichern()
        self.ki_detektor.speichern()
        self.speicher.schliessen()

    @property
    def laeuft(self) -> bool:
        return bool(self._worker and self._worker.is_alive() and not self._stopp.is_set())

    def einstellungen_uebernehmen(self) -> None:
        """Nach einer Justierung: Schwelle, Cooldown, stumme Regeln live setzen."""
        self.e = einstellungen()
        self.detektor.schwelle = self.datei_detektor.schwelle = float(self.e["schwelle"])
        self.folgen.schwelle = float(self.e.get("dl_schwelle", 0.995))
        self.netz_detektor.schwelle = float(self.e.get("netz_schwelle", 0.99))
        self.ki_detektor.schwelle = float(self.e.get("ki_ml_schwelle", 0.995))
        self.netz_folgen.schwelle = float(self.e.get("netz_dl_schwelle", 0.995))
        self._agenten_schalten()
        self.auskunft.register = bool(self.e.get("netz_besitzer", True))
        self.regeln.stumm = set(self.e.get("stumme_regeln") or [])
        self.regeln.stumm_paare = stumme_paare(self.e)
        self.daempfung_aktualisieren()

    def _agenten_schalten(self) -> None:
        an = bool(self.e.get("agenten", True))
        for d in (self.datei_detektor, self.netz_detektor, self.ki_detektor):    # Nachbilder der Programme laufen immer
            d.schatten = an
        for f in (self.folgen, self.netz_folgen, self.ki_folgen):
            f.agenten = an

    def _abstimmen(self, e: Ereignis, bereich: str, erste: bool, raenge, ab: float = AB) -> None:
        """Agent-Wächter: drei Stimmen zu einem Ereignis zählen. Nur Beleg – erzeugt nie einen Alarm."""
        if self.e.get("agenten", True) and raenge is not None and None not in raenge:
            self.abstimmung.abstimmen(e, bereich, (erste, raenge[0] >= ab, raenge[1] >= ab))

    def _ausweis_pruefen(self) -> None:
        """Ohne Schlüssel gilt nichts Unterschriebenes: einmal je Start deutlich melden, die Wache läuft weiter."""
        from . import ausweis
        if ausweis.schluessel() is None:
            from .siegel import REGEL
            self._selbst_alarme.append(Alarm(
                titel="Schlüssel der Wache nicht lesbar",
                text=("Die Wache kann ihre Unterschriften nicht prüfen. Gelernte Modelle, Pausen, Programm-Aufträge "
                      "und das Stopp-Signal gelten als nicht bestätigt; Regeln und Sensoren laufen weiter. Beenden "
                      "geht über das Symbol in der Taskleiste."),
                schwere=Schwere.HOCH, regel=REGEL, quelle="wache", subjekt="Wache-Schlüssel"))

    def _siegel(self, name: str) -> dict:
        """Siegel und Meldeweg für eine Modelldatei der Wache (siegel.py)."""
        from .siegel import Siegel
        return {"siegel": Siegel(self.speicher, f"modell:{name}"), "bei_fremd": self._wache_datei_fremd}

    def _wache_datei_fremd(self, pfad) -> None:
        """Eine Modelldatei trägt einen Stand, den die Wache nicht geschrieben hat: Alarm WS-001."""
        from .siegel import REGEL
        name = getattr(pfad, "name", str(pfad))
        self._selbst_alarme.append(Alarm(
            titel="Wache-Dateien verändert",
            text=(f"Die Modelldatei {name} hat einen Inhalt, den die Wache nicht selbst geschrieben hat (SHA-256 "
                  "unbekannt). Der fremde Stand wurde nicht geladen; die Wache rechnet mit dem bisherigen Stand "
                  "weiter oder lernt neu. Wer hat Dateien im Wache-Ordner (modelle/) geändert?"),
            schwere=Schwere.HOCH, regel=REGEL, quelle="wache", subjekt=f"Wache-Datei · {name}"))
        _log(f"Modelldatei {name}: fremder Stand – nicht geladen (WS-001)")

    def daempfung_aktualisieren(self) -> None:
        """Nach jedem Urteil (und in der Wartung): welche (Regel, Subjekt)-Paare sind oft genug
        harmlos, welche Programmpfade dämpfen den ML-Score, welche haben noch offene Alarme?"""
        try:
            self._gedaempft = self.speicher.gedaempft(int(self.e.get("daempfen_ab", 3)), mit_schwere=True)
        except Exception:
            self._gedaempft = {}
        try:
            self.detektor.feedback(self.speicher.fehlalarm_staende())
            self._offene_pfade = self.speicher.offene_pfade()
            self._gefahr_orte = self.speicher.gefahr_orte()
        except Exception as exc:
            self._fehler("urteile", exc)

    # --------------------------------------------------------------- Pipeline

    def _aufnehmen(self, liste: list[Ereignis]) -> None:
        # Ohne Warten einreihen: bei voller Schlange hing der Sensor sonst je Ereignis bis zu 1 s und sah
        # dabei nichts Neues. Verworfenes wird gezählt und gemeldet – nie still.
        weg = 0
        for e in liste:
            try:
                self.queue.put_nowait(e)
            except Exception:
                weg += 1
        if weg:
            self.verworfen += weg
            self._sensor_fehler("schlange", f"Ereignis-Flut: {weg} Ereignisse verworfen (Schlange voll)")

    def _sensor_fehler(self, name: str, text: str) -> None:
        self.sensor_fehler.append(f"{name}: {text.strip().splitlines()[-1][:160]}")
        del self.sensor_fehler[:-20]

    def _fehler(self, wo: str, exc: BaseException) -> None:
        """Fehler im Motor: protokollieren und zählen. Häufen sie sich, gilt die Wache als gestört."""
        jetzt = time.time()
        text = f"{wo}: {type(exc).__name__}: {str(exc)[:160]}"
        self._sensor_fehler("motor", text)
        self._letzter_fehler = jetzt
        self._fehlerzeiten.append(jetzt)
        if (not self.gestoert and len(self._fehlerzeiten) >= FEHLER_GRENZE
                and jetzt - self._fehlerzeiten[0] <= FEHLER_FENSTER):
            self.gestoert = text
            _log(f"Motor gestört – {text}")
            _protokoll("wache", "Wache gestört", "error", ergebnis=text)

    def _ruhig_pruefen(self) -> None:
        if self.gestoert and time.time() - self._letzter_fehler > RUHIG_NACH:
            _log(f"Motor läuft wieder ohne Fehler (vorher: {self.gestoert})")
            _protokoll("wache", "Wache läuft wieder normal", ergebnis=self.gestoert)
            self.gestoert = ""
            self._fehlerzeiten.clear()

    def _bewerten(self, e: Ereignis, alarme: list[Alarm]) -> None:
        """Ein Ereignis bewerten; neue Alarme hinten an `alarme`. Verdichtet werden nur die
        neuen – Alarme, die beim letzten Schreiben hängen blieben, sind schon verdichtet."""
        neue: list[Alarm] = []
        self._bewerten_in(e, neue)
        gemeldet = self._verdichten(neue, e)
        alarme.extend(gemeldet)
        belastet = bool(gemeldet) or "alarm" in (e.extra or {})
        if belastet:
            if e.pid and e.start:
                self._belastet[(e.pid, round(e.start, 3))] = e.zeit
                if len(self._belastet) > MAX_BELASTET:
                    del self._belastet[next(iter(self._belastet))]
            if e.exe:
                self._offene_pfade.add(e.exe.lower())
        self._profil_lernen(e, belastet)

    def _bewerten_in(self, e: Ereignis, alarme: list[Alarm]) -> None:
        # Taten der KIs: feste Regeln und das eigene KI-Modell (ML-003); die übrigen Modelle kennen diese
        # Ereignisart nicht. Nachgetragene Taten aus alten Protokollen sind Lernstoff, keine Alarme.
        if e.kategorie == KI:
            if e.aktion == "ki_ungemeldet" and not self.e.get("ki_alarm", False):
                e.extra = {**(e.extra or {}), "ki_fund": True}      # Schattenmodus: nur ins Protokoll
                ki_schatten(e)
                return
            lernbar = e.aktion in KI_LERNBAR
            if lernbar:          # Tempo je KI – vor dem Speichern gestempelt, damit Lernen und Bewerten gleich rechnen
                x = e.extra or {}
                # Nachgetragenes kommt mit alten Zeiten und nicht sortiert – eigenes Fenster, das laufende bleibt sauber
                b = self.ki_burst_nach if x.get("nachgetragen") else self.ki_burst
                e.extra = {**x, "burst": round(b.beobachten(str(x.get("ki") or e.prozess), e.zeit), 4)}
            if not (e.extra or {}).get("nachgetragen"):
                alarme.extend(self.regeln.pruefen(e))
                if lernbar and self.e.get("ki_ml", True):
                    try:
                        self._ki_bewerten(e, alarme)
                    except Exception as exc:
                        self._fehler("ki-modell", exc)
                    if self.e.get("agenten", True):
                        try:
                            score, _ = self.ki_folgen.bewerten(e)
                            if score:
                                self._abstimmen(e, "ki_ablauf", self.ki_folgen.ist_auffaellig(score),
                                                self.ki_folgen.partner_raenge, AB_ABFOLGE)
                        except Exception as exc:
                            self._fehler("ki-abläufe", exc)
            return
        # Jede Stufe einzeln abgesichert: scheitert Anreichern oder ML (z. B. Datenbank gesperrt),
        # laufen die festen Regeln trotzdem – fail-closed statt eines stillen Ereignisses.
        try:
            self._anreichern(e)
        except Exception as exc:
            self._fehler("anreichern", exc)
        if e.aktion.startswith("evtlog_"):
            # Aus den Ereignisprotokollen: nur die festen Regeln. Für die gelernten Modelle sind das
            # unbekannte Ereignisarten – sie wären allein deshalb „ungewöhnlich“.
            from .protokolle import INSTALLATION, SCHUTZLAGE
            if e.aktion in INSTALLATION:
                self._inventar_anstossen()
            elif e.aktion in SCHUTZLAGE:
                self._schutzlage_anstossen()
            alarme.extend(self.regeln.pruefen(e))
            return
        # NemiCLIs eigener llama-server (geprüfter Build): die gelernten Modelle schlagen bei jedem Neustart an
        # (neuer Prozess, Speicher beim Laden) – sie bewerten ihn nicht; die festen Regeln schon.
        eigen = e.kategorie != DATEI and eigener_server(e)
        if eigen:
            self.regeln.treffer["eigen"] += 1
        ml: tuple | None = None
        stelle = len(alarme)
        if self.e["ml"] and not eigen:
            try:
                d = self.datei_detektor if e.kategorie == DATEI else self.detektor
                score, gruende = d.bewerten(e)
                e.score = round(score, 4)
                raenge = d.schatten_raenge(e)
                if raenge[0] is not None and d is self.detektor:
                    e.extra = {**(e.extra or {}), "nb": round(raenge[0], 4)}
                e.anomalie = d.ist_anomalie(score)
                if d.trainiert:
                    self._abstimmen(e, "dateien" if e.kategorie == DATEI else "programme", score >= AB, raenge)
                if e.anomalie:
                    self.anomalien += 1
                    d.anomalien += 1
                    ml = d, score, gruende
            except Exception as exc:
                self._fehler("ml", exc)
        if self.e.get("dl", True) and not eigen:
            try:
                self._folgen_bewerten(e, alarme)
            except Exception as exc:
                self._fehler("folgen-netz", exc)
        if self.e.get("netz", True) and (e.kategorie == NETZ or e.aktion == "process_stop"):
            try:
                self._netz_bewerten(e, alarme)
            except Exception as exc:
                self._fehler("netzwaechter", exc)
        treffer = self.regeln.pruefen(e)
        alarme.extend(treffer)
        if ml is not None:
            if self._ml_meldet(e, *ml, zweite=bool(treffer)):
                if e.schwere < Schwere.MITTEL:
                    e.schwere = Schwere.MITTEL
                alarme.insert(stelle, self._ml_alarm(e, *ml[1:]))
            else:
                self.ml_notiert += 1
        if e.kategorie == PROZESS:
            try:
                neu = self.absolvierung.verarbeiten(e)
            except Exception as exc:
                self._fehler("programm-absolvierung", exc)
            else:
                if ABSOLVIERUNG_REGEL not in self.regeln.stumm:
                    alarme.extend(a for a in neu if not self.regeln.paar_stumm(a.regel, a.subjekt))

    def _ml_meldet(self, e: Ereignis, d: Detektor, score: float, gruende: list[str], zweite: bool) -> bool:
        """Der Score ist ein Rang: ein fester Anteil liegt immer über der Schwelle, auch wenn alles in Ordnung ist.
        Allein meldet das Modell deshalb erst ab `ml_allein`, darunter nur mit einer zweiten, unabhängigen Stimme:
        eine Regel, ein Folgen-Netz (auch im Schattenmodus) oder nie gesehene Merkmale. Sonst steht der Fund nur
        am Ereignis (`anomalie`). Der Netz-Wald zählt nicht – gleiche Bauart, gleiche Fehler."""
        if zweite or not d.trainiert or score >= float(self.e.get("ml_allein", 0.995)):
            return True
        x = e.extra or {}
        return bool(any(g.startswith(NIE_GESEHEN) for g in gruende)
                    or x.get("dl") and self.folgen.ist_auffaellig(x["dl"])
                    or x.get("netz_dl") and self.netz_folgen.ist_auffaellig(x["netz_dl"]))

    def _folgen_bewerten(self, e: Ereignis, alarme: list[Alarm]) -> None:
        score, beschreibung = self.folgen.bewerten(e)
        if not score:
            return
        e.extra = {**(e.extra or {}), "dl": round(score, 4)}
        self._abstimmen(e, "ablauf", self.folgen.ist_auffaellig(score), self.folgen.partner_raenge, AB_ABFOLGE)
        if not self.folgen.ist_auffaellig(score):
            return
        self.dl_auffaellig += 1
        self.folgen.auffaellig += 1
        if self.e.get("dl_alarm", False):
            alarme.append(self._dl_alarm(e, score, beschreibung))
        else:
            e.extra = {**e.extra, "dl_fund": True}        # kein Alarm, aber auch kein Lernstoff
            self.folgen.schatten_melden(e, score, beschreibung)

    def _netz_bewerten(self, e: Ereignis, alarme: list[Alarm]) -> None:
        """Netzwächter: ML (erst nach dem ersten Training) und DL. Schattenmodus = nur Protokoll."""
        if e.aktion != "conn_open":
            self.netz_folgen.bewerten(e)                 # Prozess-Ende schließt seine Kette
            return
        ml, gruende = self.netz_detektor.bewerten(e) if self.netz_detektor.trainiert else (0.0, [])
        dl, schritt = self.netz_folgen.bewerten(e)
        e.extra = {**e.extra, "netz_ml": round(ml, 4), **({"netz_dl": round(dl, 4)} if dl else {})}
        ml_auff = self.netz_detektor.trainiert and self.netz_detektor.ist_anomalie(ml)
        dl_auff = bool(dl) and self.netz_folgen.ist_auffaellig(dl)
        if self.netz_detektor.trainiert:
            self._abstimmen(e, "netz", ml_auff, self.netz_detektor.schatten_raenge(e))
        if dl:
            self._abstimmen(e, "netz_ablauf", dl_auff, self.netz_folgen.partner_raenge, AB_ABFOLGE)
        if not (ml_auff or dl_auff):
            return
        self.netz_auffaellig += 1
        if ml_auff:
            self.netz_detektor.anomalien += 1
        if dl_auff:
            self.netz_folgen.auffaellig += 1
        if self.e.get("netz_alarm", False):
            if ml_auff:
                alarme.append(self._netz_alarm(e, "ML-002", ml, gruende))
            if dl_auff:
                alarme.append(self._netz_alarm(e, "DL-002", dl, [f"ungewöhnlicher Schritt: {schritt}"]))
        else:
            e.extra = {**e.extra, "netz_fund": True}    # kein Alarm, aber auch kein Lernstoff
            self.netz_schatten.melden(e, ml, dl, gruende, schritt)

    def _netz_alarm(self, e: Ereignis, regel: str, score: float, gruende: list[str]) -> Alarm:
        ziel = (e.extra or {}).get("name") or e.ziel
        quelle = "Netz-Modell" if regel == "ML-002" else "Netz-Folgen"
        return Alarm(
            titel=f"Ungewöhnliche Verbindung: {e.prozess or '?'} → {ziel}",
            text=(f"{quelle}: auffälliger als {score:.1%} des Gelernten. Auslöser: "
                  f"{'; '.join(gruende) or 'Abweichung vom Gelernten'}. Ziel {e.ziel}:{e.zielport}. Ereignis: {e.text}"),
            schwere=Schwere.HOCH if score >= 0.999 else Schwere.MITTEL,
            regel=regel, ereignis_id=e.id, quelle="netz", score=round(score, 4), zeit=e.zeit,
            subjekt=f"{e.prozess or '?'} → {domain_von(e)}")

    def _ki_bewerten(self, e: Ereignis, alarme: list[Alarm]) -> None:
        """KI-Modell (ML-003): erst nach dem ersten Training. Schattenmodus = nur ki_schatten.log."""
        d = self.ki_detektor
        if not d.trainiert:
            return
        score, gruende = d.bewerten(e)
        raenge = d.schatten_raenge(e)
        with d._lock:
            d.merkmale.gesehen(e)                        # das nächste Mal ist es nicht mehr „neu“
        e.score = round(score, 4)
        e.extra = {**(e.extra or {}), "ki_ml": e.score}
        self._abstimmen(e, "ki", d.ist_anomalie(score), raenge)
        if not d.ist_anomalie(score):
            return
        d.anomalien += 1
        self.ki_auffaellig += 1
        if self.e.get("ki_ml_alarm", False):
            alarme.append(self._ki_alarm(e, score, gruende))
        else:
            e.extra["ki_fund"] = True                    # kein Alarm, aber auch kein Lernstoff
            ki_schatten(e, f"ML-003 {score:.1%} {'; '.join(gruende) or 'Abweichung vom Gelernten'}")

    def _ki_alarm(self, e: Ereignis, score: float, gruende: list[str]) -> Alarm:
        x = e.extra or {}
        ki = x.get("ki") or e.prozess or "KI"
        was = tat_text(e) or e.text
        return Alarm(
            titel=f"Ungewöhnliche Tat einer KI: {ki}",
            text=(f"KI-Modell: auffälliger als {score:.1%} der gelernten Taten. Auslöser: "
                  f"{'; '.join(gruende) or 'Abweichung vom Gelernten'}. "
                  f"{x.get('werkzeug') or e.prozess}: {' '.join(was.split())[:300]}"),
            schwere=Schwere.HOCH if score >= 0.999 else Schwere.MITTEL,
            regel="ML-003", ereignis_id=e.id, quelle="ki", score=round(score, 4), zeit=e.zeit,
            subjekt=ki_subjekt(e))

    def _besitzer_schleife(self) -> None:
        """Besitzer neuer öffentlicher Netze nachfragen – eins alle 3 s, Bekanntes kommt aus dem Speicher."""
        while not self._stopp.wait(3.0):
            if not self._besitzer_offen or not self.e.get("netz_besitzer", True):
                continue
            try:
                self.auskunft.besitzer(self._besitzer_offen.pop())
            except KeyError:
                continue
            except Exception as exc:
                self._sensor_fehler("netz-auskunft", f"{type(exc).__name__}: {exc}")

    def _durchlauf(self, stapel: list[Ereignis], alarme: list[Alarm], zuletzt: float) -> float:
        """Ein Takt der Hauptschleife. Gibt die Zeit des letzten Schreibens zurück."""
        try:
            e = self.queue.get(timeout=0.5)
        except Empty:
            e = None
        if e is not None:
            try:
                self._bewerten(e, alarme)
            except Exception as exc:
                self._fehler("bewerten", exc)
            stapel.append(e)
            self.verarbeitet += 1
            self._seit_training += 1
            self.letztes_ereignis = e.zeit
        jetzt = time.time()
        if jetzt - self._baseline_geprueft > 300:
            self._baseline_geprueft = jetzt
            if (self.baseline.aktualisieren()
                    and str(self.baseline.lauf) != self.speicher.meta("training_vollscan", "")):
                # Neuer Vollscan: das Modell lernt mit dem neuen Stand neu, ohne den Zeitabstand abzuwarten.
                _log(f"Neuer Vollscan-Stand (Lauf {self.baseline.lauf}) – Training folgt")
                self._seit_training = max(self._seit_training, self.e["training_alle"])
                self._training_sofort = True
        while self._selbst_alarme:
            alarme.append(self._selbst_alarme.popleft())
        # Bei einem Alarm sofort: sein Schnappschuss (Signatur, Prüfsumme) liest das Ereignis aus dem Speicher.
        if stapel and (alarme or len(stapel) >= 50 or jetzt - zuletzt > 1.5):
            zuletzt = jetzt
            if len(stapel) > MAX_STAPEL:
                self.verworfen += len(stapel) - MAX_STAPEL
                del stapel[:-MAX_STAPEL]
            self.speicher.ereignisse_schreiben(stapel)
            stapel.clear()
        if alarme:
            if len(alarme) > MAX_STAPEL:                  # Datenbank länger gesperrt: nicht endlos sammeln
                self._sensor_fehler("alarme", f"{len(alarme) - MAX_STAPEL} Alarme verworfen (nicht schreibbar)")
                del alarme[:-MAX_STAPEL]
            self.speicher.alarme_schreiben(alarme)
            if len(self._geschrieben) > 5000:
                self._geschrieben &= {v[0] for v in self._zuletzt.values()}
            self._geschrieben.update(a.id for a in alarme)
            schnappschuss_planen(self.speicher, alarme)
            self.alarme += len(alarme)
            for cb in self.bei_alarm:
                try:
                    cb(list(alarme))
                except Exception as exc:
                    self._sensor_fehler("alarm-meldung", f"{type(exc).__name__}: {exc}")
            alarme.clear()
        if self._training_faellig(jetzt) and not self._spielt(jetzt):
            self._seit_training = 0
            self._training_starten()
        return zuletzt

    def _spielt(self, jetzt: float) -> bool:
        """Läuft ein Spiel im Vordergrund? Dann wartet das automatische Lernen. Höchstens alle 30 s nachgesehen."""
        if jetzt - self._spiel_geprueft > 30:
            self._spiel_geprueft = jetzt
            try:
                from .lebendig import spiel_im_vordergrund
                self._spiel_laeuft = spiel_im_vordergrund() is not None
            except Exception:
                self._spiel_laeuft = False
        return self._spiel_laeuft

    def _training_faellig(self, jetzt: float) -> bool:
        if not (self.e["ml"] and self.e["lernen"]) or self.detektor.pausiert or self._ml_training:
            return False
        if self._seit_training >= self.e["training_alle"] and self._training_abstand_um(jetzt):
            return True
        return (not self.detektor.trainiert and self._seit_training >= self.e["min_training"]
                and (self._training_sofort or jetzt - self._training_zuletzt >= KALTSTART_ABSTAND_S))

    def _training_starten(self) -> bool:
        """Automatisches Training im eigenen Faden: die Bewertung läuft derweil mit den bisherigen Modellen
        weiter (Detektor.trainieren setzt das neue Modell erst am Ende unter seinem Lock ein)."""
        if self._ml_training:
            return False
        self._ml_training = True

        def _lauf():
            try:
                self._vielleicht_trainieren()
            except Exception as exc:
                self._fehler("training", exc)
            finally:
                self._ml_training = False

        threading.Thread(target=_lauf, daemon=True, name="wache-training").start()
        return True

    def _training_abstand_um(self, jetzt: float) -> bool:
        """Automatisch höchstens alle `training_stunden` – sonst lernt der Wald alle paar Minuten aus fast
        denselben Daten, und die drei Vorversionen zum Zurückdrehen wären nur Minuten alt."""
        if self._training_sofort:
            return True
        abstand = float(self.e.get("training_stunden", 6.0)) * 3600
        return jetzt - self._training_zuletzt >= abstand

    def _schleife(self) -> None:
        stapel: list[Ereignis] = []
        alarme: list[Alarm] = []
        zuletzt = time.time()
        while not self._stopp.is_set():
            try:
                zuletzt = self._durchlauf(stapel, alarme, zuletzt)
                self._ruhig_pruefen()
            except Exception as exc:
                # Ereignisse und Alarme bleiben im Stapel und werden im nächsten Takt
                # erneut geschrieben; nur das Ereignis, das den Fehler auslöste, fehlt.
                self._fehler("schleife", exc)
                self._stopp.wait(0.5)
        try:
            if stapel:
                self.speicher.ereignisse_schreiben(stapel)
            if alarme:
                self.speicher.alarme_schreiben(alarme)
        except Exception as exc:
            self._fehler("beenden", exc)

    def _anreichern(self, e: Ereignis) -> None:
        """Vor der Bewertung: Ereignisrate stempeln, Erstsichtung markieren. Das Profil
        schreibt erst `_profil_lernen` – nach der Bewertung."""
        x = e.extra or {}
        if e.kategorie == DATEI:
            burst = self.datei_burst.beobachten((x.get("ordner") or "").lower(), e.zeit)
        else:
            burst = self.burst.beobachten(e.prozess, e.zeit)
        e.extra = {**x, "burst": round(burst, 4)}
        if e.kategorie == NETZ and e.aktion == "conn_open" and self.e.get("netz", True):
            neu: dict = {"ziele_min": self.ziele_min.beobachten(e.prozess, e.ziel, e.zeit)}
            if x.get("extern") and e.ziel:
                name = self.auskunft.name(e.ziel, pid=e.pid)
                if name:
                    neu["name"] = name
                if self.e.get("netz_besitzer", True) and len(self._besitzer_offen) < 500:
                    self._besitzer_offen.add(e.ziel)
            e.extra = {**e.extra, **neu}
        if (e.kategorie == PROZESS and e.prozess and e.aktion == "process_start"
                and not self.speicher.profil_bekannt(e.prozess)):
            e.extra = {**e.extra, "erstmals": True}
            if e.schwere < Schwere.NIEDRIG:
                e.schwere = Schwere.NIEDRIG
        if e.kategorie in (PROZESS, NETZ) and self.e.get("ki", True):
            erkannt = self.ki_baum.markieren(e)          # extra["ki"]; neue KI über ihr Gespräch mit einem KI-Dienst
            if erkannt is not None:
                self._aufnehmen([erkannt])

    def _kette_belastet(self, e: Ereignis) -> bool:
        if e.pid and e.start and (e.pid, round(e.start, 3)) in self._belastet:
            return True
        if e.ppid and e.eltern_start and (e.ppid, round(e.eltern_start, 3)) in self._belastet:
            return True
        return bool(e.exe) and (e.exe.lower() in self._offene_pfade
                                or bool(self._gefahr_orte) and e.exe.lower().startswith(self._gefahr_orte))

    def _rueckhalt(self, jetzt: float) -> dict:
        """Grenzen für `lern_ereignisse`: Auffälliges erst nach der Wartezeit lernen."""
        dauer, ab = rueckhalt(self.e)
        return {"auffaellig_bis": jetzt - dauer, "auffaellig_ab": ab}

    def _profil_nachholen(self, jetzt: float | None = None) -> int:
        """Nach der Wartezeit ins Profil, was `_profil_lernen` als auffällig zurückgestellt hat und seither
        unbelastet blieb."""
        grenze = (jetzt or time.time()) - rueckhalt(self.e)[0]
        marke, n = float(self.speicher.meta("profil_nachgeholt", "0") or 0), 0
        if marke and marke < grenze:
            for e in self.speicher.lern_ereignisse(marke, grenze, limit=0, ohne_ki=True):
                if (e.extra or {}).get("profil_offen"):
                    self._profil_lernen(e, belastet=False, nachholen=True)
                    n += 1
        if marke < grenze:
            self.speicher.meta_setzen("profil_nachgeholt", str(grenze))
        return n

    def _profil_lernen(self, e: Ereignis, belastet: bool, nachholen: bool = False) -> None:
        """Profil fortschreiben – nur, wenn weder das Ereignis noch seine Kette einen Alarm hat. Auffälliges wird
        zurückgestellt (`_profil_nachholen`), damit es nicht nach dem ersten Mal als bekannt gilt."""
        if belastet or self._kette_belastet(e):
            return
        dauer, ab = rueckhalt(self.e)
        if e.anomalie and dauer and e.score >= ab and not nachholen:
            e.extra = {**(e.extra or {}), "profil_offen": True}
            return
        x = e.extra or {}
        stunde = datetime.fromtimestamp(e.zeit).hour
        if e.kategorie == NETZ and e.prozess and e.zielport:
            self.speicher.profil_fortschreiben(e.prozess, stunde=stunde, port=e.zielport)
            return
        if e.kategorie != PROZESS or not e.prozess:
            return
        if e.eltern and e.aktion == "process_start":
            self.speicher.profil_fortschreiben(e.eltern, stunde=stunde, kind=e.prozess)
        neu = self.speicher.profil_fortschreiben(
            e.prozess, exe=e.exe, eltern=e.eltern, nutzer=e.nutzer,
            cpu=float(x.get("cpu", 0.0)), mem=float(x.get("mem_mb", 0.0)), stunde=stunde)
        if neu and e.aktion == "process_start":
            self.neue_profile += 1

    def _ml_alarm(self, e: Ereignis, score: float, gruende: list[str]) -> Alarm:
        subjekt = e.prozess or e.datei or e.ziel or "Systemereignis"
        return Alarm(
            titel=f"Anomalie: {subjekt}",
            text=(f"Auffälliger als {score:.1%} des gelernten Normalbilds. Auslöser: "
                  f"{'; '.join(gruende) if gruende else 'Abweichung vom Normalbild'}. "
                  f"Ereignis: {e.text}"),
            schwere=Schwere.HOCH if score >= 0.995 else Schwere.MITTEL,
            regel="ML-001", ereignis_id=e.id, quelle="ml", score=round(score, 4), zeit=e.zeit,
            subjekt=f"{subjekt} · {e.aktion}")

    def _dl_alarm(self, e: Ereignis, score: float, beschreibung: str) -> Alarm:
        subjekt = e.prozess or "Prozess"
        schritt = beschreibung.split(": ", 1)[-1].split(" (p=")[0]
        return Alarm(
            titel=f"Ungewöhnlicher Ablauf: {subjekt}",
            text=(f"Das Folgen-Netz hält diesen Schritt in der Prozess-Kette für überraschender als "
                  f"{score:.1%} der gelernten Abläufe. Schritt: {beschreibung}. Ereignis: {e.text}"),
            schwere=Schwere.HOCH if score >= 0.999 else Schwere.MITTEL,
            regel="DL-001", ereignis_id=e.id, quelle="dl", score=round(score, 4), zeit=e.zeit,
            subjekt=f"{subjekt} · {schritt}")

    def _verdichten(self, alarme: list[Alarm], e: Ereignis) -> list[Alarm]:
        """Gleicher Alarm (Regel + Subjekt) innerhalb des Cooldowns → Zähler am ersten hoch,
        keine neue Zeile; das Ereignis merkt sich den Alarm (`extra.alarm`), damit es nicht
        gelernt wird, solange der Alarm offen ist. Schwerer als der erste oder der erste schon
        beurteilt → neuer Alarm. Nur bei Mengen-Regeln: gedämpfte Paare werden bloß gezählt,
        bekannte Subjekte kommen eine Stufe leiser. Muster-Regeln (R001 …) bleiben immer laut."""
        out: list[Alarm] = []
        bekannt: bool | None = None
        for a in alarme:
            key = (a.regel, a.subjekt.lower())
            menge = a.regel in MENGENREGELN
            gedaempft = self._gedaempft.get(key) if menge else None
            if gedaempft and menge and bekannt is None:
                try:
                    bekannt = self.speicher.programm_bekannt(e) and not self._fremder_ort(e)
                except Exception:
                    bekannt = False
            # Verglichen wird mit der Schwere, die gespeichert würde: Bekannte Programme kommen eine Stufe leiser
            # (unten), und so leise stehen auch ihre harmlos-Urteile in der Datenbank. Mit der lauteren rohen Stufe
            # griff die Dämpfung bei ihnen nie – dasselbe Programm weckte hunderte Male.
            gespeichert = int(a.schwere) - 1 if bekannt and a.schwere > Schwere.NIEDRIG else int(a.schwere)
            if gedaempft and a.schwere < Schwere.KRITISCH and gespeichert <= gedaempft[1]:
                self.gedaempft_zaehler[key] = self.gedaempft_zaehler.get(key, 0) + 1
                continue
            roh = int(a.schwere)                          # vor dem Leiserstellen – Maß für „schwerer“
            alt = self._zuletzt.get(key)
            if alt and 0 <= a.zeit - alt[1] < self.e["cooldown"] and roh <= alt[2]:
                try:
                    stand = self.speicher.alarm_zaehlen(alt[0], a.zeit)
                except Exception as exc:                  # Zählen gescheitert: Alarm lieber neu zeigen
                    self._fehler("alarm-zaehlen", exc)
                    stand = "beurteilt"
                if stand == "fehlt" and alt[0] in self._geschrieben:
                    stand = "beurteilt"                   # gelöscht, nicht nur noch ungeschrieben: neuer Alarm
                if stand != "beurteilt":
                    self._zuletzt[key] = (alt[0], a.zeit, alt[2])   # gleitend: solange es weitergeht, EIN Alarm
                    self.verdichtet += 1
                    e.extra = {**(e.extra or {}), "alarm": alt[0]}
                    continue
            if menge and bekannt is None:
                try:
                    bekannt = self.speicher.programm_bekannt(e) and not self._fremder_ort(e)
                except Exception:
                    bekannt = False
            if menge and bekannt and a.schwere > Schwere.NIEDRIG:
                a.schwere = Schwere(int(a.schwere) - 1)
            self._zuletzt[key] = (a.id, a.zeit, roh)
            out.append(a)
        if len(self._zuletzt) > 2000:                     # nur Abgelaufenes vergessen, laufende Verdichtung bleibt
            grenze = e.zeit - self.e["cooldown"]
            self._zuletzt = {k: v for k, v in self._zuletzt.items() if v[1] >= grenze}
            if len(self._zuletzt) > 2000:
                self._zuletzt.clear()
        return out

    def _fremder_ort(self, e: Ereignis) -> bool:
        """Läuft das Programm aus Temp oder von außerhalb der installierten Software? Dann gilt
        „bekannt“ (am Namen) nicht – derselbe Name an fremdem Ort ist ein anderes Programm."""
        exe = (e.exe or "").lower()
        if not exe:
            return False
        return "\\temp\\" in exe or bool(self.prozess_merkmale._ausserhalb(e.exe))

    # --------------------------------------------------------------- Training

    def _profile_spiegeln(self) -> None:
        self.prozess_merkmale.profile_setzen(self.speicher.profile(), self.speicher.software_pfade())

    def _vielleicht_trainieren(self) -> dict:
        n = self.speicher.anzahl_ereignisse()
        if n < self.e["min_training"]:
            return {"ok": False, "grund": f"nur {n} Ereignisse, {self.e['min_training']} nötig"}
        return self.trainieren()

    def trainieren(self, wer: str = "Wache") -> dict:
        """Beide Detektoren nachtrainieren, danach das Folgen-Netz. Trainiert der Nutzer selbst,
        endet eine Pause nach dem Zurückdrehen."""
        if wer == "Nutzer":
            for d in (self.detektor, self.datei_detektor, self.netz_detektor, self.ki_detektor):
                d.pause_aufheben()
            for o in (self.folgen.ordner, self.netz_folgen.ordner, self.ki_folgen.ordner):
                _folgen_modul.pause_marke(o).unlink(missing_ok=True)
        with self._lock:
            self._profile_spiegeln()
            self.daempfung_aktualisieren()
            jetzt = time.time()
            karenz = float(self.e.get("ml_karenz_h", 24.0)) * 3600
            alle = self.speicher.lern_ereignisse(jetzt - 7 * 86400, jetzt - karenz, limit=ML_LERN_MAX,
                                                 ohne_ki=True, **self._rueckhalt(jetzt))       # KI-Taten lernt ein eigenes Modell
            dateien = [x for x in alle if x.kategorie == DATEI]
            andere = [x for x in alle if x.kategorie != DATEI]
            ergebnis = self.detektor.trainieren(andere)
            if ergebnis.get("ok"):
                self._pruefstand(andere)
            if self.datei_detektor.pausiert and wer != "Nutzer":
                ergebnis["dateien"] = {"ok": False, "grund": "zurückgedreht – lernt erst nach einem Training durch den Nutzer"}
            elif len(dateien) >= self.e["min_training_dateien"]:
                ergebnis["dateien"] = self.datei_detektor.trainieren(dateien)
            else:
                ergebnis["dateien"] = {"ok": False, "grund": f"nur {len(dateien)} Datei-Ereignisse, "
                                                             f"{self.e['min_training_dateien']} nötig"}
            netz = [x for x in andere if x.kategorie == NETZ and x.aktion == "conn_open"]
            mindest = int(self.e.get("min_training_netz", 200))
            if not self.e.get("netz", True):
                ergebnis["netz"] = {"ok": False, "grund": "Netzwächter ist aus"}
            elif self.netz_detektor.pausiert and wer != "Nutzer":
                ergebnis["netz"] = {"ok": False, "grund": "zurückgedreht – lernt erst nach einem Training durch den Nutzer"}
            elif len(netz) >= mindest:
                ergebnis["netz"] = self.netz_detektor.trainieren(netz)
            else:
                ergebnis["netz"] = {"ok": False, "grund": f"nur {len(netz)} Verbindungen, {mindest} nötig"}
            ergebnis["ki"] = self._ki_trainieren(wer, jetzt, karenz)
        self._training_zuletzt = time.time()
        self._training_sofort = False
        self.speicher.meta_setzen("training_zuletzt", str(self._training_zuletzt))
        self.speicher.meta_setzen("training_vollscan", str(getattr(self.baseline, "lauf", 0)))
        kurz = (f"Prozesse: {ergebnis.get('ereignisse', 0)} Ereignisse in {ergebnis.get('sekunden', 0)}s "
                f"(Lauf {ergebnis.get('laeufe', 0)}) · Dateien: "
                + (f"{ergebnis['dateien'].get('ereignisse')} Ereignisse" if ergebnis["dateien"].get("ok")
                   else ergebnis["dateien"].get("grund", "?"))
                + " · Netz: " + (f"{ergebnis['netz'].get('ereignisse')} Verbindungen" if ergebnis["netz"].get("ok")
                                 else ergebnis["netz"].get("grund", "?"))
                + " · KI: " + (f"{ergebnis['ki'].get('ereignisse')} Taten" if ergebnis["ki"].get("ok")
                               else ergebnis["ki"].get("grund", "?")))
        _log(f"Training ({wer}) – {kurz}")
        _protokoll("wache_training", f"Modell nachtrainiert ({wer})", ergebnis=kurz)
        ergebnis["folgen"] = self.folgen_trainieren(wer, erzwingen=(wer == "Nutzer"))
        ergebnis["netz_folgen"] = self.netz_folgen_trainieren(wer, erzwingen=(wer == "Nutzer"))
        ergebnis["ki_folgen"] = self.ki_folgen_trainieren(wer, erzwingen=(wer == "Nutzer"))
        for cb in self.bei_training:
            try:
                cb(ergebnis)
            except Exception:
                pass
        return ergebnis

    def _pruefstand(self, ereignisse: list[Ereignis]) -> None:
        from . import pruefstand
        try:
            self.pruefstand = pruefstand.messen(ereignisse, self.detektor.vektoren)
            _log(pruefstand.zeile(self.pruefstand))
        except Exception as exc:
            self._fehler("pruefstand", exc)

    def _ki_trainieren(self, wer: str, jetzt: float, karenz: float) -> dict:
        """KI-Modell aus den Taten der KIs (auch nachgetragenen) – längeres Fenster, weil KIs nicht täglich
        arbeiten; ohne Taten mit offenem oder echtem Alarm und ohne Schatten-Funde."""
        if not (self.e.get("ki", True) and self.e.get("ki_ml", True)):
            return {"ok": False, "grund": "KI-Modell ist aus"}
        if self.ki_detektor.pausiert and wer != "Nutzer":
            return {"ok": False, "grund": "zurückgedreht – lernt erst nach einem Training durch den Nutzer"}
        taten = self._ki_taten(jetzt, karenz)
        mindest = int(self.e.get("min_training_ki", 200))
        if len(taten) < mindest:
            return {"ok": False, "grund": f"nur {len(taten)} Taten, {mindest} nötig"}
        return self.ki_detektor.trainieren(taten)

    def _ki_taten(self, jetzt: float, karenz: float) -> list[Ereignis]:
        tage = float(self.e.get("ki_lern_tage", 30))
        return [x for x in self.speicher.lern_ereignisse(jetzt - tage * 86400, jetzt - karenz, limit=ML_LERN_MAX,
                                                         kategorie=KI, **self._rueckhalt(jetzt))
                if x.aktion in KI_LERNBAR]

    def ki_folgen_trainieren(self, wer: str = "Wache", *, erzwingen: bool = False, warten: bool = False) -> str:
        """KI-Abläufe (nur Agent-Wächter, kein eigener Alarm) – Takt und Karenz wie beim Folgen-Netz."""
        if not (self.e.get("agenten", True) and self.e.get("ki", True) and self.e.get("ki_ml", True)):
            return "KI-Abläufe sind aus"
        if self._ki_folgen_training:
            return "KI-Abläufe trainieren schon"
        if not erzwingen and _folgen_modul.pausiert(self.ki_folgen.ordner):
            return "KI-Abläufe: zurückgedreht, lernen erst nach einem Training durch den Nutzer wieder"
        abstand = float(self.e.get("dl_training_stunden", 6.0)) * 3600
        if not erzwingen and self.ki_folgen.zuletzt and time.time() - self.ki_folgen.zuletzt < abstand:
            return "KI-Abläufe: nächstes Training später"
        self._ki_folgen_training = True

        def _lauf():
            try:
                with self._dl_lock:
                    jetzt = time.time()
                    taten = self._ki_taten(jetzt, float(self.e.get("dl_karenz_h", 24.0)) * 3600)
                    r = self.ki_folgen.trainieren(taten, abbruch=self._stopp.is_set)
                kurz = (f"{r['version']}: {r['folgen']} Ketten aus {r['ereignisse']} Taten, {r['sekunden']}s"
                        if r.get("ok") else r.get("grund", "?"))
                _log(f"KI-Abläufe ({wer}) – {kurz}")
                _protokoll("wache_training", f"KI-Abläufe trainiert ({wer})", ergebnis=kurz)
            except Exception as exc:
                self._sensor_fehler("ki-ablauf-training", f"{type(exc).__name__}: {exc}")
            finally:
                self._ki_folgen_training = False

        t = threading.Thread(target=_lauf, daemon=True, name="wache-kifolgen")
        t.start()
        if warten:
            t.join()
        return "KI-Abläufe: Training gestartet"

    def folgen_trainieren(self, wer: str = "Wache", *, erzwingen: bool = False, warten: bool = False) -> str:
        """Folgen-Netz im eigenen Thread trainieren (dauert Sekunden bis Minuten).
        Ohne `erzwingen` höchstens alle `dl_training_stunden`."""
        if not self.e.get("dl", True):
            return "Folgen-Netz ist aus"
        if self._folgen_training:
            return "Folgen-Netz trainiert schon"
        abstand = float(self.e.get("dl_training_stunden", 6.0)) * 3600
        if not erzwingen and _folgen_modul.pausiert(self.folgen.ordner):
            return "Folgen-Netz: zurückgedreht, lernt erst nach einem Training durch den Nutzer wieder"
        if not erzwingen and self.folgen.zuletzt and time.time() - self.folgen.zuletzt < abstand:
            return "Folgen-Netz: nächstes Training später"
        self._folgen_training = True

        def _lauf():
            try:
                jetzt = time.time()
                karenz = float(self.e.get("dl_karenz_h", 24.0)) * 3600
                ev = self.speicher.lern_ereignisse(jetzt - 7 * 86400, jetzt - karenz, limit=60_000, ohne_ki=True,
                                                   **self._rueckhalt(jetzt))
                with self._dl_lock:
                    r = self.folgen.trainieren(ev, abbruch=self._stopp.is_set)
                if r.get("ok"):
                    kurz = (f"{r['version']}: {r['folgen']} Ketten aus {r['ereignisse']} Ereignissen, "
                            f"{r['vokabular']} Zeichen, Verlust {r['verlust']}, {r['sekunden']}s")
                else:
                    kurz = r.get("grund", "?")
                _log(f"Folgen-Netz ({wer}) – {kurz}")
                _protokoll("wache_training", f"Folgen-Netz trainiert ({wer})", ergebnis=kurz)
            except Exception as exc:
                self._sensor_fehler("folgen-training", f"{type(exc).__name__}: {exc}")
            finally:
                self._folgen_training = False

        t = threading.Thread(target=_lauf, daemon=True, name="wache-folgen")
        t.start()
        if warten:
            t.join()
        return "Folgen-Netz-Training gestartet"

    def netz_folgen_trainieren(self, wer: str = "Wache", *, erzwingen: bool = False, warten: bool = False) -> str:
        """Netz-Folgen (DL-002) im eigenen Thread – gleicher Takt und gleiche Karenz wie das Folgen-Netz."""
        if not self.e.get("netz", True):
            return "Netzwächter ist aus"
        if self._netz_training:
            return "Netz-Folgen trainieren schon"
        if not erzwingen and _folgen_modul.pausiert(self.netz_folgen.ordner):
            return "Netz-Folgen: zurückgedreht, lernen erst nach einem Training durch den Nutzer wieder"
        abstand = float(self.e.get("dl_training_stunden", 6.0)) * 3600
        if not erzwingen and self.netz_folgen.zuletzt and time.time() - self.netz_folgen.zuletzt < abstand:
            return "Netz-Folgen: nächstes Training später"
        self._netz_training = True

        def _lauf():
            try:
                jetzt = time.time()
                karenz = float(self.e.get("dl_karenz_h", 24.0)) * 3600
                ev = [x for x in self.speicher.lern_ereignisse(jetzt - 7 * 86400, jetzt - karenz, limit=60_000,
                                                               ohne_ki=True, **self._rueckhalt(jetzt))
                      if (x.kategorie == NETZ and x.aktion == "conn_open") or x.aktion == "process_stop"]
                with self._dl_lock:
                    r = self.netz_folgen.trainieren(ev, abbruch=self._stopp.is_set)
                if r.get("ok"):
                    kurz = (f"{r['version']}: {r['folgen']} Ketten aus {r['ereignisse']} Ereignissen, "
                            f"{r['vokabular']} Zeichen, Verlust {r['verlust']}, {r['sekunden']}s")
                else:
                    kurz = r.get("grund", "?")
                _log(f"Netz-Folgen ({wer}) – {kurz}")
                _protokoll("wache_training", f"Netz-Folgen trainiert ({wer})", ergebnis=kurz)
            except Exception as exc:
                self._sensor_fehler("netz-training", f"{type(exc).__name__}: {exc}")
            finally:
                self._netz_training = False

        t = threading.Thread(target=_lauf, daemon=True, name="wache-netzfolgen")
        t.start()
        if warten:
            t.join()
        return "Netz-Folgen-Training gestartet"

    def ml_zurueckdrehen(self) -> str:
        """Alle Isolation-Forest-Modelle auf die vorige Version, automatisches Lernen pausiert."""
        with self._lock:
            modelle = (self.detektor, self.datei_detektor, self.netz_detektor, self.ki_detektor)
            texte = [_detektor_modul.zurueckdrehen(d.pfad) for d in modelle]
            for d in modelle:
                d.neu_laden_wenn_geaendert()
        _protokoll("wache", "ML-Modell zurückgedreht", ergebnis=" · ".join(texte))
        return "\n".join(texte)

    # --------------------------------------------------------------- Inventar

    def inventar_scannen(self) -> dict:
        eintraege = self.inventar.scan()
        with self._inventar_lock:
            bekannt = self.speicher.inventar_ids()
            weg = self.speicher.inventar_weg_ids()
            arten = self.speicher.inventar_arten()
            ohne_stand = self.speicher.inventar_ohne_stand(eintraege, self.inventar.gescheitert)
            ergebnis = self.speicher.inventar_abgleichen(eintraege, gescheitert=self.inventar.gescheitert)
        erster = not bekannt
        ergebnis["erster"] = erster
        ergebnis["sekunden"] = round(self.inventar.dauer, 2)
        ergebnis["zaehlung"] = dict(self.inventar.zaehlung)
        ergebnis["fehler"] = list(self.inventar.fehler)
        for f in ergebnis["fehler"]:                       # sichtbar in der Statuszeile „Fehler: …“
            self._sensor_fehler("inventar", str(f))
        ergebnis["gefahrenrunde"] = self._gefahrenrunde()
        ergebnis["cve"] = self._schwachstellen_pruefen()
        stunde = datetime.now().hour
        gelernt = 0
        try:                       # Profile lernen darf die Meldung der Funde nicht kosten (Abgleich ist gespeichert)
            gelernt = self._profile_aus_inventar(eintraege, stunde)
            self._profile_spiegeln()
        except Exception as exc:
            self._fehler("inventar-profile", exc)
        ergebnis["profile"] = gelernt
        self.letztes_inventar = ergebnis
        ereignisse: list[Ereignis] = []
        if erster:
            zusammen = ", ".join(f"{n} {art}" for art, n in sorted(ergebnis["zaehlung"].items()))
            ereignisse.append(Ereignis(SYSTEM, "inventory_baseline",
                                       f"Systeminventar aufgenommen: {ergebnis['gesamt']} Einträge ({zusammen})",
                                       extra={"erster": True, **ergebnis["zaehlung"]}))
        # Erster Scan oder neue Art: nur der Ausgangsstand, gemeldet wird daraus nur Unsicheres der Schutzlage
        ereignisse += neue_als_ereignisse(eintraege, bekannt, arten, weg, ohne_stand)
        self._inventar_melden(ereignisse)
        _protokoll("wache_inventar", "Systeminventar gescannt",
                   ergebnis=f"{ergebnis['gesamt']} Einträge, {ergebnis['neu']} neu, "
                            f"{ergebnis['verschwunden']} verschwunden, {ergebnis['sekunden']}s")
        return ergebnis

    def _profile_aus_inventar(self, eintraege: list, stunde: int) -> int:
        """Prozess-Profile aus dem Inventar fortschreiben; Anzahl der gelernten Prozesse."""
        gelernt = 0
        for e in eintraege:
            if e.art != INV_PROZESS:
                continue
            if e.detail and (e.detail.lower() in self._offene_pfade
                             or bool(self._gefahr_orte) and e.detail.lower().startswith(self._gefahr_orte)):
                continue                                  # unbeurteilter Alarm / CVE-001 offen: nicht ins Profil
            self.speicher.profil_fortschreiben(e.name, exe=e.detail, eltern=e.extra.get("eltern", ""),
                                               nutzer=e.extra.get("nutzer", ""),
                                               mem=float(e.extra.get("mem_mb", 0.0)), stunde=stunde,
                                               aus_inventar=True)
            if e.extra.get("eltern"):
                self.speicher.profil_fortschreiben(e.extra["eltern"], stunde=stunde, kind=e.name)
            gelernt += 1
        return gelernt

    def _gefahrenrunde(self) -> dict:
        """Einmal am Tag (im Inventar-Faden, braucht Netz): aktiv angegriffene Lücken und Python-Pakete."""
        if not self.e.get("gefahrenrunde", True):
            return {}
        try:
            from .gefahrenrunde import runde
            erg = runde()
        except Exception as exc:
            self._sensor_fehler("gefahrenrunde", f"{type(exc).__name__}: {exc}")
            return {}
        if erg:
            _protokoll("wache_gefahrenrunde", "Gefahren-Runde (CISA-KEV über NVD, Python-Pakete über OSV.dev, KI-Server über GitHub)",
                       ergebnis="; ".join(erg.get("fehler") or []) or "ok")
        return erg

    def _schwachstellen_pruefen(self) -> dict:
        """CVE-001 nach dem Inventar: Software-Inventar gegen die CVE-Liste (ohne Liste: nichts)."""
        try:
            from .schwachstellen import pruefen
            erg = pruefen(self.speicher)
        except Exception as exc:
            self._sensor_fehler("cve", f"{type(exc).__name__}: {exc}")
            return {}
        neu = erg.pop("neu", [])
        if neu:
            self.alarme += len(neu)
            for cb in self.bei_alarm:
                try:
                    cb(list(neu))
                except Exception as exc:
                    self._sensor_fehler("alarm-meldung", f"{type(exc).__name__}: {exc}")
        try:
            self._gefahr_orte = self.speicher.gefahr_orte()
        except Exception as exc:
            self._fehler("cve", exc)
        return erg

    def _inventar_melden(self, ereignisse: list[Ereignis]) -> None:
        if not ereignisse:
            return
        self.speicher.ereignisse_schreiben(ereignisse)
        neue_alarme = []
        for ev in ereignisse:
            neue_alarme.extend(self.regeln.pruefen(ev))
        if neue_alarme:
            self.speicher.alarme_schreiben(neue_alarme)
            schnappschuss_planen(self.speicher, neue_alarme)
            self.alarme += len(neue_alarme)
            for cb in self.bei_alarm:
                try:
                    cb(list(neue_alarme))
                except Exception as exc:
                    self._sensor_fehler("alarm-meldung", f"{type(exc).__name__}: {exc}")

    def schutzlage_scannen(self) -> dict:
        """Nur die Schutzlage abgleichen (schutzlage.py): Firewall, Schalter, Zertifikate, Konten, Freigaben,
        Geräte, Erweiterungen, UDP. Der übrige Inventar-Stand bleibt unberührt."""
        from .schutzlage import ARTEN
        fehler: list[str] = []
        gescheitert: set[str] = set()
        eintraege = self.inventar.nur_schutzlage(fehler, gescheitert)
        with self._inventar_lock:
            bekannt = self.speicher.inventar_ids()
            weg = self.speicher.inventar_weg_ids()
            arten = self.speicher.inventar_arten()
            ohne_stand = self.speicher.inventar_ohne_stand(eintraege, gescheitert)
            ergebnis = self.speicher.inventar_abgleichen(eintraege, set(ARTEN), gescheitert)
        # Ohne jedes Inventar fehlt der Ausgangsstand der übrigen Arten: dann nur die Schutzlage aufnehmen
        self._inventar_melden(neue_als_ereignisse(eintraege, bekannt, arten, weg, ohne_stand))
        for f in fehler:                                   # sichtbar in der Statuszeile „Fehler: …“
            self._sensor_fehler("schutzlage", str(f))
        ergebnis["fehler"] = fehler
        return ergebnis

    def _schutzlage_anstossen(self, warten_s: float = 10.0) -> None:
        """Firewall, Netzwerk-Typ oder ein neues Gerät laut Protokoll geändert: Schutzlage gleich neu abgleichen.
        Höchstens einmal je Minute; Windows schreibt Firewall-Regeln oft in Schüben."""
        jetzt = time.time()
        if jetzt - self._schutzlage_angestossen < 60:
            return
        self._schutzlage_angestossen = jetzt
        t = threading.Timer(warten_s, self.schutzlage_starten)
        t.daemon = True
        t.start()

    def schutzlage_starten(self) -> bool:
        if self.schutzlage_laeuft or self.inventar_laeuft:     # der volle Scan liest die Schutzlage mit
            return False
        self.schutzlage_laeuft = True

        def _lauf():
            try:
                self.schutzlage_scannen()
            except Exception as exc:
                self._sensor_fehler("schutzlage", repr(exc))
            finally:
                self.schutzlage_laeuft = False

        threading.Thread(target=_lauf, daemon=True, name="wache-schutzlage").start()
        return True

    def _inventar_anstossen(self, warten_s: float = 15.0) -> None:
        """Ein Dienst oder eine Aufgabe wurde laut Protokoll gerade installiert: Inventar gleich neu statt
        erst beim nächsten 6-Stunden-Lauf – R011 meldet dann mit allen Angaben. Höchstens einmal je Minute;
        kurz warten, bis die Installation fertig ist."""
        jetzt = time.time()
        if jetzt - self._inventar_angestossen < 60:
            return
        self._inventar_angestossen = jetzt
        t = threading.Timer(warten_s, self.inventar_starten)
        t.daemon = True
        t.start()

    def inventar_starten(self) -> bool:
        if self.inventar_laeuft:
            return False
        self.inventar_laeuft = True

        def _lauf():
            try:
                self.inventar_scannen()
            except Exception as exc:
                self._sensor_fehler("inventar", repr(exc))
            finally:
                self.inventar_laeuft = False

        threading.Thread(target=_lauf, daemon=True, name="wache-inventar").start()
        return True

    # ---------------------------------------------------------------- Wartung

    def _wartungsschleife(self) -> None:
        while not self._stopp.wait(300):
            try:
                self.speicher.aufraeumen(self.e["aufbewahrung_tage"], self.e["max_ereignisse"],
                                         self.e.get("max_ki_prozesse", 100_000))
                self.speicher.verdichten()
                self._profil_nachholen()
                self._profile_spiegeln()
                self.daempfung_aktualisieren()        # Urteile aus dem Hauptprogramm übernehmen
                for d in (self.detektor, self.datei_detektor, self.netz_detektor):
                    d.neu_laden_wenn_geaendert()
                self.netz_folgen.zeiger_pruefen()
                stunden = float(self.e["inventar_stunden"])
                # Ohne Scan beim Start zählt der Takt ab dem Start der Wache.
                zuletzt = self.inventar.letzter_scan or self.start_zeit
                if stunden > 0 and zuletzt and time.time() - zuletzt >= stunden * 3600:
                    self.inventar_starten()
            except Exception as exc:
                self._sensor_fehler("wartung", repr(exc))

    # --------------------------------------------------------------- Zustand

    def stand(self) -> dict:
        laufzeit = time.time() - self.start_zeit if self.start_zeit else 0.0
        gedaempft = self._gedaempft                 # die Wartung tauscht das Dict aus einem anderen Thread
        return {
            "laeuft": self.laeuft, "laufzeit": laufzeit, "verarbeitet": self.verarbeitet,
            "gespeichert": self.speicher.anzahl_ereignisse(), "alarme": self.alarme,
            "anomalien": self.anomalien, "ml_notiert": self.ml_notiert, "pruefstand": self.pruefstand, "profile": self.speicher.anzahl_profile(),
            "verdichtet": self.verdichtet,
            "gedaempft": {f"{r}·{s}": (gedaempft[(r, s)][0], self.gedaempft_zaehler.get((r, s), 0))
                          for r, s in sorted(gedaempft)},
            "neue_profile": self.neue_profile, "queue": self.queue.qsize(),
            "pro_sekunde": self.verarbeitet / laufzeit if laufzeit > 1 else 0.0,
            "sensoren": [{"name": t.sensor.name, "laeuft": t.laeuft, "ereignisse": t.ereignisse,
                          "fehler": t.fehler} for t in self.sensoren],
            "ml": self.detektor.stand(), "ml_dateien": self.datei_detektor.stand(),
            "alarm_statistik": self.speicher.alarm_statistik(),
            "ueberwacht": list(self.datei_sensor.ueberwacht),
            "inventar": {"zaehlung": self.speicher.inventar_zaehlung(), "laeuft": self.inventar_laeuft,
                         "zuletzt": self.inventar.letzter_scan, "dauer": round(self.inventar.dauer, 2),
                         **{k: v for k, v in self.letztes_inventar.items() if k in ("neu", "verschwunden", "profile")}},
            "seit_training": self._seit_training, "training_alle": self.e["training_alle"],
            "fehler": list(self.sensor_fehler[-5:]), "regel_fehler": sum(self.regeln.fehler.values()),
            "gestoert": self.gestoert, "verworfen": self.verworfen, "ml_training_laeuft": self._ml_training,
            "dl": {**self.folgen.stand(), "an": bool(self.e.get("dl", True)),
                   "alarm": bool(self.e.get("dl_alarm", False)), "auffaellig_seit_start": self.dl_auffaellig,
                   "training_laeuft": self._folgen_training},
            "agenten": {"an": bool(self.e.get("agenten", True)), "zahl": {b: list(z) for b, z in self.abstimmung.zahl.items()},
                        "bereit": {b: m.agenten_bereit for b, m in (
                            ("programme", self.detektor), ("dateien", self.datei_detektor), ("netz", self.netz_detektor),
                            ("ki", self.ki_detektor), ("ablauf", self.folgen), ("netz_ablauf", self.netz_folgen),
                            ("ki_ablauf", self.ki_folgen))}},
            "programme": self.absolvierung.stand(),
            "netz": {"an": bool(self.e.get("netz", True)), "alarm": bool(self.e.get("netz_alarm", False)),
                     "ml": self.netz_detektor.stand(), "dl": self.netz_folgen.stand(),
                     "auffaellig_seit_start": self.netz_auffaellig, "besitzer_offen": len(self._besitzer_offen),
                     "training_laeuft": self._netz_training},
            "ki": {"an": bool(self.e.get("ki", True)), "ml_an": bool(self.e.get("ki_ml", True)),
                   "ml_alarm": bool(self.e.get("ki_ml_alarm", False)), "ml": self.ki_detektor.stand(),
                   "auffaellig_seit_start": self.ki_auffaellig},
        }
