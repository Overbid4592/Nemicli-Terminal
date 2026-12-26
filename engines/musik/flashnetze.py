"""flashnetze.py – die Netze von ACE Music V1 Flash in PyTorch.

    Planer        Qwen3.5-Sprachmodell (2B), dessen mittlere acht Schichten zweimal laufen (32 Besuche, 24 Schichten)
    Turm          dieselben Schichten über eine ganze Folge: die zwei Textleser (kausal) und das Rückgrat des DiT
    DiT           Flow-Matching: Musik-Codes, Beschreibung und Liedtext -> Latents (25 je Sekunde, 128 Kanäle)
    Klangdecoder  Latents -> Spektrum je Kanal -> 48 kHz Stereo

Die Qwen3.5-Schichten rechnet der GGUF-Motor (ggufengine.models.qwen35); hier kommen nur die Gewichte aus
safetensors dazu. Rechenweg nach dem Code von ACE-Music/ACE-Music-V1-Flash (Apache-2.0), siehe LIZENZ.txt.
"""
from __future__ import annotations

import json
import math
import mmap
import struct
from pathlib import Path

import torch
import torch.nn.functional as F

from ggufengine.models import common as _C
from ggufengine.models.qwen35 import MRoPE, _AttentionLayer, _Block, _GatedDeltaNetLayer

EPS = 1e-6
_DTYPES = {"BF16": torch.bfloat16, "F16": torch.float16, "F32": torch.float32}


class Gewichte:
    """Eine safetensors-Datei: Tensoren einzeln lesen (auch hinter 4 GB) und auf das Gerät legen."""

    def __init__(self, pfad: Path):
        self.pfad = Path(pfad)
        self._f = open(self.pfad, "rb")
        try:
            n = struct.unpack("<Q", self._f.read(8))[0]
            self.kopf = json.loads(self._f.read(n))
            self.kopf.pop("__metadata__", None)
            self._start = 8 + n
            self._karte = mmap.mmap(self._f.fileno(), 0, access=mmap.ACCESS_READ)
        except BaseException:
            self._f.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        self._karte.close()
        self._f.close()

    def __contains__(self, name: str) -> bool:
        return name in self.kopf

    def form(self, name: str) -> tuple:
        return tuple(self.kopf[name]["shape"])

    def tensor(self, name: str, geraet="cpu", dtype=None) -> torch.Tensor:
        e = self.kopf[name]
        von, bis = (self._start + x for x in e["data_offsets"])
        t = torch.frombuffer(bytearray(self._karte[von:bis]), dtype=_DTYPES[e["dtype"]]).reshape(e["shape"])
        return t.to(device=geraet, dtype=dtype or t.dtype)


