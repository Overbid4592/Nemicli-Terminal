"""🕰 Zeitleiste einer Datei: Stände aus Papierkorb und Backups (gleiche Inhalte einmal), Vergleich mit heute,
Zurückholen als Kopie ohne Überschreiben, Befehl /backup datei.

python -m unittest tests.test_zeitreise
"""
import asyncio
import json
import os
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / d) not in sys.path:
        sys.path.insert(0, str(ROOT / d))

import backup      # noqa: E402
import snapshot    # noqa: E402
import zeitreise as ZR   # noqa: E402


class _Welt(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.wurzel = Path(tmp.name)
        self.daten = self.wurzel / "Daten"
        self.install = self.wurzel / "Programm"
        self.korb = self.daten / "Papierkorb"
        for d in (self.daten, self.install, self.korb, self.daten / "Backup"):
            d.mkdir(parents=True, exist_ok=True)
        for p in (mock.patch("paths.DATEN", self.daten), mock.patch("paths.INSTALL", self.install),
                  mock.patch.object(snapshot, "ORDNER", self.korb),
                  mock.patch.object(backup, "ordner", return_value=self.daten / "Backup")):
            p.start()
            self.addCleanup(p.stop)
        self.datei = self.daten / "Notizen" / "liste.txt"
        self.datei.parent.mkdir()
        self.datei.write_text("eins\nzwei\ndrei\n", encoding="utf-8")

    def korb_stand(self, inhalt: str, zeit: str, werkzeug="datei_bearbeiten"):
        kopie = self.korb / f"{zeit.replace(':', '-').replace(' ', '_')}_liste.txt"
        kopie.write_text(inhalt, encoding="utf-8")
        with open(self.korb / snapshot.INDEX_NAME, "a", encoding="utf-8") as f:
            f.write(json.dumps({"zeit": zeit, "werkzeug": werkzeug, "original": str(self.datei), "kopie": str(kopie),
                                "art": "kopiert", "ordner": False}) + "\n")

    def backup_stand(self, name: str, inhalt: str, datum: tuple, innen="Daten/Notizen/liste.txt"):
        with zipfile.ZipFile(self.daten / "Backup" / name, "w") as zf:
            zf.writestr(zipfile.ZipInfo(innen, date_time=datum), inhalt)
            zf.writestr("BACKUP.json", "{}")


class Staende(_Welt):
    def test_alle_quellen_neueste_zuerst_ohne_doppelte(self):
        self.backup_stand("NemiCLI_voll_1.zip", "eins\n", (2026, 12, 1, 10, 0, 0))
        self.backup_stand("NemiCLI_voll_2.zip", "eins\n", (2026, 12, 5, 10, 0, 0))            # gleicher Inhalt
        self.korb_stand("eins\nzwei\n", "2026-12-10 09:30:00")
        self.korb_stand("eins\nzwei\ndrei\n", "2026-12-12 18:00:00")                        # = heute
        liste = ZR.staende(self.datei)
        self.assertEqual([1, 2, 3], [s["nr"] for s in liste])
        self.assertEqual(["papierkorb", "papierkorb", "backup"], [s["quelle"] for s in liste])
        self.assertEqual("01.12.2026 10:00", liste[2]["zeit"])                               # der älteste Fund
        self.assertEqual([True, False, False], [s["wie_heute"] for s in liste])
        text = ZR.text(self.datei, liste)
        self.assertIn("Backup NemiCLI_voll_1.zip", text)
        self.assertIn("Papierkorb (vor datei_bearbeiten)", text)
        self.assertIn("= heute", text)

    def test_programm_und_gleiche_wurzel(self):
        prog = self.install / "core" / "a.py"
        prog.parent.mkdir()
        prog.write_text("x = 2\n", encoding="utf-8")
        self.backup_stand("NemiCLI_voll_1.zip", "x = 1\n", (2026, 12, 1, 10, 0, 0), innen="Programm/core/a.py")
        self.backup_stand("NemiCLI_voll_2.zip", "x = 0\n", (2026, 11, 1, 10, 0, 0), innen="NemiCLI/core/a.py")
        with mock.patch("paths.DATEN", self.install):
            self.assertEqual(2, len(ZR.staende(prog)))

    def test_nichts_da(self):
        self.assertEqual([], ZR.staende(self.datei))
        self.assertIn("keinen älteren Stand", ZR.text(self.datei, []))
        self.assertEqual([], ZR.staende(self.wurzel.parent / "fremd.txt"))


class VergleichUndHolen(_Welt):
    def test_vergleich(self):
        self.korb_stand("eins\nzwei\n", "2026-12-10 09:30:00")
        stand = ZR.staende(self.datei)[0]
        diff = ZR.vergleich(self.datei, stand)
        self.assertIn("+drei", diff)
        self.assertIn("--- Stand 10.12.2026 09:30", diff)
        self.datei.write_text("eins\nzwei\n", encoding="utf-8")
        self.assertIn("Gleich wie heute", ZR.vergleich(self.datei, stand))

    def test_binaer_und_geloescht(self):
        self.korb_stand("eins\x00", "2026-12-10 09:30:00")
        stand = ZR.staende(self.datei)[0]
        self.assertIn("Keine Textdatei", ZR.vergleich(self.datei, stand))
        self.datei.unlink()
        self.assertIn("gibt es heute nicht mehr", ZR.vergleich(self.datei, stand))

    def test_holen_ueberschreibt_nie(self):
        self.backup_stand("NemiCLI_voll_1.zip", "alt\n", (2026, 12, 1, 10, 0, 0))
        stand = ZR.staende(self.datei)[0]
        erst = ZR.holen(self.datei, stand)
        zweit = ZR.holen(self.datei, stand)
        self.assertEqual("liste (Stand 01.12.2026 10-00).txt", erst.name)
        self.assertEqual("liste (Stand 01.12.2026 10-00) 2.txt", zweit.name)
        self.assertEqual("alt\n", erst.read_text(encoding="utf-8"))
        self.assertEqual("eins\nzwei\ndrei\n", self.datei.read_text(encoding="utf-8"))   # das Original bleibt

    def test_fremder_backup_name(self):
        with self.assertRaises(ValueError):
            ZR.lesen({"quelle": "backup", "ref": "../x.zip|a"})


class Befehl(_Welt):
    def test_backup_datei(self):
        import main as MD
        self.korb_stand("eins\n", "2026-12-10 09:30:00")
        panels, gut = [], []
        with mock.patch.object(MD.ui, "text_panel", side_effect=lambda t, x: panels.append((t, x))), \
                mock.patch.object(MD.ui, "success", side_effect=gut.append), mock.patch.object(MD.ui, "warn"):
            asyncio.run(MD._backup_befehl(f'datei "{self.datei}"'))
            asyncio.run(MD._backup_befehl(f"datei {self.datei} vergleich 1"))
            asyncio.run(MD._backup_befehl(f"datei {self.datei} holen 1"))
        self.assertEqual("🕰 Zeitleiste", panels[0][0])
        self.assertIn("+zwei", panels[1][1])
        self.assertIn("liegt jetzt als Kopie hier", gut[0])
        self.assertTrue(any(p.name.startswith("liste (Stand") for p in self.datei.parent.iterdir()))


if __name__ == "__main__":
    unittest.main()
