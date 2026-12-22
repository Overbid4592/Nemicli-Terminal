"""🕶 Privatschutz: Schlüssel, Benutzerordner und Namen verlassen den Rechner nicht im Klartext, wenn eine Anfrage an
ein Cloud-Sprachmodell geht; lokale Motoren bleiben unberührt, Aktionen bekommen den echten Ordner zurück.

python -m unittest tests.test_privatschutz
"""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / d) not in sys.path:
        sys.path.insert(0, str(ROOT / d))

import httpx                  # noqa: E402
import privatschutz as PS     # noqa: E402

HEIM = r"C:\Users\test_user"
UMGEBUNG = {"USERNAME": "test_user", "COMPUTERNAME": "RECHNER-77", "USERPROFILE": HEIM, "HOME": HEIM,
            "EXAMPLE_API_KEY": "exampleKey1234567890abc", "KURZ_API_KEY": "abc1"}


class _Umgebung(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.dict(os.environ, UMGEBUNG), mock.patch("os.path.expanduser",
                  side_effect=lambda p: p.replace("~", HEIM, 1) if p.startswith("~") else p),
                  mock.patch.object(PS, "_einstellung", side_effect=lambda name: self.schalter.get(name, True))):
            p.start()
            self.addCleanup(p.stop)
        self.schalter = {}


class Schwaerzen(_Umgebung):
    def test_geheimnisse(self):
        text = ("key exampleKey1234567890abc und sk-proj-" + "A" * 30 + " und ghp_" + "b" * 36 + "\n"
                "-----BEGIN RSA PRIVATE KEY-----\nMIIabc\n-----END RSA PRIVATE KEY-----\n"
                "password = Sommer2026Sommer, Authorization: Bearer " + "x1" * 15 + ", hf_" + "c" * 34)
        neu, zahl = PS.schwaerzen(text, namen=False)
        self.assertNotIn("exampleKey", neu)
        self.assertNotIn("sk-proj", neu)
        self.assertNotIn("ghp_", neu)
        self.assertNotIn("MIIabc", neu)
        self.assertNotIn("Sommer2026", neu)
        self.assertNotIn("x1x1x1", neu)
        self.assertNotIn("hf_", neu)
        self.assertIn("password = [GEHEIM]", neu)
        self.assertEqual(7, zahl["geheim"])

    def test_namen_mit_vorsatz_und_links(self):
        text = ("aws_secret_access_key=AbCd1234EfGh5678IjKl\ndb_password: \"Hallo1234567xyz\"\n"
                "glpat-" + "a1" * 12 + "\nhttps://nutzer:Geheim99@example.com/repo.git")
        neu, zahl = PS.schwaerzen(text, namen=False)
        for weg in ("AbCd1234", "Hallo1234", "glpat-", "Geheim99", "nutzer:"):
            self.assertNotIn(weg, neu)
        self.assertIn("aws_secret_access_key=[GEHEIM]", neu)
        self.assertIn("https://[GEHEIM]@example.com/repo.git", neu)
        self.assertEqual(4, zahl["geheim"])
        bleibt = "tokenizer = AutoTokenizer12.from_pretrained\nmax_tokens=409612345678\nhttps://example.com/a:b"
        self.assertEqual(bleibt, PS.schwaerzen(bleibt, namen=False)[0])

    def test_code_bleibt_code(self):
        text = "token = self.token\nmax_tokens=4096\napi_key = os.environ['KEY']\npasswort = eingabe()\nabc1"
        self.assertEqual((text, {"geheim": 0, "ordner": 0, "namen": 0}), PS.schwaerzen(text, namen=True))

    def test_ordner_und_namen(self):
        text = (r"C:\Users\test_user\Desktop\a.txt, c:/users/TEST_USER/x, C:\\Users\\test_user\\y, "
                r"C:\Users\test_user2\z, Benutzer test_user auf RECHNER-77")
        neu, zahl = PS.schwaerzen(text, namen=True)
        self.assertEqual(r"%USERPROFILE%\Desktop\a.txt, %USERPROFILE%/x, %USERPROFILE%\\y, "
                         r"C:\Users\test_user2\z, Benutzer user auf PC", neu)
        self.assertEqual({"geheim": 0, "ordner": 3, "namen": 2}, zahl)
        self.assertEqual(text, PS.schwaerzen(text, namen=False)[0])

    def test_kurzname_des_ordners(self):
        text = r"C:\Users\TEST_U~1\AppData\Local\Temp, c:/users/test_u~2/x, cd TEST_U~1, C:\PROGRA~1\App, TEST_US~1"
        self.assertEqual(r"%USERPROFILE%\AppData\Local\Temp, %USERPROFILE%/x, cd user, C:\PROGRA~1\App, TEST_US~1",
                         PS.schwaerzen(text, namen=True)[0])
        self.assertEqual(text, PS.schwaerzen(text, namen=False)[0])
        self.assertIsNone(PS._kurzform("kurz"))
        self.assertEqual("vornam" + r"~\d{1,3}", PS._kurzform("vor.name"))

    def test_zurueck_fuer_aktionen(self):
        aktion = {"tool": "read_file", "pfad": r"%USERPROFILE%\Desktop\a.txt", "dateien": ["%userprofile%/b"],
                  "zahl": 3}
        self.assertEqual({"tool": "read_file", "pfad": HEIM + r"\Desktop\a.txt", "dateien": [HEIM + "/b"],
                          "zahl": 3}, PS.zurueck(aktion))
        for roh in (r"C:\Users\%USERPROFILE%\a", "c:/users/%userprofile%/a"):    # doppelt gemeint
            self.assertEqual(HEIM + roh[-2:], PS.zurueck({"pfad": roh})["pfad"])
        import actions
        acts, _ = actions.parse_actions('```aktion\n{"tool": "read_file", "pfad": "%USERPROFILE%\\\\a.txt"}\n```')
        self.assertEqual(HEIM + r"\a.txt", acts[0]["pfad"])


