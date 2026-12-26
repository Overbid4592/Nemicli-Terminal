"""Bild-Werkstatt: eine Brücke für Malen und LoRA – Aufträge und Ereignisse landen nur in ihrem Reiter."""
import asyncio
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import qt_testhilfe                                       # noqa: E402
from PySide6.QtCore import QEvent, QObject, Qt, Signal     # noqa: E402
from PySide6.QtGui import QKeyEvent                        # noqa: E402
from PySide6.QtWidgets import QApplication                 # noqa: E402

import bildwerkstatt as BW                                # noqa: E402
import gui_bruecke                                        # noqa: E402

APP = QApplication.instance() or QApplication([])


class Weiterleitung(unittest.TestCase):
    """GuiBruecke mit Bereichen: gleich benannte Aufträge treffen nie den falschen Bereich."""

    def setUp(self):
        self.aufrufe = []
        self.br = gui_bruecke.GuiBruecke(None, {"pruefen": lambda a: self.aufrufe.append("ohne")})
        self.addCleanup(self.br.stop)
        self.malen = self.br.bereich("malen", {"pruefen": lambda a: self.aufrufe.append("malen")})
        self.lora = self.br.bereich("lora", {"pruefen": lambda a: self.aufrufe.append("lora"),
                                             "kaputt": lambda a: 1 / 0})

    def test_auftraege_nach_etikett(self):
        for etikett in ("lora", "malen", None, "fremd", ["lora"], 7):
            auftrag = {"op": "pruefen"} if etikett is None else {"op": "pruefen", "bereich": etikett}
            self.br._ausfuehren(auftrag)
        self.assertEqual(["lora", "malen", "ohne"], self.aufrufe)          # fremd/Liste/Zahl: niemand

    def test_lora_kennt_keine_malen_auftraege(self):
        self.br._ausfuehren({"op": "malen", "bereich": "lora"})
        self.assertEqual([], self.aufrufe)

    def test_ereignisse_tragen_das_etikett(self):
        gesendet = []
        with mock.patch.object(self.br, "senden", gesendet.append):
            self.lora.senden({"t": "fertig", "name": "x"})
            self.malen.senden({"t": "fertig", "bereich": "lora"})        # das Etikett setzt der Bereich
            self.br._ausfuehren({"op": "kaputt", "bereich": "lora"})
        self.assertEqual({"t": "fertig", "name": "x", "bereich": "lora"}, gesendet[0])
        self.assertEqual("malen", gesendet[1]["bereich"])
        self.assertEqual(("error", "lora"), (gesendet[2]["t"], gesendet[2]["bereich"]))

    def test_verbunden_wie_die_bruecke(self):
        self.assertFalse(self.lora.verbunden())


class Sitzung(unittest.TestCase):
    def test_eine_bruecke_zwei_bereiche(self):
        import main

        async def ablauf():
            br = await main.start_bildwerkstatt(NS(backend=None))
            try:
                return (set(br._bereiche), br.handlers, set(br._bereiche["malen"]), set(br._bereiche["lora"]),
                        set(br._bereiche["galerie"]), set(br._bereiche["motive"]))
            finally:
                br.stop()
        bereiche, ohne, malen, lora, galerie, motive = asyncio.run(ablauf())
        self.assertEqual({"malen", "galerie", "motive", "lora", "serie"}, bereiche)
        self.assertEqual({"start", "liste", "urteil"}, galerie)
        self.assertEqual({"start", "liste", "schalten", "malen", "einkleiden", "grundkleidung", "stopp"}, motive)
        self.assertEqual({}, ohne)                                         # ohne Etikett erreicht nichts
        self.assertIn("malen", malen)
        self.assertIn("starten", lora)
        self.assertNotIn("malen", lora)

    def test_oeffnen_waehlt_den_reiter(self):
        import main
        br = mock.Mock()
        br.verbunden.return_value = False
        with mock.patch.object(main, "BILD_BRUECKE", br), mock.patch.object(main, "gui_oeffnen") as oeffnen, \
                mock.patch.object(main.ui, "success"):
            asyncio.run(main.bildwerkstatt_oeffnen(NS(), "lora"))
            asyncio.run(main.bildwerkstatt_oeffnen(NS(), "<script>"))     # Unbekanntes: Malen
        self.assertEqual([("--bildwerkstatt", ("lora",)), ("--bildwerkstatt", ("malen",))],
                         [c.args[1:] for c in oeffnen.call_args_list])
        br.verbunden.return_value = True
        with mock.patch.object(main, "BILD_BRUECKE", br), mock.patch.object(main.ui, "info"):
            asyncio.run(main.bildwerkstatt_oeffnen(NS(), "lora"))
        br.senden.assert_called_with({"t": "vorne", "reiter": "lora"})


