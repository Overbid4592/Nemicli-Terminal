"""Kompass in Qt Quick: Suche, bester Treffer, Einsetzen, kein Fokus, Verstecken statt Beenden."""
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import qt_testhilfe                                       # noqa: E402
from PySide6.QtCore import Qt                              # noqa: E402
from PySide6.QtWidgets import QApplication                 # noqa: E402

import kompass_quick as KQ                                # noqa: E402

APP = QApplication.instance() or QApplication([])
DATEN = {"befehle": [{"name": "/wache", "kurz": "Systemwache", "lang": "Satz eins. Satz zwei. Satz drei."},
                     {"name": "/web", "kurz": "Im Netz suchen", "lang": ""},
                     {"name": "/model", "kurz": "Modell wählen", "lang": ""}],
         "untermenues": {"/wache": [{"zusatz": "fenster", "anzeige": "Wache-Fenster", "frage": None},
                                    {"zusatz": "suche {}", "anzeige": "Suchen", "frage": "Wonach?"}]},
         "themen": [{"symbol": "🛡", "name": "Sicherheit", "befehle": ["/wache"]}]}


class Leitung:
    def __init__(self):
        self.gesendet = []

    def senden(self, auftrag):
        self.gesendet.append(auftrag)


class Bruecke(unittest.TestCase):
    def setUp(self):
        self.l = Leitung()
        self.b = KQ.Bruecke(self.l)
        self.b.befehle_setzen(DATEN)

    def zeilen(self):
        m = self.b.karten
        return [m.zeile(i) for i in range(m.anzahl)]

    def test_suche_und_bester_zuerst(self):
        self.b.zeigen_fuer("/w")
        namen = [z["name"] for z in self.zeilen()]
        self.assertEqual(set(namen), {"/wache", "/web"})
        self.b.zeigen_fuer("/wache fenster")
        z = self.zeilen()
        self.assertEqual((z[0]["name"], z[0]["bester"], z[0]["thema"]), ("/wache", True, "🛡 Sicherheit"))
        self.assertEqual(len(z[0]["saetze"]), 3)
        self.assertIn("leuchtet auf", self.b.hinweis)
        self.b.zeigen_fuer("/xyz")
        self.assertEqual(self.zeilen(), [])
        self.assertIn("Kein Befehl", self.b.hinweis)

    def test_einsetzen(self):
        self.b.zeigen_fuer("/wache")
        self.b.waehlen("/wache", 0)
        self.assertEqual(self.l.gesendet[-1], {"op": "einsetzen", "text": "/wache fenster"})
        self.b.waehlen("/wache", 1)                       # braucht noch etwas: Leerzeichen zum Weitertippen
        self.assertEqual(self.l.gesendet[-1], {"op": "einsetzen", "text": "/wache suche "})
        self.assertIn("Wonach?", self.b.hinweis)
        self.b.zeigen_fuer("/model")
        self.b.waehlen("/model", 0)                       # ohne Unterpunkte: der Befehl selbst
        self.assertEqual(self.l.gesendet[-1], {"op": "einsetzen", "text": "/model"})


class Fenster(unittest.TestCase):
    def test_kein_fokus_und_verstecken(self):
        f = KQ.KompassQuick(None)
        try:
            self.assertEqual(f.warnungen, [])
            self.assertTrue(f.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus)
            f._ereignis({"t": "befehle", **DATEN})
            f._ereignis({"t": "eingabe", "text": "/wa"})
            self.assertTrue(f.isVisible())
            f.close()                                      # Nutzer schließt: nur verstecken
            self.assertFalse(f.isVisible())
            f._ereignis({"t": "eingabe", "text": "/web"})
            self.assertFalse(f.isVisible())                # bleibt zu bis „verstecken“ von der Sitzung
            f._ereignis({"t": "verstecken"})
            f._ereignis({"t": "eingabe", "text": "/w"})
            self.assertTrue(f.isVisible())
        finally:
            f.hide()
            f.deleteLater()


def tearDownModule():
    qt_testhilfe.aufraeumen()


if __name__ == "__main__":
    unittest.main()
