"""NemiCLI-Fenster mit Seitenleiste, Kopf, Gruß und Seiten in Qt Quick: QML ohne Warnungen, Seitenwechsel und
Leiste, Chat | Work, Einlese-Speicher, Galerie/Personas/Skills/Einstellungen (nur gezeigte Kennungen aus QML),
Chat bleibt aus gui_fenster, Markdown-Gestaltung ohne Textänderung, Rückfall."""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import qt_testhilfe                                       # noqa: E402
from PySide6.QtCore import QObject, Signal                # noqa: E402
from PySide6.QtGui import QTextFormat, QTextTable         # noqa: E402
from PySide6.QtWidgets import QApplication                # noqa: E402

import gui_fenster as GF                                  # noqa: E402
import gui_quick as GQ                                    # noqa: E402

APP = QApplication.instance() or QApplication([])
tearDownModule = qt_testhilfe.aufraeumen

PERSONAS = [{"key": "a", "name": "Alpha", "kurz": "ruhig", "aktiv": True},
            {"key": "b", "name": "beta", "kurz": "", "aktiv": False}]
SKILLS = [{"kennung": "zf", "name": "Zusammenfassen", "beschreibung": "kurz", "wann": "lange Texte", "fuer_alle": True}]
EINST = [{"bereich": "einfach", "befehl": "/voice", "titel": "Stimme", "erklaerung": "",
          "optionen": [{"wert": "an", "text": "An", "aktiv": False}, {"wert": "aus", "text": "Aus", "aktiv": True}]},
         {"bereich": "profi", "befehl": "/uebung", "titel": "Übung", "erklaerung": "",
          "optionen": [{"wert": "an", "text": "An", "aktiv": True}]}]


class Leitung(QObject):
    ereignis = Signal(object)
    getrennt = Signal()

    def __init__(self):
        super().__init__()
        self.gesendet: list[dict] = []

    def senden(self, auftrag):
        self.gesendet.append(auftrag)


class Grundlage(unittest.TestCase):
    def setUp(self):
        self.lt = Leitung()
        self.f = GQ.GuiQuick(self.lt)
        self.b = self.f.bruecke
        self.addCleanup(self.f.deleteLater)
        self.f.ereignis({"t": "state", "persona": {"name": "Alpha"}, "model": "test-modell", "modus": "lokal",
                         "personas": PERSONAS, "skills": SKILLS, "skills_selbst": False})


