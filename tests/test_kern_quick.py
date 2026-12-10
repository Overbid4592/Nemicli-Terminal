"""Kern-Fenster in Qt Quick: Laden, Ungespeichert-Schutz, JSON-Prüfung, Speichern, Färben, QML ohne Warnung."""
import json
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
from PySide6.QtGui import QTextDocument                    # noqa: E402
from PySide6.QtWidgets import QApplication                 # noqa: E402

import kern_quick as KQ                                   # noqa: E402

APP = QApplication.instance() or QApplication([])
TEXT = json.dumps({"kern": "green eyes", "gesperrt": True, "zahl": 3}, indent=2)


class Leitung:
    def __init__(self):
        self.gesendet = []

    def senden(self, auftrag):
        self.gesendet.append(auftrag)


class Bruecke(unittest.TestCase):
    def setUp(self):
        self.l = Leitung()
        self.antwort = True
        self.b = KQ.Bruecke(self.l, lambda *_a: self.antwort)
        self.texte, self.titel = [], []
        self.b.textNeu.connect(self.texte.append)
        self.b.titelNeu.connect(self.titel.append)
        self.b.ereignis({"t": "stand", "name": "Beispiel", "json": TEXT, "basis": {"gesperrt": True}})

    def test_laden(self):
        self.assertEqual(self.texte, [TEXT])
        st = self.b.stand
        self.assertEqual((st["kopf"], st["gesperrt"], st["ungespeichert"]), ("🧬 Kern von Beispiel", True, False))

    def test_aendern_speichern(self):
        self.b.textGeaendert(TEXT.replace("green", "blue"))
        self.assertTrue(self.b.stand["ungespeichert"])
        self.assertTrue(self.titel[-1].endswith("●"))
        self.b.speichern()
        self.assertEqual(self.l.gesendet[-1]["op"], "speichern")
        self.assertIn("blue", self.l.gesendet[-1]["json"])
        self.assertEqual(self.l.gesendet[-1]["name"], "Beispiel")

    def test_kaputtes_json_wird_nicht_gesendet(self):
        self.b.textGeaendert("{ kaputt")
        self.b.speichern()
        self.assertEqual(self.l.gesendet, [])
        self.assertIn("Kein gültiges JSON", self.b.stand["status"])

    def test_neu_laden_fragt_bei_aenderungen(self):
        self.b.textGeaendert("{}")
        self.antwort = False
        self.b.neuLaden()
        self.assertEqual(self.l.gesendet, [])
        self.antwort = True
        self.b.neuLaden()
        self.assertEqual(self.l.gesendet, [{"op": "laden"}])

    def test_getrennt_und_kleidung(self):
        self.b.ereignis({"t": "stand", "name": "B", "json": "{}", "basis": {}, "kleidung": ["dress"]})
        self.assertIn("Kleidung", self.b.stand["status"])
        self.b.getrennt()
        self.b.speichern()
        self.assertEqual(self.l.gesendet, [])
        self.assertFalse(self.b.stand["verbunden"])

    def test_faerben(self):
        dok = QTextDocument(TEXT)
        farben = KQ.JsonFarben(dok)
        farben.rehighlight()
        formate = {(r.start, r.length) for r in dok.findBlockByNumber(1).layout().formats()}
        self.assertTrue(formate)                               # Schlüssel und Text eingefärbt


class Fenster(unittest.TestCase):
    def test_qml_und_schliessen_fragt(self):
        fenster, warnungen = KQ.fenster_bauen(None)
        try:
            self.assertEqual(warnungen, [])
            b = fenster.bruecke
            b.ereignis({"t": "stand", "name": "B", "json": TEXT, "basis": {}})
            APP.processEvents()
            b.textGeaendert("{}")
            with mock.patch("kern_fenster.ja_nein", return_value=False) as frage:
                self.assertFalse(fenster.close())                # ungespeichert -> Nein -> bleibt offen
            frage.assert_called_once()
        finally:
            fenster.bruecke = None
            fenster.close()
            fenster.deleteLater()


def tearDownModule():
    qt_testhilfe.aufraeumen()


if __name__ == "__main__":
    unittest.main()
