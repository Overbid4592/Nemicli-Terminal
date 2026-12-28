"""
neutrino.py - Neutrino-2 (Fermion Research) als lokales Chat-Modell.

Die Gewichte sind kein GGUF: Sie laufen nur mit dem Programm `fermion-research` des Herstellers. Es liegt in einem
eigenen venv und rechnet in einem eigenen Prozess; NemiCLI spricht mit ihm über seine OpenAI-kompatible
Schnittstelle, nur auf 127.0.0.1, mit zufälligem Port und Schlüssel.

Ablage:  KI-Modelle/KI-Chat/Chatmodell/Neutrino-2/   neutrino-2-server.weights und venv/ mit fermion-research
         Config `neutrino_ordner`: ein anderer Ordner mit demselben Aufbau
Config:  neutrino_kontext  Kontext in Token (Vorgabe und Höchstwert 131072)

Grafikkarte: Der Server startet mit der ersten Frage. Vor jedem Bild endet er (bild_beginnt; für Bilder anderer
Prozesse sieht der Wächter nach) und startet mit der nächsten Frage neu. Startet er bei knappem Grafikspeicher, legt
er Teile des Modells dauerhaft in den Arbeitsspeicher und wird sehr langsam – darum startet er nur mit genug Platz
und nie neben einem Bild.
"""
from __future__ import annotations

import os
import re
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

ANBIETER = "neutrino"
MODELL = "neutrino-2"
REF = f"{ANBIETER}:{MODELL}"
GEWICHTE = "neutrino-2-server.weights"
KONTEXT = KONTEXT_MAX = 131072
KV = "compact"                 # 4-Bit-Gesprächsspeicher: weniger Grafikspeicher und schneller als BF16
PLATZ_MB = 10 * 1024           # so viel Grafikspeicher muss vor dem Start frei sein
START_WARTEN_S = 180
BILD_WARTEN_S = 600
LEERLAUF_S = 900               # so lange unbenutzt: Grafikspeicher freigeben
WAECHTER_S = 0.5
AUSGELAGERT = "stay in system memory"
_GEHEIM = re.compile(r"KEY|TOKEN|SECRET|PASSW|CREDENTIAL", re.IGNORECASE)

_sperre = threading.RLock()
_proc: subprocess.Popen | None = None
_port = 0
_schluessel = ""
_zuletzt = 0.0


def _config() -> dict:
    try:
        import config
        return config.load()
    except Exception:
        return {}


def ordner() -> Path:
    if (eigen := str(_config().get("neutrino_ordner") or "").strip()):
        return Path(os.path.expandvars(eigen)).expanduser()
    import modellorte
    return modellorte.ordner("chat") / "Neutrino-2"


def python() -> Path:
    v = ordner() / "venv"
    return v / "Scripts" / "python.exe" if os.name == "nt" else v / "bin" / "python"


def vorhanden() -> bool:
    try:
        return (ordner() / GEWICHTE).is_file() and python().is_file()
    except OSError:
        return False


def kontext() -> int:
    try:
        return max(8192, min(KONTEXT_MAX, int(_config().get("neutrino_kontext") or KONTEXT)))
    except (TypeError, ValueError):
        return KONTEXT


def basis() -> str:
    return f"http://127.0.0.1:{_port}/v1"


def schluessel() -> str:
    return _schluessel


def laeuft() -> bool:
    return _proc is not None and _proc.poll() is None


def _melden(text: str) -> None:
    try:
        import debugbericht
        debugbericht.ereignis(text)
    except Exception:
        pass


def _frei_mb() -> int | None:
    try:
        import cockpit
        g = cockpit.gpu(0.0)
        return (int(g["gesamt"]) - int(g["belegt"])) // 2 ** 20 if g and g.get("gesamt") else None
    except Exception:
        return None


def _wird_gemalt() -> bool:
    """Braucht gerade ein Bild oder der Bildbeschreiber die Grafikkarte?"""
    import malsperre
    lokal = sys.modules.get("gguflokal")
    return malsperre.malt_gerade() or bool(lokal is not None and lokal._bild_tiefe)


def _umgebung() -> dict[str, str]:
    """Umgebung für das fremde Programm: ohne Schlüssel und Token, ohne eigene Downloads."""
    env = {k: v for k, v in os.environ.items() if not _GEHEIM.search(k) and not k.upper().startswith("FERMION_")}
    env.update(FERMION_MODEL_DIR=str(ordner()), FERMION_NO_UPDATE_CHECK="1", HF_HUB_OFFLINE="1", PYTHONUTF8="1")
    return env


def _befehl() -> list[str]:
    return [str(python()), "-m", "fermion.cli", "serve", MODELL, "--host", "127.0.0.1", "--port", str(_port),
            "--ctx", str(kontext()), "--kv", KV, "--parallel", "1", "--api-key", _schluessel]


