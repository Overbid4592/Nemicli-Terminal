"""Prüfmodus vor der Aufnahme mehrerer Token: er gilt nur im eigenen Faden."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "engines", "tools"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))


class HostLesenNurImEigenenFaden(unittest.TestCase):
    """Die Prüfung vor der Aufnahme mehrerer Token meldet Lesen zur CPU – aber nur im eigenen Faden.
    Arbeit in anderen Fäden darf daran nicht scheitern."""

    def test_eigener_faden_gemeldet_anderer_frei(self):
        import threading
        import time
        try:
            import torch
        except ImportError:
            self.skipTest("torch fehlt")
        from ggufengine.models.common import _host_lesen_finden
        if not torch.cuda.is_available():
            self.skipTest("keine Grafikkarte")
        x = torch.arange(4, device="cuda")
        anderer = {}

        def nebenan():
            time.sleep(0.1)
            anderer["wert"] = int(x[2])
            anderer["cpu"] = x.cpu().tolist()
        t = threading.Thread(target=nebenan)
        t.start()
        with _host_lesen_finden():
            time.sleep(0.3)
            with self.assertRaisesRegex(RuntimeError, "synchronizing"):
                int(x[1])
            with self.assertRaisesRegex(RuntimeError, "synchronizing"):
                x.cpu()
            self.assertEqual(int((x + 1).sum().numel()), 1)        # numel liest nichts von der Karte
        t.join()
        self.assertEqual(anderer, {"wert": 2, "cpu": [0, 1, 2, 3]})


if __name__ == "__main__":
    unittest.main()
