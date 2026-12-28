"""Entladen ohne Stillstand: Krea-RAM-Kopien werden Stück für Stück freigegeben, mit Pause
dazwischen; Krea räumt nach 30 Sekunden ohne Bild."""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("", "core", "engines"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

class Krea(unittest.TestCase):
    def test_dreissig_sekunden_und_ram_stueckweise(self):
        import krea
        self.assertEqual(krea.DEFAULTS["entladen_nach"], 30)
        pausen = []
        with mock.patch.dict(krea._RAM, {"text": ("a", 1), "dit": ("b", 2), "vae": ("c", 3)}, clear=True), \
                mock.patch.object(krea.time, "sleep", side_effect=pausen.append), \
                mock.patch.object(krea, "_frei"):
            krea.entladen()
            self.assertEqual(krea._RAM, {})
        self.assertEqual(pausen.count(0.02), 3)


if __name__ == "__main__":
    unittest.main()
