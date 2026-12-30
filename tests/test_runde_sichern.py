"""Eine Runde wird gespeichert, bevor ein herausgefiltertes Modell ersetzt wird – und auch nach einem Fehler."""
import ast
import asyncio
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]


def _laden(datei: str, namen: set, ns: dict) -> dict:
    baum = ast.parse((ROOT / datei).read_text(encoding="utf-8-sig"))
    knoten = [n for n in baum.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in namen]
    exec(compile(ast.Module(body=knoten, type_ignores=[]), datei, "exec"), ns)
    return ns


class RundeSichern(unittest.TestCase):
    def _lauf(self, weg: str, fehler: bool = False):
        """Ablauf der Schritte als Liste; `weg`: „fenster“ (_fenster_zug) oder „code“ (code_befehl)."""
        ablauf, ereignisse = [], []
        offen = {"an": False}
        backend = NS(messages=[{"role": "assistant", "content": "alt"}])
        ctx = NS(backend=backend, model="m", current_chat=1, current_prompts=[],
                 sync_session=lambda: None)

        async def antworten(be, *_a, **_k):
            self.assertTrue(ns["TURN_LOCK"].locked())
            be.messages.append({"role": "user", "content": "Frage"})
            if fehler:
                raise RuntimeError("synthetisch")
            be.messages.append({"role": "assistant", "content": "neu"})
            offen["an"] = True

        async def rauswurf(c):
            if offen["an"]:
                ablauf.append("rauswurf")
                offen["an"] = False
                c.backend = c.model = None                  # kein Ersatz auf der Bank

        def save(nr, messages, prompts, *_a, **_k):
            ablauf.append("gespeichert")
            self.gespeichert = (messages, prompts)
            return nr

        async def nichts(*_a, **_k):
            return None

        async def bilder(_modell, txt, *_a, **_k):
            return txt, [], ""

        ui = NS(info=lambda *_a: None, warn=lambda *_a: None, error=lambda t: ereignisse.append({"t": "error"}),
                console=NS(print=lambda *_a: None))
        ns = dict(asyncio=asyncio, TURN_LOCK=asyncio.Lock(), ui=ui, web_converse=antworten, converse=antworten,
                  _rauswurf_uebernehmen=rauswurf, chatstore=NS(save=save), fehlertext=NS(klar=str),
                  emoji=NS(expand=lambda t: t), anhang=NS(anhaengen=lambda t, b: {"text": t}, budget=lambda m: 0,
                                                          hinweis=lambda d: ""),
                  _bilder_fuer_chat=bilder, learn=NS(capture_from_answer=lambda *_a: None), bibliothekar=nichts,
                  _chat_jetzt=lambda c: False, memory=NS(release_encoder=lambda: None),
                  lernen_planen=lambda *_a: None, pflege_planen=lambda *_a: None,
                  actions=NS(web_tainted=lambda: False), pricing=NS(weggefallen_holen=lambda be: be.messages[:0]),
                  ersatzbank=NS(wechsel_offen=lambda: offen["an"]), mitschrift=NS(notiz=lambda t: None))
        _laden("Hauptprogramm/main_befehle.py", {"_letzte_nachricht", "_runde_retten", "_chat_speichern"}, ns)
        _laden("Hauptprogramm/main_dienste.py", {"_fenster_zug", "code_befehl"}, ns)
        self.gespeichert = None
        if weg == "code":
            asyncio.run(ns["code_befehl"](ctx, "ein Skript bauen"))
        else:
            asyncio.run(ns["_fenster_zug"](ctx, "Frage", ereignisse.append, None, erlaubt=None, quelle="gui",
                                           kopf="Fenster"))
        return ablauf, [e["t"] for e in ereignisse]

    def test_erst_speichern_dann_rauswurf(self):
        for weg in ("fenster", "code"):
            with self.subTest(weg):
                ablauf, arten = self._lauf(weg)
                self.assertEqual(["gespeichert", "rauswurf"], ablauf)
                self.assertEqual("neu", self.gespeichert[0][-1]["content"])
                self.assertEqual(1, len(self.gespeichert[1]))
                self.assertNotIn("error", arten)

    def test_fehler_speichert_das_schon_erledigte(self):
        for weg in ("fenster", "code"):
            with self.subTest(weg):
                ablauf, arten = self._lauf(weg, fehler=True)
                self.assertEqual(["gespeichert"], ablauf)
                self.assertIn("error", arten)

    def test_zurueckgenommene_runde_wird_nicht_gespeichert(self):
        letzte = {"role": "assistant", "content": "alt"}
        ctx = NS(backend=NS(messages=[letzte]), current_prompts=[])
        ns = _laden("Hauptprogramm/main_befehle.py", {"_letzte_nachricht", "_runde_retten"}, {})
        asyncio.run(ns["_runde_retten"](ctx, "Frage", letzte))
        self.assertEqual([], ctx.current_prompts)

    def test_webui_nutzt_dieselbe_reihenfolge(self):
        baum = ast.parse((ROOT / "Hauptprogramm" / "main_dienste.py").read_text(encoding="utf-8-sig"))
        zug = next(n for n in ast.walk(baum) if isinstance(n, ast.AsyncFunctionDef) and n.name == "do_turn")
        text = ast.unparse(zug)
        self.assertIn("_runde_retten(", text)
        self.assertLess(text.index("_chat_speichern("), text.rindex("_rauswurf_uebernehmen("))


class SendenMitArt(unittest.TestCase):
    def test_ereignis_behaelt_sein_feld_art(self):
        baum = ast.parse((ROOT / "Hauptprogramm" / "main_dienste.py").read_text(encoding="utf-8-sig"))
        control = next(n for n in baum.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "start_control")
        senden = next(n for n in control.body if isinstance(n, ast.FunctionDef) and n.name == "senden")
        gesendet = []
        ns = {"bruecke": NS(senden=gesendet.append)}
        exec(compile(ast.Module(body=[senden], type_ignores=[]), "senden", "exec"), ns)
        ns["senden"]("hub_fertig", art="lora", ok=True)
        self.assertEqual([{"t": "hub_fertig", "art": "lora", "ok": True}], gesendet)


if __name__ == "__main__":
    unittest.main()
