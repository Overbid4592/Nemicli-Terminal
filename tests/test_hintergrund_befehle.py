"""Befehle im Hintergrund: die KI bekommt Anfang und Ende der Ausgabe, und mit NemiCLI endet auch der Befehl.
Dazu: „Verwerfen“ im Office fragt nach, bevor nicht gespeicherte Arbeit weg ist."""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "engines", "tools", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import actions as A            # noqa: E402
import fremddaten              # noqa: E402
import hintergrund as H        # noqa: E402
import lernschleife            # noqa: E402

LANG = "ANFANG\n" + "\n".join(f"Zeile {i}" for i in range(3000)) + "\nZUSAMMENFASSUNG: 1 Fehler"


class AusgabeMitEnde(unittest.TestCase):
    def setUp(self):
        H._test_reset()
        self.addCleanup(H._test_reset)

    def _lauf(self, code):
        with mock.patch.object(A, "_powershell", return_value=NS(returncode=code, stdout=LANG, stderr="")), \
                mock.patch.object(A, "_ist_admin", return_value=False):
            return A._befehl_roh({"befehl": "Get-Date"}).text

    def test_befehl_behaelt_anfang_und_ende(self):
        for code in (0, 1):
            text = self._lauf(code)
            self.assertIn("ANFANG", text)
            self.assertIn("ZUSAMMENFASSUNG: 1 Fehler", text)
            self.assertIn("ausgelassen", text)
            self.assertLess(len(text), A.MAX_OUT + 1500)

    def test_kurze_ausgabe_bleibt_ganz(self):
        self.assertEqual("kurz", A._cut_enden("kurz"))

    def _fertig(self, ergebnis, wer="ada"):
        meldungen = []

        async def arbeit():
            return NS(text=ergebnis, ok=True)

        async def lauf():
            nr = H.starten("befehl", "⚙ Tests", arbeit, wer)
            await H._AUFGABEN[nr]["task"]
            return nr
        with mock.patch.object(lernschleife, "melden", side_effect=lambda t, w, **k: meldungen.append(t[:k["max_zeichen"]])):
            nr = asyncio.run(lauf())
        return nr, meldungen[0]

    def test_fertigmeldung_nennt_ende_und_wo_der_rest_steht(self):
        nr, text = self._fertig(fremddaten.rahmen(LANG, "ausgabe", "PowerShell"))
        self.assertIn("ANFANG", text)
        self.assertIn("ZUSAMMENFASSUNG: 1 Fehler", text)
        self.assertIn(f"nummer: {nr}", text)
        kennung = text.split("Kennung [", 1)[1].split("]", 1)[0]
        self.assertGreaterEqual(text.count(f"[{kennung}]"), 3)          # der Rahmen um Fremdtext bleibt geschlossen

    def test_aufgaben_zeigt_ein_ganzes_ergebnis_nur_der_eigenen(self):
        nr, _ = self._fertig("erste Zeile\n" + "x" * 2000 + "\nletzte Zeile")
        with mock.patch("persoenlichkeiten.active", return_value=NS(key="ada")):
            self.assertIn("erste Zeile\n" + "x" * 2000 + "\nletzte Zeile", A._aufgaben({"nummer": nr}))
            self.assertIn("Keine Aufgabe #99 von dir", A._aufgaben({"nummer": "#99"}))
        with mock.patch("persoenlichkeiten.active", return_value=NS(key="bob")):
            self.assertNotIn("erste Zeile", A._aufgaben({"nummer": nr}))


def _lebt(pid):
    import psutil
    try:
        return psutil.Process(pid).is_running()
    except psutil.Error:
        return False


def _warten(bedingung, s=8.0):
    ende = time.monotonic() + s
    while time.monotonic() < ende:
        if bedingung():
            return True
        time.sleep(0.05)
    return bedingung()


