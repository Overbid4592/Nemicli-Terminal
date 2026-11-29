"""Ein Ordner je Video-Modell, alles flach darin: Haupt-Modell und Text-Encoder (GGUF) werden am Dateikopf
unterschieden, nicht am Namen; Unterordner gehen weiter."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import torch

R = Path(__file__).resolve().parent.parent
for d in ("", "core", "engines", "tools", "tests"):
    if str(R / d) not in sys.path:
        sys.path.insert(0, str(R / d))

import video  # noqa: E402
from gguf_testbau import schreibe_gguf  # noqa: E402


def _dit(pfad: Path) -> Path:
    schreibe_gguf(pfad, {"general.architecture": "wan"}, {"patch_embedding.weight": torch.zeros(2, 2)})
    return pfad


def _text(pfad: Path, bauart: str = "t5encoder") -> Path:
    schreibe_gguf(pfad, {"general.architecture": bauart}, {"enc.blk.0.attn_q.weight": torch.zeros(2, 2)})
    return pfad


class Flach(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.d = Path(self.t.name)
        self.m = self.d / "MeinModell"
        self.m.mkdir()
        p = mock.patch.object(video, "video_dir", return_value=self.d)
        p.start()
        self.addCleanup(p.stop)
        video._GGUF_ART.clear()

    def test_text_encoder_vorne_im_alphabet_ist_nicht_das_modell(self):
        text = _text(self.m / "a-umt5-xxl.gguf")                  # käme nach dem Alphabet zuerst
        dit = _dit(self.m / "z-modell-Q4.gguf")
        (self.m / "modell_vae.safetensors").write_bytes(b"x")
        (self.m / "tokenizer.json").write_text("{}", encoding="utf-8")
        t = video.teile("MeinModell")
        self.assertEqual((t["dit"], t["text"]), (dit, text))
        self.assertEqual(t["vae"].name, "modell_vae.safetensors")
        self.assertEqual(t["tokenizer"], self.m / "tokenizer.json")

    def test_unterordner_gehen_weiter_und_gehen_vor(self):
        dit = _dit(self.m / "modell.gguf")
        (self.m / "text_encoders").mkdir()
        unten = _text(self.m / "text_encoders" / "umt5.gguf", "umt5")
        _text(self.m / "noch-einer.gguf")
        (self.m / "tokenizer").mkdir()
        (self.m / "tokenizer" / "tokenizer.json").write_text("{}", encoding="utf-8")
        t = video.teile("MeinModell")
        self.assertEqual((t["dit"], t["text"]), (dit, unten))
        self.assertEqual(t["tokenizer"], self.m / "tokenizer" / "tokenizer.json")

    def test_nur_ein_text_encoder_ist_kein_modell(self):
        _text(self.m / "umt5.gguf")
        self.assertNotIn("MeinModell", video.modelle())

    def test_meldung_nennt_den_modellordner(self):
        _dit(self.m / "modell.gguf")
        (self.m / "vae.safetensors").write_bytes(b"x")
        with mock.patch.object(video, "motor_aktiv", return_value=False):
            grund = video.missing_reason("MeinModell")
        self.assertIn("Text-Encoder fehlt", grund)
        self.assertIn(str(self.m), grund)


class NeuerOrt(unittest.TestCase):
    """Der Wan-Motor sucht zuerst in KI-Modelle/KI-Video/Videomodell (modellorte), danach in den alten Orten."""
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.neu, self.alt = Path(self.t.name) / "Videomodell", Path(self.t.name) / "VideoGen"
        video._GGUF_ART.clear()
        import modellorte
        for p in (mock.patch.object(modellorte, "orte", return_value=[self.neu]),
                  mock.patch.object(video, "_INSTALL", Path(self.t.name)),
                  mock.patch.object(video, "_ROOT", Path(self.t.name)),
                  mock.patch.object(video, "_cfg", side_effect=lambda k, d=None: d)):
            p.start()
            self.addCleanup(p.stop)

    def test_neuer_ort_zuerst_und_ohne_modell_als_ziel(self):
        self.assertEqual(video.video_dir(), self.neu)                  # leer: neue Dateien gehören hierher
        (self.alt / "Alt").mkdir(parents=True)
        _dit(self.alt / "Alt" / "m.gguf")
        self.assertEqual(video.video_dir(), self.alt)                  # alter Ort mit Modell geht weiter
        (self.neu / "WAN").mkdir(parents=True)
        _dit(self.neu / "WAN" / "m.gguf")
        self.assertEqual(video.video_dir(), self.neu)
        self.assertIn("WAN", video.modelle())

    def test_modelle_anderer_motoren_und_zubehoer_zaehlen_nicht(self):
        (self.neu / "LTX").mkdir(parents=True)
        schreibe_gguf(self.neu / "LTX" / "ltx.gguf", {"general.architecture": "ltxv"}, {"x.weight": torch.zeros(2)})
        (self.neu / "SD").mkdir()
        (self.neu / "SD" / "checkpoint.safetensors").write_bytes(b"x")           # ohne .json: kein Wan-Modell
        (self.neu / "vae").mkdir()
        _dit(self.neu / "vae" / "falsch.gguf")                                  # geteiltes Zubehör
        self.assertEqual(video.modelle(), {})


class Vorab(unittest.TestCase):
    """Vor dem Start im Hintergrund: fehlt etwas, bekommt die KI den Fehler sofort (statt „läuft“)."""
    def test_fehler_sofort(self):
        import actions
        import videobildcloud
        self.assertIs(actions.ACTIONS["video_erstellen"]["vorab"], actions._video_vorab)
        self.assertFalse(actions._video_vorab({}).ok)
        with mock.patch.object(videobildcloud, "video_aktiv", return_value=False), \
                mock.patch.object(video, "missing_reason", return_value="Kein Video-Modell"):
            r = actions._video_vorab({"prompt": "a cat"})
        self.assertFalse(r.ok)
        self.assertIn("Kein Video-Modell", r.text)
        with mock.patch.object(videobildcloud, "video_aktiv", return_value=False), \
                mock.patch.object(video, "missing_reason", return_value=None):
            self.assertIsNone(actions._video_vorab({"prompt": "a cat"}))
        quelle = (R / "main.py").read_text(encoding="utf-8")
        self.assertIn('await asyncio.to_thread(vorab, act)', quelle)


if __name__ == "__main__":
    unittest.main()
