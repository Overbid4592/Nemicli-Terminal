"""Nach einem Update erfährt jede Persönlichkeit einmal, was neu ist (tools/neuigkeiten.py)."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tests") not in sys.path:
    sys.path.insert(0, str(ROOT / "tests"))
import main_quelle  # noqa: E402
for sub in ("core", "engines", "tools", "ui"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import config          # noqa: E402
import lernschleife    # noqa: E402
import neuigkeiten as N  # noqa: E402
import paths           # noqa: E402

LOG = """# Änderungen

| **7.3** | 07.10.2026 | Chrome |

### 7.3 – 07.10.2026: Chrome-Seitenleiste

- **🐈 Seitenleiste:** Chat im Browser.
- **`/web`** kennt mehr Seiten.
- **🔧 Nachbesserung: Fehler behoben**
  - **Eingerückt** zählt nicht.

### 7.2 – 06.10.2026: Sicherungen

- **💾 `/backup`:** Sicherungen.

### 7.1 – 05.10.2026

- **Gesicht nachmalen.**

### 7.0 – 04.10.2026: Anfang

- **Alt:** x
"""


class Neuigkeiten(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ordner = Path(tmp.name)
        (self.ordner / "CHANGELOG.md").write_text(LOG, encoding="utf-8")
        self.cfg = {}
        for p in (mock.patch.object(paths, "ASSETS", self.ordner),
                  mock.patch.object(config, "load", side_effect=lambda: dict(self.cfg)),
                  mock.patch.object(config, "update", side_effect=lambda **k: self.cfg.update(k))):
            p.start()
            self.addCleanup(p.stop)
        N._cache["pfad"] = None

    def _schreiben(self, text):
        (self.ordner / "CHANGELOG.md").write_text(text, encoding="utf-8")
        N._cache["pfad"] = None

    def test_zerlegen_je_version(self):
        self.assertEqual([("7.3", "Chrome-Seitenleiste", ["🐈 Seitenleiste", "/web"]),
                          ("7.2", "Sicherungen", ["💾 /backup"]), ("7.1", "", ["Gesicht nachmalen"]),
                          ("7.0", "Anfang", ["Alt"])], N.zerlegen(LOG))

    def test_erstes_mal_nur_die_letzten_versionen_dann_nichts(self):
        notiz = N.hinweis("a")
        self.assertTrue(notiz.startswith(lernschleife.HINWEIS_MARKE))
        self.assertIn("- 7.3 Chrome-Seitenleiste: 🐈 Seitenleiste · /web\n", notiz)
        self.assertIn("- 7.1 Gesicht nachmalen", notiz)
        self.assertNotIn("Anfang", notiz)                          # älter als ERSTE_VERSIONEN
        self.assertNotIn("Nachbesserung", notiz)
        self.assertEqual("", N.hinweis("a"))
        self.assertEqual("Hallo", lernschleife.ohne_hinweise("Hallo" + notiz))

    def test_nach_update_nur_das_neue_und_je_persoenlichkeit(self):
        N.hinweis("a")
        geschrieben = dict(self.cfg)
        self.assertEqual("", N.hinweis("a"))
        self.assertEqual(geschrieben, self.cfg)                     # ohne Neues kein Schreiben
        self._schreiben(LOG.replace("### 7.3", "### 7.4 – 08.10.2026: Skills\n\n- **🧩 Wächter:** Neu.\n\n### 7.3"))
        notiz = N.hinweis("a")
        self.assertIn("- 7.4 Skills: 🧩 Wächter", notiz)
        self.assertNotIn("Chrome-Seitenleiste", notiz)
        self.assertIn("Chrome-Seitenleiste", N.hinweis("b"))       # b ist neu

    def test_stand_aus_der_zeit_vor_den_versionsnummern(self):
        """Alte Kennungen: bekannte Versionen kommen nicht noch einmal, übersprungene schon."""
        self._schreiben("".join(f"### 11.{n} – 22.12.2026: Titel {n}\n\n- **Punkt {n}:** x\n\n" for n in (40, 39, 38, 37, 20)))
        self.cfg = {"neuigkeiten_gesehen": {"a": [N._kennung("✨ Version 11.37"), N._kennung("Punkt 38")]}}
        notiz = N.hinweis("a")
        self.assertIn("11.40", notiz)
        self.assertIn("11.39", notiz)
        for bekannt in ("11.38", "11.37", "11.20"):
            self.assertNotIn(bekannt, notiz)
        self.assertEqual("", N.hinweis("a"))

    def test_vergessen_und_viele_versionen(self):
        N.hinweis("weg")
        N.vergessen("weg")
        self.assertNotIn("weg", self.cfg["neuigkeiten_gesehen"])
        N.hinweis("x")
        self._schreiben("".join(f"### 9.{n} – 09.10.2026: Neu {n}\n\n" for n in range(29, 9, -1)))
        notiz = N.hinweis("x")
        self.assertEqual(N.MAX_IN_NOTIZ + 1, notiz.count("\n- "))
        self.assertIn("… und 8 weitere", notiz)

    def test_echter_changelog(self):
        """Neueste Version zuerst, jede mit Titel, Übersicht und Überschriften gleich."""
        import re
        import version
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        versionen = N.zerlegen(text)
        self.assertEqual(version.nummer(), versionen[0][0])
        self.assertTrue(all(titel for nummer, titel, _ in versionen if nummer.startswith("11.")))
        if "## Übersicht" in text:
            zeilen = re.findall(r"^\| \*\*([\d.]+)\*\* \| [\d.]+ \| (.+) \|$", text, re.M)
            self.assertEqual([(n, t) for n, t, _ in versionen], zeilen)

    def test_ohne_changelog_still(self):
        (self.ordner / "CHANGELOG.md").unlink()
        N._cache["pfad"] = None
        self.assertEqual("", N.hinweis("a"))
        self.assertEqual({}, self.cfg)

    def test_eingebaut(self):
        main = main_quelle.text()
        self.assertEqual(2, main.count("user_text += _neuigkeiten(PS.active().key)"))
        self.assertIn('"CHANGELOG.md"', (ROOT / "NemiCLI.spec").read_text(encoding="utf-8"))
        self.assertIn("neuigkeiten.vergessen(p.key)", (ROOT / "core" / "persoenlichkeiten.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
