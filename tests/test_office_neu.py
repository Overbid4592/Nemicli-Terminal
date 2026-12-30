"""Nemi Office, neue Teile: Schrift, Hoch/Tief, Beschriftungen, Kopf-/Fußzeile in docx/odt/rtf; SVERWEIS,
Zahlenformate und Rahmen in xlsx/ods; Hell/Dunkel/System mit Farbschemas; Band mit Reitern; Beschriftungen zählen,
Fußnoten, Inhaltsverzeichnis, Suchen & Ersetzen, Lesemodus; Rückgängig nach Strukturänderungen; Diagramme;
automatische Sicherung; Neuschreiben langer Texte gesperrt."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "engines", "tools", "ui"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)
sys.path.insert(0, str(Path(__file__).resolve().parent))

import paths  # noqa: E402
import profilordner  # noqa: E402
import qt_testhilfe  # noqa: E402
from buero import docx, odt, rtf, tabformate  # noqa: E402
from buero.tabelle import Mappe, zahl_formatieren  # noqa: E402
from buero.textmodell import Absatz, Dokument, Lauf, ist_beschriftung, schrift_sauber  # noqa: E402

tearDownModule = qt_testhilfe.aufraeumen

try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QTextCursor
    from PySide6.QtWidgets import QApplication
    import design
    import office_aussehen as OA
    import office_fenster
    import office_schreiben as OS
    import office_sicherung as SI
except ImportError:                                   # PySide6 fehlt
    office_fenster = None


class Formate(unittest.TestCase):
    DOK = Dokument(kopf="Wochenplan", fuss="Entwurf", seitenzahl=True, bloecke=[
        Absatz([Lauf("Groß", schrift="Georgia", groesse=18), Lauf(" normal"), Lauf("2", lage="hoch")]),
        Absatz([Lauf("Abbildung 1: Ein Fuchs")], vorlage="beschriftung"),
        Absatz([Lauf("H"), Lauf("2", lage="tief"), Lauf("O")]),
    ])

    def _rund(self, schreiben, lesen, endung):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / f"t.{endung}"
            p.write_bytes(schreiben(self.DOK))
            return lesen(p)

    def test_docx_und_odt_behalten_alles(self):
        for schreiben, lesen, endung in ((docx.schreiben_bytes, docx.lesen, "docx"),
                                         (odt.schreiben_bytes, odt.lesen, "odt")):
            r = self._rund(schreiben, lesen, endung)
            self.assertEqual(("Wochenplan", "Entwurf", True), (r.kopf, r.fuss, r.seitenzahl), endung)
            a, b, c = r.bloecke
            self.assertEqual(("Georgia", 18.0), (a.laeufe[0].schrift, a.laeufe[0].groesse), endung)
            self.assertEqual("hoch", a.laeufe[-1].lage, endung)
            self.assertEqual("beschriftung", b.vorlage, endung)
            self.assertEqual("tief", c.laeufe[1].lage, endung)

    def test_rtf_groesse_und_lage_kopf_wird_geschrieben(self):
        roh = rtf.nach_bytes(self.DOK)
        self.assertIn(b"{\\header", roh)
        self.assertIn(b"\\fldinst PAGE", roh)
        self.assertIn(b"Georgia", roh)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.rtf"
            p.write_bytes(roh)
            r = rtf.lesen(p)
        self.assertEqual(3, len(r.bloecke))                 # Kopf-/Fußzeile sind kein Absatz im Text
        self.assertEqual((18.0, "hoch"), (r.bloecke[0].laeufe[0].groesse, r.bloecke[0].laeufe[-1].lage))
        self.assertEqual("beschriftung", r.bloecke[1].vorlage)

    def test_beschriftung_und_schriftname(self):
        self.assertTrue(ist_beschriftung("Abbildung 3: Fuchs"))
        self.assertTrue(ist_beschriftung("Tabelle 12. Kosten"))
        self.assertFalse(ist_beschriftung("Die Abbildung 3 zeigt"))
        self.assertEqual("Georgia", schrift_sauber(" Georgia "))
        self.assertEqual("", schrift_sauber('Arial"/><x'))


class Tabelle(unittest.TestCase):
    def mappe(self):
        m = Mappe()
        b = m.blaetter[0]
        for i, (a, p) in enumerate((("Apfel", "1,5"), ("Birne", "2"), ("Kiwi", "0,8"))):
            m.setzen(b, i, 0, a)
            m.setzen(b, i, 1, p)
        for i, (g, n) in enumerate((("0", "E"), ("50", "D"), ("70", "C"), ("90", "A"))):
            m.setzen(b, i, 3, g)
            m.setzen(b, i, 4, n)
        return m, b

    def test_sverweis(self):
        m, b = self.mappe()
        for s, f in enumerate(('=SVERWEIS("birne";A1:B3;2;FALSCH)', '=SVERWEIS("Mango";A1:B3;2;0)',
                               "=SVERWEIS(75;D1:E4;2)", '=VLOOKUP("Kiwi",A1:B3,2,FALSE)',
                               '=SVERWEIS("Apfel";A1:B3;3;0)')):
            m.setzen(b, 5, s, f)
        m.berechnen()
        self.assertEqual(["2", "#NV", "C", "0,8", "#BEZUG!"], [m.anzeige(b, 5, s) for s in range(5)])

    def test_zahlenformate_und_rahmen_in_xlsx_und_ods(self):
        self.assertEqual("1.235", zahl_formatieren(1234.5, "tausend"))          # ,5 rundet auf
        self.assertEqual("1.234,50 €", zahl_formatieren(1234.5, "euro"))
        self.assertEqual("12,5 %", zahl_formatieren(0.125, "prozent"))
        self.assertIsNone(zahl_formatieren("Text", "euro"))
        m = Mappe()
        b = m.blaetter[0]
        for s, art in enumerate(("zwei", "tausend", "euro", "prozent")):
            m.setzen(b, 0, s, "1234,5" if art != "prozent" else "0,125")
            m.format_setzen(b, 0, s, {"zahl": art, "rahmen": True})
        m.berechnen()
        soll = [m.anzeige(b, 0, s) for s in range(4)]
        with tempfile.TemporaryDirectory() as d:
            for endung, schreiben, lesen in (("xlsx", tabformate.xlsx_bytes, tabformate.xlsx_lesen),
                                             ("ods", tabformate.ods_bytes, tabformate.ods_lesen)):
                p = Path(d) / f"t.{endung}"
                p.write_bytes(schreiben(m))
                r = lesen(p)
                rb = r.blaetter[0]
                self.assertEqual(soll, [r.anzeige(rb, 0, s) for s in range(4)], endung)
                self.assertTrue(all(r.format(rb, 0, s).get("rahmen") for s in range(4)), endung)


@unittest.skipIf(office_fenster is None, "PySide6 fehlt")
class Aussehen(unittest.TestCase):
    def test_jede_rolle_eigene_farbe_und_tausch(self):
        for modus in ("hell", "dunkel"):
            for schema in OA.SCHEMAS:
                p = OA.palette(modus, schema)
                self.assertEqual(len(p), len(set(p.values())), (modus, schema))
        alt, neu = OA.palette("dunkel", "lila"), OA.palette("hell", "minze")
        stil = f"QFrame {{ background: {alt['grund']}; color: {alt['text']}; border: 1px solid #123456; }}"
        self.assertEqual(f"QFrame {{ background: {neu['grund']}; color: {neu['text']}; border: 1px solid #123456; }}",
                         OA.tauschen(stil, alt, neu))

    def test_hell_ist_gut_lesbar(self):
        def leucht(c):
            r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
            f = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in (r, g, b)]
            return 0.2126 * f[0] + 0.7152 * f[1] + 0.0722 * f[2]

        for rolle in ("text", "dim", "blass"):
            a, b = leucht(OA.HELL[rolle]), leucht(OA.HELL["flaeche_hell"])
            self.assertGreaterEqual((max(a, b) + 0.05) / (min(a, b) + 0.05), 4.5, rolle)

    def test_wahl_gemerkt(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(OA, "_pfad", lambda: Path(d) / OA.DATEI):
            self.assertEqual(("system", "lila"), OA.laden())
            OA.speichern("hell", "sonne")
            self.assertEqual(("hell", "sonne"), OA.laden())


@unittest.skipIf(office_fenster is None, "PySide6 fehlt")
class _Basis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls._farben = dict(design.FARBE)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ordner = Path(tmp.name)
        for p in (mock.patch.object(paths, "DATEN", self.ordner), mock.patch.object(profilordner, "aktiv", lambda: "Test"),
                  mock.patch.object(OA, "_pfad", lambda: self.ordner / OA.DATEI)):
            p.start()
            self.addCleanup(p.stop)
        self.fenster = office_fenster.OfficeFenster(None)
        self.addCleanup(self._zu)

    def _zu(self):
        for s in self.fenster._seiten():
            if hasattr(s, "feld"):
                s.feld.document().setModified(False)
                s.quelle.document().setModified(False)
            else:
                s._veraendert = False
        self.fenster.close()
        self.fenster.deleteLater()
        design.FARBE.update(self._farben)

    def schreiben(self, md: str = ""):
        self.fenster.neu("schreiben")
        s = self.fenster.aktuelle_seite()
        if md:
            s.feld.document().setMarkdown(md)
        return s


class Schreiben(_Basis):
    def test_band_mit_reitern_und_worten(self):
        s = self.schreiben()
        self.assertEqual(["Start", "Einfügen", "Layout", "Verweise", "Prüfen", "Ansicht"], list(s.band.leisten))
        self.assertEqual("Speichern", s.band.leisten["Start"].findChildren(
            office_fenster.Werkzeugknopf)[0].text())

    def test_hell_dunkel_wechsel_faerbt_um(self):
        s = self.schreiben()
        self.fenster.aussehen_setzen(modus="hell", schema="rose")
        self.assertEqual(OA.HELL["grund"], design.FARBE["grund"])
        self.assertIn(OA.HELL["grund"], s.styleSheet() + self.fenster.styleSheet())
        self.assertEqual(("hell", "rose"), OA.laden())
        self.fenster.aussehen_setzen(modus="dunkel")
        self.assertNotEqual(OA.HELL["grund"], design.FARBE["grund"])

    def test_ueberschriften_bleiben_lesbar(self):
        """Qt setzt beim Neuzeichnen eines Stylesheets die erste Palette eines Labels wieder ein – trotzdem richtig."""
        from PySide6.QtGui import QPalette
        gruss = self.fenster.start.gruss
        for modus, schema in (("hell", "lila"), ("dunkel", "minze"), ("hell", "lila"), ("hell", "sonne")):
            self.fenster.aussehen_setzen(modus=modus, schema=schema)
            self.assertEqual(design.FARBE["text"], gruss.palette().color(QPalette.ColorRole.WindowText).name(),
                             (modus, schema))

    def test_beschriftungen_zaehlen(self):
        s = self.schreiben("Ein Bild\n\nNoch eins\n")
        c = s.feld.textCursor()
        c.movePosition(QTextCursor.MoveOperation.End)
        s.feld.setTextCursor(c)
        s.beschriftung("Abbildung")
        c = QTextCursor(s.feld.document().begin())
        s.feld.setTextCursor(c)
        s.beschriftung("Abbildung")                      # vorne eingefügt: die alte wird Nummer 2
        texte = [b.text() for b in s._bloecke() if b.text().startswith("Abbildung")]
        self.assertEqual(["Abbildung 1: ", "Abbildung 2: "], texte)
        dok = OS.qt_zu_modell(s.feld.document())
        self.assertEqual(2, sum(1 for a in dok.bloecke if getattr(a, "vorlage", "") == "beschriftung"))

    def test_fussnoten_und_inhaltsverzeichnis(self):
        s = self.schreiben("# Kapitel\n\nText eins.\n\n## Teil\n\nText zwei.\n")
        with mock.patch.object(OS.QInputDialog, "getText", side_effect=[("Erste Quelle", True),
                                                                         ("Zweite Quelle", True)]):
            c = QTextCursor(s.feld.document().findBlockByNumber(3))
            c.movePosition(QTextCursor.MoveOperation.EndOfBlock)
            s.feld.setTextCursor(c)
            s.fussnote()
            c = QTextCursor(s.feld.document().findBlockByNumber(1))
            c.movePosition(QTextCursor.MoveOperation.EndOfBlock)
            s.feld.setTextCursor(c)
            s.fussnote()                                  # davor eingefügt: wird Nummer 1
        text = s.feld.toPlainText()
        self.assertIn("Text eins.1", text)
        self.assertIn("Text zwei.2", text)
        self.assertIn("1  Zweite Quelle", text)
        self.assertIn("2  Erste Quelle", text)
        self.assertEqual(1, text.count("Fußnoten"))
        c = QTextCursor(s.feld.document().begin())
        s.feld.setTextCursor(c)
        s.inhaltsverzeichnis()
        s.inhaltsverzeichnis()                            # erneuert, nicht doppelt
        text = s.feld.toPlainText()
        self.assertEqual(1, text.count("Inhalt\n"))
        self.assertIn("Kapitel  ·  1", text)

    def test_text_nach_den_fussnoten_bleibt(self):
        s = self.schreiben("Text eins.\n")
        with mock.patch.object(OS.QInputDialog, "getText", return_value=("Quelle", True)):
            c = QTextCursor(s.feld.document().begin())
            c.movePosition(QTextCursor.MoveOperation.EndOfBlock)
            s.feld.setTextCursor(c)
            s.fussnote()
        c = QTextCursor(s.feld.document())
        c.movePosition(QTextCursor.MoveOperation.End)
        c.insertBlock()                                   # erbt das Format des Fußnoten-Bereichs
        c.insertText("Nachtrag")
        s.neu_nummerieren()
        text = s.feld.toPlainText()
        self.assertIn("Nachtrag", text)
        self.assertEqual(1, text.count("Fußnoten"))
        self.assertEqual(1, text.count("1  Quelle"))

    def test_kopf_fuss_in_docx_und_pdf(self):
        s = self.schreiben("Hallo")
        s.eigenschaften.kopf.setText("Wochenplan")
        s.eigenschaften.zahl.setChecked(True)
        s.eigenschaften._uebernehmen()
        ziel = self.ordner / "k.docx"
        with mock.patch.object(OS.QFileDialog, "getSaveFileName", return_value=(str(ziel), "")):
            self.assertTrue(s.speichern(unter=True))
        r = docx.lesen(ziel)
        self.assertEqual(("Wochenplan", True), (r.kopf, r.seitenzahl))
        pdf = self.ordner / "k.pdf"
        OS.pdf_schreiben(s.feld.document(), str(pdf))
        self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))

    def test_suchen_ersetzen_und_lesemodus(self):
        s = self.schreiben("Apfel und apfel und Birne")
        s.suchen_ersetzen()
        s._suchen.suche.setText("apfel")
        s._suchen.ersatz.setText("Pflaume")
        self.assertEqual(2, s._suchen.alle_ersetzen())
        self.assertEqual("Pflaume und Pflaume und Birne", s.feld.toPlainText())
        s.feld.undo()
        self.assertEqual("Apfel und apfel und Birne", s.feld.toPlainText())      # ein Schritt zurück
        s.k_lesen.setChecked(True)
        self.assertTrue(s.band.isHidden() and s.feld.isReadOnly())
        s.k_lesen.setChecked(False)
        self.assertFalse(s.band.isHidden() or s.feld.isReadOnly())

    def test_schrift_und_hochgestellt(self):
        s = self.schreiben("Wasser")
        c = s.feld.textCursor()
        c.select(QTextCursor.SelectionType.Document)
        s.feld.setTextCursor(c)
        s.schriftart("Georgia")
        s.schriftgroesse("14")
        lauf = OS.qt_zu_modell(s.feld.document()).bloecke[0].laeufe[0]
        self.assertEqual(("Georgia", 14.0), (lauf.schrift, lauf.groesse))

    def test_langer_text_nicht_neu_schreiben(self):
        import office_agent
        s = self.schreiben("x " * (OS.KONTEXT_GRENZE // 2 + 100))
        vorher = s.feld.toPlainText()
        ok, text = office_agent.Ausfuehrer(self.fenster, None)._schreiben(s, {"tool": "neu_schreiben",
                                                                                 "text": "kurz"})
        self.assertFalse(ok)
        self.assertIn("zu lang", text)
        self.assertEqual(vorher, s.feld.toPlainText())                         # nichts verloren
        kurz = self.schreiben("Kurzer Text")
        ok, _ = office_agent.Ausfuehrer(self.fenster, None)._schreiben(kurz, {"tool": "neu_schreiben",
                                                                              "text": f"a {OS.GEKUERZT} b"})
        self.assertFalse(ok)                                                    # Kürzel aus dem Kontext: nie

    def test_rechtschreibung_wenn_da(self):
        from buero.rechtschreibung import Pruefer
        p = Pruefer("de-DE")
        if not p.verfuegbar():
            self.skipTest("keine Rechtschreibprüfung von Windows")
        fehler = p.fehler("Das ist ein Tset.")
        self.assertEqual([(12, 4)], fehler)
        self.assertIn("Test", p.vorschlaege("Tset"))


class TabelleUndSicherung(_Basis):
    def test_struktur_rueckgaengig(self):
        self.fenster.neu("tabelle")
        t = self.fenster.aktuelle_seite()
        m, b = t.modell.mappe, t.modell.blatt
        m.setzen(b, 0, 0, "1")
        m.setzen(b, 1, 0, "2")
        m.setzen(b, 2, 0, "=SUMME(A1:A2)")
        m.berechnen()
        t.struktur("zeile", 0, 1, False)
        self.assertEqual("2", m.anzeige(t.modell.blatt, 0, 0))
        self.assertTrue(t.modell.rueckgaengig())
        self.assertEqual(("1", "3"), (t.modell.mappe.anzeige(t.modell.blatt, 0, 0),
                                      t.modell.mappe.anzeige(t.modell.blatt, 2, 0)))
        self.assertTrue(t.modell.wiederholen())
        self.assertEqual("2", t.modell.mappe.anzeige(t.modell.blatt, 0, 0))

    def test_diagramm(self):
        import office_diagramm as DG
        namen, reihen = DG.daten_aus([["Monat", "Essen", "Strom"], ["Sep", 320.0, 80.0], ["Okt", 295.0, 84.0]])
        self.assertEqual((["Sep", "Okt"], {"Essen": [320.0, 295.0], "Strom": [80.0, 84.0]}), (namen, reihen))
        for art in DG.ARTEN:
            self.assertFalse(DG.zeichnen(art, namen, reihen, "Titel").isNull())

    def test_diagramm_luecken_und_doppelte_namen(self):
        import math
        import office_diagramm as DG
        namen, reihen = DG.daten_aus([["Monat", "Wert", "Wert"], ["Sep", 5.0, 1.0], ["Okt", "offen", -2.0],
                                      ["Nov", 7.0, 3.0]])
        self.assertEqual(["Wert", "Wert (2)"], list(reihen))
        self.assertTrue(math.isnan(reihen["Wert"][1]))                # Text ist keine Null
        self.assertIn("1 Feld ohne Zahl", DG.hinweis("linie", reihen))
        self.assertIn("1 negativer Wert", DG.hinweis("torte", {"Wert": reihen["Wert (2)"]}))
        self.assertEqual("", DG.hinweis("balken", {"Wert": [1.0]}))
        for art in DG.ARTEN:
            self.assertFalse(DG.zeichnen(art, namen, reihen).isNull())
        f = DG.DiagrammFenster(None, "linie", namen, reihen, str(self.ordner))
        self.addCleanup(f.dialog.deleteLater)
        self.assertTrue(f.speichern(str(self.ordner / "d.png")))
        self.assertFalse(f.speichern(str(self.ordner / "fehlt" / "d.png")))
        self.assertIn("Nicht gespeichert", f.meldung.text())

    def test_pdf_zahl_nie_abgeschnitten(self):
        import office_seiten as S
        from PySide6.QtGui import QFont
        font = QFont()
        font.setPixelSize(14)
        self.assertEqual("1", S.zahl_einpassen("1", font, 100)[0])
        self.assertEqual("###", S.zahl_einpassen("123456789012", font, 1)[0])

    def test_sicherung_und_wiederherstellen(self):
        s = self.schreiben("Wichtiger Entwurf")
        s.feld.document().setModified(True)
        self.fenster._sichern()
        self.assertEqual(1, len(SI.vorhanden(self.fenster.ordner)))
        s.feld.document().setModified(False)
        self.fenster.reiter_schliessen(self.fenster.stapel.indexOf(s))
        self.assertEqual([], SI.vorhanden(self.fenster.ordner))   # sauber geschlossen: Kopie weg
        s2 = self.schreiben("Absturz-Text")
        s2.feld.document().setModified(True)
        self.fenster._sichern()
        s2._sicherung_id = None                                     # wie nach einem Absturz: neuer Start
        self.fenster.start.sicherungen_zeigen()
        self.assertTrue(self.fenster.start.rettung.isVisibleTo(self.fenster.start))
        self.fenster.wiederherstellen()
        neu = self.fenster.aktuelle_seite()
        self.assertIn("Absturz-Text", neu.feld.toPlainText())
        self.assertIsNone(neu.pfad)
        self.assertEqual(1, len(SI.vorhanden(self.fenster.ordner)))     # erst nach Speichern oder Schließen weg
        self.fenster.start.sicherungen_zeigen()
        self.assertFalse(self.fenster.start.rettung.isVisibleTo(self.fenster.start))
        neu.als_pdf(str(self.ordner / "nur.pdf"))
        self.assertEqual(1, len(SI.vorhanden(self.fenster.ordner)))     # PDF ist nur eine Ausgabe
        neu.pfad = str(self.ordner / "fertig.docx")
        self.assertTrue(neu.speichern())
        self.assertEqual([], SI.vorhanden(self.fenster.ordner))

    def test_pdf_beim_schliessen_ist_nicht_gespeichert(self):
        import office_tabelle as OT
        s = self.schreiben("Text")
        s.feld.document().setModified(True)
        self.fenster.neu("tabelle")
        t = self.fenster.aktuelle_seite()
        t.modell.setzen([(0, 0, "1")])
        for seite, modul in ((s, OS), (t, OT)):
            ziel = str(self.ordner / f"{seite.app}.pdf")
            with mock.patch.object(modul, "frage_speichern", return_value="speichern"), \
                    mock.patch.object(modul.QFileDialog, "getSaveFileName", return_value=(ziel, "")):
                self.assertFalse(seite.schliessen_ok(), seite.app)
            self.assertTrue(Path(ziel).is_file())

    def test_getipptes_beim_speichern_uebernehmen(self):
        s = self.schreiben("Text")
        s.eigenschaften.kopf.setText("Entwurf A")
        s.eigenschaften.kopf.setModified(True)
        s.pfad = str(self.ordner / "kopf.docx")
        self.assertTrue(s.speichern())
        self.assertEqual("Entwurf A", docx.lesen(s.pfad).kopf)
        self.fenster.neu("tabelle")
        t = self.fenster.aktuelle_seite()
        t.formelfeld.setText("42")
        t.formelfeld.setModified(True)
        t.pfad = str(self.ordner / "t.ods")
        self.assertTrue(t.speichern())
        t.raster.setCurrentIndex(t.modell.index(1, 0))
        t.raster.edit(t.modell.index(1, 0))
        t.raster.indexWidget(t.modell.index(1, 0)).setText("43")
        self.assertTrue(t.speichern())
        r = tabformate.ods_lesen(t.pfad)
        self.assertEqual(["42", "43"], [r.roh(r.blaetter[0], z, 0) for z in range(2)])

    def test_csv_meldet_fehlende_blaetter(self):
        self.fenster.neu("tabelle")
        t = self.fenster.aktuelle_seite()
        t.modell.setzen([(0, 0, "1")])
        t.pfad = str(self.ordner / "eins.csv")
        self.assertTrue(t.speichern())
        self.assertFalse(t.ungespeichert())
        t._blatt_dazu()
        t.modell.setzen([(0, 0, "2")])
        self.assertTrue(t.speichern())
        self.assertIn("andere Blätter", t.status.links.text())
        self.assertTrue(t.ungespeichert())

    def test_quelltext_nennt_verlust_und_behaelt_bilder(self):
        from PySide6.QtGui import QImage
        import office_markdown as MD
        s = self.schreiben("Text")
        s.feld.selectAll()
        s.schriftart("Georgia")
        s.feld.moveCursor(QTextCursor.MoveOperation.End)
        bild = QImage(20, 10, QImage.Format.Format_RGB32)
        bild.fill(0xFF8800)
        OS.bild_einfuegen(s.feld, bild)
        s.k_quelle.setChecked(True)
        self.assertIn("Schriftarten", s.status.links.text())
        s.quelle.setPlainText(s.quelle.toPlainText() + "\n\nMehr")
        s.k_quelle.setChecked(False)
        namen = MD.bilder_namen(s.feld.document())
        self.assertEqual(1, len(namen))
        self.assertIsNotNone(MD.bild_von(s.feld.document(), namen[0]))
        s.pfad = str(self.ordner / "nur.txt")
        self.assertTrue(s.speichern())
        self.assertIn("Bilder kann .txt nicht", s.status.links.text())

    def test_sicherung_enthaelt_text_aus_der_quellansicht(self):
        from buero import docx as DX
        s = self.schreiben("Alter Stand")
        s.k_quelle.setChecked(True)
        if not s.quelle_an:
            s.quelle_umschalten()
        s.quelle.setPlainText("Neuer Stand aus dem Quelltext")
        s.quelle.document().setModified(True)
        kopie = SI.schreiben(s, self.fenster.ordner)
        text = "".join(lauf.text for b in DX.lesen(kopie).bloecke for lauf in getattr(b, "laeufe", []))
        self.assertEqual("Neuer Stand aus dem Quelltext", text)
        self.assertTrue(s.quelle_an and s.ungespeichert())            # Ansicht und Dokument bleiben, wie sie sind
        self.assertEqual("Alter Stand", s.feld.toPlainText().strip())


if __name__ == "__main__":
    unittest.main()
