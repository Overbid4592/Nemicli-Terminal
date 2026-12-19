"""safetensors-Gewichte direkt von der Platte in festgenagelten Arbeitsspeicher (Windows, NVIDIA).

Der übliche Weg liest jede Matrix über den Dateipuffer auf die Karte und kopiert sie danach für das nächste Bild
zurück in den RAM. Hier kommen die Bytes in einem Zug dorthin, wo sie bleiben: mehrere Fäden lesen große Stücke am
Dateipuffer vorbei, die Tensoren sind Ansichten auf diesen Block. Geht etwas nicht, meldet `laden` das mit einer
Ausnahme – der Aufrufer nimmt dann den üblichen Weg.
"""
from __future__ import annotations

import ctypes
import json
import math
import os
import struct
import threading
from pathlib import Path

SEITE = 4096                        # Lesen am Dateipuffer vorbei verlangt volle Sektoren, auch bei der Adresse
STUECK = 16 << 20
FAEDEN = 4
LUECKE = 1 << 20                    # kleinere Lücken zwischen gebrauchten Tensoren werden mitgelesen
KOPF_MAX = 100 << 20

_TYPEN = {"BF16": "bfloat16", "F16": "float16", "F32": "float32", "F64": "float64", "U8": "uint8", "I8": "int8",
          "I16": "int16", "I32": "int32", "I64": "int64", "BOOL": "bool", "F8_E4M3": "float8_e4m3fn",
          "F8_E5M2": "float8_e5m2"}


class Gewichte(dict):
    """{Name: Tensor im RAM}; `ziel` ist die Karte, auf der sie rechnen werden."""
    ziel = None


def moeglich(device) -> bool:
    return os.name == "nt" and getattr(device, "type", str(device)) == "cuda"


def _kopf(pfad: Path) -> tuple[dict, int]:
    """(Einträge des Dateikopfs, Anfang der Daten)."""
    with open(pfad, "rb") as f:
        n = struct.unpack("<Q", f.read(8))[0]
        if not 2 <= n <= KOPF_MAX:
            raise ValueError("Dateikopf ungültig")
        kopf = json.loads(f.read(n))
    kopf.pop("__metadata__", None)
    return kopf, 8 + n


def plan(kopf: dict, anfang: int, groesse: int, prefix: str = "", skip: tuple = ()) -> tuple[list, list, int]:
    """([(Name, Typ, Form, Stelle im Block, Bytes)], [(Dateistelle, Stelle im Block, Bytes)], Blockgröße).
    Jeder Abschnitt beginnt in Datei und Block auf einer Seitengrenze."""
    import torch
    gebraucht = []
    for name, e in kopf.items():
        if not name.startswith(prefix) or name.startswith(skip):
            continue
        typ = getattr(torch, _TYPEN[e["dtype"]])
        von, bis = e["data_offsets"]
        laenge = math.prod(e["shape"]) * torch.empty(0, dtype=typ).element_size()
        if not 0 <= von <= bis or bis - von != laenge or anfang + bis > groesse:
            raise ValueError(f"{name}: Angaben im Dateikopf passen nicht zur Datei")
        gebraucht.append((anfang + von, anfang + bis, name[len(prefix):], typ, tuple(e["shape"])))
    gebraucht.sort(key=lambda g: g[:2])
    abschnitte: list[list[int]] = []                     # [Dateianfang, Dateiende] auf Seitengrenzen
    for von, bis, *_ in gebraucht:
        a, b = von // SEITE * SEITE, -(-bis // SEITE) * SEITE
        if abschnitte and a <= abschnitte[-1][1] + LUECKE:
            abschnitte[-1][1] = max(abschnitte[-1][1], b)
        else:
            abschnitte.append([a, b])
    lesen, stelle = [], 0
    for a, b in abschnitte:
        lesen.append((a, stelle, b - a))
        stelle += b - a
    tensoren, i = [], 0
    for von, bis, name, typ, form in gebraucht:
        while von >= lesen[i][0] + lesen[i][2] and i + 1 < len(lesen):
            i += 1
        tensoren.append((name, typ, form, lesen[i][1] + von - lesen[i][0], bis - von))
    return tensoren, lesen, stelle


def _lesen(pfad: Path, adresse: int, abschnitte: list, groesse: int) -> None:
    """Die Abschnitte der Datei an `adresse` (Seitengrenze) lesen, am Dateipuffer von Windows vorbei."""
    from ctypes import wintypes as w
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = w.HANDLE
    k32.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, w.HANDLE]
    k32.ReadFile.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]
    k32.SetFilePointerEx.argtypes = [w.HANDLE, ctypes.c_longlong, ctypes.c_void_p, w.DWORD]
    k32.CloseHandle.argtypes = [w.HANDLE]
    auftraege = iter([(d + o, b + o, min(STUECK, n - o)) for d, b, n in abschnitte for o in range(0, n, STUECK)])
    sperre, fehler = threading.Lock(), []

    def lauf() -> None:
        # GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING, FILE_FLAG_NO_BUFFERING
        h = k32.CreateFileW(str(pfad), 0x80000000, 1, None, 3, 0x20000000, None)
        if h is None or h == ctypes.c_void_p(-1).value:
            fehler.append(f"öffnen: Windows-Fehler {ctypes.get_last_error()}")
            return
        gelesen = w.DWORD()
        try:
            while not fehler:
                with sperre:
                    auftrag = next(auftraege, None)
                if auftrag is None:
                    return
                datei, block, n = auftrag
                if (not k32.SetFilePointerEx(h, datei, None, 0)
                        or not k32.ReadFile(h, adresse + block, n, ctypes.byref(gelesen), None)
                        or gelesen.value < min(n, groesse - datei)):
                    fehler.append(f"lesen bei {datei}: Windows-Fehler {ctypes.get_last_error()}")
        finally:
            k32.CloseHandle(h)

    faeden = [threading.Thread(target=lauf, daemon=True) for _ in range(FAEDEN)]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join()
    if fehler:
        raise OSError(fehler[0])


def laden(pfad: Path, device, prefix: str = "", skip: tuple = ()) -> Gewichte:
    """Tensoren mit `prefix` (Namen danach ohne ihn) im festgenagelten RAM. Der Block lebt, solange ein Tensor lebt."""
    from ggufengine import hostmem
    groesse = os.path.getsize(pfad)
    kopf, anfang = _kopf(pfad)
    tensoren, abschnitte, bytes_ = plan(kopf, anfang, groesse, prefix, skip)
    if not tensoren:
        raise ValueError("keine passenden Tensoren")
    block = hostmem.empty(bytes_ + SEITE, device)
    rand = -block.data_ptr() % SEITE
    _lesen(pfad, block.data_ptr() + rand, abschnitte, groesse)
    raus = Gewichte()
    raus.ziel = device
    for name, typ, form, stelle, n in tensoren:
        t = block[rand + stelle:rand + stelle + n]
        if t.data_ptr() % 8:                             # krumme Stelle in der Datei: eigene, ausgerichtete Kopie
            t = t.clone()
        raus[name] = t.view(typ).view(form)
    return raus
