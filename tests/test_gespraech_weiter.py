"""Wie ein Messenger: Das letzte Gespräch der Persönlichkeit geht beim Start weiter (nur sein Ende im Kontext),
/resume gibt es nicht mehr."""

import ast
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for d in ("core", "tools", "engines", "ui", "tests"):
    p = str(ROOT / d)
    if p not in sys.path:
        sys.path.insert(0, p)

import chatstore     # noqa: E402
import commands      # noqa: E402
import main_quelle   # noqa: E402
import pricing       # noqa: E402


def _runde(i: int, laenge: int = 40) -> list[dict]:
    return [{"role": "user", "content": f"Frage {i} " + "x" * laenge},
            {"role": "assistant", "content": f"Antwort {i} " + "y" * laenge}]


class Gespraechsende(unittest.TestCase):
    def test_nur_das_ende_ab_einer_frage(self):
        verlauf = [m for i in range(50) for m in _runde(i)]
        ende = pricing.gespraechsende(verlauf, budget=200)
        self.assertLess(len(ende), len(verlauf))
        self.assertEqual(ende[0]["role"], "user")
        self.assertEqual(ende[-1], verlauf[-1])
        self.assertLessEqual(sum(pricing.est_tokens(m["content"]) for m in ende), 200)

    def test_kurzes_gespraech_ganz(self):
        verlauf = _runde(1)
        self.assertEqual(pricing.gespraechsende(verlauf), verlauf)

    def test_nie_mit_werkzeug_ergebnis_beginnen(self):
        verlauf = (_runde(1) + [{"role": "assistant", "content": [{"type": "tool_use", "id": "a"}]},
                                {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "a",
                                                              "content": "ok"}]}] + _runde(2))
        ende = pricing.gespraechsende(verlauf, budget=40)
        self.assertEqual(ende[0]["content"].split()[0:2], ["Frage", "2"])

    def test_riesige_letzte_runde_ab_ihrer_frage(self):
        verlauf = _runde(1) + _runde(2, laenge=100_000)
        self.assertEqual(pricing.gespraechsende(verlauf, budget=100), verlauf[2:])


def _funktion(name: str, namensraum: dict):
    """Eine Funktion aus main*.py für sich ausführen (die Teile laufen sonst im Namensraum von main)."""
    quelle = main_quelle.text()
    knoten = next(k for k in ast.walk(ast.parse(quelle))
                  if isinstance(k, ast.FunctionDef) and k.name == name)
    exec(compile(ast.Module([knoten], []), name, "exec"), namensraum)
    return namensraum[name]


