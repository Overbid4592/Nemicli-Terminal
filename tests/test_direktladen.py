"""Gewichte direkt in den festgenagelten RAM lesen (engines/direktladen.py), ohne Karte: gewöhnlicher RAM statt
hostmem.

python -m unittest tests.test_direktladen
"""
import json
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("", "core", "engines", "tools", "ui"):
    sys.path.insert(0, str(ROOT / sub))

import torch  # noqa: E402
from safetensors.torch import save_file  # noqa: E402

import direktladen as DL  # noqa: E402
import krea  # noqa: E402
from ggufengine import hostmem  # noqa: E402


def _ram(n, _device):
    return torch.empty(n, dtype=torch.uint8)


@unittest.skipUnless(os.name == "nt", "liest über die Windows-API")
class Lesen(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.pfad = Path(t.name) / "m.safetensors"
        p = mock.patch.object(hostmem, "empty", side_effect=_ram)
        self.empty = p.start()
        self.addCleanup(p.stop)

    def _gleich(self, soll: dict, ist: dict):
        self.assertEqual(set(soll), set(ist))
        for k, v in soll.items():
            self.assertEqual((v.dtype, v.shape), (ist[k].dtype, ist[k].shape), k)
            self.assertTrue(torch.equal(v, ist[k]), k)

    def test_gleicher_inhalt_mit_vorsatz(self):
        sd = {"a.w": torch.randn(700, 900).to(torch.bfloat16), "a.q": torch.randint(0, 255, (333, 5), dtype=torch.uint8),
              "a.s": torch.randn(7), "a.e": torch.tensor(2.5), "b.w": torch.randn(50, 50)}
        save_file(sd, str(self.pfad))
        self._gleich({k[2:]: v for k, v in sd.items() if k.startswith("a.")}, DL.laden(self.pfad, "cpu", "a."))

    def test_mehrere_stuecke_und_kleine_seiten(self):
        sd = {f"t{i}": torch.randn(64, 257 + i) for i in range(9)}
        save_file(sd, str(self.pfad))
        with mock.patch.object(DL, "STUECK", DL.SEITE):
            self._gleich(sd, DL.laden(self.pfad, "cpu"))

    def test_ungebrauchtes_wird_uebersprungen(self):
        sd = {"a": torch.randn(1000), "m": torch.randn(1 << 20), "z": torch.randn(1000)}
        kopf, anfang, stelle = {}, 0, 0
        for k, v in sd.items():
            kopf[k] = {"dtype": "F32", "shape": list(v.shape), "data_offsets": [stelle, stelle + v.numel() * 4]}
            stelle += v.numel() * 4
        roh = json.dumps(kopf).encode()
        self.pfad.write_bytes(struct.pack("<Q", len(roh)) + roh + b"".join(v.numpy().tobytes() for v in sd.values()))
        self._gleich({"a": sd["a"], "z": sd["z"]}, DL.laden(self.pfad, "cpu", skip=("m",)))   # auch krumme Stellen
        self.assertLess(self.empty.call_args.args[0], 10 * DL.SEITE)

    def test_kopf_passt_nicht_zur_datei(self):
        roh = json.dumps({"a": {"dtype": "F32", "shape": [100], "data_offsets": [0, 400]}}).encode()
        self.pfad.write_bytes(struct.pack("<Q", len(roh)) + roh + b"\0" * 100)
        with self.assertRaises(ValueError):
            DL.laden(self.pfad, "cpu")


class InKrea(unittest.TestCase):
    def setUp(self):
        krea._RAM.clear()
        self.addCleanup(krea._RAM.clear)

    def test_fehler_nimmt_den_ueblichen_weg(self):
        with mock.patch.object(DL, "laden", side_effect=RuntimeError("zu wenig RAM")):
            self.assertIsNone(krea._direkt(Path("m"), torch.device("cuda"), ""))
        self.assertIsNone(krea._direkt(Path("m"), torch.device("cpu"), ""))
        bauen = mock.Mock(side_effect=lambda: {"w": torch.ones(2)})
        krea._auf_gpu("dit", Path("m"), bauen, "meta", lambda: None)
        self.assertEqual(1, bauen.call_count)

    def test_ram_fassung_ohne_umweg(self):
        bauen = mock.Mock()
        karte = krea._auf_gpu("dit", Path("m"), bauen, "meta", lambda: {"w": torch.ones(2)})
        bauen.assert_not_called()
        self.assertEqual(("meta", "cpu"), (karte["w"].device.type, krea._RAM["dit"][1]["w"].device.type))

    def test_nvfp4_richtet_sich_nach_der_spaeteren_karte(self):
        sd = DL.Gewichte({"l.weight": torch.zeros(128, 64, dtype=torch.uint8), "l.weight_scale": torch.ones(1024),
                          "l.weight_scale_2": torch.ones(1)})
        sd.ziel = "karte"
        with mock.patch.object(krea, "_fp4_bereit", side_effect=lambda g: g == "karte"):
            self.assertEqual("nvfp4_mm", krea._Linear(sd, "l", torch.float32).art)


if __name__ == "__main__":
    unittest.main()
