"""Nachbilder, Prüfstand und Uhrzeit-Merkmale der Wache. Nur synthetische Ereignisse, temporäre Ordner."""
import random
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for _d in ("core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

from wache import detektor as D, ereignisse as E, merkmale as M, pruefstand as P   # noqa: E402
from wache.nachbilder import Nachbilder   # noqa: E402

SAMSTAG = datetime(2026, 11, 14, 10, 0)


def _ereignisse(n, tage, start=SAMSTAG):
    r = random.Random(1)
    out = []
    for i in range(n):
        ts = (start + timedelta(days=tage * i / n)).timestamp()
        nr = r.randrange(8)
        if i % 3:
            out.append(E.Ereignis(E.PROZESS, "process_start", "x", zeit=ts, prozess=f"app{nr}.exe",
                                  exe=f"C:\\Programme\\App{nr}\\app{nr}.exe", eltern="explorer.exe",
                                  extra={"cpu": r.random() * 20, "mem_mb": 100 + 40 * nr}))
        else:
            out.append(E.Ereignis(E.NETZ, "conn_open", "x", zeit=ts, prozess=f"app{nr}.exe", ziel="192.0.2.1",
                                  exe=f"C:\\Programme\\App{nr}\\app{nr}.exe", zielport=443, extra={"extern": True}))
    return out


def _merkmale():
    m = M.ProzessMerkmale()
    m.profile_setzen({f"app{i}.exe": {"anzahl": 200, "exes": f"C:\\Programme\\App{i}\\app{i}.exe",
                                      "eltern": "explorer.exe", "nutzer": "", "stunden": [0] * 24, "kinder": "",
                                      "ports": "443"} for i in range(8)}, set())
    return m


class Basis(unittest.TestCase):
    def detektor(self, **k):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pfad = Path(tmp.name) / "prozesse.json"
        return D.Detektor(self.pfad, _merkmale(), **k)


class Uhr(Basis):
    def test_kurzes_gedaechtnis_macht_den_montag_nicht_auffaellig(self):
        d = self.detektor()
        d.trainieren(_ereignisse(900, 1.5))                                    # nur Wochenende gelernt
        self.assertFalse(d.uhr)
        montag = _ereignisse(300, 0.3, SAMSTAG + timedelta(days=2))
        anteil = np.mean([d.ist_anomalie(d.bewerten(e)[0]) for e in montag])
        self.assertLess(anteil, 0.10)

    def test_ab_fuenf_tagen_mit_wochenende_zaehlt_sie(self):
        self.assertTrue(D.uhr_belegt(_ereignisse(600, 6)))
        self.assertFalse(D.uhr_belegt(_ereignisse(600, 4.5, SAMSTAG + timedelta(days=2))))      # nur Werktage

    def test_stand_wird_gespeichert(self):
        d = self.detektor(schatten=True)
        lern = _ereignisse(900, 1.5)
        d.trainieren(lern)
        neu = D.Detektor(self.pfad, _merkmale(), schatten=True)
        self.assertFalse(neu.uhr)
        self.assertAlmostEqual(d.schatten_rang(lern[5]), neu.schatten_rang(lern[5]), places=2)
        self.assertEqual(d.bewerten(lern[5])[0], neu.bewerten(lern[5])[0])


class NachbilderTests(Basis):
    def test_unpassende_kombination_faellt_auf(self):
        r = np.random.default_rng(0)
        a = r.normal(size=(2000, 1))
        X = np.hstack([a, a, -a, r.normal(size=(2000, 1))])                    # drei Achsen hängen zusammen
        n = Nachbilder().anpassen(X)
        passt, passt_nicht = np.array([[1.0, 1.0, -1.0, 0.0]]), np.array([[1.0, -1.0, 1.0, 0.0]])
        self.assertLess(n.rang(passt)[0], 0.97)
        self.assertGreater(n.rang(passt_nicht)[0], n.rang(passt)[0])

    def test_nur_im_schatten(self):
        d = self.detektor()
        d.trainieren(_ereignisse(300, 1))
        self.assertIsNone(d.schatten_rang(_ereignisse(3, 1)[0]))               # andere Detektoren: aus


class PruefstandTests(Basis):
    def test_misst_beide_und_aendert_nichts(self):
        d = self.detektor(schatten=True)
        lern = _ereignisse(1200, 6)
        d.trainieren(lern)
        vorher = [(e.prozess, e.exe, e.eltern, e.zielport) for e in lern]
        r = P.messen(lern, d.vektoren)
        self.assertTrue(r["ok"])
        self.assertEqual(vorher, [(e.prozess, e.exe, e.eltern, e.zielport) for e in lern])
        self.assertEqual(set(P.FAELLE), set(r["wald"]["faelle"]))
        self.assertGreater(r["netz"]["faelle"]["Ort und Eltern"], 0.5)         # grob Fremdes wird gefunden
        self.assertIn("Isolation Forest", P.zeile(r))

    def test_zu_wenig_daten(self):
        self.assertFalse(P.messen(_ereignisse(50, 1), None)["ok"])
        self.assertIn("noch nicht", P.zeile(None))


if __name__ == "__main__":
    unittest.main()
