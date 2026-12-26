"""🖼 Galerie der Bild-Werkstatt: je Motiv eine Karte (nachgemaltes Gesicht statt Original), Kugel-Bilder getrennt,
Markieren wie im Explorer, 👍/👎 für ein oder mehrere Bilder, Großansicht und die Sitzung.

python -m unittest tests.test_galerie
"""
import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for d in ("", "tests", "core", "tools", "engines", "ui"):
    if str(ROOT / d) not in sys.path:
        sys.path.insert(0, str(ROOT / d))

import atelier as AT          # noqa: E402
import kugelbilder as KB      # noqa: E402
import promptschmied as PSM   # noqa: E402
import qt_testhilfe           # noqa: E402
from PIL import Image, PngImagePlugin  # noqa: E402

tearDownModule = qt_testhilfe.aufraeumen


def _png(pfad: Path, prompt: str = "", zeit: int = 0, model: str = "test") -> Path:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    meta = PngImagePlugin.PngInfo()
    if prompt:
        meta.add_text("prompt", prompt)
        meta.add_text("model", model)
    Image.new("RGB", (8, 8), (zeit % 255, 10, 10)).save(pfad, pnginfo=meta)
    if zeit:
        os.utime(pfad, (zeit, zeit))
    return pfad


class _Ordner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bilder = Path(self.tmp.name) / "Bilder"
        self.db = Path(self.tmp.name) / "schmied.db"
        for p in (mock.patch("profilordner.ordner", side_effect=lambda *_a, **_k: self.bilder),
                  mock.patch.object(PSM, "DB", self.db)):
            p.start()
            self.addCleanup(p.stop)
        AT._ART_CACHE.clear()
        b = self.bilder
        self.a = _png(b / "a.png", "A quiet lake at dawn.", 1000)
        self.b = _png(b / "b.png", "A red car in the rain.", 2000)
        self.b_gesicht = _png(b / AT.GESICHT_ORDNER / "b.png", "A red car in the rain.", 2100)
        self.c = _png(b / "c.png", "An old castle.", 3000)
        self.c_gesicht = _png(b / "c_gesicht.png", "An old castle.", 3050)
        self.kugel = _png(b / "k.png", "A woman. " + KB.RAHMEN_SATZ, 4000)
        self.portraet = _png(b / "portraet_1.png", "A face.", 500)
        self.allein = _png(b / AT.GESICHT_ORDNER / "weg.png", "Gone original.", 2500)


class Karten(_Ordner):
    def test_ein_motiv_eine_karte(self):
        karten = AT.galerie_karten()
        nach = {Path(k["original"]).name: k for k in karten}
        self.assertEqual(["k.png", "c.png", "weg.png", "b.png", "a.png", "portraet_1.png"],
                         [Path(k["original"]).name for k in karten])               # neueste zuerst
        self.assertEqual(str(self.b_gesicht), nach["b.png"]["pfad"])               # die beste Fassung
        self.assertTrue(nach["b.png"]["gesicht"])
        self.assertEqual(str(self.c_gesicht), nach["c.png"]["pfad"])
        self.assertEqual(str(self.a), nach["a.png"]["pfad"])
        self.assertFalse(nach["a.png"]["gesicht"])
        self.assertEqual(str(self.allein), nach["weg.png"]["pfad"])                # Original fehlt: Gesicht allein
        self.assertEqual({"k.png": "kugel", "portraet_1.png": "kugel"},
                         {n: k["art"] for n, k in nach.items() if k["art"] != "bild"})

    def test_atelier_galerie_ohne_kugel_und_doppelte(self):
        pfade = [b["pfad"] for b in AT.galerie()]
        self.assertEqual([str(self.c_gesicht), str(self.allein), str(self.b_gesicht), str(self.a)], pfade)
        self.assertEqual([str(self.c_gesicht)], [b["pfad"] for b in AT.galerie(1)])

    def test_urteile_und_ziel(self):
        PSM.merken([self.b, self.b_gesicht], "test", "A red car in the rain.")
        self.assertTrue(PSM.urteil(str(self.b), "gut"))                            # nur das Original hat eins
        karten = AT.galerie_karten()
        self.assertEqual("gut", AT.urteile_von(karten)[str(self.b_gesicht)])        # die Karte zeigt es
        self.assertEqual(str(self.b), AT.urteil_ziel(str(self.b_gesicht)))         # kein doppeltes Zählen
        self.assertEqual(str(self.a), AT.urteil_ziel(str(self.a)))
        self.assertEqual(("test", "A quiet lake at dawn."), AT.bild_texte(str(self.a)))
        self.assertEqual(("", ""), AT.bild_texte(str(self.bilder / "gibtsnicht.png")))


