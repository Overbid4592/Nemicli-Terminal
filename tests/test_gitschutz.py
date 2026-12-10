"""gitschutz: git in fremden Ordnern ohne Filter, Hooks und gpg aus dem Repo; info/attributes sperrt git.

python -m unittest tests.test_gitschutz
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import gitschutz as G  # noqa: E402


def _git_version() -> tuple[int, ...]:
    git = shutil.which("git")
    if not git:
        return ()
    try:
        text = subprocess.run([git, "--version"], capture_output=True, text=True, timeout=20).stdout
        return tuple(int(x) for x in text.split()[2].split(".")[:2])
    except Exception:
        return ()


class Umgebung(unittest.TestCase):
    def test_setzt_schutz_und_haengt_an(self):
        env = G.umgebung({"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "user.name", "GIT_CONFIG_VALUE_0": "user"})
        self.assertEqual(G.LEERER_BAUM, env["GIT_ATTR_SOURCE"])
        self.assertEqual(str(1 + len(G.EINSTELLUNGEN)), env["GIT_CONFIG_COUNT"])
        self.assertEqual("user.name", env["GIT_CONFIG_KEY_0"])                 # Vorhandenes bleibt
        paare = {env[f"GIT_CONFIG_KEY_{i}"]: env[f"GIT_CONFIG_VALUE_{i}"] for i in range(1, 1 + len(G.EINSTELLUNGEN))}
        self.assertEqual("NUL", paare["core.hooksPath"])
        self.assertEqual("false", paare["core.fsmonitor"])
        self.assertEqual("NUL", paare["core.attributesFile"])

    def test_kaputter_zaehler(self):
        self.assertEqual(str(len(G.EINSTELLUNGEN)), G.umgebung({"GIT_CONFIG_COUNT": "x"})["GIT_CONFIG_COUNT"])

    def test_ruft_git(self):
        for cmd in ("git status", "cd x; git add .", "& git.exe log", "(git diff)"):
            self.assertTrue(G.ruft_git(cmd), cmd)
        for cmd in ("Get-Date", "gitk", "legit status", r"C:\x\git-hilfe.ps1"):
            self.assertFalse(G.ruft_git(cmd), cmd)

    def test_ruft_git_mit_vollem_pfad(self):
        for cmd in (r"C:\Programme\Git\cmd\git.exe status", r'& "C:\Programme\Git\cmd\git.exe" log',
                    "/usr/bin/git diff", r"D:\werkzeuge\git status"):
            self.assertTrue(G.ruft_git(cmd), cmd)
        for cmd in (r"C:\git\projekt\lauf.ps1", r"Set-Location C:\Programme\Git\cmd"):
            self.assertFalse(G.ruft_git(cmd), cmd)


class Fremd(unittest.TestCase):
    def test_ordner_oder_pfad_im_befehl(self):
        with tempfile.TemporaryDirectory() as tmp:
            fremder = (Path(tmp) / "NemiSandbox").resolve()
            fremder.mkdir()
            with mock.patch.object(G, "_fremder_ort", lambda p: fremder == p or fremder in p.parents):
                self.assertTrue(G.fremd(fremder, "git status"))
                self.assertTrue(G.fremd(Path(tmp), f'git -C "{fremder / "repo"}" add .'))
                self.assertTrue(G.fremd(Path(tmp), r"cd NemiSandbox\repo; git add ."))
                self.assertFalse(G.fremd(Path(tmp), "git status"))
                self.assertFalse(G.fremd(Path(tmp), r"git -C \\rechner\freigabe status"))   # Netzwerkpfad nie


class Befund(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / "repo" / ".git" / "info").mkdir(parents=True)
        (self.tmp / "repo" / "unter").mkdir()

    def test_info_attributes_sperrt(self):
        attr = self.tmp / "repo" / ".git" / "info" / "attributes"
        attr.write_text("# nur Kommentar\n\n", encoding="utf-8")
        self.assertIsNone(G.befund(self.tmp / "repo" / "unter"))
        attr.write_text("*.txt filter=x\n", encoding="utf-8")
        self.assertIn("info/attributes", G.befund(self.tmp / "repo" / "unter"))
        self.assertIn("info/attributes", G.befund(self.tmp, r"git -C repo status"))
        self.assertIsNone(G.befund(self.tmp))                                    # außerhalb des Repos

    @unittest.skipUnless(_git_version() >= (2, 40), "git >= 2.40 nötig")
    def test_echter_filter_laeuft_nicht(self):
        repo = self.tmp / "echt"
        git = shutil.which("git")
        basis = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

        def lauf(*args, env=None):
            return subprocess.run([git, *args], cwd=repo, env=env or basis, capture_output=True, text=True,
                                  timeout=60)
        subprocess.run([git, "init", "-q", str(repo)], env=basis, check=True, timeout=60)
        lauf("config", "filter.probe.clean", "false")
        (repo / ".gitattributes").write_text("f.txt filter=probe\n", encoding="utf-8")
        (repo / "f.txt").write_text("x\n", encoding="utf-8")
        ohne = lauf("add", "f.txt")
        self.assertIn("external filter", ohne.stderr)                           # ohne Schutz läuft der Filter
        lauf("rm", "-q", "--cached", "f.txt")
        mit = lauf("add", "f.txt", env=G.umgebung(basis))
        self.assertNotIn("external filter", mit.stderr)
        self.assertEqual(0, mit.returncode, mit.stderr)


class ImBefehl(unittest.TestCase):
    def test_befehl_laeuft_mit_schutz_oder_gar_nicht(self):
        import actions as A
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(A, "_ist_admin", return_value=False), \
                    mock.patch.object(A, "befehl_ordner", return_value=Path(tmp)), \
                    mock.patch.object(G, "fremd", return_value=True), \
                    mock.patch.object(A, "_powershell", return_value=NS(returncode=0, stdout="ok", stderr="")) as run:
                with mock.patch.object(G, "befund", return_value=None):
                    self.assertTrue(A._befehl_roh({"befehl": "git status"}).ok)
                self.assertTrue(run.call_args.kwargs["git_schutz"])
                with mock.patch.object(G, "befund", return_value="Abgelehnt: test"):
                    r = A._befehl_roh({"befehl": "git add ."})
                    self.assertFalse(r.ok)
                    self.assertIn("Abgelehnt", r.text)
                    self.assertEqual(1, run.call_count)                          # nicht gestartet
                    self.assertTrue(A._befehl_roh({"befehl": "Get-Date"}).ok)    # ohne git: läuft

    def test_powershell_setzt_die_umgebung(self):
        import actions as A
        gesehen = {}

        class P:
            def __init__(self, argv, cwd=None, env=None, **_kw):
                gesehen.update(env or {})
                raise OSError("nur die Umgebung ansehen")
        with mock.patch.object(A.subprocess, "Popen", P):
            for schutz in (False, True):
                gesehen.clear()
                with self.assertRaises(OSError):
                    A._powershell(["powershell"], Path.cwd(), git_schutz=schutz)
                self.assertEqual(schutz, gesehen.get("GIT_ATTR_SOURCE") == G.LEERER_BAUM)


if __name__ == "__main__":
    unittest.main()
