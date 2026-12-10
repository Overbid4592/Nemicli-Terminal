"""Glanz der Kugeln: Funken bleiben auf ihren Bahnen, Stärke 0 malt nichts, Glut läuft nach außen aus, die Kugel
ohne Bild hat oben links ihr Licht; Desktop- und OfficeAI-Kugel lassen die Funken beim Arbeiten schneller laufen."""
import math
import os
import sys
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import qt_testhilfe                                       # noqa: E402
from PySide6.QtCore import QPointF, Qt                    # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter        # noqa: E402
from PySide6.QtWidgets import QApplication                # noqa: E402

import kugelglanz as KG                                   # noqa: E402

APP = QApplication.instance() or QApplication([])
tearDownModule = qt_testhilfe.aufraeumen


def _bild(malen, kante=120) -> QImage:
    img = QImage(kante, kante, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    malen(p)
    p.end()
    return img


class Glanz(unittest.TestCase):
    def test_funken_auf_ihren_bahnen(self):
        mitte = QPointF(60, 60)
        for t in (0.0, 3.3, 47.0):
            lagen = KG.funken_lagen(mitte, 40, 50, t)
            self.assertEqual(len(KG.BAHNEN), len(lagen))
            for punkt, _g, farbe, funkeln, _v in lagen:
                dx, dy = punkt.x() - 60, (punkt.y() - 60) / KG.NEIGUNG
                self.assertTrue(40 - 1e-6 <= math.hypot(dx, dy) <= 50 + 1e-6)
                self.assertIn(farbe, KG.FUNKEN_FARBEN)
                self.assertTrue(0.0 <= funkeln <= 1.0)
        schnell = KG.funken_lagen(mitte, 40, 50, 2.0, tempo=3.0)
        weit = KG.funken_lagen(mitte, 40, 50, 6.0)
        for a, b in zip(schnell, weit):
            self.assertAlmostEqual(a[0].x(), b[0].x(), places=6)

    def test_staerke_null_malt_nichts(self):
        img = _bild(lambda p: (KG.funken_malen(p, QPointF(60, 60), 40, 50, 1.0, 0.0),
                               KG.glut_malen(p, QPointF(60, 60), 30, 55, "#a855f7", 0.0)))
        self.assertTrue(all(img.pixelColor(x, y).alpha() == 0 for x in range(0, 120, 7) for y in range(0, 120, 7)))

    def test_glut_laeuft_nach_aussen_aus(self):
        img = _bild(lambda p: KG.glut_malen(p, QPointF(60, 60), 30, 58, "#a855f7", 1.0))
        innen, mitte, rand = (img.pixelColor(60 + d, 60).alpha() for d in (31, 44, 57))
        self.assertGreater(innen, mitte)
        self.assertGreater(mitte, rand)
        self.assertEqual(0, img.pixelColor(2, 2).alpha())

    def test_kugel_hat_oben_links_licht(self):
        img = _bild(lambda p: KG.kugel_malen(p, QPointF(60, 60), 40))
        hell, dunkel = QColor(img.pixelColor(46, 44)), QColor(img.pixelColor(86, 84))
        self.assertGreater(hell.lightness(), dunkel.lightness() + 60)
        self.assertEqual(0, img.pixelColor(5, 5).alpha())


class Kugeln(unittest.TestCase):
    def test_desktop_funken_schneller_beim_arbeiten(self):
        from wache import kugel as WK
        k = WK._Kugelfenster()
        self.addCleanup(k.deleteLater)
        k._zuletzt = time.monotonic() - 0.05
        k.takt()
        ruhe = k.funken_zeit
        k.beschaeftigt, k.arbeit, k.funken_zeit = True, 1.0, 0.0
        k._zuletzt = time.monotonic() - 0.05
        k.takt()
        self.assertGreater(k.funken_zeit, ruhe * (KG.ARBEIT_TEMPO - 1))
        k.grab()                                          # malt mit Glut und Funken, ohne Fehler
        k.schlaeft = True
        k.grab()

    def test_officeai_funken_und_kugel_ohne_bild(self):
        import office_kugel as OK
        k = OK._Kugel()
        self.addCleanup(k.deleteLater)
        k.leben, k.arbeitet = True, True
        k._zuletzt = time.monotonic() - 0.05
        k._takt.setInterval(OK._Kugel.TAKT_MS)
        k.show()
        k._tick()
        self.assertGreater(k.funken_zeit, 0.0)
        img = k.grab().toImage()
        mitte = img.pixelColor(img.width() // 2 - 10, img.height() // 2 - 12)
        self.assertGreater(mitte.alpha(), 200)              # Kugel ohne Bild ist gemalt
        k.hide()


if __name__ == "__main__":
    unittest.main()
