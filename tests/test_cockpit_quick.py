"""Cockpit in Qt Quick: Werte für QML, Lage merken, Klick auf die Wache, kein Fokus beim Öffnen."""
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

import qt_testhilfe                                       # noqa: E402
from PySide6.QtCore import QObject, Qt, Signal             # noqa: E402
from PySide6.QtWidgets import QApplication                 # noqa: E402

import cockpit_fenster as CF                              # noqa: E402
import cockpit_quick as CQ                                # noqa: E402

APP = QApplication.instance() or QApplication([])
STAND = {"gpu": {"belegt": 15 * 2**30, "gesamt": 16 * 2**30, "last": 47, "temp": 61, "name": "Karte"},
         "tempo": {"zuletzt": 38, "mittel": 41, "verlauf": [10, 20, 40]},
         "kontext": {"voll": 1000, "gesamt": 4000, "modell": "m"},
         "aufgaben": [{"nr": 1, "titel": "A"}], "anteil": 0.5,
         "todo": {"erledigt": 1, "gesamt": 2, "punkte": [{"zeichen": "✅", "text": "x"}]}, "wache": "ruhig"}


class Leitung(QObject):
    ereignis = Signal(object)
    getrennt = Signal()

    def __init__(self):
        super().__init__()
        self.gesendet = []

    def senden(self, auftrag):
        self.gesendet.append(auftrag)


class Ansicht(unittest.TestCase):
    def test_werte(self):
        a = CQ.ansicht(STAND)
        self.assertEqual(a["gpu"]["vram_farbe"], CF.ROT)                 # 94 % belegt
        self.assertEqual(a["gpu"]["vram_text"], "15,0 / 16 GB")
        self.assertEqual(a["tempo"]["verlauf"], [0.25, 0.5, 1.0])
        self.assertIn("zuletzt 38", a["tempo"]["text"])
        self.assertEqual((a["kontext"]["anteil"], a["kontext"]["text"]), (0.25, "1,0k / 4,0k"))
        self.assertEqual((a["hg"]["sichtbar"], a["hg"]["anteil"]), (True, 0.5))
        self.assertEqual(a["todo"]["titel"], "📋 Todo  1/2")
        self.assertTrue(a["wache"]["sichtbar"])

    def test_leer(self):
        a = CQ.ansicht({})
        self.assertFalse(a["gpu"]["da"])
        self.assertEqual(a["tempo"]["text"], "noch keine Antwort")
        self.assertFalse(a["hg"]["sichtbar"] or a["todo"]["sichtbar"] or a["wache"]["sichtbar"])
        self.assertEqual(a["hg"]["anteil"], -1.0)


class Fenster(unittest.TestCase):
    def test_lage_klick_und_qml(self):
        l = Leitung()
        f = CQ.CockpitQuick(l)
        try:
            self.assertEqual(f.warnungen, [])
            self.assertTrue(f.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating))
            self.assertEqual(l.gesendet, [{"op": "laden"}])
            f._ereignis({"t": "stand", **STAND})
            f._ereignis({"t": "lage", "lage": [10, 20, 400, 700], "oben": False})
            APP.processEvents()
            self.assertFalse(f.bruecke.oben)
            f.bruecke.klick("wache")
            self.assertEqual(l.gesendet[-1], {"op": "klick", "ziel": "wache"})
            f.bruecke.obenUmschalten(True)
            letzte = l.gesendet[-1]
            self.assertEqual((letzte["op"], letzte["oben"]), ("lage", True))
        finally:
            f._lage_da = False
            f.hide()
            f.deleteLater()


def tearDownModule():
    qt_testhilfe.aufraeumen()


if __name__ == "__main__":
    unittest.main()
