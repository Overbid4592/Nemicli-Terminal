"""Neutrino-2: Server-Prozess, Platz auf der Grafikkarte, Bilder und Anbindung an den Chat."""
import asyncio
import os
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("", "core", "engines", "tools", "ui"):
    sys.path.insert(0, str(ROOT / sub))

import neutrino      # noqa: E402
import providers     # noqa: E402
import reasoning     # noqa: E402

SERVER = textwrap.dedent('''
    import http.server, json, os, sys
    print(json.dumps(dict(os.environ)), flush=True)
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
        def log_message(self, *a): pass
    http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
''')


class Server(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir, self.malt, self.frei = Path(tmp.name), [False], [14000]
        (self.dir / "server.py").write_text(SERVER, encoding="utf-8")
        for p in (mock.patch.object(neutrino, "ordner", lambda: self.dir),
                  mock.patch.object(neutrino, "vorhanden", lambda: True),
                  mock.patch.object(neutrino, "_wird_gemalt", lambda: self.malt[0]),
                  mock.patch.object(neutrino, "_frei_mb", lambda: self.frei[0]),
                  mock.patch.object(neutrino, "_log", lambda: self.dir / "log.txt"),
                  mock.patch.object(neutrino, "WAECHTER_S", 0.05),
                  mock.patch.object(neutrino, "_befehl", lambda: [sys.executable, str(self.dir / "server.py"),
                                                                  str(neutrino._port)])):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(neutrino.stoppen)

    def _warten(self, bedingung):
        ende = time.monotonic() + 5
        while not bedingung() and time.monotonic() < ende:
            time.sleep(0.02)
        self.assertTrue(bedingung())

    def test_startet_einmal_und_ohne_geheimnisse(self):
        with mock.patch.dict(os.environ, {"EXAMPLE_API_KEY": "geheim-wert"}):
            neutrino.bereit()
        proc = neutrino._proc
        neutrino.bereit()
        self.assertIs(proc, neutrino._proc)
        self.assertNotIn("geheim-wert", neutrino._log_lesen())
        self.assertIn("HF_HUB_OFFLINE", neutrino._log_lesen())

    def test_bild_beendet_den_server_und_die_naechste_frage_startet_neu(self):
        neutrino.bereit()
        neutrino.bild_beginnt()
        self.assertFalse(neutrino.laeuft())
        neutrino.bereit()
        self.assertTrue(neutrino.laeuft())

    def test_bild_eines_anderen_prozesses(self):
        neutrino.bereit()
        self.malt[0] = True
        self._warten(lambda: not neutrino.laeuft())

    def test_wartet_bis_das_bild_fertig_ist(self):
        import threading
        self.malt[0] = True
        faden = threading.Thread(target=neutrino.bereit, daemon=True)
        faden.start()
        time.sleep(0.4)
        self.assertFalse(neutrino.laeuft())
        self.malt[0] = False
        faden.join(10)
        self.assertTrue(neutrino.laeuft())

    def test_zu_wenig_platz_startet_nicht(self):
        self.frei[0] = 3000
        with self.assertRaisesRegex(RuntimeError, "Grafikspeicher"):
            neutrino.bereit()
        self.assertFalse(neutrino.laeuft())

    def test_leerlauf_gibt_die_karte_frei(self):
        neutrino.bereit()
        with mock.patch.object(neutrino, "LEERLAUF_S", -1):
            self._warten(lambda: not neutrino.laeuft())


class Anbindung(unittest.TestCase):
    def test_nur_eingerichtet_in_der_auswahl(self):
        for da in (True, False):
            with mock.patch.object(neutrino, "vorhanden", return_value=da):
                self.assertEqual(providers.get("neutrino").available(), da)
        self.assertEqual(asyncio.run(providers.list_models("neutrino")), ["neutrino-2"])
        self.assertTrue(providers.ist_lokal(neutrino.REF))
        self.assertEqual(providers.kontext("neutrino", "neutrino-2"), neutrino.kontext())

    def test_befehl_nur_auf_dem_eigenen_rechner(self):
        befehl = neutrino._befehl()
        self.assertEqual(befehl[befehl.index("--host") + 1], "127.0.0.1")
        self.assertIn("--api-key", befehl)

    def test_denkstufen(self):
        self.assertEqual(reasoning.request_options("neutrino", "neutrino-2", "normal")["reasoning_effort"], "none")
        self.assertEqual(reasoning.request_options("neutrino", "neutrino-2", "max")["reasoning_effort"], "high")
        self.assertEqual(set(reasoning.strength_menu(neutrino.REF)), set(reasoning.BUDGETS))

    def test_eingebaute_werkzeugaufrufe_werden_aktionen(self):
        from cloud import _als_aktionen
        from neutrinochat import NeutrinoChat, WERKZEUGE

        def stueck(i, name, argumente):
            f = SimpleNamespace(name=name, arguments=argumente)
            d = SimpleNamespace(content=None, tool_calls=[SimpleNamespace(index=i, function=f)])
            return SimpleNamespace(usage=None, choices=[SimpleNamespace(finish_reason=None, delta=d)])

        async def strom():
            for s in ((0, "bild_malen", '{"prompt": "a '), (0, None, 'fox"}'),
                      (1, "werkzeug", '{"tool": "wetter", "felder": {"ort": "Berlin"}}')):
                yield stueck(*s)

        async def lesen():
            return [t async for t in NeutrinoChat()._auswerten(strom())]
        with mock.patch.object(neutrino, "benutzt") as benutzt:
            rufe = {t["index"]: [t["name"], t["argumente"]] for t in asyncio.run(lesen())}
        self.assertEqual(3, benutzt.call_count)                    # jedes Stück hält den Server wach
        text = _als_aktionen(rufe)
        self.assertIn('"tool": "bild_malen", "prompt": "a fox"', text)
        self.assertIn('"tool": "wetter", "ort": "Berlin"', text)
        self.assertEqual([w["function"]["name"] for w in WERKZEUGE], ["bild_malen", "werkzeug"])

    def test_bilder_im_verlauf_werden_text(self):
        from neutrinochat import BILD_ERSATZ, _ohne_bilder
        bild = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}
        verlauf = [{"role": "user", "content": [{"type": "text", "text": "Schau mal"}, bild]},
                   {"role": "assistant", "content": "Schön"}, {"role": "user", "content": [bild]}]
        neu = _ohne_bilder(verlauf)
        self.assertEqual([m["content"] for m in neu], ["Schau mal\n" + BILD_ERSATZ, "Schön", BILD_ERSATZ])
        self.assertIs(verlauf[0]["content"][1], bild)

    def test_bildbeschreiber_bekommt_die_karte(self):
        import gguflokal
        import memory
        with mock.patch.object(neutrino, "bild_beginnt") as platz, mock.patch.object(memory, "gpu_freigeben"), \
                mock.patch.object(gguflokal.gpuzustand, "sicherstellen"):
            with gguflokal.gpu_fuer_bild():
                self.assertTrue(neutrino._wird_gemalt())
        platz.assert_called_once()

    def test_client_startet_vor_jeder_anfrage(self):
        from neutrinochat import NeutrinoChat
        chat = NeutrinoChat()
        gesendet = []

        async def create(**kw):
            gesendet.append((str(chat.client.echt.base_url), chat.client.echt.api_key))
            return "Antwort"
        chat.client.echt = SimpleNamespace(base_url="", api_key="", chat=SimpleNamespace(
            completions=SimpleNamespace(create=create)))
        with mock.patch.object(neutrino, "bereit") as bereit, mock.patch.object(neutrino, "_port", 4321), \
                mock.patch.object(neutrino, "_schluessel", "s"):
            self.assertEqual(asyncio.run(chat.client.chat.completions.create(model="x")), "Antwort")
        bereit.assert_called_once()
        self.assertEqual(gesendet, [("http://127.0.0.1:4321/v1", "s")])


if __name__ == "__main__":
    unittest.main()
