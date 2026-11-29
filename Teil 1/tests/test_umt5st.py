"""umT5-Encoder aus safetensors (engines/umt5st.py): ComfyUI-int8 mit ConvRot rechnet wie das Original,
eingebauter SentencePiece-Tokenizer, Einbindung in den Video-Motor."""
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import torch
from safetensors.torch import save_file

R = Path(__file__).resolve().parent.parent
for d in ("", "core", "engines", "tools", "tests"):
    if str(R / d) not in sys.path:
        sys.path.insert(0, str(R / d))

import umt5st as U  # noqa: E402
import video  # noqa: E402


def _quant(w: torch.Tensor, gs: int):
    """Wie ComfyUI (comfy-model-tools, absmax): drehen W·Hᵀ in Gruppen, int8 je Zeile."""
    h = U.hadamard(gs) if gs else None
    wr = (w.reshape(w.shape[0], -1, gs) @ h.T).reshape(w.shape) if gs else w
    s = (wr.abs().amax(dim=1, keepdim=True) / 127.0).clamp(min=1e-30)
    return (wr / s).round().clamp(-127, 127).to(torch.int8), s.float()


def _cq(gs: int):
    cfg = {"format": "int8_tensorwise", "convrot": True, "convrot_groupsize": gs} if gs else \
        {"format": "int8_tensorwise"}
    return torch.tensor(list(__import__("json").dumps(cfg).encode()), dtype=torch.uint8)


def _pb_feld(nr: int, typ: int, wert) -> bytes:
    def varint(v):
        out = b""
        while True:
            b, v = v & 0x7F, v >> 7
            out += bytes([b | (0x80 if v else 0)])
            if not v:
                return out
    if typ == 2:
        return varint(nr << 3 | 2) + varint(len(wert)) + wert
    if typ == 5:
        return varint(nr << 3 | 5) + struct.pack("<f", wert)
    return varint(nr << 3) + varint(wert)


def _spm(stuecke) -> bytes:
    roh = b"".join(_pb_feld(1, 2, _pb_feld(1, 2, s.encode()) + _pb_feld(2, 5, w)) for s, w in stuecke)
    roh += _pb_feld(2, 2, _pb_feld(40, 0, 2) + _pb_feld(35, 0, 0))       # unk_id 2, ohne byte_fallback
    return roh + _pb_feld(3, 2, _pb_feld(3, 0, 1))                        # add_dummy_prefix


STUECKE = [("<pad>", 0.0), ("</s>", 0.0), ("<unk>", 0.0), ("▁hello", -1.0), ("▁world", -1.0), ("▁", -2.0)]


def _encoder_datei(pfad: Path, gs: int = 16, d: int = 64, ff: int = 128, vokabular: int = 12):
    torch.manual_seed(0)
    t = {}

    def lin(name, aus, ein):
        q, s = _quant(torch.randn(aus, ein) * 0.05, gs)
        t[name + ".weight"], t[name + ".weight_scale"], t[name + ".comfy_quant"] = q, s, _cq(gs)

    lin("shared", vokabular, d)
    p = "encoder.block.0."
    for n in "qkvo":
        lin(p + f"layer.0.SelfAttention.{n}", d, d)
    t[p + "layer.0.SelfAttention.relative_attention_bias.weight"] = torch.randn(32, 4).half()
    t[p + "layer.0.layer_norm.weight"] = torch.ones(d).half()
    t[p + "layer.1.layer_norm.weight"] = torch.ones(d).half()
    lin(p + "layer.1.DenseReluDense.wi_0", ff, d)
    lin(p + "layer.1.DenseReluDense.wi_1", ff, d)
    lin(p + "layer.1.DenseReluDense.wo", d, ff)
    t["encoder.final_layer_norm.weight"] = torch.ones(d).half()
    t["spiece_model"] = torch.tensor(list(_spm(STUECKE)), dtype=torch.uint8)
    save_file(t, str(pfad))
    return pfad


