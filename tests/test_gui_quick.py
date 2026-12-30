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
        self.assertEqual(4, len(self.b.gruss["vorschlaege"]))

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
        self.f.ereignis({"t": "speicher", "token": 300_000})
        sp = self.b.kopf["speicher"]
        self.assertTrue(sp["an"])
        self.assertAlmostEqual(0.6, sp["anteil"])
        self.assertIn("500k", sp["text"])
        self.f.ereignis({"t": "speicher", "token": None})
        self.assertFalse(self.b.kopf["speicher"]["an"])

    def test_getrennt_im_kopf(self):
        with mock.patch.object(GQ.GF.QTimer, "singleShot"):
            self.f.getrennt()
        self.assertTrue(self.b.kopf["status"].startswith("●"))


class Chatliste(Grundlage):
    HEUTE = __import__("datetime").date(2026, 12, 14)
    CHATS = [{"id": 9, "titel": "Kürbissuppe", "wann": "2026-12-14 10:00"},
             {"id": 8, "titel": "", "wann": "2026-12-13 22:00"},
             {"id": 7, "titel": "Urlaub", "wann": "2026-12-09 08:00"},
             {"id": 6, "titel": "Alt", "wann": "2026-10-01 08:00"},
             {"id": "x", "titel": "kaputt", "wann": ""}]

    def test_gruppen_nach_tagen(self):
        zeilen = GQ.chat_liste(self.CHATS, 8, heute=self.HEUTE)
        self.assertEqual(["Heute", "Kürbissuppe", "Gestern", "Chat 8", "Letzte 7 Tage", "Urlaub", "Älter", "Alt"],
                         [z["text"] for z in zeilen])
        self.assertEqual([8], [z["id"] for z in zeilen if z["aktiv"]])
        self.assertEqual(["Urlaub"], [z["text"] for z in GQ.chat_liste(self.CHATS, 8, "urL", self.HEUTE)
                                      if z["art"] == "chat"])

    def test_zustand_suche_und_oeffnen(self):
        self.f.ereignis({"t": "state", "persona": {"name": "Alpha"}, "model": "m", "chat": 9,
                         "profil": {"name": "Sam"}, "chats": self.CHATS})
        self.assertEqual(("Sam", "S"), (self.b.leiste["nutzer"], self.b.leiste["nutzer_buchstabe"]))
        self.assertEqual(4, len([z for z in self.b.chats["zeilen"] if z["art"] == "chat"]))
        self.b.chatSuche("gibt es nicht")
        self.assertEqual(([], "Nichts gefunden"), (self.b.chats["zeilen"], self.b.chats["leer"]))
        self.b.chatSuche("")
        vorher = len(self.lt.gesendet)
        self.b.chatOeffnen(9)                                        # schon offen: nur zum Chat
        self.b.chatOeffnen(42)                                       # nicht gezeigt: nichts
        self.assertEqual(vorher, len(self.lt.gesendet))
        self.b.seite_setzen("galerie")
        self.b.chatOeffnen(7)
        self.assertEqual({"op": "chat_oeffnen", "id": 7}, self.lt.gesendet[-1])
        self.assertEqual("chat", self.b.seite)

    def test_strg_k_oeffnet_leiste_und_sucht(self):
        self.f.show()
        self.b.leisteOffen(False)
        gemeldet = []
        self.b.sucheFokus.connect(lambda: gemeldet.append(True))
        self.f.suche_fokus()
        self.assertTrue(self.f.leiste.isVisible())
        self.assertEqual([True], gemeldet)


class Startseite(Grundlage):
    SAETZE = ["Schön, dass du da bist.", "Was bauen wir heute?", "Ich hab Kaffee gekocht."]

    def test_vorschlaege_mit_titel_und_vorhandenem_symbol(self):
        ikon = (Path(GQ.quickbasis.qml_ordner()) / "Nemi" / "Ikon.qml").read_text(encoding="utf-8")
        for modus in ("chat", "work"):
            self.f.modus(modus)
            self.assertEqual(modus, self.b.gruss["modus"])
            for v in self.b.gruss["vorschlaege"]:
                self.assertTrue(v["titel"] and v["text"])
                self.assertRegex(ikon, rf'\n\s+{v["ikon"]}: "M')
        self.b.vorschlag(3)
        self.assertEqual(GF.VORSCHLAEGE["work"][3][1], self.f.chat.eingabe.feld.toPlainText())

    def test_eigene_saetze_und_klick_wechselt(self):
        self.assertEqual("", self.b.gruss["spruch"])
        self.b.neuerSpruch()                                        # ohne Sätze: nichts
        self.assertEqual("", self.b.gruss["spruch"])
        self.f.ereignis({"t": "state", "model": "m", "sprueche": self.SAETZE + ["", 7]})
        self.assertEqual(self.SAETZE[0], self.b.gruss["spruch"])
        gesehen = set()
        for _ in range(12):
            alt = self.b.gruss["spruch"]
            self.b.neuerSpruch()
            self.assertNotEqual(alt, self.b.gruss["spruch"])
            gesehen.add(self.b.gruss["spruch"])
        self.assertLessEqual(gesehen, set(self.SAETZE))
        jetzt = self.b.gruss["spruch"]
        self.f.ereignis({"t": "state", "model": "m", "sprueche": list(reversed(self.SAETZE))})
        self.assertEqual(jetzt, self.b.gruss["spruch"])             # bleibt, solange es ihn gibt
        self.b.gruss_setzen("work", "Alpha")
        self.assertEqual(jetzt, self.b.gruss["spruch"])
        self.f.ereignis({"t": "state", "model": "m", "sprueche": []})
        self.assertEqual("", self.b.gruss["spruch"])

    def test_aurora_nur_im_leeren_chat(self):
        c = self.f.chat
        c.leer(True)
        self.assertTrue(c._aurora.isActive())
        c.leer(False)
        self.assertFalse(c._aurora.isActive())
        self.assertTrue(c.hinweis.isVisibleTo(c))
        c.leer(True)
        c.hide()
        self.assertFalse(c._aurora.isActive())


