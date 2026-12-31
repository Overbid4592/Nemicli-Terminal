"""Seite 🧭 Einrichten: Schritte, Ablauf mit Anhalten und Fehler, PyTorch-Installation, Fenster. Ohne Netz, nichts wird
installiert."""
import os
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
for _o in ("", "core", "tools", "ui", "engines"):
    if str(ROOT / _o) not in sys.path:
        sys.path.insert(0, str(ROOT / _o))

import einrichtseite as ES  # noqa: E402
import hfladen as H  # noqa: E402
import modellkatalog as K  # noqa: E402
import uvsetup  # noqa: E402
import wizard  # noqa: E402

PRUEFUNG = [{"id": i, "ok": ok, "info": "Info", "befehl": "pip3 install torch --index-url https://x/whl/cu130"}
            for i, ok in (("python", True), ("venv", True), ("torch", False), ("pakete", False), ("sprachmodell", False))]


class Stand(unittest.TestCase):
    def test_sechs_schritte_und_empfohlen(self):
        with mock.patch.object(wizard, "check_all", return_value=PRUEFUNG), \
                mock.patch.object(K, "stand", return_value=[(t, t.id == "gedaechtnis") for t in K.KATALOG]), \
                mock.patch.object(ES, "_vram_mb", return_value=16000):
            d = ES.stand()
        self.assertEqual(["venv", "torch", "pakete", "sprache", "modelle", "persona"], [s["id"] for s in d["schritte"]])
        self.assertEqual(["torch", "pakete"], d["empfohlen"][:2])
        self.assertIn("stimme", d["empfohlen"])
        self.assertNotIn("gedaechtnis", d["empfohlen"])
        self.assertNotIn("krea", d["empfohlen"])
        self.assertEqual(ES.TORCH_GROESSE["cuda"], d["torch_groesse"])

    def test_ohne_venv_wartet_der_rest(self):
        ohne = [{**s, "ok": False} for s in PRUEFUNG]
        s = {x["id"]: x for x in ES.schritte(ohne, "", 1, 0)}
        self.assertEqual(("", "Erst Schritt 1", "Erst Schritt 1"), tuple(s[i]["wartet"] for i in ES.BASIS))
        self.assertFalse(s["persona"]["ok"])

    def test_aufgaben_nur_bekannte_in_reihenfolge(self):
        with mock.patch.object(ES, "grundlage_fehlt", return_value=True):
            self.assertEqual(["venv", "torch", "pakete", "stimme"],
                             ES.aufgaben(["stimme", "pakete", "torch", "torch", "krea", "../boese", "python"]))
        with mock.patch.object(ES, "grundlage_fehlt", return_value=False):
            self.assertEqual(["torch"], ES.aufgaben(["torch"]))
        self.assertEqual([], ES.aufgaben(None))

    def test_anteil(self):
        self.assertAlmostEqual(0.25, ES.anteil_aus("PyTorch · 500/2000 MB · 9.0 MB/s"))
        self.assertAlmostEqual(0.37, ES.anteil_aus("lade uv … 37 %"))
        self.assertEqual(-1.0, ES.anteil_aus("prüft …"))


