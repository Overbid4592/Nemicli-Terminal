"""Die Clients der Cloud-Anbieter gehen durch Netz-Zwang und Privatschutz – egal, welche HTTP-Bibliothek sie nutzen."""
import asyncio
import inspect
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "engines", "tools", "ui", "tests"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import anthropic                                        # noqa: E402
import openai                                           # noqa: E402
import netzzwang                                        # noqa: E402
from test_privatschutz import _Umgebung                 # noqa: E402

TEXT = "Schlüssel exampleKey1234567890abc auf RECHNER-77"


class EchteClients(_Umgebung):
    def _transport(self, client):
        """Klasse und Methode, über die dieser Client wirklich sendet."""
        klasse = type(client._client._transport)
        name = "handle_async_request" if hasattr(klasse, "handle_async_request") else "handle_request"
        return next(k for k in klasse.__mro__ if name in k.__dict__), name

    def _senden(self, client, aufruf):
        klasse, name = self._transport(client)
        gesendet = []

        def ende(_self, request):
            gesendet.append(request.content)
            raise RuntimeError("Test: nicht ins Netz")

        async def ende_async(_self, request):
            ende(_self, request)
        with mock.patch.object(klasse, name, ende_async if "async" in name else ende):
            netzzwang._httpx_patchen()
            try:
                r = aufruf(client)
                if inspect.isawaitable(r):
                    async def warten():
                        await r
                    asyncio.run(warten())
            except Exception:
                pass
        return gesendet

    def test_geschwaerzt_ueber_jeden_client(self):
        nachricht = [{"role": "user", "content": TEXT}]
        def chat(c): return c.chat.completions.create(model="m", messages=nachricht)
        def claude(c): return c.messages.create(model="m", max_tokens=5, messages=nachricht)
        for art, aufruf in ((openai.OpenAI, chat), (openai.AsyncOpenAI, chat),
                            (anthropic.Anthropic, claude), (anthropic.AsyncAnthropic, claude)):
            with self.subTest(art.__name__):
                c = art(base_url="https://api.example.com/v1", api_key="x", max_retries=0)
                gesendet = self._senden(c, aufruf)
                self.assertEqual(1, len(gesendet))
                self.assertIn(b"[GEHEIM]", gesendet[0])
                self.assertNotIn(b"exampleKey", gesendet[0])
                self.assertNotIn(b"RECHNER-77", gesendet[0])

    def test_unlesbares_und_klartext_werden_nicht_gesendet(self):
        def kaputt(c): return c.post("/chat/completions", cast_to=object, content=b'{"model": "x"',
                                     options={"headers": {"content-type": "application/json"}})
        for adresse in ("https://api.example.com/v1", "http://api.example.com/v1"):
            c = openai.OpenAI(base_url=adresse, api_key="x", max_retries=0)
            self.assertEqual([], self._senden(c, kaputt))

    def test_entfernen_stellt_alles_zurueck(self):
        klasse, name = self._transport(openai.OpenAI(base_url="https://api.example.com/v1", api_key="x"))
        vorher = klasse.__dict__[name]
        netzzwang._merken()
        netzzwang._httpx_patchen()
        self.assertIsNot(vorher, klasse.__dict__[name])
        netzzwang.entfernen()
        self.assertIs(vorher, klasse.__dict__[name])


if __name__ == "__main__":
    unittest.main()
