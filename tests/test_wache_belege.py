"""Nachweis für Bauproben und selbst gesammelte Belege: Was gilt, was nicht gilt, und wann die Wache einen unklaren
Alarm noch einmal vorlegt."""
import asyncio
import os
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

from wache import belege as B, ereignisse as E, herkunft as H, nachweis as N, speicher as S, wecker as W   # noqa: E402

ZERT = "ab" * 32
GUELTIG = {"status": "Valid", "signierer": "NemiCLI", "gueltig": True, "abdruck": ZERT}


class _MitProbe(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ordner = Path(tmp.name).resolve() / "NemiCLI"
        (self.ordner / N.BEIWERK / "paket").mkdir(parents=True)
        self.exe = self.ordner / "NemiCLI.exe"
        self.exe.write_bytes(b"programm")
        (self.ordner / N.BEIWERK / "paket" / "a.dll").write_bytes(b"bibliothek")
        self.sig = dict(GUELTIG)
        for name in ("_pruefen", "signatur"):
            p = mock.patch.object(H, name, side_effect=lambda *_a, **_k: dict(self.sig))
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(N, "eigener_abdruck", return_value=ZERT)
        p.start()
        self.addCleanup(p.stop)

    def nachweis(self, **k):
        (self.ordner / N.DATEI_NAME).write_bytes(
            N.inhalt(self.ordner, "1.2", "Test", **k).encode("utf-8-sig") + b"\r\n# SIG # Begin signature block\r\n# x")

    def grund(self, **k):
        b = N.pruefen(str(self.exe), **k)
        self.assertFalse(b["gueltig"])
        return b["grund"]


class Nachweis(_MitProbe):
    def test_gueltig(self):
        self.assertIsNone(N.pruefen(str(self.exe)))
        self.nachweis()
        b = N.pruefen(str(self.exe))
        self.assertTrue(b["gueltig"], b["grund"])
        self.assertEqual("1.2", b["version"])
        zeile = H.signatur_zeile(str(self.exe))
        self.assertTrue(zeile.startswith("signiert:"))
        self.assertIn("Nachweis gültig", zeile)
        self.assertFalse(H.eigene_bestaetigt(str(self.exe)))            # zählt nicht als installierte Fassung

    def test_laufzeitdatei_daneben_stoert_nicht(self):
        self.nachweis()
        (self.ordner / ".zustand").write_text("x", encoding="utf-8")
        self.assertTrue(N.pruefen(str(self.exe))["gueltig"])

    def test_veraenderte_exe_und_fremde_dll(self):
        self.nachweis()
        (self.ordner / "version.dll").write_bytes(b"fremd")
        self.assertIn("Programmordner", self.grund())
        self.assertIn("VORSICHT", H.signatur_zeile(str(self.exe)))
        (self.ordner / "version.dll").unlink()
        self.assertTrue(N.pruefen(str(self.exe))["gueltig"])
        (self.ordner / N.BEIWERK / "paket" / "a.dll").write_bytes(b"anderer inhalt")
        self.assertIn("Programmordner", self.grund())
        self.exe.write_bytes(b"programm, veraendert")
        self.assertIn("SHA-256", self.grund())

    def test_fremdes_zertifikat_mit_gleichem_namen(self):
        self.nachweis()
        self.sig["abdruck"] = "cd" * 32
        self.assertIn("Zertifikat", self.grund())

    def test_unsigniert_oder_veraendert(self):
        self.nachweis()
        self.sig.update(status="HashMismatch", gueltig=False)
        self.assertIn("HashMismatch", self.grund())

    def test_anderer_ordner(self):
        self.nachweis()
        neu = self.ordner.with_name("Kopie")
        os.rename(self.ordner, neu)
        b = N.pruefen(str(neu / "NemiCLI.exe"))
        self.assertIn("anderen Ordner", b["grund"])

    def test_frist(self):
        self.nachweis(jetzt=time.time() - 3 * 86400)
        self.assertIn("Zeitraum", self.grund())
        self.assertTrue(N.pruefen(str(self.exe), zeit=time.time() - 3 * 86400 + 60)["gueltig"])
        self.nachweis(stunden=9999)                                     # wird auf die Höchstdauer gekürzt
        self.assertLessEqual(N.pruefen(str(self.exe))["bis"], time.time() + N.HOECHSTENS_S)

    def test_ohne_eigenes_zertifikat_gilt_nichts(self):
        self.nachweis()
        self.assertIn("nicht feststellbar", self.grund(abdruck=""))

    def test_ungueltiger_nachweis_sticht_die_anmeldung(self):
        self.nachweis()
        self.exe.write_bytes(b"getauscht")
        with mock.patch("wache.ausweis.angemeldete_exe", return_value=True):
            self.assertIn("VORSICHT", H.signatur_zeile(str(self.exe)))


class Belege(_MitProbe):
    def setUp(self):
        super().setUp()
        self.sp = S.Speicher(self.ordner.parent / "wache.db")
        self.addCleanup(self.sp.schliessen)

    def alarm(self, status="offen", wer="", exe=None, sha=None, regel="R003"):
        exe = str(exe or self.exe)
        ev = E.Ereignis(E.PROZESS, "process_start", "Start", prozess=Path(exe).name, exe=exe)
        a = E.Alarm(titel="Ausführung aus temporärem Pfad", text="x", regel=regel, schwere=E.Schwere.HOCH,
                    ereignis_id=ev.id, subjekt=Path(exe).name)
        self.sp.ereignisse_schreiben([ev])
        self.sp.alarme_schreiben([a])
        self.sp.messwerte_setzen(a.id, {"sha256": sha or H.sha256_datei(exe)})
        if status != "offen":
            self.sp.alarm_urteil(a.id, status, wer, "Beleg fehlt noch, bitte beobachten")
        return self.sp.alarm(a.id)

    def test_nachweis_steht_als_befund_ausserhalb_des_rahmens(self):
        self.nachweis()
        a = self.alarm()
        B.vorbereiten(self.sp, [a])
        text = W.auftrag_text([a], self.sp, "Test")
        ende = text.rindex("Ende Messwerte")
        self.assertIn("⭑ NemiCLI-Befund: Bauprobe 1.2, signierter Nachweis gültig", text[ende:])

    def test_ungueltiger_grund_bleibt_im_rahmen(self):
        self.nachweis()
        (self.ordner / "version.dll").write_bytes(b"fremd")
        zeilen, befund, da = B.sammeln(self.sp, self.alarm())
        self.assertEqual("", befund)
        self.assertTrue(any("UNGÜLTIG" in z for z in zeilen))
        self.assertNotIn(B.NACHWEIS, da)

    def test_getauschte_datei_belegt_nichts(self):
        self.nachweis()
        zeilen, befund, da = B.sammeln(self.sp, self.alarm(sha="0" * 64))
        self.assertTrue(any("VERÄNDERT" in z for z in zeilen))
        self.assertEqual(("", set()), (befund, da))

    def test_unklarer_alarm_kommt_erst_mit_neuem_beleg_wieder(self):
        a = self.alarm("gesehen", "Persönlichkeit")
        B.merken(self.sp, [self.sp.alarm(a.id)])
        self.sp.messwerte_setzen(a.id, {**self.sp.messwerte(a.id), "nach": 0})
        self.assertEqual([], B.faellige(self.sp))
        self.nachweis()
        self.assertEqual([a.id], [x.id for x in B.faellige(self.sp)])
        B.vorbereiten(self.sp, [self.sp.alarm(a.id)])
        self.assertIn("Neu seitdem", B.fuer_weckruf(a.id)[1])
        B.merken(self.sp, [self.sp.alarm(a.id)])
        self.assertEqual([], B.faellige(self.sp))                      # derselbe Beleg weckt nicht zweimal

    def test_grenze_und_urteil_des_nutzers(self):
        a = self.alarm("gesehen", "Persönlichkeit")
        n = self.alarm("gesehen", "Nutzer")
        self.nachweis()
        self.assertEqual([a.id], [x.id for x in B.faellige(self.sp)])
        self.sp.messwerte_setzen(a.id, {**self.sp.messwerte(a.id), "nach": B.MAX_NACH})
        self.assertEqual([], B.faellige(self.sp))
        self.assertEqual("gesehen", self.sp.alarm(n.id).status)

    def test_echt_zur_selben_datei_ist_ein_neuer_beleg(self):
        fremd = self.ordner.parent / "werkzeug.exe"
        fremd.write_bytes(b"werkzeug")
        a = self.alarm("gesehen", "Persönlichkeit", exe=fremd)
        self.assertEqual([], B.faellige(self.sp))
        self.alarm("echt", "Persönlichkeit", exe=fremd, regel="R011")
        self.assertEqual([a.id], [x.id for x in B.faellige(self.sp)])

    def test_automatische_urteile_zaehlen_nicht(self):
        fremd = self.ordner.parent / "werkzeug.exe"
        fremd.write_bytes(b"werkzeug")
        self.alarm("harmlos", S.VORPRUEFER, exe=fremd)
        self.assertEqual({}, self.sp.urteile_zu_sha(H.sha256_datei(str(fremd))))

    def test_gleich_der_installierten(self):
        inst = self.ordner.parent / "installiert"
        inst.mkdir()
        (inst / "NemiCLI.exe").write_bytes(b"programm")
        a = self.alarm()
        with mock.patch.object(H, "installationsordner", return_value=os.path.normcase(str(inst))):
            self.assertIn("bytegleich", H.eigene_summe(str(self.exe)))
            self.assertIn(B.INSTALLIERT, B.sammeln(self.sp, a)[2])

    def test_wecker_legt_nur_noch_unklare_wieder_vor(self):
        a = self.alarm("gesehen", "Persönlichkeit")
        b = self.alarm("gesehen", "Persönlichkeit")
        self.nachweis()
        geweckt = []

        async def wecken(alarme, nachhaken=False):
            geweckt.append([x.id for x in alarme])
            return "Bericht"
        w = W.Wecker(self.sp, wecken, mock.Mock())
        with mock.patch.object(w, "_planen") as planen:
            self.assertEqual(2, w.nachpruefen())
            planen.assert_called_once()
            self.sp.alarm_urteil(b.id, "harmlos", "Nutzer", "vom Nutzer entschieden")
            asyncio.run(w._ausfuehren(list(w._korb)))
        self.assertEqual([[a.id]], geweckt)
        self.assertEqual(1, self.sp.messwerte(a.id)["nach"])

    def test_schalter_aus(self):
        self.alarm("gesehen", "Persönlichkeit")
        self.nachweis()
        w = W.Wecker(self.sp, mock.Mock(), mock.Mock())
        with mock.patch.object(W, "einstellungen", return_value={"nachpruefen": False, "trigger_ab": "hoch"}):
            self.assertEqual(0, w.nachpruefen())


if __name__ == "__main__":
    unittest.main()