class Eingabe(Grundlage):
    STAERKEN = [{"wert": "low", "text": "wenig"}, {"wert": "normal", "text": "mittel"}]

    def setUp(self):
        super().setUp()
        self.e = self.f.chat.eingabe

    def test_eingabe_und_symbole(self):
        self.assertIsInstance(self.e, GQ.EingabeQuick)
        for name in ("clip", "image", "brain", "archive", "arrowUp", "stop"):
            self.assertIn(name, GQ.ikon_pfade())
        self.assertFalse(self.e.knopf.bereit)
        self.e.feld.setPlainText("Hallo")
        self.assertTrue(self.e.knopf.bereit)

    def test_bild_modus_mit_anzahl_einmalig(self):
        self.e.feld.setPlainText("Ein Leuchtturm")
        self.e._abschicken()
        self.assertEqual({"op": "senden", "text": "Ein Leuchtturm", "modus": "chat"}, self.lt.gesendet[-1])
        self.e.bild.click()
        self.assertTrue(self.e.bild_an and self.e.anzahl.isVisibleTo(self.e))
        self.e.anzahl_setzen(9)
        self.assertEqual((GQ.BILDER_MAX, "×4"), (self.e.bild_anzahl, self.e.anzahl.text()))
        self.e.anzahl_setzen(3)
        self.e.feld.setPlainText("Ein Leuchtturm")
        self.e._abschicken()
        self.assertEqual({"op": "senden", "text": "Ein Leuchtturm", "modus": "chat", "bilder": 3},
                         self.lt.gesendet[-1])
        self.assertFalse(self.e.bild_an)                                  # danach wieder aus
        with mock.patch.object(GQ.QMenu, "popup") as auf:
            self.e._anzahl_menue()
        auf.assert_called_once()
        self.e._menue.actions()[0].trigger()
        self.assertEqual(1, self.e.bild_anzahl)

    def test_abgelehnte_nachricht_kommt_zurueck(self):
        self.e.feld.setPlainText("Lange Nachricht")
        self.e._anhaengen(str(ROOT / "README.md"))
        self.e.bild_setzen(True)
        self.e._abschicken()
        self.assertEqual(("", []), (self.e.feld.toPlainText(), self.e.anhaenge))
        self.e.feld.setPlainText("weiter")
        self.f.ereignis({"t": "warn", "text": "Kein Modell"})
        self.f.ereignis({"t": "turn_end"})
        self.assertEqual("Lange Nachricht\nweiter", self.e.feld.toPlainText())
        self.assertEqual(1, len(self.e.anhaenge))
        self.assertTrue(self.e.bild_an)

    def test_angenommene_nachricht_bleibt_weg(self):
        self.e.feld.setPlainText("Hallo")
        self.e._abschicken()
        self.f.ereignis({"t": "busy", "on": True})
        self.f.ereignis({"t": "busy", "on": False})
        self.f.ereignis({"t": "turn_end"})
        self.assertEqual("", self.e.feld.toPlainText())

    def test_fehlender_anhang_wird_gemeldet(self):
        self.e.feld.setPlainText("Schau mal")
        self.e._anhaengen(str(ROOT / "gibt_es_nicht.png"))
        with mock.patch.object(self.f.chat, "hinweis_zeile") as zeile:
            self.e._abschicken()
        self.assertIn("gibt_es_nicht.png", zeile.call_args.args[0])
        self.assertEqual("Schau mal", self.lt.gesendet[-1]["text"])

    def test_stopp_waehrend_einer_antwort(self):
        self.assertFalse(self.f._esc.isEnabled())
        self.f.stoppen()                                                  # ohne Antwort: nichts
        self.assertNotIn({"op": "stopp"}, self.lt.gesendet)
        self.f.ereignis({"t": "busy", "on": True})
        self.assertTrue(self.e.knopf.stopp and self.f._esc.isEnabled())
        self.e.feld.setPlainText("noch was")
        vorher = len(self.lt.gesendet)
        self.e.feld.abschicken.emit()                                     # Enter sendet nicht dazwischen
        self.assertEqual(vorher, len(self.lt.gesendet))
        self.e.knopf.click()
        self.assertEqual({"op": "stopp"}, self.lt.gesendet[-1])
        self.f._esc.activated.emit()
        self.assertEqual({"op": "stopp"}, self.lt.gesendet[-1])
        self.f.ereignis({"t": "busy", "on": False})
        self.assertFalse(self.e.knopf.stopp or self.f._esc.isEnabled())

    def test_denkstufe_nur_angebotene(self):
        self.assertFalse(self.e.denken.isVisibleTo(self.e))
        self.f.ereignis({"t": "state", "model": "m", "staerke": "normal", "staerken": self.STAERKEN + ["kaputt"]})
        self.assertTrue(self.e.denken.isVisibleTo(self.e))
        self.assertEqual("normal", self.e.denken.text())
        with mock.patch.object(GQ.QMenu, "popup"):
            self.e._denken_menue()
        texte = [a.text() for a in self.e._menue.actions()]
        self.assertEqual("DENKSTUFE", texte[0])
        self.assertTrue(texte[2].startswith("✓") and "normal" in texte[2])
        vorher = len(self.lt.gesendet)
        self.f.denken_setzen("normal")                                    # schon aktiv
        self.f.denken_setzen("max")                                       # nicht angeboten
        self.assertEqual(vorher, len(self.lt.gesendet))
        self.e._menue.actions()[1].trigger()
        self.assertEqual({"op": "staerke", "wert": "low"}, self.lt.gesendet[-1])
        self.f.ereignis({"t": "state", "model": "m", "staerke": "", "staerken": []})
        self.assertFalse(self.e.denken.isVisibleTo(self.e))

    def test_ablage_haengt_nur_lokale_dateien_an(self):
        from PySide6.QtCore import QMimeData, QPointF, QUrl, Qt
        from PySide6.QtGui import QDropEvent
        daten = QMimeData()
        daten.setUrls([QUrl.fromLocalFile(str(ROOT / "README.md")), QUrl("https://example.com/x.png")])
        a = self.f.chat.ablage
        a.show()
        a.dropEvent(QDropEvent(QPointF(5, 5), Qt.DropAction.CopyAction, daten, Qt.MouseButton.NoButton,
                               Qt.KeyboardModifier.NoModifier))
        self.assertTrue(a.isHidden())
        self.assertEqual([str(ROOT / "README.md")], [str(Path(x)) for x in self.e.anhaenge])
        self.assertTrue(self.e.chips_w.isVisibleTo(self.e) and self.e.knopf.bereit)
        self.assertFalse(self.e.feld.acceptDrops())
        self.assertFalse(self.f.chat.gruss.ansicht.acceptDrops())

    def test_getrennt_sperrt_den_knopf(self):
        with mock.patch.object(GQ.GF.QTimer, "singleShot"):
            self.f.getrennt()
        self.assertFalse(self.e.knopf.isEnabled() or self.f._esc.isEnabled())


