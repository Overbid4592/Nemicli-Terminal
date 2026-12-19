"""⏱ Tempo-Test: feste Aufgaben über die Einzelfrage, genaue Werte vom eigenen Motor, Schätzung sonst, Verlauf und
Vergleich zur letzten Messung desselben Modells, Knopf auf der Gesundheit-Seite.

python -m unittest tests.test_tempotest
"""
import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for d in ("", "tests", "core", "tools", "engines", "ui"):
    if str(ROOT / d) not in sys.path:
        sys.path.insert(0, str(ROOT / d))

import tempotest as TT    # noqa: E402


class Motor:
    def __init__(self, tempo: float):
        self.tempo = tempo
        self.last_stats = {}


class GgufArtig:
    """Wie der eigene Motor: Einzelfrage und last_stats am geladenen Motor."""
    name = "test-modell-q4"

    def __init__(self, tempo: float = 50.0):
        self.motor = Motor(tempo)
        self.fragen = []
        self.messages = ["Verlauf bleibt"]

    def _geladen(self):
        return self.motor

    async def ask_messages(self, system, messages):
        self.fragen.append((system, messages))
        text = messages[0]["content"]
        self.motor.last_stats = {"prompt_tokens": len(text) // 4, "prefill_seconds": 0.5, "generated": 100,
                                 "decode_seconds": 100 / self.motor.tempo}
        return "Antwort " * 20


class CloudArtig:
    model = "example:cloud-model"

    async def ask_messages(self, system, messages):
        await asyncio.sleep(0.01)
        return "x" * 400


class _Ordner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = mock.patch("debugbericht.ordner", return_value=Path(tmp.name))
        p.start()
        self.addCleanup(p.stop)


class Messen(_Ordner):
    def test_genau_mit_eigenem_motor(self):
        b = GgufArtig(50.0)
        e = asyncio.run(TT.messen(b))
        self.assertTrue(e["genau"])
        self.assertEqual(50.0, e["schreiben_tok_s"])
        self.assertEqual(0.5, e["erstes_token_s"])
        self.assertGreater(e["lang"]["lesen_token"], 1500)                           # der lange Text ist lang
        self.assertEqual(round(e["lang"]["lesen_token"] / 0.5, 1), e["lesen_tok_s"])
        self.assertEqual([TT.SYSTEM, TT.SYSTEM], [s for s, _ in b.fragen])
        self.assertEqual(["Verlauf bleibt"], b.messages)                             # Gespräch unberührt
        self.assertIsNone(e["vorher"])
        self.assertIn("Erste Messung", TT.text(e))
        self.assertEqual("test-modell-q4", TT.verlauf()[0]["modell"])

    def test_vergleich_und_warnung(self):
        asyncio.run(TT.messen(GgufArtig(50.0)))
        e = asyncio.run(TT.messen(GgufArtig(40.0)))
        self.assertEqual(50.0, e["vorher"]["schreiben_tok_s"])
        self.assertIn("Schreiben -20 %", TT.text(e))
        self.assertIn("⚠ deutlich langsamer", TT.text(e))
        e = asyncio.run(TT.messen(GgufArtig(41.0)))
        self.assertNotIn("⚠", TT.text(e))                                           # +2 % zur letzten
        self.assertEqual(3, len(TT.verlauf()))
        self.assertNotIn("vorher", TT.verlauf()[-1])

    def test_geschaetzt_ohne_motorwerte(self):
        e = asyncio.run(TT.messen(CloudArtig()))
        self.assertFalse(e["genau"])
        self.assertIsNone(e["lesen_tok_s"])
        self.assertGreater(e["schreiben_tok_s"], 0)
        self.assertEqual("example:cloud-model", e["modell"])
        self.assertIn("geschätzt", TT.text(e))
        self.assertNotIn("Lesen:", TT.text(e))

    def test_ohne_modell(self):
        with self.assertRaises(RuntimeError):
            asyncio.run(TT.messen(None))

    def test_datei_bleibt_klein(self):
        with mock.patch.object(TT, "DATEI_MAX", 300):
            for _ in range(6):
                asyncio.run(TT.messen(GgufArtig()))
        self.assertLess(len(TT.verlauf()), 6)

    def test_feste_aufgaben(self):
        self.assertEqual(TT.lang_aufgabe(), TT.lang_aufgabe())


class Oberflaeche(unittest.TestCase):
    def test_knopf_und_ergebnis(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        import control_fenster as CF
        import kontrollzentrum as KZ
        gesendet = []
        f = CF.ControlFenster(mock.MagicMock(senden=gesendet.append))
        self.addCleanup(f.deleteLater)
        f._ereignis({"t": "stand", "name": "Test", "baum": KZ.baum(), "modus": "favoriten", "favoriten": []})
        f.gesundheit.tempo.click()
        self.assertEqual({"op": "tempotest"}, gesendet[-1])
        f._ereignis({"t": "tempotest_laeuft"})
        self.assertFalse(f.gesundheit.tempo.isEnabled())
        f._ereignis({"t": "tempotest", "text": "⏱ test · 3 s", "ok": True})
        self.assertTrue(f.gesundheit.tempo.isEnabled())
        self.assertEqual("⏱ test · 3 s", f.gesundheit.tempo_text.text())

    def test_sitzung_kennt_den_auftrag(self):
        quelle = (ROOT / "Hauptprogramm" / "main_dienste.py").read_text(encoding="utf-8")
        self.assertIn('"tempotest": tempotest', quelle)
        self.assertIn("TT.messen(ctx.backend)", quelle)


def tearDownModule():
    try:
        import qt_testhilfe
        qt_testhilfe.aufraeumen()
    except Exception:
        pass


if __name__ == "__main__":
    unittest.main()
