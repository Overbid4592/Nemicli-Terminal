"""Auto-Vollscan-Fenster in Qt Quick: Plan bleibt beim Öffnen unverändert, Klicks ändern ihn, Speichern schreibt ihn."""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import qt_testhilfe                                       # noqa: E402
from PySide6.QtWidgets import QApplication                 # noqa: E402

import quickbasis                                         # noqa: E402
import termin_quick as TQ                                 # noqa: E402

APP = QApplication.instance() or QApplication([])
PLAN = {"tage": [0, 2, 4, 6], "uhrzeit": "14:35", "systemstart": False}


class Bruecke(unittest.TestCase):
    def test_klicks(self):
        b = TQ.Bruecke(dict(PLAN))
        self.assertEqual(b.auswahl()["uhrzeit"], "14:35")
        b.tagUmschalten(1)
        b.uhrzeitSetzen(7, 5)
        b.systemstartUmschalten()
        a = b.auswahl()
        self.assertEqual((a["tage"], a["uhrzeit"], a["systemstart"]), ([0, 1, 2, 4, 6], "07:05", True))
        b.schnell(2)                                         # Wochenende
        self.assertEqual(b.auswahl()["tage"], [5, 6])
        b.schnell(3)                                         # Keinen – Systemstart ist noch an
        self.assertIn("Systemstart", b.stand["vorschau"])
        b.systemstartUmschalten()
        self.assertIn("Kein Zeitplan", b.stand["vorschau"])

    def test_speichern(self):
        b = TQ.Bruecke(dict(PLAN))
        with mock.patch.object(TQ.T, "plan_speichern") as speichern:
            b.speichern()
        speichern.assert_called_once_with([0, 2, 4, 6], "14:35", False)
        self.assertIn("Gespeichert", b.stand["status"])
        with mock.patch.object(TQ.T, "plan_speichern", side_effect=OSError("gesperrt")):
            b.speichern()
        self.assertIn("Nicht gespeichert", b.stand["status"])


class Fenster(unittest.TestCase):
    def test_oeffnen_aendert_die_uhrzeit_nicht(self):
        b = TQ.Bruecke(dict(PLAN))
        fenster, warnungen = quickbasis.huelle(quickbasis.qml_ordner() / TQ.QML_DATEI, {"termin": b}, "x", (660, 720))
        try:
            self.assertEqual(warnungen, [])
            fenster.show()
            for _ in range(5):
                APP.processEvents()
            self.assertEqual(b.auswahl()["uhrzeit"], "14:35")     # früher: Aufbau setzte 14:00 bzw. 00:00
            self.assertTrue(fenster.ansicht.rootObject().property("radBereit"))
        finally:
            fenster.close()
            fenster.deleteLater()

    def test_starten_mit_rueckfall(self):
        with mock.patch.object(TQ.quickbasis, "rueckfall_gewuenscht", return_value=True), \
                mock.patch("termin_fenster.TerminFenster") as alt, \
                mock.patch("gui_fenster.app_vorbereiten") as app, mock.patch("gui_fenster._dunkler_rahmen"):
            app.return_value.exec.return_value = 0
            self.assertEqual(TQ.starten(), 0)
        alt.assert_called_once()


def tearDownModule():
    qt_testhilfe.aufraeumen()


if __name__ == "__main__":
    unittest.main()