class Kopf(Grundlage):
    LISTE = [{"ref": "gguf:Klein", "text": "Klein", "gruppe": "Aktiv", "aktiv": True},
             {"ref": "ollama:gemma", "text": "gemma", "gruppe": "Ollama", "aktiv": False}, {"text": "ohne ref"}]

    def test_modell_status_und_arbeitet(self):
        self.f.ereignis({"t": "state", "model": "gguf:Klein", "modell_name": "Klein", "modus": "⚡ Auto"})
        self.assertEqual(("Klein", "⚡ Auto", "ok"), (self.b.kopf["modell"], self.b.kopf["modus_text"],
                                                     self.b.kopf["art"]))
        self.f.ereignis({"t": "busy", "on": True})
        self.assertEqual("arbeitet", self.b.kopf["art"])
        self.f.ereignis({"t": "busy", "on": False})
        self.assertEqual("ok", self.b.kopf["art"])
        with mock.patch.object(GQ.GF.QTimer, "singleShot"):
            self.f.getrennt()
        self.assertEqual("aus", self.b.kopf["art"])

    def test_modellmenue_holt_zeigt_und_waehlt_nur_angebotene(self):
        self.b.modellMenue(10.0, 50.0)
        self.assertEqual({"op": "modelle"}, self.lt.gesendet[-1])
        self.assertTrue(self.b.modelle["laedt"])
        with mock.patch.object(GQ.QMenu, "popup") as auf:
            self.f.ereignis({"t": "modelle", "liste": self.LISTE})
        auf.assert_called_once()
        self.assertEqual(["gguf:Klein", "ollama:gemma"], [m["ref"] for m in self.b.modelle["liste"]])
        texte = [a.text() for a in self.f._menue.actions()]
        self.assertIn("AKTIV", texte)
        self.assertTrue(any(x.startswith("✓") and x.endswith("Klein") for x in texte))
        vorher = len(self.lt.gesendet)
        self.b.modellWaehlen("gguf:Klein")                            # schon aktiv
        self.b.modellWaehlen("cloud:geheim")                          # nicht angeboten
        self.assertEqual(vorher, len(self.lt.gesendet))
        self.b.modellWaehlen("ollama:gemma")
        self.assertEqual({"op": "modell", "ref": "ollama:gemma"}, self.lt.gesendet[-1])
        with mock.patch.object(GQ.QMenu, "popup") as auf:             # ohne Klick: kein Menü
            self.f.ereignis({"t": "modelle", "liste": self.LISTE})
        auf.assert_not_called()


