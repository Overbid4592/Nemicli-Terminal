"""Nemi Controllcenter mit Kopf, Leiste, Start und Bereichs-Karten in Qt Quick: Leiste und Auswahl, Suche, Karten
(Schalter, Segment, Liste, Eingaben, Ergebnis), nur bekannte Befehle aus QML, A−/A+, Zeiger-Ziel, Rückfall."""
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
from PySide6.QtWidgets import QApplication                # noqa: E402

import config                                             # noqa: E402
import control_fenster as CF                              # noqa: E402
import control_quick as CQ                                # noqa: E402
import design                                             # noqa: E402
import kontrollzentrum as KZ                              # noqa: E402

APP = QApplication.instance() or QApplication([])
tearDownModule = qt_testhilfe.aufraeumen

THEME = {"name": "/theme", "kurz": "Farbschema wechseln", "lang": "", "aufruf": "/theme [name]",
         "auswahl": [{"zusatz": "klassik", "text": "klassik  ✔️"}, {"zusatz": "neon", "text": "neon"},
                     {"zusatz": "nachtglas", "text": "nachtglas"}, {"zusatz": "pastell", "text": "pastell"},
                     {"zusatz": "tigra", "text": "tigra"}]}
EMOJI = {"name": "/emoji", "kurz": "Emojis", "lang": "Hilfe zu Emojis", "aufruf": "/emoji [stufe]",
         "auswahl": [{"zusatz": "aus", "text": "aus"}, {"zusatz": "wenig", "text": "wenig  ✔️"},
                     {"zusatz": "motiv {}", "text": "Motiv", "frage": "Welches?"}]}
TERMINAL = {"name": "/terminal", "kurz": "Terminal", "lang": "", "aufruf": "/terminal [an|aus]",
            "auswahl": [{"zusatz": "aus", "text": "🖥 Eigenes Terminal-Fenster  ✔️"}]}
AUSSEHEN = {"name": "/aussehen", "kurz": "Aussehen ✨: Farben", "lang": "", "aufruf": "/aussehen [x]",
            "auswahl": [{"zusatz": "farben", "text": "🎨 Farben (Theme)", "ziel": "/theme"}]}
ABLAUF = {"name": "/ablauf", "kurz": "Abläufe", "lang": "", "aufruf": "/ablauf", "auswahl": []}
VERSION = {"name": "/version", "kurz": "Version", "lang": "", "aufruf": "/version", "auswahl": []}


class Grundlage(unittest.TestCase):
    def setUp(self):
        self.cfg: dict = {}
        for p in (mock.patch.object(config, "load", side_effect=lambda: dict(self.cfg)),
                  mock.patch.object(config, "update", side_effect=lambda **k: self.cfg.update(k) or True)):
            p.start()
            self.addCleanup(p.stop)
        self.gesendet: list[dict] = []
        leitung = mock.MagicMock()
        leitung.senden.side_effect = self.gesendet.append
        self.f = CQ.ControlQuick(leitung)
        self.b = self.f.bruecke
        self.addCleanup(self.f.deleteLater)
        self.f._ereignis({"t": "stand", "name": "Test", "baum": KZ.baum(), "modus": "favoriten",
                          "favoriten": ["/model"], "testbilder": 0, "testbild_max": 1, "modell": True})

    def bereich(self, eintraege=(AUSSEHEN, THEME, EMOJI, TERMINAL, ABLAUF, VERSION)):
        self.f.waehlen_id("thema:Aussehen")
        kennung = self.gesendet[-1]["id"]
        self.f.bereich.befehle = [("/aussehen", False), ("/theme", True), ("/emoji", False), ("/terminal", False),
                                  ("/ablauf", False), ("/version", False)]
        self.f._ereignis({"t": "bereich", "id": kennung, "eintraege": list(eintraege)})

    def karten(self) -> dict:
        raus = {}
        for blk in self.b.bloecke._zeilen:
            for k in ([blk["karte"]] if blk["karte"] else []) + blk["karten"]:
                raus[k["name"]] = k
        return raus