class _Lader:
    """Gibt die Gewichte unter den Namen heraus, die die Schichten des GGUF-Motors erwarten. Jede Matrix wird
    einmal geladen: mehrere Besuche einer Schicht teilen sie sich."""

    _NAMEN = {
        "attn_qkv": "linear_attn.in_proj_qkv", "attn_gate": "linear_attn.in_proj_z",
        "ssm_beta": "linear_attn.in_proj_b", "ssm_alpha": "linear_attn.in_proj_a",
        "ssm_out": "linear_attn.out_proj", "ssm_norm": "linear_attn.norm", "ssm_conv1d": "linear_attn.conv1d",
        "attn_q": "self_attn.q_proj", "attn_k": "self_attn.k_proj", "attn_v": "self_attn.v_proj",
        "attn_output": "self_attn.o_proj", "attn_q_norm": "self_attn.q_norm", "attn_k_norm": "self_attn.k_norm",
        "attn_norm": "input_layernorm", "post_attention_norm": "post_attention_layernorm",
        "ffn_gate": "mlp.gate_proj", "ffn_up": "mlp.up_proj", "ffn_down": "mlp.down_proj",
    }
    _PLUS_EINS = ("attn_q_norm", "attn_k_norm", "attn_norm", "post_attention_norm")   # RMSNorm rechnet mit 1 + w
    kv_bits = 16

    def __init__(self, datei: Gewichte, vorsatz: str, geraet, dtype=torch.bfloat16):
        self.d, self.vorsatz = datei, vorsatz
        self.device, self.dtype = torch.device(geraet), dtype
        self._da: dict = {}

    def _name(self, name: str) -> tuple[str, str]:
        _, i, rest = name.split(".", 2)
        if rest == "ssm_a":
            return rest, f"{self.vorsatz}{i}.linear_attn.A_log"
        if rest == "ssm_dt.bias":
            return rest, f"{self.vorsatz}{i}.linear_attn.dt_bias"
        teil = rest.removesuffix(".weight")
        return teil, f"{self.vorsatz}{i}.{self._NAMEN.get(teil, teil)}.weight"

    def has(self, name: str) -> bool:
        return self._name(name)[1] in self.d

    def linear(self, name: str) -> _C.Linear:
        if name not in self._da:
            self._da[name] = _C.Linear(self.d.tensor(self._name(name)[1], self.device, self.dtype))
        return self._da[name]

    def norm(self, name: str) -> torch.Tensor:
        if name not in self._da:
            teil, voll = self._name(name)
            t = self.d.tensor(voll, self.device, torch.float32)
            if teil == "ssm_a":
                t = -t.exp()
            elif teil == "ssm_conv1d":
                t = t.squeeze(1)
            elif teil in self._PLUS_EINS:
                t = t + 1.0
            self._da[name] = t
        return self._da[name]


def _hp(cfg: dict) -> dict:
    return dict(n_heads=cfg["num_attention_heads"], n_kv_heads=cfg["num_key_value_heads"], head_dim=cfg["head_dim"],
                eps=cfg["rms_norm_eps"], conv_kernel=cfg["linear_conv_kernel_dim"], d_k=cfg["linear_key_head_dim"],
                d_v=cfg["linear_value_head_dim"], n_k_heads=cfg["linear_num_key_heads"],
                n_v_heads=cfg["linear_num_value_heads"])


def _rope(cfg: dict, geraet) -> MRoPE:
    r = cfg["rope_parameters"]
    return MRoPE(int(cfg["head_dim"] * r["partial_rotary_factor"]), float(r["rope_theta"]),
                 r.get("mrope_section", (11, 11, 10)), geraet)


def _pos3(pos: torch.Tensor) -> torch.Tensor:
    return pos.unsqueeze(1).expand(-1, 3)                      # Text und Ton: dieselbe Stelle auf allen drei Achsen


# ===========================================================================
#  Planer: das Sprachmodell mit Schleife
# ===========================================================================

KERN = range(8, 16)                    # diese Schichten laufen DURCHLAEUFE-mal
DURCHLAEUFE = 2
KONTEXT = 24576


