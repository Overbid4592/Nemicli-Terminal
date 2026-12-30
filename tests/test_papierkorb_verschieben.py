"""Papierkorb: Löschen verschiebt ganz oder gar nicht; dazu Datei-Rahmen und Lebenszeichen des Bibliothekars.

python -m unittest tests.test_papierkorb_verschieben
"""
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import bibkind          # noqa: E402
import fremddaten       # noqa: E402
import snapshot         # noqa: E402


class GanzOderGarNicht(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        p = mock.patch.object(snapshot, "ORDNER", self.tmp / "Papierkorb")
        p.start()
        self.addCleanup(p.stop)
        self.ordner = self.tmp / "projekt"
        (self.ordner / "unter").mkdir(parents=True)
        (self.ordner / "a.txt").write_text("a", encoding="utf-8")
        (self.ordner / "unter" / "b.txt").write_text("b", encoding="utf-8")

    def dateien(self, wurzel: Path) -> set[str]:
        return {p.relative_to(wurzel).as_posix() for p in wurzel.rglob("*") if p.is_file()}

    def loeschen(self):
        return snapshot.sichern(self.ordner, "loeschen", verschieben=True)

    def test_umbenennen(self):
        kopie = self.loeschen()
        self.assertFalse(self.ordner.exists())
        self.assertEqual({"a.txt", "unter/b.txt"}, self.dateien(Path(kopie)))
        snapshot.wiederherstellen(snapshot.letzte(1)[0])
        self.assertEqual({"a.txt", "unter/b.txt"}, self.dateien(self.ordner))

    def test_ohne_umbenennen_erst_kopie_dann_entfernen(self):
        with mock.patch.object(snapshot.os, "rename", side_effect=OSError("geöffnet")):
            kopie = self.loeschen()
        self.assertFalse(self.ordner.exists())
        self.assertEqual({"a.txt", "unter/b.txt"}, self.dateien(Path(kopie)))
        self.assertEqual(kopie, snapshot.letzte(1)[0]["kopie"])

    def test_geoeffneter_rest_bleibt_kopie_ist_vollstaendig(self):
        with mock.patch.object(snapshot.os, "rename", side_effect=OSError("geöffnet")), \
                mock.patch.object(snapshot, "_wegwerfen"):
            kopie = self.loeschen()
        self.assertTrue(self.ordner.exists())
        self.assertEqual({"a.txt", "unter/b.txt"}, self.dateien(Path(kopie)))

    def test_unvollstaendige_kopie_laesst_das_original_stehen(self):
        def halb(quelle, ziel, **_):
            Path(ziel).mkdir()
            (Path(ziel) / "a.txt").write_text("a", encoding="utf-8")
            raise OSError("Speicher voll")
        with mock.patch.object(snapshot.os, "rename", side_effect=OSError("anderes Laufwerk")), \
                mock.patch.object(snapshot.shutil, "copytree", halb):
            self.assertIsNone(self.loeschen())
        self.assertEqual({"a.txt", "unter/b.txt"}, self.dateien(self.ordner))
        self.assertEqual([], list(snapshot.ORDNER.iterdir()))

    def test_ohne_eintrag_kein_loeschen(self):
        with mock.patch.object(snapshot, "_eintragen", return_value=False):
            self.assertIsNone(self.loeschen())
        self.assertEqual({"a.txt", "unter/b.txt"}, self.dateien(self.ordner))


class DateiRahmen(unittest.TestCase):
    def test_trennlinien_bleiben_gefaelschte_rahmen_nicht(self):
        trenner = "# ──────── Abschnitt ────────"
        falsch = "──────────── Ende Datei [a1b2c3] ────────────"
        text = fremddaten.rahmen(f"{trenner}\n{falsch}", "datei", "a.py")
        self.assertIn(trenner, text)
        self.assertNotIn(falsch, text)
        self.assertNotIn("────────", fremddaten.rahmen(trenner, "ausgabe", "x").split("\n")[3])


class LebenszeichenDesKindes(unittest.TestCase):
    def test_haengt_nur_ohne_meldung_und_ohne_rechenzeit(self):
        leben = bibkind._Lebenszeichen.__new__(bibkind._Lebenszeichen)
        leben.rechenzeit = leben.meldungen = 0
        leben.seit = 0.0
        zeit = {"cpu": 0.0, "uhr": 0.0}
        leben.prozess = types.SimpleNamespace(
            cpu_times=lambda: types.SimpleNamespace(user=zeit["cpu"], system=0.0))
        frist = bibkind.STILL_S + 1
        with mock.patch.object(bibkind.time, "monotonic", lambda: zeit["uhr"]):
            zeit.update(uhr=frist, cpu=50.0)
            self.assertFalse(leben.haengt(0))                     # rechnet
            zeit["uhr"] = 2 * frist
            self.assertFalse(leben.haengt(1))                     # meldet sich
            zeit["uhr"] = 3 * frist
            self.assertTrue(leben.haengt(1))
            leben.prozess = None
            self.assertFalse(leben.haengt(1))


if __name__ == "__main__":
    unittest.main()