class Ablauf(unittest.TestCase):
    def setUp(self):
        self.ev = []
        self.lauf = ES.Lauf(lambda art, **f: self.ev.append((art, f)))
        p = mock.patch.object(ES, "grundlage_fehlt", return_value=False)
        p.start()
        self.addCleanup(p.stop)

    def fahren(self, ids):
        self.assertTrue(self.lauf.starten(ids))
        for f in threading.enumerate():
            if f.name == "nemi-einrichten":
                f.join(10)
        self.assertEqual("einrichten_ende", self.ev[-1][0])
        return self.ev[-1][1]

    def test_der_reihe_nach_und_neustart(self):
        getan = []
        with mock.patch.object(wizard, "erledige", side_effect=lambda i, st: (st("1/2 MB"), getan.append(i))):
            ende = self.fahren(["pakete", "torch"])
        self.assertEqual(["torch", "pakete"], getan)
        self.assertEqual((True, False, ""), (ende["neustart"], ende["angehalten"], ende["fehler"]))
        self.assertFalse(self.lauf.laeuft())

    def test_anhalten_haelt_die_reihe_an(self):
        def erledige(_i, status):
            self.lauf.anhalten()
            try:
                status("lädt")
            except Exception:
                self.fail("ein except Exception darf das Anhalten nicht verschlucken")
        with mock.patch.object(wizard, "erledige", side_effect=erledige) as e:
            ende = self.fahren(["torch", "pakete"])
        self.assertEqual(1, e.call_count)
        self.assertEqual((True, [], False), (ende["angehalten"], ende["fertig"], ende["neustart"]))

    def test_fehler_stoppt_mit_klarem_text(self):
        with mock.patch.object(wizard, "erledige", side_effect=RuntimeError("kein Netz")) as e:
            ende = self.fahren(["torch", "pakete"])
        self.assertEqual(1, e.call_count)
        self.assertIn("kein Netz", ende["fehler"])

    def test_modell_laden_fortschritt_und_platz(self):
        t = K.teil("gedaechtnis")

        def laden(_repo, d, _ordner, fortschritt, _stopp, revision):
            self.assertEqual(40, len(revision))
            fortschritt("lade", d.groesse, d.groesse)
        with mock.patch.object(H, "laden", side_effect=laden) as l, \
                mock.patch.object(H, "frei_auf_platte", return_value=10**12), mock.patch.object(ES, "TAKT_S", 0):
            ende = self.fahren(["gedaechtnis"])
        self.assertEqual(len(t.dateien), l.call_count)
        self.assertEqual(([t.titel], False), (ende["fertig"], ende["neustart"]))
        self.assertAlmostEqual(1.0, [f for a, f in self.ev if a == "einrichten_lauf"][-1]["anteil"])
        with mock.patch.object(H, "laden") as l, mock.patch.object(H, "frei_auf_platte", return_value=10**6):
            self.assertIn("Nicht genug Platz", self.fahren(["gedaechtnis"])["fehler"])
        l.assert_not_called()

    def test_download_angehalten(self):
        with mock.patch.object(H, "laden", side_effect=H.Abbruch), mock.patch.object(H, "frei_auf_platte", return_value=10**12):
            self.assertTrue(self.fahren(["gedaechtnis"])["angehalten"])


class Torch(unittest.TestCase):
    def installieren(self, da=False, frei=True, kann=None, kanal="cu130"):
        import venvpflege as V
        with mock.patch.object(wizard, "_venv_python", return_value=Path("python.exe")), \
                mock.patch.object(wizard, "torch_befehl", return_value=f"pip3 install torch torchvision --index-url https://download.pytorch.org/whl/{kanal}"), \
                mock.patch.object(V, "site_packages", return_value=Path("site")), \
                mock.patch.object(V, "installiert", return_value={"torch": "2+cpu"} if da else {}), \
                mock.patch.object(V, "torch_frei", return_value=frei), \
                mock.patch.object(V, "torch_kann", return_value={"laedt": True, "cuda": True} if kann is None else kann), \
                mock.patch.object(uvsetup, "pip_install") as pip:
            try:
                return wizard.install_torch(), pip
            except RuntimeError as e:
                return str(e), pip

    def test_frisch_und_falscher_bau(self):
        text, pip = self.installieren()
        self.assertIn("cu130", text)
        self.assertEqual(["--index-url", "https://download.pytorch.org/whl/cu130"], pip.call_args.kwargs["extra"])
        _t, pip = self.installieren(da=True)
        self.assertIn("--reinstall-package", pip.call_args.kwargs["extra"])

    def test_benutzt_oder_laedt_nicht(self):
        text, pip = self.installieren(da=True, frei=False)
        self.assertIn("neu starten", text)
        pip.assert_not_called()
        self.assertIn("lädt aber nicht", self.installieren(kann={})[0])
        self.assertIn("Grafikkarte", self.installieren(kann={"laedt": True, "cuda": False})[0])
        self.assertIn("installiert", self.installieren(kann={"laedt": True, "cuda": False}, kanal="cpu")[0])

    def test_anhalten_beendet_den_prozess(self):
        def halt(_t):
            raise ES.Angehalten
        with self.assertRaises(ES.Angehalten):
            uvsetup._run([sys.executable, "-c", "import time; time.sleep(60)"], halt)
        self.assertFalse(uvsetup._LAUFEND)


