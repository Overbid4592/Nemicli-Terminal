"""Suchmuster für Text von außen: lange Folgen von Leerraum dürfen NemiCLI nicht anhalten.

python -m unittest tests.test_muster_laufzeit
"""
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for sub in ("", "core", "tools", "engines", "ui"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import actions                 # noqa: E402
import fremddaten              # noqa: E402
import gitschutz               # noqa: E402
import gruppe                  # noqa: E402
import karte                   # noqa: E402
import sicherheit              # noqa: E402
import stimme                  # noqa: E402
import webfetch                # noqa: E402
from nemiview import nemicss   # noqa: E402

GRENZE_S = 2.0
N = 5000


class Laufzeit(unittest.TestCase):
    def schnell(self, name, f, *texte):
        for text in texte:
            beginn = time.perf_counter()
            f(text)
            self.assertLess(time.perf_counter() - beginn, GRENZE_S, name)

    def test_fremdtext(self):
        self.schnell("rahmen", lambda t: fremddaten.rahmen(t, "ausgabe"),
                     "a" + "\n" * N + "b", "ignore" + " " * N + "x", ("\n" + " " * 12) * 300 + "x")

    def test_befehle(self):
        leer = "x" + "\n" * N + "y"
        for m in (sicherheit._TEST_LAEUFER, sicherheit._CODE_BEFEHL, sicherheit._ORTSWECHSEL, sicherheit._PIP_INSTALL,
                  gitschutz._ZIEL, actions._FOREACH_MITGLIED, actions._DESTRUCTIVE):
            self.schnell(m.pattern[:40], m.search, leer, "x;" + " " * N + "y")

    def test_antworten_und_webseiten(self):
        leer = " " * N
        self.schnell("webseite", webfetch._html_to_text,
                     f'<p style="font-size:0{leer}x">a</p>')
        self.schnell("vorlesen", stimme.sprechtext, "a" + "\n" * N + "b")
        self.schnell("gruppe", gruppe._ROH_START.search, "```" + leer + "x")
        self.schnell("karte", karte.markierung, "[[karte: " + leer + "x")
        self.schnell("css", nemicss.URL.search, "url(" + leer + "x")
        self.schnell("aktion", actions._BLOCK.search, "`" * N * 4)


class Erkennung(unittest.TestCase):
    def test_befehl_nach_leerzeilen(self):
        for anfang in ("", "\n\n", ";  ", "x;\n\n  ", "\n& ", "(\n"):
            self.assertTrue(sicherheit._TEST_LAEUFER.search(anfang + "python -m pytest"), repr(anfang))
            self.assertTrue(sicherheit._CODE_BEFEHL.search(anfang + "code tunnel"), repr(anfang))
            self.assertTrue(sicherheit._PIP_INSTALL.search(anfang + "pip install x"), repr(anfang))
        self.assertTrue(sicherheit._ORTSWECHSEL.search("x\n\n  cd y"))
        self.assertTrue(gitschutz._ZIEL.search("x\n\n  cd y"))

    def test_karte_und_css(self):
        self.assertEqual(karte.markierung("[[karte:  Berlin | 11 ]]"), ("Berlin", 11))
        self.assertIsNone(karte.markierung("[[karte: ]]"))
        self.assertEqual(nemicss.URL.search("url( 'a.png' )").group(2), "a.png")

    def test_rahmen_ende_mit_leerzeichen(self):
        import atelier
        for t in ("</stand>", "</ stand>", "< / STAND>"):
            self.assertNotEqual(atelier._rein(t, 100), t)


if __name__ == "__main__":
    unittest.main()
