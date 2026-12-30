"""Nemi Office: Eine vereinfacht geöffnete fremde Datei (Word, OpenDocument, Excel) wird nie still überschrieben –
Rückfrage beim ersten Strg+S, „Als Kopie“ lässt das Original stehen, „Überschreiben“ legt vorher eine Sicherung an."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_office import _Basis, office_fenster  # noqa: E402

if office_fenster is not None:
    import office_schreiben  # noqa: E402
    import office_tabelle  # noqa: E402
    from buero import ablage  # noqa: E402


class Ablage(unittest.TestCase):
    def test_kopie_und_sicherung(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "Brief.docx"
            p.write_bytes(b"original")
            self.assertEqual(ablage.kopie_vorschlag(p).name, "Brief (Nemi).docx")
            s = ablage.sicherung_vor_ueberschreiben(p)
            self.assertEqual(s.name, "Brief (Original vor Nemi).docx")
            self.assertEqual(s.read_bytes(), b"original")
            p.write_bytes(b"neu")
            ablage.sicherung_vor_ueberschreiben(p)                     # die erste Sicherung bleibt
            self.assertEqual(s.read_bytes(), b"original")
            zweite = Path(t) / "Brief (Original vor Nemi 2).docx"      # geändertes Original: weitere Sicherung
            self.assertEqual(zweite.read_bytes(), b"neu")
            ablage.sicherung_vor_ueberschreiben(p)
            self.assertEqual(len(list(Path(t).iterdir())), 3)
            from buero.textmodell import Dokument
            ablage.text_speichern(p, "docx", Dokument())               # eigene Fassung: keine neue
            self.assertEqual(ablage.sicherung_vor_ueberschreiben(p), s)
            self.assertEqual(len(list(Path(t).iterdir())), 3)
            self.assertIsNone(ablage.sicherung_vor_ueberschreiben(Path(t) / "fehlt.docx"))


class Schreiben(_Basis):
    def _fremd(self, end=".docx") -> tuple[Path, object]:
        self.fenster.neu("schreiben")
        s = self.fenster.aktuelle_seite()
        s.feld.document().setMarkdown("# Brief\n\nHallo")
        eigen = self.ordner / f"Entwurf{end}"
        s.pfad = str(eigen)
        self.assertTrue(s.speichern())
        p = self.ordner / f"Brief{end}"                           # „fremde“ Datei: nicht in diesem Fenster entstanden
        p.write_bytes(eigen.read_bytes())
        self.fenster.oeffnen(str(p))
        neu = self.fenster.aktuelle_seite()
        neu.feld.insertPlainText("x")
        return p, neu

    def test_docx_fragt_und_abbrechen_laesst_alles(self):
        p, s = self._fremd()
        self.assertTrue(s.vereinfacht)
        vorher = p.read_bytes()
        with mock.patch.object(office_schreiben, "fremd_speichern", return_value="abbrechen") as frage:
            self.assertFalse(s.speichern())
        frage.assert_called_once()
        self.assertEqual(p.read_bytes(), vorher)

    def test_ueberschreiben_legt_sicherung_an(self):
        p, s = self._fremd(".odt")
        vorher = p.read_bytes()
        with mock.patch.object(office_schreiben, "fremd_speichern", return_value="ueberschreiben"):
            self.assertTrue(s.speichern())
        self.assertEqual((self.ordner / "Brief (Original vor Nemi).odt").read_bytes(), vorher)
        self.assertIsNone(s.vereinfacht)
        with mock.patch.object(office_schreiben, "fremd_speichern") as frage:   # danach ohne Rückfrage
            s.feld.insertPlainText("y")
            self.assertTrue(s.speichern())
        frage.assert_not_called()

    def test_kopie_laesst_original_stehen(self):
        p, s = self._fremd()
        vorher = p.read_bytes()
        kopie = self.ordner / "Brief (Nemi).docx"
        with mock.patch.object(office_schreiben, "fremd_speichern", return_value="kopie"), \
                mock.patch.object(office_schreiben.QFileDialog, "getSaveFileName",
                                  side_effect=lambda _w, _t, vorschlag, _f: (vorschlag, "")):
            self.assertTrue(s.speichern())
        self.assertEqual(p.read_bytes(), vorher)
        self.assertTrue(kopie.is_file())
        self.assertEqual(Path(s.pfad), kopie)

    def test_eigenes_markdown_fragt_nicht(self):
        p, s = self._fremd(".md")
        self.assertIsNone(s.vereinfacht)
        with mock.patch.object(office_schreiben, "fremd_speichern") as frage:
            self.assertTrue(s.speichern())
        frage.assert_not_called()


class Tabelle(_Basis):
    def test_xlsx_fragt_und_sichert(self):
        self.fenster.neu("tabelle")
        t = self.fenster.aktuelle_seite()
        eigen = self.ordner / "Entwurf.xlsx"
        t.pfad = str(eigen)
        self.assertTrue(t.speichern())
        p = self.ordner / "Liste.xlsx"
        p.write_bytes(eigen.read_bytes())
        self.fenster.oeffnen(str(p))
        neu = self.fenster.aktuelle_seite()
        self.assertTrue(neu.vereinfacht)
        vorher = p.read_bytes()
        with mock.patch.object(office_tabelle, "fremd_speichern", return_value="abbrechen"):
            self.assertFalse(neu.speichern())
        self.assertEqual(p.read_bytes(), vorher)
        with mock.patch.object(office_tabelle, "fremd_speichern", return_value="ueberschreiben"):
            self.assertTrue(neu.speichern())
        self.assertEqual((self.ordner / "Liste (Original vor Nemi).xlsx").read_bytes(), vorher)


if __name__ == "__main__":
    unittest.main()
