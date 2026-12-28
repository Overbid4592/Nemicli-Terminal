"""Offline-Tests: In NemiCLI-Kopien (Quelltext oder exe) sind nur Quelltext und Prüfsummen ansehbar, ändern nie.

python -m unittest discover -s tests -p test_nemicli_kopien.py
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tests") not in sys.path:
    sys.path.insert(0, str(ROOT / "tests"))
import main_quelle  # noqa: E402,F401
for sub in ("core", "engines", "tools", "ui"):
    sys.path.insert(0, str(ROOT / sub))

import actions      # noqa: E402
import paths        # noqa: E402
import sicherheit   # noqa: E402


def _quelltext(ordner: Path, start: str = "Hauptprogramm/main_start.py") -> Path:
    for datei in (start, "core/version.py", "tools/actions.py"):
        (ordner / datei).parent.mkdir(parents=True, exist_ok=True)
        (ordner / datei).write_text("# test\n", encoding="utf-8")
    return ordner


class _Basis(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.register = self.tmp / "kopien.json"
        for name, wert in (("_KOPIEN_DATEI", self.register),):
            p = patch.object(actions, name, wert)
            p.start()
            self.addCleanup(p.stop)
        actions._KENNZEICHEN_CACHE.clear()
        actions._KOPIEN_CACHE.update(zeit=0.0, liste=[])
        self.addCleanup(actions._KOPIEN_CACHE.update, zeit=0.0, liste=[])
        self.addCleanup(sicherheit.schluessel_zurueck)


class KennzeichenTests(_Basis):
    def test_quelltext_kopie_gesperrt(self):
        kopie = _quelltext(self.tmp / "NemiCli")
        ziel = str(kopie / "core" / "persona.py")
        self.assertEqual(kopie, actions._absolut_gesperrt(ziel))
        self.assertEqual(kopie, actions._gesperrt_zum_aendern(str(kopie / "neu.py")))
        self.assertIn("Komplett gesperrt", actions._read_guard(ziel))
        self.assertIn("Schreibgeschützt", actions._guard(ziel))

    def test_fruehere_aufteilung_gesperrt(self):
        kopie = _quelltext(self.tmp / "NemiAlt", start="main_start.py")
        self.assertEqual(kopie, actions._absolut_gesperrt(str(kopie / "core" / "persona.py")))

    def test_installierte_exe_gesperrt(self):
        exe = self.tmp / "inst"
        (exe / "NemiCLIT2").mkdir(parents=True)
        (exe / "NemiCLI.exe").write_bytes(b"")
        self.assertEqual(exe, actions._absolut_gesperrt(str(exe / "NemiCLIT2" / "x.py")))

    def test_gewoehnlicher_ordner_frei(self):
        (self.tmp / "projekt" / "core").mkdir(parents=True)
        (self.tmp / "projekt" / "main_start.py").write_text("", encoding="utf-8")
        self.assertIsNone(actions._absolut_gesperrt(str(self.tmp / "projekt" / "main_start.py")))

    def test_eigene_daten_bleiben_frei(self):
        kopie = _quelltext(self.tmp / "NemiCli")                 # Daten-Ordner liegt in einer Kopie
        with patch.object(paths, "DATEN", kopie):
            for teil in ("Profile/example/example.json", "learned/notiz.md", "Persoenlichkeiten/example/x.md"):
                self.assertIsNone(actions._gesperrt_zum_aendern(str(kopie / teil)), teil)
            self.assertIsNotNone(actions._gesperrt_zum_aendern(str(kopie / "core" / "x.py")))

    def test_schluessel_oeffnet_nur_den_eigenen_ordner(self):
        kopie = _quelltext(self.tmp / "NemiCli")
        sicherheit.schluessel_setzen(5, "Test")
        self.assertIsNone(actions._absolut_gesperrt(str(actions._NEMI_ROOT / "main.py")))
        self.assertIsNotNone(actions._absolut_gesperrt(str(kopie / "Hauptprogramm" / "main_start.py")))

    def test_befehl_nennt_kopie(self):
        kopie = _quelltext(self.tmp / "NemiCli")
        for cmd in (f'Get-Content "{kopie}\\Hauptprogramm\\main_start.py"', f"Set-Content {kopie}\\core\\x.py 1",
                    f"cd {kopie}; Get-ChildItem"):
            self.assertIn("Komplett gesperrt", actions._guard_command(cmd) or "", cmd)
        self.assertIsNone(actions._guard_command(f"Get-ChildItem {self.tmp}"))

    def test_befehl_laeuft_nie_in_einer_kopie(self):
        kopie = _quelltext(self.tmp / "NemiCli")
        ordner = actions.befehl_ordner(kopie / "core")
        self.assertIsNone(actions._absolut_gesperrt(str(ordner)))
        frei = self.tmp / "frei"                            # self.tmp selbst enthält das Register (gesperrt)
        frei.mkdir()
        self.assertEqual(frei, actions.befehl_ordner(frei))


class AnsehenTests(_Basis):
    """Positivliste in Kopien: Quelltext und SHA256SUMS.txt; alles andere und jedes Ändern bleiben zu."""

    def setUp(self):
        super().setUp()
        self.quelle = _quelltext(self.tmp / "NemiCli")
        self.exe = self.tmp / "inst"
        (self.exe / "NemiCLIT2").mkdir(parents=True)
        (self.exe / "NemiCLI.exe").write_bytes(b"MARKE")
        self.offen = [self.quelle / "core" / "persona.py", self.quelle / "main.py", self.exe / "SHA256SUMS.txt",
                      self.exe / "chrome-erweiterung" / "manifest.json"]
        self.zu = [self.quelle / n for n in (
            ".env", "core/.env", "core/textbaustein.py", "Einstellungen/nemicli.config.json", ".git/config",
            "Profile/example/example.json", "Persoenlichkeiten/example/example.md", "learned/notiz.md",
            "KI-Modelle/KI-Chat/config.json", "notiz.md")] + [self.exe / "NemiCLIT2" / "x.py", self.exe / "NemiCLI.exe"]
        for p in self.offen + self.zu:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("MARKE = 1\n", encoding="utf-8")

    @staticmethod
    def _text(e):
        return e if isinstance(e, str) else e.text

    def test_lesen(self):
        for p in self.offen:
            self.assertIn("MARKE", self._text(actions._datei_lesen({"pfad": str(p)})), p)
        for p in self.zu:
            self.assertNotIn("MARKE", self._text(actions._datei_lesen({"pfad": str(p)})), p)

    def test_auflisten_und_suchen_zeigen_nur_offenes(self):
        for wurzel in (self.quelle, self.exe):
            for text in (self._text(actions._ordner_auflisten({"pfad": str(wurzel)})),
                         self._text(actions._dateien_suchen({"pfad": str(wurzel), "muster": "*"})),
                         self._text(actions._inhalt_suchen({"pfad": str(wurzel), "muster": "MARKE"}))):
                for name in (".env", "Einstellungen", "Profile", "learned", "KI-Modelle", "notiz.md", "NemiCLIT2",
                             "textbaustein"):
                    self.assertNotIn(name, text)
        self.assertIn("SHA256SUMS.txt", self._text(actions._ordner_auflisten({"pfad": str(self.exe)})))

    def test_umwege_bleiben_zu(self):
        for name in (r"core\..\.env", r"core\..\Einstellungen\nemicli.config.json", r"core\.env .", "main.py:strom"):
            self.assertFalse(actions._eigenes_ansehen(f"{self.quelle}\\{name}"), name)

    def test_aendern_bleibt_gesperrt(self):
        for p in self.offen:
            for e in (actions._datei_schreiben({"pfad": str(p), "inhalt": "x"}), actions._loeschen({"pfad": str(p)}),
                      actions._verschieben({"von": str(p), "nach": str(self.tmp / "weg.txt")}),
                      actions._datei_kopieren({"von": str(p), "nach": str(self.tmp / "kopie.txt")})):
                self.assertIn("Fehler", self._text(e), p)
            self.assertEqual("MARKE = 1\n", p.read_text(encoding="utf-8"))
            self.assertIn("darfst du ansehen", actions._read_guard(str(p)))          # Meldung nennt den Weg

    def test_sperre_des_nutzers_geht_vor(self):
        with patch.object(actions, "_sperrliste", lambda: {"pfade_absolut": [str(self.quelle)]}):
            self.assertFalse(actions._eigenes_ansehen(str(self.quelle / "main.py")))


class RegisterTests(_Basis):
    def test_register_sperrt_auch_den_ordner_darueber(self):
        kopie = self.tmp / "eltern" / "NemiCli"
        kopie.mkdir(parents=True)                                # ohne Kennzeichen, nur eingetragen
        self.register.write_text(json.dumps({"kopien": [str(kopie)]}), encoding="utf-8")
        self.assertEqual(kopie, actions._absolut_gesperrt(str(kopie / "a.txt")))
        self.assertEqual(kopie, actions._sperre_darunter(str(self.tmp / "eltern")))
        self.assertIsNotNone(actions._guard_command(f"Get-Content {kopie}\\a.txt"))

    def test_eintragen_einmal_und_nicht_im_testlauf(self):
        kopie = _quelltext(self.tmp / "NemiCli")
        actions._kopie_eintragen(kopie)
        self.assertFalse(self.register.exists())                # Testlauf: nichts schreiben
        with patch.object(paths, "_testlauf", return_value=False):
            actions._kopie_eintragen(kopie)
            actions._kopie_eintragen(kopie)
            actions._kopie_eintragen(self.tmp)                   # ohne Kennzeichen: nicht eintragen
        self.assertEqual([str(kopie)], json.loads(self.register.read_text(encoding="utf-8"))["kopien"])

    def test_register_selbst_gesperrt(self):
        self.assertIsNotNone(actions._absolut_gesperrt(str(self.register)))


if __name__ == "__main__":
    unittest.main()
