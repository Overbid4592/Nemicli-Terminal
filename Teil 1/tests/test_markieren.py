"""Markieren im Vollbild: Ziehen über den Rand rollt den Verlauf mit – nach oben und nach unten,
auch wenn die Maus unter den Verlauf (Eingabe, Leisten) gerät. Loslassen kopiert."""
import asyncio
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    sys.path.insert(0, str(ROOT / sub))

from textual import events                        # noqa: E402

import ui                                         # noqa: E402
import screen_tx                                  # noqa: E402
import terminal_fenster as TF                     # noqa: E402


class _Ctx:
    backend = None
    model = "ollama_cloud:x"

    def sync_session(self):
        pass


def _bewegung(x, y, dy):
    return events.MouseMove(None, x, y, 0, dy, 1, False, False, False, screen_x=x, screen_y=y)


class Markieren(unittest.TestCase):
    def lauf(self, pruefung):
        async def go():
            sc = screen_tx.Screen()
            sc.install()
            try:
                for i in range(150):
                    ui.info(f"Zeile {i:03d} mit etwas Text zum Markieren")
                sc.ctx = _Ctx()
                sc.handler = None
                sc.session_state = {"model": "ollama_cloud:x", "tokens": 0}
                app = screen_tx._NemiApp(sc)
                sc.app = app
                with mock.patch.object(screen_tx, "_windows_clipboard") as ablage:
                    async with app.run_test(size=(100, 32)) as pilot:
                        await pilot.pause(0.3)
                        await pruefung(app, pilot, ablage)
            finally:
                sc.uninstall() if hasattr(sc, "uninstall") else None
        asyncio.run(go())

    def test_nach_unten_auch_unter_dem_verlauf(self):
        async def pruefung(app, pilot, ablage):
            log = app.query_one("#log")
            app.nemi._follow = False
            log.scroll_home(animate=False)
            await pilot.pause(0.1)
            self.assertEqual(log.scroll_y, 0)
            block = app.query(".block")[3]
            await pilot.mouse_down(block, offset=(4, 0))
            unten = app.query_one("#toolbar").region.y            # unter dem Verlauf
            app.post_message(_bewegung(10, unten, 3))
            await pilot.pause(0.6)
            self.assertGreater(log.scroll_y, 5)                    # rollt von selbst weiter
            await pilot.mouse_up(app.query_one("#toolbar"))
            await pilot.pause(0.1)
            text = app.screen.get_selected_text() or ""
            import re
            nummern = [int(n) for n in re.findall(r"Zeile (\d{3})", text)]
            self.assertIn("ile 003", text)                          # Start ab Spalte 4
            self.assertGreater(len(nummern), 20)
            self.assertEqual(nummern, list(range(nummern[0], nummern[0] + len(nummern))))   # keine fehlt
            self.assertEqual(nummern[0], 4)                         # nichts über dem Start
            self.assertNotIn("bereit", text)                        # Ende bleibt im Verlauf
            ablage.assert_called()                                  # Loslassen kopiert
        self.lauf(pruefung)

    def test_nach_oben(self):
        async def pruefung(app, pilot, ablage):
            log = app.query_one("#log")
            log.scroll_end(animate=False)
            await pilot.pause(0.1)
            start = log.scroll_y
            self.assertGreater(start, 50)
            await pilot.mouse_down(log, offset=(4, 15))
            startzeile = [b for b in app.query(".block") if b.region.y == log.region.y + 15][0]
            start_nr = int(str(startzeile.nemi_renderable).split("Zeile ")[1][:3])
            app.post_message(_bewegung(10, 0, -5))                  # ganz oben (Fensterrand)
            await pilot.pause(0.6)
            self.assertLess(log.scroll_y, start - 10)
            await pilot.mouse_up(log, offset=(4, 0))
            await pilot.pause(0.1)
            import re
            nummern = [int(n) for n in re.findall(r"Zeile (\d{3})", app.screen.get_selected_text() or "")]
            self.assertGreater(len(nummern), 25)                    # mehr als ein Bildschirm
            self.assertEqual(nummern, list(range(nummern[0], nummern[0] + len(nummern))))
            self.assertEqual(nummern[-1], start_nr - 1)              # nichts unter dem Start
            ablage.assert_called()
        self.lauf(pruefung)


