"""Kopf-Editor in Qt Quick: Runden, Bilder, Übernehmen mit Rückfrage, QML ohne Warnung."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import qt_testhilfe                                       # noqa: E402
from PySide6.QtGui import QColor, QImage                   # noqa: E402
from PySide6.QtWidgets import QApplication                 # noqa: E402

import kopf_quick as KQ                                   # noqa: E402

APP = QApplication.instance() or QApplication([])


class Leitung:
    def __init__(self):
        self.gesendet = []

    def senden(self, auftrag):
        self.gesendet.append(auftrag)


def _bild(ordner: Path, name: str) -> str:
    img = QImage(8, 8, QImage.Format.Format_RGB32)
    img.fill(QColor("#336699"))
    pfad = ordner / name
    img.save(str(pfad))
    return str(pfad)


class Bruecke(unittest.TestCase):
    def setUp(self):
        self.l = Leitung()
        self.ja = True
        self.b = KQ.Bruecke(self.l, lambda *_a: self.ja)
        self.ordner = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.b.ereignis({"t": "start", "name": "B", "kern": "oval face"})
        self.b.ereignis({"t": "varianten", "nr": 2, "liste": [{"titel": "A", "kern": "a"}, {"titel": "Z", "kern": "z"}]})

    def test_runde_und_bilder(self):
        karten = self.b.stand["karten"]
        self.assertEqual([k["zustand"] for k in karten], ["wartet", "wartet", "leer", "leer", "leer", "leer"])
        self.b.ereignis({"t": "malt", "nr": 2, "i": 0})
        self.b.ereignis({"t": "bild", "nr": 1, "i": 1, "pfad": _bild(self.ordner, "alt.png")})   # alte Runde
        self.b.ereignis({"t": "bild", "nr": 2, "i": 1, "pfad": _bild(self.ordner, "x.png"),
                         "besser": _bild(self.ordner, "y.png")})
        self.b.ereignis({"t": "bild", "nr": 2, "i": 0, "pfad": str(self.ordner / "fehlt.png")})
        karten = self.b.stand["karten"]
        self.assertEqual(karten[0]["zustand"], "malt")
        self.assertEqual(karten[1]["zustand"], "fertig")
        self.assertTrue(karten[1]["pfad"].startswith("file:///") and karten[1]["besser"].endswith("y.png"))

    def test_erschaffen_und_uebernehmen(self):
        self.b.erschaffen("  Stupsnase ", True)
        self.assertEqual(self.l.gesendet[-1], {"op": "erschaffen", "wunsch": "Stupsnase", "korrektur": True})
        self.assertFalse(self.b.stand["erschaffen_an"])               # läuft
        self.b.erschaffen("nochmal", False)
        self.assertEqual(len(self.l.gesendet), 1)
        self.b.ereignis({"t": "bild", "nr": 2, "i": 0, "pfad": _bild(self.ordner, "a.png")})
        self.ja = False
        self.b.waehlen(0)
        self.assertEqual(len(self.l.gesendet), 1)
        self.assertFalse(self.b.stand["karten"][0]["gewaehlt"])
        self.ja = True
        self.b.waehlen(0)
        self.assertEqual(self.l.gesendet[-1], {"op": "uebernehmen", "nr": 2, "i": 0})
        self.b.waehlen(1)                                             # noch ohne Bild: nichts
        self.assertEqual(len(self.l.gesendet), 2)

    def test_neue_runde_waehrend_der_rueckfrage(self):
        self.b.ereignis({"t": "bild", "nr": 2, "i": 0, "pfad": _bild(self.ordner, "a.png")})

        def frage(*_):
            self.b.ereignis({"t": "varianten", "nr": 3, "liste": [{"titel": "Neu", "kern": "n"}]})
            return True
        self.b.frage = frage
        self.b.waehlen(0)
        self.assertEqual(self.l.gesendet[-1], {"op": "uebernehmen", "nr": 2, "i": 0})   # die Sitzung weist sie ab

    def test_karten_bleiben_im_modell_bestehen(self):
        # Bild, Markierung und Status melden nur Zeilen – sonst springt jede Karte auf „nachher“ zurück.
        m = self.b.karten_modell
        neu_gebaut = []
        m.modelReset.connect(lambda: neu_gebaut.append(1))
        self.b.ereignis({"t": "bild", "nr": 2, "i": 1, "pfad": _bild(self.ordner, "x.png"),
                         "besser": _bild(self.ordner, "y.png")})
        self.b._markieren(1)
        self.b.ereignis({"t": "status", "text": "malt", "laeuft": True})
        self.assertEqual(neu_gebaut, [])
        self.assertEqual((m.anzahl, m.zeile(1)["zustand"], m.zeile(1)["gewaehlt"]), (6, "fertig", True))
        self.assertTrue(self.b.stand["umschalter"])

    def test_esc_haelt_nur_eine_laufende_runde_an(self):
        self.b.stoppen()                                              # nichts läuft: nichts senden
        self.assertEqual(self.l.gesendet, [])
        self.b.erschaffen("x", False)
        self.b.stoppen()
        self.assertEqual(self.l.gesendet[-1], {"op": "stopp"})

    def test_ohne_kern_gesperrt(self):
        self.b.ereignis({"t": "start", "name": "B", "kern": ""})
        self.assertFalse(self.b.stand["erschaffen_an"])
        self.b.erschaffen("x", False)
        self.assertEqual(self.l.gesendet, [])


class Fenster(unittest.TestCase):
    def test_qml_ohne_warnung(self):
        fenster, warnungen = KQ.fenster_bauen(None)
        try:
            self.assertEqual(warnungen, [])
            fenster.bruecke.ereignis({"t": "varianten", "nr": 1, "liste": [{"titel": "A"}]})
            APP.processEvents()
            self.assertEqual(warnungen, [])
        finally:
            fenster.close()
            fenster.deleteLater()


def tearDownModule():
    qt_testhilfe.aufraeumen()


if __name__ == "__main__":
    unittest.main()
