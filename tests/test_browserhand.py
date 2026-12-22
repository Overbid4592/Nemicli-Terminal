"""Offline-Tests: Browser-Hand (tools/browserhand.py) – nur im Chrome-Zug, Sperren vor der Frage, Fragen in jedem
Modus, „Ja, auf dieser Seite“ nur bis Antwortende und nur auf demselben Host, Seite als Fremdinhalt.

python -m unittest discover -s tests -p test_browserhand.py
"""

import asyncio
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    sys.path.insert(0, str(ROOT / sub))

import actions                                    # noqa: E402
import browserhand as H                           # noqa: E402
import fremddaten                                 # noqa: E402
import modes                                      # noqa: E402
import notstopp                                   # noqa: E402
import sicherheit                                 # noqa: E402

SEITE = {"ok": True, "url": "https://example.org/start", "titel": "Beispiel", "text": "Willkommen auf der Seite.",
         "elemente": [{"nr": 1, "art": "link", "text": "Startseite", "ziel": "example.org/"},
                      {"nr": 2, "art": "feld", "text": "Suche"},
                      {"nr": 3, "art": "knopf", "text": "Mehr anzeigen"},
                      {"nr": 4, "art": "knopf", "text": "Jetzt kaufen"},
                      {"nr": 5, "art": "feld", "text": "Passwort", "gesperrt": True},
                      {"nr": 6, "art": "haken", "text": "Newsletter", "an": False}],
         "mehr": True}


class Erweiterung:
    """Schein-Erweiterung: merkt sich die Aufträge, antwortet mit einer Seite."""

    def __init__(self, seite=None):
        self.auftraege = []
        self.seite = dict(seite or SEITE)

    def __call__(self, aktion, warten):
        self.auftraege.append(aktion)
        antwort = dict(self.seite)
        if aktion["art"] != "ansehen":
            antwort["getan"] = f"{aktion['art']} erledigt"
        return antwort


class OhneChromeZug(unittest.TestCase):
    def test_gesperrt_ausserhalb_der_leiste(self):
        grund = H.sperr_grund({"tool": "browser_ansehen"})
        self.assertIn("nur in der Chrome-Seitenleiste", grund)
        self.assertEqual(grund, sicherheit.sperr_grund({"tool": "browser_ansehen"}))
        self.assertFalse(H.ohne_frage({"tool": "browser_klicken", "nr": 3}))

    def test_andere_werkzeuge_unberuehrt(self):
        self.assertIsNone(H.sperr_grund({"tool": "web_suche", "suche": "x"}))

    def test_im_prompt_und_registriert(self):
        for name in H.WERKZEUGE:
            self.assertIn(name, actions.ACTIONS)
        for name in H.FRAGEN:
            self.assertTrue(actions.ACTIONS[name]["confirm"], name)
            self.assertIn(name, modes.IMMER_FRAGEN)
        self.assertIn("browser_ansehen", modes.READ_TOOLS)


