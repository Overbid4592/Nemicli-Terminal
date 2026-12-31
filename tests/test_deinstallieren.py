"""Deinstallierer (installer/entfernen.py, windowseintrag.py): entfernt Programm, Registry, PATH und Verknüpfungen, behält
auf Wunsch private Daten und Modelle, rührt Fremdes nie an. Eigener Registry-Schlüssel und Temp-Ordner."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import winreg
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
for sub in ("installer", "core", "tools/wache"):
    if str(ROOT / sub) not in sys.path:
        sys.path.insert(0, str(ROOT / sub))

import aufspielen as A  # noqa: E402
import entfernen as E  # noqa: E402
import shelllink  # noqa: E402
import windowseintrag as W  # noqa: E402

TEST = f"Software\\NemiCLI-Test-{os.getpid()}"


def _datei(p: Path, inhalt: str = "x") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(inhalt, encoding="utf-8")
    return p


def _wert(schluessel: str, name: str, wert: str, art=winreg.REG_SZ) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, W.schluessel(schluessel)) as k:
        winreg.SetValueEx(k, name, 0, art, wert)


def _lesen(schluessel: str, name: str = ""):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, W.schluessel(schluessel)) as k:
            return winreg.QueryValueEx(k, name)[0]
    except FileNotFoundError:
        return None


class Grundlage(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.object(W, "VORSATZ", TEST + "\\")
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(W.schluessel_loeschen, TEST)
        self.o, self.daten = self.tmp / "programm", self.tmp / "daten"
        for n in ("NemiCLI.exe", "NemiCLIc.exe", "NemiCLIT2/build.txt", "SHA256SUMS.txt", "chrome-erweiterung/m.json",
                  W.DEINSTALLIERER, "venv/Lib/torch.txt", ".nemicli.kugel", "kennung.json",
                  "KI-Modelle/KI-Chat/m.gguf"):
            _datei(self.o / n)
        _datei(self.o / "nemicli.config.json", json.dumps({"daten_ordner": str(self.daten)}))
        for n in ("chats/a.db", "learned/x.json", "Bilder/b.png", "Persoenlichkeiten/p.md", "Models/alt.bin"):
            _datei(self.daten / n)
        self.orte = E.Orte(self.tmp / "lokal", self.tmp / "temp", (self.tmp / "desktop",), echt=False)
        for n in ("lokal/NemiCLI/ordner.json", "lokal/NemiCLI/bereiche.json", "lokal/NemiCLI-Kopien.json",
                  "temp/NemiCLI/a", "temp/fremd/a", "desktop/fremd.txt"):
            _datei(self.tmp / n)
        for n in E.MENUE:
            _wert(n, "", "NemiCLI")
            _wert(n + r"\command", "", f'"{self.o / "NemiCLI.exe"}" --kontext screenshot')
        _wert(E.AUTOSTART, E.AUTOSTART_NAME, f'"{self.o / "NemiCLI.exe"}" --wache')
        _wert(E.AUTOSTART, "Anderes", "bleibt")
        W.apps_eintragen(self.o, "1.2", 5_000_000)

    def los(self, privat=True, modelle=True) -> E.Ergebnis:
        e = E.entfernen(E.planen(self.o), privat, modelle, self.orte)
        self.assertEqual(e.fehler, [])
        return e


class Deinstallieren(Grundlage):
    def test_programm_weg_private_daten_und_modelle_bleiben(self):
        self.los()
        self.assertEqual(sorted(p.name for p in self.o.iterdir()), ["KI-Modelle", "nemicli.config.json"])
        self.assertTrue((self.daten / "chats" / "a.db").exists())
        self.assertTrue((self.tmp / "lokal/NemiCLI/bereiche.json").exists())      # Schlüssel zu den eigenen Bereichen
        self.assertFalse((self.tmp / "temp/NemiCLI").exists())
        self.assertTrue((self.tmp / "temp/fremd/a").exists())

    def test_registry_ist_sauber_und_fremdes_bleibt(self):
        self.los()
        self.assertEqual([n for n in E.MENUE if _lesen(n) is not None], [])
        self.assertIsNone(_lesen(E.AUTOSTART, E.AUTOSTART_NAME))
        self.assertEqual(_lesen(E.AUTOSTART, "Anderes"), "bleibt")
        self.assertEqual(W.apps_ordner(), "")

    def test_alles_weg(self):
        _datei(self.daten / "Meins" / "fremd.txt")
        e = self.los(privat=False, modelle=False)
        self.assertFalse(self.o.exists() or (self.tmp / "lokal/NemiCLI").exists())
        self.assertEqual([p.name for p in self.daten.iterdir()], ["Meins"])      # eine fremde Datei bleibt und wird genannt
        self.assertIn("Meins", "\n".join(e.bleibt))

    def test_private_daten_weg_modelle_bleiben(self):
        self.los(privat=False)
        self.assertEqual([p.name for p in self.o.iterdir()], ["KI-Modelle"])
        self.assertEqual([p.name for p in self.daten.iterdir()], ["Models"])

    def test_daten_beim_programm(self):
        (self.o / "nemicli.config.json").write_text("{}", encoding="utf-8")
        _datei(self.o / "chats" / "a.db")
        self.los()
        self.assertTrue((self.o / "chats" / "a.db").exists())

    def test_gewaehlter_ordner_ist_kein_datenordner(self):
        shutil.rmtree(self.daten / "learned")
        e = self.los(privat=False)
        self.assertTrue((self.daten / "Bilder" / "b.png").exists())
        self.assertIn(str(self.daten), "\n".join(e.bleibt))
        for ort in (Path(self.tmp.anchor), Path.home(), Path.home() / "Desktop", Path.home().parent):
            self.assertTrue(E.daten_geschuetzt(ort), ort)

    def test_kaputte_einstellungen_loeschen_keine_daten(self):
        (self.o / "nemicli.config.json").write_text("{kaputt", encoding="utf-8")
        e = self.los(privat=False)
        self.assertTrue((self.daten / "chats").exists())
        self.assertIn("nicht lesbar", "\n".join(e.bleibt))

    def test_verknuepfter_ordner_wird_nur_geloest(self):
        ziel = _datei(self.tmp / "woanders" / "gross.gguf").parent
        shutil.rmtree(self.o / "KI-Modelle")
        subprocess.run(["cmd", "/c", "mklink", "/J", str(self.o / "KI-Modelle"), str(ziel)], check=True, capture_output=True)
        self.los(modelle=False)
        self.assertFalse((self.o / "KI-Modelle").exists())
        self.assertTrue((ziel / "gross.gguf").exists())

    def test_gesperrte_datei_wird_genannt_und_apps_eintrag_bleibt(self):
        with open(self.o / "NemiCLI.exe", "rb"):
            e = E.entfernen(E.planen(self.o), orte=self.orte)
        self.assertIn("NemiCLI.exe", "\n".join(e.fehler))
        self.assertEqual(W.apps_ordner(), str(self.o))                           # der Lauf lässt sich wiederholen
        self.los()
        self.assertEqual(W.apps_ordner(), "")

    def test_schreibgeschuetzte_dateien(self):
        os.chmod(self.o / "venv/Lib/torch.txt", 0o400)
        os.chmod(self.o / "SHA256SUMS.txt", 0o400)
        self.los()
        self.assertFalse((self.o / "venv").exists())


class Reste(Grundlage):
    def test_eintraege_eines_verschwundenen_nemicli_gehen_die_eines_anderen_bleiben(self):
        anderes = _datei(self.tmp / "zweites" / "NemiCLI.exe")
        _wert(E.MENUE[0] + r"\command", "", f'"{anderes}" --kontext screenshot')
        _wert(E.MENUE[1] + r"\command", "", f'"{self.tmp / "weg" / "NemiCLI.exe"}" --kontext screenshot')
        self.los()
        self.assertIsNotNone(_lesen(E.MENUE[0]))
        self.assertIsNone(_lesen(E.MENUE[1]))

    def test_verknuepfungen(self):
        tisch = self.tmp / "desktop"
        fremd = _datei(self.tmp / "zweites" / "Anderes.exe")
        shelllink.schreiben(tisch / "NemiCLI.lnk", self.o / "NemiCLI.exe")
        shelllink.schreiben(tisch / "Nemi Office.lnk", self.o / "NemiCLI.exe", "--office")
        shelllink.schreiben(tisch / "Anderes.lnk", fremd)
        self.los()
        self.assertEqual(sorted(p.name for p in tisch.iterdir()), ["Anderes.lnk", "fremd.txt"])


class Pfad(Grundlage):
    def test_hinzu_und_zurueck_laesst_den_rest_zeichen_fuer_zeichen(self):
        for alt in (r"%USERPROFILE%\bin;C:\Werkzeug;;C:\Mit Leer", r"C:\a;", ""):
            _wert(W.UMGEBUNG, "Path", alt, winreg.REG_EXPAND_SZ)
            self.assertTrue(W.pfad_eintragen(self.o))
            self.assertFalse(W.pfad_eintragen(self.o))                           # nie doppelt
            self.assertTrue(W.im_pfad(self.o))
            self.assertTrue(_lesen(W.UMGEBUNG, "Path").startswith(alt))
            self.assertTrue(W.pfad_entfernen(self.o))
            self.assertEqual(_lesen(W.UMGEBUNG, "Path").rstrip(";"), alt.rstrip(";"))

    def test_deinstallieren_nimmt_ihn_zurueck(self):
        _wert(W.UMGEBUNG, "Path", r"C:\Werkzeug", winreg.REG_EXPAND_SZ)
        W.pfad_eintragen(self.o)
        self.los()
        self.assertEqual(_lesen(W.UMGEBUNG, "Path"), r"C:\Werkzeug")

    def test_unlesbarer_pfad_wird_nie_ueberschrieben(self):
        with mock.patch.object(W, "_pfad_lesen", side_effect=PermissionError("zu")), \
                mock.patch.object(W, "_pfad_schreiben") as schreiben:
            with self.assertRaises(OSError):
                W.pfad_eintragen(self.o)
        schreiben.assert_not_called()


class Vollstaendig(unittest.TestCase):
    def test_kennt_alle_ordner_und_eintraege_des_programms(self):
        sys.path[:0] = [str(ROOT / "tools"), str(ROOT)]
        import kontextmenue as K
        import paths
        self.assertEqual(set(paths.UMZUG_INHALT) - set(E.PRIVAT) - set(E.MODELLE), set())
        menue = {k for n in dir(K) if n.startswith("_KEY_") for k in getattr(K, n)}
        self.assertEqual(menue - set(E.MENUE), set())
        self.assertIn(W.DEINSTALLIERER, A.PROGRAMMTEILE)


if __name__ == "__main__":
    unittest.main()
