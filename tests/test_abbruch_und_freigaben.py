"""Anhalten und Freigaben: Halt je Hintergrund-Aufgabe, Test-Läufer nur im Arbeitsordner, verwerfende git-Schalter,
file://-Freigaben, gemeinsame Befund-Liste der Fenster, Siegel der Folgen-Netze, Zeitgeber im App-Kontext.

python -m unittest tests.test_abbruch_und_freigaben
"""
import asyncio
import contextlib
import contextvars
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import actions as A            # noqa: E402
import fehlerwaechter as FW    # noqa: E402
import hintergrund as H        # noqa: E402
import notstopp                # noqa: E402
import sicherheit as S         # noqa: E402


class HaltJeAufgabe(unittest.TestCase):
    def test_halt_gilt_nur_im_eigenen_kontext(self):
        halt = threading.Event()
        kontext = contextvars.copy_context()
        kontext.run(notstopp.halt_setzen, halt)
        self.assertFalse(kontext.run(notstopp.abbrechen))
        halt.set()
        self.assertTrue(kontext.run(notstopp.abbrechen))
        self.assertFalse(notstopp.abbrechen())                     # andere Arbeit rechnet weiter

    def test_anhalten_beendet_die_aufgabe_beim_naechsten_schritt(self):
        H._test_reset()
        self.addCleanup(H._test_reset)

        async def arbeit():
            def schleife():
                for _ in range(500):
                    if notstopp.abbrechen():
                        return types.SimpleNamespace(text="abgebrochen", ok=False)
                    time.sleep(0.01)
                return types.SimpleNamespace(text="fertig", ok=True)
            return await asyncio.to_thread(schleife)

        async def ablauf():
            nr = H.starten("bild_serie", "🎨 Serie", arbeit, "ada")
            self.assertIn("Keine laufende Aufgabe", H.anhalten(nr, "bob"))    # fremde Persönlichkeit: nicht
            self.assertIn("hält beim nächsten", H.anhalten(nr, "ada"))
            self.assertIn("hält schon an", H.anhalten(None, "ada"))
            await H._AUFGABEN[nr]["task"]
            return H._AUFGABEN[nr]

        with mock.patch.object(H, "_melden"):
            e = asyncio.run(ablauf())
        self.assertFalse(e["ok"])
        self.assertIn("angehalten", e["ergebnis"])
        self.assertIn("Gerade läuft keine", H.anhalten())

    def test_fertig_vor_dem_halt_bleibt_fertig(self):
        H._test_reset()
        self.addCleanup(H._test_reset)

        async def arbeit():
            H.anhalten()                                            # Halt kommt, das Ergebnis steht schon
            return types.SimpleNamespace(text="video.mp4", ok=True)

        async def ablauf():
            nr = H.starten("bild_serie", "🎨 Serie", arbeit, "ada")
            await H._AUFGABEN[nr]["task"]
            return H._AUFGABEN[nr]

        with mock.patch.object(H, "_melden"):
            e = asyncio.run(ablauf())
        self.assertTrue(e["ok"])
        self.assertEqual(e["ergebnis"], "video.mp4")


class TestLaeuferNurImArbeitsordner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.basis = Path(self.tmp.name).resolve()
        (self.basis / "tests").mkdir()

    def fremd(self, befehl, basis="eigen"):
        with mock.patch.object(S, "_fremder_ort", return_value=False):
            return S._test_fremd(befehl, self.basis if basis == "eigen" else basis)

    def test_eigenes_projekt(self):
        for befehl in ("python -m pytest", r"python -m pytest tests\test_x.py::Klasse::test_a",
                       "python -m unittest discover -s tests -p test_*.py", "py -m unittest tests.test_x",
                       "python -m pytest -p no:cacheprovider -k schnell", r"& .\venv\Scripts\python.exe -m pytest",
                       "git status", "uv run pytest tests"):
            self.assertFalse(self.fremd(befehl), befehl)

    def test_fremde_orte_und_erweiterungen(self):
        for befehl in (r"python -m pytest C:\Users\user\Downloads\test_x.py",
                       r"py -m unittest discover -s ..\..\x -p test_*.py",
                       r"uv run pytest --rootdir=C:\anderswo", "python -m pytest -p fremde_erweiterung",
                       "python -m pytest -pfremd", "pytest --pyargs paket",
                       "cd ..; python -m pytest", r"python -m pytest \\rechner\freigabe\t.py"):
            self.assertTrue(self.fremd(befehl), befehl)

    def test_sandbox_ort_gilt_als_fremd(self):
        with mock.patch.object(S, "_fremder_ort", return_value=True):
            self.assertTrue(S._test_fremd(r"python -m pytest tests\test_x.py", self.basis))

    def test_umgeleitet_ohne_basis(self):
        self.assertTrue(self.fremd("python -m pytest", basis=None))
        self.assertFalse(self.fremd("git status", basis=None))


