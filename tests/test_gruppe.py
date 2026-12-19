"""👥 Gruppenrunde (/gruppe): wer spricht, Antworten lesen, Anleitung je Persönlichkeit, Malen, Erinnern, die Sitzung
mit einem Test-Modell und das Fenster (offscreen).

python -m unittest tests.test_gruppe
"""
import asyncio
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import gruppe as GR
import qt_testhilfe

import persoenlichkeiten as PS

tearDownModule = qt_testhilfe.aufraeumen


def _figuren():
    return {"a": PS.Persoenlichkeit("a", "Anna", "frech und laut", "Du bist {{char}}, frech und laut.", None),
            "b": PS.Persoenlichkeit("b", "Bea", "lieb", "Du bist {{char}}, lieb und ruhig.", None),
            "c": PS.Persoenlichkeit("c", "Cleo", "", "Du bist {{char}}, die Planerin.", None),
            "d": PS.Persoenlichkeit("d", "Dora", "", "Du bist {{char}}.", None),
            "e": PS.Persoenlichkeit("e", "Emil", "", "Du bist {{char}}.", None)}


class Figuren(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(PS, "list_all", side_effect=_figuren)
        p.start()
        self.addCleanup(p.stop)


class Reihenfolge(unittest.TestCase):
    NAMEN = ("Anna", "Bea", "Cleo")

    def test_angesprochen_zuerst_dann_wer_am_laengsten_still_war(self):
        verlauf = [{"wer": "Anna", "text": "x"}, {"wer": "Cleo", "text": "y"}]
        self.assertEqual(GR.reihenfolge(verlauf, self.NAMEN, "Und du, @cleo?"), ["Cleo", "Bea", "Anna"])
        self.assertEqual(GR.reihenfolge(verlauf, self.NAMEN, ""), ["Bea", "Anna", "Cleo"])
        self.assertEqual(GR.reihenfolge([], self.NAMEN, "Bea und Anna, ihr zwei"), ["Bea", "Anna", "Cleo"])

    def test_nur_at_und_ganze_woerter(self):
        self.assertEqual(GR.angesprochen("Anna hat recht, @Bea", self.NAMEN, nur_at=True), ["Bea"])
        self.assertEqual(GR.angesprochen("Annabell und Cleopatra", self.NAMEN), [])

    def test_namen_mit_zierde(self):
        namen = ["💜 Anna 💜", "❤Bea♥", "Cleo"]
        self.assertEqual(GR.namenskern("💜 Anna 💜"), "Anna")
        for text in ("Na @ 💜 Anna 💜, was meinst du?", "Na @Anna, was meinst du?", "Na @💜Anna, was meinst du?"):
            self.assertEqual(GR.angesprochen(text, namen, nur_at=True), ["💜 Anna 💜"], text)
        self.assertEqual(GR.angesprochen("Ehrlich @❤Bea♥ und Anna", namen), ["❤Bea♥", "💜 Anna 💜"])
        self.assertEqual(GR.antwort_lesen("💜 Anna 💜: Hey!\n❤Bea♥: Hallo", "💜 Anna 💜", namen), ("Hey!", []))

    def test_naechster_in_der_freien_runde(self):
        verlauf = [{"wer": "user", "text": "hi", "nutzer": True}, {"wer": "Anna", "text": "@Cleo was meinst du?"}]
        self.assertEqual(GR.naechster(verlauf, self.NAMEN), "Cleo")
        verlauf.append({"wer": "Cleo", "text": "Gute Frage."})
        self.assertEqual(GR.naechster(verlauf, self.NAMEN), "Bea")       # war am längsten still
        self.assertEqual(GR.naechster([], self.NAMEN), "Anna")


class AntwortLesen(unittest.TestCase):
    NAMEN = ("Anna", "Bea")

    def test_eigener_vorspann_weg_fremde_zeilen_abgeschnitten(self):
        text, aktionen = GR.antwort_lesen("Anna: Hey ihr!\nBea: Hallo Anna!", "Anna", self.NAMEN)
        self.assertEqual((text, aktionen), ("Hey ihr!", []))

    def test_still_und_aktion(self):
        self.assertEqual(GR.antwort_lesen("[still]", "Anna", self.NAMEN), ("", []))
        self.assertEqual(GR.antwort_lesen("  (still) ", "Anna", self.NAMEN)[0], "")
        roh = ('Ich mal uns!\n```aktion\n{"tool": "malen", "szene": "She sits on a roof", "mit": "Bea"}\n```\n'
               '```aktion\n{"tool": "rolle", "rolle": "ideen"}\n```')
        text, aktionen = GR.antwort_lesen(roh, "Anna", self.NAMEN)
        self.assertEqual(text, "Ich mal uns!")
        self.assertEqual(aktionen, [{"tool": "malen", "szene": "She sits on a roof", "mit": "Bea"}])   # einer je Beitrag
        self.assertEqual(len(GR.antwort_lesen("x" * 5000, "Anna", self.NAMEN)[0]), GR.ANTWORT_MAX)

    def test_werkzeug_ohne_rahmen_nicht_im_text(self):
        self.assertEqual(GR.antwort_lesen('Hey Leute! 💜\n\n{"tool": "rolle", "rolle": ""}', "Anna", self.NAMEN),
                         ("Hey Leute! 💜", [{"tool": "rolle", "rolle": ""}]))
        roh = 'Ich mal!\n```json\n{"tool": "malen", "szene": "She {waves}", "mit": ""}\n```\nFertig.'
        self.assertEqual(GR.antwort_lesen(roh, "Anna", self.NAMEN),
                         ("Ich mal!\n\nFertig.", [{"tool": "malen", "szene": "She {waves}", "mit": ""}]))
        for bleibt in ('Code: {"tool": "loeschen"} bleibt', 'kaputt {"tool": "rolle", oh'):
            self.assertEqual(GR.antwort_lesen(bleibt, "Anna", self.NAMEN), (bleibt, []))

    def test_leerzeilen_zusammengefasst(self):
        self.assertEqual(GR.antwort_lesen("Hey!\n\n\n\n  \n\nSnacks sind da.", "Anna", self.NAMEN)[0],
                         "Hey!\n\nSnacks sind da.")

    def test_rollen(self):
        self.assertEqual([GR.rolle_lesen(w) for w in ("ideen", "💡 Ideen", "Kritik", "", "keine", "chef")],
                         ["ideen", "ideen", "kritik", "", "", None])


class Anleitung(Figuren):
    def test_teilnehmer_pruefen(self):
        self.assertEqual(GR.teilnehmer_pruefen(["a", "b", "a", "x"]), (["a", "b"], None))
        self.assertIn("2 bis 4", GR.teilnehmer_pruefen(["a"])[1])
        self.assertIn("2 bis 4", GR.teilnehmer_pruefen(["a", "b", "c", "d", "e"])[1])
        self.assertIsNotNone(GR.teilnehmer_pruefen("ab")[1])

    def test_eigene_stimme_die_anderen_und_regeln(self):
        with mock.patch.object(GR, "aussehen", side_effect=lambda n: "an adult woman with red hair" if n == "Bea" else ""), \
                mock.patch.object(GR, "_sprechweise", return_value="kurz und frech"):
            s = GR.system_prompt("a", ["a", "b", "c"], {"Cleo": "plan"}, nutzer="user")
        self.assertTrue(s.startswith("Du bist Anna. So bist du:\nDu bist Anna, frech und laut."))
        self.assertIn("Deine Sprechweise: kurz und frech", s)
        self.assertIn("- Bea (lieb)\n  Aussehen: an adult woman with red hair", s)
        self.assertIn("- Cleo · Rolle 📋 Plan", s)
        self.assertNotIn("- Anna", s)
        for teil in ("user (der Nutzer)", GR.STILL, "@Name", "malen", "rolle", "Höchstens zwei Personen", "erwachsen"):
            self.assertIn(teil, s)

    def test_aussehen_ohne_private_loras(self):
        import charakter
        import loraablage
        with mock.patch.object(charakter, "laden", return_value={"kern": "a woman, red hair <lora:geheim:0.8>"}), \
                mock.patch.object(loraablage, "fuer_ki", return_value=("an adult woman, red hair", [], 1)) as ki:
            self.assertEqual(GR.aussehen("Bea"), "an adult woman, red hair")
        self.assertNotIn("lora", ki.call_args[0][0].replace("<lora:geheim:0.8>", "") .lower())

    def test_anfrage_mit_verlauf(self):
        verlauf = [{"wer": "user", "text": "Hallo", "nutzer": True}, {"wer": "Anna", "text": "Hi!"},
                   {"wer": "Bea", "bild": "x.png", "szene": "She waves", "mit": "Anna"},
                   {"art": "hinweis", "text": "⏹ Angehalten."}]
        a = GR.anfrage(verlauf, "Anna", auftrag="Begrüßt euch.")
        for teil in ("user (Nutzer): Hallo", "Du (Anna): Hi!", "Bea hat ein Bild gemalt zusammen mit Anna: She waves",
                     "[⏹ Angehalten.]", "Begrüßt euch.", "Jetzt bist du dran, Anna."):
            self.assertIn(teil, a)


class MalenUndErinnern(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, True))
        import profilordner
        p = mock.patch.object(profilordner, "wurzel", return_value=self.tmp)
        p.start()
        self.addCleanup(p.stop)

    def test_bild_prompt_kern_vorn_und_fester_seed(self):
        import charakter
        d = {"kern": "an adult woman with red hair", "stil": "photo", "seed_referenz": 42, "outfits": {}, "posen": {},
             "frisuren": {}}
        with mock.patch.object(charakter, "laden", return_value=d):
            prompt, seed = GR.bild_prompt("Anna", "She sits on a roof at sunset.")
        self.assertTrue(prompt.startswith("An adult woman with red hair."))
        self.assertIn("She sits on a roof at sunset.", prompt)
        self.assertEqual(seed, 42)
        with mock.patch.object(charakter, "laden", return_value=None), self.assertRaises(ValueError):
            GR.bild_prompt("Anna", "x")
        with self.assertRaises(ValueError):
            GR.bild_prompt("Anna", "  ")

    def test_bild_landet_bei_der_malerin(self):
        fremd = self.tmp / "Bea" / "Bilder"
        fremd.mkdir(parents=True)
        (fremd / "b.png").write_bytes(b"x")
        neu = Path(GR.bild_ablegen(str(fremd / "b.png"), "Anna"))
        self.assertEqual(neu.parent, self.tmp / "Anna" / "Bilder")
        self.assertTrue(neu.name.startswith("Anna_gruppe_") and neu.is_file())
        self.assertEqual(GR.bild_ablegen(str(neu), "Anna"), str(neu))                 # schon richtig: bleibt

    def test_erlebnis_und_protokoll(self):
        import erlebnisse
        verlauf = [{"wer": "user", "text": "Was machen wir?", "nutzer": True, "zeit": 1000.0},
                   {"wer": "Anna", "text": "Party!", "zeit": 1001.0}]
        self.assertTrue(GR.erinnern("Anna", verlauf, "Party!", ["Anna", "Bea"]))
        e = erlebnisse.lesen("Anna")[-1]
        self.assertEqual((e["wo"], e["frage"], e["antwort"], e["mit"]), ("gruppe", "user: Was machen wir?", "Party!", "Bea"))
        self.assertIn("👥 In der Gruppenrunde mit Bea", erlebnisse.zeile(e, e["zeit"]))
        self.assertFalse(GR.erinnern("Anna", verlauf, "", ["Anna", "Bea"]))
        # Hinweise (ohne Absender) zwischen den Beiträgen: das Erlebnis antwortet auf den letzten echten Beitrag
        mit_hinweis = [*verlauf, {"art": "hinweis", "text": "🎨 eins je Runde reicht.", "zeit": 1002.0},
                       {"wer": "Bea", "text": "Ich bin dabei!", "zeit": 1003.0}]
        self.assertTrue(GR.erinnern("Bea", mit_hinweis, "Ich bin dabei!", ["Anna", "Bea"]))
        self.assertEqual(erlebnisse.lesen("Bea")[-1]["frage"], "Anna: Party!")
        dateien = GR.protokoll_speichern(verlauf, ["Anna", "Bea"], 1000.0)
        self.assertEqual([d.parent.name for d in dateien], ["Gespraeche", "Gespraeche"])
        text = dateien[1].read_text(encoding="utf-8")
        self.assertIn("**Dabei:** Anna, Bea", text)
        self.assertIn("Party!", text)

    def test_terminal_sieht_gruppen_erlebnisse(self):
        import erlebnisse
        erlebnisse.eintragen("gruppe", "Bea: Hallo", "Hi Bea!", mit="Bea", name="Anna")
        with mock.patch.object(erlebnisse, "_ort", return_value="terminal"), \
                mock.patch.object(erlebnisse, "ins_gedaechtnis", return_value=0):
            block = erlebnisse.fuer_runde(True, name="Anna")
        self.assertIn("Gruppenrunden", block)
        self.assertIn("„Hi Bea!“", block)


