"""🔮 Kugel-Motive je Persönlichkeit: an/aus, eigene Motive, die Kugel zeigt Ausgeschaltetes nicht, Malen nur was an
ist, das Werkzeug kugel_motive, der Reiter der Bild-Werkstatt und die Sitzung. Bild-Motor und rembg sind Attrappen.

python -m unittest tests.test_motive
"""
import asyncio
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for d in ("", "tests", "core", "tools", "engines", "ui"):
    if str(ROOT / d) not in sys.path:
        sys.path.insert(0, str(ROOT / d))

import kugelbilder as KB      # noqa: E402
import kugelmotive as KM      # noqa: E402
import qt_testhilfe           # noqa: E402
from PIL import Image         # noqa: E402
from wache import steuerung   # noqa: E402

tearDownModule = qt_testhilfe.aufraeumen
NAME = "Nemi"


class _Ordner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.wurzel = Path(self.tmp.name) / "Persoenlichkeiten"
        alt = (KB.ORDNER, steuerung.BILDER_ORDNER)
        KB.ORDNER = steuerung.BILDER_ORDNER = self.wurzel
        self.addCleanup(lambda: (setattr(KB, "ORDNER", alt[0]), setattr(steuerung, "BILDER_ORDNER", alt[1])))
        self.ordner = KB.motiv_ordner(NAME)

    def png(self, k: str) -> Path:
        p = self.ordner / f"{k}.png"
        p.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (8, 8), (10, 10, 10)).save(p)
        return p


class Auswahl(_Ordner):
    def test_vorgabe_alles_an(self):
        self.assertEqual({"aus": set(), "eigene": {}}, KM.auswahl(NAME))
        self.assertEqual(len(KM.MOTIVE), len(KM.aktiv(NAME)))
        (self.ordner).mkdir(parents=True)
        (self.ordner / KM.AUSWAHL_DATEI).write_text("{kaputt", encoding="utf-8")
        self.assertEqual({"aus": set(), "eigene": {}}, KM.auswahl(NAME))

    def test_schalten_je_persoenlichkeit(self):
        self.assertEqual(["pizza", "popcorn"], KM.schalten(NAME, ["pizza", "popcorn", "gibtsnicht", "pizza"], False))
        self.assertEqual([], KM.schalten(NAME, ["pizza"], False))                  # war schon aus
        self.assertNotIn("pizza", KM.aktiv(NAME))
        self.assertIn("pizza", KM.aktiv("Andere"))                                 # andere Persönlichkeit: alles an
        self.assertEqual(["pizza"], KM.schalten(NAME, ["pizza"], True))
        self.assertEqual({"popcorn"}, KM.auswahl(NAME)["aus"])

    def test_eigene_motive(self):
        k = KM.eigenes_anlegen(NAME, "backt Kekse", "baking cookies in a cozy kitchen")
        self.assertEqual("backtkekse", k)
        self.assertEqual("eigene", KM.auswahl(NAME)["eigene"][k]["bereich"])
        self.assertEqual(("backt Kekse", "baking cookies in a cozy kitchen"), KM.alle(NAME)[k])
        self.assertEqual(k, KM.aktiv(NAME)[-1])
        k2 = KM.eigenes_anlegen(NAME, "kocht Suppe", "cooking soup", "essen")
        self.assertIn(k2, KM.bereiche(NAME)["essen"][1])
        for falsch in (("Pizza", "x"), ("froh", "x"), ("backt Kekse", "y"), ("", "x"), ("neu", ""), ("x" * 41, "y")):
            with self.assertRaises(ValueError):
                KM.eigenes_anlegen(NAME, *falsch)
        with self.assertRaises(ValueError):
            KM.eigenes_anlegen(NAME, "tanzt Tango", "dancing tango", "gibtsnicht")
        self.assertTrue(KM.eigenes_entfernen(NAME, k))
        self.assertFalse(KM.eigenes_entfernen(NAME, "pizza"))                     # feste nur ausschalten
        self.assertNotIn(k, KM.alle(NAME))
        self.assertIn(k, KM.auswahl(NAME)["aus"])                                  # ein gemaltes Bild bleibt verborgen
        KM.eigenes_anlegen(NAME, "backt Kekse", "baking cookies")                  # wieder da und an
        self.assertIn(k, KM.aktiv(NAME))

    def test_kugel_zeigt_ausgeschaltete_nicht(self):
        self.png("neutral")
        self.png("pizza")
        self.png("popcorn")
        KM.schalten(NAME, ["pizza"], False)
        self.assertEqual({"", "popcorn"}, set(steuerung.bilder(NAME)))
        self.assertEqual({"", "pizza", "popcorn"}, set(steuerung.bilder(NAME, alle=True)))
        self.assertIn("pizza", KB.vorhandene(NAME))                                # Bilder bleiben liegen
        self.assertTrue((self.ordner / "pizza.png").is_file())
        self.assertEqual("popcorn", KM.finden("isst Popcorn", list(steuerung.bilder(NAME))))
        k = KM.eigenes_anlegen(NAME, "backt Kekse", "baking cookies")
        self.png(k)
        self.assertEqual(k, KM.finden("Kekse backen", list(steuerung.bilder(NAME)), KM.eigene_namen(NAME)))


