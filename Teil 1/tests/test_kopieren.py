"""Kopieren im Terminal: ohne die Umbrüche der Fensterbreite, Rechtsklick mit Markierung kopiert genau die
Markierung, Strg+Einfg kopiert (das eigene Fenster schickt es für Strg+C, das nie als Signal durchgehen darf)."""
import asyncio
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    sys.path.insert(0, str(ROOT / sub))

from rich.console import Console                  # noqa: E402
from rich.markdown import Markdown                # noqa: E402
from rich.panel import Panel                      # noqa: E402
from rich.table import Table                      # noqa: E402
from textual.geometry import Offset               # noqa: E402
from textual.selection import Selection           # noqa: E402

import ui                                         # noqa: E402
import screen_tx                                  # noqa: E402

SATZ = ("Das ist ein langer erster Absatz, der auf dem Schirm mehrfach umbricht, weil das Fenster schmal ist "
        "und die Zeile nicht reicht.")
TEXT = f"{SATZ}\n\nZweiter Absatz.\n\n- erster Punkt\n- zweiter Punkt mit etwas mehr Text, der ebenfalls umbricht"


def _render(renderable, breite: int) -> str:
    sio = io.StringIO()
    Console(file=sio, width=breite, color_system=None, force_terminal=False, legacy_windows=False,
            soft_wrap=False, highlight=False).print(renderable)
    return screen_tx._saeubern(sio.getvalue())


class OhneUmbrueche(unittest.TestCase):
    def test_absatz_bleibt_ganz_echte_umbrueche_bleiben(self):
        block = Panel(Markdown(TEXT))
        schmal, breit = _render(block, 40), _render(block, screen_tx.BREIT)
        self.assertGreater(schmal.count("\n"), breit.count("\n"))            # auf dem Schirm umbrochen
        text = screen_tx.umbrueche_entfernen(schmal, breit)
        self.assertIn(SATZ, text)                                            # ein Absatz = eine Zeile
        self.assertIn("\n\nZweiter Absatz.", text)
        self.assertIn("erster Punkt\n", text)
        self.assertIn("zweiter Punkt mit etwas mehr Text, der ebenfalls umbricht", text)

    def test_teil_mitten_im_satz(self):
        block = Panel(SATZ)
        schmal, breit = _render(block, 30), _render(block, screen_tx.BREIT)
        teil = schmal[schmal.index("erster"):schmal.index("schmal") + len("schmal")]
        self.assertIn("\n", teil)
        self.assertEqual("erster Absatz, der auf dem Schirm mehrfach umbricht, weil das Fenster schmal",
                         screen_tx.umbrueche_entfernen(teil, breit))

    def test_doppelt_vorkommend_nimmt_die_stelle_davor(self):
        zeile = "eins zwei drei vier fünf sechs sieben acht neun zehn"
        block = Panel(f"{zeile}\n\n{zeile}")
        schmal, breit = _render(block, 24), _render(block, screen_tx.BREIT)
        zweite = schmal[schmal.rindex("eins"):]
        vorher = len(screen_tx._kennung(schmal[:schmal.rindex("eins")]))
        self.assertEqual(zeile, screen_tx.umbrueche_entfernen(zweite, breit, vorher))

    def test_tabelle(self):
        """Bricht nur eine Spalte um, steht danach jede Zeile ganz da; brechen mehrere um (Zellen mischen sich
        auf dem Schirm), bleibt der Text, wie er ist."""
        t = Table("Name", "Beschreibung")
        t.add_row("A", "ein sehr langer Text in der Zelle, der in schmalen Fenstern umbricht")
        schmal, breit = _render(t, 30), _render(t, screen_tx.BREIT)
        self.assertIn("ein sehr langer Text in der Zelle, der in schmalen Fenstern umbricht",
                      screen_tx.umbrueche_entfernen(schmal, breit))
        t = Table("Links", "Rechts")
        t.add_row("links ein langer Text, der umbricht", "rechts ebenfalls ein langer Text, der umbricht")
        schmal, breit = _render(t, 30), _render(t, screen_tx.BREIT)
        self.assertEqual(schmal, screen_tx.umbrueche_entfernen(schmal, breit))

    def test_ohne_umbruch_unveraendert(self):
        self.assertEqual("kurz", screen_tx.umbrueche_entfernen("kurz", "ganz anders"))


