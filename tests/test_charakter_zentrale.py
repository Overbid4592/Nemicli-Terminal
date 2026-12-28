"""Charakter-Fenster als Zentrale: /charakter ist der eine Befehl, frühere Namen führen dorthin – Befehls-
Register, Übersicht der Sitzung (Liste, Knöpfe als Befehle, Kopie, Löschen) und die Übersicht im Fenster."""
import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)
sys.path.insert(0, str(Path(__file__).resolve().parent))

import charakter  # noqa: E402
import charaktergalerie as CG  # noqa: E402
import commands as C  # noqa: E402
import paths  # noqa: E402
import profilordner  # noqa: E402
import qt_testhilfe  # noqa: E402

tearDownModule = qt_testhilfe.aufraeumen

try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import charakter_fenster as F
    from PySide6.QtCore import QObject, Qt, Signal
    from PySide6.QtWidgets import QApplication
except ImportError:                                   # PySide6 fehlt
    F = None

KERN = "an adult woman with long red hair and green eyes"


class Register(unittest.TestCase):
    def test_ein_befehl_im_menue(self):
        sichtbar = {n for _, _, namen in C.THEMEN for n in namen}
        self.assertIn("/charakter", sichtbar)
        for alt in C.CHARAKTER_NAMEN:                              # nur noch andere Namen, keine eigenen Befehle
            self.assertNotIn(alt, C.COMMANDS, alt)
            self.assertIn(alt, C._BEKANNT, alt)
            self.assertEqual("/charakter", C.grundname(alt), alt)
        self.assertNotIn("/kern", sichtbar)
        self.assertIn("/kern", C.VERSTECKT)
        self.assertIn("/charakter", C.OFT)
        self.assertNotIn("/charakter", C.UNTERMENUES)             # ohne Zusatz gleich das Fenster
        self.assertIn("/kern", C.MENUE_GESPERRT)                  # der Kern bleibt beim Nutzer
        self.assertIn("Kern", C.hilfe_fuer_ki("/charakter"))

    def test_knoepfe_sind_bekannte_befehle(self):
        bekannt = {"/kern": {"aendern", "sperren", "entsperren", "zurueck"}, "/charakter": {"kopf", "oeffnen", "bearbeiten"},
                   "/eigenes": {"oeffnen"}}
        for was, zeile in CG.ZENTRALE_BEFEHLE.items():
            befehl, zusatz = zeile.split(" ", 1)
            self.assertIn(zusatz, bekannt.get(befehl, set()), was)

    def test_verteiler(self):
        quelle = (ROOT / "Hauptprogramm" / "main_befehle.py").read_text(encoding="utf-8")
        self.assertIn('elif cmd == "/charakter" and not arg.strip():\n        await charakter_zentrale(ctx)', quelle)
        self.assertIn('if cmd in _C.CHARAKTER_NAMEN:\n            cmd = "/charakter"', quelle)
        oberflaeche = (ROOT / "ui" / "startseite.py").read_text(encoding="utf-8")
        self.assertIn('("🎭", "Charaktere", "/charakter")', oberflaeche)


class _Bruecke:
    def __init__(self, loop, handlers, **_):
        self.handlers, self.ereignisse = handlers, []

    def senden(self, ev):
        self.ereignisse.append(ev)

    def verbunden(self):
        return True


class _Person(NS):
    @property
    def eingebaut(self):
        return self.path is None


