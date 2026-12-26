"""Das Einrichtungsfenster von installer.bat: Ablauf und Fortschritt ohne Netz und ohne Oberfläche."""
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "installer"))
import ersteinrichtung as E  # noqa: E402

AUSGABE = """Collecting anthropic>=1.13.0 (from -r requirements.txt (line 4))
  Downloading anthropic-2.25.0-py3-none-any.whl.metadata (3.7 kB)
Collecting PySide6-Essentials>=6.12.0 (from -r requirements.txt (line 43))
  Using cached pyside6_essentials-6.12.1-cp310-abi3-win_amd64.whl.metadata (3.9 kB)
Using cached anthropic-2.25.0-py3-none-any.whl (3.3 MB)
Downloading pyside6_essentials-6.12.1-cp310-abi3-win_amd64.whl (81.9 MB)
Installing collected packages: PySide6-Essentials, anthropic
"""


class Fortschritt(unittest.TestCase):
    def test_pip_ausgabe(self):
        s, werte = E.PipStand(), []
        for z in AUSGABE.splitlines():
            s.zeile(z)
            werte.append(s.anteil)
        self.assertEqual({"anthropic", "pyside6-essentials"}, s.gesucht)
        self.assertEqual(s.gesucht, s.geholt)
        self.assertEqual(["pyside6-essentials", "anthropic"], s.einbauen)
        self.assertEqual(sorted(werte), werte)
        self.assertLess(werte[3], 0.35)                      # .metadata zählt nicht als geholt
        self.assertEqual(1.0, werte[-1])

    def test_einbau_zaehlt_fertige_ordner(self):
        with tempfile.TemporaryDirectory() as d:
            ordner = Path(d) / "venv" / "Lib" / "site-packages"
            (ordner / "pyside6_essentials-6.12.1.dist-info").mkdir(parents=True)
            stand, ende, meldungen = E.PipStand(), threading.Event(), []
            stand.zeile(AUSGABE.splitlines()[-1])

            def melden(*a):
                meldungen.append(a)
                ende.set()

            E.Einrichtung(Path(d), melden)._einbau_zaehlen(stand, ende)
        self.assertIn("1 von 2", meldungen[0][2])

    def test_gesamt_steigt(self):
        werte = [E.gesamt(s, a) for s in range(4) for a in (0, 0.5, 1)] + [E.gesamt(4, 1)]
        self.assertEqual(sorted(werte), werte)
        self.assertEqual((0.0, 1.0), (werte[0], werte[-1]))


class Ablauf(unittest.TestCase):
    def _lauf(self, codes, ordner):
        """codes: Rückgabe je Teil des Befehls; `-m venv` legt die python.exe an."""
        def lauf(selbst, befehl, je_zeile=None):
            text = " ".join(map(str, befehl))
            if "-m venv" in text:
                selbst.venv_py.parent.mkdir(parents=True)
                selbst.venv_py.touch()
            for teil, (code, aus) in codes.items():
                if teil in text:
                    return code, aus
            return 0, ""
        return mock.patch.object(E.Einrichtung, "_lauf", lauf)

    def test_erfolg(self):
        with tempfile.TemporaryDirectory() as d, self._lauf({}, d):
            stand = []
            E.Einrichtung(Path(d), lambda *a: stand.append(a)).ausfuehren()
        self.assertEqual((4, 1.0, ""), stand[-1])

    def test_ohne_netz(self):
        with tempfile.TemporaryDirectory() as d, self._lauf({"-r": (1, "NewConnectionError: getaddrinfo failed")}, d):
            with self.assertRaises(E.Panne) as p:
                E.Einrichtung(Path(d)).ausfuehren()
        self.assertIn("Internet", p.exception.was)

    def test_zu_wenig_platz(self):
        with tempfile.TemporaryDirectory() as d, self._lauf({}, d), \
                mock.patch.object(E.shutil, "disk_usage", return_value=mock.Mock(free=10 ** 6)):
            with self.assertRaises(E.Panne) as p:
                E.Einrichtung(Path(d)).ausfuehren()
        self.assertIn("Platz", p.exception.was)

    def test_altes_python(self):
        with mock.patch.object(E, "MINDEST_PYTHON", (99, 0)), self.assertRaises(E.Panne) as p:
            E.Einrichtung(WURZEL).ausfuehren()
        self.assertIn("zu alt", p.exception.was)

    def test_anhalten_beendet_den_laufenden_befehl(self):
        e = E.Einrichtung(WURZEL)
        e.protokoll = lambda z: e.anhalten()
        with self.assertRaises(E.Angehalten):
            e._lauf([sys.executable, "-c", "import time; print('da', flush=True); time.sleep(60)"])
        self.assertIsNotNone(e._halt)
        with self.assertRaises(E.Angehalten):                # danach startet nichts mehr
            e._lauf([sys.executable, "-c", "pass"])


class Starter(unittest.TestCase):
    def test_installer_bat(self):
        roh = (WURZEL / "installer.bat").read_bytes()
        self.assertEqual(roh.count(b"\n"), roh.count(b"\r\n"))
        self.assertIn(b"ersteinrichtung.py", roh)
        self.assertIn(E.PROBE.encode(), roh)                 # beide prüfen dieselben Pakete


if __name__ == "__main__":
    unittest.main()