class HellDunkel(unittest.TestCase):
    def setUp(self):
        self.alt, self.schema = dict(GQ.design.FARBE), list(GQ.design._SCHEMA)
        self.addCleanup(lambda: (GQ.design.FARBE.clear(), GQ.design.FARBE.update(self.alt),
                                 GQ.design._SCHEMA.__setitem__(slice(None), self.schema)))
        p = mock.patch("config.load", return_value={"theme": "funke"})
        p.start()
        self.addCleanup(p.stop)
        GQ.design.hell_setzen(False)
        self.lt = Leitung()

    def test_umschalten_baut_neu_und_merkt(self):
        alt = GQ.GuiQuick(self.lt)
        self.assertTrue(alt.bruecke.kopf["hell_moeglich"])
        self.assertFalse(alt.bruecke.kopf["hell"])
        with mock.patch.object(GQ.GF, "_dunkler_rahmen"):
            alt.bruecke.hellUmschalten()
        self.assertIn({"op": "hell", "an": True}, self.lt.gesendet)
        neu = GQ._OFFEN[0]
        self.addCleanup(neu.deleteLater)
        self.assertIsNot(neu, alt)
        self.assertTrue(neu.bruecke.kopf["hell"])
        self.assertEqual(GQ.design.PALETTEN["funke_hell"]["grund"], GQ.design.FARBE["grund"])
        self.assertEqual([], neu.warnungen)
        self.lt.ereignis.emit({"t": "state", "model": "m", "modell_name": "neu-modell"})
        self.assertEqual("neu-modell", neu.bruecke.kopf["modell"])     # nur das neue hört zu
        self.assertEqual(2, self.lt.gesendet.count({"op": "zustand"}))  # das neue holt Zustand und Verlauf

    def test_waehrend_einer_antwort_erst_danach(self):
        alt = GQ.GuiQuick(self.lt)
        self.addCleanup(alt.deleteLater)
        alt.ereignis({"t": "busy", "on": True})
        with mock.patch.object(GQ, "neu_bauen") as bauen:
            alt.bruecke.hellUmschalten()
            APP.processEvents()
            bauen.assert_not_called()
            self.assertIn({"op": "hell", "an": True}, self.lt.gesendet)
            self.assertTrue(alt.bruecke.kopf["hell"])
            alt.ereignis({"t": "busy", "on": False})
            APP.processEvents()
            bauen.assert_called_once_with(alt, True)

    def test_neues_fenster_uebernimmt_die_eingabe(self):
        alt = GQ.GuiQuick(self.lt)
        e = alt.chat.eingabe
        e.feld.setPlainText("halber Satz")
        e._anhaengen(str(ROOT / "README.md"))
        e.anzahl_setzen(3)
        e.bild_setzen(True)
        with mock.patch.object(GQ.GF, "_dunkler_rahmen"):
            alt.bruecke.hellUmschalten()
        neu = GQ._OFFEN[0]
        self.addCleanup(neu.deleteLater)
        n = neu.chat.eingabe
        self.assertEqual(("halber Satz", [str(ROOT / "README.md")], True, 3),
                         (n.feld.toPlainText(), n.anhaenge, n.bild_an, n.bild_anzahl))

    def test_ohne_gegenstueck_kein_schalter(self):
        with mock.patch("config.load", return_value={"theme": "tigra"}):
            f = GQ.GuiQuick(self.lt)
        self.addCleanup(f.deleteLater)
        self.assertFalse(f.bruecke.kopf["hell_moeglich"])
        with mock.patch.object(GQ, "neu_bauen") as bauen:
            f.bruecke.hellUmschalten()
        bauen.assert_not_called()

    def test_config_hell(self):
        with mock.patch("config.load", return_value={"theme": "funke", "gui_hell": True}):
            self.assertTrue(GQ.config_hell())
        with mock.patch("config.load", return_value={"theme": "tigra", "gui_hell": True}):
            self.assertFalse(GQ.config_hell())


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

    def test_einstellungen_ohne_gruppen_in_einem_bereich(self):
        self.f.seite("einstellungen")
        self.assertEqual({"op": "einstellungen"}, self.lt.gesendet[-1])
        self.f.ereignis({"t": "einstellungen", "eintraege": EINST, "gemeldet": "✓ /voice aus"})
        e = self.b.einstellungen
        self.assertEqual(["Allgemein"], [b["titel"] for b in e["bereiche"]])
        self.assertEqual(["Allgemein", "Für Profis"], [a["titel"] for a in e["abschnitte"]])
        self.assertEqual("✓ /voice aus", e["status"])
        stimme = e["abschnitte"][0]["zeilen"][0]
        self.assertEqual(("kipp", False), (stimme["art"], stimme["an"]))
        self.b.einstellWahl(stimme["id"], "an")
        self.assertEqual({"op": "einstellung", "befehl": "/voice", "wert": "an"}, self.lt.gesendet[-1])
        self.assertTrue(self.b.einstellungen["status"].startswith("⏳"))
        vorher = len(self.lt.gesendet)
        self.b.einstellWahl(stimme["id"], "laut")
        self.b.einstellWahl("b:/format:Format", "an")
        self.assertEqual(vorher, len(self.lt.gesendet))


GRUPPEN = [{"id": "ki", "titel": "Persönlichkeit", "ikon": "brain", "satz": "Wie die KI arbeitet.", "seiten": []},
           {"id": "bilder", "titel": "Bilder", "ikon": "image", "satz": "", "seiten": ["bild", "kennzeichnung"]},
           {"id": "ressourcen", "titel": "Speicher", "ikon": "gauge", "satz": "", "seiten": ["ressourcen"]}]
EINST_G = [{"bereich": "einfach", "gruppe": "ki", "befehl": "/voice", "titel": "🔊 Stimme", "erklaerung": "Vorlesen.",
            "optionen": [{"wert": "an", "text": "Jede Antwort", "aktiv": False},
                         {"wert": "knopf", "text": "Nur auf Anfrage", "aktiv": True},
                         {"wert": "aus", "text": "Aus", "aktiv": False}]},
           {"bereich": "einfach", "gruppe": "ki", "befehl": "/schriftgröße", "titel": "🔠 Schrift", "erklaerung": "",
            "optionen": [{"wert": f"ki {n}", "text": f"{n} px", "aktiv": n == 15} for n in range(12, 25)]},
           {"bereich": "profi", "gruppe": "ki", "befehl": "/uebung", "titel": "🎓 Übungsmodus", "erklaerung": "",
            "optionen": [{"wert": "an", "text": "An", "aktiv": True}, {"wert": "aus", "text": "Aus", "aktiv": False}]}]
