"""Karten aus OpenStreetMap: Markierung, Anweisung nur bei Ortsfragen, Kartenrechnung, Ortssuche mit Zwischenspeicher,
Kacheln nur gültig und als PNG, ohne Netz kein Warten je Kachel, Abrufe nur über die Allowlist."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
for d in ("", "core", "engines", "tools", "ui"):
    sys.path.insert(0, str(ROOT / d))

import karte  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


class Antwort:
    def __init__(self, daten=None, inhalt=b""):
        self._daten, self.content = daten, inhalt

    def json(self):
        return self._daten


class Markierung(unittest.TestCase):
    def test_lesen(self):
        self.assertEqual(("Alexanderplatz, Berlin", 16),
                         karte.markierung("Hier:\n[[karte: Alexanderplatz, Berlin | 16]]"))
        self.assertEqual(("Rom", None), karte.markierung("[[ Karte :  Rom ]]"))
        self.assertEqual(("Mond", 19), karte.markierung("[[karte: Mond | 40]]"))      # Zoom begrenzt
        self.assertEqual(("Paris", None), karte.markierung("[[karte: Paris]] und [[karte: Lyon]]"))
        self.assertIsNone(karte.markierung("[[bild: Strand]]"))
        self.assertIsNone(karte.markierung("[[karte:   ]]"))

    def test_entfernen_und_lesbar(self):
        self.assertEqual("Hier ist es:", karte.ohne_markierung("Hier ist es:\n\n[[karte: Rom | 11]]\n"))
        self.assertEqual("Text\n\nweiter", karte.ohne_markierung("Text\n\n[[karte: Rom]]\n\n\nweiter"))
        self.assertEqual("Gleich:", karte.ohne_markierung("Gleich:\n[[kar", streamt=True))
        self.assertEqual("Gleich:\n[[kar", karte.ohne_markierung("Gleich:\n[[kar"))
        self.assertEqual("x = [[1, 2]]", karte.ohne_markierung("x = [[1, 2]]", streamt=True))
        self.assertEqual("Da:\n🗺 Karte: Rom", karte.lesbar("Da:\n[[karte: Rom | 11]]"))

    def test_anweisung_nur_bei_ortsfragen(self):
        for frage in ("Zeig mir Berlin auf der Karte", "Wo liegt Ulm?", "Gib mir eine Map von Rom",
                      "Was gibt es in der Nähe vom Bahnhof?", "Wie komme ich zum Dom?",
                      "Eine Landkarte von Italien bitte"):
            self.assertEqual(karte.AUFTRAG, karte.auftrag(frage), frage)
        for frage in ("Erzähl mir einen Witz", "Mal mir einen Hund", "Was ist Python?", "",
                      "Wie heiß wird meine Grafikkarte?", "Was steht auf der Speisekarte?"):
            self.assertEqual("", karte.auftrag(frage), frage)
        self.assertTrue(karte.AUFTRAG.startswith("\n\n"))
        self.assertIn("[[karte:", karte.AUFTRAG)


class Rechnung(unittest.TestCase):
    def test_hin_und_zurueck(self):
        for lat, lon, z in ((52.52, 13.41, 15), (-33.86, 151.21, 4), (0.0, 0.0, 2)):
            x, y = karte.zu_pixel(lat, lon, z)
            lat2, lon2 = karte.zu_grad(x, y, z)
            self.assertAlmostEqual(lat, lat2, places=6)
            self.assertAlmostEqual(lon, lon2, places=6)
        self.assertEqual((karte.welt(3) / 2, karte.welt(3) / 2), karte.zu_pixel(0, 0, 3))

    def test_zoom_und_kacheln(self):
        self.assertEqual(14, karte.zoom_fuer(None))
        stadt = karte.zoom_fuer([52.33, 52.68, 13.08, 13.76])
        haus = karte.zoom_fuer([52.5219, 52.5220, 13.4132, 13.4133])
        self.assertLess(stadt, haus)
        self.assertEqual(17, haus)
        self.assertTrue(karte.kachel_gueltig(15, 0, 2 ** 15 - 1))
        for z, x, y in ((15, 2 ** 15, 0), (1, 0, 0), (20, 0, 0), (5, -1, 0), (5, True, 0), (5, 1.0, 0)):
            self.assertFalse(karte.kachel_gueltig(z, x, y), (z, x, y))
        self.assertEqual("https://www.openstreetmap.org/?mlat=52.52000&mlon=13.41000#map=15/52.52000/13.41000",
                         karte.osm_link(52.52, 13.41, 15))

    def test_ziele_stehen_auf_der_allowlist(self):
        import webfetch
        for url in (karte.SUCHE_URL, karte.KACHEL_URL.format(z=1, x=0, y=0), karte.OSM_SEITE):
            self.assertTrue(url.startswith("https://"))
            self.assertTrue(webfetch.is_allowed(url), url)


class Abrufe(unittest.TestCase):
    def setUp(self):
        karte._treffer.clear()
        self.ordner = Path(tempfile.mkdtemp())
        p = mock.patch.object(karte, "ordner", lambda: self.ordner)
        p.start()
        self.addCleanup(p.stop)

    def test_suche_mit_zwischenspeicher(self):
        daten = [{"display_name": "Ulm, Deutschland", "lat": "48.40", "lon": "9.99",
                  "boundingbox": ["48.3", "48.5", "9.8", "10.1"]}]
        with mock.patch.object(karte, "_abrufen", return_value=Antwort(daten)) as ab, \
                mock.patch.object(karte.time, "sleep"):
            t = karte.suchen("  ulm ")
            self.assertEqual(t, karte.suchen("ULM"))
        self.assertEqual(1, ab.call_count)
        self.assertEqual({"q": "ulm", "format": "jsonv2", "limit": 1}, ab.call_args.args[1])
        self.assertEqual(("Ulm, Deutschland", 48.40, 9.99), (t["name"], t["lat"], t["lon"]))
        self.assertIsInstance(t["zoom"], int)
        with mock.patch.object(karte, "_abrufen", return_value=Antwort([])), mock.patch.object(karte.time, "sleep"):
            self.assertIsNone(karte.suchen("Nirgendwo"))
        self.assertIsNone(karte.suchen("   "))

    def test_kachel_nur_png_und_aus_dem_speicher(self):
        with mock.patch.object(karte, "_abrufen", return_value=Antwort(inhalt=PNG)) as ab:
            pfad = karte.kachel(5, 1, 2)
            self.assertEqual(pfad, karte.kachel(5, 1, 2))
        self.assertEqual(1, ab.call_count)
        self.assertEqual(self.ordner / "5" / "1" / "2.png", pfad)
        self.assertEqual(PNG, pfad.read_bytes())
        with mock.patch.object(karte, "_abrufen", return_value=Antwort(inhalt=b"<html>")):
            with self.assertRaises(ValueError):
                karte.kachel(5, 3, 3)
        self.assertFalse((self.ordner / "5" / "3" / "3.png").exists())
        with self.assertRaises(ValueError):
            karte.kachel(5, 99, 0)

    def test_ohne_netz_nur_noch_gespeicherte(self):
        alt = karte.kachel_pfad(6, 2, 2)
        alt.parent.mkdir(parents=True)
        alt.write_bytes(PNG)
        import os
        os.utime(alt, (1, 1))                                  # abgelaufen: würde neu geladen
        with mock.patch.object(karte, "_abrufen", side_effect=OSError("offline")) as ab:
            aus = karte.kacheln(6, [[1, 1], [2, 2], [3, 3], [9999, 0], "x", [1]])
        self.assertEqual(1, ab.call_count)                     # nach dem ersten Fehler kein Netz mehr
        self.assertEqual([[2, 2, str(alt)]], aus)
        with mock.patch.object(karte, "_abrufen", return_value=Antwort(inhalt=PNG)):
            viele = karte.kacheln(8, [[x, 0] for x in range(100)])
        self.assertEqual(karte.KACHELN_JE_AUFTRAG, len(viele))
