"""Weniger Last im Dauerbetrieb: Bildtakt der Wache-Kugel, Dateisuche mit os.scandir, Kopfvergleich der Medien."""
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    if str(ROOT / sub) not in sys.path:
        sys.path.insert(0, str(ROOT / sub))

import indexdb as I          # noqa: E402
import startseite as S       # noqa: E402


class Dateisuche(unittest.TestCase):
    def setUp(self):
        self.ordner = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.ordner, True)

    def _datei(self, name: str, alter_s: float = 0) -> Path:
        p = self.ordner / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * 10)
        if alter_s:
            t = time.time() - alter_s
            os.utime(p, (t, t))
        return p

    def test_bilder_neueste_zuerst_und_unterordner(self):
        alt = self._datei("a.png", 600)
        neu = self._datei("Unter/b.JPG", 60)
        self._datei("notiz.txt")
        self.assertEqual([neu, alt], I._bild_dateien(self.ordner))
        self.assertEqual([], I._bild_dateien(self.ordner / "fehlt"))

    def test_verknuepfter_ordner_wird_nicht_betreten(self):
        if os.name != "nt":
            self.skipTest("Junction nur unter Windows")
        import _winapi
        fremd = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, fremd, True)
        (fremd / "fremd.png").write_bytes(b"x")
        _winapi.CreateJunction(str(fremd), str(self.ordner / "Link"))
        self.addCleanup(os.rmdir, self.ordner / "Link")         # entfernt nur die Verknüpfung
        eigen = self._datei("eigen.png")
        self.assertEqual([eigen], I._bild_dateien(self.ordner))

    def test_neue_dateien_zaehlt_nur_passende_juengere(self):
        self._datei("alt.png", 3600)
        self._datei("neu.png")
        self._datei("neu.txt")
        self.assertEqual(1, S._neue_dateien(self.ordner, (".png",), time.time() - 600))
        self.assertEqual(0, S._neue_dateien(self.ordner / "fehlt", (".png",), 0))

    def test_kopf_gleich_erst_nach_ruhezeit(self):
        p = self._datei("bild.png", I.KOPF_RUHIG_S + 60)
        kopf = I._medien_text("video", p)[0]                    # Video: Kopf ohne Bildinhalt
        self.assertTrue(I._kopf_gleich(p, kopf))
        frisch = self._datei("frisch.png")
        self.assertFalse(I._kopf_gleich(frisch, I._medien_text("video", frisch)[0]))


class VollscanSignatur(unittest.TestCase):
    def test_gleiche_bytes_ohne_neue_signaturpruefung(self):
        import hashlib
        from wache import vollscan as VS
        ordner = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, ordner, True)
        datei = ordner / "probe.dll"
        datei.write_bytes(b"synthetisch")
        sha = hashlib.sha256(b"synthetisch").hexdigest()
        gefragt = []
        herkunft = NS(signatur=lambda pfad: gefragt.append(pfad) or {"status": "NotSigned", "signierer": ""})
        self.assertEqual((sha, "Valid", "Beispiel"), VS._fingerabdruck(str(datei), herkunft, (sha, "Valid", "Beispiel")))
        self.assertEqual([], gefragt)
        self.assertEqual((sha, "NotSigned", ""), VS._fingerabdruck(str(datei), herkunft, ("anders", "Valid", "X")))
        self.assertEqual((sha, "NotSigned", ""), VS._fingerabdruck(str(datei), herkunft, (sha, "NotSigned", "")))
        self.assertEqual(2, len(gefragt))                       # geändert oder vorher unsigniert: neu prüfen


class KugelTakt(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ROOT / "tests"))
        import qt_testhilfe  # noqa: F401
        from wache import kugel
        self.K = kugel

    def _kugel(self, **fenster):
        f = dict(schleife_laeuft=False, _film=None, schlaeft=True, beschaeftigt=False, schwebt=False,
                 ablage=False, _druck=None, arbeit=0.0)
        f.update(fenster)
        return NS(fenster=NS(**f), _gespuer=None, _gezeigt=True)

    def test_schlaf_und_versteckt_langsamer(self):
        puls = self.K.Kugel._puls_ms
        self.assertEqual(self.K.PULS_SCHLAF_MS, puls(self._kugel()))
        self.assertEqual(self.K.PULS_MS, puls(self._kugel(schlaeft=False)))
        self.assertEqual(self.K.PULS_MS, puls(self._kugel(schwebt=True)))       # Maus drüber: flüssig
        self.assertEqual(self.K.PULS_MS, puls(self._kugel(arbeit=0.4)))
        versteckt = self._kugel()
        versteckt._gezeigt = False
        self.assertEqual(self.K.PULS_VERSTECKT_MS, puls(versteckt))
        musik = self._kugel()
        musik._gespuer = object()                                               # rechnet mit der echten Zeit
        self.assertEqual(self.K.PULS_SCHLAF_MS, puls(musik))


if __name__ == "__main__":
    unittest.main()
