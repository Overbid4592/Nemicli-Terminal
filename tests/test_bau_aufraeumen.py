"""Bau: nur die neuesten Setup-Dateien (nach Versionsnummer, nicht nach Text) bleiben liegen."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import build_exe                                       # noqa: E402


class SetupsAufraeumen(unittest.TestCase):
    def test_behaelt_die_drei_neuesten(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for v in ("8.2.570", "8.9.625", "8.10.630", "8.22.737", "8.22.739", "8.23.748"):
                (d / f"NemiCLI-Setup-{v}.exe").write_bytes(b"x")
                (d / f"NemiCLI-Setup-{v}.exe.sha256").write_text("h", encoding="utf-8")
            (d / "NemiCLI-Setup-test.exe").write_bytes(b"x")              # ohne Versionsnummer: bleibt
            weg = build_exe.alte_setups_weg(d)
            self.assertEqual(6, len(weg))
            self.assertEqual({"NemiCLI-Setup-8.22.737.exe", "NemiCLI-Setup-8.22.739.exe",
                              "NemiCLI-Setup-8.23.748.exe", "NemiCLI-Setup-test.exe"},
                             {p.name for p in d.glob("*.exe")})
            self.assertEqual(3, len(list(d.glob("*.sha256"))))

    def test_stabiler_stand_bleibt_und_zaehlt_nicht_mit(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            stabil = next(iter(build_exe.SETUPS_STABIL))
            for name in (stabil, "NemiCLI-Setup-99.1.1.exe", "NemiCLI-Setup-99.2.2.exe", "NemiCLI-Setup-99.3.3.exe",
                         "NemiCLI-Setup-99.4.4.exe"):
                (d / name).write_bytes(b"x")
                (d / f"{name}.sha256").write_text("h", encoding="utf-8")
            build_exe.alte_setups_weg(d)
            self.assertEqual({stabil, "NemiCLI-Setup-99.2.2.exe", "NemiCLI-Setup-99.3.3.exe", "NemiCLI-Setup-99.4.4.exe"},
                             {p.name for p in d.glob("*.exe")})
            self.assertTrue((d / f"{stabil}.sha256").is_file())


class Vorpruefung(unittest.TestCase):
    def test_fehlendes_paket_haelt_den_bau_an(self):
        aus = io.StringIO()
        with mock.patch.object(build_exe.importlib.util, "find_spec",
                               side_effect=lambda name, *_: None if name == "textual" else object()), \
                contextlib.redirect_stdout(aus):
            self.assertFalse(build_exe.check())
        self.assertIn("FEHLT: textual", aus.getvalue())
        self.assertNotIn("FEHLT: rich", aus.getvalue())


class GesperrteBuilds(unittest.TestCase):
    def test_notrufnummern_werden_nicht_vergeben(self):
        for nummer in ("11.10", "11.12", "10.25.110", "12.0.2112"):
            self.assertIsNotNone(build_exe.build_gesperrt(nummer), nummer)
        for nummer in ("11.04", "11.11", "11.13", "12.00", "10.25.111"):
            self.assertIsNone(build_exe.build_gesperrt(nummer), nummer)

    def test_dieser_stand_liefert_ergebnis_ohne_fehler(self):
        self.assertIn(build_exe.build_gesperrt(), (None, *build_exe.GESPERRTE_BUILDS))


if __name__ == "__main__":
    unittest.main()
