"""Freie LoRAs: Bilderserie je Bereich, Übergabe an den Reiter LoRA, Testwoche und Paket zum Hochladen.

python -m unittest tests.test_loraserie
"""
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
import lorabild                                           # noqa: E402
import lorapaket                                          # noqa: E402
import loraserie as LS                                    # noqa: E402
import lorazertifikat as Z                                # noqa: E402

TAG = 86400


def tearDownModule():
    qt_testhilfe.aufraeumen()


PLAN = ('Hier: {"motiv": "close-up of a hand wearing silver rings.", "gesicht": false, '
        '"varianten": ["from above, daylight", "from the side", "from the side", 7, ""]}')


class Serie(unittest.TestCase):
    def test_plan_der_ki(self):
        p = LS.plan_lesen(PLAN)
        self.assertEqual({"motiv": "close-up of a hand wearing silver rings", "gesicht": False,
                          "varianten": ["from above, daylight", "from the side"]}, p)
        for kaputt in ("nein", "{kaputt", '{"motiv": ""}', "[1]", ""):
            self.assertIsNone(LS.plan_lesen(kaputt))
        b = LS.prompts(p, 5)
        self.assertEqual(5, len(b))
        self.assertTrue(all("silver rings" in x and "adult" in x and "person" not in x for x in b))
        self.assertIn("from the side", b[1])
        self.assertIn("adult person", LS.prompts({**p, "gesicht": True}, 1)[0])

    def test_ohne_ki_gilt_der_text(self):
        p = LS.ohne_ki(" ein  Ring ", "Silber.")
        self.assertEqual("ein Ring, Silber", p["motiv"])
        self.assertEqual(1, len(set(LS.prompts(p, 4))))

    def test_frage_nennt_nur_den_wunsch(self):
        self.assertEqual("Was die LoRA lernen soll: ein Ring\nAussehen: offen\nAnzahl Varianten: 25", LS.frage("ein Ring", "", 25))

    def test_ordner_und_angaben(self):
        with tempfile.TemporaryDirectory() as t, mock.patch("profilordner.ordner", return_value=Path(t)):
            plan = LS.plan_lesen(PLAN)
            a, b = LS.anlegen("Ring/Hand", plan), LS.anlegen("Ring/Hand", {**plan, "motiv": "anders gesagt"})
            c = LS.anlegen("Kopf", {**plan, "gesicht": True})
            self.assertNotEqual(a, b)
            self.assertTrue(LS.ist_serie(a / "1.png"))
            self.assertEqual({"bereich": "Ring/Hand", "rahmen": plan["motiv"], "gesicht": False},
                             LS.angaben([a / "1.png", b / "2.png"]))           # zweiter Durchgang desselben Wunschs
            self.assertIsNone(LS.angaben([a / "1.png", c / "1.png"]))          # gemischt
            self.assertIsNone(LS.angaben([Path(t) / "x.png"]))
            import atelier
            self.assertEqual("serie", atelier.bild_art(a / "1.png", ()))