class _Ctx:
    backend = None
    model = "ollama_cloud:x"

    def sync_session(self):
        pass


class ImTerminal(unittest.TestCase):
    def lauf(self, pruefung):
        async def go():
            sc = screen_tx.Screen()
            sc.install()
            try:
                ui.info("Kurze Zeile vorneweg")
                ui.info(SATZ + " " + SATZ)
                sc.ctx = _Ctx()
                sc.handler = None
                sc.session_state = {"model": "ollama_cloud:x", "tokens": 0}
                app = screen_tx._NemiApp(sc)
                sc.app = app
                with mock.patch.object(screen_tx, "_windows_clipboard") as ablage:
                    async with app.run_test(size=(60, 30)) as pilot:
                        await pilot.pause(0.3)
                        await pruefung(app, pilot, ablage)
                        app.exit()
            finally:
                sc.uninstall()
        asyncio.run(go())

    def _langer_block(self, app):
        return next(b for b in app.query(".block") if "langer erster" in b.klartext())

    def test_ganzer_block_ohne_bildschirm_umbrueche(self):
        async def pruefung(app, pilot, ablage):
            block = self._langer_block(app)
            self.assertGreater(block.klartext().strip().count("\n"), 1)        # auf dem Schirm umbrochen
            text = block.get_selection(Selection(None, None))[0]
            self.assertEqual("ℹ " + SATZ + " " + SATZ, text)
        self.lauf(pruefung)

    def test_rechtsklick_kopiert_genau_die_markierung(self):
        async def pruefung(app, pilot, ablage):
            block = self._langer_block(app)
            zeilen = block.klartext().split("\n")
            y = next(i for i, z in enumerate(zeilen) if "erster" in z)
            app.screen.selections = {block: Selection(Offset(zeilen[y].index("erster"), y),
                                                      Offset(len(zeilen[y + 1].rstrip()), y + 1))}
            erwartet = app.screen.get_selected_text()
            self.assertNotIn("\n", erwartet)
            ablage.reset_mock()
            await pilot.click(block, offset=(5, y), button=3)
            await pilot.pause(0.2)
            self.assertEqual([mock.call(erwartet)], ablage.call_args_list)       # nur die Markierung
            self.assertTrue(app.screen.selections)                               # sie bleibt sichtbar
            ablage.reset_mock()
            await pilot.press("ctrl+insert")                                     # Strg+Einfg kopiert auch
            await pilot.pause(0.1)
            self.assertEqual([mock.call(erwartet)], ablage.call_args_list)
        self.lauf(pruefung)

    def test_rechtsklick_ohne_markierung_kopiert_den_block(self):
        async def pruefung(app, pilot, ablage):
            block = self._langer_block(app)
            app.screen.clear_selection()
            ablage.reset_mock()
            await pilot.click(block, offset=(5, 1), button=3)
            await pilot.pause(0.2)
            self.assertEqual([mock.call("ℹ " + SATZ + " " + SATZ)], ablage.call_args_list)
        self.lauf(pruefung)


class EigenesFenster(unittest.TestCase):
    def test_strg_c_ohne_eigene_markierung_schickt_strg_einfg(self):
        import terminal_fenster as TF
        self.assertEqual(TF.taste_zu_folge("insert", strg=True), TF.STRG_EINFG)
        quelle = (ROOT / "ui" / "terminal_fenster.py").read_text(encoding="utf-8")
        teil = quelle[quelle.index("if strg and not alt and ev.key() == Qt.Key_C:"):][:700]
        self.assertIn("elif self.haupt:\n                    self._senden(STRG_EINFG)", teil)
        self.assertNotIn('"\\x03"', teil)                                       # nie als Abbruch-Signal


if __name__ == "__main__":
    unittest.main()
