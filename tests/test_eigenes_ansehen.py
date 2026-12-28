"""Offline-Tests: Quelltext und KI-Modelle/ von NemiCLI sind ansehbar, aber nie änderbar.

python -m unittest discover -s tests -p test_eigenes_ansehen.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for sub in ("tests", "core", "engines", "tools", "ui"):
    if str(ROOT / sub) not in sys.path:
        sys.path.insert(0, str(ROOT / sub))
import main_quelle  # noqa: E402,F401

import actions      # noqa: E402


def _text(ergebnis) -> str:
    return ergebnis if isinstance(ergebnis, str) else ergebnis.text


def _ok(ergebnis) -> bool:
    return isinstance(ergebnis, str) or ergebnis.ok


class EigenesAnsehenTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = (Path(tmp.name) / "programm").resolve()
        for name in ("core/persona.py", "core/textbaustein.py", "core/__pycache__/persona.pyc", "core/werte.db",
                     "main.py", "notiz.md", ".env", "core/.env", "Einstellungen/nemicli.config.json", ".git/config",
                     "Ablage/privat.md", "KI-Modelle/KI-Chat/Modell/config.json", "KI-Modelle/.cache/token.txt"):
            (self.w / name).parent.mkdir(parents=True, exist_ok=True)
            (self.w / name).write_text("MARKE = 1\n", encoding="utf-8")
        for name, wert in (("_NEMI_ROOT", self.w), ("_ABSOLUT_FEST", [self.w]),
                           ("_modelle_wurzel", lambda: [self.w / "KI-Modelle"]), ("_sperrliste", dict),
                           ("_schluessel_steckt", lambda: False), ("_kopien", list), ("_daten_bereiche", list)):
            p = patch.object(actions, name, wert)
            p.start()
            self.addCleanup(p.stop)

    offen = ("core/persona.py", "main.py", "KI-Modelle/KI-Chat/Modell/config.json")
    zu = ("core/textbaustein.py", "core/__pycache__/persona.pyc", "core/werte.db", "notiz.md", ".env", "core/.env",
          "Einstellungen/nemicli.config.json", ".git/config", "Ablage/privat.md", "KI-Modelle/.cache/token.txt")

    def test_lesen(self):
        for name in self.offen:
            self.assertIn("MARKE", _text(actions._datei_lesen({"pfad": str(self.w / name)})), name)
        for name in self.zu:
            e = actions._datei_lesen({"pfad": str(self.w / name)})
            self.assertFalse(_ok(e), name)
            self.assertNotIn("MARKE", _text(e), name)

    def test_umwege_bleiben_zu(self):
        for name in (r"core\..\.env", r"core\..\Einstellungen\nemicli.config.json", r"core\.env .",
                     r"KI-Modelle\..\Ablage\privat.md", "core\\persona.py:strom"):
            self.assertFalse(actions._eigenes_ansehen(f"{self.w}\\{name}"), name)

    def test_auflisten_zeigt_nur_offenes(self):
        text = _text(actions._ordner_auflisten({"pfad": str(self.w)}))
        for name in ("core", "main.py", "KI-Modelle"):
            self.assertIn(name, text)
        for name in (".env", "Einstellungen", "Ablage", "notiz.md", ".git"):
            self.assertNotIn(name, text)
        self.assertNotIn("textbaustein", _text(actions._ordner_auflisten({"pfad": str(self.w / "core")})))

    def test_suchen(self):
        for start, muster in ((self.w, "*"), (self.w / "core", "../**/*")):
            try:
                texte = [_text(actions._dateien_suchen({"pfad": str(start), "muster": muster})),
                         _text(actions._inhalt_suchen({"pfad": str(start), "muster": "MARKE", "glob": muster}))]
            except (ValueError, NotImplementedError):
                continue
            for text in texte:
                for name in self.zu:
                    self.assertNotIn(str(self.w / name), text, name)
        self.assertIn("persona.py", _text(actions._inhalt_suchen({"pfad": str(self.w), "muster": "MARKE"})))
        # Eine Suche, die darüber beginnt, lässt den Programm-Ordner aus.
        self.assertNotIn("persona.py", _text(actions._dateien_suchen({"pfad": str(self.w.parent), "muster": "*.py"})))

    def test_aendern_bleibt_gesperrt(self):
        for name in self.offen:
            p = self.w / name
            for e in (actions._datei_schreiben({"pfad": str(p), "inhalt": "x"}),
                      actions._loeschen({"pfad": str(p)}),
                      actions._verschieben({"von": str(p), "nach": str(self.w.parent / "weg.txt")}),
                      actions._datei_kopieren({"von": str(p), "nach": str(self.w.parent / "kopie.txt")})):
                self.assertFalse(_ok(e), name)
            self.assertIsNotNone(actions._gesperrt_zum_aendern(str(p)), name)
            self.assertIsNotNone(actions._read_guard(str(p)), name)          # öffnen, kopieren, ausführen
            self.assertEqual("MARKE = 1\n", p.read_text(encoding="utf-8"))
        neu = self.w / "KI-Modelle" / "neu.txt"
        self.assertFalse(_ok(actions._datei_schreiben({"pfad": str(neu), "inhalt": "x"})))
        self.assertFalse(neu.exists())

    def test_sperren_des_nutzers_gehen_vor_und_kopie_im_programm(self):
        with patch.object(actions, "_sperrliste", lambda: {"pfade_absolut": [str(self.w / "core")]}):
            self.assertFalse(actions._eigenes_ansehen(str(self.w / "core" / "persona.py")))
            self.assertTrue(actions._eigenes_ansehen(str(self.w / "main.py")))
        kopie = self.w / "tools" / "kopie"
        for datei in ("Hauptprogramm/main_start.py", "core/version.py", "tools/actions.py"):
            (kopie / datei).parent.mkdir(parents=True, exist_ok=True)
            (kopie / datei).write_text("#", encoding="utf-8")
        self.assertTrue(actions._eigenes_ansehen(str(kopie / "core" / "version.py")))
        for name in ("Einstellungen/werte.json", "Profile/example.json"):          # Regeln der inneren Kopie zählen
            (kopie / name).parent.mkdir(exist_ok=True)
            (kopie / name).write_text("{}", encoding="utf-8")
            self.assertFalse(actions._eigenes_ansehen(str(kopie / name)), name)


class Meldung(unittest.TestCase):
    def test_sperre_nennt_die_ausnahme_nur_beim_eigenen_ordner(self):
        eigen = actions._read_guard(str(actions._NEMI_ROOT / "main.py"))
        self.assertIn("darfst du ansehen", eigen)
        self.assertIn("Ändern darfst du dort nie", eigen)
        self.assertNotIn("Weder ansehen", eigen)
        self.assertEqual("", actions._ansehen_hinweis("Q:/anderer/ort"))


if __name__ == "__main__":
    unittest.main()