class Leitung(QObject):
    ereignis = Signal(object)
    getrennt = Signal()

    def __init__(self):
        super().__init__()
        self.gesendet = []

    def senden(self, auftrag):
        self.gesendet.append(auftrag)


class Fenster(unittest.TestCase):
    def setUp(self):
        self.lt = Leitung()
        self.f = BW.BildWerkstatt(self.lt, "lora")
        self.addCleanup(self.f.deleteLater)
        APP.processEvents()

    def test_start_mit_etikett_und_reiter(self):
        self.assertIn({"op": "start", "bereich": "malen"}, self.lt.gesendet)
        self.assertIn({"op": "stand", "bereich": "lora"}, self.lt.gesendet)
        self.assertTrue(all("bereich" in a for a in self.lt.gesendet))
        self.assertEqual("lora", self.f.reiter())
        self.assertEqual([], self.f.seiten["malen"].warnungen)

    def test_ereignisse_nur_im_eigenen_reiter(self):
        malen, lora = self.f.seiten["malen"].bruecke, self.f.seiten["lora"].bruecke
        self.lt.ereignis.emit({"t": "stand", "bereich": "lora", "personas": ["A", "B"], "loras": []})
        self.assertEqual(["A", "B"], lora.personas)
        self.lt.ereignis.emit({"t": "fertig", "bereich": "lora", "text": "LoRA fertig", "name": "x",
                               "datei": "", "sha256": "", "proben": []})
        self.assertNotIn("LoRA fertig", malen._status)                    # fertig gilt nur der LoRA
        self.lt.ereignis.emit({"t": "hinweis", "bereich": "malen", "text": "Gemerkt."})
        self.assertEqual("Gemerkt.", malen._status)
        self.lt.ereignis.emit({"t": "hinweis", "text": "ohne Etikett"})    # niemandem
        self.assertEqual("Gemerkt.", malen._status)

    def test_vorne_wechselt_den_reiter(self):
        self.lt.ereignis.emit({"t": "vorne", "reiter": "malen"})
        self.assertEqual("malen", self.f.reiter())
        self.assertTrue(self.f.knoepfe["malen"].aktiv and not self.f.knoepfe["lora"].aktiv)
        self.lt.ereignis.emit({"t": "vorne", "reiter": "lora", "bereich": "malen"})   # Seite darf nicht wechseln
        self.assertEqual("malen", self.f.reiter())
        self.f.knoepfe["lora"].click()
        self.assertEqual("lora", self.f.reiter())

    def test_esc_im_lora_reiter_haelt_das_malen_an(self):
        with mock.patch.object(self.f.seiten["malen"], "_anhalten") as anhalten:
            self.f.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
        anhalten.assert_called_once()

    def test_getrennt_erreicht_beide(self):
        self.lt.getrennt.emit()
        self.assertIn("getrennt", self.f.seiten["malen"].bruecke._status)
        self.assertIn("getrennt", self.f.seiten["lora"].bruecke._status)


class Rueckfall(unittest.TestCase):
    def test_bisherige_widgets(self):
        import atelier_fenster as AF
        import lora_fenster as LF
        lt = Leitung()
        with mock.patch.object(BW.quickbasis, "rueckfall_gewuenscht", return_value=True):
            f = BW.BildWerkstatt(lt)
        self.addCleanup(f.deleteLater)
        self.assertIsInstance(f.seiten["malen"], AF.AtelierFenster)
        self.assertIsInstance(f.seiten["lora"], LF.LoraFenster)
        import galerie_quick as GQ
        self.assertIsInstance(f.seiten["galerie"], GQ.GalerieWidget)
        import motive_quick as MQ
        self.assertIsInstance(f.seiten["motive"], MQ.MotiveWidget)
        self.assertEqual("malen", f.reiter())
        self.assertEqual({"malen", "galerie", "motive", "lora", "serie"}, {a.get("bereich") for a in lt.gesendet})

    def test_ohne_sitzung_kein_fenster(self):
        with mock.patch("gui_fenster.app_vorbereiten"), mock.patch("gui_fenster.leitung_oeffnen", return_value=None), \
                mock.patch.object(BW, "BildWerkstatt") as fenster:
            self.assertEqual(1, BW.starten(["lora"]))
        fenster.assert_not_called()


def tearDownModule():
    qt_testhilfe.aufraeumen()


if __name__ == "__main__":
    unittest.main()