def _log() -> Path:
    import llamareserve
    p = llamareserve._ordner().parent / "neutrino" / f"server_{os.getpid()}.log"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _log_lesen() -> str:
    try:
        return _log().read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _auf_bild_warten(abbruch) -> None:
    ende = time.monotonic() + BILD_WARTEN_S
    while _wird_gemalt():
        if abbruch is not None and abbruch.is_set():
            raise RuntimeError("Start abgebrochen")
        if time.monotonic() > ende:
            raise RuntimeError("Neutrino-2 wartet auf die Grafikkarte: Es wird noch gemalt – danach noch einmal fragen.")
        time.sleep(0.25)


def _platz_pruefen() -> None:
    frei = _frei_mb()
    if frei is not None and frei < PLATZ_MB:
        raise RuntimeError(f"Neutrino-2 braucht {PLATZ_MB / 1024:.0f} GB freien Grafikspeicher, frei sind "
                           f"{frei / 1024:.1f} GB. Andere Programme mit Grafikspeicher schließen und noch einmal fragen.")


def bereit(abbruch: threading.Event | None = None) -> None:
    """Startet den Server, falls er nicht läuft, und wartet, bis er antwortet. Blockiert – nicht in der
    Ereignisschleife aufrufen."""
    global _zuletzt
    while True:
        _auf_bild_warten(abbruch)
        with _sperre:
            if _wird_gemalt():                      # ein Bild kam zwischen Warten und Sperre
                continue
            if not laeuft():
                _starten(abbruch)
            _zuletzt = time.monotonic()
            return


def _starten(abbruch) -> None:
    global _proc, _port, _schluessel
    import httpx
    import llamareserve
    if not vorhanden():
        raise RuntimeError(f"Neutrino-2 fehlt: {GEWICHTE} und venv/ mit fermion-research gehören nach {ordner()}.")
    _platz_pruefen()
    _port, _schluessel = llamareserve._freier_port(), secrets.token_urlsafe(32)
    t0 = time.monotonic()
    with open(_log(), "wb") as aus:
        _proc = subprocess.Popen(_befehl(), cwd=str(ordner()), env=_umgebung(), stdin=subprocess.DEVNULL, stdout=aus,
                                 stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    llamareserve._job().aufnehmen(_proc)            # endet NemiCLI, endet auch der Server
    try:
        with httpx.Client(timeout=3.0, trust_env=False) as c:
            while True:
                if not laeuft():
                    raise RuntimeError(f"Neutrino-2 ist nicht gestartet: {_log_lesen()[-600:].strip()}")
                if abbruch is not None and abbruch.is_set():
                    raise RuntimeError("Start abgebrochen")
                if _wird_gemalt():
                    raise RuntimeError("Während Neutrino-2 startete, begann ein Bild – danach noch einmal fragen.")
                if time.monotonic() - t0 > START_WARTEN_S:
                    raise RuntimeError(f"Neutrino-2 antwortet nach {START_WARTEN_S} s nicht.")
                try:
                    if c.get(f"http://127.0.0.1:{_port}/health").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.25)
    except BaseException:
        stoppen("Start gescheitert")
        raise
    knapp = AUSGELAGERT in _log_lesen()
    _melden(f"Neutrino-2 bereit nach {time.monotonic() - t0:.1f} s"
            + (" – Teile des Modells liegen im Arbeitsspeicher, es wird langsam" if knapp else ""))
    threading.Thread(target=_wachen, args=(_proc,), daemon=True, name="neutrino-waechter").start()


def _wachen(proc: subprocess.Popen) -> None:
    """Gibt die Grafikkarte frei, wenn ein anderer Prozess malt oder der Server lange unbenutzt ist."""
    while proc is _proc and proc.poll() is None:
        time.sleep(WAECHTER_S)
        try:
            grund = ("Bild" if _wird_gemalt() else
                     "Leerlauf" if time.monotonic() - _zuletzt > LEERLAUF_S else "")
        except Exception:
            continue
        if grund:
            with _sperre:
                if proc is _proc:
                    stoppen(grund)
            return


def _beenden(proc: subprocess.Popen) -> None:
    """Beendet den Server samt Unterprozess (python.exe eines venv startet das eigentliche Python) und wartet, bis
    beide weg sind – erst dann ist der Grafikspeicher frei."""
    import llamareserve
    try:
        import psutil
        kinder = psutil.Process(proc.pid).children(recursive=True)
    except Exception:
        kinder = []
    llamareserve._proc_beenden(proc)
    for k in kinder:
        try:
            k.kill()                                # psutil prüft die Startzeit: nie eine neu vergebene PID
        except Exception:
            pass
    if kinder:
        psutil.wait_procs(kinder, timeout=10)


def benutzt() -> None:
    global _zuletzt
    _zuletzt = time.monotonic()


def bild_beginnt() -> None:
    """Vor GPU-Arbeit in diesem Prozess: Der Grafikspeicher ist danach frei."""
    if _proc is not None:
        stoppen("Bild")


def stoppen(grund: str = "") -> None:
    global _proc
    with _sperre:
        proc, _proc = _proc, None
        if proc is None:
            return
        _beenden(proc)
        _melden(f"Neutrino-2 beendet{' (' + grund + ')' if grund else ''}")