class Fortsetzen(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        p = mock.patch.object(chatstore, "CHATS_DIR", self.tmp / "chats")    # nur dieser Ordner, kein Profil
        p.start()
        self.addCleanup(p.stop)
        self.notizen = []
        self.ns = {"chatstore": chatstore, "pricing": pricing,
                   "plan": NS(verwerfen=lambda: None),
                   "mitschrift": NS(leeren=lambda: None, notiz=self.notizen.append)}
        self.laden = _funktion("_gespraech_laden", self.ns)
        self.fortsetzen = _funktion("_gespraech_fortsetzen", self.ns)

    def _ctx(self, backend=True):
        self.resets = []
        return NS(backend=NS(messages=[], reset=lambda: self.resets.append(True)) if backend else None,
                  current_prompts=[], current_chat=99, sync_session=lambda: None)

    def test_frueheres_gespraech_aus_der_liste(self):
        chatstore.save(5, _runde(1), ["Früher"], "m")
        chatstore.save(6, _runde(2), ["Später"], "m")
        ctx = self._ctx()
        ctx.backend.messages = [{"role": "user", "content": "bisher"}]
        meta = next(c for c in chatstore.eigene() if c["id"] == 5)
        self.assertEqual(self.laden(ctx, meta, zuruecksetzen=True)["id"], 5)
        self.assertEqual((ctx.current_chat, ctx.current_prompts, self.resets), (5, ["Früher"], [True]))
        self.assertEqual(ctx.backend.messages, _runde(1))
        ctx = self._ctx()
        ctx.backend.messages = ["bisher"]
        self.assertIsNone(self.laden(ctx, {"id": 77, "title": "weg"}, zuruecksetzen=True))
        self.assertEqual((ctx.backend.messages, ctx.current_chat, self.resets), (["bisher"], 99, []))

    def test_letztes_gespraech_geht_weiter(self):
        verlauf = [m for i in range(30) for m in _runde(i)]
        chatstore.save(7, verlauf, ["Urlaub planen"], "m")
        ctx = self._ctx()
        with mock.patch.object(pricing, "START_TOKENS", 300), \
                mock.patch.object(pricing.gespraechsende, "__defaults__", (300,)):
            weiter = self.fortsetzen(ctx)
        self.assertEqual(weiter["id"], 7)
        self.assertEqual(ctx.current_chat, 7)
        self.assertEqual(ctx.current_prompts, ["Urlaub planen"])
        self.assertLess(len(ctx.backend.messages), len(verlauf))                # nur das Ende
        self.assertEqual(ctx.backend.messages[-1], verlauf[-1])
        self.assertTrue(self.notizen)

    def test_ohne_modell_oder_ohne_gespraech_nichts(self):
        self.assertIsNone(self.fortsetzen(self._ctx()))                          # noch kein Gespräch
        chatstore.save(7, _runde(1), ["a"], "m")
        ctx = self._ctx(backend=False)
        self.assertIsNone(self.fortsetzen(ctx))
        self.assertEqual(ctx.current_chat, 99)


class Modellmenue(unittest.TestCase):
    def test_schnellwahl_ohne_doppelte(self):
        import models
        ns = {"M": models, "P": NS(get=lambda pid: NS(available=lambda: True),
                                   ollama_models=lambda: ["gemma4:e4b", "qwen"])}
        modelle = _funktion("_gui_modelle", ns)
        falsch = {"gguflokal": NS(modelle=lambda: {"Klein": None}),
                  "ersatzbank": NS(liste=lambda: ["openai:gpt-x", "ollama:qwen"])}
        with mock.patch.dict(sys.modules, falsch):
            liste = modelle(NS(model="ollama:gemma4:e4b"))
        self.assertEqual(["ollama:gemma4:e4b", "gguf:Klein", "ollama:qwen", "openai:gpt-x"], [m["ref"] for m in liste])
        self.assertEqual(["Aktiv", "Eigener Motor", "Ollama", "Cloud (Ersatzbank)"], [m["gruppe"] for m in liste])
        self.assertEqual(("gemma4:e4b", True), (liste[0]["text"], liste[0]["aktiv"]))
        src = main_quelle.text().split("async def modell(ref: str)")[1][:500]
        self.assertIn("any(m[\"ref\"] == ref for m in await asyncio.to_thread(_gui_modelle, ctx))", src)


class Startsprueche(unittest.TestCase):
    def test_gruss_zuerst_ohne_doppelte_und_leere(self):
        saetze = ["Hallo!", "", "Na?", "Hallo!"] + [f"S{i}" for i in range(60)]
        ns = {"mascot": NS(eigene_saetze=lambda: saetze)}
        sprueche = _funktion("_gui_sprueche", ns)
        with mock.patch.dict(sys.modules, {"startseite": NS(STAND={"gruss": "Schön, dich zu sehen."})}):
            liste = sprueche()
        self.assertEqual(["Schön, dich zu sehen.", "Hallo!", "Na?", "S0"], liste[:4])
        self.assertEqual(40, len(liste))
        with mock.patch.dict(sys.modules, {"startseite": NS(STAND={})}):
            self.assertEqual("Hallo!", sprueche()[0])
        ns["mascot"] = NS(eigene_saetze=lambda: 1 / 0)
        self.assertEqual([], _funktion("_gui_sprueche", ns)())


class EingabeleisteSitzung(unittest.TestCase):
    def test_bildanzahl_und_auftrag(self):
        anzahl = _funktion("_gui_bildanzahl", {"GUI_BILDER_MAX": 4})
        for wert, soll in ((None, 0), ("3", 0), (True, 0), (-2, 0), (0, 0), (2, 2), (99, 4)):
            self.assertEqual(soll, anzahl(wert), wert)
        auftrag = _funktion("_gui_bildauftrag", {})
        self.assertIn("bild_malen", auftrag(1))
        self.assertIn("bild_serie (3 Varianten)", auftrag(3))
        self.assertTrue(auftrag(2).startswith("\n\n"))

    def test_denkstufen_nur_mit_denksteuerung(self):
        ns = {"M": NS(strength_menu=lambda ref: {"low": "wenig", "max": "alles"})}
        staerken = _funktion("_gui_staerken", ns)
        self.assertEqual([], staerken(NS(strength_active=lambda: False, model="m")))
        self.assertEqual([{"wert": "low", "text": "wenig"}, {"wert": "max", "text": "alles"}],
                         staerken(NS(strength_active=lambda: True, model="m")))

    def test_stopp_nur_waehrend_einer_runde(self):
        ausgeloest = []
        ns = {"notstopp": NS(runde_laeuft=lambda: False, ausloesen=lambda: ausgeloest.append(1)),
              "ui": NS(warn=lambda *_: None)}
        stopp = _funktion("_gui_stopp", ns)
        stopp()
        self.assertEqual([], ausgeloest)
        ns["notstopp"].runde_laeuft = lambda: True
        stopp()
        self.assertEqual([1], ausgeloest)

    def test_ops_der_eingabeleiste(self):
        src = main_quelle.text().split("async def start_gui(ctx")[1]
        self.assertIn('"stopp": lambda a: loop.call_soon_threadsafe(_gui_stopp)', src)
        self.assertIn('_gui_bildanzahl(a.get("bilder"))', src)
        staerke = src.split("async def staerke(wert: str)")[1][:600]
        self.assertIn('any(s["wert"] == wert for s in _gui_staerken(ctx))', staerke)
        self.assertIn("async with TURN_LOCK", staerke)


class EinstellseiteSitzung(unittest.TestCase):
    def test_controllcenter_seiten_nur_geprueft(self):
        src = main_quelle.text().split("async def start_gui(ctx")[1]
        self.assertIn('"kz_setzen": lambda a: loop.call_soon_threadsafe(kz_setzen, a)', src)
        self.assertIn('"kz_knopf": lambda a: plane(kz_knopf(a))', src)
        setzen = src.split("def kz_setzen(a: dict)")[1][:900]
        self.assertIn("KZ.einstell_werte_pruefen(kennung", setzen)
        self.assertLess(setzen.index("if fehler:"), setzen.index("KZ.einstell_speichern(werte)"))
        knopf = src.split("async def kz_knopf(a: dict)")[1][:500]
        self.assertIn("asyncio.to_thread(KZ.einstell_knopf, kennung, knopf)", knopf)
        senden = src.split("async def einstellungen_async(")[1][:700]
        self.assertIn("asyncio.to_thread(_kz_seiten, gruppen)", senden)


class KartenSitzung(unittest.TestCase):
    def test_karten_ueber_die_sitzung(self):
        src = main_quelle.text().split("async def start_gui(ctx")[1]
        self.assertIn('"karte_suche": lambda a: plane(karte_suche(a.get("frage")))', src)
        self.assertIn('"kacheln": lambda a: plane(kacheln(a.get("z"), a.get("liste")))', src)
        self.assertIn("asyncio.to_thread(karte.suchen, frage)", src)
        self.assertIn("asyncio.to_thread(karte.kacheln, z, liste)", src)
        self.assertIn("+ karte.auftrag(text)", src)                    # Anweisung nur bei Ortsfragen
        self.assertIn("stimme.sagen(karte.ohne_markierung(text))", src)
        self.assertIn("ui.assistant_panel(karte.lesbar(antwortknoepfe.trennen(fertig[\"text\"])[0]))",
                      main_quelle.text())                              # ohne die Zeile der Antwort-Knöpfe


class OhneResume(unittest.TestCase):
    def test_befehl_ist_weg(self):
        self.assertNotIn("/resume", commands.COMMANDS)
        src = main_quelle.text()
        self.assertNotIn('cmd == "/resume"', src)
        self.assertFalse(hasattr(chatstore, "chat_args"))

    def test_start_wechsel_und_spaetes_modell_machen_weiter(self):
        src = main_quelle.text()
        self.assertIn("_weiter = _gespraech_fortsetzen(ctx)", src)                 # Start
        self.assertIn("weiter = _gespraech_fortsetzen(ctx)", src.split("def _neuer_chat_nach_wechsel")[1][:1200])
        self.assertGreaterEqual(src.count("_FORTSETZEN_NACH_MODELL[0] and ctx.backend is not None"), 2)

    def test_gui_oeffnet_nur_eigene_chats_ausserhalb_eines_zugs(self):
        src = main_quelle.text()
        teil = src.split("async def chat_oeffnen(nr)")[1][:700]
        self.assertIn("async with TURN_LOCK:", teil)
        self.assertIn("chatstore.eigene()", teil)
        self.assertIn("zuruecksetzen=True", teil)
        self.assertIn('"chat_oeffnen": lambda a: plane(chat_oeffnen(a.get("id")))', src)
        self.assertIn('"chats": _gui_chats()', src)


if __name__ == "__main__":
    unittest.main()
