"""ESC beim Einkleiden und Motive-Malen, Outfit-Wunsch während des Tippens, ehrliche Meldung beim Leeren."""
import asyncio
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import kugelbilder as KB                                   # noqa: E402
import memory                                              # noqa: E402
import test_motive as TM                                   # noqa: E402


class EscSitzung(TM._Ordner):
    """ESC im Fenster hält das Malen in der Sitzung an – mitten im Bild."""

    def _ablauf(self, auftrag, daten, *, ask_once=None, malen=None, motive=None):
        import actions
        import imagegen
        import main
        self.addCleanup(setattr, main, "MOTIVE_SENDER", main.MOTIVE_SENDER)
        self.addCleanup(setattr, actions, "MOTIVE_GEAENDERT", actions.MOTIVE_GEAENDERT)
        ereignisse, handler = [], {}

        class Gemeinsam:
            def bereich(self, name, h):
                handler.update(h)
                return mock.Mock(senden=ereignisse.append)

        async def lauf():
            with mock.patch("persoenlichkeiten.active", return_value=types.SimpleNamespace(name=TM.NAME)), \
                    mock.patch("persoenlichkeiten.render_text", return_value=""), \
                    mock.patch.object(KB, "figur", return_value={"beschreibung": "a woman", "seed": 5}), \
                    mock.patch.object(KB, "veraltet", return_value=False), \
                    mock.patch.object(KB, "outfit_malen", side_effect=malen), \
                    mock.patch.object(KB, "motive_malen", side_effect=motive), \
                    mock.patch.object(imagegen, "missing_reason_aktiv", return_value=""):
                ctx = types.SimpleNamespace(backend=types.SimpleNamespace(ask_once=ask_once)) if ask_once else None
                main.start_motive(Gemeinsam(), ctx)
                handler[auftrag](daten)
                await asyncio.sleep(0.3)
                handler["stopp"]({})
                for _ in range(200):
                    if any(e["t"] == "liste" for e in ereignisse):
                        break
                    await asyncio.sleep(0.01)
        asyncio.run(lauf())
        self.assertFalse([e for e in ereignisse if e["t"] == "liste"][-1]["malt"])
        return " | ".join(str(e.get("text") or "") for e in ereignisse)

    @staticmethod
    def _endlos(schritte):
        def malen(*_a, on_status=None, **_k):
            for i in range(150):                          # rund 3 s, ohne Stopp bis zum Ende
                on_status(f"Bild 1/4 · Schritt {i}/150")
                schritte.append(i)
                time.sleep(0.02)
            return [Path("a.png")]
        return malen

    def test_einkleiden_haelt_mitten_im_bild(self):
        schritte = []
        texte = self._ablauf("einkleiden", {"wunsch": {"oberteil": "rotes Shirt"}}, malen=self._endlos(schritte))
        self.assertTrue(schritte)
        self.assertLess(len(schritte), 100)
        self.assertIn("Angehalten", texte)
        self.assertNotIn("Fertig", texte)
        self.assertEqual("", KB.outfits(TM.NAME)["aktiv"])                    # halb Gemaltes wird nicht angezogen
        self.assertEqual("rotes Shirt", KB.wunsch(TM.NAME)["oberteil"])       # der Wunsch bleibt

    def test_einkleiden_haelt_schon_beim_aussuchen(self):
        async def ask_once(*_a):
            await asyncio.sleep(5)
            return "red shirt"
        gemalt = []
        texte = self._ablauf("einkleiden", {"wunsch": {"oberteil": "rotes Shirt"}}, ask_once=ask_once,
                             malen=self._endlos(gemalt))
        self.assertEqual([], gemalt)
        self.assertIn("Angehalten", texte)

    def test_fehlende_motive_halten_mitten_im_bild(self):
        import main
        schritte = []
        with mock.patch.object(main.ui, "info"), mock.patch.object(main.ui, "success") as fertig:
            self._ablauf("malen", {"bereich": "gefuehle"}, motive=self._endlos(schritte))
        self.assertTrue(schritte)
        self.assertLess(len(schritte), 100)
        fertig.assert_not_called()


class EscFenster(unittest.TestCase):
    def setUp(self):
        import bildwerkstatt as BW
        import test_bildwerkstatt as TB
        self.lt = TB.Leitung()
        self.f = BW.BildWerkstatt(self.lt, "motive")
        self.addCleanup(self.f.deleteLater)
        self.f.show()
        self.b = self.f.seiten["motive"].bruecke
        self.lt.ereignis.emit({**TM._liste(), "bereich": "motive"})
        self._malt()
        TB.APP.processEvents()
        self.app = TB.APP

    def _malt(self):
        self.b.einkleiden("rotes Shirt", "", "")
        self.assertTrue(self.b.malt)
        self.lt.gesendet.clear()

    def _esc(self, ziel):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        QTest.keyClick(ziel, Qt.Key.Key_Escape)
        self.app.processEvents()
        return [a for a in self.lt.gesendet if a.get("op") == "stopp" and a.get("bereich") == "motive"]

    def test_esc_im_motive_reiter(self):
        self.assertEqual(1, len(self._esc(self.f.seiten["motive"])))

    def test_esc_im_wunschfeld(self):
        from PySide6.QtCore import QObject
        for name in ("wunsch_oberteil", "suche"):
            self.lt.gesendet.clear()
            feld = self.f.seiten["motive"].rootObject().findChild(QObject, name)
            feld.forceActiveFocus()
            self.assertEqual(1, len(self._esc(self.f.seiten["motive"])), name)

    def test_esc_aus_dem_malen_reiter(self):
        self.f.zeigen("malen")
        self.f.seiten["malen"]._anhalten()
        self.assertIn({"op": "stopp", "bereich": "motive"}, self.lt.gesendet)

    def test_ohne_malen_kein_stopp(self):
        self.b.malt = False
        self.assertEqual([], self._esc(self.f.seiten["motive"]))


