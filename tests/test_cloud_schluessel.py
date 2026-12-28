"""Cloud-Schlüssel: Verhalten ohne, mit falschem und mit gültigem Schlüssel; er erscheint nie im Klartext.

python -m unittest discover -s tests -p test_cloud_schluessel.py

Der Netz-Teil läuft nur mit NEMICLI_LIVE_OLLAMA_KEY (nur als Umgebungsvariable setzen, nie in eine Datei schreiben).
NEMICLI_LIVE_MODELL wählt das Modell. Meldungen enthalten den Schlüssel nie, auch nicht bei einem Fehlschlag.
"""

import asyncio
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for sub in ("tests", "core", "engines", "tools", "ui"):
    if str(ROOT / sub) not in sys.path:
        sys.path.insert(0, str(ROOT / sub))
import main_quelle  # noqa: E402,F401

import cloudprovider as P  # noqa: E402
import fehlertext          # noqa: E402
import httpx               # noqa: E402
import keyvault            # noqa: E402
import paths               # noqa: E402
import privatschutz        # noqa: E402
from cloud import CloudChat  # noqa: E402

ERFUNDEN = "0123456789abcdef0123456789abcdef.TESTTESTTESTTESTTESTTEST"
LIVE = os.environ.get("NEMICLI_LIVE_OLLAMA_KEY", "").strip()
MODELL = os.environ.get("NEMICLI_LIVE_MODELL", "").strip()
ANBIETER = P.CLOUD["ollama_cloud"]


def _umgebung(wert: str | None):
    neu = {k: v for k, v in os.environ.items() if k != ANBIETER.env}
    if wert is not None:
        neu[ANBIETER.env] = wert
    return patch.dict(os.environ, neu, clear=True)


class OhneNetz(unittest.TestCase):
    def test_ohne_schluessel_nicht_verfuegbar(self):
        for wert in (None, ""):
            with self.subTest(wert=wert), _umgebung(wert):
                self.assertFalse(ANBIETER.available())
                with self.assertRaisesRegex(RuntimeError, "Kein API-Key"):
                    CloudChat("ollama_cloud", "modell")

    def test_schluessel_nur_im_kopf_und_nur_ueber_https(self):
        with _umgebung(ERFUNDEN):
            self.assertTrue(ANBIETER.available())
            self.assertEqual({"Authorization": f"Bearer {ERFUNDEN}"}, P._auth_headers(ANBIETER))
        for adresse in (ANBIETER.chat_base, ANBIETER.list_url, P.CLOUD_SHOW_URL):
            self.assertTrue(adresse.startswith("https://ollama.com/"), adresse)

    def test_abgelehnter_schluessel_wird_erklaert_aber_nicht_genannt(self):
        for status in (401, 403):
            with self.subTest(status=status), _umgebung(ERFUNDEN), \
                    patch.object(P.httpx, "get", return_value=httpx.Response(status, text=ERFUNDEN)):
                with self.assertRaises(RuntimeError) as f:
                    P.liste_abholen(ANBIETER)
                self.assertIn("lehnt den API-Schlüssel ab", str(f.exception))
                self.assertNotIn(ERFUNDEN, str(f.exception))
                self.assertNotIn(ERFUNDEN, fehlertext.klar(f.exception))

    def test_anzeige_verdeckt_den_schluessel(self):
        self.assertNotIn(ERFUNDEN[8:], keyvault.mask(ERFUNDEN))
        self.assertNotIn("abc", keyvault.mask("abc"))

    def test_schluessel_im_text_wird_geschwaerzt(self):
        with patch.object(privatschutz, "_eigene_schluessel", return_value=[ERFUNDEN]):
            text, _ = privatschutz.schwaerzen(f"Mein Schlüssel ist {ERFUNDEN}.", namen=False)
        self.assertNotIn(ERFUNDEN, text)

    @unittest.skipUnless(keyvault.available(), "braucht die Windows-Kryptografie")
    def test_verschluesselt_und_zurueck(self):
        zu = keyvault.encrypt(ERFUNDEN)
        self.assertTrue(keyvault.is_encrypted(zu))
        self.assertNotIn(ERFUNDEN, zu)
        self.assertEqual(ERFUNDEN, keyvault.decrypt(zu))


@unittest.skipUnless(LIVE, "ohne NEMICLI_LIVE_OLLAMA_KEY kein Netz-Test")
class MitNetz(unittest.TestCase):
    """assertTrue statt assertIn/assertEqual, wo der Schlüssel beteiligt ist: die Meldung zeigte ihn sonst."""

    @classmethod
    def setUpClass(cls):
        with _umgebung(LIVE):
            cls.modelle = [m for m in P._parse_models(ANBIETER, P.liste_abholen(ANBIETER)) if ANBIETER.keep(m)]
        cls.modell = MODELL or next(iter(cls.modelle), "")

    def _fragen(self, schluessel: str, frage: str) -> str:
        async def lauf():
            chat = CloudChat("ollama_cloud", self.modell)
            try:
                return await chat.client.chat.completions.create(
                    model=self.modell, messages=[{"role": "user", "content": frage}])
            finally:
                await chat.client.close()
        with _umgebung(schluessel):
            return asyncio.run(lauf()).choices[0].message.content or ""

    def test_liste_enthaelt_das_modell(self):
        self.assertTrue(self.modelle)
        self.assertIn(self.modell, self.modelle)

    def test_gueltiger_schluessel_antwortet(self):
        antwort = self._fragen(LIVE, "Antworte nur mit dem Wort: BEREIT")
        self.assertIn("BEREIT", antwort.upper())
        self.assertTrue(LIVE not in antwort)

    def test_falscher_schluessel_wird_abgelehnt(self):
        with self.assertRaises(Exception) as f:
            self._fragen(ERFUNDEN, "Hallo")
        self.assertIn(getattr(f.exception, "status_code", 0), (401, 403))
        self.assertNotIn(ERFUNDEN, fehlertext.klar(f.exception))

    def test_faehigkeiten_des_modells(self):
        with _umgebung(LIVE):
            self.assertIsInstance(P._cloud_show(self.modell), dict)

    def test_schluessel_landet_in_keiner_datei(self):
        self._fragen(LIVE, "Antworte nur mit: ok")
        roh = LIVE.encode()
        funde = [p.name for p in Path(paths.DATEN).rglob("*")
                 if p.is_file() and p.stat().st_size < 20_000_000 and roh in p.read_bytes()]
        self.assertEqual([], funde)


if __name__ == "__main__":
    unittest.main()