class Aufbau(Grundlage):
    def test_qml_ohne_warnung_und_leiste(self):
        self.assertEqual([], self.f.warnungen)
        self.assertEqual({"op": "start"}, self.gesendet[0])
        gruppen = [z["text"] for z in self.b.zeilen if z["art"] == "gruppe"]
        self.assertEqual(list(KZ.GRUPPEN), gruppen)
        self.assertEqual(["start", "favoriten"], [z["id"] for z in self.b.zeilen[1:3]])
        self.assertEqual("thema:Aussehen", self.f._item("befehl:/theme")["id"])
        self.assertEqual("thema:Start & Beenden", self.b.zeilen[-1]["id"])
        self.assertIn("bild", [z["id"] for z in self.b.zeilen])
        self.assertEqual("bild", self.f._item("kennzeichnung")["id"])                # Reiter: sein Eintrag leuchtet
        self.assertIn("Test", self.b.start["gruss"])
        self.assertEqual({k for k, *_ in CF.KACHELN}, {k["id"] for k in self.b.start["kacheln"]})

    def test_leiste_klick_und_auswahl(self):
        self.b.waehlen("gruppe:Bilder")                                     # Überschrift: nichts
        self.assertEqual("", self.f.gewaehlt)
        self.b.waehlen("system")
        self.assertEqual(("system", {"op": "system"}), (self.f.gewaehlt, self.gesendet[-1]))
        self.assertEqual("system", self.b.auswahl)
        self.assertEqual(self.f.stapel.currentIndex(), CF.SEITEN["system"])
        self.b.waehlen("gibtsnicht")                                               # unbekannt: nichts
        self.assertEqual("system", self.f.gewaehlt)
        self.f.waehlen_id("befehl:/theme")                                         # Befehl: sein Bereich leuchtet
        self.assertEqual("thema:Aussehen", self.b.auswahl)

    def test_kacheln_und_auftraege(self):
        self.b.kachel("befehl:/version")
        self.assertEqual("bereich", self.gesendet[-1]["op"])
        self.assertEqual("/version", self.f.bereich.fokus)
        self.b.kachel("befehl:/gibtsnicht")
        self.assertEqual("/version", self.f.bereich.fokus)
        with mock.patch.object(self.f, "erste_frage") as frage:
            self.b.auftrag(0)
            self.b.fragen("  Wie geht das?  ")
            self.b.fragen("   ")
            self.b.auftrag(99)
        self.assertEqual([mock.call(CF.AUFTRAEGE[0][2], CF.AUFTRAEGE[0][1]), mock.call("Wie geht das?")],
                         frage.call_args_list)

    def test_suche(self):
        self.f.waehlen_id("thema:Chat")
        self.b.suchen("theme")                                                     # wie Tippen im QML-Feld
        self.f._suchen()
        self.assertEqual("suche", self.f.gewaehlt)
        self.assertIn("/theme", self.gesendet[-1]["befehle"])
        self.assertEqual("", self.b.auswahl)
        neu = []
        self.b.sucheNeu.connect(neu.append)
        self.f.suche.setText("")                                                   # leer: zurück
        self.assertEqual("thema:Chat", self.f.gewaehlt)
        self.assertEqual([""], neu)

    def test_zeiger_ziel_in_der_leiste(self):
        self.f.resize(1400, 900)
        self.f.show()
        APP.processEvents()
        punkt = self.f._leiste_punkt("befehl:/theme")
        self.assertIsNotNone(punkt)
        self.assertTrue(self.f.leiste.geometry().contains(punkt.x() + 40, punkt.y()))
        self.assertIsNone(self.f._leiste_punkt("befehl:/gibtsnicht"))

    def test_start_pille_fliegt(self):
        self.f.resize(1400, 900)
        self.f.show()
        APP.processEvents()
        bild, lage = self.f.start.pille_bild()
        self.assertFalse(bild.isNull())
        self.assertTrue(self.f.start.geometry().contains(lage.center()))
        self.f._zur_kugel()
        self.assertTrue(self.f.kugel_da)


