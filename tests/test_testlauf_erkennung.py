"""Testmodus: egal wie ein Test startet (python -m unittest, python tests\\test_x.py, pytest, Kindprozess eines
Tests) – er arbeitet auf TESTDATEN, nie auf den echten Daten, der echten Config oder dem echten Tresor."""
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import paths  # noqa: E402

PROBE = f"""
import sys
sys.path.insert(0, {str(ROOT / "core")!r})
import paths
print(paths.DATEN)
"""


class ErkennungTests(unittest.TestCase):
    def _ohne_marke(self, argv, main_spec=None, module=()):
        umgebung = {k: v for k, v in os.environ.items() if k != paths.TESTLAUF_MARKE}
        haupt = types.SimpleNamespace(__spec__=types.SimpleNamespace(name=main_spec) if main_spec else None)
        with mock.patch.dict(os.environ, umgebung, clear=True), mock.patch.object(sys, "argv", argv), \
                mock.patch.dict(sys.modules, {"__main__": haupt, **{m: types.ModuleType(m) for m in module}}):
            ergebnis = paths._testlauf()
            marke = os.environ.get(paths.TESTLAUF_MARKE)
        return ergebnis, marke

    def test_erkannt(self):
        for argv, spec, module in ((["x"], "unittest.__main__", ()), ([r"C:\p\tests\test_abc.py"], None, ()),
                                   ([r"C:\p\pytest.exe"], None, ()), (["x"], None, ("pytest",))):
            with self.subTest(argv=argv, spec=spec, module=module):
                self.assertEqual((True, "1"), self._ohne_marke(argv, spec, module))

    def test_normales_programm_ist_kein_testlauf(self):
        for argv in ([r"C:\Programme\NemiCLI\NemiCLI.exe"], [r"C:\p\main.py"], [r"C:\p\tester.py"], [""]):
            with self.subTest(argv=argv):
                self.assertEqual((False, None), self._ohne_marke(argv))

    def test_marke_gilt(self):
        with mock.patch.dict(os.environ, {paths.TESTLAUF_MARKE: "1"}), \
                mock.patch.object(sys, "argv", [r"C:\Programme\NemiCLI\NemiCLI.exe"]):
            self.assertTrue(paths._testlauf())


class KindprozessTests(unittest.TestCase):
    """Echte Kindprozesse: sie importieren paths neu und müssen bei TESTDATEN landen."""

    def _starten(self, dateiname: str) -> str:
        with tempfile.TemporaryDirectory() as d:
            skript = Path(d) / dateiname
            skript.write_text(PROBE, encoding="utf-8")
            umgebung = dict(os.environ, PYTHONIOENCODING="utf-8")
            umgebung[paths._TESTDATEN_FRISCH] = "1"           # nie die Testdaten des laufenden Laufs leeren
            if dateiname != "probe_mit_marke.py":
                umgebung.pop(paths.TESTLAUF_MARKE, None)
            r = subprocess.run([sys.executable, str(skript)], capture_output=True, text=True, encoding="utf-8",
                               env=umgebung, timeout=120, cwd=d)
        self.assertEqual(0, r.returncode, r.stderr[-1500:])
        return r.stdout.strip()

    def test_direkt_gestartete_testdatei(self):
        self.assertEqual(str(paths.TESTDATEN), self._starten("test_probe.py"))

    def test_kind_erbt_die_marke(self):
        self.assertTrue(paths._testlauf())                    # setzt die Marke in diesem Prozess
        self.assertEqual("1", os.environ.get(paths.TESTLAUF_MARKE))
        self.assertEqual(str(paths.TESTDATEN), self._starten("probe_mit_marke.py"))


if __name__ == "__main__":
    unittest.main()
