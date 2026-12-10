"""Terminal-Fenster im neuen Look: Reiter als Pillen mit gleitendem Strich, Punkte für „arbeitet“ und „neu“,
Suchleiste mit Trefferzahl."""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import qt_testhilfe  # noqa: E402
tearDownModule = qt_testhilfe.aufraeumen
for d in ("", "core", "ui", "tools"):
    if str(R / d) not in sys.path:
        sys.path.insert(0, str(R / d))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import terminal_fenster as TF        # noqa: E402


def _standard() -> dict:
    return {"thema": TF.THEMEN["breeze"], "schrift": "", "groesse": 11, "deckkraft": 1.0, "hintergrund": 1.0,
            "unschaerfe": False, "ki_reiter": False, "weich": False}


@unittest.skipUnless(os.name == "nt", "Pseudokonsole nur unter Windows")
class ReiterLook(unittest.TestCase):
    def test_strich_punkte_und_suche(self):
        from PySide6.QtCore import QRectF, QTimer
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication(["test"])
        b = {}

        def pruefen():
            f = next(w for w in app.topLevelWidgets() if hasattr(w, "reiter"))
            haupt, tabs = f.haupt, f.tabs
            b["leiste"] = [type(tabs).__name__, f.leiste.isVisibleTo(f)]
            f.ki_zeigen()                                      # zweiter Reiter: Leiste da, KI vorn
            b["leiste"].append(f.leiste.isVisibleTo(f))
            b["strich"] = tabs.strich == QRectF(tabs.tabRect(tabs.currentIndex()))
            haupt._steuer_wert("puls", "1")                    # NemiCLI arbeitet, ist aber nicht vorn
            b["arbeitet"] = (haupt.reiter_punkt, tabs.puls_takt.isActive())
            tabs.setCurrentIndex(0)                            # NemiCLI vorn: kein Pulsen nötig
            b["vorn"] = (haupt.reiter_punkt, tabs.puls_takt.isActive())
            haupt._steuer_wert("puls", "0")                    # fertig, während man hinsieht: kein „neu“
            b["fertig_vorn"] = haupt.reiter_punkt
            f.ki.einspeisen("neue Zeile\r\n")                  # Ausgabe im Reiter hinten
            f.ki._takt()
            b["ki_neu"] = f.ki.reiter_punkt
            tabs.setCurrentIndex(1)
            b["ki_gesehen"] = f.ki.reiter_punkt
            tabs.setCurrentIndex(0)
            haupt._steuer_wert("puls", "1")
            tabs.setCurrentIndex(1)
            haupt._steuer_wert("puls", "0")                    # fertig, während man woanders ist
            b["fertig_hinten"] = (haupt.reiter_punkt, tabs.puls_takt.isActive())
            tabs.repaint()                                     # Malen mit Punkten und Strich
            f.suche_oeffnen(f.ki)
            b["zahl_vorher"] = f.suchzahl.isHidden()
            f.suchfeld.setText("Zeile")
            f._suche_starten()
            b["zahl"] = (f.suchzahl.isHidden(), f.suchzahl.text())
            f.suchfeld.setText("")
            f._suche_starten()
            b["zahl_leer"] = f.suchzahl.isHidden()
            f.suche_schliessen()
            b["stil"] = "#reiterleiste" in f.leiste.styleSheet()
            f.close()

        QTimer.singleShot(1500, pruefen)
        with mock.patch.object(TF, "_einstellungen", _standard):
            TF.starten([sys.executable, "-c", "import time; time.sleep(8)"], titel="NemiCLI")
        self.assertEqual(["Reiterleiste", False, True], b["leiste"])
        self.assertTrue(b["strich"])
        self.assertEqual(("arbeitet", True), b["arbeitet"])
        self.assertEqual(("arbeitet", False), b["vorn"])
        self.assertEqual("", b["fertig_vorn"])
        self.assertEqual("neu", b["ki_neu"])
        self.assertEqual("", b["ki_gesehen"])
        self.assertEqual(("neu", False), b["fertig_hinten"])
        self.assertTrue(b["zahl_vorher"])
        self.assertEqual((False, "1 / 1"), b["zahl"])
        self.assertTrue(b["zahl_leer"])
        self.assertTrue(b["stil"])


if __name__ == "__main__":
    unittest.main()
