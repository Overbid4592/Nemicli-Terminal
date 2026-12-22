"""Hintergrund-Anzeige: gemeinsames Register (Shell, Downloads, Modell laden, Werkzeuge), Kopfzeile der Eingabe,
Liste unter der Eingabe (↓ oder Klick), Shell nebenher mit eigenem Halt-Schalter."""
import asyncio
import contextvars
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import hintergrund as H     # noqa: E402


class _Leer(unittest.TestCase):
    def setUp(self):
        H._test_reset()
        self.addCleanup(H._test_reset)


class RegisterTests(_Leer):
    def test_eine_shell_heisst_1_shell(self):
        H.anmelden("shell", "⚙ pytest")
        self.assertEqual([("⚙", "1 Shell")], H.zusammenfassung())

    def test_mehrere_einer_art_werden_gezaehlt(self):
        H.anmelden("download", "📦 a.gguf")
        H.anmelden("download", "📦 b.gguf")
        self.assertEqual([("📦", "2 Downloads")], H.zusammenfassung())

    def test_download_mit_prozent(self):
        nr = H.anmelden("download", "📦 modell.gguf")
        H.fortschritt(nr, 0.43, "lädt 1,2 GB von 2,8 GB")
        self.assertEqual([("📦", "modell.gguf 43 %")], H.zusammenfassung())
        self.assertEqual(["lädt 1,2 GB von 2,8 GB"], H.liste()[0]["zeilen"])

    def test_fertig_steht_kurz_da(self):
        nr = H.anmelden("download", "📦 modell.gguf")
        H.abmelden(nr, True, "geladen")
        jetzt = time.time()
        self.assertEqual([("✅", "modell.gguf fertig")], H.zusammenfassung(jetzt))
        self.assertEqual([], H.zusammenfassung(jetzt + H.FERTIG_SICHTBAR_S + 1))

    def test_fehler_bleibt_bis_die_liste_ihn_zeigt(self):
        nr = H.anmelden("download", "📦 modell.gguf")
        H.abmelden(nr, False, "OSError: weg")
        spaeter = time.time() + 3600
        self.assertEqual([("⚠", "modell.gguf gescheitert")], H.zusammenfassung(spaeter))
        H.gesehen()
        self.assertEqual([], H.zusammenfassung(spaeter))

    def test_mehrere_fertige_und_fehler_je_eine_plakette(self):
        for name in ("a.gguf", "b.gguf", "c.gguf"):
            H.abmelden(H.anmelden("download", f"📦 {name}"), False, "OSError")
        for name in ("d.gguf", "e.gguf"):
            H.abmelden(H.anmelden("download", f"📦 {name}"), True)
        self.assertEqual([("✅", "2 fertig"), ("⚠", "3 gescheitert")], H.zusammenfassung())

    def test_angehalten_ist_kein_fehler(self):
        nr = H.anmelden("download", "📦 modell.gguf")
        H.abmelden(nr, None, "angehalten")
        self.assertEqual([], H.zusammenfassung(time.time() + 3600))
        self.assertEqual("angehalten", H.liste()[0]["zustand"])

    def test_anhalten_ruft_den_abbruch_der_arbeit(self):
        stopp = threading.Event()
        nr = H.anmelden("download", "📦 modell.gguf", abbrechen=stopp.set)
        self.assertTrue(H.liste()[0]["anhaltbar"])
        self.assertIn("hält", H.anhalten(nr))
        self.assertTrue(stopp.is_set())
        self.assertFalse(H.liste()[0]["anhaltbar"])

    def test_ki_darf_downloads_anhalten_und_sehen(self):
        nr = H.anmelden("download", "📦 modell.gguf", abbrechen=lambda: None)
        self.assertIn("modell.gguf", H.uebersicht("figur"))
        self.assertIn(f"#{nr}", H.anhalten(None, "figur"))

    def test_liste_laufende_zuerst(self):
        a = H.anmelden("download", "📦 alt.gguf")
        H.abmelden(a, True)
        b = H.anmelden("shell", "⚙ pytest")
        self.assertEqual([b, a], [e["nr"] for e in H.liste()])
        self.assertEqual(["⚙", "✅"], [e["symbol"] for e in H.liste()])

    def test_gpu_hinweis_nur_bei_gpu_werkzeugen(self):
        H.anmelden("download", "📦 modell.gguf")
        H.anmelden("modell", "🧠 modell")
        self.assertEqual("", H.prompt_hinweis())
        self.assertIsNone(H.plakette())

    def test_shell_der_ki_steht_im_prompt(self):
        nr = H.anmelden("shell", "⚙ pytest")
        H._AUFGABEN[nr]["ki"] = True
        text = H.prompt_hinweis()
        self.assertIn("Shell-Befehle laufen nebenher", text)
        self.assertNotIn("Grafikkarte", text)

    def test_alte_eintraege_ohne_neue_felder(self):
        H._AUFGABEN[7] = {"nr": 7, "tool": "bild_serie", "titel": "🎨 male deine Serie", "start": 0, "ende": None}
        with mock.patch.object(H, "_fortschritt", return_value="Serie: Bild 2/6 · noch 1:43"):
            self.assertEqual([("🎨", "Serie 2/6 · noch 1:43")], H.zusammenfassung())
            self.assertEqual("2/6", H.liste()[0]["anteil"])

    def test_aus_vielen_faeden(self):
        def arbeit():
            for _ in range(50):
                nr = H.anmelden("download", "📦 x")
                H.fortschritt(nr, 0.5, "z")
                H.abmelden(nr, True)
        faeden = [threading.Thread(target=arbeit) for _ in range(4)]
        for f in faeden:
            f.start()
        for _ in range(200):
            H.zusammenfassung()
            H.liste()
        for f in faeden:
            f.join()
        self.assertEqual(200, H._NAECHSTE[0] - 1)


