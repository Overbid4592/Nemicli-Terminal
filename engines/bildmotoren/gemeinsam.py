"""
gemeinsam.py - Was alle Bild-Motoren teilen: Gerät und Rechengenauigkeit, Speicherplan,
Blöcke nachschieben, Flow-Sampler, Arbeitsspeicher-Ablage und Entladen nach Ruhe.

Speicherplan: Alle Gewichte liegen fest im Arbeitsspeicher. Passt das Netz ganz in den freien
Grafikspeicher, kommt es für das Bild ganz hinüber. Sonst bleiben so viele Blöcke auf der Karte,
wie Platz ist, und die übrigen werden je Schritt nachgeschoben – der nächste Block wandert schon,
während der aktuelle rechnet. Ohne CUDA rechnet alles auf der CPU in float32.
"""

from __future__ import annotations

import math
import sys
import threading
import time

try:
    import debugbericht as _DBG
except Exception:                                    # Tests ohne core/ im Pfad
    class _DBG:                                      # type: ignore[no-redef]
        @staticmethod
        def ereignis(*a, **k): pass

from .gewichte import groesse, zu

# Grafikspeicher, der neben den Gewichten frei bleiben muss (Aktivierungen, Attention, VAE)
RESERVE_GB = 2.5


# ===========================================================================
#  Gerät
# ===========================================================================

def geraet():
    """(device, dtype): CUDA mit bf16 ab Ampere, fp16 auf älteren Karten; sonst CPU mit float32."""
    import torch
    if torch.cuda.is_available():
        d = torch.device("cuda")
        return d, (torch.bfloat16 if torch.cuda.get_device_capability(d) >= (8, 0) else torch.float16)
    return torch.device("cpu"), torch.float32


def frei_bytes(device) -> int:
    """Freier Grafikspeicher in Bytes (CPU: unbegrenzt)."""
    import torch
    if torch.device(device).type != "cuda":
        return 1 << 62
    frei, _ = torch.cuda.mem_get_info(device)
    return int(frei)


def aufraeumen() -> None:
    import gc
    import torch
    gc.collect()
    if torch.cuda.is_available():
        try:
            import krea
            sperre = krea.gpu_sperre()
        except Exception:
            import contextlib
            sperre = contextlib.nullcontext()
        with sperre:
            torch.cuda.synchronize()
            torch.cuda.empty_cache()


# ===========================================================================
#  Blöcke: ganz auf der Karte oder nachgeschoben
# ===========================================================================