class Aufbau(Grundlage):
    def test_qml_ohne_warnungen(self):
        self.assertEqual([], self.f.warnungen)
        self.assertIsInstance(self.f.chat, GQ.ChatQuick)
        for teil in (self.f.leiste, self.f.kopf, self.f.seiten, self.f.chat.gruss, self.f.chat.vorschlaege):
            self.assertIsNotNone(teil.ansicht.rootObject())

    def test_zustand_in_leiste_und_kopf(self):
        self.assertEqual("Alpha", self.b.leiste["name"])
        self.assertEqual("A", self.b.leiste["buchstabe"])
        self.assertEqual("test-modell", self.b.leiste["modell"])
        self.assertEqual("test-modell  ·  lokal", self.b.kopf["status"])
        self.assertIn("Alpha hört zu", self.b.gruss["gruss"])
        self.assertEqual(3, len(self.b.gruss["vorschlaege"]))

    def test_seiten_wechseln_und_nur_bekannte(self):
        self.b.waehlen("galerie")
        self.assertEqual("galerie", self.b.seite)
        self.assertIs(self.f.stapel.currentWidget(), self.f.seiten)
        self.assertEqual({"op": "galerie"}, self.lt.gesendet[-1])
        self.b.waehlen("chat")
        self.assertIs(self.f.stapel.currentWidget(), self.f.chat)
        vorher = len(self.lt.gesendet)
        self.b.waehlen("geheim")
        self.b.oeffnen("cmd")
        self.assertEqual(vorher, len(self.lt.gesendet))
        self.b.oeffnen("musik")
        self.assertEqual({"op": "oeffnen", "was": "musik"}, self.lt.gesendet[-1])
        self.b.neuerChat()
        self.assertEqual({"op": "neu"}, self.lt.gesendet[-1])

    def test_leiste_einklappen(self):
        self.f.show()
        self.b.leisteOffen(False)
        self.assertFalse(self.f.leiste.isVisible())
        self.assertFalse(self.b.leiste["offen"])
        self.b.leisteOffen(True)
        self.assertTrue(self.f.leiste.isVisible())

    def test_modus_und_vorschlag(self):
        self.b.modus("work")
        self.assertEqual("work", self.f.modus_wert)
        self.assertEqual("work", self.b.kopf["modus"])
        self.assertEqual("Woran sollen wir arbeiten?", self.b.gruss["gruss"])
        self.assertFalse(self.f.chat.eingabe.extra_w.isHidden())
        self.b.modus("root")
        self.assertEqual("work", self.f.modus_wert)
        self.b.vorschlag(1)
        self.assertEqual(GF.VORSCHLAEGE["work"][1][1], self.f.chat.eingabe.feld.toPlainText())
        self.b.vorschlag(9)

    def test_speicher_balken(self):
        self.f.ereignis({"t": "speicher", "token": 60_000})
        sp = self.b.kopf["speicher"]
        self.assertTrue(sp["an"])
        self.assertAlmostEqual(0.6, sp["anteil"])
        self.assertIn("100k", sp["text"])
        self.f.ereignis({"t": "speicher", "token": None})
        self.assertFalse(self.b.kopf["speicher"]["an"])

    def test_getrennt_im_kopf(self):
        with mock.patch.object(GQ.GF.QTimer, "singleShot"):
            self.f.getrennt()
        self.assertTrue(self.b.kopf["status"].startswith("●"))


class Seiten(Grundlage):
    def test_galerie_nur_lokale_bilder_und_klick(self):
        self.f.seite("galerie")
        self.f.ereignis({"t": "galerie", "bilder": ["C:\\Bilder\\a.png", "\\\\server\\freigabe\\b.png", 7]})
        bilder = self.b.galerie["bilder"]
        self.assertEqual(["C:\\Bilder\\a.png"], [b["pfad"] for b in bilder])
        self.assertTrue(bilder[0]["url"].startswith("file:///"))
        with mock.patch.object(self.f, "bild_gross") as gross:
            self.b.bild("C:\\Bilder\\a.png")
            self.b.bild("C:\\Windows\\x.png")
        gross.assert_called_once_with("C:\\Bilder\\a.png")

    def test_personas_und_skills(self):
        self.f.seite("personas")
        self.assertEqual(["a", "b"], [p["key"] for p in self.b.personas])
        self.assertEqual("B", self.b.personas[1]["buchstabe"])
        self.b.persona("b")
        self.assertEqual({"op": "persona", "key": "b"}, self.lt.gesendet[-1])
        self.b.persona("x")
        self.assertEqual("b", self.lt.gesendet[-1]["key"])
        self.f.seite("skills")
        self.assertIn("Prüffenster", self.b.skills["status"])
        self.b.skill("zf")
        self.assertEqual({"op": "skill", "kennung": "zf"}, self.lt.gesendet[-1])
        self.b.skill("fremd")
        self.assertEqual("zf", self.lt.gesendet[-1]["kennung"])
        self.b.skillNeu()
        self.assertEqual("chat", self.f.seite_name)
        self.assertTrue(self.f.chat.eingabe.feld.toPlainText().startswith("Lass uns einen Skill machen"))

    def test_neue_personas_auf_offener_seite(self):
        self.f.seite("personas")
        self.f.ereignis({"t": "state", "personas": PERSONAS[:1]})
        self.assertEqual(1, len(self.b.personas))

    def test_einstellungen_profis_und_nur_angebotene(self):
        self.f.seite("einstellungen")
        self.assertEqual({"op": "einstellungen"}, self.lt.gesendet[-1])
        self.f.ereignis({"t": "einstellungen", "eintraege": EINST, "gemeldet": "✓ /voice aus"})
        e = self.b.einstellungen
        self.assertEqual(["/voice"], [k["befehl"] for k in e["einfach"]])
        self.assertEqual(["/uebung"], [k["befehl"] for k in e["profi"]])
        self.assertFalse(e["profi_offen"])
        self.assertEqual("✓ /voice aus", e["status"])
        self.assertTrue(e["einfach"][0]["optionen"][1]["aktiv"])
        self.b.einstellung("/voice", "an")
        self.assertEqual({"op": "einstellung", "befehl": "/voice", "wert": "an"}, self.lt.gesendet[-1])
        self.assertTrue(self.b.einstellungen["status"].startswith("⏳"))
        vorher = len(self.lt.gesendet)
        self.b.einstellung("/voice", "laut")
        self.b.einstellung("/format", "an")
        self.assertEqual(vorher, len(self.lt.gesendet))
        self.b.profiUmschalten()
        self.assertTrue(self.b.einstellungen["profi_offen"])