class Klicks(Markieren):
    """Doppelklick = Wort, Dreifachklick = Absatz, Umschalt+Klick erweitert – und jedes kopiert."""

    def _spalte(self, block, wort):
        zeile = block.klartext().split("\n")[0]
        return screen_tx.cell_len(zeile[:zeile.index(wort)])

    def test_doppelklick_nimmt_ein_wort(self):
        async def pruefung(app, pilot, ablage):
            app.query_one("#log").scroll_home(animate=False)
            await pilot.pause(0.1)
            block = app.query(".block")[5]
            await pilot.click(block, offset=(self._spalte(block, "etwas"), 0), times=2)
            await pilot.pause(0.1)
            self.assertEqual("etwas", app.screen.get_selected_text())
            ablage.assert_called_with("etwas")
        self.lauf(pruefung)

    def test_dreifachklick_nimmt_den_absatz(self):
        async def pruefung(app, pilot, ablage):
            app.query_one("#log").scroll_home(animate=False)
            await pilot.pause(0.1)
            block = app.query(".block")[5]
            await pilot.click(block, offset=(self._spalte(block, "Text"), 0), times=3)
            await pilot.pause(0.1)
            text = app.screen.get_selected_text() or ""
            self.assertIn("Zeile 005 mit etwas Text zum Markieren", text)
            self.assertNotIn("Zeile 004", text)                       # nicht der ganze Verlauf
            self.assertNotIn("Zeile 006", text)
        self.lauf(pruefung)

    def test_umschalt_klick_erweitert(self):
        async def pruefung(app, pilot, ablage):
            app.query_one("#log").scroll_home(animate=False)
            await pilot.pause(0.1)
            bloecke = app.query(".block")
            await pilot.click(bloecke[2], offset=(self._spalte(bloecke[2], "etwas"), 0), times=2)
            await pilot.pause(0.1)
            await pilot.click(bloecke[6], offset=(self._spalte(bloecke[6], "Text"), 0), shift=True)
            await pilot.pause(0.1)
            text = app.screen.get_selected_text() or ""
            self.assertTrue(text.startswith("etwas Text zum Markieren"), text)
            self.assertIn("Zeile 004", text)
            self.assertTrue(text.rstrip().endswith("Zeile 006 mit etwas T"), text)
        self.lauf(pruefung)


class Spannen(unittest.TestCase):
    def test_wort_mit_pfad_link_und_satzzeichen(self):
        zeile = 'Bild fertig: C:\\Daten\\Bilder\\x_1.png. Siehe https://example.com/a?b=1, „Hallo“ (gut)'
        def wort(teil):
            return zeile[slice(*screen_tx.wort_spanne(zeile, zeile.index(teil)))]
        self.assertEqual("C:\\Daten\\Bilder\\x_1.png", wort("Bilder"))
        self.assertEqual("https://example.com/a?b=1", wort("example"))
        self.assertEqual("fertig", wort("fertig"))
        self.assertEqual("Hallo", wort("Hallo"))
        self.assertEqual("gut", wort("gut"))
        self.assertIsNone(screen_tx.wort_spanne(zeile, zeile.index(" ")))

    def test_absatz_bis_zur_leerzeile(self):
        zeilen = ["╭────╮", "│ erste Zeile", "│ zweite Zeile", "│", "│ dritte", "╰────╯"]
        self.assertEqual((1, 2), screen_tx.absatz_spanne(zeilen, 2))
        self.assertEqual((4, 4), screen_tx.absatz_spanne(zeilen, 4))

    def test_spalte_hinter_emojis(self):
        zeile = "💜 Hallo"
        self.assertEqual(0, screen_tx.spalte_zu_zeichen(zeile, 1))       # zweite Hälfte des Emojis
        self.assertEqual(2, screen_tx.spalte_zu_zeichen(zeile, 3))       # H

    def test_spalte_hinter_emoji_gruppen(self):
        # Mehrteilige Emojis sind eine Gruppe von zwei Spalten; beide Hälften treffen ihren Anfang, danach
        # stimmt jede Spalte (Zeichen für Zeichen gezählt rutschte es hinter jedem Emoji weiter).
        for emoji in ("❤️", "👩‍💻", "👍🏻", "🇩🇪", "1️⃣"):
            zeile = f"A{emoji}B{emoji}C"
            n = len(emoji)
            erwartet = {0: 0, 1: 1, 2: 1, 3: 1 + n, 4: 2 + n, 5: 2 + n, 6: 2 + 2 * n}
            for spalte, i in erwartet.items():
                self.assertEqual(i, screen_tx.spalte_zu_zeichen(zeile, spalte), (emoji, spalte))

    def test_flagge_bleibt_ganz(self):
        from textual.geometry import Offset
        from textual.selection import Selection
        zeile = "Grüße 🇩🇪 aus"
        self.assertIn("🇩🇪", screen_tx._graphem_stuecke(zeile))
        mitte = zeile.index("🇩🇪") + 1                                  # Anfang zwischen den zwei Buchstaben
        auswahl = screen_tx._ganze_gruppen(Selection(Offset(mitte, 0), Offset(len(zeile), 0)), zeile)
        self.assertEqual("🇩🇪 aus", auswahl.extract(zeile))


