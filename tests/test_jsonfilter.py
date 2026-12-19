"""JSON-Zwang im Sampler (ggufengine/sampling.py): der Zustandsautomat gegen Pythons json, der Logit-Filter
mit einem kleinen Schein-Tokenizer.

python -m unittest tests.test_jsonfilter
"""

import json
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    import torch
    from ggufengine import sampling as S
except ImportError:                                    # ohne torch
    torch = None


class _Tok:
    def __init__(self, tokens):
        self.tokens, self.n_vocab, self.stop_ids = tokens, len(tokens), {0}

    def is_control(self, tid):
        return tid == 0

    def token_bytes(self, tid):
        return self.tokens[tid].encode("utf-8")


def _zufalls_json(r: random.Random, tiefe: int = 0):
    art = r.randrange(7 if tiefe < 4 else 4)
    if art == 0:
        return r.choice([True, False, None])
    if art == 1:
        return r.choice([0, -3, 17, 2.5, -0.125, 1e-7, 3e21])
    if art in (2, 3):
        return "".join(r.choice('ab "\\/\n\tä€😀') for _ in range(r.randrange(6)))
    if art in (4, 5):
        return {f"k{i}": _zufalls_json(r, tiefe + 1) for i in range(r.randrange(4))}
    return [_zufalls_json(r, tiefe + 1) for _ in range(r.randrange(4))]


def _fertig(text: str) -> bool:
    z = S._json_text(("wert", (), None), text)
    return z is not None and z[0] == "fertig"


@unittest.skipIf(torch is None, "torch fehlt")
class Automat(unittest.TestCase):
    def test_gueltiges_json_wird_vollstaendig_angenommen(self):
        r = random.Random(1)
        for _ in range(400):
            wert = {"tool": "x", "daten": _zufalls_json(r)}
            for text in (json.dumps(wert), json.dumps(wert, indent=2), json.dumps(wert, ensure_ascii=False)):
                self.assertTrue(_fertig(text), text)

    def test_was_der_automat_fertig_nennt_ist_gueltiges_json(self):
        r = random.Random(2)
        zeichen = '{}[]",:0123456789.-eE \\tfnrul"a'
        for _ in range(3000):
            text = json.dumps({"a": _zufalls_json(r)})
            i = r.randrange(len(text) + 1)
            kaputt = text[:i] + r.choice(["", r.choice(zeichen)]) + text[i + r.randrange(2):]
            if _fertig(kaputt):
                json.loads(kaputt)                    # wirft, wenn der Automat Ungültiges durchließe

    def test_typische_fehler_kleiner_modelle(self):
        for text in ('{"a": 1,}', "{'a': 1}", '{"a": 01}', '{"a": tru}', '{"a" 1}', '{"a": "x\ny"}',
                     '{"a": 1} {"b": 2}', '[1, 2', '{"a": .5}'):
            self.assertFalse(_fertig(text), text)


@unittest.skipIf(torch is None, "torch fehlt")
class Filter(unittest.TestCase):
    def test_erzwingt_ein_objekt_gegen_den_willen_des_modells(self):
        tok = _Tok(["<eos>", "{", "}", "[", "]", ":", ",", '"', "name", "x", "age", "38", "true", "false",
                    "null", " ", '\\"', "kap\nutt", "12.5", "ok"])
        jf = S.JsonFilter(tok, nur_objekt=True)
        smp = S.Sampler(S.SamplerConfig(temperature=0.0), "cpu", tok.n_vocab)
        erzeugt = []
        for schritt in range(25):
            logits = torch.zeros(tok.n_vocab)
            logits[17] = 100.0                          # das beste Token wäre überall ungültig (Zeilenumbruch)
            ziel = {1: 7, 2: 8, 3: 7, 4: 5, 5: 11, 6: 2}.get(schritt, 0 if schritt >= 7 else None)
            if ziel is not None:
                logits[ziel] = 5.0
            tid = smp.sample(logits, erzeugt, logit_filter=jf)
            if tid == 0:
                break
            erzeugt.append(tid)
        self.assertEqual({"name": 38}, json.loads("".join(tok.tokens[t] for t in erzeugt)))
        self.assertTrue(jf.fertig)

    def test_token_das_mehrere_klammern_schliesst(self):
        """']}' hängt vom ganzen Stapel ab, nicht nur vom obersten Container: oben steht beide Male '['."""
        tok = _Tok(["<eos>", "{", "[", '"a"', ":", "1", "]}", "]]", ","])
        jf = S.JsonFilter(tok)
        for tid in (1, 3, 4, 2, 5):                      # {"a":[1   -> Stapel { [
            jf.zufuegen(tid)
        erlaubt = torch.isfinite(jf.maskieren(torch.zeros(tok.n_vocab)))
        self.assertTrue(erlaubt[6])                       # ]} schließt beide
        self.assertFalse(erlaubt[7])                      # ]] passt nicht
        jf.reset()
        for tid in (2, 2, 5):                            # [[1        -> Stapel [ [
            jf.zufuegen(tid)
        erlaubt = torch.isfinite(jf.maskieren(torch.zeros(tok.n_vocab)))
        self.assertTrue(erlaubt[7])                       # ]] passt
        self.assertFalse(erlaubt[6])                      # ]} wäre ungültig

    def test_nach_dem_objekt_nur_noch_das_ende(self):
        tok = _Tok(["<eos>", "{", "}", " ", "\n"])
        jf = S.JsonFilter(tok)
        jf.zufuegen(1)
        jf.zufuegen(2)
        erlaubt = torch.isfinite(jf.maskieren(torch.zeros(tok.n_vocab)))
        self.assertEqual([True, False, False, False, False], erlaubt.tolist())

    def test_ohne_filter_wie_bisher(self):
        smp = S.Sampler(S.SamplerConfig(temperature=0.0), "cpu", 5)
        self.assertEqual(3, smp.sample(torch.tensor([0.0, 1.0, 2.0, 9.0, 1.0]), []))


if __name__ == "__main__":
    unittest.main()
