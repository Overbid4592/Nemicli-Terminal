"""Cloud-Modell wählen: Die Anbieter-Bibliothek lädt im Faden, nicht in der Hauptschleife.

python -m unittest tests.test_nachladen_cloud
"""
import ast
import asyncio
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
QUELLE = ROOT / "Hauptprogramm" / "main_dienste.py"
for sub in ("", "core", "engines"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import models as M             # noqa: E402


class Nachladen(unittest.TestCase):
    def setUp(self):
        baum = ast.parse(QUELLE.read_text(encoding="utf-8"))
        teile = [n for n in baum.body if getattr(n, "name", "") in ("cloud_backend", "_cloud_bibliothek_laden")]
        self.ns = {"asyncio": asyncio, "sys": NS(modules={}), "M": M, "_cloud_backend_bauen": lambda ref, s: ref}
        exec(compile(ast.Module(teile, []), str(QUELLE), "exec"), self.ns)

    def _waehlen(self, ref, fehler=None):
        geladen = []

        def laden(name):
            geladen.append((name, threading.current_thread() is threading.main_thread()))
            if fehler:
                raise fehler
        with mock.patch("importlib.import_module", laden), \
                mock.patch.dict(sys.modules, {"zeichensperre": NS(sperren=lambda b: b)}):
            self.assertEqual(asyncio.run(self.ns["cloud_backend"](ref)), ref)
        return geladen

    def test_laedt_im_faden(self):
        self.assertEqual(self._waehlen("anthropic:modell"), [("anthropic", False)])
        self.assertEqual(self._waehlen("openai:modell"), [("openai", False)])

    def test_fehlende_bibliothek_meldet_erst_das_backend(self):
        self.assertEqual(self._waehlen("anthropic:modell", ImportError("fehlt")), [("anthropic", False)])


if __name__ == "__main__":
    unittest.main()