def _rembg_attrappe(bild, session=None):
    return bild.convert("RGBA")


class Malen(_Ordner):
    def setUp(self):
        super().setUp()
        import snapshot
        self.aufrufe = []
        roh = Path(self.tmp.name) / "roh"
        roh.mkdir()

        def paint(prompt, *, size=None, seed=None, steps=None, on_status=None, **k):
            self.aufrufe.append(prompt)
            p = roh / f"{len(self.aufrufe)}.png"
            Image.new("RGB", (32, 32), (200, 50, 50)).save(p)
            return str(p)
        fake = types.ModuleType("rembg")
        fake.remove, fake.new_session = _rembg_attrappe, (lambda name: name)
        for p in (mock.patch.object(KB, "_maler", lambda: paint), mock.patch.object(KB, "_rembg_session", None),
                  mock.patch.object(snapshot, "ORDNER", Path(self.tmp.name) / "Papierkorb"),
                  mock.patch.dict(sys.modules, {"rembg": fake})):
            p.start()
            self.addCleanup(p.stop)
        KB._figur_merken(NAME, "small round robot", 7)

    def test_eigenes_motiv_wird_gemalt(self):
        k = KM.eigenes_anlegen(NAME, "backt Kekse", "baking cookies in a cozy kitchen")
        bilder = KB.motive_malen(NAME, [k, "unbekannt"])
        self.assertEqual([f"{k}.png"], [b.name for b in bilder])
        self.assertIn("The character is baking cookies in a cozy kitchen.", self.aufrufe[0])
        self.assertIn("baking cookies", KB.outfit_prompt("robot", k, "a coat", NAME))
        self.assertEqual(k, KB.motiv_schluessel("backt Kekse", NAME))
        self.assertEqual("kekse", KB.motiv_schluessel("backt Kekse"))             # ohne Persönlichkeit: nur feste


class Werkzeug(_Ordner):
    def setUp(self):
        super().setUp()
        import actions
        self.A = actions
        p = mock.patch.object(actions, "_wer", return_value=NAME)
        p.start()
        self.addCleanup(p.stop)
        self.gemeldet = []
        p = mock.patch.object(actions, "MOTIVE_GEAENDERT", lambda: self.gemeldet.append(1))
        p.start()
        self.addCleanup(p.stop)

    def run_(self, **a):
        return self.A._kugel_motive(a)

    def test_ansehen_frei_aendern_nur_mit_freigabe(self):
        self.assertFalse(self.A.needs_confirm({"tool": "kugel_motive"}))
        self.assertFalse(self.A.needs_confirm({"tool": "kugel_motive", "aktion": "liste", "bereich": "gaming"}))
        for art in ("aus", "an", "neu", "weg"):
            self.assertTrue(self.A.needs_confirm({"tool": "kugel_motive", "aktion": art}), art)
        self.assertIn("kugel_motive", self.A.ACTIONS)

    def test_liste(self):
        self.png("pizza")
        r = self.run_()
        self.assertTrue(r.ok)
        self.assertIn("Gaming (gaming): 20/20 an", r.text)
        r = self.run_(aktion="liste", bereich="essen")
        self.assertIn("✓ Pizza 🖼", r.text)
        self.assertFalse(self.run_(aktion="liste", bereich="quatsch").ok)

    def test_aus_an_neu_weg(self):
        r = self.run_(aktion="aus", motive=["Pizza", "spielt Gitarre", "Raumschiff fliegen"])
        self.assertIn("2 Motiv(e) aus", r.text)
        self.assertIn("Nicht gefunden: Raumschiff fliegen", r.text)
        self.assertEqual({"pizza", "spieltgitarre"}, KM.auswahl(NAME)["aus"])
        r = self.run_(aktion="aus", bereich="gaming")
        self.assertIn("20 Motiv(e) aus", r.text)
        r = self.run_(aktion="an", motive="Pizza")
        self.assertIn("noch nicht gemalt", r.text)
        r = self.run_(aktion="neu", name="backt Kekse", bild="baking cookies", bereich="essen")
        self.assertTrue(r.ok, r.text)
        self.assertIn("Essen & Trinken", r.text)
        self.assertFalse(self.run_(aktion="neu", name="Pizza", bild="x").ok)
        self.assertFalse(self.run_(aktion="weg", name="Pizza").ok)
        self.assertTrue(self.run_(aktion="weg", name="backt Kekse").ok)
        self.assertFalse(self.run_(aktion="quatsch").ok)
        self.assertEqual(5, len(self.gemeldet))                                    # der Reiter liest jedes Mal neu


