"""
llamamotor.py - llama.cpp (llamareserve) hinter der Schnittstelle des eigenen Motors.

Die Modelldatei liest zuerst der gehärtete GGUF-Leser von ggufengine (Türsteher), Tokenizer und
Chat-Format kommen ebenfalls von dort. llama-server bekommt nur fertige Token-Folgen über
/completion: kein Jinja, und Sondermarken im Nutzertext bleiben Text wie im eigenen Motor.
Präfix-Cache: cache_prompt im Server. Auslagern beim Bildermalen beendet den Server, danach
startet er neu (das Gespräch wird dann einmal neu gelesen).

Abbrechen (`abbruch()`): mit Abbruch liest ein Faden die Antwort, geprüft wird alle ABBRUCH_TAKT_S – auch
während der Server den Prompt noch einliest und nichts schickt (return_progress liefert dabei Zwischenstände).
Bei Abbruch wird die Verbindung geschlossen; der Server bricht die Aufgabe dann selbst ab.

Bilder (mmproj im Modell-Ordner): llama-server nimmt sie nur mit einem Text-Prompt. Der entsteht aus den
eigenen Token, je Bild mit dem Platzhalter des Servers (neuere Builds wählen ihn je Start zufällig und nennen
ihn in /props; ältere: MEDIEN). Vorher wird geprüft, dass jede Sondermarke im Text ein echtes Sondertoken ist
und jeder Platzhalter ein Bild – sonst wird die Anfrage abgelehnt.

Kontext-Ordner (kontextablage.py): der Server speichert den Slot dieses Prozesses (id_slot der letzten Antwort)
als Zwischendatei im Ordner, sie wird verschlüsselt abgelegt und gelöscht; zurück geht es umgekehrt. Ob der
Inhalt passt, prüft der Server beim nächsten Prompt selbst (er vergleicht seine gespeicherten Token).

Nicht über llama.cpp: Experten-Lager, LoRA, Stand der Anleitung auf der Platte.
"""

from __future__ import annotations

import contextlib
import json
import queue
import re
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import llamareserve as R

LESE_ZEIT_S = 3600.0                   # eine Antwort darf so lange dauern
ABBRUCH_TAKT_S = 0.2                   # so oft wird abbruch() beim Lesen geprüft
NACHLAUF_MAX = 4                       # nach dem Stopp-Token höchstens so viele Token-Nachrichten bis zum Schluss
MEDIEN = R.MEDIEN_STANDARD              # Bild-Platzhalter älterer Builds (fest); neuere: Server.media_marker
BILD_TOKEN_MIN = 280                   # Schätzung je Bild fürs Einpassen in den Kontext (Gemma: fest 280)
BILD_TOKEN_MAX = 4096                  # Modelle mit dynamischer Auflösung: höchstens so viele
BILD_PIXEL_JE_TOKEN = 28 * 28          # Patch 14 × Merge 2 (Qwen-VL u. a.)