class MarkierungSichtbar(unittest.TestCase):
    def test_markierfarbe_kraeftig(self):
        self.assertIn(".screen--selection { background: #ff6b7a 60%; }", screen_tx._NemiApp.CSS)   # hellrot
        self.assertEqual("#ff6b7a", TF.MARKIER_FARBE)                     # Umschalt+Ziehen im Fenster gleich

    def test_halbdurchsichtige_farbe_wird_aufgemischt(self):
        # Textual liefert die Markierfarbe mit Alpha; unter dem Segmentstil wäre sie unsichtbar.
        from rich.style import Style
        from textual.color import Color
        from textual.style import Style as TxStyle
        grund = TxStyle(background=Color(12, 13, 20), foreground=Color(228, 231, 242))
        sel = TxStyle(background=Color(1, 120, 212, a=0.5), foreground=Color(0, 0, 0, a=0))
        markieren = screen_tx._markier_stil(sel, grund)
        neu = markieren(Style(color="#e4e7f2", bgcolor="#0c0d14"))
        self.assertNotEqual(tuple(neu.bgcolor.get_truecolor()), (12, 13, 20))
        self.assertEqual(tuple(neu.color.get_truecolor()), (228, 231, 242))
        self.assertIsNotNone(markieren(None).bgcolor)                # ungestylter Text bekommt Grundfarbe + Markierung

    def test_markierung_sitzt_auch_hinter_emojis(self):
        # Die Auswahl zählt Zeichen, gemalt wird in Spalten: hinter 💜 (ein Zeichen, zwei Spalten)
        # rutschte die Farbe sonst je Emoji eine Spalte nach links.
        from rich.segment import Segment
        from textual.strip import Strip
        zeile = "💜 Hallo 😄🌙 du da ✓ äöü"
        strip = Strip([Segment(zeile[:8]), Segment(zeile[8:])])
        for a, b in ((2, 7), (9, 13), (0, len(zeile)), (12, 16)):
            x0, x1 = screen_tx._zellen(strip, a), screen_tx._zellen(strip, b)
            self.assertEqual(zeile[a:b], "".join(s.text for s in strip.crop(x0, x1)), (a, b))
        self.assertEqual(strip.cell_length, screen_tx._zellen(strip, 999))

    def test_offsets_gemerkt_nur_die_farbe_neu(self):
        # Beim Ziehen zeichnet Textual markierte Blöcke bei jeder Mausbewegung neu: Rich-Render und Offsets
        # kommen dann aus dem Merker, nur die markierten Zeilen werden gefärbt.
        from rich.segment import Segment
        from textual.geometry import Offset
        from textual.selection import Selection
        from textual.strip import Strip
        from textual.style import Style as TxStyle
        vis = screen_tx._SelectableRich.__new__(screen_tx._SelectableRich)
        roh = [Strip([Segment("❤️ Hallo du")]), Strip([Segment("zweite Zeile")])]
        stil = TxStyle()
        opts = mock.Mock(selection=None, selection_style=None)
        with mock.patch.object(screen_tx.RichVisual, "render_strips", return_value=roh) as render:
            erst = vis.render_strips(20, None, stil, opts)
            opts.selection, opts.selection_style = Selection(Offset(0, 0), Offset(5, 1)), TxStyle()
            vis.render_strips(20, None, stil, opts)
            self.assertEqual(1, render.call_count)                  # Markierung geändert: kein neues Rich-Render
            vis.render_strips(30, None, stil, opts)
            self.assertEqual(2, render.call_count)                  # andere Breite: neu
        self.assertEqual([("❤️", (0, 0)), (" Hallo du", (2, 0))],
                         [(s.text, s.style.meta["offset"]) for s in erst[0]])   # Emoji-Gruppe als eigenes Stück

    def test_bloecke_im_eigenen_behaelter(self):
        async def go():
            sc = screen_tx.Screen()
            sc.install()
            try:
                ui.info("ein Block")
                sc.ctx = _Ctx()
                sc.handler = None
                sc.session_state = {"model": "ollama_cloud:x", "tokens": 0}
                app = screen_tx._NemiApp(sc)
                sc.app = app
                async with app.run_test(size=(80, 20)) as pilot:
                    await pilot.pause(0.2)
                    verlauf = app.query_one("#verlauf")
                    self.assertTrue(app.query(".block"))
                    self.assertTrue(all(b.parent is verlauf for b in app.query(".block")))
                    # Die laufende Antwort ändert die Anordnung des Verlaufs nicht.
                    stand = verlauf._layout_updates
                    sc.live_update("läuft …")
                    await pilot.pause(0.1)
                    self.assertEqual(stand, verlauf._layout_updates)
            finally:
                sc.uninstall() if hasattr(sc, "uninstall") else None
        asyncio.run(go())


