"""Offline-Tests für /version und /update (keine Netz-Zugriffe, Git nur lokal im Temp-Ordner).

python -m unittest discover -s tests -p test_version_updater.py
"""

import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    sys.path.insert(0, str(ROOT / sub))

import version as VER      # noqa: E402
import updater             # noqa: E402


def _git(cwd, *args):
    return subprocess.run(["git", "-c", "core.safecrlf=false", "-c", "user.email=t@t",
                           "-c", "user.name=t", *args], cwd=cwd, capture_output=True, text=True)


class VersionTests(unittest.TestCase):
    def test_report_has_core_rows(self):
        keys = [k for k, _ in VER.report(model="m", persona="p")]
        for k in ("Version", "Python", "System", "Datenordner", "Modell", "Persönlichkeit"):
            self.assertIn(k, keys)
        self.assertTrue(VER.label().startswith(VER.VERSION))

    def test_oberflaechen_zeigen_nur_die_version(self):
        from unittest import mock
        import ui
        from rich.console import Console
        with mock.patch.object(VER, "VERSION", "5.20 Alpha"):
            self.assertEqual("v5.20", VER.kurz())
            c = Console(width=100, record=True, theme=ui._build_theme("cyan"), file=io.StringIO())
            c.print(ui._banner_kompakt())
            zeile = c.export_text()
        self.assertIn("NemiCLI v5.20 ", zeile)
        self.assertNotIn("v5.20.", zeile)

    def test_alter(self):
        import datetime as dt
        self.assertEqual(VER.entwicklung_tage(VER.ERSCHAFFEN), 0)
        self.assertEqual(VER.entwicklung_tage(VER.ERSCHAFFEN + dt.timedelta(days=111)), 111)
        self.assertIn("seit 1 Tag in Entwicklung", VER.entwicklung_text(VER.ERSCHAFFEN + dt.timedelta(days=1)))
        self.assertIn("Erschaffen", [k for k, _ in VER.report()])

    def test_nummer_hat_zwei_teile(self):
        from unittest import mock
        for version, nummer in (("11.04 Alpha", "11.04"), ("12.00", "12.00"), ("5", "5.0")):
            with mock.patch.object(VER, "VERSION", version):
                self.assertEqual(nummer, VER.nummer())
                self.assertEqual("v" + nummer, VER.kurz())


@unittest.skipIf(shutil.which("git") is None, "git fehlt")
class UpdaterTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        t = Path(self._tmp.name)
        _git(t, "init", "-q", "--bare", "origin.git")
        _git(t, "clone", "-q", str(t / "origin.git"), "work")
        self.work = t / "work"
        (self.work / "a.txt").write_text("1\n")
        (self.work / "requirements.txt").write_text("rich\n")
        _git(self.work, "add", "-A"); _git(self.work, "commit", "-qm", "init")
        _git(self.work, "push", "-q", "origin", "HEAD:master")
        _git(self.work, "branch", "-q", "-M", "master")
        _git(self.work, "branch", "-q", "--set-upstream-to=origin/master", "master")
        _git(t, "clone", "-q", str(t / "origin.git"), "other")
        self.other = t / "other"
        # Der Updater sieht auf INSTALL, nicht auf ROOT: er zieht das Programm per git nach,
        # nicht den Daten-Ordner.
        self._old_root, self._old_frozen = updater.INSTALL, updater.FROZEN
        updater.ROOT = updater.INSTALL = self.work
        updater.FROZEN = False
        # Das Test-Remote ist ein lokaler Ordner; /update selbst holt nur über https:// oder SSH
        self._old_sicher = updater.remote_sicher
        updater.remote_sicher = lambda url: bool(url)

    def tearDown(self):
        updater.ROOT = updater.INSTALL = self._old_root
        updater.FROZEN = self._old_frozen
        updater.remote_sicher = self._old_sicher
        self._tmp.cleanup()

    def _push_update(self, touch_requirements: bool):
        (self.other / "a.txt").write_text("2\n")
        if touch_requirements:
            (self.other / "requirements.txt").write_text("rich\nhttpx\n")
        _git(self.other, "add", "-A"); _git(self.other, "commit", "-qm", "upd")
        _git(self.other, "push", "-q", "origin", "master")

    def test_lokales_remote_wird_abgelehnt(self):
        self._push_update(touch_requirements=False)
        updater.remote_sicher = self._old_sicher
        r = updater.run(lambda m: None)
        self.assertFalse(r["ok"])
        self.assertIn("https://", r["output"])
        self.assertEqual((self.work / "a.txt").read_text().strip(), "1")       # nichts geholt

    def test_ready_and_up_to_date(self):
        self.assertIsNone(updater.why_not())
        r = updater.run(lambda m: None)
        self.assertTrue(r["ok"]); self.assertFalse(r["changed"])

    def test_pull_detects_files_and_requirements(self):
        self._push_update(touch_requirements=True)
        r = updater.run(lambda m: None)
        self.assertTrue(r["ok"] and r["changed"])
        self.assertNotEqual(r["before"], r["after"])
        self.assertIn("requirements.txt", r["files"])
        self.assertTrue(r["requirements"])
        self.assertEqual((self.work / "a.txt").read_text(), "2\n")

    def test_dirty_tree_is_refused(self):
        (self.work / "a.txt").write_text("lokal\n")
        r = updater.run(lambda m: None)
        self.assertFalse(r["ok"]); self.assertIn("nicht committete", r["output"])

    def test_frozen_and_no_repo(self):
        updater.FROZEN = True
        self.assertIn("exe", updater.why_not())
        updater.FROZEN = False
        updater.INSTALL = Path(self._tmp.name)       # kein .git
        self.assertIn("Kein Git-Repo", updater.why_not())


if __name__ == "__main__":
    unittest.main()