def _liste(an_pizza=True):
    return {"t": "liste", "name": NAME, "figur": True, "bereiche": [
        {"id": "essen", "titel": "Essen & Trinken", "motive": [
            {"key": "pizza", "name": "Pizza", "bild": "eating pizza", "an": an_pizza, "pfad": "C:/m/pizza.png"},
            {"key": "popcorn", "name": "Popcorn", "bild": "eating popcorn", "an": True, "pfad": ""}]},
        {"id": "eigene", "titel": "Eigene Motive", "motive": [
            {"key": "backtkekse", "name": "backt Kekse", "bild": "baking cookies", "an": True, "pfad": "",
             "eigen": True}]}]}


class Reiter(unittest.TestCase):
    def setUp(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        import motive_quick as MQ
        self.MQ = MQ
        self.gesendet = []
        self.b = MQ.Bruecke(mock.Mock(senden=self.gesendet.append))
        self.b.ereignis(_liste())

    def test_bereich_suche_und_stand(self):
        st = self.b._stand()
        self.assertEqual(("essen", "Essen & Trinken", 2, 2, 1), (st["aktiv"], st["titel"], st["anzahl"], st["an"],
                                                                  st["fehlend"]))
        self.assertEqual([{"id": "essen", "titel": "Essen & Trinken", "an": 2, "gesamt": 2, "gemalt": 1},
                          {"id": "eigene", "titel": "Eigene Motive", "an": 1, "gesamt": 1, "gemalt": 0}], st["leiste"])
        self.b.suchen("cook")                                                     # auch die englische Beschreibung
        self.assertEqual(["backtkekse"], [m["key"] for m in self.b.sichtbar()])
        self.assertFalse(self.b._stand()["malbar"])                                # Malen nur je Bereich
        self.b.bereichWaehlen("eigene")
        self.assertEqual(("", ["backtkekse"]), (self.b.suche, [z["key"] for z in self.b.modell._zeilen]))
        self.assertTrue(self.b.modell._zeilen[0]["eigen"])

    def test_klick_schaltet_sofort_und_meldet(self):
        self.b.umschalten(0)
        self.assertEqual({"op": "schalten", "keys": ["pizza"], "an": False}, self.gesendet[-1])
        self.assertFalse(self.b.modell._zeilen[0]["an"])
        self.b.alleSchalten(False)
        self.assertEqual(["popcorn"], self.gesendet[-1]["keys"])                   # nur, was sich ändert
        n = len(self.gesendet)
        self.b.alleSchalten(False)
        self.assertEqual(n, len(self.gesendet))
        self.b.ereignis(_liste(an_pizza=False))
        self.assertFalse(self.b.sichtbar()[0]["an"])

    def test_fehlende_malen(self):
        self.b.fehlendeMalen()
        self.assertEqual({"op": "malen", "bereich": "essen"}, self.gesendet[-1])
        self.assertTrue(self.b._stand()["malt"])
        n = len(self.gesendet)
        self.b.fehlendeMalen()                                                     # läuft schon
        self.assertEqual(n, len(self.gesendet))

    def test_qml_ohne_warnung_und_klick(self):
        from PySide6.QtWidgets import QApplication
        seite, warnungen = self.MQ.bauen(mock.Mock(senden=self.gesendet.append))
        self.addCleanup(seite.deleteLater)
        self.assertEqual([], warnungen)
        self.assertEqual({"op": "start"}, self.gesendet[-1])
        seite.resize(1300, 800)
        seite.bruecke.ereignis(_liste())
        QApplication.processEvents()
        self.assertEqual(2, seite.bruecke.modell.rowCount())

        def alle(it):
            yield it
            for c in it.childItems():
                yield from alle(c)
        kachel = next(i for i in alle(seite.rootObject()) if i.property("key") == "popcorn")
        self.assertTrue(kachel.property("an"))

    def test_rueckfall_widget(self):
        w = self.MQ.MotiveWidget(mock.Mock(senden=self.gesendet.append))
        self.addCleanup(w.deleteLater)
        w.bruecke.ereignis(_liste())
        self.assertEqual(2, w.liste.count())
        from PySide6.QtCore import Qt
        w.liste.item(1).setCheckState(Qt.CheckState.Unchecked)
        self.assertEqual({"op": "schalten", "keys": ["popcorn"], "an": False}, self.gesendet[-1])


class Sitzung(_Ordner):
    def test_liste_schalten_und_malen(self):
        import actions
        import main
        self.addCleanup(setattr, actions, "MOTIVE_GEAENDERT", actions.MOTIVE_GEAENDERT)
        self.addCleanup(setattr, main, "MOTIVE_SENDER", main.MOTIVE_SENDER)
        self.png("pizza")
        KM.eigenes_anlegen(NAME, "backt Kekse", "baking cookies")
        ereignisse, handler = [], {}

        class Gemeinsam:
            def bereich(self, name, h):
                handler.update(h)
                return mock.Mock(senden=ereignisse.append)

        gemalt = []

        async def malen(name, auswahl, stopp=None):
            gemalt.append((name, auswahl))
            return "Bild-Motor fehlt."

        async def warten(n):
            for _ in range(300):
                if sum(e["t"] == "liste" for e in ereignisse) >= n:
                    return
                await asyncio.sleep(0.01)

        async def ablauf():
            with mock.patch("persoenlichkeiten.active", return_value=types.SimpleNamespace(name=NAME)), \
                    mock.patch.object(main, "_kugel_motive_malen", malen, create=True):
                main.start_motive(Gemeinsam())
                handler["start"]({})
                await warten(1)
                handler["schalten"]({"keys": ["pizza", "gibtsnicht"], "an": False})
                await warten(2)
                handler["malen"]({"bereich": "gefuehle"})
                handler["malen"]({"bereich": "quatsch"})
                await warten(4)
        asyncio.run(ablauf())
        erste = next(e for e in ereignisse if e["t"] == "liste")
        essen = next(b for b in erste["bereiche"] if b["id"] == "essen")
        pizza = next(m for m in essen["motive"] if m["key"] == "pizza")
        self.assertEqual((True, str(self.ordner / "pizza.png"), False), (pizza["an"], pizza["pfad"], pizza["eigen"]))
        eigene = next(b for b in erste["bereiche"] if b["id"] == "eigene")
        self.assertEqual([("backtkekse", True)], [(m["key"], m["eigen"]) for m in eigene["motive"]])
        self.assertIn("pizza", KM.auswahl(NAME)["aus"])
        self.assertIn("1 Motiv aus", next(e for e in ereignisse if e["t"] == "hinweis")["text"])
        self.assertEqual([(NAME, "gefuehle")], gemalt)
        self.assertEqual("Bild-Motor fehlt.", [e for e in ereignisse if e["t"] == "hinweis"][-1]["text"])



class OutfitWunsch(_Ordner):
    """👗 Oberteil, Hose/Rock, Schuhe – den Rest wählt die Persönlichkeit; gemalt als eigenes Outfit."""

    def test_speichern_laesst_outfits_stehen(self):
        KB._outfits_schreiben(NAME, {"aktiv": "abend", "liste": {"abend": "red dress"}})
        KB.wunsch_speichern(NAME, {"oberteil": "  rotes   Shirt ", "schuhe": "x" * 300, "fremd": "egal"})
        o = KB.outfits(NAME)
        self.assertEqual(("abend", {"abend": "red dress"}), (o["aktiv"], o["liste"]))
        self.assertEqual({"oberteil": "rotes Shirt", "unten": "", "schuhe": "x" * KB.WUNSCH_MAX}, o["wunsch"])
        KB.outfit_anziehen(NAME, "")                                  # Anziehen schreibt den Wunsch mit zurück
        self.assertEqual("rotes Shirt", KB.wunsch(NAME)["oberteil"])

    def test_auftrag_nennt_feste_und_offene_teile(self):
        text = KB.wunsch_system(NAME, "a woman", {"oberteil": "rotes Shirt", "unten": "", "schuhe": "lila High Heels"})
        self.assertIn("- Oberteil: rotes Shirt", text)
        self.assertIn("- Schuhe: lila High Heels", text)
        self.assertIn("(Hose / Rock), wählst du selbst", text)
        self.assertEqual("rotes Shirt, lila High Heels",
                         KB.wunsch_ohne_ki({"oberteil": "rotes Shirt", "unten": "", "schuhe": "lila High Heels"}))


class WunschReiter(Reiter):
    def test_einkleiden_und_zurueck(self):
        self.b.einkleiden(" red  top ", "", "heels")
        self.assertEqual({"op": "einkleiden", "wunsch": {"oberteil": "red top", "unten": "", "schuhe": "heels"}},
                         self.gesendet[-1])
        self.assertTrue(self.b._stand()["malt"])
        n = len(self.gesendet)
        self.b.einkleiden("a", "b", "c")                                     # malt schon
        self.assertEqual(n, len(self.gesendet))
        self.b.ereignis({**_liste(), "wunsch": {"oberteil": "red top", "schuhe": "heels"}, "wunsch_an": True})
        st = self.b._stand()
        self.assertEqual(({"oberteil": "red top", "unten": "", "schuhe": "heels"}, True, False),
                         (st["wunsch"], st["wunsch_an"], st["malt"]))
        self.b.grundkleidung()
        self.assertEqual({"op": "grundkleidung"}, self.gesendet[-1])

    def test_felder_im_fenster(self):
        from PySide6.QtWidgets import QApplication
        seite, warnungen = self.MQ.bauen(mock.Mock(senden=self.gesendet.append))
        self.addCleanup(seite.deleteLater)
        self.assertEqual([], warnungen)
        seite.bruecke.ereignis({**_liste(), "wunsch": {"oberteil": "red top"}})
        QApplication.processEvents()
        feld = seite.rootObject().findChild(__import__("PySide6.QtCore", fromlist=["QObject"]).QObject, "wunsch_oberteil")
        self.assertIsNotNone(feld)
        self.assertEqual("red top", feld.property("text"))


class WunschSitzung(_Ordner):
    def test_einkleiden_malt_eigenes_outfit(self):
        import imagegen
        import main
        self.addCleanup(setattr, main, "MOTIVE_SENDER", main.MOTIVE_SENDER)
        import actions
        self.addCleanup(setattr, actions, "MOTIVE_GEAENDERT", actions.MOTIVE_GEAENDERT)
        ereignisse, handler, gemalt, fragen = [], {}, [], []

        class Gemeinsam:
            def bereich(self, name, h):
                handler.update(h)
                return mock.Mock(senden=ereignisse.append)

        async def ask_once(prompt, system):
            fragen.append(system)
            return "red crop top, black mini skirt, purple high heels"

        def malen(name, key, kleidung, motive, on_status=None):
            gemalt.append((name, key, kleidung, motive))
            d = KB.outfits(name, streng=True)                        # wie das echte outfit_malen
            d["liste"][key] = kleidung
            KB._outfits_schreiben(name, d)
            on_status("Bild 1/4")
            return [Path("a.png")] * 4

        async def warten():
            for _ in range(300):
                if any("Fertig" in str(e.get("text")) for e in ereignisse):
                    return
                await asyncio.sleep(0.01)

        async def ablauf():
            with mock.patch("persoenlichkeiten.active", return_value=types.SimpleNamespace(name=NAME)), \
                    mock.patch("persoenlichkeiten.render_text", return_value=""), \
                    mock.patch.object(KB, "figur", return_value={"beschreibung": "a woman", "seed": 5}), \
                    mock.patch.object(KB, "outfit_malen", side_effect=malen), \
                    mock.patch.object(imagegen, "missing_reason_aktiv", return_value=""):
                main.start_motive(Gemeinsam(), types.SimpleNamespace(backend=types.SimpleNamespace(ask_once=ask_once)))
                handler["einkleiden"]({"wunsch": {"oberteil": "rotes Crop-Top", "schuhe": "lila High Heels"}})
                await warten()
                angezogen.append(KB.outfits(NAME)["aktiv"])
                handler["grundkleidung"]({})
                await asyncio.sleep(0.05)
        angezogen = []
        asyncio.run(ablauf())
        self.assertEqual([(NAME, KB.WUNSCH_KEY, "red crop top, black mini skirt, purple high heels",
                           list(KB.OUTFIT_GRUND))], gemalt)
        self.assertIn("- Oberteil: rotes Crop-Top", fragen[0])
        self.assertEqual([KB.WUNSCH_KEY], angezogen)
        self.assertEqual("", KB.outfits(NAME)["aktiv"])
        self.assertEqual("lila High Heels", KB.wunsch(NAME)["schuhe"])             # der Wunsch bleibt


if __name__ == "__main__":
    unittest.main()
