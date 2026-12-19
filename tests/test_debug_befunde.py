"""Debugbericht-Werkzeug zeigt der KI auch die Befunde des Fehler-Wächters früherer Starts; Wache-Selbsttest und
Wache-Training laufen nicht im Haupt-Faden.

python -m unittest tests.test_debug_befunde
"""
import os
import re
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("", "core", "engines", "tools", "ui"):
    if str(ROOT / sub) not in sys.path:
        sys.path.insert(0, str(ROOT / sub))

import debugbericht as D          # noqa: E402
import fehlerwaechter as FW       # noqa: E402


def _b(stunden_her: float, art: str, text: str, pid: int = 1) -> dict:
    zeit = (datetime.now() - timedelta(hours=stunden_her)).isoformat(timespec="seconds")
    return {"zeit": zeit, "rolle": "haupt", "pid": pid, "art": art, "text": text}


class Befunde(unittest.TestCase):
    def test_nur_letzte_24_stunden_mit_herkunft(self):
        liste = [_b(30, "bremse", "alt"), _b(5, "haenger", "Hauptschleife reagiert seit 10 s nicht"),
                 _b(1, "bremse", "Oberfläche 4.2 s blockiert", pid=os.getpid())]
        with mock.patch.object(FW, "befunde", return_value=liste):
            text = FW.fuer_ki()
        self.assertIn("2 Auffälligkeit(en)", text)
        self.assertIn("haenger: Hauptschleife", text)
        self.assertIn("(dieser Start)", text)
        self.assertNotIn("alt", text.split("\n", 2)[-1])

    def test_ohne_befunde_keine(self):
        with mock.patch.object(FW, "befunde", return_value=[_b(48, "bremse", "alt")]):
            self.assertTrue(FW.fuer_ki().endswith("\nkeine"))

    def test_hoechstens_die_neuesten(self):
        liste = [_b(20 - i, "bremse", f"Nr {i}") for i in range(15)]
        with mock.patch.object(FW, "befunde", return_value=liste):
            text = FW.fuer_ki(hoechstens=10)
        self.assertIn("15 Auffälligkeit(en)", text)
        self.assertIn("(die 10 neuesten)", text)
        self.assertIn("Nr 14", text)
        self.assertNotIn("Nr 4\n", text + "\n")


class Werkzeug(unittest.TestCase):
    def _lauf(self, was: str) -> str:
        import actions
        with mock.patch.object(D, "an", return_value=True), mock.patch.object(D, "cloud_modell", return_value=True), \
                mock.patch.object(D, "fuer_ki", return_value="=== bericht ===\nTakt"), \
                mock.patch.object(FW, "befunde", return_value=[_b(2, "haenger", "Wald trainiert")]):
            return str(actions._debugbericht({"was": was}))

    def test_kurz_und_fehler_mit_befunden(self):
        for was in ("kurz", "fehler"):
            text = self._lauf(was)
            self.assertIn("Fehler-Wächter", text)
            self.assertIn("Wald trainiert", text)
            self.assertLess(text.index("Fehler-Wächter"), text.index("=== bericht ==="))

    def test_speicher_ohne_befunde(self):
        self.assertNotIn("Fehler-Wächter", self._lauf("speicher"))


class NichtImHauptFaden(unittest.TestCase):
    def test_selbsttest_und_training_im_faden(self):
        quelle = (ROOT / "Hauptprogramm" / "main_start.py").read_text(encoding="utf-8")
        self.assertRegex(quelle, r"asyncio\.ensure_future\(asyncio\.to_thread\(ST\.laufen\)\)")
        self.assertRegex(quelle, r"await asyncio\.to_thread\(Z\.motor\.trainieren, \"Nutzer\"\)")
        self.assertIsNone(re.search(r"ui\.\w+\([^)]*ST\.laufen\(\)", quelle))


if __name__ == "__main__":
    unittest.main()