class Rechnen(unittest.TestCase):
    def test_hadamard_wie_comfyui(self):
        h = U.hadamard(64)
        self.assertTrue(torch.allclose(h, h.T))
        self.assertTrue(torch.allclose(h @ h, torch.eye(64), atol=1e-5))
        h4 = torch.tensor([[1, 1, 1, -1], [1, 1, -1, 1], [1, -1, 1, 1], [-1, 1, 1, 1]], dtype=torch.float32)
        self.assertTrue(torch.allclose(U.hadamard(16), torch.kron(h4, h4) / 4))
        with self.assertRaises(ValueError):
            U.hadamard(128)                                        # keine Potenz von 4

    def test_int8_convrot_rechnet_wie_das_original(self):
        torch.manual_seed(1)
        w = torch.randn(24, 64)
        x = torch.randn(5, 64)
        for gs in (16, 0):
            q, s = _quant(w, gs)
            m = U.I8(q, s, gs)
            cos = torch.nn.functional.cosine_similarity
            self.assertGreater(cos(m(x).flatten(), (x @ w.T).flatten(), dim=0).item(), 0.999, gs)
            self.assertGreater(cos(m.zeilen([3, 7], torch.float32).flatten(), w[[3, 7]].flatten(), dim=0).item(),
                               0.999, gs)
        q, s = _quant(w, 16)
        falsch = U.I8(q, s, 0)                                     # ohne Zurückdrehen: falsch
        self.assertLess(torch.nn.functional.cosine_similarity(falsch(x).flatten(), (x @ w.T).flatten(),
                                                              dim=0).item(), 0.9)


class Datei(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.d = Path(self.t.name)

    def test_laden_und_kodieren(self):
        p = _encoder_datei(self.d / "umt5_int8.safetensors")
        self.assertTrue(U.ist_umt5(p) and U.hat_tokenizer(p))
        sd = U.laden(p, torch.float32)
        self.assertEqual(sd["__meta__"], {"n_layer": 1, "n_head": 4, "d_kv": 16, "buckets": 32, "eps": 1e-6})
        self.assertIsInstance(sd["enc.blk.0.ffn_gate.weight"], U.I8)
        out = video.UmT5(sd)(U.tokenizer(p)("hello world"), torch.float32)
        self.assertEqual(tuple(out.shape), (3, 64))
        self.assertTrue(torch.isfinite(out).all())

    def test_tokenizer_aus_spiece(self):
        p = _encoder_datei(self.d / "e.safetensors")
        self.assertEqual(U.tokenizer(p)("hello  world"), [3, 4, 1])     # ▁hello ▁world </s>
        spm = U.spm_lesen(_spm(STUECKE))
        self.assertEqual((spm["unk_id"], spm["byte_fallback"], len(spm["vokabular"])), (2, False, 6))

    def test_fremde_quantisierung_klar_abgelehnt(self):
        t = {"shared.weight": torch.zeros(4, 16, dtype=torch.int8), "shared.weight_scale": torch.ones(4, 1),
             "shared.comfy_quant": torch.tensor(list(b'{"format": "nvfp4"}'), dtype=torch.uint8),
             "encoder.block.0.layer.0.SelfAttention.q.weight": torch.zeros(16, 16).half(),
             "encoder.final_layer_norm.weight": torch.ones(16).half()}
        save_file(t, str(self.d / "x.safetensors"))
        with self.assertRaisesRegex(RuntimeError, "nicht unterstützt"):
            U.laden(self.d / "x.safetensors", torch.float32)

    def test_video_motor_findet_ihn_flach_mit_eingebautem_tokenizer(self):
        m = self.d / "MeinModell"
        m.mkdir()
        from gguf_testbau import schreibe_gguf
        schreibe_gguf(m / "modell.gguf", {"general.architecture": "wan"}, {"x.weight": torch.zeros(2, 2)})
        (m / "vae.safetensors").write_bytes(b"x")
        text = _encoder_datei(m / "umt5_xxl_int8_convrot.safetensors")
        video._GGUF_ART.clear()
        with mock.patch.object(video, "video_dir", return_value=self.d):
            t = video.teile("MeinModell")
        self.assertEqual((t["text"], t["tokenizer"]), (text, text))
        self.assertEqual(video._tokenizer(t)("hello"), [3, 1])


if __name__ == "__main__":
    unittest.main()
