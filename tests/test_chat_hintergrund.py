"""Verlauf im Terminal: geschriebene Nachrichten haben einen Hintergrund, Meldungen nicht; Kopieren und Mitrollen.

python -m unittest discover -s tests -p test_chat_hintergrund.py
"""
import asyncio
import io
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("tests", "engines", "tools", "core", "ui"):
    if str(ROOT / sub) not in sys.path:
        sys.path.insert(0, str(ROOT / sub))
import main_quelle  # noqa: E402,F401

import screen_tx  # noqa: E402
import ui         # noqa: E402
from rich.console import Console  # noqa: E402


def _gruende(renderable) -> set:
    con = Console(file=io.StringIO(), width=60, force_terminal=True, color_system="truecolor",
                  theme=ui._build_theme(ui.current_theme()))
    return {s.style.bgcolor.name if s.style and s.style.bgcolor else None
            for z in con.render_lines(renderable, pad=True) for s in z if s.text}


class Hintergrund(unittest.TestCase):
    def test_nutzer_und_ki_sind_verschieden_hinterlegt(self):
        with mock.patch.object(ui, "persona_name", return_value="Beispiel"), \
                mock.patch.object(ui, "_coding_an", return_value=False):
            self.assertEqual({ui.GRUND_NUTZER}, _gruende(ui.nutzer_block("Hallo [b]du[/b]")))
            self.assertEqual({ui.GRUND_KI}, _gruende(ui.assistant_panel("Hallo\n\n- eins\n- zwei")))
        with mock.patch.object(ui, "persona_name", return_value=ui.APP_NAME):
            self.assertEqual({ui.GRUND_KI_SACHLICH}, _gruende(ui.assistant_panel("Hallo")))

    def test_nutzertext_bleibt_woertlich(self):
        block = screen_tx._Block(ui.nutzer_block("a [b]b[/b]"))
        self.assertIn("❯ a [b]b[/b]", screen_tx._saeubern(block._plain_lines(60)))


class Mitrollen(unittest.TestCase):
    def test_letzter_block_ist_ganz_zu_sehen(self):
        async def lauf():
            sc = screen_tx.Screen()
            sc.install()
            try:
                async def handler(*_a):
                    return None
                sc.ctx, sc.handler = SimpleNamespace(backend=None), handler
                sc.session_state = {"model": "x", "tokens": 0}
                app = sc.app = screen_tx._NemiApp(sc)
                async with app.run_test(size=(80, 24)) as pilot:
                    await pilot.pause(0.2)
                    for i in range(5):
                        sc._echo_user(f"Frage {i}")
                        ui.console.print(ui.assistant_panel("eins\n\nzwei\n\ndrei"))
                        await pilot.pause(0.3)
                    self.assertGreater(sc._log.max_scroll_y, 0)
                    self.assertEqual(sc._log.max_scroll_y, sc._log.scroll_y)
                    sc._follow = False                         # hochgescrollt: bleibt stehen
                    sc._log.scroll_to(y=3, animate=False)
                    await pilot.pause(0.2)
                    ui.console.print(ui.assistant_panel("neu"))
                    await pilot.pause(0.3)
                    self.assertEqual(3, sc._log.scroll_y)
                    app.exit()
            finally:
                sc.uninstall()
        asyncio.run(lauf())


if __name__ == "__main__":
    unittest.main()
