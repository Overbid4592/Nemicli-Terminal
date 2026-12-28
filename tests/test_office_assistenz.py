"""Assistenz-Seite, Startseite und Sitzung: Gespräch, Mitgeben, Einverständnis, Stopp, Unterbrechung."""
import asyncio
import base64
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import qt_testhilfe                                       # noqa: E402
from PySide6.QtCore import QBuffer, QIODevice, QMimeData, QUrl   # noqa: E402
from PySide6.QtGui import QColor, QImage                  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton   # noqa: E402

import office_assistenz as OA                             # noqa: E402
import office_quick as OQ                                 # noqa: E402
import tresor                                             # noqa: E402
from buero import assistenz as A                          # noqa: E402

APP = QApplication.instance() or QApplication([])
tearDownModule = qt_testhilfe.aufraeumen
NR = "20260102-101010-abcdef"
AUFGABE = {"id": NR, "titel": "Einkauf", "status": "fertig", "wer": "Nemi", "planer": True, "geaendert": "2026-01-02T10:10:10",
           "fehler": "", "anhaenge": [], "dateien": ["C:/x/Liste.xlsx"],
           "gespraech": [{"von": "du", "text": "mach", "anhaenge": []}, {"von": "schritte", "schritte": [{"text": "📊 a"}]},
                         {"von": "ki", "text": "**Da** <img src=x>", "dateien": ["C:/x/Liste.xlsx", "planer"]}]}
KURZ = {"id": NR, "titel": "Einkauf", "status": "fertig", "wer": "Nemi", "planer": True, "geaendert": "2026-01-02T10:10:10",
        "dateien": ["Liste.xlsx"], "zuletzt": ""}


def foto() -> bytes:
    bild = QImage(60, 40, QImage.Format.Format_RGB32)
    bild.fill(QColor("red"))
    p = QBuffer()
    p.open(QIODevice.OpenModeFlag.WriteOnly)
    bild.save(p, "PNG")
    return bytes(p.data())


def knoepfe(w) -> list[str]:
    return [k.text() for k in w.findChildren(QPushButton) if not k.isHidden()]