class Planer:
    """Schreibt Token für Token. `_run`, `snapshot_state` und `restore_state` bedienen den GraphDecoder: ein
    Schritt läuft als aufgenommener CUDA-Graph. `auswahl` legt fest, welche Token Logits bekommen."""

    alle_logits = False

    def __init__(self, ordner: Path, geraet, n_ctx: int = KONTEXT):
        cfg = json.loads((ordner / "config.json").read_text(encoding="utf-8"))["text_config"]
        schleife = json.loads((ordner / "loop" / "config.json").read_text(encoding="utf-8"))
        self.device = torch.device(geraet)
        self.eps, self.n_ctx = cfg["rms_norm_eps"], min(n_ctx, KONTEXT)
        self.ortho = float(schleife["ortho_eps"]) if schleife.get("injection") == "orthoinj" else None
        hp, rope = _hp(cfg), _rope(cfg, self.device)
        besuche = [*range(KERN.start), *[i for _ in range(DURCHLAEUFE) for i in KERN],
                   *range(KERN.stop, cfg["num_hidden_layers"])]
        with Gewichte(ordner / "model.safetensors") as d:
            ld = _Lader(d, "model.language_model.layers.", self.device)
            self.blocks = []
            for i in besuche:                                 # eigener Zustand je Besuch, gemeinsame Gewichte
                mixer = (_AttentionLayer(ld, i, hp, rope, self.n_ctx) if ld.has(f"blk.{i}.attn_q.weight")
                         else _GatedDeltaNetLayer(ld, i, hp))
                self.blocks.append(_Block(ld, i, hp, mixer))
            self.tabelle = d.tensor("model.language_model.embed_tokens.weight", self.device)
            self.out_norm = d.tensor("model.language_model.norm.weight", self.device, torch.float32) + 1.0
        with Gewichte(ordner / "loop" / "weights.safetensors") as d:
            schritt = F.softplus(d.tensor("dt_bias", self.device, torch.float32))
            self.projektion = d.tensor("projection.weight", self.device)
            self.skala = schritt
            self.zerfall = torch.exp(-schritt * d.tensor("log_a", self.device, torch.float32).exp())
        breite = cfg["hidden_size"]
        g = torch.Generator(device="cpu").manual_seed(42)     # der Startzustand steht nicht in der Datei
        self.anfang = (torch.randn(KONTEXT, breite, generator=g) / math.sqrt(breite))[:self.n_ctx].to(
            self.device, torch.bfloat16)
        for b in self.blocks:
            if b.is_attn:
                b.mixer.cache.ensure(self.n_ctx)
        self.graph = _C.GraphDecoder(self, self.n_ctx) if self.device.type == "cuda" else None
        self.ids = self.kopf = None

    def auswahl(self, ids: torch.Tensor) -> None:
        """Nur diese Token bekommen Logits (in dieser Reihenfolge)."""
        if self.graph is not None:
            self.graph.leeren()
        self.ids = ids.to(self.device)
        self.kopf = self.tabelle.index_select(0, self.ids)

    def reset(self) -> None:
        for b in self.blocks:
            b.mixer.reset()

    def snapshot_state(self):
        return [b.mixer.snapshot() for b in self.blocks]

    def restore_state(self, snap) -> None:
        for b, s in zip(self.blocks, snap):
            b.mixer.restore(s)

    def _einspeisen(self, rest: torch.Tensor, neu: torch.Tensor) -> torch.Tensor:
        """Schleifengrenze: der abgeklungene Zustand ohne seinen Anteil in Richtung `neu`, dann `neu` dazu."""
        rest = rest * self.zerfall
        if self.ortho is not None:
            rest = rest - (rest * neu).sum(-1, keepdim=True) / (neu.square().sum(-1, keepdim=True) + self.ortho) * neu
        return rest + neu

    def _run(self, tok: torch.Tensor, pos_idx: torch.Tensor, kv_len: int) -> torch.Tensor:
        h = self.tabelle.index_select(0, tok).float()
        pos3, neu = _pos3(pos_idx), None
        for nr, blk in enumerate(self.blocks):
            wo = nr - KERN.start
            if 0 <= wo < DURCHLAEUFE * len(KERN) and wo % len(KERN) == 0:
                if wo == 0:
                    neu = F.linear(h.to(self.projektion.dtype), self.projektion).float() * self.skala
                h = self._einspeisen(self.anfang.index_select(0, pos_idx).float() if wo == 0 else h, neu)
            h = blk(h, pos_idx, kv_len, pos3)
        h = _C.rms_norm(h[-1:], self.out_norm, self.eps)
        return F.linear(h.to(self.kopf.dtype), self.kopf)[0].float()

    @torch.inference_mode()
    def lesen(self, tokens: list[int]) -> torch.Tensor:
        """Den Anfang von vorn lesen; Logits für das nächste Token."""
        if len(tokens) >= self.n_ctx:
            raise RuntimeError("Der Liedtext ist zu lang für dieses Modell.")
        self.reset()
        n, stueck = 0, 1024
        logits = None
        for i in range(0, len(tokens), stueck):
            teil = tokens[i:i + stueck]
            tok = torch.tensor(teil, dtype=torch.long, device=self.device)
            pos = torch.arange(n, n + len(teil), device=self.device)
            n += len(teil)
            logits = self._run(tok, pos, n)
        return logits

    @torch.inference_mode()
    def schritt(self, token: int, pos: int) -> torch.Tensor:
        if self.graph is not None:
            return self.graph(token, pos)
        return self._run(torch.tensor([token], device=self.device), torch.tensor([pos], device=self.device), pos + 1)


