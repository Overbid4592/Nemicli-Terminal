"""Token-Sampling: Temperature, top-k, top-p, min-p, Repetition-/Presence-Penalty,
DRY („don't repeat yourself“) gegen Phrasen, die das Modell aus seinen eigenen früheren Antworten kopiert,
`JsonFilter` für garantiert gültiges JSON / Tool-Calls; die empfohlenen Werte je Modell (`empfohlen`)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import torch


@dataclass
class SamplerConfig:
    temperature: float = 0.7
    top_k: int = 20
    top_p: float = 0.8
    min_p: float = 0.0
    repeat_penalty: float = 1.0
    presence_penalty: float = 0.0
    repeat_last_n: int = 64
    # DRY: Wiederholen die gerade erzeugten Tokens einen früheren Abschnitt der eigenen Ausgabe
    # des Modells, erhält das Token, das dort folgte, die Penalty
    # multiplier * base ** (match_length - allowed_length); 0 = aus
    dry_multiplier: float = 0.0
    dry_base: float = 1.75
    dry_allowed_length: int = 2
    dry_last_n: int = 8192
    seed: Optional[int] = None
    quelle: str = ""              # woher die Werte stammen (nur fürs Debug-Log)


# Werte, die Datei, Datenbank und Einstellung setzen dürfen: (Typ, kleinster, größter Wert)
_BEREICHE = {
    "temperature": (float, 0.0, 5.0), "top_p": (float, 0.0, 1.0), "top_k": (int, 0, 1 << 20),
    "min_p": (float, 0.0, 1.0), "repeat_penalty": (float, 0.5, 2.0), "presence_penalty": (float, -2.0, 2.0),
    "repeat_last_n": (int, 0, 1 << 16),
}
# general.sampling.* (llama.cpp, aus generation_config.json) -> SamplerConfig
_DATEI_SCHLUESSEL = {"temp": "temperature", "top_p": "top_p", "top_k": "top_k", "min_p": "min_p",
                     "penalty_repeat": "repeat_penalty", "penalty_last_n": "repeat_last_n"}


def wert_gueltig(name: str, wert) -> bool:
    if name not in _BEREICHE or isinstance(wert, bool) or not isinstance(wert, (int, float)):
        return False
    typ, lo, hi = _BEREICHE[name]
    if typ is int and wert != int(wert):
        return False
    return lo <= wert <= hi


def _nur_gueltige(werte) -> dict:
    if not isinstance(werte, dict):
        return {}
    return {k: (int(v) if _BEREICHE[k][0] is int else round(float(v), 4))
            for k, v in werte.items() if wert_gueltig(k, v)}


def datei_werte(metadata: dict) -> dict:
    """Sampling-Werte aus der Modelldatei (general.sampling.*); f32 auf 4 Stellen gerundet
    (0.95 kommt sonst als 0.949999988 an).  Ungültige Werte fallen weg."""
    return _nur_gueltige({ziel: metadata[f"general.sampling.{k}"] for k, ziel in _DATEI_SCHLUESSEL.items()
                          if f"general.sampling.{k}" in metadata})


def empfohlen(metadata: dict, fmt: str, arch: str, denken: bool, eigene=None, **extra) -> SamplerConfig:
    """Sampling-Werte für ein Modell.  Rangfolge: eigene Einstellung > Modelldatei > Familie aus
    sampling.json > 'standard'.  Ausnahme: ohne Denken gehen die 'ohne_denken'-Werte der Familie
    der Datei vor – generation_config.json trägt meist die Werte fürs Denken.
    `extra` setzt weitere Felder (DRY), die keine Quelle überschreibt."""
    from . import ausfuellen
    tabelle = ausfuellen.sampling_tabelle()
    name = str(metadata.get("general.basename") or metadata.get("general.name") or "")
    familie = ausfuellen.sampling_familie(fmt, arch, name) or {}
    teil = familie.get("denken" if denken else "ohne_denken", familie.get("werte", {}))
    datei = datei_werte(metadata)
    eigen = _nur_gueltige(eigene)
    werte = dict(tabelle["standard"]) | dict(familie.get("werte", {})) | dict(teil)
    quellen = [familie["name"]] if familie else ["standard"]
    if familie.get("dry") is False:                  # Hersteller sieht nur seine eigene Wiederholungsstrafe vor
        extra = {**extra, "dry_multiplier": 0.0}
    if datei:
        if not denken and "ohne_denken" in familie:
            werte = werte | {k: v for k, v in datei.items() if k not in familie["ohne_denken"]}
        else:
            werte |= datei
        quellen.append("Datei")
    if eigen:
        werte |= eigen
        quellen.append("Einstellung")
    return SamplerConfig(**werte, **extra, quelle=" + ".join(quellen))


def dry_penalties(history, own, breaker, cfg: SamplerConfig, max_match: int = 64, word_start=None) -> dict:
    """{token: penalty} für das nächste Token.

    history: Token-ids (bisheriger Kontext); own: je Position True, wenn das Modell sie
    erzeugt hat; breaker: bool-Array über das Vokabular – solche Tokens beenden einen Treffer
    (Zeilenumbrüche, ':', '"', '*', Spezial-Tokens).  Nur Abschnitte der eigenen Ausgabe des
    Modells zählen: Kopieren aus dem Prompt, vom Nutzer oder aus einem Tool-Ergebnis wird nie
    bestraft.
    word_start: bool-Array über das Vokabular; wenn angegeben, werden nur Tokens bestraft, die ein
    Wort beginnen – eine Penalty mitten im Wort bringt das Modell nur dazu, es falsch zu schreiben."""
    import numpy as np
    n = len(history)
    if n < 2 or cfg.dry_multiplier <= 0:
        return {}
    lo = max(0, n - cfg.dry_last_n)
    h = np.asarray(history[lo:], dtype=np.int64)
    o = np.asarray(own[lo:], dtype=bool)
    m = len(h)
    brk = breaker[h]
    if not o[-1] or brk[-1]:
        return {}
    # frühere Positionen j, deren Vorgänger dem letzten Token gleicht; h[j] folgte dort
    j = np.nonzero(h[:-1] == h[-1])[0] + 1
    j = j[o[j - 1] & o[j] & ~brk[j - 1]]
    if j.size == 0:
        return {}
    laenge = np.ones(j.size, dtype=np.int64)
    aktiv = np.arange(j.size)
    for k in range(1, max_match):
        b = m - 1 - k                                 # Position im aktuellen Ende
        if b < 0 or not o[b] or brk[b] or aktiv.size == 0:
            break
        a = j[aktiv] - 1 - k                          # gleicher Abstand im früheren Abschnitt
        ok = (a >= 0) & (a < b)
        ok[ok] &= (h[a[ok]] == h[b]) & o[a[ok]] & ~brk[a[ok]]
        aktiv = aktiv[ok]
        laenge[aktiv] += 1
    strafe: dict = {}
    for pos, L in zip(j, laenge):
        if L >= cfg.dry_allowed_length:
            t = int(h[pos])
            if word_start is not None and not word_start[t]:
                continue
            p = cfg.dry_multiplier * cfg.dry_base ** (int(L) - cfg.dry_allowed_length)
            if p > strafe.get(t, 0.0):
                strafe[t] = p
    return strafe


# --- JSON-Zwang (Grammatik-Filter ohne externe Pakete) ----------------------------------------

_WS = frozenset(" \t\r\n")
_HEX = frozenset("0123456789abcdefABCDEF")
_ZIFFERN = frozenset("0123456789")
_ESC = frozenset('"\\/bfnrt')
_LITERALE = {"t": "true", "f": "false", "n": "null"}


def _json_schritt(zustand: tuple, zeichen: str) -> Optional[tuple]:
    """Ein Zeichen im JSON-Zustandsautomaten. Gibt den neuen Zustand zurück oder None (ungültig).

    Zustand = (modus, stack, extra):
      modus: 'wert', 'obj_start', 'obj_key', 'obj_doppel', 'obj_nach', 'arr_start', 'arr_nach',
             'str', 'str_esc', 'str_u', 'zahl', 'lit', 'fertig'
      stack: Tupel aus '{' und '[' (offene Container)
      extra: Zusatzinfo je Modus (z. B. ob String ein Key ist, Rest des Literals, Zahl-Unterzustand)
    """
    modus, stack, extra = zustand

    def nach_wert(st: tuple) -> tuple:
        if not st:
            return ("fertig", (), None)
        return ("obj_nach" if st[-1] == "{" else "arr_nach", st, None)

    if modus == "fertig":
        return zustand if zeichen in _WS else None

    if modus == "str":
        if zeichen == '"':
            if extra == "key":
                return ("obj_doppel", stack, None)
            return nach_wert(stack)
        if zeichen == "\\":
            return ("str_esc", stack, extra)
        if ord(zeichen) < 0x20:
            return None
        return zustand

    if modus == "str_esc":
        if zeichen in _ESC:
            return ("str", stack, extra)
        if zeichen == "u":
            return ("str_u", stack, (extra, 4))
        return None

    if modus == "str_u":
        if zeichen not in _HEX:
            return None
        art, rest = extra
        return ("str", stack, art) if rest == 1 else ("str_u", stack, (art, rest - 1))

    if modus == "lit":
        if zeichen != extra[0]:
            return None
        return nach_wert(stack) if len(extra) == 1 else ("lit", stack, extra[1:])

    if modus == "zahl":
        # extra: 'minus' | 'null' | 'ganz' | 'punkt' | 'bruch' | 'exp' | 'exp_vor' | 'exp_z'
        if extra == "minus":
            if zeichen == "0":
                return ("zahl", stack, "null")
            if zeichen in "123456789":
                return ("zahl", stack, "ganz")
            return None
        if extra == "null":
            if zeichen == ".":
                return ("zahl", stack, "punkt")
            if zeichen in "eE":
                return ("zahl", stack, "exp")
            return _json_schritt(nach_wert(stack), zeichen)
        if extra == "ganz":
            if zeichen in _ZIFFERN:
                return zustand
            if zeichen == ".":
                return ("zahl", stack, "punkt")
            if zeichen in "eE":
                return ("zahl", stack, "exp")
            return _json_schritt(nach_wert(stack), zeichen)
        if extra == "punkt":
            return ("zahl", stack, "bruch") if zeichen in _ZIFFERN else None
        if extra == "bruch":
            if zeichen in _ZIFFERN:
                return zustand
            if zeichen in "eE":
                return ("zahl", stack, "exp")
            return _json_schritt(nach_wert(stack), zeichen)
        if extra == "exp":
            if zeichen in "+-":
                return ("zahl", stack, "exp_vor")
            return ("zahl", stack, "exp_z") if zeichen in _ZIFFERN else None
        if extra == "exp_vor":
            return ("zahl", stack, "exp_z") if zeichen in _ZIFFERN else None
        if extra == "exp_z":
            if zeichen in _ZIFFERN:
                return zustand
            return _json_schritt(nach_wert(stack), zeichen)

    # Whitespace ist zwischen allen strukturellen Tokens erlaubt
    if zeichen in _WS:
        return zustand

    if modus == "obj_start":
        if zeichen == "}":
            return nach_wert(stack[:-1])
        if zeichen == '"':
            return ("str", stack, "key")
        return None

    if modus == "obj_key":
        return ("str", stack, "key") if zeichen == '"' else None

    if modus == "obj_doppel":
        return ("wert", stack, None) if zeichen == ":" else None

    if modus == "obj_nach":
        if zeichen == ",":
            return ("obj_key", stack, None)
        if zeichen == "}":
            return nach_wert(stack[:-1])
        return None

    if modus == "arr_start":
        if zeichen == "]":
            return nach_wert(stack[:-1])
        return _json_schritt(("wert", stack, None), zeichen)

    if modus == "arr_nach":
        if zeichen == ",":
            return ("wert", stack, None)
        if zeichen == "]":
            return nach_wert(stack[:-1])
        return None

    if modus == "wert":
        if zeichen == "{":
            return ("obj_start", stack + ("{",), None)
        if zeichen == "[":
            return ("arr_start", stack + ("[",), None)
        if zeichen == '"':
            return ("str", stack, "val")
        if zeichen == "-":
            return ("zahl", stack, "minus")
        if zeichen == "0":
            return ("zahl", stack, "null")
        if zeichen in "123456789":
            return ("zahl", stack, "ganz")
        if zeichen in _LITERALE:
            return ("lit", stack, _LITERALE[zeichen][1:])
        return None

    return None


def _json_text(zustand: tuple, text: str) -> Optional[tuple]:
    """Prüft einen ganzen Token-Text gegen den JSON-Automaten."""
    z = zustand
    for ch in text:
        z = _json_schritt(z, ch)
        if z is None:
            return None
    return z


class JsonFilter:
    """Logit-Filter für gültiges JSON (z. B. für Tool-Calls oder strukturierte Antworten).

    Nutzung:
        jf = JsonFilter(engine.tokenizer)
        tid = sampler.sample(logits, history, logit_filter=jf)

    `nur_objekt=True` erzwingt ein JSON-Objekt `{...}` statt beliebiger JSON-Werte.
    Die erlaubten Token-Masken werden je Zustand zwischengespeichert, sodass das Filtern
    nach dem ersten Besuch eines Zustands praktisch keine Zeit kostet."""

    def __init__(self, tokenizer, nur_objekt: bool = False, max_tiefe: int = 32):
        self.tok = tokenizer
        self.nur_objekt = nur_objekt
        self.max_tiefe = max_tiefe
        self._texte: List[Optional[str]] = []
        self._stop_ids = set(getattr(tokenizer, "stop_ids", ()))
        for tid in range(tokenizer.n_vocab):
            if tokenizer.is_control(tid):
                self._texte.append(None)
                continue
            try:
                s = tokenizer.token_bytes(tid).decode("utf-8")
            except Exception:
                self._texte.append(None)
                continue
            self._texte.append(s if s else None)
        # Vorauswahl für schnelles Maskieren: normale Text-Tokens ohne '"', '\\' oder Steuerzeichen
        self._einfach_str = torch.tensor(
            [bool(s) and '"' not in s and "\\" not in s and all(ord(c) >= 0x20 for c in s)
             for s in self._texte],
            dtype=torch.bool,
        )
        self._cache: Dict[Tuple, torch.Tensor] = {}
        self.reset()

    def reset(self) -> None:
        self.zustand: tuple = ("wert", (), None)
        self._gestartet = False

    @property
    def fertig(self) -> bool:
        return self.zustand[0] == "fertig"

    def _maske_fuer(self, device: torch.device, n_logits: int) -> torch.Tensor:
        modus, stack, extra = self.zustand
        # Cache-Schlüssel mit dem ganzen Stapel: ein Token wie "}]" schließt mehrere Container, ob das
        # gültig ist, hängt also nicht nur vom obersten ab
        key = (modus, stack, extra, self.nur_objekt and not self._gestartet)
        maske = self._cache.get(key)
        if maske is None:
            n = len(self._texte)
            erlaubt = torch.zeros(n, dtype=torch.bool)
            if modus == "fertig":                     # danach nur noch das Ende (kein Leerraum ohne Schluss)
                for tid in self._stop_ids:
                    if 0 <= tid < n:
                        erlaubt[tid] = True
            else:
                if modus == "str":
                    erlaubt |= self._einfach_str
                for tid, s in enumerate(self._texte):
                    if s is None or erlaubt[tid]:
                        continue
                    if self.nur_objekt and not self._gestartet:
                        stripped = s.lstrip(" \t\r\n")
                        if stripped and not stripped.startswith("{"):
                            continue
                    neu = _json_text(self.zustand, s)
                    if neu is not None and len(neu[1]) <= self.max_tiefe:
                        erlaubt[tid] = True
            maske = self._cache[key] = erlaubt
        if maske.shape[0] < n_logits:
            pad = torch.zeros(n_logits, dtype=torch.bool)
            pad[:maske.shape[0]] = maske
            return pad.to(device)
        return maske[:n_logits].to(device)

    def maskieren(self, logits: torch.Tensor) -> torch.Tensor:
        """Setzt alle im aktuellen JSON-Zustand ungültigen Tokens auf -inf."""
        maske = self._maske_fuer(logits.device, logits.numel())
        if not bool(maske.any()):
            return logits
        return logits.masked_fill(~maske, float("-inf"))

    def zufuegen(self, tid: int) -> None:
        """Übernimmt das gezogene Token in den JSON-Zustand."""
        if tid in self._stop_ids or not 0 <= tid < len(self._texte):
            return
        s = self._texte[tid]
        if not s:
            return
        if not self._gestartet and s.strip():
            self._gestartet = True
        neu = _json_text(self.zustand, s)
        if neu is not None:
            self.zustand = neu


class Sampler:
    def __init__(self, cfg: SamplerConfig, device, n_vocab: Optional[int] = None):
        """n_vocab: Tokens, die der Tokenizer kennt – Ausgabezeilen darüber hinaus (Padding) werden nie gewählt."""
        self.cfg = cfg
        self.n_vocab = n_vocab
        self.gen = torch.Generator(device=device)
        if cfg.seed is not None:
            self.gen.manual_seed(int(cfg.seed))
        else:
            self.gen.seed()

    @torch.inference_mode()
    def sample(self, logits: torch.Tensor, history: List[int], own=None, breaker=None, word_start=None,
               logit_filter=None) -> int:
        cfg = self.cfg
        if self.n_vocab and logits.numel() > self.n_vocab:
            logits = logits[:self.n_vocab]
        logits = logits.float()
        if cfg.dry_multiplier > 0 and own is not None and breaker is not None:
            strafe = dry_penalties(history, own, breaker, cfg, word_start=word_start)
            if strafe:
                # vor der Temperatur abgezogen: bei T < 1 wöge die Strafe 1/T-fach – sie gilt wie bei T = 1
                faktor = min(1.0, cfg.temperature) if cfg.temperature > 0 else 1.0
                logits = logits.clone()
                idx = torch.tensor(list(strafe), device=logits.device)
                logits[idx] -= torch.tensor(list(strafe.values()), device=logits.device, dtype=logits.dtype) * faktor
        if history and cfg.repeat_last_n > 0 and (cfg.repeat_penalty != 1.0 or cfg.presence_penalty != 0.0):   # 0 = aus (wie llama.cpp)
            logits = logits.clone()
            recent = torch.unique(torch.tensor(history[-cfg.repeat_last_n:], device=logits.device))
            vals = logits[recent]
            if cfg.repeat_penalty != 1.0:
                vals = torch.where(vals > 0, vals / cfg.repeat_penalty, vals * cfg.repeat_penalty)
            logits[recent] = vals - cfg.presence_penalty
        if logit_filter is not None:
            logits = logit_filter.maskieren(logits)
        if cfg.temperature <= 0:
            bester = torch.argmax(logits)
            # NaN gewinnt argmax: ohne Prüfung käme Müll bis max_tokens (wie unten bei T > 0)
            if not bool(torch.isfinite(logits[bester])):
                raise RuntimeError("model produced invalid values (NaN/Inf) – generation stopped")
            tid = int(bester.item())
            if logit_filter is not None:
                logit_filter.zufuegen(tid)
            return tid

        # nur mit den top-k-Kandidaten arbeiten (k = Vokabulargröße, wenn top-k aus ist)
        k = cfg.top_k if 0 < cfg.top_k < logits.numel() else logits.numel()
        vals, idx = torch.topk(logits, k)                 # absteigend sortiert
        probs = torch.softmax(vals / cfg.temperature, dim=-1)
        if cfg.min_p > 0:
            probs = torch.where(probs < cfg.min_p * probs[0], torch.zeros_like(probs), probs)
        if cfg.top_p < 1:                                 # 0 = nur das beste Token (wie llama.cpp)
            cum = torch.cumsum(probs, dim=-1)
            probs = torch.where(cum - probs > cfg.top_p, torch.zeros_like(probs), probs)
        if not bool(torch.isfinite(probs).all()):        # multinomial bräche sonst die CUDA-Sitzung ab
            raise RuntimeError("model produced invalid values (NaN/Inf) – generation stopped")
        choice = torch.multinomial(probs, 1, generator=self.gen)
        tid = int(idx[choice].item())
        if logit_filter is not None:
            logit_filter.zufuegen(tid)
        return tid