class Chat(Grundlage):
    def test_chat_bleibt_aus_gui_fenster(self):
        self.f.ereignis({"t": "nutzer", "text": "Hallo"})
        self.f.ereignis({"t": "answer", "delta": "Hi"})
        self.f.ereignis({"t": "answer_end", "clean": "Hi **du**"})
        self.assertIsInstance(self.f.chat.aktuell, GF.KiBlock)
        self.assertTrue(self.f.chat.gruss.isHidden())
        self.assertTrue(self.f.chat.vorschlaege.isHidden())

    def test_markdown_gestaltet_ohne_textaenderung(self):
        m = GF.Markdown()
        quelle = "Satz mit `code`.\n\n```\nzeile 1\nzeile 2\n```\n\n> Zitat\n\n| A | B |\n|---|---|\n| 1 | 2 |\n"
        m.setzen(quelle)
        doc = m.document()
        roh = GF.QTextDocument()
        roh.setMarkdown(quelle)
        self.assertEqual(roh.toPlainText(), doc.toPlainText())
        blk = doc.begin()
        code = []
        while blk.isValid():
            if blk.blockFormat().hasProperty(QTextFormat.Property.BlockCodeFence):
                code.append(blk.blockFormat().background().color().name())
            blk = blk.next()
        self.assertEqual([GF.farbe("flaeche_hell").name()] * 2, code)
        tabelle = next(r for r in doc.rootFrame().childFrames() if isinstance(r, QTextTable))
        self.assertEqual(6, tabelle.format().cellPadding())
        m.deleteLater()


class Starten(unittest.TestCase):
    def test_ohne_qml_das_bisherige_fenster(self):
        kaputt = mock.MagicMock(warnungen=["kaputt"])
        leitung = mock.MagicMock()
        with mock.patch.object(GQ.quickbasis, "rueckfall_gewuenscht", return_value=False), \
                mock.patch.object(GQ, "GuiQuick", return_value=kaputt), \
                mock.patch.object(GF, "leitung_oeffnen", return_value=leitung), \
                mock.patch.object(GF, "Fenster") as alt, mock.patch.object(GQ.quickbasis, "vermerken"), \
                mock.patch.object(GF, "_dunkler_rahmen"), mock.patch.object(APP, "exec", return_value=0):
            self.assertEqual(0, GQ.starten())
        alt.assert_called_once_with(leitung)
        kaputt.deleteLater.assert_called_once()

    def test_ohne_sitzung_kein_fenster(self):
        with mock.patch.object(GF, "leitung_oeffnen", return_value=None), mock.patch.object(GQ, "GuiQuick") as neu:
            self.assertEqual(1, GQ.starten())
        neu.assert_not_called()

    def test_start_nutzt_quick(self):
        self.assertIn("_ENDE(gui_quick.starten())", (ROOT / "main_start.py").read_text(encoding="utf-8"))
        self.assertIn("gui_quick.starten()", (ROOT / "ui" / "fensterstart.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
