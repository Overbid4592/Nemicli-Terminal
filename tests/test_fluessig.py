"""Flüssige Oberfläche: schnelle Prozessliste der Wache, genaue Bildtakte, schnelles Einlesen im Terminal-Fenster."""

import os
import random
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

R = Path(__file__).resolve().parents[1]
for d in ("core", "tools", "engines", "ui", "tests"):
    if str(R / d) not in sys.path:
        sys.path.insert(0, str(R / d))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import psutil                                   # noqa: E402
import pyte                                     # noqa: E402
import terminal_fenster as TF                   # noqa: E402
import terminal_schnell as TS                   # noqa: E402
from wache import kitracker as K                # noqa: E402
from wache import prozessliste as P             # noqa: E402
from wache import sensoren as SE                # noqa: E402


class _AltSchirm(TF._NullbreiteAnhaengen, pyte.Screen):
    pass


class _AltKi(TF._NullbreiteAnhaengen, pyte.HistoryScreen):
    pass


def _stand(s):
    return ([[tuple(s.buffer[y][x]) for x in range(s.columns)] for y in range(s.lines)],
            s.cursor.x, s.cursor.y, tuple(s.cursor.attrs), set(s.dirty), s.title)


def _zufall(r: random.Random) -> str:
    teile = ["hallo welt ", "x" * 30, "ä ö ß │─╭ █▀", "Herz ❤️ da", "👩‍💻", "👍🏻", "e\u0301", "漢字", "\r\n", "\n", "\r", "\t", "\b",
             "\x1b[m", "\x1b[0m", "\x1b[1;3;4m", "\x1b[22;7m", "\x1b[27;39;49m", "\x1b[38;5;200m", "\x1b[;m", "\x1b[38;2;1m",
             "\x1b[H", "\x1b[2J", "\x1b[K", "\x1b[1K", "\x1b[2K", "\x1b[3A", "\x1b[2B", "\x1b[C", "\x1b[99999D", "\x1b[2L",
             "\x1b[M", "\x1b[4P", "\x1b[3@", "\x1b[5X", "\x1b[2;8r", "\x1b[r", "\x1b[4h", "\x1b[4l", "\x1b[?7l", "\x1b[?7h",
             "\x1b[?25l", "\x1b[?5h", "\x1b[?5l", "\x1b7", "\x1b8", "\x1bM", "\x1b[3S", "\x1b[1 q", "\x1b[>c", "\x1b[12\r3G",
             "\x1b]0;Titel\x07", "\x0e", "\x0f", "\x00", "\x7f"]
    if r.random() < 0.4:
        return "\x1b[%d;%dH" % (r.randint(0, 14), r.randint(0, 45))
    if r.random() < 0.4:
        return "\x1b[38;2;%d;2;3;48;2;9;8;%dm" % (r.randint(0, 255), r.randint(0, 255))
    return r.choice(teile)


