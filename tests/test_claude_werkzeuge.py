"""Claude mit echten Tool-Aufrufen: Denk-Blöcke (mit Signatur) gehen innerhalb einer
Werkzeug-Kette mit den Ergebnissen zurück, das übrige NemiCLI sieht weiter nur Text.
Ein Schein-Client ersetzt die API – kein Netz, keine Kosten.

python -m unittest tests.test_claude_werkzeuge
"""
import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    import chat as C          # noqa: E402  (engines/chat.py, Anthropic)
except Exception:             # pragma: no cover - ohne anthropic-Paket
    C = None


class _Block(NS):
    def model_dump(self, exclude_none=False):
        return {k: v for k, v in vars(self).items() if not (exclude_none and v is None)}


class _Strom:
    def __init__(self, texte, inhalt):
        self.texte, self.inhalt = texte, inhalt

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    def __aiter__(self):
        async def gen():
            for t in self.texte:
                yield NS(type="content_block_delta", delta=NS(type="text_delta", text=t))
        return gen()

    async def get_final_message(self):
        return NS(content=self.inhalt)


class _Client:
    def __init__(self, antworten):
        self.antworten, self.aufrufe = list(antworten), []
        self.messages = NS(stream=self._stream)

    def _stream(self, **kw):
        self.aufrufe.append(kw)
        return _Strom(*self.antworten.pop(0))


