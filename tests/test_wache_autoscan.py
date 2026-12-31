"""Scannen von selbst: Fälligkeit, erster Vollscan, Rücksicht auf Bilder und Zeitplan, Symbol und Menü in der Taskleiste."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("tests", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import qt_testhilfe  # noqa: E402
from wache import autoscan as A, scanlauf, schnellscan, termin, vollscan  # noqa: E402

tearDownModule = qt_testhilfe.aufraeumen
T0 = 1_800_000_000.0
H, TAG = 3600, 86400


def faellig(schnell=None, voll=None, versuch=None, plan=False, ruhe=9999.0, jetzt=T0):
    return A.faellig(jetzt, schnell=schnell or {}, voll=voll or {}, versuch=versuch or {},
                     abstand=(6 * H, 7 * TAG), nutzer_plan=plan, ruhe_s=ruhe)


FRISCH = {"start": T0 - H, "phase": "fertig"}


class Faellig(unittest.TestCase):
    def test_noch_nie_gelaufen(self):
        self.assertEqual("voll", faellig())
        self.assertEqual("schnell", faellig(ruhe=0))                    # Nutzer arbeitet: der Vollscan wartet
        self.assertEqual("", faellig(FRISCH, ruhe=0))

    def test_abstaende(self):
        self.assertEqual("", faellig(FRISCH, FRISCH))
        self.assertEqual("schnell", faellig({"start": T0 - 6 * H}, FRISCH))
        self.assertEqual("voll", faellig(FRISCH, {"start": T0 - 7 * TAG, "phase": "fertig"}))

    def test_ueberfaellig_wartet_nicht_ewig_auf_ruhe(self):
        self.assertEqual("", faellig(FRISCH, {"start": T0 - 8 * TAG, "phase": "fertig"}, ruhe=0))
        self.assertEqual("voll", faellig(FRISCH, {"start": T0 - 9 * TAG, "phase": "fertig"}, ruhe=0))

    def test_angehalten_und_unterbrochen(self):
        self.assertEqual("", faellig(FRISCH, {"start": T0 - 2 * H, "phase": "abgebrochen"}))
        self.assertEqual("voll", faellig(FRISCH, {"start": T0 - TAG, "phase": "abgebrochen"}))
        self.assertEqual("voll", faellig(FRISCH, {"start": T0 - 2 * H, "phase": "code"}))     # PC ging aus

    def test_eigener_zeitplan_geht_vor(self):
        self.assertEqual("schnell", faellig(plan=True))
        self.assertEqual("", faellig(FRISCH, plan=True))

    def test_kein_dauerfeuer(self):
        self.assertEqual("", faellig(versuch={"voll": T0 - 60, "schnell": T0 - 60}))

    def test_abstaende_aus_der_konfiguration(self):
        self.assertEqual((6 * H, 7 * TAG), A.abstaende({}))
        self.assertEqual((H, 7 * TAG), A.abstaende({"scan_schnell_h": 0, "scan_voll_tage": "x"}))


class Pruefen(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.e, self.merker = {}, Path(tmp.name) / A.NEU
        for ziel, name, wert in ((A, "STAND", Path(tmp.name) / "autoscan.json"), (A, "einstellungen", lambda: self.e),
                                 (A, "_malt", lambda: False), (A, "_richtet_ein", lambda: False),
                                 (A, "_merker", lambda: self.merker), (A, "_ruhe", lambda: 0.0),
                                 (schnellscan, "stand_lesen", dict), (vollscan, "stand_lesen", dict),
                                 (termin, "plan_lesen", lambda: termin.plan_normal({}))):
            p = mock.patch.object(ziel, name, wert)
            p.start()
            self.addCleanup(p.stop)
        self.starten = mock.Mock(return_value="gestartet")

    def voll(self, **stand):
        return mock.patch.object(vollscan, "stand_lesen", lambda: stand)

    def test_erster_vollscan_kommt_vor_dem_schnellscan_und_ohne_ruhe(self):
        self.assertEqual("voll", A.pruefen(T0, starten=self.starten))
        self.assertEqual("", A.pruefen(T0 + 60, starten=self.starten))
        self.starten.assert_called_once_with("voll")
        with self.voll(start=T0, phase="fertig"):
            self.assertEqual("schnell", A.pruefen(T0 + H, starten=self.starten))

    def test_neuinstallation_mit_behaltenen_daten(self):
        self.merker.write_text("")
        os.utime(self.merker, (T0, T0))
        self.e["vollscan_plan"] = True
        with self.voll(start=T0 - TAG, phase="fertig"):                 # Vollscan von vor der Installation
            self.assertTrue(A.erster_offen())
            self.assertEqual("voll", A.pruefen(T0 + 60, starten=self.starten))
        with self.voll(start=T0 + 60, phase="code"):                    # PC ging aus: später weiter, ohne Ruhe
            self.assertEqual("", A.pruefen(T0 + 600, starten=self.starten))
            self.assertEqual("voll", A.pruefen(T0 + 2 * H, starten=self.starten))
        with self.voll(start=T0 + 2 * H, phase="fertig"):
            self.assertFalse(A.erster_offen())
        self.assertFalse(self.merker.exists())

    def test_angehaltener_erster_vollscan_sperrt_den_alltag_nicht(self):
        self.merker.write_text("")
        os.utime(self.merker, (T0, T0))
        with self.voll(start=T0 + 60, phase="abgebrochen"):
            self.assertEqual("schnell", A.pruefen(T0 + H, starten=self.starten))

    def test_wartet_auf_einrichten(self):
        with mock.patch.object(A, "_richtet_ein", return_value=True):
            self.assertEqual("", A.pruefen(T0, starten=self.starten))
        self.assertEqual("voll", A.pruefen(T0, starten=self.starten))

    def test_bild_laufender_scan_und_schalter(self):
        with mock.patch.object(A, "_malt", return_value=True):
            self.assertEqual("", A.pruefen(T0, starten=self.starten))
        with mock.patch.object(vollscan, "laeuft", return_value={"pid": 1}):
            self.assertEqual("", A.pruefen(T0, starten=self.starten))
        self.e["selbst_scannen"] = False
        self.assertEqual("", A.pruefen(T0, starten=self.starten))
        self.starten.assert_not_called()


class MalPause(unittest.TestCase):
    """Echter Prozess als Scan: pausiert, solange ein Bild entsteht; die Pause des Nutzers bleibt."""

    def setUp(self):
        import psutil
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(self.p.wait)
        self.addCleanup(self.p.kill)
        self.ps = psutil.Process(self.p.pid)
        for ziel, name, wert in ((scanlauf, "ORDNER", Path(tmp.name)), (scanlauf, "ordner_anlegen", lambda: None),
                                 (schnellscan, "laeuft", lambda: None), (vollscan, "laeuft", lambda: {"pid": self.p.pid})):
            p = mock.patch.object(ziel, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def test_pausiert_beim_malen_und_laeuft_weiter(self):
        A.mal_pause(True)
        A.mal_pause(True)
        self.assertEqual("stopped", self.ps.status())
        A.mal_pause(False)
        self.assertNotEqual("stopped", self.ps.status())
        self.assertFalse(scanlauf.pausiert("voll"))

    def test_pause_des_nutzers_bleibt(self):
        scanlauf.pausieren("voll", True)
        A.mal_pause(False)
        self.assertTrue(scanlauf.pausiert("voll"))
        scanlauf.pausieren("voll", False)


class Einrichten(unittest.TestCase):
    def test_sperre_ist_zu_sehen_und_geht_wieder_auf(self):
        import uvsetup
        with tempfile.TemporaryDirectory() as t, mock.patch.object(uvsetup, "RUNTIME", Path(t)):
            self.assertFalse(uvsetup.wird_eingerichtet())
            for sperre in (uvsetup.einricht_sperre, uvsetup.install_sperre):
                with sperre():
                    self.assertTrue(uvsetup.wird_eingerichtet())
                self.assertFalse(uvsetup.wird_eingerichtet())

    def test_setup_und_wache_meinen_denselben_merker(self):
        sys.path.insert(0, str(ROOT / "installer"))
        import aufspielen
        self.assertEqual(A.NEU, aufspielen.NEU_INSTALLIERT)


class Symbol(unittest.TestCase):
    def setUp(self):
        from wache import oberflaeche, tray
        oberflaeche.anwendung()
        self.T = tray
        self.z = {"laufend": [], "voll_wartet": False}
        self.aktionen = []
        self.t = tray.Tray(stand=lambda: {"text": "Wache ruhig", "zahl": 6, "farbe": "gelb"}, aktion=self.aktionen.append,
                           install_ordner=Path("."), berichte=Path("."), scans=lambda: self.z)
        self.t._icon = mock.Mock()
        self.t._dreh = tray.QTimer()
        self.addCleanup(self.t._dreh.stop)

    def scan(self, pausiert=False):
        self.z["laufend"] = [{"art": "voll", "name": "Vollscan", "text": "Vollscan C: 10/100 GB", "pausiert": pausiert}]

    def menue(self):
        m = self.T.QMenu()
        self.t._scan_menue(m)
        return m, {a.text().strip(): a for a in m.actions()}

    def test_bilder_unterscheiden_sich(self):
        a, b = (self.T.symbol("gelb", 6, bild=i).pixmap(64, 64).toImage() for i in (0, 4))
        self.assertNotEqual(a, b)

    def test_dreht_nur_waehrend_des_scans(self):
        self.t._aktualisieren()
        self.assertFalse(self.t._dreh.isActive())
        self.scan()
        self.t._aktualisieren()
        self.assertTrue(self.t._dreh.isActive())
        self.assertIn("Vollscan C: 10/100 GB", self.t._icon.setToolTip.call_args[0][0])
        self.t._drehen()
        self.assertEqual(1, self.t._bild)
        self.scan(pausiert=True)
        self.t._aktualisieren()
        self.assertFalse(self.t._dreh.isActive())
        self.z["laufend"] = []
        self.t._aktualisieren()
        self.assertEqual("Wache ruhig", self.t._icon.setToolTip.call_args[0][0])

    def test_menue(self):
        m, a = self.menue()
        a["🔍 Vollscan starten"].trigger()
        a["⚡ Schnellscan starten"].trigger()
        self.assertEqual(["scan_start:voll", "scan_start:schnell"], self.aktionen)
        self.z["voll_wartet"] = True
        self.assertIn("🔍 Vollscan fortsetzen", self.menue()[1])
        self.scan()
        m, a = self.menue()
        self.assertFalse(a["🔍 Vollscan C: 10/100 GB"].isEnabled())
        a["⏸ Pausieren"].trigger()
        a["⏹ Anhalten"].trigger()
        self.assertEqual(["scan_pause:voll", "scan_stopp:voll"], self.aktionen[2:])
        self.scan(pausiert=True)
        self.assertIn("▶ Weiter", self.menue()[1])

    def test_dienst_fuehrt_aus(self):
        from wache import dienst
        d = NS(_melden=mock.Mock(), tray=None)
        with mock.patch.object(scanlauf, "starten", return_value="ok") as s, \
                mock.patch.object(scanlauf, "pausieren", return_value="ok") as p:
            for name in ("scan_start:voll", "scan_pause:voll", "scan_weiter:voll", "scan_start:quatsch"):
                dienst.Dienst._scan_aktion(d, name)
            ende = time.time() + 5
            while d._melden.call_count < 3 and time.time() < ende:
                time.sleep(0.01)
        s.assert_called_once_with("voll")
        self.assertCountEqual([mock.call("voll", True), mock.call("voll", False)], p.call_args_list)


if __name__ == "__main__":
    unittest.main()
