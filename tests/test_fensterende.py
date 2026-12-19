"""Nebenfenster enden ohne Qt-Abbau durch Python (Absturz 0xc0000409 beim Schließen)."""
import re
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import fensterstart as F                                   # noqa: E402


class Beenden(unittest.TestCase):
    def _beenden(self, code):
        with mock.patch.object(F, "_prozess_ende") as raus, mock.patch("debugbericht.beenden") as bericht:
            F.sauber_beenden(code)
        return raus, bericht

    def test_code_und_bericht(self):
        for code, erwartet in ((0, 0), (3, 3), (None, 0), ("kaputt", 1)):
            raus, bericht = self._beenden(code)
            raus.assert_called_once_with(erwartet)
            bericht.assert_called_once()

    def test_wartet_auf_laufende_arbeit(self):
        fertig = threading.Event()
        t = threading.Thread(target=lambda: (time.sleep(0.3), fertig.set()))
        t.start()
        self._beenden(0)
        self.assertTrue(fertig.is_set())

    def test_wartet_hoechstens_die_frist(self):
        stopp = threading.Event()
        t = threading.Thread(target=stopp.wait)
        t.start()
        try:
            with mock.patch.object(F, "ENDE_WARTEN_S", 0.2):
                start = time.monotonic()
                self._beenden(0)
                self.assertLess(time.monotonic() - start, 2.0)
        finally:
            stopp.set()
            t.join()

    def test_alle_nebenfenster_enden_sauber(self):
        quelle = (ROOT / "Hauptprogramm" / "main_start.py").read_text(encoding="utf-8")
        for schalter in F.NEBENFENSTER:
            if schalter in ("--gui", "--charaktere"):
                continue                                   # verzweigen früh in fensterstart.frueh()
            block = quelle[quelle.index(f'if "{schalter}" in sys.argv'):]
            block = block[:block.index("\n    if ", 1)]
            self.assertRegex(block, r"_ENDE\(", schalter)
            self.assertNotRegex(block, re.escape("raise SystemExit("), schalter)

    def test_frueh_nimmt_sauberes_ende(self):
        with mock.patch.object(F, "ziel", return_value="gui"), mock.patch.object(F, "starten", return_value=0), \
                mock.patch.object(F, "sauber_beenden", side_effect=SystemExit) as ende, \
                self.assertRaises(SystemExit):
            F.frueh("__main__", ROOT / "main.py")
        ende.assert_called_once_with(0)


if __name__ == "__main__":
    unittest.main()
