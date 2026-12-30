"""Nemi Office mit Kopfleiste und Startseite in Qt Quick: Reiter wie eine QTabBar, Karten „zuletzt benutzt“,
Kacheln, Ablegen, Hell/Dunkel auch in QML, Rettung nach Absturz, Rückfall."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import qt_testhilfe                                       # noqa: E402
from PySide6.QtCore import QObject, QUrl                  # noqa: E402
from PySide6.QtGui import QColor, QImage                  # noqa: E402
from PySide6.QtWidgets import QApplication, QTabBar       # noqa: E402

import design                                             # noqa: E402
import office_aussehen as OA                              # noqa: E402
import office_quick as OQ                                 # noqa: E402
import office_sicherung as SI                             # noqa: E402
import paths                                              # noqa: E402
import profilordner                                       # noqa: E402

APP = QApplication.instance() or QApplication([])
tearDownModule = qt_testhilfe.aufraeumen


class Reiter(unittest.TestCase):
    """Die ReiterLeiste verhält sich wie eine QTabBar – das Office verlässt sich auf Index und Signale."""

    def _ablauf(self, leiste):
        signale = []
        leiste.currentChanged.connect(signale.append)
        for t in ("Start", "A", "B", "C", "D"):
            leiste.addTab(t)
        leiste.setCurrentIndex(2)
        leiste.removeTab(2)                     # der aktuelle: rechts daneben wird aktiv
        leiste.removeTab(1)                     # davor: der Index rückt nach
        leiste.setCurrentIndex(2)
        leiste.removeTab(2)                     # der letzte: links daneben
        leiste.setCurrentIndex(1)               # schon aktiv: kein Signal
        return signale, leiste.currentIndex(), [leiste.tabText(i) for i in range(leiste.count())]

    def test_wie_qtabbar(self):
        self.assertEqual(self._ablauf(QTabBar()), self._ablauf(OQ.ReiterLeiste()))

    def test_ansicht(self):
        r = OQ.ReiterLeiste()
        r.addTab("🏠 Start")
        r.addTab("x")
        r.setTabIcon(1, None)
        r.setTabToolTip(1, "C:/x.png")
        self.assertEqual([{"titel": "🏠 Start", "tipp": "", "bild": False, "schliessbar": False},
                          {"titel": "x", "tipp": "C:/x.png", "bild": True, "schliessbar": True}], r.ansicht())


class Office(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.daten = Path(tmp.name)
        self._farben = dict(design.FARBE)
        for p in (mock.patch.object(paths, "DATEN", self.daten), mock.patch.object(profilordner, "aktiv", lambda: "Test"),
                  mock.patch.object(OA, "_pfad", lambda: self.daten / OA.DATEI)):
            p.start()
            self.addCleanup(p.stop)
        self.f = OQ.OfficeQuick(None)
        self.b = self.f.bruecke
        self.ordner = Path(self.f.ordner)
        self.ordner.mkdir(parents=True, exist_ok=True)
        self.addCleanup(self._zu)

    def _zu(self):
        for s in self.f._seiten():
            if hasattr(s, "feld"):
                s.feld.document().setModified(False)
                s.quelle.document().setModified(False)
            else:
                s._veraendert = False
        self.f.close()
        self.f.deleteLater()
        design.FARBE.update(self._farben)

    def datei(self, name, inhalt=""):
        p = self.ordner / name
        if name.endswith(".png"):
            bild = QImage(40, 30, QImage.Format.Format_RGB32)
            bild.fill(QColor("#f472b6"))
            bild.save(str(p))
        else:
            p.write_text(inhalt, encoding="utf-8")
        return p

    def test_qml_ohne_warnung(self):
        self.assertEqual([], self.f.warnungen)
        self.assertEqual("🏠 Start", self.b.kopf["reiter"][0]["titel"])
        self.assertEqual(0, self.b.kopf["aktuell"])
        self.assertTrue(self.b.start["leer"])
        self.assertEqual(["schreiben", "tabelle", "malen", "datenbank", "planer", "oeffnen"],
                         [k["app"] for k in self.b.kacheln])
        self.assertTrue(self.b.kacheln[2]["bild"].startswith("data:image/png;base64,"))   # eigenes Malen-Symbol

    def test_dokumente_als_reiter_und_karten(self):
        md = self.datei("notiz.md", "# Notiz\n\nInhalt")
        csv = self.datei("haushalt.csv", "Monat;Miete\nJan;650\n")
        png = self.datei("bild.png")
        for p in (md, csv, png):
            self.f.oeffnen(str(p))
        self.assertEqual(4, self.f.reiter.count())
        self.assertEqual(3, self.b.kopf["aktuell"])
        self.assertTrue(self.b.kopf["reiter"][3]["bild"])                        # Malen-Symbol im Reiter
        self.assertEqual("malen", self.f.aktuelle_seite().app)
        self.b.reiterWaehlen(0)
        self.assertIsNone(self.f.aktuelle_seite())
        karten = {k["name"]: k for k in self.b.zuletzt}
        self.assertEqual(("text", "MD"), (karten["notiz"]["art"], karten["notiz"]["endung"]))
        self.assertIn("Inhalt", karten["notiz"]["text"])
        self.assertEqual(("tabelle", 2, ["Jan", "650"]), (karten["haushalt"]["art"], karten["haushalt"]["spalten"],
                                                         karten["haushalt"]["zeilen"][1]))
        self.assertEqual("bild", karten["bild"]["art"])
        self.assertTrue(karten["bild"]["bild"].startswith("file:"))
        self.b.suchen("HAUS")
        self.assertEqual(["haushalt"], [k["name"] for k in self.b.zuletzt])
        self.b.suchen("")
        self.b.karteOeffnen(karten["notiz"]["pfad"])                             # schon offen: hinwechseln
        self.assertEqual(4, self.f.reiter.count())
        self.assertEqual("schreiben", self.f.aktuelle_seite().app)
        self.b.karteVergessen(karten["haushalt"]["pfad"])
        self.assertNotIn("haushalt", [k["name"] for k in self.b.zuletzt])
        self.assertTrue(csv.exists())                                            # Datei bleibt
        self.b.karteOeffnen("C:/fremd.md")                                       # nicht in der Liste: nichts
        self.assertEqual(4, self.f.reiter.count())

    def test_reiter_schliessen(self):
        self.f.oeffnen(str(self.datei("a.md", "a")))
        self.f.oeffnen(str(self.datei("b.md", "b")))
        self.b.reiterSchliessen(0)                                               # Start bleibt immer
        self.assertEqual(3, self.f.reiter.count())
        self.b.reiterWaehlen(1)
        self.b.reiterSchliessen(1)
        self.assertEqual(["🏠 Start", "✍️ b"], [r["titel"].replace(".md", "") for r in self.b.kopf["reiter"]])
        self.assertIs(self.f.stapel.currentWidget(), self.f.stapel.widget(self.f.reiter.currentIndex()))
        self.assertEqual("b", Path(self.f.aktuelle_seite().pfad).stem)

    def test_reiter_links_vom_aktuellen_schliessen(self):
        for n in ("a", "b", "c"):
            self.f.oeffnen(str(self.datei(f"{n}.md", n)))
        self.assertEqual(3, self.f.reiter.currentIndex())
        self.b.reiterSchliessen(1)                                               # „a“, links vom aktiven „c“
        self.assertEqual(2, self.f.reiter.currentIndex())
        self.assertIs(self.f.stapel.currentWidget(), self.f.stapel.widget(self.f.reiter.currentIndex()))
        self.assertEqual("c", Path(self.f.aktuelle_seite().pfad).stem)

    def test_kacheln(self):
        self.b.kachel("schreiben")
        self.assertEqual("schreiben", self.f.aktuelle_seite().app)
        self.b.kachel("planer")
        self.assertEqual("planer", self.f.aktuelle_seite().app)
        with mock.patch.object(self.f, "oeffnen_dialog") as dialog:
            self.b.kachel("oeffnen")
        dialog.assert_called_once()
        n = self.f.reiter.count()
        self.b.kachel("gibtsnicht")
        self.assertEqual(n, self.f.reiter.count())

    def test_ablegen_nur_lokal(self):
        p = self.datei("abgelegt.md", "x")
        self.b.ablegen([QUrl("file://server/freigabe/x.md"), "https://example.com/x.md"])
        self.assertEqual(1, self.f.reiter.count())
        self.b.ablegen([QUrl.fromLocalFile(str(p)).toString()])
        self.assertEqual(2, self.f.reiter.count())

    def test_hell_dunkel_auch_in_qml(self):
        self.b.modusSetzen("hell")
        self.assertEqual("hell", self.b.kopf["modus"])
        for teil in (self.f.kopf, self.f.start):
            farbe = teil.ansicht.rootContext().contextProperty("farbe")
            self.assertEqual(design.FARBE["grund"], farbe["grund"])
        self.assertEqual(OA.palette("hell", self.f.schema)["grund"], design.FARBE["grund"])
        self.assertEqual("hell", OA.laden()[0])                                  # gemerkt fürs nächste Mal

    def test_kugel_umschalten(self):
        self.f.show()
        self.b.kugelUmschalten()
        self.assertFalse(self.b.kopf["kugel"])
        self.assertFalse(self.f.nemi.kugel.isVisible())
        self.b.kugelUmschalten()
        self.assertTrue(self.f.nemi.kugel.isVisible())

    def test_rettung_nach_absturz(self):
        self.b.kachel("schreiben")
        s = self.f.aktuelle_seite()
        s.feld.document().setMarkdown("Absturz-Text")
        s.feld.document().setModified(True)
        self.f._sichern()
        s._sicherung_id = None                                                   # wie nach einem neuen Start
        self.f.start.sicherungen_zeigen()
        self.assertIn("Nicht gespeicherte Arbeit", self.b.start["rettung"])
        self.b.wiederherstellen()
        self.assertIn("Absturz-Text", self.f.aktuelle_seite().feld.toPlainText())
        self.assertEqual("", self.b.start["rettung"])
        self.assertEqual(1, len(SI.vorhanden(self.f.ordner)))                     # bleibt bis zum Speichern

    def test_gruss(self):
        self.f._ereignis({"t": "stand", "name": "Nemi", "modell": True})
        self.assertIn("Nemi ist dabei", self.b.start["gruss"])

    def test_verbinden_erst_nach_aufbau(self):
        gesendet = []

        class Leitung(QObject):
            from PySide6.QtCore import Signal
            ereignis = Signal(object)
            getrennt = Signal()

            def senden(self, a):
                gesendet.append(a)
        lt = Leitung()
        self.f.verbinden(lt)
        self.assertEqual([{"op": "stand"}], gesendet)
        lt.ereignis.emit({"t": "stand", "name": "Nemi"})
        self.assertIn("Nemi", self.b.start["gruss"])

    def test_ohne_qml_das_bisherige_fenster(self):
        kaputt = mock.MagicMock(warnungen=["kaputt"])
        with mock.patch.object(OQ.quickbasis, "rueckfall_gewuenscht", return_value=False), \
                mock.patch.object(OQ, "OfficeQuick", return_value=kaputt), \
                mock.patch.object(OQ.OF, "_leitung", return_value=None), \
                mock.patch("officelink.klick", return_value=False), \
                mock.patch.object(OQ.OF, "OfficeFenster") as alt, \
                mock.patch("gui_fenster._dunkler_rahmen"), mock.patch.object(APP, "exec", return_value=0):
            self.assertEqual(0, OQ.starten([]))
        alt.assert_called_once_with(None)
        kaputt.verbinden.assert_not_called()


if __name__ == "__main__":
    unittest.main()