class ImChromeZug(unittest.TestCase):
    def setUp(self):
        self.ext = Erweiterung()
        cm = H.leitung(self.ext)
        cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        taint = mock.patch.object(actions, "_web_taint", False)     # actions.run markiert Netzinhalt
        taint.start()
        self.addCleanup(taint.stop)

    def ansehen(self):
        return H.ausfuehren({"tool": "browser_ansehen"})

    def test_erst_ansehen_dann_klicken(self):
        self.assertIn("Erst browser_ansehen", H.sperr_grund({"tool": "browser_klicken", "nr": 3}))
        text, ok, bilder = self.ansehen()
        self.assertTrue(ok)
        self.assertIsNone(bilder)
        self.assertIn(fremddaten.NETZ_MARKE, text)                 # Seite = Fremdinhalt aus dem Netz
        self.assertIn("3 · Knopf · Mehr anzeigen", text)
        self.assertIn("5 · 🔒 gesperrt", text)
        self.assertIn("6 · Haken · Newsletter [aus]", text)
        self.assertIn("weiter unten gibt es mehr", text)
        self.assertIsNone(H.sperr_grund({"tool": "browser_klicken", "nr": "3"}))
        H.ausfuehren({"tool": "browser_klicken", "nr": "#3"})
        self.assertEqual({"art": "klicken", "nr": 3}, self.ext.auftraege[-1])

    def test_sperren_vor_der_frage(self):
        self.ansehen()
        self.assertIn("gibt es auf der zuletzt gesehenen Seite nicht", H.sperr_grund({"tool": "browser_klicken", "nr": 99}))
        self.assertIn("Passwort- und Zahlungsfelder", H.sperr_grund({"tool": "browser_tippen", "nr": 5, "text": "x"}))
        self.assertIn("kein Eingabefeld", H.sperr_grund({"tool": "browser_tippen", "nr": 3, "text": "x"}))
        self.assertIn("braucht text", H.sperr_grund({"tool": "browser_tippen", "nr": 2, "text": " "}))
        self.assertIsNone(H.sperr_grund({"tool": "browser_tippen", "nr": 2, "text": "Katzen"}))
        for url in ("http://example.org", "https://user:pw@example.org", "javascript:alert(1)", "https://a b.de"):
            self.assertIsNotNone(H.sperr_grund({"tool": "browser_oeffnen", "url": url}), url)
        self.assertIsNone(H.sperr_grund({"tool": "browser_oeffnen", "url": "https://example.org/a?b=1"}))
        self.assertIsNotNone(H.sperr_grund({"tool": "browser_suchen", "suche": ""}))
        self.assertIsNotNone(H.sperr_grund({"tool": "browser_scrollen", "richtung": "seitwärts"}))
        # Gesperrtes kommt nie bei der Erweiterung an
        vorher = len(self.ext.auftraege)
        text, ok, _ = H.ausfuehren({"tool": "browser_tippen", "nr": 5, "text": "geheim"})
        self.assertFalse(ok)
        self.assertEqual(vorher, len(self.ext.auftraege))

    def test_nur_gepruefte_felder_gehen_raus(self):
        self.ansehen()
        H.ausfuehren({"tool": "browser_tippen", "nr": 2, "text": "Katzen", "enter": "ja", "extra": "x"})
        self.assertEqual({"art": "tippen", "nr": 2, "text": "Katzen", "enter": True}, self.ext.auftraege[-1])

    def test_fragen_und_optionen(self):
        self.ansehen()
        klick = {"tool": "browser_klicken", "nr": 3}
        kauf = {"tool": "browser_klicken", "nr": 4}
        self.assertIn("„Mehr anzeigen“", sicherheit.frage(klick))
        self.assertIn("example.org", sicherheit.frage(klick))
        self.assertEqual(["yes", "seite", "no"], [w for w, _ in sicherheit.optionen(klick)])
        self.assertTrue(H.kritisch(kauf))
        self.assertIn("⚠", sicherheit.frage(kauf))
        self.assertEqual(["yes", "no"], [w for w, _ in sicherheit.optionen(kauf)])     # Kaufen: immer einzeln
        abschicken = {"tool": "browser_tippen", "nr": 2, "text": "x", "enter": "ja"}
        self.assertTrue(H.kritisch(abschicken))
        self.assertEqual(["yes", "no"], [w for w, _ in sicherheit.optionen({"tool": "browser_suchen", "suche": "x"})])
        self.assertIn("„Mehr anzeigen“", actions.describe(klick))

    def test_seite_freigabe_nur_hier_und_jetzt(self):
        self.ansehen()
        klick = {"tool": "browser_klicken", "nr": 3}
        self.assertFalse(H.ohne_frage(klick))
        H.seite_freigeben(klick)
        self.assertTrue(H.ohne_frage(klick))
        self.assertTrue(H.ohne_frage({"tool": "browser_tippen", "nr": 2, "text": "x"}))
        self.assertFalse(H.ohne_frage({"tool": "browser_klicken", "nr": 4}))               # Kaufen fragt weiter
        self.assertFalse(H.ohne_frage({"tool": "browser_oeffnen", "url": "https://example.org"}))
        self.ext.seite = dict(SEITE, url="https://anders.example.net/")
        H.ausfuehren({"tool": "browser_klicken", "nr": 1})                                  # anderer Host
        self.assertFalse(H.ohne_frage(klick))

    def test_unklare_knoepfe_fragen_trotz_freigabe(self):
        knoepfe = ["", "→", "Weiter", "OK", "Ja, gerne", "Speichern", "Mehr anzeigen"]
        self.ext.seite = dict(SEITE, elemente=[{"nr": i, "art": "knopf", "text": x} for i, x in enumerate(knoepfe, 1)]
                              + [{"nr": 8, "art": "knopf", "text": "Suche", "sendet": True},
                                 {"nr": 9, "art": "link", "text": "Weiter zum Artikel"}])
        self.ansehen()
        H.seite_freigeben({"tool": "browser_klicken", "nr": 7})
        frei = [n for n in range(1, 10) if H.ohne_frage({"tool": "browser_klicken", "nr": n})]
        self.assertEqual([7, 9], frei)

    def test_auswahlliste(self):
        self.ext.seite = dict(SEITE, elemente=[
            {"nr": 1, "art": "auswahl", "text": "Land", "optionen": ["Deutschland", "Österreich"]},
            {"nr": 2, "art": "auswahl", "text": "Menü"}])
        text, _ok, _ = self.ansehen()
        self.assertIn("1 · Auswahl · Land · möglich: Deutschland | Österreich", text)
        wahl = {"tool": "browser_tippen", "nr": 1, "text": "Österreich"}
        self.assertIsNone(H.sperr_grund(wahl))
        self.assertIn("auswählen", H.frage(wahl))
        self.assertIn("kein Eingabefeld", H.sperr_grund(dict(wahl, nr=2)))

    def test_freigabe_endet_mit_dem_zug(self):
        klick = {"tool": "browser_klicken", "nr": 3}
        with H.leitung(Erweiterung()):
            self.ansehen()
            H.seite_freigeben(klick)
            self.assertTrue(H.ohne_frage(klick))
        with H.leitung(Erweiterung()):                          # nächster Zug: wieder fragen
            self.ansehen()
            self.assertFalse(H.ohne_frage(klick))

    def test_nur_dieser_zug_sieht_die_hand(self):
        ergebnis = {}
        t = threading.Thread(target=lambda: ergebnis.setdefault("grund", H.sperr_grund({"tool": "browser_ansehen"})))
        t.start()
        t.join()
        self.assertIn("nur in der Chrome-Seitenleiste", ergebnis["grund"])               # anderer Thread ohne Kontext

    def test_werkzeug_thread_erbt_den_zug(self):
        async def lauf():
            return await actions.run({"tool": "browser_ansehen"})
        res = asyncio.run(lauf())
        self.assertTrue(res.ok, res.text)
        self.assertEqual("ansehen", self.ext.auftraege[-1]["art"])

    def test_bildschirmfoto_wird_gespeichert(self):
        png = "data:image/png;base64,iVBORw0KGgo="
        self.ext.seite = dict(SEITE, bild=png)
        with mock.patch.object(H, "BILD_ORDNER", Path(self._tmp())):
            _text, _ok, bilder = H.ausfuehren({"tool": "browser_ansehen", "bild": "ja"})
        self.assertEqual(1, len(bilder))
        self.assertTrue(Path(bilder[0]).is_file())

    def _tmp(self):
        import tempfile
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        return d.name

    def test_karte_zeigt_nur_den_status(self):
        text, _ok, _ = self.ansehen()
        kurz = H.kurz(text)
        self.assertIn("Seite jetzt: example.org", kurz)
        self.assertNotIn("Willkommen", kurz)


