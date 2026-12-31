"""SQLite-Speicher der Wache: Ereignisse, Alarme, Prozess-Profile, Inventar, Meta.

Thread-sicher über EIN Lock und eine Verbindung (die Sensoren schreiben aus
Threads, die Persönlichkeit und /wache lesen). WAL-Modus, damit Lesen nicht auf Schreiben
wartet. Die Prozess-Profile sind das Gedächtnis der Wache: welcher Prozess
läuft üblicherweise woher, unter wem, zu welcher Stunde, mit welchen Kindern
und Zielen – daraus entstehen die „verhält sich untypisch“-Merkmale.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from pathlib import Path

from .ereignisse import KI, Alarm, Ereignis
from .zeichen import Schreibsperre, Verbindung

ID_PRAEFIX_AB = 6                 # abgekürzte Alarm-ids (KIs kürzen gern): erst ab so vielen Zeichen, eindeutig
DAEMPFEN_TAGE = 30                # nur so junge harmlos-Urteile dämpfen – keine Freigabe für immer
LERN_ROH_MAX = 400_000            # so viele Ereignisse eines Lern-Fensters werden höchstens gefiltert (schmale Spalten)
_ID_STUECK = 900                  # Ereignisse je Abfrage beim Nachladen nach id
UNKLAR_TAGE = 7                   # so lange hält ein „unklar“-Urteil Tray, Kugel und Terminal gelb
# Urteile des lokalen Vorprüfers schließen Alarme, dämpfen aber weder Regeln noch ML-Score (vorpruefer.WER)
# und machen nichts lernbar: lern_ereignisse und offene_pfade zählen sie weiter als belastet.
VORPRUEFER = "Vorprüfer"
# Wiedererkennung (wiedererkennung.py): schließt einen Fall, der genau so schon mehrfach harmlos war. Wie der
# Vorprüfer ein automatisches Urteil – zählt nirgends als neues Urteil.
WIEDERERKANNT = "Wache · Wiedererkennung"
AUTOMATISCH = (VORPRUEFER, WIEDERERKANNT)
BEGRUENDUNG_MAX = 2000            # Zeichen eines Urteilstexts; längere enden am Satz- oder Wortende
_SATZENDE = re.compile(r"(?<=[\w)\]“\"%]{3})[.!?][“\")]?(?=\s+[A-ZÄÖÜ„])")      # nicht nach „z. B.“
_STATUSWORT = re.compile(r"\b([uU])npruefbar\b")
_AUTO_SQL = "('" + "', '".join(AUTOMATISCH) + "')"
_BELASTET_STATUS = "('offen', 'gesehen', 'unpruefbar', 'echt', 'erledigt')"
_OFFEN_STATUS = "('offen', 'gesehen', 'unpruefbar')"
# Ansichten des Wache-Fensters. „gesehen“ ohne Urteiler (früher: „an die Persönlichkeit übergeben“) wartet noch
# und zählt als offen; „gesehen“ mit Urteiler heißt unklar (wird beobachtet) – wie im Tray (unklar()).
_UEBERGEBEN = "('', 'Wache')"
FENSTER_ZAEHLEN = {
    "offen": f"(status = 'offen' OR (status = 'gesehen' AND urteil_von IN {_UEBERGEBEN}))",
    "unklar": f"(status = 'gesehen' AND urteil_von NOT IN {_UEBERGEBEN})",
    "unpruefbar": "status = 'unpruefbar'",
    "echt": "status = 'echt'",
    "harmlos": "status = 'harmlos'",
    "erledigt": "status = 'erledigt'",
}
FENSTER_ANSICHTEN = {**FENSTER_ZAEHLEN, "aktiv": "status IN ('offen', 'gesehen', 'unpruefbar', 'echt')",
                     "alle": "1=1"}


def _belastet(status: str, p: str = "") -> str:
    """SQL-Bedingung: Alarm mit einem dieser Status oder automatisch als harmlos geschlossen (`p`: Tabellen-Präfix)."""
    return f"({p}status IN {status} OR ({p}status = 'harmlos' AND {p}urteil_von IN {_AUTO_SQL}))"

SCHEMA = """
CREATE TABLE IF NOT EXISTS ereignisse (
    id TEXT PRIMARY KEY, zeit REAL NOT NULL, kategorie TEXT NOT NULL, aktion TEXT NOT NULL,
    schwere INTEGER DEFAULT 0, text TEXT DEFAULT '', prozess TEXT DEFAULT '',
    pid INTEGER DEFAULT 0, ppid INTEGER DEFAULT 0, eltern TEXT DEFAULT '',
    nutzer TEXT DEFAULT '', exe TEXT DEFAULT '', cmdline TEXT DEFAULT '',
    lokal TEXT DEFAULT '', ziel TEXT DEFAULT '', zielport INTEGER DEFAULT 0,
    protokoll TEXT DEFAULT '', datei TEXT DEFAULT '', score REAL DEFAULT 0.0,
    anomalie INTEGER DEFAULT 0, extra TEXT DEFAULT '',
    start REAL DEFAULT 0.0, eltern_start REAL DEFAULT 0.0
);
CREATE INDEX IF NOT EXISTS idx_e_zeit ON ereignisse(zeit DESC);
CREATE INDEX IF NOT EXISTS idx_e_prozess ON ereignisse(prozess);

