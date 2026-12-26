"""PowerShell-Maskierzeichen (`) im Befehl: Die Sperren prüfen auch die Fassung ohne das Zeichen.

Kein Befehl wird ausgeführt.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    sys.path.insert(0, str(ROOT / sub))

import actions     # noqa: E402
import shellfrei   # noqa: E402
import sicherheit  # noqa: E402

M = chr(96)


def _befehl(text: str) -> dict:
    return {"tool": "befehl", "befehl": text}


class Fassungen(unittest.TestCase):
    def test_ohne_zeichen_eine_fassung(self):
        self.assertEqual(actions.befehl_fassungen("Get-Date"), ("Get-Date",))

    def test_mit_zeichen_zwei_fassungen(self):
        self.assertEqual(actions.befehl_fassungen("Get" + M + "-Date"), ("Get" + M + "-Date", "Get-Date"))


class Pfade(unittest.TestCase):
    def test_systemordner_in_anfuehrungszeichen(self):
        self.assertIsNotNone(actions._guard_command('Remove-Item "C:\\Win' + M + 'dows\\x.txt"'))

    def test_systemordner_ohne_anfuehrungszeichen(self):
        self.assertIsNotNone(actions._guard_command("Remove-Item C:\\Win" + M + "dows\\x.txt"))

    def test_auflisten_ist_nicht_frei(self):
        self.assertFalse(shellfrei.frei('Get-ChildItem "C:\\Win' + M + 'dows" -Recurse'))

    def test_zeilenumbruch_im_text_bleibt_erlaubt(self):
        self.assertIsNone(actions._guard_command('Write-Output "eins' + M + 'nzwei"'))


class GitNurVorn(unittest.TestCase):
    def test_git_hinter_einer_pipeline_ist_nicht_frei(self):
        self.assertIn("git", shellfrei.grund("Get-Date | git status") or "")
        self.assertIn("git", shellfrei.grund("git status | git log") or "")

    def test_git_am_anfang_bleibt_frei(self):
        self.assertNotIn("Befehlsanfang", shellfrei.grund("git status") or "")


class Befehlsnamen(unittest.TestCase):
    def test_verschleierter_aufruf(self):
        self.assertIsNotNone(actions._guard_command("Invoke-Ex" + M + 'pression "dir"'))

    def test_rechte_erhoehen(self):
        self.assertIsNotNone(actions._guard_command("Start-Process x -Verb Run" + M + "As"))

    def test_netz_befehl_wird_erkannt(self):
        self.assertTrue(actions._holt_aus_dem_netz(_befehl("i" + M + "wr https://example.com/x -OutFile x")))

    def test_rote_liste_der_coding_freigabe(self):
        with mock.patch.object(sicherheit, "ausfuehrungsordner", return_value=Path.cwd()):
            self.assertIn("git push", sicherheit.coding_grund(_befehl("git pu" + M + "sh")) or "")
            self.assertIn("Netz", sicherheit.coding_grund(_befehl("i" + M + "wr https://example.com/x")) or "")

    def test_nicht_harmlos(self):
        self.assertFalse(sicherheit.befehl_harmlos("git pu" + M + "sh"))


if __name__ == "__main__":
    unittest.main()
