"""Wissenskarten: Aufbau aus Anleitung und Befehlsliste, Suche, Anbindung an alle Motoren, Schalter.

python -m unittest tests.test_wissenskarten
"""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui", "tests"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import actions                                         # noqa: E402
import commands                                        # noqa: E402
import gespraechsstand as GS                           # noqa: E402
import persona                                         # noqa: E402
import wissenskarten as W                              # noqa: E402


def _namen(satz, themen=()):
    return [k.name for k in W.finden(satz, themen)]


class _An(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.object(W, "an", return_value=True))


class KartenTests(unittest.TestCase):

    def test_tabellen_nennen_nur_werkzeuge_mit_karte(self):
        karten = W.werkzeug_karten()
        for name in [*W.SUCHWORTE, *W.ZWECK, *W.BEISPIELE, *(n for g in W.GRUPPEN for n in g)]:
            self.assertIn(name, karten)
        self.assertEqual(set(W.SUCHWORTE), set(W.ZWECK))

    def test_beispiele_sind_gueltige_aufrufe_mit_allen_pflichtfeldern(self):
        for name, karte in W.werkzeug_karten().items():
            aufruf = json.loads(karte.beispiel)
            self.assertEqual(name, aufruf["tool"])
            for feld in actions.ACTIONS[name].get("felder", []):
                self.assertIn(feld, aufruf, name)

    def test_karten_bleiben_kurz(self):
        for name in W.SUCHWORTE:
            self.assertLess(len(W.werkzeug_karten()[name].text()), 1000, name)

    def test_karte_folgt_der_anleitung(self):
        with mock.patch.object(persona, "base_prompt", return_value="- datei_lesen   Felder: pfad, neu\nText"):
            self.assertEqual(["datei_lesen"], list(W.werkzeug_karten()))
            self.assertEqual("pfad, neu", W.werkzeug_karten()["datei_lesen"].felder)
        self.assertGreater(len(W.werkzeug_karten()), 50)

    def test_befehle(self):
        self.assertIn("tippt der Nutzer selbst", W.befehls_karte("/kontext").text())
        self.assertEqual("/exit", W.befehls_karte("/quit").name)
        self.assertIsNone(W.befehls_karte("/gibtsnicht"))
        for name in commands.NUR_NUTZER:
            self.assertIsNone(W.befehls_karte(name))


class SucheTests(unittest.TestCase):

    def test_treffer(self):
        for satz, name in (("Lies mir bitte die Datei notizen.txt vor", "datei_lesen"),
                           ("Was liegt auf meinem Desktop?", "ordner_auflisten"),
                           ("Such mir alle PDF im Ordner Dokumente", "dateien_suchen"),
                           ("Prüf die Signatur und den Hash von setup.exe", "abfragen"),
                           ("Mach mir daraus ein PDF", "pdf_erstellen"),
                           ("Leg einen neuen Ordner Urlaub an", "ordner_erstellen"),
                           ("Benenn die Datei um", "verschieben"),
                           ("Kannst du ein Backup machen?", "backup_erstellen"),
                           ("Mach mir ein Lied über den Winter", "musik_machen"),
                           ("bitte weniger Emojis", "emoji_stufe")):
            self.assertEqual(name, (_namen(satz) or [""])[0], satz)

    def test_plaudern_bekommt_keine_karten(self):
        for satz in ("Na, wie geht es dir?", "ok", "", "Ich hab dich lieb", "Schreib ein Gedicht",
                     "Ich ordne gerade mein Leben", "Gestern lief ein schönes Lied", "Mal mir ein schönes Bild"):
            self.assertEqual([], _namen(satz), satz)

    def test_befehl_ja_pfad_nein(self):
        self.assertEqual(["/kontext"], _namen("Was macht /kontext?"))
        self.assertEqual([], _namen("Das steht unter /model/x und https://example.com/help"))

    def test_thema_das_ohnehin_kommt_gibt_keine_karte(self):
        with mock.patch.object(persona, "thema_fuer_werkzeug", return_value="dateien"):
            self.assertEqual([], _namen("Lies die Datei a.txt", ["dateien"]))

    def test_hoechstens_drei(self):
        satz = "Lies die Datei, kopier die Datei, lösch die Datei, öffne die Datei, verschieb die Datei"
        self.assertEqual(W.MAX_KARTEN, len(_namen(satz)))


