"""Controllcenter an der Sitzung: Rückfragen eines Befehls erscheinen im Fenster, die Ausgabe steht an der Karte,
ein Befehl ohne Zusatz öffnet kein Terminal-Menü, ein Bereich liefert alle Karten mit Stand.

python -m unittest tests.test_control_sitzung
"""
import asyncio
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import confirm  # noqa: E402
import ui  # noqa: E402


class _Bruecke:
    def __init__(self, loop, handlers, bei_wechsel=None, **_):
        self.handlers, self.ereignisse, self.bei_wechsel = handlers, [], bei_wechsel

    def senden(self, ev):
        self.ereignisse.append(ev)


class Mitschrift(unittest.TestCase):
    def test_sammelt_klartext_und_druckt_weiter(self):
        with ui.mitschrift() as liste:
            ui.info("Hallo [b]Welt[/b]")
            ui.console.print("[ok]fertig[/ok]")
        ui.info("danach nicht mehr")
        self.assertEqual(["ℹ Hallo [b]Welt[/b]", "fertig"], liste)

    def test_ohne_block_nichts(self):
        ui.mitschreiben("x")                                                        # kein Fehler, nichts gesammelt


class Umleitung(unittest.IsolatedAsyncioTestCase):
    async def test_ask_und_ask_text_gehen_ans_fenster(self):
        fragen = []

        async def fenster(art, frage, optionen, passwort):
            fragen.append((art, frage, passwort))
            return "b" if art == "wahl" else "geheim"
        marke = confirm.UMLEITUNG.set(fenster)
        try:
            self.assertEqual("b", await confirm.ask("Welche?", [("a", "A"), ("b", "B")]))
            self.assertEqual("geheim", await confirm.ask_text("Schlüssel?", password=True))
        finally:
            confirm.UMLEITUNG.reset(marke)
        self.assertEqual([("wahl", "Welche?", False), ("text", "Schlüssel?", True)], fragen)

    async def test_unbekannte_antwort_ist_die_sichere_wahl(self):
        async def fenster(*_a):
            return None
        marke = confirm.UMLEITUNG.set(fenster)
        try:
            self.assertEqual("nein", await confirm.ask("?", [("ja", "Ja"), ("nein", "Nein")]))
        finally:
            confirm.UMLEITUNG.reset(marke)


