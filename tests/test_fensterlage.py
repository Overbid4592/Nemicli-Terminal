"""Fenster merken sich Größe und Lage; Nebenfenster starten ohne die App und ohne unnötige Schlüssel."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

import fensterlage as L   # noqa: E402
import fensterstart as F  # noqa: E402

app = QApplication.instance() or QApplication([])


class Lage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.datei = Path(tmp.name) / "fensterlage.json"
        for p in (mock.patch.object(L, "datei", lambda: self.datei), mock.patch.dict(L._offen, clear=True)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.freigeben)

    @staticmethod
    def freigeben():
        for s in L._offen.values():
            s.unlock()
        L._offen.clear()

    def fenster(self, name="Test", groesse=(400, 300)) -> QWidget:
        f = QWidget()
        f.resize(*groesse)
        L.anwenden(f, name)
        f.show()
        self.addCleanup(f.deleteLater)
        return f

    def test_kommt_wieder_wie_verlassen(self):
        f = self.fenster()
        f.setGeometry(60, 70, 333, 222)
        f.close()
        neu = self.fenster()
        self.assertEqual((60, 70, 333, 222), neu.geometry().getRect())
        self.assertEqual((400, 300), self.fenster("Anderes").size().toTuple())

    def test_maximiert(self):
        f = self.fenster()
        f.showMaximized()
        f.close()
        self.assertTrue(self.fenster().isMaximized())

    def test_nach_vorne_behaelt_maximiert(self):
        f = self.fenster()
        f.showMaximized()
        f.setWindowState(f.windowState() | Qt.WindowState.WindowMinimized)
        L.nach_vorne(f)
        self.assertEqual((True, False, True), (f.isMaximized(), f.isMinimized(), f.isVisible()))

    def test_startgroesse_passt_auf_den_bildschirm(self):
        frei = app.primaryScreen().availableGeometry()
        f = self.fenster(groesse=(9000, 9000))
        self.assertLessEqual(f.width(), frei.width())
        self.assertLessEqual(f.height(), frei.height())

    def test_zweites_fenster_uebernimmt_nur_die_groesse(self):
        f = self.fenster()
        f.setGeometry(60, 70, 333, 222)
        f.close()
        with mock.patch.object(L, "_platz_belegen", return_value=False):
            zweites = QWidget()
            zweites.move(5, 6)
            L.anwenden(zweites, "Test")
        self.assertEqual((333, 222), zweites.size().toTuple())
        self.assertEqual((5, 6), zweites.pos().toTuple())

    def test_platz_gilt_ueber_prozesse(self):
        self.assertTrue(L._platz_belegen("Test"))
        code = ("import sys; from PySide6.QtCore import QLockFile; s = QLockFile(sys.argv[1]); s.setStaleLockTime(0); "
                "sys.exit(0 if s.tryLock(0) else 7)")
        lauf = [sys.executable, "-c", code, str(self.datei.with_name(".Test.offen"))]
        self.assertEqual(7, subprocess.run(lauf, timeout=60).returncode)
        self.freigeben()
        self.assertEqual(0, subprocess.run(lauf, timeout=60).returncode)

    def test_kaputte_werte_stoeren_nicht(self):
        for inhalt in ("{kaputt", json.dumps({"Test": {"lage": "%%", "breite": "x"}}), json.dumps({"Test": 3})):
            self.datei.write_text(inhalt, encoding="utf-8")
            self.assertEqual((400, 300), self.fenster().size().toTuple())

    def test_minimiert_wird_nicht_gemerkt(self):
        f = self.fenster()
        f.setGeometry(60, 70, 333, 222)
        f._lage_merker.speichern()
        vorher = self.datei.read_text(encoding="utf-8")
        f.showMinimized()
        f._lage_merker.speichern()
        self.assertEqual(vorher, self.datei.read_text(encoding="utf-8"))


class FruehStarten(unittest.TestCase):
    def test_reihe_und_module_wie_main_start(self):
        quelle = (ROOT / "Hauptprogramm" / "main_start.py").read_text(encoding="utf-8")
        stellen = [quelle.index(f'if "{s}" in sys.argv') for s, _ in F._FENSTER]
        self.assertEqual(sorted(stellen), stellen)
        for schalter, modul in F._FENSTER:
            if modul:
                self.assertRegex(quelle, rf'if "{schalter}" in sys\.argv[^\n]*\n\s+import {modul}\b')
                text = (ROOT / "ui" / f"{modul}.py").read_text(encoding="utf-8")
                self.assertTrue(re.search(r"^def starten\(", text, re.M), modul)
        self.assertLessEqual(F._MIT_SCHLUESSELN, set(F._MODUL))

    def test_argumente(self):
        self.assertEqual([["lora"]], F._argumente("bildwerkstatt", ["x", "--bildwerkstatt", "lora"]))
        self.assertEqual([["a.docx", "b.csv"]], F._argumente("office", ["x", "--office", "a.docx", "b.csv"]))
        self.assertEqual(["voll"], F._argumente("scanfenster", ["x", "--scanfenster", "voll"]))
        self.assertEqual(["schnell"], F._argumente("scanfenster", ["x", "--scanfenster"]))
        self.assertEqual([], F._argumente("musik", ["x", "--musik"]))

    def test_schluessel_nur_wo_noetig(self):
        modul = mock.Mock()
        modul.starten.return_value = 0
        for art, erwartet in (("musik", 0), ("kern", 0), ("control", 1), ("office", 1), ("wachefenster", 1)):
            with mock.patch.object(F, "_netz_schuetzen"), mock.patch("config.geheimnisse_laden") as laden, \
                    mock.patch("wache.ausweis.anmelden") as anmelden, mock.patch("debugbericht.fenster_schutz"), \
                    mock.patch.object(F.importlib, "import_module", return_value=modul), \
                    mock.patch.object(sys, "argv", ["main.py", f"--{art}"]):
                self.assertEqual(0, F.starten(art, ROOT / "main.py"))
            self.assertEqual(erwartet, laden.call_count, art)
            anmelden.assert_called_once()


if __name__ == "__main__":
    unittest.main()
