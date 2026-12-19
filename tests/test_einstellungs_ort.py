"""Ort der Einstellungs-Dateien (paths.einstellung) und Lage der Teile von main.py."""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for _d in ("tests", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import main_quelle                      # noqa: E402
import paths                            # noqa: E402
import test_sicherheit_statisch as ST   # noqa: E402
from wache import zugang                # noqa: E402

NAME = "nemicli.config.json"


class Ort(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.install = Path(tmp.name)
        p = patch.object(paths, "INSTALL", self.install)
        p.start()
        self.addCleanup(p.stop)
        self.oben = self.install / NAME
        self.neu = self.install / "Einstellungen" / NAME
        self.neu.parent.mkdir()

    def test_frisch_im_ordner(self):
        self.assertEqual(self.neu, paths.einstellung(NAME))

    def test_frueherer_platz_gilt_weiter(self):
        self.oben.write_text("{}", encoding="utf-8")
        self.assertEqual(self.oben, paths.einstellung(NAME))

    def test_ordner_geht_vor(self):
        self.oben.write_text("{}", encoding="utf-8")
        self.neu.write_text("{}", encoding="utf-8")
        self.assertEqual(self.neu, paths.einstellung(NAME))

    def test_exe_neben_der_exe(self):
        self.neu.write_text("{}", encoding="utf-8")
        with patch.object(paths, "FROZEN", True):
            self.assertEqual(self.oben, paths.einstellung(NAME))


class Hauptprogramm(unittest.TestCase):
    def test_alle_teile_da(self):
        for teil in main_quelle.TEILE:
            self.assertTrue((ROOT / teil).is_file(), teil)

    def test_sicherheitspruefung_umfasst_die_teile(self):
        geprueft = {ST._rel(p) for p in ST._dateien(".py")}
        self.assertLessEqual(set(main_quelle.TEILE), geprueft)

    def test_wache_bemerkt_geaenderte_teile(self):
        with tempfile.TemporaryDirectory() as t:
            install = Path(t)
            (install / "tools" / "wache").mkdir(parents=True)
            (install / "Hauptprogramm").mkdir()
            teil = install / "Hauptprogramm" / "main_start.py"
            teil.write_text("", encoding="utf-8")
            jetzt = time.time()
            with patch.object(zugang, "__file__", str(install / "tools" / "wache" / "zugang.py")):
                os.utime(teil, (jetzt - 100, jetzt - 100))
                self.assertFalse(zugang.code_neuer_als(jetzt - 50))
                os.utime(teil, (jetzt, jetzt))
                self.assertTrue(zugang.code_neuer_als(jetzt - 50))


if __name__ == "__main__":
    unittest.main()
