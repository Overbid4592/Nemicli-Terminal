"""Office-Verknüpfung: anlegen, erkennen, entfernen (nur die eigene), einmalige Frage, Schalter, Klick bei laufender
Sitzung. Der echte Desktop wird nie angefasst: jeder Test arbeitet in einem Temp-Ordner.

python -m unittest tests.test_officelink
"""
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for d in ("", "tests", "core", "tools", "engines", "ui"):
    if str(ROOT / d) not in sys.path:
        sys.path.insert(0, str(ROOT / d))

import config                 # noqa: E402
import kontextmenue           # noqa: E402
import kontrollzentrum as KZ  # noqa: E402
import main_quelle            # noqa: E402
import officelink as O        # noqa: E402
import shelllink              # noqa: E402
from wache import verknuepfung  # noqa: E402


class _Basis(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.desktop = Path(tmp.name) / "Schreibtisch"
        self.desktop.mkdir()
        self.cfg: dict = {}
        for p in (mock.patch.object(O, "_ordner", return_value=self.desktop),
                  mock.patch.object(O, "WUNSCH_DATEI", Path(tmp.name) / ".nemicli.office"),
                  mock.patch.object(O, "WUNSCH_WACHE", Path(tmp.name) / ".nemicli.office.wache"),
                  mock.patch.object(config, "load", side_effect=lambda: dict(self.cfg)),
                  mock.patch.object(config, "update", side_effect=lambda **k: self.cfg.update(k) or True)):
            p.start()
            self.addCleanup(p.stop)

    def namen(self):
        return sorted(p.name for p in self.desktop.iterdir())


@unittest.skipUnless(sys.platform == "win32", "nur Windows")
class Verknuepfung(_Basis):
    def test_anlegen_und_entfernen(self):
        self.assertIsNone(O.vorhanden())
        lnk = O.anlegen()
        self.assertEqual(["Nemi Office.lnk"], self.namen())
        d = verknuepfung.lesen(str(lnk))
        self.assertTrue(O._gleich(d["ziel"], str(O._start()[0])))
        self.assertTrue(d["argumente"].endswith("--office"))
        self.assertEqual(lnk, O.vorhanden())
        self.assertEqual(lnk, O.anlegen())                       # schon da: keine zweite
        self.assertTrue(O.entfernen())
        self.assertEqual([], self.namen())
        self.assertFalse(O.entfernen())

    def test_umbenannte_gilt_weiter(self):
        O.anlegen().rename(self.desktop / "Mein Büro.lnk")
        O.anlegen()
        self.assertEqual(["Mein Büro.lnk"], self.namen())
        self.assertTrue(O.entfernen())
        self.assertEqual([], self.namen())

    def test_fremdes_bleibt(self):
        fremd = shelllink.schreiben(self.desktop / "Nemi Office.lnk", Path(sys.executable), "--anderes")
        vorher = fremd.read_bytes()
        self.assertIsNone(O.vorhanden())
        self.assertFalse(O.entfernen())
        with self.assertRaises(ValueError):
            O.anlegen()
        self.assertEqual(vorher, fremd.read_bytes())

    def test_verwaiste_wird_ersetzt(self):
        shelllink.schreiben(self.desktop / "Nemi Office.lnk", self.desktop / "weg" / "NemiCLI.exe", "--office")
        self.assertEqual("Nemi Office.lnk", O.anlegen().name)
        self.assertIsNotNone(O.vorhanden())

    def test_exe_startet_ohne_konsole(self):
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch("paths.exe_ohne_fenster", return_value=Path("C:/Programm/NemiCLI.exe")):
            self.assertEqual((Path("C:/Programm/NemiCLI.exe"), "--office"), O._start())

    def test_symbol_liegt_bei(self):
        self.assertTrue((ROOT / "office.ico").is_file())
        self.assertIn('"office.ico"', (ROOT / "NemiCLI.spec").read_text(encoding="utf-8"))

    def test_befehl(self):
        self.assertIsNone(O.befehl(""))
        self.assertIsNone(O.befehl("desktop"))
        self.assertIn("aus", O.befehl("verknüpfung"))
        self.assertIn("Desktop", O.befehl("verknüpfung an"))
        self.assertIsNotNone(O.vorhanden())
        O.befehl("verknuepfung aus")
        self.assertEqual([], self.namen())


class Frage(_Basis):
    def test_genau_einmal(self):
        antworten = [O.frage_faellig() for _ in range(O.FRAGE_AB * 3)]
        self.assertEqual(1, sum(antworten))
        self.assertTrue(antworten[O.FRAGE_AB - 1])

    def test_wer_schon_entschieden_hat_wird_nicht_gefragt(self):
        O.entfernen()
        self.assertFalse(any(O.frage_faellig() for _ in range(O.FRAGE_AB * 2)))

    def test_kaputter_zaehler(self):
        self.cfg["office_geoeffnet"] = "viel"
        self.assertFalse(O.frage_faellig())
        self.assertEqual(1, self.cfg["office_geoeffnet"])

    def test_klick_auf_verknuepfung_fragt_nicht(self):
        quelle = main_quelle.text().split('elif cmd == "/office":')[1][:1500]
        self.assertIn('!= "desktop" and await asyncio.to_thread(officelink.frage_faellig)', quelle)


class Schalter(_Basis):
    def wert(self):
        return KZ.einstell_daten("office")["abschnitte"][0]["felder"][0]["wert"]

    @unittest.skipUnless(sys.platform == "win32", "nur Windows")
    def test_an_und_aus(self):
        self.assertFalse(self.wert())
        werte, fehler = KZ.einstell_werte_pruefen("office", {"office_verknuepfung": True})
        self.assertIsNone(fehler)
        self.assertIsNone(KZ.einstell_speichern(werte))
        self.assertTrue(self.wert())
        self.assertNotIn("office_verknuepfung", self.cfg)        # der Desktop ist die Wahrheit
        self.assertIsNone(KZ.einstell_speichern({"office_verknuepfung": False}))
        self.assertFalse(self.wert())

    def test_fehler_wird_gemeldet(self):
        with mock.patch.object(O, "anlegen", side_effect=ValueError("belegt")):
            self.assertIn("belegt", KZ.einstell_speichern({"office_verknuepfung": True}))

    def test_andere_werte_gehen_in_die_config(self):
        self.assertIsNone(KZ.einstell_speichern({"bild_eigener_prozess": False}))
        self.assertEqual({"bild_eigener_prozess": False}, self.cfg)


class Sitzung(_Basis):
    def test_ohne_sitzung_startet_nemicli_klein(self):
        prozess = mock.Mock()
        prozess.poll.return_value = None

        def starten(*_a, **_k):                                  # die neue Sitzung holt den Wunsch ab
            threading.Timer(0.3, O.abholen).start()
            return prozess
        with mock.patch.object(kontextmenue, "nemicli_laeuft", return_value=False), \
                mock.patch.object(O, "_wache_bereit", return_value=False), \
                mock.patch.object(O.subprocess, "Popen", side_effect=starten) as popen:
            self.assertTrue(O.an_sitzung())
        self.assertIn("--fenster", popen.call_args.args[0])
        self.assertEqual("1", popen.call_args.kwargs["env"][O.KLEIN])

    def test_wache_oeffnet_ohne_terminal(self):
        self.cfg["model"] = "anthropic:beispiel"
        for terminal in (False, True):                           # auch neben einem offenen Terminal
            geholt = []
            faden = threading.Timer(0.3, lambda: geholt.append((O.abholen(), O.abholen(O.WUNSCH_WACHE))))
            with mock.patch.object(kontextmenue, "nemicli_laeuft", return_value=terminal), \
                    mock.patch.object(O, "_wache_bereit", return_value=True), \
                    mock.patch.object(O.subprocess, "Popen") as popen:
                faden.start()
                self.assertTrue(O.an_sitzung())
                faden.join()
            self.assertEqual([(False, True)], geholt)            # das Terminal sieht diesen Wunsch nicht
            popen.assert_not_called()

    def test_lokales_modell_im_terminal_wird_nicht_doppelt_geladen(self):
        for modell in ("gguf:beispiel", "ollama:beispiel", "beispiel", None):
            self.cfg["model"] = modell
            with mock.patch.object(O, "_wache_bereit", return_value=True) as bereit:
                self.assertFalse(O.an_wache(True), modell)
            bereit.assert_not_called()

    def test_wache_ohne_arbeitsumgebung_startet_nicht(self):
        import importlib.util
        from wache import zugang
        with mock.patch.object(zugang, "laeuft", return_value=None), \
                mock.patch.object(importlib.util, "find_spec", return_value=None), \
                mock.patch.object(zugang.subprocess, "Popen") as popen:
            self.assertIn("/einrichten", zugang.starten(Path(".")))
        popen.assert_not_called()

    def test_ausgeschaltete_wache_bleibt_aus(self):
        from wache import justierung, zugang
        with mock.patch.object(zugang, "laeuft", return_value=None), \
                mock.patch.object(justierung, "einstellungen", return_value={"aktiv": False}), \
                mock.patch.object(zugang, "starten") as starten:
            self.assertFalse(O._wache_bereit())
        starten.assert_not_called()

    def test_laufende_sitzung_startet_keine_zweite(self):
        with mock.patch.object(O, "_wache_bereit", return_value=False), mock.patch.object(kontextmenue, "nemicli_laeuft", return_value=True), \
                mock.patch.object(O, "WARTEN_S", 0.2), mock.patch.object(O.subprocess, "Popen") as popen:
            self.assertFalse(O.an_sitzung())
        popen.assert_not_called()

    def test_start_gescheitert_dann_allein(self):
        beendet = mock.Mock()
        beendet.poll.return_value = 1
        for popen in (mock.Mock(side_effect=OSError("weg")), mock.Mock(return_value=beendet)):
            with mock.patch.object(kontextmenue, "nemicli_laeuft", return_value=False), \
                    mock.patch.object(O, "_wache_bereit", return_value=False), \
                    mock.patch.object(O.subprocess, "Popen", popen):
                self.assertFalse(O.an_sitzung())
            self.assertFalse(O.WUNSCH_DATEI.exists())

    def test_weiterer_klick_waehrend_des_starts(self):
        with mock.patch.object(O, "_klick_laeuft_schon", return_value=True), \
                mock.patch.object(O, "an_sitzung") as sitzung:
            self.assertTrue(O.klick())
        sitzung.assert_not_called()

    def test_sitzung_holt_ab(self):
        geholt = []

        def sitzung():
            for _ in range(200):
                if O.abholen():
                    geholt.append(True)
                    return
                time.sleep(0.01)
        t = threading.Thread(target=sitzung)
        with mock.patch.object(O, "_wache_bereit", return_value=False), mock.patch.object(kontextmenue, "nemicli_laeuft", return_value=True):
            t.start()
            self.assertTrue(O.an_sitzung())
        t.join()
        self.assertEqual([True], geholt)

    def test_haengende_sitzung(self):
        with mock.patch.object(O, "_wache_bereit", return_value=False), mock.patch.object(kontextmenue, "nemicli_laeuft", return_value=True), \
                mock.patch.object(O, "WARTEN_S", 0.2):
            self.assertFalse(O.an_sitzung())
        self.assertFalse(O.abholen())                            # zurückgenommen: kein zweites Fenster

    def test_alter_wunsch_verfaellt(self):
        O.WUNSCH_DATEI.write_text("x", encoding="utf-8")
        with mock.patch.object(O, "WUNSCH_MAX_S", -1):
            self.assertFalse(O.abholen())
        self.assertFalse(O.WUNSCH_DATEI.exists())


class KnoepfeDerBlase(unittest.TestCase):
    def test_bleiben_ganz(self):
        """Alle Fenster mit dieser Blase: kein Knopf gequetscht oder abgeschnitten, auch nach einem Wechsel."""
        import office_kugel as OK
        from PySide6.QtWidgets import QApplication, QWidget
        app = QApplication.instance() or QApplication([])
        fenster = QWidget()
        fenster.resize(1200, 800)
        self.addCleanup(fenster.deleteLater)
        nemi = OK.OfficeAI(fenster, lambda: None)
        fenster.show()
        nemi.blase.show()
        for name in ("schreiben", "tabelle", "malen"):
            nemi.app_setzen(name)
            nemi.blase.zeigen(text="Hallo")
            app.processEvents()
            lay = nemi.blase.chips_lay
            knoepfe = [lay.itemAt(i).widget() for i in range(lay.count())]
            self.assertEqual(len(OK.AUFTRAEGE[name]), len(knoepfe))
            for k in knoepfe:
                self.assertGreaterEqual(k.width(), k.sizeHint().width(), k.text())
                self.assertLess(k.geometry().bottom(), nemi.blase.chips.height(), k.text())
        nemi.blase.chips_setzen([])
        self.assertFalse(nemi.blase.chips.isVisible())


if __name__ == "__main__":
    unittest.main()