class Sitzung(unittest.TestCase):
    """start_serie: planen, malen, ablegen, anhalten."""

    def lauf(self, antwort, malen=None, stopp_nach=None):
        import asyncio

        import atelier as AT
        import imagegen
        import main
        gesendet, gemalt = [], []

        class Gemeinsam:
            def bereich(self, name, handlers):
                self.name, self.handlers = name, handlers
                return mock.Mock(senden=gesendet.append)

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            def paint(prompt, on_status=None, **kw):
                if malen:
                    malen()
                gemalt.append((prompt, kw))
                p = Path(t) / f"bild_{len(gemalt)}.png"
                p.write_bytes(b"x")
                if stopp_nach == len(gemalt):
                    g.handlers["stopp"]()
                return str(p)

            async def ablauf():
                backend = None if antwort is None else mock.Mock(ask_once=mock.AsyncMock(return_value=antwort))
                main.start_serie(g, mock.Mock(backend=backend))
                fut = g.handlers["malen"]({"was": "Ring", "aussehen": "", "anzahl": 4, "modell": "m", "format": "2:3"})
                await asyncio.wrap_future(fut)
                self.dateien = sorted(p.name for p in Path(t).rglob("*.png"))
            g = Gemeinsam()
            einst = {"modell": "m", "detail": True, "gesicht": False, "figur": True}
            with mock.patch("profilordner.ordner", return_value=Path(t)), mock.patch.object(imagegen, "atelier", side_effect=paint), \
                    mock.patch.object(AT, "standard", return_value=einst), \
                    mock.patch.object(AT, "einst_pruefen", side_effect=lambda e, w=None: dict(e)), \
                    mock.patch.object(AT, "malen_args", side_effect=lambda e: {"size": (e["breite"], e["hoehe"]), "detail": e["detail"],
                                                                              "figur": e["figur"], "seed": e["seed"]}):
                asyncio.run(ablauf())
        self.assertEqual("serie", g.name)
        return gesendet, gemalt

    def test_malt_nach_plan_ohne_figur(self):
        gesendet, gemalt = self.lauf(PLAN)
        self.assertEqual((4, 4), (len(gemalt), len({k["seed"] for _p, k in gemalt})))
        self.assertTrue(all(k["size"] == (832, 1216) and not k["figur"] and not k["detail"] for _p, k in gemalt))
        self.assertEqual(4, sum(e["t"] == "bild" for e in gesendet))
        self.assertTrue(gesendet[-1]["ok"])
        self.assertEqual("001_bild_1.png", self.dateien[0])

    def test_stopp_und_fehler(self):
        gesendet, gemalt = self.lauf(PLAN, stopp_nach=2)
        self.assertEqual(2, len(gemalt))
        self.assertIn("Angehalten – 2 Bilder", gesendet[-1]["text"])

        def kaputt():
            raise RuntimeError("Speicher voll")
        gesendet, _ = self.lauf(None, malen=kaputt)
        self.assertEqual((False, True), (gesendet[-1]["ok"], "Speicher voll" in gesendet[-1]["text"]))


