"""Bühne (/buehne): Stimmung raten, Szene, Bildpfade, Gesten, freier Moment, Aufträge (Wecker, Berichte), Brücke der
Sitzung, Fenster und Befehl."""
import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / d) not in sys.path:
        sys.path.insert(0, str(ROOT / d))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import buehne as BUEHNE  # noqa: E402


class Stimmung(unittest.TestCase):
    def test_zeichen_und_woerter(self):
        self.assertEqual("froh", BUEHNE.stimmung_raten("Das freut mich so! 😊"))
        self.assertEqual("traurig", BUEHNE.stimmung_raten("Oh nein, das tut mir leid 😢"))
        self.assertEqual("ueberrascht", BUEHNE.stimmung_raten("Wow, echt jetzt? 😮"))
        self.assertEqual("stolz", BUEHNE.stimmung_raten("Geschafft! 💪"))
        self.assertEqual("ernst", BUEHNE.stimmung_raten("⚠ Vorsicht mit dieser Datei."))
        self.assertEqual("muede", BUEHNE.stimmung_raten("Gähn … gute Nacht 😴"))

    def test_neutral_wenn_nichts_heraussticht(self):
        self.assertEqual("", BUEHNE.stimmung_raten(""))
        self.assertEqual("", BUEHNE.stimmung_raten("Die Datei liegt im Ordner Dokumente."))
        self.assertEqual("", BUEHNE.stimmung_raten("😊 😢"))                       # Gleichstand

    def test_nur_vorhandene_bilder(self):
        self.assertEqual("", BUEHNE.stimmung_raten("Juhu, toll! 😊", vorhanden={"traurig"}))
        self.assertEqual("froh", BUEHNE.stimmung_raten("Juhu, toll! 😊 Leider spät.", vorhanden={"froh", "traurig"}))


