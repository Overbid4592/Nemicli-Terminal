"""Härtung: jede KI liest das Gesetzbuch (auch Einzelfragen der Motoren), alle Gesetze bei jeder Nachricht, Prüfauftrag
am Ende; Charakter stärker halten (Anker, Wesen am Ende, Assistenten-Ton); POV-Sicht mit Feld `sicht`, Richtung und
Rückmeldung."""
import inspect
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import charakter as C          # noqa: E402
import gesetzbuch as GB        # noqa: E402
import persona                 # noqa: E402
import rolle                   # noqa: E402

KOPF = "# ⚖️ Gesetzbuch des Nutzers – geht vor allem anderen"
KERN = "Long red hair and green eyes. Slim body with a small tattoo on the left wrist."


class _Db(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = mock.patch.object(GB, "DB", Path(tmp.name) / "gesetzbuch.db")
        p.start()
        self.addCleanup(p.stop)


class Gesetzbuch(_Db):
    def test_einzelfrage_bekommt_gesetzbuch_und_pruefauftrag_einmal(self):
        GB.hinzufuegen("Nie raten.", 3)
        GB.hinzufuegen("Kurze Sätze.", 1)
        system = GB.mit_gesetzbuch("Du fasst Texte zusammen.")
        self.assertIn(KOPF, system)
        self.assertLess(system.index(KOPF), system.index("Du fasst Texte zusammen."))
        self.assertTrue(system.endswith(GB.schluss() + GB._fest_ende()))       # Prüfauftrag, dann der Nachsatz
        self.assertIn("(Gesetz 1–2)", system)
        self.assertEqual(system, GB.mit_gesetzbuch(system))                 # nichts doppelt
        dekoriert = GB.voran(lambda: "Anleitung")()
        self.assertEqual(dekoriert, GB.mit_gesetzbuch(dekoriert))

    def test_eigene_hilfen_des_gesetzbuchs_bleiben(self):
        GB.hinzufuegen("Nie raten.")
        for eigen in (GB.FORMULIEREN_SYSTEM, GB.VORSCHLAG_SYSTEM, GB.PRUEF_SYSTEM):
            self.assertEqual(eigen, GB.mit_gesetzbuch(eigen))

    def test_ohne_gesetze_kein_pruefauftrag(self):
        self.assertEqual("", GB.schluss())
        self.assertNotIn("Vor jeder Antwort", GB.mit_gesetzbuch("System"))

    def test_erinnerung_alle_schwerste_zuerst(self):
        GB.hinzufuegen("Kurze Sätze.", 1)
        GB.hinzufuegen("Nie raten.", 2)
        GB.hinzufuegen("Keine Seitenansicht.", 5)
        e = GB.erinnerung()
        self.assertLess(e.index("Keine Seitenansicht"), e.index("Nie raten"))
        self.assertLess(e.index("Nie raten"), e.index("Kurze Sätze"))

    def test_jeder_motor_gibt_einzelfragen_das_gesetzbuch(self):
        import chat
        import cloud
        import gguflokal
        import openai_responses
        gefunden = 0
        for modul in (chat, cloud, gguflokal, openai_responses):
            for _n, klasse in inspect.getmembers(modul, inspect.isclass):
                if klasse.__module__ != modul.__name__:
                    continue
                for methode in ("ask_once", "ask_messages", "ask_arbeit"):
                    if methode in vars(klasse):
                        gefunden += 1
                        self.assertIn("persona.mit_gesetzbuch(system)", inspect.getsource(vars(klasse)[methode]),
                                      f"{klasse.__name__}.{methode}")
        self.assertGreaterEqual(gefunden, 11)

    def test_chat_anleitung_endet_mit_wesen_und_pruefauftrag(self):
        GB.hinzufuegen("Nie raten.", 3)
        text = persona.build_system_prompt("", mit_gedaechtnis=False)
        self.assertTrue(text.startswith(GB.vorspann()))
        self.assertLess(text.index("# 🎭 Du bleibst"), text.index("# ⚖️ Vor jeder Antwort"))
        self.assertGreater(text.index("# 🎭 Du bleibst"), len(text) // 2)


class Rolle(unittest.TestCase):
    def test_anker_und_wesen(self):
        p = mock.Mock(name="p", kurz="frech und warm", text="")
        p.name = "PersonA"
        with mock.patch.object(persona.persoenlichkeiten, "active", return_value=p), \
                mock.patch.object(C, "sprechweise", return_value="duzt, locker"):
            anker, wesen = persona.rollen_anker(), persona.rollen_wesen()
        self.assertIn("Du bist PersonA (frech und warm)", anker)
        self.assertIn("kein neutraler Assistenten-Ton", anker)
        self.assertIn("Sprechweise: duzt, locker", anker)
        self.assertIn("# 🎭 Du bleibst PersonA", wesen)
        self.assertIn("Du BIST PersonA, frech und warm", wesen)

    def test_assistenten_ton(self):
        for text in ("Als KI kann ich das nicht fühlen.", "Als KI-Sprachmodell habe ich keine Meinung.",
                     "Ich bin ein KI-Assistent.", "Wie kann ich Ihnen helfen?", "Das können Sie so machen.",
                     "As an AI, I cannot do that."):
            self.assertIsNotNone(rolle.assistenten_ton(text), text)
        for text, frage in (("Das kannst du so machen.", ""), ("Ich bin eine KI auf deiner GPU, aber ich bin ich.", ""),
                            ("Sie lacht und dreht sich um.", ""), ("Das können Sie so machen.", "Können Sie helfen?"),
                            ("Er sagte: „Wie kann ich Ihnen helfen?“", ""), ("`Sie können` tippen", ""),
                            ("Als KI-Expertin weiß ich das.", ""), ("Das können Sie so machen.", "erzähl als Erzähler")):
            self.assertIsNone(rolle.assistenten_ton(text, frage), text)
        self.assertIsNone(rolle.assistenten_ton("Das können Sie so machen.", "", siezen_erlaubt=True))

    def test_stups_und_schleife(self):
        s = rolle.stups_ton("Als KI", "PersonA – Beispiel")
        self.assertIn("Du bist PersonA", s)
        self.assertIn("„Als KI“", s)
        quelle = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn("rolle.assistenten_ton(", quelle)
        self.assertIn("rolle.stups_ton(stelle", quelle)


class Sicht(unittest.TestCase):
    D = {"kern": KERN, "stil": "photo", "posen": {}, "outfits": {}, "frisuren": {}}

    def test_richtung_und_feld(self):
        self.assertTrue(C.ich_perspektive("POV, my hands on the keyboard"))
        self.assertFalse(C.ich_perspektive("POV: you're looking at her, she smiles"))
        self.assertFalse(C.ich_perspektive("First-person view, she looks at the camera"))
        self.assertFalse(C.ich_perspektive("Shot from the viewer's perspective, looking at her"))
        self.assertTrue(C.ich_perspektive("POV, a cozy room, viewer's face not visible, head out of frame"))
        self.assertFalse(C.ich_perspektive("POV, sitting at a cafe", "deine"))
        self.assertTrue(C.ich_perspektive("sitting at a cafe", "meine"))
        self.assertIsNone(C.sicht_wahl("irgendwas"))

    def test_prompt_je_sicht(self):
        deine = C.prompt_bauen(self.D, "POV, sitting at a cafe", sicht="deine")
        self.assertLess(deine.index("red hair"), deine.index("Sitting at a cafe"))   # Kern mit Haaren vorn
        self.assertNotIn("POV", deine)
        meine = C.prompt_bauen(self.D, "sitting at a cafe, holding a cup", sicht="meine")
        self.assertTrue(meine.startswith("First-person POV, sitting at a cafe"))
        self.assertNotIn("red hair", meine)
        self.assertIn("tattoo", meine)
        self.assertTrue(meine.endswith(C.POV_SCHLUSS))

    def test_lora_prompt_je_sicht(self):
        import lorabild
        with mock.patch.object(lorabild, "ausloeser", return_value="trigger."), \
                mock.patch.object(lorabild, "pov_ausloeser", return_value="trigger."):
            meine = lorabild.prompt_bauen("X", "at the beach", kern=KERN, sicht="meine")
            deine = lorabild.prompt_bauen("X", "POV: you look at her on the beach", kern=KERN)
        self.assertTrue(meine.startswith("First-person POV, at the beach"))
        self.assertNotIn("red hair", meine)
        self.assertIn("red hair", deine)
        self.assertNotIn("POV", deine)

    def test_rueckmeldung(self):
        import actions
        self.assertEqual(actions.POV_HINWEIS, actions._sicht_hinweis("POV, my hands", {}))
        self.assertEqual(actions.DEINE_HINWEIS, actions._sicht_hinweis("she looks at the camera", {}))
        self.assertEqual(actions.DEINE_HINWEIS, actions._sicht_hinweis("at the beach", {"sicht": "deine"}))
        self.assertEqual("", actions._sicht_hinweis("at the beach, sunset", {}))
        self.assertIn("sicht: deine", actions.POV_HINWEIS)
        self.assertIn("sicht: meine", actions.DEINE_HINWEIS)
        quelle = inspect.getsource(actions)
        self.assertIn('("figur", "neues_gesicht", "sicht")', quelle)          # bild_serie reicht sicht weiter

    def test_anleitung_erklaert_sicht(self):
        text = persona.base_prompt()
        self.assertIn("sicht (meine · deine)", text)
        self.assertIn("Sag es mit `sicht`", text)


if __name__ == "__main__":
    unittest.main()