class Anfragen(_Umgebung):
    def koerper(self, modell="gpt-5", text=r"Lies C:\Users\test_user\a.txt mit exampleKey1234567890abc"):
        return json.dumps({"model": modell, "messages": [
            {"role": "user", "content": [{"type": "text", "text": text},
                                         {"type": "image_url", "image_url": {"url": "data:image/png;base64,QUtJQQ"}}]}]
        }).encode()

    def anfrage(self, url="https://api.example.com/v1/chat/completions", **kw):
        return httpx.Request("POST", url, content=self.koerper(**kw), headers={"content-type": "application/json"})

    def test_cloud_wird_geschwaerzt(self):
        neu = PS.httpx_anfrage(self.anfrage(), loopback=False)
        daten = json.loads(neu.content)
        teil = daten["messages"][0]["content"]
        self.assertEqual(r"Lies %USERPROFILE%\a.txt mit [GEHEIM]", teil[0]["text"])
        self.assertEqual("data:image/png;base64,QUtJQQ", teil[1]["image_url"]["url"])
        self.assertEqual(str(len(neu.content)), neu.headers["content-length"])
        self.assertEqual({"anfragen", "geheim", "ordner", "namen"}, set(PS.stand()))

    def test_endpunkte(self):
        for pfad in ("/v1/chat/completions", "/v1/responses", "/v1/messages",
                     "/v1beta/models/gemini:generateContent"):
            neu = PS.httpx_anfrage(self.anfrage("https://api.example.com" + pfad), loopback=False)
            self.assertIn(b"[GEHEIM]", neu.content, pfad)
        for url in ("https://api.example.com/oauth/token", "https://api.example.com/v1/embeddings"):
            alt = self.anfrage(url)
            self.assertIs(alt, PS.httpx_anfrage(alt, loopback=False), url)

    def test_lokal_bleibt_lokal(self):
        alt = self.anfrage("http://127.0.0.1:11434/v1/chat/completions", modell="gemma3:4b")
        self.assertIs(alt, PS.httpx_anfrage(alt, loopback=True))
        wolke = self.anfrage("http://127.0.0.1:11434/v1/chat/completions", modell="gpt-oss:120b-cloud")
        self.assertIn(b"[GEHEIM]", PS.httpx_anfrage(wolke, loopback=True).content)   # Ollama reicht weiter

    def test_ausgeschaltet_und_get(self):
        self.schalter["privatschutz"] = False
        alt = self.anfrage()
        self.assertIs(alt, PS.httpx_anfrage(alt, loopback=False))
        self.schalter["privatschutz"] = True
        holen = httpx.Request("GET", "https://api.example.com/v1/chat/completions")
        self.assertIs(holen, PS.httpx_anfrage(holen, loopback=False))
        self.schalter["privatschutz_namen"] = False
        neu = json.loads(PS.httpx_anfrage(self.anfrage(), loopback=False).content)
        self.assertEqual(r"Lies C:\Users\test_user\a.txt mit [GEHEIM]", neu["messages"][0]["content"][0]["text"])

    def test_netzzwang_reicht_die_geschwaerzte_anfrage_weiter(self):
        import netzzwang
        gesehen = []

        def senden(_self, request):
            gesehen.append(request)
            return httpx.Response(200, request=request)
        with mock.patch.object(httpx.HTTPTransport, "handle_request", senden):
            netzzwang._httpx_patchen()                     # ersetzt die (gepatchte) Methode dieser Klasse
            httpx.HTTPTransport().handle_request(self.anfrage())
        self.assertIn(b"[GEHEIM]", gesehen[0].content)
        self.assertNotIn(b"exampleKey", gesehen[0].content)

    def test_fehler_beim_schwaerzen_sperrt(self):
        with mock.patch.object(PS, "_walk", side_effect=RuntimeError("kaputt")):
            with self.assertRaises(PS.Gesperrt):
                PS.httpx_anfrage(self.anfrage(), loopback=False)
            lokal = self.anfrage("http://127.0.0.1:11434/v1/chat/completions", modell="gemma3:4b")
            self.assertIs(lokal, PS.httpx_anfrage(lokal, loopback=True))       # lokal: nichts zu schwärzen

    def test_unlesbarer_koerper_an_die_cloud_sperrt(self):
        def strom():
            yield b'{"model": "gpt-5", "messages": "exampleKey1234567890abc"}'
        wolke = httpx.Request("POST", "https://api.example.com/v1/chat/completions", content=strom(),
                              headers={"content-type": "application/json"})
        with self.assertRaises(PS.Gesperrt):
            PS.httpx_anfrage(wolke, loopback=False)
        hochladen = httpx.Request("POST", "https://api.example.com/upload", content=strom(),
                                  headers={"content-type": "application/json"})
        self.assertIs(hochladen, PS.httpx_anfrage(hochladen, loopback=False))

    def test_netzzwang_sendet_bei_fehler_nichts(self):
        import netzzwang
        gesehen = []

        def senden(_self, request):
            gesehen.append(request)
            return httpx.Response(200, request=request)
        for fehler in (PS.Gesperrt("x"), RuntimeError("unerwartet")):
            with mock.patch.object(httpx.HTTPTransport, "handle_request", senden), \
                    mock.patch.object(PS, "httpx_anfrage", side_effect=fehler):
                netzzwang._httpx_patchen()
                with self.assertRaises(httpx.ConnectError):
                    httpx.HTTPTransport().handle_request(self.anfrage())
                if isinstance(fehler, RuntimeError):            # unerwarteter Fehler: Abrufe ohne Inhalt laufen weiter
                    httpx.HTTPTransport().handle_request(httpx.Request("GET", "https://api.example.com/v1/models"))
        self.assertEqual(["GET"], [r.method for r in gesehen])


