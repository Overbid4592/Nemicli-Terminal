"""
gehoer.py – Zuhören: Mikrofon aufnehmen und auf diesem PC in Text umwandeln (Whisper).

Modell: ein Ordner unter `KI-Modelle/KI-Stimme/Hoermodell/` mit einem Whisper-Modell im Format von
transformers (config.json mit model_type "whisper", safetensors, Tokenizer). Geladen wird erst beim ersten
Zuhören, nur aus dem Ordner, nie aus dem Netz; nach FREIGABE_S ohne Nutzung und beim Bildermalen wird der
Speicher frei. Ist auf der Grafikkarte kein Platz oder rechnet sie gerade, läuft es auf dem Prozessor.

Die Aufnahme (winmm, 16 kHz mono) bleibt im Arbeitsspeicher, es entsteht keine Datei. Das Mikrofon ist nur
zwischen Aufnahme.start() und Aufnahme.ende() offen. Ein Gespräch (/voice call) schließt es, während die
Persönlichkeit nachdenkt und spricht – so hört sie sich nicht selbst.

Config: `hoeren_sprache` – Sprachkürzel (Vorgabe "de") oder "auto" (Whisper erkennt die Sprache selbst).
"""
from __future__ import annotations

import ctypes
import json
import sys
import threading
import time
from collections import deque
from pathlib import Path
from typing import Optional

try:
    import debugbericht as _DBG
except Exception:                                    # Selbsttest ohne core/ im Pfad
    class _DBG:                                      # type: ignore[no-redef]
        @staticmethod
        def ereignis(*a, **k): pass

RATE = 16000                       # Whisper rechnet mit 16 kHz mono
STUMM_MAX_S = 600                  # so lange ohne ein Wort: das Gespräch endet von selbst, das Mikrofon geht zu
MIN_S = 0.35                       # kürzer: versehentlich getippt
FENSTER_S = 30                     # Whisper-Fenster; längere Aufnahmen brauchen Zeitmarken
STILLE = 0.004                     # Pegel (0…1) des lautesten Stücks, darunter war nichts zu hören
FREIGABE_S = 120
VRAM_FREI = 3 * (1 << 30)          # so viel muss frei sein, damit das Modell auf die Grafikkarte darf

_lock = threading.RLock()
_modell = None                     # (Modell, Prozessor, Gerät)
_zuletzt = 0.0


# ---------------------------------------------------------------------------
# Aufnahme
# ---------------------------------------------------------------------------

class _WAVEFORMATEX(ctypes.Structure):
    _pack_ = 1
    _layout_ = "ms"
    _fields_ = [("wFormatTag", ctypes.c_ushort), ("nChannels", ctypes.c_ushort), ("nSamplesPerSec", ctypes.c_uint32),
                ("nAvgBytesPerSec", ctypes.c_uint32), ("nBlockAlign", ctypes.c_ushort),
                ("wBitsPerSample", ctypes.c_ushort), ("cbSize", ctypes.c_ushort)]


class _WAVEHDR(ctypes.Structure):
    _fields_ = [("lpData", ctypes.c_void_p), ("dwBufferLength", ctypes.c_uint32), ("dwBytesRecorded", ctypes.c_uint32),
                ("dwUser", ctypes.c_size_t), ("dwFlags", ctypes.c_uint32), ("dwLoops", ctypes.c_uint32),
                ("lpNext", ctypes.c_void_p), ("reserved", ctypes.c_size_t)]


_WAVE_MAPPER = 0xFFFFFFFF
_FERTIG = 1                        # WHDR_DONE
_PUFFER, _STUECK = 8, RATE * 2 // 10     # 8 Puffer zu 0,1 s (16 Bit)


