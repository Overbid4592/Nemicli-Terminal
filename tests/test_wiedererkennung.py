"""Wiedererkennung der Wache: Fingerabdruck je Fall, getrennte Urteile, Sperre durch „echt“; geglättete Namen;
verschlüsselte Befehle nur im Speicher geprüft. Harmlose Beispiele, temporäre Datenbanken, kein Netz."""
import base64
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("tests", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

from wache import ereignisse as E, regeln as R, speicher as S, wiedererkennung as WE   # noqa: E402

SHA = "ab" * 32
TAG = 86400.0
JETZT = time.time()
SCHALTER = "-" + "Encoded" + "Command"          # zusammengesetzt wie in regeln.py


def _kodiert(text: str) -> str:
    return base64.b64encode(text.encode("utf-16-le")).decode("ascii")


def _speicher(test) -> S.Speicher:
    tmp = tempfile.TemporaryDirectory()
    test.addCleanup(tmp.cleanup)
    sp = S.Speicher(Path(tmp.name) / "w.db")
    test.addCleanup(sp.schliessen)
    return sp


def _fall(sp, regel="R003", schwere=E.Schwere.MITTEL, sha=SHA, cmd=r"C:\Temp\x\tool.exe --start", quelle="regel"):
    ev = E.Ereignis(E.PROZESS, "process_start", "Start tool.exe", zeit=time.time(), prozess="tool.exe",
                    exe=r"C:\Temp\x\tool.exe", eltern="explorer.exe", cmdline=cmd)
    sp.ereignisse_schreiben([ev])
    a = E.Alarm("Ausführung aus Temp", "x", schwere, regel, ereignis_id=ev.id, zeit=ev.zeit, subjekt="tool.exe",
                quelle=quelle)
    sp.alarme_schreiben([a])
    sp.messwerte_setzen(a.id, {"sha256": sha})
    return a


def _urteil(sp, a, status, wer, t):
    WE.kennung_fuer(sp, a)
    with mock.patch("time.time", return_value=t):
        sp.alarm_urteil(a.id, status, wer, "Begründung mit Beleg")


class Glaetten(unittest.TestCase):
    def test_wechselnde_nummern(self):
        a = R.glaetten(r"\SoftTask\S-1-5-21-111-222-333-1002\RefreshTask-128000000001615")
        b = R.glaetten(r"\SoftTask\S-1-5-21-444-555-666-1001\RefreshTask-128000000009999")
        self.assertEqual(a, b)
        self.assertEqual(R.glaetten("Dienst {0a1b2c3d-1111-2222-3333-444455556666}"), "Dienst {GUID}")
        self.assertEqual(R.glaetten("Port 8080"), "Port 8080")        # kurze Zahlen bleiben

    def test_subjekt_und_bekannt_schluessel(self):
        e1 = E.Ereignis(E.SYSTEM, "inventory_new_aufgabe", r"Neue geplante Aufgabe: \T\Aufgabe-1234567")
        e2 = E.Ereignis(E.SYSTEM, "inventory_new_aufgabe", r"Neue geplante Aufgabe: \T\Aufgabe-7654321")
        self.assertEqual(R.subjekt_von(e1), R.subjekt_von(e2))
        self.assertEqual(S.bekannt_schluessel(e1), S.bekannt_schluessel(e2))


class Verschluesselt(unittest.TestCase):
    def _ev(self, text):
        return E.Ereignis(E.PROZESS, "process_start", "Start", prozess="pwsh.exe", exe=r"C:\Programme\pwsh.exe",
                          eltern="explorer.exe", cmdline=f"pwsh.exe -NoProfile {SCHALTER} {_kodiert(text)}")

    def test_nur_befund_kein_klartext(self):
        k = R.kodiert_pruefen(self._ev("Get-Date").cmdline)
        self.assertEqual(k["zeichen"], len("Get-Date"))
        self.assertFalse(k["nachladen"])
        t = R.Regelwerk()._r001(self._ev("Get-Date"))
        self.assertIsNotNone(t)
        self.assertIn("im Speicher geprüft", t.text)
        self.assertNotIn("get-date", t.text.lower())
        self.assertLess(t.schwere, E.Schwere.KRITISCH)

    def test_nachladen_wird_kritisch(self):
        with mock.patch.object(R, "_NACHLADEN", ("get-date",)):
            t = R.Regelwerk()._r001(self._ev("Get-Date"))
        self.assertEqual(t.schwere, E.Schwere.KRITISCH)

    def test_fingerabdruck_folgt_dem_klartext(self):
        a = WE.befehl(self._ev("Get-Date").cmdline)
        self.assertEqual(a, WE.befehl(self._ev("Get-Date").cmdline))
        self.assertNotEqual(a, WE.befehl(self._ev("Get-Location").cmdline))


class Wiedererkennung(unittest.TestCase):
    def test_drei_urteile_an_zwei_tagen(self):
        sp = _speicher(self)
        _urteil(sp, _fall(sp), "harmlos", "PersonA", JETZT - 2 * TAG)
        _urteil(sp, _fall(sp), "harmlos", "PersonA", JETZT - 2 * TAG + 60)      # gleicher Weckruf: zählt nicht
        _urteil(sp, _fall(sp), "harmlos", "PersonB", JETZT - 2 * TAG + 3600)
        neu = _fall(sp)
        self.assertEqual(WE.durchgang([neu], sp), [neu])                        # 2 Urteile, 1 Tag: noch nicht
        _urteil(sp, _fall(sp), "harmlos", "PersonA", JETZT - TAG)
        self.assertEqual(WE.durchgang([neu], sp), [])
        jetzt = sp.alarm(neu.id)
        self.assertEqual((jetzt.status, jetzt.urteil_von), ("harmlos", S.WIEDERERKANNT))
        self.assertTrue(WE.geschlossen_abholen())

    def _vertraut(self, sp):
        for i, t in enumerate((JETZT - 3 * TAG, JETZT - 2 * TAG, JETZT - TAG)):
            _urteil(sp, _fall(sp), "harmlos", f"Person{i}", t)

    def test_anderer_stand_oder_befehl_bleibt_laut(self):
        sp = _speicher(self)
        self._vertraut(sp)
        a, b = _fall(sp, sha="cd" * 32), _fall(sp, cmd=r"C:\Temp\x\tool.exe --anders")
        self.assertEqual(len(WE.durchgang([a, b], sp)), 2)

    def _wiederholen(self, sp, a, cmd=r"C:\Temp\x\tool.exe --start", merken=True):
        ev = E.Ereignis(E.PROZESS, "process_start", "Start tool.exe", zeit=time.time(), prozess="tool.exe",
                        exe=r"C:\Temp\x\tool.exe", eltern="explorer.exe", cmdline=cmd,
                        extra={"alarm": a.id} if merken else {})
        sp.ereignisse_schreiben([ev])
        self.assertEqual("gezaehlt", sp.alarm_zaehlen(a.id, ev.zeit))

    def _durchgang(self, sp, a, sha=SHA):
        with mock.patch("wache.herkunft.fingerabdruck", return_value={"sha256": sha}):
            return WE.durchgang([a], sp)

    def test_verdichteter_alarm_nur_wenn_alles_derselbe_fall_ist(self):
        sp = _speicher(self)
        self._vertraut(sp)
        gleich = _fall(sp)
        self._wiederholen(sp, gleich)
        self._wiederholen(sp, gleich)
        self.assertEqual([], self._durchgang(sp, gleich))                       # dreimal genau dasselbe
        fremd = _fall(sp)
        self._wiederholen(sp, fremd)
        self._wiederholen(sp, fremd, cmd=r"C:\Temp\x\tool.exe --anders")
        self.assertEqual([fremd], self._durchgang(sp, fremd))                   # ein anderer Befehl steckt mit drin
        getauscht = _fall(sp)
        self._wiederholen(sp, getauscht)
        self.assertEqual([getauscht], self._durchgang(sp, getauscht, sha="cd" * 32))   # Datei inzwischen anders
        ohne_beleg = _fall(sp)
        self._wiederholen(sp, ohne_beleg, merken=False)
        self.assertEqual([ohne_beleg], self._durchgang(sp, ohne_beleg))         # Ereignis fehlt: nicht belegbar
        self.assertEqual("offen", sp.alarm(fremd.id).status)

    def test_wiederholung_waehrend_der_pruefung_haelt_offen(self):
        sp = _speicher(self)
        self._vertraut(sp)
        a, echt = _fall(sp), sp.wk_stand

        def stand(k):
            self._wiederholen(sp, a, cmd=r"C:\Temp\x\tool.exe --anders")
            return echt(k)
        with mock.patch.object(sp, "wk_stand", stand):
            self.assertEqual([a], self._durchgang(sp, a))
        self.assertEqual("offen", sp.alarm(a.id).status)

    def test_echt_sperrt_fuer_immer(self):
        sp = _speicher(self)
        self._vertraut(sp)
        _urteil(sp, _fall(sp), "echt", "Nutzer", JETZT)
        self._vertraut(sp)
        neu = _fall(sp)
        self.assertEqual(WE.durchgang([neu], sp), [neu])

    def test_gesehen_setzt_zurueck(self):
        sp = _speicher(self)
        self._vertraut(sp)
        _urteil(sp, _fall(sp), "gesehen", "PersonA", JETZT)
        neu = _fall(sp)
        self.assertEqual(WE.durchgang([neu], sp), [neu])

    def test_automatische_urteile_zaehlen_nicht(self):
        sp = _speicher(self)
        for i, t in enumerate((JETZT - 3 * TAG, JETZT - 2 * TAG, JETZT - TAG)):
            _urteil(sp, _fall(sp), "harmlos", S.VORPRUEFER if i % 2 else S.WIEDERERKANNT, t)
        neu = _fall(sp)
        self.assertEqual(WE.durchgang([neu], sp), [neu])

    def test_kritisch_mengenregel_und_ml_nie(self):
        sp = _speicher(self)
        self._vertraut(sp)
        self.assertFalse(WE.geeignet(_fall(sp, schwere=E.Schwere.KRITISCH)))
        self.assertFalse(WE.geeignet(_fall(sp, regel="R008")))
        self.assertFalse(WE.geeignet(_fall(sp, regel="ML-001", quelle="ml")))

    def test_ohne_sha_kein_fingerabdruck(self):
        sp = _speicher(self)
        a = _fall(sp, sha="")
        with mock.patch("wache.herkunft.fingerabdruck", return_value={}):
            self.assertEqual(WE.kennung_fuer(sp, a), "")

    def test_automatisch_geschlossen_bleibt_belastet(self):
        sp = _speicher(self)
        a = _fall(sp)
        sp.alarm_urteil(a.id, "harmlos", S.WIEDERERKANNT, "wiedererkannt")
        self.assertIn(r"c:\temp\x\tool.exe", sp.offene_pfade())


class ElternPfad(unittest.TestCase):
    """Ein gleichnamiger Elternprozess von einem anderen Ort ist ein anderer Fall."""

    def _start(self, eltern_exe):
        from wache import sensoren
        s = sensoren.ProzessSensor()
        basis = {"nutzer": "", "cpu": 0.0, "mem": 1.0, "threads": 1, "cmdline": ""}
        eltern = {**basis, "pid": 5, "ppid": 1, "name": "starter.exe", "start": 100.0, "exe": eltern_exe}
        kind = {**basis, "pid": 6, "ppid": 5, "name": "tool.exe", "start": 200.0, "exe": r"C:\Temp\x\tool.exe"}
        with mock.patch.object(s, "schnappschuss", side_effect=[{5: eltern}, {5: eltern, 6: kind}]):
            s.sammeln()
            return next(e for e in s.sammeln() if e.aktion == "process_start")

    def test_pfad_steht_im_ereignis_und_im_fingerabdruck(self):
        a, b = self._start(r"C:\Program Files\x\starter.exe"), self._start(r"C:\Users\Public\starter.exe")
        self.assertEqual(r"C:\Users\Public\starter.exe", b.extra.get("eltern_exe"))
        alarm = E.Alarm("t", "x", E.Schwere.MITTEL, "R003")
        kennungen = [WE.kennung(alarm, e, sha_exe=SHA) for e in (a, b)]
        self.assertTrue(all(kennungen))
        self.assertNotEqual(*kennungen)


if __name__ == "__main__":
    unittest.main()