SEITEN_KZ = [
    {"id": "bild", "titel": "⚙️ Bilder allgemein", "abschnitte": [{"titel": "Speicher", "felder": [
        {"schluessel": "bild_eigener_prozess", "art": "schalter", "titel": "Eigener Prozess", "hilfe": "",
         "vorgabe": True, "wert": False},
        {"schluessel": "bild_krea_entladen", "art": "komma", "titel": "Krea entladen nach", "hilfe": "",
         "vorgabe": 30.0, "wert": None, "lo": 5, "hi": 3600, "einheit": "s", "geaendert": False}]}]},
    {"id": "kennzeichnung", "titel": "🏷 Kennzeichnung", "abschnitte": [{"titel": "Sichtbar", "felder": [
        {"schluessel": "@stempel_vorschau", "art": "vorschau", "titel": "Vorschau", "hilfe": "", "wert": "x"},
        {"schluessel": "bild_stempel_name", "art": "text", "titel": "Stempeltext", "hilfe": "", "vorgabe": "NemiCLI",
         "wert": "Studio Example", "hi": 40, "geaendert": True},
        {"schluessel": "bild_stempel_groesse", "art": "auswahl", "titel": "Größe", "hilfe": "", "vorgabe": "mittel",
         "wert": "mittel", "optionen": [["klein", "Klein"], ["mittel", "Mittel"]]}]}]},
    {"id": "ressourcen", "titel": "🧮 Speicher", "abschnitte": [{"titel": "Gerade geladen", "felder": [
        {"schluessel": "@geladen", "art": "info", "titel": "In NemiCLI", "hilfe": "", "wert": "Nichts"},
        {"schluessel": "!chat", "art": "knopf", "titel": "Chat-Modell freigeben", "hilfe": "",
         "vorgabe": "Freigeben"}]}]},
    {"id": "fremd", "titel": "Fremd", "abschnitte": [{"titel": "X", "felder": [
        {"schluessel": "geheim", "art": "schalter", "titel": "Nicht gezeigt", "wert": True}]}]}]


class Einstellungen(Grundlage):
    def setUp(self):
        super().setUp()
        self.f.seite("einstellungen")
        self.f.ereignis({"t": "einstellungen", "eintraege": EINST_G, "gruppen": GRUPPEN, "seiten": SEITEN_KZ,
                         "gemeldet": ""})
        self.e = self.b.einstellungen
        self.zeilen = {z["titel"]: z for b in self.b._einst_bereiche for a in b["abschnitte"] for z in a["zeilen"]}

    def test_bereiche_abschnitte_und_arten(self):
        self.assertEqual([], self.f.warnungen)
        self.assertEqual(["ki", "bilder", "ressourcen"], [b["id"] for b in self.e["bereiche"]])
        self.assertEqual("ki", self.e["aktiv"])
        self.assertEqual({"titel": "Persönlichkeit", "satz": "Wie die KI arbeitet.", "ikon": "brain"}, self.e["kopf"])
        self.assertEqual(["Allgemein", "Für Profis"], [a["titel"] for a in self.e["abschnitte"]])
        z = self.zeilen
        self.assertEqual("wahl", z["Stimme"]["art"])                    # Symbol vorn fällt weg
        self.assertEqual(("liste", "15 px"), (z["Schrift"]["art"], z["Schrift"]["wert_text"]))
        self.assertEqual(("kipp", True), (z["Übungsmodus"]["art"], z["Übungsmodus"]["an"]))
        self.assertEqual(("kipp", False), (z["Eigener Prozess"]["art"], z["Eigener Prozess"]["an"]))
        self.assertEqual(("zahl", "", "Vorgabe 30", "s"), tuple(z["Krea entladen nach"][k] for k in
                                                                ("art", "wert_feld", "vorgabe_text", "einheit")))
        self.assertEqual(("info", "Nichts"), (z["In NemiCLI"]["art"], z["In NemiCLI"]["wert_text"]))
        self.assertEqual(("knopf", "Freigeben"), (z["Chat-Modell freigeben"]["art"],
                                                  z["Chat-Modell freigeben"]["knopf_text"]))
        self.assertEqual(("text", "Studio Example"), (z["Stempeltext"]["art"], z["Stempeltext"]["wert_feld"]))
        self.assertEqual(("wahl", [False, True]), (z["Größe"]["art"], [o["aktiv"] for o in z["Größe"]["optionen"]]))
        self.assertNotIn("Vorschau", z)
        self.assertNotIn("Nicht gezeigt", z)                             # Seite ohne Bereich
        self.b.einstellBereich("bilder")
        self.assertEqual(["Bilder allgemein · Speicher", "Kennzeichnung · Sichtbar"],
                         [a["titel"] for a in self.b.einstellungen["abschnitte"]])
        self.b.einstellBereich("gibtsnicht")
        self.assertEqual("bilder", self.b.einstellungen["aktiv"])

    def test_suche_ueber_alle_bereiche(self):
        self.b.einstellSuche("STEMPEL")
        e = self.b.einstellungen
        self.assertEqual("Suche", e["kopf"]["titel"])
        self.assertEqual(["Bilder › Kennzeichnung · Sichtbar"], [a["titel"] for a in e["abschnitte"]])
        self.b.einstellSuche("anfrage")                                  # findet auch Optionen
        self.assertEqual(["Stimme"], [z["titel"] for a in self.b.einstellungen["abschnitte"] for z in a["zeilen"]])
        self.b.einstellSuche("xyz")
        self.assertEqual([], self.b.einstellungen["abschnitte"])
        self.assertIn("Nichts gefunden", self.b.einstellungen["kopf"]["satz"])
        self.b.einstellBereich("ressourcen")                             # Bereich wählen leert die Suche
        self.assertEqual(("", "ressourcen"), (self.b.einstellungen["suche"], self.b.einstellungen["aktiv"]))

    def test_wahl_nur_gezeigte_zeilen_und_werte(self):
        z, lt = self.zeilen, self.lt.gesendet
        self.b.einstellWahl(z["Übungsmodus"]["id"], "aus")
        self.assertEqual({"op": "einstellung", "befehl": "/uebung", "wert": "aus"}, lt[-1])
        self.b.einstellWahl(z["Schrift"]["id"], "ki 18")
        self.assertEqual({"op": "einstellung", "befehl": "/schriftgröße", "wert": "ki 18"}, lt[-1])
        self.b.einstellWahl(z["Eigener Prozess"]["id"], "an")
        self.assertEqual({"op": "kz_setzen", "id": "bild", "werte": {"bild_eigener_prozess": True}}, lt[-1])
        self.b.einstellWahl(z["Krea entladen nach"]["id"], " 42,5 ")
        self.assertEqual({"op": "kz_setzen", "id": "bild", "werte": {"bild_krea_entladen": "42.5"}}, lt[-1])
        self.b.einstellWahl(z["Krea entladen nach"]["id"], "")
        self.assertEqual({"op": "kz_setzen", "id": "bild", "werte": {"bild_krea_entladen": None}}, lt[-1])
        self.b.einstellWahl(z["Chat-Modell freigeben"]["id"], "")
        self.assertEqual({"op": "kz_knopf", "id": "ressourcen", "knopf": "!chat"}, lt[-1])
        self.b.einstellWahl(z["Stempeltext"]["id"], " Atelier Example ")
        self.assertEqual({"op": "kz_setzen", "id": "kennzeichnung", "werte": {"bild_stempel_name": "Atelier Example"}}, lt[-1])
        self.b.einstellWahl(z["Größe"]["id"], "klein")
        self.assertEqual({"op": "kz_setzen", "id": "kennzeichnung", "werte": {"bild_stempel_groesse": "klein"}}, lt[-1])
        vorher = len(lt)
        for kennung, wert in ((z["Größe"]["id"], "aus"), (z["Schrift"]["id"], "ki 99; /schluessel"), (z["In NemiCLI"]["id"], "x"),
                              (z["Eigener Prozess"]["id"], "vielleicht"), ("k:fremd:geheim", "an")):
            self.b.einstellWahl(kennung, wert)
        self.assertEqual(vorher, len(lt))

    def test_kein_aufklappen_ohne_liste(self):
        from PySide6.QtCore import QObject
        wurzel, pops = self.f.seiten.ansicht.rootObject(), []

        def gehen(it):
            pops.extend(c for c in it.children() if c.objectName() == "einAufklapp")
            for k in it.childItems():
                gehen(k)
        gehen(wurzel)
        self.assertEqual(1, len(pops))                                   # nur „Schrift“ ist eine Liste
        self.assertIsInstance(pops[0], QObject)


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


