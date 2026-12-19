"""🧮 Speicher & Ressourcen: geladene Modelle nur nachsehen (nichts nachladen), Prozesse mit Grafik- und Arbeitsspeicher,
Freigeben über die vorhandenen entladen()-Funktionen, Seite im Controllcenter mit Knöpfen.

python -m unittest tests.test_ressourcen
"""
import os
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for d in ("", "tests", "core", "tools", "engines", "ui"):
    if str(ROOT / d) not in sys.path:
        sys.path.insert(0, str(ROOT / d))

import ressourcen as RS   # noqa: E402


def _motoren(chat=True, beschreiber=True, stimme=False, krea=("transformer",)):
    aufrufe = []
    g = types.SimpleNamespace(_motor=("C:/modelle/test-q4.gguf", 4096, object()) if chat else None)
    g.entladen = lambda grund="": (aufrufe.append(("chat", grund)), setattr(g, "_motor", None))
    b = types.SimpleNamespace(an=beschreiber)
    b.geladen = lambda: b.an
    b.entladen = lambda: (aufrufe.append(("beschreiber",)), setattr(b, "an", False))
    s = types.SimpleNamespace(an=stimme)
    s.geladen = lambda: s.an
    s.freigeben = lambda: (aufrufe.append(("stimme",)), setattr(s, "an", False))
    k = types.SimpleNamespace(ram=list(krea))
    k.im_ram = lambda: list(k.ram)
    k.entladen = lambda: (aufrufe.append(("krea",)), k.ram.clear())
    bm = types.SimpleNamespace(entladen=lambda: aufrufe.append(("bildmotoren",)))
    return {"gguflokal": g, "bildbeschreiber": b, "stimme": s, "krea": k, "bildmotoren": bm}, aufrufe


class Nachsehen(unittest.TestCase):
    def test_geladen_nur_was_schon_da_ist(self):
        module, _ = _motoren()
        with mock.patch.dict(sys.modules, module):
            sys.modules.pop("bildmotoren.gemeinsam", None)
            arten = [(e["art"], e["was"]) for e in RS.geladen()]
        self.assertEqual([("chat", "test-q4.gguf"), ("beschreiber", ""), ("bilder", "transformer")], arten)
        with mock.patch.dict(sys.modules, {n: None for n in ("gguflokal", "bildbeschreiber", "stimme", "krea",
                                                             "bildmotoren.gemeinsam")}):
            self.assertEqual([], RS.geladen())                                      # nichts geladen, nichts geholt
            self.assertIn("Nichts", RS.geladen_text())

    def test_prozesse(self):
        with mock.patch("debugbericht.prozesse", return_value=[("spiel.exe", 111, 8000), ("python.exe", os.getpid(),
                                                                                          500)]):
            liste = RS.prozesse()
            text = RS.prozesse_text()
        self.assertEqual(("spiel.exe", False), (liste[0]["name"], liste[0]["nemicli"]))
        ich = next(e for e in liste if e["pid"] == os.getpid())
        self.assertTrue(ich["nemicli"])
        self.assertGreater(ich["ram_mb"], 0)
        self.assertIn("spiel.exe (111): 7.8 GB Grafik", text)
        self.assertIn(f"⭐ python.exe ({os.getpid()}): 0.5 GB Grafik · ", text)


class Freigeben(unittest.TestCase):
    def test_chat_und_alles(self):
        module, aufrufe = _motoren(stimme=True)
        with mock.patch.dict(sys.modules, module):
            self.assertEqual("Freigegeben: chat", RS.freigeben("chat"))
            self.assertEqual([("chat", "Ressourcen")], aufrufe)
            self.assertEqual("Freigegeben: beschreiber, bilder, stimme", RS.freigeben("alles"))
            self.assertEqual("Da war nichts geladen.", RS.freigeben("bilder"))
        self.assertEqual({"chat", "beschreiber", "stimme", "krea", "bildmotoren"}, {a[0] for a in aufrufe[1:]})
        with self.assertRaises(ValueError):
            RS.freigeben("festplatte")


class Seite(unittest.TestCase):
    def test_felder_und_knopf(self):
        import kontrollzentrum as KZ
        with mock.patch.object(RS, "geladen_text", return_value="💬 Chat-Modell"), \
                mock.patch.object(RS, "prozesse_text", return_value="a (1): 1.0 GB Grafik"):
            seite = KZ.einstell_daten("ressourcen")
        felder = {f["schluessel"]: f for a in seite["abschnitte"] for f in a["felder"]}
        self.assertEqual("💬 Chat-Modell", felder["@geladen"]["wert"])
        self.assertEqual({"!chat", "!bilder", "!alles"}, {k for k, f in felder.items() if f["art"] == "knopf"})
        self.assertEqual(({"gguf_leerlauf_min": 30}, None),
                         KZ.einstell_werte_pruefen("ressourcen", {"gguf_leerlauf_min": 30}))
        self.assertIsNotNone(KZ.einstell_werte_pruefen("ressourcen", {"!chat": 1})[1])  # Knopf ist kein Wert
        with mock.patch.object(RS, "freigeben", return_value="Freigegeben: chat") as frei:
            self.assertEqual("Freigegeben: chat", KZ.einstell_knopf("ressourcen", "!chat"))
        frei.assert_called_once_with("chat")
        for kennung, knopf in (("ressourcen", "!festplatte"), ("privatschutz", "!chat")):
            with self.assertRaises(ValueError):
                KZ.einstell_knopf(kennung, knopf)
        self.assertNotIn("ressourcen", KZ.EINSTELL_BILDER)

    def test_fenster_knopf_sendet(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        import control_fenster as CF
        import kontrollzentrum as KZ
        gesendet = []
        f = CF.ControlFenster(mock.MagicMock(senden=gesendet.append))
        self.addCleanup(f.deleteLater)
        f._ereignis({"t": "stand", "name": "Test", "baum": KZ.baum(), "modus": "favoriten", "favoriten": []})
        f.waehlen_id("ressourcen")
        self.assertEqual(f.stapel.currentIndex(), CF.SEITEN["ressourcen"])
        with mock.patch.object(RS, "geladen_text", return_value="x"), mock.patch.object(RS, "prozesse_text",
                                                                                         return_value="y"):
            f._ereignis({"t": "einstellungen", **KZ.einstell_daten("ressourcen")})
        from control_fenster import Knopf
        knoepfe = [k for k in f.einstell["ressourcen"].findChildren(Knopf) if k.text().strip() == "Alles"]
        knoepfe[0].click()
        self.assertEqual({"op": "einstell_knopf", "id": "ressourcen", "knopf": "!alles"}, gesendet[-1])

    def test_sitzung(self):
        quelle = (ROOT / "Hauptprogramm" / "main_dienste.py").read_text(encoding="utf-8")
        self.assertIn('"einstell_knopf": einstell_knopf', quelle)
        self.assertIn('"gilt sofort."', quelle)


def tearDownModule():
    try:
        import qt_testhilfe
        qt_testhilfe.aufraeumen()
    except Exception:
        pass


if __name__ == "__main__":
    unittest.main()