CREATE TABLE IF NOT EXISTS alarme (
    id TEXT PRIMARY KEY, zeit REAL NOT NULL, titel TEXT NOT NULL, text TEXT DEFAULT '',
    schwere INTEGER DEFAULT 0, regel TEXT DEFAULT '', ereignis_id TEXT DEFAULT '',
    quelle TEXT DEFAULT 'regel', score REAL DEFAULT 0.0, status TEXT DEFAULT 'offen',
    urteil_von TEXT DEFAULT '', begruendung TEXT DEFAULT '',
    subjekt TEXT DEFAULT '', anzahl INTEGER DEFAULT 1, zuletzt REAL DEFAULT 0.0,
    messwerte TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_a_zeit ON alarme(zeit DESC);

CREATE TABLE IF NOT EXISTS profile (
    prozess TEXT PRIMARY KEY, erstmals REAL NOT NULL, zuletzt REAL NOT NULL,
    anzahl INTEGER DEFAULT 1, exes TEXT DEFAULT '', eltern TEXT DEFAULT '',
    nutzer TEXT DEFAULT '', cpu_mittel REAL DEFAULT 0.0, mem_mittel REAL DEFAULT 0.0,
    stunden TEXT DEFAULT '', kinder TEXT DEFAULT '', ports TEXT DEFAULT '',
    aus_inventar INTEGER DEFAULT 0, vertraut INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS inventar (
    id TEXT PRIMARY KEY, art TEXT NOT NULL, name TEXT NOT NULL, detail TEXT DEFAULT '',
    extra TEXT DEFAULT '', erstmals REAL NOT NULL, zuletzt REAL NOT NULL, da INTEGER DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_i_art ON inventar(art);

CREATE TABLE IF NOT EXISTS meta (schluessel TEXT PRIMARY KEY, wert TEXT);

CREATE TABLE IF NOT EXISTS justierungen (
    zeit REAL NOT NULL, wer TEXT, was TEXT, alt TEXT, neu TEXT, begruendung TEXT
);

-- Bekannte harmlose Dinge: was ist das (bezeichnung) und warum harmlos. Gefüllt
-- aus den Urteilen der Persönlichkeit (wache_bewerten mit bezeichnung). Schlüssel
-- = "prozess:winstore.app.exe", "ziel:203.0.113.10", "datei:c:\…", "eintrag:…".
-- Netz-Auskunft: Besitzer öffentlicher Netze laut Adressregister (RDAP), gemerkt statt jedes Mal gefragt.
CREATE TABLE IF NOT EXISTS netz_besitzer (
    von TEXT NOT NULL, bis TEXT NOT NULL, netz TEXT DEFAULT '', org TEXT DEFAULT '',
    land TEXT DEFAULT '', zeit REAL NOT NULL, PRIMARY KEY (von, bis)
);

CREATE TABLE IF NOT EXISTS bekannt (
    schluessel TEXT PRIMARY KEY, art TEXT NOT NULL, name TEXT NOT NULL,
    bezeichnung TEXT NOT NULL, begruendung TEXT DEFAULT '', wer TEXT DEFAULT '',
    erstmals REAL NOT NULL, zuletzt REAL NOT NULL, anzahl INTEGER DEFAULT 1,
    sha256 TEXT DEFAULT '', signierer TEXT DEFAULT '', groesse INTEGER DEFAULT 0, mtime REAL DEFAULT 0
);

-- Gefahr: installierte Software mit bekannter Schwachstelle (CVE-001, schwachstellen.py). Nur Negativwissen:
-- erhöht die Gefahr, macht nichts harmlos. `ort` = Installationsordner (klein, mit \\ am Ende) oder ''.
CREATE TABLE IF NOT EXISTS gefahr (
    software_id TEXT PRIMARY KEY, name TEXT NOT NULL, hersteller TEXT DEFAULT '', version TEXT DEFAULT '',
    ort TEXT DEFAULT '', anzahl INTEGER DEFAULT 0, max_cvss REAL DEFAULT 0.0, ids TEXT DEFAULT '',
    alarm_id TEXT DEFAULT '', zeit REAL NOT NULL
);

-- Wiedererkennung (wiedererkennung.py): je Fingerabdruck eines Falls die Urteile darüber. `harmlos` zählt
-- getrennte Urteile (nicht automatisch), `tage` die Kalendertage dazu; ein „echt“ sperrt für immer.
CREATE TABLE IF NOT EXISTS wiedererkennung (
    kennung TEXT PRIMARY KEY, regel TEXT DEFAULT '', subjekt TEXT DEFAULT '', harmlos INTEGER DEFAULT 0,
    tage TEXT DEFAULT '', letztes REAL DEFAULT 0, gesperrt INTEGER DEFAULT 0, pruefer TEXT DEFAULT '',
    grund TEXT DEFAULT '', geschlossen INTEGER DEFAULT 0, erstmals REAL NOT NULL, zuletzt REAL NOT NULL
);
"""
# CVE-001 belastet das Lernen, solange der Alarm offen, unklar, nicht voll prüfbar oder echt ist.
_GEFAHR_STATUS = "('offen', 'gesehen', 'unpruefbar', 'echt')"


def _like(ort: str) -> str:
    """LIKE-Muster „beginnt mit ort“ (Escape-Zeichen !)."""
    return ort.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
# Stand der Datei hinter einem bekannten Eintrag (Prozess-, Datei-Schlüssel). Weicht er ab, gilt der Eintrag nicht.
_BEKANNT_STAND = (("sha256", "TEXT DEFAULT ''"), ("signierer", "TEXT DEFAULT ''"),
                  ("groesse", "INTEGER DEFAULT 0"), ("mtime", "REAL DEFAULT 0"))


_SKRIPT_HOSTS = {"powershell.exe", "pwsh.exe", "cmd.exe", "wscript.exe", "cscript.exe", "mshta.exe",
                 "rundll32.exe", "regsvr32.exe", "python.exe", "pythonw.exe", "node.exe"}


def bekannt_schluessel(ereignis) -> list[tuple[str, str, str]]:
    """(schluessel, art, name) für alles, woran man ein Ereignis wiedererkennt:
    der Prozess, bei Netz zusätzlich das Ziel, bei Dateien der Pfad, bei
    Inventar-Alarmen (neuer Autostart/Dienst/Aufgabe) der Eintrag selbst."""
    if ereignis is None:
        return []
    out = []
    if ereignis.prozess:
        # Mit bekanntem Pfad gilt der Pfad: ein fremdes „chrome.exe“ aus Temp ist nicht
        # das Chrome aus Programme. Ohne Pfad (fremder Prozess, keine Rechte) bleibt der Name.
        p = (getattr(ereignis, "exe", "") or ereignis.prozess).lower()
        if ereignis.prozess.lower() in _SKRIPT_HOSTS and ereignis.eltern:
            # Ein Skript-Host ist nur zusammen mit seinem Elternprozess „bekannt“: powershell.exe
            # aus NemiCLI ist etwas anderes als powershell.exe aus winword.exe.
            el = ereignis.eltern.lower()
            out.append((f"prozess:{p}<{el}", "prozess", f"{ereignis.prozess} (von {ereignis.eltern})"))
        else:
            out.append(("prozess:" + p, "prozess", ereignis.prozess))
    if ereignis.ziel:
        out.append(("ziel:" + str(ereignis.ziel).lower(), "ziel", str(ereignis.ziel)))
    if ereignis.datei:
        out.append(("datei:" + str(ereignis.datei).lower(), "datei", str(ereignis.datei)))
    if not out and ereignis.text:
        from .regeln import glaetten               # neue Nummer im Namen = derselbe Eintrag
        kurz = " ".join(glaetten(ereignis.text).split())[:160]
        out.append(("eintrag:" + kurz.lower(), "eintrag", kurz))
    return out


def bekannt_pfad(ereignis, art: str) -> str:
    """Datei hinter einem Schlüssel (Prozess: Programmpfad, Datei: Pfad) – sonst ''."""
    if ereignis is None:
        return ""
    if art == "prozess":
        return str(getattr(ereignis, "exe", "") or "")
    if art == "datei":
        return str(getattr(ereignis, "datei", "") or "")
    return ""


def bekannt_gilt(b: dict | None, pfad: str, rechnen: bool = True) -> bool:
    """Gilt ein bekannter Eintrag für die Datei jetzt noch? Ohne gemerkten Stand (ältere Einträge, Ziele,
    Name ohne Pfad) wie bisher ja; mit Stand nur, wenn die Datei unverändert ist. `rechnen=False`: keinen
    SHA-256 neu rechnen (Motor-Faden) – ohne passenden Zwischenstand gilt der Eintrag dann nicht."""
    if not b:
        return False
    sha = str(b.get("sha256") or "")
    if not sha or not pfad:
        return True
    from .herkunft import stand_gleich
    return stand_gleich(pfad, {"sha256": sha, "groesse": b.get("groesse"), "mtime": b.get("mtime")},
                        rechnen=rechnen)


def kuerzen(text: str, grenze: int = BEGRUENDUNG_MAX) -> str:
    """Höchstens `grenze` Zeichen: bis zum letzten ganzen Satz, sonst bis zum letzten ganzen Wort mit „…“."""
    text = str(text or "").strip()
    if len(text) <= grenze:
        return text
    enden = [m.end() for m in _SATZENDE.finditer(text) if grenze // 2 <= m.end() <= grenze]
    if enden:
        return text[:enden[-1]]
    teil = text[:grenze - 1]                       # Platz für „ …“
    wort = teil.rsplit(None, 1)[0] if len(teil.split(None, 1)) > 1 else teil[:-1]
    return wort.rstrip(" ,;:–-") + " …"


def statuswort(text: str) -> str:
    """Der Status-Schlüssel „unpruefbar“ in einem Text zum Lesen: „nicht prüfbar“."""
    return _STATUSWORT.sub(lambda m: ("N" if m[1] == "U" else "n") + "icht prüfbar", str(text or ""))


def urteilstext(text: str) -> str:
    """Begründung eines Urteils, wie sie gespeichert und gezeigt wird."""
    return kuerzen(statuswort(text))


def _menge_plus(vorhanden: str, neu: str, grenze: int = 12) -> str:
    """'|'-getrennte Menge um einen Wert ergänzen, gedeckelt."""
    if not neu:
        return vorhanden or ""
    teile = [t for t in (vorhanden or "").split("|") if t]
    if neu in teile:
        return vorhanden
    teile.append(neu)
    return "|".join(teile[-grenze:])


def _stunde_zaehlen(hist: str, stunde: int | None) -> str:
    werte = histogramm(hist)
    if stunde is not None and 0 <= stunde < 24:
        werte[stunde] += 1
    return ",".join(str(w) for w in werte)


def histogramm(hist: str) -> list[int]:
    if not hist:
        return [0] * 24
    try:
        werte = [int(x) for x in hist.split(",")]
    except ValueError:
        return [0] * 24
    return (werte + [0] * 24)[:24]


class Speicher:
    def __init__(self, pfad: str | Path):
        Path(pfad).parent.mkdir(parents=True, exist_ok=True)
        self.pfad = Path(pfad)
        self._lock = Schreibsperre()
        self._c = self._lock.verbindung = sqlite3.connect(str(pfad), check_same_thread=False, factory=Verbindung)
        self._c.row_factory = sqlite3.Row
        # SQLites LOWER kennt nur ASCII; Abgleiche hier laufen gegen Python-str.lower() (Umlaute).
        self._c.create_function("LOWER", 1, lambda s: s.lower() if isinstance(s, str) else s,
                                deterministic=True)
        self._c.execute("PRAGMA journal_mode=WAL")
        self._c.execute("PRAGMA synchronous=NORMAL")
        self._c.executescript(SCHEMA)
        self._nachruesten()
        self._c.commit()

    def _nachruesten(self) -> None:
        """Später hinzugekommene Spalten an bestehende Datenbanken anbauen.
        ALTER TABLE hängt hinten an – genau die Reihenfolge, die Alarm.zeile() liefert."""
        ev = {r["name"] for r in self._c.execute("PRAGMA table_info(ereignisse)")}
        for spalte in ("start", "eltern_start"):
            if spalte not in ev:
                self._c.execute(f"ALTER TABLE ereignisse ADD COLUMN {spalte} REAL DEFAULT 0.0")
        da = {r["name"] for r in self._c.execute("PRAGMA table_info(alarme)")}
        for spalte, typ in (("subjekt", "TEXT DEFAULT ''"), ("anzahl", "INTEGER DEFAULT 1"),
                            ("zuletzt", "REAL DEFAULT 0.0"), ("messwerte", "TEXT DEFAULT ''")):
            if spalte not in da:
                self._c.execute(f"ALTER TABLE alarme ADD COLUMN {spalte} {typ}")
        self._c.execute("CREATE INDEX IF NOT EXISTS idx_a_regel_subjekt ON alarme(regel, subjekt)")
        bk = {r["name"] for r in self._c.execute("PRAGMA table_info(bekannt)")}
        for spalte, typ in _BEKANNT_STAND:
            if spalte not in bk:
                self._c.execute(f"ALTER TABLE bekannt ADD COLUMN {spalte} {typ}")
        if "subjekt" not in da:
            self._subjekte_nachtragen()

    def _subjekte_nachtragen(self) -> None:
        """Alte Alarme ohne Subjekt: aus dem Ereignis dahinter
        nachholen, damit auch sie sich als Gruppe bewerten und fürs Dämpfen zählen lassen."""
        from .regeln import subjekt_fuer
        rows = self._c.execute(
            "SELECT a.id, a.regel, e.* FROM alarme a JOIN ereignisse e ON a.ereignis_id = e.id "
            "WHERE a.subjekt = ''").fetchall()
        neu = []
        for r in rows:
            try:
                s = subjekt_fuer(r["regel"], Ereignis.aus_zeile(r))
                if s:
                    neu.append((s, r["id"]))
            except Exception:
                continue
        if neu:
            self._c.executemany("UPDATE alarme SET subjekt = ? WHERE id = ?", neu)

    # ------------------------------------------------------------ Ereignisse

    def ereignisse_schreiben(self, liste: list[Ereignis]) -> None:
        if not liste:
            return
        with self._lock:
            self._c.executemany(
                f"INSERT OR REPLACE INTO ereignisse ({','.join(Ereignis.SPALTEN)}) "
                f"VALUES ({','.join('?' * len(Ereignis.SPALTEN))})",
                [e.zeile() for e in liste])
            self._c.commit()

    def ereignisse(self, limit: int = 50, seit: float | None = None, kategorie: str = "",
                   prozess: str = "", nur_anomalien: bool = False,
                   mindestens: int = 0) -> list[Ereignis]:
        sql, args = "SELECT * FROM ereignisse WHERE 1=1", []
        if seit is not None:
            sql += " AND zeit >= ?"; args.append(seit)
        if kategorie:
            sql += " AND kategorie = ?"; args.append(kategorie)
        if prozess:
            sql += " AND prozess LIKE ?"; args.append(f"%{prozess}%")
        if nur_anomalien:
            sql += " AND anomalie = 1"
        if mindestens:
            sql += " AND schwere >= ?"; args.append(mindestens)
        sql += " ORDER BY zeit DESC LIMIT ?"; args.append(limit)
        with self._lock:
            return [Ereignis.aus_zeile(r) for r in self._c.execute(sql, args)]

    def ki_uebersicht(self, seit: float) -> list[dict]:
        """Je KI: Zahl der Taten seit `seit`, davon selbst gemeldet / von der Wache gesehen, letzte Tat."""
        with self._lock:
            rows = self._c.execute(
                "SELECT prozess, COUNT(*) n, MAX(zeit) zuletzt, "
                "SUM(CASE WHEN aktion = 'ki_tat' THEN 1 ELSE 0 END) selbst, "
                "SUM(CASE WHEN aktion = 'ki_prozess' THEN 1 ELSE 0 END) gesehen "
                "FROM ereignisse WHERE kategorie = 'ki' AND zeit >= ? GROUP BY prozess ORDER BY zuletzt DESC",
                (seit,)).fetchall()
        return [dict(r) for r in rows]

    def ereignis(self, eid: str) -> Ereignis | None:
        with self._lock:
            r = self._c.execute("SELECT * FROM ereignisse WHERE id = ?", (eid,)).fetchone()
        return Ereignis.aus_zeile(r) if r else None

    def ereignisse_zum_alarm(self, a: Alarm, limit: int) -> list[Ereignis]:
        """Die Wiederholungen, die in diesem Alarm mitgezählt wurden (`extra.alarm`)."""
        with self._lock:
            rows = self._c.execute(
                "SELECT * FROM ereignisse WHERE zeit BETWEEN ? AND ? AND instr(extra, ?) > 0 LIMIT ?",
                (a.zeit - 1, max(a.zeit, a.zuletzt) + 1, a.id, limit)).fetchall()
        return [e for e in map(Ereignis.aus_zeile, rows) if (e.extra or {}).get("alarm") == a.id]

    def ereignisse_seit(self, seit: float, limit: int = 20_000) -> list[Ereignis]:
        """Fürs Training: die NEUESTEN `limit` Ereignisse seit `seit`, aufsteigend sortiert
        (DESC LIMIT, dann umgedreht – sonst fielen bei Überlauf die neuesten weg)."""
        with self._lock:
            rows = self._c.execute(
                "SELECT * FROM ereignisse WHERE zeit >= ? ORDER BY zeit DESC LIMIT ?",
                (seit, limit)).fetchall()
        return [Ereignis.aus_zeile(r) for r in reversed(rows)]

    def lern_ereignisse(self, seit: float, bis: float, limit: int = 20_000,
                        kategorie: str | None = None, ohne_ki: bool = False,
                        auffaellig_bis: float | None = None, auffaellig_ab: float = 0.0) -> list[Ereignis]:
        """Fürs Training: Ereignisse zwischen `seit` und `bis` ohne alles, was mit einem
        offenen, unklaren oder echten Alarm zusammenhängt – höchstens `limit`, gleichmäßig über
        das ganze Zeitfenster verteilt (nicht nur die neuesten Stunden).

        Herausgenommen werden: das Ereignis des Alarms, Wiederholungen, die der Motor nur am
        Alarm gezählt hat (`extra.alarm`), Schatten-Funde des Folgen-Netzes (`extra.dl_fund`), des
        Netzwächters (`extra.netz_fund`) und des KI-Trackers (`extra.ki_fund`),
        die ganze Prozess-Kette dieser Ereignisse und die Prozesse, die darin gestartet wurden.
        Ketten über PID + Startzeit, bei älteren Ereignissen ohne Startzeit über PID +
        Prozessname innerhalb einer Stunde. Ein Ablauf, den noch niemand als harmlos
        beurteilt hat, wird so nie zum gelernten Normalbild (auch kein „nicht voll prüfbares“).

        Gefiltert wird über alle Ereignisse des Fensters (nur die nötigen Spalten), erst danach
        ausgedünnt – eine Stichprobe vorher könnte das markierte Ereignis einer Kette verfehlen.
        Ein „harmlos“ des lokalen Vorprüfers zählt weiter als belastet – lernbar macht erst die Cloud-KI
        oder der Nutzer.

        `auffaellig_bis`: Auffälliges (`anomalie`, Score ab `auffaellig_ab`) nur, wenn es älter ist.

        `ohne_ki`: keine KI-Ereignisse – sie zählen auch nicht in `limit`, ihre Schatten-Funde belasten die
        Kette aber weiter."""
        nur = " AND kategorie = ?" if kategorie else ""
        if ohne_ki:
            nur += f" AND (kategorie != '{KI}' OR extra LIKE '%\"alarm\"%' OR extra LIKE '%\"ki_fund\"%')"
        with self._lock:
            rows = self._c.execute(
                "SELECT id, zeit, kategorie, aktion, pid, ppid, start, eltern_start, prozess, anomalie, score, "
                "CASE WHEN extra LIKE '%\"alarm\"%' OR extra LIKE '%\"dl_fund\"%' "
                "OR extra LIKE '%\"netz_fund\"%' OR extra LIKE '%\"ki_fund\"%' THEN extra ELSE '' END AS extra "
                "FROM ereignisse WHERE zeit >= ? AND zeit < ?" + nur + " ORDER BY zeit DESC LIMIT ?",
                (seit, bis, *((kategorie,) if kategorie else ()), LERN_ROH_MAX)).fetchall()
            belastet = self._c.execute(
                "SELECT e.id, e.pid, e.start, LOWER(e.prozess) prozess, e.zeit FROM alarme a "
                "JOIN ereignisse e ON a.ereignis_id = e.id "
                f"WHERE {_belastet(_BELASTET_STATUS, 'a.')} AND e.zeit >= ?",
                (seit - 3600,)).fetchall()
            offene_alarme = {r["id"] for r in self._c.execute(
                f"SELECT id FROM alarme WHERE {_belastet(_BELASTET_STATUS)} AND MAX(zeit, zuletzt) >= ?",
                (seit - 3600,))}
            orte = self.gefahr_orte()
            verwundbar = self._c.execute(
                "SELECT id, pid, start FROM ereignisse WHERE zeit >= ? AND zeit < ? AND exe != '' AND ("
                + " OR ".join("LOWER(exe) LIKE ? ESCAPE '!'" for _ in orte) + ")",
                (seit, bis, *(_like(o) for o in orte))).fetchall() if orte else []
        ids = {r["id"] for r in belastet} | {r["id"] for r in verwundbar}     # CVE-001 offen: Programm belastet
        ketten = {(r["pid"], round(r["start"], 3)) for r in (*belastet, *verwundbar) if r["pid"] and r["start"]}
        ohne_start: dict[tuple[int, str], list[float]] = {}
        for r in belastet:
            if r["pid"] and not r["start"]:
                ohne_start.setdefault((r["pid"], r["prozess"]), []).append(r["zeit"])
        for r in rows:
            x = r["extra"] or ""
            if '"alarm"' not in x and '"dl_fund"' not in x and '"netz_fund"' not in x and '"ki_fund"' not in x:
                continue
            try:
                extra = json.loads(x)
            except ValueError:
                continue
            if (extra.get("dl_fund") or extra.get("netz_fund") or extra.get("ki_fund")
                    or extra.get("alarm") in offene_alarme):
                ids.add(r["id"])
                if r["pid"] and r["start"]:
                    ketten.add((r["pid"], round(r["start"], 3)))
        frei = []
        for r in reversed(rows):
            if ohne_ki and r["kategorie"] == KI:
                continue
            if (auffaellig_bis is not None and r["anomalie"] and r["zeit"] >= auffaellig_bis
                    and (r["score"] or 0.0) >= auffaellig_ab):
                continue
            if r["id"] in ids or str(r["aktion"] or "").startswith("evtlog_"):   # Protokolle: nur Regeln
                continue
            if r["pid"] and r["start"] and (r["pid"], round(r["start"], 3)) in ketten:
                continue
            if r["ppid"] and r["eltern_start"] and (r["ppid"], round(r["eltern_start"], 3)) in ketten:
                continue
            zeiten = ohne_start.get((r["pid"], (r["prozess"] or "").lower())) if r["pid"] else None
            if zeiten and any(abs(r["zeit"] - z) <= 3600 for z in zeiten):
                continue
            frei.append(r["id"])
        if len(frei) > limit > 0:                        # gleichmäßig über das Fenster, älteste bis neueste
            schritt = len(frei) / limit
            frei = [frei[int(i * schritt)] for i in range(limit)]
        out: list[Ereignis] = []
        with self._lock:
            for i in range(0, len(frei), _ID_STUECK):
                stueck = frei[i:i + _ID_STUECK]
                out += [Ereignis.aus_zeile(r) for r in self._c.execute(
                    f"SELECT * FROM ereignisse WHERE id IN ({','.join('?' * len(stueck))})", stueck)]
        out.sort(key=lambda e: e.zeit)
        return out

    def auffaellig_je_tag(self, tage: int = 14) -> list[tuple[str, int, int]]:
        """(Datum, bewertete Ereignisse, davon auffällig) je Tag, ältester zuerst – ohne KI-Taten und Protokolle."""
        with self._lock:
            return [tuple(r) for r in self._c.execute(
                "SELECT date(zeit, 'unixepoch', 'localtime') tag, COUNT(*), SUM(anomalie != 0) FROM ereignisse "
                f"WHERE zeit >= ? AND kategorie != '{KI}' AND aktion NOT LIKE 'evtlog!_%' ESCAPE '!' "
                "GROUP BY tag ORDER BY tag", (time.time() - tage * 86400,))]

    def anzahl_ereignisse_seit(self, seit: float) -> int:
        with self._lock:
            return int(self._c.execute("SELECT COUNT(*) FROM ereignisse WHERE zeit > ?", (seit,)).fetchone()[0])

    def anzahl_ereignisse(self) -> int:
        with self._lock:
            return int(self._c.execute("SELECT COUNT(*) FROM ereignisse").fetchone()[0])

    # ---------------------------------------------------------------- Alarme

    def alarme_schreiben(self, liste: list[Alarm]) -> None:
        if not liste:
            return
        with self._lock:
            self._c.executemany(
                f"INSERT OR REPLACE INTO alarme ({','.join(Alarm.SPALTEN)}) "
                f"VALUES ({','.join('?' * len(Alarm.SPALTEN))})",
                [a.zeile() for a in liste])
            self._c.commit()

    def alarme(self, limit: int = 50, status: str | tuple = "", seit: float | None = None,
               mindestens: int = 0) -> list[Alarm]:
        """Neueste zuerst; `status` ein Status oder ein Tupel mehrerer."""
        sql, args = "SELECT * FROM alarme WHERE 1=1", []
        if isinstance(status, (tuple, list, set, frozenset)):
            werte = [str(s) for s in status if s]
            if werte:
                sql += f" AND status IN ({','.join('?' * len(werte))})"; args.extend(werte)
        elif status:
            sql += " AND status = ?"; args.append(status)
        if seit is not None:
            sql += " AND zeit >= ?"; args.append(seit)
        if mindestens:
            sql += " AND schwere >= ?"; args.append(mindestens)
        sql += " ORDER BY zeit DESC LIMIT ?"; args.append(limit)
        with self._lock:
            return [Alarm.aus_zeile(r) for r in self._c.execute(sql, args)]

    def alarm(self, aid: str) -> Alarm | None:
        """Alarm per id – oder per eindeutigem Anfang der id (ab ID_PRAEFIX_AB Hex-Zeichen)."""
        aid = str(aid or "").strip()
        with self._lock:
            r = self._c.execute("SELECT * FROM alarme WHERE id = ?", (aid,)).fetchone()
            if r is None and len(aid) >= ID_PRAEFIX_AB and re.fullmatch(r"[0-9a-fA-F]+", aid):
                treffer = self._c.execute("SELECT * FROM alarme WHERE id LIKE ? LIMIT 2",
                                          (aid.lower() + "%",)).fetchall()
                r = treffer[0] if len(treffer) == 1 else None
        return Alarm.aus_zeile(r) if r else None

    def alarm_urteil(self, aid: str, status: str, wer: str, begruendung: str = "",
                     nur_bei: int | None = None) -> bool:
        """`nur_bei`: nur, wenn der Alarm noch offen ist und genau so oft gezählt wurde (nichts kam dazu)."""
        begruendung = urteilstext(begruendung)
        with self._lock:
            sql, args = "UPDATE alarme SET status = ?, urteil_von = ?, begruendung = ? WHERE id = ?", \
                [status, wer, begruendung, aid]
            if nur_bei is not None:
                sql += " AND status = 'offen' AND anzahl = ?"
                args.append(nur_bei)
            cur = self._c.execute(sql, args)
            ok = cur.rowcount > 0
            if ok and wer not in AUTOMATISCH:
                self._wk_urteil(aid, status, wer, begruendung)
            self._c.commit()
            return ok

    # Wiedererkennung: getrennte Urteile – ein Gruppenurteil über viele gleiche Alarme zählt einmal.
    WK_ABSTAND_S = 300

    def _wk_urteil(self, aid: str, status: str, wer: str, begruendung: str) -> None:
        """Urteil zum Fingerabdruck des Alarms mitzählen (Aufrufer hält das Lock). harmlos zählt, echt sperrt
        für immer, gesehen/unprüfbar setzt die Zählung zurück."""
        r = self._c.execute("SELECT regel, subjekt, messwerte FROM alarme WHERE id = ?", (aid,)).fetchone()
        try:
            mw = json.loads(r["messwerte"]) if r and r["messwerte"] else {}
        except ValueError:
            mw = {}
        kennung = str(mw.get("wk") or "") if isinstance(mw, dict) else ""
        if not kennung or status not in ("harmlos", "echt", "gesehen", "unpruefbar"):
            return
        jetzt = time.time()
        self._c.execute("INSERT OR IGNORE INTO wiedererkennung (kennung, regel, subjekt, erstmals, zuletzt) "
                        "VALUES (?, ?, ?, ?, ?)", (kennung, r["regel"], (r["subjekt"] or "")[:200], jetzt, jetzt))
        w = self._c.execute("SELECT * FROM wiedererkennung WHERE kennung = ?", (kennung,)).fetchone()
        if status == "echt":
            self._c.execute("UPDATE wiedererkennung SET gesperrt = 1, harmlos = 0, tage = '', zuletzt = ?, "
                            "grund = ? WHERE kennung = ?", (jetzt, begruendung, kennung))
        elif status != "harmlos":
            self._c.execute("UPDATE wiedererkennung SET harmlos = 0, tage = '', zuletzt = ? WHERE kennung = ?",
                            (jetzt, kennung))
        elif jetzt - float(w["letztes"] or 0) >= self.WK_ABSTAND_S:
            tag = time.strftime("%Y-%m-%d", time.localtime(jetzt))
            self._c.execute(
                "UPDATE wiedererkennung SET harmlos = harmlos + 1, tage = ?, letztes = ?, zuletzt = ?, "
                "pruefer = ?, grund = ? WHERE kennung = ?",
                (_menge_plus(w["tage"], tag), jetzt, jetzt, _menge_plus(w["pruefer"], wer[:60], 6),
                 begruendung, kennung))

    def wk_stand(self, kennung: str) -> dict | None:
        with self._lock:
            r = self._c.execute("SELECT * FROM wiedererkennung WHERE kennung = ?", (kennung,)).fetchone()
        return dict(r) if r else None

    def wk_geschlossen(self, kennung: str) -> None:
        with self._lock:
            self._c.execute("UPDATE wiedererkennung SET geschlossen = geschlossen + 1, zuletzt = ? WHERE kennung = ?",
                            (time.time(), kennung))
            self._c.commit()

    def alarm_loeschen(self, aid: str) -> bool:
        """Den Alarm-Eintrag entfernen (die Ereignisse bleiben). Nur für die Hand des Nutzers im Wache-Fenster."""
        with self._lock:
            cur = self._c.execute("DELETE FROM alarme WHERE id = ?", (str(aid or ""),))
            self._c.commit()
            return cur.rowcount > 0

    def messwerte_setzen(self, aid: str, werte: dict) -> None:
        """Schnappschuss beim Alarm (z. B. Signatur des Programms), solange die Datei noch da ist."""
        with self._lock:
            self._c.execute("UPDATE alarme SET messwerte = ? WHERE id = ?",
                            (json.dumps(werte, ensure_ascii=False)[:4000], aid))
            self._c.commit()

    def messwerte(self, aid: str) -> dict:
        with self._lock:
            r = self._c.execute("SELECT messwerte FROM alarme WHERE id = ?", (aid,)).fetchone()
        try:
            d = json.loads(r["messwerte"]) if r and r["messwerte"] else {}
        except ValueError:
            d = {}
        return d if isinstance(d, dict) else {}

    def unklar(self, seit: float) -> int:
        """Alarme seit `seit`, die die Persönlichkeit als unklar beurteilt hat (`gesehen`) – ohne die,
        die die Wache früher nur „an die Persönlichkeit übergeben“ markiert hat."""
        with self._lock:
            return self._c.execute(
                "SELECT COUNT(*) FROM alarme WHERE status = 'gesehen' AND urteil_von NOT IN ('', 'Wache') "
                "AND zeit >= ?", (seit,)).fetchone()[0]

    def lage(self) -> dict:
        """alarm_statistik() und dazu „unklar“ (als unklar beurteilt, letzte UNKLAR_TAGE) – die Zahlen, die
        Tray und Terminal gleich anzeigen."""
        d = self.alarm_statistik()
        d["unklar"] = self.unklar(time.time() - UNKLAR_TAGE * 86400)
        return d

    def fenster_alarme(self, ansicht: str = "aktiv", suche: str = "", limit: int = 300) -> list[Alarm]:
        """Alarme einer Ansicht des Wache-Fensters (FENSTER_ANSICHTEN), zuletzt aktive zuerst. Gefiltert wird in
        der Abfrage – auch ein alter offener Alarm hinter Tausenden beurteilten bleibt sichtbar."""
        sql, args = f"SELECT * FROM alarme WHERE {FENSTER_ANSICHTEN.get(ansicht, FENSTER_ANSICHTEN['aktiv'])}", []
        such = " ".join(str(suche or "").lower().split())
        if such:
            sql += " AND LOWER(regel || ' ' || titel || ' ' || subjekt) LIKE ? ESCAPE '!'"
            args.append("%" + _like(such))
        sql += " ORDER BY MAX(zeit, zuletzt) DESC LIMIT ?"
        args.append(int(limit))
        with self._lock:
            return [Alarm.aus_zeile(r) for r in self._c.execute(sql, args)]

    def fenster_zahlen(self) -> dict[str, int]:
        """Anzahl je Ansicht des Wache-Fensters (ohne „alle“ und „aktiv“)."""
        teile = ", ".join(f"SUM(CASE WHEN {b} THEN 1 ELSE 0 END)" for b in FENSTER_ZAEHLEN.values())
        with self._lock:
            r = self._c.execute(f"SELECT {teile} FROM alarme").fetchone()
        return {k: int(r[i] or 0) for i, k in enumerate(FENSTER_ZAEHLEN)}

    def fenster_verlauf(self, tage: int = 14, jetzt: float | None = None) -> list[dict]:
        """Alarme je Tag der letzten `tage` Tage (ältester zuerst): {tag, alle, offen} – offen = wartet noch
        (offen, unklar oder echt)."""
        jetzt = time.time() if jetzt is None else jetzt
        heute = time.localtime(jetzt)
        starts = [time.mktime((heute.tm_year, heute.tm_mon, heute.tm_mday - i, 0, 0, 0, 0, 0, -1))
                  for i in range(tage - 1, -1, -1)]
        tage_liste = [{"tag": time.strftime("%d.%m.", time.localtime(s)), "alle": 0, "offen": 0} for s in starts]
        with self._lock:
            rows = self._c.execute(
                f"SELECT zeit, ({FENSTER_ZAEHLEN['offen']} OR {FENSTER_ZAEHLEN['unklar']} OR status = 'echt') "
                "FROM alarme WHERE zeit >= ?", (starts[0],)).fetchall()
        for zeit, wartet in rows:
            i = sum(1 for s in starts if zeit >= s) - 1
            if 0 <= i < len(tage_liste):
                tage_liste[i]["alle"] += 1
                tage_liste[i]["offen"] += 1 if wartet else 0
        return tage_liste

    def fenster_heute(self, jetzt: float | None = None) -> dict[str, int]:
        """Seit Mitternacht: gespeicherte Ereignisse und vom Vorprüfer selbst geschlossene Alarme."""
        jetzt = time.time() if jetzt is None else jetzt
        t = time.localtime(jetzt)
        mitternacht = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))
        with self._lock:
            vp = self._c.execute("SELECT COUNT(*) FROM alarme WHERE urteil_von = ? AND status = 'harmlos' "
                                 "AND MAX(zeit, zuletzt) >= ?", (VORPRUEFER, mitternacht)).fetchone()[0]
        return {"ereignisse": self.anzahl_ereignisse_seit(mitternacht), "vorpruefer": int(vp)}

    def lern_urteile_zahl(self, regeln: tuple[str, ...] | frozenset | None = None) -> int:
        """Obergrenze für den Lernstoff des Vorprüfers: harmlos/unpruefbar-Urteile (nicht vom Vorprüfer) mit
        Ereignis, nur zu `regeln` (Vorgabe: vorpruefer.ERLAUBT). Das Lernen filtert danach noch genauer."""
        from .vorpruefer import ERLAUBT
        regeln = tuple(sorted(ERLAUBT if regeln is None else regeln)) or ("",)
        with self._lock:
            return int(self._c.execute(
                f"SELECT COUNT(*) FROM alarme WHERE status IN ('harmlos', 'unpruefbar') AND urteil_von NOT IN "
                f"('', ?, ?) AND ereignis_id <> '' AND regel IN ({','.join('?' * len(regeln))})",
                (*AUTOMATISCH, *regeln)).fetchone()[0])

    def programm_alarme(self, subjekt: str, limit: int = 30) -> list[Alarm]:
        """Frühere Alarme zu diesem Subjekt (jede Regel, jedes Urteil), neueste zuerst."""
        with self._lock:
            return [Alarm.aus_zeile(r) for r in self._c.execute(
                "SELECT * FROM alarme WHERE LOWER(subjekt) = ? ORDER BY MAX(zeit, zuletzt) DESC LIMIT ?",
                (str(subjekt or "").lower(), int(limit)))] if subjekt else []

    def regel_alarme(self, regel: str, ohne_subjekt: str, limit: int = 15) -> list[Alarm]:
        """Alarme derselben Regel zu anderen Subjekten, neueste zuerst."""
        with self._lock:
            return [Alarm.aus_zeile(r) for r in self._c.execute(
                "SELECT * FROM alarme WHERE regel = ? AND LOWER(subjekt) <> ? ORDER BY MAX(zeit, zuletzt) DESC "
                "LIMIT ?", (regel, str(ohne_subjekt or "").lower(), int(limit)))]

    def urteile_zu(self, regel: str, subjekt: str) -> dict[str, int]:
        """Wie oft Alarme dieser Regel zu diesem Subjekt so beurteilt wurden: {status: anzahl}."""
        with self._lock:
            rows = self._c.execute("SELECT status, COUNT(*) FROM alarme WHERE regel = ? AND LOWER(subjekt) = ? "
                                   "GROUP BY status", (regel, subjekt.lower())).fetchall()
        return {s: int(n) for s, n in rows}

    def urteile_zu_sha(self, sha256: str, ohne: str = "") -> dict[tuple[str, str], int]:
        """Urteile der KI und des Nutzers über Alarme zu genau dieser Datei: {(regel, status): anzahl}."""
        if not re.fullmatch(r"[0-9a-f]{64}", str(sha256 or "")):
            return {}
        with self._lock:
            rows = self._c.execute(
                "SELECT regel, status, COUNT(*) FROM alarme WHERE messwerte LIKE ? AND id <> ? AND status IN "
                f"('harmlos', 'echt', 'erledigt') AND urteil_von NOT IN {_AUTO_SQL} GROUP BY regel, status",
                (f'%"sha256": "{sha256}"%', ohne)).fetchall()
        aus: dict[tuple[str, str], int] = {}
        for regel, status, n in rows:                  # erledigt = echter Fund, abgeschlossen
            k = (regel, "echt" if status == "erledigt" else status)
            aus[k] = aus.get(k, 0) + int(n)
        return aus

    def letzter_alarm_zu(self, regel: str, subjekt: str) -> Alarm | None:
        """Der jüngste Alarm dieser Regel zu diesem Subjekt (jedes Urteil)."""
        with self._lock:
            r = self._c.execute("SELECT * FROM alarme WHERE regel = ? AND LOWER(subjekt) = ? ORDER BY zeit DESC "
                                "LIMIT 1", (regel, subjekt.lower())).fetchone()
        return Alarm.aus_zeile(r) if r else None

    def alarm_zaehlen(self, aid: str, zeit: float) -> str:
        """Derselbe Alarm kam innerhalb des Cooldowns wieder: Zähler hoch statt neue Zeile – aber
        nur an einem unbeurteilten Alarm. "gezaehlt", "beurteilt" (schon harmlos/echt/erledigt:
        die Wiederholung gehört in einen neuen Alarm) oder "fehlt" (noch nicht geschrieben)."""
        with self._lock:
            cur = self._c.execute("UPDATE alarme SET anzahl = anzahl + 1, zuletzt = ? "
                                  "WHERE id = ? AND status IN ('offen', 'gesehen')", (zeit, aid))
            self._c.commit()
            if cur.rowcount:
                return "gezaehlt"
            da = self._c.execute("SELECT 1 FROM alarme WHERE id = ?", (aid,)).fetchone()
        return "beurteilt" if da else "fehlt"

    def alarme_unbeurteilt(self, regel: str, subjekt: str = "", limit: int = 500, *,
                           genau: bool = False, unpruefbar: bool = False) -> list[Alarm]:
        """Alle noch nicht beurteilten Alarme (offen/gesehen) einer Regel – wahlweise nur zu
        einem Subjekt (Prozess, Elternprozess, Ziel, Pfad; Groß/klein egal). Gibt es Alarme mit genau
        diesem Subjekt, nur diese – sonst Teilstring: ein Urteil soll nicht still Ähnliches mitnehmen.
        `genau=True`: nur genau dieses Subjekt, kein Teilstring. `unpruefbar=True`: statt der offenen die
        „nicht voll prüfbaren“ – für ein späteres, belegtes Urteil."""
        stati = "('unpruefbar')" if unpruefbar else "('offen', 'gesehen')"
        basis = f"SELECT * FROM alarme WHERE status IN {stati} AND regel = ?"
        ende = " ORDER BY zeit DESC LIMIT ?"
        with self._lock:
            if not subjekt:
                return [Alarm.aus_zeile(r) for r in self._c.execute(basis + ende, (regel, limit))]
            s = subjekt.lower()
            treffer = self._c.execute(basis + " AND LOWER(subjekt) = ?" + ende, (regel, s, limit)).fetchall()
            if treffer or genau:
                return [Alarm.aus_zeile(r) for r in treffer]
            muster = "%" + s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            return [Alarm.aus_zeile(r) for r in self._c.execute(
                basis + " AND LOWER(subjekt) LIKE ? ESCAPE '\\'" + ende, (regel, muster, limit))]

    def gedaempft(self, ab: int = 3, *, mit_schwere: bool = False,
                  jetzt: float | None = None) -> dict[tuple[str, str], int | tuple[int, int]]:
        """(Regel, Subjekt)-Paare, die in den letzten DAEMPFEN_TAGE mindestens `ab`-mal als
        harmlos beurteilt wurden und nie als echt – die meldet der Motor nicht mehr. Ein
        einziges „echt“ hebt das auf, ohne neue Urteile läuft es ab. Nur Mengen-Regeln
        (regeln.MENGENREGELN) außer NIE_GEDAEMPFT; Muster-Regeln werden nie gedämpft.
        `mit_schwere`: Wert (Anzahl, höchste als harmlos beurteilte Schwere)."""
        from .regeln import MENGENREGELN, NIE_GEDAEMPFT
        if ab <= 0:
            return {}
        regeln = sorted(MENGENREGELN - NIE_GEDAEMPFT)
        grenze = (jetzt if jetzt is not None else time.time()) - DAEMPFEN_TAGE * 86400
        with self._lock:
            rows = self._c.execute(
                "SELECT regel, LOWER(subjekt) s, "
                f"SUM(status = 'harmlos' AND urteil_von NOT IN {_AUTO_SQL} AND MAX(zeit, zuletzt) >= ?) harmlos, "
                f"MAX(CASE WHEN status = 'harmlos' AND urteil_von NOT IN {_AUTO_SQL} AND MAX(zeit, zuletzt) >= ? "
                "THEN schwere END) schwere, "
                "SUM(status IN ('echt', 'erledigt')) echt "
                f"FROM alarme WHERE subjekt != '' AND regel IN ({','.join('?' * len(regeln))}) "
                "GROUP BY regel, s HAVING harmlos >= ? AND echt = 0",
                (grenze, grenze, *regeln, ab)).fetchall()
        if mit_schwere:
            return {(r["regel"], r["s"]): (int(r["harmlos"]), int(r["schwere"] or 0)) for r in rows}
        return {(r["regel"], r["s"]): int(r["harmlos"]) for r in rows}

    def alarm_statistik(self) -> dict:
        with self._lock:
            rows = self._c.execute(
                "SELECT status, COUNT(*) n FROM alarme GROUP BY status").fetchall()
        d = {r["status"]: r["n"] for r in rows}
        d["gesamt"] = sum(d.values())
        return d

    # ------------------------------------------------------- Bekanntes

    def bekannt_merken(self, schluessel: str, art: str, name: str, bezeichnung: str,
                       begruendung: str, wer: str, pfad: str = "") -> None:
        """`pfad`: Datei hinter dem Eintrag – ihr Stand (SHA-256, Signierer, Größe, Änderungszeit) wird
        mitgemerkt; ändert sich die Datei, gilt der Eintrag nicht mehr (bekannt_gilt)."""
        now = time.time()
        stand = {}
        if pfad:
            try:
                from .herkunft import fingerabdruck
                stand = fingerabdruck(pfad) or {}
            except Exception:
                stand = {}
        with self._lock:
            self._c.execute(
                "INSERT INTO bekannt (schluessel, art, name, bezeichnung, begruendung, wer, erstmals, zuletzt, anzahl, "
                "sha256, signierer, groesse, mtime) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?) "
                "ON CONFLICT(schluessel) DO UPDATE SET bezeichnung = excluded.bezeichnung, "
                "begruendung = excluded.begruendung, wer = excluded.wer, zuletzt = excluded.zuletzt, "
                "anzahl = anzahl + 1, sha256 = excluded.sha256, signierer = excluded.signierer, "
                "groesse = excluded.groesse, mtime = excluded.mtime",
                (schluessel, art, name[:200], bezeichnung[:200], urteilstext(begruendung), wer, now, now,
                 str(stand.get("sha256") or ""), str(stand.get("signierer") or "")[:200],
                 int(stand.get("groesse") or 0), float(stand.get("mtime") or 0)))
            self._c.commit()

    def bekannt(self, schluessel: str) -> dict | None:
        """Der gespeicherte Eintrag – ohne Prüfung des Dateistands (dafür bekannt_fuer/bekannt_gilt)."""
        with self._lock:
            r = self._c.execute("SELECT * FROM bekannt WHERE schluessel = ?", (schluessel,)).fetchone()
        return dict(r) if r else None

    def _bekannt_mit_stand(self, ereignis, rechnen: bool) -> list[tuple[str, str, dict | None, bool]]:
        """(schluessel, art, Eintrag, gilt) je Merkmal des Ereignisses."""
        out = []
        for schluessel, art, _name in bekannt_schluessel(ereignis):
            b = self.bekannt(schluessel)
            out.append((schluessel, art, b, bekannt_gilt(b, bekannt_pfad(ereignis, art), rechnen)))
        return out

    def bekannt_fuer(self, ereignis, rechnen: bool = True) -> list[dict]:
        """Alle bekannten Einträge, die zu diesem Ereignis passen (Prozess, Ziel, Datei …) und deren Datei
        seit dem Urteil unverändert ist."""
        return [b for _s, _a, b, gilt in Speicher._bekannt_mit_stand(self, ereignis, rechnen) if b and gilt]

    def bekannt_geaendert(self, ereignis) -> list[dict]:
        """Bekannte Einträge, deren Datei sich seit dem Urteil geändert hat – sie gelten nicht."""
        return [b for _s, _a, b, gilt in Speicher._bekannt_mit_stand(self, ereignis, True) if b and not gilt]

    def ganz_bekannt(self, ereignis, rechnen: bool = True) -> bool:
        """Sind ALLE Merkmale des Ereignisses bekannt (Programm UND Ziel bzw. Datei)? Ein bekanntes
        Ziel allein macht ein neues Programm nicht harmlos."""
        stand = Speicher._bekannt_mit_stand(self, ereignis, rechnen)
        return bool(stand) and all(b and gilt for _s, _a, b, gilt in stand)

    def programm_bekannt(self, ereignis, rechnen: bool = False) -> bool:
        """Leiserstellen bei Mengen-Regeln: Hat das Ereignis ein Programm, muss GENAU dieses bekannt sein
        (ein bekanntes Ziel adelt kein neues Programm); ohne Programm reicht ein bekanntes Merkmal.
        Läuft im Motor-Faden: ohne `rechnen` kein neuer SHA-256, nur der zwischengespeicherte Stand."""
        stand = Speicher._bekannt_mit_stand(self, ereignis, rechnen)
        prozess = [(b, gilt) for _s, art, b, gilt in stand if art == "prozess"]
        if prozess:
            return bool(prozess[0][0]) and prozess[0][1]
        return any(b and gilt for _s, _a, b, gilt in stand)

    def bekannt_liste(self, art: str = "", limit: int = 300) -> list[dict]:
        with self._lock:
            if art:
                rows = self._c.execute("SELECT * FROM bekannt WHERE art = ? ORDER BY zuletzt DESC LIMIT ?",
                                       (art, limit)).fetchall()
            else:
                rows = self._c.execute("SELECT * FROM bekannt ORDER BY zuletzt DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def bekannt_vergessen(self, schluessel: str) -> bool:
        with self._lock:
            n = self._c.execute("DELETE FROM bekannt WHERE schluessel = ?", (schluessel,)).rowcount
            self._c.commit()
        return n > 0

    def fehlalarm_staende(self, jetzt: float | None = None) -> dict[str, dict | None]:
        """Programmpfade (klein), deren Alarme in den letzten DAEMPFEN_TAGE als harmlos beurteilt wurden und
        nie als echt – dämpft den ML-Score. Am Pfad, nicht am Namen: ein svchost.exe im Temp-Ordner ist ein
        anderes Programm als das aus System32. Wert: Stand der Datei beim jüngsten harmlos beurteilten Alarm
        (sha256, groesse, mtime aus dem Schnappschuss) – gedämpft wird nur dieser Stand; None bei älteren
        Alarmen ohne Stand."""
        grenze = (jetzt if jetzt is not None else time.time()) - DAEMPFEN_TAGE * 86400
        with self._lock:
            rows = self._c.execute(
                "SELECT LOWER(e.exe) exe, a.status, a.urteil_von, MAX(a.zeit, a.zuletzt) t, a.messwerte "
                "FROM alarme a JOIN ereignisse e ON a.ereignis_id = e.id WHERE e.exe != '' "
                f"AND (a.status IN ('echt', 'erledigt') OR (a.status = 'harmlos' AND a.urteil_von NOT IN {_AUTO_SQL}))"
                ).fetchall()
        echt = {r["exe"] for r in rows if r["status"] in ("echt", "erledigt")}
        juengster: dict[str, tuple[float, str]] = {}
        for r in rows:
            if r["status"] != "harmlos" or r["exe"] in echt or float(r["t"] or 0) < grenze:
                continue
            if r["exe"] not in juengster or float(r["t"]) > juengster[r["exe"]][0]:
                juengster[r["exe"]] = (float(r["t"]), r["messwerte"] or "")
        out: dict[str, dict | None] = {}
        for exe, (_t, roh) in juengster.items():
            try:
                mw = json.loads(roh) if roh else {}
            except ValueError:
                mw = {}
            sha = mw.get("sha256") if isinstance(mw, dict) else ""
            out[exe] = ({"sha256": sha, "groesse": mw.get("groesse"), "mtime": mw.get("mtime")} if sha else None)
        return out

    def fehlalarm_pfade(self) -> set[str]:
        """Die Pfade aus fehlalarm_staende()."""
        return set(self.fehlalarm_staende())

    def offene_pfade(self) -> set[str]:
        """Programmpfade (klein) mit unbeurteiltem, nicht voll prüfbarem oder nur vom Vorprüfer geschlossenem
        Alarm – deren Verhalten wird nicht ins Profil übernommen, bis jemand belegt geurteilt hat."""
        with self._lock:
            rows = self._c.execute(
                "SELECT DISTINCT LOWER(e.exe) exe FROM alarme a JOIN ereignisse e ON a.ereignis_id = e.id "
                f"WHERE {_belastet(_OFFEN_STATUS, 'a.')} AND e.exe != ''").fetchall()
            orte = self.gefahr_orte()
            inventar = self._c.execute("SELECT DISTINCT LOWER(detail) exe FROM inventar WHERE art = 'prozess' "
                                       "AND detail != ''").fetchall() if orte else []
        # Programme im Ort einer Software mit offenem CVE-001 (Prozesse, die das Inventar kennt)
        return {r["exe"] for r in rows} | {r["exe"] for r in inventar if r["exe"].startswith(orte)}

    # ---------------------------------------------------------------- Gefahr

    def gefahr_ersetzen(self, zeilen: list[dict]) -> None:
        """Ergebnis eines CVE-001-Abgleichs: ersetzt den bisherigen Stand ganz."""
        jetzt = time.time()
        with self._lock:
            self._c.execute("DELETE FROM gefahr")
            self._c.executemany(
                "INSERT OR REPLACE INTO gefahr VALUES (?,?,?,?,?,?,?,?,?,?)",
                [(z["software_id"], z["name"], z.get("hersteller", ""), z.get("version", ""), z.get("ort", ""),
                  int(z.get("anzahl") or 0), float(z.get("max_cvss") or 0.0), z.get("ids", ""),
                  z.get("alarm_id", ""), jetzt) for z in zeilen])
            self._c.commit()

    def gefahr_liste(self) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._c.execute("SELECT * FROM gefahr ORDER BY max_cvss DESC, name")]

    def gefahr_fuer_exe(self, exe: str) -> list[dict]:
        """Betroffene Software, in deren Installationsordner diese Datei liegt."""
        try:
            p = os.path.normcase(os.path.abspath(str(exe or ""))).lower()
        except (TypeError, ValueError):
            return []
        if not p:
            return []
        return [g for g in self.gefahr_liste() if g["ort"] and p.startswith(g["ort"])]

    def gefahr_orte(self) -> tuple[str, ...]:
        """Installationsordner von Software mit offenem CVE-001 – deren Ereignisse lernt die Wache nicht."""
        with self._lock:
            rows = self._c.execute(
                "SELECT DISTINCT g.ort FROM gefahr g JOIN alarme a ON a.id = g.alarm_id "
                f"WHERE g.ort != '' AND {_belastet(_GEFAHR_STATUS, 'a.')}").fetchall()
        return tuple(r["ort"] for r in rows)

    # --------------------------------------------------------------- Profile

    def profil_fortschreiben(self, name: str, *, exe: str = "", eltern: str = "",
                             nutzer: str = "", cpu: float = 0.0, mem: float = 0.0,
                             stunde: int | None = None, kind: str = "", port: int = 0,
                             aus_inventar: bool = False) -> bool:
        """True, wenn der Prozess neu war."""
        jetzt = time.time()
        with self._lock:
            r = self._c.execute("SELECT * FROM profile WHERE prozess = ?", (name,)).fetchone()
            if r is None:
                self._c.execute(
                    "INSERT INTO profile VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (name, jetzt, jetzt, 1, exe, eltern, nutzer, cpu, mem,
                     _stunde_zaehlen("", stunde), kind, str(port) if port else "",
                     int(aus_inventar), 0))
                self._c.commit()
                return True
            n = r["anzahl"]
            self._c.execute(
                "UPDATE profile SET zuletzt=?, anzahl=?, exes=?, eltern=?, nutzer=?, "
                "cpu_mittel=?, mem_mittel=?, stunden=?, kinder=?, ports=? WHERE prozess=?",
                (jetzt, n + 1, _menge_plus(r["exes"], exe), _menge_plus(r["eltern"], eltern),
                 _menge_plus(r["nutzer"], nutzer),
                 (r["cpu_mittel"] * n + cpu) / (n + 1), (r["mem_mittel"] * n + mem) / (n + 1),
                 _stunde_zaehlen(r["stunden"], stunde), _menge_plus(r["kinder"], kind, 24),
                 _menge_plus(r["ports"], str(port) if port else "", 32), name))
            self._c.commit()
            return False

    def profil_bekannt(self, name: str) -> bool:
        with self._lock:
            return self._c.execute("SELECT 1 FROM profile WHERE prozess = ?", (name,)).fetchone() is not None

    def profile(self) -> dict[str, dict]:
        with self._lock:
            rows = self._c.execute("SELECT * FROM profile").fetchall()
        return {r["prozess"]: {
            "anzahl": r["anzahl"], "exes": r["exes"] or "", "eltern": r["eltern"] or "",
            "nutzer": r["nutzer"] or "", "stunden": histogramm(r["stunden"]),
            "kinder": r["kinder"] or "", "ports": r["ports"] or "",
            "vertraut": bool(r["vertraut"])} for r in rows}

    def anzahl_profile(self) -> int:
        with self._lock:
            return int(self._c.execute("SELECT COUNT(*) FROM profile").fetchone()[0])

    # -------------------------------------------------------------- Inventar

    def inventar_ids(self) -> set[str]:
        with self._lock:
            return {r["id"] for r in self._c.execute("SELECT id FROM inventar")}

    def inventar_weg_ids(self) -> set[str]:
        """Bekannte Einträge, die beim letzten Abgleich fehlten (da=0)."""
        with self._lock:
            return {r["id"] for r in self._c.execute("SELECT id FROM inventar WHERE da=0")}

    def inventar_arten(self) -> set[str]:
        """Arten, die schon einmal inventarisiert wurden (auch wenn ihre Einträge verschwunden sind)."""
        with self._lock:
            return {r["art"] for r in self._c.execute("SELECT DISTINCT art FROM inventar")}

    def inventar_ohne_stand(self, eintraege: list, gescheitert: set[str]) -> set[str]:
        """Bereiche (inventar.bereich), die bisher nie lesbar waren. Vor dem Abgleich aufrufen: merkt sich neu
        gescheiterte ohne jeden Bestand und vergisst die, die dieser Scan zum ersten Mal liefert."""
        from .inventar import bereich
        try:
            offen = set(json.loads(self.meta("inventar_ohne_stand", "[]")))
        except (ValueError, TypeError):
            offen = set()
        neu = set(offen)
        if gescheitert:
            with self._lock:
                da = {bereich(r["art"], r["name"]) for r in self._c.execute("SELECT art, name FROM inventar")}
            neu |= set(gescheitert) - da
        neu -= {bereich(e.art, e.name) for e in eintraege}
        if neu != offen:
            self.meta_setzen("inventar_ohne_stand", json.dumps(sorted(neu)))
        return offen

    def inventar_abgleichen(self, eintraege: list, arten: set[str] | None = None,
                            gescheitert: set[str] | None = None) -> dict:
        """Ist-Zustand einspielen: neu / wieder da / verschwunden markieren. Mit `arten` ein Teil-Scan:
        als verschwunden gilt dann nur, was zu diesen Arten gehört. Was zu einem `gescheitert`en Bereich gehört
        (inventar.bereich), bleibt stehen: nicht gelesen ist nicht verschwunden."""
        jetzt = time.time()
        if arten is None:
            bekannt = self.inventar_ids()
        else:
            with self._lock:
                bekannt = {r["id"] for r in self._c.execute(
                    f"SELECT id FROM inventar WHERE art IN ({','.join('?' * len(arten))})", tuple(arten))}
        aktuell = set()
        neu = 0
        with self._lock:
            for e in eintraege:
                if e.id in aktuell:              # zwei gleiche Funde in einem Scan
                    continue
                aktuell.add(e.id)
                if e.id in bekannt:
                    self._c.execute("UPDATE inventar SET zuletzt=?, da=1, detail=?, extra=? "
                                    "WHERE id=?", (jetzt, e.detail,
                                                   json.dumps(e.extra, ensure_ascii=False,
                                                              default=str), e.id))
                else:
                    neu += 1
                    self._c.execute("INSERT INTO inventar VALUES (?,?,?,?,?,?,?,1)",
                                    (e.id, e.art, e.name, e.detail,
                                     json.dumps(e.extra, ensure_ascii=False, default=str),
                                     jetzt, jetzt))
            weg = bekannt - aktuell
            if weg and gescheitert:
                from .inventar import bereich
                weg -= {r["id"] for r in self._c.execute("SELECT id, art, name FROM inventar")
                        if bereich(r["art"], r["name"]) in gescheitert}
            if weg:
                self._c.executemany("UPDATE inventar SET da=0 WHERE id=?", [(i,) for i in weg])
            self._c.commit()
        return {"gesamt": len(aktuell), "neu": neu, "verschwunden": len(weg)}

    def inventar(self, art: str = "", nur_da: bool = True) -> list[dict]:
        sql, args = "SELECT * FROM inventar WHERE 1=1", []
        if art:
            sql += " AND art = ?"; args.append(art)
        if nur_da:
            sql += " AND da = 1"
        sql += " ORDER BY art, name"
        with self._lock:
            rows = self._c.execute(sql, args).fetchall()
        return [{"id": r["id"], "art": r["art"], "name": r["name"], "detail": r["detail"],
                 "extra": json.loads(r["extra"]) if r["extra"] else {},
                 "erstmals": r["erstmals"], "zuletzt": r["zuletzt"]} for r in rows]

    def inventar_zaehlung(self) -> dict[str, int]:
        with self._lock:
            rows = self._c.execute(
                "SELECT art, COUNT(*) n FROM inventar WHERE da = 1 GROUP BY art").fetchall()
        return {r["art"]: r["n"] for r in rows}

    def software_pfade(self) -> set[str]:
        with self._lock:
            rows = self._c.execute(
                "SELECT detail FROM inventar WHERE art='software' AND detail != ''").fetchall()
        return {r["detail"].lower().rstrip("\\") + "\\" for r in rows}

    # ------------------------------------------------------------------ Meta

    def meta(self, schluessel: str, standard: str = "") -> str:
        with self._lock:
            r = self._c.execute("SELECT wert FROM meta WHERE schluessel = ?",
                                (schluessel,)).fetchone()
        return r["wert"] if r else standard

    def meta_setzen(self, schluessel: str, wert: str) -> None:
        with self._lock:
            self._c.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (schluessel, str(wert)))
            self._c.commit()

    # ------------------------------------------------------------------ Netz

    def besitzer_merken(self, d: dict) -> None:
        with self._lock:
            self._c.execute("INSERT OR REPLACE INTO netz_besitzer VALUES (?,?,?,?,?,?)",
                            (d["von"], d["bis"], d.get("netz", "")[:200], d.get("org", "")[:200],
                             d.get("land", "")[:10], time.time()))
            self._c.commit()

    def besitzer_fuer(self, ip: str, max_alter_s: float = 30 * 86400) -> dict | None:
        """Gemerktes Netz, in dem `ip` liegt (das kleinste, wenn mehrere passen)."""
        import ipaddress
        try:
            a = ipaddress.ip_address(ip)
        except ValueError:
            return None
        with self._lock:
            rows = self._c.execute("SELECT * FROM netz_besitzer WHERE zeit >= ?",
                                   (time.time() - max_alter_s,)).fetchall()
        best, groesse = None, None
        for r in rows:
            try:
                von, bis = ipaddress.ip_address(r["von"]), ipaddress.ip_address(r["bis"])
            except ValueError:
                continue
            if von.version == a.version and von <= a <= bis:
                g = int(bis) - int(von)
                if groesse is None or g < groesse:
                    best, groesse = dict(r), g
        return best

    def netz_name_fuer(self, ip: str) -> str:
        """Zuletzt gestempelter Name (`extra.name`) zu einer Zieladresse."""
        with self._lock:
            r = self._c.execute("SELECT extra FROM ereignisse WHERE ziel = ? AND extra LIKE '%\"name\"%' "
                                "ORDER BY zeit DESC LIMIT 1", (ip,)).fetchone()
        try:
            return str(json.loads(r["extra"]).get("name") or "") if r else ""
        except ValueError:
            return ""

    def netz_programme_fuer(self, ip: str) -> list[dict]:
        with self._lock:
            rows = self._c.execute(
                "SELECT prozess, exe, COUNT(*) n, MIN(zeit) erst, MAX(zeit) zuletzt FROM ereignisse "
                "WHERE kategorie = 'netz' AND aktion = 'conn_open' AND ziel = ? "
                "GROUP BY prozess, exe ORDER BY zuletzt DESC LIMIT 20", (ip,)).fetchall()
        return [{"prozess": r["prozess"], "exe": r["exe"], "anzahl": r["n"], "erstmals": r["erst"],
                 "zuletzt": r["zuletzt"]} for r in rows]

    def netz_verbindungen(self, seit: float, limit: int = 20_000) -> list[dict]:
        """Verbindungen nach draußen seit `seit` – für die Übersicht (/wache netz)."""
        with self._lock:
            rows = self._c.execute(
                "SELECT zeit, prozess, exe, ziel, zielport, extra FROM ereignisse WHERE kategorie = 'netz' "
                "AND aktion = 'conn_open' AND zeit >= ? ORDER BY zeit DESC LIMIT ?", (seit, limit)).fetchall()
        out = []
        for r in rows:
            try:
                x = json.loads(r["extra"]) if r["extra"] else {}
            except ValueError:
                x = {}
            out.append({"zeit": r["zeit"], "prozess": r["prozess"], "exe": r["exe"], "ziel": r["ziel"],
                        "port": r["zielport"], "extra": x})
        return out

    # ---------------------------------------------------------- Justierungen

    def justierung_merken(self, wer: str, was: str, alt, neu, begruendung: str) -> None:
        with self._lock:
            self._c.execute("INSERT INTO justierungen VALUES (?,?,?,?,?,?)",
                            (time.time(), wer, was, str(alt), str(neu), begruendung[:500]))
            self._c.commit()

    def justierungen(self, limit: int = 20) -> list[dict]:
        with self._lock:
            rows = self._c.execute(
                "SELECT * FROM justierungen ORDER BY zeit DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    # --------------------------------------------------------------- Wartung

    HARMLOS_TAGE = 90           # so lange zählen harmlos-Urteile fürs Dämpfen

    def aufraeumen(self, tage: int, max_ereignisse: int, max_ki_prozesse: int = 100_000) -> int:
        """Alte Ereignisse und Urteile weg. Ereignisse echter, erledigter und noch unbeurteilter Alarme
        (offen, gesehen, unprüfbar) bleiben – sonst lernte das Normalprofil sie mit. Harmlose und nicht
        voll prüfbare Alarme bleiben HARMLOS_TAGE, gesehene `tage`, gezählt ab der letzten Wiederholung.
        Programmstarts der KIs (`ki_prozess`, Zehntausende am Tag) haben ein eigenes Fach: sonst verdrängen sie
        in gut zwei Tagen alles, woraus die übrigen Modelle lernen."""
        grenze = time.time() - tage * 86400
        behalten = ("id NOT IN (SELECT ereignis_id FROM alarme WHERE status IN "
                    "('echt', 'erledigt', 'offen', 'gesehen', 'unpruefbar'))")
        with self._lock:
            n = self._c.execute(f"DELETE FROM ereignisse WHERE zeit < ? AND {behalten}", (grenze,)).rowcount
            self._c.execute("DELETE FROM alarme WHERE MAX(zeit, zuletzt) < ? AND status = 'gesehen'", (grenze,))
            self._c.execute("DELETE FROM alarme WHERE MAX(zeit, zuletzt) < ? AND status IN ('harmlos', 'unpruefbar')",
                            (time.time() - max(tage, self.HARMLOS_TAGE) * 86400,))
            for fach, hoechstens in (("aktion = 'ki_prozess'", max_ki_prozesse),
                                     ("aktion != 'ki_prozess'", max_ereignisse)):
                zuviel = self._c.execute(f"SELECT COUNT(*) FROM ereignisse WHERE {fach}").fetchone()[0] - hoechstens
                if zuviel > 0:
                    n += self._c.execute(
                        "DELETE FROM ereignisse WHERE id IN (SELECT id FROM ereignisse "
                        f"WHERE {fach} AND {behalten} ORDER BY zeit ASC LIMIT ?)", (zuviel,)).rowcount
            self._c.commit()
        return n

    def verdichten(self) -> None:
        """WAL-Zwischendatei in die Datenbank übernehmen. SQLite kürzt sie von selbst nur, wenn
        keine Verbindung liest – im Dienst liest ständig jemand."""
        with self._lock:
            try:
                self._c.commit()
                self._c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except sqlite3.Error:
                pass

    def schliessen(self) -> None:
        with self._lock:
            try:
                self._c.commit()
                self._c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                self._c.close()
            except sqlite3.Error:
                pass
