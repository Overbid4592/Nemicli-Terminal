"""🎤 Zuhören: Aufnahme (winmm nachgestellt), Modell finden, Umwandeln, Speicher räumen, Gespräch (/voice call).

python -m unittest tests.test_gehoer
"""
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for d in ("", "tests", "core", "tools", "engines", "ui"):
    if str(ROOT / d) not in sys.path:
        sys.path.insert(0, str(ROOT / d))

import gehoer as G   # noqa: E402


class Winmm:
    """Füllt jeden eingereihten Puffer sofort, höchstens `voll` Stück; danach bleibt einer angefangen."""

    def __init__(self, voll=3, code=0):
        self.voll, self.code, self.rufe, self.n = voll, code, [], 0

    def waveInOpen(self, *a):
        self.rufe.append("auf")
        return self.code

    def waveInAddBuffer(self, griff, kopf, gross):
        k = kopf._obj
        k.dwFlags &= ~G._FERTIG
        if self.n < self.voll:
            G.ctypes.memset(k.lpData, self.n + 1, k.dwBufferLength)
            k.dwBytesRecorded, k.dwFlags = k.dwBufferLength, k.dwFlags | G._FERTIG
        elif self.n == self.voll:
            G.ctypes.memset(k.lpData, 99, 10)
            k.dwBytesRecorded = 10
        self.n += 1
        return 0

    def waveInPrepareHeader(self, *a): return 0
    def waveInUnprepareHeader(self, *a): return 0
    def waveInStart(self, *a): return 0
    def waveInReset(self, *a): return 0

    def waveInClose(self, *a):
        self.rufe.append("zu")
        return 0


class AufnahmeTests(unittest.TestCase):
    def test_reihenfolge_und_mikrofon_wieder_zu(self):
        w = Winmm()
        with mock.patch.object(G, "_winmm", lambda: w):
            a = G.Aufnahme()
            a.start()
            pcm = a.ende()
        self.assertEqual(bytes([1]) * G._STUECK + bytes([2]) * G._STUECK + bytes([3]) * G._STUECK + bytes([99]) * 10, pcm)
        self.assertEqual(["auf", "zu"], w.rufe)

    def test_ohne_mikrofon(self):
        with mock.patch.object(G, "_winmm", lambda: Winmm(code=2)):
            with self.assertRaisesRegex(RuntimeError, "Kein Mikrofon"):
                G.Aufnahme().start()


