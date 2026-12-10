"""cockpit.py – Live-Werte fürs Cockpit-Fenster (F3) und kleine Kurven für Antworten und Songs.

Grafikkarte über NVML (nvml.dll vom NVIDIA-Treiber, ctypes, keine Zusatzpakete), Tempo aus den Antworten,
Kontext aus dem Sitzungsstand, Hintergrund-Aufgaben, gelbe Todo-Liste und Wache. Ohne NVIDIA-Karte fehlt
nur der GPU-Teil. Angezeigt wird alles in einem eigenen Fenster (ui/cockpit_fenster.py, Prozess an der Sitzung
über gui_bruecke) – das Terminal behält seine volle Breite.
"""
from __future__ import annotations

import asyncio
import ctypes
import os
import re
import sys
import time
from collections import deque
from pathlib import Path

FUNKEN = "▁▂▃▄▅▆▇█"
TEMPO: deque = deque(maxlen=40)          # tok/s der letzten Antworten
LIVE = {"tps": None, "bis": 0.0}         # Tempo der gerade strömenden Antwort

_NVML = {"dll": None, "griff": None, "fehler": False, "stand": None, "zeit": 0.0}


def tempo_merken(tps: float | None) -> None:
    if tps and tps > 0:
        TEMPO.append(float(tps))


def tempo_live(tokens: int, sekunden: float) -> None:
    """Während eine Antwort strömt (ab 1 s und 8 Token, sonst schwankt es zu sehr)."""
    if sekunden >= 1.0 and tokens >= 8:
        LIVE["tps"], LIVE["bis"] = tokens / sekunden, time.monotonic() + 2.0


def funke(werte, breite: int) -> str:
    """Werte als Kurve aus Blockzeichen, auf `breite` Zeichen zusammengefasst (Höchstwert je Spalte)."""
    werte = [max(0.0, float(w)) for w in werte]
    if not werte or breite <= 0:
        return ""
    if len(werte) > breite:
        schritt = len(werte) / breite
        werte = [max(werte[int(i * schritt):max(int(i * schritt) + 1, int((i + 1) * schritt))])
                 for i in range(breite)]
    oben = max(werte) or 1.0
    return "".join(FUNKEN[min(len(FUNKEN) - 1, int(w / oben * (len(FUNKEN) - 1) + 0.5))] for w in werte)


def wellenform(pfad, breite: int = 48) -> str:
    """Lautstärke eines WAV über die Zeit als Kurve (RMS je Spalte); leer, wenn die Datei nicht lesbar ist."""
    import wave

    import numpy as np
    try:
        with wave.open(str(pfad), "rb") as w:
            if w.getsampwidth() != 2:
                return ""
            n, kanaele = w.getnframes(), w.getnchannels()
            daten = np.frombuffer(w.readframes(n), "<i2").astype(np.float32)
    except Exception:
        return ""
    if not daten.size:
        return ""
    daten = daten[: daten.size - daten.size % kanaele].reshape(-1, kanaele).mean(1)
    stuecke = np.array_split(daten, breite)
    return funke([float(np.sqrt((s ** 2).mean())) if s.size else 0.0 for s in stuecke], breite)


def _nvml():
    if _NVML["fehler"]:
        return None
    if _NVML["griff"] is not None:
        return _NVML["dll"], _NVML["griff"]
    try:
        dll = ctypes.WinDLL("nvml.dll")
        if dll.nvmlInit_v2() != 0:
            raise OSError("nvmlInit")
        griff = ctypes.c_void_p()
        if dll.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(griff)) != 0:
            raise OSError("Handle")
        _NVML["dll"], _NVML["griff"] = dll, griff
        return dll, griff
    except Exception:
        _NVML["fehler"] = True
        return None


class _Speicher(ctypes.Structure):
    _fields_ = [("total", ctypes.c_ulonglong), ("free", ctypes.c_ulonglong), ("used", ctypes.c_ulonglong)]