class _Bibliothek(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.t = Path(t.name)
        p = mock.patch.object(lorabild, "wurzel", return_value=self.t / "LoRA")
        p.start()
        self.addCleanup(p.stop)
        self.f = lorabild.ordner("ringe", anlegen=True) / "ringe.safetensors"
        import torch
        from safetensors.torch import save_file
        save_file({"blocks.0.attn.wq.lora_A": torch.zeros(2, 4), "blocks.0.attn.wq.lora_B": torch.zeros(4, 2)}, str(self.f),
                  metadata={"modell": "krea2_test", "rang": "2", "schritt": "10"})


class Bereich(_Bibliothek):
    def test_ausloeser_nennt_den_bereich(self):
        self.assertEqual("A photo of ringe, an adult.", lorabild.ausloeser("ringe"))
        lorabild.bereich_setzen("ringe", {"bereich": "Hände", "rahmen": "close-up of the hands", "gesicht": False})
        self.assertEqual("A photo of ringe, close-up of the hands, an adult.", lorabild.ausloeser("ringe"))
        self.assertNotIn("portrait", lorabild.probe_szene("ringe"))
        lorabild.bereich_setzen("ringe", None)
        self.assertIsNone(lorabild.bereich("ringe"))


class Testwoche(_Bibliothek):
    def test_ablauf_bis_bestanden(self):
        self.assertEqual("ohne", Z.stand("ringe")["phase"])
        Z.beginnen("ringe", jetzt=0)
        self.assertEqual(("test", 7), tuple(Z.stand("ringe", 1)[k] for k in ("phase", "rest_tage")))
        kopie = self.t / "krea2lora" / "anders.safetensors"
        kopie.parent.mkdir()
        kopie.write_bytes(self.f.read_bytes())                         # dieselbe Datei in der LoRA-Auswahl zählt mit
        for i in range(9):
            Z.gemalt([kopie if i % 2 else self.f], f"C:/b/{i}.png")
        Z.gemalt([self.t / "fremd.safetensors"], "C:/b/fremd.png")
        Z.fehler([self.f], "Speicher voll")
        Z.urteil("C:/b/0.png", "gut")
        Z.urteil("C:/b/1.png", "schlecht")
        Z.urteil("C:/b/unbekannt.png", "gut")
        s = Z.stand("ringe", 8 * TAG)
        self.assertEqual(("test", 9, 1, 1, 1), tuple(s[k] for k in ("phase", "bilder", "gut", "schlecht", "fehler")))
        self.assertIn("noch 1 Bild nötig", s["text"])
        Z.gemalt([self.f], "C:/b/9.png")
        with self.assertRaises(ValueError):
            Z.abschliessen("ringe", True, jetzt=3 * TAG)               # zu früh
        self.assertEqual("bereit", Z.stand("ringe", 8 * TAG)["phase"])
        s = Z.abschliessen("ringe", True, " gut ", "KI", "Solide.", jetzt=8 * TAG)
        self.assertEqual(("geprueft", "gut", "KI"), (s["phase"], s["notiz"], s["ki"]["name"]))
        Z.gemalt([self.f], "C:/b/10.png")                              # abgeschlossen: zählt nicht mehr
        self.assertEqual(10, Z.stand("ringe")["bilder"])
        self.f.write_bytes(self.f.read_bytes() + b"x")
        os.utime(self.f, ns=(1, 1))
        self.assertEqual("ungueltig", Z.stand("ringe")["phase"])

    def test_durchfallen_jederzeit(self):
        Z.beginnen("ringe", jetzt=0)
        self.assertEqual("durchgefallen", Z.abschliessen("ringe", False, "unscharf", jetzt=TAG)["phase"])
        with self.assertRaises(ValueError):
            Z.abschliessen("ringe", True)


class Paket(_Bibliothek):
    def test_pflichten_der_lizenz(self):
        d = lorapaket.packen("ringe")
        self.assertTrue((d / "Krea_2_Ringe.safetensors").is_file())
        self.assertEqual((ROOT / "tools" / "krea2_LICENSE.pdf").read_bytes(), (d / "LICENSE.pdf").read_bytes())
        notiz = (d / "NOTICE.txt").read_text(encoding="utf-8")
        self.assertIn("Krea 2 is licensed under the Krea 2 Community License Agreement. For more information, visit "
                      "https://krea.ai/krea-2-licensing.", notiz)
        self.assertIn("modified", notiz)
        text = (d / "README.md").read_text(encoding="utf-8")
        for teil in ("# Krea 2 Ringe", "krea2_test", lorabild.sha256(self.f), "not an official Krea", "Not finished yet"):
            self.assertIn(teil, text)
        self.assertEqual(d, lorapaket.packen("ringe"))                 # noch einmal: aktualisiert

    def test_nennt_das_modell_jedes_bildes(self):
        from PIL import Image, PngImagePlugin

        def bild(p: Path, modell: str, lora: str = "") -> None:
            m = PngImagePlugin.PngInfo()
            m.add_text("model", modell)
            m.add_text("prompt", "a hand")
            m.add_text("params", f"steps=8, cfg=1, size=8x8, seed=7, sampler=euler{lora}")
            p.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (8, 8)).save(p, pnginfo=m)
        o = lorabild.ordner("ringe")
        for i, m in enumerate(("mix_a", "mix_a", "mix_b")):
            bild(o / "daten" / f"{i}.png", m)
        bild(o / "proben" / "staerke_080.png", "krea2_test", ", lora=ringe:0.8")
        d = lorapaket.packen("ringe")
        text = (d / "README.md").read_text(encoding="utf-8")
        for teil in ("Training images: 3", "- 2 generated with `mix_a`", "- 1 generated with `mix_b`", "**example_1.png**",
                     "- Model: `krea2_test`", "- LoRA and strength: ringe:0.8", "- Seed: 7", "- Prompt: a hand"):
            self.assertIn(teil, text)

    def test_ohne_lizenz_kein_paket(self):
        with mock.patch.object(lorapaket, "_lizenz_pfad", return_value=self.t / "fehlt.pdf"), self.assertRaises(RuntimeError):
            lorapaket.packen("ringe")