class ShellNebenherTests(_Leer):
    def _als_aufgabe(self, argv, ordner, halt_nach=None):
        import actions
        nr = H.anmelden("shell", "⚙ test")
        e = H._AUFGABEN[nr]
        if halt_nach is not None:
            threading.Timer(halt_nach, e["halt"].set).start()
        kontext = contextvars.copy_context()
        kontext.run(H.AKTUELL.set, e)
        return e, kontext.run(actions._powershell, argv, ordner)

    def test_ausgabe_landet_in_der_aufgabe_nicht_in_der_live_anzeige(self):
        import actions
        with tempfile.TemporaryDirectory() as d:
            e, r = self._als_aufgabe([sys.executable, "-c", "print('eins'); print('zwei')"], Path(d))
        self.assertEqual(0, r.returncode)
        self.assertEqual(["eins", "zwei"], e["zeilen"])
        self.assertIsNone(actions.befehl_status())

    def test_halt_beendet_nur_diesen_befehl(self):
        import actions
        actions._BEFEHL_STOPP.clear()
        with tempfile.TemporaryDirectory() as d:
            beginn = time.monotonic()
            with self.assertRaises(subprocess.TimeoutExpired):
                self._als_aufgabe([sys.executable, "-c", "import time; time.sleep(60)"], Path(d), halt_nach=0.5)
        self.assertLess(time.monotonic() - beginn, 20)
        self.assertFalse(actions._BEFEHL_STOPP.is_set())

    def test_esc_im_vordergrund_haelt_die_hintergrund_shell_nicht_an(self):
        import actions
        actions._BEFEHL_STOPP.set()                      # Esc im Vordergrund
        self.addCleanup(actions._BEFEHL_STOPP.clear)
        with tempfile.TemporaryDirectory() as d:
            e, r = self._als_aufgabe([sys.executable, "-c", "import time; time.sleep(0.5); print('fertig')"],
                                     Path(d))
        self.assertEqual(0, r.returncode)
        self.assertEqual(["fertig"], e["zeilen"])


