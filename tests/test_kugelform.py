"""Terminal und Kugel als zwei Formen: Austausch über Dateien, Verwandlung, Doppelklick, Erinnerungen.

python -m unittest tests.test_kugelform
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for d in ("", "core", "tools", "engines", "ui", "tests"):
    if str(ROOT / d) not in sys.path:
        sys.path.insert(0, str(ROOT / d))

import qt_testhilfe                                             # noqa: E402
from PySide6.QtCore import QRect, QRectF, Qt                     # noqa: E402
from PySide6.QtTest import QTest                                 # noqa: E402
from PySide6.QtWidgets import QWidget                            # noqa: E402

import kugelform as F                                            # noqa: E402
import kugelknopf as KK                                          # noqa: E402
import test_kugel_lebendig                                       # noqa: E402
from wache import erinnerungen as ER, oberflaeche as O           # noqa: E402

tearDownModule = qt_testhilfe.aufraeumen
APP = O.anwendung()


def warten(bedingung, sekunden=4.0):
    ende = time.time() + sekunden
    while time.time() < ende:
        APP.processEvents()
        if bedingung():
            return True
        time.sleep(0.01)
    return bool(bedingung())


class _Dateien(unittest.TestCase):
    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ordner = Path(tmp.name)
        for name in ("FORM", "KUGEL", "HOLEN"):
            p = mock.patch.object(F, name, self.ordner / name.lower())
            p.start()
            self.addCleanup(p.stop)


class Austausch(_Dateien):
    def test_form_und_ort(self):
        self.assertIsNone(F.fenster())
        F.fenster_melden("fenster", arbeitet=True)
        self.assertTrue(F.fenster()["arbeitet"])
        self.assertFalse(F.ist_kugel())
        F.fenster_melden("kugel")
        self.assertTrue(F.ist_kugel())
        F.fenster_weg()
        self.assertFalse(F.ist_kugel())
        F.kugel_melden(10, 20, 64)
        self.assertEqual((10, 20, 64), tuple(F.kugel_ort()[k] for k in "xyd"))
        F.kugel_weg()
        self.assertIsNone(F.kugel_ort())

    def test_beendeter_prozess_gilt_nicht(self):
        p = subprocess.Popen([sys.executable, "-c", ""])
        p.wait()
        for pfad, d in ((F.FORM, {"form": "kugel"}), (F.KUGEL, {"x": 1, "y": 1, "d": 64})):
            pfad.write_text(json.dumps({"pid": p.pid, "zeit": time.time() - 5, **d}), encoding="utf-8")
        self.assertFalse(F.ist_kugel())
        self.assertIsNone(F.kugel_ort())
        F.fenster_weg()                                         # fremder Eintrag bleibt
        self.assertTrue(F.FORM.exists())
        F.FORM.write_text("kaputt", encoding="utf-8")
        self.assertIsNone(F.fenster())

    def test_wunsch_gilt_einmal_und_nur_dem_gemeinten(self):
        F.holen(os.getpid() + 1)
        self.assertFalse(F.geholt())
        F.holen(os.getpid())
        self.assertTrue(F.geholt())
        self.assertFalse(F.geholt())
        F.holen(0)
        self.assertFalse(F.geholt())
        self.assertTrue(F.geholt(0))
        with mock.patch.object(F.time, "time", return_value=time.time() - 3600):
            F.holen(os.getpid())
        self.assertFalse(F.geholt())


class Bewegung(unittest.TestCase):
    def test_zwischenform(self):
        a, z = QRectF(0, 0, 1000, 800), QRectF(1500, 900, 64, 64)
        r, rund = KK.zwischenform(a, z, 0)
        self.assertEqual((a, 8), (r, rund))
        r, rund = KK.zwischenform(a, z, 1)
        self.assertAlmostEqual(z.center().x(), r.center().x(), 3)
        self.assertAlmostEqual(z.center().y(), r.center().y(), 3)
        self.assertAlmostEqual(64, r.width(), 3)
        self.assertAlmostEqual(32, rund, 3)
        breiten = [KK.zwischenform(a, z, i / 20)[0].width() for i in range(21)]
        self.assertEqual(sorted(breiten, reverse=True), breiten)


class FensterSeite(_Dateien):
    def setUp(self):
        super().setUp()
        self.f = QWidget()
        self.f.setGeometry(50, 50, 500, 300)
        self.k = KK.Kugelform(self.f, "#101820", "#40e0d0", "#a080ff")
        self.f.show()
        APP.processEvents()
        self.addCleanup(self.f.deleteLater)
        self.addCleanup(self.f.close)

    def test_hin_und_zurueck(self):
        F.kugel_melden(700, 500, 64)
        self.assertTrue(self.k.knopf.isVisible())
        QTest.mouseClick(self.k.knopf, Qt.MouseButton.LeftButton)
        self.assertFalse(self.f.isVisible())                    # auch nicht mehr in der Taskleiste
        self.assertFalse(F.ist_kugel())                         # die Kugel kommt erst, wenn das Abbild bei ihr ist
        self.assertTrue(warten(F.ist_kugel))
        self.assertTrue(warten(lambda: self.k._lauf is None))
        F.holen(os.getpid())
        self.assertTrue(warten(lambda: self.k._lauf is not None))
        self.assertFalse(F.ist_kugel())                         # sie macht sofort Platz
        self.assertTrue(warten(lambda: self.k._lauf is None and self.f.isVisible() and not self.f.isMinimized()))
        self.assertEqual(QRect(50, 50, 500, 300), self.f.geometry())

    def test_maximiert_bleibt_maximiert(self):
        F.kugel_melden(700, 500, 64)
        self.f.showMaximized()
        self.k.zur_kugel()
        self.assertTrue(warten(lambda: self.k._lauf is None))
        F.holen(os.getpid())
        self.assertTrue(warten(lambda: self.k._lauf is None and self.f.isVisible() and not self.f.isMinimized()))
        self.assertTrue(self.f.isMaximized())

    def test_ohne_kugel_bleibt_das_fenster(self):
        with mock.patch.object(KK.QToolTip, "showText") as tipp:
            self.k.zur_kugel()
        self.assertIn("Kugel zeigen", tipp.call_args.args[1])
        self.assertFalse(self.f.isMinimized())
        self.assertEqual("fenster", F.fenster()["form"])

    def test_kugel_verschwindet_und_taskleiste(self):
        F.kugel_melden(700, 500, 64)
        self.f.weich = False                                    # ohne Bewegung: sofort
        self.k.zur_kugel()
        self.assertTrue(F.ist_kugel())
        F.kugel_weg()
        self.k._takte = KK.KUGEL_PRUEFEN_TAKTE - 1
        self.k._ticken()
        self.assertFalse(F.ist_kugel())
        self.assertTrue(self.f.isVisible() and self.f.isMinimized())     # wieder in der Taskleiste
        self.f.showNormal()
        F.kugel_melden(700, 500, 64)
        self.k.zur_kugel()
        self.f.showNormal()                                     # über die Taskleiste
        self.assertTrue(warten(lambda: not F.ist_kugel()))

    def test_anderes_terminal_laesst_es_nicht_verschwunden(self):
        F.kugel_melden(700, 500, 64)
        self.f.weich = False
        self.k.zur_kugel()
        self.assertFalse(self.f.isVisible())
        self.k._takte = KK.KUGEL_PRUEFEN_TAKTE - 1
        with mock.patch.object(F, "fenster", return_value={"pid": os.getpid() + 1, "form": "fenster"}):
            self.k._ticken()
        self.assertTrue(self.f.isVisible() and self.f.isMinimized())

    def test_versteckt_beendet_nichts(self):
        F.kugel_melden(700, 500, 64)
        APP.setQuitOnLastWindowClosed(True)
        self.k.zur_kugel()
        self.assertTrue(warten(lambda: self.k._lauf is None))
        self.assertFalse(APP.quitOnLastWindowClosed())

    def test_normal_minimiert_ist_keine_kugel(self):
        F.kugel_melden(700, 500, 64)
        self.f.showMinimized()
        APP.processEvents()
        self.assertFalse(F.ist_kugel())
        F.holen(os.getpid())
        self.assertTrue(warten(lambda: not self.f.isMinimized()))

    def test_stand_und_schliessen(self):
        self.k.stand_setzen("arbeitet", True)
        self.k.stand_setzen("frage", True)
        self.assertTrue(F.fenster()["arbeitet"] and F.fenster()["frage"])
        self.f.close()
        self.assertFalse(F.FORM.exists())

    def test_ruhend_meldet_und_holt_nichts(self):
        """Solange /gui die Kugel führt, schreibt das Terminal nichts und lässt sich nicht holen."""
        F.FORM.unlink()
        self.k.ruhen(True)
        self.k.stand_setzen("arbeitet", True)
        self.assertFalse(F.FORM.exists())
        F.holen(os.getpid())
        self.k._ticken()
        self.assertTrue(F.HOLEN.exists())                       # der Wunsch bleibt dem gemeinten Fenster
        self.k.ruhen(False)
        self.assertEqual(("fenster", True), (F.fenster()["form"], F.fenster()["arbeitet"]))

    def test_start_aus_der_kugel_wird_immer_sichtbar(self):
        F.kugel_melden(700, 500, 64)
        self.k.erster_auftritt()                                # ohne Wunsch: nichts
        self.assertIsNone(self.k._lauf)
        F.holen(0)
        self.k.erster_auftritt()
        self.assertEqual(0.0, self.f.windowOpacity())
        self.assertTrue(warten(lambda: self.k._lauf is None))
        self.assertEqual(1.0, self.f.windowOpacity())


class KugelSeite(_Dateien):
    """Die echte Kugel gegen das gemeldete Fenster."""

    warten = staticmethod(warten)
    bild = test_kugel_lebendig.KugelQt.bild

    def setUp(self):
        super().setUp()
        test_kugel_lebendig.KugelQt.setUp(self)
        self.k.stop = lambda: None
        self.gestartet = []
        self.k._nemicli = lambda: self.gestartet.append(1)
        self.k._sichtbar = lambda: F.ist_kugel()
        self.k._takt_tick()

    def test_erscheint_und_macht_platz(self):
        self.k._form_pruefen()
        self.assertFalse(self.k._gezeigt)
        self.assertIsNotNone(F.kugel_ort())
        self.k._versteckt = True                                # der Knopf des Nutzers geht vor
        F.fenster_melden("kugel")
        self.k._form_pruefen()
        self.assertTrue(self.k._gezeigt)
        F.fenster_melden("fenster")
        self.k._form_pruefen()
        self.assertFalse(self.k._gezeigt)

    def test_abgeschaltete_kugel_meldet_sich_ab(self):
        self.k._form_pruefen()
        self.lage["kugel"] = False
        self.k._form_pruefen()
        self.assertIsNone(F.kugel_ort())

    def test_doppelklick_holt_oder_startet(self):
        f, mitte = self.k.fenster, None
        self.k._sichtbar = lambda: True
        self.k._takt_tick()
        mitte = f.kopf().toPoint()
        with mock.patch.object(self.K, "_terminal_offen", return_value=False):
            QTest.mouseDClick(f, Qt.MouseButton.LeftButton, pos=mitte)
            self.assertEqual([1], self.gestartet)
            self.assertTrue(F.geholt(0))
            QTest.mouseDClick(f, Qt.MouseButton.LeftButton, pos=mitte)
            self.assertEqual([1], self.gestartet)               # kein zweites Terminal
        self.assertFalse(self.k._feld is not None and self.k._feld_klick)
        F.fenster_melden("kugel")
        QTest.mouseDClick(f, Qt.MouseButton.LeftButton, pos=mitte)
        self.assertTrue(F.geholt())
        self.assertEqual([1], self.gestartet)

    def test_arbeit_und_frage(self):
        with mock.patch.object(self.k, "blase") as blase:
            F.fenster_melden("kugel", arbeitet=True)
            self.k._form_pruefen()
            self.k._tick()
            self.assertTrue(self.k.fenster.beschaeftigt)
            F.fenster_melden("kugel", arbeitet=True, frage=True)
            self.k._form_pruefen()
            self.assertIn("Frage", blase.call_args.args[0])
            F.fenster_melden("kugel")
            self.k._form_pruefen()
            self.assertIn("fertig", blase.call_args.args[0])
            self.assertEqual(2, blase.call_count)

    def test_erinnerungen_werden_geteilt(self):
        ER.ORDNER.mkdir(parents=True, exist_ok=True)
        for i, fuer in (("a", "nutzer"), ("b", ER.FUER_KI)):
            ER._schreiben(i, {"id": i, "zeit": time.time() - 5, "text": i, "fuer": fuer})
        self.assertEqual(["b"], [d["text"] for d in ER.abholen(terminal=True, nur="ki")])
        self.assertEqual(["a"], [d["text"] for d in ER.abholen(nur="nutzer")])


class Dienst(_Dateien):
    def test_sichtbar_als_kugel(self):
        import kontextmenue
        from wache import dienst
        d = types.SimpleNamespace(kugel_erlaubt=True, _ende=types.SimpleNamespace(is_set=lambda: False),
                                  kugel=types.SimpleNamespace(fenster=types.SimpleNamespace(rand="")))
        klasse = next(k for k in vars(dienst).values() if isinstance(k, type) and hasattr(k, "kugel_sichtbar"))
        with mock.patch.object(kontextmenue, "nemicli_laeuft", return_value=True), \
             mock.patch("wache.lebendig.zuschauen_an", return_value=False):
            self.assertFalse(klasse.kugel_sichtbar(d))
            F.fenster_melden("kugel")
            self.assertTrue(klasse.kugel_sichtbar(d))
            d.kugel_erlaubt = False
            self.assertFalse(klasse.kugel_sichtbar(d))


class Titel(unittest.TestCase):
    def test_frage_ist_ein_steuerbefehl(self):
        import terminal_fenster as TF
        self.assertEqual(("frage", "1"), TF.steuer_wert("frage=1"))
        self.assertIsNone(TF.steuer_wert("frage=2"))


if __name__ == "__main__":
    unittest.main()
