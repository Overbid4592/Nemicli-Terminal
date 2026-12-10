"""Musik-Fenster in Qt Quick: Aufträge an die Sitzung, Prüfungen, Songs, nur Klangdateien öffnen."""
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

import musik_quick as MQ                                  # noqa: E402

APP = QApplication.instance() or QApplication([])
FELDER = {"wunsch": "Sommer", "sekunden": 90, "gesang": True, "planer": False, "titel": " T ", "stil": "pop",
          "text": "[Verse]", "sprache": "de", "bpm": "112", "tonart": "", "seed": "", "naehe": 30}


class Leitung:
    def __init__(self):
        self.gesendet = []

    def senden(self, auftrag):
        self.gesendet.append(auftrag)


class Bruecke(unittest.TestCase):
    def setUp(self):
        self.l = Leitung()
        self.b = MQ.Bruecke(self.l)

    def test_ausarbeiten_und_komponieren(self):
        self.b.ausarbeiten(dict(FELDER))
        a = self.l.gesendet[-1]
        self.assertEqual((a["op"], a["wunsch"], a["sekunden"], a["entwurf"]["titel"]), ("ausarbeiten", "Sommer", 90, "T"))
        self.assertTrue(self.b.stand["laeuft"])
        self.b.komponieren(dict(FELDER))                        # läuft noch: nichts
        self.assertEqual(len(self.l.gesendet), 1)
        self.b.ereignis({"t": "entwurf", "titel": "X", "sekunden": "60s"})
        self.assertFalse(self.b.stand["laeuft"])
        self.b.komponieren(dict(FELDER, gesang=False))
        k = self.l.gesendet[-1]
        self.assertEqual((k["op"], k["bpm"], k["seed"], k["text"], k["planen"]), ("komponieren", 112, None, "[Instrumental]", False))

    def test_pruefungen(self):
        self.b.komponieren(dict(FELDER, stil=""))
        self.assertIn("Stil", self.b.stand["status"])
        self.b.komponieren(dict(FELDER, bpm="schnell"))
        self.assertIn("Zahlen", self.b.stand["status"])
        self.b.covern(dict(FELDER), "")
        self.assertIn("markieren", self.b.stand["status"])
        self.assertEqual(self.l.gesendet, [])

    def test_songs_cover_stopp(self):
        self.b.ereignis({"t": "songs", "name": "B", "liste": ["C:/a.wav", "C:/b.wav"]})
        self.assertEqual(self.b.stand["kopf"], "🎵 Musik mit B")
        self.b.waehlen(1)
        self.b.covern(dict(FELDER), "")
        self.assertEqual((self.l.gesendet[-1]["vorlage"], self.l.gesendet[-1]["naehe"]), ("C:/b.wav", 0.3))
        self.b.stoppen()
        self.assertEqual(self.l.gesendet[-1], {"op": "stopp"})
        self.assertFalse(self.b.stand["stopp_an"])
        self.assertIn("halte an", self.b.stand["status"])
        with mock.patch.object(MQ.MusikFenster, "_oeffnen") as oeffnen:
            self.b.ereignis({"t": "fertig", "pfad": "C:/neu.wav", "sekunden": 60, "rechnen": 30, "seed": 1})
        oeffnen.assert_called_once_with("C:/neu.wav")
        self.assertEqual((self.b.songs[0], self.b.gewaehlt), ("C:/neu.wav", 0))

    def test_cover_aus_datei(self):
        self.b.datei_waehlen = lambda: "C:/eigene.mp3"
        self.b.coverDatei(dict(FELDER))
        self.assertEqual(self.l.gesendet[-1]["vorlage"], "C:/eigene.mp3")


class Fenster(unittest.TestCase):
    def test_qml_und_entwurf_in_die_felder(self):
        fenster, warnungen = MQ.fenster_bauen(None)
        try:
            self.assertEqual(warnungen, [])
            fenster.bruecke.ereignis({"t": "entwurf", "titel": "Neu", "stil": "rock", "text": "", "sekunden": 120})
            APP.processEvents()
            felder = fenster.ansicht.rootObject().felder().toVariant()
            self.assertEqual((felder["titel"], felder["stil"], felder["sekunden"]), ("Neu", "rock", 120))
        finally:
            fenster.close()
            fenster.deleteLater()


def tearDownModule():
    qt_testhilfe.aufraeumen()


if __name__ == "__main__":
    unittest.main()
