"""Entpacken-Fenster in Qt Quick: übernimmt die Arbeit des bisherigen Fensters, Anzeige über die Brücke."""
import os
import shutil
import sys
import tempfile
import threading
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

import entpacken_fenster as EF                            # noqa: E402
import entpacken_quick as EQ                              # noqa: E402

APP = QApplication.instance() or QApplication([])


class Fenster(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.f = EQ.EntpackenQuick(self.tmp / "a.zip", self.tmp / "a", self.tmp / "e.json", None, False)

    def tearDown(self):
        self.f.laeuft = False
        self.f.close()
        self.f.deleteLater()

    def test_arbeit_ist_die_des_bisherigen_fensters(self):
        for name in ("starten", "_arbeit", "_einlesen", "_frage", "_frage_zeigen", "_ergebnis_melden"):
            self.assertIs(getattr(EQ.EntpackenQuick, name), getattr(EF.EntpackenFenster, name), name)
        self.assertIs(EQ.EntpackenQuick.closeEvent, EF.EntpackenFenster.closeEvent)

    def test_qml_und_anzeige(self):
        self.assertEqual(self.f.warnungen, [])
        b = self.f.bote
        b.phase.emit("Schritt 1")
        b.protokoll.emit("Kopf", "head")
        b.protokoll.emit("Achtung", "warn")
        b.fortschritt.emit(250, 1000, "250 von 1000")
        APP.processEvents()
        st = self.f.bruecke.stand
        self.assertEqual((st["phase"], st["prozent"], st["status"]), ("Schritt 1", 250, "250 von 1000"))
        m = self.f.bruecke.zeilen
        self.assertEqual([m.zeile(i)["ton"] for i in range(m.anzahl)], ["cyan", "warn"])
        self.assertTrue(m.zeile(0)["fett"])
        (self.tmp / "a").mkdir()
        b.fertig.emit({"code": 0, "dateien": 3, "ordner": 1, "geprueft": True})
        APP.processEvents()
        st = self.f.bruecke.stand
        self.assertTrue(st["fertig"] and st["ordner"])
        self.assertEqual(st["prozent"], 1000)
        self.assertIn("Dateien: 3", st["ende"])

    def test_schutzfrage_bei_abbruch_nein(self):
        self.f.abbruch.set()
        self.assertFalse(self.f._frage("verdächtig"))

    def test_schliessen_waehrend_der_arbeit_bricht_ab(self):
        self.f.laeuft = True
        self.f.close()
        self.assertTrue(self.f.abbruch.is_set())
        self.assertTrue(self.f.schliessen_nach_ende)
        self.assertFalse(self.f.bruecke.stand["abbrechen_an"])

    def test_protokoll_ist_begrenzt(self):
        with mock.patch.object(EQ, "PROTOKOLL_MAX", 3):
            for i in range(5):
                self.f.bruecke.zeile(f"z{i}", "info")
        m = self.f.bruecke.zeilen
        self.assertEqual([m.zeile(i)["zeile"] for i in range(m.anzahl)], ["z2", "z3", "z4"])


class Start(unittest.TestCase):
    def test_rueckfall(self):
        with mock.patch.object(EQ.quickbasis, "rueckfall_gewuenscht", return_value=True), \
                mock.patch.object(EQ.EF, "EntpackenFenster") as alt, mock.patch("gui_fenster.app_vorbereiten"), \
                mock.patch("gui_fenster._dunkler_rahmen"), mock.patch.object(EQ.QTimer, "singleShot"):
            self.assertEqual(EQ.hauptprogramm(["q.zip", "z", "e.json"]), 0)
        alt.assert_called_once()
        self.assertEqual(EQ.hauptprogramm([]), 2)                 # fehlende Argumente


def tearDownModule():
    qt_testhilfe.aufraeumen()


if __name__ == "__main__":
    unittest.main()