def _tensoren(obj):
    import torch
    from .gewichte import Lin
    if isinstance(obj, Lin):
        yield from obj.tensoren()
    elif isinstance(obj, torch.Tensor):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _tensoren(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _tensoren(v)


class Bloecke:
    """Die Blöcke eines Netzes für einen Durchlauf über die Karte.

    `bleiben` Blöcke liegen dauerhaft auf der Karte, die übrigen werden beim Durchlaufen
    auf einem Nebenstrom einen Block voraus kopiert und danach verworfen."""

    def __init__(self, ram: list, device, platz: int | None = None):
        import torch
        self.ram, self.device = ram, torch.device(device)
        n = len(ram)
        if self.device.type != "cuda":
            self.bleiben, self.dauer = n, list(ram)
            return
        je = [groesse(b) for b in ram]
        platz = frei_bytes(self.device) - int(RESERVE_GB * (1 << 30)) if platz is None else platz
        if sum(je) <= platz:
            k = n
        else:                                        # zwei Plätze für den rechnenden und den nächsten Block
            budget, k, summe = platz - 2 * max(je), 0, 0
            while k < n and summe + je[k] <= budget:
                summe += je[k]
                k += 1
        self.bleiben = k
        self.dauer = [zu(b, self.device) for b in ram[:k]]
        self._strom = torch.cuda.Stream(self.device) if k < n else None
        if k < n:
            _DBG.ereignis(f"Bildmotor: {k} von {n} Blöcken auf der Karte, Rest wird nachgeschoben")

    def _holen(self, i):
        import torch
        with torch.cuda.stream(self._strom):
            b = zu(self.ram[i], self.device)
            ev = torch.cuda.Event()
            ev.record(self._strom)
        return b, ev

    def __iter__(self):
        import torch
        yield from self.dauer
        n = len(self.ram)
        if self.bleiben >= n:
            return
        haupt = torch.cuda.current_stream(self.device)
        naechster = self._holen(self.bleiben)
        for i in range(self.bleiben, n):
            b, ev = naechster
            haupt.wait_event(ev)
            for t in _tensoren(b):
                t.record_stream(haupt)
            if i + 1 < n:
                naechster = self._holen(i + 1)
            yield b
            del b

    def __len__(self):
        return len(self.ram)


# ===========================================================================
#  Flow-Matching
# ===========================================================================

def sigmas_linear(schritte: int, shift: float):
    """linspace(1, 1/n, n) mit fester Zeitverschiebung, dazu 0 am Ende (diffusers FlowMatchEuler)."""
    import torch
    s = torch.linspace(1.0, 1.0 / schritte, schritte, dtype=torch.float64)
    s = shift * s / (1.0 + (shift - 1.0) * s)
    return torch.cat([s, torch.zeros(1, dtype=torch.float64)]).float()


def sigmas_flux(schritte: int, mu: float, sigma: float = 1.0, ende: float | None = None):
    """linspace(1, 1/n, n) mit Zeitverschiebung exp(mu) (dynamisch nach Bildgröße), dazu 0.
    `ende`: der letzte Schritt vor 0 wird auf diese Rauschstärke gestreckt (diffusers shift_terminal)."""
    import torch
    s = torch.linspace(1.0, 1.0 / schritte, schritte, dtype=torch.float64)
    s = math.exp(mu) / (math.exp(mu) + (1.0 / s - 1.0) ** sigma)
    if ende is not None:
        rest = 1.0 - s
        s = 1.0 - rest / (rest[-1] / (1.0 - ende))
    return torch.cat([s, torch.zeros(1, dtype=torch.float64)]).float()


def mu_linear(n_bild: int, basis_n: int = 256, max_n: int = 4096, basis: float = 0.5, hoch: float = 1.15) -> float:
    """Zeitverschiebung linear nach Bild-Token (diffusers calculate_shift)."""
    m = (hoch - basis) / (max_n - basis_n)
    return n_bild * m + (basis - m * basis_n)


def sigmas_beta(schritte: int, shift: float):
    """Zeitplan „beta“ (wie krea._sigmas_beta: mehr Schritte an Anfang und Ende) mit fester Zeitverschiebung."""
    import krea
    return krea._sigmas_beta(schritte, math.log(shift))


def euler(geschwindigkeit, x, sigmas, on_status=None, name: str = "Bild", frisch: int | None = None):
    """Flow-Euler: x_{i+1} = x_i + (s_{i+1} - s_i) * v(x_i, s_i). `geschwindigkeit(x, s)` -> v.
    `frisch` (Seed): euler_ancestral – je Schritt neues Rauschen, wie bei Krea 2 (Flow-Variante, eta = 1)."""
    import torch
    n = len(sigmas) - 1
    gen = None if frisch is None else torch.Generator().manual_seed(frisch)
    for i in range(n):
        s, s_next = float(sigmas[i]), float(sigmas[i + 1])
        t0 = time.time()
        with torch.no_grad():
            v = geschwindigkeit(x, s).float()
        if gen is None or s_next == 0.0:
            x = x + (s_next - s) * v
        else:
            s_ab = s_next * (s_next / s)
            a_next, a_ab = 1.0 - s_next, 1.0 - s_ab
            neu = math.sqrt(max(s_next ** 2 - s_ab ** 2 * a_next ** 2 / a_ab ** 2, 0.0))
            rauschen = torch.randn(x.shape, generator=gen, dtype=torch.float32).to(x.device)
            x = (a_next / a_ab) * (x + (s_ab - s) * v) + neu * rauschen
        if on_status:
            on_status(f"{name}: Schritt {i + 1}/{n} ({time.time() - t0:.1f}s)")
    return x


# ===========================================================================
#  Arbeitsspeicher-Ablage und Entladen nach Ruhe
# ===========================================================================

SPERRE = threading.RLock()
_RAM: dict = {}                       # art -> (schlüssel, objekt)
_BENUTZT: set = set()                 # Einträge, die der laufende Durchgang angefordert hat


def anheften(obj):
    """Tensoren von obj an Ort und Stelle in gepinnten Arbeitsspeicher, einer nach dem anderen: jedes Original
    wird sofort ersetzt und frei, statt dass eine ganze zweite Kopie danebensteht (RAM-Spitze 1× statt 2×).
    Dicts, Listen und Lin werden verändert, Tupel und Tensoren neu zurückgegeben."""
    import torch
    from .gewichte import Lin
    if isinstance(obj, torch.Tensor):
        return obj.to("cpu").pin_memory()
    if isinstance(obj, Lin):
        for name in ("w", "skala", "skala2", "bias"):
            if (t := getattr(obj, name)) is not None:
                setattr(obj, name, anheften(t))
        obj._pl = None
        return obj
    if isinstance(obj, dict):
        for k in list(obj):
            obj[k] = anheften(obj[k])
        return obj
    if isinstance(obj, list):
        for i in range(len(obj)):
            obj[i] = anheften(obj[i])
        return obj
    if isinstance(obj, tuple):
        return tuple(anheften(v) for v in obj)
    return obj


def aus_ram(art: str, schluessel, bauen):
    """Objekt aus der Ablage – beim ersten Mal gebaut und im Arbeitsspeicher festgehalten."""
    import torch
    _BENUTZT.add(art)
    eintrag = _RAM.get(art)
    if eintrag is not None and eintrag[0] == schluessel:
        return eintrag[1]
    if _RAM.pop(art, None) is not None:
        eintrag = None                   # letzte Referenz auf den alten Eintrag
        aufraeumen()
        _host_leeren()                   # gepinnte Fassung des alten Eintrags an Windows zurück
    _DBG.ereignis(f"Bildmotor: {art} von der Platte")
    obj = anheften(bauen()) if torch.cuda.is_available() else zu(bauen(), "cpu")
    _RAM[art] = (schluessel, obj)
    return obj


def durchgang_beginnt() -> None:
    """Ab jetzt zählt, welche Einträge der Durchgang (ein Bild) anfordert."""
    _BENUTZT.clear()


def fremde_freigeben() -> list[str]:
    """Nach einem fertigen Bild: Einträge, die es nicht angefordert hat (vorige Bauart, Video), freigeben."""
    with SPERRE:
        fremd = [] if _cuda_kaputt() else [a for a in _RAM if a not in _BENUTZT]
        for a in fremd:
            _RAM.pop(a, None)
        if fremd:
            aufraeumen()
            _host_leeren()
    if fremd:
        _DBG.ereignis(f"Bildmotor: {', '.join(sorted(fremd))} aus dem Arbeitsspeicher (nicht mehr gebraucht)")
    return fremd


def im_ram() -> list[str]:
    return sorted(_RAM)


def _host_leeren() -> None:
    """Gepinnten Arbeitsspeicher aus dem Zwischenlager von torch an Windows zurückgeben."""
    try:
        import torch
        leeren = getattr(torch._C, "_host_emptyCache", None)
        if leeren and torch.cuda.is_available():
            leeren()
    except Exception:
        pass


def freigeben(art: str) -> None:
    """Einen Eintrag der Ablage freigeben (das nächste `aus_ram` lädt ihn von der Platte)."""
    with SPERRE:
        if _RAM.pop(art, None) is None:
            return
        aufraeumen()
        _host_leeren()
    _DBG.ereignis(f"Bildmotor: {art} aus dem Arbeitsspeicher")


def _cuda_kaputt() -> bool:
    """CUDA-Sitzung nach einem Speicherfehler unbrauchbar? Dann gepinnten RAM nicht freigeben (kann abstürzen)."""
    zustand = sys.modules.get("gpuzustand")
    try:
        return zustand is not None and bool(zustand.kaputt())
    except Exception:
        return False


def entladen() -> None:
    """Alles aus dem Arbeitsspeicher; das nächste Bild lädt wieder von der Platte."""
    global _UHR
    with SPERRE:
        if _UHR is not None:
            _UHR.set()
            _UHR = None
        if not _RAM:
            _stand_melden()
            return
        if _cuda_kaputt():
            _DBG.ereignis("Bildmotoren: Entladen übersprungen – CUDA-Sitzung unbrauchbar")
            return
        while _RAM:
            _RAM.popitem()
            time.sleep(0.02)
        aufraeumen()
        _host_leeren()
    _stand_melden()
    _DBG.ereignis("Bildmotoren entladen")


def _stand_melden() -> None:
    """Anderen Prozessen zeigen, ob hier noch Gewichte im Arbeitsspeicher liegen."""
    try:
        import malsperre
        malsperre.stand_melden()
    except Exception:
        pass


_UHR: threading.Event | None = None


def uhr_neu(sekunden: float) -> None:
    """Nach `sekunden` ohne Bild (und ohne laufende Runde) alles entladen; <= 0: sofort."""
    global _UHR
    if _UHR is not None:
        _UHR.set()
    if sekunden <= 0:
        _UHR = None
        entladen()
        return
    halt = threading.Event()
    _UHR = halt

    def warten():
        try:
            import krea
            beschaeftigt, fremd = krea._beschaeftigt, krea._fremd_malt
        except Exception:
            beschaeftigt = fremd = lambda *_: False  # noqa: E731
        ruhig_seit = time.monotonic()
        while not halt.wait(min(1.0, sekunden)):
            wartet = fremd()
            if beschaeftigt(wartet):
                ruhig_seit = time.monotonic()
            elif wartet or time.monotonic() - ruhig_seit >= sekunden:   # ein anderer Prozess wartet: frei
                with SPERRE:
                    if not halt.is_set():
                        entladen()
                return

    threading.Thread(target=warten, daemon=True).start()


def uhr_halt() -> None:
    global _UHR
    if _UHR is not None:
        _UHR.set()
        _UHR = None