class Profilbild(Grundlage):
    def setUp(self):
        super().setUp()
        import tempfile
        from PySide6.QtGui import QColor, QImage
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bild = Path(tmp.name) / "profil.png"
        bild = QImage(80, 60, QImage.Format.Format_ARGB32)
        bild.fill(QColor("#c060a0"))
        bild.save(str(self.bild))
        self.addCleanup(GQ.KiAvatar.bild_setzen, "", 0)

    def test_zustand_und_wechsel(self):
        self.f.ereignis({"t": "state", "persona": {"name": "Alpha"}, "bild": {"pfad": str(self.bild), "stand": 5}})
        url = self.b.leiste["bild"]
        self.assertTrue(url.startswith("file:///") and url.endswith("profil.png?v=5"), url)
        self.assertTrue(GQ.KiAvatar.hat_bild())
        self.f.ereignis({"t": "profilbild", "bild": {"pfad": str(self.bild.with_name("weg.png")), "stand": 6}})
        self.assertEqual(("", False), (self.b.leiste["bild"], GQ.KiAvatar.hat_bild()))   # Datei fehlt: Glut-Zeichen
        self.f.ereignis({"t": "profilbild", "bild": "kaputt"})
        self.assertEqual("", self.b.leiste["bild"])

    def test_alle_antworten_tauschen_zugleich(self):
        a, b = GQ.KiAvatar(), GQ.KiAvatar()
        for w in (a, b):
            self.addCleanup(w.deleteLater)
        with mock.patch.object(GQ.KiAvatar, "update") as neu_malen:
            GQ.KiAvatar.bild_setzen(str(self.bild), 1)
            self.assertGreaterEqual(neu_malen.call_count, 2)
            neu_malen.reset_mock()
            GQ.KiAvatar.bild_setzen(str(self.bild), 1)                             # gleich: nichts neu malen
            neu_malen.assert_not_called()
        for w in (a, b):
            self.assertFalse(w.grab().isNull())                                   # malt mit Bild ohne Fehler

    def test_qml_zeigt_das_bild(self):
        self.f.resize(1400, 900)
        self.f.show()
        self.f.ereignis({"t": "state", "persona": {"name": "Alpha"}, "bild": {"pfad": str(self.bild), "stand": 1}})
        bereit = []
        for _ in range(100):
            APP.processEvents()
            bereit = [i for teil in (self.f.kopf, self.f.chat.gruss) for i in _alle(teil.ansicht.rootObject())
                      if i.property("bereit") is True]
            if len(bereit) >= 2:
                break
            import time
            time.sleep(0.02)
        self.assertGreaterEqual(len(bereit), 2)                                   # Kopfleiste und Startbild
        self.assertEqual([], self.f.warnungen)


def _alle(it):
    yield it
    for c in it.childItems():
        yield from _alle(c)


