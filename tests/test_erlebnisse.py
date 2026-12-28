"""Gemeinsames Kurzzeit-Gedächtnis von Kugel und Terminal: was die Persönlichkeit als Kugel erlebt (Gespräch, Blick
aufs Spiel), sieht sie im Terminal – und umgekehrt; jeder Eintrag nur einmal je Gespräch, Kugel-Tage ins
Langzeit-Gedächtnis, je Persönlichkeit getrennt."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import erlebnisse as E       # noqa: E402
import modes                 # noqa: E402

TAG = 86400.0
JETZT = time.mktime((2026, 12, 1, 12, 0, 0, 0, 0, -1))


class _Ordner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.wurzel = Path(tmp.name)

        def ordner(name=None):
            pfad = self.wurzel / (name or "PersonA")
            pfad.mkdir(parents=True, exist_ok=True)
            return pfad
        for p in (mock.patch.object(E, "_ordner", ordner), mock.patch.object(modes, "_kugel_runde", False),
                  mock.patch.object(modes, "_wache_dienst", False)):
            p.start()
            self.addCleanup(p.stop)

    def kugel(self, an=True):
        return mock.patch.multiple(modes, _kugel_runde=an, _wache_dienst=an)


class Eintragen(_Ordner):
    def test_stille_runden_zaehlen_nicht_und_spiel_steht_dabei(self):
        self.assertFalse(E.eintragen("zuschauen", "x", "(still)", jetzt=JETZT))
        self.assertFalse(E.eintragen("kugel", "Hallo", "  ", jetzt=JETZT))
        self.assertFalse(E.eintragen("irgendwo", "Hallo", "Hi", jetzt=JETZT))
        auftrag = "[Spiel · 04:58] Der Nutzer spielt gerade „Beispielspiel“. Du schaust ihm kurz über die Schulter"
        self.assertEqual("Beispielspiel", E.spiel_aus(auftrag))
        self.assertTrue(E.eintragen("zuschauen", auftrag, "Der Boss ist fast down!", spiel=E.spiel_aus(auftrag),
                                    jetzt=JETZT))
        e = E.lesen()[0]
        self.assertEqual(("zuschauen", "Beispielspiel", ""), (e["wo"], e["spiel"], e["frage"]))

    def test_eintrag_liegt_nie_in_der_zukunft(self):
        jetzt = 1_700_000_000.1239
        E.eintragen("kugel", "Frage", "Antwort", jetzt=jetzt)
        self.assertLessEqual(E.lesen()[-1]["zeit"], jetzt)

    def test_je_persoenlichkeit_getrennt(self):
        E.eintragen("kugel", "Hallo", "Hi", jetzt=JETZT, name="PersonA")
        self.assertEqual([], E.lesen(name="PersonB"))

    def test_aufraeumen(self):
        with mock.patch.object(E, "HOECHSTENS", 3):
            for i in range(12):
                E.eintragen("kugel", f"Frage {i}", "Antwort " + "x" * 300, jetzt=JETZT - (20 - i) * TAG if i < 2 else JETZT + i)
        rest = E.lesen()
        self.assertLess(len(rest), 12)                                            # aufgeräumt
        self.assertTrue(all(JETZT - e["zeit"] <= E.AUFHEBEN_S for e in rest))


class Terminal(_Ordner):
    def test_terminal_sieht_die_kugel_einmal(self):
        E.eintragen("zuschauen", "", "Die Stadt sieht heute toll aus!", spiel="Beispielspiel", jetzt=JETZT - 600)
        E.eintragen("kugel", "Wie findest du den Song?", "Der Bass ist super!", jetzt=JETZT - 300)
        E.eintragen("terminal", "Hallo", "Hi", jetzt=JETZT - 200)
        E.eintragen("kugel", "alt", "sehr alt", jetzt=JETZT - 5 * TAG)
        block = E.fuer_runde(False, jetzt=JETZT)
        self.assertIn("# 🔮 Was du zuletzt als Kugel", block)
        self.assertIn("🎮 Beim Spielen zugeschaut („Beispielspiel“) – du sagtest: „Die Stadt", block)
        self.assertIn("💬 An der Kugel – er: „Wie findest du den Song?“", block)
        self.assertNotIn("Im Terminal", block)
        self.assertNotIn("sehr alt", block)
        self.assertEqual("", E.fuer_runde(False, jetzt=JETZT + 1))                # schon gezeigt
        E.eintragen("kugel", "Und jetzt?", "Jetzt Pause!", jetzt=JETZT + 2)
        neu = E.fuer_runde(False, jetzt=JETZT + 3)
        self.assertIn("Jetzt Pause", neu)
        self.assertNotIn("Die Stadt", neu)
        self.assertIn("Die Stadt", E.fuer_runde(True, jetzt=JETZT + 4))         # neues Gespräch: wieder alles

    def test_terminal_runde_eintragen(self):
        self.assertTrue(E.nach_runde("Was machst du?", "Ich räume auf.", jetzt=JETZT))
        with self.kugel():
            self.assertFalse(E.nach_runde("x", "y", jetzt=JETZT))                # Kugel trägt selbst ein
        self.assertEqual(["terminal"], [e["wo"] for e in E.lesen()])


class Kugel(_Ordner):
    def test_kugel_sieht_das_terminal(self):
        E.eintragen("terminal", "Wir bauen heute die Kugel um.", "Oh ja, mit Funken!", jetzt=JETZT - 60)
        E.eintragen("kugel", "Hallo", "Hi", jetzt=JETZT - 30)
        with self.kugel():
            block = E.fuer_runde(False, jetzt=JETZT)
        self.assertIn("# 📟 Was du zuletzt im Terminal", block)
        self.assertIn("Oh ja, mit Funken!", block)
        self.assertNotIn("An der Kugel", block)

    def test_weckruf_bleibt_aussen_vor(self):
        E.eintragen("kugel", "Hallo", "Hi", jetzt=JETZT - 30)
        with mock.patch.multiple(modes, _kugel_runde=False, _wache_dienst=True):
            self.assertEqual("", E.fuer_runde(True, jetzt=JETZT))


class Office(_Ordner):
    def test_kugel_und_terminal_wissen_vom_office(self):
        E.eintragen("office", "Mach die Anrede freundlicher.", "Erledigt!", datei="Brief.md", jetzt=JETZT - 60)
        zeile = "🗂 In Nemi Office („Brief.md“) – er: „Mach die Anrede freundlicher.“ · du: „Erledigt!“"
        self.assertIn(zeile, E.fuer_runde(True, jetzt=JETZT))
        with self.kugel():
            self.assertIn(zeile, E.fuer_runde(True, jetzt=JETZT))

    def test_office_sieht_die_letzten_gespraeche_bei_jeder_frage(self):
        self.assertEqual("", E.fuer_office(jetzt=JETZT))
        E.eintragen("terminal", "uralt", "sehr alt", jetzt=JETZT - 5 * TAG)
        E.eintragen("terminal", "Wir planen den Garten.", "Mit Tomaten!", jetzt=JETZT - 90)
        E.eintragen("kugel", "Und Gurken?", "Gern!", jetzt=JETZT - 60)
        E.eintragen("office", "Neue Zeile", "Fertig.", jetzt=JETZT - 30)
        for _ in range(2):
            block = E.fuer_office(jetzt=JETZT)
            self.assertIn("Mit Tomaten!", block)
            self.assertIn("Gern!", block)
            self.assertNotIn("sehr alt", block)
            self.assertNotIn("Neue Zeile", block)                                 # steht schon im eigenen Verlauf
        self.assertIn("Neue Zeile", E.fuer_runde(True, jetzt=JETZT))            # der Stand des Terminals bleibt frei


class Langzeit(_Ordner):
    def test_office_tage_ins_gedaechtnis(self):
        E.eintragen("office", "Haushaltsbuch anlegen", "Steht!", datei="Haushalt.csv", jetzt=JETZT - TAG)
        import memory
        with mock.patch.object(memory, "remember", return_value={"id": 1}) as merken:
            self.assertEqual(1, E.ins_gedaechtnis(jetzt=JETZT))
        self.assertEqual("Am 30.11.2026 in Nemi Office geholfen: „Haushaltsbuch anlegen“ (Haushalt.csv)",
                         merken.call_args[0][0])

    def test_kugel_tage_einmal_ins_gedaechtnis(self):
        E.eintragen("zuschauen", "", "Der Boss ist fast down!", spiel="Beispielspiel", jetzt=JETZT - TAG)
        E.eintragen("kugel", "Siehst du mich?", "Ja!", jetzt=JETZT - TAG + 60)
        E.eintragen("zuschauen", "", "Heute schon wieder die Stadt.", spiel="Beispielspiel", jetzt=JETZT - 60)
        import memory
        with mock.patch.object(memory, "remember", return_value={"id": 1}) as merken:
            self.assertEqual(1, E.ins_gedaechtnis(jetzt=JETZT))
            self.assertEqual(0, E.ins_gedaechtnis(jetzt=JETZT))
        text = merken.call_args[0][0]
        self.assertTrue(text.startswith("Am 30.11.2026 als Kugel auf dem Desktop:"))
        self.assertIn("„Beispielspiel“ zugeschaut (1×)", text)
        self.assertIn("„Siehst du mich?“", text)
        self.assertNotIn("Heute schon wieder", text)                               # heute zeigt es der Block


class Einbau(unittest.TestCase):
    def test_terminal_und_kugel_nutzen_es(self):
        main = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn('erlebnisse.fuer_runde(not getattr(backend, "messages", None))', main)
        self.assertIn("erlebnisse.nach_runde(frage_nutzer, antwort)", main)
        start = (ROOT / "Hauptprogramm" / "main_start.py").read_text(encoding="utf-8")
        self.assertIn('return await chat(text, [pfad], "zuschauen")', start)
        self.assertIn("erlebnisse.eintragen(art, text, antwort", start)
        self.assertIn("return await _kugel_gespraech(text, bilder, art)", start)


if __name__ == "__main__":
    unittest.main()
