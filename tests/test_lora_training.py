"""LoRA-Training (engines/lora_training.py) und Werkzeuge ohne Modelldateien: Bildauswahl, Stand,
Fortsetzen eines Zwischenstands, Cloud-Sperre."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import torch

ROOT = Path(__file__).resolve().parents[1]
for sub in ("", "core", "engines", "tools", "tests"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import lora as L                  # noqa: E402
import lora_training as LT        # noqa: E402
import paths                      # noqa: E402
import profilordner               # noqa: E402

NAME = "test_user"


class Grundlage(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        for p in (mock.patch.object(paths, "DATEN", Path(self._tmp.name)),
                  mock.patch.object(profilordner, "aktiv", return_value=NAME),
                  mock.patch("bildsperre.eigenes_bild", side_effect=lambda p: "foto" not in Path(p).name)):
            p.start()
            self.addCleanup(p.stop)

    def _bilder(self, namen):
        ordner = profilordner.ordner("Bilder", NAME)
        for i, n in enumerate(namen):
            (ordner / n).write_bytes(b"x")
            t = time.time() - 100 + i
            os.utime(ordner / n, (t, t))
        return ordner


class Auswahl(Grundlage):
    def test_gesicht_bevorzugt_und_neueste_zuerst(self):
        self._bilder(["a.png", "a_gesicht.png", "b.png", "c.png"])
        wahl = [p.name for p in LT.bilder_auswaehlen(NAME)]
        self.assertEqual(wahl, ["c.png", "b.png", "a_gesicht.png"])
        self.assertEqual(len(LT.bilder_auswaehlen(NAME, hoechstens=2)), 2)

    def test_gesichtszuege_ordner(self):
        ordner = self._bilder(["a.png", "b.png"])
        (ordner / "Gesichtszuege").mkdir()
        (ordner / "Gesichtszuege" / "a.png").write_bytes(b"x")
        wahl = LT.bilder_auswaehlen(NAME)
        self.assertEqual([(p.parent.name, p.name) for p in wahl], [("Bilder", "b.png"), ("Gesichtszuege", "a.png")])

    def test_nur_bilder_von_nemicli(self):
        self._bilder(["a.png", "b.png", "foto.png"])
        self.assertEqual(["b.png", "a.png"], [p.name for p in LT.bilder_auswaehlen(NAME)])
        with self.assertRaisesRegex(RuntimeError, r"1 von 4 .*foto\.jpg"):
            LT.trainieren(NAME, bilder=[Path("a.png"), Path("b.png"), Path("c.png"), Path("foto.jpg")])
        self.assertFalse(LT.laeuft())

    def test_ohne_ordner_leer(self):
        self.assertEqual(LT.bilder_auswaehlen("niemand"), [])

    def test_beschreibung_aus_charakter(self):
        stub = mock.Mock()
        stub.laden.return_value = {"kern": "long red hair, green eyes"}
        with mock.patch.dict(sys.modules, {"charakter": stub}):
            self.assertEqual(LT.beschreibung(NAME), "test_user. long red hair, green eyes")
        stub.laden.return_value = {}
        with mock.patch.dict(sys.modules, {"charakter": stub}):
            self.assertEqual(LT.beschreibung(NAME), "A photo of test_user.")

    def test_zu_wenige_bilder(self):
        with self.assertRaises(RuntimeError):
            LT.trainieren(NAME, bilder=[Path("x.png")] * 3)
        self.assertFalse(LT.laeuft())


class Fortsetzen(Grundlage):
    """Ein Zwischenstand setzt nur fort, wenn alle Einstellungen gleich sind – samt Optimizer-Momenten."""

    INFO = {"modell": "mini", "rang": 4, "schritte": 5, "bilder_kennung": "abc", "lr": 0.01, "beschreibung": "x",
            "schritt": 2}

    def _schichten(self):
        torch.manual_seed(5)
        return {"blocks.0.q": L.LoraLinear(torch.randn(8, 6), 4, 4.0, "cpu", torch.float32)}

    def _stand(self):
        schichten = self._schichten()
        opt = torch.optim.AdamW(L.parameter(schichten), lr=1e-2)
        x = torch.randn(3, 6)
        for _ in range(2):
            opt.zero_grad()
            schichten["blocks.0.q"](x).pow(2).mean().backward()
            opt.step()
        pfad = LT._stand_pfad(NAME)
        L.speichern(pfad, schichten, self.INFO, opt=opt)
        return pfad, schichten

    def test_gleiche_einstellungen_setzen_fort(self):
        pfad, alt = self._stand()
        neu = self._schichten()
        opt = torch.optim.AdamW(L.parameter(neu), lr=1e-2)
        self.assertEqual(LT._fortsetzen(pfad, neu, opt, self.INFO, None), 2)
        self.assertTrue(torch.equal(alt["blocks.0.q"].B.detach(), neu["blocks.0.q"].B.detach()))
        self.assertTrue(opt.state)

    def test_andere_einstellungen_beginnen_neu(self):
        pfad, _ = self._stand()
        meldungen = []
        neu = self._schichten()
        opt = torch.optim.AdamW(L.parameter(neu), lr=1e-2)
        self.assertEqual(LT._fortsetzen(pfad, neu, opt, {**self.INFO, "beschreibung": "anders"}, meldungen.append), 0)
        self.assertTrue(any("passt nicht" in m for m in meldungen))
        self.assertEqual(LT._fortsetzen(Path(self._tmp.name) / "fehlt.safetensors", neu, opt, self.INFO, None), 0)


class Werkzeuge(Grundlage):
    def test_nur_cloud(self):
        import actions
        import debugbericht as D
        with mock.patch.object(D, "cloud_modell", return_value=False):
            res = actions._lora_trainieren({})
        self.assertFalse(res.ok)
        self.assertIn("Cloud", res.text)
        self.assertTrue(actions.ACTIONS["lora_trainieren"].get("hintergrund"))
        self.assertIn("lokal", res.text)                                      # trainiert wird lokal
        self.assertTrue(actions.needs_confirm({"tool": "lora_trainieren"}))    # Nutzer gibt frei
        self.assertTrue(actions.needs_confirm({"tool": "coding_lora_trainieren"}))

    def test_stand_und_anhalten(self):
        import actions
        self._bilder(["a.png"])
        text = actions._lora({})
        self.assertIn("Fertige LoRA: keine", text)
        self.assertIn("a.png", text)
        self.assertIn("kein LoRA-Training", actions._lora({"aktion": "anhalten"}))

    def test_hinweis_nur_cloud(self):
        import debugbericht as D
        import persona
        with mock.patch.object(D, "cloud_modell", return_value=False):
            self.assertEqual(persona._lora_hinweis(), "")
        with mock.patch.object(D, "cloud_modell", return_value=True):
            self.assertIn("lora_trainieren", persona._lora_hinweis())


if __name__ == "__main__":
    unittest.main()
