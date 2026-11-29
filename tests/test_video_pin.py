"""Video-Motor: gepinnter RAM mit Grenze, Text-Encoder auf der CPU, TensorRT erst nach dem Auspacken bauen,
Grenze für den Arbeitsspeicher des TensorRT-Builders."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import torch

R = Path(__file__).resolve().parent.parent
for d in ("", "core", "engines", "tools"):
    if str(R / d) not in sys.path:
        sys.path.insert(0, str(R / d))

import video as V  # noqa: E402

GB = 2**30


class PinGrenze(unittest.TestCase):
    def setUp(self):
        self.addCleanup(V._RAM.clear)
        self.addCleanup(V._PIN.clear)
        V._RAM.clear()
        V._PIN.clear()

    def _ram(self, gesamt):
        return mock.patch("psutil.virtual_memory", return_value=SimpleNamespace(total=gesamt))

    def test_grenze_zaehlt_alle_kopien(self):
        with self._ram(10 * GB):
            self.assertTrue(V._pin_erlaubt(4 * GB))
            V._PIN["dit:x"] = 3 * GB
            self.assertTrue(V._pin_erlaubt(1 * GB))
            self.assertFalse(V._pin_erlaubt(int(1.1 * GB)))

    def test_ueber_der_grenze_ungepinnt_im_ram(self):
        obj = {"w": torch.zeros(4, 4)}
        aufrufe = []
        with self._ram(100), \
                mock.patch.object(V, "_kopie", side_effect=lambda o, dev, pin=False: aufrufe.append((dev, pin)) or o):
            V._auf_gpu("dit:a", Path("a"), lambda: obj, "cpu")
        self.assertEqual(aufrufe[0], ("cpu", False))
        self.assertNotIn("dit:a", V._PIN)
        self.assertIn("dit:a", V._RAM)

    def test_innerhalb_der_grenze_gepinnt_und_gezaehlt(self):
        obj = {"w": torch.zeros(4, 4)}
        with self._ram(100 * GB), mock.patch.object(V, "_kopie", side_effect=lambda o, dev, pin=False: o):
            V._auf_gpu("vae:b", Path("b"), lambda: obj, "cpu")
        self.assertEqual(V._PIN["vae:b"], 64)

    def test_groesse_auch_fuer_gepackte_matrizen(self):
        import umt5st
        q = V._Q(torch.zeros(10, dtype=torch.uint8), 8, 1, 32)
        i8 = umt5st.I8(torch.zeros(4, 16, dtype=torch.int8), torch.ones(4, 1), 0)
        self.assertEqual(V._bytes({"a": q, "b": [i8], "c": torch.zeros(2, dtype=torch.float16)}), 10 + 64 + 16 + 4)

    def test_entladen_gibt_pins_und_host_zwischenlager_frei(self):
        V._RAM["dit:x"] = (Path("x"), {})
        V._PIN["dit:x"] = 5
        with mock.patch.object(V, "_frei"), mock.patch.object(V, "_host_leeren") as leeren:
            V.entladen()
        self.assertEqual((V._RAM, V._PIN), ({}, {}))
        leeren.assert_called_once()


class TextAufCpu(unittest.TestCase):
    def setUp(self):
        self.addCleanup(V._RAM.clear)
        V._RAM.clear()

    def test_vorgabe_cpu_abschaltbar(self):
        with mock.patch.object(V, "_cfg", side_effect=lambda k, s: s):
            self.assertTrue(V._text_auf_cpu("cuda"))
        with mock.patch.object(V, "_cfg", side_effect=lambda k, s: False if k == "video_text_cpu" else s):
            self.assertFalse(V._text_auf_cpu("cuda"))
            self.assertTrue(V._text_auf_cpu("cpu"))

    def test_encoder_einmal_geladen_und_ungepinnt_behalten(self):
        t = {"text": Path("enc.safetensors")}
        sd = {"x": torch.zeros(1)}
        with mock.patch.object(V, "_lade_text", return_value=sd) as lade:
            self.assertIs(V._text_ram(t, torch.bfloat16), sd)
            self.assertIs(V._text_ram(t, torch.bfloat16), sd)
        lade.assert_called_once()
        self.assertFalse(sd["x"].is_pinned())
        self.assertNotIn("text-cpu", V._PIN)


class TrtNachDemAuspacken(unittest.TestCase):
    def setUp(self):
        self.addCleanup(V._RAM.clear)
        V._RAM.clear()
        self.t = {"name": "M", "dit": Path("m.gguf")}

    def _tv(self, baut_folge):
        folge = iter(baut_folge)
        return SimpleNamespace(vorbereiten=mock.Mock(), baut=lambda: next(folge, False))

    def test_wartet_bis_der_bau_fertig_ist(self):
        V._RAM["dit:M"] = (self.t["dit"], {"w": 1})
        tv, meldungen = self._tv([True, True, True, False]), []
        with mock.patch.object(V, "_trt", return_value=tv), mock.patch.object(V.time, "sleep") as schlaf:
            V._trt_bauen(self.t, {"num_layers": 1}, None, meldungen.append, lambda: False)
        tv.vorbereiten.assert_called_once_with(self.t["dit"], {"num_layers": 1}, {"w": 1})
        self.assertEqual(schlaf.call_count, 2)
        self.assertIn("TensorRT", meldungen[0])

    def test_esc_beendet_nur_das_warten(self):
        V._RAM["dit:M"] = (self.t["dit"], {})
        tv = self._tv([True] * 100)
        with mock.patch.object(V, "_trt", return_value=tv), mock.patch.object(V.time, "sleep") as schlaf:
            V._trt_bauen(self.t, {}, None, None, lambda: True)
        schlaf.assert_not_called()

    def test_ohne_ram_kopie_oder_mit_lora_kein_bau(self):
        tv = self._tv([True])
        with mock.patch.object(V, "_trt", return_value=tv):
            V._trt_bauen(self.t, {}, None)                       # keine RAM-Kopie
            V._RAM["dit:M"] = (self.t["dit"], {})
            V._trt_bauen(self.t, {}, Path("figur.safetensors"))  # Charakter-LoRA: torch rechnet
        tv.vorbereiten.assert_not_called()

    def test_waehrend_des_videos_wird_nicht_gebaut(self):
        tv = SimpleNamespace(nach_video=mock.Mock(), vorbereiten=mock.Mock())
        with mock.patch.object(V, "_trt", return_value=tv):
            V._trt_nach_video(self.t, {}, None, bauen=False)
        tv.nach_video.assert_called_once()
        tv.vorbereiten.assert_not_called()


class BuilderGrenze(unittest.TestCase):
    def test_arbeitsspeicher_des_builders_begrenzt(self):
        from trtmotor import video as TV
        conf = mock.Mock()
        builder = mock.Mock()
        builder.create_builder_config.return_value = conf
        trt = SimpleNamespace(BuilderFlag=SimpleNamespace(WEIGHT_STREAMING="ws"),
                              MemoryPoolType=SimpleNamespace(WORKSPACE="arbeit"))
        cfg = {"dim": 64, "num_heads": 2}
        with mock.patch.object(TV, "_WanBauer"):
            TV._bauen_fn(cfg, {}, {}, "fp4")(trt, builder)
        conf.set_memory_pool_limit.assert_called_once_with("arbeit", TV.BAU_ARBEITSSPEICHER)


if __name__ == "__main__":
    unittest.main()
