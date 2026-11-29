"""
umt5st.py - umT5-XXL-Encoder aus einer .safetensors-Datei (Hugging-Face-/ComfyUI-Namen) für den Video-Motor.

Gewichte als fp16/bf16/fp32 oder als ComfyUI-int8 („comfy_quant“: int8_tensorwise, Maßstab je Zeile, optional
„convrot“). ConvRot speichert jede Matrix gedreht: W_gedreht = W·Hᵀ in Gruppen zu `convrot_groupsize` Spalten,
H = normierte reguläre Hadamard-Matrix (Kronecker-Potenz der 4×4-Grundmatrix, symmetrisch, H·H = 1). Gerechnet
wird mit gedrehter Eingabe: x·Wᵀ = (x·H)·W_gedrehtᵀ – die int8-Matrix bleibt gepackt auf der Karte.
Ein eingebautes SentencePiece-Modell („spiece_model“) wird zum Tokenizer (wie die Umwandlung von Hugging Face).
"""

from __future__ import annotations

import json
import struct
from pathlib import Path

# Hugging-Face-Namen -> Namen des Encoders in video.UmT5
_BLOCK = {"layer.0.SelfAttention.q.weight": "attn_q.weight", "layer.0.SelfAttention.k.weight": "attn_k.weight",
          "layer.0.SelfAttention.v.weight": "attn_v.weight", "layer.0.SelfAttention.o.weight": "attn_o.weight",
          "layer.0.SelfAttention.relative_attention_bias.weight": "attn_rel_b.weight",
          "layer.0.layer_norm.weight": "attn_norm.weight", "layer.1.layer_norm.weight": "ffn_norm.weight",
          "layer.1.DenseReluDense.wi_0.weight": "ffn_gate.weight", "layer.1.DenseReluDense.wi_1.weight": "ffn_up.weight",
          "layer.1.DenseReluDense.wo.weight": "ffn_down.weight"}
_MERKMAL = ("shared.weight", "encoder.block.0.layer.0.SelfAttention.q.weight")
_KOPF_MAX = 64 * 1024 * 1024
_HADAMARD: dict = {}


def kopf(pfad: Path) -> dict:
    """Kopf einer safetensors-Datei (Name -> dtype, shape, data_offsets), ohne die Daten zu lesen."""
    with open(pfad, "rb") as f:
        n = struct.unpack("<Q", f.read(8))[0]
        if not 0 < n <= _KOPF_MAX:
            raise ValueError("ungültiger safetensors-Kopf")
        k = json.loads(f.read(n))
    k.pop("__metadata__", None)
    return k


def ist_umt5(pfad: Path) -> bool:
    """Ein T5/umT5-Encoder in Hugging-Face-Namen (am Kopf erkannt)."""
    try:
        k = kopf(pfad)
    except (OSError, ValueError, struct.error):
        return False
    return all(m in k for m in _MERKMAL)


def hat_tokenizer(pfad: Path) -> bool:
    try:
        return "spiece_model" in kopf(pfad)
    except (OSError, ValueError, struct.error):
        return False


def hadamard(gs: int, device=None, dtype=None):
    """Normierte reguläre Hadamard-Matrix der Größe gs (Potenz von 4) – symmetrisch und ihre eigene Inverse."""
    import torch
    schluessel = (gs, str(device), dtype)
    if (h := _HADAMARD.get(schluessel)) is not None:
        return h
    if gs < 4 or gs & (gs - 1) or (gs.bit_length() - 1) % 2:
        raise ValueError(f"ConvRot-Gruppe muss eine Potenz von 4 sein, nicht {gs}")
    h4 = torch.tensor([[1, 1, 1, -1], [1, 1, -1, 1], [1, -1, 1, 1], [-1, 1, 1, 1]], dtype=torch.float32)
    h = h4
    while h.shape[0] < gs:
        h = torch.kron(h, h4)
    h = (h / gs ** 0.5).to(device=device, dtype=dtype or torch.float32)
    _HADAMARD[schluessel] = h
    return h