class Karten(Grundlage):
    def test_bedienung_im_kopf(self):
        self.bereich()
        k = self.karten()
        self.assertEqual(("optionen", "optionen", "schalter", "knopf"),
                         (k["/theme"]["kopf"], k["/emoji"]["kopf"], k["/terminal"]["kopf"], k["/ablauf"]["kopf"]))
        self.assertEqual("liste", k["/theme"]["optionen"]["art"])                  # 5 Optionen: Liste
        self.assertEqual("segment", k["/emoji"]["optionen"]["art"])
        self.assertEqual("Farben (Theme)", k["/theme"]["titel"])                   # Name aus dem Verweis
        self.assertTrue(k["/terminal"]["kopf_schalter"]["an"])
        self.assertNotIn("/aussehen", k)                                           # nur Verweise: Abschnitt
        arten = [b["art"] for b in self.b.bloecke._zeilen]
        self.assertEqual(["abschnitt", "karte", "karte", "karte", "ueberschrift", "raster"], arten)
        self.assertEqual(["/ablauf", "/version"], [x["name"] for x in self.b.bloecke._zeilen[-1]["karten"]])

    def test_klicks_fuehren_aus(self):
        self.bereich()
        self.b.los("/theme", "neon")
        self.assertEqual({"op": "ausfuehren", "befehl": "/theme", "zusatz": "neon"}, self.gesendet[-1])
        self.assertTrue(self.karten()["/theme"]["ergebnis"].startswith("⏳"))
        self.assertTrue(self.karten()["/theme"]["offen"])
        self.b.eingabe("/emoji", 0, "  Stern   hell ")
        self.assertEqual("motiv Stern hell", self.gesendet[-1]["zusatz"])
        n = len(self.gesendet)
        self.b.eingabe("/emoji", 5, "x")                                           # keine solche Eingabe
        self.b.eingabe("/emoji", 0, "   ")
        self.b.los("/gibtsnicht", "an")                                            # nicht in diesem Bereich
        self.assertEqual(n, len(self.gesendet))
        self.b.favorit("/emoji")
        self.assertEqual({"op": "favorit", "befehl": "/emoji", "an": True}, self.gesendet[-1])

    def test_ergebnis_und_neuer_stand(self):
        self.bereich()
        self.f._ereignis({"t": "ausgefuehrt", "zeile": "/terminal aus", "befehl": "/terminal", "ok": True,
                          "ausgabe": "✓ Terminal-Fenster aus"})
        k = self.karten()["/terminal"]
        self.assertTrue(k["offen"])
        self.assertIn("Terminal-Fenster aus", k["ergebnis"])
        self.assertEqual("ok", k["ergebnis_farbe"])
        self.f._ereignis({"t": "eintrag", "eintrag": {**TERMINAL, "auswahl": [{"zusatz": "an",
                                                                               "text": "🖥 Fenster  🛑"}]}})
        k = self.karten()["/terminal"]
        self.assertFalse(k["kopf_schalter"]["an"])
        self.assertIn("Terminal-Fenster aus", k["ergebnis"])                       # Ergebnis bleibt stehen
        self.f._ereignis({"t": "eintrag", "eintrag": {**THEME}})
        self.assertEqual("Farben (Theme)", self.karten()["/theme"]["titel"])       # Verweis-Name bleibt

    def test_umklappen_link_und_fokus(self):
        self.bereich()
        zeilen = []
        self.b.karteZeigen.connect(zeilen.append)
        self.b.umklappen("/emoji")
        self.assertTrue(self.karten()["/emoji"]["offen"])
        self.b.umklappen("/emoji")
        self.assertFalse(self.karten()["/emoji"]["offen"])
        s = self.f.bereich
        s.laden(s.kennung, s.titel, s.satz, s.befehle, "/emoji")                  # gleicher Bereich: Fokus
        k = self.karten()["/emoji"]
        self.assertTrue(k["offen"] and k["leuchten"])
        self.assertEqual("karte:/emoji", self.b.bloecke._zeilen[zeilen[-1]]["schluessel"])
        self.f.bereich._verglimmen()
        self.assertFalse(self.karten()["/emoji"]["leuchten"])
        with mock.patch.object(self.f, "waehlen_id") as waehlen:
            self.b.link("/aussehen", "/theme")
            self.b.link("/aussehen", "/sandbox")                                   # kein Verweis dieser Karte
        waehlen.assert_called_once_with("befehl:/theme")

    def test_karte_mit_eingabe_und_nur_terminal(self):
        k = CQ.karte_ansicht({"name": "/control", "kurz": "Control", "aufruf": "/control", "auswahl": []})
        self.assertEqual(("terminal", ""), (k["kopf"], k["selbst"]))
        k = CQ.karte_ansicht(EMOJI, offen=True, ergebnis=("x", "gibtsnicht"))
        self.assertEqual([{"nr": 0, "text": "Motiv", "frage": "Welches?"}], k["eingaben"])
        self.assertIn("/emoji [stufe]", k["selbst"])
        self.assertEqual("rand", k["ergebnis_farbe"])

    def test_qml_karten_ohne_warnung(self):
        self.f.resize(1400, 900)
        self.f.show()
        self.bereich()
        self.b.umklappen("/emoji")
        self.f._ereignis({"t": "ausgefuehrt", "zeile": "/terminal aus", "befehl": "/terminal", "ok": False,
                          "ausgabe": "⚠ nein"})
        APP.processEvents()
        self.assertEqual([], self.f.bereich.warnungen + self.f.warnungen)


class Schrift(Grundlage):
    def test_a_plus_baut_quick_neu_auf(self):
        self.f.gewaehlt = "gesundheit"
        vorher = design.px("control")
        design.neu_lesen()
        self.b.schrift(1)
        design.neu_lesen()
        self.assertEqual(vorher + CF.SCHRIFT_SCHRITT, self.cfg["schriftgroesse"]["control"])
        neu = CF._OFFEN[0]
        self.addCleanup(neu.deleteLater)
        self.assertIsInstance(neu, CQ.ControlQuick)
        self.assertEqual(neu.stapel.currentIndex(), CF.SEITEN["gesundheit"])
        self.assertEqual(vorher + CF.SCHRIFT_SCHRITT, neu.bruecke.kopf["px"])


class Starten(unittest.TestCase):
    def test_ohne_qml_das_bisherige_fenster(self):
        kaputt = mock.MagicMock(warnungen=["kaputt"])
        with mock.patch.object(CQ.quickbasis, "rueckfall_gewuenscht", return_value=False), \
                mock.patch.object(CQ, "ControlQuick", return_value=kaputt), \
                mock.patch.object(CF, "_leitung", return_value=None), \
                mock.patch.object(CF, "ControlFenster") as alt, \
                mock.patch.object(CF, "_dunkler_rahmen"), mock.patch.object(APP, "exec", return_value=0):
            self.assertEqual(0, CQ.starten())
        alt.assert_called_once_with(None)
        kaputt.verbinden.assert_not_called()
        design.flaeche_setzen("fenster")

    def test_main_start_nutzt_quick(self):
        quelle = (ROOT / "Hauptprogramm" / "main_start.py").read_text(encoding="utf-8")
        self.assertIn("_ENDE(control_quick.starten())", quelle)


if __name__ == "__main__":
    unittest.main()
