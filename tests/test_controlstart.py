"""Startseite des Controllcenters: Lage und Lösungen, gelernter Schnellzugriff, lebende Werte, verzeihende Suche."""
import os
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
from PySide6.QtWidgets import QApplication                # noqa: E402

import config                                             # noqa: E402
import control_fenster as CF                              # noqa: E402
import control_quick as CQ                                # noqa: E402
import controlstart as CS                                 # noqa: E402
import kontrollzentrum as KZ                              # noqa: E402
import stats                                              # noqa: E402
import suchnah                                            # noqa: E402

APP = QApplication.instance() or QApplication([])
tearDownModule = qt_testhilfe.aufraeumen

WACHE = KZ._befund("Wache", "warn", "läuft nicht", "/wache", "start", "Wache starten")
PLATZ = KZ._befund("Speicherplatz", "fehler", "3 GB frei", seite="modelle", knopf="Platz schaffen")
NEBENBEI = KZ._befund("Einrichtung", "warn", "kein Bildmodell", "/einrichten", nebenbei=True)
FRAGE = KZ._befund("Fehler-Wächter", "warn", "1 Auffälligkeit", "/debug", knopf="Erklären lassen", frage="Was war los?")
GUT = KZ._befund("Programm", "ok", "da")


class Lage(unittest.TestCase):
    def test_alles_gut_und_hinweise_zaehlen_nicht(self):
        self.assertEqual(("ok", "Alles in Ordnung", ""), tuple(CS.lage([GUT])[k] for k in ("stufe", "titel", "satz")))
        l = CS.lage([GUT, NEBENBEI])
        self.assertEqual(("ok", "1 Hinweis unter Gesundheit", []), (l["stufe"], l["satz"], l["punkte"]))

    def test_fehler_zuerst_mit_loesung(self):
        l = CS.lage([WACHE, FRAGE, PLATZ])
        self.assertEqual(("fehler", "3 Dinge brauchen dich"), (l["stufe"], l["titel"]))
        self.assertEqual(["seite", "ausfuehren", "frage"], [p["loesung"]["art"] for p in l["punkte"]])
        self.assertEqual("1 Sache braucht dich", CS.lage([WACHE])["titel"])
        self.assertEqual("befehl:/model", CS.loesung(KZ._befund("Modell", "warn", "x", "/model"))["seite"])

    def test_loesungen_fuehren_zu_echten_zielen(self):
        import commands
        for modell in ("", "gguf:test"):
            for p in CS.lage(KZ.befunde(modell))["punkte"]:
                w = p["loesung"]
                if w["art"] == "ausfuehren":
                    self.assertIn(w["befehl"], commands.COMMANDS)
                elif w["art"] == "seite":
                    self.assertTrue(w["seite"] in CF.SEITEN or w["seite"][7:] in commands.COMMANDS, w)


class Kacheln(unittest.TestCase):
    def test_ohne_nutzung_die_standardkacheln(self):
        self.assertEqual([k[0] for k in CS.STANDARD], [k["id"] for k in CS.kacheln(KZ.baum(), {})])

    def test_oft_benutztes_nach_vorn_unbekanntes_nie(self):
        nutzung = CS.punkte({"krea": 5, "thema:Aussehen": 9, "gibtsnicht": 99, "sd": 1}, {"/model": 900, "/exit": 9999})
        ids = [k["id"] for k in CS.kacheln(KZ.baum(), nutzung)]
        self.assertEqual(["thema:Aussehen", "befehl:/model", "krea"], ids[:3])
        self.assertEqual(CS.KACHELN_MAX, len(set(ids)))
        self.assertNotIn("befehl:/exit", ids)
        self.assertNotIn("sd", ids)

    def test_jede_seite_hat_titel_und_satz(self):
        katalog = CS._katalog(KZ.baum())
        self.assertEqual([], [k for k, v in katalog.items() if not v[1] or not v[2] or not v[3]])

    def test_werte_und_ausfall(self):
        g = {"name": "x", "gesamt": 16 * 2 ** 30, "belegt": 4 * 2 ** 30}
        with mock.patch("cockpit.gpu", return_value=g):
            w = CS.werte(["system", "gesundheit", "krea"], CS.lage([WACHE]))
        self.assertEqual({"text": "12,0 von 16 GB frei", "balken": 0.25}, w["system"])
        self.assertEqual("1 Sache braucht dich", w["gesundheit"]["text"])
        self.assertNotIn("krea", w)
        with mock.patch("cockpit.gpu", side_effect=OSError):
            self.assertEqual({}, CS.werte(["system"]))
            self.assertEqual(2, len(CS.fakten("m", True)))


