"""Wache: unbekannte Zertifikatswurzel, eigene exe, Sperre gegen doppelte Scans – ohne echten Scan."""
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

from wache import herkunft as H          # noqa: E402
from wache import scanlauf as SL         # noqa: E402
from wache import systemstand as SY      # noqa: E402


def _eintrag(**k):
    return dict({"art": "autostart", "name": "x", "pfad": r"C:\Program Files\x.exe", "detail": "",
                 "status": "Valid", "neu": 0}, **k)


class Wurzel(unittest.TestCase):
    def test_unbekannte_wurzel_zaehlt_wie_unsigniert(self):
        self.assertEqual("UntrustedRoot", H._STATUS[0x800B0109])
        for code in (0x800B010C, 0x800B0111, 0x800B0101):          # gesperrt, misstraut, abgelaufen
            self.assertEqual("NotTrusted", H._STATUS[code])
        self.assertEqual(SY.ampel(_eintrag(status="UntrustedRoot"))[0],
                         SY.ampel(_eintrag(status="NotSigned"))[0])
        self.assertEqual(SY.ROT, SY.ampel(_eintrag(status="NotTrusted"))[0])

    def test_eigene_exe_mit_passender_liste_wird_nicht_rot(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        exe = tmp / "Users" / "user" / "NemiCLI" / "NemiCLI.exe"
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b"MZ eigen")
        summe = H.sha256_datei(str(exe))
        (exe.parent / H.SUMMEN_DATEI).write_text(f"{summe}  NemiCLI.exe\n", encoding="utf-8")
        self.assertFalse(H.eigene_bestaetigt(str(exe)))                       # Liste neben fremder Datei belegt nichts
        self.assertEqual(SY.ROT, SY.ampel(_eintrag(status="UntrustedRoot", pfad=str(exe)))[0])
        p = mock.patch.object(H, "installationsordner", return_value=os.path.normcase(str(exe.parent)))
        p.start()
        self.addCleanup(p.stop)
        self.assertTrue(H.eigene_bestaetigt(str(exe)))
        farbe, grund = SY.ampel(_eintrag(status="UntrustedRoot", pfad=str(exe)))
        self.assertEqual(SY.GELB, farbe)
        self.assertIn(SY.PUNKTE["eigen"][1], grund)
        # Liste passt nicht: kein Bonus, bleibt rot
        (exe.parent / H.SUMMEN_DATEI).write_text("0" * 64 + "  NemiCLI.exe\n", encoding="utf-8")
        self.assertFalse(H.eigene_bestaetigt(str(exe)))
        self.assertEqual(SY.ROT, SY.ampel(_eintrag(status="UntrustedRoot", pfad=str(exe)))[0])
        # fremder Name nie
        fremd = exe.with_name("anders.exe")
        fremd.write_bytes(b"MZ eigen")
        self.assertFalse(H.eigene_bestaetigt(str(fremd)))


class Sperre(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for p in (mock.patch.object(SL, "ORDNER", self.tmp), mock.patch.object(SL, "ordner_anlegen", lambda: None)):
            p.start()
            self.addCleanup(p.stop)

    def test_nur_ein_lauf_je_art(self):
        self.assertTrue(SL.sperre_nehmen("voll"))
        self.assertFalse(SL.sperre_nehmen("voll"))              # derselbe lebende Prozess hält sie
        self.assertTrue(SL.sperre_nehmen("schnell"))             # andere Art: eigene Sperre
        SL.sperre_lassen("voll")
        self.assertTrue(SL.sperre_nehmen("voll"))

    def test_sperre_eines_beendeten_laufs_gilt_nicht(self):
        (self.tmp / "vollscan.lock").write_text(f"999999 {time.time()}", encoding="utf-8")
        self.assertTrue(SL.sperre_nehmen("voll"))
        self.assertIn(str(os.getpid()), (self.tmp / "vollscan.lock").read_text(encoding="utf-8"))

    def test_fremde_sperre_wird_nicht_geloescht(self):
        (self.tmp / "vollscan.lock").write_text(f"999999 {time.time()}", encoding="utf-8")
        SL.sperre_lassen("voll")
        self.assertTrue((self.tmp / "vollscan.lock").exists())


if __name__ == "__main__":
    unittest.main()
