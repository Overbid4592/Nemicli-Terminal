"""LoRA-Kern (engines/lora.py) an einem Mini-Netz aus zwei Linear-Schichten: neutral ohne Training, Gradienten
durch eingefrorene Gewichte, lernt eine bekannte Änderung nach, Speichern/Laden samt Optimizer-Zustand – ohne
Modelldateien."""
import sys
import tempfile
import unittest
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]
for sub in ("", "core", "engines", "tests"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import lora as L                 # noqa: E402

NAMEN = ("eins", "zwei")


def _rechnen(gewichte: dict, x):
    """Mini-Netz: zwei Schichten mit GELU dazwischen; ein Gewicht ist Tensor oder LoraLinear."""
    def schicht(name, x):
        w = gewichte[name]
        return w(x) if isinstance(w, L.LoraLinear) else torch.nn.functional.linear(x, w)
    return schicht("zwei", torch.nn.functional.gelu(schicht("eins", x)))


def _anbringen(gewichte: dict, rang: int = 4, alpha: float = 4.0) -> dict:
    schichten = {n: L.LoraLinear(gewichte[n], rang, alpha, "cpu", torch.float32) for n in NAMEN}
    gewichte.update(schichten)
    return schichten


class LoraKern(unittest.TestCase):
    def setUp(self):
        torch.manual_seed(20)
        self.w = {"eins": torch.randn(32, 16) / 4, "zwei": torch.randn(8, 32) / 6}
        self.x = torch.randn(12, 16)

    def test_ohne_training_neutral(self):
        with torch.no_grad():
            vorher = _rechnen(self.w, self.x)
            mit = dict(self.w)
            _anbringen(mit)
            nachher = _rechnen(mit, self.x)
        self.assertTrue(torch.allclose(vorher, nachher, atol=1e-6))

    def test_gradient_durch_eingefrorenes_gewicht(self):
        w = torch.randn(6, 8)
        x = torch.randn(3, 8, requires_grad=True)
        L._basis_mit_gradient(w, x).sum().backward()
        self.assertTrue(torch.allclose(x.grad, torch.ones(3, 6) @ w, atol=1e-6))
        self.assertFalse(w.requires_grad)

    def test_lernt_bekannte_aenderung(self):
        lehrer = dict(self.w)
        lehrer["zwei"] = lehrer["zwei"] + 0.3 * torch.randn(8, 2) @ torch.randn(2, 32)   # Rang-2-Änderung
        with torch.no_grad():
            ziel = _rechnen(lehrer, self.x)
        schueler = dict(self.w)
        schichten = _anbringen(schueler)
        opt = torch.optim.AdamW(L.parameter(schichten), lr=1e-2, weight_decay=0.0)
        verluste = []
        for _ in range(200):
            opt.zero_grad()
            verlust = torch.nn.functional.mse_loss(_rechnen(schueler, self.x), ziel)
            verlust.backward()
            opt.step()
            verluste.append(verlust.item())
        self.assertLess(verluste[-1], 0.1 * verluste[0], verluste[::40])

    def test_speichern_laden_mit_optimizer(self):
        mit = dict(self.w)
        schichten = _anbringen(mit)
        opt = torch.optim.AdamW(L.parameter(schichten), lr=1e-2)
        for _ in range(3):
            opt.zero_grad()
            _rechnen(mit, self.x).pow(2).mean().backward()
            opt.step()
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        pfad = Path(tmp.name) / "LoRA" / "krea2.safetensors"
        L.speichern(pfad, schichten, {"ziel": "krea2"}, opt=opt)
        self.assertTrue(pfad.is_file() and not pfad.with_suffix(".part").exists())
        lora, meta = L.laden(pfad)
        self.assertEqual((len(lora), meta["rang"], meta["ziel"], meta["adam_schritt"]), (2, "4", "krea2", "3"))

        neu = dict(self.w)
        frisch = _anbringen(neu)
        self.assertEqual(L.uebernehmen(frisch, lora), 2)
        opt2 = torch.optim.AdamW(L.parameter(frisch), lr=1e-2)
        self.assertTrue(L.optimierer_laden(pfad, frisch, opt2))
        with torch.no_grad():
            self.assertTrue(torch.allclose(_rechnen(mit, self.x), _rechnen(neu, self.x), atol=1e-6))
        for alt_p, neu_p in zip(L.parameter(schichten), L.parameter(frisch)):
            self.assertTrue(torch.allclose(opt.state[alt_p]["exp_avg"], opt2.state[neu_p]["exp_avg"]))

    def test_ablage_je_profil(self):
        import profilordner
        self.assertIn("LoRA", profilordner.UNTERORDNER)
        p = profilordner.lora_pfad("krea2", name="Test Profil")
        self.assertEqual((p.name, p.parent.name, p.parent.parent.name), ("krea2.safetensors", "LoRA", "Test_Profil"))


if __name__ == "__main__":
    unittest.main()