class Sitzung(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import gui_bruecke

        import main
        self.main = main
        self.echt = main.handle_line
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.personen = {"nemi": _Person(key="nemi", name="Nemi", kurz="", path=None),
                         "persona": _Person(key="persona", name="PersonA", kurz="frech", path=Path(tmp.name) / "a.md"),
                         "personb": _Person(key="personb", name="PersonB", kurz="ruhig", path=Path(tmp.name) / "b.md")}
        self.aktiv = ["persona"]
        self.zeilen: list[str] = []
        self.geloescht, self.kopien = [], []

        async def handle_line(ctx, zeile):
            self.zeilen.append(zeile)

        def loeschen(p):
            self.geloescht.append(p.key)
            if p.path is None:
                raise ValueError("Die eingebaute Persönlichkeit kann nicht gelöscht werden.")
            return None

        for p in (mock.patch.object(paths, "DATEN", Path(tmp.name)),
                  mock.patch.object(profilordner, "aktiv", lambda: "PersonA"),
                  mock.patch.object(gui_bruecke, "GuiBruecke", _Bruecke),
                  mock.patch.object(main, "handle_line", handle_line),
                  mock.patch.object(main, "TURN_LOCK", asyncio.Lock()),
                  mock.patch.object(main, "_neuer_chat_nach_wechsel", lambda ctx=None: None),
                  mock.patch.object(main.PS, "list_all", lambda: dict(self.personen)),
                  mock.patch.object(main.PS, "active", lambda: self.personen[self.aktiv[0]]),
                  mock.patch.object(main.PS, "delete", loeschen),
                  mock.patch.object(main.PS, "duplicate",
                                    lambda p, n: self.kopien.append((p.key, n)) or Path(tmp.name) / "kopie.md")):
            p.start()
            self.addCleanup(p.stop)
        charakter.kern_setzen(KERN, "PersonA")
        self.bruecke = await main.start_charaktere(NS(backend=None))

    async def letztes(self, art, anzahl=1):
        for _ in range(200):
            treffer = [e for e in self.bruecke.ereignisse if e["t"] == art]
            if len(treffer) >= anzahl:
                return treffer[-1]
            await asyncio.sleep(0.01)
        self.fail(f"kein {art}: {self.bruecke.ereignisse}")

    async def test_liste_mit_kern_des_aktiven(self):
        self.bruecke.handlers["liste"]({})
        ev = await self.letztes("liste")
        self.assertEqual(["nemi", "persona", "personb"], [e["key"] for e in ev["liste"]])
        self.assertEqual([False, True, False], [e["aktiv"] for e in ev["liste"]])
        self.assertTrue(ev["liste"][0]["eingebaut"])
        a = ev["aktiv"]
        self.assertEqual(("PersonA", KERN, False, 0, []), (a["name"], a["kern"], a["gesperrt"], a["vorher"],
                                                          a["kleidung"]))

    async def test_im_chat_oeffnet_den_leeren_chat(self):
        self.bruecke.handlers["chatten"]({})                       # kein Modell: Hinweis statt Chat
        await self.letztes("fehler")
        self.assertEqual([], self.zeilen)
        self.bruecke = await self.main.start_charaktere(NS(backend=NS(ask_once=None)))
        self.bruecke.handlers["chatten"]({"text": "untergeschoben"})
        await self.letztes("liste")
        self.assertEqual(["/charakter chat"], self.zeilen)
        async with self.main.TURN_LOCK:                            # die KI arbeitet: nichts umstellen
            self.bruecke.handlers["chatten"]({})
            await self.letztes("fehler")
        self.assertEqual(["/charakter chat"], self.zeilen)

    async def test_knoepfe_laufen_als_befehle(self):
        for was, zeile in (("kern_sperren", "/kern sperren"), ("kopf", "/charakter kopf"),
                           ("datei", "/charakter oeffnen"), ("bearbeiten", "/charakter bearbeiten")):
            self.bruecke.handlers["aktion"]({"was": was})
            await self.letztes("liste", len(self.zeilen) + 1)
            self.assertEqual(zeile, self.zeilen[-1])
        self.bruecke.handlers["aktion"]({"was": "aktivieren", "key": "personb"})
        await self.letztes("liste", 5)
        self.assertEqual("/charakter personb", self.zeilen[-1])

    async def test_jeder_charakter_zeigt_sein_profilbild(self):
        for name in ("PersonA", "PersonB"):                        # aktiv und nicht aktiv
            ordner = profilordner.ordner("Bilder", name)
            (ordner / "bild.png").write_bytes(b"PNG")
            (ordner.parent / "profilbild.json").write_text(json.dumps({"pfad": str(ordner / "bild.png")}), "utf-8")
        ordner = profilordner.ordner("Bilder", "PersonB")
        (ordner / "portraet_20260101_100000.png").write_bytes(b"PNG")     # das gewählte Profilbild geht vor
        self.bruecke.handlers["liste"]({})
        bilder = {e["name"]: e["bild"] for e in (await self.letztes("liste"))["liste"]}
        self.assertEqual(str(profilordner.ordner("Bilder", "PersonA") / "bild.png"), bilder["PersonA"])
        self.assertEqual(str(ordner / "bild.png"), bilder["PersonB"])
        self.assertEqual("", bilder["Nemi"])

    async def test_alte_namen_und_zusaetze(self):
        ctx, main = NS(backend=None), self.main
        with mock.patch.object(main, "charakter_zentrale", mock.AsyncMock()) as fenster, \
                mock.patch.object(main, "charakter_menu", mock.AsyncMock()) as menue:
            for alt in C.CHARAKTER_NAMEN:
                await self.echt(ctx, alt)
            self.assertEqual(len(C.CHARAKTER_NAMEN), fenster.await_count)
            for zeile in ("/persona personb", "/charakter personb", "/charakter neu"):
                await self.echt(ctx, zeile)
            self.assertEqual(["personb", "personb", "neu"], [a.args[0] for a in menue.await_args_list])

    async def test_unbekanntes_laeuft_nicht(self):
        for a in ({"was": "befehl", "zeile": "/restart"}, {"was": "aktivieren", "key": "fremd"}):
            self.bruecke.handlers["aktion"](a)
            await self.letztes("fehler")
        self.assertEqual([], self.zeilen)

    async def test_kopie_und_loeschen(self):
        self.bruecke.handlers["kopie"]({"key": "persona", "name": "  Neue   Figur "})
        await self.letztes("liste")
        self.assertEqual([("persona", "Neue Figur")], self.kopien)
        self.bruecke.handlers["loeschen"]({"key": "nemi"})
        self.assertIn("eingebaute", (await self.letztes("fehler"))["text"])
        self.bruecke.handlers["loeschen"]({"key": "personb"})
        await self.letztes("liste", 2)
        self.assertEqual(["nemi", "personb"], self.geloescht)


if F is not None:
    class _Leitung(QObject):
        ereignis = Signal(object)
        getrennt = Signal()

        def __init__(self):
            super().__init__()
            self.gesendet = []

        def senden(self, a):
            self.gesendet.append(a)


LISTE = {"t": "liste", "liste": [
    {"key": "nemi", "name": "Nemi", "kurz": "", "aktiv": False, "eingebaut": True, "bild": ""},
    {"key": "persona", "name": "PersonA", "kurz": "frech", "aktiv": True, "eingebaut": False, "bild": ""},
    {"key": "personb", "name": "PersonB", "kurz": "ruhig", "aktiv": False, "eingebaut": False, "bild": ""}],
    "aktiv": {"key": "persona", "name": "PersonA", "eingebaut": False, "kern": KERN, "sprechweise": "frech",
              "gesperrt": True, "vorher": 0, "kleidung": ["dress"], "datei": True}}


@unittest.skipIf(F is None, "PySide6 fehlt")
class Fenster(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["test"])

    def setUp(self):
        self.lt = _Leitung()
        self.f = F.CharakterFenster(self.lt)
        self.lt.ereignis.emit(LISTE)

    def karten(self):
        return [self.f.figuren_raster.itemAt(i).widget() for i in range(self.f.figuren_raster.count())]

    def klick(self, w):
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QMouseEvent
        for art in (QMouseEvent.Type.MouseButtonPress, QMouseEvent.Type.MouseButtonRelease):
            w.event(QMouseEvent(art, QPointF(5, 5), QPointF(5, 5), Qt.MouseButton.LeftButton,
                                Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))

    def test_erst_die_uebersicht(self):
        self.assertIs(self.f.seite_zentrale, self.f.stapel.currentWidget())
        self.assertEqual([{"op": "start"}, {"op": "liste"}], self.lt.gesendet[:2])
        self.assertEqual(4, len(self.karten()))                                 # drei Charaktere + ➕ Neu
        self.assertEqual("karte_aktiv", self.karten()[1].objectName())
        self.assertIn("PersonA", self.f.kopf.text())
        self.assertIn(KERN, self.f.kern_text.text())
        self.assertIn("dress", self.f.kern_info.text())
        self.assertEqual("Entsperren", self.f.z_knoepfe["sperre"].text())
        self.assertFalse(self.f.z_knoepfe["kern_zurueck"].isEnabled())

    def test_klick_macht_aktiv_und_neu_fuehrt_zur_galerie(self):
        self.klick(self.karten()[1])                                            # der aktive: nichts
        self.assertEqual(2, len(self.lt.gesendet))
        self.klick(self.karten()[2])
        self.assertEqual({"op": "aktion", "was": "aktivieren", "key": "personb"}, self.lt.gesendet[-1])
        self.klick(self.karten()[3])
        self.assertIs(self.f.seite_start, self.f.stapel.currentWidget())

    def test_knoepfe(self):
        self.f.z_knoepfe["sperre"].click()
        self.assertEqual({"op": "aktion", "was": "kern_entsperren"}, self.lt.gesendet[-1])
        self.f.z_knoepfe["kern_aendern"].click()
        self.assertEqual({"op": "aktion", "was": "kern_aendern"}, self.lt.gesendet[-1])
        self.f.z_knoepfe["aussehen"].click()
        self.assertEqual({"op": "laden", "name": "PersonA"}, self.lt.gesendet[-1])
        import kern_fenster
        with mock.patch.object(kern_fenster, "ja_nein", lambda *a: True):
            self.f.z_knoepfe["loeschen"].click()
        self.assertEqual({"op": "loeschen", "key": "persona"}, self.lt.gesendet[-1])
        with mock.patch.object(F.QInputDialog, "getText", lambda *a: ("Kopie A", True)):
            self.f.z_knoepfe["kopie"].click()
        self.assertEqual({"op": "kopie", "key": "persona", "name": "Kopie A"}, self.lt.gesendet[-1])

    def test_eingebaute_ist_schreibgeschuetzt(self):
        self.lt.ereignis.emit({**LISTE, "aktiv": {"key": "nemi", "name": "Nemi", "eingebaut": True, "kern": "",
                                                  "gesperrt": False, "vorher": 0, "kleidung": [], "datei": False}})
        for was in ("bearbeiten", "loeschen", "datei", "aussehen", "sperre"):
            self.assertFalse(self.f.z_knoepfe[was].isEnabled(), was)
        self.assertTrue(self.f.z_knoepfe["kopie"].isEnabled())
        self.assertIn("schreibgeschützt", self.f.z_knoepfe["loeschen"].toolTip())
        self.lt.ereignis.emit(LISTE)                                            # zurück zu einer eigenen
        self.assertTrue(self.f.z_knoepfe["loeschen"].isEnabled())
        self.assertIn("Rückfrage", self.f.z_knoepfe["loeschen"].toolTip())

    def test_langer_kern_gekuerzt_mit_tooltip(self):
        lang = KERN + ", " + "freckles, " * 200
        self.lt.ereignis.emit({**LISTE, "aktiv": {**LISTE["aktiv"], "kern": lang}})
        self.assertTrue(self.f.kern_text.text().endswith("…"))
        self.assertLess(len(self.f.kern_text.text()), len(lang))
        self.assertEqual(lang, self.f.kern_text.toolTip())
        self.lt.ereignis.emit(LISTE)
        self.assertEqual(KERN, self.f.kern_text.text())
        self.assertEqual("", self.f.kern_text.toolTip())

    def test_fehlendes_bild_wird_nicht_gemalt(self):
        self.lt.ereignis.emit({**LISTE, "liste": [{**LISTE["liste"][1], "bild": "C:/gibt/es/nicht.png"}]})
        flaeche = self.karten()[0].findChildren(F.QLabel)[0]
        self.assertNotIn("gemalt", flaeche.text())


if __name__ == "__main__":
    unittest.main()
