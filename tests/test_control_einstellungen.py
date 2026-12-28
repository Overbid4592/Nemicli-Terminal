"""Controllcenter: Einstellungsseiten unter 🖼 Bilder (je Config-Schlüssel ein Zuhause), Prüfen vor dem Speichern,
die Seite im Fenster und die Suche über Einstellungen (Widgets und Qt Quick).

python -m unittest tests.test_control_einstellungen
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
for d in ("", "tests", "core", "tools", "engines", "ui"):
    if str(ROOT / d) not in sys.path:
        sys.path.insert(0, str(ROOT / d))

import config                 # noqa: E402
import kontrollzentrum as KZ  # noqa: E402
import qt_testhilfe           # noqa: E402

tearDownModule = qt_testhilfe.aufraeumen


class _Config(unittest.TestCase):
    def setUp(self):
        self.cfg: dict = {}
        for p in (mock.patch.object(config, "load", side_effect=lambda: dict(self.cfg)),
                  mock.patch.object(config, "update", side_effect=lambda **k: self.cfg.update(k) or True),
                  mock.patch.object(KZ, "_malt_gerade", return_value="Krea 2 · test")):
            p.start()
            self.addCleanup(p.stop)


def _felder(kennung: str) -> dict:
    return {f["schluessel"]: f for a in KZ.einstell_seiten()[kennung]["abschnitte"] for f in a["felder"]}


class Daten(_Config):
    def test_jeder_schluessel_ein_zuhause(self):
        seiten = KZ.einstell_seiten()
        self.assertEqual(set(KZ.EINSTELL_IDS), set(seiten))
        schluessel = [f["schluessel"] for s in seiten.values() for a in s["abschnitte"] for f in a["felder"]
                      if f["art"] != "info"]
        self.assertEqual(len(schluessel), len(set(schluessel)))
        self.assertIn("bild_stempel_name", _felder("kennzeichnung"))
        self.assertNotIn("bild_stempel", _felder("kennzeichnung"))                    # Pflicht: kein Schalter
        self.assertNotIn("stempel", KZ.krea_werte_pruefen({"stempel": False})[0])     # nicht mehr auf 🎛 Krea 2
        self.assertIn("bild_zimage_schritte", _felder("motoren"))
        self.assertNotIn("bild_sd_schritte", _felder("motoren"))                      # eigene Seite 🟫
        for f in (f for s in seiten.values() for a in s["abschnitte"] for f in a["felder"]):
            if f["art"] in ("zahl", "komma"):
                self.assertLess(f["lo"], f["hi"], f["schluessel"])
                if f["vorgabe"] is not None:
                    self.assertTrue(f["lo"] <= f["vorgabe"] <= f["hi"], f["schluessel"])

    def test_werte_und_geaendert(self):
        self.cfg.update(bild_stempel_name="Studio Example", bild_krea_gesicht_staerke=0.5, bild_zimage_schritte=12)
        stempel = {f["schluessel"]: f for a in KZ.einstell_daten("kennzeichnung")["abschnitte"]
                   for f in a["felder"]}
        self.assertEqual(("Studio Example", True), tuple(stempel["bild_stempel_name"][k] for k in ("wert", "geaendert")))
        self.assertEqual(("dunkel", False), tuple(stempel["bild_stempel_design"][k] for k in ("wert", "geaendert")))
        self.assertIn("eingeschaltet", stempel["@generator"]["wert"])
        nb = {f["schluessel"]: f for a in KZ.einstell_daten("nachbearbeitung")["abschnitte"] for f in a["felder"]}
        self.assertEqual((0.5, True), (nb["bild_krea_gesicht_staerke"]["wert"],
                                       nb["bild_krea_gesicht_staerke"]["geaendert"]))
        self.assertEqual((None, False), (nb["bild_krea_gesicht_kante"]["wert"], nb["bild_krea_gesicht_kante"]["geaendert"]))
        mo = {f["schluessel"]: f for a in KZ.einstell_daten("motoren")["abschnitte"] for f in a["felder"]}
        self.assertEqual(12, mo["bild_zimage_schritte"]["wert"])
        allg = KZ.einstell_daten("bild")["abschnitte"][0]["felder"][0]
        self.assertEqual("Krea 2 · test", allg["wert"])
        self.assertIsNone(KZ.einstell_daten("gibtsnicht"))

    def test_werte_pruefen(self):
        werte, fehler = KZ.einstell_werte_pruefen("nachbearbeitung", {
            "bild_krea_gesicht": 0, "bild_krea_gesicht_staerke": "0.45", "bild_krea_gesicht_schritte": 12.0,
            "bild_krea_gesicht_kante": None})
        self.assertIsNone(fehler)
        self.assertEqual({"bild_krea_gesicht": False, "bild_krea_gesicht_staerke": 0.45,
                          "bild_krea_gesicht_schritte": 12, "bild_krea_gesicht_kante": None}, werte)
        for kennung, falsch in (("nachbearbeitung", {"bild_krea_gesicht_staerke": 3}),
                                ("nachbearbeitung", {"bild_krea_gesicht_kante": "groß"}),
                                ("nachbearbeitung", {"bild_stempel_name": "x"}),      # gehört auf eine andere Seite
                                ("kennzeichnung", {"@malt": "x"}),
                                ("kennzeichnung", {"bild_stempel": False}),           # nicht abschaltbar
                                ("kennzeichnung", {"bild_stempel_design": "keins"}),
                                ("gibtsnicht", {})):
            self.assertIsNotNone(KZ.einstell_werte_pruefen(kennung, falsch)[1], falsch)

    def test_stempel_werte_und_einschalten(self):
        self.assertEqual(({"bild_stempel_name": "Studio Example", "bild_stempel_ecke": "oben_links"}, None),
                         KZ.einstell_werte_pruefen("kennzeichnung", {"bild_stempel_name": " Studio\n Example ",
                                                                     "bild_stempel_ecke": "oben_links"}))
        with mock.patch("generatorschutz.einschalten") as an:
            self.assertIn("eingeschaltet", KZ.einstell_knopf("kennzeichnung", "!generator_an"))
        an.assert_called_once()

    def test_suchindex(self):
        index = KZ.einstell_index()
        self.assertTrue(any(e["seite"] == "kennzeichnung" and "AI-generated by" in e["titel"] for e in index))
        self.assertTrue(any(e["seite"] == "krea" for e in index))
        self.assertTrue({"bild", "kennzeichnung", "nachbearbeitung", "motoren"} <= set(KZ._SEITEN))


class Fenster(_Config):
    def setUp(self):
        super().setUp()
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        import control_fenster as CF
        self.CF = CF
        self.gesendet: list[dict] = []
        leitung = mock.MagicMock()
        leitung.senden.side_effect = self.gesendet.append
        self.f = CF.ControlFenster(leitung)
        self.addCleanup(self.f.deleteLater)
        self.f._ereignis({"t": "stand", "name": "Test", "baum": KZ.baum(), "modus": "favoriten", "favoriten": [],
                          "suchindex": KZ.einstell_index()})

    def test_seite_laden_aendern_speichern(self):
        self.f.waehlen_id("nachbearbeitung")
        self.assertEqual(self.f.stapel.currentIndex(), self.CF.SEITEN["nachbearbeitung"])
        self.assertEqual({"op": "einstellungen", "id": "nachbearbeitung"}, self.gesendet[-1])
        self.cfg.update(bild_krea_gesicht_staerke=0.5)
        self.f._ereignis({"t": "einstellungen", **KZ.einstell_daten("nachbearbeitung")})
        s = self.f.einstell["nachbearbeitung"]
        f, feld = s.felder["bild_krea_gesicht_staerke"]
        self.assertAlmostEqual(0.5, feld.value())
        s._vorgabe(f, feld)                                                         # ↺
        self.assertAlmostEqual(0.35, feld.value())
        s.felder["bild_krea_gesicht"][1].setChecked(False)
        s._speichern()
        auftrag = self.gesendet[-1]
        self.assertEqual(("einstellung_setzen", "nachbearbeitung"), (auftrag["op"], auftrag["id"]))
        self.assertFalse(auftrag["werte"]["bild_krea_gesicht"])
        werte, fehler = KZ.einstell_werte_pruefen("nachbearbeitung", auftrag["werte"])
        self.assertIsNone(fehler)
        self.assertAlmostEqual(0.35, werte["bild_krea_gesicht_staerke"])

    def test_jede_einstellungsseite_steht_im_fenster(self):
        self.assertEqual(set(KZ.EINSTELL_IDS), set(self.CF.EINSTELL_SEITEN))
        for kennung in KZ.EINSTELL_IDS:
            self.f.waehlen_id(kennung)
            self.assertIs(self.f.stapel.currentWidget(), self.f.einstell[kennung], kennung)

    def test_freigaben_gelten_beim_klick(self):
        self.f._ereignis({"t": "einstellungen", **KZ.einstell_daten("freigaben")})
        s = self.f.einstell["freigaben"]
        self.assertNotIn("Speichern", [k.text() for k in s.findChildren(self.CF.Knopf)])
        s.felder["freigabe_ordner"][1].click()
        self.assertEqual({"op": "einstellung_setzen", "id": "freigaben", "werte": {"freigabe_ordner": True}},
                         self.gesendet[-1])

    def test_vorgabe_des_modells_bleibt_leer(self):
        self.f._ereignis({"t": "einstellungen", **KZ.einstell_daten("motoren")})
        s = self.f.einstell["motoren"]
        feld = s.felder["bild_flux2_schritte"][1]
        self.assertEqual("Vorgabe", feld.specialValueText())
        self.assertIsNone(s.werte()["bild_flux2_schritte"])
        feld.setValue(8)
        self.assertEqual(8, s.werte()["bild_flux2_schritte"])

    def test_stempelseite(self):
        self.f._ereignis({"t": "einstellungen", **KZ.einstell_daten("kennzeichnung")})
        s = self.f.einstell["kennzeichnung"]
        s.felder["bild_stempel_name"][1].setText("Studio Example")
        design = s.felder["bild_stempel_design"][1]
        design.setCurrentIndex(design.findData("schrift"))
        self.assertEqual({"bild_stempel_name": "Studio Example", "bild_stempel_design": "schrift",
                          "bild_stempel_groesse": 100, "bild_stempel_ecke": "unten_rechts"}, s.werte())
        s.felder["bild_stempel_groesse"][1].setValue(150)
        self.assertTrue(s.vorschau.uhr.isActive())                # Änderung stößt die Vorschau an, ohne Speichern
        s.vorschau.holen()
        auftrag = self.gesendet[-1]
        self.assertEqual(("stempel_vorschau", 150, "hoch"), (auftrag["op"], auftrag["werte"]["bild_stempel_groesse"],
                                                             auftrag["form"]))
        antwort = KZ.stempel_vorschau(auftrag["werte"], auftrag["form"])
        self.f._ereignis({"t": "stempel_vorschau", "nr": auftrag["nr"] - 1, **antwort})
        self.assertTrue(s.vorschau.ganz.pixmap().isNull())        # überholte Antwort
        self.f._ereignis({"t": "stempel_vorschau", "nr": auftrag["nr"], **antwort})
        self.assertFalse(s.vorschau.ganz.pixmap().isNull())
        self.assertFalse(s.vorschau.nah.pixmap().isNull())
        self.assertNotIn("bild_stempel_groesse", self.cfg)
        for f, feld in s.felder.values():
            s._vorgabe(f, feld)
        self.assertEqual(("NemiCLI", "dunkel"), (s.werte()["bild_stempel_name"], s.werte()["bild_stempel_design"]))

    def test_suche_findet_einstellungen(self):
        self.assertIn(("kennzeichnung", "🏷 Kennzeichnung › EU-KI-Verordnung, Artikel 50"),
                      self.f.einstell_treffer("stempel"))
        self.f.suche.setText("stempel")
        self.f._suchen()
        self.assertEqual("suche", self.f.gewaehlt)
        self.assertEqual("kennzeichnung", self.f.bereich.spruenge[0][0])
        knopf = next(k for k in self.f.bereich.findChildren(self.CF.Knopf) if "Kennzeichnung" in k.text())
        knopf.clicked.emit()
        self.assertEqual("kennzeichnung", self.f.gewaehlt)
        self.f.waehlen_id("thema:Chat & Verhalten")                                  # ein Bereich: keine Sprünge
        self.assertEqual([], self.f.bereich.spruenge)

    def test_reiter(self):
        r = self.f.reiter
        self.f.waehlen_id("krea")
        self.assertEqual(["krea", "nachbearbeitung", "krea_raw"], list(r.knoepfe))
        self.assertFalse(r.isHidden())
        r.knoepfe["krea_raw"].click()
        self.assertEqual({"op": "einstellungen", "id": "krea_raw"}, self.gesendet[-1])
        self.assertEqual(self.f.stapel.currentWidget(), self.f.einstell["krea_raw"])
        self.assertEqual([k for k, b in r.knoepfe.items() if b.isChecked()], ["krea_raw"])
        self.assertEqual("krea", self.f._item("krea_raw").data(0, self.CF.ROLLE_ID))  # die Leiste bleibt auf Krea 2
        self.f.waehlen_id("befehl:/freigaben")                                       # Befehl in einem Reiter
        self.assertTrue(r.knoepfe["thema:Schutzregeln"].isChecked())
        self.assertEqual("freigaben", self.f._item("befehl:/freigaben").data(0, self.CF.ROLLE_ID))
        for seite in ("sd", "start"):
            self.f.waehlen_id(seite)
            self.assertTrue(r.isHidden(), seite)

    def test_leiste_bilder(self):
        ids = [self.f.baum.topLevelItem(i).data(0, self.CF.ROLLE_ID) for i in range(self.f.baum.topLevelItemCount())]
        self.assertLess(ids.index("gruppe:Bilder"), ids.index("bild"))
        self.assertLess(ids.index("bild"), ids.index("gruppe:Sicherheit"))
        self.assertNotIn("kennzeichnung", ids)                                       # Reiter unter ⚙️ Allgemein
        self.assertEqual("thema:Malen & Modell", self.f._item("befehl:/bild").data(0, self.CF.ROLLE_ID))


class Quick(_Config):
    def setUp(self):
        super().setUp()
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        import control_quick as CQ
        self.gesendet: list[dict] = []
        leitung = mock.MagicMock()
        leitung.senden.side_effect = self.gesendet.append
        self.f = CQ.ControlQuick(leitung)
        self.addCleanup(self.f.deleteLater)
        self.f._ereignis({"t": "stand", "name": "Test", "baum": KZ.baum(), "modus": "favoriten", "favoriten": [],
                          "suchindex": KZ.einstell_index()})

    def test_sprung_bloecke_und_klick(self):
        self.assertEqual([], self.f.warnungen)
        self.f.suche.setText("gesicht")
        self.f._suchen()
        arten = [(b["art"], b["satz"]) for b in self.f.bruecke.bloecke._zeilen]
        self.assertIn(("sprung", "nachbearbeitung"), arten)
        self.f.bruecke.springen("gibtsnicht")                                        # nicht unter den Treffern
        self.assertEqual("suche", self.f.gewaehlt)
        self.f.bruecke.springen("nachbearbeitung")
        self.assertEqual("nachbearbeitung", self.f.gewaehlt)
        self.assertEqual({"op": "einstellungen", "id": "nachbearbeitung"}, self.gesendet[-1])


class Sitzung(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import gui_bruecke

        import main

        class _Bruecke:
            def __init__(self, loop, handlers, bei_wechsel=None, **_):
                self.handlers, self.ereignisse = handlers, []

            def senden(self, ev):
                self.ereignisse.append(ev)
        self.cfg: dict = {}
        for p in (mock.patch.object(gui_bruecke, "GuiBruecke", _Bruecke),
                  mock.patch.object(config, "load", side_effect=lambda: dict(self.cfg)),
                  mock.patch.object(config, "update", side_effect=lambda **k: self.cfg.update(k) or True)):
            p.start()
            self.addCleanup(p.stop)
        self.bruecke = await main.start_control(NS(backend=None, model=""))

    async def warten(self, art):
        for _ in range(400):
            treffer = [e for e in self.bruecke.ereignisse if e["t"] == art]
            if treffer:
                return treffer[-1]
            await asyncio.sleep(0.01)
        self.fail(f"kein {art}")

    async def test_stempel_vorschau(self):
        self.bruecke.handlers["stempel_vorschau"]({"nr": 3, "form": "quer", "werte": {"bild_stempel_groesse": 150}})
        ev = await self.warten("stempel_vorschau")
        self.assertEqual(3, ev["nr"])
        self.assertIn("1216×832", ev["titel"])
        self.bruecke.ereignisse.clear()
        self.bruecke.handlers["stempel_vorschau"]({"nr": 4, "werte": {"bild_stempel_groesse": 9999}})
        self.assertIn("Größe", (await self.warten("stempel_vorschau"))["fehler"])

    async def test_setzen_speichert_und_liefert_neu(self):
        self.bruecke.handlers["einstellung_setzen"]({"id": "kennzeichnung", "werte": {"bild_stempel_design": "hell"}})
        ev = await self.warten("einstellungen")
        self.assertEqual("hell", self.cfg["bild_stempel_design"])
        self.assertEqual("kennzeichnung", ev["id"])
        self.bruecke.ereignisse.clear()
        self.bruecke.handlers["einstellung_setzen"]({"id": "kennzeichnung", "werte": {"bild_eigener_prozess": False}})
        hinweis = await self.warten("hinweis")
        self.assertIn("gehört nicht", hinweis["text"])
        self.assertNotIn("bild_eigener_prozess", self.cfg)


if __name__ == "__main__":
    unittest.main()
