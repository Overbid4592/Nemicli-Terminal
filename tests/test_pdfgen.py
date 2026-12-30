"""tools/pdfgen.py: kaputte Bildköpfe lassen nur das Bild aus, nicht das PDF."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    sys.path.insert(0, str(ROOT / sub))

import pdfgen   # noqa: E402


class BildkopfTests(unittest.TestCase):
    def test_abgeschnittener_bildkopf_liefert_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, roh in (("kurz.jpg", b"\xff\xd8\xff\xc0\x00\x11\x08"),
                              ("null.jpg", b"\xff\xd8\xff\xc0\x00\x11\x08\x00\x00\x00\x00\x03"),
                              ("kurz.png", b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR\x00\x00")):
                p = Path(tmp) / name
                p.write_bytes(roh)
                self.assertIsNone(pdfgen._load_image(p), name)


class ZielUndUmbruch(unittest.TestCase):
    def test_zielname(self):
        for ein, aus in (("a.pdf", "a.pdf"), ("a.md", "a.pdf"), ("Bericht 12.2026", "Bericht 12.2026.pdf"),
                         ("a", "a.pdf")):
            self.assertEqual(Path(aus), pdfgen.ziel_pfad(ein))

    def test_lange_woerter_passen_in_die_breite(self):
        zeilen = pdfgen._wrap_plain("kurz " + "x" * 300, 100, 10)
        self.assertEqual("kurz" + "x" * 300, "".join(zeilen).replace(" ", ""))
        self.assertTrue(all(pdfgen._text_width(z, 10, False) <= 100 for z in zeilen))

    def test_hohe_tabellenzeile_geht_ueber_seiten(self):
        doc = pdfgen.Document()
        doc.table([["Kopf", "B"], ["wort " * 3000, "b"]])
        self.assertGreater(len(doc.pages), 1)
        self.assertLessEqual(doc.y, pdfgen.BOTTOM_LIMIT + 8)

    def test_vorhandenes_pdf_wird_vollstaendig_ersetzt(self):
        with tempfile.TemporaryDirectory() as tmp:
            ziel = Path(tmp) / "a.pdf"
            ziel.write_bytes(b"x" * 100_000)
            pdfgen.markdown_to_pdf("# Titel", ziel)
            roh = ziel.read_bytes()
        self.assertTrue(roh.startswith(b"%PDF") and roh.endswith(b"%%EOF"))


if __name__ == "__main__":
    unittest.main()
