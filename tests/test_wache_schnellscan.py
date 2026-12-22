"""Schnellscan: Ablauf, Ampel, Ergebnis und Anzeige im Wache-Fenster – ohne echten Prozess und ohne echte Alarme."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
for d in ("", "core", "engines", "tools", "ui"):
    sys.path.insert(0, str(ROOT / d))

from wache import schnellscan as SS  # noqa: E402
from wache import systemstand  # noqa: E402


class SchnellscanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.ort = self.tmp / "Downloads"
        self.ort.mkdir()
        (self.ort / "werkzeug.exe").write_bytes(b"MZ")
        (self.ort / "skript.ps1").write_text("Write-Output 1", encoding="utf-8")
        (self.ort / "bild.png").write_bytes(b"x")
        self.patches = [
            mock.patch.object(SS, "STAND", self.tmp / "schnellscan.json"),
            mock.patch.object(SS, "STOPP", self.tmp / "stopp"),
            mock.patch.object(SS, "BERICHTE", self.tmp / "Berichte"),
            mock.patch.object(SS, "orte", lambda: [self.ort]),
            mock.patch.object(systemstand, "SAMMLER", [("Autostart", lambda: [
                systemstand._eintrag("autostart", "helfer", str(self.ort / "werkzeug.exe"))])]),
            mock.patch.object(SS, "_system_bekannt", lambda: None),
        ]
        for p in self.patches:
            p.start()
        self.alarme = []

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def _lauf(self):
        lauf = SS.Lauf(signatur=lambda p: ("NotSigned", ""))
        lauf.prozesse = lambda: []
        with mock.patch("wache.vollscan.funde_als_alarme",
                        lambda sp, eintraege, scan="": self.alarme.extend(eintraege) or 0), \
                mock.patch("wache.zugang.speicher", lambda: None):
            return lauf.starten()

    def test_lauf_bewertet_und_schreibt_ergebnis(self):
        self.assertEqual(self._lauf(), 0)
        z = SS.stand_lesen()
        self.assertEqual(z["phase"], "fertig")
        e = z["ergebnis"]
        self.assertEqual((e["system"], e["dateien"]), (1, 2))          # bild.png ist kein Code
        namen = {f["name"] for f in e["funde"]}
        self.assertIn("helfer", namen)
        self.assertIn("werkzeug.exe", namen)
        # Alarme nur aus Programmen und Systemstand, nie aus den Dateien in Downloads
        self.assertEqual([a["art"] for a in self.alarme], ["autostart"])

    def test_bericht(self):
        self._lauf()
        z = SS.stand_lesen()
        text = Path(z["bericht"]).read_text(encoding="utf-8")
        self.assertTrue(Path(z["bericht"]).name.startswith("Schnellscan_"))
        self.assertIn("| rot | Autostart | helfer |", text)
        self.assertEqual(z["geprueft"], 3)

    def test_stopp_haelt_an(self):
        (self.tmp / "stopp").write_text("1", encoding="utf-8")
        self.assertEqual(self._lauf(), 2)
        self.assertEqual(SS.stand_lesen()["phase"], "abgebrochen")

    def test_laeuft_nicht_ohne_prozess(self):
        (self.tmp / "schnellscan.json").write_text(json.dumps({"pid": 0, "phase": "system"}), encoding="utf-8")
        self.assertIsNone(SS.laeuft())
        (self.tmp / "schnellscan.json").write_text(json.dumps({"pid": os.getpid(), "phase": "fertig"}),
                                                   encoding="utf-8")
        self.assertIsNone(SS.laeuft())

    def test_befehl(self):
        b = SS.befehl(ROOT)
        self.assertEqual(b[-1], "--schnellscan")


class ScanAnsichtTest(unittest.TestCase):
    def test_ansicht(self):
        import wache_quick as WQ
        leer = WQ.scans_ansicht({}, False, {}, False)
        self.assertEqual([s["art"] for s in leer], ["schnell", "voll"])
        self.assertTrue(all(s["stand"] == "Noch nie gelaufen." and s["knopf"].endswith("Starten") for s in leer))
        fertig = {"phase": "fertig", "ende": 0, "ergebnis": {"prozesse": 3, "system": 4, "dateien": 5, "rot": 1,
                                                            "gelb": 0, "alarme": 1,
                                                            "funde": [{"ampel": "rot", "art": "Dienst", "name": "x",
                                                                       "pfad": "C:\\x.exe", "grund": "g"}]}}
        s = WQ.scans_ansicht(fertig, False, {"phase": "code", "code_fertig": 1, "code_gesamt": 4}, True,
                             lambda z: "Stufe 2")[0:2]
        self.assertEqual(s[0]["farbe"], "fehler")
        self.assertIn("1 neuer Alarm", s[0]["stand"])
        self.assertEqual(s[0]["funde"][0]["text"], "🔴 Dienst „x“")
        self.assertTrue(s[1]["laeuft"])
        self.assertEqual(s[1]["anteil"], 0.25)
        self.assertTrue(s[1]["knopf"].endswith("Fenster öffnen"))
        p = WQ.scans_ansicht({}, False, {"phase": "code"}, True, lambda z: "", (False, True))
        self.assertIn("Pausiert", p[1]["stand"])



class ScanlaufTest(unittest.TestCase):
    def test_pause_haelt_den_prozess_an(self):
        from wache import scanlauf
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        prozess = mock.Mock()
        with mock.patch.object(scanlauf, "ORDNER", tmp), \
                mock.patch.object(SS, "laeuft", lambda: {"pid": 4242}), \
                mock.patch("psutil.Process", return_value=prozess), \
                mock.patch.object(SS, "stoppen", return_value="hält an"):
            self.assertEqual(scanlauf.pausieren("schnell", True), "Schnellscan pausiert.")
            prozess.suspend.assert_called_once()
            self.assertTrue(scanlauf.pausiert("schnell"))
            self.assertEqual(scanlauf.anhalten("schnell"), "hält an")      # vor dem Stopp wieder anlaufen lassen
            prozess.resume.assert_called_once()
            self.assertFalse(scanlauf.pausiert("schnell"))

    def test_pause_ohne_scan(self):
        from wache import scanlauf
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        with mock.patch.object(scanlauf, "ORDNER", tmp), mock.patch.object(SS, "laeuft", lambda: None):
            self.assertIn("kein Schnellscan", scanlauf.pausieren("schnell", True))
            self.assertFalse(scanlauf.pausiert("schnell"))


class ScanFensterTest(unittest.TestCase):
    def test_zustaende_und_knoepfe(self):
        import scan_fenster as SF
        knoepfe = lambda a: [k["was"] for k in a["knoepfe"]]
        bereit = SF.ansicht("schnell", {}, False, False)
        self.assertEqual((bereit["kopf"], knoepfe(bereit)), ("Bereit", ["starten"]))
        z = {"phase": "dateien", "schritt": 3, "start": 100, "geprueft": 1234, "teil": "Downloads"}
        laeuft = SF.ansicht("schnell", z, True, False, jetzt=165)
        self.assertEqual((laeuft["kopf"], knoepfe(laeuft)), ("Scan läuft …", ["pause", "stopp"]))
        self.assertIn("Downloads", laeuft["unter"])
        self.assertEqual({x["titel"]: x["wert"] for x in laeuft["zahlen"]},
                         {"Geprüft": "1.234", "Vergangene Zeit": "01:05"})
        pause = SF.ansicht("schnell", z, True, True, jetzt=165)
        self.assertEqual((pause["kopf"], knoepfe(pause)), ("Pausiert", ["weiter", "stopp"]))
        fertig = SF.ansicht("schnell", {"phase": "fertig", "start": 100, "ende": 107, "bericht": "x.md",
                                        "ergebnis": {"rot": 1, "gelb": 0, "alarme": 1, "funde": [
                                            {"ampel": "rot", "art": "Dienst", "name": "d", "pfad": "p", "grund": "g"}]}},
                            False, False)
        self.assertEqual(knoepfe(fertig), ["starten", "bericht"])
        self.assertEqual(fertig["funde"][0]["text"], "🔴 Dienst „d“")
        voll = SF.ansicht("voll", {"phase": "code", "start": 0, "code_fertig": 50, "code_gesamt": 200}, True, False,
                          anzeige=lambda z: "Stufe 2")
        self.assertEqual((voll["anteil"], voll["unter"]), (0.25, "Stufe 2"))

    def test_meldung_nach_starten_kommt_an(self):
        """Auch wenn sich am Stand nichts ändert (Start gescheitert), darf „Startet …“ nicht stehen bleiben."""
        import os
        import time
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            from PySide6.QtWidgets import QApplication
        except ImportError:
            self.skipTest("PySide6 fehlt")
        import scan_fenster as SF
        from wache import scanlauf
        app = QApplication.instance() or QApplication([])
        modul = mock.Mock(stand_lesen=lambda: {}, laeuft=lambda: None, anzeige=None)
        for start, erwartet in ((mock.Mock(return_value="Start fehlgeschlagen: x"), "Start fehlgeschlagen: x"),
                                (mock.Mock(side_effect=PermissionError("gesperrt")), "gesperrt")):
            with self.subTest(erwartet=erwartet), mock.patch.object(scanlauf, "modul", lambda art: modul), \
                    mock.patch.object(scanlauf, "pausiert", lambda art: False), \
                    mock.patch.object(scanlauf, "starten", start), mock.patch.object(SF, "TAKT_MS", 20):
                b = SF._bruecke_klasse()("schnell")
                gezeigt = []
                b.geaendert.connect(lambda: gezeigt.append(b.stand["meldung"]))
                b.knopf("starten")
                self.assertIn("⏳ Startet …", gezeigt)
                ende = time.monotonic() + 2
                while time.monotonic() < ende and erwartet not in gezeigt[-1]:
                    app.processEvents()
                    time.sleep(0.01)
                b._takt.stop()
                self.assertIn(erwartet, gezeigt[-1])


if __name__ == "__main__":
    unittest.main()
