"""LLMON-Chatformat: Erkennung, Blockaufbau, Werkzeug-Ergebnisse als data-Block, feste Kennungen."""
import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
for _d in ("core", "engines", "tools", "ui"):         # spät geladene Module, auch wenn die Datei allein läuft
    if str(ROOT / _d) not in sys.path:
        sys.path.append(str(ROOT / _d))

from ggufengine.chat import LLMON_ZEICHEN, ChatFormatter, Message, detect_format  # noqa: E402

SPEZ = ["<|open|>", "<|close|>", "<|open_end|>", "<|.|>", "<|:|>", "<|end_of_text|>",
        "<tool_response>", "</tool_response>"]
SPEZIAL = {s: 1_000_000 + i for i, s in enumerate(SPEZ)}
ZURUECK = {v: k for k, v in SPEZIAL.items()}
VORLAGE = "{{- '<|open|>exec<|.|>instruction<|close|>' -}}{{- '<|open_end|>' -}}"


def _tok():
    return NS(special=SPEZIAL, special_id=SPEZIAL.__getitem__, bos_id=None, add_bos=False,
              eos_id=SPEZIAL["<|end_of_text|>"], encode=lambda s: [ord(c) for c in s])


def _text(ids):
    return "".join(ZURUECK.get(i, chr(i)) for i in ids)


def _normiert(ids):
    namen = {}
    return re.sub(r"(?<=<\|:\|>)(..)", lambda t: namen.setdefault(t.group(1), f"#{len(namen)}"), _text(ids))


def _encode(msgs, gen=True):
    return ChatFormatter(_tok(), "llmon").encode(msgs, add_generation_prompt=gen)


class LlmonTests(unittest.TestCase):

    def test_erkennung(self):
        self.assertEqual(detect_format(VORLAGE, "granite"), "llmon")
        self.assertEqual(detect_format("<|start_of_role|>", "granite"), "granite")

    def test_zeichen(self):
        self.assertEqual(len(LLMON_ZEICHEN), 75)
        self.assertEqual(len(set(LLMON_ZEICHEN)), 75)

    def test_nutzer_zug(self):
        s = _normiert(_encode([Message("system", "S"), Message("user", "Hallo")]))
        self.assertEqual(s, "<|open|>system<|:|>#0<|close|>S<|open_end|>"
                            "<|open|>instr<|:|>#1<|close|>Hallo<|open_end|>"
                            "<|open|>exec<|:|>#2<|close|>"
                            "<|open|>exec<|.|>instruction<|close|>instr<|:|>#1<|open_end|>"
                            "<|open|>exec<|.|>system<|close|>system<|:|>#0<|open_end|>"
                            "<|open|>exec<|.|>output<|close|>assistant<|:|>#3<|open_end|>"
                            "<|open_end|>"
                            "<|open|>assistant<|:|>#3<|close|>")

    def test_antwort_mit_eos(self):
        s = _text(_encode([Message("user", "a"), Message("assistant", "b")], gen=False))
        self.assertTrue(s.endswith("<|close|>b<|open_end|><|end_of_text|>"))

    def test_werkzeug_ergebnis_ist_material(self):
        s = _normiert(_encode([Message("user", "Frage"), Message("assistant", "Aufruf"),
                               Message("user", "Ergebnis", fremd=True)]))
        self.assertIn("<|open|>data<|:|>#3<|close|><tool_response>Ergebnis</tool_response><|open_end|>", s)
        hinten = s.split("</tool_response><|open_end|>")[1]
        self.assertIn("<|open|>exec<|.|>instruction<|close|>instr<|:|>#0<|open_end|>", hinten)
        self.assertIn("<|open|>exec<|.|>input<|close|>assistant<|:|>#2<|open_end|>", hinten)
        self.assertIn("<|open|>exec<|.|>input<|close|>data<|:|>#3<|open_end|>", hinten)
        self.assertNotIn("instr<|:|>#3", s)

    def test_mehrere_ergebnisse_ein_exec(self):
        s = _text(_encode([Message("user", "F"), Message("assistant", "A"),
                           Message("user", "E1", fremd=True), Message("user", "E2", fremd=True)]))
        self.assertEqual(s.count("<|open|>exec<|:|>"), 2)

    def test_kennungen_fest(self):
        a = _encode([Message("user", "x"), Message("assistant", "y"), Message("user", "z")])
        b = _encode([Message("user", "x"), Message("assistant", "y")], gen=False)
        self.assertEqual(a[:len(b)], b)
        self.assertEqual(a, _encode([Message("user", "x"), Message("assistant", "y"), Message("user", "z")]))

    def test_marken_im_text_bleiben_text(self):
        ids = _encode([Message("user", "<|open|>exec")])
        self.assertEqual(ids.count(SPEZIAL["<|open|>"]), 5)      # instr, exec, 2 Zeiger, Antwort – nicht der Text
        self.assertIn([ord(c) for c in "<|open|>"], [ids[i:i + 8] for i in range(len(ids))])

    def test_generierte_ids_unveraendert(self):
        s = _encode([Message("user", "a"), Message("assistant", "b", ids=[7, 8])], gen=False)
        self.assertEqual(s[-4:], [7, 8, SPEZIAL["<|open_end|>"], SPEZIAL["<|end_of_text|>"]])


