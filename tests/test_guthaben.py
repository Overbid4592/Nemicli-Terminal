"""Guthaben für Bilder von sich aus: Zähler, tägliches Auffüllen, fremde Programme auf der Grafikkarte, Regel der
spontanen Runde, Seite im Controllcenter und der Überraschungs-Moment der Kugel."""
import asyncio
import os
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import qt_testhilfe  # noqa: E402
tearDownModule = qt_testhilfe.aufraeumen
for sub in ("core", "engines", "tools", "ui"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import config          # noqa: E402
import guthaben as G   # noqa: E402
import kontrollzentrum as KZ   # noqa: E402
import vonsichaus      # noqa: E402


class _Config(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.d = Path(self._tmp.name)
        for p in (mock.patch.object(config, "_FILE", self.d / "nemicli.config.json"),
                  mock.patch.object(config, "_GELESEN", None),
                  mock.patch.object(G, "_lage_datei", lambda: self.d / "lage.json"),
                  mock.patch.object(G, "fremde_programme", return_value=[])):
            p.start()
            self.addCleanup(p.stop)

    def setze(self, **werte):
        self.assertTrue(config.update(**werte))


class Zaehler(_Config):
    def test_vorgaben(self):
        s = G.stand()
        self.assertEqual((False, 0, False, 5, 30, 1.0), (s["an"], s["bilder"], s["auto"], s["taeglich"],
                                                          s["abstand_min"], s["fremd_gb"]))
        self.assertEqual(0, G.verfuegbar())

    def test_abbuchen_nie_unter_null(self):
        self.setze(guthaben_an=True, guthaben_bilder=2)
        self.assertEqual(1, G.abbuchen())
        self.assertEqual(0, G.abbuchen(5))
        self.assertEqual(0, G.abbuchen())
        self.assertEqual(0, G.verfuegbar())

    def test_ausgeschaltet_kein_guthaben(self):
        self.setze(guthaben_an=False, guthaben_bilder=7)
        self.assertEqual(0, G.verfuegbar())
        self.assertFalse(G.bild_erlaubt()[0])

    def test_taeglich_einmal_auffuellen(self):
        self.setze(guthaben_an=True, guthaben_auto=True, guthaben_taeglich=4, guthaben_bilder=0,
                   guthaben_tag="2000-01-01")
        self.assertEqual(4, G.verfuegbar())
        G.abbuchen()
        self.assertEqual(3, G.verfuegbar())                      # am selben Tag nicht noch einmal
        self.setze(guthaben_tag="2000-01-01")                     # neuer Tag
        self.assertEqual(4, G.verfuegbar())

    def test_nachsehen_schreibt_die_config_nicht(self):
        self.setze(guthaben_an=True, guthaben_auto=True, guthaben_taeglich=3)
        self.assertEqual(3, G.verfuegbar())                    # heute aufgefüllt
        with mock.patch.object(config, "save", side_effect=AssertionError("gespeichert")):
            self.assertEqual(3, G.verfuegbar())
            self.assertFalse(G.auffuellen_wenn_faellig())

    def test_ohne_auto_bleibt_die_zahl_des_nutzers(self):
        self.setze(guthaben_an=True, guthaben_auto=False, guthaben_bilder=2, guthaben_tag="2000-01-01")
        self.assertFalse(G.auffuellen_wenn_faellig())
        self.assertEqual(2, G.verfuegbar())


class Grafikkarte(unittest.TestCase):
    LISTE = [("dwm.exe", 1, 1800), ("spiel.exe", 2, 6000), ("chrome.exe", 3, 400), ("python.exe", 4, 5000)]

    def test_nur_fremde_ueber_der_grenze(self):
        with mock.patch("debugbericht.prozesse", return_value=self.LISTE), \
                mock.patch.object(G, "_ist_eigen", side_effect=lambda pid, orte: pid == 4):
            self.assertEqual([("spiel.exe", 6000)], G.fremde_programme(1024))
            self.assertEqual([("spiel.exe", 6000), ("chrome.exe", 400)], G.fremde_programme(100))

    def test_eigener_prozess_zaehlt_nicht(self):
        self.assertTrue(G._ist_eigen(os.getpid(), G._eigene_orte()))


class Regel(_Config):
    def test_spiel_laeuft_es_wird_gewartet(self):
        self.setze(guthaben_an=True, guthaben_bilder=3)
        with mock.patch.object(G, "fremde_programme", return_value=[("spiel.exe", 6000)]):
            ok, grund = G.bild_erlaubt()
        self.assertFalse(ok)
        self.assertIn("spiel.exe belegt gerade 5,9 GB", grund)

    def test_spontane_runde_braucht_guthaben(self):
        with mock.patch.object(vonsichaus, "vram_frei_mb", return_value=12000):
            self.setze(guthaben_an=False, guthaben_bilder=7)
            self.assertIn("ausgeschaltet", vonsichaus.bild_erlaubt()[1])      # aus heißt: gar nicht
            self.assertIn("kein Bild", vonsichaus.hinweis())
            self.setze(guthaben_an=True, guthaben_bilder=0)
            ok, grund = vonsichaus.bild_erlaubt()
            self.assertFalse(ok)
            self.assertIn("aufgebraucht", grund)
            self.setze(guthaben_bilder=2)
            self.assertTrue(vonsichaus.bild_erlaubt()[0])
            self.assertIn("noch 2 Bilder", vonsichaus.hinweis())

    def test_ohne_guthaben_modul_kein_bild(self):
        with mock.patch.object(vonsichaus, "vram_frei_mb", return_value=20000), \
                mock.patch.object(G, "bild_erlaubt", side_effect=OSError):
            self.assertFalse(vonsichaus.bild_erlaubt()[0])

    def test_null_schaltet_aus_und_fuellt_nicht_auf(self):
        self.setze(guthaben_an=True, guthaben_bilder=3, guthaben_auto=True, guthaben_tag="2000-01-01")
        self.assertIsNone(KZ.einstell_speichern({G.BILDER: 0}))
        self.assertFalse(G.an())
        self.setze(guthaben_tag="2000-01-01")                     # auch am nächsten Tag
        self.assertEqual(0, G.verfuegbar())
        self.assertIsNone(KZ.einstell_speichern({G.BILDER: 4}))
        self.assertTrue(G.an())
        self.assertEqual(4, G.verfuegbar())

    def test_kein_eigener_wecker_im_freien_moment(self):
        import actions
        from wache import erinnerungen as ER
        self.addCleanup(vonsichaus.runde, False)
        vonsichaus.runde(True)
        with mock.patch.object(ER, "anlegen", side_effect=AssertionError("angelegt")):
            self.assertFalse(actions._erinnern({"text": "malen", "fuer": "selbst", "in_minuten": 5}).ok)

    def test_gemalt_bucht_nur_mit_guthaben_ab(self):
        self.setze(guthaben_an=False, guthaben_bilder=3)
        vonsichaus.gemalt(1)
        self.assertEqual(3, G.stand()["bilder"])
        self.setze(guthaben_an=True)
        vonsichaus.gemalt(2)
        self.assertEqual(1, G.stand()["bilder"])


class Controllcenter(_Config):
    def test_seite_und_pruefung(self):
        daten = KZ.einstell_daten("guthaben")
        felder = {f["schluessel"]: f for a in daten["abschnitte"] for f in a["felder"]}
        self.assertTrue({G.AN, G.BILDER, G.AUTO, G.TAEGLICH, G.ABSTAND, G.FREMD_GB, "@guthaben"} <= set(felder))
        self.assertEqual("Noch 0 Bilder · ausgeschaltet", felder["@guthaben"]["wert"])
        self.assertIn("Ausgeschaltet", felder["@guthaben_lage"]["wert"])
        werte, fehler = KZ.einstell_werte_pruefen("guthaben", {G.AN: True, G.BILDER: 10, G.AUTO: True})
        self.assertIsNone(fehler)
        self.assertIsNone(KZ.einstell_speichern(werte))
        self.assertEqual(10, G.stand()["bilder"])
        self.assertIsNotNone(KZ.einstell_werte_pruefen("guthaben", {G.BILDER: -1})[1])
        self.assertIn("guthaben", KZ._SEITEN)

    def test_seite_zeigt_aufgefuellte_zahl(self):
        self.setze(guthaben_an=True, guthaben_bilder=7, guthaben_auto=True, guthaben_taeglich=5,
                   guthaben_tag="2000-01-01")
        felder = {f["schluessel"]: f for a in KZ.einstell_daten("guthaben")["abschnitte"] for f in a["felder"]}
        self.assertEqual(5, felder[G.BILDER]["wert"])
        self.assertIn("Noch 5 Bilder", felder["@guthaben"]["wert"])


class Lage(_Config):
    def test_zahl_auch_ausgeschaltet(self):
        self.setze(guthaben_an=False, guthaben_bilder=7)
        self.assertEqual("Noch 7 Bilder · ausgeschaltet", G.stand_text())

    def test_grund_naechstes_und_stille(self):
        self.setze(guthaben_an=True, guthaben_bilder=2)
        self.assertIn("meldet sich nicht", G.lage_text())
        G.lage_melden("Ein Programm läuft im Vollbild", 0.0, "14:05 ein Bild gemalt")
        self.assertEqual("Wartet: Ein Programm läuft im Vollbild. Zuletzt: 14:05 ein Bild gemalt.", G.lage_text())
        G.lage_melden("", time.time() + 1800)
        self.assertIn("frühestens um", G.lage_text())
        with mock.patch.object(G, "LAGE_ALT_S", -1):
            self.assertIn("meldet sich nicht", G.lage_text())
        self.setze(guthaben_bilder=0)
        self.assertIn("aufgebraucht", G.lage_text())


class _Mittag(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime(2026, 10, 15, 14, 0)


class Ueberraschung(_Config):
    """Die Kugel malt von sich aus, solange Guthaben da ist – jedes Bild kostet eins."""

    def setUp(self):
        super().setUp()
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from wache import kugel as K, oberflaeche as O
        self.K = K
        for name, wert in (("GRUESSE_DATEI", self.d / "g.md"), ("LAGE_DATEI", self.d / "k.json"),
                           ("VERLAUF_DATEI", self.d / "v.json"), ("ZULETZT_DATEI", self.d / "z.txt")):
            p = mock.patch.object(K, name, wert)
            p.start()
            self.addCleanup(p.stop)
        for p in (mock.patch.object(K, "leerlauf_s", lambda: 1), mock.patch.object(K, "vollbild", lambda: False),
                  mock.patch.object(K, "datetime", _Mittag), mock.patch.object(vonsichaus, "DATEI", self.d / "vsa"),
                  mock.patch.object(vonsichaus, "vram_frei_mb", return_value=12000)):
            p.start()
            self.addCleanup(p.stop)
        self.app = O.anwendung()
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=lambda: (asyncio.set_event_loop(self.loop), self.loop.run_forever()),
                         daemon=True).start()
        self.addCleanup(lambda: self.loop.call_soon_threadsafe(self.loop.stop))
        from PySide6.QtGui import QColor, QPixmap
        self.bild = self.d / "ueberraschung.png"
        pix = QPixmap(40, 30)
        pix.fill(QColor(200, 50, 50))
        pix.save(str(self.bild))
        self.gesendet: list = []

        async def chat(text, bilder):
            self.gesendet.append(text)
            return "Ich hab an dich gedacht.", [str(self.bild)]

        self.lage = {"farbe": "gruen", "zahl": 0, "text": "ruhig"}
        self.k = K.Kugel(stand=lambda: self.lage, chat=chat, schleife=self.loop, sichtbar=lambda: True, name="Test",
                         nutzer="user", nemicli_oeffnen=lambda: None, screenshot=lambda: None,
                         erinnerungen=False, leben=False, melden=lambda t, x: None)
        self.addCleanup(self.k._blase_weg)
        self.k._gezeigt = True

    def warten(self, bedingung) -> bool:
        for _ in range(150):
            self.app.processEvents()
            time.sleep(0.02)
            if bedingung():
                return True
        return False

    def test_malt_und_bucht_ab(self):
        self.setze(guthaben_an=True, guthaben_bilder=2, guthaben_abstand_min=45)
        self.k._naechste_ueberraschung = 0
        vorher = time.time()
        self.k._ueberraschung_pruefen(self.lage)
        self.assertTrue(self.warten(lambda: self.gesendet and not self.k._beschaeftigt))
        self.assertIn("[Überraschung", self.gesendet[0])
        self.assertIn("noch 2", self.gesendet[0])
        self.assertIn("gedaechtnis_suchen", self.gesendet[0])
        self.assertTrue(self.warten(lambda: G.stand()["bilder"] == 1))
        self.assertIsNotNone(self.k._blase)
        self.assertGreaterEqual(self.k._naechste_ueberraschung, vorher + 45 * 60)

    def _pruefen(self, farbe="gruen"):
        self.k._naechste_ueberraschung = 0
        self.k._ueberraschung_pruefen({**self.lage, "farbe": farbe})

    def test_offene_alarme_halten_nicht_auf(self):
        self.setze(guthaben_an=True, guthaben_bilder=2)
        self._pruefen("gelb")
        self.assertTrue(self.warten(lambda: self.gesendet and not self.k._beschaeftigt))
        self.assertTrue(self.warten(lambda: G.stand()["bilder"] == 1))
        self.assertTrue(self.warten(lambda: "ein Bild gemalt" in G.lage_text()))
        self.assertIn("frühestens um", G.lage_text())

    def test_grund_wird_gemeldet(self):
        self.setze(guthaben_an=True, guthaben_bilder=2)
        for farbe, wort in (("rot", "echten Alarm"), ("grau", "pausiert")):
            self._pruefen(farbe)
            self.assertIn(wort, G.lage_text())
        with mock.patch.object(vonsichaus, "vram_frei_mb", return_value=2000):
            self._pruefen()
        self.assertIn("Grafikspeicher frei", G.lage_text())
        self.k._ueberraschung_pruefen(self.lage)               # vor der nächsten Prüfung bleibt der Grund stehen
        self.assertIn("Grafikspeicher frei", G.lage_text())
        self.assertEqual([], self.gesendet)

    def test_malt_ausgeblendet_neben_dem_terminal(self):
        self.setze(guthaben_an=True, guthaben_bilder=2)
        self.k._sichtbar = lambda: False
        for offen, erlaubt in ((False, True), (True, False)):      # ohne Terminal oder Kugel abgeschaltet: nichts
            self.lage["kugel"] = erlaubt
            self.k._naechste_ueberraschung = 0
            with mock.patch.object(self.K, "_terminal_offen", return_value=offen):
                self.k._takt_tick()
            self.assertIn("ausgeblendet", G.lage_text())
        self.assertEqual([], self.gesendet)
        self.lage["kugel"] = True
        with mock.patch.object(self.K, "_terminal_offen", return_value=True):
            self.k._takt_tick()
        self.assertTrue(self.warten(lambda: self.gesendet and not self.k._beschaeftigt))
        self.assertTrue(self.warten(lambda: G.stand()["bilder"] == 1))
        self.assertIsNone(self.k._blase)
        self.assertEqual([str(self.bild)], vonsichaus.abholen()[0]["bilder"])

    def test_nur_bilder_der_runde_zaehlen(self):
        vonsichaus.runde(True)
        self.addCleanup(vonsichaus.runde, False)
        vonsichaus.bild_merken("a.png")
        self.assertEqual(["a.png"], vonsichaus.runden_bilder())
        vonsichaus.runde(False)
        vonsichaus.bild_merken("b.png")                            # normaler Auftrag
        self.assertEqual(["a.png"], vonsichaus.runden_bilder())
        vonsichaus.runde(True)
        self.assertEqual([], vonsichaus.runden_bilder())

    def test_auftrag_nennt_bis_zu_fuenf(self):
        self.assertIn("genau ein Bild", self.K.ueberraschung_text("Test", 1))
        self.assertIn("bis zu 3 nacheinander", self.K.ueberraschung_text("Test", 3))
        self.assertIn("bis zu 5 nacheinander", self.K.ueberraschung_text("Test", 40))

    def test_ziffer_beim_malen(self):
        import plan
        import taetigkeit
        self.addCleanup(taetigkeit.bilder_neu)
        taetigkeit.bilder_neu()
        self.k.fenster.beschaeftigt = True
        with mock.patch.object(plan, "_medien", 5), \
                mock.patch.object(self.k.fenster, "_ziffer_malen", wraps=self.k.fenster._ziffer_malen) as schild:
            self.k.fenster.grab()
            schild.assert_not_called()
            for nr in (1, 2):
                with taetigkeit.bild():
                    self.k.fenster.grab()
                self.assertEqual(f"{nr}/5", schild.call_args.args[2])
            with self.assertRaises(RuntimeError), taetigkeit.bild():
                raise RuntimeError("gescheitert")
            self.assertEqual("2/5", taetigkeit.bilder_text(5))
        with mock.patch.object(plan, "_medien", 1):
            taetigkeit.bilder_neu()
            with taetigkeit.bild():
                self.assertEqual("1", self.K._bilder_ziffer())

    def test_guthaben_an_der_kugel(self):
        self.setze(guthaben_an=True, guthaben_bilder=4)
        self.k._guthaben_zeigen()
        self.assertIn("Noch 4 Bilder", self.k.fenster.toolTip())
        self.k._panel_oeffnen()
        self.addCleanup(self.k._panel_schliessen)
        self.assertEqual("🎁 4", self.k._panel.guthaben.text())

    def test_kein_guthaben_keine_runde(self):
        self.setze(guthaben_an=True, guthaben_bilder=0)
        self.k._naechste_ueberraschung = 0
        self.k._ueberraschung_pruefen(self.lage)
        self.assertEqual([], self.gesendet)
        self.assertFalse(self.k._beschaeftigt)

    def test_spiel_laeuft_keine_runde(self):
        self.setze(guthaben_an=True, guthaben_bilder=3)
        self.k._naechste_ueberraschung = 0
        with mock.patch.object(G, "fremde_programme", return_value=[("spiel.exe", 6000)]):
            self.k._ueberraschung_pruefen(self.lage)
        self.assertEqual([], self.gesendet)
        self.assertLess(self.k._naechste_ueberraschung, time.time() + 2 * self.K.GUTHABEN_PRUEFEN_S)   # bald wieder
        self.assertEqual(3, G.stand()["bilder"])


if __name__ == "__main__":
    unittest.main()
