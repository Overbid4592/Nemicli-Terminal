"""/model → „Cloud-Anbieter hinzufügen“: Die Liste zeigt jeden Anbieter, auch einen mit vorhandenem Schlüssel."""
import ast
import asyncio
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
for sub in ("engines", "core", "tools", "ui"):
    if str(ROOT / sub) not in sys.path:
        sys.path.insert(0, str(ROOT / sub))

import confirm  # noqa: E402
import gguflokal  # noqa: E402
import providers as P  # noqa: E402


class AnbieterListe(unittest.TestCase):
    def _lauf(self, mit_schluessel: bool, antworten: list):
        quelle = (ROOT / "Hauptprogramm" / "main_befehle.py").read_text(encoding="utf-8")
        knoten = next(n for n in ast.parse(quelle).body if isinstance(n, ast.AsyncFunctionDef) and n.name == "pick_model")
        gezeigt, tresor = [], []

        async def fragen(frage, optionen, **_):
            gezeigt.append(optionen)
            return antworten.pop(0)

        async def tresor_zeigen(_ctx, name, _titel):
            tresor.append(name)

        async def modelle(pid, limit=0):
            return [f"{pid}-modell"]

        welt = {"P": P, "M": types.SimpleNamespace(make_ref=lambda a, b: f"{a}:{b}"), "ui": mock.MagicMock(),
                "ask_suche": fragen, "ask_confirm": fragen, "tresor_zeigen": tresor_zeigen, "ctx_global": lambda: None}
        exec(compile(ast.Module([knoten], []), "pick_model", "exec"), welt)
        da = {"ollama_cloud"} if mit_schluessel else set()
        with mock.patch.object(type(P.get("ollama_cloud")), "available", lambda s: s.id in da), \
                mock.patch.object(P, "detected", lambda: {i: P.get(i) for i in da}), \
                mock.patch.object(P, "lokale_vorpruefen", lambda: None), \
                mock.patch.object(P, "list_models", modelle), mock.patch.object(gguflokal, "modelle", lambda: []):
            return asyncio.run(welt["pick_model"](None)), gezeigt, tresor

    def test_ohne_schluessel_steht_er_drin_und_fuehrt_zum_eintragen(self):
        _, gezeigt, tresor = self._lauf(False, ["cloudadd", "ollama_cloud"])
        self.assertTrue(confirm.treffer(gezeigt[1], "Ollama Cloud"))
        self.assertEqual(tresor, ["OLLAMA_API_KEY"])

    def test_mit_schluessel_steht_er_oben_und_ist_suchbar(self):
        ref, gezeigt, tresor = self._lauf(True, ["cloudadd", "ollama_cloud", "modell", "ollama_cloud:ollama_cloud-modell"])
        self.assertEqual(gezeigt[0][0][0], "cloud:ollama_cloud")
        self.assertEqual(gezeigt[1][0][0], "ollama_cloud")
        self.assertTrue(confirm.treffer(gezeigt[1], "Ollama"))
        self.assertEqual((ref, tresor), ("ollama_cloud:ollama_cloud-modell", []))

    def test_schluessel_laesst_sich_ersetzen(self):
        _, _, tresor = self._lauf(True, ["cloudadd", "ollama_cloud", "neu"])
        self.assertEqual(tresor, ["OLLAMA_API_KEY"])

    def test_alle_anbieter_stehen_genau_einmal_drin(self):
        alle = sorted(i for i, p in P.PROVIDERS.items() if not p.keyless)
        for da in (True, False):
            _, gezeigt, _ = self._lauf(da, ["cloudadd", "__cancel__"])
            self.assertEqual(sorted(o[0] for o in gezeigt[1] if o[0] != "__cancel__"), alle)


if __name__ == "__main__":
    unittest.main()
