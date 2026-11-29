"""sqlablage.py – gemeinsame Grundlage für 🗃 Datenbank und 📅 Planer: eine SQLite-Datei je Dokument.

Jede Änderung wird sofort geschrieben (kein Speichern nötig). Rückgängig/Wiederholen arbeitet zeilenweise: je
Schritt merkt sich das Journal den alten und den neuen Stand jeder berührten Zeile. Fremde Dateien werden nur
geöffnet, wenn sie den eigenen Aufbau haben (Kennung in `meta`, keine Trigger oder Views).
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from buero.sicher import FormatFehler

SQLITE_KOPF = b"SQLite format 3\x00"
MAX_SCHRITTE = 200                     # Rückgängig-Schritte im Speicher


class SqlDatei:
    ART = ""                                         # Kennung in meta: "datenbank" | "planer"
    VERSION = 1
    TABELLEN: dict[str, str] = {}                    # Name -> Spalten (ohne "id"), für CREATE TABLE
    # Spalten, die Rückgängig nicht zurückdreht (z. B. „schon erinnert“ – sonst käme eine Erinnerung doppelt)
    BLEIBT: dict[str, tuple[str, ...]] = {}

    def __init__(self, pfad: Path, con: sqlite3.Connection):
        self.pfad = Path(pfad)
        self.con = con
        self.rueck: list[list[tuple]] = []           # je Schritt: [(tabelle, id, alt | None, neu | None)]
        self.vor: list[list[tuple]] = []

    # -- Öffnen / Anlegen ------------------------------------------------------------------
    @classmethod
    def _verbinden(cls, pfad: Path, neu: bool) -> sqlite3.Connection:
        uri = pfad.resolve().as_uri() + ("?mode=rwc" if neu else "?mode=rw")
        con = sqlite3.connect(uri, uri=True, timeout=5)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA trusted_schema = OFF")
        con.execute("PRAGMA foreign_keys = OFF")
        return con

    @classmethod
    def anlegen(cls, pfad: str | Path, **meta):
        """Neue Datei anlegen (eine vorhandene wird nicht überschrieben)."""
        p = Path(pfad)
        if p.exists():
            raise FormatFehler(f"{p.name} gibt es schon")
        p.parent.mkdir(parents=True, exist_ok=True)
        con = cls._verbinden(p, neu=True)
        try:
            with con:
                con.execute("CREATE TABLE meta (schluessel TEXT PRIMARY KEY, wert TEXT NOT NULL)")
                for name, spalten in cls.TABELLEN.items():
                    con.execute(f"CREATE TABLE {name} (id INTEGER PRIMARY KEY, {spalten})")
                con.executemany("INSERT INTO meta VALUES (?, ?)",
                                [("art", cls.ART), ("version", str(cls.VERSION)),
                                 *((k, str(v)) for k, v in meta.items())])
        except Exception:
            con.close()
            p.unlink(missing_ok=True)
            raise
        return cls(p, con)

    @classmethod
    def oeffnen(cls, pfad: str | Path):
        p = Path(pfad)
        try:
            with p.open("rb") as f:
                kopf = f.read(16)
        except OSError as e:
            raise FormatFehler(f"{p.name} lässt sich nicht lesen: {e}") from e
        if kopf != SQLITE_KOPF:
            raise FormatFehler(f"{p.name} ist keine Nemi-Datei")
        con = cls._verbinden(p, neu=False)
        try:
            fremd = con.execute("SELECT count(*) FROM sqlite_master WHERE type IN ('trigger', 'view')").fetchone()[0]
            tabellen = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            art = con.execute("SELECT wert FROM meta WHERE schluessel = 'art'").fetchone() if "meta" in tabellen else None
            if fremd or art is None or art[0] != cls.ART or not set(cls.TABELLEN) <= tabellen:
                raise FormatFehler(f"{p.name} hat nicht den Aufbau einer Nemi-{cls.ART.capitalize()}")
        except sqlite3.DatabaseError as e:
            con.close()
            raise FormatFehler(f"{p.name} ist beschädigt: {e}") from e
        except Exception:
            con.close()
            raise
        return cls(p, con)

    def schliessen(self) -> None:
        try:
            self.con.close()
        except Exception:
            pass

    def meta(self, schluessel: str, standard: str = "") -> str:
        r = self.con.execute("SELECT wert FROM meta WHERE schluessel = ?", (schluessel,)).fetchone()
        return r[0] if r else standard

    def meta_setzen(self, schluessel: str, wert: str) -> None:
        with self.con:
            self.con.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (schluessel, str(wert)))

    # -- Zeilen ----------------------------------------------------------------------------
    def zeile(self, tabelle: str, nr: int) -> dict | None:
        r = self.con.execute(f"SELECT * FROM {self._tab(tabelle)} WHERE id = ?", (int(nr),)).fetchone()
        return dict(r) if r else None

    def zeilen(self, tabelle: str) -> list[dict]:
        return [dict(r) for r in self.con.execute(f"SELECT * FROM {self._tab(tabelle)} ORDER BY id")]

    def _tab(self, tabelle: str) -> str:
        if tabelle not in self.TABELLEN:
            raise ValueError(f"Unbekannte Tabelle: {tabelle}")
        return tabelle

    def _spalten_pruefen(self, tabelle: str, daten: dict) -> None:
        bekannt = {r[1] for r in self.con.execute(f"PRAGMA table_info({self._tab(tabelle)})")}
        if (fremd := set(daten) - bekannt):
            raise ValueError(f"Unbekannte Spalte(n) in {tabelle}: {', '.join(sorted(fremd))}")

    def _schreiben(self, tabelle: str, nr: int, daten: dict | None) -> None:
        t = self._tab(tabelle)
        if daten is None:
            self.con.execute(f"DELETE FROM {t} WHERE id = ?", (nr,))
            return
        daten = {**daten, "id": nr}
        spalten = ", ".join(daten)
        self.con.execute(f"INSERT OR REPLACE INTO {t} ({spalten}) VALUES ({', '.join('?' * len(daten))})",
                         tuple(daten.values()))

    def aendern(self, schritte: list[tuple[str, int | None, dict | None]]) -> list[int]:
        """Eine Änderung als ein Rückgängig-Schritt: [(tabelle, id | None = neu, neue Felder | None = löschen)].
        Neue Felder werden mit der vorhandenen Zeile zusammengeführt. Gibt die ids zurück (auch die neuen)."""
        journal, ids = [], []
        with self.con:
            for tabelle, nr, neu in schritte:
                t = self._tab(tabelle)
                if neu is not None:
                    self._spalten_pruefen(tabelle, neu)
                if nr is None:
                    if neu is None:
                        continue
                    neu = {k: v for k, v in neu.items() if k != "id"}
                    if neu:
                        cur = self.con.execute(f"INSERT INTO {t} ({', '.join(neu)}) VALUES "
                                               f"({', '.join('?' * len(neu))})", tuple(neu.values()))
                    else:
                        cur = self.con.execute(f"INSERT INTO {t} DEFAULT VALUES")
                    nr = cur.lastrowid
                    journal.append((tabelle, nr, None, self.zeile(tabelle, nr)))
                else:
                    alt = self.zeile(tabelle, nr)
                    if alt is None:
                        continue
                    if neu is None:
                        self._schreiben(tabelle, nr, None)
                        journal.append((tabelle, nr, alt, None))
                    else:
                        zusammen = {**alt, **{k: v for k, v in neu.items() if k != "id"}}
                        if zusammen == alt:
                            ids.append(nr)
                            continue
                        self._schreiben(tabelle, nr, zusammen)
                        journal.append((tabelle, nr, alt, self.zeile(tabelle, nr)))
                ids.append(nr)
        if journal:
            self.rueck.append(journal)
            del self.rueck[:-MAX_SCHRITTE]
            self.vor.clear()
        return ids

    def _anwenden(self, journal: list[tuple], rueckwaerts: bool) -> None:
        with self.con:
            for tabelle, nr, alt, neu in (reversed(journal) if rueckwaerts else journal):
                ziel = alt if rueckwaerts else neu
                if ziel is not None and (bleibt := self.BLEIBT.get(tabelle)):
                    jetzt = self.zeile(tabelle, nr) or {}
                    ziel = {**ziel, **{k: jetzt[k] for k in bleibt if k in jetzt}}
                self._schreiben(tabelle, nr, ziel)

    def rueckgaengig(self) -> bool:
        if not self.rueck:
            return False
        schritt = self.rueck.pop()
        self._anwenden(schritt, True)
        self.vor.append(schritt)
        return True

    def wiederholen(self) -> bool:
        if not self.vor:
            return False
        schritt = self.vor.pop()
        self._anwenden(schritt, False)
        self.rueck.append(schritt)
        return True
