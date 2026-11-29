"""Sammelbefehle: ein Befehl je Thema, „/sammel stichwort …“ führt den Befehl dahinter aus, ohne Zusatz erst das Menü
des Sammelbefehls, dann das des Ziels. Die alten Namen bleiben tippbar, stehen aber nicht mehr im Menü."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import commands as C  # noqa: E402


class Weiterleiten(unittest.TestCase):
    def test_stichwort_fuehrt_zum_befehl(self):
        for (cmd, arg), soll in ((("/system", "debug an"), ("/debug", "an")),
                                 (("/system", "pc"), ("/systemcheck", "")),
                                 (("/aussehen", "farben matrix"), ("/theme", "matrix")),
                                 (("/freigaben", "Schlüssel 10"), ("/schluessel", "10")),     # Umlaut egal
                                 (("/denken", "autostark an"), ("/auto", "an")),
                                 (("/bild", "modell krea2"), ("/bildmodel", "krea2")),
                                 (("/gedaechtnis", "einlesen"), ("/einlesen", "")),
                                 (("/lernen", "reflektieren auto an"), ("/reflektieren", "auto an")),
                                 (("/gui", "browser"), ("/webui", "")),
                                 (("/einrichten", "venv"), ("/venv", "")),
                                 (("/ordner", "ml"), ("/ml", ""))):
            self.assertEqual(soll, C.weiterleiten(cmd, arg), (cmd, arg))

    def test_eigene_zusaetze_bleiben(self):
        for cmd, arg in (("/bild", "a fox in the snow"), ("/denken", "auto"), ("/lernen", "staerke 1"),
                         ("/gedaechtnis", "archiv"), ("/einrichten", "modelle"), ("/theme", "matrix"),
                         ("/system", ""), (None, "hallo")):
            self.assertEqual((cmd, arg), C.weiterleiten(cmd, arg))


class Register(unittest.TestCase):
    def sichtbar(self):
        return [n for _, _, namen in C.THEMEN for n in namen]

    def test_aufgeraeumt(self):
        sichtbar = self.sichtbar()
        self.assertLessEqual(len(sichtbar), 55)
        self.assertEqual(len(sichtbar), len(set(sichtbar)))
        for sammel, ziele in C.SAMMEL.items():
            self.assertIn(sammel, sichtbar, sammel)
            for wort, ziel in ziele.items():
                self.assertEqual(C._fold(wort), wort, wort)                  # Stichwörter in Vergleichsform
                self.assertIn(ziel, C.COMMANDS, ziel)                          # tippbar wie bisher
                self.assertIn(ziel, C.VERSTECKT, ziel)
                self.assertNotIn(ziel, sichtbar, ziel)
        rest = [c.name for z, t, cs in C.nach_themen() if t == C.REST_THEMA for c in cs]
        self.assertEqual(set(rest), set(dict(((t, n) for _, t, n in C.THEMEN))[C.REST_THEMA]))   # nichts verirrt

    def test_menues(self):
        for sammel in C.SAMMEL_OHNE_EIGENES:                                   # nur Menü: jeder Punkt ein Stichwort
            punkte = [z for z, _, _ in C.UNTERMENUES[sammel]]
            self.assertTrue(punkte and set(punkte) <= set(C.SAMMEL[sammel]), sammel)
        for sammel, wort in (("/gedaechtnis", "einlesen"), ("/gedaechtnis", "embeddings"), ("/ordner", "ml"),
                             ("/bild", "modell"), ("/lernen", "reflektieren"), ("/lernen", "uebung")):
            self.assertIn(wort, [z for z, _, _ in C.UNTERMENUES[sammel]], (sammel, wort))
        for direkt in ("/gui", "/einrichten", "/control"):                    # laufen beim Start/aus Knöpfen direkt
            self.assertNotIn(direkt, C.UNTERMENUES, direkt)
        self.assertIn("/freigaben", C.MENUE_GESPERRT)                          # Freigaben bleiben beim Nutzer
        self.assertNotIn("/freigaben", C.menue_befehle())

    def test_controllcenter_findet_die_alten(self):
        import kontrollzentrum as KZ
        unter = [k["befehl"] for a in KZ.baum() for k in a.get("kinder", []) if k["titel"].startswith("   ↳")]
        for ziel in ("/theme", "/staerke", "/reflektieren", "/whitelist", "/version"):
            self.assertIn(ziel, unter, ziel)
        self.assertIn("  - /theme – ", KZ.befehle_uebersicht())
        self.assertIn("/reflektieren", KZ.suchen("reflecktieren"))


class Durchlauf(unittest.IsolatedAsyncioTestCase):
    """handle_line: erst das Menü des Sammelbefehls, dann das des Ziels; danach läuft der Befehl dahinter."""

    async def asyncSetUp(self):
        import main
        self.main = main
        self.ausgefuehrt: list[tuple[str, str]] = []
        self.menues: list[str] = []
        self.wahlen: list[str | None] = []

        async def untermenue(ctx, cmd):
            self.menues.append(cmd)
            return self.wahlen.pop(0) if self.wahlen else ""

        async def ausfuehren(ctx, cmd, arg, text):
            self.ausgefuehrt.append((cmd, arg))

        for p in (mock.patch.object(main, "_untermenue", untermenue),
                  mock.patch.object(main, "_befehl_ausfuehren", ausfuehren),
                  mock.patch.object(main, "_ablauf_merken", lambda *a: []),
                  mock.patch.object(main, "lernen_unterbrechen", lambda: None),
                  mock.patch.object(C, "im_terminal", lambda name: True)):
            p.start()
            self.addCleanup(p.stop)
        self.ctx = NS(backend=None, current_chat="", model="")

    async def test_zwei_menues(self):
        self.wahlen = ["farben", "matrix"]
        await self.main.handle_line(self.ctx, "/aussehen")
        self.assertEqual(["/aussehen", "/theme"], self.menues)
        self.assertEqual([("/theme", "matrix")], self.ausgefuehrt)

    async def test_eigener_punkt_des_sammelbefehls(self):
        self.wahlen = ["archiv"]
        await self.main.handle_line(self.ctx, "/gedaechtnis")
        self.assertEqual([("/gedaechtnis", "archiv")], self.ausgefuehrt)

    async def test_getippt_mit_stichwort(self):
        await self.main.handle_line(self.ctx, "/system debug an")
        self.assertEqual([], self.menues)
        self.assertEqual([("/debug", "an")], self.ausgefuehrt)

    async def test_abbrechen_und_unbekannt(self):
        self.wahlen = [None]
        await self.main.handle_line(self.ctx, "/freigaben")
        await self.main.handle_line(self.ctx, "/system quatsch")
        self.assertEqual([], self.ausgefuehrt)

    async def test_alte_namen_gehen_weiter(self):
        await self.main.handle_line(self.ctx, "/theme matrix")
        await self.main.handle_line(self.ctx, "/staerke stark")
        self.assertEqual([("/theme", "matrix"), ("/staerke", "stark")], self.ausgefuehrt)


if __name__ == "__main__":
    unittest.main()
