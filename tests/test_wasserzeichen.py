"""Unsichtbares Wasserzeichen: bleibt bei Zuschnitt, JPEG und Skalierung, lässt sich zurücknehmen, kein Fehlalarm.

python -m unittest tests.test_wasserzeichen
"""
import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import numpy as np                    # noqa: E402
from PIL import Image, ImageFilter    # noqa: E402

import bildstempel                    # noqa: E402
import wasserzeichen as Z             # noqa: E402


def _bild(b=832, h=1216, seed=0):
    """Weiche Flächen mit etwas Körnung, ohne reines Schwarz oder Weiß."""
    rng = np.random.default_rng(seed)
    grob = Image.fromarray(rng.integers(40, 215, (12, 8, 3), dtype="uint8")).resize((b, h), Image.BICUBIC)
    a = np.asarray(grob.filter(ImageFilter.GaussianBlur(6))).astype("int16") + rng.integers(-4, 5, (h, b, 1))
    return Image.fromarray(np.clip(a, 5, 250).astype("uint8"))


def _jpeg(bild, q):
    s = io.BytesIO()
    bild.save(s, "JPEG", quality=q)
    return Image.open(io.BytesIO(s.getvalue()))


class Wasserzeichen(unittest.TestCase):
    def test_unsichtbar_und_umkehrbar(self):
        bild = _bild()
        mit = Z.einbetten(bild)
        self.assertLessEqual(int(np.abs(np.asarray(mit).astype(int) - np.asarray(bild).astype(int)).max()), 1)
        self.assertTrue(np.array_equal(np.asarray(Z.entfernen(mit)), np.asarray(bild)))
        self.assertIs(Z.entfernen(bild), bild)                       # ohne Zeichen bleibt es unberührt

    def test_uebersteht_verschicken(self):
        mit = Z.einbetten(_bild(seed=2))
        for name, b in {"jpeg": _jpeg(mit, 75), "zuschnitt": mit.crop((37, 11, 700, 950)),
                        "kleiner": _jpeg(mit.resize((624, 912), Image.LANCZOS), 85)}.items():
            with self.subTest(name):
                self.assertTrue(Z.finden(b))

    def test_kein_fehlalarm(self):
        for b in (_bild(seed=3), Image.new("RGB", (512, 512), (120, 120, 120)), Image.linear_gradient("L"),
                  Image.new("RGB", (40, 40))):
            self.assertFalse(Z.finden(b))

    def test_gespeichertes_bild(self):
        import actions
        with tempfile.TemporaryDirectory() as d:
            bild, p, q = _bild(seed=4), Path(d) / "a.png", Path(d) / "b.jpg"
            bildstempel.speichern(bild, p)
            with Image.open(p) as im:
                im.load()
                self.assertTrue(np.array_equal(np.asarray(bildstempel.sauber(im)), np.asarray(bild)))
                im.convert("RGB").crop((0, 0, 832, 1100)).save(q, quality=85)      # Stempel und Angaben weg
            self.assertIn("NemiCLI", actions._bild_herkunft(q))
            bild.save(q)
            self.assertEqual("", actions._bild_herkunft(q))


if __name__ == "__main__":
    unittest.main()