class Antworten(Grundlage):
    TEXT = "Vorher\n\n```Python\nx = 1  # eins\n```\n\n> Zitat eins\n> Zitat zwei\n\nNachher"

    def test_abschnitte(self):
        self.assertEqual([("text", "", "Vorher\n"), ("code", "python", "x = 1  # eins"),
                          ("text", "", "\n> Zitat eins\n> Zitat zwei\n\nNachher")], GQ.abschnitte(self.TEXT))
        self.assertEqual([("code", "", "a\nb")], GQ.abschnitte("~~~\na\nb"))       # offener Zaun: bis zum Ende
        self.assertEqual([("code", "js", "```\nx")], GQ.abschnitte("````js\n```\nx\n````"))
        self.assertEqual([], GQ.abschnitte("  \n"))

    def test_code_maskiert_und_faerbt(self):
        html = GQ.code_html("python", "def f():\n    return '<b>&'")
        self.assertIn("&lt;b&gt;&amp;", html)
        self.assertNotIn("<b>", html)
        self.assertIn(GQ.CODE["k"], html)
        self.assertIn("&lt;x&gt;", GQ.code_html("gibtsnicht", "<x>"))

    def test_abschnitte_werden_weiterverwendet(self):
        a = GQ.AntwortFlaeche()
        self.addCleanup(a.deleteLater)
        a.setzen("Hallo\n\n```py\nx = 1")
        erste = list(a.teile)
        self.assertEqual([GQ.MarkdownQuick, GQ.CodeKasten], [type(w) for w in erste])
        a.setzen("Hallo\n\n```py\nx = 1\ny = 2\n```")
        self.assertEqual(erste, a.teile)
        self.assertEqual("x = 1\ny = 2", a.teile[1].code)
        a.setzen("Nur Text")
        self.assertEqual(1, len(a.teile))
        self.assertEqual("Nur Text", a.teile[0].roh)

    def test_zitat_mit_balken_ohne_textaenderung(self):
        m = GQ.MarkdownQuick()
        self.addCleanup(m.deleteLater)
        m.resize(500, 200)
        m.setzen("> Zitat eins\n> Zitat zwei\n\nText")
        roh = GF.QTextDocument()
        roh.setMarkdown("> Zitat eins\n> Zitat zwei\n\nText")
        self.assertEqual(roh.toPlainText(), m.document().toPlainText())
        self.assertEqual(1, len(m.zitat_flaechen()))
        blk = m.document().begin()
        self.assertEqual(GF.Qt.BrushStyle.NoBrush, blk.blockFormat().background().style())

    def test_antwort_mit_meta_kopieren_und_vorlesen(self):
        self.f.ereignis({"t": "state", "model": "m", "modell_name": "klein-1b", "persona": {"name": "Alpha"},
                         "profil": {"name": "Zora"}})
        self.f.ereignis({"t": "nutzer", "text": "Hallo"})
        self.f.ereignis({"t": "answer", "delta": "Hi"})
        self.f.ereignis({"t": "answer_end", "clean": "Hi\n\n```sh\necho 1\n```"})
        b = self.f.chat.aktuell
        self.assertIsInstance(b, GQ.KiBlockQuick)
        self.assertEqual(("Alpha", "klein-1b"), (b.name.text(), b.modell.text()))
        self.assertFalse(b.modell.isHidden())
        blase = [w for w in self.f.chat.spalte.findChildren(GQ.NutzerBlaseQuick)]
        self.assertEqual("Z", blase[-1].findChild(GQ.NutzerAvatar).buchstabe)
        b.kopieren.click()
        self.assertEqual("Hi\n\n```sh\necho 1\n```", QApplication.clipboard().text())
        self.assertEqual("check", b.kopieren.ikon)
        b.text.teile[1].kopieren.click()
        self.assertEqual("echo 1", QApplication.clipboard().text())
        b.vorlesen.click()
        self.assertEqual({"op": "vorlesen", "text": b.antwort}, self.lt.gesendet[-1])
        self.assertEqual("stop", b.vorlesen.ikon)

    def test_nachgeladener_verlauf_ohne_modell(self):
        self.f.ereignis({"t": "state", "model": "m", "modell_name": "klein-1b"})
        self.f.chat.verlauf([{"rolle": "nutzer", "text": "Hallo"}, {"rolle": "ki", "text": "Hi"}])
        b = self.f.chat.aktuell
        self.assertEqual("", b.modell.text())
        self.assertTrue(b.modell.isHidden())


