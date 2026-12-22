"""ForEach-Object mit einem Namen (… | % Delete, … | ForEach-Object -MemberName Kill) ruft eine Methode jedes Objekts
auf: keine reine Abfrage, riskant (Auto fragt nach), und in schreibgeschützten Bereichen gesperrt wie Remove-Item."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import actions      # noqa: E402
import sicherheit   # noqa: E402

GEFAEHRLICH = [
    r"Get-ChildItem $env:USERPROFILE\Documents -Recurse -File | ForEach-Object Delete",
    "Get-Item X | % Delete",
    "Get-Item X | % Delete $true",
    "Get-Process | % Kill",
    "gci | foreach Delete",
    r"Get-Item .\x.ps1 | % CopyTo $PROFILE",
    "gci | ForEach-Object -MemberName Delete",
    "gci | ForEach-Object 'Delete'",
    "Get-Item X | ForEach-Object MoveTo C:\\y",
]
HARMLOS = [
    "Get-Process | ForEach-Object { $_.Name }",
    "Get-Process | % { $_.Id }",
    "Get-ChildItem | ForEach-Object -Process { $_.Length }",
    "foreach ($p in Get-Process) { $p.Name }",
    "Get-ChildItem C:\\x | Select-Object Name",
    "Get-Process | Sort-Object CPU -Descending | Select-Object -First 5",
    "(5 % 2)",
    "Get-Content x.txt | Select-String 'ForEach-Object Delete'",
]


class AbfrageTests(unittest.TestCase):
    def test_mitglied_aufrufen_ist_keine_abfrage(self):
        for c in GEFAEHRLICH:
            with self.subTest(c):
                self.assertIsNotNone(actions._nur_lesend(c))
                self.assertFalse(sicherheit.befehl_harmlos(c))
                self.assertEqual(sicherheit.RISKANT, sicherheit.stufe({"tool": "befehl", "befehl": c}))

    def test_bloecke_und_schleifen_bleiben_abfragen(self):
        for c in HARMLOS:
            with self.subTest(c):
                self.assertIsNone(actions._nur_lesend(c))

    def test_auto_fragt_bei_mitglied_wie_bei_remove_item(self):
        loeschen = r"Remove-Item $env:USERPROFILE\Documents -Recurse"
        kurz = r"Get-ChildItem $env:USERPROFILE\Documents -Recurse -File | ForEach-Object Delete"
        self.assertIsNotNone(sicherheit.auto_grund({"tool": "befehl", "befehl": loeschen}))
        self.assertIsNotNone(sicherheit.auto_grund({"tool": "befehl", "befehl": kurz}))


class SchreibsperreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ort = Path(self._tmp.name).resolve()          # langer Pfad: Kurznamen (~1) sperrt eine andere Regel
        p = mock.patch.object(actions, "_schreibsperre_bases", return_value=[self.ort])
        p.start()
        self.addCleanup(p.stop)

    def _sperre(self, befehl: str) -> str | None:
        return actions._guard_command(befehl.replace("ORT", str(self.ort)))

    def test_methoden_aendern_im_gesperrten_bereich(self):
        for c in ('Get-Item "ORT\\x.txt" | % Delete', '(Get-Item "ORT\\x.txt").Delete()',
                  'Get-Item "ORT\\x.txt" | ForEach-Object -MemberName MoveTo C:\\y',
                  '(Get-Item "ORT\\x.txt").CopyTo("C:\\y")', 'Remove-Item "ORT\\x.txt"'):
            with self.subTest(c):
                self.assertIn("Schreibgeschützt", self._sperre(c) or "")

    def test_ansehen_bleibt_erlaubt(self):
        self.assertIsNone(actions._guard_command(f'Get-ChildItem "{self.ort}" | Select-Object Name', lesend=True))


if __name__ == "__main__":
    unittest.main()
