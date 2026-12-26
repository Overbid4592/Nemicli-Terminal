"""Mehrere Prozesse zugleich: Statistik, zurückgestellte Updates, Start der Wache, Bilder beim Chat-Speichern."""
import ast
import asyncio
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("tests", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import atomar          # noqa: E402
import chatstore       # noqa: E402
import fehlertext     # noqa: E402
import main_quelle     # noqa: E402
import stats           # noqa: E402
import venvpflege as V  # noqa: E402

_ZAEHLER = """
import sys
from pathlib import Path
sys.path[:0] = [sys.argv[1] + "/core", sys.argv[1] + "/tools"]
import stats
stats._FILE = Path(sys.argv[2])
stats._SAVE_EVERY = 0.0
for _ in range(25):
    stats.record_command("/x")
    stats.record_turn("m", "P", "auto", 10, 2, 0.001)
stats.end_session()
"""


class _Tmp(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)


class Statistik(_Tmp):
    def setUp(self):
        super().setUp()
        self.datei = self.d / "stats.json"
        for name, wert in (("_FILE", self.datei), ("_data", None), ("_basis", {}), ("_dirty", False)):
            p = mock.patch.object(stats, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def lesen(self) -> dict:
        return json.loads(self.datei.read_text(encoding="utf-8"))

    def fremd(self, **werte) -> None:
        self.datei.write_text(json.dumps({**self.lesen(), **werte}), encoding="utf-8")

    def test_drei_prozesse_verlieren_nichts(self):
        laeufe = [subprocess.Popen([sys.executable, "-c", _ZAEHLER, str(ROOT), str(self.datei)]) for _ in range(3)]
        self.assertEqual([0, 0, 0], [p.wait(120) for p in laeufe])
        d = self.lesen()
        self.assertEqual((75, 75, 750), (d["commands"]["/x"], d["messages"], d["tokens_in"]))
        self.assertEqual((75, 75), (sum(d["hours"]), d["models"]["m"]["turns"]))
        self.assertAlmostEqual(0.075, d["cost"])

    def test_beim_laden_gesperrt_zaehlt_trotzdem(self):
        self.datei.write_text(json.dumps({"messages": 40, "commands": {"/a": 3}}), encoding="utf-8")
        with mock.patch.object(atomar, "json_lesen", side_effect=PermissionError("gesperrt")):
            stats.record_command("/a")
            stats.flush()
        self.assertEqual({"/a": 3}, self.lesen()["commands"])           # nichts überschrieben
        stats.flush()
        self.assertEqual(({"/a": 4}, 40), (self.lesen()["commands"], self.lesen()["messages"]))

    def test_fremder_stand_bleibt(self):
        stats.record_command("/a")
        stats.flush()
        self.fremd(messages=40, commands={"/a": 1, "/b": 7})
        stats.record_command("/a")
        stats.flush()
        d = self.lesen()
        self.assertEqual((40, {"/a": 2, "/b": 7}), (d["messages"], d["commands"]))
        self.assertEqual(40, stats.report()["messages"])

    def test_belegt_wird_nachgeholt(self):
        stats.record_command("/a")
        stats.flush()
        with atomar.dateisperre(self.datei.with_name("stats.json.lock"), 1) as frei:
            self.assertTrue(frei)
            stats.record_command("/a")
            stats.flush(0.05)
            self.assertEqual(1, self.lesen()["commands"]["/a"])
        stats.flush()
        self.assertEqual(2, self.lesen()["commands"]["/a"])

    def test_reset_schreibt_die_datei(self):
        stats.record_command("/a")
        stats.flush()
        stats.reset()
        self.assertEqual(({}, 0), (self.lesen()["commands"], self.lesen()["commands_total"]))


class Updates(_Tmp):
    def setUp(self):
        super().setUp()
        self.aussteh = self.d / "ausstehend.txt"
        self.aussteh.write_text("paket==1\n", encoding="utf-8")
        self.aufrufe = []

        def ausfuehren(cmd, timeout):
            self.aufrufe.append(cmd)
            time.sleep(0.3)
            return NS(returncode=0)
        for ziel, name, wert in ((V, "AUSSTEHEND", self.aussteh), (V, "TORCH_AUSSTEHEND", self.d / "t.json"),
                                 (V, "_ausfuehren", ausfuehren), (V.uvsetup, "RUNTIME", self.d),
                                 (V.uvsetup, "venv_python", lambda: self.d / "python.exe")):
            p = mock.patch.object(ziel, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def test_nur_sitzung_fenster_und_wache(self):
        for ja in ([], ["--fenster"], ["--debug"], ["--warte-pid", "12"], ["--wache"], ["--sag", "Hallo"]):
            self.assertTrue(V.spielt_ein(["main.py", *ja]), ja)
        for nein in ("--gui", "--office", "--bibliothekar", "--malkind", "--auftrag", "--version", "--schnellscan"):
            self.assertFalse(V.spielt_ein(["main.py", nein]), nein)

    def test_zwei_zugleich_installieren_einmal(self):
        faeden = [threading.Thread(target=V.ausstehende_einspielen, args=(lambda s: None,)) for _ in range(2)]
        for f in faeden:
            f.start()
        for f in faeden:
            f.join(20)
        self.assertEqual(1, len(self.aufrufe))
        self.assertFalse(self.aussteh.exists())

    def test_wartet_nicht_ewig(self):
        meldungen = []
        with V.uvsetup.install_sperre(), mock.patch.object(V, "EINSPIELEN_WARTEN_S", 0):
            V.ausstehende_einspielen(meldungen.append)
        self.assertEqual([], self.aufrufe)
        self.assertTrue(self.aussteh.exists())
        self.assertIn("nächsten Start", meldungen[-1])


class WacheStart(unittest.TestCase):
    def laden(self, sicherstellen):
        knoten = [n for n in ast.parse(main_quelle.text()).body
                  if isinstance(n, ast.AsyncFunctionDef) and n.name == "_wache_beim_start"]
        self.karte, self.takt, self.ui = [], [], mock.Mock()
        p = mock.patch("startseite.wache_text", lambda an, lage: (an, lage))
        p.start()
        self.addCleanup(p.stop)
        ns = {"asyncio": asyncio, "fehlertext": fehlertext, "ui": self.ui, "_wache_sicherstellen": sicherstellen,
              "wache_karte_setzen": self.karte.append, "wache_karte_beobachten": lambda: self.takt.append(1)}
        exec(compile(ast.Module(body=knoten, type_ignores=[]), "main_start.py", "exec"), ns)
        return ns["_wache_beim_start"]

    def test_haelt_die_oberflaeche_nicht_auf(self):
        def langsam():
            time.sleep(0.4)
            return ["neu gestartet"], {"pid": 1, "still_s": 0}, {"offen": 2}, True

        async def lauf():
            aufgabe = asyncio.create_task(self.laden(langsam)(True))
            beginn = time.monotonic()
            await asyncio.sleep(0.05)
            self.assertLess(time.monotonic() - beginn, 0.3)
            self.assertFalse(aufgabe.done())
            await aufgabe
        asyncio.run(lauf())
        self.assertEqual(([(True, {"offen": 2})], [1]), (self.karte, self.takt))
        self.ui.info.assert_called_once_with("neu gestartet")

    def test_ausgeschaltet_und_fehler(self):
        asyncio.run(self.laden(lambda: ([], None, {}, False))(True))
        self.assertEqual(([(False, {})], []), (self.karte, self.takt))
        with mock.patch("debugbericht.fehler") as fehler:
            asyncio.run(self.laden(mock.Mock(side_effect=OSError("gesperrt")))(True))
        fehler.assert_called_once()
        self.ui.warn.assert_called_once()


class ChatBilder(_Tmp):
    def setUp(self):
        super().setUp()
        for p in (mock.patch.object(chatstore, "CHATS_DIR", self.d), mock.patch.dict(chatstore._EIGEN, clear=True)):
            p.start()
            self.addCleanup(p.stop)

    @staticmethod
    def bild(z: str) -> dict:
        return {"role": "user", "content": [{"type": "image_url", "image_url": {
            "url": "data:image/png;base64," + z * 400}}]}

    def test_neue_und_alte_bilder_bleiben(self):
        verlauf = [self.bild("A"), {"role": "assistant", "content": "ok"}]
        chatstore.save(1, verlauf, ["a"], "m")
        verlauf += [self.bild("B"), self.bild("A")]
        chatstore.save(1, verlauf, ["a", "b"], "m")
        self.assertEqual(verlauf, chatstore.load(1)["messages"])

    def test_abgezweigter_chat_hat_seine_bilder(self):
        basis = [self.bild("A")]
        chatstore.save(1, basis, ["a"], "m")
        eigen = dict(chatstore._EIGEN)
        chatstore.save(1, basis + [self.bild("C")], ["a", "c"], "m")          # anderes Fenster
        chatstore._EIGEN.clear()
        chatstore._EIGEN.update(eigen)
        meiner = basis + [self.bild("D")]
        nr = chatstore.save(1, meiner, ["a", "d"], "m")
        self.assertNotEqual(1, nr)
        self.assertEqual(meiner, chatstore.load(nr)["messages"])
        self.assertEqual(basis + [self.bild("C")], chatstore.load(1)["messages"])


if __name__ == "__main__":
    unittest.main()
