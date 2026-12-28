"""Bildgrößen für Krea 2: eine Liste für Motor und Anleitung, passend für den Motor."""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("", "core", "engines", "tools"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import krea  # noqa: E402
import persona  # noqa: E402


class Groessen(unittest.TestCase):
    def test_vielfache_von_16_und_ein_megapixel(self):
        for b, h, wofuer in krea.GROESSEN:
            self.assertEqual((b % 16, h % 16), (0, 0), (b, h))
            self.assertLessEqual(max(b, h), krea.MAX_EDGE)
            self.assertAlmostEqual(b * h / 2**20, 1.0, delta=0.05)
            self.assertTrue(wofuer)
        self.assertIn(krea.DEFAULTS["size"], [(b, h) for b, h, _w in krea.GROESSEN])

    def test_anleitung_nennt_alle_und_die_kamera(self):
        import imagegen
        with mock.patch.object(imagegen, "backend", return_value="krea"):
            text = persona._bild_hinweis_motor()
        for b, h, _w in krea.GROESSEN:
            self.assertIn(f"`{b}x{h}`", text)
        self.assertIn("camera stands at hip height", text)
        self.assertNotIn("genau diesen dreien", text)


if __name__ == "__main__":
    unittest.main()