class MausradZeilen(unittest.TestCase):
    def test_vorgabe_und_config(self):
        import config
        with mock.patch.object(config, "load", return_value={}):
            self.assertEqual(screen_tx._scroll_zeilen(), screen_tx.SCROLL_ZEILEN)
        with mock.patch.object(config, "load", return_value={"scroll_zeilen": 7}):
            self.assertEqual(screen_tx._scroll_zeilen(), 7)
        with mock.patch.object(config, "load", return_value={"scroll_zeilen": 999}):
            self.assertEqual(screen_tx._scroll_zeilen(), 20)
        with mock.patch.object(config, "load", return_value={"scroll_zeilen": "quatsch"}):
            self.assertEqual(screen_tx._scroll_zeilen(), screen_tx.SCROLL_ZEILEN)
        app = screen_tx._NemiApp(screen_tx.Screen())
        self.assertGreater(app.scroll_sensitivity_y, 2)


class FensterGibtZiehenWeiter(unittest.TestCase):
    def test_maus_folgen(self):
        self.assertEqual(TF.maus_folge(0, 4, 0), "\x1b[<0;5;1M")
        self.assertEqual(TF.maus_folge(0, 4, 2, bewegung=True), "\x1b[<32;5;3M")
        self.assertEqual(TF.maus_folge(0, 4, 2, losgelassen=True), "\x1b[<0;5;3m")


def _maus(art, x, y, dy=0):
    return art(None, x, y, 0, dy, 1, False, False, False, screen_x=x, screen_y=y)


class UeberBlockgrenzen(Markieren):
    """Beide Endpunkte gehören zur Markierung – auch über mehrere Blöcke und nach oben gezogen."""

    async def _ziehen(self, app, pilot, start, ende):
        app.post_message(_maus(events.MouseDown, *start))
        await pilot.pause(0.05)
        app.post_message(_maus(events.MouseMove, *ende, dy=ende[1] - start[1]))
        await pilot.pause(0.1)
        app.post_message(_maus(events.MouseUp, *ende))
        await pilot.pause(0.1)
        return app.screen.get_selected_text() or ""

    def _stelle(self, app, nr):
        log = app.query_one("#log")
        block = [b for b in app.query(".block") if "Zeile %03d" % nr in str(b.nemi_renderable)][0]
        zeile = block.klartext().split("\n")[0]
        return block.region.x + screen_tx.cell_len(zeile[:zeile.index("Zeile") + 2]), block.region.y   # „i“ von „Zeile“

    def test_nach_unten_mit_dem_letzten_zeichen(self):
        async def pruefung(app, pilot, ablage):
            app.query_one("#log").scroll_end(animate=False)
            await pilot.pause(0.2)
            nr = int(str(app.query(".block")[-15].nemi_renderable).split("Zeile ")[1][:3])
            text = await self._ziehen(app, pilot, self._stelle(app, nr), self._stelle(app, nr + 3))
            self.assertTrue(text.startswith("ile %03d" % nr), text)
            self.assertTrue(text.endswith("Zei"), text)              # Zeichen unter der Maus gehört dazu
        self.lauf(pruefung)

    def test_nach_oben_mit_dem_startzeichen(self):
        async def pruefung(app, pilot, ablage):
            app.query_one("#log").scroll_end(animate=False)
            await pilot.pause(0.2)
            nr = int(str(app.query(".block")[-15].nemi_renderable).split("Zeile ")[1][:3])
            text = await self._ziehen(app, pilot, self._stelle(app, nr + 3), self._stelle(app, nr))
            self.assertTrue(text.startswith("ile %03d" % nr), text)
            self.assertTrue(text.endswith("Zei"), text)
        self.lauf(pruefung)

    def test_oben_nach_unten_rollt_nicht_hoch(self):
        async def pruefung(app, pilot, ablage):
            log = app.query_one("#log")
            log.scroll_end(animate=False)
            await pilot.pause(0.2)
            vorher, r = log.scroll_y, log.content_region
            await self._ziehen(app, pilot, (r.x + 4, r.y + 1), (r.x + 20, r.y + 3))
            await pilot.pause(0.3)
            self.assertEqual(vorher, log.scroll_y)
        self.lauf(pruefung)

    def test_nur_geaenderte_bloecke_neu(self):
        async def pruefung(app, pilot, ablage):
            bloecke = list(app.query(".block"))[-6:]
            alt = {b: screen_tx.SELECT_ALL for b in bloecke}
            neu = dict(alt)
            neu[bloecke[-1]] = screen_tx.Selection(None, screen_tx.Offset(3, 0))
            with mock.patch.object(screen_tx._Block, "selection_updated") as gemeldet:
                await app.screen._watch_selections(alt, neu)
            self.assertEqual(1, gemeldet.call_count)
        self.lauf(pruefung)


