"""Bilderreihe in der Kugel, ganzer Weg: Antwort des Modells → Freigabe im Wache-Prozess → Malen → Ergebnis.
Nur Modell und Bild-Motor sind Attrappen."""
import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in (".", "core", "engines", "tools", "ui", "tests"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import actions      # noqa: E402
import hintergrund  # noqa: E402
import imagegen     # noqa: E402
import main         # noqa: E402
import modes        # noqa: E402
import plan         # noqa: E402
import taetigkeit   # noqa: E402
import vonsichaus   # noqa: E402


class _Modell:
    def __init__(self, *antworten):
        self.antworten, self.eingaben, self.messages = list(antworten), [], []

    async def stream(self, text, images=None):
        self.eingaben.append(text)
        self.messages.append({"role": "user", "content": text})
        antwort = self.antworten.pop(0)
        self.messages.append({"role": "assistant", "content": antwort})
        yield {"type": "text", "text": antwort}


def _serie(n):
    return "```aktion\n" + json.dumps({"tool": "bild_serie", "varianten": [f"a red fox {i}" for i in range(n)]}) + "\n```"


class KugelSerie(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ordner, self.ziffern = Path(tmp.name), []

        def paint(prompt, **kw):
            with taetigkeit.bild():
                self.ziffern.append(taetigkeit.bilder_text(plan.medien_gesamt()))
                pfad = self.ordner / f"bild{len(self.ziffern)}.png"
                pfad.write_bytes(b"png")
                return str(pfad)

        for p in (mock.patch.object(imagegen, "paint", paint),
                  mock.patch.object(imagegen, "missing_reason_aktiv", return_value=""),
                  mock.patch.object(imagegen, "gesicht_nachbessern", side_effect=lambda pfad, **k: pfad),
                  mock.patch.object(actions, "_schmied_vor", return_value=""),
                  mock.patch.object(actions, "_schmied_merken"),
                  mock.patch.object(actions, "_schmied_hinweis", return_value=""),
                  mock.patch.object(actions.os, "startfile", create=True),
                  mock.patch.object(hintergrund, "starten", side_effect=AssertionError("nicht im Hintergrund")),
                  mock.patch.dict(main.SESSION, {"model": "anthropic:test"})):      # Cloud: sonst Hintergrund
            p.start()
            self.addCleanup(p.stop)
        alt = modes.current()
        self.addCleanup(modes.set_mode, alt)
        self.addCleanup(modes.wache_dienst, False)
        self.addCleanup(modes.kugel_runde, False)
        self.addCleanup(taetigkeit.bilder_neu)
        self.addCleanup(plan.runde_neu)
        modes.set_mode("lesen")            # so läuft der Wache-Prozess
        modes.wache_dienst(True)
        modes.kugel_runde(True)
        taetigkeit.bilder_neu()

    def _runde(self, *antworten):
        modell = _Modell(*antworten)
        asyncio.run(main.converse(modell, "Mal fünf Füchse"))
        return modell.eingaben[-1]

    def test_fuenf_bilder_nacheinander_mit_ziffer(self):
        ergebnis = self._runde(_serie(5), "Fertig!")
        self.assertEqual(["1/5", "2/5", "3/5", "4/5", "5/5"], self.ziffern)
        self.assertIn("5/5 Bilder", ergebnis)

    def test_sechs_sind_zu_viel(self):
        ergebnis = self._runde(_serie(6), "Schade.")
        self.assertEqual([], self.ziffern)
        self.assertIn("höchstens 5", ergebnis)

    def test_ueberraschung_merkt_sich_jedes_bild(self):
        self.addCleanup(vonsichaus.runde, False)
        vonsichaus.runde(True)
        with mock.patch.object(vonsichaus, "bild_erlaubt", return_value=(True, "")):
            self._runde(_serie(3), "Für dich!")
        self.assertEqual(3, len(vonsichaus.runden_bilder()))
        actions.os.startfile.assert_not_called()

    def test_serie_haelt_an_wenn_ein_spiel_startet(self):
        self.addCleanup(vonsichaus.runde, False)
        vonsichaus.runde(True)
        frei = lambda *_a: (len(vonsichaus.runden_bilder()) < 2, "spiel.exe belegt die Grafikkarte")
        with mock.patch.object(vonsichaus, "bild_erlaubt", side_effect=frei):
            ergebnis = self._runde(_serie(4), "Für dich!")
        self.assertEqual(2, len(vonsichaus.runden_bilder()))
        self.assertIn("Ab Bild 3 nicht gemalt", ergebnis)


if __name__ == "__main__":
    unittest.main()