class Einlesen(unittest.TestCase):
    def test_gleiches_ergebnis_wie_pyte(self):
        for schnell, alt in ((TF.Schirm, _AltSchirm), (TF.KiSchirm, _AltKi)):
            for keim in range(60):
                r = random.Random(keim)
                text = "".join(_zufall(r) for _ in range(150))
                a, b = schnell(40, 12), alt(40, 12)
                sa, sb = TS.Strom(a), pyte.Stream(b)
                i = 0
                while i < len(text):                      # beliebig zerschnitten: auch mitten in einer Folge
                    n = r.randint(1, 60)
                    sa.feed(text[i:i + n])
                    sb.feed(text[i:i + n])
                    i += n
                self.assertEqual(_stand(a), _stand(b), f"{schnell.__name__} Keim {keim}")

    def test_merker_bleiben_begrenzt(self):
        s = TF.Schirm(20, 4)
        strom = TS.Strom(s)
        for i in range(TS.FOLGEN_MAX + 50):
            strom.feed("\x1b[H\x1b[38;2;%d;%d;1mx" % (i % 256, i // 256))
        self.assertLessEqual(len(strom._sgr), TS.FOLGEN_MAX)
        self.assertLessEqual(len(s._zellen_je_stil), TS.STILE_MAX)


@unittest.skipUnless(os.name == "nt", "Windows-Abfrage")
class Prozessliste(unittest.TestCase):
    def test_stimmt_mit_psutil(self):
        eigen, liste = psutil.Process(), P.lesen()
        p = liste[eigen.pid]
        self.assertEqual((p.ppid, p.name.lower()), (eigen.ppid(), eigen.name().lower()))
        self.assertAlmostEqual(p.start, eigen.create_time(), places=3)
        self.assertGreater(p.rss, 1_000_000)
        self.assertGreater(p.threads, 0)
        self.assertEqual("System", liste[4].name)

    def test_sensor_meldet_start_und_ende(self):
        s = SE.ProzessSensor()
        s.sammeln()
        kind = subprocess.Popen([sys.executable, "-c", "input()", "merkmal-xyz"], stdin=subprocess.PIPE)
        try:
            time.sleep(0.3)
            start = next(e for e in s.sammeln() if e.aktion == "process_start" and e.pid == kind.pid)
            self.assertIn("merkmal-xyz", start.cmdline)
            self.assertTrue(start.exe and start.nutzer)
            self.assertAlmostEqual(start.start, psutil.Process(kind.pid).create_time(), places=3)
        finally:
            kind.communicate(b"\n")
        self.assertIn(kind.pid, [e.pid for e in s.sammeln() if e.aktion == "process_stop"])

    def test_festes_nur_einmal_gelesen(self):
        s = SE.ProzessSensor()
        alt = {9: P.Prozess(9, 1, "a.exe", 100.0, 1.0, 2_097_152, 3)}
        neu = {9: alt[9]._replace(cpu_s=2.0)}
        fest = {"name": "a.exe", "nutzer": "user", "exe": "", "cmdline": ""}
        with mock.patch.object(P, "lesen", side_effect=[alt, neu]), \
                mock.patch.object(s, "_fest_lesen", return_value=fest) as lesen, \
                mock.patch.object(SE.time, "monotonic", side_effect=[10.0, 12.0]):
            self.assertEqual(0.0, s.schnappschuss()[9]["cpu"])
            zweiter = s.schnappschuss()[9]
        self.assertEqual(1, lesen.call_count)
        self.assertAlmostEqual(50.0, zweiter["cpu"])
        self.assertEqual(2.0, zweiter["mem"])

    def test_neue_nummer_wird_neu_gelesen(self):
        s = SE.ProzessSensor()
        a = P.Prozess(9, 1, "a.exe", 100.0, 1.0, 1, 1)
        with mock.patch.object(P, "lesen", side_effect=[{9: a}, {9: a._replace(name="b.exe", start=200.0)}]), \
                mock.patch.object(s, "_fest_lesen", side_effect=lambda p: {"name": p.name, "nutzer": "", "exe": "", "cmdline": ""}):
            s.sammeln()
            self.assertEqual({("process_start", "b.exe"), ("process_stop", "a.exe")},
                             {(e.aktion, e.prozess) for e in s.sammeln()})

    def test_ohne_schnelle_liste_gilt_psutil(self):
        with mock.patch.object(P, "lesen", return_value=None):
            self.assertIn(os.getpid(), SE.ProzessSensor().schnappschuss())


class KiSensor(unittest.TestCase):
    def test_kurzlebiges_kind_wird_gemeldet_altes_nicht(self):
        b = K.KiBaum(eigen_pid=99)
        b.wurzel(10, 50.0, "Claude")
        s = K.KiProzessSensor(b)
        s._gescannt, s._erster = float("inf"), False
        liste = {10: P.Prozess(10, 1, "claude.exe", 50.0, 0, 1, 1), 11: P.Prozess(11, 10, "bash.exe", 60.0, 0, 1, 1),
                 12: P.Prozess(12, 11, "tool.exe", 61.0, 0, 1, 1), 13: P.Prozess(13, 10, "alt.exe", 40.0, 0, 1, 1),
                 99: P.Prozess(99, 10, "python.exe", 62.0, 0, 1, 1)}
        with mock.patch.object(P, "lesen", return_value=liste), \
                mock.patch.object(K.psutil, "Process", side_effect=psutil.NoSuchProcess(0)):
            self.assertEqual({(11, "bash.exe"), (12, "tool.exe")}, {(e.pid, e.prozess) for e in s.sammeln()})
            self.assertEqual([], s.sammeln())
            liste[10] = liste[10]._replace(start=500.0)               # Nummer neu vergeben
            s.sammeln()
        self.assertEqual({}, b.wurzeln)


if __name__ == "__main__":
    unittest.main()