def _ohne_leerraum(text: str) -> str:
    """Vergleichbar machen: Kopieren bereinigt Leerraum und U+FE0F, das Klartext-Abbild nicht."""
    return "".join(c for c in text if not c.isspace() and c != "️")


class SchrittFuerSchritt(unittest.TestCase):
    """Ziehen in vielen kleinen Bewegungen: Nach jeder Bewegung endet die Markierung unter der Maus. Das Einfärben
    zerschneidet Segmente – trug das hintere Stück den Zeichen-Offset des ganzen Segments, las Textual die nächste
    Mausposition zu weit links, und die Markierung sprang zurück."""

    ZEILE = "Office öffnet sich: ✍️ Schreiben und 📊 Tabelle – 🖤 Test 🐯 hilft an der Seite."

    def test_jeder_schritt_endet_unter_der_maus(self):
        async def go():
            sc = screen_tx.Screen()
            sc.install()
            try:
                ui.info("Erste Zeile mit etwas Text davor.")
                ui.success(self.ZEILE)
                sc.ctx, sc.handler = _Ctx(), None
                sc.session_state = {"model": "ollama_cloud:x", "tokens": 0}
                app = screen_tx._NemiApp(sc)
                sc.app = app
                with mock.patch.object(screen_tx, "_windows_clipboard"):
                    async with app.run_test(size=(110, 30)) as pilot:
                        await pilot.pause(0.3)
                        block = [b for b in app.query(".block") if "hilft" in str(b.nemi_renderable)][0]
                        y = block.region.y
                        zeile = block.klartext().split("\n")[0]
                        app.post_message(_maus(events.MouseDown, block.region.x, y - 1))
                        await pilot.pause(0.05)
                        vorher = 0
                        for x in range(10, screen_tx.cell_len(zeile.rstrip()), 3):
                            app.post_message(_maus(events.MouseMove, block.region.x + x, y))
                            await pilot.pause(0.03)
                            text = app.screen.get_selected_text() or ""
                            soll = _ohne_leerraum(zeile[:screen_tx.spalte_zu_zeichen(zeile, x) + 1])
                            with self.subTest(spalte=x):
                                self.assertTrue(_ohne_leerraum(text).endswith(soll[-5:]), (soll[-5:], text[-12:]))
                                self.assertGreaterEqual(len(text), vorher)
                            vorher = len(text)
                        app.post_message(_maus(events.MouseUp, block.region.x + x, y))
                        await pilot.pause(0.05)
            finally:
                sc.uninstall() if hasattr(sc, "uninstall") else None
        asyncio.run(go())

    def test_geschnittenes_stueck_behaelt_seinen_offset(self):
        from rich.segment import Segment
        from rich.style import Style
        strip = screen_tx.Strip([Segment("abcdefgh", Style.from_meta({"offset": (5, 2)}))])
        davor, mitte, danach = screen_tx._dreiteilen(strip, 2, 6)
        self.assertEqual(["ab", "cdef", "gh"], [davor[0].text, mitte[0].text, danach[0].text])
        self.assertEqual([(5, 2), (7, 2), (11, 2)], [s[0].style.meta["offset"] for s in (davor, mitte, danach)])


class SpalteZuZeichen(unittest.TestCase):
    def test_hinter_emoji_und_rechts_vom_text(self):
        block = mock.Mock()
        block.klartext.return_value = "\n".join(("🐈 Nemi", "abc"))
        self.assertEqual(2, screen_tx._zeichen_an(block, screen_tx.Offset(3, 0)))       # „N“: Spalte 3, Zeichen 2
        self.assertEqual(0, screen_tx._zeichen_an(block, screen_tx.Offset(1, 0)))       # zweite Hälfte der Katze
        self.assertEqual(5, screen_tx._zeichen_an(block, screen_tx.Offset(5, 1)))       # rechts vom Text


if __name__ == "__main__":
    unittest.main()