class Verlauf(_Umgebung):
    koerper = Anfragen.koerper
    anfrage = Anfragen.anfrage

    def setUp(self):
        super().setUp()
        PS._verlauf.clear()
        PS._vorschau.update(zeit=0.0, ziel="", text="")

    def test_verbindungen_und_vorschau(self):
        PS.httpx_anfrage(self.anfrage(), loopback=False)
        PS.httpx_anfrage(httpx.Request("GET", "https://huggingface.co/api/models"), loopback=False)
        PS.httpx_anfrage(httpx.Request("GET", "http://127.0.0.1:8080/health"), loopback=True)
        v = PS.verlauf()
        self.assertEqual([("lokal", "127.0.0.1"), ("netz", "huggingface.co"), ("ki-cloud", "api.example.com")],
                         [(e["art"], e["ziel"]) for e in v])
        self.assertEqual(2, v[2]["geschwaerzt"])
        self.assertEqual("test_privatschutz", v[0]["modul"])                         # der Auslöser, nicht httpx
        self.assertIn("☁ KI · POST api.example.com · test_privatschutz · 🕶 2", PS.verlauf_text())
        self.assertEqual(r"Lies %USERPROFILE%\a.txt mit [GEHEIM]", PS.vorschau()["text"])
        self.assertIn("api.example.com", PS.vorschau_text())

    def test_ausgeschaltet_zeigt_den_klartext(self):
        self.schalter["privatschutz"] = False
        PS.httpx_anfrage(self.anfrage(), loopback=False)
        self.assertEqual(("ki-cloud", 0), (PS.verlauf()[0]["art"], PS.verlauf()[0]["geschwaerzt"]))
        self.assertIn("exampleKey", PS.vorschau()["text"])

    def test_leer_und_obergrenze(self):
        self.assertIn("noch keine", PS.verlauf_text())
        self.assertIn("Noch keine", PS.vorschau_text())
        for _ in range(PS.VERLAUF_MAX + 5):
            PS.httpx_anfrage(httpx.Request("GET", "https://example.com/"), loopback=False)
        self.assertEqual(PS.VERLAUF_MAX, len(PS.verlauf()))


class Controllcenter(_Umgebung):
    def test_seite_und_stand(self):
        import kontrollzentrum as KZ
        seite = KZ.einstell_daten("privatschutz")
        felder = {f["schluessel"]: f for a in seite["abschnitte"] for f in a["felder"]}
        self.assertEqual({"privatschutz", "privatschutz_namen", "@privatschutz", "@vorschau", "@verbindungen"},
                         set(felder))
        self.assertTrue(felder["@privatschutz"]["wert"].startswith("An"))
        self.assertIn("privatschutz", KZ.EINSTELL_IDS)
        self.assertEqual(({"privatschutz": False}, None), KZ.einstell_werte_pruefen("privatschutz",
                                                                                    {"privatschutz": False}))
        self.schalter["privatschutz"] = False
        self.assertTrue(PS.stand_text().startswith("Aus"))


if __name__ == "__main__":
    unittest.main()