class Fenster(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        import einricht_seite
        self.gesendet, self.gewaehlt = [], []
        self.s = einricht_seite.EinrichtSeite(NS(senden=self.gesendet.append, nutzer_waehlt=self.gewaehlt.append))
        with mock.patch.object(wizard, "check_all", return_value=PRUEFUNG), \
                mock.patch.object(K, "stand", return_value=[(t, False) for t in K.KATALOG]), \
                mock.patch.object(ES, "_vram_mb", return_value=16000):
            self.daten = {**ES.stand(), "lauf": None, "neustart": False}
        self.s.setzen(self.daten)

    def test_erst_nach_bestaetigung(self):
        with mock.patch.object(self.s, "_fragen", return_value=False) as f:
            self.s._alles()
        self.assertEqual([], self.gesendet)
        self.assertIn("Lizenz", f.call_args.args[1])
        self.assertIn(self.daten["torch_groesse"], f.call_args.args[1])
        with mock.patch.object(self.s, "_fragen", return_value=True):
            self.s._alles()
            self.s._einzeln("hoeren")
        self.assertEqual([{"op": "einrichten_los", "ids": self.daten["empfohlen"]},
                          {"op": "einrichten_los", "ids": ["hoeren"]}], self.gesendet)

    def test_waehrend_der_arbeit_gesperrt(self):
        self.s.lauf({"titel": "🔥 PyTorch", "nr": 1, "von": 2, "text": "lädt", "anteil": 0.5})
        self.assertFalse(any(k.isEnabled() for k in self.s.knoepfe))
        self.assertEqual(500, self.s.arbeit_balken.value())
        with mock.patch.object(self.s, "_fragen", return_value=True):
            self.s._einzeln("hoeren")
        self.assertEqual([], self.gesendet)
        self.s._anhalten()
        self.s.ende({"fertig": [], "fehler": "", "angehalten": True, "neustart": False})
        self.assertEqual([{"op": "einrichten_stopp"}, {"op": "einrichten"}], self.gesendet)
        self.assertIn("Angehalten", self.s.meldung.text())
        self.assertTrue(all(k.isEnabled() for k in self.s.knoepfe))

    def test_offenes_fenster_zeigt_laufende_arbeit(self):
        self.s.setzen({**self.daten, "lauf": {"titel": "x", "nr": 1, "von": 1, "text": "lädt", "anteil": -1}})
        self.assertTrue(self.s.laeuft)


class Sitzung(unittest.IsolatedAsyncioTestCase):
    async def test_oeffnet_sich_nur_einmal_von_selbst(self):
        import main
        geoeffnet, cfg = [], {}

        async def oeffnen(_ctx, seite=""):
            geoeffnet.append(seite)
        with mock.patch.dict(os.environ), mock.patch.object(main, "control_oeffnen", oeffnen), \
                mock.patch.object(main.config, "load", return_value=cfg), \
                mock.patch.object(main.config, "update", side_effect=lambda **k: cfg.update(k)), \
                mock.patch.object(main.asyncio, "sleep", mock.AsyncMock()), \
                mock.patch.object(ES, "grundlage_fehlt", return_value=True) as fehlt:
            os.environ.pop("NEMICLI_TESTLAUF", None)
            await main.einrichten_beim_ersten_mal(None)
            await main.einrichten_beim_ersten_mal(None)
            self.assertEqual(["einrichten"], geoeffnet)
            cfg.clear()
            fehlt.return_value = False
            await main.einrichten_beim_ersten_mal(None)
        self.assertEqual(["einrichten"], geoeffnet)


if __name__ == "__main__":
    unittest.main()
