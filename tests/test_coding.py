"""Offline-Tests für den Coding-Assistenten (core/coding.py + Anbindung).

python -m unittest discover -s tests -p test_coding.py
"""

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    sys.path.insert(0, str(ROOT / sub))

import config        # noqa: E402
import coding        # noqa: E402
import modes         # noqa: E402

LISTE = {
    "aktion": "anlegen",
    "ziel": "Kleines Notiz-Tool",
    "muss": ["startet mit start.bat"],
    "nicht": ["keine Cloud"],
    "recherche": "nicht nötig",
    "punkte": [
        {"text": "venv anlegen", "pruefung": "Python im venv läuft",
         "befehl": "venv\\Scripts\\python.exe --version", "erwartet": "Python 3"},
        {"text": "README schreiben", "pruefung": "README beschreibt den Start"},
    ],
}


def befehl_ok(ausgabe="Python 3.12.1"):
    return lambda cmd: (True, ausgabe)


def befehl_fehler(cmd):
    return False, "Befehl fehlgeschlagen (Exitcode 1)."


class CodingBasis(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.projekt = Path(self._tmp.name) / "notiztool"
        self._daten = {}
        self._p = [mock.patch.object(config, "load", lambda: dict(self._daten)),
                   mock.patch.object(config, "update", self._update)]
        for p in self._p:
            p.start()
        modes.set_mode("normal")

    def _update(self, **kw):
        self._daten.update(kw)

    def tearDown(self):
        for p in self._p:
            p.stop()
        modes.set_mode("normal")
        self._tmp.cleanup()

    def starten_und_anlegen(self):
        coding.starten(str(self.projekt), "Notiz-Tool bauen")
        coding.ausfuehren(dict(LISTE), befehl_ok())
        return coding.laden()


class StartenUndBeenden(CodingBasis):
    def test_am_anfang_aus(self):
        self.assertFalse(coding.aktiv())
        self.assertEqual(coding.prompt_hinweis(), "")
        self.assertEqual(coding.status_text(), "")

    def test_starten_auch_wenn_ordner_noch_fehlt(self):
        erg = coding.starten(str(self.projekt), "x")
        self.assertTrue(coding.aktiv())
        self.assertEqual(coding.projekt(), self.projekt.resolve())
        self.assertFalse(self.projekt.exists())          # angelegt wird erst mit der Liste
        self.assertIsNone(erg["liste"])

    def test_sammelordner_und_laufwerk_abgelehnt(self):
        with self.assertRaises(ValueError):
            coding.starten(str(Path.home() / "Desktop"))
        with self.assertRaises(ValueError):
            coding.starten(Path(self._tmp.name).anchor)
        with self.assertRaises(ValueError):
            coding.starten("")

    def test_beenden_laesst_ablage_liegen(self):
        self.starten_und_anlegen()
        alt = coding.beenden()
        self.assertFalse(coding.aktiv())
        self.assertEqual(alt, self.projekt.resolve())
        self.assertTrue((self.projekt / ".nemicli" / "todo.json").exists())

    def test_neustart_findet_bestehende_liste(self):
        self.starten_und_anlegen()
        coding.beenden()
        erg = coding.starten(str(self.projekt))
        self.assertIsNotNone(erg["liste"])

    def test_ende_ansage(self):
        for text in ("Coding aus", "mach bitte coding aus", "Coding-Assistent beenden",
                     "stopp den coding modus", "beende coding"):
            self.assertTrue(coding.ist_ende_ansage(text), text)
        for text in ("wir coden heute aus Spaß", "Coding ausprobieren", "leg ein venv an"):
            self.assertFalse(coding.ist_ende_ansage(text), text)


class Liste(CodingBasis):
    def test_anlegen_schreibt_ablage(self):
        daten = self.starten_und_anlegen()
        ablage = self.projekt / ".nemicli"
        for name in ("todo.json", "Todo.md", "Auftrag.md"):
            self.assertTrue((ablage / name).exists(), name)
        self.assertEqual([p["status"] for p in daten["punkte"]], ["offen", "offen"])
        self.assertIn("keine Cloud", (ablage / "Auftrag.md").read_text(encoding="utf-8"))

    def test_anlegen_braucht_pruefkriterium(self):
        coding.starten(str(self.projekt))
        kaputt = dict(LISTE, punkte=[{"text": "irgendwas"}])
        with self.assertRaisesRegex(ValueError, "pruefung"):
            coding.ausfuehren(kaputt, befehl_ok())
        with self.assertRaisesRegex(ValueError, "ziel"):
            coding.ausfuehren(dict(LISTE, ziel=""), befehl_ok())

    def test_ohne_start_keine_liste(self):
        with self.assertRaises(ValueError):
            coding.ausfuehren(dict(LISTE), befehl_ok())

    def test_nur_ein_punkt_in_arbeit(self):
        self.starten_und_anlegen()
        coding.ausfuehren({"aktion": "arbeiten", "nr": 1}, befehl_ok())
        coding.ausfuehren({"aktion": "arbeiten", "nr": 2}, befehl_ok())
        self.assertEqual(coding.laden()["aktuell"], 2)

    def test_frage_macht_orange_und_blockiert(self):
        self.starten_und_anlegen()
        coding.ausfuehren({"aktion": "arbeiten", "nr": 1}, befehl_ok())
        coding.ausfuehren({"aktion": "frage", "nr": 1, "frage": "Welche Python-Version?"}, befehl_ok())
        daten = coding.laden()
        self.assertEqual(daten["punkte"][0]["status"], "frage")
        self.assertIsNone(daten["aktuell"])
        with self.assertRaises(ValueError):
            coding.ausfuehren({"aktion": "arbeiten", "nr": 1}, befehl_ok())
        coding.ausfuehren({"aktion": "geklaert", "nr": 1, "antwort": "3.12"}, befehl_ok())
        self.assertEqual(coding.laden()["punkte"][0]["status"], "offen")

    def test_neu_haengt_an(self):
        self.starten_und_anlegen()
        coding.ausfuehren({"aktion": "neu", "text": "Aufräumen", "pruefung": "keine alten Dateien"},
                          befehl_ok())
        self.assertEqual(coding.laden()["punkte"][-1]["nr"], 3)

    def test_streichen_braucht_grund_und_zaehlt_nicht(self):
        self.starten_und_anlegen()
        with self.assertRaises(ValueError):
            coding.ausfuehren({"aktion": "streichen", "nr": 2}, befehl_ok())
        coding.ausfuehren({"aktion": "streichen", "nr": 2, "grund": "nicht gebraucht"}, befehl_ok())
        self.assertEqual(coding.zaehlen(coding.laden()), (0, 1))


class Gruen(CodingBasis):
    """Grün setzt nur der Prüfbefehl oder der Nutzer – nie die KI."""

    def test_pruefbefehl_erfolgreich(self):
        self.starten_und_anlegen()
        coding.ausfuehren({"aktion": "arbeiten", "nr": 1}, befehl_ok())
        text = coding.ausfuehren({"aktion": "pruefen", "nr": 1}, befehl_ok())
        self.assertIn("🟢", text)
        daten = coding.laden()
        self.assertEqual(daten["punkte"][0]["status"], "fertig")
        self.assertIsNone(daten["aktuell"])
        self.assertIn("Prüfbefehl", daten["punkte"][0]["geprueft"])

    def test_pruefbefehl_fehlgeschlagen_bleibt_rot(self):
        self.starten_und_anlegen()
        text = coding.ausfuehren({"aktion": "pruefen", "nr": 1}, befehl_fehler)
        self.assertIn("NICHT bestanden", text)
        self.assertEqual(coding.laden()["punkte"][0]["status"], "offen")

    def test_erwarteter_text_fehlt_bleibt_rot(self):
        self.starten_und_anlegen()
        text = coding.ausfuehren({"aktion": "pruefen", "nr": 1}, befehl_ok("kein Python hier"))
        self.assertIn("erwarteter Text", text)
        self.assertEqual(coding.laden()["punkte"][0]["status"], "offen")

    def test_aendern_macht_wieder_rot(self):
        self.starten_und_anlegen()
        coding.ausfuehren({"aktion": "pruefen", "nr": 1}, befehl_ok())
        coding.ausfuehren({"aktion": "aendern", "nr": 1, "befehl": "echo ok"}, befehl_ok())
        self.assertEqual(coding.laden()["punkte"][0]["status"], "offen")

    def test_kein_feld_setzt_status_direkt(self):
        self.starten_und_anlegen()
        coding.ausfuehren({"aktion": "aendern", "nr": 2, "status": "fertig", "text": "x"}, befehl_ok())
        self.assertEqual(coding.laden()["punkte"][1]["status"], "offen")
        with self.assertRaises(ValueError):
            coding.ausfuehren({"aktion": "fertig", "nr": 2}, befehl_ok())

    def test_fortschritt_aendert_marke(self):
        self.starten_und_anlegen()
        vorher = coding.marke()
        coding.ausfuehren({"aktion": "arbeiten", "nr": 1}, befehl_ok())
        mitte = coding.marke()
        coding.ausfuehren({"aktion": "pruefen", "nr": 1}, befehl_ok())
        self.assertNotEqual(vorher, mitte)
        self.assertNotEqual(mitte, coding.marke())


class Freigabe(CodingBasis):
    """Liste abnicken und Prüfen ohne Befehl fragt in JEDEM Modus."""

    def setUp(self):
        super().setUp()
        import actions
        import sicherheit
        self.actions, self.sicherheit = actions, sicherheit
        self.starten_und_anlegen()

    def urteil(self, act):
        return modes.decide(act, self.actions.needs_confirm(act))

    def test_werkzeuge_registriert(self):
        self.assertIn("coding_start", self.actions.ACTIONS)
        self.assertIn("todo", self.actions.ACTIONS)

    def test_auto_fragt_trotzdem_bei_liste_und_nutzerpruefung(self):
        config.update(**{coding.FREIGABE_SCHALTER: "vorsicht"})
        for modus in ("normal", "auto", "autoan"):
            modes.set_mode(modus)
            self.assertEqual(self.urteil(dict(LISTE, tool="todo")), "ask", modus)
            self.assertEqual(self.urteil({"tool": "todo", "aktion": "pruefen", "nr": 2}), "ask", modus)
            self.assertEqual(self.urteil({"tool": "todo", "aktion": "streichen", "nr": 2,
                                          "grund": "x"}), "ask", modus)

    def test_frei_legt_die_liste_selbst_fest_gruen_ohne_pruefung_bleibt_beim_nutzer(self):
        config.update(**{coding.FREIGABE_SCHALTER: "frei"})
        for modus in ("normal", "auto"):
            modes.set_mode(modus)
            self.assertEqual(self.urteil(dict(LISTE, tool="todo")), "run", modus)
            self.assertEqual(self.urteil({"tool": "todo", "aktion": "streichen", "nr": 2, "grund": "x"}), "run")
            self.assertEqual(self.urteil({"tool": "todo", "aktion": "pruefen", "nr": 2}), "ask", modus)

    def test_arbeiten_laeuft_ohne_frage(self):
        modes.set_mode("normal")
        self.assertEqual(self.urteil({"tool": "todo", "aktion": "arbeiten", "nr": 1}), "run")
        self.assertEqual(self.urteil({"tool": "coding_start", "projekt": str(self.projekt)}), "run")

    def test_pruefbefehl_folgt_den_regeln_von_befehl(self):
        act = {"tool": "todo", "aktion": "pruefen", "nr": 1}
        befehl = {"tool": "befehl", "befehl": LISTE["punkte"][0]["befehl"]}
        for modus in ("normal", "auto"):
            modes.set_mode(modus)
            self.assertEqual(self.urteil(act), self.urteil(befehl), modus)
        self.assertEqual(self.sicherheit.stufe(act), self.sicherheit.stufe(befehl))

    def test_nie_immer_erlauben(self):
        for act in (dict(LISTE, tool="todo"), {"tool": "todo", "aktion": "pruefen", "nr": 2},
                    {"tool": "todo", "aktion": "pruefen", "nr": 1}):
            keys = [k for k, _ in self.sicherheit.optionen(act)]
            self.assertNotIn("always", keys)

    def test_lesemodus_sperrt(self):
        modes.set_mode("lesen")
        self.assertEqual(self.urteil({"tool": "todo", "aktion": "arbeiten", "nr": 1}), "block")

    def test_beschreibung_zeigt_ganze_liste(self):
        text = self.actions.describe(dict(LISTE, tool="todo"))
        self.assertIn("venv anlegen", text)
        self.assertIn("README schreiben", text)

    def test_helfer_duerfen_die_liste_nicht_fuehren(self):
        import subagents
        self.assertIn("todo", subagents._VERBOTEN)
        self.assertIn("coding_start", subagents._VERBOTEN)


class PromptUndAnzeige(CodingBasis):
    def test_prompt_zeigt_weg_und_stand(self):
        self.starten_und_anlegen()
        block = coding.prompt_hinweis()
        self.assertIn("Coding-Assistent ist AN", block)
        self.assertIn("venv anlegen", block)
        self.assertIn("Abweichung vom Auftrag", block)

    def test_prompt_ohne_liste_nennt_aufgabe(self):
        coding.starten(str(self.projekt), "Notiz-Tool bauen")
        self.assertIn("Notiz-Tool bauen", coding.prompt_hinweis())

    def test_alles_gruen_verlangt_abschluss(self):
        self.starten_und_anlegen()
        coding.ausfuehren({"aktion": "pruefen", "nr": 1}, befehl_ok())
        coding.ausfuehren({"aktion": "pruefen", "nr": 2}, befehl_ok())   # Nutzer hat bestätigt
        self.assertTrue(coding.fertig(coding.laden()))
        self.assertIn("Abschluss-Bericht", coding.prompt_hinweis())

    def test_systemprompt_kennt_werkzeuge_und_block(self):
        import persona
        self.starten_und_anlegen()
        text = persona.build_system_prompt()
        self.assertIn("coding_start       Felder", text)
        import gesetzbuch                                        # dahinter nur noch der Nachspann des Gesetzbuchs
        self.assertTrue(text.removesuffix(gesetzbuch.nachspann()).rstrip().endswith(coding.prompt_hinweis().rstrip()))

    def test_todo_panel_rendert(self):
        import ui
        from rich.console import Console
        self.starten_und_anlegen()
        coding.ausfuehren({"aktion": "frage", "nr": 2, "frage": "Englisch oder Deutsch?"}, befehl_ok())
        con = Console(width=100, record=True, color_system=None, file=io.StringIO())
        con.print(ui.todo_panel(coding.laden()))
        out = con.export_text()
        self.assertIn("Todo · 0/2 geprüft", out)
        self.assertIn("Englisch oder Deutsch?", out)

    def test_status_text(self):
        self.starten_und_anlegen()
        self.assertEqual(coding.status_text(), "Coding · notiztool · 0/2 · 🚀 frei")

    def test_todo_json_ist_lesbar(self):
        self.starten_und_anlegen()
        roh = json.loads((self.projekt / ".nemicli" / "todo.json").read_text(encoding="utf-8"))
        self.assertEqual(roh["ziel"], "Kleines Notiz-Tool")


class ProjektGrenze(CodingBasis):
    """Dateiaktionen außerhalb des Projekts fragen – in jedem Modus, auch Auto."""

    def setUp(self):
        super().setUp()
        import actions
        self.actions = actions
        self.draussen = Path(self._tmp.name) / "anderes"
        actions.reset_taint()                       # keine Netz-Marke aus einem früheren Test
        coding.starten(str(self.projekt))
        self.projekt.mkdir()

    def urteil(self, tool, pfad, modus):
        modes.set_mode(modus)
        act = {"tool": tool, "pfad": str(pfad), "inhalt": ""}
        return modes.decide(act, self.actions.needs_confirm(act))

    def test_drin_und_draussen(self):
        self.assertTrue(coding.drin(self.projekt))
        self.assertTrue(coding.drin(self.projekt / "src" / "a.py"))
        self.assertFalse(coding.drin(self.draussen / "a.py"))
        self.assertFalse(coding.drin(str(self.projekt) + "2"))
        coding.beenden()
        self.assertTrue(coding.drin(self.draussen / "a.py"))

    def test_im_projekt_wie_immer(self):
        self.assertEqual(self.urteil("datei_lesen", self.projekt / "a.py", "auto"), "run")
        self.assertEqual(self.urteil("datei_schreiben", self.projekt / "a.py", "auto"), "run")

    def test_draussen_fragt_auch_im_auto_modus(self):
        for modus in ("normal", "auto", "lesen"):
            self.assertEqual(self.urteil("datei_lesen", self.draussen / "a.py", modus), "ask", modus)
        self.assertEqual(self.urteil("datei_schreiben", self.draussen / "a.py", "auto"), "ask")
        self.assertEqual(self.urteil("datei_schreiben", self.draussen / "a.py", "lesen"), "block")

    def test_ohne_assistent_keine_grenze(self):
        coding.beenden()
        self.assertEqual(self.urteil("datei_lesen", self.draussen / "a.py", "auto"), "run")

    def test_projektnotiz_landet_im_projekt(self):
        with mock.patch.object(self.actions.memory, "remember") as merken:
            r = self.actions._merken({"text": "Port 8080 ist belegt, Server nimmt 8090.",
                                      "art": "projektnotiz"})
        merken.assert_not_called()
        self.assertIn("Projekt-Gedächtnis", str(r))
        text = (self.projekt / ".nemicli" / "memory.md").read_text(encoding="utf-8")
        self.assertIn("Port 8080 ist belegt", text)
        self.assertRegex(text, r"## \d\d\.\d\d\.\d{4}, \d\d:\d\d")

    def test_andere_arten_bleiben_im_gedaechtnis(self):
        with mock.patch.object(self.actions.memory, "remember", return_value=None) as merken:
            self.actions._merken({"text": "Mag knappe Antworten.", "art": "vorliebe"})
        merken.assert_called_once()
        self.assertFalse((self.projekt / ".nemicli" / "memory.md").exists())

    def test_projektnotiz_ohne_assistent_abgelehnt(self):
        coding.beenden()
        r = self.actions._merken({"text": "Port 8090.", "art": "projektnotiz"})
        self.assertIs(r.ok, False)

    def test_prompt_nennt_grenze_und_projektnotiz(self):
        text = coding.prompt_hinweis()
        self.assertIn("Freigabe", text)
        self.assertIn("projektnotiz", text)


WEB = dict(LISTE, punkte=[
    {"text": "chat.html anlegen", "pruefung": "Seite rendert",
     "befehl": "if (Test-Path chat.html) { 'vorhanden' } else { exit 1 }", "erwartet": "vorhanden"},
    {"text": "agenten.js anlegen", "pruefung": "Konsole ohne Fehler", "seite": "chat.html"},
    {"text": "changelog", "pruefung": "Abschnitt Sicherheit",
     "befehl": "if ((Test-Path changelog.md) -and (Select-String -Path changelog.md -Pattern 'Sicherheit' -Quiet)) "
               "{ 'ok' } else { exit 1 }"},
])


class Ungeprueft(CodingBasis):
    """Ein Punkt, der bearbeitet, aber nie geprüft wurde, fällt auf."""

    def test_wechsel_warnt_vor_ungeprueftem_punkt(self):
        self.starten_und_anlegen()
        coding.ausfuehren({"aktion": "arbeiten", "nr": 1}, befehl_ok())
        text = coding.ausfuehren({"aktion": "arbeiten", "nr": 2}, befehl_ok())
        self.assertIn("Punkt 1 war in Arbeit und ist noch nicht geprüft", text)
        self.assertIn("bearbeitet, nie geprüft", coding.text_fuer_modell(coding.laden()))

    def test_kein_hinweis_nach_pruefung(self):
        self.starten_und_anlegen()
        coding.ausfuehren({"aktion": "arbeiten", "nr": 1}, befehl_ok())
        coding.ausfuehren({"aktion": "pruefen", "nr": 1}, befehl_ok())
        self.assertNotIn("⚠", coding.ausfuehren({"aktion": "arbeiten", "nr": 2}, befehl_ok()))

    def test_gruen_nennt_den_rest(self):
        coding.starten(str(self.projekt))
        coding.ausfuehren(dict(LISTE, punkte=LISTE["punkte"] + [{"text": "c", "pruefung": "c", "befehl": "echo c"}]),
                          befehl_ok())
        coding.ausfuehren({"aktion": "arbeiten", "nr": 2}, befehl_ok())
        coding.ausfuehren({"aktion": "arbeiten", "nr": 3}, befehl_ok())
        text = coding.ausfuehren({"aktion": "pruefen", "nr": 3}, befehl_ok())
        self.assertIn("Noch offen: 1, 2.", text)
        self.assertIn("nie geprüft: 2", text)
        coding.ausfuehren({"aktion": "pruefen", "nr": 1}, befehl_ok())
        self.assertIn("Alle Punkte geprüft", coding.ausfuehren({"aktion": "pruefen", "nr": 2}, befehl_ok()))


class SeitenPruefung(CodingBasis):
    """Feld `seite`: grün nur, wenn die Seite ohne Konsolenfehler und fehlende Dateien lädt."""

    def setUp(self):
        super().setUp()
        coding.starten(str(self.projekt))
        self.anlegen_text = coding.ausfuehren(dict(WEB), befehl_ok("vorhanden"))

    def test_nur_vorhanden_erkannt(self):
        self.assertTrue(coding.nur_vorhanden(WEB["punkte"][0]["befehl"]))
        self.assertTrue(coding.nur_vorhanden("Test-Path 'a b.js'"))
        self.assertFalse(coding.nur_vorhanden(WEB["punkte"][2]["befehl"]))
        self.assertFalse(coding.nur_vorhanden("venv\\Scripts\\python.exe -m pytest"))
        self.assertFalse(coding.nur_vorhanden(""))
        # Dateigröße ist genauso schwach wie „vorhanden“
        self.assertTrue(coding.nur_vorhanden("if ((Test-Path 'style.css') -and ((Get-Item 'style.css').Length -gt "
                                             "1024)) { 'OK' } else { 'FEHLT'; exit 1 }"))
        self.assertTrue(coding.nur_vorhanden("if ((Get-Item galerie.js).Length -ge 2KB) { 'OK' }"))
        self.assertFalse(coding.nur_vorhanden("if ((Get-Content 'start.bat' -Raw) -match 'server') { 'OK' }"))
        self.assertIn("⚠ Punkt 1:", self.anlegen_text)
        self.assertIn("(prüft nur: Datei vorhanden)", coding.text_fuer_modell(coding.laden()))

    def test_seite_entscheidet(self):
        with mock.patch("seite.pruefen", return_value=(False, "1 Fehler in der Konsole")) as p:
            text = coding.ausfuehren({"aktion": "pruefen", "nr": 2}, befehl_ok())
        self.assertIn("NICHT bestanden", text)
        self.assertEqual(str(self.projekt.resolve() / "chat.html"), str(Path(p.call_args[0][0]).resolve()))
        with mock.patch("seite.pruefen", return_value=(True, "keine Fehler")):
            text = coding.ausfuehren({"aktion": "pruefen", "nr": 2}, befehl_ok())
        self.assertIn("🟢", text)
        self.assertIn("Seite", coding.laden()["punkte"][1]["geprueft"])

    def test_befehl_und_seite_muessen_beide(self):
        coding.ausfuehren({"aktion": "aendern", "nr": 1, "seite": "chat.html"}, befehl_ok())
        with mock.patch("seite.pruefen", return_value=(False, "Datei fehlt")):
            self.assertIn("NICHT", coding.ausfuehren({"aktion": "pruefen", "nr": 1}, befehl_ok("vorhanden")))
        with mock.patch("seite.pruefen") as p:
            self.assertIn("NICHT", coding.ausfuehren({"aktion": "pruefen", "nr": 1}, befehl_fehler))
        p.assert_not_called()

    def test_seite_ausserhalb_abgelehnt(self):
        coding.ausfuehren({"aktion": "aendern", "nr": 2, "seite": "..\\fremd.html"}, befehl_ok())
        with mock.patch("seite.pruefen") as p:
            self.assertIn("nicht im Projektordner", coding.ausfuehren({"aktion": "pruefen", "nr": 2}, befehl_ok()))
        p.assert_not_called()

    def test_nur_seite_laeuft_ohne_rueckfrage(self):
        import actions
        act = {"tool": "todo", "aktion": "pruefen", "nr": 2}
        for modus in ("normal", "auto"):
            modes.set_mode(modus)
            self.assertEqual("run", modes.decide(act, actions.needs_confirm(act)), modus)
        self.assertIn("Seite: chat.html", actions.describe(act))


class Befehle(unittest.TestCase):
    def test_code_befehle_registriert(self):
        from commands import COMMAND_LIST
        namen = [c.name for c in COMMAND_LIST]
        self.assertIn("/code", namen)
        self.assertIn("/codeend", namen)
        self.assertNotIn("/workspace", namen)


class TodoOhneCodingTests(unittest.TestCase):
    def test_falsch_benutzt_ist_eine_antwort_kein_programmfehler(self):
        import actions
        with mock.patch.object(coding, "aktiv", return_value=False):
            res = actions._todo({"aktion": "anlegen", "punkte": ["a", "b"]})
        self.assertFalse(res.ok)
        self.assertIn("coding_start", res.text)
        self.assertIn("Werkzeug plan", res.text)


if __name__ == "__main__":
    unittest.main()
