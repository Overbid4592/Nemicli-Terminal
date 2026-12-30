"""Wache mit ungültigem Unicode in Namen (einzelne Surrogate) – nur mit nachgebauten Daten, ohne echte Dateien."""
import ctypes
import json
import sqlite3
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

from wache import ordnerwache as OW, vollscan as VS, zeichen as Z      # noqa: E402
from wache.ereignisse import DATEI, Ereignis                            # noqa: E402
from wache.speicher import Speicher                                     # noqa: E402

KAPUTT = "C:\\x\\a\ud800.exe"
LESBAR = "C:\\x\\a\\ud800.exe"


class Zeichen(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "w.db"

    def _frei(self):
        c = sqlite3.connect(self.db, timeout=0.2)
        try:
            c.execute("BEGIN IMMEDIATE")
            c.rollback()
        finally:
            c.close()

    def test_sauber(self):
        self.assertEqual(Z.sauber(KAPUTT), LESBAR)
        self.assertEqual(Z.sauber("Müller 😀"), "Müller 😀")
        self.assertEqual(Z.sauber({"a": [KAPUTT, 1]}), {"a": [LESBAR, 1]})
        with mock.patch.object(Z.os.path, "lexists", lambda p: p == KAPUTT):
            self.assertEqual(Z.echter_pfad(LESBAR), KAPUTT)

    def test_ereignis_wird_gespeichert(self):
        s = Speicher(self.db)
        self.addCleanup(s._c.close)
        e = Ereignis(DATEI, "file_created", "Datei", datei=KAPUTT)
        e.extra = {"spaeter": KAPUTT}                    # nach dem Anlegen dazugekommen
        s.ereignisse_schreiben([e])
        gelesen = s.ereignisse(5)[0]
        self.assertEqual((gelesen.datei, gelesen.extra["spaeter"]), (LESBAR, LESBAR))

    def test_fehler_laesst_die_datenbank_frei(self):
        s = Speicher(self.db)
        self.addCleanup(s._c.close)
        gut, falsch = Ereignis(DATEI, "a", "gut"), Ereignis(DATEI, "a", "falsch")
        falsch.pid = object()
        with self.assertRaises(sqlite3.Error):
            s.ereignisse_schreiben([gut, falsch])
        self.assertFalse(s._c.in_transaction)
        self._frei()
        s.ereignisse_schreiben([gut])
        self.assertEqual(s.anzahl_ereignisse(), 1)

    def test_vollscan_schreibt_weiter(self):
        c = sqlite3.connect(self.db, factory=Z.Verbindung)
        self.addCleanup(c.close)
        c.executescript(VS.SCHEMA)
        c.executemany("INSERT INTO luecken VALUES (?,?,?)", [(1, KAPUTT, "x")])
        self.assertIn(LESBAR, c.execute("SELECT * FROM luecken").fetchone())

    def test_watchdog_puffer(self):
        from watchdog.observers import winapi
        Z.watchdog_haerten()
        for lesen, art in ((winapi._parse_event_buffer, winapi.FileNotifyInformation),
                           (winapi._parse_extended_event_buffer, winapi.FileNotifyExtendedInformation)):
            puffer, namen = b"", ["gut.txt", "a\ud800.exe", "ende😀.txt"]
            for i, n in enumerate(namen):
                roh = n.encode("utf-16-le", "surrogatepass")
                laenge = -(-(art.FileName.offset + len(roh)) // 8) * 8
                kopf = art()
                kopf.Action, kopf.FileNameLength = 1, len(roh)
                kopf.NextEntryOffset = laenge if i < len(namen) - 1 else 0
                puffer += (ctypes.string_at(ctypes.addressof(kopf), art.FileName.offset) + roh).ljust(laenge, b"\0")
            self.assertEqual([e[1] for e in lesen(puffer)], namen)
            self.assertEqual([e[0] for e in lesen(puffer)], [1, 1, 1])

    def test_ausgefallener_beobachter(self):
        def beobachter(lebt, faden, ort):
            return NS(is_alive=lambda: lebt, emitters=[NS(is_alive=lambda: faden, watch=NS(path=ort))])
        hier = str(self.db.parent)
        self.assertFalse(Z.beobachter_tot(beobachter(True, True, hier)))
        self.assertTrue(Z.beobachter_tot(beobachter(True, False, hier)))
        self.assertFalse(Z.beobachter_tot(beobachter(True, False, hier + "_fehlt")))
        self.assertTrue(Z.beobachter_tot(beobachter(False, True, hier)))

    def test_fehlender_ordner_nimmt_anderen_nicht_die_echtzeit(self):
        w = OW.Ordnerwache(melden=lambda *a: None)
        da = self.db.parent / "da"
        da.mkdir()
        w.ordner = {"1": NS(pfad=da, an=True, geladen=True, geprueft=1.0, rel=lambda p: None),
                    "2": NS(pfad=self.db.parent / "fehlt", an=True, geladen=True, geprueft=1.0, rel=lambda p: None)}
        self.addCleanup(w._beobachter_stopp)
        w._beobachter_abgleichen()
        self.assertEqual(w._beobachtet, (str(da),))
        self.assertTrue(w._observer.is_alive())

    def test_dateisensor_mit_fehlendem_ordner_und_gescheitertem_start(self):
        from wache import sensoren as SE
        s = SE.DateiSensor([str(self.db.parent), str(self.db.parent / "fehlt")], None)
        self.addCleanup(s.stop)
        s.start()
        self.assertTrue(s._observer.is_alive())
        self.assertEqual([str(self.db.parent / "fehlt")], s.fehlgeschlagen)
        s.stop()
        with mock.patch("watchdog.observers.api.BaseObserver.start", side_effect=OSError("x")):
            with self.assertRaises(OSError):
                s.start()
        self.assertIsNone(s._observer)
        s.start()                                                     # der nächste Takt gelingt
        self.assertTrue(s._observer.is_alive())

    def test_neu_vergebene_pid_ist_ein_neuer_prozess(self):
        from wache import sensoren as SE

        def stand(name, start, gelesen=True):
            return {7: {"pid": 7, "ppid": 0, "name": name, "start": start, "start_gelesen": gelesen, "nutzer": "",
                        "exe": "", "cmdline": "", "cpu": 0.0, "mem": 0.0, "threads": 1}}
        s = SE.ProzessSensor()
        with mock.patch.object(s, "schnappschuss", side_effect=[stand("a.exe", 100.0), stand("a.exe", 100.0),
                                                                stand("b.exe", 200.0), stand("b.exe", 0.0, False)]):
            s.sammeln()
            self.assertEqual([], s.sammeln())
            self.assertEqual([("process_start", "b.exe"), ("process_stop", "a.exe")],
                             [(e.aktion, e.prozess) for e in s.sammeln()])
            self.assertEqual([], s.sammeln())                         # Startzeit nur gerade nicht lesbar

    def test_listen_als_json(self):
        ziel = self.db.parent
        with mock.patch.object(OW, "basis", return_value=ziel):
            OW._liste_schreiben("probe.json", [{"rel": KAPUTT}])
        text = next(ziel.rglob("probe.json")).read_text(encoding="utf-8")
        self.assertEqual(json.loads(text)[0]["rel"], KAPUTT)


if __name__ == "__main__":
    unittest.main()