# ===========================================================================
#  Turm: ganze Folgen auf einmal
# ===========================================================================

class _Achtung:
    """Attention über die ganze Folge, kausal (Textleser) oder in beide Richtungen (DiT)."""

    def __init__(self, ld: _Lader, i: int, hp: dict, rope: MRoPE, kausal: bool):
        p = f"blk.{i}.attn_"
        self.H, self.Hkv, self.D, self.eps = hp["n_heads"], hp["n_kv_heads"], hp["head_dim"], hp["eps"]
        self.rope, self.kausal = rope, kausal
        self.q, self.k, self.v, self.o = (ld.linear(p + n + ".weight") for n in ("q", "k", "v", "output"))
        self.q_norm, self.k_norm = ld.norm(p + "q_norm.weight"), ld.norm(p + "k_norm.weight")

    def __call__(self, x: torch.Tensor, pos3: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        """(Ausgabe, gedrehte Abfragen (L, H, D))"""
        L = x.shape[0]
        q, tor = self.q(x).float().view(L, self.H, 2, self.D).unbind(2)
        k = self.k(x).float().view(L, self.Hkv, self.D)
        v = self.v(x).view(L, self.Hkv, self.D)
        q = self.rope(_C.rms_norm(q, self.q_norm, self.eps), pos3)
        k = self.rope(_C.rms_norm(k, self.k_norm, self.eps), pos3)
        qh, kh, vh = (t.transpose(0, 1).unsqueeze(0).to(v.dtype) for t in (q, k, v))
        o = F.scaled_dot_product_attention(qh, kh, vh, is_causal=self.kausal, enable_gqa=self.H != self.Hkv)
        o = o[0].transpose(0, 1).float() * torch.sigmoid(tor)
        return self.o(o.reshape(L, -1)), q


class Turm:
    """Qwen3.5-Schichten über eine Folge (L, Breite). `beidseitig` (DiT): Attention ohne Maske, und jede zweite
    Delta-Schicht liest von hinten. Ein „refiner“ (gelernte Schlüssel und Werte) wirkt nur auf die Ton-Zeilen."""

    def __init__(self, datei: Gewichte, vorsatz: str, norm: str, cfg: dict, geraet, beidseitig: bool = False):
        hp = _hp(cfg)
        self.eps, self.beidseitig, self.breite_q = cfg["rms_norm_eps"], beidseitig, hp["n_k_heads"] * hp["d_k"]
        ld, rope = _Lader(datei, vorsatz, geraet), _rope(cfg, geraet)
        self.blocks, self.refiner = [], {}
        for i in range(cfg["num_hidden_layers"]):
            attn = ld.has(f"blk.{i}.attn_q.weight")
            mixer = _Achtung(ld, i, hp, rope, not beidseitig) if attn else _GatedDeltaNetLayer(ld, i, hp)
            b = _Block(ld, i, hp, mixer)
            b.is_attn = attn
            self.blocks.append(b)
            if f"{vorsatz}{i}.refiner_key" in datei:
                H = hp["n_heads"] if attn else hp["n_k_heads"]
                s, w = (datei.tensor(f"{vorsatz}{i}.refiner_{t}", geraet).unflatten(-1, (H, -1)).transpose(0, 1)
                        for t in ("key", "value"))
                self.refiner[i] = (s, w, datei.tensor(f"{vorsatz}{i}.refiner_scale", geraet, torch.float32))
        self.norm = datei.tensor(norm, geraet, torch.float32) + 1.0

    def _delta(self, m: _GatedDeltaNetLayer, x: torch.Tensor, abfrage: bool) -> tuple:
        m.reset()
        aus, q = m(x), None
        if abfrage:                                           # Abfragen nach der Faltung, vor der Normierung
            roh = F.linear(x.to(m.qkv.w.dtype), m.qkv.w[:self.breite_q]).float().t().unsqueeze(0)
            q = F.conv1d(F.pad(roh, (m.K - 1, 0)), m.conv_w[:self.breite_q], groups=self.breite_q)
            q = F.silu(q)[0].t().reshape(len(x), m.Hk, m.Dk)
        return aus, q

    def __call__(self, h: torch.Tensor, ton_ab: int = 0) -> torch.Tensor:
        h = h.float()
        pos3 = _pos3(torch.arange(len(h), device=h.device))
        for i, b in enumerate(self.blocks):
            x, ref = _C.rms_norm(h, b.attn_norm, self.eps), self.refiner.get(i)
            if b.is_attn:
                aus, q = b.mixer(x, pos3)
            else:
                um = self.beidseitig and i % 2 == 1
                aus, q = self._delta(b.mixer, x.flip(0) if um else x, ref is not None)
                if um:
                    aus, q = aus.flip(0), None if q is None else q.flip(0)
            aus = aus.float()
            if ref is not None:
                s, w, staerke = ref
                dazu = F.scaled_dot_product_attention(q[ton_ab:].transpose(0, 1).to(s.dtype).contiguous(), s, w)
                aus = torch.cat([aus[:ton_ab], aus[ton_ab:] + staerke * dazu.transpose(0, 1).flatten(1).float()])
            h = h + aus
            h = h + _C.swiglu_mlp(_C.rms_norm(h, b.ffn_norm, self.eps), b.gate, b.up, b.down).float()
        return _C.rms_norm(h, self.norm, self.eps)


# ===========================================================================
#  DiT
# ===========================================================================

KANAELE = 128


def textleser(ordner: Path, art: str, ids: list[int], geraet) -> torch.Tensor:
    """Beschreibung (`prompt`) oder Liedtext (`lyrics`) mit ihrem Textleser lesen; er liegt nur dafür auf der Karte."""
    cfg = json.loads((ordner / "config.json").read_text(encoding="utf-8"))["text_tower"]
    with Gewichte(ordner / "weights.safetensors") as d:
        turm = Turm(d, f"{art}_encoder.transformer.layers.", f"{art}_encoder.norm.weight", cfg, geraet)
        tabelle = d.tensor(f"{art}_encoder.embed_tokens.weight")
    return turm(tabelle[torch.tensor(ids, dtype=torch.long)].to(geraet))


class DiT:
    def __init__(self, ordner: Path, geraet):
        cfg = json.loads((ordner / "config.json").read_text(encoding="utf-8"))
        if cfg["patch_size"] != 1:
            raise RuntimeError("Diese Fassung des Klangmodells wird nicht unterstützt (patch_size).")
        self.shift = float(cfg["sampler"]["shift"])
        with Gewichte(ordner / "weights.safetensors") as d:
            t = lambda n, **k: d.tensor("model." + n, geraet, **k)                      # noqa: E731
            lin = lambda n, bias=True: _C.Linear(t(n + ".weight"), t(n + ".bias") if bias else None)   # noqa: E731
            self.turm = Turm(d, "model.transformer.layers.", "model.final_norm.weight", cfg["tower"], geraet, True)
            self.stille = d.tensor("silence_latents", geraet)[0]
            self.ziel, self.quelle, self.kopf = lin("target_proj"), lin("src_proj"), lin("flow_head")
            self.beschreibung, self.liedtext = lin("prompt_proj"), lin("lyric_proj")
            self.zeit1, self.zeit2 = lin("t_embed.mlp.0"), lin("t_embed.mlp.2")
            self.ein = _C.Linear(t("proj_in.weight")[:, :, 0], t("proj_in.bias"))
            self.aus = _C.Linear(t("proj_out.weight")[:, :, 0].t().contiguous(), t("proj_out.bias"))
            self.maske, self.takt = t("embeddings.mask_embed.weight"), t("embeddings.time_embed.weight")
            self.codes = t("embeddings.ace_music_token_embed.weight")
            self.codes_proj = lin("embeddings.ace_music_token_proj", bias=False)
            self.stimme = t("vocal_ref_encoder.null_token")[0]

    def vorbereiten(self, codes: list[int], text: torch.Tensor, lied: torch.Tensor) -> None:
        """Alles, was über die Schritte gleich bleibt. Eine ungerade Länge bekommt eine Zeile Stille dazu."""
        n = len(codes)
        self.n, self.voll = n, n + n % 2
        dev = self.stille.device
        c = torch.tensor([*codes, *codes[-1:] * (n % 2)], dtype=torch.long, device=dev)
        self.src = self.stille.repeat(-(-self.voll // len(self.stille)), 1)[:self.voll]
        stelle = torch.arange(self.voll, device=dev)
        marken = torch.where(stelle % 5 == 0, (stelle // 5 + 1).clamp_max(len(self.takt) - 1), 0)
        self.fest = torch.cat([self.quelle(self.src), self.maske[(stelle < n).long()], self.takt[marken]], dim=-1)
        self.musik = self.codes_proj(self.codes[c]).float()
        self.vorn = torch.cat([self.beschreibung(text), self.liedtext(lied), self.stimme]).float()

    def _zeit(self, t: float) -> torch.Tensor:
        dev = self.stille.device
        f = torch.exp(-math.log(10000.0) * torch.arange(128, dtype=torch.float32, device=dev) / 128) * t
        return self.zeit2(F.silu(self.zeit1(torch.cat([f.cos(), f.sin()])[None]))).float()

    def __call__(self, x: torch.Tensor, t: float) -> torch.Tensor:
        """Geschwindigkeit für x (n, 128) zur Zeit t (1 = Rauschen)."""
        x = torch.cat([x, self.src[self.n:]])
        ton = self.ein(torch.cat([self.ziel(x), self.fest], dim=-1)).float() + self.musik
        h = self.turm(torch.cat([self.vorn, self._zeit(t), ton]), ton_ab=len(self.vorn) + 1)
        return self.kopf(self.aus(h[-self.voll:])).float()[:self.n]


# ===========================================================================
#  Klangdecoder
# ===========================================================================

FFT, SPRUNG, JE_LATENT = 4096, 480, 1920
STUECK, UEBERLAPP = 128, 32                  # Latents je Rechenstück und gemeinsame Latents zweier Stücke
_STUFEN = ((2, 2), (2, 2), (1, 2), (1, 2), (1, 4), (1, 2), (1, 2))      # (Zeit, Frequenz) je Stufe


class Klangdecoder:
    def __init__(self, ordner: Path, geraet):
        cfg = json.loads((ordner / "config.json").read_text(encoding="utf-8"))
        self.C0 = cfg["width"]
        self.geraet = torch.device(geraet)
        dtype = torch.float16 if self.geraet.type == "cuda" else torch.float32
        self.w: dict[str, torch.Tensor] = {}
        with Gewichte(ordner / "weights.safetensors") as d:
            for n in d.kopf:
                t = d.tensor(n)
                if t.ndim == 4:                               # Datei: (aus, kh, kb, ein)
                    t = t.permute(3, 0, 1, 2) if "transposed_conv" in n else t.permute(0, 3, 1, 2)
                self.w[n] = t.contiguous().to(self.geraet, dtype)
        self.dtype = dtype
        self.fenster = torch.hann_window(FFT, device=self.geraet)

    def _snake(self, x: torch.Tensor, name: str) -> torch.Tensor:
        form = (1, -1, 1) if x.ndim == 3 else (1, 1, 1, -1)
        y = torch.sin(x * self.w[name + ".alpha"].view(form))
        return y.mul_(y).mul_(self.w[name + ".inverse_beta"].view(form)).add_(x)

    def _punkt(self, x: torch.Tensor, name: str) -> torch.Tensor:
        """1×1-Faltung."""
        g = self.w[name + ".weight"]
        return (F.conv1d(x, g.unsqueeze(-1), self.w[name + ".bias"]) if x.ndim == 3
                else F.conv2d(x, g[..., None, None], self.w[name + ".bias"]))

    def _block(self, x: torch.Tensor, name: str, stufe: tuple[int, int] = (1, 1)) -> torch.Tensor:
        kurz = self._punkt(x, name + ".projection") if name + ".projection.weight" in self.w else x
        if stufe != (1, 1):
            kurz = F.interpolate(kurz, scale_factor=stufe, mode="nearest")
        x = F.conv2d(self._snake(x, name + ".act"), self.w[name + ".conv1.weight"], self.w[name + ".conv1.bias"],
                     padding=1)
        g = self.w[name + ".transposed_conv.weight"]
        rand = tuple((g.shape[2 + i] - stufe[i]) // 2 for i in (0, 1))
        x = F.conv_transpose2d(self._snake(x, name + ".act"), g, self.w[name + ".transposed_conv.bias"], stride=stufe,
                               padding=rand)
        return x[:, :, :kurz.shape[2], :kurz.shape[3]] + kurz

    def _stueck(self, z: torch.Tensor) -> torch.Tensor:
        """Latents (T, 128) -> Ton (2, T·1920)."""
        x = z.t().unsqueeze(0).to(self.dtype)
        p = "bottleneck_block."
        y = self._punkt(self._snake(x, p + "act"), p + "conv1")
        y = self._punkt(self._snake(y, p + "act2"), p + "conv2") + self._punkt(x, p + "shortcut")
        y = y.reshape(1, 8 * self.C0, 8, -1).permute(0, 1, 3, 2)
        spektren = []
        for kanal in self._block(y, "pre_split_block").chunk(2, dim=1):
            for i, stufe in enumerate(_STUFEN):
                kanal = self._block(kanal, f"decoder_stream.{i}", stufe)
            spektren.append(F.conv2d(kanal, self.w["output_conv.weight"], self.w["output_conv.bias"], padding=3))
        s = torch.cat(spektren).float()
        s = F.pad(torch.complex(s[:, 0], s[:, 1]).transpose(1, 2), (0, 0, 0, 1))      # ohne die höchste Frequenz
        laenge = len(z) * JE_LATENT
        return torch.istft(s, FFT, SPRUNG, FFT, self.fenster, center=True, length=laenge + SPRUNG // 2)[:, :laenge]

    @torch.inference_mode()
    def dekodieren(self, z: torch.Tensor, je_stueck=None) -> torch.Tensor:
        """Latents (T, 128) -> Ton (2, T·1920) im RAM. `je_stueck(i, n)` vor jedem Stück."""
        n = len(z)
        letzter = max(0, n - STUECK)
        starts = [*range(0, letzter, STUECK - UEBERLAPP), letzter]
        teile, bis = [], 0
        for i, start in enumerate(starts):
            ende = min(n, start + STUECK)
            fertig = ende if start == letzter else ende - UEBERLAPP // 2
            if fertig <= bis:
                continue
            if je_stueck:
                je_stueck(i, len(starts))
            ton = self._stueck(z[start:ende])
            teile.append(ton[:, (bis - start) * JE_LATENT:(fertig - start) * JE_LATENT].cpu())
            bis = fertig
        return torch.cat(teile, dim=1)