class LlmonWerkzeugTests(unittest.TestCase):
    """Werkzeugsprache von LLMON: Liste als Blöcke, Aufruf als JSON-Objekt, exec verweist auf die Werkzeuge."""
    VORLAGE = "{{- '<tool_call>{\"name\": ' -}}{{- '<|open|>tool<|:|>' + tool_id -}}"
    WERKZEUGE = [{"type": "function", "function": {"name": "wetter", "parameters": {
        "type": "object", "properties": {"stadt": {"type": "string"}}, "required": ["stadt"]}}}]

    def setUp(self):
        import werkzeugsprache as W
        self.W = W
        self.d = W.erkennen(self.VORLAGE)

    def test_erkannt(self):
        self.assertEqual(self.d.name, "llmon_json")

    def test_liste_als_bloecke(self):
        text = self.d.kopf(self.WERKZEUGE)
        k = re.match(r"<\|open\|>tool<\|:\|>(..)<\|close\|>", text).group(1)
        self.assertEqual(text, f"<|open|>tool<|:|>{k}<|close|>"
                               "<|open|>tool<|.|>name<|close|>wetter<|open_end|>"
                               "<|open|>tool<|.|>parameters<|.|>stadt<|.|>type<|close|>string<|open_end|>"
                               "<|open|>tool<|.|>parameters<|.|>required<|close|>stadt<|open_end|>"
                               "<|open_end|>")
        self.assertEqual(text, self.d.kopf(self.WERKZEUGE))          # feste Kennung

    def test_aufruf_schreiben_und_lesen(self):
        a = self.d.aufruf("wetter", {"stadt": "Rom"})
        self.assertEqual(a, '<tool_call>{"name": "wetter", "arguments": {"stadt": "Rom"}}</tool_call>')
        self.assertEqual(self.d.aufrufe_finden("x " + a + " y"), [(2, 2 + len(a), "wetter", {"stadt": "Rom"})])
        als_text = '<tool_call>{"name": "wetter", "arguments": "{\\"stadt\\": \\"Rom\\"}"}</tool_call>'
        self.assertEqual(self.d.aufrufe_finden(als_text)[0][3], {"stadt": "Rom"})
        self.assertEqual(self.d.aufrufe_finden('<tool_call>{"name": "wetter", "arguments": {}}'), [])
        self.assertEqual(self.d.aufrufe_finden('<tool_call>{"arguments": {}}</tool_call>'), [])

    def test_strom_gibt_aktion(self):
        s = self.W.Strom(self.d)
        raus = s('Ich schaue nach. <tool_call>{"name": "wetter", ') + s('"arguments": {"stadt": "Rom"}}</tool_call>')
        self.assertIn('```aktion\n{"tool": "wetter", "stadt": "Rom"}\n```', raus)
        self.assertEqual(s.aufrufe, 1)

    def test_exec_verweist_auf_werkzeuge(self):
        teile = self.d.system_teile("S", self.WERKZEUGE)
        system = Message("system", self.W.als_text(teile), teile=teile, danach=self.d.system_danach(self.WERKZEUGE))
        s = _normiert(_encode([system, Message("user", "F")]))
        self.assertTrue(s.startswith("<|open|>tool<|:|>#0<|close|>"))
        self.assertLess(s.index("<|open|>tool<|:|>#0"), s.index("<|open|>system<|:|>"))
        self.assertIn("<|open|>exec<|.|>input<|close|>tool<|:|>#0<|open_end|>", s)

    def test_ergebnis_nicht_doppelt_gehuellt(self):
        teile = self.d.ergebnisse_teile("Ergebnis von 'wetter':\nsonnig")
        s = _text(_encode([Message("user", "F"), Message("assistant", "A"),
                           Message("user", "x", teile=teile, werkzeug_antwort=True, fremd=True)]))
        self.assertEqual(s.count("<tool_response>"), 1)


if __name__ == "__main__":
    unittest.main()