def bild_token_schaetzung(breite: int, hoehe: int) -> int:
    """Wie viele Token ein Bild bei llama-server höchstens belegt – lieber zu viel als zu wenig, sonst läuft der
    Kontext des Servers über. Die echte Zahl kennt nur der Server."""
    return max(BILD_TOKEN_MIN, min(BILD_TOKEN_MAX, -(-int(breite) * int(hoehe) // BILD_PIXEL_JE_TOKEN)))


class _Bild:
    """Ein Bild für llama-server: PNG als base64 – den Bildteil rechnet der Server selbst. `shape`/`grid` tragen
    nur die Schätzung der Token, damit das Chat-Format den Verlauf zählen kann (wie die Embeddings im eigenen
    Motor: Zeilen = Token)."""
    __slots__ = ("b64", "grid", "shape")

    def __init__(self, b64: str, token: int = BILD_TOKEN_MIN):
        self.b64 = b64
        self.shape = (int(token),)
        self.grid = (1, int(token))


LADE_PHASEN = {"file": "Datei", "tokenizer": "Tokenizer", "llamacpp": "llama.cpp"}


def _zahl(wert) -> int:
    """Zähler aus den timings des Servers (fehlt er oder ist er Unsinn: 0)."""
    try:
        return max(0, int(wert or 0))
    except (TypeError, ValueError):
        return 0


def _sampler_werte(cfg) -> dict:
    """SamplerConfig -> /completion. DRY bleibt aus: llama.cpp wendet es auf den ganzen Kontext an,
    nicht nur auf die eigenen Antworten – Werkzeugnamen und Zitate aus dem Prompt würden bestraft."""
    if cfg is None:
        return {"dry_multiplier": 0.0}
    werte = {"temperature": float(cfg.temperature), "top_k": int(cfg.top_k), "top_p": float(cfg.top_p),
             "min_p": float(cfg.min_p), "repeat_penalty": float(cfg.repeat_penalty),
             "repeat_last_n": int(cfg.repeat_last_n), "presence_penalty": float(cfg.presence_penalty),
             "dry_multiplier": 0.0}
    if cfg.seed is not None:
        werte["seed"] = int(cfg.seed)
    return werte


class LlamaCppEngine:
    """Die Teile der ggufengine.Engine, die gguflokal braucht – gerechnet von llama-server."""

    fremd = True
    motor_name = "llama.cpp"

    def __init__(self, path: str, n_ctx: int = 0, bildteil: str | None = None, kv: str = "f16",
                 n_ctx_max: int = 0, abbruch=None, melden=None, entwurf: str | None = None,
                 ablage: str | None = None):
        """n_ctx 0: Kontext „max“ – llama.cpp passt ihn an den Grafikspeicher an (Wert danach aus /props);
        `n_ctx_max` ist die Modelllänge. `kv`: Typ des Gesprächsspeichers (f16, q8_0, q4_0).
        `abbruch()` True beendet das Warten beim Start, `melden(text)` erfährt, worauf gewartet wird.
        `entwurf`: Hilfskopf-GGUF (MTP), der Token vorschlägt; ob er läuft, steht in server.entwurf_wirksam.
        `ablage`: Kontext-Ordner des Modells (Slot speichern und laden).
        Unbekannte ggml-Typen lässt der Türsteher zu (fremde_typen): die Gewichte liest llama.cpp selbst."""
        from ggufengine.chat import ChatFormatter, detect_format
        from ggufengine.gguf import GGUFFile
        from ggufengine.tokenizer import Tokenizer
        self.motor_name = f"llama.cpp {R.aktiv()}"
        self.load_phases: dict = {}
        t = time.time()
        self.gg = GGUFFile(path, fremde_typen=True)  # Türsteher: Kopf, Tensor-Grenzen, Metadaten-Budget
        try:
            self.load_phases["file"] = time.time() - t
            t = time.time()
            self.tokenizer = Tokenizer(self.gg)
            self.load_phases["tokenizer"] = time.time() - t
            vorlage = self.gg.get("tokenizer.chat_template")
            self.chat_format = ChatFormatter(self.tokenizer, detect_format(vorlage, self.gg.architecture),
                                             thinking=False, template=vorlage)
            if bildteil:
                GGUFFile(bildteil, fremde_typen=True).close()   # auch der Bildteil geht durch den Türsteher
            if entwurf:
                GGUFFile(entwurf, fremde_typen=True).close()    # der Hilfskopf ebenso
            self.server = R.Server(Path(path), n_ctx, Path(bildteil) if bildteil else None, kv=kv,
                                   mindest=min(R.FIT_CTX, n_ctx_max) if n_ctx_max else R.FIT_CTX,
                                   n_ctx_max=n_ctx_max, entwurf=Path(entwurf) if entwurf else None,
                                   ablage=Path(ablage) if ablage else None)
            self.load_phases["llamacpp"] = self.server.starten(abbruch, melden=melden)
        except BaseException:
            self.gg.close()                          # sonst bliebe die Modelldatei gesperrt
            raise
        self.n_ctx = self.server.n_ctx or n_ctx or n_ctx_max or R.FIT_CTX
        self.vision = "llama.cpp" if bildteil else None
        self._marken_re: tuple = ()
        self.dtype = "llamacpp"
        self.device = SimpleNamespace(type="llamacpp")
        self.kv_im_vram = None
        self.kv_bits_wahl = R.KV_BITS.get(self.server.kv_wirksam, 16)
        self.dry_frei: tuple = ()
        self.denk_budget = None
        self.checkpoint_new = False
        self.last_cached = 0
        self.last_ids: list[int] = []
        self.last_stats: dict = {}
        self._keys: list[int] = []
        self._pos = 0
        self._slot: int | None = None        # Slot des Servers mit dem Gespräch dieses Prozesses
        self._slot_wunsch: int | None = None  # nach dem Zurückholen: die nächste Anfrage geht in diesen Slot
        self._aus = False
        self._geleert = False

    # -- Zustand ----------------------------------------------------------------------
    @property
    def offloaded(self) -> bool:
        return self._aus

    @property
    def geleert(self) -> bool:
        return self._geleert

    def reset(self) -> None:
        self._keys, self._pos = [], 0
        self._slot = self._slot_wunsch = None

    def offload(self) -> float:
        """Für ein Bild: Server beenden (auch wenn ein anderer NemiCLI-Prozess ihn mitbenutzt – der wartet,
        bis das Bild fertig ist), die Grafikkarte ist dann frei."""
        t = time.time()
        self.server.stoppen(fuer_bild=True)
        self._aus = True
        self.reset()
        return time.time() - t

    def restore(self) -> float:
        """Bild fertig: die Pause endet, gestartet wird erst bei der nächsten Anfrage. So startet der Server
        zwischen zwei Bildern nicht umsonst (Ladezeit, neuer Prozess für die Wache)."""
        if not self._aus:
            return 0.0
        self._aus = False
        self.server.pause_ende()
        return 0.0

    def leeren(self) -> None:
        """Entladen: Server beenden. Eine laufende Mal-Pause bleibt bis zum Ende des Bildes (restore() aus
        gguflokal.gpu_fuer_bild beendet sie auch für ein inzwischen entladenes Modell)."""
        if self._geleert:
            return
        self._geleert = True
        self.server.stoppen()
        self.reset()

    def _sicher_laufend(self, abbruch=None) -> float:
        """Server bereit (startet oder hängt sich an); `abbruch()` beendet jedes Warten. Läuft noch der Server
        eines anderen Builds (/llamacpp wechseln), endet er hier – vor der Anfrage, also im Leerlauf."""
        if self._geleert:
            raise RuntimeError("llama.cpp-Motor wurde entladen")
        if self.server.laeuft():
            if not self.server.wechsel_faellig():
                self.server.benutzt()
                return 0.0
            self.server.stoppen()
        self.reset()                                 # neuer Prozess: sein Cache ist leer
        sekunden = self.server.starten(abbruch)
        self.n_ctx = self.server.n_ctx or self.n_ctx
        self.kv_bits_wahl = R.KV_BITS.get(self.server.kv_wirksam, 16)
        self.motor_name = f"llama.cpp {self.server.build or R.aktiv()}"
        return sekunden

    # Stand der Anleitung: der Server hält den Präfix selbst
    def load_prefix(self, *a, **k) -> bool:
        return False

    def save_prefix(self, *a, **k) -> bool:
        return False

    # -- Kontext-Ordner ---------------------------------------------------------------
    def _slot_aktion(self, slot: int, aktion: str, datei: str) -> dict:
        import httpx
        with httpx.Client(timeout=httpx.Timeout(LESE_ZEIT_S, connect=10.0), trust_env=False) as c:
            r = c.post(f"{self.server.basis}/slots/{int(slot)}?action={aktion}", json={"filename": datei},
                       headers=self.server.kopf)
        if r.status_code != 200:
            raise RuntimeError(f"llama-server: Slot {aktion}: HTTP {r.status_code} {r.text[:200]}")
        return r.json()

    def kontext_sichern(self) -> dict | None:
        """Den Slot dieses Gesprächs speichern: {"kopf", "nutzlast" (Zwischendatei im Kontext-Ordner – der Aufrufer
        löscht sie), "ids", "zustaende", "frei"} oder None (leer, Bild im Prompt, Server ohne Slot-Speicher)."""
        from kontextablage import roh_name
        ablage = self.server.ablage
        n, keys = self._pos, list(self._keys[:self._pos])
        if (n <= 0 or len(keys) != n or self._slot is None or self._aus or self._geleert or ablage is None
                or not self.server.laeuft()):
            return None
        name = roh_name()
        try:
            antwort = self._slot_aktion(self._slot, "save", name)
        except Exception:
            (ablage / name).unlink(missing_ok=True)
            raise
        return {"kopf": {"format": 1, "n": n, "tokens": keys, "gespeichert": _zahl(antwort.get("n_saved"))},
                "nutzlast": ablage / name, "ids": keys, "zustaende": [n], "frei": True}

    def kontext_laden(self, kopf: dict, roh: Path, pos: int, ids: list[int] | None = None) -> int:
        """Den gespeicherten Slot (Zwischendatei `roh` im Kontext-Ordner) zurückladen; die nächste Anfrage geht in
        diesen Slot. `ids`: der Prompt – die abgelegten Token müssen bis `pos` genau seine sein. Gibt die Zahl der
        zurückgeholten Token zurück (0: ging nicht)."""
        tokens = kopf.get("tokens")
        if (kopf.get("format") != 1 or not isinstance(tokens, list) or self._aus or self._geleert
                or (ids is not None and list(ids[:pos]) != tokens[:pos])):
            return 0
        self._sicher_laufend()
        if self.server.ablage is None or Path(roh).parent != self.server.ablage:
            return 0
        slot = self._slot if self._slot is not None else 0
        antwort = self._slot_aktion(slot, "restore", Path(roh).name)
        n = min(len(tokens), _zahl(antwort.get("n_restored")) or len(tokens))
        self._keys, self._pos = self._ids_pruefen(list(tokens[:n])), n
        self._slot = self._slot_wunsch = slot
        return min(n, pos)

    def enable_vision(self, *a, **k) -> None:
        raise RuntimeError("Den Bildteil gibt die Reserve beim Start an llama-server")

    def encode_image(self, image, tokens=None) -> _Bild:
        if not self.vision:
            raise RuntimeError("Dieses Modell sieht über llama.cpp keine Bilder (keine mmproj-Datei im Ordner)")
        import base64
        import io
        puffer = io.BytesIO()
        image.convert("RGB").save(puffer, "PNG")
        return _Bild(base64.b64encode(puffer.getvalue()).decode("ascii"), bild_token_schaetzung(*image.size))

    def _medien(self) -> str:
        """Bild-Platzhalter des laufenden Servers (neuere Builds: zufällig je Start, aus /props)."""
        return getattr(getattr(self, "server", None), "media_marker", None) or MEDIEN

    def _marken(self):
        """Alle Sondermarken und beide Bild-Platzhalter (der feste und der des Servers) als ein Muster."""
        medien = self._medien()
        if not self._marken_re or self._marken_re[0] != medien:
            marken = sorted({m for m in self.tokenizer.special if m} | {MEDIEN, medien}, key=len, reverse=True)
            self._marken_re = (medien, re.compile("|".join(map(re.escape, marken))))
        return self._marken_re[1]

    def _bild_prompt(self, messages) -> tuple[list[int], dict]:
        """(eigene Token, Prompt für llama-server) für Nachrichten mit Bildern. Wirft, wenn im Text
        etwas stünde, das der Server als Sondermarke oder Bild-Platzhalter lesen würde."""
        from dataclasses import replace
        medien = self._medien()
        bilder, neu = [], []
        for m in messages:
            imgs = getattr(m, "images", None) or []
            if imgs:
                if not all(isinstance(b, _Bild) for b in imgs):
                    raise RuntimeError("Bild nicht für llama.cpp vorbereitet")
                bilder += [b.b64 for b in imgs]
                platz = medien * len(imgs) + "\n"
                teile = [(platz, False)] + list(m.teile) if getattr(m, "teile", None) else None
                m = replace(m, images=None, content=platz + (m.content or ""), teile=teile)
            neu.append(m)
        ids = self.chat_format.encode(neu, add_generation_prompt=True)
        tok = self.tokenizer
        rumpf = ids[1:] if tok.add_bos and tok.bos_id is not None and ids[:1] == [tok.bos_id] else ids
        sonder = set(tok.special.values())
        lauf: list[int] = []
        platzhalter = 0
        for t in rumpf + [None]:                     # jede Folge normaler Token für sich prüfen
            if t is not None and t not in sonder:
                lauf.append(t)
                continue
            if lauf:
                stueck = tok.decode(lauf, skip_special=False)
                treffer = self._marken().findall(stueck)
                platzhalter += treffer.count(medien)
                if any(x != medien for x in treffer):
                    raise RuntimeError("Bild über llama.cpp abgelehnt: im Text steht eine Steuermarke des Modells")
                lauf = []
        if platzhalter != len(bilder):
            raise RuntimeError("Bild über llama.cpp abgelehnt: der Bild-Platzhalter steht im Text")
        return ids, {"prompt_string": tok.decode(rumpf, skip_special=False), "multimodal_data": bilder}

    # -- Anfragen ---------------------------------------------------------------------
    def _gemeinsam(self, ids: list[int]) -> int:
        n = 0
        for a, b in zip(self._keys, ids):
            if a != b:
                break
            n += 1
        return n

    def _ids_pruefen(self, tokens) -> list[int]:
        if not isinstance(tokens, list):
            raise RuntimeError("llama-server lieferte keine Token-Liste")
        for t in tokens:
            if not isinstance(t, int) or isinstance(t, bool) or not 0 <= t < self.tokenizer.n_vocab:
                raise RuntimeError(f"llama-server lieferte ein ungültiges Token: {t!r}")
        return tokens

    def _zeilen(self, r, abbruch=None):
        """Zeilen der Antwort `r`. Mit `abbruch` liest ein Faden, abbruch() wird alle ABBRUCH_TAKT_S geprüft;
        bei Abbruch endet der Strom sofort (self._abgebrochen) und die Antwort wird geschlossen."""
        self._abgebrochen = False
        if abbruch is None:
            yield from r.iter_lines()
            return
        if abbruch():
            self._abgebrochen = True
            return
        schlange: queue.Queue = queue.Queue()
        ende, stopp = object(), threading.Event()

        def lesen():
            try:
                for zeile in r.iter_lines():
                    schlange.put(zeile)
                    if stopp.is_set():
                        break
            except BaseException as exc:             # nach dem Schließen erwartet: dann nicht melden
                if not stopp.is_set():
                    schlange.put(exc)
            finally:
                schlange.put(ende)
        faden = threading.Thread(target=lesen, name="llamacpp-lesen", daemon=True)
        faden.start()
        try:
            while True:
                if abbruch():
                    self._abgebrochen = True
                    return
                try:
                    x = schlange.get(timeout=ABBRUCH_TAKT_S)
                except queue.Empty:
                    continue
                if x is ende:
                    return
                if isinstance(x, BaseException):
                    raise x
                yield x
        finally:
            stopp.set()
            if self._abgebrochen:
                with contextlib.suppress(Exception):
                    r.close()                        # der Server bricht die Aufgabe ab, der Faden endet

    def _anfrage(self, ids: list[int], n: int, werte: dict, extra: dict | None = None, abbruch=None):
        """Strom der erzeugten Token-IDs für den Prompt `ids` (höchstens n). Am Ende steht in
        self._timings, was der Server gemessen hat. `abbruch()` True beendet den Strom (auch beim Einlesen)."""
        import httpx
        self._timings = {}
        koerper = {"prompt": ids if isinstance(ids, dict) else list(ids), "n_predict": int(n), "stream": True,
                   "cache_prompt": True, "return_tokens": True, "return_progress": True, **werte, **(extra or {})}
        if self._slot_wunsch is not None:
            koerper["id_slot"] = self._slot_wunsch
        zeit = httpx.Timeout(LESE_ZEIT_S, connect=10.0)
        with httpx.Client(timeout=zeit, trust_env=False) as c, contextlib.ExitStack() as stapel:
            try:
                r = stapel.enter_context(c.stream("POST", self.server.basis + "/completion", json=koerper,
                                                  headers=self.server.kopf))
            except httpx.ConnectError:
                # geteilter Server inzwischen weg (der andere Prozess malt oder hat aufgehört): einmal neu verbinden
                self._sicher_laufend(abbruch)
                r = stapel.enter_context(c.stream("POST", self.server.basis + "/completion", json=koerper,
                                                  headers=self.server.kopf))
            if r.status_code != 200:
                r.read()
                raise RuntimeError(f"llama-server: HTTP {r.status_code} {r.text[:300]}")
            for zeile in self._zeilen(r, abbruch):
                if not zeile.startswith("data:"):
                    continue
                daten = json.loads(zeile[5:].strip() or "{}")
                if "error" in daten:
                    raise RuntimeError(f"llama-server: {daten['error']}")
                if "prompt_progress" in daten:           # Fortschritt beim Einlesen: „tokens“ ist dort ein Platzhalter
                    continue
                for t in self._ids_pruefen(daten.get("tokens") or []):
                    yield t, daten
                if daten.get("stop"):
                    self._timings = daten.get("timings") or {}
                    slot = daten.get("id_slot")
                    if isinstance(slot, int) and not isinstance(slot, bool) and 0 <= slot < 64:
                        self._slot = slot
                    self._slot_wunsch = None
                    return

    def _strom(self, ids: list[int], max_tokens: int, sampler=None, denk_budget=None, prompt=None, abbruch=None):
        """Token-IDs wie Engine.generate_tokens: Stopp-Token, Kontextgrenze, Denk-Budget
        (nach `grenze` Denk-Token wird der Schluss eingefügt und weitergeschrieben)."""
        werte = _sampler_werte(sampler)
        stop = set(self.tokenizer.stop_ids)
        if len(ids) + 1 > self.n_ctx:
            raise RuntimeError("prompt does not fit into the context window")
        if denk_budget:
            grenze, auf, zu, drin = denk_budget
            gedacht, zuletzt = 0, []
        erzeugt: list[int] = []
        t0 = time.time()
        self._erstes = None
        while True:
            rest = min(max_tokens - len(erzeugt), self.n_ctx - len(ids) - len(erzeugt) - 1)
            if rest <= 0:
                break
            budget_voll = gestoppt = False
            nachlauf = 0
            ab = {} if abbruch is None else {"abbruch": abbruch}
            for tid, _ in self._anfrage(prompt if prompt is not None else ids + erzeugt, rest, werte, **ab):
                if gestoppt:                         # bis zur Schluss-Nachricht lesen: dort stehen die timings –
                    nachlauf += 1                    # schreibt der Server weiter (Stopp für ihn kein Ende): abbrechen
                    if nachlauf > NACHLAUF_MAX:
                        break
                    continue
                if self._erstes is None:
                    self._erstes = time.time() - t0
                if tid in stop:
                    gestoppt = True
                    continue
                erzeugt.append(tid)
                self._keys = ids + erzeugt
                yield tid
                if denk_budget:
                    zuletzt = (zuletzt + [tid])[-len(auf):]
                    if not drin and zuletzt == auf:
                        drin, gedacht = True, 0
                    elif drin and tid == zu[0]:
                        drin = False
                    elif drin:
                        gedacht += 1
                        if gedacht >= grenze:
                            budget_voll = True
                            break
            if gestoppt or not budget_voll or (abbruch is not None and abbruch()):
                break
            for t in zu:                             # Denken schließen, dann geht die Antwort weiter
                erzeugt.append(t)
                yield t
            denk_budget = None
        return erzeugt

    def chat(self, messages, max_tokens: int = 512, sampler=None, abbruch=None, **kw):
        """Wie Engine.chat: Textstücke; danach stehen die erzeugten IDs in last_ids. `abbruch()` True beendet
        Start, Einlesen und Antwort (ohne Fehler, wie im eigenen Motor)."""
        from ggufengine.tokenizer import StreamDecoder
        bild = any(getattr(m, "images", None) for m in messages)
        if bild and not self.vision:
            raise RuntimeError("Dieses Modell sieht über llama.cpp keine Bilder (keine mmproj-Datei im Ordner)")
        self._sicher_laufend(abbruch)
        if bild:
            ids, prompt = self._bild_prompt(messages)
        else:
            ids, prompt = self.chat_format.encode(messages, add_generation_prompt=True), None
        self.last_cached = self._gemeinsam(ids)
        budget = None
        marken = self.chat_format.denk_marken() if self.chat_format.thinking else None
        if self.denk_budget and marken and prompt is None:   # mit Bild ein Durchgang: kein Weiterschreiben
            budget = (self.denk_budget, marken[0], marken[1], self.chat_format.opens_thinking)
        dec = StreamDecoder(self.tokenizer)
        self.last_ids = []
        self._keys = list(ids)
        t0 = time.time()
        try:
            for tid in self._strom(ids, max_tokens, sampler, budget, prompt, abbruch):
                self.last_ids.append(tid)
                if s := dec.push(tid):
                    yield s
            if tail := dec.flush():
                yield tail
        finally:
            zeiten = getattr(self, "_timings", {}) or {}
            eingabe = len(ids)
            if prompt is not None:                   # ein Bild ist hier nur ein Platzhalter: der Server kennt die Länge
                eingabe = max(eingabe, _zahl(zeiten.get("cache_n")) + _zahl(zeiten.get("prompt_n")))
            self._pos = eingabe + len(self.last_ids)
            # mit Bild zerlegt der Server den Text selbst: die eigenen Token sagen dann nichts über seinen Cache
            self._keys = [] if prompt is not None else self._keys[:self._pos]
            if "cache_n" in zeiten:
                self.last_cached = int(zeiten["cache_n"])
            gesamt = time.time() - t0
            self.last_stats = dict(prompt_tokens=eingabe, generated=len(self.last_ids), seconds=gesamt,
                                   prefill_seconds=float(zeiten.get("prompt_ms", 0)) / 1000,
                                   decode_seconds=max(float(zeiten.get("predicted_ms", 0)) / 1000, 1e-9),
                                   vorgeschlagen=_zahl(zeiten.get("draft_n")),
                                   angenommen=_zahl(zeiten.get("draft_n_accepted")))

    def vorlesen(self, messages, abbruch=None) -> int:
        """Liest `messages` in den Cache des Servers (n_predict 0), ohne zu antworten."""
        if any(getattr(m, "images", None) for m in messages):
            return 0                                 # mit Bild liest erst die nächste Antwort ein
        ids = self.chat_format.encode(messages, add_generation_prompt=False)
        if not ids or (abbruch is not None and abbruch()) or self._aus:
            return 0
        self._sicher_laufend(abbruch)
        vorher = self._gemeinsam(ids)
        for _ in self._anfrage(ids, 0, {}, abbruch=abbruch):
            pass
        if getattr(self, "_abgebrochen", False):     # wie weit der Server kam, ist unbekannt
            self._keys, self._pos = list(ids[:vorher]), vorher
            return 0
        self._keys, self._pos = list(ids), len(ids)
        return len(ids) - vorher

    # -- Vergleich mit dem eigenen Motor -----------------------------------------------
    def gierig(self, ids: list[int], n: int, n_probs: int = 5) -> dict:
        """Greedy-Antwort auf `ids` ohne Präfix-Cache: Token, die besten Kandidaten je Schritt
        (Wahrscheinlichkeiten nach llama.cpp) und die Zeiten des Servers."""
        import httpx
        self._sicher_laufend()
        koerper = {"prompt": list(ids), "n_predict": int(n), "stream": False, "cache_prompt": False,
                   "return_tokens": True, "n_probs": int(n_probs), "temperature": 0.0, "top_k": 1,
                   "dry_multiplier": 0.0, "repeat_penalty": 1.0}
        with httpx.Client(timeout=httpx.Timeout(LESE_ZEIT_S, connect=10.0), trust_env=False) as c:
            r = c.post(self.server.basis + "/completion", json=koerper, headers=self.server.kopf)
        if r.status_code != 200:
            raise RuntimeError(f"llama-server: HTTP {r.status_code} {r.text[:300]}")
        daten = r.json()
        tokens = self._ids_pruefen(daten.get("tokens") or [])
        stop = set(self.tokenizer.stop_ids)
        if (ende := next((i for i, t in enumerate(tokens) if t in stop), None)) is not None:
            tokens = tokens[:ende]
        kandidaten = [[(int(x.get("id", -1)), float(x.get("logprob", 0.0))) for x in (p.get("top_logprobs") or [])]
                      for p in (daten.get("completion_probabilities") or [])]
        self.reset()
        return {"tokens": tokens, "kandidaten": kandidaten[:len(tokens)], "timings": dict(daten.get("timings") or {})}