class Sitzung(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import gui_bruecke

        import main
        self.main = main
        self.zeilen = []

        async def handle_line(ctx, zeile):
            self.zeilen.append((zeile, main.OHNE_MENUE.get()))
            if zeile.startswith("/frag"):
                wahl = await main.ask_confirm("Wirklich?", [("ja", "Ja"), ("nein", "Nein")])
                ui.success(f"gewählt: {wahl}")
            else:
                ui.info("Stand: alles gut")
        for p in (mock.patch.object(gui_bruecke, "GuiBruecke", _Bruecke),
                  mock.patch.object(main, "handle_line", side_effect=handle_line),
                  mock.patch.dict(__import__("commands").COMMANDS, {"/frag": None, "/stand": None})):
            p.start()
            self.addCleanup(p.stop)
        self.bruecke = await main.start_control(NS(backend=None, model=""))

    async def warten(self, art, anzahl=1):
        for _ in range(400):
            treffer = [e for e in self.bruecke.ereignisse if e["t"] == art]
            if len(treffer) >= anzahl:
                return treffer[-1]
            await asyncio.sleep(0.01)
        self.fail(f"kein {art}: {self.bruecke.ereignisse}")

    async def test_ohne_menue_und_ausgabe_an_der_karte(self):
        self.bruecke.handlers["ausfuehren"]({"befehl": "/stand", "zusatz": ""})
        ev = await self.warten("ausgefuehrt")
        self.assertEqual([("/stand", True)], self.zeilen)                         # kein Terminal-Menü davor
        self.assertTrue(ev["ok"])
        self.assertEqual("/stand", ev["befehl"])
        self.assertIn("Stand: alles gut", ev["ausgabe"])
        self.assertNotIn("Controllcenter:", ev["ausgabe"])
        self.assertFalse(self.main.OHNE_MENUE.get())                               # gilt nur im Befehl

    async def test_startseite_und_besuche(self):
        import stats
        with mock.patch.object(stats, "page_counts", return_value={"krea": 9.0}), \
                mock.patch.object(stats, "record_page") as gezaehlt:
            self.bruecke.handlers["lage"]({})
            ev = await self.warten("startseite")
            self.assertEqual("krea", ev["kacheln"][0]["id"])
            self.assertIn("Kein Modell gewählt", [f["text"] for f in ev["fakten"]])
            self.assertIn("Modell", [p["bereich"] for p in ev["lage"]["punkte"]])
            self.bruecke.handlers["startwerte"]({})                     # nur Werte: ohne Prüfung und Neuordnung
            ev = await self.warten("startseite", 2)
            self.assertNotIn("lage", ev)
            self.assertIn("gesundheit", ev["werte"])
            for kennung in ("start", "suche", "", "x" * 99, "krea"):
                self.bruecke.handlers["besucht"]({"id": kennung})
        gezaehlt.assert_called_once_with("krea")

    async def test_wissensnetz(self):
        import tempfile
        import wissensnetz as W
        with tempfile.TemporaryDirectory() as d, mock.patch.object(W, "DATEI", Path(d) / "w.json"):
            self.bruecke.handlers["netz_speichern"]({"titel": "Licht", "text": "Weiches Licht hilft", "art": "bild"})
            ev = await self.warten("netz")
            self.assertEqual(("nutzer", "✓ Gespeichert"), (ev["notizen"][0]["von"], ev["meldung"]))
            self.bruecke.handlers["netz_speichern"]({"titel": "", "text": "x"})
            self.assertIn("Titel", (await self.warten("netz_meldung"))["text"])
            self.bruecke.handlers["netz_loeschen"]({"nr": ev["nr"]})
            ev = await self.warten("netz", 2)
            self.assertEqual(([], True), (ev["notizen"], ev["zurueck"]))
            self.bruecke.handlers["netz_zurueck"]({})
            ev = await self.warten("netz", 3)
            self.assertEqual((1, False), (len(ev["notizen"]), ev["zurueck"]))

    async def test_rueckfrage_im_fenster(self):
        self.bruecke.handlers["ausfuehren"]({"befehl": "/frag", "zusatz": "x"})
        frage = await self.warten("frage_fenster")
        self.assertEqual(("wahl", "Wirklich?", [["ja", "Ja"], ["nein", "Nein"]]),
                         (frage["wie"], frage["frage"], frage["optionen"]))
        self.bruecke.handlers["frage_antwort"]({"nr": frage["nr"], "wert": "ja"})
        ev = await self.warten("ausgefuehrt")
        self.assertIn("gewählt: ja", ev["ausgabe"])

    async def test_fenster_zu_beendet_die_rueckfrage_sicher(self):
        self.bruecke.handlers["ausfuehren"]({"befehl": "/frag", "zusatz": "x"})
        await self.warten("frage_fenster")
        with mock.patch.object(self.main, "fenster_gezaehlt", lambda _n: None, create=True):
            self.bruecke.bei_wechsel(0)                                             # kein Fenster mehr verbunden
        ev = await self.warten("ausgefuehrt")
        self.assertIn("gewählt: nein", ev["ausgabe"])                              # die sichere Wahl

    async def test_bereich_liefert_karten_mit_stand(self):
        self.bruecke.handlers["bereich"]({"id": "thema:Test", "befehle": ["/theme", "/gibtsnicht", "/aussehen"]})
        ev = await self.warten("bereich")
        self.assertEqual("thema:Test", ev["id"])
        namen = [e["name"] for e in ev["eintraege"]]
        self.assertEqual(["/theme", "/aussehen"], namen)
        aussehen = ev["eintraege"][1]
        self.assertTrue(any(a.get("ziel") == "/theme" for a in aussehen["auswahl"]))   # Verweis statt Menü


if __name__ == "__main__":
    unittest.main()