@unittest.skipIf(C is None, "anthropic fehlt")
class ClaudeWerkzeugKetteTests(unittest.TestCase):

    def _lauf(self, chat, text):
        async def los():
            return [e async for e in chat.stream(text)]
        return asyncio.run(los())

    def test_kette_mit_denkbloecken_dann_wieder_text(self):
        denken = _Block(type="thinking", thinking="Erst die Datei lesen.", signature="sig1")
        aufruf = _Block(type="tool_use", id="t1", name="datei_lesen", input={"pfad": "a.txt"})
        client = _Client([
            (["Ich schaue nach."], [denken, _Block(type="text", text="Ich schaue nach."), aufruf]),
            (["Steht drin: Hallo."], [_Block(type="text", text="Steht drin: Hallo.")]),
            (["Gern."], [_Block(type="text", text="Gern.")]),
        ])
        with mock.patch.object(C, "AsyncAnthropic", lambda **kw: client), \
                mock.patch.object(C.persona, "build_system_prompt_async", mock.AsyncMock(return_value="SYS")), \
                mock.patch.object(C.persona, "runden_teile", lambda *_a: []), \
                mock.patch.object(C.pricing, "kuerzen", lambda b: None), \
                mock.patch.object(C.pricing, "aufraeum_hinweis", lambda b: None):
            chat = C.Chat(model="claude-test")
            text = "".join(e["text"] for e in self._lauf(chat, "Lies a.txt") if e["type"] == "text")
            self.assertIn('```aktion\n{"tool": "datei_lesen", "pfad": "a.txt"}\n```', text)
            self.assertIn("datei_lesen", {t["name"] for t in client.aufrufe[0]["tools"]})

            self._lauf(chat, "Ergebnis von 'datei_lesen' (erfolgreich):\nHallo")
            verlauf = client.aufrufe[1]["messages"]
            self.assertEqual([m["role"] for m in verlauf], ["user", "assistant", "user"])
            self.assertEqual(verlauf[1]["content"][0], {"type": "thinking", "thinking": "Erst die Datei lesen.",
                                                        "signature": "sig1"})
            self.assertEqual(verlauf[2]["content"], [{"type": "tool_result", "tool_use_id": "t1",
                                                      "content": "Ergebnis von 'datei_lesen' (erfolgreich):\nHallo"}])

            self._lauf(chat, "Danke!")                  # echte Nachricht: alles wieder Text
            verlauf = client.aufrufe[2]["messages"]
            self.assertTrue(all(isinstance(m["content"], str) for m in verlauf))
            self.assertEqual([m["role"] for m in chat.messages], ["user", "assistant"] * 3)

    def test_cache_punkte_und_zusatz_an_der_nachricht(self):
        """Werkzeuge und Systemprompt tragen den Cache-Punkt und bleiben über die Runden gleich; Treffer der Runde
        stehen vor der letzten echten Nachricht, alte lange Ergebnisse sind gekürzt."""
        aufruf = _Block(type="tool_use", id="t1", name="datei_lesen", input={"pfad": "a.txt"})
        client = _Client([(["a"], [_Block(type="text", text="a")]), (["b"], [_Block(type="text", text="b"), aufruf]),
                          (["c"], [_Block(type="text", text="c")])])
        zusatz = iter([["TREFFER-1"], ["TREFFER-2"], ["TREFFER-2", "ANLEITUNG-WERKZEUG"]])
        with mock.patch.object(C, "AsyncAnthropic", lambda **kw: client), \
                mock.patch.object(C.persona, "build_system_prompt_async", mock.AsyncMock(return_value="SYS")), \
                mock.patch.object(C.persona, "runden_teile", lambda *_a: next(zusatz)), \
                mock.patch.object(C.pricing, "kuerzen", lambda b: None), \
                mock.patch.object(C.pricing, "aufraeum_hinweis", lambda b: None):
            chat = C.Chat(model="claude-test")
            chat.messages = [{"role": "user", "content": "alt"}, {"role": "assistant", "content": "x"},
                             {"role": "user", "content": "Ergebnis von 'web_lesen' (ok):\n" + "w" * 9000},
                             {"role": "assistant", "content": "y"}]
            self._lauf(chat, "Frage eins")
            self._lauf(chat, "Frage zwei")
            self._lauf(chat, "Ergebnis von 'datei_lesen' (erfolgreich):\nHallo")
        systeme = [a["system"] for a in client.aufrufe]
        self.assertEqual(systeme[0], [{"type": "text", "cache_control": {"type": "ephemeral"}, "text": "SYS"}])
        self.assertTrue(all(s == systeme[0] for s in systeme))
        self.assertEqual({"type": "ephemeral"}, client.aufrufe[0]["tools"][-1]["cache_control"])
        erste = client.aufrufe[0]["messages"]
        self.assertTrue(erste[-1]["content"].startswith("TREFFER-1\n\n" + C.GS.NACHRICHT_MARKE))
        self.assertIn("Zeichen gekürzt", erste[2]["content"])
        self.assertEqual("Frage eins", chat.messages[4]["content"])          # gespeichert ohne Zusatz
        kette = client.aufrufe[2]["messages"]                              # Werkzeug-Schritt: Zusatz bleibt vorn
        echte = [m for m in kette if m["role"] == "user" and isinstance(m["content"], str)]
        self.assertTrue(echte[-2]["content"].startswith("TREFFER-1"))       # bleibt an seiner Nachricht
        self.assertTrue(echte[-1]["content"].startswith("TREFFER-2"))
        self.assertEqual("tool_result", kette[-1]["content"][0]["type"])
        self.assertEqual({"type": "text", "text": "ANLEITUNG-WERKZEUG"}, kette[-1]["content"][-1])  # nur das Neue
        self.assertEqual(client.aufrufe[1]["messages"], kette[:len(client.aufrufe[1]["messages"])])  # wächst nur
        self.assertEqual({"type": "ephemeral"}, client.aufrufe[0]["extra_body"]["cache_control"])

    def test_nutzung_zaehlt_den_cache_mit(self):
        n = C.nutzung(NS(input_tokens=100, output_tokens=7, cache_read_input_tokens=9000,
                         cache_creation_input_tokens=500))
        self.assertEqual((n["input"], n["cache_lesen"], n["cache_schreiben"], n["output"]), (9600, 9000, 500, 7))
        self.assertEqual(C.nutzung(NS(input_tokens=5, output_tokens=1))["input"], 5)

    def test_ergebnisse_den_aufrufen_zuordnen(self):
        text = "Ergebnis von 'a' (erfolgreich):\nx\n\nErgebnis von 'b' (fehlgeschlagen):\ny"
        r = C.ergebnisse_zuordnen(text, [("1", "a"), ("2", "b")])
        self.assertEqual([x["content"] for x in r], ["Ergebnis von 'a' (erfolgreich):\nx",
                                                    "Ergebnis von 'b' (fehlgeschlagen):\ny"])
        r = C.ergebnisse_zuordnen("Abgebrochen.", [("1", "a"), ("2", "b")])
        self.assertEqual([x["tool_use_id"] for x in r], ["1", "2"])
        self.assertEqual(r[0]["content"], "Abgebrochen.")


if __name__ == "__main__":
    unittest.main()
