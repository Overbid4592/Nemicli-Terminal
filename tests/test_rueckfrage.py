"""Gemeinsame Rückfrage der Fenster: Beschriftung, Vorgabe und Ergebnis (offscreen, ohne Anzeige)."""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "ui"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)
sys.path.insert(0, str(Path(__file__).resolve().parent))

import qt_testhilfe  # noqa: E402

tearDownModule = qt_testhilfe.aufraeumen

try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import rueckfrage
    from PySide6.QtWidgets import QApplication, QMessageBox
except ImportError:                                   # PySide6 fehlt
    rueckfrage = None


@unittest.skipIf(rueckfrage is None, "PySide6 fehlt")
class Rueckfrage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def _fragen(self, klick: str | None, **kw) -> tuple[bool, dict]:
        gesehen: dict = {}

        def zeigen(box):
            gesehen["knoepfe"] = [k.text() for k in box.buttons()]
            gesehen["vorgabe"] = box.defaultButton().text()
            gesehen["esc"] = box.escapeButton().text()
            if klick:
                next(k for k in box.buttons() if k.text() == klick).click()
            return 0

        with mock.patch.object(QMessageBox, "exec", zeigen):
            return rueckfrage.fragen(None, "Titel", "Frage?", **kw), gesehen

    def test_vorgabe_ist_die_absage(self):
        ergebnis, gesehen = self._fragen(None, ja="Löschen")
        self.assertFalse(ergebnis)
        self.assertEqual(sorted(gesehen["knoepfe"]), ["Abbrechen", "Löschen"])
        self.assertEqual(gesehen["vorgabe"], "Abbrechen")
        self.assertEqual(gesehen["esc"], "Abbrechen")

    def test_ja_und_nein(self):
        self.assertTrue(self._fragen("Löschen", ja="Löschen")[0])
        self.assertFalse(self._fragen("Abbrechen", ja="Löschen")[0])

    def test_vorgabe_ja_nur_auf_wunsch(self):
        _, gesehen = self._fragen(None, nein="Nein", vorgabe_ja=True)
        self.assertEqual(gesehen["vorgabe"], "Ja")
        self.assertEqual(gesehen["esc"], "Nein")


if __name__ == "__main__":
    unittest.main()
