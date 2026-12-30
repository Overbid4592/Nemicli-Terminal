"""Umzug des Daten-Ordners (core/reich.py): was mitkommt, was zurückbleibt, Ziel auflösen, alte Journale."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for d in ("core", "engines", "tools"):
    p = str(ROOT / d)
    if p not in sys.path:
        sys.path.insert(0, p)

import paths  # noqa: E402
import reich  # noqa: E402


class Umzug(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.daten, self.programm = self.tmp / "daten", self.tmp / "programm"
        self.daten.mkdir()
        self.programm.mkdir()
        for name, wert in (("DATEN", self.daten), ("INSTALL", self.programm)):
            p = mock.patch.object(paths, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def test_liste_ohne_die_sperre_zu_lockern(self):
        for name in ("Assistenz", "Entpackt", "Debugbericht"):
            self.assertIn(name, paths.UMZUG_INHALT)
            self.assertNotIn(name, paths.DATEN_INHALT)             # DATEN_INHALT gibt Ordner für die KI frei
        self.assertTrue(set(paths.DATEN_INHALT) <= set(paths.UMZUG_INHALT))

    def test_assistenz_kommt_mit_und_backup_wird_genannt(self):
        for name in ("Assistenz", "Backup", "Cache"):
            (self.daten / name).mkdir()
            (self.daten / name / "a.txt").write_text("abc", encoding="utf-8")
        self.assertEqual([("Assistenz", 3)], reich.inhalt())
        self.assertEqual(["Backup"], reich.bleibt_zurueck())
        ziel = self.tmp / "neu"
        self.assertTrue(all(z.startswith("ok") for z in reich.umziehen(ziel)))
        self.assertEqual("abc", (ziel / "Assistenz" / "a.txt").read_text(encoding="utf-8"))
        self.assertTrue((self.daten / "Assistenz" / "a.txt").exists())   # Original bleibt
        self.assertFalse((ziel / "Backup").exists())

    def test_daten_beim_programm_nennen_nur_backup(self):
        (self.programm / "core").mkdir()
        self.assertEqual([], reich.bleibt_zurueck(self.programm))
        (self.programm / "Backup").mkdir()
        self.assertEqual(["Backup"], reich.bleibt_zurueck(self.programm))

    def test_ziel_wird_aufgeloest(self):
        with mock.patch.dict(os.environ, {"UMZUG_PROBE": str(self.tmp)}):
            self.assertEqual(self.tmp / "neu", reich.ziel_aus("%UMZUG_PROBE%/neu" if os.name == "nt"
                                                              else "$UMZUG_PROBE/neu"))
        self.assertTrue(reich.ziel_aus("neu").is_absolute())
        self.assertEqual(self.programm, reich.ziel_aus(""))        # „Beim Programm lassen“
        self.assertTrue(reich.zieht_um(self.programm))
        self.assertFalse(reich.zieht_um(self.daten))

    def test_altes_journal_am_ziel_wird_umbenannt(self):
        name = next(n for n in paths.UMZUG_INHALT if n.lower() == "chats")
        von, nach = self.daten / name, self.tmp / "neu" / name
        von.mkdir()
        nach.mkdir(parents=True)
        (von / "a.db").write_bytes(b"neu")
        (nach / "a.db").write_bytes(b"alt")
        (nach / "a.db-wal").write_bytes(b"alt")
        reich.umziehen(self.tmp / "neu")
        self.assertEqual(b"neu", (nach / "a.db").read_bytes())
        self.assertFalse((nach / "a.db-wal").exists())
        self.assertTrue((nach / "a.db-wal.alt").exists())          # nichts gelöscht


if __name__ == "__main__":
    unittest.main()
