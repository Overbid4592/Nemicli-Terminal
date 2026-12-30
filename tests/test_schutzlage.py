"""Offline-Tests: Schutzlage der Wache (schutzlage.py, Regeln R025–R033, neue Protokoll-Quellen).

Ohne Registry-Zugriff: die Bausteine bekommen synthetische Werte.
"""

import locale
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    sys.path.insert(0, str(ROOT / sub))

from wache import ereignisse as E, inventar as I, protokolle as P, regeln as R    # noqa: E402
from wache import schutzlage as SL, speicher as S                                  # noqa: E402

PF = r"C:\Program Files\Beispiel\beispiel.exe"
NUTZER = r"C:\Users\user\AppData\Local\Temp\x\tool.exe"


def regel(**felder) -> str:
    teile = {"Action": "Allow", "Active": "TRUE", "Dir": "In"} | felder
    return "v2.33|" + "|".join(f"{k}={v}" for k, v in teile.items()) + "|"


class FirewallRegeln(unittest.TestCase):
    def test_nur_aktive_eingehende_erlaubnis(self):
        self.assertIsNotNone(SL.firewall_regel(regel(App=PF, LPort="80", Protocol="6", Name="Web"), "lokal"))
        self.assertIsNone(SL.firewall_regel(regel(Dir="Out", App=PF), "lokal"))
        self.assertIsNone(SL.firewall_regel(regel(Action="Block", App=PF), "lokal"))
        self.assertIsNone(SL.firewall_regel(regel(Active="FALSE", App=PF), "lokal"))

    def test_stufen(self):
        stufe = lambda **f: SL.firewall_regel(regel(Name="R", **f), "lokal").extra["stufe"]
        self.assertEqual(SL.KEINE, stufe(App=PF, LPort="8080", Protocol="6"))
        self.assertEqual(SL.MITTEL, stufe(App=PF, Protocol="6"))                       # alle Ports
        self.assertEqual(SL.HOCH, stufe(App=NUTZER, LPort="8080", Protocol="6"))
        self.assertEqual(SL.HOCH, stufe(Protocol="6"))                                  # jeder, überall
        self.assertEqual(SL.HOCH, stufe(App=NUTZER, LPort="1", Edge="TRUE"))
        self.assertEqual(SL.MITTEL, stufe(App="System", Protocol="58", Edge="TRUE"))   # Windows-Grundregel
        self.assertNotEqual(SL.HOCH, stufe(Protocol="58"))                              # ICMP ohne Programm

    def test_programm_update_ist_dieselbe_regel(self):
        alt = SL.firewall_regel(regel(App=r"C:\Program Files (x86)\Web\157.0.4341.57\web.exe", LPort="5353",
                                      Protocol="17", Name="mDNS"), "lokal")
        neu = SL.firewall_regel(regel(App=r"C:\Program Files (x86)\Web\158.0.4370.61\web.exe", LPort="5353",
                                      Protocol="17", Name="mDNS"), "lokal")
        self.assertEqual(alt.id, neu.id)
        anders = SL.firewall_regel(regel(App=r"C:\Program Files (x86)\Web\158.0.4370.61\web.exe", LPort="5354",
                                         Protocol="17", Name="mDNS"), "lokal")
        self.assertNotEqual(alt.id, anders.id)


class KontenUndNetz(unittest.TestCase):
    def test_bewertung(self):
        daten = {"netz": [{"n": "Heim", "a": "Ethernet", "k": "Private"}, {"n": "x", "a": "VPN", "k": "Public"}],
                 "konten": [{"n": "Gast", "an": True, "sid": "S-1-5-21-1-501"},
                            {"n": "Administrator", "an": False, "sid": "S-1-5-21-1-500"},
                            {"n": "user", "an": True, "sid": "S-1-5-21-1-1001"}],
                 "admins": {"n": "PC\\user", "sid": "S-1-5-21-1-1001"}}            # ein Mitglied: kein Array
        e = {x.name: x.extra for x in SL.netz_und_konten(daten)}
        self.assertFalse(e["Netzwerk-Typ Ethernet"]["gut"])
        self.assertTrue(e["Netzwerk-Typ VPN"]["gut"])
        self.assertEqual((False, SL.HOCH), (e["Konto Gast"]["gut"], e["Konto Gast"]["stufe"]))
        self.assertEqual(SL.KEINE, e["Konto Administrator"]["stufe"])
        self.assertEqual((True, SL.MITTEL), (e["Konto user"]["gut"], e["Konto user"]["stufe"]))
        self.assertEqual(SL.HOCH, e["Administrator PC\\user"]["stufe"])

    def test_konto_wird_aktiv_ist_ein_neuer_eintrag(self):
        aus = SL.netz_und_konten({"konten": [{"n": "a", "an": False, "sid": "S-1-5-21-1-500"}]})[0]
        an = SL.netz_und_konten({"konten": [{"n": "a", "an": True, "sid": "S-1-5-21-1-500"}]})[0]
        self.assertNotEqual(aus.id, an.id)


