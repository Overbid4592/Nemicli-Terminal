"""Offline-Tests: Leitungen zwischen Werkzeug-Formaten, Wache, Fensterstart, Befehlen und Config."""

import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    sys.path.insert(0, str(ROOT / sub))

import ablauf                                                                     # noqa: E402
import actions                                                                    # noqa: E402
import fensterstart                                                               # noqa: E402
import werkzeugsprache as W                                                       # noqa: E402
from wache import inventar as I, justierung as J, schutzlage as SL, speicher as S  # noqa: E402


def _xml(tool: str, feld: str, wert: str) -> str:
    return (f"<tool_call>\n<function={tool}>\n<parameter={feld}>\n{wert}\n</parameter>\n"
            "</function>\n</tool_call>")


class ListenfelderXml(unittest.TestCase):
    def test_listenfeld_kommt_als_liste(self):
        d = W.dialekt("qwen_xml")
        for tool, feld in (("bild_serie", "varianten"), ("comic_malen", "panels"),
                           ("paket_installieren", "pakete"), ("updates_installieren", "ids")):
            [(_, _, name, felder)] = d.aufrufe_finden(_xml(tool, feld, '["a", "b"]'))
            self.assertEqual((tool, ["a", "b"]), (name, felder[feld]))

    def test_textfeld_bleibt_text(self):
        d = W.dialekt("qwen_xml")
        [(_, _, _, felder)] = d.aufrufe_finden(_xml("datei_schreiben", "inhalt", "[1, 2]"))
        self.assertEqual("[1, 2]", felder["inhalt"])

    def test_schema_nennt_listen_als_array(self):
        liste = {f["function"]["name"]: f["function"] for f in W.werkzeug_liste()}
        for name, spec in actions.ACTIONS.items():
            for feld in spec.get("listen", ()):
                self.assertIn(feld, spec["felder"], name)
                self.assertEqual("array", liste[name]["parameters"]["properties"][feld]["type"])


class SchutzlageWiederUnsicher(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.sp = S.Speicher(Path(tmp.name) / "w.db")
        self.addCleanup(self.sp.schliessen)

    def _runde(self, eintraege):
        bekannt, weg = self.sp.inventar_ids(), self.sp.inventar_weg_ids()
        arten = self.sp.inventar_arten()
        self.sp.inventar_abgleichen(eintraege, set(SL.ARTEN))
        return I.neue_als_ereignisse(eintraege, bekannt, arten, weg)

    def test_rdp_wieder_an_meldet_erneut(self):
        an = SL.eintrag(SL.SCHUTZ, "Remotedesktop", "an", "rdp|an", gut=False, stufe=SL.MITTEL)
        aus = SL.eintrag(SL.SCHUTZ, "Remotedesktop", "aus", "rdp|aus")
        self._runde([aus])                                  # Ausgangsstand
        self.assertEqual(1, len(self._runde([an])))         # zum ersten Mal unsicher
        self.assertEqual([], self._runde([an]))             # bleibt: nicht doppelt
        self._runde([aus])
        self.assertEqual(1, len(self._runde([an])))         # kehrt zurück: wieder gemeldet

    def test_sicherer_eintrag_bleibt_still(self):
        aus = SL.eintrag(SL.SCHUTZ, "Remotedesktop", "aus", "rdp|aus")
        an = SL.eintrag(SL.SCHUTZ, "Remotedesktop", "an", "rdp|an", gut=False, stufe=SL.MITTEL)
        self._runde([aus])
        self._runde([an])
        self.assertEqual([], self._runde([aus]))


class WacheEinstellungen(unittest.TestCase):
    def test_schalter_kommen_an(self):
        cfg = mock.Mock()
        cfg.load.return_value = {"wache": {"vollscan_plan": False, "ki_intervall": 2.0}}
        with mock.patch.object(J, "_config", return_value=cfg):
            e = J.einstellungen()
        self.assertEqual((False, 2.0), (e["vollscan_plan"], e["ki_intervall"]))

    def test_speichern_unter_sperre(self):
        daten = {"wache": {"kugel": True}, "anderes": 1}
        cfg = ModuleType("config")                         # wie das echte Modul: speichert über aendern
        cfg.aendern = lambda fn: fn(daten) or True
        cfg.save = mock.Mock()
        with mock.patch.object(J, "_config", return_value=cfg):
            self.assertTrue(J.speichern({"kugel": False}))
        self.assertEqual({"wache": {"kugel": False}, "anderes": 1}, daten)
        cfg.save.assert_not_called()


class Fensterstart(unittest.TestCase):
    def test_gruppe_und_gefahren_ohne_terminalfenster(self):
        self.assertEqual("gruppe", fensterstart.ziel(["x", "--gruppe"], True, True))
        self.assertIsNone(fensterstart.ziel(["x", "--gefahren"], True, True))
        self.assertIn("--gruppe", fensterstart.NEBENFENSTER)
        self.assertIn("--gefahren", fensterstart.HINTERGRUND)


class Menuewahl(unittest.TestCase):
    def test_marke_wird_einmal_gelesen(self):
        ablauf.markieren(menue=True)
        self.assertTrue(ablauf.nimm())
        self.assertTrue(ablauf.aus_menue())
        self.assertFalse(ablauf.aus_menue())
        ablauf.markieren()
        ablauf.nimm()
        self.assertFalse(ablauf.aus_menue())

    def test_palette_luecke_in_der_mitte(self):
        import palette
        punkte = {"/cve": [("laden {} voll", "Alles neu einlesen", "Welcher Ordner?")]}
        with mock.patch("commands.COMMAND_LIST", [SimpleNamespace(name="/cve", short="CVE")]):
            [_, e] = palette.eintraege(auswahl=lambda c: punkte.get(c, []))
        self.assertEqual("/cve laden  voll", e.befehl)
        self.assertEqual(len("/cve laden "), e.cursor)


class KontextAblage(unittest.TestCase):
    def test_anzahl_und_gb_getrennt(self):
        quelle = (ROOT / "Hauptprogramm" / "main_befehle.py").read_text(encoding="utf-8")
        rx = re.search(r'grenze := re\.fullmatch\(r"(.+?)", art\)', quelle).group(1)
        for text, soll in (("2 10gb", ("2", "10")), ("10gb", (None, "10")), ("4", ("4", None)),
                           ("2.5gb", (None, "2.5"))):
            self.assertEqual(soll, re.fullmatch(rx, text).groups(), text)


class Zeichensperre(unittest.TestCase):
    def test_ask_arbeit_wird_gefiltert(self):
        import asyncio

        import zeichensperre as Z
        zeichen = chr(Z.GESPERRT[0])

        class Backend:
            async def ask_arbeit(self, prompt, system):
                return f"ok {zeichen} gut", True

        text, abgeschnitten = asyncio.run(Z.sperren(Backend()).ask_arbeit("p", "s"))
        self.assertNotIn(zeichen, text)
        self.assertTrue(abgeschnitten)


if __name__ == "__main__":
    unittest.main()