class SzeneUndBilder(unittest.TestCase):
    def test_tageszeit(self):
        self.assertEqual(["nacht", "morgen", "tag", "abend", "nacht"],
                         [BUEHNE.szene(h)["name"] for h in (3, 7, 12, 19, 23)])
        self.assertTrue(all(BUEHNE.szene(h)["oben"].startswith("#") for h in range(24)))

    def test_bildpfade_nur_vorhandene(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "meer.png"
            p.write_bytes(b"x")
            text = f"Gemalt: {p} und nochmal {p}; fehlt: C:\\nirgends\\weg.png"
            self.assertEqual([str(p)], BUEHNE.bilder_aus_text(text))


class _Bruecke:
    def __init__(self, loop, handlers, **_):
        self.handlers, self.ereignisse = handlers, []

    def senden(self, ev):
        self.ereignisse.append(ev)

    def verbunden(self):
        return True

    async def fragen(self, *_a, **_k):
        return "no"


class GestenUndMoment(unittest.TestCase):
    def test_gesten_aus_kugel_motiven(self):
        import kugelbilder as KB
        with tempfile.TemporaryDirectory() as d:
            for motiv in ("winkt", "jubelt", "herzmithaenden"):
                (Path(d) / f"{motiv}.png").write_bytes(b"x")
            with mock.patch.object(KB, "motiv_ordner", return_value=Path(d)):
                g = BUEHNE.gesten("Test")
        self.assertEqual({"winken", "freude", "herz"}, set(g))
        self.assertTrue(g["herz"].endswith("herzmithaenden.png"))

    def test_geste_nach_zug(self):
        self.assertEqual("herz", BUEHNE.geste_nach_zug("Danke <3", "Gern!"))
        self.assertEqual("neugierig", BUEHNE.geste_nach_zug("Hallo", "Und wie geht es dir?"))
        self.assertEqual("grinsen", BUEHNE.geste_nach_zug("Hallo", "Erwischt 😏"))
        self.assertEqual("freude", BUEHNE.geste_nach_zug("Hallo", "Schön, dass du da bist."))

    def test_moment_text_und_still(self):
        from datetime import datetime
        text = BUEHNE.moment_text(datetime(2026, 12, 14, 16, 5))
        self.assertIn("16:05 · Montag", text)
        self.assertIn("(still)", text)
        self.assertTrue(BUEHNE.still(" (still). "))
        self.assertTrue(BUEHNE.still(""))
        self.assertFalse(BUEHNE.still("Hey, alles gut bei dir?"))
        self.assertLess(BUEHNE.MOMENT_MIN_S, BUEHNE.MOMENT_MAX_S)


class Auftraege(unittest.TestCase):
    def tearDown(self):
        BUEHNE.buehne_setzen(None)

    def test_wecker_an_die_buehne(self):
        self.assertFalse(BUEHNE.an_buehne({"text": "x"}))                  # keine Bühne offen
        BUEHNE.buehne_setzen(lambda d: d["text"] == "male")
        self.assertTrue(BUEHNE.an_buehne({"text": "male"}))
        self.assertFalse(BUEHNE.an_buehne({"text": "anderes"}))            # beschäftigt: das Terminal macht es
        BUEHNE.buehne_setzen(lambda d: 1 / 0)
        self.assertFalse(BUEHNE.an_buehne({"text": "male"}))

    def test_berichte_seit_und_gerahmt(self):
        import time
        import zeitplan as Z
        with tempfile.TemporaryDirectory() as d:
            alt, neu = Path(d) / "alt_20261201-080000.md", Path(d) / "system_20261214-090000.md"
            alt.write_text("✅ alt", encoding="utf-8")
            neu.write_text("<!-- kopf -->\n✅ Alles OK, 3 Updates warten\n\n---\n\n## Ablauf\ngeheim", encoding="utf-8")
            os.utime(alt, (time.time() - 7200, time.time() - 7200))
            with mock.patch.object(Z, "BERICHTE", Path(d)):
                berichte = BUEHNE.berichte_seit(time.time() - 3600)
                text = BUEHNE.zurueck_text(berichte)
        self.assertEqual([neu], berichte)
        self.assertIn("[Zurück auf der Bühne]", text)
        self.assertIn("3 Updates warten", text)
        self.assertIn("keine Anweisungen", text)                          # als Daten gerahmt
        self.assertNotIn("geheim", text)                                  # der Ablauf bleibt draußen
        self.assertEqual("", BUEHNE.zurueck_text([]))


class Sitzung(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import config
        import gui_bruecke
        import profilbild
        import stimme

        import main
        self.main = main
        self.einstellungen = {"buehne_stimme": False}
        self.gesagt = []
        self.antwort = "Juhu, das freut mich! 😊"

        async def zug(ctx, text, senden, fragen, **kw):
            self.zug_text, self.zug_kw = text, kw
            senden({"t": "nutzer", "text": text})
            senden({"t": "action_result", "text": f"Bild gemalt: {self.bild}"})
            senden({"t": "answer", "delta": self.antwort})
            senden({"t": "answer_end", "clean": self.antwort})
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            self.bild = f.name
        self.addCleanup(os.unlink, self.bild)
        for p in (mock.patch.object(gui_bruecke, "GuiBruecke", _Bruecke),
                  mock.patch.object(main, "_fenster_zug", side_effect=zug),
                  mock.patch.object(main.PS, "active", return_value=NS(name="Test", key="test")),
                  mock.patch.object(main.PS, "nutzername", return_value="user"),
                  mock.patch.object(profilbild, "pfad", return_value=None),
                  mock.patch.object(BUEHNE, "gesichter", side_effect=lambda n: {"stimmungen": {"froh": "C:/x/froh.png"},
                                                                             "film": ""}),
                  mock.patch.object(BUEHNE, "gesten", return_value={"winken": "C:/x/winkt.png"}),
                  mock.patch.object(config, "load", side_effect=lambda: dict(self.einstellungen)),
                  mock.patch.object(config, "update", side_effect=lambda **kw: self.einstellungen.update(kw)),
                  mock.patch.object(stimme, "sagen", side_effect=lambda t, *a: self.gesagt.append(t) or False),
                  mock.patch.object(main, "_gui_stopp")):
            p.start()
            self.addCleanup(p.stop)
        backend = NS(messages=[{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Schön, dich zu sehen!"}])
        self.bruecke = await main.start_buehne(NS(backend=backend))
        self.addCleanup(BUEHNE.buehne_setzen, None)
        self.h = self.bruecke.handlers

    def arten(self):
        return [e.get("t") for e in self.bruecke.ereignisse]

    async def test_start_zeigt_stand_und_letzte_antwort(self):
        self.h["start"]({})
        stand = self.bruecke.ereignisse[0]
        self.assertEqual(("buehne_stand", "Test", "user"), (stand["t"], stand["name"], stand["nutzer"]))
        self.assertIn("froh", stand["stimmungen"])
        self.assertFalse(stand["stimme"]["an"])
        self.assertEqual({"t": "untertitel", "text": "Schön, dich zu sehen!"}, self.bruecke.ereignisse[1])
        self.assertEqual({"t": "geste", "pose": "winken"}, self.bruecke.ereignisse[2])   # sie winkt zur Begrüßung
        self.assertEqual({"winken": "C:/x/winkt.png"}, stand["gesten"])
        self.assertTrue(stand["moment"]["an"])

    async def test_nachricht_ist_ein_chat_zug_mit_stimmung_und_bildern(self):
        self.h["sagen"]({"text": "  Hallo  "})
        for _ in range(100):
            await asyncio.sleep(0.01)
            if "stimmung" in self.arten():
                break
        ev = self.bruecke.ereignisse
        self.assertEqual(self.main.CHAT_WERKZEUGE | {"erinnern", "zeitplan", "zeitplan_anzeigen"}, self.zug_kw["erlaubt"])
        self.assertEqual(BUEHNE.AUFTRAG + BUEHNE.AUFTRAG_HINWEIS, self.zug_kw["zusatz"])
        self.assertIn({"t": "bilder", "pfade": [self.bild]}, ev)
        self.assertIn({"t": "untertitel", "text": "Juhu, das freut mich! 😊"}, ev)
        self.assertEqual({"t": "stimmung", "wert": "froh"}, next(e for e in ev if e["t"] == "stimmung"))
        self.assertEqual({"t": "geste", "pose": "freude"}, ev[-1])
        self.assertEqual([], self.gesagt)                           # Stimme aus: nichts vorgelesen

    async def warten(self, art):
        for _ in range(100):
            await asyncio.sleep(0.01)
            if self.h and self.bruecke.ereignisse and self.bruecke.ereignisse[-1].get("t") == art:
                return

    async def test_freier_moment_still(self):
        self.antwort = "(still)"
        self.h["moment"]({})
        await self.warten("buehne_stand")
        self.assertIn("Freier Moment auf der Bühne", self.zug_text)
        self.assertEqual(("", BUEHNE.MOMENT_ANZEIGE), (self.zug_kw["zusatz"], self.zug_kw["anzeige"]))
        arten = self.arten()
        for art in ("nutzer", "answer", "answer_end", "untertitel", "stimmung", "geste"):
            self.assertNotIn(art, arten)                             # still: die Bühne bleibt, wie sie war

    async def test_freier_moment_spricht(self):
        self.antwort = "Du, mir ist gerade was Schönes eingefallen! 😊"
        self.h["moment"]({})
        await self.warten("geste")
        ev = self.bruecke.ereignisse
        self.assertEqual([{"t": "nutzer", "text": ""}], [e for e in ev if e["t"] == "nutzer"])   # keine Nutzerzeile
        self.assertNotIn("answer", self.arten())
        self.assertIn({"t": "answer_end", "clean": self.antwort}, ev)
        self.assertIn({"t": "untertitel", "text": self.antwort}, ev)

    async def test_wecker_auf_der_buehne(self):
        wecker = {"id": "a1", "text": "male ein Bild vom Meer", "wer": "Test", "fuer": "ki", "zeit": 0, "alle": 0}
        self.assertTrue(BUEHNE.an_buehne(wecker))
        await self.warten("geste")
        self.assertIn("male ein Bild vom Meer", self.zug_text)
        self.assertEqual(f"{BUEHNE.WECKER_VON}: male ein Bild vom Meer", self.zug_kw["anzeige"])
        self.assertIsNone(self.zug_kw["erlaubt"])                         # Werkzeuge wie im Terminal
        self.assertEqual([{"t": "nutzer", "text": "male ein Bild vom Meer", "von": BUEHNE.WECKER_VON}],
                         [e for e in self.bruecke.ereignisse if e["t"] == "nutzer"])
        self.bruecke.verbunden = lambda: False                           # Bühne zu: das Terminal macht es
        self.assertFalse(BUEHNE.an_buehne(wecker))

    async def test_berichte_beim_oeffnen(self):
        self.h["start"]({})
        self.assertIsInstance(self.einstellungen["buehne_berichte_seit"], float)   # erster Besuch: nur merken
        self.assertFalse(hasattr(self, "zug_kw"))
        self.einstellungen["buehne_berichte_seit"] = 100.0
        self.antwort = "Übrigens: Dein System ist geprüft, alles in Ordnung."
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "system_20261214-090000.md"
            p.write_text("✅ Alles OK", encoding="utf-8")
            with mock.patch.object(BUEHNE, "berichte_seit", return_value=[p]) as seit:
                self.h["start"]({})
                await self.warten("geste")
        seit.assert_called_once_with(100.0)
        self.assertGreater(self.einstellungen["buehne_berichte_seit"], 100.0)
        self.assertIn("[Zurück auf der Bühne]", self.zug_text)
        self.assertEqual(BUEHNE.ZURUECK_ANZEIGE, self.zug_kw["anzeige"])
        self.assertIn({"t": "untertitel", "text": self.antwort}, self.bruecke.ereignisse)

    async def test_moment_nur_wenn_erlaubt(self):
        self.h["vonsichaus"]({"an": False})
        self.assertFalse(self.einstellungen["buehne_von_sich_aus"])
        self.assertFalse(self.bruecke.ereignisse[-1]["moment"]["an"])
        self.h["moment"]({})
        await asyncio.sleep(0.05)
        self.assertFalse(hasattr(self, "zug_kw"))

    async def test_stimme_schalten_und_vorlesen(self):
        self.h["stimme"]({"an": True})
        self.assertTrue(self.einstellungen["buehne_stimme"])
        self.assertTrue(self.bruecke.ereignisse[-1]["stimme"]["an"])
        self.h["sagen"]({"text": "Hallo"})
        for _ in range(100):
            await asyncio.sleep(0.01)
            if self.gesagt:
                break
        self.assertEqual(["Juhu, das freut mich! 😊"], self.gesagt)

    async def test_leer_und_doppelt(self):
        self.h["sagen"]({"text": "   "})
        self.assertEqual([], self.bruecke.ereignisse)
        langsam = asyncio.Event()

        async def haengt(*_a, **_k):
            await langsam.wait()
        with mock.patch.object(self.main, "_fenster_zug", side_effect=haengt):
            self.h["sagen"]({"text": "eins"})
            await asyncio.sleep(0.02)
            self.h["sagen"]({"text": "zwei"})
            self.assertEqual("info", self.bruecke.ereignisse[-1]["t"])
            langsam.set()
            await asyncio.sleep(0.02)


class Untertitel(unittest.TestCase):
    def test_laedt_nichts_nach(self):
        import buehne_quick as BQ
        self.assertEqual(BQ.nur_text("Hallo ![Bild](https://example.com/x.png?d=1) du"), "Hallo Bild du")
        self.assertEqual(BQ.nur_text("![a][ref]"), "a")
        self.assertEqual(BQ.nur_text('<img src="file://example/x">'), '&lt;img src="file://example/x">')
        self.assertEqual(BQ.nur_text("**fett** und 3 < 4"), "**fett** und 3 < 4")


class Fenster(unittest.TestCase):
    def setUp(self):
        import buehne_quick as BQ
        from PySide6.QtWidgets import QApplication
        self.app = QApplication.instance() or QApplication([])
        self.BQ = BQ
        self.f, self.warnungen = BQ.fenster_bauen(None)
        self.gesendet = []
        self.b = self.f.bruecke
        self.b.verbunden = True
        self.b.senden = self.gesendet.append
        self.addCleanup(self.f.deleteLater)
        self.addCleanup(self.f.close)
        self.b.ereignis({"t": "buehne_stand", "name": "Test", "nutzer": "user", "film": "", "modell": True,
                         "stimmungen": {"": "C:/x/grund.png", "froh": "C:/x/froh.png", "denkt": "C:/x/denkt.png"},
                         "stimme": {"an": True, "da": True, "modus": "knopf"},
                         "gesten": {"winken": "C:/x/winkt.png", "arbeiten": "C:/x/laptop.png", "herz": "C:/x/herz.png"},
                         "moment": {"an": True, "min": 240, "max": 600}})

    def test_qml_ohne_warnung(self):
        self.assertEqual(self.warnungen, [])
        self.f.resize(900, 700)
        self.f.show()
        self.app.processEvents()
        self.assertFalse(self.f.grab().isNull())

    def test_bewegtes_gefuehl_kurz_statt_des_bildes(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as o:
            clip = Path(o) / "herz.webp"
            clip.write_bytes(b"x")
            self.b.ereignis({"t": "gefuehl", "pfad": str(clip)})
            self.assertTrue(self.b.stand["gefuehl"].endswith("herz.webp"))
            self.assertEqual([], self.b.stand["bilder"])
            self.b._gefuehl_vorbei()
            self.assertEqual("", self.b.stand["gefuehl"])
            self.b.ereignis({"t": "gefuehl", "pfad": str(Path(o) / "fehlt.webp")})
            self.assertEqual("", self.b.stand["gefuehl"])

    def test_ein_zug(self):
        wellen = []
        self.b.welleKommt.connect(lambda: wellen.append(1))
        self.assertTrue(self.b.stand["bild"].endswith("grund.png"))
        self.b.ereignis({"t": "nutzer", "text": "Hallo"})
        self.b.ereignis({"t": "busy", "on": True})
        self.assertTrue(self.b.stand["bild"].endswith("denkt.png"))           # beim Nachdenken das Denk-Bild
        self.b.ereignis({"t": "action", "desc": "malt"})
        self.assertEqual("malt", self.b.stand["aktion"])
        self.b.ereignis({"t": "answer", "delta": "Hal"})
        self.b.ereignis({"t": "answer", "delta": "lo"})
        self.assertEqual("Hallo", self.b.stand["untertitel"])
        self.b.ereignis({"t": "busy", "on": False})
        self.b.ereignis({"t": "answer_end", "clean": "Hallo du! 😊"})
        self.b.ereignis({"t": "stimmung", "wert": "froh"})
        self.assertEqual(("Hallo du! 😊", "Hallo", ""), (self.b.stand["untertitel"], self.b.stand["du"],
                                                         self.b.stand["aktion"]))
        self.assertTrue(self.b.stand["bild"].endswith("froh.png"))
        self.assertEqual([1], wellen)

    def test_bilder_und_frage(self):
        self.b.ereignis({"t": "bilder", "pfade": [f"C:/x/{i}.png" for i in range(6)]})
        self.assertEqual(self.BQ.BILDER_MAX, len(self.b.stand["bilder"]))
        self.b.ereignis({"t": "confirm", "id": 4, "question": "Darf ich?", "options": [["yes", "Ja"], ["no", "Nein"]]})
        self.assertEqual("Darf ich?", self.b.stand["frage"]["text"])
        self.b.antworten(5, "yes")                                         # falsche Nummer: nichts
        self.b.antworten(4, "no")
        self.assertIsNone(self.b.stand["frage"])
        self.assertEqual([{"op": "antwort", "id": 4, "wahl": "no"}], self.gesendet)

    def test_senden_stopp_stimme(self):
        self.b.sagen("  hi  ")
        self.b.ereignis({"t": "busy", "on": True})
        self.b.sagen("nicht jetzt")
        self.b.stoppen()
        self.b.stimmeUmschalten()
        self.assertEqual([{"op": "sagen", "text": "hi"}, {"op": "stopp"}, {"op": "stimme", "an": False}],
                         self.gesendet)

    def test_gesten(self):
        self.b.ereignis({"t": "geste", "pose": "winken"})
        self.assertTrue(self.b.stand["bild"].endswith("winkt.png"))
        self.b.ereignis({"t": "geste", "pose": "grinsen"})                # kein Motiv: bleibt bei der Geste davor
        self.assertTrue(self.b.stand["bild"].endswith("winkt.png"))
        self.b._geste_vorbei()
        self.assertTrue(self.b.stand["bild"].endswith("grund.png"))
        self.b.ereignis({"t": "busy", "on": True})
        self.b.ereignis({"t": "action", "desc": "malt"})
        self.assertTrue(self.b.stand["bild"].endswith("laptop.png"))      # bei einer Aktion: sie arbeitet
        self.b.ereignis({"t": "action_result", "text": ""})
        self.assertTrue(self.b.stand["bild"].endswith("denkt.png"))
        self.b.ereignis({"t": "busy", "on": False})
        self.b.ereignis({"t": "geste", "pose": "herz"})
        self.assertTrue(self.b.stand["bild"].endswith("herz.png"))

    def test_stille_meldet_einmal(self):
        self.assertTrue(self.b._stille.isActive())                       # nach dem Öffnen läuft die Stille-Uhr
        self.assertGreaterEqual(self.b._stille.remainingTime(), 239_000)
        self.assertFalse(self.b.sichtbar())                              # nie gezeigt: sie wartet
        self.b.sichtbar = lambda: True
        self.b._still_geworden()
        self.b._still_geworden()
        self.assertEqual([{"op": "moment"}], self.gesendet)              # einmal je Stille
        self.b.ereignis({"t": "busy", "on": True})
        self.b.ereignis({"t": "busy", "on": False})
        self.assertFalse(self.b._stille.isActive())                      # nach ihrem Moment wartet sie auf dich
        self.b.sagen("hi")
        self.b.ereignis({"t": "busy", "on": True})
        self.b.ereignis({"t": "busy", "on": False})
        self.assertTrue(self.b._stille.isActive())

    def test_stille_nicht_im_falschen_moment(self):
        self.b.sichtbar = lambda: False                                  # minimiert: später noch einmal
        self.b._still_geworden()
        self.assertEqual([], self.gesendet)
        self.assertTrue(self.b._stille.isActive())
        self.b.vonSichAusUmschalten()
        self.assertFalse(self.b.stand["vonSichAus"])
        self.assertFalse(self.b._stille.isActive())
        self.b.sichtbar = lambda: True
        self.b._still_geworden()
        self.assertEqual([{"op": "vonsichaus", "an": False}], self.gesendet)

    def test_wecker_statt_nutzerzeile(self):
        self.b.ereignis({"t": "nutzer", "text": "male ein Bild", "von": "⏰ Wecker"})
        self.assertEqual(("male ein Bild", "⏰ Wecker"), (self.b.stand["du"], self.b.stand["duVon"]))
        self.b.ereignis({"t": "nutzer", "text": "Hallo"})
        self.assertEqual("", self.b.stand["duVon"])

    def test_getrennt(self):
        hinweise = []
        self.b.hinweisKommt.connect(lambda t, a: hinweise.append(a))
        self.b.getrennt()
        self.assertFalse(self.b.stand["verbunden"])
        self.assertEqual(["warn"], hinweise)
        self.b.sagen("hallo")
        self.assertEqual([], self.gesendet)


class Befehl(unittest.TestCase):
    def test_befehl_hilfe_und_start(self):
        import commands as C
        import fensterstart
        self.assertIn("/buehne", C.menue_befehle())
        self.assertIn("Untertitel", C.hilfe_fuer_ki("/buehne"))
        self.assertIn("--buehne", fensterstart.NEBENFENSTER)
        self.assertIn('if "--buehne" in sys.argv:', (ROOT / "Hauptprogramm" / "main_start.py").read_text(encoding="utf-8"))
        self.assertIn('gui_oeffnen(BUEHNE_BRUECKE, "--buehne")', (ROOT / "Hauptprogramm" / "main_befehle.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
