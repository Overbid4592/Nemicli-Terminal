"""Einlese-Speicher: Balken (Farbe, Füllung, Aufschrift), GPU-Platz, Werkzeug und Befehl."""
import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("", "core", "engines", "tools", "ui"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import actions      # noqa: E402
import commands     # noqa: E402
import einlesen     # noqa: E402
import hintergrund  # noqa: E402
import indexdb      # noqa: E402
import main as MD   # noqa: E402
import memory       # noqa: E402
import modes        # noqa: E402
import pricing      # noqa: E402


class Balken(unittest.TestCase):
    def test_farben(self):
        for token, farbe in ((0, einlesen.GRUEN), (249_999, einlesen.GRUEN), (250_000, einlesen.ORANGE),
                             (399_999, einlesen.ORANGE), (400_000, einlesen.DUNKELROT), (900_000, einlesen.DUNKELROT)):
            self.assertEqual(einlesen.farbe(token), farbe, token)

    def test_fuellung_in_halben_zellen(self):
        z = einlesen.ZELLEN
        self.assertEqual(einlesen.halbe(0), 0)
        self.assertEqual(einlesen.halbe(10), 1)                    # schon wenig ist sichtbar
        self.assertEqual(einlesen.halbe(250_000), z)
        self.assertEqual(einlesen.halbe(500_000), 2 * z)
        self.assertEqual(einlesen.halbe(900_000), 2 * z)
        self.assertLess(einlesen.VOLL / (2 * z), 18_000)           # spätestens alle 18k ein sichtbarer Schritt
        self.assertNotEqual(einlesen.halbe(20_000), einlesen.halbe(40_000))

    def test_aufschrift_zeigt_den_stand(self):
        for token, text in ((300, "300 │ 500k"), (4_000, "4k │ 500k"), (74_239, "74k │ 500k"),
                            (521_291, "521k │ 500k")):
            z = einlesen.zeichen(token)
            self.assertEqual(len(z), einlesen.ZELLEN, token)
            self.assertEqual(z.strip(), text)
        self.assertEqual(einlesen.zeichen().strip(), "500k")

    def test_halbe_zelle_und_aufleuchten_sind_eigene_farben(self):
        for t in (20_000, 300_000, 450_000):
            self.assertNotIn(einlesen.halb(t), (einlesen.farbe(t), einlesen.LEER))
            self.assertNotEqual(einlesen.hell(einlesen.farbe(t)), einlesen.farbe(t))

    def test_bild_wie_im_kontext(self):
        self.assertEqual(einlesen.BILD_TOKEN, pricing.IMG_TOKENS)

    def test_kurz(self):
        self.assertEqual(einlesen.kurz(42_300), "42k von 500k")


class Statuszeile(unittest.TestCase):
    def _zeile(self, token, breite=150):
        import screen_tx
        s = mock.MagicMock()
        s._terminal_width.return_value = breite
        s._modal, s.busy, s._practicing, s._practice_stopping = None, False, False, False
        s._kopie_zeichen, s.helfer_aktiv, s.bibliothekar_text, s.vollscan_text = 0, 0, "", ""
        s.speicher_token = token
        return screen_tx.Screen._composer_header(s)

    def _farben(self, zeile, token):
        i = zeile.plain.find(einlesen.zeichen(token))
        return [sp.style.bgcolor.name for sp in zeile.spans
                if i <= sp.start and sp.end <= i + einlesen.ZELLEN and sp.style.bgcolor]

    def test_farbe_und_fuellung(self):
        for token, farbe in ((100_000, einlesen.GRUEN), (300_000, einlesen.ORANGE), (425_000, einlesen.DUNKELROT)):
            zeile = self._zeile(token)
            self.assertIn(f"{round(token / 1000)}k │ 500k", zeile.plain)
            farben = self._farben(zeile, token)
            self.assertEqual(len(farben), einlesen.ZELLEN)
            halbe = einlesen.halbe(token)
            self.assertEqual(farben.count(farbe), halbe // 2, token)
            self.assertEqual(farben.count(einlesen.halb(token)), halbe % 2, token)

    def test_schritt_von_20k_ist_zu_sehen(self):
        self.assertNotEqual(self._farben(self._zeile(20_000), 20_000), self._farben(self._zeile(40_000), 40_000))

    def test_farbe_kommt_auf_dem_bildschirm_an(self):
        """Der Hintergrund der ganzen Zeile darf den Balken nicht übermalen: geprüft wird das Gerenderte."""
        from rich.console import Console
        token = 100_000
        zeile = self._zeile(token)
        farben = [seg.style.bgcolor.name for seg in zeile.render(Console(width=200, color_system="truecolor"))
                  for _ in seg.text if seg.style and seg.style.bgcolor]
        self.assertEqual(farben.count(einlesen.GRUEN), einlesen.halbe(token) // 2)
        self.assertIn(einlesen.LEER, farben)

    def test_aenderung_leuchtet_kurz_auf(self):
        import screen_tx
        s = mock.MagicMock()
        s.speicher_token = 20_000
        with mock.patch("screen_tx.time.monotonic", return_value=100.0):
            screen_tx.Screen.set_speicher(s, 24_000)
        self.assertEqual(100.0 + screen_tx.SPEICHER_BLITZ_S, s._speicher_blitz_bis)
        s._zeitgeber.assert_called_once_with(screen_tx.SPEICHER_BLITZ_S + 0.1, s._refresh_chrome)
        s._zeitgeber.reset_mock()
        screen_tx.Screen.set_speicher(s, 24_000)                     # gleich geblieben: kein Aufleuchten
        s._zeitgeber.assert_not_called()

    def test_ohne_modell_und_zu_schmal_kein_balken(self):
        self.assertNotIn("500k", self._zeile(None).plain)
        self.assertNotIn("500k", self._zeile(50_000, breite=50).plain)


class Hinweis(unittest.TestCase):
    def test_nennt_den_grund_und_passt_in_die_notiz(self):
        text = einlesen.hinweis(495_000, "nur 0.8 GB Grafikspeicher frei, nötig sind 1.5 GB")
        self.assertIn("0.8 GB", text)
        self.assertLessEqual(len(text), 300)                       # lernschleife.melden kürzt danach


class GpuPlatz(unittest.TestCase):
    def test_budget_entscheidet(self):
        with mock.patch.object(memory, "gpu_pause", return_value=False):
            with mock.patch.object(memory, "gpu_budget_mb", return_value=4096):
                self.assertEqual(memory.gpu_platz(), (True, ""))
            with mock.patch.object(memory, "gpu_budget_mb", return_value=800):
                kann, grund = memory.gpu_platz()
                self.assertFalse(kann)
                self.assertIn("0.8 GB", grund)
            with mock.patch.object(memory, "gpu_budget_mb", return_value=None):
                self.assertTrue(memory.gpu_platz()[0])             # nicht messbar: versuchen

    def test_beim_malen_nicht(self):
        with mock.patch.object(memory, "wird_gemalt", return_value=True):
            for gewuenscht in (False, True):
                self.assertEqual(memory.gpu_platz(gewuenscht), (False, "gerade wird gemalt"))

    def test_nach_dem_bild_haelt_die_ruhezeit_nur_den_automatischen_lauf_auf(self):
        with mock.patch.object(memory, "gpu_pause", return_value=True), \
                mock.patch.object(memory, "wird_gemalt", return_value=False), \
                mock.patch.object(memory, "gpu_budget_mb", return_value=4096):
            self.assertEqual(memory.gpu_platz(gewuenscht=True), (True, ""))
            kann, grund = memory.gpu_platz()
        self.assertFalse(kann)
        self.assertNotIn("gemalt", grund)

    def test_wird_gemalt_nur_waehrend_ein_bild_entsteht(self):
        import malsperre
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(malsperre, "ordner", lambda: Path(tmp)):
            self.assertFalse(memory.wird_gemalt())
            with malsperre.halten():
                self.assertTrue(memory.wird_gemalt())
            self.assertFalse(memory.wird_gemalt())

    def test_pause_beenden(self):
        with mock.patch.object(memory, "_gpu_pause_bis", float("inf")):
            with mock.patch.object(memory, "wird_gemalt", return_value=True):
                memory.pause_beenden()
                self.assertTrue(memory.gpu_pause())
            with mock.patch.object(memory, "wird_gemalt", return_value=False):
                memory.pause_beenden()
                self.assertFalse(memory.gpu_pause())


class NurGpu(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(memory, "NUR_GPU", True)
        p.start()
        self.addCleanup(p.stop)
        q = mock.patch.object(memory, "_encoder", None)
        q.start()
        self.addCleanup(q.stop)

    def test_waehlt_die_gpu(self):
        self.assertEqual(memory._geraet_waehlen(), "cuda")

    def test_weicht_nie_auf_die_cpu_aus(self):
        versuche = []

        def laden(ordner, device="cpu", **k):
            versuche.append(device)
            raise RuntimeError("CUDA out of memory")
        import embedder
        with mock.patch.object(embedder, "laden", laden), \
                mock.patch.object(memory, "modell_ordner", return_value=Path("x")), \
                mock.patch.object(memory, "_vram_deckeln"):
            self.assertIsNone(memory._get_encoder())
        self.assertEqual(versuche, ["cuda"])


class Werkzeug(unittest.TestCase):
    def setUp(self):
        einlesen.abholen()
        self.addCleanup(einlesen.abholen)

    def test_merkt_den_durchgang_vor(self):
        with mock.patch.object(einlesen, "stand", return_value=99_000):
            self.assertTrue(actions._gedaechtnis_einlesen({}).ok)
        self.assertTrue(einlesen.abholen())
        self.assertFalse(einlesen.abholen())

    def test_ohne_modell_nicht(self):
        with mock.patch.object(einlesen, "stand", return_value=None):
            self.assertFalse(actions._gedaechtnis_einlesen({}).ok)
        self.assertFalse(einlesen.abholen())

    def test_registriert_und_nach_netz_inhalt_mit_rueckfrage(self):
        self.assertIn("gedaechtnis_einlesen", actions.ACTIONS)
        self.assertIn("gedaechtnis_einlesen", actions._MEMORY_TOOLS)
        self.assertIn("gedaechtnis_einlesen", modes.MEMORY_TOOLS)


class Befehl(unittest.TestCase):
    def test_einlesen_ersetzt_den_takt(self):
        namen = set(commands.COMMANDS)
        self.assertIn("/einlesen", namen)
        self.assertNotIn("/embeddingtimer", namen)
        self.assertNotIn("/embeddingtimer", commands.menue_befehle())

    def test_immer_im_terminal(self):
        with mock.patch.object(commands, "_cfg", return_value={"befehle_terminal": "favoriten", "befehle_favoriten": []}):
            self.assertTrue(commands.im_terminal("/einlesen"))


class AufWunsch(unittest.TestCase):
    """/einlesen läuft auch direkt nach einem Bild, neben einer Antwort und nach einem Fehlversuch."""

    def setUp(self):
        self.laeufe, self.meldungen, self.malt = [], [], [False]

        async def bibliothekar(chat_id=None, alles=False, **k):
            self.laeufe.append((chat_id, alles))
        for p in (mock.patch.object(MD, "bibliothekar", bibliothekar),
                  mock.patch.object(MD.ui, "info", self.meldungen.append),
                  mock.patch.object(MD.ui, "TUI", mock.Mock(busy=True, _practicing=False)),
                  mock.patch.object(MD, "EINLESEN_WUNSCH_S", 0.01),
                  mock.patch.object(einlesen, "stand", return_value=43_000),
                  mock.patch.object(hintergrund, "gpu_belegt", return_value=None),
                  mock.patch.object(memory, "gpu_pause", return_value=True),
                  mock.patch.object(memory, "wird_gemalt", lambda: self.malt[0]),
                  mock.patch.object(memory, "gpu_budget_mb", return_value=4096),
                  mock.patch.dict(MD._BIB, {"task": None, "einlesen": None, "gewuenscht": False,
                                            "nicht_vor": float("inf"), "anlass": None, "chat": None})):
            p.start()
            self.addCleanup(p.stop)

    def test_direkt_nach_dem_bild(self):
        asyncio.run(MD._einlesen_starten(mock.Mock(current_chat=5)))
        self.assertEqual(self.laeufe, [(5, True)])
        self.assertFalse(any("Vorgemerkt" in m for m in self.meldungen))

    def test_waehrend_eines_bildes_startet_es_danach(self):
        self.malt[0] = True

        async def ablauf():
            await MD._einlesen_starten(mock.Mock(current_chat=5))
            await asyncio.sleep(0.1)
            self.assertEqual(self.laeufe, [])
            self.malt[0] = False
            await asyncio.wait_for(MD._BIB["einlesen"], 5)
        asyncio.run(ablauf())
        self.assertEqual(self.laeufe, [(5, True)])
        self.assertIn("gerade wird gemalt", self.meldungen[0])

    def test_ohne_wunsch_bleibt_die_ruhezeit(self):
        async def ablauf():
            MD.einlesen_vormerken(5)
            with mock.patch.object(einlesen, "stand", return_value=einlesen.AUTO_AB):
                await asyncio.sleep(0.1)
            MD._BIB["einlesen"].cancel()
        asyncio.run(ablauf())
        self.assertEqual(self.laeufe, [])

    def test_belegte_datenbank_verliert_den_auftrag_nicht(self):
        async def ablauf():
            with mock.patch.object(einlesen, "stand", side_effect=[OSError("database is locked"), 43_000, 43_000]):
                MD.einlesen_vormerken(5, gewuenscht=True)
                await asyncio.wait_for(MD._BIB["einlesen"], 5)
        asyncio.run(ablauf())
        self.assertEqual(self.laeufe, [(5, True)])

    def test_lokales_sprachmodell_macht_platz(self):
        import contextlib
        frei, folge = [False], []

        @contextlib.contextmanager
        def gpu_fuer_bild():
            frei[0] = True
            folge.append("in den RAM")
            yield
            folge.append("zurück")
        lokal = mock.Mock(_motor=("m", "g", object()), gpu_fuer_bild=gpu_fuer_bild)
        with mock.patch.dict(sys.modules, {"gguflokal": lokal}), \
                mock.patch.object(memory, "gpu_budget_mb", lambda: 4096 if frei[0] else 200), \
                mock.patch("bibkind.laufen", lambda *a: folge.append("Lauf") or {"n": 1}):
            self.assertTrue(MD._einlesen_frei()[0])
            self.assertEqual(MD._einlesen_laufen(5, True, None, False, gewuenscht=True), {"n": 1})
        self.assertEqual(folge, ["in den RAM", "Lauf", "zurück"])


if __name__ == "__main__":
    unittest.main()
