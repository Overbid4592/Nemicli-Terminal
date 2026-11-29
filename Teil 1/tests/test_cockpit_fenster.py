"""🧭 Cockpit-Fenster (ui/cockpit_fenster.py, offscreen): Werte anzeigen, Lage, Klick, Schließen über die Sitzung."""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cockpit  # noqa: E402
import qt_testhilfe  # noqa: E402

tearDownModule = qt_testhilfe.aufraeumen

try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import cockpit_fenster as CF
    from PySide6.QtCore import QObject, Signal
    from PySide6.QtWidgets import QApplication
except ImportError:                                   # PySide6 fehlt
    CF = None

STAND = {"t": "stand", "gpu": {"name": "RTX 5060 Ti", "last": 100, "belegt": int(11.3 * 2**30), "gesamt": 16 * 2**30,
                               "temp": 61},
         "tempo": {"jetzt": None, "zuletzt": 7.0, "mittel": 40.0, "verlauf": [30, 50, 7]},
         "kontext": {"voll": 45600, "gesamt": 1_050_000, "modell": "ollama_cloud:mimo"},
         "aufgaben": [{"nr": 1, "titel": "🎬 erzeuge dein Video"}], "fortschritt": "Video: Schritt 2/30",
         "anteil": 2 / 30, "todo": {"erledigt": 1, "gesamt": 2, "punkte": [{"zeichen": "✓", "text": "A", "fertig": True},
                                                                         {"zeichen": "○", "text": "B", "fertig": False}]},
         "wache": "🟡 3 Alarme offen"}


@unittest.skipIf(CF is None, "PySide6 fehlt")
class Fenster(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])

        class Leitung(QObject):
            ereignis = Signal(object)
            getrennt = Signal()

            def __init__(self):
                super().__init__()
                self.auftraege = []

            def senden(self, a):
                self.auftraege.append(a)

        self.leitung = Leitung()
        self.f = CF.Cockpit(self.leitung)
        self.addCleanup(self.f.deleteLater)

    def test_meldet_sich_und_zeigt_die_werte(self):
        self.assertEqual(self.leitung.auftraege[0], {"op": "laden"})
        self.leitung.ereignis.emit(STAND)
        self.assertEqual(self.f.vram_text.text(), "11,3 / 16 GB")
        self.assertEqual(self.f.last_text.text(), "100 %  61°")
        self.assertIn("zuletzt 7 · Mittel 40", self.f.tempo_text.text())
        self.assertEqual(self.f.kontext_text.text(), "45,6k / 1,05M")
        self.assertIn("#1 🎬 erzeuge dein Video", self.f.hg_text.text())
        self.assertAlmostEqual(self.f.hg_balken.anteil, 2 / 30)
        self.assertIn("○ B", self.f.todo_text.text())
        self.assertEqual(self.f.wache_text.text(), "🟡 3 Alarme offen")
        self.assertFalse(self.f.k_hg.isHidden())
        self.leitung.ereignis.emit({**STAND, "aufgaben": [], "todo": {}, "wache": ""})
        self.assertTrue(self.f.k_hg.isHidden() and self.f.k_todo.isHidden() and self.f.k_wache.isHidden())

    def test_echte_daten_der_sitzung_passen(self):
        from unittest import mock
        with mock.patch.object(cockpit, "gpu", return_value=None):
            self.f.zeigen(cockpit.daten({"model": "m", "ctx": 10, "ctx_max": 100}))
        self.assertEqual(self.f.gpu_name.text(), "keine NVIDIA-Karte erkannt")

    def test_lage_klick_und_schliessen(self):
        self.leitung.ereignis.emit({"t": "lage", "lage": [50, 60, 430, 640], "oben": False})
        self.assertFalse(self.f.pin.isChecked())
        self.assertEqual((self.f.width(), self.f.height()), (430, 640))
        self.f._lage_senden()
        lage = self.leitung.auftraege[-1]
        self.assertEqual((lage["op"], lage["breite"], lage["oben"]), ("lage", 430, False))
        self.f.k_wache.klick()
        self.assertEqual(self.leitung.auftraege[-1], {"op": "klick", "ziel": "wache"})
        self.leitung.ereignis.emit({"t": "schliessen"})
        self.assertFalse(self.f.isVisible())

    def test_lage_ausserhalb_aller_bildschirme_wird_ersetzt(self):
        self.f._lage_setzen([90000, 90000, 420, 660], True)
        self.assertTrue(any(s.availableGeometry().intersects(self.f.geometry()) for s in self.app.screens()))


if __name__ == "__main__":
    unittest.main()
