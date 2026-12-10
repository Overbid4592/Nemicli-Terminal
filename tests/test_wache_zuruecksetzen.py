"""Wache zurücksetzen: teil (nur ML-Modelle) und voll (alles auf null), nur mit getipptem Confirm + Datum.
Synthetische Dateien in einem Temp-Ordner.

python -m unittest tests.test_wache_zuruecksetzen
"""
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("tests", "core", "engines", "tools", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import qt_testhilfe                                                  # noqa: E402
from wache import vorpruefer_lernen as VPL, zuruecksetzen as WR      # noqa: E402

tearDownModule = qt_testhilfe.aufraeumen
JETZT = time.mktime((2026, 11, 30, 6, 30, 0, 0, 0, -1))


class Bestaetigung(unittest.TestCase):
    def test_wort_mit_datum(self):
        self.assertEqual("Confirm30112026", WR.erwartet(JETZT))
        for gut in ("Confirm30112026", "confirm30112026", " Confirm_30112026 ", "CONFIRM 30112026"):
            self.assertTrue(WR.bestaetigt(gut, JETZT), gut)
        for schlecht in ("", "Confirm", "Confirm29112026", "ja", "Confirm30112026x", "30112026"):
            self.assertFalse(WR.bestaetigt(schlecht, JETZT), schlecht)


class _Ordner(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        w = self.tmp / "Wache"
        self.w, self.m = w, w / "modelle"
        for name, wert in (("ORDNER", w), ("DB_PFAD", w / "wache.db"), ("MODELL_ORDNER", self.m),
                           ("TRAINING_LOG", w / "training.log"), ("MODELL_SICHERUNG", w / "modelle_sicherung")):
            p = mock.patch.object(WR, name, wert)
            p.start()
            self.addCleanup(p.stop)
        self.vergessen = mock.patch.object(VPL, "vergessen", return_value=True)
        self.vergessen_mock = self.vergessen.start()
        self.addCleanup(self.vergessen.stop)
        for rel in ("prozesse.json", "prozesse.v1.json", "netz.json", "prozesse.json.pause", "netz_schatten.log",
                    "folgen/v0001.json", "folgen/aktuell.txt", "netzfolgen/v0002.json"):
            self._datei(self.m / rel)
        for rel in ("kugel_gespraech_Test.json", "kugel_verlauf_test.json", "gruesse.md", "Erinnerungen/e1.json",
                    "programme/x.exe.auftrag.json", "dienst.log", "ki_protokolle.json", "vollscan.json",
                    "vollscan.db", "eigene_namen.jsonl", "kev_bereiche.json", "training.log",
                    "modelle_sicherung/alt.json"):
            self._datei(w / rel)
        c = sqlite3.connect(str(w / "wache.db"))
        c.executescript("CREATE TABLE meta (schluessel TEXT PRIMARY KEY, wert TEXT);"
                        "CREATE TABLE alarme (id TEXT PRIMARY KEY);"
                        "INSERT INTO meta VALUES ('training_zuletzt', '1'), ('siegel:prozesse', '[]');"
                        "INSERT INTO alarme VALUES ('a1');")
        c.commit()
        c.close()
        self.zugang = NS(laeuft=mock.Mock(return_value=None), stoppen=mock.Mock(), starten=mock.Mock(return_value="gestartet"),
                         _speicher=None)

    @staticmethod
    def _datei(p: Path) -> None:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x", encoding="utf-8")

    def _sql(self, sql: str) -> list:
        c = sqlite3.connect(str(self.w / "wache.db"))
        try:
            return c.execute(sql).fetchall()
        finally:
            c.close()

    def ausfuehren(self, art: str, eingabe: str = "Confirm30112026"):
        return WR.ausfuehren(art, eingabe, self.tmp / "install", jetzt=JETZT, zugang_modul=self.zugang)


class Ablauf(_Ordner):
    def test_ohne_bestaetigung_bleibt_alles(self):
        for eingabe in ("", "ja", "Confirm29112026"):
            ok, text = self.ausfuehren("voll", eingabe)
            self.assertFalse(ok)
            self.assertIn("Confirm30112026", text)
        self.assertTrue((self.m / "prozesse.json").exists())
        self.assertEqual([("a1",)], self._sql("SELECT id FROM alarme"))
        self.zugang.stoppen.assert_not_called()
        self.assertFalse(self.ausfuehren("alles")[0])

    def test_teil_nur_ml(self):
        ok, text = self.ausfuehren("teil")
        self.assertTrue(ok, text)
        s = self.w / "modelle_sicherung"
        for rel in ("prozesse.json", "prozesse.v1.json", "netz.json", "folgen/v0001.json", "folgen/aktuell.txt",
                    "netzfolgen/v0002.json"):
            self.assertFalse((self.m / rel).exists(), rel)
            self.assertTrue((s / rel).exists(), rel)
        self.assertFalse((s / "alt.json").exists())                          # die vorige Sicherung ist ersetzt
        self.assertTrue((self.m / "prozesse.json.pause").exists())
        self.assertTrue((self.m / "netz_schatten.log").exists())
        self.assertEqual([("siegel:prozesse",)], self._sql("SELECT schluessel FROM meta"))
        self.assertEqual([("a1",)], self._sql("SELECT id FROM alarme"))     # Alarme und Urteile bleiben
        self.assertTrue((self.w / "vollscan.json").exists())
        self.vergessen_mock.assert_not_called()

    def test_voll_alles_auf_null_kugel_bleibt(self):
        ok, text = self.ausfuehren("voll")
        self.assertTrue(ok, text)
        self.assertNotIn("Nicht gelöscht", text)
        self.assertEqual([], self._sql("SELECT * FROM alarme"))
        self.assertEqual([], self._sql("SELECT * FROM meta"))
        self.assertTrue(self.m.is_dir())
        self.assertEqual([], list(self.m.iterdir()))
        for name in ("modelle_sicherung", "training.log", "vollscan.json", "vollscan.db", "eigene_namen.jsonl",
                     "kev_bereiche.json"):
            self.assertFalse((self.w / name).exists(), name)
        for name in ("kugel_gespraech_Test.json", "kugel_verlauf_test.json", "gruesse.md", "Erinnerungen/e1.json",
                     "programme/x.exe.auftrag.json", "dienst.log", "ki_protokolle.json"):
            self.assertTrue((self.w / name).exists(), name)
        self.vergessen_mock.assert_called_once()

    def test_laufende_wache_wird_beendet_und_neu_gestartet(self):
        self.zugang.laeuft.side_effect = [{"pid": 1}, None]
        ok, text = self.ausfuehren("teil")
        self.assertTrue(ok)
        self.zugang.stoppen.assert_called_once()
        self.zugang.starten.assert_called_once_with(self.tmp / "install")
        self.assertIn("gestartet", text)

    def test_wache_beendet_sich_nicht(self):
        self.zugang.laeuft.return_value = {"pid": 1}
        ok, text = self.ausfuehren("voll")
        self.assertFalse(ok)
        self.assertIn("nichts verändert", text)
        self.assertEqual([("a1",)], self._sql("SELECT id FROM alarme"))

    def test_voll_schliesst_offenen_speicher(self):
        offen = mock.Mock()
        self.zugang._speicher = offen
        self.assertTrue(self.ausfuehren("voll")[0])
        offen.schliessen.assert_called_once()
        self.assertIsNone(self.zugang._speicher)


class KeinWerkzeugFuerKi(unittest.TestCase):
    def test_wache_ki_kann_nicht_zuruecksetzen(self):
        import wachezentrale as WZ
        self.assertNotIn("zuruecksetzen", WZ.WERKZEUGE)
        self.assertIn("gibt es hier nicht", WZ.aktion_pruefen({"tool": "zuruecksetzen", "art": "voll"}))


class Fenster(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication(["test"])

    def setUp(self):
        import wache_fenster as WF
        from PySide6.QtCore import QObject, Signal

        class Leitung(QObject):
            ereignis = Signal(object)
            getrennt = Signal()

            def __init__(self):
                super().__init__()
                self.gesendet = []

            def senden(self, auftrag):
                self.gesendet.append(auftrag)
        self.WF = WF
        self.lt = Leitung()
        self.f = WF.WacheFenster(self.lt)
        self.addCleanup(self.f.deleteLater)

    def test_dialog_knopf_erst_mit_bestaetigung(self):
        d = self.WF.Bestaetigung(self.f, "voll")
        self.addCleanup(d.deleteLater)
        self.assertFalse(d.ok.isEnabled())
        d.feld.setText("ja")
        self.assertFalse(d.ok.isEnabled())
        d.feld.setText(WR.erwartet())
        self.assertTrue(d.ok.isEnabled())

    def test_seite_und_auftrag(self):
        f, lt = self.f, self.lt
        self.assertEqual(4, len(f.leiste_knoepfe))
        f._leiste_wahl(3)
        self.assertEqual(2, f.seiten.currentIndex())
        abgelehnt = mock.Mock(exec=mock.Mock(return_value=self.WF.QDialog.DialogCode.Rejected))
        with mock.patch.object(self.WF, "Bestaetigung", return_value=abgelehnt):
            f._zuruecksetzen("voll")
        self.assertNotIn("zuruecksetzen", [a.get("op") for a in lt.gesendet])
        bestaetigt = mock.Mock(exec=mock.Mock(return_value=self.WF.QDialog.DialogCode.Accepted),
                               eingabe=mock.Mock(return_value="Confirm30112026"))
        with mock.patch.object(self.WF, "Bestaetigung", return_value=bestaetigt):
            f._zuruecksetzen("teil")
        self.assertEqual({"op": "zuruecksetzen", "art": "teil", "bestaetigung": "Confirm30112026"}, lt.gesendet[-1])
        self.assertFalse(f.rs_knoepfe["teil"].isEnabled())
        f._ereignis({"t": "zurueckgesetzt", "ok": True, "text": "ML-Modelle zurückgesetzt"})
        self.assertTrue(f.rs_knoepfe["teil"].isEnabled())
        self.assertIn("✅ ML-Modelle zurückgesetzt", f.rs_meldung.text())


if __name__ == "__main__":
    unittest.main()
