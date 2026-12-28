"""Prompt-Pakete für Krea 2: Regeln der Bausteine, Suche, An- und Ausschalten, Werkzeug der KI und Bild-Werkstatt.

python -m unittest discover -s tests -p test_promptpakete.py
"""
import os
import random
import sys
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for sub in ("tests", "ui", "engines", "tools", "core"):
    if str(ROOT / sub) not in sys.path:
        sys.path.insert(0, str(ROOT / sub))
import main_quelle  # noqa: E402,F401
import qt_testhilfe  # noqa: E402

import promptpakete as P   # noqa: E402
import promptschmied as S  # noqa: E402

tearDownModule = qt_testhilfe.aufraeumen
ALLE = [b for p in P.PAKETE for b in p.bausteine]


class Bausteine(unittest.TestCase):
    def test_regeln_von_krea(self):
        for b in ALLE:
            with self.subTest(b.name):
                self.assertTrue(b.satz.endswith("."))
                self.assertFalse(S.ist_deutsch(b.satz))
                for muster in (S._VERNEINUNG, S._QUALITAET, S._GEWICHT):
                    self.assertIsNone(muster.search(b.satz))

    def test_namen_und_saetze_eindeutig(self):
        self.assertEqual(len(ALLE), len({b.name.casefold() for b in ALLE}))
        for b in ALLE:
            self.assertEqual([b.name], [x.name for x in P.aktive(b.satz)])

    def test_an_und_aus_laesst_eigenen_text(self):
        for eigen in ("", "A portrait of a woman.", "A cat, sitting"):
            an, _ = P.umschalten(eigen, "Kerzenlicht")
            self.assertEqual(["Kerzenlicht"], [b.name for b in P.aktive(an)])
            aus, _ = P.umschalten(an, "Kerzenlicht")
            self.assertEqual(eigen.rstrip("."), aus.rstrip("."))

    def test_widerspruch_weicht(self):
        text, _ = P.umschalten("A cat.", "Kerzenlicht")
        text, weg = P.umschalten(text, "Goldene Stunde")
        self.assertEqual(["Kerzenlicht"], weg)
        text, weg = P.umschalten(text, "Sternenhimmel")
        self.assertEqual(["Goldene Stunde"], weg)
        text, weg = P.umschalten(text, "Seide")
        self.assertEqual([], weg)
        self.assertEqual(("A cat.", []), P.umschalten("A cat.", "gibt es nicht"))

    def test_suche(self):
        self.assertEqual(["tageslicht", "kamera"], [p.id for p in P.finden("tageslicht, kamera")])
        self.assertIn("wetter", [p.id for p in P.finden("Nebel")])
        self.assertLessEqual(len(P.finden("licht,wetter,farben,kamera,pose,material,stimmung,draussen")), P.MAX_JE_ABRUF)
        for p in P.PAKETE:
            self.assertIn(f"- {p.id}:", P.fuer_ki(""))


class Vorschlag(unittest.TestCase):
    def test_erkennt_malwuensche(self):
        for ja in ("Noch 2 Bilder passend zum Lied", "mal dich am Strand", "Bitte mal mir eine Katze", "zeichne einen Baum",
                   "ein Selfie bitte", "Male was Schönes"):
            self.assertTrue(P.geht_ums_malen(ja), ja)
        for nein in ("schau mal was da steht", "Danke", "mein Bildschirm flackert", "sag mal ein Beispiel", ""):
            self.assertFalse(P.geht_ums_malen(nein), nein)

    def test_themen_nennen_vorhandene_bausteine(self):
        for _muster, namen in P._THEMEN:
            for n in namen:
                self.assertIn(n.casefold(), P._NACH_NAME)

    def test_passt_zusammen_und_wechselt(self):
        for text in ("Bilder zur Disco", "mal dich am Strand bei Nacht im Schnee", "noch ein Bild"):
            gesehen = set()
            for seed in range(40):
                v = P.vorschlag(text, random.Random(seed))
                gesehen.add(tuple(b.name for b in v))
                self.assertGreaterEqual(len(v), P.VORSCHLAG_MINDEST - 1)
                self.assertLessEqual(len(v), P.VORSCHLAG_THEMA)
                self.assertFalse([1 for i, a in enumerate(v) for b in v[i + 1:] if P._widerspruch(a, b)])
            self.assertGreater(len(gesehen), 5)
        self.assertIn("Konfetti", [b.name for s in range(9) for b in P.vorschlag("Bilder zur Disco", random.Random(s))])

    def test_gezeichnetes_ohne_kamera(self):
        for seed in range(40):
            v = P.vorschlag("zeichne eine Katze als Anime", random.Random(seed))
            self.assertFalse([b.name for b in v if b.gruppe in ("objektiv", "bildart")])

    def test_hinweis_nur_fuer_krea(self):
        import imagegen
        with mock.patch.object(imagegen, "backend", return_value=imagegen.KREA):
            self.assertIn("[System]", P.runden_hinweis("noch ein Bild"))
            self.assertEqual("", P.runden_hinweis("Danke"))
        with mock.patch.object(imagegen, "backend", return_value="cloud"):
            self.assertEqual("", P.runden_hinweis("noch ein Bild"))


class Werkzeug(unittest.TestCase):
    def test_ki_holt_pakete_auch_im_lesemodus(self):
        import actions
        import modes
        import persona
        self.assertIn("prompt_pakete", modes.READ_TOOLS)
        self.assertEqual("bilder", persona.thema_fuer_werkzeug("prompt_pakete"))
        lauf = actions.ACTIONS["prompt_pakete"]["func"]
        self.assertIn("Kerzenlicht", lauf({"paket": "nachtlicht"}).text)
        self.assertIn("Seide", lauf({"paket": ["material", "farben"]}).text)
        self.assertIn("nachtlicht", lauf({}).text)


class Werkstatt(unittest.TestCase):
    def setUp(self):
        import atelier_quick
        from PySide6.QtWidgets import QApplication
        self.app = QApplication.instance() or QApplication([])
        self.f = atelier_quick.AtelierQuick()
        self.addCleanup(self.f.deleteLater)
        self.addCleanup(self.f.close)
        self.b = self.f.bruecke

    def test_klick_setzt_und_entfernt(self):
        self.b.einst["prompt"] = "A cat <lora:stil:0.7>"
        self.b.baustein("Kerzenlicht")
        self.assertEqual(["Kerzenlicht"], self.b.stand["bausteine_an"])
        self.b.baustein("Mondlicht")
        self.assertEqual(["Mondlicht"], self.b.stand["bausteine_an"])
        self.b.baustein("Mondlicht")
        self.assertEqual([], self.b.stand["bausteine_an"])
        self.assertIn("A cat <lora:stil:0.7>", self.b.einst["prompt"])
        self.app.processEvents()
        self.assertEqual([], self.f.warnungen)


if __name__ == "__main__":
    unittest.main()
