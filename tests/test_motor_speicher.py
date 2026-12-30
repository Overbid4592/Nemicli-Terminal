"""Voller Grafikspeicher schaltet Kernel und Graphen nur vorübergehend ab; Rücksprung im Ringpuffer.
Ohne GPU und ohne Modelldatei.

python -m unittest tests.test_motor_speicher
"""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import torch  # noqa: E402

from ggufengine import cudakern, mmvq  # noqa: E402
from ggufengine.engine import Engine  # noqa: E402
from ggufengine.models import common as C  # noqa: E402
from ggufengine.models.gemma4 import Gemma4Model  # noqa: E402

VOLL = torch.cuda.OutOfMemoryError("Speicher voll")


class Kernel(unittest.TestCase):
    def test_rueckgabewert(self):
        cudakern.modul_pruefen(0)
        with self.assertRaises(cudakern._SpeicherVoll):
            cudakern.modul_pruefen(2)
        with self.assertRaises(cudakern._ImageKaputt):
            cudakern.modul_pruefen(200)

    def _holen(self, modul, fehler):
        """(erster Versuch, zweiter sofort, dritter nach der Wartezeit, Zahl der Übersetzungen)"""
        geraet, uhr = torch.device("cuda", 0), [1000.0]
        bauen = mock.Mock(side_effect=[fehler, {"ok": True}])
        args = (geraet, "Q8_0") if modul is cudakern else (geraet,)
        with mock.patch.object(modul, "_uebersetzen", bauen), mock.patch.dict(modul._MODULE, clear=True), \
                mock.patch.dict(modul._KNAPP, clear=True), \
                mock.patch.object(modul, "time", NS(monotonic=lambda: uhr[0])):
            erster, zweiter = modul._funktionen(*args), modul._funktionen(*args)
            uhr[0] += cudakern.KNAPP_WARTEN_S + 1
            return erster, zweiter, modul._funktionen(*args), bauen.call_count

    def test_voller_speicher_nur_vorerst(self):
        for modul in (cudakern, mmvq):
            for fehler in (VOLL, cudakern._SpeicherVoll("voll")):
                self.assertEqual((None, None, {"ok": True}, 2), self._holen(modul, fehler))

    def test_andere_fehler_bleiben(self):
        for modul in (cudakern, mmvq):
            self.assertEqual((None, None, None, 1), self._holen(modul, RuntimeError("NVRTC")))


class Graphen(unittest.TestCase):
    def setUp(self):
        for name in ("current_stream", "set_stream"):
            p = mock.patch.object(torch.cuda, name, lambda *a: None)
            p.start()
            self.addCleanup(p.stop)
        self.g = C.GraphDecoder(NS(device=torch.device("cpu"), _run=lambda tok, pos, kv_len: tok + pos), 1024)

    def test_voller_speicher_sperrt_nur_den_abschnitt(self):
        with mock.patch.object(self.g, "_capture", side_effect=VOLL) as aufnahme:
            self.assertEqual(8, int(self.g(3, 5)))
            self.assertEqual(9, int(self.g(3, 6)))
            self.assertEqual(1, aufnahme.call_count)                 # nicht bei jedem Token neu
            self.assertFalse(self.g.einzeln_aus)
            self.g(3, 300)                                           # nächster Abschnitt: neuer Versuch
            self.assertEqual(2, aufnahme.call_count)
            self.assertIsNone(self.g.mehrere([1, 2], 0))
            self.assertIsNone(self.g.mehrere([1, 2], 0))
            self.assertEqual(3, aufnahme.call_count)
            self.assertFalse(self.g.mehrere_aus)
            self.g.leeren()                                          # Speicher neu verteilt
            self.g(3, 5)
            self.assertEqual(4, aufnahme.call_count)

    def test_andere_fehler_schalten_ab(self):
        with mock.patch.object(self.g, "_capture", side_effect=RuntimeError("nicht aufnehmbar")):
            self.assertEqual(8, int(self.g(3, 5)))
            self.assertIsNone(self.g.mehrere([1, 2], 0))
        self.assertTrue(self.g.einzeln_aus and self.g.mehrere_aus)


class Ringpuffer(unittest.TestCase):
    def _engine(self, gelesen):
        ring = C.RingKVCache(1, 2, 8, "cpu", torch.float32)
        modell = Gemma4Model.__new__(Gemma4Model)
        modell.layers = [NS(has_kv=True, cache=ring), NS(has_kv=False, cache=ring)]
        e = Engine.__new__(Engine)
        e.model, e._mrope, e._checkpoint, e._vorrat = modell, False, None, []
        e.reset = mock.Mock()
        e._keys = e._history = e._own = list(range(gelesen))
        for ab in range(0, gelesen, C.PREFILL_CHUNK):
            self._schreiben(ring, ab, min(gelesen, ab + C.PREFILL_CHUNK))
        return e, ring

    def _schreiben(self, ring, von, bis):
        n = bis - von
        ring.write(torch.zeros(n, 1, 2), torch.zeros(n, 1, 2), torch.arange(von, bis))

    def test_zweiter_ruecksprung_zaehlt_ab_dem_hoechsten_platz(self):
        e, ring = self._engine(1000)
        self.assertEqual(600, e._resume(list(range(600)) + [-1, -1]))
        self._schreiben(ring, 600, 602)
        e._keys = list(range(600)) + [-1, -1]
        # nur 202 Plätze hinter dem Verlauf, aber 600 hinter der höchsten Position: Fenster überschrieben
        self.assertEqual(0, e._resume(list(range(400)) + [-2]))
        e.reset.assert_called_once()

    def test_kurzer_ruecksprung_bleibt(self):
        e, _ = self._engine(700)
        self.assertEqual(500, e._resume(list(range(500)) + [-1]))
        e.reset.assert_not_called()


if __name__ == "__main__":
    unittest.main()