def _winmm():
    if not sys.platform.startswith("win"):
        raise RuntimeError("Die Aufnahme gibt es nur unter Windows.")
    w = ctypes.WinDLL("winmm")
    griff, kopf, gross = ctypes.c_void_p, ctypes.POINTER(_WAVEHDR), ctypes.c_uint
    w.waveInOpen.argtypes = [ctypes.POINTER(griff), ctypes.c_uint, ctypes.POINTER(_WAVEFORMATEX),
                             ctypes.c_size_t, ctypes.c_size_t, ctypes.c_uint32]
    for name in ("waveInPrepareHeader", "waveInUnprepareHeader", "waveInAddBuffer"):
        getattr(w, name).argtypes = [griff, kopf, gross]
    for name in ("waveInStart", "waveInReset", "waveInClose"):
        getattr(w, name).argtypes = [griff]
    return w


class Aufnahme:
    """Eine Aufnahme vom Standard-Mikrofon. start() öffnet es, ende() schließt es und liefert 16-Bit-PCM."""

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._bereit = threading.Event()
        self._pcm = bytearray()
        self._fehler = ""
        self._faden: Optional[threading.Thread] = None

    def start(self) -> None:
        self._faden = threading.Thread(target=self._aufnehmen, daemon=True, name="gehoer-aufnahme")
        self._faden.start()
        self._bereit.wait(5)
        if self._fehler:
            raise RuntimeError(self._fehler)

    def ende(self) -> bytes:
        self._stop.set()
        if self._faden is not None:
            self._faden.join(5)
        if self._fehler:
            raise RuntimeError(self._fehler)
        return bytes(self._pcm)

    def nehmen(self) -> bytes:
        """Was seit dem letzten Aufruf dazukam."""
        if self._fehler:
            raise RuntimeError(self._fehler)
        n = len(self._pcm)
        neu = bytes(self._pcm[:n])
        del self._pcm[:n]
        return neu

    def _aufnehmen(self) -> None:
        try:
            self._schleife(_winmm())
        except Exception as exc:
            self._fehler = str(exc) or type(exc).__name__
        finally:
            self._bereit.set()

    def _schleife(self, w) -> None:
        griff = ctypes.c_void_p()
        art = _WAVEFORMATEX(1, 1, RATE, RATE * 2, 2, 16, 0)
        if (code := w.waveInOpen(ctypes.byref(griff), _WAVE_MAPPER, ctypes.byref(art), 0, 0, 0)):
            raise RuntimeError(f"Kein Mikrofon erreichbar (Code {code}). Ist eins angeschlossen und in den "
                               "Windows-Einstellungen unter Datenschutz → Mikrofon für Desktop-Apps erlaubt?")
        gross = ctypes.sizeof(_WAVEHDR)
        speicher = [ctypes.create_string_buffer(_STUECK) for _ in range(_PUFFER)]
        koepfe = [_WAVEHDR(ctypes.addressof(s), _STUECK) for s in speicher]
        try:
            for k in koepfe:
                if w.waveInPrepareHeader(griff, ctypes.byref(k), gross) or w.waveInAddBuffer(griff, ctypes.byref(k), gross):
                    raise RuntimeError("Das Mikrofon nimmt keine Puffer an.")
            if (code := w.waveInStart(griff)):
                raise RuntimeError(f"Das Mikrofon startet nicht (Code {code}).")
            self._bereit.set()
            i = 0
            while not self._stop.is_set():
                if not koepfe[i].dwFlags & _FERTIG:
                    time.sleep(0.01)
                    continue
                self._nehmen(speicher[i], koepfe[i])
                if w.waveInAddBuffer(griff, ctypes.byref(koepfe[i]), gross):
                    raise RuntimeError("Das Mikrofon ist weg.")
                i = (i + 1) % _PUFFER
            w.waveInReset(griff)                         # gibt auch den angefangenen Puffer zurück
            for n in range(_PUFFER):
                j = (i + n) % _PUFFER
                self._nehmen(speicher[j], koepfe[j])
        finally:
            w.waveInReset(griff)
            for k in koepfe:
                w.waveInUnprepareHeader(griff, ctypes.byref(k), gross)
            w.waveInClose(griff)

    def _nehmen(self, speicher, kopf) -> None:
        self._pcm += speicher.raw[:kopf.dwBytesRecorded]
        kopf.dwBytesRecorded = 0


