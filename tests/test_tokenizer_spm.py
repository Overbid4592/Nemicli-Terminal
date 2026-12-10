"""Eigener GGUF-Motor: klassischer SentencePiece-Tokenizer (tokenizer.ggml.model = llama) und das
Chat-Format ohne Vorlage."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ggufengine.chat import ChatFormatter, Message, format_ohne_vorlage  # noqa: E402
from ggufengine.gguf import GGUFError  # noqa: E402
from ggufengine.tokenizer import Tokenizer  # noqa: E402

NORMAL, UNK, CONTROL, USER, BYTE = 1, 2, 3, 4, 6


class _GG:
    def __init__(self, meta):
        self.m = meta

    def get(self, k, d=None):
        return self.m.get(k, d)

    def require(self, k):
        return self.m[k]


def _tok(eintraege, ohne: str = "", **extra) -> Tokenizer:
    """eintraege: (Text, Score, Typ). Byte-Tokens <0x00>…<0xFF> kommen dazu."""
    eintraege = list(eintraege) + [(f"<0x{b:02X}>", 0.0, BYTE) for b in range(256)]
    meta = {"tokenizer.ggml.model": "llama",
            "tokenizer.ggml.tokens": [e[0] for e in eintraege],
            "tokenizer.ggml.scores": [e[1] for e in eintraege],
            "tokenizer.ggml.token_type": [e[2] for e in eintraege],
            "tokenizer.ggml.unknown_token_id": 0, "tokenizer.ggml.eos_token_id": 2,
            "tokenizer.ggml.add_space_prefix": False}
    meta.update(extra)
    meta.pop(ohne, None)
    return Tokenizer(_GG(meta))


GRUND = [("<unk>", 0.0, UNK), ("<bos>", 0.0, CONTROL), ("<eos>", 0.0, CONTROL),
         ("<start_of_turn>", 0.0, CONTROL), ("<end_of_turn>", 0.0, CONTROL),
         ("a", -1.0, NORMAL), ("b", -1.0, NORMAL), ("c", -1.0, NORMAL), ("▁", -1.0, NORMAL),
         ("ab", -2.0, NORMAL), ("bc", -0.5, NORMAL), ("▁a", -1.5, NORMAL),
         ("<", -1.0, NORMAL), (">", -1.0, NORMAL), ("x", -1.0, NORMAL), ("<x", -1.0, NORMAL),
         ("x>", -1.0, NORMAL)]


class SpmTokenizer(unittest.TestCase):
    def setUp(self):
        self.tok = _tok(GRUND)

    def namen(self, ids):
        return [self.tok.tokens[i] for i in ids]

    def test_hoechster_score_zuerst(self):
        # „bc“ (-0.5) schlägt „ab“ (-2.0); „a“+„bc“ steht nicht im Vokabular
        self.assertEqual(["a", "bc"], self.namen(self.tok.encode("abc")))
        tok = _tok(GRUND + [("abc", -3.0, NORMAL)])                       # jetzt schon: weiter verschmelzen
        self.assertEqual(["abc"], [tok.tokens[i] for i in tok.encode("abc")])

    def test_leerzeichen_als_u2581(self):
        self.assertEqual(["▁a", "bc"], self.namen(self.tok.encode(" abc")))
        self.assertEqual(" abc", self.tok.decode(self.tok.encode(" abc")))

    def test_leerzeichen_davor_nach_einstellung(self):
        tok = _tok(GRUND, **{"tokenizer.ggml.add_space_prefix": True})
        self.assertEqual("▁a", tok.tokens[tok.encode("a")[0]])
        tok = _tok(GRUND, ohne="tokenizer.ggml.add_space_prefix")         # fehlt: wie llama.cpp an
        self.assertTrue(tok.add_space_prefix)

    def test_byte_rueckfall(self):
        ids = self.tok.encode("aä")
        self.assertEqual(["a", "<0xC3>", "<0xA4>"], self.namen(ids))
        self.assertEqual("aä", self.tok.decode(ids))

    def test_steuer_token_entsteht_nie_aus_text(self):
        tok = _tok(GRUND + [("<x>", 5.0, CONTROL)])
        self.assertNotIn("<x>", [tok.tokens[i] for i in tok.encode("<x>")])

    def test_gleichstand_links_zuerst(self):
        # „<x“ und „x>“ haben denselben Score: das linke Paar gewinnt
        self.assertEqual(["<x", ">"], self.namen(self.tok.encode("<x>")))

    def test_leerer_text(self):
        self.assertEqual([], self.tok.encode(""))

    def test_scores_pflicht(self):
        meta = {"tokenizer.ggml.model": "llama", "tokenizer.ggml.tokens": ["a", "b"],
                "tokenizer.ggml.token_type": [1, 1], "tokenizer.ggml.scores": [0.0]}
        with self.assertRaises(GGUFError):
            Tokenizer(_GG(meta))

    def test_unbekannte_art_nennt_die_moeglichen(self):
        with self.assertRaises(GGUFError) as cm:
            Tokenizer(_GG({"tokenizer.ggml.model": "t5", "tokenizer.ggml.tokens": ["a"]}))
        self.assertIn("llama SentencePiece", str(cm.exception))


class FormatOhneVorlage(unittest.TestCase):
    def test_chatml_ohne_zeichen_wird_gemma(self):
        tok = _tok(GRUND)
        self.assertEqual("gemma", format_ohne_vorlage(tok, "chatml"))
        f = ChatFormatter(tok, "chatml", template=None)
        self.assertEqual("gemma", f.fmt)
        ids = f.encode([Message("user", "a")], add_generation_prompt=True)
        self.assertEqual(tok.special["<start_of_turn>"], ids[0])

    def test_mit_vorlage_oder_passenden_zeichen_bleibt_es(self):
        tok = _tok(GRUND)
        self.assertEqual("chatml", ChatFormatter(tok, "chatml", template="{{ x }}").fmt)
        tok = _tok(GRUND + [("<|im_start|>", 0.0, CONTROL), ("<|im_end|>", 0.0, CONTROL)])
        self.assertEqual("chatml", format_ohne_vorlage(tok, "chatml"))
        self.assertEqual("phi3", format_ohne_vorlage(tok, "phi3"))


if __name__ == "__main__":
    unittest.main()