class Seite(unittest.TestCase):
    def setUp(self):
        self.s = OA.AssistenzSeite("", {"name": "Alex", "geschlecht": "m"})
        self.post = []
        self.s.wunsch.connect(self.post.append)

    def ereignis(self, art="aufgabe", **mehr):
        self.s.empfangen({"art": art, "marke": self.s.marke, **mehr})

    def test_senden_ergebnis_und_stopp(self):
        self.assertEqual((self.s.l_rolle.text(), self.s.name()), ("dein Assistent", "Assistent"))
        self.s.abschicken()
        self.assertEqual(self.post, [])
        self.s.eingabe.setPlainText("mach")
        self.s.dazu(["C:/x/a.pdf", foto(), b"zwei"])
        self.s.abschicken()
        self.assertEqual((self.post[0]["text"], self.post[0]["dateien"], len(self.post[0]["bilder"])), ("mach", ["C:/x/a.pdf"], 1))
        self.assertFalse(self.s.k_senden.isEnabled())
        self.ereignis(aufgabe={**AUFGABE, "status": "laeuft", "gespraech": AUFGABE["gespraech"][:2]}, macht="rechnet …")
        self.assertEqual((self.post[1]["aufgabe"], base64.b64decode(self.post[1]["bilder"][0])), (NR, b"zwei"))
        self.ereignis(aufgabe={**AUFGABE, "status": "laeuft", "gespraech": AUFGABE["gespraech"][:2]})
        self.assertEqual(self.s.k_senden.text(), "⏹ Stopp")
        self.s.k_senden.click()
        self.assertEqual(self.post[-1]["art"], "stopp")
        titel, auf = [], []
        self.s.oeffnen.connect(auf.append)
        self.ereignis(aufgabe=AUFGABE)
        self.assertIn("📊 Liste (Excel)", knoepfe(self.s))
        next(k for k in self.s.findChildren(QPushButton) if "Planer" in k.text()).click()
        self.assertEqual((auf, titel, self.s.name()), (["planer"], [], "Einkauf"))

    def test_nur_neues_wird_gezeichnet(self):
        self.ereignis(aufgabe=AUFGABE)
        erste = self.s.verlauf.itemAt(0).widget()
        self.ereignis(aufgabe={**AUFGABE, "gespraech": AUFGABE["gespraech"] + [{"von": "du", "text": "noch was"}]})
        self.assertIs(self.s.verlauf.itemAt(0).widget(), erste)
        self.assertEqual(self.s.verlauf.count(), 4)

    def test_einverstaendnis_fehler_und_getrennt(self):
        self.ereignis(aufgabe={**AUFGABE, "status": "angehalten"})
        self.assertIn("Weitermachen", knoepfe(self.s))
        self.s.empfangen({"art": "erlauben", "aufgabe": NR, "anbieter": "example", "name": "Example"})
        next(k for k in self.s.findChildren(QPushButton) if k.text() == "Ja, ist ok").click()
        self.assertEqual((self.post[-1]["art"], self.post[-1]["anbieter"]), ("erlauben", "example"))
        self.s.eingabe.setPlainText("wichtig")
        self.s.abschicken()
        self.s.empfangen({"art": "getrennt"})
        self.assertEqual(self.s.eingabe.toPlainText(), "wichtig")
        self.assertTrue(self.s._hinweis)
        n = self.s.verlauf.count()
        self.s.empfangen({"art": "aufgabe", "aufgabe": {**AUFGABE, "id": "andere"}, "marke": None})
        self.assertEqual(self.s.verlauf.count(), n)

    def test_einfuegen(self):
        m = QMimeData()
        m.setImageData(QImage.fromData(foto()))
        self.s.eingabe.insertFromMimeData(m)
        m = QMimeData()
        m.setUrls([QUrl.fromLocalFile("C:/x/brief.docx")])
        self.s.eingabe.insertFromMimeData(m)
        self.assertEqual([type(x) for x in self.s.material], [bytes, str])
        next(k for k in self.s.findChildren(QPushButton) if "brief" in k.text()).click()
        self.assertEqual(len(self.s.material), 1)

    def test_angaben_zum_kopieren(self):
        soll = [("IBAN", "DE89 3704"), ("Bank", "Test Bank"), ("Referenz (Zweck)", "R-1: a")]
        ohne = "Hier:\n\n**IBAN:** DE89 3704\n- **Bank**: Test Bank\n\n**Referenz (Zweck):** R-1: a\n\nEnde **fett** da."
        mit = "Hier: <kopieren>IBAN: DE89 3704\nBank: Test Bank\n\n**Referenz (Zweck):** R-1: a</kopieren>\nEnde **fett** da."
        self.assertEqual(OA.abschnitte(ohne), [("text", "Hier:"), ("angaben", soll), ("text", "Ende **fett** da.")])
        self.assertEqual(OA.abschnitte(mit), [("text", "Hier:"), ("angaben", soll), ("text", "Ende **fett** da.")])
        self.assertEqual(OA.abschnitte("<kopieren>\nHallo Amt,\n\nGruß: ich\n</kopieren>"), [("block", "Hallo Amt,\n\nGruß: ich")])
        self.assertEqual(OA.abschnitte("**Wichtig** ist das\n<kopieren>offen"), [("text", "**Wichtig** ist das\noffen")])
        self.ereignis(aufgabe={**AUFGABE, "gespraech": [{"von": "ki", "text": mit}]})
        k = [k for k in self.s.findChildren(QPushButton) if "Kopieren" in k.text()]
        self.assertEqual(len(k), 1)
        with mock.patch.object(OA.QApplication, "clipboard") as ablage:
            k[0].click()
        ablage.return_value.setText.assert_called_once_with("IBAN: DE89 3704\nBank: Test Bank\nReferenz (Zweck): R-1: a")
        self.assertEqual(k[0].text(), "✓ Kopiert")

    def test_text(self):
        self.assertEqual(OA._html("**1** <img src=x>\n- a"), "<b>1</b> &lt;img src=x&gt;<br>• a")
        self.assertIn('href="https://example.org/a"', OA._html("Siehe https://example.org/a."))
        self.assertNotIn("href", OA._html("[x](javascript:alert)"))


