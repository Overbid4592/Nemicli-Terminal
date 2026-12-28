"""Brach die letzte Antwort ein Gesetz (verbotenes Emoji, sichtbare Checkliste), erinnert das Gesetzbuch deutlich.

python -m unittest tests.test_gesetz_emojis
"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "engines", "tools"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import gesetzbuch as GB                       # noqa: E402


class Erkennen(unittest.TestCase):
    def test_verbot_und_erlaubnis(self):
        for text, soll in (
                ("Emojis die absolut verboten sind: 🤣👿😆", {"🤣", "👿", "😆"}),
                ("Das Emoji 😆 ist verboten", {"😆"}),
                ("Keine Emojis wie 😆, sondern 🥰", {"😆"}),
                ("Emojis: lieber 🥰 statt 😆", {"😆"}),
                ("Emojis verboten: 😆. Erlaubt: 🥰", {"😆"}),
                ("Diese Emojis sind nicht erlaubt: 😆", {"😆"}),
                ("Diese Emojis sind nicht verboten: 🥰", set()),
                ("Nutze gern Emojis wie 🥰", set()),
                ("Keine Bilder mit ❤️", set()),
                ("Emoji ❤️ verboten", {"❤"})):
            self.assertEqual(soll, GB.emojis_im_verbot(text), text)


class Erinnern(unittest.TestCase):
    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        p = mock.patch.object(GB, "DB", Path(ordner.name) / "gesetzbuch.db")
        p.start()
        self.addCleanup(p.stop)

    def test_verbotenes_emoji_wird_angesprochen(self):
        GB.hinzufuegen("Verbotene Emojis: 😆 🤣 ❤️", 5)
        ohne = GB.erinnerung()
        self.assertNotIn("🚨", ohne)
        self.assertEqual(ohne, GB.erinnerung(antwort="Gern 🥰"))
        self.assertEqual(ohne, GB.erinnerung(antwort="Feuer ❤️‍🔥"))        # anderes, zusammengesetztes Emoji
        mit = GB.erinnerung(antwort="Haha 😆!")
        self.assertTrue(mit.startswith(ohne))
        self.assertIn("Gesetz 1: Du hast 😆 benutzt", mit)

    def test_sichtbare_checkliste_wird_angesprochen(self):
        GB.hinzufuegen("Gesetze nie als Checkliste in den Chat schreiben", 5)
        self.assertIn("🚨", GB.erinnerung(antwort="Geprüft:\n- ✅ Gesetz 1: ja\n- ✅ **Gesetz 2**: ja"))
        self.assertNotIn("🚨", GB.erinnerung(antwort="Gesetz 1 ist dir wichtig, das weiß ich."))

    def test_pruefung_bleibt_unsichtbar(self):
        GB.hinzufuegen("Kurz antworten", 5)
        self.assertIn("still", GB.schluss())
        self.assertIn("keine Checkliste", GB.schluss())
        self.assertIn("nicht aufzählen", GB.erinnerung())


if __name__ == "__main__":
    unittest.main()