class DownloadTests(_Leer):
    def _datei(self):
        return type("Datei", (), {"name": "m.gguf"})()

    def test_download_meldet_sich_an_und_ab(self):
        import hfladen

        def falsch_laden(repo, datei, ordner, fortschritt, stopp, session, revision):
            fortschritt("lade", 50, 100)
            return Path(ordner) / datei.name
        with mock.patch.object(hfladen, "_laden", side_effect=falsch_laden):
            hfladen.laden("repo/x", self._datei(), Path("."), lambda *a: None, threading.Event())
        e = H.liste()[0]
        self.assertEqual(("✅", "fertig", "50 %"), (e["symbol"], e["zustand"], e["anteil"]))
        self.assertTrue(e["zeilen"][-1].startswith("lädt "), e["zeilen"])

    def test_abbruch_ist_angehalten_fehler_ist_gescheitert(self):
        import hfladen
        with mock.patch.object(hfladen, "_laden", side_effect=hfladen.Abbruch()):
            with self.assertRaises(hfladen.Abbruch):
                hfladen.laden("repo/x", self._datei(), Path("."), lambda *a: None, threading.Event())
        with mock.patch.object(hfladen, "_laden", side_effect=OSError("Netz weg")):
            with self.assertRaises(OSError):
                hfladen.laden("repo/x", self._datei(), Path("."), lambda *a: None, threading.Event())
        self.assertEqual(["gescheitert", "angehalten"], [e["zustand"] for e in H.liste()])

    def test_anhalten_aus_der_liste_setzt_den_stopp_des_downloads(self):
        import hfladen
        stopp = threading.Event()

        def wartet(repo, datei, ordner, fortschritt, stopp_, session, revision):
            H.anhalten(H.liste()[0]["nr"])
            self.assertTrue(stopp_.is_set())
            raise hfladen.Abbruch()
        with mock.patch.object(hfladen, "_laden", side_effect=wartet):
            with self.assertRaises(hfladen.Abbruch):
                hfladen.laden("repo/x", self._datei(), Path("."), lambda *a: None, stopp)
        self.assertTrue(stopp.is_set())


