"""QML-Fenster: jede feste Schriftgröße wächst mit dem Schriftfaktor der Oberfläche."""
import re
import unittest
from pathlib import Path

QML = Path(__file__).resolve().parents[1] / "ui" / "qml"
FEST = re.compile(r"font\.pixelSize:[ \t]*\d+[ \t]*(?:;|\}|$)", re.M)


class Schriftfaktor(unittest.TestCase):
    def test_keine_feste_groesse(self):
        fest = {}
        for datei in sorted(QML.rglob("*.qml")):
            treffer = FEST.findall(datei.read_text(encoding="utf-8"))
            if treffer:
                fest[datei.name] = len(treffer)
        self.assertEqual({}, fest, "font.pixelSize: Math.round(<Zahl> * schrift.faktor) verwenden")


if __name__ == "__main__":
    unittest.main()
