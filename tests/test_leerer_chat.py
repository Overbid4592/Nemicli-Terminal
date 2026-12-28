"""Tests: „Im Chat“ – frischer Chat ohne Charakter; aus dem Gespräch wird eine Persönlichkeit.

python -m unittest tests.test_leerer_chat
"""
import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("", "core", "engines", "tools", "ui"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import charakter_entwurf as CE    # noqa: E402
import config                     # noqa: E402
import main                       # noqa: E402
import memory                     # noqa: E402
import paths                      # noqa: E402
import persona                    # noqa: E402
import persoenlichkeiten as PS    # noqa: E402


class LeererChat(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.daten = Path(tmp.name)
        (self.daten / "Persoenlichkeiten").mkdir()
        self.cfg = {}
        self.ctx = NS(backend=NS(messages=[{"role": "user", "content": "Hallo"}], reset=mock.Mock()),
                      current_chat=1, current_prompts=["Hallo"], sync_session=mock.Mock())
        self.wechsel = mock.Mock()
        for p in (mock.patch.object(paths, "DATEN", self.daten),
                  mock.patch.object(PS, "DIR", self.daten / "Persoenlichkeiten"),
                  mock.patch.object(config, "load", lambda: dict(self.cfg)),
                  mock.patch.object(config, "update", lambda **k: self.cfg.update(k)),
                  mock.patch.object(main, "AKTIVER_CTX", self.ctx), mock.patch.object(main, "_startseite_wechsel"),
                  mock.patch.object(main, "_neuer_chat_nach_wechsel", self.wechsel),
                  mock.patch.object(main.chatstore, "next_id", lambda: 7),
                  mock.patch.object(main.protokoll, "schreibe"), mock.patch.object(main.ui, "TUI", None),
                  mock.patch.dict(CE._offen, clear=True)):
            p.start()
            self.addCleanup(p.stop)

    def oeffnen(self, wahl="weiter"):
        self.gefragt = []

        async def frage(text, optionen):
            self.gefragt.append(text)
            return wahl
        with mock.patch.object(main, "ask_confirm", frage):
            asyncio.run(main.charakter_menu("chat"))

    def test_liebevoll_aber_ohne_festen_charakter(self):
        self.oeffnen()
        self.assertTrue(PS.ist_leer())
        self.wechsel.assert_called_once()
        text = persona.base_prompt()
        for teil in ("Liebevoll und zugewandt", "Figur mit eigenem Charakter", "charakter_entwurf",
                     "Vorhandene Charaktere und Persönlichkeiten benutzt, kopierst und änderst du nicht",
                     "liebevolle Emojis", "Erst wenn der Nutzer es sagt"):
            self.assertIn(teil, text)
        for teil in (persona.rollen_anker(), persona.rollen_wesen()):
            self.assertIn("liebevoll", teil)
        for name in ("Dein Name ist immer", "«NAME»", "Du bist NemiCLI", "Namenlos"):
            self.assertNotIn(name, text + persona.rollen_anker() + persona.rollen_wesen())

    def test_vorhandene_charaktere_bleiben_unberuehrt(self):
        datei = PS.DIR / "personb.md"
        datei.write_text("# PersonB\n> ruhig\n\nDu bist PersonB.\n", encoding="utf-8")
        vorher = datei.read_bytes()
        self.oeffnen()
        with self.assertRaises(ValueError):
            CE.bauen({"name": "PersonB", "kurz": "frech", "dazu": ["laut"]})
        self.assertEqual(vorher, datei.read_bytes())

    def test_andere_persoenlichkeiten_bleiben_wie_sie_sind(self):
        self.assertFalse(PS.ist_leer())
        text = persona.base_prompt()
        for vorgabe in ("Liebevoll und zugewandt", "Figur mit eigenem Charakter", "Dein Name ist immer NemiCLI"):
            self.assertIn(vorgabe, text)
        self.assertIn("NemiCLI", persona.rollen_anker())
        self.assertNotIn("leer", PS.list_all())
        for key in ("leer-x", "leerlauf", "", "leer-99999"):
            self.assertIsNone(PS.leer(key))

    def test_neues_blatt_hat_ein_unbenutztes_profil(self):
        self.oeffnen()
        self.assertEqual("leer", PS.active().key)
        (self.daten / "Profile" / "Namenlos" / "Chats").mkdir(parents=True)
        self.oeffnen("weiter")
        self.assertEqual((1, "leer"), (len(self.gefragt), PS.active().key))
        self.oeffnen("neu")
        self.assertEqual("leer-2", PS.active().key)
        (self.daten / "Profile" / "Namenlos_2" / "Chats").mkdir(parents=True)
        PS.set_active("nemi")
        self.oeffnen("x")
        self.assertEqual("nemi", PS.active().key)

    def test_aus_dem_gespraech_wird_ein_charakter(self):
        self.oeffnen()

        async def zeigen(e, warnung):
            return self.wahl

        def entwurf(**felder):
            return asyncio.run(main._entwurf_fuer_ki({"tool": "charakter_entwurf", **felder}, zeigen,
                                                     self.ctx.backend))[0]
        self.wahl = CE.EINFUEGEN
        self.assertFalse(entwurf(dazu=["frech"]).ok)                   # noch kein Name
        self.wahl = CE.VERWERFEN
        entwurf(name="PersonA", kurz="frech", dazu=["mag Tee"])
        self.assertTrue(PS.ist_leer())
        self.wahl = CE.EINFUEGEN
        r = entwurf(name="PersonA", kurz="frech", dazu=["mag Tee"])
        self.assertIn("Du bist ab jetzt PersonA", r.text)
        self.assertEqual("PersonA", PS.active().name)
        self.assertIn("mag Tee", PS.active().text)
        self.assertEqual(7, self.ctx.current_chat)
        self.ctx.backend.reset.assert_not_called()                     # dasselbe Gespräch geht weiter
        self.assertEqual("", self.cfg["leer_offen"])
        self.assertIn("PersonA", persona.rollen_anker())


if __name__ == "__main__":
    unittest.main()