class Nutzung(unittest.TestCase):
    def test_vormonat_zaehlt_halb(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(stats, "_FILE", Path(d) / "s.json"), \
                mock.patch.object(stats, "_data", None), mock.patch.object(stats, "datetime") as zeit:
            import datetime as dt
            zeit.now.return_value = dt.datetime(2030, 12, 5)
            stats.record_page("krea")
            stats.record_page("krea")
            zeit.now.return_value = dt.datetime(2031, 1, 5)
            stats.record_page("sd")
            self.assertEqual({"sd": 1.0, "krea": 1.0}, stats.page_counts())
            zeit.now.return_value = dt.datetime(2031, 3, 5)
            self.assertEqual({}, stats.page_counts())


class Suche(unittest.TestCase):
    def test_naehe(self):
        for frage in ("wissenkarten", "wisenskarten", "wissensk", "wissneskarten"):
            self.assertGreater(suchnah.naehe(frage, "wissenskarten"), 0.7, frage)
        for frage in ("xyzabc", "tor", "grafik"):
            self.assertEqual(0.0, suchnah.naehe(frage, "wissenskarten karten"), frage)
        self.assertGreater(suchnah.naehe("wie mache ich die schrift groeser", "schrift groesser"), 0.8)


class Fenster(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.object(config, "load", side_effect=dict), mock.patch.object(config, "update")):
            p.start()
            self.addCleanup(p.stop)

    def fenster(self, art):
        gesendet: list[dict] = []
        leitung = mock.MagicMock()
        leitung.senden.side_effect = gesendet.append
        f = art(leitung)
        self.addCleanup(f.deleteLater)
        f._ereignis({"t": "stand", "name": "Test", "baum": KZ.baum(), "favoriten": [], "suchindex": KZ.einstell_index()})
        return f, gesendet

    def test_startseite_und_beheben_in_beiden_fenstern(self):
        for art in (CF.ControlFenster, CQ.ControlQuick):
            with self.subTest(art.__name__):
                f, gesendet = self.fenster(art)
                self.assertIn({"op": "lage"}, gesendet)
                kacheln = CS.kacheln(KZ.baum(), {"krea": 9.0})
                f._ereignis({"t": "startseite", "lage": CS.lage([WACHE, PLATZ]), "kacheln": kacheln,
                             "fakten": [{"zeichen": "x", "text": "m", "seite": "befehl:/model", "balken": -1}],
                             "werte": {"system": {"text": "frei", "balken": 0.5}}})
                self.assertEqual("krea", f.start_kacheln[0]["id"])
                f.beheben(1)
                self.assertEqual({"op": "ausfuehren", "befehl": "/wache", "zusatz": "start"}, gesendet[-1])
                f.beheben(1)                                            # läuft schon: kein zweites Mal
                self.assertEqual(1, sum(a["op"] == "ausfuehren" for a in gesendet))
                f._ereignis({"t": "ausgefuehrt", "befehl": "/theme", "ok": True})          # fremdes Ergebnis
                self.assertEqual("/wache", f._behebt)
                f._ereignis({"t": "ausgefuehrt", "befehl": "/wache", "ok": False, "ausgabe": "geht nicht"})
                self.assertIn("geht nicht", f.lage_meldung)
                self.assertEqual({"op": "lage"}, gesendet[-1])
                f.beheben(0)
                self.assertEqual("modelle", f.gewaehlt)
                f.beheben(99)
                self.assertEqual("modelle", f.gewaehlt)

    def test_nur_eigene_klicks_zaehlen(self):
        f, gesendet = self.fenster(CQ.ControlQuick)
        f.waehlen_id("krea")                                            # so zeigt die KI eine Seite
        self.assertFalse([a for a in gesendet if a["op"] == "besucht"])
        f.bruecke.waehlen("krea")
        self.assertIn({"op": "besucht", "id": "krea"}, gesendet)

    def test_kacheln_nur_bei_aenderung_neu(self):
        f, _ = self.fenster(CQ.ControlQuick)
        ev = {"t": "startseite", "lage": CS.lage([]), "kacheln": CS.kacheln(KZ.baum(), {}), "fakten": [], "werte": {}}
        f._ereignis(ev)
        neu = []
        f.bruecke.kachelnGeaendert.connect(lambda: neu.append(1))
        f._ereignis({**ev, "werte": {"system": {"text": "x", "balken": 0.1}}})
        self.assertEqual([], neu)

    def test_suche_verzeiht(self):
        f, _ = self.fenster(CQ.ControlQuick)
        f.suche.setText("Wissenkarten")
        f._suchen()
        self.assertIn("wissen", [s for s, _t in f.bereich.spruenge])
        self.assertIn(("/theme", False), f.aehnliche("tehme")[0])
        self.assertIn("thema:Aussehen", [s for s, _t in f.aehnliche("ausehen")[1]])
        f.suche.setText("qqqqzzzz")
        f._suchen()
        self.assertEqual([], f.bereich.spruenge)


if __name__ == "__main__":
    unittest.main()
