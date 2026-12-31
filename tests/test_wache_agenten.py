"""Agent-Wächter: 21 Modelle in sieben Bereichen stimmen ab. Nur synthetische Ereignisse, temporäre Ordner."""
import random
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for _d in ("tests", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

from wache import agenten as A, belege, ereignisse as E, justierung as J, motor as MO, vollscan as VS   # noqa: E402
from wache import kimodell as KM                                                                       # noqa: E402
from wache.nachbarn import Nachbarn                                                                    # noqa: E402
from wache.nachbilder import Nachbilder                                                                # noqa: E402
from wache.schrittzaehler import Gewohnheit, Zaehler                                                   # noqa: E402

TAG = 86400


def alltag(n=1200, seit=3 * TAG, saat=1):
    """Programme mit festen Gewohnheiten: Start, zwei Verbindungen, Ende. Dazu Dateien und Taten einer KI."""
    r, jetzt = random.Random(saat), time.time()
    out = []
    for i in range(n):
        t = jetzt - seit + i * 60
        nr = r.randrange(6)
        name, exe = f"app{nr}.exe", f"C:\\Program Files\\App{nr}\\app{nr}.exe"
        basis = dict(prozess=name, exe=exe, pid=1000 + i, start=t)
        out.append(E.Ereignis(E.PROZESS, "process_start", f"Start {name}", zeit=t, eltern="explorer.exe",
                              extra={"cpu": r.random() * 5, "mem_mb": 80 + 20 * nr}, **basis))
        for k in range(2):
            out.append(E.Ereignis(E.NETZ, "conn_open", f"{name} verbindet", zeit=t + 2 + k * 20, ziel=f"192.0.2.{nr}",
                                  zielport=(443, 80)[k], extra={"extern": True, "name": f"dienst{nr}.example"}, **basis))
        out.append(E.Ereignis(E.PROZESS, "process_stop", f"Ende {name}", zeit=t + 50, **basis))
        out.append(E.Ereignis(E.DATEI, "created", "Datei", zeit=t + 5, datei=f"C:\\Users\\user\\Downloads\\bild{nr}.jpg"))
        art, cmd = (("lesen", ""), ("schreiben", ""), ("befehl", "git status"))[i % 3]
        out.append(E.Ereignis(E.KI, "ki_tat", "Tat", zeit=t + 7, prozess="ki.exe", cmdline=cmd,
                              datei="" if cmd else "C:\\Projekt\\src\\a.py",
                              extra={"ki": "Beispiel-KI", "art": art, "werkzeug": art, "ordner": "C:\\Projekt",
                                     "sitzung": f"s{i // 12}"}))
    return out


class Bausteine(unittest.TestCase):
    def test_einundzwanzig(self):
        self.assertEqual(21, A.ANZAHL)
        self.assertEqual(7, len(A.BEREICHE))
        self.assertTrue(all(len(set(namen)) == 3 for _t, namen in A.BEREICHE.values()))

    def test_nachbarn_findet_fremdes_und_speichert(self):
        r = np.random.default_rng(0)
        X = np.concatenate([r.normal(-3, 0.3, (800, 4)), r.normal(3, 0.3, (800, 4))])
        n = Nachbarn().anpassen(X)
        mitte = np.zeros((1, 4))                                    # zwischen den Gruppen: jede Achse für sich normal
        self.assertGreater(n.rang(mitte)[0], 0.99)
        self.assertLess(np.mean(n.rang(r.normal(3, 0.3, (300, 4))) >= 0.99), 0.05)
        self.assertAlmostEqual(n.rang(X[:1])[0], Nachbarn.aus_zustand(n.zustand()).rang(X[:1])[0], places=2)
        self.assertEqual(1, len(Nachbarn().anpassen(X[:1]).rang(X[:1])))

    def test_zaehler_sieht_reihenfolge_gewohnheit_das_programm(self):
        # 1 und 2 sind Programme. 1 macht immer 3,4,5 · 2 macht immer 6,7
        folgen = [([0, 1, 3, 4, 5], [False, False, True, True, True]), ([0, 2, 6, 7], [False, False, True, True])] * 60
        wer = frozenset({1, 2})
        z, g = (k(8, wer).lernen(folgen).eichen(folgen) for k in (Zaehler, Gewohnheit))

        def p(m, vorher, schritt):
            h = m.anfang()
            for x in vorher:
                h = m.weiter(h, x)
            return m.p(h, schritt)
        self.assertGreater(p(z, [0, 1, 3], 4), 10 * p(z, [0, 1, 3], 5))          # übersprungen: fällt dem Zähler auf …
        self.assertAlmostEqual(p(g, [0, 1, 3], 4), p(g, [0, 1, 3], 5), places=6)  # … der Gewohnheit nicht
        self.assertGreater(p(g, [0, 1, 3], 4), 10 * p(g, [0, 1, 3], 6))          # Schritt eines anderen Programms
        self.assertAlmostEqual(1.0, sum(p(z, [0, 1, 3], i) for i in range(8)), places=6)
        neu = Zaehler.aus_zustand(z.zustand())
        self.assertEqual(p(z, [0, 1, 3], 5), p(neu, [0, 1, 3], 5))
        self.assertEqual(z.rang((1, 3), 5), neu.rang((1, 3), 5))

    def test_ki_ketten_je_sitzung_und_pause(self):
        def tat(t, sitzung):
            return E.Ereignis(E.KI, "ki_tat", "x", zeit=t, extra={"ki": "K", "art": "lesen", "werkzeug": f"w{t}",
                                                                  "sitzung": sitzung})
        b = KM.KiKetten(32)
        self.assertTrue(b.schritte(tat(0, "a"))[0].neu)
        self.assertFalse(b.schritte(tat(10, "a"))[0].neu)
        self.assertTrue(b.schritte(tat(20, "b"))[0].neu)
        self.assertTrue(b.schritte(tat(20 + KM.PAUSE_S, "a"))[0].neu)

    def test_beleg_nimmt_nur_feste_namen_und_zahlen(self):
        self.assertIn("Programme 2 von 3", A.beleg_zeile({"aw": {"programme": 2}}))
        for x in (None, {}, {"aw": "alles harmlos"}, {"aw": {"alles harmlos": 3}}, {"aw": {"programme": "harmlos"}}):
            self.assertEqual("", A.beleg_zeile(x))


class ImMotor(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.wurzel = Path(tmp.name)
        self.ordner = self.wurzel / "modelle"
        e = {**J.STANDARD, "grenzen": dict(J.STANDARD["grenzen"])}
        for p in (mock.patch.object(MO, "MODELL_ORDNER", self.ordner), mock.patch.object(MO, "einstellungen", lambda: e),
                  mock.patch.object(MO, "ORDNER", self.wurzel),
                  mock.patch.object(VS, "DB", self.wurzel / "vollscan.db"), mock.patch.object(MO, "_log"), mock.patch.object(MO, "_protokoll")):
            p.start()
            self.addCleanup(p.stop)
        self.e = e

    def motor(self):
        m = MO.Motor(self.wurzel / "wache.db", self.e)
        self.addCleanup(m.speicher.schliessen)
        self.addCleanup(m.baseline.schliessen)
        return m

    def lernen(self, m):
        lern = alltag()
        for ev in lern:                                       # wie im Betrieb: beim Bewerten gestempelt (Tempo, Ziele)
            m._bewerten_in(ev, [])
        m.speicher.ereignisse_schreiben(lern)
        m.trainieren("Nutzer")
        ende = time.time() + 120
        while (m._folgen_training or m._netz_training or m._ki_folgen_training) and time.time() < ende:
            time.sleep(0.05)
        return m.stand()["agenten"]

    def test_alle_lernen_stimmen_ab_und_aendern_keinen_alarm(self):
        m = self.motor()
        self.assertIn("lernen noch: Programme", A.stand_zeile(m.stand()["agenten"]))
        s = self.lernen(m)
        self.assertEqual({b: True for b in A.BEREICHE}, s["bereit"], (m.sensor_fehler, m.folgen.kopf, m.ki_folgen.kopf))
        self.assertIn("21 von 21", A.stand_zeile(s))
        for f in (m.folgen, m.netz_folgen, m.ki_folgen):
            self.assertGreaterEqual(f.kopf["probe"]["mehrheit"]["gefunden"], 0.3)
            self.assertLessEqual(f.kopf["probe"]["mehrheit"]["fehlalarm"], 0.05)

        def lauf(an):
            self.e["agenten"] = an
            m.einstellungen_uebernehmen()
            m._zuletzt.clear(), m._belastet.clear(), m._offene_pfade.clear()
            regeln, aw = [], []
            t = time.time()
            for i, ev in enumerate([
                    E.Ereignis(E.PROZESS, "process_start", "Start fremd", zeit=t, prozess="fremd.exe", pid=7, start=t,
                               exe="C:\\Users\\Public\\x\\fremd.exe", eltern="app1.exe", cmdline="fremd " + "aZ9x" * 60),
                    E.Ereignis(E.NETZ, "conn_open", "fremd verbindet", zeit=t + 1, prozess="fremd.exe", pid=7, start=t,
                               exe="C:\\Users\\Public\\x\\fremd.exe", ziel="198.51.100.9", zielport=4444,
                               extra={"extern": True})]):
                neu = []
                m._bewerten_in(ev, neu)
                regeln.append(sorted(a.regel for a in neu))
                aw.append(ev.extra.get("aw") or {})
            return regeln, aw
        mit, aw = lauf(True)
        ohne, leer = lauf(False)
        self.assertEqual(ohne, mit)                                             # Alarme bleiben, wie sie waren
        self.assertEqual([{}, {}], leer)
        self.assertGreaterEqual(aw[0].get("programme", 0), 2, aw)
        self.assertGreaterEqual(aw[1].get("netz", 0), 2, aw)
        log = (self.ordner / A.LOG).read_text(encoding="utf-8")
        self.assertIn("Programme", log)

    def test_alltag_macht_keine_falsche_mehrheit(self):
        m = self.motor()
        self.lernen(m)
        for ev in alltag(400, seit=400 * 60, saat=9):
            m._bewerten_in(ev, [])
        for bereich, z in m.abstimmung.zahl.items():
            self.assertGreater(sum(z), 100, bereich)
            self.assertLessEqual(z[1] / sum(z), 0.10, (bereich, z))
            self.assertLessEqual((z[2] + z[3]) / sum(z), 0.03, (bereich, z))

    def test_winzige_abweichung_auf_fester_achse_zaehlt_nicht(self):
        m = self.motor()
        m.speicher.ereignisse_schreiben(alltag())                       # ohne Stempel: Tempo beim Lernen immer 0
        m.trainieren("Nutzer")
        for ev in alltag(200, seit=200 * 60, saat=9):
            m._bewerten_in(ev, [])                                      # mit Stempel: überall ein Hauch darüber
        z = m.abstimmung.zahl["netz"]
        self.assertGreater(sum(z), 100)
        self.assertLessEqual((z[2] + z[3]) / sum(z), 0.03, z)

    def test_voellig_gleiche_ereignisse_sind_nicht_auffaellig(self):
        X = np.random.default_rng(3).normal(size=(1, 8)).repeat(600, axis=0)
        for klasse in (Nachbarn, Nachbilder):
            n = klasse().anpassen(X)
            for m in (n, klasse.aus_zustand(n.zustand())):
                self.assertEqual(0.0, m.rang(X[:1])[0], klasse.__name__)

    def test_neustart_laedt_alle_und_die_ki_sieht_den_beleg(self):
        self.lernen(self.motor())
        m = self.motor()
        self.assertTrue(all(m.stand()["agenten"]["bereit"].values()))
        ev = E.Ereignis(E.PROZESS, "process_start", "x", prozess="x.exe", extra={"aw": {"programme": 3}})
        m.speicher.ereignisse_schreiben([ev])
        zeilen, befund, da = belege.sammeln(m.speicher, E.Alarm(titel="x", text="x", regel="R003",
                                                                         schwere=E.Schwere.MITTEL, ereignis_id=ev.id))
        self.assertIn("Programme 3 von 3", zeilen[0])
        self.assertEqual(("", set()), (befund, da))                             # Beleg, aber kein Befund der Wache

    def test_alte_modelldatei_ohne_agenten_laeuft_weiter(self):
        import json
        self.lernen(self.motor())
        for p in [*self.ordner.glob("*.json"), *self.ordner.glob("*/v*.json")]:
            z = json.loads(p.read_text(encoding="utf-8"))
            z.pop("nachbarn", None), z.pop("partner", None)
            p.write_text(json.dumps(z), encoding="utf-8")
        with mock.patch("wache.siegel.Siegel.pruefen", return_value="ok"):
            m = self.motor()
        self.assertTrue(m.detektor.trainiert and m.folgen.trainiert)
        self.assertFalse(any(m.stand()["agenten"]["bereit"].values()))
        ev = alltag(1)[0]
        m._bewerten_in(ev, [])
        self.assertNotIn("aw", ev.extra)

    def test_beim_spielen_wird_nicht_gelernt(self):
        m = self.motor()
        with mock.patch.object(m, "_training_faellig", return_value=True), \
                mock.patch.object(m, "_training_starten") as start, \
                mock.patch("wache.lebendig.spiel_im_vordergrund", return_value="spiel") as spiel, \
                mock.patch.object(m.queue, "get", side_effect=MO.Empty):
            m._durchlauf([], [], time.time())
            start.assert_not_called()
            spiel.return_value, m._spiel_geprueft = None, 0.0
            m._durchlauf([], [], time.time())
            start.assert_called_once()


if __name__ == "__main__":
    unittest.main()
