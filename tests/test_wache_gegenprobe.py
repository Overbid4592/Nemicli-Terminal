"""Wache: DNS-Gegenprobe, Prüfsumme der eigenen exe, Pfad und Netzziele aus VS-001-Alarmen, Werkzeug netz."""

import hashlib
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("", "core", "engines", "tools", "ui"):
    if str(ROOT / sub) not in sys.path:
        sys.path.insert(0, str(ROOT / sub))

import wachezentrale as WZ                                                          # noqa: E402
from wache import herkunft, netzauskunft as N, vollscan, werkzeuge as W            # noqa: E402

IP = "34.36.133.15"
TEXT = ("verbindung „NemiCLIc.exe“ – C:\\Programme\\NemiCLI\\NemiCLIc.exe\nAmpel rot: neu\n"
        "Signatur: Valid (NemiCLI)\nDetail: 2 Ziele: 34.36.133.15:443, 2001:4860:4860::8888:443")


def _dns(karte: dict):
    return mock.patch.object(N, "_aufloesen", side_effect=lambda n: frozenset(karte.get(n, ())))


class AlarmBeleg(unittest.TestCase):
    def test_verbindung_mit_v4_und_v6(self):
        b = vollscan.alarm_beleg(TEXT)
        self.assertEqual(("verbindung", "NemiCLIc.exe", "C:\\Programme\\NemiCLI\\NemiCLIc.exe"),
                         (b["art"], b["name"], b["pfad"]))
        self.assertEqual([(IP, 443), ("2001:4860:4860::8888", 443)], b["ziele"])

    def test_autostart_ohne_ziele_und_ohne_pfad(self):
        b = vollscan.alarm_beleg("Autostart „x“ – C:\\A\\x.exe\nAmpel rot: y\nDetail: HKCU · 1.2.3.4:80")
        self.assertEqual(("C:\\A\\x.exe", []), (b["pfad"], b["ziele"]))
        self.assertEqual("", vollscan.alarm_beleg("DNS „8.8.8.8“ – ohne Pfad\nAmpel rot: z")["pfad"])

    def test_fremder_aufbau(self):
        self.assertEqual({}, vollscan.alarm_beleg("Start aus Temp"))
        self.assertEqual({}, vollscan.alarm_beleg(""))


class EigeneSumme(unittest.TestCase):
    def setUp(self):
        self.ordner = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.exe = self.ordner / "NemiCLIc.exe"
        self.exe.write_bytes(b"inhalt")
        self.sha = hashlib.sha256(b"inhalt").hexdigest()
        p = mock.patch.object(herkunft, "installationsordner", return_value=os.path.normcase(str(self.ordner)))
        p.start()
        self.addCleanup(p.stop)

    def test_ausserhalb_der_installation(self):
        self._liste(f"{self.sha}  NemiCLIc.exe\n")
        with mock.patch.object(herkunft, "installationsordner", return_value=os.path.normcase(r"C:\anders")):
            self.assertIn("belegt nichts", herkunft.eigene_summe(str(self.exe)))
            self.assertFalse(herkunft.eigene_bestaetigt(str(self.exe)))

    def _liste(self, text: str) -> None:
        (self.ordner / herkunft.SUMMEN_DATEI).write_text(text, encoding="utf-8")

    def test_stimmt(self):
        self._liste(f"{'0' * 64}  NemiCLI.exe\n{self.sha}  NemiCLIc.exe\n")
        self.assertIn("stimmt", herkunft.eigene_summe(str(self.exe)))

    def test_weicht_ab(self):
        self._liste(f"{'a' * 64}  NemiCLIc.exe\n")
        self.assertIn("WEICHT AB", herkunft.eigene_summe(str(self.exe)))

    def test_nicht_in_der_liste_oder_ohne_liste(self):
        self.assertEqual("", herkunft.eigene_summe(str(self.exe)))
        self._liste(f"{self.sha}  NemiCLI.exe\n")
        self.assertIn("steht nicht", herkunft.eigene_summe(str(self.exe)))

    def test_fremde_datei(self):
        andere = self.ordner / "andere.exe"
        andere.write_bytes(b"inhalt")
        self._liste(f"{self.sha}  andere.exe\n")
        self.assertEqual("", herkunft.eigene_summe(str(andere)))