@unittest.skipUnless(os.name == "nt", "Windows")
class EndeMitNemiCLI(unittest.TestCase):
    """Alle Prozesse hier startet der Test selbst: Python-Programme, die nur warten."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(tmp.cleanup)
        self.pid = Path(tmp.name) / "pid.txt"
        self.addCleanup(self._weg)

    def _weg(self):
        if self.pid.exists() and _lebt(int(self.pid.read_text())):
            subprocess.run(["taskkill", "/F", "/PID", self.pid.read_text()], capture_output=True)

    def _nummer(self):
        self.assertTrue(_warten(lambda: self.pid.exists() and self.pid.read_text().strip(), 30))
        return int(self.pid.read_text())

    def _code(self, danach="time.sleep(40)"):
        return f"import os,time,pathlib; pathlib.Path({str(self.pid)!r}).write_text(str(os.getpid())); {danach}"

    def test_laufender_befehl_endet_wenn_nemicli_hart_endet(self):
        eltern = subprocess.Popen([sys.executable, "-c", (
            f"import sys; sys.path[:0]={[str(ROOT / d) for d in ('core', 'engines', 'tools', 'ui')]!r}\n"
            "import actions, pathlib\n"
            f"actions._powershell([sys.executable, '-c', {self._code()!r}], pathlib.Path.cwd())")],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(eltern.wait)
        self.addCleanup(eltern.kill)
        nr = self._nummer()
        self.assertTrue(_lebt(nr))
        eltern.kill()
        self.assertTrue(_warten(lambda: not _lebt(nr)))

    def test_fertiger_befehl_laesst_gestartetes_programm_leben(self):
        start = (f"import subprocess,sys; subprocess.Popen([sys.executable,'-c',{self._code()!r}],"
                 "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)")
        r = A._powershell([sys.executable, "-c", start], Path.cwd())
        self.assertEqual(0, r.returncode)
        nr = self._nummer()
        time.sleep(0.5)
        self.assertTrue(_lebt(nr))

    def test_alles_anhalten_beendet_den_befehl_sofort(self):
        H._test_reset()
        self.addCleanup(H._test_reset)

        async def lauf():
            H.starten("befehl", "⚙ wartet", lambda: asyncio.to_thread(
                A._powershell, [sys.executable, "-c", self._code()], Path.cwd()), "ada")
            await asyncio.to_thread(self._nummer)
            self.assertEqual(["⚙ wartet"], H.alles_anhalten())
        beginn = time.monotonic()
        with mock.patch.object(lernschleife, "melden"):
            asyncio.run(lauf())                               # wartet auf die Fäden wie beim Beenden
        self.assertLess(time.monotonic() - beginn, 20)
        nr = self._nummer()
        self.assertTrue(_warten(lambda: not _lebt(nr)))

    def test_abbruch_trifft_auch_unterprozesse_ohne_prozessliste(self):
        start = (f"import subprocess,sys,time; subprocess.Popen([sys.executable,'-c',{self._code()!r}],"
                 "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); time.sleep(40)")
        import threading
        fertig = []

        def lauf():
            try:
                A._powershell([sys.executable, "-c", start], Path.cwd())
            except subprocess.TimeoutExpired:
                fertig.append(True)
        with mock.patch.object(A, "_prozessbaum_beenden"):
            t = threading.Thread(target=lauf)
            t.start()
            nr = self._nummer()
            A.befehl_stoppen()
            t.join(15)
        self.assertEqual([True], fertig)
        self.assertTrue(_warten(lambda: not _lebt(nr)))

    def test_beenden_ruft_es_auf(self):
        self.assertIn("alles_anhalten()", (ROOT / "Hauptprogramm" / "main_start.py").read_text(encoding="utf-8"))


class Verwerfen(unittest.TestCase):
    def setUp(self):
        import office_fenster as OF
        import office_sicherung as SI
        self.OF, self.SI = OF, SI
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.o = Path(tmp.name)
        d = SI.ordner(self.o); d.mkdir(parents=True, exist_ok=True)
        for sid in ("eins", "offen"):
            (d / f"{sid}.md").write_text("Text", encoding="utf-8")
            (d / f"{sid}.json").write_text(json.dumps({"app": "schreiben", "titel": sid, "datei": f"{sid}.md",
                                                       "zeit": time.time()}), encoding="utf-8")
        self.fenster = NS(ordner=str(self.o), stapel=1, _seiten=lambda: [NS(_sicherung_id="offen")])

    def _titel(self):
        return sorted(e["titel"] for e in self.SI.vorhanden(self.o))

    def test_nein_behaelt_alles(self):
        with mock.patch.object(self.OF, "ja_nein", return_value=False) as frage:
            self.OF.sicherungen_verwerfen(self.fenster)
        self.assertIn("„eins“", frage.call_args.args[1])
        self.assertNotIn("„offen“", frage.call_args.args[1])
        self.assertEqual(["eins", "offen"], self._titel())

    def test_ja_loescht_nur_die_angezeigten(self):
        with mock.patch.object(self.OF, "ja_nein", return_value=True):
            self.OF.sicherungen_verwerfen(self.fenster)
        self.assertEqual(["offen"], self._titel())

    def test_beide_oberflaechen_fragen(self):
        import office_quick as OQ
        with mock.patch.object(self.OF, "ja_nein", return_value=False) as frage:
            OQ.Bruecke.verwerfen(NS(fenster=self.fenster, sicherungen_zeigen=lambda: None))
            self.OF.StartSeite._sicherungen_verwerfen(NS(fenster=self.fenster, sicherungen_zeigen=lambda: None))
        self.assertEqual(2, frage.call_count)
        self.assertEqual(["eins", "offen"], self._titel())


if __name__ == "__main__":
    unittest.main()