class _Auslastung(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


def gpu(alter_s: float = 1.0) -> dict | None:
    """{"name", "last" %, "belegt", "gesamt" (Bytes), "temp" °C} der ersten NVIDIA-Karte, höchstens alle `alter_s`
    neu gelesen; None ohne NVML."""
    jetzt = time.monotonic()
    if _NVML["stand"] is not None and jetzt - _NVML["zeit"] < alter_s:
        return _NVML["stand"]
    nv = _nvml()
    if nv is None:
        return None
    dll, griff = nv
    try:
        sp, last, temp = _Speicher(), _Auslastung(), ctypes.c_uint()
        name = ctypes.create_string_buffer(96)
        dll.nvmlDeviceGetMemoryInfo(griff, ctypes.byref(sp))
        dll.nvmlDeviceGetUtilizationRates(griff, ctypes.byref(last))
        dll.nvmlDeviceGetTemperature(griff, 0, ctypes.byref(temp))
        dll.nvmlDeviceGetName(griff, name, 96)
        stand = {"name": name.value.decode("utf-8", "replace").replace("NVIDIA GeForce ", ""),
                 "last": int(last.gpu), "belegt": int(sp.used), "gesamt": int(sp.total), "temp": int(temp.value)}
    except Exception:
        return None
    _NVML["stand"], _NVML["zeit"] = stand, jetzt
    return stand


def daten(stand: dict) -> dict:
    """Werte fürs Fenster (nur JSON-Typen). stand: Sitzungsstand (model, ctx, ctx_max) und optional
    "plan" (plan.daten()), "aufgaben" (hintergrund.laufend()), "fortschritt", "wache"."""
    live = LIVE["tps"] if time.monotonic() < LIVE["bis"] else None
    fortschritt = str(stand.get("fortschritt") or "")
    m = re.search(r"(\d+)\s*/\s*(\d+)", fortschritt)
    anteil = (min(1.0, int(m.group(1)) / int(m.group(2))) if m and int(m.group(2)) > 0 else None)
    plan = stand.get("plan") or {}
    punkte = [{"zeichen": p.get("zeichen") or {"erledigt": "✓", "gestrichen": "–"}.get(p.get("status"), "○"),
               "text": str(p.get("text") or ""), "fertig": p.get("status") in ("erledigt", "gestrichen")}
              for p in (plan.get("punkte") or [])]
    return {
        "gpu": gpu(),
        "tempo": {"jetzt": live, "zuletzt": TEMPO[-1] if TEMPO else None,
                  "mittel": sum(TEMPO) / len(TEMPO) if TEMPO else None, "verlauf": list(TEMPO)},
        "kontext": {"voll": int(stand.get("ctx") or 0), "gesamt": int(stand.get("ctx_max") or 0),
                    "modell": str(stand.get("model") or "")},
        "aufgaben": [{"nr": e.get("nr"), "titel": str(e.get("titel") or e.get("tool") or "")}
                     for e in (stand.get("aufgaben") or [])[-4:]],
        "fortschritt": fortschritt, "anteil": anteil,
        "todo": {"erledigt": sum(p["fertig"] for p in punkte), "punkte": punkte[:8], "gesamt": len(punkte),
                 "ziel": str(plan.get("ziel") or "")},
        "wache": str(stand.get("wache") or ""),
    }


# ----------------------------------------------------------------------------- Fenster (Sitzungsseite)

LAGE = "cockpit_lage"                    # Config: [x, y, breite, höhe] des Fensters
OBEN = "cockpit_oben"                    # Config: immer im Vordergrund (Vorgabe an)
NEUSTART_S = 5.0                         # so lange nach einem Start kein zweiter (Fenster startet noch)
_fenster = {"bruecke": None, "gestartet": 0.0, "aktion": None}


def offen() -> bool:
    b = _fenster["bruecke"]
    return b is not None and b.verbunden()


def umschalten(aktion=None) -> str:
    """F3: Fenster öffnen oder schließen – "auf", "zu" oder "startet" (gerade erst gestartet).
    `aktion(name)` bekommt Klicks aus dem Fenster (z. B. "wache")."""
    if aktion is not None:
        _fenster["aktion"] = aktion
    if offen():
        _fenster["bruecke"].senden({"t": "schliessen"})
        return "zu"
    if time.monotonic() - _fenster["gestartet"] < NEUSTART_S:
        return "startet"
    if _fenster["bruecke"] is None:
        _fenster["bruecke"] = _neue_bruecke()
    _fenster["gestartet"] = time.monotonic()
    _starten(_fenster["bruecke"])
    return "auf"


def senden(stand: dict) -> None:
    """Aus dem Takt der Oberfläche (einmal je Sekunde): neue Werte, nur wenn das Fenster offen ist."""
    if offen():
        _fenster["bruecke"].senden({"t": "stand", **daten(stand)})


def _lage() -> dict:
    import config
    c = config.load()
    lage = c.get(LAGE)
    gueltig = isinstance(lage, list) and len(lage) == 4 and all(isinstance(v, int) for v in lage)
    return {"lage": lage if gueltig else None, "oben": bool(c.get(OBEN, True))}


def _laden(_a: dict) -> None:
    try:
        _fenster["bruecke"].senden({"t": "lage", **_lage()})
    except Exception:
        pass


def _lage_merken(a: dict) -> None:
    """Position, Größe und „immer im Vordergrund“ aus dem Fenster – nur ganze Zahlen in vernünftigen Grenzen."""
    try:
        import config
        werte = [int(a.get(k)) for k in ("x", "y", "breite", "hoehe")]
        if not (-20000 < werte[0] < 20000 and -20000 < werte[1] < 20000 and 200 <= werte[2] <= 4000
                and 200 <= werte[3] <= 4000):
            return
        config.update(**{LAGE: werte, OBEN: bool(a.get("oben", True))})
    except Exception:
        pass


def _klick(a: dict) -> None:
    ziel = str(a.get("ziel") or "")
    if ziel in ("wache",) and callable(_fenster["aktion"]):
        _fenster["aktion"](ziel)


def _neue_bruecke():
    import gui_bruecke
    loop = asyncio.get_event_loop()
    return gui_bruecke.GuiBruecke(loop, {
        "laden": lambda a: loop.call_soon_threadsafe(_laden, a),
        "lage": lambda a: loop.call_soon_threadsafe(_lage_merken, a),
        "klick": lambda a: loop.call_soon_threadsafe(_klick, a),
    })


def fenster_befehl() -> list[str]:
    import paths
    if getattr(sys, "frozen", False):
        return [str(paths.exe_ohne_fenster()), "--cockpit"]
    py = Path(sys.executable)
    fensterlos = py.with_name("pythonw.exe")
    return [str(fensterlos if fensterlos.is_file() else py), str(Path(paths.INSTALL) / "main.py"), "--cockpit"]


def _starten(bruecke) -> None:
    import subprocess

    import config
    env = config.umgebung_ohne_geheimnisse(NEMICLI_GUI_PIPE=bruecke.adresse,
                                           NEMICLI_GUI_KEY=bruecke.schluessel.hex())
    subprocess.Popen(fenster_befehl(), env=env, cwd=os.getcwd())
