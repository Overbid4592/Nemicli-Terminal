"""Geplante Aufgaben mit COM-Handler: Aktion aus der Aufgaben-XML bis zur ausgeführten Datei."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    sys.path.insert(0, str(ROOT / sub))

from wache import inventar as INV, protokolle as PR, systemstand as SY, werkzeuge as W   # noqa: E402
from wache.ereignisse import SYSTEM, Ereignis                                              # noqa: E402

CLSID = "{11111111-2222-3333-4444-555555555555}"
_NS = 'xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task"'


def _xml(aktion: str) -> str:
    return (f'<?xml version="1.0" encoding="UTF-16"?>\r\r\n<Task version="1.2" {_NS}>\r\r\n'
            f"  <Actions Context=\"Author\">{aktion}</Actions>\r\r\n</Task>")


COM_XML = _xml(f"<ComHandler><ClassId>{CLSID.lower()}</ClassId></ComHandler>")
EXEC_XML = _xml("<Exec><Command>\"%windir%\\system32\\rundll32.exe\"</Command>"
                "<Arguments>C:\\Test\\x.dll,Start</Arguments></Exec>")


class AktionAusXml(unittest.TestCase):
    def test_com_handler(self):
        self.assertEqual({"art": "com", "clsid": CLSID}, SY.aufgabe_aktion_aus_xml(COM_XML))

    def test_programm(self):
        a = SY.aufgabe_aktion_aus_xml(EXEC_XML)
        self.assertEqual("programm", a["art"])
        self.assertTrue(a["befehl"].startswith('"%windir%\\system32\\rundll32.exe" C:\\Test\\x.dll'))

    def test_kaputt_oder_leer(self):
        self.assertEqual({}, SY.aufgabe_aktion_aus_xml("<Task"))
        self.assertEqual({}, SY.aufgabe_aktion_aus_xml(""))
        self.assertEqual({}, SY.aufgabe_aktion_aus_xml(_xml("<ComHandler><ClassId>kein</ClassId></ComHandler>")))

    def test_alle_aus_einem_aufruf(self):
        text = (f"\r\n<Tasks>\r\n<!-- \\Test\\Eins -->\r\n{COM_XML}\r\n\r\n<!-- \\Test\\Zwei -->\r\n{EXEC_XML}\r\n"
                "</Tasks>\r\n")
        with patch.object(SY, "_aufgaben_xml", return_value=text):
            alle = SY.alle_aufgaben_aktionen()
        self.assertEqual({"\\Test\\Eins", "\\Test\\Zwei"}, set(alle))
        self.assertEqual("com", alle["\\Test\\Eins"]["art"])
        self.assertEqual("programm", alle["\\Test\\Zwei"]["art"])


@unittest.skipUnless(os.name == "nt", "nur Windows")
class ComZiel(unittest.TestCase):
    def _mit(self, tabelle: dict, schluessel: dict | None = None):
        def wert(wurzel, pfad, name=""):
            return tabelle.get((wurzel, pfad.lower(), name), "")
        return (patch.object(SY, "_reg_wert", side_effect=wert),
                patch.object(SY, "_unterschluessel", side_effect=lambda w, p: (schluessel or {}).get((w, p.lower()), [])))

    def test_benutzerzweig_ueberdeckt_hklm(self):
        import winreg
        k = rf"software\classes\clsid\{CLSID.lower()}\inprocserver32"
        a, b = self._mit({(winreg.HKEY_CURRENT_USER, k, ""): r"C:\Users\user\AppData\x.dll",
                          (winreg.HKEY_LOCAL_MACHINE, k, ""): r"C:\Windows\System32\echt.dll"})
        with a, b:
            pfad, wo = SY.com_ziel(CLSID)
        self.assertEqual(r"C:\Users\user\AppData\x.dll", pfad)
        self.assertIn("HKCU", wo)

    def test_dienst_ueber_appid(self):
        import winreg
        a, b = self._mit({(winreg.HKEY_LOCAL_MACHINE, rf"software\classes\clsid\{CLSID.lower()}", "AppID"): "{A}",
                          (winreg.HKEY_LOCAL_MACHINE, r"software\classes\appid\{a}", "LocalService"): "TestDienst"})
        with a, b, patch.object(SY, "_dienst_dll", return_value=r"C:\Windows\System32\dienst.dll"):
            self.assertEqual((r"C:\Windows\System32\dienst.dll", "COM-Dienst TestDienst (HKLM AppID)"),
                             SY.com_ziel(CLSID))

    def test_app_paket_neueste_version(self):
        import winreg
        with tempfile.TemporaryDirectory() as ordner:
            Path(ordner, "Task").mkdir()
            Path(ordner, "Task", "Task.exe").write_bytes(b"")
            alt, neu = "Paket_1.0.0.0_x64__test", "Paket_1.2.0.0_x64__test"
            basis = r"software\classes\packagedcom"
            tab = {(winreg.HKEY_LOCAL_MACHINE, rf"{basis}\package\{neu.lower()}\class\{CLSID.lower()}", "ServerId"): "1",
                   (winreg.HKEY_LOCAL_MACHINE, rf"{basis}\package\{neu.lower()}\server\1", "Executable"): r"Task\Task.exe",
                   (winreg.HKEY_CURRENT_USER, rf"{SY._PAKET_ORDNER.lower()}\{neu.lower()}", "PackageRootFolder"): ordner}
            a, b = self._mit(tab, {(winreg.HKEY_LOCAL_MACHINE, rf"{basis}\classindex\{CLSID.lower()}"): [alt, neu]})
            with a, b:
                pfad, wo = SY.com_ziel(CLSID)
        self.assertEqual(os.path.join(ordner, "Task", "Task.exe"), pfad)
        self.assertEqual(f"App-Paket {neu}", wo)

    def test_nicht_registriert(self):
        a, b = self._mit({})
        with a, b:
            self.assertEqual(("", ""), SY.com_ziel(CLSID))
            self.assertIn("nicht registriert", SY.aufgabe_ziel({"art": "com", "clsid": CLSID})["beschreibung"])
        self.assertEqual(("", ""), SY.com_ziel("kein-clsid"))


class Einbindung(unittest.TestCase):
    ZIEL = {"art": "com", "clsid": CLSID, "pfad": r"C:\Windows\SystemApps\Paket\Task.exe",
            "beschreibung": f"COM-Handler {CLSID} → App-Paket Paket"}

    def test_vollscan_aufgabe_mit_com_datei(self):
        zeile = '"PC","\\Test\\Eins","x","Bereit","","","","","COM-Handler","","","Aktiviert","","","user"\n'

        class R:
            stdout, returncode = zeile, 0
        with patch.object(SY.subprocess, "run", return_value=R()), \
                patch.object(SY, "alle_aufgaben_aktionen", return_value={"\\Test\\Eins": {"art": "com", "clsid": CLSID}}), \
                patch.object(SY, "aufgabe_ziel", return_value=self.ZIEL):
            e = SY.aufgaben()[0]
        self.assertEqual(self.ZIEL["pfad"], e["pfad"])
        self.assertIn("App-Paket Paket", e["detail"])

    def test_inventar_traegt_pfad_ein(self):
        with patch.object(SY, "aufgabe_aufloesen", return_value=self.ZIEL):
            ev = INV.neue_als_ereignisse([INV.Eintrag(INV.AUFGABE, "\\Test\\Eins", "")], set())[0]
        self.assertEqual(self.ZIEL["pfad"], ev.exe)
        self.assertEqual(self.ZIEL["beschreibung"], ev.extra["aktion"])
        self.assertEqual("\\Test\\Eins", SY.aufgabe_aus_ereignis(ev))

    def test_protokoll_liest_aufgaben_xml(self):
        with patch.object(SY, "com_ziel", return_value=(self.ZIEL["pfad"], "App-Paket Paket")), \
                patch.object(SY, "aufgabe_aufloesen") as live:
            ev = PR.ereignis("aufgabe_angelegt", {"zeit": 1.0, "felder": {"TaskName": "\\Test\\Eins",
                                                                          "TaskContent": COM_XML}})
        live.assert_not_called()
        self.assertEqual(self.ZIEL["pfad"], ev.exe)
        self.assertIn(CLSID, ev.extra["aktion"])
        self.assertEqual("\\Test\\Eins", SY.aufgabe_aus_ereignis(ev))

    def test_ki_bekommt_aeltere_alarme_aufgeloest(self):
        ev = Ereignis(SYSTEM, "inventory_new_aufgabe", SY.AUFGABE_TEXT + "\\Test\\Eins")
        with patch.object(SY, "aufgabe_aufloesen", return_value=self.ZIEL), \
                patch.object(W.herkunft, "signatur_zeile", return_value="signiert: Test"):
            zeilen = W._aufgabe_kontext(ev)
        self.assertEqual([f"  aufgabe_aktion: {self.ZIEL['beschreibung']}",
                          f"  exe (aus der Aufgabe): {self.ZIEL['pfad']}", "  herkunft: signiert: Test"], zeilen)
        ev.exe = r"C:\x.exe"
        self.assertEqual([], W._aufgabe_kontext(ev))
        self.assertEqual([], W._aufgabe_kontext(Ereignis(SYSTEM, "process_start", "x")))

    def test_ki_aufgabe_weg(self):
        ev = Ereignis(SYSTEM, "evtlog_aufgabe_angelegt", "x", extra={"aufgabe": "\\Test\\Weg"})
        with patch.object(SY, "aufgabe_aufloesen", return_value={}):
            self.assertIn("nicht (mehr) vorhanden", W._aufgabe_kontext(ev)[0])


if __name__ == "__main__":
    unittest.main()
