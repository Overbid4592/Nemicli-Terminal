"""
zeichen.py – Namen mit ungültigem Unicode (einzelne Surrogate wie \\ud800).

Windows erlaubt sie in Dateinamen und Kommandozeilen, UTF-8 nicht. Ohne Umwandlung scheitern Datenbank, Protokolle
und watchdog daran, und ein einziger Name legte die Wache lahm. Gespeichert wird die lesbare Schreibweise „\\ud800“.
"""
from __future__ import annotations

import os
import re
import sqlite3
import threading

_SURROGAT = re.compile(r"[\ud800-\udfff]")
_GESCHRIEBEN = re.compile(r"\\u(d[89a-f][0-9a-f]{2})")


def sauber(wert):
    """Texte (auch in Listen und Wörterbüchern) ohne einzelne Surrogate; alles andere unverändert."""
    if isinstance(wert, str):
        if wert.isascii() or not _SURROGAT.search(wert):
            return wert
        return wert.encode("utf-8", "backslashreplace").decode("utf-8")
    if isinstance(wert, dict):
        return {sauber(k): sauber(v) for k, v in wert.items()}
    if isinstance(wert, (list, tuple)):
        return type(wert)(sauber(v) for v in wert)
    return wert


def echter_pfad(pfad: str) -> str:
    """Der Pfad auf der Platte zu einem mit `sauber` gespeicherten."""
    if not _GESCHRIEBEN.search(pfad) or os.path.lexists(pfad):
        return pfad
    roh = _GESCHRIEBEN.sub(lambda m: chr(int(m.group(1), 16)), pfad)
    return roh if os.path.lexists(roh) else pfad


class Verbindung(sqlite3.Connection):
    """SQLite-Verbindung, die Texte vor dem Schreiben und Suchen säubert."""

    def execute(self, sql, parameter=(), /):
        return super().execute(sql, sauber(parameter))

    def executemany(self, sql, zeilen, /):
        return super().executemany(sql, (sauber(z) for z in zeilen))


class Schreibsperre:
    """Wiedereintrittsfähige Sperre, die nach einem Fehler die offene Transaktion zurücknimmt – sonst bliebe die
    Datenbank für alle anderen Prozesse gesperrt."""

    def __init__(self):
        self._sperre = threading.RLock()
        self._tiefe = 0
        self.verbindung: sqlite3.Connection | None = None

    def __enter__(self):
        self._sperre.acquire()
        self._tiefe += 1
        return self

    def __exit__(self, art, fehler, spur):
        self._tiefe -= 1
        try:
            if art is not None and self._tiefe == 0 and self.verbindung is not None and self.verbindung.in_transaction:
                self.verbindung.rollback()
        except sqlite3.Error:
            pass
        finally:
            self._sperre.release()


def _puffer_teilen(puffer: bytes, art) -> tuple[bytes, list[str]]:
    """watchdog-Puffer mit ersetzten Surrogaten und dazu die echten Namen, in derselben Reihenfolge."""
    neu, namen, ab = bytearray(puffer), [], 0
    while ab < len(puffer):
        kopf = art.from_buffer_copy(puffer[ab:].ljust(_groesse(art), b"\0"))
        von = ab + art.FileName.offset
        bis = von + kopf.FileNameLength
        name = puffer[von:bis].decode("utf-16-le", "surrogatepass")
        namen.append(name)
        neu[von:bis] = _SURROGAT.sub("\ufffd", name).encode("utf-16-le")
        if not kopf.NextEntryOffset:
            break
        ab += kopf.NextEntryOffset
    return bytes(neu), namen


def _groesse(art) -> int:
    import ctypes
    return ctypes.sizeof(art)


def watchdog_haerten() -> None:
    """watchdog liest Dateinamen streng als UTF-16; ein einzelnes Surrogat beendete dort den Beobachter-Faden."""
    try:
        from watchdog.observers import winapi
    except (ImportError, OSError, AttributeError):
        return
    for name, art in (("_parse_event_buffer", "FileNotifyInformation"),
                      ("_parse_extended_event_buffer", "FileNotifyExtendedInformation")):
        lesen, typ = getattr(winapi, name, None), getattr(winapi, art, None)
        if lesen is None or typ is None or getattr(lesen, "gehaertet", False):
            continue

        def sicher(puffer, _lesen=lesen, _typ=typ):
            try:
                return _lesen(puffer)
            except UnicodeDecodeError:
                ersatz, namen = _puffer_teilen(puffer, _typ)
                return [(e[0], n, *e[2:]) for e, n in zip(_lesen(ersatz), namen)]
        sicher.gehaertet = True
        setattr(winapi, name, sicher)


def beobachter_tot(observer) -> bool:
    """Ist der Beobachter oder einer seiner Ordner-Fäden ausgefallen, obwohl der Ordner noch da ist?"""
    if not observer.is_alive():
        return True
    return any(not e.is_alive() and os.path.isdir(e.watch.path) for e in list(observer.emitters))