class ModellTests(unittest.TestCase):
    def test_finden_nur_whisper(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(G, "_wurzeln", lambda: [Path(t)]):
            for name, art in (("a", "llama"), ("b", "whisper")):
                (Path(t) / name).mkdir()
                (Path(t) / name / "config.json").write_text(json.dumps({"model_type": art}), encoding="utf-8")
            self.assertIsNone(G.finden())                       # Gewichte fehlen noch
            (Path(t) / "b" / "model.safetensors").write_bytes(b"x")
            self.assertEqual("b", G.finden().name)

    def test_kurz_und_still_laedt_nichts(self):
        with mock.patch.object(G, "laden", side_effect=AssertionError("geladen")):
            self.assertEqual("", G.umwandeln(b"\x00\x20" * 1000))
            self.assertEqual("", G.umwandeln(bytes(G.RATE * 4)))

    def test_bild_raeumt_nur_die_karte(self):
        with mock.patch.object(G, "_modell", ("m", "p", "cpu")):
            self.assertFalse(G.gpu_freigeben())
            self.assertTrue(G.geladen())
        with mock.patch.object(G, "_modell", ("m", "p", "cuda")), mock.patch.object(G, "_cache_leeren"):
            self.assertTrue(G.gpu_freigeben())
            self.assertFalse(G.geladen())


def ton(pegel, stuecke=1):
    return int(pegel * 32768).to_bytes(2, "little", signed=True) * (G._STUECK // 2) * stuecke


class HorcherTests(unittest.TestCase):
    def test_satz_mit_vorlauf_und_pause(self):
        h = G.Horcher()
        self.assertIsNone(h.hoeren(ton(0.001, 20)))
        self.assertFalse(h.spricht)
        self.assertIsNone(h.hoeren(ton(0.1, 10) + ton(0.001, 5) + ton(0.1, 5)))     # kurze Pause trennt nicht
        self.assertTrue(h.spricht)
        satz = h.hoeren(ton(0.001, 12))
        self.assertEqual(3 + 20 + 10, len(satz) // G._STUECK)
        self.assertFalse(h.spricht)

    def test_klopfen_und_rauschen(self):
        h = G.Horcher()
        self.assertIsNone(h.hoeren(ton(0.001, 20) + ton(0.2, 2) + ton(0.001, 15)))
        self.assertFalse(h.spricht)
        h = G.Horcher()
        h.hoeren(ton(0.001, 5) + ton(0.012, 60))                                    # Lüfter: wird zum Grundrauschen
        h.hoeren(ton(0.001, 12))
        h.hoeren(ton(0.012, 60))
        self.assertIsNone(h.hoeren(ton(0.012, 5)))


class GespraechTests(unittest.TestCase):
    def _fuehren(self, saetze, frei=lambda: True):
        folge, raus, staende, offen = iter(saetze), [], [], []
        ende = G.threading.Event()

        class Mikro:
            def start(self): offen.append(1)
            def nehmen(self): return b""
            def ende(self): offen.append(-1)

        horcher = mock.Mock(spricht=True)
        horcher.hoeren.return_value = b"satz"
        with mock.patch.object(G, "Aufnahme", Mikro), mock.patch.object(G, "Horcher", return_value=horcher), \
                mock.patch.object(G, "umwandeln", side_effect=lambda pcm: next(folge)), \
                mock.patch.object(ende, "wait", side_effect=lambda s: ende.is_set()):
            grund = G.gespraech(ende, frei, staende.append, raus.append)
        self.assertEqual(0, sum(offen))                                             # jedes Mikrofon wieder zu
        return grund, raus, staende

    def test_saetze_und_auflegen(self):
        grund, raus, staende = self._fuehren(["Hallo.", "", "/exit bitte", "Untertitel der Amara.org-Community",
                                              "Ich will nicht auflegen.", "Auflegen."])
        self.assertEqual("aufgelegt", grund)
        self.assertEqual(["Hallo.", "exit bitte", "Ich will nicht auflegen."], raus)
        self.assertIn("schreibt", staende)

    def test_mikrofon_nur_wenn_frei(self):
        n = [0]

        def frei():
            n[0] += 1
            return n[0] > 20
        with mock.patch.object(G.Aufnahme, "start", side_effect=AssertionError):
            self.assertEqual([], self._fuehren(["Tschüss!"], frei)[1])
        self.assertGreaterEqual(n[0], 25)


class TerminalTests(unittest.TestCase):
    def _schirm(self):
        import screen_tx as S
        s = S.Screen.__new__(S.Screen)
        s.busy, s._modal, s._gespraech, s._mikro, s._practicing = False, None, None, "", False
        s._aufgaben_offen = False
        s._in_oberflaeche = lambda fn, *a: fn(*a)
        return s

    def test_rueckfrage_beantwortet_nie_das_mikrofon(self):
        s = self._schirm()
        s._abschicken = mock.Mock()
        s._modal = "review"
        s._gespraech_satz("ja")
        s._abschicken.assert_not_called()
        s._modal = None
        s._gespraech_satz("ja")
        s._abschicken.assert_called_once_with("ja")

    def test_esc_unterbricht_erst_und_legt_dann_auf(self):
        s = self._schirm()
        s._gespraech = G.threading.Event()
        st = types.SimpleNamespace(an=True)
        st.spricht = lambda: st.an
        st.stopp = lambda: setattr(st, "an", False)
        with mock.patch.dict(sys.modules, {"stimme": st}):
            s._on_escape()
            self.assertFalse(s._gespraech.is_set())
            s._on_escape()
            self.assertTrue(s._gespraech.is_set())

    def test_gruener_punkt_folgt_dem_mikrofon(self):
        import screen_tx as S
        import terminal_fenster as TF
        s, raus = self._schirm(), []
        with mock.patch.object(S, "_fenster_melden", raus.append):
            for stand in ("wartet", "hoert", "hoert", "spricht", "schreibt", ""):
                s._mikro_zeigen(stand)
        self.assertEqual(["mikro=1", "mikro=2", "mikro=2", "mikro=1", "mikro=0"], raus)
        self.assertEqual(("mikro", "2"), TF.steuer_wert(raus[1]))
        self.assertIsNone(TF.steuer_wert("mikro=3"))

    def test_controllcenter_hat_knoepfe_nur_fuer_den_nutzer(self):
        import kontrollzentrum as KZ
        zusaetze = [a["zusatz"] for a in KZ.eintrag("/voice")["auswahl"]]
        self.assertIn("call", zusaetze)
        self.assertIn("modell", zusaetze)
        for z in ("call", "gespräch", "modell"):
            self.assertTrue(KZ.zusatz_gesperrt("/voice", z), z)
        self.assertFalse(KZ.zusatz_gesperrt("/voice", "knopf"))

    def test_ohne_hoermodell_startet_nichts(self):
        s = self._schirm()
        import ui
        with mock.patch.object(G, "finden", return_value=None), mock.patch.object(ui, "warn") as warnung:
            s.gespraech_umschalten()
        self.assertIsNone(s._gespraech)
        self.assertIn("Hörmodell", warnung.call_args[0][0])

    def test_ende_stellt_die_stimme_zurueck(self):
        import stimme
        import ui
        s = self._schirm()
        s._gespraech = ende = G.threading.Event()
        with mock.patch.object(G, "gespraech", side_effect=RuntimeError("Kein Mikrofon")), \
                mock.patch.object(G, "vorladen"), mock.patch.object(ui, "warn") as warnung, \
                mock.patch.object(stimme, "verfuegbar", return_value=True):
            stimme.gespraech_setzen(True)
            self.assertEqual("an", stimme.modus())
            s._gespraech_faden(ende)
        self.assertFalse(stimme.im_gespraech())
        self.assertIsNone(s._gespraech)
        self.assertIn("Kein Mikrofon", warnung.call_args[0][0])


if __name__ == "__main__":
    unittest.main()
