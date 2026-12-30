"""Datenbank und Planer von Nemi Office ohne Oberfläche: Werte, Suche, Rückgängig, Wiederholung, Erinnerung."""
import datetime as dt
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for sub in ("core", "tools"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

from buero import datenbank as D  # noqa: E402
from buero import planer as P  # noqa: E402
from buero import werkzeuge as WZ  # noqa: E402
from buero.sicher import FormatFehler  # noqa: E402


class _Ordner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ordner = Path(tmp.name)


class DatenbankTest(_Ordner):
    def setUp(self):
        super().setUp()
        self.db = D.Datenbank.neu(self.ordner / "r.nemidb", "rezepte")
        self.addCleanup(self.db.schliessen)

    def test_werte_nach_art(self):
        nr = self.db.eintrag_dazu({"Name": "  Suppe ", "Kategorie": "hauptgericht", "Portionen": "1.234,5",
                                   "Lieblingsrezept": "ja"})
        werte = {self.db.feld(k).name: v for k, v in self.db.eintrag(nr).items()}
        self.assertEqual(werte, {"Name": "Suppe", "Kategorie": "Hauptgericht", "Portionen": 1234.5,
                                 "Lieblingsrezept": True})
        f = self.db.feld("Portionen")
        self.assertEqual(D.anzeige(f, 1234.5), "1234,5")
        self.assertEqual(D.wert_sauber(D.Feld(1, "Tag", "datum"), "3.5.26"), "2026-05-03")

    def test_falsche_werte_werden_abgelehnt(self):
        for werte in ({"Kategorie": "Pizza"}, {"Portionen": "viele"}, {"Gibtsnicht": "x"}, {"Foto": "c:/bild.png"}):
            with self.subTest(werte=werte), self.assertRaises(D.WertFehler):
                self.db.eintrag_dazu(werte)
        self.assertEqual(self.db.anzahl(), 0)

    def test_suche_filter_sortierung(self):
        a = self.db.eintrag_dazu({"Name": "Pfannkuchen", "Portionen": 4, "Zutaten": "Mehl\nEier"})
        b = self.db.eintrag_dazu({"Name": "Suppe", "Portionen": 10})
        c = self.db.eintrag_dazu({"Name": "Tee"})
        ids = lambda liste: [n for n, _w in liste]  # noqa: E731
        self.assertEqual(ids(self.db.auswahl("eier")), [a])
        self.assertEqual(ids(self.db.auswahl(filter_=[("Portionen", "groesser", "5")])), [b])
        self.assertEqual(ids(self.db.auswahl(filter_=[("Portionen", "leer", "")])), [c])
        self.assertEqual(ids(self.db.auswahl(sortierung=("Portionen", True))), [b, a, c])   # leer immer zuletzt
        self.assertEqual(ids(self.db.auswahl(sortierung=("Portionen", False))), [a, b, c])

    def test_rueckgaengig_auch_fuer_felder(self):
        nr = self.db.eintrag_dazu({"Name": "Tee", "Portionen": 1})
        portionen = self.db.feld("Portionen").id
        self.db.feld_loeschen("Portionen")
        self.assertIsNone(self.db.feld("Portionen"))
        self.assertNotIn(portionen, self.db.eintrag(nr))
        self.assertTrue(self.db.rueckgaengig())
        self.assertEqual(self.db.eintrag(nr)[portionen], 1.0)
        self.db.eintraege_loeschen([nr])
        self.db.rueckgaengig()
        self.assertEqual(self.db.anzahl(), 1)
        self.assertTrue(self.db.wiederholen())
        self.assertEqual(self.db.anzahl(), 0)

    def test_felder_anlegen_umbenennen_verschieben(self):
        f = self.db.feld_dazu("Schärfe", "auswahl", "mild, scharf, mild")
        self.assertEqual(f.optionen, ["mild", "scharf"])
        with self.assertRaises(D.WertFehler):
            self.db.feld_dazu("schärfe")
        self.db.feld_aendern("Schärfe", name="Würze")
        self.db.feld_verschieben("Würze", -1)
        namen = [x.name for x in self.db.felder()]
        self.assertLess(namen.index("Würze"), namen.index("Foto"))

    def test_bilder_und_aufraeumen(self):
        bild = self.db.bild_dazu(b"\x89PNG-test")
        nr = self.db.eintrag_dazu({"Name": "Kuchen"})
        self.db.eintrag_setzen(nr, {"Foto": bild})
        weg = self.db.bild_dazu(b"verwaist")
        self.assertEqual(self.db.aufraeumen(), 1)
        self.assertIsNone(self.db.bild(weg))
        self.assertEqual(self.db.bild(bild), b"\x89PNG-test")

    def test_import_und_export(self):
        n, neu, weg = self.db.importieren([["Name", "Portionen", "Bewertung"], ["Brot", "2", "gut"],
                                           ["Kuchen", "viele", "top"]])
        self.assertEqual((n, neu, weg), (2, ["Bewertung"], 1))
        zeilen = self.db.als_zeilen()
        self.assertEqual(zeilen[0][:3], ["Name", "Kategorie", "Portionen"])
        self.assertIn("Brot", [z[0] for z in zeilen])
        md = self.db.als_markdown(self.db.eintraege())
        self.assertTrue(md.startswith("| # | Name |"))

    def test_aus_zeilen_raet_arten(self):
        db = D.aus_zeilen(self.ordner / "i.nemidb", [["Name", "Alter", "Seit", "Aktiv", "Name"],
                                                     ["A", "3", "01.02.2020", "ja", "x"],
                                                     ["B", "4,5", "2021-03-04", "nein", "y"]])
        self.addCleanup(db.schliessen)
        self.assertEqual([(f.name, f.art) for f in db.felder()],
                         [("Name", "text"), ("Alter", "zahl"), ("Seit", "datum"), ("Aktiv", "janein"),
                          ("Name 2", "text")])

    def test_telefon_und_plz_bleiben_text(self):
        self.assertEqual(D.art_raten(["0123 456789", "0987654"]), "text")
        self.assertEqual(D.art_raten(["01234", "12345"]), "text")
        self.assertEqual(D.art_raten(["+49 123 4567"]), "text")
        self.assertEqual(D.art_raten(["0,5", "12", "3"]), "zahl")
        db = D.aus_zeilen(self.ordner / "t.nemidb", [["Telefon"], ["0123 456789"]])
        self.addCleanup(db.schliessen)
        f = db.feld("Telefon")
        self.assertEqual(f.art, "text")
        self.assertEqual(db.eintraege()[0][1][f.id], "0123 456789")

    def test_suche_findet_kein_none(self):
        nr = self.db.eintrag_dazu({"Name": "Brot"})
        self.assertEqual([n for n, _w in self.db.auswahl("none")], [])
        self.assertIn(nr, [n for n, _w in self.db.auswahl("brot")])

    def test_unveraendert_kein_rueckgaengig_schritt(self):
        nr = self.db.eintrag_dazu({"Name": "Brot"})
        schritte = len(self.db.rueck)
        self.db.eintrag_setzen(nr, {"Name": "Brot"})
        self.assertEqual(len(self.db.rueck), schritte)

    def test_fremde_dateien_werden_nicht_geoeffnet(self):
        (self.ordner / "kaputt.nemidb").write_bytes(b"kein sqlite")
        with self.assertRaises(FormatFehler):
            D.Datenbank.oeffnen(self.ordner / "kaputt.nemidb")
        fremd = self.ordner / "fremd.nemidb"
        con = sqlite3.connect(fremd)
        con.execute("CREATE TABLE meta (schluessel TEXT PRIMARY KEY, wert TEXT)")
        con.execute("INSERT INTO meta VALUES ('art', 'datenbank')")
        for t in ("felder", "eintraege", "bilder"):
            con.execute(f"CREATE TABLE {t} (id INTEGER PRIMARY KEY, x TEXT)")
        con.execute("CREATE TRIGGER t AFTER INSERT ON felder BEGIN DELETE FROM eintraege; END")
        con.commit()
        con.close()
        with self.assertRaises(FormatFehler):                     # Trigger: nicht unser Aufbau
            D.Datenbank.oeffnen(fremd)
        with self.assertRaises(FormatFehler):                     # Datenbank ist kein Planer
            P.Planer.oeffnen(self.ordner / "r.nemidb")

    def test_unbekannte_spalten_nie_ins_sql(self):
        with self.assertRaises(ValueError):
            self.db.aendern([("eintraege", None, {"daten": "{}", "x; DROP TABLE felder": 1})])
        self.assertTrue(self.db.felder())


class PlanerTest(_Ordner):
    def setUp(self):
        super().setUp()
        self.pl = P.Planer.im_ordner(self.ordner)
        self.addCleanup(self.pl.schliessen)

    def test_termin_und_zeiten(self):
        nr = self.pl.termin_dazu(titel="Zahnarzt", datum="30.11.2026", von="9:30", bis="10.15 Uhr", ort="Praxis")
        t = self.pl.zeile("termine", nr)
        self.assertEqual((t["beginn"], t["ende"]), ("2026-11-30T09:30", "2026-11-30T10:15"))
        self.pl.termin_setzen(nr, von="")                         # ganztägig
        self.assertEqual(self.pl.zeile("termine", nr)["beginn"], "2026-11-30")
        for falsch in ({"titel": "", "datum": "1.1.2026"}, {"titel": "x", "datum": "morgen"},
                       {"titel": "x", "datum": "1.1.2026", "von": "25:00"},
                       {"titel": "x", "datum": "1.1.2026", "wiederholung": "stündlich"}):
            with self.subTest(falsch=falsch), self.assertRaises(D.WertFehler):
                self.pl.termin_dazu(**falsch)

    def test_wiederholungen(self):
        self.pl.termin_dazu(titel="Sport", datum="02.11.2026", von="18:00", wiederholung="woechentlich")
        self.pl.termin_dazu(titel="Miete", datum="31.01.2026", wiederholung="monatlich")
        self.pl.termin_dazu(titel="Schalttag", datum="29.02.2024", wiederholung="jaehrlich")
        sport = [v.start.day for v in self.pl.vorkommen(dt.date(2026, 11, 1), dt.date(2026, 11, 30))
                 if v.termin["titel"] == "Sport"]
        self.assertEqual(sport, [2, 9, 16, 23, 30])
        miete = [(v.start.month, v.start.day) for v in self.pl.vorkommen(dt.date(2026, 1, 1), dt.date(2026, 6, 30))
                 if v.termin["titel"] == "Miete"]
        self.assertEqual(miete, [(1, 31), (2, 28), (3, 31), (4, 30), (5, 31), (6, 30)])     # kein Monat fällt aus
        schalt = [v.start.date().isoformat() for v in self.pl.vorkommen(dt.date(2024, 1, 1), dt.date(2028, 12, 31))
                  if v.termin["titel"] == "Schalttag"]
        self.assertEqual(schalt, ["2024-02-29", "2025-02-28", "2026-02-28", "2027-02-28", "2028-02-29"])

    def test_ende_nach_mitternacht(self):
        nr = self.pl.termin_dazu(titel="Feier", datum="31.12.2026", von="20:00", bis="02:00")
        self.assertEqual(self.pl.zeile("termine", nr)["ende"], "2027-01-01T02:00")
        self.pl.termin_setzen(nr, datum="30.12.2026")
        self.assertEqual(self.pl.zeile("termine", nr)["ende"], "2026-12-31T02:00")
        self.pl.termin_setzen(nr, bis="21:00")
        self.pl.termin_setzen(nr, von="22:00")                     # altes Ende passt nicht mehr: ohne Ende, nicht 23 Stunden
        self.assertEqual(self.pl.zeile("termine", nr)["ende"], "")

    def test_erinnerung_kommt_genau_einmal(self):
        self.pl.termin_dazu(titel="Zahnarzt", datum="30.11.2026", von="15:00", erinnern=30)
        self.pl.termin_dazu(titel="Ohne", datum="30.11.2026", von="15:00")
        zu_frueh = dt.datetime(2026, 11, 30, 14, 20)
        self.assertEqual(P.faellige_melden(self.ordner, zu_frueh), [])
        jetzt = dt.datetime(2026, 11, 30, 14, 31)
        self.assertEqual(P.faellige_melden(self.ordner, jetzt), ["📅 Zahnarzt – heute 15:00"])
        self.assertEqual(P.faellige_melden(self.ordner, jetzt), [])     # Fenster und Sitzung: nur einer meldet
        self.assertEqual(P.faellige_melden(self.ordner, dt.datetime(2026, 11, 30, 17, 0)), [])

    def test_wiederholte_erinnerung_je_vorkommen(self):
        self.pl.termin_dazu(titel="Tabletten", datum="01.11.2026", von="08:00", wiederholung="taeglich", erinnern=0)
        self.assertEqual(len(P.faellige_melden(self.ordner, dt.datetime(2026, 11, 5, 8, 0))), 1)
        self.assertEqual(len(P.faellige_melden(self.ordner, dt.datetime(2026, 11, 5, 8, 10))), 0)
        self.assertEqual(len(P.faellige_melden(self.ordner, dt.datetime(2026, 11, 6, 8, 1))), 1)

    def test_rueckgaengig_bringt_erinnerung_nicht_zurueck(self):
        nr = self.pl.termin_dazu(titel="Arzt", datum="30.11.2026", von="15:00", erinnern=15)
        self.pl.termin_setzen(nr, ort="Praxis")
        jetzt = dt.datetime(2026, 11, 30, 14, 50)
        self.assertEqual(len(P.faellige_melden(self.ordner, jetzt)), 1)
        self.pl.rueckgaengig()                                    # Ort weg – „schon erinnert“ bleibt
        self.assertEqual(P.faellige_melden(self.ordner, jetzt), [])

    def test_aufgaben_reihenfolge_und_abhaken(self):
        a = self.pl.aufgabe_dazu(titel="Normal")
        b = self.pl.aufgabe_dazu(titel="Dringend", wichtig=2, faellig="01.12.2026")
        c = self.pl.aufgabe_dazu(titel="Bald", faellig="29.11.2026")
        self.assertEqual([x["id"] for x in self.pl.aufgaben()], [b, c, a])
        self.pl.aufgabe_setzen(c, erledigt=True)
        self.assertEqual([x["id"] for x in self.pl.aufgaben()], [b, a])
        self.assertEqual([x["id"] for x in self.pl.aufgaben(erledigte=True)][-1], c)
        self.pl.rueckgaengig()
        self.assertEqual(len(self.pl.aufgaben()), 3)

    def test_ohne_planer_datei_wird_nichts_angelegt(self):
        leer = self.ordner / "leer"
        leer.mkdir()
        self.assertEqual(P.faellige_melden(leer), [])
        self.assertFalse((leer / P.DATEI).exists())


class WerkzeugeTest(unittest.TestCase):
    def test_pruefen_datenbank(self):
        self.assertIsNone(WZ.pruefen("datenbank", {"tool": "eintragen", "werte": {"Name": "x"}}))
        self.assertIsNotNone(WZ.pruefen("datenbank", {"tool": "eintragen", "werte": "Name=x"}))
        self.assertIsNotNone(WZ.pruefen("datenbank", {"tool": "eintragen",
                                                      "eintraege": [{"a": 1}] * (WZ.MAX_DB_EINTRAEGE + 1)}))
        self.assertIsNone(WZ.pruefen("datenbank", {"tool": "loeschen", "nr": [1, "2"]}))
        self.assertIsNotNone(WZ.pruefen("datenbank", {"tool": "loeschen", "nr": "alle"}))
        self.assertIsNotNone(WZ.pruefen("datenbank", {"tool": "zeichnen"}))

    def test_pruefen_planer(self):
        self.assertIsNone(WZ.pruefen("planer", {"tool": "termin", "titel": "x", "datum": "1.1.2026"}))
        self.assertIsNotNone(WZ.pruefen("planer", {"tool": "termin", "titel": "x"}))
        self.assertIsNone(WZ.pruefen("planer", {"tool": "termin", "nr": 3, "von": "10:00"}))
        self.assertIsNotNone(WZ.pruefen("planer", {"tool": "abhaken", "nr": True}))

    def test_loeschen_nie_aus_blossen_feldern(self):
        self.assertIsNone(WZ.werkzeug_aus_feldern("datenbank", {"nr": 3}))
        self.assertIsNone(WZ.werkzeug_aus_feldern("planer", {"nr": 3}))
        self.assertEqual(WZ.werkzeug_aus_feldern("planer", {"titel": "x", "datum": "1.1.2026"}), "termin")
        self.assertEqual(WZ.werkzeug_aus_feldern("planer", {"titel": "x"}), "aufgabe")


if __name__ == "__main__":
    unittest.main()
