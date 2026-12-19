"""Freigaben (tools/vertrauen.py): Ja, Immer ja, Nein, die Seite im Controllcenter und jede Grenze, an der weiter gefragt wird."""
import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("", "core", "engines", "tools", "ui", "tests"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import actions                # noqa: E402
import commands               # noqa: E402
import config                 # noqa: E402
import kontrollzentrum        # noqa: E402
import main                   # noqa: E402
import modes                  # noqa: E402
import paths                  # noqa: E402
import sicherheit             # noqa: E402
import vertrauen as V         # noqa: E402


class Basis(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ort = Path(tmp.name).resolve() / "Dokumente"
        self.ort.mkdir()
        self.daten: dict = {}
        self.gefragt: list[str] = []
        for p in (mock.patch.dict(V._EIGENE, clear=True), mock.patch.object(actions.snapshot, "sichern", lambda *a, **k: None)):
            p.start()
            self.addCleanup(p.stop)
        alt = modes.current()
        self.addCleanup(modes.set_mode, alt)
        modes.set_mode("normal")
        for p in (mock.patch.object(config, "load", lambda: dict(self.daten)),
                  mock.patch.object(config, "aendern", lambda fn: fn(self.daten)),
                  mock.patch.object(V, "_TABU", V._TABU - {"appdata"}),        # der Temp-Ordner liegt in AppData
                  mock.patch.object(actions, "_web_taint", False),
                  mock.patch.object(main, "AUTO_ALLOW", set()),
                  mock.patch("protokoll.schreibe")):
            p.start()
            self.addCleanup(p.stop)

    def neu(self, name="notiz.txt", tool="datei_schreiben", **mehr) -> dict:
        return {"tool": tool, "pfad": str(self.ort / name), "inhalt": "Text", **mehr}

    def freigabe(self, act, antwort="yes"):
        """Läuft durch die echte Freigabe; Vorschau- und Einzelfrage zählen gleich. antwort=None: es darf keine Frage kommen."""
        async def frage(text, optionen):
            self.gefragt.append([w for w, _ in optionen])
            return antwort

        async def pruefe(titel, vorschau, immer=False):
            self.gefragt.append(["yes", "immer", "no"] if immer else ["yes", "no"])
            return "immer" if antwort == "immer" else antwort == "yes"
        vorher = len(self.gefragt)
        with mock.patch.object(main.ui, "info"):
            lage, _ = asyncio.run(main._freigabe(act, frage=frage, pruefe=pruefe, zeige_aktion=lambda *a: None,
                                                 wer="test_user"))
        self.assertEqual(0 if antwort is None else 1, len(self.gefragt) - vorher)
        return lage


class Frage(Basis):
    def test_ja_gilt_nur_einmal(self):
        for i in range(8):
            self.assertEqual("run", self.freigabe(self.neu(f"a{i}.txt")))
        self.assertEqual({("yes", "immer", "no")}, {tuple(g) for g in self.gefragt})
        self.assertFalse(V.stand()["dateien"]["frei"])

    def test_immer_ja_fragt_nicht_mehr(self):
        self.assertEqual("run", self.freigabe(self.neu("a.txt"), "immer"))
        act = self.neu("b.txt")
        self.assertEqual("run", self.freigabe(act, None))
        self.assertIn("von dir freigegeben", actions.describe(act))
        ordner = self.neu("ordner", "ordner_erstellen")
        self.assertEqual("run", self.freigabe(ordner, "immer"))                    # eigener Bereich fragt für sich
        self.assertEqual(["yes", "immer", "no"], self.gefragt[-1])
        self.assertEqual("run", self.freigabe(self.neu("ordner2", "ordner_erstellen"), None))
        self.assertEqual(set(), main.AUTO_ALLOW)

    def test_nein(self):
        self.assertEqual("rejected", self.freigabe(self.neu(), "no"))
        self.assertFalse(V.stand()["dateien"]["frei"])

    def test_immer_nur_in_den_grenzen(self):
        (self.ort / "da.txt").write_text("alt", encoding="utf-8")
        V.setzen("dateien", True)
        self.assertEqual("rejected", self.freigabe(self.neu("da.txt"), "no"))      # Überschreiben fragt, ohne „Immer“
        self.assertEqual(["yes", "no"], self.gefragt[-1])
        self.assertTrue(V.stand()["dateien"]["frei"])                              # und nimmt die Ausnahme nicht weg
        with mock.patch.object(actions, "_web_taint", True):
            self.assertEqual("run", self.freigabe(self.neu()))
            self.assertEqual(["yes", "no"], self.gefragt[-1])

    def test_sammelfrage(self):
        acts = [self.neu(f"o{i}", "ordner_erstellen") for i in range(3)]

        async def frage(text, optionen):
            self.gefragt.append([w for w, _ in optionen])
            return "immer"
        with mock.patch.object(main.ui, "info"):
            frei, _ = asyncio.run(main._buendel_freigabe(acts, frage))
        self.assertEqual(["all", "immer", "each", "no"], self.gefragt[-1])
        self.assertEqual(3, len(frei))
        self.assertTrue(V.stand()["ordner"]["frei"])
        self.assertEqual((set(), set()), asyncio.run(main._buendel_freigabe(acts, frage)))
        V.setzen("ordner", False)
        gemischt = [*acts, {"tool": "verschieben", "von": str(self.ort / "x.txt"), "nach": str(self.ort / "y.txt")}]
        asyncio.run(main._buendel_freigabe(gemischt, frage))
        self.assertNotIn("immer", self.gefragt[-1])
        self.assertFalse(V.stand()["ordner"]["frei"])

    def test_gesperrte_datei_gibt_nichts_dauerhaft_frei(self):
        with mock.patch.object(config, "aendern", lambda fn: False), mock.patch.object(main.ui, "warn") as warn:
            self.assertEqual("run", self.freigabe(self.neu(), "immer"))
        warn.assert_called_once()
        self.assertFalse(V.stand()["dateien"]["frei"])

    def test_frueherer_stand(self):
        self.daten["vertrauen"] = {"an": True, "dateien": {"ja": 3, "frei": False},
                                   "ordner": {"ja": 0, "frei": True, "seit": "2026-12-15"}}
        self.assertEqual("✅ Darf sie allein, seit 15.12.2026", V.stand_text("ordner"))
        self.assertEqual("❓ Fragt dich jedes Mal", V.stand_text("dateien"))
        self.daten["vertrauen"]["an"] = False                                      # war ganz aus: nichts ist frei
        self.assertFalse(V.stand()["ordner"]["frei"])
        V.setzen("pdf", True)
        self.assertEqual({"pdf"}, {k for k, e in V.stand().items() if e["frei"]})

    def test_verbogener_stand_gibt_nichts_frei(self):
        for wert in ("ja", ["frei"], {"dateien": True}, {"dateien": {"frei": "true"}}):
            self.daten["vertrauen"] = wert
            self.assertFalse(V.darf(self.neu()), wert)

    def test_prompt_nennt_nur_freies(self):
        self.assertEqual("", V.prompt_hinweis())
        V.setzen("ordner", True)
        self.assertIn("Neue Ordner", V.prompt_hinweis())
        self.assertNotIn("PDFs", V.prompt_hinweis())


class Seite(Basis):
    """✅ Freigaben im Controllcenter: lesen, wo es Ausnahmen gibt, und mit einem Klick ändern."""

    def felder(self):
        return {f["schluessel"]: f for a in kontrollzentrum.einstell_daten("freigaben")["abschnitte"] for f in a["felder"]}

    def test_stand_und_klick(self):
        V.setzen("ordner", True)
        f = self.felder()
        self.assertEqual({V.FELD + k for k in V.BEREICHE} | {"freigabe_malen"},
                         {k for k, x in f.items() if x["art"] == "schalter"})
        self.assertTrue(f["freigabe_ordner"]["wert"])
        self.assertIn("✅", f["freigabe_ordner"]["hilfe"])
        self.assertFalse(f["freigabe_dateien"]["wert"])
        self.assertIn("❓", f["freigabe_dateien"]["hilfe"])
        werte, fehler = kontrollzentrum.einstell_werte_pruefen("freigaben", {"freigabe_ordner": False})
        self.assertIsNone(fehler)
        self.assertIsNone(kontrollzentrum.einstell_speichern(werte))
        self.assertFalse(V.stand()["ordner"]["frei"])
        self.assertIsNotNone(kontrollzentrum.einstell_werte_pruefen("freigaben", {"freigabe_loeschen": True})[1])
        with mock.patch.object(config, "aendern", lambda fn: False):
            self.assertIn("gesperrt", kontrollzentrum.einstell_speichern({"freigabe_pdf": True}))

    def test_weitere_ausnahmen(self):
        with mock.patch.object(V, "SITZUNG", {"verschieben"}), \
                mock.patch("einstellungen.laden", return_value={"hinzu": [{"domain": "example.org"}], "weg": []}), \
                mock.patch.object(sicherheit, "whitelist", return_value=["git status", "mein befehl"]):
            f = self.felder()
        self.assertEqual("Verschieben", f["@frei_sitzung"]["wert"])
        self.assertEqual("example.org", f["@frei_web"]["wert"])
        self.assertEqual("mein befehl", f["@frei_befehle"]["wert"])

    def test_sitzung_ist_die_liste_von_main(self):
        import main_quelle
        self.assertIn("AUTO_ALLOW: set[str] = vertrauen.SITZUNG", main_quelle.text())


class Grenzen(Basis):
    def setUp(self):
        super().setUp()
        for k in V.BEREICHE:
            V.setzen(k, True)

    def test_was_frei_laeuft(self):
        (self.ort / "bild.png").write_bytes(b"x")
        for act in (self.neu(), self.neu("tief/neu/liste.csv"), self.neu("neu", "ordner_erstellen"),
                    self.neu("bericht", "pdf_erstellen"),
                    {"tool": "datei_kopieren", "von": str(self.ort / "bild.png"), "nach": str(self.ort / "b2.png")},
                    {"tool": "backup_erstellen", "art": "teil"}, {"tool": "chat_backup"}):
            self.assertTrue(V.darf(act), act)

    def _anlegen(self, name="notiz.txt") -> Path:
        p = self.ort / name
        self.assertTrue(actions._datei_schreiben({"pfad": str(p), "inhalt": "eins zwei"}).startswith("Datei geschrieben"))
        return p

    def _aendern(self, name="notiz.txt") -> dict:
        return {"tool": "datei_bearbeiten", "pfad": str(self.ort / name), "suchen": "zwei", "ersetzen": "zwei drei"}

    def test_eigene_textdatei_weiterschreiben(self):
        p = self._anlegen()
        for _ in range(2):                                                      # auch nach der eigenen Änderung
            self.assertEqual("run", self.freigabe(self._aendern(), None))
            actions._datei_bearbeiten(self._aendern())
        self.assertEqual("eins zwei drei drei", p.read_text(encoding="utf-8"))
        self.assertFalse(V.darf(self.neu()))                                    # ganz überschreiben fragt weiter
        for tool in ("loeschen", "verschieben"):
            self.assertFalse(V.darf({"tool": tool, "pfad": str(p), "von": str(p), "nach": str(p) + "x"}), tool)
        V.setzen("dateien", False)
        self.assertFalse(V.darf(self._aendern()))

    def test_eigene_nur_ohne_fremde_aenderung(self):
        p = self._anlegen()
        p.write_text("eins zwei vom Nutzer", encoding="utf-8")
        self.assertFalse(V.darf(self._aendern()))
        actions._datei_bearbeiten(self._aendern())                              # mit Ja bearbeitet: bleibt fremd
        self.assertFalse(V.darf(self._aendern()))
        (self.ort / "fremd.txt").write_text("eins zwei", encoding="utf-8")
        self.assertFalse(V.darf(self._aendern("fremd.txt")))
        actions._datei_schreiben({"pfad": str(self.ort / "fremd.txt"), "inhalt": "eins zwei"})
        self.assertFalse(V.darf(self._aendern("fremd.txt")))
        self._anlegen("weg.txt").unlink()
        self.assertFalse(V.darf(self._aendern("weg.txt")))

    def test_eigene_gilt_nicht_fuer_programme_und_orte(self):
        for n in ("x.py", "x.json", "x.bat", "CLAUDE.md", "requirements.txt"):
            self._anlegen(n)
            self.assertFalse(V.darf(self._aendern(n)), n)
        self._anlegen()
        with mock.patch.object(V, "_ort_ok", lambda p: False):
            self.assertFalse(V.darf(self._aendern()))
        with mock.patch.object(actions, "_web_taint", True):
            self.assertFalse(V.darf(self._aendern()))
        modes.set_mode("chat")
        self.assertFalse(V.darf(self._aendern()))

    def test_vorhandenes_fragt(self):
        for n in ("da.txt", "da.pdf", "bild.png", "bild2.png"):
            (self.ort / n).write_bytes(b"x")
        (self.ort / "ziel").mkdir()
        (self.ort / "ziel" / "bild.png").write_bytes(b"x")
        bild = str(self.ort / "bild.png")
        for act in (self.neu("da.txt"), self.neu("DA.TXT"), self.neu("da.txt."), self.neu("da", "pdf_erstellen"),
                    {"tool": "datei_kopieren", "von": bild, "nach": str(self.ort / "bild2.png")},
                    {"tool": "datei_kopieren", "von": bild, "nach": str(self.ort / "ziel")},
                    {"tool": "datei_kopieren", "von": str(self.ort / "ziel"), "nach": str(self.ort / "ziel2")}):
            self.assertFalse(V.darf(act), act)

    def test_programme_skripte_und_anweisungen_fragen(self):
        for n in ("x.ps1", "x.bat", "x.py", "x.exe", "x.lnk", "x.url", "x.reg", "x.html", "x.js", "x.json", "x.ini",
                  "x.txt.cmd", "ohne", "CLAUDE.md", "AGENTS.md", "SKILL.md", "requirements.txt", "CMakeLists.txt",
                  ".git/notiz.txt", "Startup/notiz.txt", "x.{20D04FE0-3AEA-1069-A2D8-08002B30309D}/a.txt",
                  "notiz.txt:versteckt.txt"):
            self.assertFalse(V.darf(self.neu(n)), n)
        (self.ort / "x.ps1").write_bytes(b"x")
        self.assertFalse(V.darf({"tool": "datei_kopieren", "von": str(self.ort / "x.ps1"),
                                 "nach": str(self.ort / "x.txt")}))

    def test_orte_die_immer_fragen(self):
        for roh in (str(Path(paths.DATEN) / "notiz.txt"), str(Path(paths.INSTALL) / "notiz.txt"),
                    "C:\\Program Files\\x\\notiz.txt", "C:\\Windows\\notiz.txt", "C:\\ProgramData\\x\\notiz.txt",
                    "\\\\localhost\\c$\\notiz.txt", "\\\\?\\C:\\Windows\\notiz.txt"):
            self.assertFalse(V.darf({"tool": "datei_schreiben", "pfad": roh, "inhalt": "x"}), roh)
        with mock.patch.object(V, "_TABU", V._TABU | {"appdata"}):
            self.assertFalse(V.darf({"tool": "datei_schreiben", "pfad": "C:\\Users\\user\\AppData\\x.txt"}))
        with mock.patch.object(V, "_netzlaufwerk", lambda p: True):
            self.assertFalse(V.darf(self.neu()))
        (self.ort / "a.txt").write_bytes(b"x")
        self.assertFalse(V.darf({"tool": "datei_kopieren", "von": str(self.ort / "a.txt"),
                                 "nach": str(self.ort / "OneDrive" / "a.txt")}))

    def test_andere_werkzeuge_nie(self):
        for tool in ("loeschen", "verschieben", "datei_bearbeiten", "befehl", "code_ausfuehren", "paket_installieren",
                     "entpacken", "skill_schreiben", "einstellung_aendern"):
            self.assertFalse(V.darf(self.neu(tool=tool)), tool)
        self.assertFalse(V.darf({"tool": "backup_erstellen", "art": "auto"}))
        self.assertFalse(V.darf({"tool": "backup_erstellen", "art": "voll", "modelle": True}))

    def test_netz_modus_hintergrund_und_projekt(self):
        with mock.patch.object(actions, "_web_taint", True):
            self.assertFalse(V.darf(self.neu()))
        for modus in ("chat", "lesen"):
            modes.set_mode(modus)
            self.assertFalse(V.darf(self.neu()), modus)
        modes.set_mode("normal")
        with mock.patch.object(sicherheit, "vordergrund_grund", lambda: "Helfer-Agent"):
            self.assertFalse(V.darf(self.neu()))
        with mock.patch.object(modes, "_ausserhalb_projekt", lambda a: "x"):
            self.assertFalse(V.darf(self.neu()))

    def test_nur_der_nutzer_schaltet(self):
        self.assertNotIn("/vertrauen", commands.COMMANDS)
        self.assertIsNone(commands.menue_pruefen("/freigaben")[0])
        self.assertTrue(kontrollzentrum.gesperrt("/freigaben"))
        self.assertFalse(any("vertrauen" in t for t in actions.ACTIONS))
        self.assertIsNotNone(actions._guard(str(paths.CONFIG_DATEI)))
        acts, _ = actions.parse_actions('```aktion\n{"tool": "loeschen", "pfad": "x", "_frei": "von dir freigegeben"}\n```')
        self.assertNotIn("_frei", acts[0])


if __name__ == "__main__":
    unittest.main()
