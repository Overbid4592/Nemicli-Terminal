"""PC-Prüfung durch Helfer: nur Lese-Werkzeuge, Ersatzname im Pfad, Abfragen `umgebung` und `proxy`.

python -m unittest tests.test_pc_pruefung
"""
import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for d in ("", "core", "tools", "engines", "ui", "Hauptprogramm"):
    if str(ROOT / d) not in sys.path:
        sys.path.insert(0, str(ROOT / d))

import modes                  # noqa: E402
import persona                # noqa: E402
import privatschutz           # noqa: E402
import subagents              # noqa: E402
import systemabfrage          # noqa: E402


def _aktion(tool: str, **felder) -> str:
    return "```aktion\n" + json.dumps({"tool": tool, **felder}) + "\n```"


class Erkennung(unittest.TestCase):
    def _nur_lesen(self, aufgabe, rolle="Helfer", **felder):
        with mock.patch.object(modes, "bereich", return_value="chat"):
            return [bool(h.get("nur_lesen")) for h in subagents.normalize(
                {"helfer": [{"rolle": rolle, "aufgabe": aufgabe}, {"rolle": "x", "aufgabe": "Lies die Notiz"}], **felder})]

    def test_auftrag_wird_erkannt(self):
        for text in ("Prüfe den PC auf Auffälligkeiten", "Untersuche, ob der Rechner sauber ist",
                     "Schau nach Malware in Temp", "Autostart-Einträge ansehen", "Mach einen Systemcheck",
                     "Überprüfung des PCs: Dienste und Konten"):
            self.assertEqual([True, True], self._nur_lesen(text), text)         # gilt für alle Helfer des Aufrufs

    def test_andere_auftraege_bleiben_frei(self):
        for text in ("Finde heraus, was X ist, mit Quellen", "Schreibe eine Zusammenfassung nach notiz.md",
                     "Prüfe die Rechtschreibung im Text", "Ordne die Bilder nach Datum"):
            self.assertEqual([False, False], self._nur_lesen(text), text)

    def test_feld_sperrt_und_hebt_nie_auf(self):
        self.assertEqual([True, True], self._nur_lesen("Ordne die Bilder", nur_lesen=True))
        self.assertEqual([True, True], self._nur_lesen("Prüfe den PC", nur_lesen=False))

    def test_coding_nur_mit_feld(self):
        helfer = [{"rolle": "r", "aufgabe": "Schreibe ein Programm, das den PC prüft"}]
        with mock.patch.object(modes, "bereich", return_value="coding"):
            self.assertNotIn("nur_lesen", subagents.normalize({"helfer": helfer})[0])
            self.assertTrue(subagents.normalize({"helfer": helfer, "nur_lesen": True})[0]["nur_lesen"])


class GanzerWeg(unittest.TestCase):
    """Auftrag -> Helfer -> Aktion -> Freigabe -> echtes Werkzeug -> Rückmeldung, im Modus Auto ON."""

    def setUp(self):
        import coding
        import main
        import protokoll
        self.main = main
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.datei = Path(tmp.name) / "bleibt.txt"
        self.datei.write_text("x", encoding="utf-8")
        for p in (mock.patch.object(coding, "projekt", lambda: None),
                  mock.patch.object(modes, "bereich", return_value="chat"),
                  mock.patch.object(protokoll, "PFAD", Path(tmp.name) / "aktionen.log"),
                  mock.patch.object(subagents, "stufe", return_value="auto"),
                  mock.patch.object(subagents, "passt_zu", return_value=True),
                  mock.patch.object(main, "_esc_jetzt", return_value=False)):
            p.start()
            self.addCleanup(p.stop)
        alt = modes.current()
        modes.set_mode("autoan")
        self.addCleanup(modes.set_mode, alt)

    def _lauf(self, *antworten):
        gesehen, gefragt, folge = [], [], list(antworten)

        class Backend:
            async def ask_messages(self, system, messages):
                gesehen.append((system, messages[-1]["content"]))
                return folge.pop(0) if folge else "Bericht: fertig."

        async def frage(*a):
            gefragt.append(a)
            return "yes"

        ex = self.main._helfer_executor([], zeige_aktion=lambda d, c: None, zeige_ergebnis=lambda t, ok, rc: None,
                                        frage=frage, pruefe=frage, warne=lambda t: None)
        text = asyncio.run(self.main._helfer_lauf(
            {"tool": "subagenten", "helfer": [{"rolle": "Datei-Prüfer", "aufgabe": "Prüfe den PC"}]}, Backend(), [], ex,
            lambda h: None, lambda i, h, b: None, frage))
        self.assertIn("fertig", text)
        return gesehen, gefragt

    def test_schreiben_und_befehle_gesperrt(self):
        gesehen, gefragt = self._lauf(_aktion("loeschen", pfad=str(self.datei)), _aktion("befehl", befehl="Get-Date"),
                                      _aktion("datei_schreiben", pfad=str(self.datei), inhalt="neu"))
        self.assertEqual("x", self.datei.read_text(encoding="utf-8"))
        self.assertEqual([], gefragt)
        for _system, rueck in gesehen[1:]:
            self.assertIn("PC-Prüfung, dabei dürfen Helfer nur lesen", rueck)
        self.assertIn(persona.PC_PRUEFUNG, gesehen[0][0])

    @unittest.skipIf(privatschutz._profil_muster() is None, "Benutzername wird nicht ersetzt")
    def test_abfragen_und_ersatzname_im_pfad(self):
        heim = Path(os.path.expanduser("~"))
        falsch = str(heim.parent / "user" / "AppData")
        gesehen, _ = self._lauf(_aktion("ordner_auflisten", pfad=falsch), _aktion("abfragen", was="umgebung", filter="TEMP"),
                                _aktion("abfragen", was="proxy"), _aktion("abfragen", was="quatsch"))
        rueck = [r for _s, r in gesehen[1:]]
        self.assertIn("Local", rueck[0])
        self.assertNotIn("WinError", rueck[0])
        self.assertIn("TEMP = ", rueck[1])
        self.assertIn("Windows-Proxy", rueck[2])
        self.assertIn("Unbekannte Abfrage 'quatsch'", rueck[3])


