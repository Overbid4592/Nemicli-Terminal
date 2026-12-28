"""Chat an der Kugel: Kein Eintrag macht den Verlauf breiter als das Fenster, die Blasen bleiben im Bild.

python -m unittest discover -s tests -p test_kugel_breite.py
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for sub in ("tests", "ui", "engines", "tools/wache", "tools", "core"):
    if str(ROOT / sub) not in sys.path:
        sys.path.insert(0, str(ROOT / sub))
import main_quelle  # noqa: E402,F401
import qt_testhilfe  # noqa: E402
from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtGui import QColor, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication, QFrame, QLabel  # noqa: E402

from wache import kugel as K  # noqa: E402
from wache import oberflaeche as O  # noqa: E402

tearDownModule = qt_testhilfe.aufraeumen
APP = QApplication.instance() or QApplication([])
LANG = "ein recht langer Text ohne Ende " * 6
WORT = "sehrlangeswort" * 12


class Breite(unittest.TestCase):
    def _pruefen(self, fuellen):
        p = K._Panel("Beispiel")
        self.addCleanup(p.deleteLater)
        p.setStyleSheet(O.QSS + p.styleSheet())
        fuellen(p)
        p.nachricht("du", "Hallo, was machst du gerade?", "Beispiel")
        p.show()
        self.addCleanup(p.close)
        for _ in range(10):
            APP.processEvents()
        sicht = p.scroll.viewport()
        self.assertLessEqual(p.inhalt.width(), sicht.width())
        blase = p.inhalt.findChildren(QFrame, "blase_du")[-1]
        self.assertLessEqual(blase.mapTo(sicht, QPoint(blase.width(), 0)).x(), sicht.width())

    def test_todo_liste_mit_langer_ueberschrift(self):
        for kopf in (LANG, WORT):
            with self.subTest(kopf[:12]):
                self._pruefen(lambda p, k=kopf: p.plan(f"🟨 {k}\n- {LANG}\n- {WORT}"))

    def test_todo_liste_zeigt_jede_zeile(self):
        vorher = APP.styleSheet()
        self.addCleanup(APP.setStyleSheet, vorher)
        APP.setStyleSheet(O.QSS)
        for kopf in ("Todo", LANG):
            with self.subTest(kopf[:12]):
                p = K._Panel("Beispiel")
                self.addCleanup(p.deleteLater)
                p.plan(f"{kopf}\n1. Lesen und ordnen\n2. Schreiben")
                p.show()
                self.addCleanup(p.close)
                for _ in range(10):
                    APP.processEvents()
                titel, liste = p.inhalt.findChildren(QFrame, "plan")[-1].findChildren(QLabel)
                for lbl in (titel, liste):
                    self.assertGreaterEqual(lbl.height(), lbl.heightForWidth(lbl.width()))
                self.assertLess(liste.height(), 3 * liste.fontMetrics().lineSpacing())   # zwei Punkte, zwei Zeilen

    def test_gleicher_absender_rueckt_zusammen(self):
        p = K._Panel("Beispiel")
        self.addCleanup(p.deleteLater)
        namen = lambda art: [n for n in p.inhalt.findChildren(QLabel, art) if n.parent() is not None]  # noqa: E731
        for wer in ("sie", "sie", "du", "du"):
            p.nachricht(wer, "Hallo", "Beispiel")
        self.assertEqual((1, 1), (len(namen("wer_sie")), len(namen("wer_du"))))
        self.assertEqual([True, False], [b.isHidden() for b in p._bildchen])       # Profilbild an der neuesten Blase
        p.hinweis("Pause")
        p.nachricht("du", "Hallo", "Beispiel")                                     # nach einem Hinweis neu beginnen
        self.assertEqual(2, len(namen("wer_du")))
        p.leeren()
        self.assertEqual("", p._letzter)

    def test_blasen_wie_im_terminal(self):
        import design
        import ui
        self.assertEqual((ui.GRUND_NUTZER, ui.GRUND_KI), (design.BLASE_DU[0], design.BLASE_KI[0]))

    def test_andere_eintraege(self):
        with tempfile.TemporaryDirectory() as d:
            bild = Path(d) / "quer.png"
            pix = QPixmap(1600, 400)
            pix.fill(QColor("#446688"))
            pix.save(str(bild))
            for name, tun in {
                "antwort": lambda p: p.nachricht("sie", LANG, "Beispiel"),
                "wort": lambda p: p.nachricht("sie", WORT, "Beispiel"),
                "code": lambda p: p.nachricht("sie", f"```\n{LANG}\n```", "Beispiel"),
                "name": lambda p: p.nachricht("sie", "Hallo", WORT),
                "hinweis": lambda p: p.hinweis(LANG),
                "bild": lambda p: p.bild(bild),
                "kaputtes bild": lambda p: p.bild(Path(d) / f"{WORT}.png"),
            }.items():
                with self.subTest(name):
                    self._pruefen(tun)


if __name__ == "__main__":
    unittest.main()
