"""Fehler für Menschen: core/fehlertext.py."""
import errno
import json
import re
import sqlite3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _d in ("core", "engines", "tools", "ui"):
    sys.path.insert(0, str(ROOT / _d))
import fehlertext as F  # noqa: E402


class Fehlertext(unittest.TestCase):
    def test_eigene_meldung_bleibt(self):
        for e in (ValueError("Bitte einen Namen eingeben."), RuntimeError("Der Anbieter hat keine Antwort geliefert."),
                  OSError("Der Ordner ist zu groß."), PermissionError("Dieser Ordner ist gesperrt.")):
            self.assertEqual(str(e), F.klar(e))
        self.assertEqual("schon Text", F.klar("schon Text"))

    def test_windows_und_dateien(self):
        for e, satz in ((FileNotFoundError(errno.ENOENT, "No such file", "a.txt"), "nicht gefunden"),
                        (PermissionError(errno.EACCES, "Permission denied", "a.txt"), "Zugriff verweigert"),
                        (OSError(errno.ENOSPC, "No space left on device"), "kein Platz mehr")):
            text = F.klar(e)
            self.assertIn(satz, text)
            self.assertIn(type(e).__name__, text)              # das Original steht dahinter
        if sys.platform == "win32":
            self.assertIn("anderen Programm offen", F.klar(OSError(None, "in use", "a.txt", 32)))

    def test_anbieter_und_netz(self):
        class Status(Exception):
            status_code = 401
        self.assertIn("API-Schlüssel", F.klar(Status("Unauthorized")))
        Status.status_code = 503
        self.assertIn("Störung", F.klar(Status("Service Unavailable")))
        Status.status_code = 418
        self.assertEqual("Teekanne", F.klar(Status("Teekanne")))
        basis = type("ConnectError", (Exception,), {})
        self.assertIn("Keine Verbindung", F.klar(type("Unterart", (basis,), {})("getaddrinfo failed")))

    def test_schluessel_steht_nie_im_original(self):
        class Status(Exception):
            status_code = 401
        text = F.klar(Status("Incorrect API key provided: sk-proj-abcdefghijklmnop1234"))
        self.assertNotIn("abcdefgh", text)

    def test_interne_und_leere_fehler(self):
        self.assertEqual(f"{F.INTERN} (KeyError: 'name')", F.klar(KeyError("name")))
        self.assertEqual("RuntimeError", F.klar(RuntimeError()))
        self.assertLess(len(F.klar(TypeError("x" * 5000))), 300)

    def test_daten(self):
        with self.assertRaises(ValueError) as c:
            json.loads("{")
        self.assertIn("beschädigt", F.klar(c.exception))
        self.assertIn("in Benutzung", F.klar(sqlite3.OperationalError("database is locked")))

    def test_fenster_zeigen_keine_rohen_fehler(self):
        """Statuszeilen und Hinweise der Fenster gehen über klar()."""
        roh = re.compile(r"(?:\.zeigen|hinweis|_melden|setText|ui\.error|ui\.warn)\(f\"[^\"]*\{(?:e|exc)\}")
        dateien = [*(ROOT / "ui").glob("*.py"), *(ROOT / "Hauptprogramm").glob("*.py")]
        funde = [f"{p.name}: {z.strip()}" for p in dateien for z in p.read_text("utf-8").splitlines()
                 if roh.search(z) and "einheit" not in z]
        self.assertEqual([], funde)


if __name__ == "__main__":
    unittest.main()
