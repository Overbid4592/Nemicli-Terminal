"""Preise der Cloud-Modelle und Kosten mit Prompt-Cache."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines"):
    if str(ROOT / sub) not in sys.path:
        sys.path.insert(0, str(ROOT / sub))

import pricing as P      # noqa: E402


class Preise(unittest.TestCase):
    def test_claude_familien(self):
        for ref, preis in (("anthropic:claude-opus-5-5", (4.0, 20.0)),
                           ("anthropic:claude-opus-4-5-20251101", (5.0, 25.0)),
                           ("anthropic:claude-opus-4-1", (15.0, 75.0)),
                           ("anthropic:claude-sonnet-5-5", (2.0, 10.0)),
                           ("anthropic:claude-sonnet-4-6", (3.0, 15.0)),
                           ("anthropic:claude-haiku-4-5", (1.0, 5.0)),
                           ("anthropic:claude-haiku-5-5", (0.10, 0.50)),
                           ("anthropic:claude-fable-5-2", (8.0, 40.0))):
            self.assertEqual(preis, P.price_per_million(ref), ref)

    def test_cache_wird_billiger_gerechnet(self):
        ref = "anthropic:claude-opus-5-5"
        self.assertAlmostEqual(P.cost(ref, 100_000, 0), 0.4)
        self.assertAlmostEqual(P.cost(ref, 100_000, 0, cache_lesen=90_000), (10_000 + 9_000) * 4 / 1_000_000)
        self.assertAlmostEqual(P.cost(ref, 1_000, 0, cache_schreiben=1_000), 1_250 * 4 / 1_000_000)


if __name__ == "__main__":
    unittest.main()