class Fenster(unittest.TestCase):
    def test_start_und_reiter(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(A, "standard_ordner", lambda: Path(tmp) / "A"):
            f = OQ.OfficeQuick(None)
            self.assertEqual(f.warnungen, [])
            f.leitung = SimpleNamespace(senden=(post := []).append)
            f._ereignis({"t": "stand", "name": "Alex", "geschlecht": "m", "gesichter": {}})
            self.assertEqual(post[-1], {"op": "assistenz", "art": "liste"})
            f._ereignis({"t": "assistenz", "art": "liste", "aufgaben": [KURZ]})
            self.assertEqual((f.bruecke.assistenz["titel"], f.bruecke.aufgaben[0]["unter"]), ("Assistent", "Liste.xlsx · Planer"))
            f.bruecke.aufgabeGeben()
            f.bruecke.aufgabeGeben()
            self.assertEqual([s.app for s in f._seiten()], ["assistenz"])
            self.assertTrue(f.nemi.kugel.isHidden())
            f.bruecke.aufgabeOeffnen(NR)
            f._ereignis({"t": "assistenz", "art": "aufgabe", "aufgabe": AUFGABE, "kurz": {**KURZ, "status": "laeuft"}, "macht": "sucht …"})
            self.assertEqual((len(f._seiten()), f.reiter.tabText(2)), (2, "🤝 Einkauf"))
            self.assertEqual((f.aufgaben[0]["macht"], f.bruecke.aufgaben[0]["wann"]), ("sucht …", "läuft"))
            f.aktuelle_seite().oeffnen.emit(str(Path(tmp) / "weg.xlsx"))
            self.assertIn("nicht mehr", f.aktuelle_seite()._hinweis[0])
            f.reiter.setCurrentIndex(0)
            self.assertFalse(f.nemi.kugel.isHidden())
            f.leitung = None
            f.deleteLater()

    @unittest.skipUnless(os.name == "nt" and tresor.verfuegbar(), "braucht die Windows-Kryptografie")
    def test_verlauf_wechseln_und_sichern(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(A, "standard_ordner", lambda: Path(tmp) / "A"):
            ab = A.Ablage()
            a = ab.neu("Alex")
            a.update(titel="Kuchen", status="fertig", gespraech=[{"von": "ki", "text": "Mit Zimt", "wer": "Alex", "dateien": []}])
            ab.speichern(a)
            f = OQ.OfficeQuick(None)
            f.leitung = SimpleNamespace(senden=(post := []).append)
            f._ereignis({"t": "assistenz", "art": "liste", "aufgaben": [A.kurz(a), KURZ]})
            f.assistenz_oeffnen()
            s = f.aktuelle_seite()
            self.assertEqual((s.l_verlauf.count(), s.k_sichern.isEnabled()), (2, False))
            s.gewaehlt.emit(a["id"])
            self.assertEqual((s.nr, post[-1]["art"], len(f._seiten())), (a["id"], "oeffnen", 1))
            f._ereignis({"t": "assistenz", "art": "aufgabe", "aufgabe": A.fuers_fenster(a), "kurz": A.kurz(a)})
            self.assertEqual((f.reiter.tabText(1), s.l_verlauf.currentRow()), ("🤝 Kuchen", 0))
            for art, end, kopf in (("pdf", "pdf", b"%PDF"), ("md", "md", b"# Kuchen"), ("md-verdeckt", "md", b"# Kuchen")):
                s.sichern(art, str(Path(tmp) / f"{art}.{end}"))
                self.assertTrue((Path(tmp) / f"{art}.{end}").read_bytes().startswith(kopf), art)
            self.assertIn("Gesichert", s._hinweis[0])
            s.gewaehlt.emit("")
            self.assertEqual((s.nr, s.a, len(f._seiten())), ("", {}, 1))
            f.leitung = None
            f.deleteLater()

    def test_wann(self):
        import datetime as dt
        heute = dt.date(2026, 1, 7)
        self.assertEqual([OA.wann_text(f"2026-01-{t}T09:05:00", heute) for t in ("07", "06", "03")] + [OA.wann_text("2025-12-01T09:05:00", heute)],
                         ["heute, 09:05", "gestern", "Samstag", "01.12.2025"])


@unittest.skipUnless(os.name == "nt" and tresor.verfuegbar(), "braucht die Windows-Kryptografie")
class Sitzung(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import main
        import profilordner
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.main, self.raus, self.cfg = main, asyncio.Queue(), {"model": "ollama_cloud:bild-modell"}
        self.antworten: list = []
        aussen = self

        class Modell:
            async def ask_arbeit(self, prompt, system, mehr=False):
                aussen.system = system
                x = aussen.antworten.pop(0)
                return (await x() if callable(x) else x), False

            async def ask_messages(self, system, verlauf):
                aussen.bild = verlauf[0]["content"][1]
                return json.dumps({"art": "sonstiges", "inhalt": "Ein Zettel", "abschrift": "Milch"})

        class Bruecke:
            def __init__(self, loop, handlers):
                aussen.handlers = handlers

            def senden(self, ev):
                aussen.raus.put_nowait(ev)
        import gui_bruecke
        for ziel, name, wert in ((main.config, "load", lambda *a, **k: dict(self.cfg)),
                                 (main.config, "update", lambda **k: self.cfg.update(k) or True),
                                 (main, "_modell_sieht", lambda ref: "bild" in ref),
                                 (main, "cloud_backend", mock.AsyncMock(return_value=Modell())),
                                 (A, "standard_ordner", lambda: self.d / "Assistenz"),
                                 (profilordner, "ordner", lambda *_a: self.d / "Office"),
                                 (gui_bruecke, "GuiBruecke", Bruecke)):
            p = mock.patch.object(ziel, name, wert)
            p.start()
            self.addCleanup(p.stop)
        await main.start_office(SimpleNamespace(backend=None, model=""))

    async def bis(self, **soll):
        while True:
            ev = await asyncio.wait_for(self.raus.get(), 20)
            if all(ev.get(k) == w or (k == "status" and (ev.get("aufgabe") or {}).get("status") == w) for k, w in soll.items()):
                return ev

    async def test_ganze_aufgabe(self):
        import erlebnisse
        bild = self.d / "zettel.png"
        bild.write_bytes(foto())
        self.antworten += ['Mach ich gern!\n{"tool": "schreiben", "datei": "E.txt", "text": "Milch"}', "Liegt bereit."]
        with mock.patch.object(erlebnisse, "eintragen") as gedaechtnis:
            self.handlers["assistenz"]({"art": "senden", "aufgabe": "", "marke": "m", "text": "tipp ab",
                                        "dateien": [str(bild), str(self.d), "\\\\server\\x.png", str(self.d / "fehlt.txt")]})
            ev = await self.bis(art="erlauben")
            self.assertFalse(hasattr(self, "bild"))                 # ohne Ja verlässt nichts den PC
            self.handlers["assistenz"]({"art": "erlauben", "aufgabe": ev["aufgabe"], "anbieter": ev["anbieter"]})
            a = (await self.bis(status="fertig"))["aufgabe"]
            gedaechtnis.assert_not_called()
        self.assertTrue(self.bild["image_url"]["url"].startswith("data:image/jpeg;base64,"))
        self.assertIn("fehlt.txt", a["gespraech"][0]["hinweis"])
        self.assertEqual([g["von"] for g in a["gespraech"]], ["du", "schritte", "ki", "schritte", "ki"])
        self.assertEqual((self.d / "Office" / "E.txt").read_text(encoding="utf-8"), "Milch")
        self.assertIsNone(self.main.ASSISTENZ.ab.fach._sperre)
        self.handlers["assistenz"]({"art": "liste"})
        self.assertEqual(len((await self.bis(art="liste"))["aufgaben"]), 1)
        self.handlers["assistenz"]({"art": "loeschen", "aufgabe": a["id"]})
        self.assertEqual((await self.bis(art="liste"))["aufgaben"], [])

    async def test_stopp_weiter_und_fehler(self):
        async def ewig():
            await asyncio.sleep(60)
        self.antworten += [ewig, "Fertig."]
        self.handlers["assistenz"]({"art": "senden", "aufgabe": "", "marke": "m", "text": "los"})
        nr = (await self.bis(macht="denkt nach …"))["aufgabe"]["id"]
        self.handlers["assistenz"]({"art": "stopp", "aufgabe": nr})
        await self.bis(status="angehalten")
        self.handlers["assistenz"]({"art": "weiter", "aufgabe": nr})
        await self.bis(status="fertig")

        async def kaputt():
            raise RuntimeError("Netz weg")
        self.antworten.append(kaputt)
        self.handlers["assistenz"]({"art": "senden", "aufgabe": nr, "text": "nochmal"})
        self.assertIn("Netz weg", (await self.bis(status="fehler"))["aufgabe"]["fehler"])

    async def test_unterbrochene_aufgabe(self):
        ab = A.Ablage(self.d / "Assistenz")
        ab.speichern(ab.neu("Nemi"))
        self.handlers["assistenz"]({"art": "liste"})
        self.assertEqual((await self.bis(art="liste"))["aufgaben"][0]["status"], "angehalten")


if __name__ == "__main__":
    unittest.main()