class ModusFragtImmer(unittest.TestCase):
    def setUp(self):
        self.ext = Erweiterung()
        cm = H.leitung(self.ext)
        cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        H.ausfuehren({"tool": "browser_ansehen"})
        self.addCleanup(modes.set_mode, "normal")

    def test_auto_fragt_trotzdem(self):
        modes.set_mode("auto")
        for act in ({"tool": "browser_klicken", "nr": 3}, {"tool": "browser_suchen", "suche": "x"},
                    {"tool": "browser_oeffnen", "url": "https://example.org"}):
            self.assertEqual("ask", modes.decide(act, actions.needs_confirm(act)), act)
        self.assertEqual("run", modes.decide({"tool": "browser_scrollen"}, False))

    def test_gesperrtes_wird_gar_nicht_erst_gefragt(self):
        modes.set_mode("normal")
        act = {"tool": "browser_tippen", "nr": 5, "text": "x"}
        self.assertEqual("block", modes.decide(act, actions.needs_confirm(act)))

    def test_lesen_darf_ansehen(self):
        modes.set_mode("lesen")
        self.assertNotEqual("block", modes.decide({"tool": "browser_ansehen"}, False))
        self.assertEqual("block", modes.decide({"tool": "browser_klicken", "nr": 3}, True))


class LeitungAusDemLoop(unittest.TestCase):
    @staticmethod
    def _loop_ende(loop, t):
        asyncio.run_coroutine_threadsafe(asyncio.sleep(0.05), loop).result(2)   # Abbruch zu Ende laufen lassen
        loop.call_soon_threadsafe(loop.stop)
        t.join(2)
        loop.close()

    def test_esc_bricht_das_warten_ab(self):
        loop = asyncio.new_event_loop()
        t = threading.Thread(target=loop.run_forever, daemon=True)
        t.start()
        self.addCleanup(self._loop_ende, loop, t)

        async def haengt(aktion, warten):
            await asyncio.sleep(60)

        senden = H.senden_ueber(haengt, loop)
        with mock.patch.object(notstopp, "ausgeloest", return_value=True):
            with self.assertRaises(notstopp.Abgebrochen):
                senden({"art": "ansehen"}, 30)

    def test_antwort_kommt_durch(self):
        loop = asyncio.new_event_loop()
        t = threading.Thread(target=loop.run_forever, daemon=True)
        t.start()
        self.addCleanup(self._loop_ende, loop, t)

        async def antwortet(aktion, warten):
            return {"ok": True, "echo": aktion["art"]}

        self.assertEqual({"ok": True, "echo": "ansehen"}, H.senden_ueber(antwortet, loop)({"art": "ansehen"}, 5))


if __name__ == "__main__":
    unittest.main()
