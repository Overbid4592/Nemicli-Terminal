"""Atelier in Qt Quick: Felder prüfen, KI bedient sichtbar (Zeiger findet die Felder), Malen, Galerie, LoRA."""
import os
import sys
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
from PySide6.QtWidgets import QApplication                 # noqa: E402

import atelier_quick as AQ                                # noqa: E402

APP = QApplication.instance() or QApplication([])
STAND = {"t": "stand", "name": "B", "modell": True, "fehlt": "",
         "auswahl": {"modelle": ["m1", "m2"], "text": ["t1"], "vae": ["v1"], "sampler": ["euler", "dpmpp"],
                     "zeitplan": ["simple"], "bereich": {"schritte": [1, 80], "cfg": [1.0, 5.0], "shift": [0.5, 3.0]}},
         "einst": {"prompt": "a cat <lora:stil:0.7>", "modell": "m1", "sampler": "euler", "schritte": 8},
         "vorlagen": {"Fein": {"sampler": "dpmpp", "schritte": 20}}, "loras": [{"name": "stil", "staerke": 0.7},
                                                                               {"name": "neu", "staerke": 0.5}]}


def sofort(_ms, *args):
    args[-1]()


class Fenster(unittest.TestCase):
    def setUp(self):
        self.f = AQ.AtelierQuick()
        self.gesendet = []
        self.f.senden = self.gesendet.append
        self.b = self.f.bruecke
        self.b.ereignis(STAND)
        APP.processEvents()

    def tearDown(self):
        self.f.close()
        self.f.deleteLater()

    def test_qml_ohne_warnung(self):
        self.assertEqual(self.f.warnungen, [])

    def test_felder_werden_geprueft(self):
        self.assertFalse(self.b.wert_setzen("sampler", "gibtsnicht"))
        self.assertTrue(self.b.wert_setzen("sampler", "dpmpp"))
        self.b.wert_setzen("schritte", 500)
        self.assertEqual(self.b.einst["schritte"], 80)                     # auf den Bereich begrenzt
        self.assertFalse(self.b.wert_setzen("unbekannt", 1))
        self.assertFalse(self.b.wert_setzen("cfg", "viel"))

    def test_wechsel_zu_z_image(self):
        self.b.ereignis({**STAND, "auswahl": {**STAND["auswahl"], "modelle": ["m1", "Z"], "zimage": ["Z"],
                                              "shift": {"krea": [0.5, 3.0], "zimage": [1.0, 10.0]},
                                              "motor_werte": {"zimage": {"schritte": 9, "cfg": 1.0, "shift": 3.0},
                                                              "krea": {"schritte": 8, "cfg": 1.0, "shift": 1.1}}},
                         "loras": [{"name": "stil", "motor": "krea"}, {"name": "zett", "motor": "zimage"}]})
        self.assertEqual("krea", self.b.stand["motor"])
        self.b.wert_setzen("modell", "Z")
        st = self.b.stand
        self.assertEqual((9, 3.0), (self.b.einst["schritte"], self.b.einst["shift"]))
        self.assertEqual(("zimage", [1.0, 10.0], ["zett"]),
                         (st["motor"], st["bereich"]["shift"], [e["name"] for e in st["loras_menue"]]))
        self.assertIn("Z-Image", st["modell_chip"])
        self.b.setzen("negativ", "text")
        self.assertTrue(self.b.stand["gegen_ruht"])
        self.b.wert_setzen("cfg", 2)
        self.assertFalse(self.b.stand["gegen_ruht"])
        self.b.wert_setzen("modell", "m1")
        self.assertEqual((8, 1.1), (self.b.einst["schritte"], self.b.einst["shift"]))
        APP.processEvents()
        self.assertEqual(self.f.warnungen, [])

    def test_lora_chips(self):
        self.assertEqual(self.b.stand["loras_chips"], [{"name": "stil", "staerke": "0,7"}])
        self.assertEqual([e["an"] for e in self.b.stand["loras_menue"]], [False, True])
        self.b.loraDazu("neu")
        self.assertTrue(self.b.einst["prompt"].startswith("<lora:neu:0.5>"))
        self.b.loraWeg("stil")
        self.assertNotIn("stil", self.b.einst["prompt"])

    def test_malen_und_ab(self):
        self.b.malen()
        self.assertEqual(self.gesendet[-1]["op"], "malen")
        self.assertEqual(self.gesendet[-1]["einst"]["prompt"], "a cat <lora:stil:0.7>")
        self.b.ereignis({"t": "malt", "an": True, "seed": 42})
        self.b.malen()
        self.assertEqual(len(self.gesendet), 1)                           # malt schon
        self.b.ereignis({"t": "malt", "an": False})
        self.b.abFeld("sampler")
        self.b.abWert("dpmpp")
        self.b.abMalen()
        self.assertEqual(self.gesendet[-1]["ab"], {"feld": "sampler", "wert": "dpmpp"})
        self.b.seedHalten()
        self.assertEqual(self.b.einst["seed"], 42)

    def test_ohne_prompt_kein_malen(self):
        self.b.setzen("prompt", "   ")
        self.b.malen()
        self.assertEqual(self.gesendet, [])
        self.assertIn("Prompt", self.b.stand["status"])

    def test_ki_stellt_sichtbar_ein(self):
        self.f.show()
        APP.processEvents()
        self.f.nemi.laufend = 7
        self.assertFalse(self.b.klapp["modelle"])
        with mock.patch.object(AQ.QTimer, "singleShot", side_effect=sofort), \
                mock.patch.object(self.f.zeiger, "fliegen") as fliegen:
            self.f.aktion({"id": 7, "schritt": 1, "aktion": {"tool": "einstellen", "feld": "modell", "wert": "m2"}})
        self.assertTrue(self.b.klapp["modelle"])                           # erst aufgeklappt
        self.assertEqual(self.b.einst["modell"], "m2")
        self.assertTrue(self.gesendet[-1]["ok"])
        fliegen.assert_called()                                            # Zeiger hat das Feld gefunden
        with mock.patch.object(AQ.QTimer, "singleShot", side_effect=sofort):
            self.f.aktion({"id": 7, "schritt": 2, "aktion": {"tool": "einstellen", "feld": "gibtsnicht", "wert": 1}})
        self.assertFalse(self.gesendet[-1]["ok"])

    def test_ki_malt_und_meldet_nach_dem_bild(self):
        self.f.nemi.laufend = 3
        with mock.patch.object(AQ.QTimer, "singleShot", side_effect=sofort):
            self.f.aktion({"id": 3, "schritt": 1, "aktion": {"tool": "malen"}})
        self.assertEqual(self.gesendet[-1]["op"], "malen")
        self.b.ereignis({"t": "fertig", "ok": True, "text": "fertig"})
        self.assertEqual((self.gesendet[-1]["op"], self.gesendet[-1]["id"]), ("ergebnis", 3))

    def test_zielpunkt_fuer_sichtbare_felder(self):
        self.f.show()
        APP.processEvents()
        for feld in ("prompt", "malen", "sampler", "seed", "detail"):
            self.assertIsNotNone(self.f._ziel(feld), feld)

    def test_galerie_und_vorlage(self):
        self.b.ereignis({"t": "galerie", "bilder": [{"pfad": f"C:/b{i}.png", "zeit": "", "urteil": ""} for i in range(4)]})
        self.b.galerieKlick(1, False)
        self.assertEqual(self.b.bild_a["pfad"], "C:/b1.png")
        self.b.galerieKlick(2, True)
        self.assertTrue(self.b.stand["raster_an"])
        self.assertEqual(self.b.stand["auswahl_pfade"], ["C:/b1.png", "C:/b2.png"])
        self.b.raster()
        self.assertEqual(self.gesendet[-1], {"op": "raster", "pfade": ["C:/b1.png", "C:/b2.png"]})

    def _modell(self):
        return self.f.ansicht.rootObject().findChild(AQ.QObject, "galerieModell")

    def test_galerie_bleibt_beim_klick_gleich(self):
        # Klicks bauen die Galerie nicht neu – sonst springt sie nach oben.
        neu = []
        self.b.galerieNeu.connect(neu.append)
        self.b.ereignis({"t": "galerie", "bilder": [{"pfad": f"C:/b{i}.png", "zeit": "", "urteil": ""} for i in range(4)]})
        self.b.galerieKlick(1, False)
        self.b.galerieKlick(3, True)
        APP.processEvents()
        self.assertEqual(len(neu), 1)
        self.assertEqual(self._modell().property("count"), 4)
        self.assertEqual(self.b.stand["auswahl_pfade"], ["C:/b1.png", "C:/b3.png"])
        self.assertEqual(self.b.stand["bild_a"]["pfad"], "C:/b1.png")
        self.b.vorlage("Fein")
        self.assertEqual((self.b.einst["sampler"], self.b.einst["schritte"]), ("dpmpp", 20))

    def test_galerie_laedt_nach_und_haengt_an(self):
        neu, dazu, zeichen = [], [], []
        self.b.galerieNeu.connect(neu.append)
        self.b.galerieDazu.connect(dazu.append)
        self.b.galerieZeichen.connect(lambda i, z: zeichen.append((i, z)))
        erste = [{"pfad": f"C:/b{i}.png", "zeit": "", "urteil": ""} for i in range(4)]
        self.b.ereignis({"t": "galerie", "bilder": erste, "mehr": True})
        self.b.galerieMehr()
        self.b.galerieMehr()                                       # wartet noch: nicht doppelt fragen
        self.assertEqual([a for a in self.gesendet if a.get("op") == "galerie"],
                         [{"op": "galerie", "anzahl": 4 + AQ.AT.GALERIE_SEITE}])
        mehr = erste + [{"pfad": f"C:/c{i}.png", "zeit": "", "urteil": ""} for i in range(3)]
        self.b.ereignis({"t": "galerie", "bilder": mehr, "mehr": False})
        APP.processEvents()
        self.assertEqual((len(neu), len(dazu), len(dazu[0])), (1, 1, 3))   # nur angehängt, nicht neu gebaut
        self.assertEqual(self._modell().property("count"), 7)
        self.assertFalse(self.b.stand["galerie_mehr"])
        self.b.ereignis({"t": "bewertet", "pfad": "C:/c1.png", "urteil": "schlecht"})
        self.assertEqual(zeichen, [(5, "👎")])

    def _bild_mit_angaben(self, params: str) -> str:
        import tempfile
        from PIL import Image, PngImagePlugin
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        pfad = Path(tmp.name) / "bild.png"
        meta = PngImagePlugin.PngInfo()
        meta.add_text("prompt", "a cat")
        if params:
            meta.add_text("params", params)
        Image.new("RGB", (8, 8)).save(pfad, pnginfo=meta)
        return str(pfad)

    def test_galerie_bild_zeigt_seed_und_gibt_ihn_der_figur(self):
        pfad = self._bild_mit_angaben("steps=8, cfg=1, size=832x1216, seed=4242, sampler=euler, zeitplan=beta")
        self.b.zeigen(pfad)
        self.assertEqual("Seed 4242 · euler · beta · 8 Schritte", self.b.stand["bild_a"]["titel"])
        self.assertEqual("B", self.b.stand["figur_name"])
        self.b.seedFuerFigur()
        self.assertEqual({"op": "figur_seed", "seed": 4242, "pfad": pfad}, self.gesendet[-1])

    def test_uebernehmen_leert_den_alten_gegen_prompt(self):
        self.b.setzen("negativ", "text")
        self.b.zeigen(self._bild_mit_angaben("steps=8, cfg=1, seed=5, sampler=euler"))
        self.b.uebernehmen()
        self.assertEqual(("a cat", ""), (self.b.einst["prompt"], self.b.einst["negativ"]))

    def test_seedkern_fragt_alt_gegen_neu(self):
        pfad = self._bild_mit_angaben("steps=8, seed=4242, sampler=euler")
        self.b.ereignis({**STAND, "seedkern": 1111})
        self.b.zeigen(pfad)
        fragen = []
        with mock.patch.object(self.f, "frage", side_effect=lambda t, x: fragen.append(x) or False):
            self.b.seedKern()                                              # Nein: nichts geschickt
        self.assertEqual(["Bist du sicher, dass du den Seedkern von B überschreiben willst?\n\nalt:  1111\nneu:  4242"],
                         fragen)
        self.assertNotIn("figur_seed", [g.get("op") for g in self.gesendet])
        with mock.patch.object(self.f, "frage", return_value=True):
            self.b.seedKern()
        self.assertEqual({"op": "figur_seed", "seed": 4242, "pfad": pfad}, self.gesendet[-1])
        self.b.ereignis({"t": "seedkern", "seed": 4242})                  # die Sitzung meldet den neuen
        anzahl = len(self.gesendet)
        with mock.patch.object(self.f, "frage") as frage, mock.patch.object(self.f, "hinweis_fenster") as fenster:
            self.b.seedKern()                                              # schon derselbe: Fenster statt Frage
        frage.assert_not_called()
        self.assertIn("4242 ist schon der Seedkern von B", fenster.call_args.args[1])
        self.assertEqual(anzahl, len(self.gesendet))

    def test_seedkern_ohne_bisherigen(self):
        self.b.zeigen(self._bild_mit_angaben("seed=77"))
        with mock.patch.object(self.f, "frage", return_value=True) as frage:
            self.b.seedKern()
        self.assertIn("B hat noch keinen Seedkern.\n\n77 als Seedkern eintragen?", frage.call_args.args[1])

    def test_bild_ohne_seed_sendet_nichts(self):
        self.b.zeigen(self._bild_mit_angaben(""))
        self.assertEqual("", self.b.stand["bild_a"]["titel"])
        self.b.seedFuerFigur()
        self.b.seedKern()
        self.assertEqual([], [g for g in self.gesendet if g.get("op") == "figur_seed"])

    def test_urteil_mit_gruenden(self):
        self.b.ereignis({"t": "galerie", "bilder": [{"pfad": "C:/b0.png", "zeit": "", "urteil": ""}]})
        self.b.galerieKlick(0, False)
        self.b.urteilMit("schlecht", ["Hände", "Licht"], "Finger verbogen")
        self.assertEqual(self.gesendet[-1], {"op": "urteil", "pfad": "C:/b0.png", "wertung": "schlecht",
                                             "gruende": ["Hände", "Licht"], "text": "Finger verbogen"})
        self.b.urteil("gut")
        self.assertEqual(self.gesendet[-1]["gruende"], [])
        self.assertEqual(self.b.stand["urteil_gruende"], list(AQ.AT.URTEIL_GRUENDE))

    def test_zoom_bleibt_im_bild(self):
        self.f.show()
        APP.processEvents()
        from PySide6.QtCore import Q_ARG, QMetaObject
        bf = self.f.ansicht.rootObject().findChild(AQ.QObject, "bildA")

        def zoom(z, x, y):
            QMetaObject.invokeMethod(bf, "zoomAuf", Q_ARG("QVariant", z), Q_ARG("QVariant", x), Q_ARG("QVariant", y))
        zoom(3.0, 100.0, 100.0)
        self.assertAlmostEqual(bf.property("zoom"), 3.0)
        self.assertLessEqual(bf.property("dx"), 0)
        self.assertGreaterEqual(bf.property("dx"), bf.property("width") * (1 - 3.0))
        zoom(99.0, 0.0, 0.0)
        self.assertAlmostEqual(bf.property("zoom"), 8.0)                   # Obergrenze
        zoom(0.1, 0.0, 0.0)
        self.assertEqual((bf.property("zoom"), bf.property("dx"), bf.property("dy")), (1.0, 0.0, 0.0))


def tearDownModule():
    qt_testhilfe.aufraeumen()


if __name__ == "__main__":
    unittest.main()
