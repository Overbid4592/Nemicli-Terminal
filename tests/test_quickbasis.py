"""Grundlage für Qt-Quick-Fenster: QML-Modul „Nemi“, Farben aus design.py, ListenModell, laden()."""
import atexit
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import qt_testhilfe                                       # noqa: E402
from PySide6.QtWidgets import QApplication                 # noqa: E402

import design                                             # noqa: E402
import quickbasis as Q                                    # noqa: E402

APP = QApplication.instance() or QApplication([])
_ENGINES = []

ALLE_BAUSTEINE = """
import QtQuick
import Nemi

Window {
    visible: false
    width: 800; height: 600
    property int zeilen: liste.count
    property string erste: liste.count ? liste.itemAtIndex(0).titel : ""
    property color textfarbe: probeText.color
    Leiste { id: leiste; height: 400; eintraege: [{ zeichen: "A", titel: "Eins" }, { zeichen: "B", titel: "Zwei" }]
             onGewechselt: (i) => leiste.aktuell = i }
    Item {
        anchors { left: leiste.right; right: parent.right; top: parent.top; bottom: zeile.top }
        Seite { nummer: 0; aktuell: leiste.aktuell
            Karte { width: 300; height: 200
                Column {
                    T { id: probeText; text: "Text" }
                    Schalter { text: "Schalter"; an: true }
                    WellenKnopf { text: "Knopf" }
                }
            }
        }
        Seite { nummer: 1; aktuell: leiste.aktuell }
    }
    ListView {
        id: liste
        width: 200; height: 200
        model: probeModell
        delegate: T { required property string titel; required property int wert; text: titel + wert }
    }
    Statuszeile { id: zeile; anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        T { text: "Status" }
    }
}
"""


def _laden(text, kontext=None):
    d = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, d, True)
    datei = Path(d) / "Probe.qml"
    datei.write_text(text, encoding="utf-8")
    engine, warnungen = Q.laden(datei, kontext)
    _ENGINES.append(engine)
    return engine, warnungen


class Grundlage(unittest.TestCase):
    def test_qmldir_nennt_genau_die_dateien(self):
        ordner = Q.qml_ordner() / "Nemi"
        genannt = {z.split()[-1] for z in (ordner / "qmldir").read_text(encoding="utf-8").splitlines()[1:] if z.strip()}
        self.assertEqual(genannt, {p.name for p in ordner.glob("*.qml")})

    def test_farben_wie_design(self):
        karte = Q.farben()
        self.assertEqual(karte, design.FARBE)
        self.assertEqual(set(Q.schrift()), {"familie", "px", "faktor"})

    def test_listenmodell(self):
        m = Q.ListenModell(["titel", "wert"])
        m.setzen([{"titel": "a", "wert": 1}, {"titel": "b", "wert": 2}])
        m.einfuegen(0, {"titel": "neu", "wert": 0})
        m.entfernen(2)
        self.assertEqual(m.anzahl, 2)
        self.assertEqual([m.zeile(i)["titel"] for i in range(2)], ["neu", "a"])
        rolle = {bytes(v).decode(): k for k, v in m.roleNames().items()}["wert"]
        self.assertEqual(m.data(m.index(1), rolle), 1)
        self.assertIsNone(m.data(m.index(5), rolle))
        m.entfernen(9)                                    # außerhalb: nichts passiert
        self.assertEqual(m.anzahl, 2)

    def test_angleichen_meldet_nur_geaenderte_zeilen(self):
        m = Q.ListenModell(["schluessel", "wert"])
        m.setzen([{"schluessel": "a", "wert": 1}, {"schluessel": "b", "wert": 2}])
        neu_gebaut, geaendert = [], []
        m.modelReset.connect(lambda: neu_gebaut.append(1))
        m.dataChanged.connect(lambda oben, *_: geaendert.append(oben.row()))
        m.angleichen([{"schluessel": "a", "wert": 1}, {"schluessel": "b", "wert": 5}], "schluessel")
        self.assertEqual((neu_gebaut, geaendert), ([], [1]))
        m.angleichen([{"schluessel": "c", "wert": 0}], "schluessel")   # andere Schlüssel: neu aufbauen
        self.assertEqual(neu_gebaut, [1])
        self.assertEqual(m.zeile(0), {"schluessel": "c", "wert": 0})

    def test_alle_bausteine_laden_ohne_warnung(self):
        modell = Q.ListenModell(["titel", "wert"])
        modell.setzen([{"titel": "x", "wert": 7}])
        engine, warnungen = _laden(ALLE_BAUSTEINE, {"probeModell": modell})
        self.assertEqual(warnungen, [])
        wurzel = engine.rootObjects()[0]
        APP.processEvents()
        self.assertEqual(wurzel.property("zeilen"), 1)
        self.assertEqual(wurzel.property("textfarbe").name(), design.FARBE["text"])

    def test_esc_ruft_stoppen_der_bruecke(self):
        from PySide6.QtCore import QObject, Slot

        class Bruecke(QObject):
            def __init__(self):
                super().__init__()
                self.gestoppt = 0

            @Slot()
            def stoppen(self):
                self.gestoppt += 1

        b = Bruecke()
        datei = Path(tempfile.mkdtemp()) / "Leer.qml"
        atexit.register(shutil.rmtree, datei.parent, True)
        datei.write_text("import QtQuick\nItem {}\n", encoding="utf-8")
        fenster, warnungen = Q.huelle(datei, {"probe": b}, "Probe", (200, 100))
        try:
            self.assertEqual(warnungen, [])
            fenster._esc.activated.emit()
            self.assertEqual(1, b.gestoppt)
        finally:
            fenster.close()
            fenster.deleteLater()

    def test_fehler_im_qml_wird_gemeldet(self):
        _, warnungen = _laden("import QtQuick\nimport Nemi\nWindow { Karte { gibtsNicht: 1 } }")
        self.assertTrue(warnungen)


def tearDownModule():
    for engine in _ENGINES:
        for obj in engine.rootObjects():
            obj.deleteLater()
        engine.deleteLater()
    _ENGINES.clear()
    APP.processEvents()
    qt_testhilfe.aufraeumen()


if __name__ == "__main__":
    unittest.main()
