"""Schleifen-Wächter: Ein Modell, das in eine Wiederholung rutscht („Dessous Dessous …“), wird abgebrochen; im Verlauf
bleibt nur der Anfang, damit es den Müll in der nächsten Runde nicht kopiert. Normale lange Texte bleiben."""
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("core", "engines", "tools", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import wiederholung as W  # noqa: E402

MUELL = 'Ich schau mal nach. {"tool": "web_suche", "suche": "C&A ' + "Dessous " * 2000 + "Dess"


class Erkennen(unittest.TestCase):
    def test_schleife_wird_gefunden_und_entschaerft(self):
        self.assertIsNotNone(W.finden(MUELL))
        kurz = W.entschaerfen(MUELL)
        self.assertTrue(kurz.startswith('Ich schau mal nach. {"tool": "web_suche", "suche": "C&A Dessous'))
        self.assertIn(W.MARKE.strip(), kurz)
        self.assertLess(len(kurz), 250)
        self.assertEqual(kurz, W.entschaerfen(kurz))                       # zweimal entschärfen ändert nichts

    def test_mehrwortige_schleife(self):
        self.assertIsNotNone(W.finden("Ich liebe dich so sehr. " * 12))
        self.assertIsNone(W.finden("Ich liebe dich so sehr. " * 3))

    def test_kein_fehlalarm(self):
        for name in ("README.md", "CHANGELOG.md", "core/persona.py", "tools/actions.py"):
            with self.subTest(name):
                self.assertIsNone(W.finden((ROOT / name).read_text(encoding="utf-8")))
        code = "x = [" + "0, " * 500 + "]\n" + "| ✅ | ✅ |\n" * 30 + "--- " * 60
        self.assertIsNone(W.finden(code))                                   # ohne Buchstaben: keine Schleife
        self.assertIsNone(W.finden("hihi " * 20 + "das war lustig"))        # kurz wiederholt ist erlaubt

    def test_gleichfoermiger_code_ist_keine_schleife(self):
        brett = ('<div class="hell"></div>\n<div class="dunkel"></div>\n' * 32)
        faelle = {"html": "Hier dein Brett:\n```html\n" + brett + "```\nFertig.",
                  "html ohne Zaun": brett,
                  "liste": "```python\nx = [\n" + "    None,\n" * 300 + "]\n```",
                  "aktion": '```aktion\n{"tool": "datei_schreiben", "inhalt": "x = [' + "false, " * 400 + ']"}\n```'}
        for name, text in faelle.items():
            with self.subTest(name):
                self.assertIsNone(W.finden(text))
                self.assertIs(text, W.entschaerfen(text))
                w = W.Waechter()
                self.assertFalse([i for i in range(0, len(text), 50) if w.pruefen(text[:i]) is not None])

    def test_echte_schleife_im_code_endet_trotzdem(self):
        w, text, voll = W.Waechter(), "```python\n" + "None, " * 20000, None
        for i in range(0, len(text), 50):
            if (voll := w.pruefen(text[:i])) is not None:
                break
        self.assertIsNotNone(voll)
        self.assertLess(i, 30000)

    def test_schleife_nach_dem_code_zaehlt_normal(self):
        text = "```python\nx = 1\n```\n" + "Ich liebe dich so sehr. " * 12
        self.assertIsNotNone(W.finden(text))

    def test_langer_text_ohne_leerzeichen_bremst_nicht(self):
        import time
        t = time.perf_counter()
        self.assertIsNone(W.finden("QUJD" * 25000))
        self.assertLess(time.perf_counter() - t, 1.0)

    def test_verlauf_nur_antworten_als_kopie(self):
        verlauf = [{"role": "user", "content": "Dessous " * 200}, {"role": "assistant", "content": MUELL}]
        neu = W.verlauf_entschaerfen(verlauf)
        self.assertEqual(verlauf[0], neu[0])                                # Nutzertext bleibt
        self.assertIn(W.MARKE.strip(), neu[1]["content"])
        self.assertEqual(MUELL, verlauf[1]["content"])                      # gespeichert bleibt alles

    def test_waechter_schneidet_frueh(self):
        w, voll = W.Waechter(), "Ich schau mal nach "
        for i in range(3000):
            voll += "Dessous "
            if (schnitt := w.pruefen(voll)) is not None:
                break
        self.assertLess(i, 120)                                             # nach wenigen Dutzend Wiederholungen
        self.assertEqual("Ich schau mal nach Dessous", voll[:schnitt])


def _stueck(text):
    return NS(usage=None, choices=[NS(finish_reason=None, delta=NS(
        content=text, reasoning_content=None, reasoning=None, refusal=None, tool_calls=None))])


class _Strom:
    def __init__(self, teile):
        self.teile, self.geschlossen, self.gelesen = list(teile), False, 0

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self.teile:
            raise StopAsyncIteration
        self.gelesen += 1
        return self.teile.pop(0)

    async def close(self):
        self.geschlossen = True


class CloudMotor(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import cloud
        import persona

        async def anleitung(_text, **_k):
            return "SYNTHETISCHE ANLEITUNG"
        self.enterContext(mock.patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test-synthetisch"}))
        self.enterContext(mock.patch.object(persona, "build_system_prompt_async", anleitung))
        self.enterContext(mock.patch.object(persona, "runden_teile", return_value=[]))
        self.c = cloud.CloudChat("openai", "gpt-test")

    async def test_schleife_bricht_ab_und_verlauf_bleibt_sauber(self):
        strom = _Strom([_stueck('Ich schau mal. {"tool": "web_suche", "suche": "C&A ')]
                       + [_stueck("Dessous ") for _ in range(3000)])
        gesendet = []

        async def oeffnen(msgs, model_id=None):
            gesendet.append(msgs)
            return strom
        self.c._open = oeffnen
        teile = [t async for t in self.c.stream("Such mal Anziehsachen")]
        self.assertTrue(strom.geschlossen)
        self.assertLess(strom.gelesen, 200)                                 # nicht bis zum Tokenbudget gelesen
        self.assertTrue(any(t["type"] == "note" and "Wiederholung" in t["text"] for t in teile))
        antwort = self.c.messages[-1]["content"]
        self.assertTrue(antwort.endswith(W.MARKE))
        self.assertLess(antwort.count("Dessous"), 3)
        self.assertNotIn("```aktion", antwort)                              # kein halber Werkzeugaufruf

    async def test_alter_muell_im_verlauf_geht_entschaerft_hinaus(self):
        self.c.messages = [{"role": "user", "content": "Such mal"}, {"role": "assistant", "content": MUELL}]
        gesendet = []

        async def oeffnen(msgs, model_id=None):
            gesendet.append(msgs)
            return _Strom([_stueck("Alles gut.")])
        self.c._open = oeffnen
        [t async for t in self.c.stream("Alles ok?")]
        alt = next(m for m in gesendet[0] if m.get("role") == "assistant")
        self.assertLess(alt["content"].count("Dessous"), 3)
        self.assertEqual(MUELL, self.c.messages[1]["content"])             # gespeichert bleibt es unverändert
        self.assertEqual("Alles gut.", self.c.messages[-1]["content"])


if __name__ == "__main__":
    unittest.main()