class Horcher:
    """Findet in laufenden 0,1-s-Stücken einen gesprochenen Satz: Anfang nach zwei lauten Stücken, Ende nach PAUSE
    leisen. Die Schwelle richtet sich nach dem Grundrauschen und steht fest, solange gesprochen wird."""

    PAUSE = 10                     # Stücke Stille, die einen Satz beenden
    VORLAUF = 5                    # Stücke vor dem Anfang, damit die erste Silbe nicht fehlt
    MAX_STUECKE = 600              # längster Satz (60 s)

    def __init__(self) -> None:
        self._rest = b""
        self._pegel: deque = deque(maxlen=50)
        self._vor: deque = deque(maxlen=self.VORLAUF)
        self._satz: list[bytes] = []
        self._laut = self._leise = 0
        self._schwelle = 0.0

    @property
    def spricht(self) -> bool:
        return bool(self._satz)

    def hoeren(self, pcm: bytes) -> Optional[bytes]:
        """Neue Aufnahme-Daten; liefert den Satz, sobald er zu Ende ist."""
        import numpy as np
        self._rest += pcm
        while len(self._rest) >= _STUECK:
            stueck, self._rest = self._rest[:_STUECK], self._rest[_STUECK:]
            ton = np.frombuffer(stueck, dtype="<i2").astype(np.float32) / 32768.0
            if (satz := self._stueck(stueck, float(np.sqrt(np.mean(ton * ton))))) is not None:
                return satz
        return None

    def _stueck(self, stueck: bytes, pegel: float) -> Optional[bytes]:
        if not self._satz:
            self._vor.append(stueck)
            ruhe = sorted(self._pegel)[len(self._pegel) // 5] if self._pegel else 0.0
            self._schwelle = min(0.05, max(2 * STILLE, 3 * ruhe))
            self._pegel.append(pegel)
            self._laut = self._laut + 1 if pegel > self._schwelle else 0
            if self._laut >= 2:
                self._satz, self._leise = list(self._vor), 0
            return None
        self._satz.append(stueck)
        if pegel > self._schwelle * 0.7:
            self._leise = 0
            self._laut += 1
        else:
            self._leise += 1
        if self._leise < self.PAUSE and len(self._satz) < self.MAX_STUECKE:
            return None
        satz, laut = b"".join(self._satz), self._laut
        self._satz, self._laut = [], 0
        self._vor.clear()
        return satz if laut >= 3 else None               # ein Klopfen ist kein Satz


# ---------------------------------------------------------------------------
# Modell
# ---------------------------------------------------------------------------

def _wurzeln() -> list[Path]:
    import modellorte
    return modellorte.orte("hoeren")


def _ist_whisper(d: Path) -> bool:
    try:
        art = json.loads((d / "config.json").read_text(encoding="utf-8")).get("model_type")
    except Exception:
        return False
    return art == "whisper" and any(d.glob("*.safetensors"))


def finden() -> Optional[Path]:
    """Der erste Ordner mit einem Whisper-Modell – oder None."""
    for w in _wurzeln():
        if w.is_dir():
            for d in sorted(p for p in w.iterdir() if p.is_dir()):
                if _ist_whisper(d):
                    return d
    return None


def geladen() -> bool:
    return _modell is not None


def _auf_die_karte() -> bool:
    """Darf das Modell auf die Grafikkarte? Nicht neben eine laufende Rechnung und nur mit genug freiem Speicher."""
    try:
        import torch
        if not torch.cuda.is_available():
            return False
        if (z := sys.modules.get("gpuzustand")) is not None and z.kaputt():
            return False
        import hintergrund
        import malsperre
        if hintergrund.gpu_belegt() or malsperre.malt_gerade() or malsperre.fremd_will_malen():
            return False
        frei = torch.cuda.mem_get_info()[0] + max(0, torch.cuda.memory_reserved() - torch.cuda.memory_allocated())
        return frei >= VRAM_FREI
    except Exception:
        return False


def _holen(ordner: Path, geraet: str):
    import torch
    from transformers import WhisperForConditionalGeneration, WhisperProcessor
    from transformers.utils import logging as tf_log
    tf_log.set_verbosity_error()                         # Balken und Hinweise liefen sonst über die Oberfläche
    tf_log.disable_progress_bar()
    prozessor = WhisperProcessor.from_pretrained(str(ordner), local_files_only=True)
    modell = WhisperForConditionalGeneration.from_pretrained(
        str(ordner), local_files_only=True, use_safetensors=True,
        dtype=torch.float16 if geraet == "cuda" else torch.float32)
    return modell.to(geraet).eval(), prozessor, geraet


def laden():
    """Modell laden (einmal; danach aus dem Speicher)."""
    global _modell, _zuletzt
    with _lock:
        _zuletzt = time.time()
        if _modell is not None:
            return _modell
        ordner = finden()
        if ordner is None:
            raise RuntimeError("Zum Zuhören fehlt noch ein Hörmodell: /einrichten modelle → 🎤 Zuhören.")
        fehler = ""
        if _auf_die_karte():
            try:
                _modell = _holen(ordner, "cuda")
            except Exception as exc:
                fehler = str(exc) or type(exc).__name__
        if _modell is None:                              # außerhalb von except: der Traceback hielte Tensoren fest
            if fehler:
                _DBG.ereignis(f"Gehör: Grafikkarte ging nicht ({fehler[:200]}), nehme den Prozessor")
                _cache_leeren()
            _modell = _holen(ordner, "cpu")
        _DBG.ereignis(f"Gehör geladen ({_modell[2]})")
        _waechter_starten()
        return _modell


def vorladen() -> None:
    """Schon beim Sprechen laden, damit der Text nach dem Loslassen schneller da ist. Fehler meldet umwandeln()."""
    try:
        laden()
    except Exception:
        pass


def _cache_leeren() -> None:
    if (torch := sys.modules.get("torch")) is None:
        return
    if (z := sys.modules.get("gpuzustand")) is not None and z.kaputt():
        return
    try:
        import gc
        from ggufengine.models.common import GPU_SPERRE
        gc.collect()
        if torch.cuda.is_available():
            with GPU_SPERRE:
                torch.cuda.empty_cache()
    except Exception:
        pass


def freigeben() -> None:
    """Speicher frei machen; wartet auf eine laufende Umwandlung."""
    global _modell
    with _lock:
        if _modell is None:
            return
        if (z := sys.modules.get("gpuzustand")) is not None and z.kaputt():
            return
        _modell = None
        _cache_leeren()
        _DBG.ereignis("Gehör freigegeben")


def gpu_freigeben() -> bool:
    """Vor dem Bildermalen oder einem Chat-Modell: nur räumen, was auf der Grafikkarte liegt."""
    m = _modell
    if m is None or m[2] != "cuda":
        return False
    freigeben()
    return True


def _waechter_starten() -> None:
    if any(t.name == "gehoer-freigabe" and t.is_alive() for t in threading.enumerate()):
        return

    def warten():
        while _modell is not None:
            time.sleep(15)
            if _modell is not None and time.time() - _zuletzt > FREIGABE_S:
                freigeben()
    threading.Thread(target=warten, daemon=True, name="gehoer-freigabe").start()


# ---------------------------------------------------------------------------
# Gespräch
# ---------------------------------------------------------------------------

AUFLEGEN = frozenset({"auflegen", "leg auf", "leg bitte auf", "gespräch beenden", "tschüss", "tschüß"})
_ERFUNDEN = ("untertitel der amara", "untertitel im auftrag", "untertitelung des zdf", "untertitel von")


def will_auflegen(text: str) -> bool:
    """Nur der Satz allein legt auf, nicht das Wort mitten im Gespräch."""
    return text.strip(" .!?,…").lower() in AUFLEGEN


def gespraech(ende: threading.Event, frei, zeigen, abschicken) -> str:
    """Freihändig sprechen, bis `ende` gesetzt ist, der Nutzer auflegt oder STUMM_MAX_S niemand etwas sagt.

    frei() – darf gerade zugehört werden (nichts rechnet, spricht oder fragt)? Sonst ist das Mikrofon zu.
    zeigen(stand) – „hoert“, „spricht“, „schreibt“ oder „wartet“. abschicken(text) – ein fertiger Satz.
    Gibt den Grund des Endes zurück."""
    zuletzt = time.monotonic()
    while not ende.is_set():
        zeigen("wartet")
        ruhig = 0
        while ruhig < 5:                                 # 0,5 s am Stück frei: Nachhall und Übergaben abwarten
            if ende.wait(0.1):
                return "aufgelegt"
            ruhig = ruhig + 1 if frei() else 0
            if not ruhig:
                zuletzt = time.monotonic()
        aufnahme, horcher, satz = Aufnahme(), Horcher(), None
        aufnahme.start()
        try:
            zeigen("hoert")
            while satz is None and frei():
                if ende.wait(0.05):
                    return "aufgelegt"
                satz = horcher.hoeren(aufnahme.nehmen())
                zeigen("spricht" if horcher.spricht else "hoert")
                if horcher.spricht:
                    zuletzt = time.monotonic()
                elif time.monotonic() - zuletzt > STUMM_MAX_S:
                    return "lange nichts gehört"
        finally:
            aufnahme.ende()
        if satz is None:
            continue
        zeigen("schreibt")
        text = umwandeln(satz).lstrip("/ ")              # Gesprochenes ist nie ein Befehl
        if not text or text.lower().startswith(_ERFUNDEN):
            continue
        if will_auflegen(text):
            return "aufgelegt"
        if not ende.is_set() and frei():
            abschicken(text)
    return "aufgelegt"


# ---------------------------------------------------------------------------
# Umwandeln
# ---------------------------------------------------------------------------

def _sprache() -> Optional[str]:
    try:
        import config
        s = str(config.load().get("hoeren_sprache") or "de").strip().lower()
    except Exception:
        s = "de"
    return None if s == "auto" else s


def umwandeln(pcm: bytes) -> str:
    """16-Bit-PCM (16 kHz mono) → Text. Leer, wenn die Aufnahme zu kurz oder still war."""
    global _zuletzt
    import numpy as np
    ton = np.frombuffer(pcm[:len(pcm) // 2 * 2], dtype="<i2").astype(np.float32) / 32768.0
    if len(ton) < RATE * MIN_S:
        return ""
    stuecke = np.array_split(ton, max(1, len(ton) // (RATE // 10)))
    if max(float(np.sqrt(np.mean(s * s))) for s in stuecke) < STILLE:
        return ""                                        # auf Stille erfindet Whisper Sätze
    import torch
    from ggufengine.models.common import GPU_SPERRE
    with _lock:
        modell, prozessor, geraet = laden()
        lang = len(ton) > RATE * FENSTER_S
        mehr = {"truncation": False, "padding": "longest"} if lang else {}
        ein = prozessor(ton, sampling_rate=RATE, return_tensors="pt", return_attention_mask=True, **mehr)
        args = {"task": "transcribe", "attention_mask": ein["attention_mask"].to(geraet)}
        if (sprache := _sprache()):
            args["language"] = sprache
        if lang:
            args["return_timestamps"] = True
        merkmale = ein["input_features"].to(geraet, modell.dtype)
        with torch.inference_mode():
            if geraet == "cuda":
                with GPU_SPERRE:
                    raus = modell.generate(merkmale, **args)
            else:
                raus = modell.generate(merkmale, **args)
        text = prozessor.batch_decode(raus, skip_special_tokens=True)[0]
        _zuletzt = time.time()
    return " ".join(text.split())
