"""Antwort-Blase der Fenster-Kugel (Office, Wache): wächst mit dem Text, bleibt aber im Fenster – Name und ✕
sichtbar, lange Antworten rollen."""
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from PySide6.QtWidgets import QApplication, QWidget
    import office_kugel
    import qt_testhilfe
    tearDownModule = qt_testhilfe.aufraeumen
except ImportError:                                   # PySide6 fehlt
    office_kugel = None

LANG = "\n\n".join(f"**Absatz {i}:** " + "Die Wache hat hier sehr viel zu erklären. " * 6 for i in range(40))


@unittest.skipIf(office_kugel is None, "PySide6 fehlt")
class BlaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.fenster = QWidget()
        self.fenster.resize(1000, 700)
        self.fenster.show()
        self.addCleanup(self.fenster.deleteLater)
        self.addCleanup(self.fenster.close)
        self.ai = office_kugel.OfficeAI(self.fenster, lambda: "")
        self.ai.anordnen()

    def _antwort(self, text):
        self.ai.laufend = 1
        self.ai.antwort(1, text)
        for _ in range(3):
            QApplication.processEvents()
            self.ai.anordnen()
        return self.ai.blase

    def test_lange_antwort_bleibt_im_fenster_und_rollt(self):
        blase = self._antwort(LANG)
        self.assertGreaterEqual(blase.y(), 0)                              # Oberkante mit ✕ im Fenster
        self.assertLessEqual(blase.y() + blase.height(), self.fenster.height())
        leiste = blase.rollen.verticalScrollBar()
        self.assertGreater(leiste.maximum(), 0)                            # der Rest rollt
        self.assertEqual(0, leiste.value())                                # neue Antwort beginnt oben
        self.assertGreater(blase.text.height(), blase.rollen.height())

    def test_kurze_antwort_bleibt_klein(self):
        blase = self._antwort("Alles ruhig.")
        self.assertLess(blase.height(), 200)
        self.assertEqual(0, blase.rollen.verticalScrollBar().maximum())

    def test_waechst_mit_dem_text(self):
        klein = self._antwort("Eine Zeile.").height()
        mittel = self._antwort("\n\n".join(["Ein Absatz mit etwas Text."] * 6)).height()
        self.assertGreater(mittel, klein)

    def test_kleineres_fenster_kleinere_blase(self):
        hoch = self._antwort(LANG).height()
        self.fenster.resize(1000, 450)
        QApplication.processEvents()
        self.ai.anordnen()
        self.assertLess(self.ai.blase.height(), hoch)
        self.assertGreaterEqual(self.ai.blase.y(), 0)


if __name__ == "__main__":
    unittest.main()