class Karten(Grundlage):
    TEXT = "Hier ist es:\n\n[[karte: Ulm | 12]]"
    TREFFER = {"name": "Ulm, Deutschland", "lat": 48.4, "lon": 9.99, "zoom": 12}

    def _antwort(self, text):
        self.f.ereignis({"t": "nutzer", "text": "Wo liegt Ulm?"})
        self.f.ereignis({"t": "answer", "delta": "Hier"})
        self.f.ereignis({"t": "answer_end", "clean": text})
        return self.f.chat.aktuell

    def test_markierung_wird_karte(self):
        b = self._antwort(self.TEXT)
        flaeche = b.text
        self.assertEqual(1, len(flaeche.teile))
        self.assertEqual("Hier ist es:", flaeche.teile[0].roh)
        self.assertIsInstance(flaeche.karte, GQ.KartenKasten)
        self.assertIs(flaeche.v.itemAt(flaeche.v.count() - 1).widget(), flaeche.karte)
        self.assertEqual({"op": "karte_suche", "frage": "Ulm"}, self.lt.gesendet[-1])
        b.kopieren.click()
        self.assertEqual("Hier ist es:", QApplication.clipboard().text())
        self.f.ereignis({"t": "karte_ort", "frage": "ulm", "treffer": self.TREFFER, "fehler": ""})
        k = flaeche.karte
        self.assertEqual(self.TREFFER, k.treffer)
        self.assertEqual(12, k.z)
        self.assertEqual(GQ.KartenKasten.KARTE + GQ.KartenKasten.LEISTE, k.height())
        k._kacheln_anfordern()
        op = self.lt.gesendet[-1]
        self.assertEqual(("kacheln", 12), (op["op"], op["z"]))
        self.assertEqual(sorted([[x, y] for x, y, _ in k.sichtbar()]), sorted(op["liste"]))
        vorher = len(self.lt.gesendet)
        k._kacheln_anfordern()                                          # schon angefragt: nicht noch einmal
        self.assertEqual(vorher, len(self.lt.gesendet))

    def test_beim_streamen_kein_halber_tag_und_karte_erst_bei_zoom_aenderung_neu(self):
        a = GQ.AntwortFlaeche()
        self.addCleanup(a.deleteLater)
        a.setzen("Moment:\n[[kar")
        self.assertEqual("Moment:", a.teile[0].roh)
        self.assertIsNone(a.karte)
        a.setzen("Moment:\n[[karte: Rom]]")
        erste = a.karte
        a.setzen("Moment:\n[[karte: Rom]]\nNoch ein Satz.")
        self.assertIs(erste, a.karte)
        self.assertIs(a.v.itemAt(a.v.count() - 1).widget(), a.karte)    # Text kommt vor die Karte
        a.setzen("Moment:\n[[karte: Rom | 9]]")
        self.assertIsNot(erste, a.karte)
        a.setzen("Ohne")
        self.assertIsNone(a.karte)

    def test_dienst_prueft_antworten(self):
        d = self.f.karten()
        self.assertIsNone(d.ort("Ulm"))
        self.assertIsNone(d.ort("ULM"))
        self.assertEqual(1, sum(1 for o in self.lt.gesendet if o.get("op") == "karte_suche"))
        for falsch in (None, {"lat": "48", "lon": 9.0, "zoom": 3}, {"lat": 99.0, "lon": 9.0, "zoom": 3},
                       {"lat": 48.0, "lon": 9.0, "zoom": True}):
            d.ort_gekommen({"frage": "Ulm", "treffer": falsch, "fehler": ""})
            self.assertIsNone(d.orte["ulm"]["treffer"])
            self.assertEqual("Ort nicht gefunden", d.orte["ulm"]["fehler"])
        d.anfordern(5, [[x, 0] for x in range(30)] + [[0, 0]] * 40)
        self.assertLessEqual(len(self.lt.gesendet[-1]["liste"]), GQ.karte.KACHELN_JE_AUFTRAG)
        d.kacheln_gekommen({"z": 5, "dateien": [[1, 0, "C:/x/1.png"], [99, 0, "C:/x/99.png"], [2, 0, "C:/x/2.exe"],
                                                [3, 0], "x"]})
        self.assertEqual({(5, 1, 0): "C:/x/1.png"}, d.dateien)
        self.assertIsNone(d.kachel(5, 1, 0))                             # Datei fehlt: wieder vergessen
        self.assertEqual({}, d.dateien)

    def test_ziehen_und_zoomen(self):
        k = GQ.KartenKasten("Ulm", None, None)
        self.addCleanup(k.deleteLater)
        k.resize(600, 400)
        k._ort_setzen({"treffer": self.TREFFER, "fehler": ""})
        cx, cy = k.cx, k.cy
        k.zoomen(1)
        self.assertEqual((13, cx * 2, cy * 2), (k.z, k.cx, k.cy))
        unter_maus = k.cx + 50                                          # Weltpixel 50 px rechts der Mitte
        k.zoomen(1, GF.QPointF(k.width() / 2 + 50, k.KARTE / 2))        # dieser Ort bleibt unter der Maus
        self.assertAlmostEqual(unter_maus * 2, k.cx + 50, delta=1e-6)
        k.heim()
        self.assertEqual((12, cx, cy), (k.z, k.cx, k.cy))
        for _ in range(30):
            k.zoomen(-1)
        self.assertEqual(GQ.karte.MIN_ZOOM, k.z)


class Starten(unittest.TestCase):
    def test_ohne_qml_das_bisherige_fenster(self):
        kaputt = mock.MagicMock(warnungen=["kaputt"])
        leitung = mock.MagicMock()
        with mock.patch.object(GQ.quickbasis, "rueckfall_gewuenscht", return_value=False), \
                mock.patch.object(GQ, "GuiQuick", return_value=kaputt), \
                mock.patch.object(GF, "leitung_oeffnen", return_value=leitung), \
                mock.patch.object(GF, "Fenster") as alt, mock.patch.object(GQ.quickbasis, "vermerken"), \
                mock.patch.object(GF, "_dunkler_rahmen"), mock.patch.object(GF, "kugel_anhaengen") as kugel, \
                mock.patch.object(APP, "exec", return_value=0):
            self.assertEqual(0, GQ.starten())
        alt.assert_called_once_with(leitung)
        kugel.assert_called_once_with(alt.return_value)                  # Kugel-Knopf wie im Terminal
        kaputt.deleteLater.assert_called_once()

    def test_ohne_sitzung_kein_fenster(self):
        with mock.patch.object(GF, "leitung_oeffnen", return_value=None), mock.patch.object(GQ, "GuiQuick") as neu:
            self.assertEqual(1, GQ.starten())
        neu.assert_not_called()

    def test_start_nutzt_quick(self):
        self.assertIn("_ENDE(gui_quick.starten())", (ROOT / "Hauptprogramm" / "main_start.py").read_text(encoding="utf-8"))
        import fensterstart
        self.assertEqual("gui_quick", fensterstart._MODUL["gui"])


if __name__ == "__main__":
    unittest.main()
