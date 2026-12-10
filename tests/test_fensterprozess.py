"""Fenster-Prozesse: keine Leitung ins Terminal, Ausgaben im fenster.log.

python -m unittest tests.test_fensterprozess
"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("core",):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import debugbericht
import fensterprozess as FP

KIND = ("import sys; print('aus stdout'); print('qt.qpa.mime: Retrying to obtain clipboard.', file=sys.stderr); "
        "print('stdin leer' if sys.stdin.read() == '' else 'stdin offen')")


class Fensterprozess(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.object(debugbericht, "ordner", return_value=self.tmp / "Debug")
        p.start()
        self.addCleanup(p.stop)

    def test_ausgaben_im_log_statt_im_terminal(self):
        FP.starten([sys.executable, "-c", KIND, "--probe"]).wait(30)
        text = (self.tmp / "Debug" / FP.LOG_NAME).read_text(encoding="utf-8")
        self.assertRegex(text, r"^--- \d{4}-\d\d-\d\d \d\d:\d\d:\d\d --probe\n")
        for zeile in ("aus stdout", "qt.qpa.mime: Retrying to obtain clipboard.", "stdin leer"):
            self.assertIn(zeile, text)

    def test_grosses_log_beginnt_neu(self):
        log = self.tmp / "Debug" / FP.LOG_NAME
        log.parent.mkdir(parents=True)
        log.write_text("alt\n" * (FP.LOG_MAX // 4 + 10), encoding="utf-8")
        FP.starten([sys.executable, "-c", "print('neu')"]).wait(30)
        text = log.read_text(encoding="utf-8")
        self.assertNotIn("alt", text)
        self.assertIn("neu", text)

    def test_ohne_debug_ordner_verworfen(self):
        with mock.patch.object(FP, "log_datei", return_value=None):
            self.assertEqual(FP.starten([sys.executable, "-c", "print('weg')"]).wait(30), 0)


if __name__ == "__main__":
    unittest.main()
