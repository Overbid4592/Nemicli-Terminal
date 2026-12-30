"""ACE Music V1 Flash: Eingabeformat, Plan-Vorgaben, Würfeln, Netze gegen kleine Zufallsmodelle, Modellauswahl.

python -m unittest tests.test_musik_flash
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import torch                                              # noqa: E402

from musik import auswahl, flash, flashnetze as N, gewichte, motor   # noqa: E402

PLAN = "<think>\nbpm: 128\ncaption: Dark techno\n  with bass\nduration: 90\nkeyscale: A minor\nlanguage: de\ntimesignature: 4\n</think>"
CFG = {"num_attention_heads": 4, "num_key_value_heads": 2, "head_dim": 16, "rms_norm_eps": 1e-6,
       "linear_conv_kernel_dim": 4, "linear_key_head_dim": 8, "linear_value_head_dim": 8, "linear_num_key_heads": 4,
       "linear_num_value_heads": 4, "hidden_size": 32, "intermediate_size": 48, "num_hidden_layers": 4, "vocab_size": 50,
       "rope_parameters": {"rope_type": "default", "partial_rotary_factor": 0.5, "rope_theta": 10000.0, "mrope_section": [2, 1, 1]}}


def safetensors(pfad: Path, tensoren: dict) -> Path:
    from safetensors.torch import save_file
    pfad.parent.mkdir(parents=True, exist_ok=True)
    save_file({k: v.contiguous() for k, v in tensoren.items()}, str(pfad))
    return pfad


def schichten(vorsatz: str, n: int) -> dict:
    g = torch.Generator().manual_seed(3)
    z = lambda *f: torch.randn(*f, generator=g) * 0.1                                   # noqa: E731
    t = {}
    for i in range(n):
        p = f"{vorsatz}{i}."
        t |= {p + "input_layernorm.weight": z(32), p + "post_attention_layernorm.weight": z(32),
              p + "mlp.gate_proj.weight": z(48, 32), p + "mlp.up_proj.weight": z(48, 32), p + "mlp.down_proj.weight": z(32, 48)}
        if i % 4 == 3:
            t |= {p + "self_attn.q_proj.weight": z(128, 32), p + "self_attn.k_proj.weight": z(32, 32),
                  p + "self_attn.v_proj.weight": z(32, 32), p + "self_attn.o_proj.weight": z(32, 64),
                  p + "self_attn.q_norm.weight": z(16), p + "self_attn.k_norm.weight": z(16)}
        else:
            t |= {p + "linear_attn.in_proj_qkv.weight": z(96, 32), p + "linear_attn.in_proj_z.weight": z(32, 32),
                  p + "linear_attn.in_proj_a.weight": z(4, 32), p + "linear_attn.in_proj_b.weight": z(4, 32),
                  p + "linear_attn.out_proj.weight": z(32, 32), p + "linear_attn.conv1d.weight": z(96, 1, 4),
                  p + "linear_attn.norm.weight": 1 + z(8), p + "linear_attn.A_log": z(4), p + "linear_attn.dt_bias": z(4)}
    return t


class Eingaben(unittest.TestCase):
    def test_chat(self):
        t = flash.chat(" techno ", "[Verse]\n  ja \r\nnein")
        self.assertIn("# Caption\ntechno\n\n# Lyric\n[Verse]\nja\nnein\n\n\n# Reference\nnone\nuse_abc: false<|im_end|>", t)
        self.assertIn("# Lyric\n[Instrumental]\n", flash.chat("techno", "[Intro]\n[Drop]"))
        with self.assertRaises(ValueError):
            flash.chat("techno", "la " * 2000)

    def test_plan(self):
        p = flash.plan_lesen(PLAN)
        self.assertEqual((p["bpm"], p["caption"], p["duration"]), (128, "Dark techno with bass", 90))
        self.assertIsNone(flash.plan_anfang(PLAN, {"bpm": "128", "language": "de"}))
        self.assertTrue(flash.plan_anfang(PLAN, {"duration": "60"}).endswith("with bass\nduration: 60\n"))
        ohne = PLAN.replace("keyscale: A minor\n", "")
        self.assertTrue(flash.plan_anfang(ohne, {"keyscale": "C major"}).endswith("duration: 90\nkeyscale: C major\n"))
        with self.assertRaises(ValueError):
            flash.plan_lesen("<think>\nnur text</think>")

    def test_leser_texte(self):
        t = flash.leser_texte(flash.plan_lesen(PLAN), "stil", "[Verse]\nja", 59.2, None)
        self.assertIn("- bpm: 128\n- timesignature: 4\n- keyscale: A minor\n- duration: 60 seconds\n<|endoftext|>\n", t["prompt"])
        self.assertTrue(t["lyrics"].startswith("# Languages\nde\n"))
        self.assertIn("# Languages\nzxx\n", flash.leser_texte({}, "s", "[Instrumental]", 30, "de")["lyrics"])
        self.assertIn("# Languages\nfr\n", flash.leser_texte({"language": "unknown"}, "s", "oui", 30, "fr")["lyrics"])


class Wuerfeln(unittest.TestCase):
    def test_strafe_und_auswahl(self):
        g = torch.Generator().manual_seed(1)
        logits = torch.tensor([10.0, 9.9, -50.0, -50.0])
        self.assertEqual({flash.wuerfeln(logits, "musik", [], g) for _ in range(60)}, {0, 1})
        self.assertEqual({flash.wuerfeln(logits, "musik", [0] * 5, g) for _ in range(60)}, {1})


class Netze(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)

    def test_datei_lesen(self):
        a = torch.arange(6, dtype=torch.float32).reshape(2, 3)
        with N.Gewichte(safetensors(self.d / "a.safetensors", {"a": a, "b": a.to(torch.bfloat16)})) as g:
            self.assertTrue(torch.equal(g.tensor("a"), a) and torch.equal(g.tensor("b", dtype=torch.float32), a))
            self.assertEqual((2, 3), g.form("a"))

    def test_turm_wie_transformers(self):
        from transformers import Qwen3_5TextConfig
        from transformers.models.qwen3_5 import modeling_qwen3_5 as Q
        gew = schichten("l.", 4) | {"n.weight": torch.zeros(32)}
        with N.Gewichte(safetensors(self.d / "t.safetensors", gew)) as g:
            turm = N.Turm(g, "l.", "n.weight", CFG, "cpu")
        for b in turm.blocks:                                          # bf16 der Matrizen soll hier nicht mitreden
            for lin in (b.gate, b.up, b.down):
                self.assertEqual(torch.bfloat16, lin.w.dtype)
        cfg = Qwen3_5TextConfig(**CFG, layer_types=["linear_attention"] * 3 + ["full_attention"], attn_implementation="eager")
        x = torch.randn(40, 32, generator=torch.Generator().manual_seed(5))
        h, pos = x[None], torch.arange(40)[None]
        pe = Q.Qwen3_5TextRotaryEmbedding(cfg)(h, pos)
        maske = torch.full((40, 40), float("-inf")).triu(1)[None, None]
        with torch.inference_mode():
            for i in range(4):
                l = Q.Qwen3_5DecoderLayer(cfg, i).eval()
                l.load_state_dict({k[len(f"l.{i}."):]: v.to(torch.bfloat16).float() for k, v in gew.items() if k.startswith(f"l.{i}.")})
                r = l(h, position_embeddings=pe, attention_mask=maske if i == 3 else None)
                h = r[0] if isinstance(r, tuple) else r
            ref = h[0] * torch.rsqrt(h[0].pow(2).mean(-1, keepdim=True) + 1e-6)
            ich = turm(x)
        self.assertLess(float((ich - ref).norm() / ref.norm()), 0.02)

    def test_planer_schrittweise_wie_am_stueck(self):
        o = self.d / "lm"
        cfg = dict(CFG, num_hidden_layers=24)
        safetensors(o / "model.safetensors", schichten("model.language_model.layers.", 24) | {
            "model.language_model.embed_tokens.weight": torch.randn(50, 32), "model.language_model.norm.weight": torch.zeros(32)})
        safetensors(o / "loop" / "weights.safetensors", {"projection.weight": torch.eye(32), "log_a": torch.zeros(32), "dt_bias": torch.zeros(32)})
        (o / "config.json").write_text(json.dumps({"text_config": cfg}))
        (o / "loop" / "config.json").write_text(json.dumps({"injection": "orthoinj", "ortho_eps": 1e-6}))
        p = N.Planer(o, "cpu", 128)
        self.assertEqual(32, len(p.blocks))
        self.assertIs(p.blocks[8].gate, p.blocks[16].gate)             # zweiter Besuch: dieselben Gewichte
        self.assertIsNot(p.blocks[8].mixer, p.blocks[16].mixer)        # … eigener Zustand
        p.auswahl(torch.arange(10, 30))
        ids = [3, 7, 1, 9, 4, 4, 8]
        ganz = p.lesen(ids)
        p.lesen(ids[:4])
        for i in range(4, 7):
            stueck = p.schritt(ids[i], i)
        self.assertEqual((20,), tuple(ganz.shape))
        self.assertLess(float((ganz - stueck).abs().max()), 0.05 * float(ganz.abs().max()) + 0.02)

    def test_mittelpunkt_regel(self):
        dit = mock.Mock(side_effect=lambda x, t: torch.full_like(x, 2 * t), shift=1.0)
        text = torch.zeros(1, 4)
        x = flash.latents(dit, [1, 2, 3], text, text, 5, schritte=4)
        start = torch.randn(3, 128, generator=torch.Generator().manual_seed(5))
        self.assertTrue(torch.allclose(x, start - 1.0, atol=1e-5))     # Integral von 2t über [0, 1]
        self.assertEqual(8, dit.call_count)


class Aufraeumen(unittest.TestCase):
    def test_nach_fehler_und_abbruch_wird_geleert(self):
        for fehler in (gewichte.Abbruch("Musik abgebrochen."), ValueError("zu lang"), RuntimeError("kein Plan")):
            with self.subTest(fehler=fehler), mock.patch.object(flash, "fehlt", return_value=None), \
                    mock.patch.object(flash, "ordner", return_value=Path(".")), \
                    mock.patch.object(flash, "pruefen", side_effect=fehler), \
                    mock.patch.object(motor, "_leeren") as leeren:
                with self.assertRaises(type(fehler)) as e:
                    flash.komponieren("techno", geraet="cpu")
                self.assertEqual(str(fehler), str(e.exception))
                self.assertIsNot(fehler, e.exception)                  # ohne den alten Traceback und seine Tensoren
                leeren.assert_called_once()


class Auswahl(unittest.TestCase):
    def test_modell_am_inhalt(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(gewichte, "ORDNER", [Path(t)]), \
                mock.patch.object(flash, "SHA256", {"lm/a.bin": (3, "x"), "dit/b.bin": (1, "y")}):
            self.assertIn("acestep", auswahl.gewaehlt())
            for n, inhalt in (("lm/a.bin", b"abc"), ("dit/b.bin", b"b")):
                p = Path(t) / "Beliebiger Name" / n
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(inhalt)
            self.assertEqual("Beliebiger Name", flash.ordner().name)
            self.assertIsNone(auswahl.fehlt())
            self.assertIs(flash, auswahl.motor_fuer())
            self.assertIs(flash, auswahl.motor_fuer("ACE-Step 1.5"))   # nicht vorhanden: das gewählte
            self.assertEqual(["flash"], [m["id"] for m in auswahl.liste()])
            with self.assertRaises(RuntimeError):
                flash.pruefen(flash.ordner())                          # falsche Prüfsumme
            (Path(t) / "Beliebiger Name" / "lm" / "a.bin").write_bytes(b"ab")
            self.assertIsNone(flash.ordner())                          # unvollständig

    def test_erkennen_und_wahl(self):
        self.assertEqual(["flash", "flash", "acestep", None], [auswahl.erkennen(x) for x in ("Flash", "ACE Music V1", "ACE-Step 1.5", "")])
        self.assertEqual("acestep", auswahl.erkennen("ACE-Step v1.5"))
        with mock.patch.object(flash, "fehlt", return_value=None), mock.patch.object(motor, "fehlt", return_value=None):
            with mock.patch("config.load", return_value={}):
                self.assertEqual("flash", auswahl.gewaehlt())
            with mock.patch("config.load", return_value={"musik_modell": "acestep"}):
                self.assertIs(motor, auswahl.motor_fuer())
                self.assertIs(flash, auswahl.motor_fuer("flash"))
            with mock.patch("config.update") as up:
                self.assertTrue(auswahl.waehlen("acestep"))
                self.assertFalse(auswahl.waehlen("quatsch"))
            up.assert_called_once_with(musik_modell="acestep")

    def test_katalog_und_motor_kennen_dieselben_dateien(self):
        import modellkatalog as K
        t = K.teil("musikflash")
        self.assertEqual(flash.SHA256, {f"{d.unter}/{d.name}": (d.groesse, d.sha256) for d in t.dateien})


class Fenster(unittest.TestCase):
    def test_wahl_laenge_und_pflichthinweis(self):
        import musik_quick as MQ
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        self.assertEqual((MQ.HINWEIS_TEXT, MQ.HINWEIS_LINK), (auswahl.HINWEIS_TEXT, auswahl.HINWEIS_LINK))
        fenster, warnungen = MQ.fenster_bauen(None)
        try:
            self.assertEqual([], warnungen)
            b = fenster.bruecke
            b.leitung = mock.Mock()
            modelle = [{"id": "flash", "name": "A", "max": 600, "planer": False}, {"id": "acestep", "name": "B", "max": 240, "planer": True}]
            b.ereignis({"t": "modelle", "liste": modelle, "gewaehlt": "flash"})
            b.ereignis({"t": "entwurf", "stil": "techno", "sekunden": 500})
            app.processEvents()
            felder = lambda: fenster.ansicht.rootObject().felder().toVariant()        # noqa: E731
            self.assertEqual(500, felder()["sekunden"])
            b.modellWaehlen("acestep")
            b.leitung.senden.assert_called_with({"op": "modell", "id": "acestep"})
            b.ereignis({"t": "modelle", "liste": modelle, "gewaehlt": "acestep"})
            app.processEvents()
            self.assertEqual(240, felder()["sekunden"])
            b.komponieren(felder())
            self.assertEqual("acestep", b.leitung.senden.call_args[0][0]["modell"])
            self.assertEqual([], warnungen)
        finally:
            fenster.close()
            fenster.deleteLater()


if __name__ == "__main__":
    unittest.main()