class OberflaecheTests(_Leer):
    def test_pfeil_runter_klappt_die_liste_auf_und_zu(self):
        import ui
        import screen_tx

        class Ctx:
            backend = None
            model = "ollama_cloud:x"

            def sync_session(self):
                pass

        nr = H.anmelden("shell", "⚙ pytest tests")
        H.fortschritt(nr, zeile="collected 12 items")

        async def go():
            sc = screen_tx.Screen()
            sc.install()
            try:
                sc.ctx, sc.handler = Ctx(), None
                sc.session_state = {"model": "ollama_cloud:x", "tokens": 0}
                app = screen_tx._NemiApp(sc)
                sc.app = app
                async with app.run_test(size=(120, 30)) as pilot:
                    await pilot.pause(0.3)
                    kopf = sc._composer_header().plain
                    self.assertIn("1 Shell", kopf)
                    self.assertIn("↓", kopf)
                    await pilot.press("down")
                    await pilot.pause(0.3)
                    self.assertTrue(sc._aufgaben_offen)
                    self.assertIn("pytest tests", sc._aufgaben_stand)
                    await pilot.press("enter")                   # Details: letzte Zeilen
                    await pilot.pause(0.3)
                    self.assertIn("collected 12 items", sc._aufgaben_stand)
                    self.assertEqual("", sc._input.text)         # Enter hat nichts gesendet
                    await pilot.press("up")                      # ganz oben: zurück in die Eingabe
                    await pilot.pause(0.2)
                    self.assertFalse(sc._aufgaben_offen)
                    sc.aufgaben_umschalten()                     # wie ein Klick auf die Kopfzeile
                    await pilot.pause(0.2)
                    self.assertTrue(sc._aufgaben_offen)
                    await pilot.press("escape")
                    await pilot.pause(0.2)
                    self.assertFalse(sc._aufgaben_offen)
                    app.exit()
            finally:
                sc.uninstall() if hasattr(sc, "uninstall") else None

        asyncio.run(go())

    def test_tippen_bei_offener_liste_gehoert_wieder_der_eingabe(self):
        """Nach dem Tippen sendet Enter, und Entf löscht ein Zeichen statt nach dem Anhalten zu fragen."""
        import screen_tx

        class Ctx:
            backend = None
            model = "ollama_cloud:x"

            def sync_session(self):
                pass

        H.anmelden("shell", "⚙ pytest tests")

        async def go():
            sc = screen_tx.Screen()
            sc.install()
            try:
                sc.ctx, sc.handler = Ctx(), None
                sc.session_state = {"model": "ollama_cloud:x", "tokens": 0}
                app = screen_tx._NemiApp(sc)
                sc.app = app
                async with app.run_test(size=(120, 30)) as pilot:
                    await pilot.pause(0.3)
                    with mock.patch.object(sc, "_submit") as senden, \
                            mock.patch.object(sc, "_aufgabe_anhalten_fragen") as fragen:
                        await pilot.press("down")
                        self.assertTrue(sc._aufgaben_offen)
                        await pilot.press("h", "i", "enter")
                        senden.assert_called_once()
                        self.assertFalse(sc._aufgaben_offen)
                        sc.aufgaben_umschalten()
                        self.assertTrue(sc._aufgaben_offen)
                        await pilot.press("enter")               # Entwurf unverändert: Enter zeigt nur Details
                        senden.assert_called_once()
                        self.assertTrue(sc._aufgaben_details)
                        await pilot.press("x", "left", "delete")
                        fragen.assert_not_called()
                        self.assertEqual("hi", sc._input.text)
                    app.exit()
            finally:
                sc.uninstall() if hasattr(sc, "uninstall") else None

        asyncio.run(go())

    def test_ohne_aufgaben_bleibt_pfeil_runter_wie_bisher(self):
        import screen_tx

        class Ctx:
            backend = None
            model = "ollama_cloud:x"

            def sync_session(self):
                pass

        async def go():
            sc = screen_tx.Screen()
            sc.install()
            try:
                sc.ctx, sc.handler = Ctx(), None
                sc.session_state = {"model": "ollama_cloud:x", "tokens": 0}
                app = screen_tx._NemiApp(sc)
                sc.app = app
                async with app.run_test(size=(120, 30)) as pilot:
                    await pilot.pause(0.2)
                    self.assertNotIn("↓", sc._composer_header().plain)
                    await pilot.press("down")
                    await pilot.pause(0.2)
                    self.assertFalse(sc._aufgaben_offen)
                    app.exit()
            finally:
                sc.uninstall() if hasattr(sc, "uninstall") else None

        asyncio.run(go())


class TaskleistenStand(unittest.TestCase):
    def setUp(self):
        H._test_reset()
        self.addCleanup(H._test_reset)
        p = mock.patch.object(H, "_fortschritt", return_value="")
        self.bild = p.start()
        self.addCleanup(p.stop)

    def test_verlauf(self):
        self.assertEqual("aus", H.balken())
        a, b = H.anmelden("download", "a.gguf"), H.anmelden("shell", "tests")
        self.assertEqual("laeuft", H.balken())
        H.fortschritt(a, 0.43)
        self.assertEqual("43", H.balken())
        c = H.anmelden("download", "b.gguf")
        H.fortschritt(c, 0.1)
        self.assertEqual("10", H.balken())                      # die am weitesten zurück ist
        for nr in (a, b, c):
            H.abmelden(nr)
        self.assertEqual("fertig", H.balken())
        self.assertEqual("aus", H.balken(H.time.time() + H.FERTIG_SICHTBAR_S + 1))

    def test_fehler_bis_gesehen_angehalten_ist_keiner(self):
        H.abmelden(H.anmelden("download", "a"), ok=None)
        self.assertEqual("aus", H.balken())
        H.abmelden(H.anmelden("download", "b"), ok=False)
        self.assertEqual("fehler", H.balken())
        H.gesehen()
        self.assertEqual("aus", H.balken())

    def test_malen_im_vordergrund(self):
        self.bild.return_value = "Bild: Schritt 2/8"
        self.assertEqual("25", H.balken())
        self.bild.return_value = "starte …"
        self.assertEqual("laeuft", H.balken())


if __name__ == "__main__":
    unittest.main()
