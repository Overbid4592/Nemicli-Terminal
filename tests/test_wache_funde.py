"""Wache: Pfade mit beiden Trennzeichen in den KI-Regeln, Rotation des Aktions-Protokolls, Baseline nur aus dem
fertigen Vollscan, Rücknahme stiller Paare, Kalenderdaten der Erinnerungen, Bildschirmkante der Kugel.

Nur synthetische Daten in temporären Ordnern; kein Modell, kein Netz."""
import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("core", "engines", "tools", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

from wache import erinnerungen as ER, justierung as J, kitracker as K, vollscan as VS   # noqa: E402
from wache.ereignisse import KI, Ereignis                                              # noqa: E402
from wache.regeln import Regelwerk                                                     # noqa: E402

# Zur Laufzeit zusammengesetzt (wie in kitracker.py); erfundene Ordner unter einem Test-Benutzer
ORDNER = ".s" + "sh"
BROWSER_PROFIL = "C:\\Users\\test_user\\AppData\\Local\\Browser\\User Data\\Default"
NEMI_ZEILE = "2026-01-01 10:00:00 | liest  | datei_lesen | ausgeführt | Test | Datei lesen: C:\\x\\a.md → Ergebnis: ok\n"


def _tat(cmd="", datei="", art="befehl", ki="Claude Code"):
    return Ereignis(KI, "ki_tat", f"{ki} · x: {cmd or datei}", prozess=ki, cmdline=cmd, datei=datei,
                    extra={"ki": ki, "quelle": "claude_code", "art": art})


class PfadeBeideTrennzeichen(unittest.TestCase):
    def setUp(self):
        self.r = Regelwerk()

    def regeln(self, e):
        return [a.regel for a in self.r.pruefen(e)]

    def test_schluesselordner_mit_beiden_trennzeichen(self):
        for pfad in (f"C:\\Users\\test_user\\{ORDNER}\\id_test", f"C:/Users/test_user/{ORDNER}/id_test",
                     f"/c/Users/test_user/{ORDNER}/id_test", f"~/{ORDNER}/id_test", f"{ORDNER}/id_test"):
            self.assertEqual(self.regeln(_tat(cmd=f"type {pfad}")), ["R019"], pfad)
            self.assertEqual(self.regeln(_tat(datei=pfad, art="lesen")), ["R019"], pfad)

    def test_persoenlichkeiten_mit_schraegstrich(self):
        pfad = "E:/Daten/Persoenlichkeiten/X/kern.json"
        self.assertEqual(self.regeln(_tat(datei=pfad, art="lesen")), ["R019"])
        self.assertEqual(self.regeln(_tat(datei=pfad, art="lesen", ki="NemiCLI · X")), [])

    def test_harmlose_pfade_bleiben_still(self):
        self.assertEqual(self.regeln(_tat(cmd="git status && ls ./src/.github")), [])
        self.assertEqual(self.regeln(_tat(datei="C:/Projekte/demo/.venv/a.py", art="lesen")), [])

    def test_autostart_ordner_mit_schraegstrich(self):
        pfad = "C:/Users/test_user/AppData/Roaming/Microsoft/Windows/Start Menu/Programs/Startup/x.lnk"
        self.assertIn("R021", self.regeln(_tat(datei=pfad, art="schreiben")))

    def test_sitzungsdaten_eine_ebene_tiefer(self):
        self.assertEqual(self.regeln(_tat(datei=BROWSER_PROFIL + "\\Network\\Coo" + "kies", art="lesen")), ["R019"])
        self.assertEqual(self.regeln(_tat(datei=BROWSER_PROFIL + "\\Coo" + "kies", art="lesen")), ["R019"])
        self.assertEqual(self.regeln(_tat(datei=BROWSER_PROFIL + "\\Cache\\data_1", art="lesen")), [])


class ProtokollRotation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ordner = Path(tmp.name)
        self.log = self.ordner / "aktionen.log"
        self.log.write_text(NEMI_ZEILE * 3, encoding="utf-8")
        self.sensor = K.KiProtokollSensor(self.ordner / "stand.json",
                                          quellen=[("nemicli", self.ordner, "aktionen.log", K.nemi_taten)])
        self.sensor.sammeln()

    def weg(self):
        return [e.extra["wie"] for e in self.sensor.sammeln() if e.aktion == "ki_protokoll_weg"]

    def test_alte_rotation_erklaert_kein_kuerzen(self):
        alt = self.log.with_suffix(".log.1")
        alt.write_text(NEMI_ZEILE, encoding="utf-8")
        frueher = time.time() - 3600
        os.utime(alt, (frueher, frueher))
        self.log.write_text(NEMI_ZEILE, encoding="utf-8")
        self.assertEqual(self.weg(), ["gekürzt"])

    def test_echte_rotation_meldet_nichts(self):
        os.replace(self.log, self.log.with_suffix(".log.1"))          # wie tools/protokoll.py: umbenennen
        self.log.write_text(NEMI_ZEILE, encoding="utf-8")
        self.assertEqual(self.weg(), [])


class BaselineNurFertigerLauf(unittest.TestCase):
    def test_laufender_vollscan_zaehlt_nicht(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = Path(tmp.name) / "vollscan.db"
        c = sqlite3.connect(str(db))
        c.executescript(VS.SCHEMA)
        c.execute("INSERT INTO laeufe (id, laufwerke, ausgelassen, fertig) VALUES (1, ?, '[]', 1)",
                  (json.dumps(["C:\\"]),))
        c.execute("INSERT INTO laeufe (id, laufwerke, ausgelassen, fertig) VALUES (2, '[]', '[]', 0)")
        c.executemany("INSERT INTO dateien (pfad, laufwerk, groesse, mtime, code, lauf, erstmals) "
                      "VALUES (?, 'C:\\', 1, 1.0, 1, 2, ?)",
                      [("C:\\Test\\Alt\\a.exe", 1), ("C:\\Test\\Neu\\b.exe", 2)])
        c.executemany("INSERT INTO code (pfad, status, lauf) VALUES (?, 'Valid', ?)",
                      [("C:\\Test\\Alt\\a.exe", 1), ("C:\\Test\\Neu\\b.exe", 2)])
        c.commit()
        c.close()
        b = VS.Baseline(db)
        self.addCleanup(b.schliessen)
        self.assertTrue(b.aktualisieren())
        self.assertEqual(b.lauf, 1)
        self.assertEqual(b.datei("C:\\Test\\Alt\\a.exe"), (1.0, 0.0, 1.0))
        self.assertEqual(b.datei("C:\\Test\\Neu\\b.exe"), (0.0, 1.0, 0.0))      # erst im laufenden Vollscan
        self.assertEqual(b.ordner("C:\\Test\\Alt"), 1.0)
        self.assertEqual(b.ordner("C:\\Test\\Neu"), 0.0)


class RueckgaengigStillePaare(unittest.TestCase):
    def _rueckgaengig(self, alt: str, was: str = "stumme_paare"):
        sp = mock.MagicMock()
        sp.justierungen.return_value = [{"was": was, "alt": alt, "neu": "[]", "wer": "Nutzer",
                                         "begruendung": "zum Testen"}]
        gespeichert = {}
        cfg = mock.MagicMock(load=lambda: {}, save=lambda daten: gespeichert.update(daten) or True)
        with mock.patch.object(J, "_config", lambda: cfg), mock.patch.object(J, "_protokollieren"):
            text = J.letzte_rueckgaengig(sp)
        return text, gespeichert

    def test_subjekt_mit_apostroph(self):
        paare = ["R008@test's.exe", "R004@beispiel.exe"]
        text, gespeichert = self._rueckgaengig(str(paare))
        self.assertIn("Zurückgenommen", text)
        self.assertEqual(gespeichert["wache"]["stumme_paare"], paare)

    def test_schalter_bleibt_ein_schalter(self):
        for alt, wert in (("True", True), ("False", False)):         # der Text „False“ gälte sonst als an
            _, gespeichert = self._rueckgaengig(alt, "netz")
            self.assertIs(gespeichert["wache"]["netz"], wert)

    def test_unlesbar_wird_nicht_gespeichert(self):
        text, gespeichert = self._rueckgaengig("['R008@x.exe'")
        self.assertIn("Nicht zurückgenommen", text)
        self.assertEqual(gespeichert, {})


class ErinnerungKalender(unittest.TestCase):
    JETZT = datetime(2026, 1, 10, 12, 0)

    def test_ungueltiges_datum_ist_zeitfehler(self):
        for um in ("31.02. 18:00", "2026-13-01 10:00", "30.02.2026 08:00"):
            with self.assertRaises(ER.Zeitfehler, msg=um):
                ER.zeit_aus(um=um, jetzt=self.JETZT)

    def test_gueltiges_datum_wie_bisher(self):
        self.assertEqual(datetime.fromtimestamp(ER.zeit_aus(um="24.01. 18:00", jetzt=self.JETZT)),
                         datetime(2026, 1, 24, 18, 0))


class KugelBildschirmkante(unittest.TestCase):
    def test_rechte_kante_wird_skaliert(self):
        try:
            from PySide6.QtCore import QPoint, QRect
            from wache import kugel as KU
        except Exception as exc:                                   # ohne PySide6
            self.skipTest(f"PySide6 fehlt: {exc}")
        schirm = [(QPoint(0, 0), 1.5, QRect(0, 0, 1280, 720))]
        with mock.patch.object(KU, "_schirme_nativ", return_value=schirm):
            self.assertEqual(KU._logisch(1920, 1080), QPoint(1280, 720))
            self.assertEqual(KU._logisch(960, 540), QPoint(640, 360))


if __name__ == "__main__":
    unittest.main()