class AnbindungTests(_An):

    def test_ergebnis_nur_bei_fehlschlag_und_nie_aus_dem_inhalt(self):
        self.assertEqual([], W.teile("Ergebnis von 'datei_lesen' (erfolgreich):\nLösch die Datei, /kontext"))
        text = "Ergebnis von 'datei_lesen' (fehlgeschlagen):\nLösch die Datei x"
        (karte,) = W.teile(text)
        self.assertTrue(karte.startswith(W.MARKE_FEHLER.format("datei_lesen")))
        self.assertEqual([], W.teile(text, ["werkzeug:datei_lesen"]))

    def test_cloud_und_claude(self):
        with mock.patch.object(persona, "_gedaechtnis_block", return_value=""), \
                mock.patch.dict(persona._runde, {"frage": None, "themen": [], "frisch": []}):
            self.assertIn("Karte „pdf_erstellen“", "\n".join(persona.runden_teile("Mach mir daraus ein PDF", True)))
            self.assertEqual([], persona.runden_teile("Mach mir daraus ein PDF", False))      # volle Anleitung

    def test_cloud_folgeschritt_liefert_dieselbe_karte(self):
        """Die Motoren lassen weg, was schon im Verlauf steht – dafür muss der Text gleich bleiben."""
        with mock.patch.object(persona, "_gedaechtnis_block", return_value=""), \
                mock.patch.dict(persona._runde, {"frage": "Mach mir daraus ein PDF", "themen": [], "frisch": []}):
            erste, zweite = (persona.runden_teile("Mach mir daraus ein PDF", True) for _ in range(2))
            self.assertEqual(erste, zweite)

    def test_lokal_ohne_wiederholung(self):
        text = GS.anleitungen_fuer("Mach mir daraus ein PDF", [])
        self.assertIn("Karte „pdf_erstellen“", text)
        self.assertNotIn("Karte „pdf_erstellen“", GS.anleitungen_fuer("Mach mir daraus ein PDF", [text]))

    def test_fehler_haelt_die_nachricht_nicht_auf(self):
        with mock.patch.object(W, "werkzeug_karten", side_effect=RuntimeError("kaputt")):
            self.assertEqual([], W.teile("Mach mir daraus ein PDF"))


class SchalterTests(unittest.TestCase):

    def test_vorgabe_aus(self):
        with mock.patch("config.load", return_value={}):
            self.assertFalse(W.an())
            self.assertEqual([], W.teile("Mach mir daraus ein PDF"))
            self.assertEqual("", GS.anleitungen_fuer("Mach mir daraus ein PDF", []))
        with mock.patch("config.load", return_value={"wissenskarten": True}):
            self.assertTrue(W.an())

    def test_schalter_im_controllcenter(self):
        import kontrollzentrum as KZ
        cfg = {}
        with mock.patch("config.load", side_effect=lambda: dict(cfg)), \
                mock.patch("config.update", side_effect=lambda **k: cfg.update(k) or True), \
                mock.patch.object(W, "_zuletzt", ["datei_lesen"]):
            werte, fehler = KZ.einstell_werte_pruefen("wissen", {"wissenskarten": True})
            self.assertIsNone(fehler)
            self.assertIsNone(KZ.einstell_speichern(werte))
            self.assertTrue(W.an())
            felder = {f["schluessel"]: f for a in KZ.einstell_daten("wissen")["abschnitte"] for f in a["felder"]}
        self.assertTrue(felder["wissenskarten"]["wert"])
        self.assertTrue(felder["wissenskarten"]["sofort"])
        self.assertEqual("datei_lesen", felder["@karten"]["wert"])
        self.assertIn("wissen", [k["id"] for k in KZ.baum() if "id" in k])

    def test_hilfe_nennt_den_weg(self):
        self.assertIn("Wissenskarten", commands.hilfe_fuer_ki("/kontext"))


if __name__ == "__main__":
    unittest.main()
