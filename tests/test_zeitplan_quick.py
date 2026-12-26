"""Zeitplan-Fenster in Qt Quick: Kalender, Editor, Vorschlag der KI nur per Klick, Speichern über tools/zeitplan.
Die Windows-Aufgabenplanung wird hier nie angefasst (alles gemockt)."""
import os
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import qt_testhilfe                                       # noqa: E402
from PySide6.QtWidgets import QApplication                 # noqa: E402

import zeitplan as Z                                      # noqa: E402
import zeitplan_quick as ZQ                               # noqa: E402

APP = QApplication.instance() or QApplication([])
HEUTE = date(2026, 11, 30)
AUFTRAEGE = [{"name": "Morgen", "auftrag": "Bericht", "wann": Z.parse_wann("täglich 08:30"), "wann_text": "täglich"}]


class Bruecke(unittest.TestCase):
    def setUp(self):
        self.patches = [mock.patch.object(Z, "alle_auftraege", return_value=list(AUFTRAEGE)),
                        mock.patch.object(Z, "letzter_bericht", return_value=None),
                        mock.patch.object(Z, "anlegen", return_value="Eingetragen. Der Bericht …"),
                        mock.patch.object(Z, "loeschen", return_value="Gelöscht.")]
        self.mocks = [p.start() for p in self.patches]
        self.ja = True
        self.b = ZQ.Bruecke(lambda _t: self.ja, heute=HEUTE)
        self.b.laden()
        self.b.neu()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def test_kalender(self):
        m = self.b.stand["monat"]
        self.assertEqual(m["titel"], "November 2026")
        self.assertEqual(len(m["zellen"]), 42)
        self.assertEqual(m["zellen"][0]["iso"], "2026-10-26")          # Montag zuerst
        im_monat = [z for z in m["zellen"] if z["im_monat"]]
        self.assertTrue(all(z["markiert"] for z in im_monat))           # täglich: jeder Tag
        self.assertTrue(next(z for z in im_monat if z["tag"] == 30)["heute"])
        self.b.monatWechseln(2)
        self.assertEqual(self.b.stand["monat"]["titel"], "Januar 2027")
        self.assertIn("08:30 Uhr  Morgen", self.b.stand["tag_text"])

    def test_wann_und_eingabe(self):
        self.b.artSetzen("woechentlich")
        self.b.tagUmschalten(0)
        self.b.tagUmschalten(4)
        self.b.zeitSetzen(17, 5)
        self.assertEqual(self.b.eingabe(), "wöchentlich mo,fr 17:05")
        self.b.artSetzen("intervall")
        self.b.abstandSetzen(3)
        self.b.stundenUmschalten()
        self.assertEqual(self.b.eingabe(), "alle 3 minuten")
        self.b.artSetzen("einmal")
        ziel = max(HEUTE, date.today()) + timedelta(days=30)            # die Vorschau rechnet mit der echten Uhr
        self.b.tagKlick(ziel.isoformat())
        self.assertEqual(self.b.eingabe(), f"einmal {ziel.isoformat()} 17:05")
        self.b.tagKlick("2026-11-01")                                   # Vergangenheit: Datum bleibt
        self.assertEqual(self.b.datum, ziel)
        self.assertEqual(self.b.stand["vorschau_farbe"], "text")

    def test_vorschlag_speichert_nicht_von_selbst(self):
        self.b.vorschlag({"aktion": "anlegen", "name": "Neu", "wer": "Nemi", "auftrag": "x",
                          "wann": Z.parse_wann("täglich 07:00")})
        self.mocks[2].assert_not_called()
        self.assertIn("Ohne deinen Klick", self.b.stand["banner"])
        self.b.vorschlag({"aktion": "loeschen", "name": "Morgen", "wer": "Nemi"})
        self.mocks[3].assert_not_called()
        self.assertEqual(self.b.geladen, "Morgen")

    def test_speichern_umbenennen_loeschen(self):
        self.b.waehlen("Morgen")
        self.b.speichern("Frueh", "Bericht")
        self.mocks[2].assert_called_once_with("Frueh", "täglich 08:30", "Bericht")
        self.mocks[3].assert_called_once_with("Morgen")                 # umbenannt: alter Eintrag weg
        self.assertIn("Eingetragen", self.b.stand["status"])
        self.b.speichern("??", "x")
        self.assertIn("Name darf nur", self.b.stand["status"])
        self.ja = False
        self.b.loeschen()
        self.assertEqual(self.mocks[3].call_count, 1)                   # Nein: nicht gelöscht

    def test_ueberschreiben_fragt(self):
        self.ja = False
        self.b.speichern("Morgen", "anders")                            # neuer Auftrag mit vorhandenem Namen
        self.mocks[2].assert_not_called()


class Fenster(unittest.TestCase):
    def test_qml_und_uhrzeit_bleibt(self):
        with mock.patch.object(Z, "alle_auftraege", return_value=list(AUFTRAEGE)), \
                mock.patch.object(Z, "letzter_bericht", return_value=None), \
                mock.patch.object(Z, "_windows_liste", return_value={}), mock.patch.object(ZQ.QTimer, "singleShot"):
            fenster, warnungen = ZQ.fenster_bauen()
            try:
                self.assertEqual(warnungen, [])
                fenster.bruecke.waehlen("Morgen")
                fenster.show()
                for _ in range(5):
                    APP.processEvents()
                self.assertEqual(fenster.bruecke.zeit, "08:30")
            finally:
                fenster.close()
                fenster.deleteLater()


def tearDownModule():
    qt_testhilfe.aufraeumen()


if __name__ == "__main__":
    unittest.main()
