"""LoRA-Werkstatt in Qt Quick: Bilder sammeln und wählen, Prüfung, Training starten, Bibliothek, nur Bilddateien."""
import atexit
import os
import shutil
import sys
import tempfile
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
from PySide6.QtCore import QUrl                            # noqa: E402
from PySide6.QtGui import QColor, QImage                   # noqa: E402
from PySide6.QtWidgets import QApplication                 # noqa: E402

import lora_quick as LQ                                   # noqa: E402

APP = QApplication.instance() or QApplication([])


class Leitung:
    def __init__(self):
        self.gesendet = []

    def senden(self, auftrag):
        self.gesendet.append(auftrag)


def _bilder(n: int) -> list[str]:
    ordner = Path(tempfile.mkdtemp())
    atexit.register(shutil.rmtree, ordner, True)
    pfade = []
    for i in range(n):
        img = QImage(8, 8, QImage.Format.Format_RGB32)
        img.fill(QColor("#123456"))
        p = ordner / f"b{i}.png"
        img.save(str(p))
        pfade.append(str(p))
    (ordner / "boese.bat").write_text("echo", encoding="utf-8")
    return pfade


class Bruecke(unittest.TestCase):
    def setUp(self):
        self.l = Leitung()
        self.b = LQ.Bruecke(self.l)
        self.pfade = _bilder(12)

    def test_dazu_ohne_doppelte_und_als_url(self):
        self.b.dazu([QUrl.fromLocalFile(p).toString() for p in self.pfade[:3]])
        self.b.dazu(self.pfade[:5])                                      # 3 schon da
        self.assertEqual(len(self.b.bilder), 5)
        st = self.b.stand
        m = self.b.bild_modell
        self.assertEqual(m.anzahl, 5)
        self.assertTrue(all(m.zeile(i)["url"].startswith("file:///") for i in range(5)))
        self.assertIn("5 von 5 gewählt", st["zaehler"])

    def test_umschalten_baut_das_raster_nicht_neu(self):
        # Nur die geänderte Zeile melden – ein Neuaufbau ließe das Raster nach oben springen.
        self.b.dazu(self.pfade[:3])
        neu_gebaut = []
        self.b.bild_modell.modelReset.connect(lambda: neu_gebaut.append(1))
        self.b.bildUmschalten(1)
        self.b.alleSetzen(False)
        self.assertEqual(neu_gebaut, [])
        self.assertEqual([self.b.bild_modell.zeile(i)["an"] for i in range(3)], [False, False, False])
        self.b.leeren()
        self.assertEqual(self.b.bild_modell.anzahl, 0)

    def test_pruefung_waehlt_schlechte_ab(self):
        self.b.dazu(self.pfade[:3])
        self.b.ereignis({"t": "pruefung", "gesichter": False, "bilder": [
            {"pfad": self.pfade[0], "zeichen": "✔️", "ok": True},
            {"pfad": self.pfade[1], "zeichen": "🛑", "hinweis": "doppelt", "ok": False}]})
        self.assertEqual([b["an"] for b in self.b.bilder], [True, False, True])
        self.assertIn("doppelt", self.b.bilder[1]["tipp"])
        self.assertIn("Gesichter nicht geprüft", self.b.stand["pruef"])

    def test_starten_prueft_name_und_menge(self):
        self.b.dazu(self.pfade[:2])
        self.b.starten(0)
        self.assertIn("Namen", self.b.stand["status"])
        self.b.nameGeaendert("Beispiel Figur")
        self.b.starten(0)
        self.assertIn("Mindestens", self.b.stand["status"])
        self.assertEqual(self.l.gesendet, [])
        self.b.dazu(self.pfade)
        self.b.ereignis({"t": "stand", "personas": ["P1", "P2"], "loras": []})
        self.b.starten(2)                                                 # Index 0 = nicht binden
        a = self.l.gesendet[-1]
        self.assertEqual((a["op"], a["binden"], a["schritte"], len(a["pfade"])), ("starten", "P2", 1000, 12))
        self.assertTrue(self.b.stand["laeuft"])

    def test_fortschritt_fertig_bibliothek(self):
        self.b.ereignis({"t": "fortschritt", "prozent": 40, "schritt": 400, "schritte": 1000, "rest_s": 600, "verlust": 0.1})
        self.assertEqual(self.b.stand["prozent"], 40.0)
        self.assertIn("Schritt 400/1000", self.b.stand["schritt"])
        self.b.ereignis({"t": "fertig", "name": "x", "sha256": "ab" * 32, "proben": [{"pfad": self.pfade[0], "staerke": 0.6}]})
        self.assertEqual(self.l.gesendet[-1], {"op": "stand"})
        self.assertTrue(self.b.stand["proben"][0]["url"])
        self.b.ereignis({"t": "stand", "personas": ["P1"], "loras": [{"name": "x", "datei": self.pfade[0]}]})
        self.b.bibWaehlen(0)
        self.b.binden(0)
        self.assertEqual(self.l.gesendet[-1], {"op": "binden", "lora": "x", "charakter": "P1"})
        self.b.loesen(0)
        self.assertEqual(self.l.gesendet[-1], {"op": "loesen", "charakter": "P1"})

    def test_nebenaktion_laesst_das_training_laufen(self):
        self.b.ereignis({"t": "fortschritt", "prozent": 40, "schritt": 400, "schritte": 1000})
        for ev in ({"t": "status", "text": "gepackt", "neben": True}, {"t": "fehler", "text": "x", "neben": True},
                   {"t": "gebunden", "lora": "x", "charakter": "P1", "sha256": "ab"},
                   {"t": "fehler", "text": "läuft schon", "laeuft": True}):
            self.b.ereignis(ev)
            self.assertTrue(self.b.stand["laeuft"], ev)
        self.b.ereignis({"t": "fehler", "text": "Training: x"})
        self.assertFalse(self.b.stand["laeuft"])

    def test_fertig_mit_hinweis(self):
        self.b.ereignis({"t": "fertig", "name": "x", "sha256": "ab" * 32, "proben": [], "hinweis": "Probebilder nicht fertig"})
        self.assertIn("fertig", self.b.stand["status"])
        self.assertIn("Probebilder nicht fertig", self.b.stand["status"])

    def test_esc_pausiert_nur_ein_laufendes_training(self):
        self.b.stoppen()
        self.assertNotIn({"op": "pause"}, self.l.gesendet)
        self.b.laeuft = True
        self.b.stoppen()
        self.assertEqual(self.l.gesendet[-1], {"op": "pause"})

    def test_nur_bilddateien(self):
        bat = str(Path(self.pfade[0]).parent / "boese.bat")
        self.assertEqual(LQ._bild_url(bat), "")
        self.b.bilder = [{"pfad": bat, "name": "boese", "an": True, "zeichen": "", "tipp": ""}]
        with mock.patch.object(LQ.QDesktopServices, "openUrl") as oeffnen:
            self.b.bildOeffnen(0)
        oeffnen.assert_not_called()


class Fenster(unittest.TestCase):
    def test_qml_ohne_warnung(self):
        fenster, warnungen = LQ.fenster_bauen(None)
        try:
            self.assertEqual(warnungen, [])
            fenster.bruecke.dazu(_bilder(2))
            APP.processEvents()
        finally:
            fenster.close()
            fenster.deleteLater()


def tearDownModule():
    qt_testhilfe.aufraeumen()


if __name__ == "__main__":
    unittest.main()