class Gegenprobe(unittest.TestCase):
    def test_veralteter_name_und_dienst_von_nemicli(self):
        with _dns({"registry.ollama.com": {"104.18.16.5"}, "ollama.com": {IP}}):
            z = N.gegenprobe(IP, "registry.ollama.com")
        self.assertIn("nicht auf diese Adresse", z[0])
        self.assertIn("gehört gerade zu ollama.com (Ollama", z[1])

    def test_name_bestaetigt(self):
        with _dns({"dns.example": {"8.8.8.8"}}):
            z = N.gegenprobe("8.8.8.8", "dns.example")
        self.assertEqual(1, len(z))
        self.assertIn("dns.example → 8.8.8.8 ✓", z[0])

    def test_kein_dienst(self):
        with _dns({}):
            z = N.gegenprobe("8.8.4.4")
        self.assertEqual(["DNS-Gegenprobe (jetzt): keiner der Dienste, die NemiCLI selbst nutzt, zeigt auf diese "
                          "Adresse"], z)

    def test_private_adresse_ohne_abfrage(self):
        with mock.patch.object(N, "_aufloesen") as auf:
            self.assertEqual([], N.gegenprobe("192.168.1.10", "router.local"))
        auf.assert_not_called()

    def test_hosts_haben_einen_zweck(self):
        self.assertEqual([], [n for n in N.GEGENPROBE_NAMEN if not N.zweck(n)])


class WacheKi(unittest.TestCase):
    def test_vollscan_kontext(self):
        al = NS(regel=vollscan.VS_REGEL, text=TEXT)
        with mock.patch.object(herkunft, "signatur_zeile", return_value="signiert: NemiCLI (selbst erstellt)"), \
                mock.patch.object(herkunft, "eigene_summe", return_value="SHA-256 stimmt"), \
                mock.patch.object(W, "_netz_zeilen", return_value=["Name: ollama.com"]) as netz:
            z = W._vollscan_kontext(al)
        self.assertIn("  exe: C:\\Programme\\NemiCLI\\NemiCLIc.exe", z)
        self.assertIn("  prüfsumme: SHA-256 stimmt", z)
        self.assertIn(f"  netzziel: {IP}:443", z)
        self.assertIn("    Name: ollama.com", z)
        self.assertEqual(2, netz.call_count)                    # beide Ziele öffentlich
        self.assertEqual([], W._vollscan_kontext(NS(regel="R003", text=TEXT)))

    def test_werkzeug_netz(self):
        self.assertIsNone(WZ.aktion_pruefen({"tool": "netz", "ip": IP}))
        self.assertIn("ip fehlt", WZ.aktion_pruefen({"tool": "netz", "ip": "ollama.com"}))
        with mock.patch.object(W, "netz", return_value="Auskunft") as netz:
            self.assertEqual((True, "Auskunft"), WZ.werkzeug({"tool": "netz", "ip": IP}))
        netz.assert_called_once_with({"ip": IP})
        self.assertIn("- netz:", WZ.system_prompt("Nemi"))

    def test_werkzeug_signatur_mit_pruefsumme(self):
        with mock.patch.object(herkunft, "signatur_zeile", return_value="signiert: NemiCLI (selbst erstellt)"), \
                mock.patch.object(herkunft, "eigene_summe", return_value="SHA-256 stimmt"):
            ok, text = WZ.werkzeug({"tool": "signatur", "pfad": "C:\\A\\NemiCLIc.exe"})
        self.assertTrue(ok)
        self.assertIn("\nprüfsumme: SHA-256 stimmt", text)


if __name__ == "__main__":
    unittest.main()