class GitVerwirft(unittest.TestCase):
    def test_verwerfende_schalter(self):
        for befehl in ("git checkout -- .", "git checkout -f main", "git checkout -B main", "git branch -D alt",
                       "git branch --delete alt", "git tag -d v1", "git pull --force", "git fetch -f",
                       "git switch --discard-changes main", "git -C repo branch -D alt", "git checkout --theirs a.py"):
            self.assertTrue(S._git_verwirft(befehl), befehl)
            self.assertTrue(S._option_gefaehrlich(befehl), befehl)

    def test_weitere_befehle_und_schreibweisen(self):
        with mock.patch.object(S, "ausfuehrungsordner", return_value=None):
            for befehl in ("git checkout a.py", "git checkout main a.py", "git restore a.py", "git stash drop",
                           "git stash clear", "git clean -fd", "git reset --hard", "git rm -f a.py",
                           "git checkout --forc main", 'git -C "mein repo" stash clear'):
                self.assertTrue(S._git_verwirft(befehl), befehl)

    def test_git_schalter_mit_anfuehrungszeichen(self):
        for befehl in ('git -c "a" reset --hard', 'git -C "x y" checkout -f', 'git -c "a"b reset --hard',
                       "git -C 'x'y clean -f", 'git -c "a reset --hard', 'git -c "a -b" -C x reset --hard'):
            self.assertTrue(S._git_verwirft(befehl), befehl)
        self.assertFalse(S._git_verwirft('git -C "x y" status'))

    def test_git_viele_schalter_rechnen_nicht_fest(self):
        for teil in (' -c "a"', ' -! ""', ' -c "a -b"', " -c 'a'"):
            beginn = time.perf_counter()
            self.assertFalse(S._git_verwirft("git" + teil * 300 + " x"))
            self.assertTrue(S._git_verwirft("git" + teil * 300 + " reset --hard"))
            self.assertLess(time.perf_counter() - beginn, 2, teil)

    def test_datei_ohne_endung_im_ordner(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "LIESMICH").write_text("x", encoding="utf-8")
            with mock.patch.object(S, "ausfuehrungsordner", return_value=Path(tmp)):
                self.assertTrue(S._git_verwirft("git checkout LIESMICH"))
                self.assertFalse(S._git_verwirft("git checkout main"))

    def test_normale_arbeit(self):
        with mock.patch.object(S, "ausfuehrungsordner", return_value=None):
            for befehl in ("git checkout main", "git checkout -b neu", "git switch -c neu", "git branch", "git status",
                           "git pull", "git tag v1.0", "git fetch", "git --no-pager checkout main", "git stash",
                           "git stash pop", "git restore --staged a.py", "git clean -n", "git reset a.py",
                           "git fetch --prune", "git checkout -b neu origin/main"):
                self.assertFalse(S._git_verwirft(befehl), befehl)


class DateiUrlFreigabe(unittest.TestCase):
    def test_freigabe_hinter_file_url(self):
        for befehl in ("git fetch file://rechner/freigabe/repo", "git clone file:////rechner/freigabe/repo",
                       r"git clone file:\\rechner\freigabe"):
            self.assertIsNotNone(A._befehl_orte(befehl)[2], befehl)

    def test_ohne_file_url_unveraendert(self):
        self.assertIsNone(A._befehl_orte("git fetch origin")[2])


class BefundeDerFenster(unittest.TestCase):
    def test_unterordner_schreiben_oben_mit(self):
        oben = Path(tempfile.gettempdir()) / "Debugbericht"
        for unter in FW.UNTERORDNER:
            with mock.patch.object(FW, "_ordner", return_value=oben / unter):
                self.assertEqual(FW.befunde_pfad(), oben / FW.BEFUNDE_DATEI)
        with mock.patch.object(FW, "_ordner", return_value=oben):
            self.assertEqual(FW.befunde_pfad(), oben / FW.BEFUNDE_DATEI)


class SiegelDerFolgenNetze(unittest.TestCase):
    def test_fremder_stand_wird_nicht_geladen(self):
        from wache.folgen import FolgenDetektor
        from wache.siegel import sha256

        class Siegel:
            def __init__(self):
                self.staende = []

            def merken(self, d):
                self.staende.append(d)

            def pruefen(self, d):
                return "neu" if not self.staende else ("ok" if d in self.staende else "fremd")

        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        gemeldet = []
        siegel = Siegel()
        det = FolgenDetektor(Path(tmp.name) / "folgen", siegel=siegel, bei_fremd=gemeldet.append)
        pfad = Path(tmp.name) / "v0001.json"
        self.assertTrue(det._siegel_ok(b"eigen", pfad))             # erster Stand: übernommen
        self.assertEqual(siegel.staende, [sha256(b"eigen")])
        self.assertTrue(det._siegel_ok(b"eigen", pfad))
        self.assertFalse(det._siegel_ok(b"fremd", pfad))
        self.assertFalse(det._siegel_ok(b"fremd", pfad))
        self.assertEqual(gemeldet, [pfad])                          # je fremdem Stand nur einmal gemeldet


class ZeitgeberImAppKontext(unittest.TestCase):
    def test_zeitgeber_laeuft_im_kontext_der_app(self):
        import screen_tx

        class App:
            def __init__(self):
                self.drin, self.gestellt = False, []

            @contextlib.contextmanager
            def _context(self):
                self.drin = True
                try:
                    yield
                finally:
                    self.drin = False

            def set_timer(self, sekunden, fn):
                self.gestellt.append((sekunden, self.drin))

        app = App()
        screen_tx.Screen._zeitgeber(types.SimpleNamespace(app=app), 1.5, lambda: None)
        self.assertEqual(app.gestellt, [(1.5, True)])
        screen_tx.Screen._zeitgeber(types.SimpleNamespace(app=None), 1.5, lambda: None)      # ohne App: nichts


if __name__ == "__main__":
    unittest.main()