class _Bruecke:
    def __init__(self, loop, handlers, **_):
        self.handlers, self.ereignisse = handlers, []

    def senden(self, ev):
        self.ereignisse.append(ev)

    def verbunden(self):
        return True


class Sitzung(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import gui_bruecke
        import hintergrund
        import imagegen

        import main
        self.antworten: dict[str, list[str]] = {}
        self.anfragen: list[tuple[str, str]] = []
        self.gemalt = []
        self.erinnert = []

        async def ask_once(prompt, system):
            name = re.match(r"Du bist (\w+)\.", system).group(1)
            self.anfragen.append((name, prompt))
            await asyncio.sleep(0)
            liste = self.antworten.get(name) or []
            return liste.pop(0) if liste else GR.STILL

        def paint(prompt, **kw):
            self.gemalt.append((prompt, kw))
            return "C:/x/bild.png"
        for p in (mock.patch.object(gui_bruecke, "GuiBruecke", _Bruecke),
                  mock.patch.object(PS, "list_all", side_effect=_figuren),
                  mock.patch.object(PS, "nutzername", return_value="user"),
                  mock.patch.object(GR, "portraet", return_value=""),
                  mock.patch.object(GR, "aussehen", return_value=""),
                  mock.patch.object(GR, "_sprechweise", return_value=""),
                  mock.patch.object(GR, "erinnern", side_effect=lambda n, v, t, a: self.erinnert.append((n, t))),
                  mock.patch.object(GR, "protokoll_speichern", return_value=[]),
                  mock.patch.object(GR, "bild_prompt", side_effect=lambda n, s: (f"KERN {n}. {s}", 7)),
                  mock.patch.object(GR, "bild_ablegen", side_effect=lambda p, n: p),
                  mock.patch.object(hintergrund, "sperre", return_value=""),
                  mock.patch.object(imagegen, "paint", side_effect=paint)):
            p.start()
            self.addCleanup(p.stop)
        self.bruecke = await main.start_gruppe(NS(backend=NS(ask_once=ask_once)))
        self.h = self.bruecke.handlers

    async def fertig(self):
        """Wartet, bis eine weitere Runde zu Ende ist (zählt die „läuft nicht mehr“-Meldungen)."""
        self.beendet = getattr(self, "beendet", 0) + 1
        for _ in range(500):
            if sum(1 for e in self.bruecke.ereignisse if e["t"] == "laeuft" and e["an"] is False) >= self.beendet:
                return
            await asyncio.sleep(0.01)
        self.fail("Runde endet nicht")

    def beitraege(self):
        return [(e["wer"], e["text"] or e["bild"]) for e in self.bruecke.ereignisse if e["t"] == "beitrag"
                and not e["hinweis"]]

    async def test_begruessen_antworten_und_nachfrage(self):
        self.h["start"]({})
        auswahl = [e for e in self.bruecke.ereignisse if e["t"] == "auswahl"][-1]
        self.assertEqual([p["name"] for p in auswahl["liste"]], ["Anna", "Bea", "Cleo", "Dora", "Emil"])
        self.antworten = {"Anna": ["Hey!", "Party! @Bea kommst du mit?"], "Bea": ["Hallo zusammen.", "Klar, Anna!"],
                          "Cleo": ["Moin.", "@Anna echt jetzt?"]}
        self.antworten["Anna"].append("Ja, echt!")
        self.h["beginnen"]({"teilnehmer": ["a", "b", "c"], "thema": ""})
        await self.fertig()
        self.assertEqual(self.beitraege(), [("Anna", "Hey!"), ("Bea", "Hallo zusammen."), ("Cleo", "Moin.")])
        self.assertIn("Die Runde beginnt gerade", self.anfragen[0][1])
        self.h["nachricht"]({"text": "Was machen wir heute, @Anna?"})
        await self.fertig()
        # Anna zuerst (angesprochen), dann Bea und Cleo; Cleos @Anna bekommt noch eine Antwort
        self.assertEqual(self.beitraege()[3:], [("user", "Was machen wir heute, @Anna?"),
                                                ("Anna", "Party! @Bea kommst du mit?"), ("Bea", "Klar, Anna!"),
                                                ("Cleo", "@Anna echt jetzt?"), ("Anna", "Ja, echt!")])
        self.assertEqual([n for n, _ in self.anfragen[3:]], ["Anna", "Bea", "Cleo", "Anna"])
        self.assertIn(("Anna", "Hey!"), self.erinnert)

    async def test_passen_rolle_und_malen(self):
        self.h["beginnen"]({"teilnehmer": ["a", "b"], "thema": "Wir planen ein Fest"})
        await self.fertig()
        self.assertEqual(self.beitraege()[0], ("user", "Wir planen ein Fest"))
        self.antworten = {"Anna": ['Ich hab Ideen!\n```aktion\n{"tool": "rolle", "rolle": "ideen"}\n```',
                                   'So sehen wir aus:\n```aktion\n{"tool": "malen", "szene": "She dances", "mit": "@bea"}\n```']}
        self.h["passen"]({})
        await self.fertig()
        self.assertEqual(len(self.anfragen), 2 + GR.PASSEN_ZUEGE)
        self.assertIn("er hat gepasst", self.anfragen[-1][1])
        teilnehmer = [e for e in self.bruecke.ereignisse if e["t"] == "teilnehmer"][-1]["liste"]
        self.assertEqual(teilnehmer[0]["rolle"], "💡 Ideen")
        self.assertEqual(self.gemalt, [("KERN Anna. She dances", {"seed": 7, "kern_von": "Anna"})])
        bild = [e for e in self.bruecke.ereignisse if e["t"] == "beitrag" and e["bild"]][-1]
        self.assertEqual((bild["wer"], bild["mit"]), ("Anna", "Bea"))
        self.h["rolle"]({"name": "Bea", "rolle": "kritik"})
        self.assertEqual([e for e in self.bruecke.ereignisse if e["t"] == "teilnehmer"][-1]["liste"][1]["rolle"],
                         "🤔 Kritik")

    async def test_grenzen(self):
        self.h["beginnen"]({"teilnehmer": ["a"]})
        self.assertIn("2 bis 4", self.bruecke.ereignisse[-1]["text"])
        self.h["nachricht"]({"text": "ohne Runde"})                        # noch keine Runde: nichts passiert
        self.assertEqual(self.beitraege(), [])
        self.h["beginnen"]({"teilnehmer": ["a", "b"]})
        await self.fertig()
        self.h["nachricht"]({"text": "x" * 5000})
        await self.fertig()
        nutzer = [e for e in self.bruecke.ereignisse if e["t"] == "beitrag" and e["nutzer"]][-1]
        self.assertEqual(len(nutzer["text"]), GR.NACHRICHT_MAX)

    async def test_stopp_haelt_die_runde_an(self):
        haelt = asyncio.Event()

        async def langsam(prompt, system):
            await haelt.wait()
            return "zu spät"
        import main
        b2 = await main.start_gruppe(NS(backend=NS(ask_once=langsam)))
        b2.handlers["beginnen"]({"teilnehmer": ["a", "b"]})
        for _ in range(100):
            if any(e["t"] == "schreibt" and e["name"] for e in b2.ereignisse):
                break
            await asyncio.sleep(0.01)
        b2.handlers["nachricht"]({"text": "noch eins"})                    # läuft schon: wird abgewiesen
        self.assertIn("redet gerade", b2.ereignisse[-1]["text"])
        b2.handlers["stopp"]({})
        for _ in range(200):
            if [e["an"] for e in b2.ereignisse if e["t"] == "laeuft"][-1:] == [False]:
                break
            await asyncio.sleep(0.01)
        texte = [e.get("text") for e in b2.ereignisse if e["t"] == "beitrag"]
        self.assertIn("⏹ Angehalten.", texte)
        self.assertNotIn("zu spät", texte)


class Fenster(unittest.TestCase):
    def setUp(self):
        import gruppe_quick as GQ
        from PySide6.QtWidgets import QApplication
        self.app = QApplication.instance() or QApplication([])
        self.GQ = GQ
        self.f, self.warnungen = GQ.fenster_bauen(None)
        self.gesendet = []
        self.b = self.f.bruecke
        self.b.senden = self.gesendet.append
        self.addCleanup(self.f.deleteLater)
        self.addCleanup(self.f.close)

    def test_qml_ohne_warnung(self):
        self.assertEqual(self.warnungen, [])

    def test_wahl_und_start(self):
        self.b.ereignis({"t": "auswahl", "liste": [{"key": k, "name": n, "kurz": "", "bild": ""}
                                                   for k, n in zip("abcde", "ABCDE")], "modell": True})
        for k in "abcde":
            self.b.waehlen(k)
        self.assertEqual(self.b.gewaehlt, list("abcd"))                       # höchstens vier
        self.b.waehlen("b")
        self.assertEqual(self.b.stand["liste"][2]["platz"], 2)
        self.b.beginnen("  Thema  ")
        self.assertEqual(self.gesendet[-1], {"op": "beginnen", "teilnehmer": ["a", "c", "d"], "thema": "Thema"})

    def test_beitraege_haengen_sich_an(self):
        from PySide6.QtCore import QObject
        leeren = []
        self.b.verlaufLeeren.connect(lambda: leeren.append(1))
        self.b.ereignis({"t": "runde", "teilnehmer": [{"name": "A", "bild": "", "rolle": ""},
                                                       {"name": "B", "bild": "", "rolle": ""}]})
        self.assertEqual((self.b.stand["phase"], leeren), ("runde", [1]))
        for i in range(3):
            self.b.ereignis({"t": "beitrag", "wer": "B", "text": f"t{i}", "zeit": "", "nutzer": False,
                             "hinweis": False, "bild": "", "mit": "", "portraet": ""})
        self.app.processEvents()
        modell = self.f.ansicht.rootObject().findChild(QObject, "beitraege")
        self.assertEqual(modell.property("count"), 3)
        self.assertEqual(self.b.stand["teilnehmer"][1]["farbe"], self.GQ.FARBEN[1])

    def test_senden_passen_stopp(self):
        self.b.schreiben("  hallo  ")
        self.b.ereignis({"t": "laeuft", "an": True})
        self.b.schreiben("nicht jetzt")
        self.b.passen()
        self.b.stoppen()
        self.b.ereignis({"t": "laeuft", "an": False})
        self.b.passen()
        self.b.rolle("A", "plan")
        self.assertEqual(self.gesendet, [{"op": "nachricht", "text": "hallo"}, {"op": "stopp"}, {"op": "passen"},
                                         {"op": "rolle", "name": "A", "rolle": "plan"}])

    def test_neue_runde(self):
        self.b.ereignis({"t": "runde", "teilnehmer": [{"name": "A"}, {"name": "B"}]})
        self.b.neu()
        self.assertEqual((self.b.stand["phase"], self.gesendet[-1]), ("auswahl", {"op": "start"}))


class Befehl(unittest.TestCase):
    def test_befehl_hilfe_und_start(self):
        import commands as C
        self.assertIn("/gruppe", C.menue_befehle())
        self.assertIn("Passen", C.hilfe_fuer_ki("/gruppe"))
        quelle = (ROOT / "Hauptprogramm" / "main_start.py").read_text(encoding="utf-8")
        self.assertIn('if "--gruppe" in sys.argv:', quelle)
        self.assertIn('gui_oeffnen(GRUPPE_BRUECKE, "--gruppe")', (ROOT / "Hauptprogramm" / "main_befehle.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