class I8:
    """int8-Matrix mit Maßstab je Zeile, ggf. gedreht gespeichert (gs > 0). Aufruf wie eine Linear-Schicht,
    `zeilen` holt Zeilen entpackt und zurückgedreht (Einbettung)."""

    def __init__(self, q, s, gs: int):
        self.q, self.s, self.gs = q, s, int(gs or 0)          # q: int8 (aus, ein), s: float32 (aus, 1)
        self.n_out, self.n_in = q.shape

    def _drehen(self, x):
        if not self.gs:
            return x
        h = hadamard(self.gs, x.device, x.dtype)
        return (x.reshape(*x.shape[:-1], x.shape[-1] // self.gs, self.gs) @ h).reshape(x.shape)

    def __call__(self, x):
        import torch.nn.functional as F
        w = self.q.to(x.dtype) * self.s.to(x.dtype)          # erst skalieren: kein Überlauf in fp16
        return F.linear(self._drehen(x), w)

    def zeilen(self, ids, dtype):
        import torch
        idx = torch.as_tensor(ids, dtype=torch.long, device=self.q.device)
        return self._drehen(self.q[idx].to(dtype) * self.s[idx].to(dtype))

    def kopie(self, verschieben):
        return I8(verschieben(self.q), verschieben(self.s), self.gs)


def _quant(roh) -> dict:
    return json.loads(bytes(roh.tolist()).decode("utf-8"))


def laden(pfad: Path, dtype) -> dict:
    """Encoder-Gewichte unter den Namen von video.UmT5 (+ __meta__). int8 bleibt gepackt (I8)."""
    import torch
    from safetensors import safe_open
    sd: dict = {}
    with safe_open(str(pfad), framework="pt", device="cpu") as f:
        namen = set(f.keys())
        if not all(m in namen for m in _MERKMAL):
            raise RuntimeError(f"{pfad.name}: kein umT5-Encoder (shared.weight / encoder.block.* fehlen)")
        n_layer = 1 + max(int(k.split(".")[2]) for k in namen if k.startswith("encoder.block."))

        def gewicht(name: str):
            t = f.get_tensor(name)
            basis = name[:-len(".weight")]
            if basis + ".comfy_quant" in namen:
                art = _quant(f.get_tensor(basis + ".comfy_quant"))
                if art.get("format") != "int8_tensorwise" or t.dtype != torch.int8:
                    raise RuntimeError(f"{pfad.name}: Quantisierung {art.get('format')!r} wird nicht unterstützt "
                                       "(nur int8_tensorwise)")
                s = f.get_tensor(basis + ".weight_scale").float().reshape(-1, 1)
                gs = int(art.get("convrot_groupsize") or 0) if art.get("convrot") else 0
                if gs and t.shape[1] % gs:
                    raise RuntimeError(f"{pfad.name}: {name} passt nicht zur ConvRot-Gruppe {gs}")
                return I8(t, s, gs)
            if t.dtype not in (torch.float16, torch.bfloat16, torch.float32):
                raise RuntimeError(f"{pfad.name}: {name} hat den Typ {t.dtype} – unterstützt: int8 (ComfyUI), "
                                   "fp16, bf16, fp32")
            return t.to(dtype)

        sd["token_embd.weight"] = gewicht("shared.weight")
        sd["enc.output_norm.weight"] = gewicht("encoder.final_layer_norm.weight")
        for i in range(n_layer):
            for hf, eigen in _BLOCK.items():
                name = f"encoder.block.{i}.{hf}"
                if name in namen:
                    sd[f"enc.blk.{i}.{eigen}"] = gewicht(name)
        rel = sd.get("enc.blk.0.attn_rel_b.weight")
        q0 = sd["enc.blk.0.attn_q.weight"]
        breite = q0.n_out if isinstance(q0, I8) else q0.shape[0]
        n_head = int(rel.shape[1]) if rel is not None else 64
        sd["__meta__"] = {"n_layer": n_layer, "n_head": n_head, "d_kv": breite // n_head,
                          "buckets": int(rel.shape[0]) if rel is not None else 32, "eps": 1e-6}
    return sd


# ---------------------------------------------------------------------------
#  Tokenizer aus dem eingebauten SentencePiece-Modell (Protobuf ModelProto)
# ---------------------------------------------------------------------------

def _varint(b: bytes, i: int) -> tuple[int, int]:
    wert = schieb = 0
    while True:
        c = b[i]
        i += 1
        wert |= (c & 0x7F) << schieb
        if c < 0x80:
            return wert, i
        schieb += 7
        if schieb > 63:
            raise ValueError("Varint zu lang")


def _felder(b: bytes):
    """(Feldnummer, Wert) einer Protobuf-Nachricht; Wert: int (Varint), bytes (Länge) oder float (32 bit)."""
    i = 0
    while i < len(b):
        k, i = _varint(b, i)
        nr, typ = k >> 3, k & 7
        if typ == 0:
            v, i = _varint(b, i)
        elif typ == 2:
            n, i = _varint(b, i)
            v, i = b[i:i + n], i + n
        elif typ == 5:
            v, i = struct.unpack("<f", b[i:i + 4])[0], i + 4
        elif typ == 1:
            v, i = b[i:i + 8], i + 8
        else:
            raise ValueError(f"Protobuf-Typ {typ} unbekannt")
        yield nr, v


def spm_lesen(roh: bytes) -> dict:
    """Vokabular [(Stück, Wert)], unk_id, byte_fallback, precompiled_charsmap, add_dummy_prefix."""
    vokabular, aus = [], {"unk_id": 0, "byte_fallback": False, "charsmap": b"", "dummy_prefix": True}
    for nr, v in _felder(roh):
        if nr == 1:                                            # SentencePiece
            stueck, wert = "", 0.0
            for n2, v2 in _felder(v):
                if n2 == 1:
                    stueck = v2.decode("utf-8")
                elif n2 == 2:
                    wert = float(v2)
            vokabular.append((stueck, wert))
        elif nr == 2:                                          # TrainerSpec
            for n2, v2 in _felder(v):
                if n2 == 40:
                    aus["unk_id"] = int(v2)
                elif n2 == 35:
                    aus["byte_fallback"] = bool(v2)
        elif nr == 3:                                          # NormalizerSpec
            for n2, v2 in _felder(v):
                if n2 == 2:
                    aus["charsmap"] = bytes(v2)
                elif n2 == 3:
                    aus["dummy_prefix"] = bool(v2)
    aus["vokabular"] = vokabular
    return aus


def tokenizer(pfad: Path):
    """Funktion Text -> ids (mit </s> am Ende) aus dem eingebauten spiece_model."""
    from safetensors import safe_open
    from tokenizers import Regex, Tokenizer, models, normalizers, pre_tokenizers
    with safe_open(str(pfad), framework="pt", device="cpu") as f:
        roh = bytes(f.get_tensor("spiece_model").numpy().tobytes())
    spm = spm_lesen(roh)
    tok = Tokenizer(models.Unigram(spm["vokabular"], unk_id=spm["unk_id"], byte_fallback=spm["byte_fallback"]))
    teile = [normalizers.Strip(left=False, right=True), normalizers.Replace(Regex(" {2,}"), "▁")]
    if spm["charsmap"]:
        teile.insert(0, normalizers.Precompiled(spm["charsmap"]))
    tok.normalizer = normalizers.Sequence(teile)
    tok.pre_tokenizer = pre_tokenizers.Metaspace(replacement="▁",
                                                 prepend_scheme="always" if spm["dummy_prefix"] else "never")
    eos = next((i for i, (s, _) in enumerate(spm["vokabular"]) if s == "</s>"), 1)
    return lambda text: tok.encode(text, add_special_tokens=False).ids + [eos]