class Fenster(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])       # ohne sie bricht Qt den Prozess ab

    def test_galerie_uebergibt_an_lora(self):
        import galerie_quick
        import lora_quick
        g = galerie_quick.Bruecke(mock.Mock())
        g.ereignis({"t": "liste", "karten": [{"pfad": f"C:/b/{i}.png", "original": f"C:/b/{i}.png", "art": "serie"} for i in range(3)]})
        g.artSetzen("serie")
        bekommen = []
        g.loraGewuenscht.connect(bekommen.append)
        g.loraDaraus()
        g.klick(0, False, False)
        g.klick(1, True, False)
        g.loraDaraus()
        self.assertEqual([["C:/b/0.png", "C:/b/1.png"]], bekommen)
        lt = mock.Mock()
        b = lora_quick.Bruecke(lt)
        with mock.patch.object(b.lorabild, "bilder_sammeln", side_effect=lambda p: [Path(x) for x in p]):
            b.dazu(["C:/alt.png"])
            b.nur_diese(bekommen[0])
        self.assertEqual(2, len(b.gewaehlt()))
        b.ereignis({"t": "stand", "personas": [], "modelle": ["a", "b"], "modell": "b",
                    "loras": [{"name": "ringe", "phase": "bereit", "test": "🔵 x"}]})
        self.assertEqual(("b", ""), (b.stand["modell"], b.stand["phase"]))
        b.bibWaehlen(0)
        self.assertEqual("bereit", b.stand["phase"])
        b.bibUrteil(True, "ok")
        lt.senden.assert_called_with({"op": "urteil", "lora": "ringe", "bestanden": True, "notiz": "ok"})

    def test_neu_geoeffnet_waehrend_die_serie_malt(self):
        import serie_quick
        b = serie_quick.Bruecke(mock.Mock())
        b.ereignis({"t": "stand", "modelle": ["a"], "modell": "a", "laeuft": True})
        self.assertTrue(b.stand["laeuft"])
        b.stoppen()
        b.leitung.senden.assert_called_once_with({"op": "stopp"})
        b.ereignis({"t": "fertig", "ok": False, "text": "Angehalten"})
        self.assertFalse(b.stand["laeuft"])

    def test_reiter_malt_waehlt_und_uebergibt(self):
        import serie_quick
        seite, warnungen = serie_quick.bauen(None)
        self.addCleanup(seite.deleteLater)
        self.assertEqual([], warnungen)
        b = seite.bruecke
        b.leitung = mock.Mock()
        b.ereignis({"t": "stand", "modelle": ["a", "b"], "modell": "b", "formate": [{"name": "1:1"}, {"name": "2:3"}], "format": "1:1"})
        b.malen("  ", "")
        b.leitung.senden.assert_not_called()
        b.anzahlSetzen(999)
        b.formatSetzen("2:3")
        b.malen("Ring", "Silber")
        b.malen("Ring", "Silber")                                      # läuft schon: nichts
        b.leitung.senden.assert_called_once_with({"op": "malen", "was": "Ring", "aussehen": "Silber", "anzahl": LS.ANZAHL_MAX,
                                                  "modell": "b", "format": "2:3"})
        for i in range(3):
            b.ereignis({"t": "bild", "pfad": f"C:/b/{i}.png"})
        b.ereignis({"t": "fertig", "ok": True, "text": "fertig"})
        b.umschalten(1)
        bekommen = []
        b.loraGewuenscht.connect(bekommen.append)
        b.trainieren()
        self.assertEqual([["C:/b/0.png", "C:/b/2.png"]], bekommen)
        self.app.processEvents()
        self.assertEqual([], [w for w in warnungen if "Cannot open" not in w])     # die Testbilder gibt es nicht


if __name__ == "__main__":
    unittest.main()
