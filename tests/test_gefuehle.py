"""Bewegte Gefühle aus Kugel-Bildern (tools/gefuehle.py): Schleife, Speicher, Wege in Chat, Bühne und Terminal."""
import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import actions                 # noqa: E402
import figur                   # noqa: E402
import gefuehle as G           # noqa: E402
import kugelmotive             # noqa: E402
import modes                   # noqa: E402
import plan                    # noqa: E402
import profilordner            # noqa: E402
from wache import steuerung, zugang   # noqa: E402


class Gefuehle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.basis = Path(tmp.name)
        self.da = {}
        self.gesteuert = []
        for p in (mock.patch.object(profilordner, "wurzel", lambda: self.basis / "Profile"),
                  mock.patch.object(profilordner, "aktiv", lambda: "Ada"),
                  mock.patch.object(actions, "_wer", lambda: "Ada"),
                  mock.patch.object(steuerung, "bilder", lambda name: self.da),
                  mock.patch.object(steuerung, "lesen", lambda: {}),
                  mock.patch.object(steuerung, "steuern", lambda a, wer: self.gesteuert.append(a)),
                  mock.patch.object(zugang, "laeuft", lambda: None),
                  mock.patch.object(G, "_zuletzt", 0.0)):
            p.start()
            self.addCleanup(p.stop)

    def _bild(self, schluessel: str) -> Path:
        p = self.basis / f"{schluessel or 'neutral'}.png"
        b = Image.new("RGBA", (512, 512))
        ImageDraw.Draw(b).ellipse((60, 40, 450, 500), fill=(200, 80, 160, 255))
        b.save(p)
        self.da[schluessel] = p
        return p

    def tu(self, gefuehl):
        return asyncio.run(actions.run({"tool": "gefuehl", "gefuehl": gefuehl}))

    def test_tabelle_passt_zu_motiven_kugel_und_figur(self):
        for k, g in G.GEFUEHLE.items():
            self.assertTrue(set(g.motive) <= set(kugelmotive.MOTIVE), k)
            self.assertIn(g.stimmung, steuerung.STIMMUNGEN, k)
            self.assertIn(g.kugel, steuerung.BEWEGUNGEN, k)
            self.assertTrue(not g.pose or g.pose in figur.POSEN, k)
            self.assertTrue(any(G.lage(g.bewegung, i / 16) != (0.0, 0.0, 0.0, 1.0) for i in range(16)), k)
            for a, b in zip(G.lage(g.bewegung, 0.0), G.lage(g.bewegung, 1.0)):
                self.assertAlmostEqual(a, b, places=6, msg=k)            # Schleife ohne Sprung
        self.assertTrue(set(G._ANDERE.values()) <= set(G.GEFUEHLE))

    def test_schleife_ist_bewegt_durchsichtig_und_wird_wiederverwendet(self):
        self._bild("")
        self._bild("winkt")
        pfad = G.clip("Ada", "winken")
        with Image.open(pfad) as film:
            self.assertEqual((G.KANTE, G.KANTE), film.size)
            self.assertEqual(G.BILDER, film.n_frames)
            self.assertEqual(0, film.convert("RGBA").getpixel((2, 2))[3])
        stand = pfad.stat().st_mtime_ns
        self.assertEqual(pfad, G.clip("Ada", "winken"))
        self.assertEqual(stand, pfad.stat().st_mtime_ns)
        Image.new("RGBA", (300, 400), (10, 200, 90, 255)).save(self.da["winkt"])
        self.assertNotEqual(pfad, G.clip("Ada", "winken"))               # neues Kugel-Bild: neue Schleife
        self.assertTrue(pfad.is_file())                                  # die alte bleibt
        self.assertTrue(G.ist_clip(pfad))
        self.assertFalse(G.ist_clip(self.da["winkt"]))

    def test_nichts_wird_am_rand_abgeschnitten(self):
        quelle = self._bild("")
        for k, g in G.GEFUEHLE.items():
            with Image.open(G.schleife(quelle, g.bewegung, self.basis / f"{k}.webp")) as film:
                for i in range(0, film.n_frames, 4):
                    film.seek(i)
                    kasten = film.convert("RGBA").getchannel("A").point(lambda a: 255 if a > 40 else 0).getbbox()
                    self.assertGreater(kasten[0], 0, (k, i))
                    self.assertGreater(kasten[1], 0, (k, i))
                    self.assertLess(kasten[2], G.KANTE, (k, i))

    def test_werkzeug(self):
        self.assertFalse(self.tu("freude").ok)                           # kein Kugel-Bild
        self._bild("")
        self.assertFalse(self.tu("wutanfall").ok)
        r = self.tu("hüpfen")
        self.assertTrue(r.ok, r.text)
        self.assertEqual([], self.gesteuert)                             # keine Kugel an
        self.assertTrue(G.ist_clip(r.text[r.text.index(str(self.basis)):].strip()))
        self.assertFalse(self.tu("herz").ok)                             # Abstand
        with mock.patch.object(G, "_zuletzt", 0.0), mock.patch.object(zugang, "laeuft", lambda: {"pid": 1}):
            self.assertIn("Kugel macht mit", self.tu("herz").text)
        self.assertEqual([{"stimmung": "neutral", "bewegung": "huepfen"}], self.gesteuert)

    def test_terminal_zeigt_fenster_nur_ohne_kugel(self):
        import vorschau_fenster
        self._bild("")
        text = self.tu("freude").text
        with mock.patch.object(vorschau_fenster, "starten") as starten, mock.patch.object(figur, "pose") as pose:
            G.im_terminal("freude", text)
            pose.assert_called_once_with("freude")
            (pfad,), kw = starten.call_args
            self.assertTrue(G.ist_clip(pfad))
            self.assertEqual({"sekunden": G.KURZ_S}, kw)
            with mock.patch.object(zugang, "laeuft", lambda: {"pid": 1}):
                G.im_terminal("freude", text)
            self.assertEqual(1, starten.call_count)
        self.assertEqual(["--vorschau", "x.webp", "6"], vorschau_fenster.befehl("x.webp", 6)[-3:])

    def test_rechte(self):
        self.assertFalse(actions.needs_confirm({"tool": "gefuehl", "gefuehl": "herz"}))
        self.assertIn("gefuehl", modes.MEMORY_TOOLS)
        self.assertIn("gefuehl", plan.BEGLEITEN)
        self.assertIn("herz", actions.describe({"tool": "gefuehl", "gefuehl": "herz"}))


if __name__ == "__main__":
    unittest.main()
