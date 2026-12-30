"""Schnelle Prozessliste: alle laufenden Prozesse mit einer einzigen Windows-Abfrage.

psutil öffnet je Prozess und Feld ein eigenes Handle – bei 200 Prozessen über eine halbe Sekunde Rechenzeit je
Durchlauf, die im selben Prozess die Oberfläche (Kugel) ausbremst. NtQuerySystemInformation liefert Nummer,
Elternprozess, Name, Startzeit, Rechenzeit, Speicher und Threads aller Prozesse auf einmal in wenigen
Millisekunden. Was sich während eines Prozesslebens nicht ändert (Pfad, Befehlszeile, Nutzer), liest der Aufrufer
einmal je Prozess über psutil.

`lesen()` gibt None zurück, wenn die Abfrage hier nicht geht (anderes System, 32 Bit, Fehler) – dann gilt psutil.
"""

from __future__ import annotations

import ctypes
import struct
import sys
import threading
from typing import NamedTuple

_ABFRAGE = 5                                   # SystemProcessInformation
_ZU_KLEIN = 0xC0000004                         # STATUS_INFO_LENGTH_MISMATCH
_EPOCHE = 116444736000000000                   # 1601 → 1970 in 100-ns-Schritten
_HOECHSTENS = 64 * 1024 * 1024
# SYSTEM_PROCESS_INFORMATION (64 Bit) bis einschließlich WorkingSetSize
_KOPF = struct.Struct("<II8xI4x8xqqqHH4xQi4xQQ")
_RSS = struct.Struct("<Q")
_RSS_AB = 144


class Prozess(NamedTuple):
    pid: int
    ppid: int
    name: str
    start: float                               # Unix-Zeit wie psutil.create_time(); 0 = nicht bekannt
    cpu_s: float                               # verbrauchte Rechenzeit (Nutzer + Kern)
    rss: int
    threads: int


_lokal = threading.local()                     # Puffer je Faden: mehrere Sensoren fragen gleichzeitig


def _abfragen() -> tuple[bytes, int] | None:
    """(Rohdaten, Adresse des Puffers) – die Namen stehen als Zeiger in denselben Puffer."""
    puffer = getattr(_lokal, "puffer", None)
    if puffer is None:
        puffer = _lokal.puffer = ctypes.create_string_buffer(1024 * 1024)
        _lokal.frage = ctypes.WinDLL("ntdll").NtQuerySystemInformation
        _lokal.frage.argtypes = (ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong))
        _lokal.frage.restype = ctypes.c_ulong
    laenge = ctypes.c_ulong()
    while True:
        status = _lokal.frage(_ABFRAGE, puffer, len(puffer), ctypes.byref(laenge))
        if status != _ZU_KLEIN:
            break
        groesse = max(len(puffer) * 2, laenge.value + 65536)
        if groesse > _HOECHSTENS:
            return None
        puffer = _lokal.puffer = ctypes.create_string_buffer(groesse)
    if status != 0:
        return None
    return ctypes.string_at(puffer, min(laenge.value or len(puffer), len(puffer))), ctypes.addressof(puffer)


def lesen() -> dict[int, Prozess] | None:
    """Alle laufenden Prozesse nach PID – None, wenn die schnelle Abfrage nicht geht."""
    if sys.platform != "win32" or struct.calcsize("P") != 8:
        return None
    try:
        antwort = _abfragen()
        if antwort is None:
            return None
        roh, basis = antwort
        aus: dict[int, Prozess] = {}
        ab = 0
        while True:
            weiter, threads, _h, start, nutzer, kern, n_len, _n_max, n_ptr, _prio, pid, ppid = _KOPF.unpack_from(roh, ab)
            name_ab = n_ptr - basis
            name = roh[name_ab:name_ab + n_len].decode("utf-16-le", "replace") if n_ptr and 0 <= name_ab else ""
            beginn = 0.0
            if pid in (0, 4):                  # wie psutil: Leerlauf und System ohne Startzeit
                name = "System Idle Process" if pid == 0 else "System"
            elif start > _EPOCHE:
                beginn = (start - _EPOCHE) / 1e7
            aus[pid] = Prozess(pid, ppid, name, beginn, (nutzer + kern) / 1e7,
                               _RSS.unpack_from(roh, ab + _RSS_AB)[0], threads)
            if not weiter:
                break
            ab += weiter
        return aus or None
    except Exception:
        return None


def nachkommen(liste: dict[int, Prozess], kinder: dict[int, list[Prozess]], pid: int) -> list[Prozess]:
    """Kinder, Enkel … von `pid`. Ein „Kind“, das älter ist als sein Elternprozess, gehört zu einem früheren
    Träger derselben Nummer und zählt nicht."""
    aus, gesehen, offen = [], {pid}, [pid]
    while offen:
        eltern = liste.get(offen.pop())
        if eltern is None:
            continue
        for k in kinder.get(eltern.pid, ()):
            if k.pid not in gesehen and k.start >= eltern.start:
                gesehen.add(k.pid)
                aus.append(k)
                offen.append(k.pid)
    return aus


def nach_eltern(liste: dict[int, Prozess]) -> dict[int, list[Prozess]]:
    aus: dict[int, list[Prozess]] = {}
    for p in liste.values():
        aus.setdefault(p.ppid, []).append(p)
    return aus