class Sitzung(_Ordner):
    def test_urteil_fuer_mehrere(self):
        import main
        ereignisse, handler = [], {}

        class Gemeinsam:
            def bereich(self, name, h):
                handler.update(h)
                return mock.Mock(senden=ereignisse.append)

        async def ablauf():
            main.start_galerie(Gemeinsam())
            handler["urteil"]({"pfade": [str(self.a), str(self.c_gesicht), "C:/fremd/x.png"], "wertung": "gut"})
            handler["start"]({})
            for _ in range(200):
                if any(e["t"] == "liste" for e in ereignisse):
                    break
                await asyncio.sleep(0.01)
        asyncio.run(ablauf())
        bewertet = next(e for e in ereignisse if e["t"] == "bewertet")
        self.assertEqual(({str(self.a), str(self.c_gesicht)}, "gut"), (set(bewertet["pfade"]), bewertet["urteil"]))
        self.assertIn("1 ohne Prompt", next(e for e in ereignisse if e["t"] == "hinweis")["text"])
        self.assertEqual("gut", PSM.urteile([str(self.a)])[str(self.a)])          # Prompt kam aus der PNG
        liste = next(e for e in ereignisse if e["t"] == "liste")
        self.assertEqual("gut", next(k for k in liste["karten"] if k["pfad"] == str(self.c_gesicht))["urteil"])