class Zertifikat(unittest.TestCase):
    def test_zertifikat_aus_blob(self):
        der = b"\x30\x03\x02\x01\x00"
        blob = struct.pack("<III", 3, 1, 4) + b"abcd" + struct.pack("<III", 32, 1, len(der)) + der
        self.assertEqual(der, SL._zert_der(blob))
        self.assertEqual(b"", SL._zert_der(b"\x00" * 5))


class Inventar(unittest.TestCase):
    def test_neue_art_nimmt_nur_den_ausgangsstand(self):
        gut = SL.eintrag(SL.SCHUTZ, "Firewall Öffentlich", "an", "fw|an")
        schlecht = SL.eintrag(SL.SCHUTZ, "Remoteunterstützung", "an", "ra|an", gut=False, stufe=SL.MITTEL)
        dienst = I.Eintrag(I.DIENST, "neu", r"C:\x.exe")
        ev = I.neue_als_ereignisse([gut, schlecht, dienst], set(), {I.DIENST})
        self.assertEqual(["inventory_new_schutz", "inventory_new_dienst"], [e.aktion for e in ev])
        self.assertTrue(ev[0].text.startswith("Unsicher: Remoteunterstützung"))
        self.assertEqual(E.Schwere.MITTEL, ev[0].schwere)

    def test_spaeter_neu_meldet_mit_stufe(self):
        neu = SL.eintrag(SL.FREIGABE, "Daten", "C:\\", "freigabe|Daten|C:\\", stufe=SL.HOCH, grund="Laufwerk")
        ev = I.neue_als_ereignisse([neu], set(), {SL.FREIGABE})
        self.assertEqual(E.Schwere.HOCH, ev[0].schwere)
        alarm = R.Regelwerk().pruefen(ev[0])
        self.assertEqual(["R030"], [a.regel for a in alarm])
        self.assertIn("Laufwerk", alarm[0].text)

    def test_stufe_keine_gibt_keinen_alarm(self):
        geraet = SL.eintrag(SL.GERAET, "Maus", "USB", "geraet|usb\\maus")
        ev = I.neue_als_ereignisse([geraet], set(), {SL.GERAET})
        self.assertEqual([], R.Regelwerk().pruefen(ev[0]))

    def test_teil_abgleich_laesst_den_rest_stehen(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        sp = S.Speicher(Path(tmp.name) / "w.db")
        self.addCleanup(sp.schliessen if hasattr(sp, "schliessen") else lambda: None)
        dienst = I.Eintrag(I.DIENST, "d", r"C:\d.exe")
        fw = SL.eintrag(SL.FIREWALL, "r", "TCP 1", "fw|1")
        sp.inventar_abgleichen([dienst, fw])
        erg = sp.inventar_abgleichen([], set(SL.ARTEN))
        self.assertEqual(1, erg["verschwunden"])
        self.assertEqual({I.DIENST: 1}, sp.inventar_zaehlung())
        self.assertEqual({I.DIENST, SL.FIREWALL}, sp.inventar_arten())

    def _speicher(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        sp = S.Speicher(Path(tmp.name) / "w.db")
        self.addCleanup(sp.schliessen)
        return sp

    def test_nicht_gelesen_ist_nicht_verschwunden(self):
        sp = self._speicher()
        fw = SL.eintrag(SL.FIREWALL, "r", "TCP 1", "fw|1")
        dienst = I.Eintrag(I.DIENST, "d", r"C:\d.exe")
        sp.inventar_abgleichen([dienst, fw])
        self.assertEqual(1, sp.inventar_abgleichen([], gescheitert={SL.FIREWALL})["verschwunden"])
        self.assertEqual({SL.FIREWALL: 1}, sp.inventar_zaehlung())

    def test_bereich_ohne_stand_wird_still_aufgenommen(self):
        sp = self._speicher()
        konto = SL.eintrag(SL.KONTO, "Konto user", "aktiv", "konto|1", stufe=SL.MITTEL)
        self.assertEqual(set(), sp.inventar_ohne_stand([konto], {"konto:admins"}))
        sp.inventar_abgleichen([konto], gescheitert={"konto:admins"})
        admin = SL.eintrag(SL.KONTO, "Administrator user", "Mitglied", "admin|1", stufe=SL.HOCH)
        ohne = sp.inventar_ohne_stand([konto, admin], set())
        self.assertEqual({"konto:admins"}, ohne)
        self.assertEqual([], I.neue_als_ereignisse([konto, admin], sp.inventar_ids(), {SL.KONTO}, set(), ohne))
        sp.inventar_abgleichen([konto, admin])
        zweiter = SL.eintrag(SL.KONTO, "Administrator gast", "Mitglied", "admin|2", stufe=SL.HOCH)
        ohne = sp.inventar_ohne_stand([konto, admin, zweiter], set())
        self.assertEqual(1, len(I.neue_als_ereignisse([konto, admin, zweiter], sp.inventar_ids(), {SL.KONTO}, set(),
                                                      ohne)))

    def test_rueckkehr_meldet_hoch_aber_nicht_udp(self):
        admin = SL.eintrag(SL.KONTO, "Administrator user", "Mitglied", "admin|1", stufe=SL.HOCH)
        udp = SL.eintrag(SL.UDP, "0.0.0.0:5000", "x.exe", "udp|1", stufe=SL.HOCH)
        ids = {admin.id, udp.id}
        self.assertEqual(["inventory_new_konto"], [e.aktion for e in I.neue_als_ereignisse(
            [admin, udp], ids, {SL.KONTO, SL.UDP}, ids)])
        self.assertEqual([], I.neue_als_ereignisse([admin, udp], ids, {SL.KONTO, SL.UDP}, set()))

    def test_portbereiche(self):
        einzeln = SL.firewall_regel(regel(App=PF, Protocol="6", Name="R", LPort="80"), "lokal")
        mit = SL.firewall_regel(regel(App=PF, Protocol="6", Name="R", LPort="80", LPort2_10="5000-5010"), "lokal")
        self.assertIn("80,5000-5010", mit.detail)
        self.assertEqual(einzeln.id, mit.id)
        nur = SL.firewall_regel(regel(App=PF, Protocol="6", Name="R", LPort2_10="5000-5010"), "lokal")
        self.assertEqual(SL.KEINE, nur.extra["stufe"])
        alle = SL.firewall_regel(regel(Protocol="6", Name="R", LPort2_10="1-65535"), "lokal")
        self.assertEqual(SL.HOCH, alle.extra["stufe"])

    def test_scan_nennt_gescheiterte_teile(self):
        teile = ("schutzprogramme", "firewall_profile", "schalter", "zertifikate", "freigaben", "geraete",
                 "erweiterungen", "udp_ports")
        fehler, gescheitert = [], set()
        with mock.patch.multiple(SL, winreg=object(), firewall_regeln=mock.Mock(side_effect=OSError("zu")),
                                 _powershell=lambda: {"netz": [], "konten": [], "admins_fehler": "verweigert"},
                                 **{t: mock.Mock(return_value=[]) for t in teile}):
            SL.scan(fehler, gescheitert)
        self.assertEqual({SL.FIREWALL, "konto:admins"}, gescheitert)
        self.assertEqual(2, len(fehler))

    @unittest.skipUnless(sys.platform == "win32", "OEM-Codepage nur unter Windows")
    def test_aufgaben_umlaute_und_fehlschlag(self):
        zeile = '"\\Prüfung","N/A","Bereit"\n'
        inv = I.Inventar()
        with mock.patch.object(I.subprocess, "run", return_value=mock.Mock(returncode=0, stdout=zeile)) as run:
            a = inv.aufgaben()[0]
        self.assertEqual("oem", run.call_args.kwargs["encoding"])
        self.assertEqual("\\Prüfung", a.name)
        alt = "\\Prüfung".encode("oem", "replace").decode(locale.getpreferredencoding(False), "replace")
        self.assertEqual(I.Eintrag(I.AUFGABE, alt, "").id, a.id)          # wie im bisherigen Bestand
        with mock.patch.object(I.subprocess, "run", return_value=mock.Mock(returncode=1, stdout="")):
            self.assertEqual([], inv.aufgaben())
        self.assertIn(I.AUFGABE, inv.gescheitert)


class Regeln(unittest.TestCase):
    def port(self, name, exe=PF):
        return E.Ereignis(E.SYSTEM, "inventory_new_port", f"Neuer offener Port: {name} (x.exe)", exe=exe,
                          extra={"art": "port"})

    def test_r027_nur_fuer_alle_netze(self):
        r = R.Regelwerk()
        self.assertEqual(E.Schwere.MITTEL, r._r027(self.port("0.0.0.0:8080")).schwere)
        self.assertEqual(E.Schwere.HOCH, r._r027(self.port(":::50000", NUTZER)).schwere)
        self.assertIsNone(r._r027(self.port("127.0.0.1:8080")))
        self.assertIsNone(r._r027(self.port("0.0.0.0:50000")))            # dynamisch, installiertes Programm
        self.assertIsNone(r._r027(self.port("0.0.0.0:3389")))             # meldet R012

    def test_r033_bits(self):
        r = R.Regelwerk()
        bits = lambda exe: E.Ereignis(E.SYSTEM, "evtlog_bits_auftrag", "BITS", exe=exe)
        self.assertEqual(E.Schwere.HOCH, r._r033(bits(r"C:\Windows\System32\bitsadmin.exe")).schwere)
        self.assertEqual(E.Schwere.MITTEL, r._r033(bits(NUTZER)).schwere)
        self.assertIsNone(r._r033(bits(PF)))

    def test_jede_regel_ist_beschrieben(self):
        for nr in range(25, 34):
            self.assertIn(f"R0{nr}", R.BESCHREIBUNG)
            self.assertIn(f"R0{nr}", R.ATTACK)


class Protokolle(unittest.TestCase):
    def test_abfrage(self):
        q = P._abfrage((2097, 2099), "", "EventData[Data[@Name='Direction']='1']", 7)
        self.assertEqual("*[System[(EventID=2097 or EventID=2099) and (EventRecordID>7)] and "
                         "EventData[Data[@Name='Direction']='1']]", q)

    def test_profile(self):
        self.assertEqual("Öffentlich", P._profile("4"))
        self.assertEqual("alle Profile", P._profile("2147483647"))
        self.assertEqual("keins", P._profile("2147483649"))

    def test_nur_usb_geraete(self):
        d = {"rec": 1, "zeit": 1.0, "felder": {"DeviceInstanceId": "SWD\\Treiber\\1"}}
        self.assertIsNone(P.ereignis("geraet_neu", d))
        d["felder"]["DeviceInstanceId"] = "USBSTOR\\Disk&Ven_X\\1"
        self.assertEqual("evtlog_geraet_neu", P.ereignis("geraet_neu", d).aktion)

    def test_stand_je_quelle(self):
        """Zwei Quellen im selben Kanal: die zweite darf nicht den Stand der ersten übernehmen."""
        xml = ('<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event"><System><EventID>{}</EventID>'
               '<EventRecordID>{}</EventRecordID></System><EventData><Data Name="SettingType">1</Data>'
               '<Data Name="Profiles">4</Data><Data Name="SettingValueString">Nein</Data></EventData></Event>')
        runde = {"n": 0}

        def abfragen(kanal, query, n):
            if "EventID=2082" in query and runde["n"] == 1:
                return [xml.format(2082, 11)]
            if "EventID=2082" in query:
                return [xml.format(2082, 10)]
            return []

        s = P.ProtokollSensor(abfragen=abfragen)
        s.sammeln()
        runde["n"] = 1
        neu = s.sammeln()
        self.assertEqual(["evtlog_firewall_einstellung"], [e.aktion for e in neu])
        self.assertIn("Nein", neu[0].text)
        self.assertIn("evtlog_firewall_einstellung", P.SCHUTZLAGE)


if __name__ == "__main__":
    unittest.main()
