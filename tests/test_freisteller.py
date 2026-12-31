"""rembg laden: der echte Grund steht in der Meldung, auch wenn ein Helferpaket den Import abbricht.

python -m unittest tests.test_freisteller
"""

import builtins
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import freisteller                                     # noqa: E402

_IMPORT = builtins.__import__


class Laden(unittest.TestCase):
    def meldung(self, fehler) -> str:
        def kaputt(name, *a, **k):
            if name == "rembg":
                raise fehler
            return _IMPORT(name, *a, **k)
        with mock.patch.object(builtins, "__import__", kaputt), self.assertRaises(RuntimeError) as f:
            freisteller.laden()
        return str(f.exception)

    def test_fehlt_wirklich(self):
        self.assertIn("rembg fehlt", self.meldung(ModuleNotFoundError("No module named 'rembg'", name="rembg")))

    def test_helferpaket_fehlt(self):
        text = self.meldung(ModuleNotFoundError("No module named 'numba'", name="numba"))
        self.assertIn("numba fehlt", text)
        self.assertNotIn("rembg fehlt", text)

    def test_pakete_passen_nicht_zusammen(self):
        for fehler in (ImportError("Numba needs NumPy 2.5 or less"),
                       AttributeError("module 'numpy' has no attribute 'row_stack'")):
            text = self.meldung(fehler)
            self.assertIn(str(fehler), text)
            self.assertNotIn("rembg fehlt", text)

    def test_rembg_beendet_das_programm_nicht(self):
        self.assertIn("onnxruntime", self.meldung(SystemExit(1)))

    def test_laedt(self):
        attrappe = types.ModuleType("rembg")
        attrappe.new_session, attrappe.remove = "sitzung", "weg"
        with mock.patch.dict(sys.modules, {"rembg": attrappe}):
            self.assertEqual(("sitzung", "weg"), freisteller.laden())


if __name__ == "__main__":
    unittest.main()
