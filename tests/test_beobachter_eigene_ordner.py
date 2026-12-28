"""Beobachter: eigene Zustandsdateien im Programm- und Datenordner lösen keinen Rundenhinweis aus.

python -m unittest discover -s tests -p test_beobachter_eigene_ordner.py
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("tests", "core"):
    if str(ROOT / sub) not in sys.path:
        sys.path.insert(0, str(ROOT / sub))
import main_quelle  # noqa: E402,F401

import beobachter  # noqa: E402
import paths       # noqa: E402


class EigeneOrdner(unittest.TestCase):
    def setUp(self):
        beobachter.zuruecksetzen()
        self.addCleanup(beobachter.zuruecksetzen)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.programm, self.daten, self.fremd = (Path(tmp.name) / n for n in ("programm", "daten", "fremd"))
        for d in (self.programm, self.daten, self.fremd):
            d.mkdir()
        for name, wert in (("INSTALL", self.programm), ("DATEN", self.daten)):
            p = mock.patch.object(paths, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def _hinweis_nach_aenderung(self, ordner: Path) -> str:
        beobachter.gelistet(ordner, {"a.txt"})
        beobachter.runde_hinweis({})
        (ordner / ".zustand").write_text("x", encoding="utf-8")
        st = ordner.stat()
        os.utime(ordner, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
        return beobachter.runde_hinweis({})

    def test_eigene_ordner_bleiben_still(self):
        for ordner in (self.programm, self.daten):
            with self.subTest(ordner.name):
                self.assertEqual("", self._hinweis_nach_aenderung(ordner))
                self.assertEqual([], beobachter.letzter_kurz)

    def test_andere_ordner_und_unterordner_melden_weiter(self):
        unter = self.daten / "Notizen"
        unter.mkdir()
        for ordner in (self.fremd, unter):
            with self.subTest(ordner.name):
                self.assertIn("Inhalt geändert", self._hinweis_nach_aenderung(ordner))

    def test_neue_namen_nennt_das_naechste_auflisten(self):
        beobachter.gelistet(self.programm, {"a.txt"})
        self.assertIn("neu: b.txt", beobachter.gelistet(self.programm, {"a.txt", "b.txt"}))


if __name__ == "__main__":
    unittest.main()