class WunschBeimTippen(unittest.TestCase):
    def setUp(self):
        import test_bildwerkstatt as TB
        import motive_quick as MQ
        from PySide6.QtCore import QObject
        self.app = TB.APP
        self.seite, warnungen = MQ.bauen(mock.Mock())
        self.addCleanup(self.seite.deleteLater)
        self.assertEqual([], warnungen)
        self.b = self.seite.bruecke
        self.b.ereignis({**TM._liste(), "wunsch": {"oberteil": "red top"}})
        self.feld = self.seite.rootObject().findChild(QObject, "wunsch_oberteil")
        self.app.processEvents()

    def _tippen(self, text):
        self.feld.forceActiveFocus()
        self.feld.clear()
        self.feld.insert(0, text)
        self.app.processEvents()

    def test_hinweis_liste_und_klick_lassen_das_getippte_stehen(self):
        self._tippen("blaues Kleid")
        self.b.ereignis({"t": "hinweis", "text": "etwas"})
        self.b.umschalten(0)
        self.b.ereignis({**TM._liste(), "wunsch": {"oberteil": "red top"}})
        self.app.processEvents()
        self.assertEqual("blaues Kleid", self.feld.property("text"))

    def test_neuer_gespeicherter_wunsch_und_andere_persoenlichkeit_kommen_an(self):
        self._tippen("blaues Kleid")
        self.b.ereignis({**TM._liste(), "wunsch": {"oberteil": "green top"}})
        self.app.processEvents()
        self.assertEqual("green top", self.feld.property("text"))
        self._tippen("noch etwas")
        self.b.ereignis({**TM._liste(), "name": "Andere", "wunsch": {"oberteil": "green top"}})
        self.app.processEvents()
        self.assertEqual("green top", self.feld.property("text"))


class LeerenMeldung(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.eigen = self.d / "eigen" / "memory.json"
        import indexdb
        for p in (mock.patch.object(memory, "_FILE", self.d / "memory.json"),
                  mock.patch.object(memory, "_profil_datei", return_value=self.eigen),
                  mock.patch.object(memory, "SPERRE_WARTEN_S", 0.05),
                  mock.patch.object(memory, "_wecken", create=True),
                  mock.patch.object(indexdb, "drop_refs")):
            p.start(); self.addCleanup(p.stop)
        for datei, text in ((self.d / "memory.json", "Gemeinsame Notiz"), (self.eigen, "Eigene Notiz")):
            memory._save({"next_id": 2, "entries": [{"id": 1, "text": text, "kind": "fakt"}]}, datei)

    def _befehl(self):
        import main
        meldungen = []

        async def ja(*_a, **_k):
            return "ja"
        with mock.patch.object(main, "ask_confirm", ja), \
                mock.patch.object(main.ui, "success", lambda t: meldungen.append(("ok", t))), \
                mock.patch.object(main.ui, "warn", lambda t: meldungen.append(("warn", t))), \
                mock.patch.object(main.ui, "info", lambda t: meldungen.append(("info", t))):
            asyncio.run(main._befehl_ausfuehren(types.SimpleNamespace(), "/gedaechtnis", "leeren", "/gedaechtnis leeren"))
        return meldungen

    def test_gesperrt_ist_kein_erfolg(self):
        with mock.patch.object(memory, "_sperre_nehmen", return_value=False):
            m = self._befehl()
        self.assertNotIn("ok", [a for a, _ in m])
        self.assertIn("Nichts gelöscht", next(t for a, t in m if a == "warn"))
        self.assertEqual(2, memory.count())

    def test_teilweise_nennt_was_blieb(self):
        echt = memory._save

        def save(data, datei=None):
            if datei == self.eigen:
                raise memory.NichtGespeichert("gesperrt")
            return echt(data, datei)
        with mock.patch.object(memory, "_save", save):
            m = self._befehl()
        self.assertNotIn("ok", [a for a, _ in m])
        warnung = next(t for a, t in m if a == "warn")
        self.assertIn("1 Erinnerung(en) gelöscht, aber nicht alles", warnung)
        self.assertEqual(["Eigene Notiz"], [e["text"] for e in memory.all_entries()])

    def test_reste_gehen_beim_zweiten_versuch(self):
        import indexdb
        with mock.patch.object(indexdb, "drop_refs", side_effect=OSError("gesperrt")):
            m = self._befehl()
        self.assertIn("Einträge in der Suche", next(t for a, t in m if a == "warn"))
        self.assertEqual(0, memory.count())
        with mock.patch.object(indexdb, "drop_refs") as drop:
            m = self._befehl()
        self.assertIn("note:1", drop.call_args.args[0])
        self.assertIn("Reste", next(t for a, t in m if a == "ok"))
        self.assertIn("schon leer", self._befehl()[0][1])

    def test_alles_weg_ist_ein_erfolg(self):
        m = self._befehl()
        self.assertIn("2 Erinnerung(en) endgültig gelöscht", next(t for a, t in m if a == "ok"))
        self.assertEqual(0, memory.count())


if __name__ == "__main__":
    unittest.main()