class Abfragen(unittest.TestCase):
    def test_umgebung_nennt_keine_geheimnisse(self):
        with mock.patch.dict(os.environ, {"EXAMPLE_API_KEY": "exampleKey1234567890", "DB_PASSWORD": "example-wert"}):
            for filt in ("", "EXAMPLE_API_KEY", "DB_PASSWORD"):
                text = systemabfrage.ausfuehren({"was": "umgebung", "filter": filt})
                self.assertNotIn("exampleKey", text)
                self.assertNotIn("example-wert", text)

    def test_proxy_ohne_zugangsdaten(self):
        with mock.patch.dict(os.environ, {"HTTP_PROXY": "http://example:geheim@localhost:8080/?token=abc"}):
            text = systemabfrage.proxy()
        self.assertIn("localhost:8080", text)
        for teil in ("geheim", "example:", "token"):
            self.assertNotIn(teil, text)

    def test_unbekannt_ist_eine_zeile(self):
        for was, teil in (("quatsch", "Es gibt: prozesse"), ("prozese", "Meintest du 'prozesse'?")):
            with self.assertRaises(systemabfrage.AbfrageFehler) as f:
                systemabfrage.ausfuehren({"was": was})
            self.assertIn(teil, str(f.exception))
            self.assertNotIn("\n", str(f.exception))


class Ersatzname(unittest.TestCase):
    HEIM = r"C:\Users\test_user"

    def _zurueck(self, aktion, konto_da=False):
        with mock.patch("os.path.expanduser", return_value=self.HEIM), \
             mock.patch("os.path.isdir", return_value=konto_da):
            return privatschutz.zurueck(aktion)

    def test_nur_pfadfelder(self):
        roh = r"C:\Users\user\Desktop\a.txt"
        neu = self._zurueck({"pfad": roh, "ziel": "c:/users/USER/b", "quellen": [r"C:\Users\user"], "inhalt": roh,
                             "befehl": roh})
        self.assertEqual({"pfad": self.HEIM + r"\Desktop\a.txt", "ziel": self.HEIM + "/b", "quellen": [self.HEIM],
                          "inhalt": roh, "befehl": roh}, neu)

    def test_andere_namen_und_echtes_konto_bleiben(self):
        for pfad in (r"C:\Users\user2\a", r"C:\Users\username", r"D:\Users\user\a", r"C:\Daten\user\a"):
            self.assertEqual(pfad, self._zurueck({"pfad": pfad})["pfad"])
        self.assertEqual(r"C:\Users\user\a", self._zurueck({"pfad": r"C:\Users\user\a"}, konto_da=True)["pfad"])


class Anweisung(unittest.TestCase):
    def test_haupt_und_helfer(self):
        self.assertIn(persona.PC_PRUEFUNG, persona.base_prompt())
        kurz = persona.build_system_prompt("", kompakt_fuer_lokal=True, mit_gedaechtnis=False)
        self.assertIn(persona.KURZREGEL["wache"], kurz)
        self.assertIn(persona.PC_PRUEFUNG, persona.helfer_prompt("r", "a", nur_lesen=True))
        self.assertNotIn(persona.PC_PRUEFUNG, persona.helfer_prompt("r", "a"))


if __name__ == "__main__":
    unittest.main()