class Bruecke(unittest.TestCase):
    def setUp(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        import galerie_quick as GQ
        self.GQ = GQ
        self.gesendet = []
        self.b = GQ.Bruecke(mock.Mock(senden=self.gesendet.append))
        karten = [{"pfad": f"C:/b/{i}.png", "original": f"C:/b/{i}.png", "gesicht": i == 1, "zeit": f"0{i}",
                   "art": "kugel" if i == 4 else "bild", "urteil": "gut" if i == 2 else ""} for i in range(6)]
        self.b.ereignis({"t": "liste", "karten": karten, "name": "Test"})

    def pfade(self):
        return [k["pfad"][-5] for k in self.b.sichtbar()]

    def test_filter_und_reihenfolge(self):
        self.assertEqual(list("01235"), self.pfade())                               # Bilder ohne Kugel
        self.b.artSetzen("kugel")
        self.assertEqual(["4"], self.pfade())
        self.b.artSetzen("alle")
        self.b.urteilSetzen("gut")
        self.assertEqual(["2"], self.pfade())
        self.b.urteilSetzen("ohne")
        self.b.umdrehen()
        self.assertEqual(list("54310"), self.pfade())
        self.b.artSetzen("unsinn")
        self.assertEqual("alle", self.b.art)
        st = self.b._stand()
        self.assertEqual(["🖼 Bilder  5", "🔮 Kugel & Porträts  1", "🧬 LoRA-Serien  0", "Alle  6"], [a["text"] for a in st["arten"]])

    def test_markieren_wie_im_explorer(self):
        self.b.klick(1, False, False)
        self.assertEqual({"C:/b/1.png"}, self.b.markiert)
        self.b.klick(3, False, True)                                               # Umschalt: bis hierher
        self.assertEqual({"C:/b/1.png", "C:/b/2.png", "C:/b/3.png"}, self.b.markiert)
        self.b.klick(2, True, False)                                               # Strg: umschalten
        self.assertEqual({"C:/b/1.png", "C:/b/3.png"}, self.b.markiert)
        self.b.haken(4)
        self.assertEqual(3, self.b._stand()["markiert"])
        self.b.klick(4, False, False)                                              # Klick: nur dieses
        self.assertEqual({"C:/b/5.png"}, self.b.markiert)
        self.b.klick(4, False, False)                                              # noch mal: keins
        self.assertEqual(set(), self.b.markiert)
        self.b.alle()
        self.assertEqual(5, self.b._stand()["markiert"])
        self.assertTrue(all(z["markiert"] for z in self.b.modell._zeilen))
        self.b.keine()
        self.assertEqual(0, self.b._stand()["markiert"])

    def test_bewerten_nur_sichtbare_markierte(self):
        self.b.alle()                                                              # 5 Bilder ohne Kugel
        self.b.artSetzen("kugel")
        self.b.haken(0)
        self.b.bewerten("gut")
        self.assertEqual({"op": "urteil", "pfade": ["C:/b/4.png"], "wertung": "gut"}, self.gesendet[-1])
        self.b.artSetzen("bild")
        self.b.bewerten("schlecht")
        self.assertEqual(5, len(self.gesendet[-1]["pfade"]))
        self.b.bewertenEins(0, "gut")
        self.assertEqual(["C:/b/0.png"], self.gesendet[-1]["pfade"])
        n = len(self.gesendet)
        self.b.bewerten("vielleicht")
        self.b.bewertenEins(99, "gut")
        self.assertEqual(n, len(self.gesendet))
        self.b.ereignis({"t": "bewertet", "pfade": ["C:/b/0.png", "C:/b/3.png"], "urteil": "schlecht"})
        self.assertEqual(["👎", "", "👍", "👎", ""], [z["zeichen"] for z in self.b.modell._zeilen])

    def test_grossansicht_und_neue_liste(self):
        self.b.oeffnen(4)
        self.assertEqual((4, 5), (self.b._stand()["gross"]["index"], self.b._stand()["gross"]["von"]))
        self.b.weiter(1)
        self.assertEqual(0, self.b.gross)                                          # rundherum
        self.b.weiter(-1)
        self.b.grossBewerten("gut")
        self.assertEqual(["C:/b/5.png"], self.gesendet[-1]["pfade"])
        self.b.haken(4)
        self.b.haken(0)
        self.b.ereignis({"t": "liste", "karten": [{"pfad": "C:/b/5.png", "original": "C:/b/5.png", "art": "bild"}]})
        self.assertEqual((0, {"C:/b/5.png"}), (self.b.gross, self.b.markiert))     # bleibt beim selben Bild
        self.b.schliessen()
        self.assertEqual({}, self.b._stand()["gross"])

    def test_qml_ohne_warnung(self):
        seite, warnungen = self.GQ.bauen(mock.Mock(senden=self.gesendet.append))
        self.addCleanup(seite.deleteLater)
        self.assertEqual([], warnungen)
        self.assertEqual({"op": "start"}, self.gesendet[-1])
        seite.bruecke.ereignis({"t": "liste", "karten": [{"pfad": "C:/b/1.png", "original": "C:/b/1.png",
                                                          "art": "bild"}]})
        self.assertEqual(1, seite.bruecke.modell.rowCount())

    def test_daumen_bleiben_unter_der_maus(self):
        from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtWidgets import QApplication
        seite, _ = self.GQ.bauen(mock.Mock(senden=self.gesendet.append))
        self.addCleanup(seite.deleteLater)
        seite.resize(1200, 800)
        seite.show()
        seite.bruecke.ereignis({"t": "liste", "karten": [{"pfad": "C:/b/0.png", "original": "C:/b/0.png",
                                                          "art": "bild"}]})
        QApplication.processEvents()
        wurzel = seite.rootObject()

        def alle(it):
            yield it
            for c in it.childItems():
                yield from alle(c)
        kachel = next(i for i in alle(wurzel) if i.property("pfad") == "C:/b/0.png")

        def maus(x, y, art=QEvent.MouseMove, knopf=Qt.NoButton, mal=2, gedrueckt=Qt.NoButton):
            pt = kachel.mapToItem(wurzel, QPointF(x, y))
            for _ in range(mal):
                QApplication.sendEvent(seite, QMouseEvent(art, pt, QPointF(seite.mapToGlobal(QPoint(int(pt.x()),
                                       int(pt.y())))), knopf, gedrueckt, Qt.NoModifier))
            QApplication.processEvents()
        maus(kachel.width() / 2, kachel.height() / 2)
        self.assertTrue(kachel.property("ueber"))
        daumen = next(i for i in alle(kachel) if i.width() == 36 and i.height() == 32)   # 👍, der erste Knopf
        mitte = daumen.mapToItem(kachel, QPointF(18, 16))
        dx, dy = mitte.x(), mitte.y()
        maus(dx, dy)
        self.assertTrue(kachel.property("ueber"))                                  # Knöpfe bleiben sichtbar
        maus(dx, dy, QEvent.MouseButtonPress, Qt.LeftButton, 1, Qt.LeftButton)
        maus(dx, dy, QEvent.MouseButtonRelease, Qt.LeftButton, 1)
        self.assertEqual({"op": "urteil", "pfade": ["C:/b/0.png"], "wertung": "gut"}, self.gesendet[-1])
        maus(kachel.width() + 400, kachel.height() + 300)
        self.assertFalse(kachel.property("ueber"))


if __name__ == "__main__":
    unittest.main()
