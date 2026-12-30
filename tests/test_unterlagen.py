"""Unterlagen in Nemi Office: Beträge lesen, Forderungen rechnen, Berichtigungen, verschlüsseltes Fach."""
import datetime as dt
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import tresor                                             # noqa: E402
from buero import unterlagen as U                         # noqa: E402
from buero import unterlagen_ki as K                      # noqa: E402
from buero import ablage, datenbank as D, unterlagen_listen as L   # noqa: E402

HEUTE = dt.date(2026, 12, 20)


def belege(*werte):
    raus = []
    for i, w in enumerate(werte, 1):
        raus.append({**U.beleg(w, eingang="2026-12-20"), "nr": i})
    return raus


MAHNUNG = {"art": "mahnung", "absender": "Beispiel GmbH", "aktenzeichen": "R-2026-1184", "datum": "03.12.2026",
           "offen": "420,78 €", "faellig": "17.12.2026"}
PLAN = {"art": "ratenplan", "absender": "Muster Inkasso AG", "aktenzeichen": "INK 7730/26-B", "datum": "08.12.2026",
        "gesamt": "1.836,45 €", "gezahlt": "236,45 €", "offen": "1.600,00", "rate": "80,00", "faellig": "01.02.2027"}
ZAHLUNG = {"art": "ueberweisung", "absender": "Beispiel GmbH", "betrag": "50,00", "datum": "15.12.2026",
           "betreff": "R-2026-1184 Teilzahlung"}


class Zusammen(unittest.TestCase):
    LANG = "Musterstädter Wohnungs- und Baugesellschaft mbH"

    def test_abkuerzung_und_ratenplan_zaehlen_einmal(self):
        b = belege({**MAHNUNG, "absender": "MWB", "offen": "900,00", "iban": "DE89370400440532013000"},
                   {**PLAN, "absender": self.LANG, "gesamt": "", "gezahlt": "", "offen": "900,00", "anschrift": "Testweg 1"},
                   {"art": "mahnung", "absender": self.LANG})
        a = U.auswerten(b)
        self.assertEqual((len(a["posten"]), a["offen"], a["posten"][0]["name"]), (1, 90000, self.LANG))
        self.assertEqual((a["posten"][0]["kontakt"]["anschrift"], a["posten"][0]["kontakt"]["iban"][:4]), ("Testweg 1", "DE89"))

    def test_mehrere_seiten_eines_ratenplans_zaehlen_einmal(self):
        """Jede Seite einzeln fotografiert: alle gelten als Ratenplan, Name und Nummer sind verschieden gelesen."""
        plan = {"art": "ratenplan", "offen": "900,00", "datum": "01.12.2026"}
        seiten = [{**plan, "absender": "MWB mbH – " + self.LANG, "aktenzeichen": "1000/111-22"},
                  {**plan, "absender": "MWB", "aktenzeichen": "1000/333-22", "iban": "DE89370400440532013000"},
                  {**plan, "absender": self.LANG + " (MWB), Vermietung", "aktenzeichen": "1000/444-22", "rate": "50,00",
                   "faellig": "04.01.2027"},
                  {"art": "ratenplan", "absender": self.LANG}]
        for folge in (seiten, seiten[::-1]):
            a = U.auswerten(belege(*folge), dt.date(2026, 12, 28))
            self.assertEqual((len(a["posten"]), a["offen"], a["vielleicht_gleich"]), (1, 90000, []))
            p = a["posten"][0]
            self.assertEqual((p["rate"], p["termin"], p["kontakt"]["iban"][:4]), (5000, "2027-01-04", "DE89"))

    def test_zwei_rechnungen_ohne_nummer_zaehlen_beide(self):
        def r(offen, datum, nummer="", art="rechnung"):
            return {"art": art, "absender": "Beispiel GmbH", "offen": offen, "datum": datum, "aktenzeichen": nummer}
        erste = r("50", "01.12.2026")
        for folge, soll, pruefen in (
                ([erste, r("80", "05.12.2026")], 13000, 1), ([erste, r("80", "05.12.2026", "R-1002")], 13000, 1),
                ([r("50", "01.12.2026", "R-1001"), r("80", "05.12.2026")], 13000, 1),
                ([r("50", "01.12.2026", "R-1001"), r("80", "05.12.2026", "R-1002")], 13000, 0),
                ([erste, r("50", "05.12.2026")], 10000, 1), ([erste, erste], 5000, 0), ([erste, r("50", "")], 5000, 0),
                ([erste, r("55", "15.12.2026", art="mahnung")], 5500, 0), ([erste, r("150", "15.12.2026", art="mahnung")], 15000, 1),
                ([erste, r("80", "05.12.2026"), r("80", "15.12.2026", art="mahnung")], 13000, 1),
                ([r("50", "01.11.2026", "V-7000"), r("60", "01.12.2026", "V-7000")], 6000, 1),
                ([{**r("50", "01.12.2026", "R-1001"), "bezug": "K-5555"}, {**r("80", "05.12.2026", "R-1002"), "bezug": "K-5555"}], 13000, 0)):
            a = U.auswerten(belege(*folge), HEUTE)
            self.assertEqual((a["offen"], sum("Bitte prüfen" in U.kontakt_hinweis(p) for p in a["posten"])), (soll, pruefen), folge)

    def test_gleicher_betrag_faellt_auf(self):
        r = {"art": "rechnung", "absender": "Beispiel GmbH", "offen": "900", "datum": "01.12.2026", "aktenzeichen": "R-1111"}
        brief = {**r, "art": "brief", "aktenzeichen": "B-2222"}
        b = belege(r, brief)
        a = U.auswerten(b, HEUTE)
        self.assertEqual([U.kontakt_hinweis(p) for p in a["posten"]],
                         ["", "Bitte prüfen: gleicher Betrag wie bei 1.1. Ist es dieselbe Forderung?"])
        self.assertIn("gleicher Betrag wie bei 1.1", L.zeilen(b, HEUTE)[1]["Hinweis"])
        self.assertIsNone(K.ausfuehren(b, {"tool": "trennen", "beleg": 2}))
        a = U.auswerten(b, HEUTE)
        self.assertEqual((a["vielleicht_gleich"], [U.kontakt_hinweis(p) for p in a["posten"]]), ([], ["", ""]))
        self.assertIsNone(K.ausfuehren(b, {"tool": "zuordnen", "beleg": 2, "zu_beleg": 1}))
        self.assertEqual(U.auswerten(b, HEUTE)["offen"], 90000)
        zwei = U.auswerten(belege(r, {**r, "aktenzeichen": "R-2222", "datum": "01.11.2026"}), HEUTE)       # zwei Monatsrechnungen
        self.assertEqual([U.kontakt_hinweis(p) for p in zwei["posten"]], ["", ""])

    def test_zugeordnete_seiten_sind_nicht_unklar(self):
        plan = {"art": "ratenplan", "absender": "Beispiel GmbH", "offen": "900", "aktenzeichen": "P-1111", "datum": "01.12.2026"}
        ohne = {**plan, "offen": "", "aktenzeichen": ""}
        b = belege(plan, {**ohne, "aktenzeichen": "P-2222"}, ohne)
        a = U.auswerten(b, HEUTE)
        self.assertEqual((len(a["posten"]), a["offen"], a["unklar"]), (2, 90000, [(2, ["offen"])]))
        self.assertIsNone(K.ausfuehren(b, {"tool": "zuordnen", "beleg": 2, "zu_beleg": 1}))
        a = U.auswerten(b, HEUTE)
        self.assertEqual((len(a["posten"]), a["offen"], a["unklar"]), (1, 90000, []))
        mahnung = U.auswerten(belege(plan, {**ohne, "art": "mahnung"}), HEUTE)      # unlesbarer Betrag: das muss auffallen
        self.assertEqual(mahnung["unklar"], [(2, ["offen"])])

    def test_kennung_bleibt_fuer_immer(self):
        r = {**MAHNUNG, "art": "rechnung", "aktenzeichen": ""}
        b = belege(r, PLAN, {**r, "offen": "80", "datum": "05.12.2026"})

        def ids():
            return [(p["kennung"], p["offen"]) for p in U.auswerten(b, HEUTE)["posten"]]
        self.assertEqual(ids(), [("1.1", 42078), ("1.2", 8000), ("2.1", 160000)])
        U.kennungen_festhalten(b)
        b.append({**U.beleg({**r, "offen": "7", "datum": "01.01.2026"}, eingang="2026-12-20"), "nr": 4})     # älter als alle
        self.assertEqual(ids(), [("1.1", 42078), ("1.2", 8000), ("1.3", 700), ("2.1", 160000)])
        U.kennungen_festhalten(b)
        self.assertIsNone(K.ausfuehren(b, {"tool": "weglegen", "beleg": 4}))
        self.assertIsNone(K.ausfuehren(b, {"tool": "zuordnen", "beleg": 3, "zu_beleg": 1}))
        self.assertEqual([k for k, _o in ids()], ["1.1", "2.1"])
        self.assertIsNone(K.ausfuehren(b, {"tool": "trennen", "beleg": 3}))
        p = U.auswerten(b, HEUTE)["posten"][1]
        self.assertEqual((p["kennung"], p["offen"], U.kontakt_hinweis(p)), ("1.2", 8000, ""))
        b.append({**U.beleg({**r, "offen": "9", "datum": "19.12.2026"}, eingang="2026-12-20"), "nr": 5})
        self.assertEqual(ids()[2], ("1.4", 900))                              # die 1.3 wird nicht neu vergeben

    def test_verschiedenes_bleibt_getrennt(self):
        r = {**MAHNUNG, "art": "rechnung"}
        self.assertEqual(len(U.auswerten(belege(r, {**r, "aktenzeichen": "R-2026-2222"}))["posten"]), 2)
        self.assertEqual(len(U.auswerten(belege(r, {**PLAN, "gesamt": "", "gezahlt": "", "offen": "420,78"}))["posten"]), 2)
        for x, y, soll in (("MWB", self.LANG, True), ("MWB " + self.LANG, self.LANG, True), ("ABC", self.LANG, False),
                           ("MWB mbH – " + self.LANG + ", Team Forderung", self.LANG + " (MWB)", True),
                           (self.LANG + " (MWB), Vermietung", self.LANG, True), ("MUSTER BANK", "MUSTER STROM", False),
                           ("Beispiel GmbH", "Beispiel AG", True), ("Muster Bank", "Muster Strom", False)):
            self.assertEqual(U._verwandt(x, y), soll, (x, y))


class Werte(unittest.TestCase):
    def test_betraege(self):
        for roh, soll in (("1.836,45 €", 183645), ("1600.00", 160000), ("1.600", 160000), ("50", 5000), ("5,5", 550),
                          ("-50,00 EUR", 5000), ("1,234.50", 123450), ("12,--", 1200), (12.3, 1230)):
            self.assertEqual(U.cent(roh), soll, roh)
        for roh in ("", None, "unleserlich", "12 oder 13", "1.2.3", True):
            self.assertIsNone(U.cent(roh), roh)
        self.assertEqual((U.euro(160000), U.euro(37078)), ("1.600 €", "370,78 €"))


class Rechnen(unittest.TestCase):
    def test_brief_plan_und_ueberweisung(self):
        a = U.auswerten(belege(MAHNUNG, PLAN, ZAHLUNG), HEUTE)
        self.assertEqual([(p["name"], p["offen"], p["geschafft"]) for p in a["posten"]],
                         [("Beispiel GmbH", 37078, 5000), ("Muster Inkasso AG", 160000, 23645)])
        self.assertEqual((a["offen"], a["geschafft"]), (197078, 28645))
        self.assertEqual((a["posten"][1]["rate"], a["posten"][1]["termin"]), (8000, "2027-02-01"))

    def test_brief_mit_betrag_zaehlt(self):
        b = belege({"art": "brief", "absender": "Stadtwerke", "aktenzeichen": "2200 5519", "offen": "289,13",
                    "datum": "10.12.2026", "antwort_bis": "30.12.2026"})
        p = U.auswerten(b, HEUTE)["posten"][0]
        self.assertEqual((p["offen"], p["antwort_bis"]), (28913, "2026-12-30"))

    def test_verwechselter_rest_faellt_auf(self):
        b = belege({**PLAN, "offen": "236,45"})
        self.assertEqual(b[0]["unklar"], ["offen"])
        a = U.auswerten(b, HEUTE)
        self.assertIsNone(a["posten"][0]["offen"])
        self.assertIsNone(U.berichtigen(b[0], "offen", "1600"))
        self.assertEqual(U.auswerten(b, HEUTE)["offen"], 160000)

    def test_neuer_brief_gilt_und_zahlung_unterwegs(self):
        spaeter = {**MAHNUNG, "datum": "18.12.2026", "offen": "425,78"}
        a = U.auswerten(belege(MAHNUNG, ZAHLUNG, spaeter), HEUTE)
        self.assertEqual((len(a["posten"]), a["offen"], a["posten"][0]["gekreuzt"]), (1, 37578, True))
        a = U.auswerten(belege(MAHNUNG, ZAHLUNG, {**spaeter, "offen": "375,78"}), HEUTE)
        self.assertEqual((a["offen"], a["posten"][0]["gekreuzt"]), (37578, False))

    def test_doppelt_und_unbekannt(self):
        a = U.auswerten(belege(MAHNUNG, ZAHLUNG, ZAHLUNG,
                               {**ZAHLUNG, "absender": "Unbekannt KG", "betreff": "Miete", "betrag": "7"}), HEUTE)
        self.assertEqual((a["offen"], a["doppelt"], a["ohne_posten"]), (37078, [3], [4]))

    def test_inkasso_mit_bezug_ist_dieselbe_forderung(self):
        a = U.auswerten(belege(MAHNUNG, {**PLAN, "bezug": "R-2026-1184"}), HEUTE)
        self.assertEqual([(p["name"], p["offen"]) for p in a["posten"]], [("Muster Inkasso AG", 160000)])

    def test_zwei_forderungen_eines_glaeubigers(self):
        b = belege(MAHNUNG, {**MAHNUNG, "aktenzeichen": "R-2026-2000", "offen": "10"},
                   {**ZAHLUNG, "betreff": "Danke"})
        a = U.auswerten(b, HEUTE)
        self.assertEqual((len(a["posten"]), a["ohne_posten"]), (2, [3]))       # nicht eindeutig: nicht raten
        self.assertIsNone(K.ausfuehren(b, {"tool": "zuordnen", "beleg": 3, "zu_beleg": 1}))
        self.assertEqual(U.auswerten(b, HEUTE)["posten"][0]["offen"], 37078)

    def test_eigene_nummer_geht_vor_kundennummer(self):
        r = {"art": "rechnung", "absender": "Beispiel GmbH", "bezug": "K-5555"}
        zwei = [{**r, "aktenzeichen": "R-1001", "offen": "100", "datum": "01.12.2026"},
                {**r, "aktenzeichen": "R-1002", "offen": "250", "datum": "05.12.2026"}]
        m = {**r, "art": "mahnung", "datum": "15.12.2026", "offen": "255"}
        for mahnung, soll, prüfen in (({**m, "aktenzeichen": "R-1002"}, 35500, 0), ({**m, "bezug": "K-5555, R-1002"}, 35500, 0),
                                      ({**m, "aktenzeichen": "M-7777"}, 60500, 1), ({**m, "aktenzeichen": "M-7777", "offen": "250"}, 35000, 0)):
            a = U.auswerten(belege(*zwei, mahnung), HEUTE)
            self.assertEqual((a["offen"], sum("mehreren Forderungen" in U.kontakt_hinweis(p) for p in a["posten"])), (soll, prüfen), mahnung)
        # schon vergebene Kennungen bleiben, auch wenn die Mahnung vorher bei der anderen Rechnung stand
        b = belege(*zwei, {**m, "aktenzeichen": "R-1002"})
        for x, k in zip(b, ("1.1", "1.2", "1.1")):
            x["kennung"] = k
        a = U.auswerten(b, HEUTE, {"1.1": {"notiz": "eins"}, "1.2": {"notiz": "zwei"}})
        self.assertEqual([(p["kennung"], p["offen"], p["notiz"]) for p in a["posten"]], [("1.1", 10000, "eins"), ("1.2", 25500, "zwei")])

    def test_guthaben(self):
        for roh, soll in (("-50,00", -5000), ("50,00-", -5000), ("Guthaben 12,50 €", -1250), ("12,--", 1200), ("50", 5000)):
            self.assertEqual(U.cent(roh, True), soll, roh)
        b = belege(MAHNUNG, {"art": "rechnung", "absender": "Stadtwerke", "offen": "-50,00", "datum": "05.12.2026"})
        a = U.auswerten(b, HEUTE)
        self.assertEqual((a["offen"], a["posten"][1]["offen"], a["posten"][1]["rate"], a["posten"][1]["termin"]), (37078, -5000, None, None))
        self.assertIn("50 € zurück", U.kontakt_hinweis(a["posten"][1]))
        self.assertIn("Guthaben 50 €", U.uebersicht_text(b, HEUTE))

    def test_ueberweisung_nur_bei_ganzer_nummer(self):
        r = {"art": "rechnung", "absender": "Beispiel GmbH", "datum": "01.12.2026"}
        b = belege({**r, "aktenzeichen": "R-1001", "offen": "100"}, {**r, "aktenzeichen": "R-10012", "offen": "80"},
                   {**ZAHLUNG, "betreff": "Rechnung R 10012", "betrag": "30"})
        self.assertEqual([p["offen"] for p in U.auswerten(b, HEUTE)["posten"]], [10000, 5000])
        b = belege({**r, "absender": "Stadtwerke Musterort", "offen": "100"}, {**ZAHLUNG, "absender": "Stadt", "betreff": "Danke"},
                   {**ZAHLUNG, "absender": "Stadtwerke", "betreff": "Strom"})
        a = U.auswerten(b, HEUTE)
        self.assertEqual((a["ohne_posten"], a["offen"]), ([2], 5000))

    def test_zuordnung_ueber_mehrere_belege(self):
        m = {"art": "mahnung", "absender": "Beispiel GmbH"}
        b = belege({**m, "aktenzeichen": "P-1111", "offen": "10", "datum": "01.12.2026"},
                   {**m, "aktenzeichen": "P-2222", "offen": "20", "datum": "10.12.2026"},
                   {**m, "aktenzeichen": "P-3333", "offen": "30", "datum": "05.12.2026"})
        self.assertEqual(len(U.auswerten(b, HEUTE)["posten"]), 3)
        b[1]["gehoert_zu"], b[2]["gehoert_zu"] = 1, 2
        self.assertEqual([p["offen"] for p in U.auswerten(b, HEUTE)["posten"]], [2000])
        b[0]["gehoert_zu"] = 3                                                 # Kreis
        self.assertEqual(len(U.auswerten(b, HEUTE)["posten"]), 1)
        b[0].pop("gehoert_zu")
        b[1]["weg"] = True                                                     # das Zwischenglied fehlt
        self.assertEqual([p["offen"] for p in U.auswerten(b, HEUTE)["posten"]], [3000])

    def test_naechste_rate(self):
        self.assertEqual(U._naechste_rate("2026-01-31", dt.date(2026, 2, 5)), "2026-02-28")
        self.assertEqual(U._naechste_rate("2026-01-05", dt.date(2026, 12, 20)), "2027-01-05")


IBAN, IBAN2 = "DE89 3704 0044 0532 0130 00", "DE02120300000000202051"          # öffentliche Beispielnummern
KONTO = {**MAHNUNG, "anschrift": "Musterweg 1, 12345 Musterstadt", "telefon": "0123 456", "iban": IBAN,
         "bank": "Musterbank", "kontoinhaber": "Beispiel GmbH", "zweck": "R-2026-1184"}


class Kontakt(unittest.TestCase):
    def test_iban_pruefziffer(self):
        self.assertTrue(U.iban_gueltig(IBAN) and U.iban_gueltig("iban: " + IBAN2.lower()))
        for falsch in (IBAN[:-1] + "1", IBAN[:-2], "DE", "", None, "XX00 1234"):
            self.assertFalse(U.iban_gueltig(falsch), falsch)
        b = belege({**KONTO, "iban": IBAN[:-1] + "1"})
        self.assertEqual(b[0]["unklar"], ["iban"])
        a = U.auswerten(b, HEUTE)
        self.assertEqual((a["offen"], a["posten"][0]["kontakt"]["iban"]), (42078, ""))     # Betrag zählt, Konto nicht
        self.assertIn("nicht sicher lesen", U.kontakt_hinweis(a["posten"][0]))
        self.assertTrue(U.berichtigen(b[0], "iban", "DE1"))
        self.assertIsNone(U.berichtigen(b[0], "iban", IBAN))
        self.assertEqual(b[0]["unklar"], [])

    def test_konto_nur_vom_glaeubiger(self):
        a = U.auswerten(belege(KONTO, {**ZAHLUNG, "iban": IBAN2}), HEUTE)["posten"][0]
        self.assertEqual((a["kontakt"]["iban"], a["konto_neu"]), (U.iban_kern(IBAN), False))
        a = U.auswerten(belege(KONTO, {**PLAN, "bezug": "R-2026-1184"}), HEUTE)["posten"][0]
        self.assertEqual((a["name"], a["kontakt"]["iban"], a["kontakt"]["anschrift"]), ("Muster Inkasso AG", "", ""))

    def test_neues_konto_faellt_auf(self):
        b = belege(KONTO, {**KONTO, "datum": "18.12.2026", "iban": IBAN2})
        p = U.auswerten(b, HEUTE)["posten"][0]
        self.assertEqual((p["kontakt"]["iban"], p["konto_neu"]), (IBAN2, True))
        self.assertIn("anderes Konto", U.uebersicht_text(b, HEUTE))


class Listen(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name) / "Listen"

    def _db(self):
        db = D.Datenbank.oeffnen(self.d / L.NEMIDB)
        try:
            return db.als_zeilen()
        finally:
            db.schliessen()

    def test_excel_und_datenbank(self):
        b = belege({**KONTO, "zweck": "=1+1", "telefon": "0123456"}, PLAN, ZAHLUNG)
        _marken, hinweise = L.schreiben(self.d, b, {}, HEUTE)
        self.assertEqual((hinweise, sorted(p.name for p in self.d.iterdir())), ([], sorted([L.XLSX, L.NEMIDB])))
        m = ablage.tabelle_laden(self.d / L.XLSX)
        m.berechnen()
        self.assertEqual([x.name for x in m.blaetter], ["Übersicht", "Adresse und Bank", "Belege", "ID 1", "ID 2"])
        u, k = m.blaetter[:2]
        self.assertEqual((m.anzeige(u, 1, 4), m.anzeige(u, 3, 3), m.anzeige(u, 3, 4)), ("370,78 €", "286,45 €", "1.970,78 €"))
        self.assertEqual((m.anzeige(u, 2, 0), m.anzeige(u, 2, 6)), ("2.1", "01.02.2027"))
        eins = m.blatt("ID 1")
        self.assertEqual([m.anzeige(eins, z, 0) for z in range(7)], ["ID", "1.1", "", "", "Nr.", "1", "3"])
        zeile = [m.wert(k, 1, s) for s in range(11)]
        self.assertEqual((zeile[3], zeile[4], zeile[7], zeile[10]),
                         ("Musterweg 1, 12345 Musterstadt", "0123456", IBAN, "=1+1"))
        self.assertEqual(k.breiten[3], 300)
        kopf, erste, *_ = self._db()
        d = dict(zip(kopf, erste))
        self.assertEqual((d["IBAN"], d["Noch offen"], d["Verwendungszweck"]), (IBAN, "370,78", "=1+1"))

    def _tab(self, aendern):
        """Die Excel-Liste öffnen, ändern und speichern: aendern(Mappe, Blatt suchen, Zelle finden)."""
        m = ablage.tabelle_laden(self.d / L.XLSX)

        def setze(blatt, kennung, spalte, text):
            b = m.blatt(blatt)
            s = next(s for (z, s) in b.zellen if z == 0 and m.anzeige(b, 0, s) == spalte)
            z = next(z for (z, s0) in b.zellen if s0 == 0 and m.anzeige(b, z, 0) == kennung)
            m.setzen(b, z, s, "'" + text if text else "")
        aendern(setze)
        ablage.tabelle_speichern(self.d / L.XLSX, m)

    def _stand(self):
        """{ID: {Spalte: Text}} aus Excel und Datenbank; beide müssen gleich sein."""
        x = {k: {w.split("|")[1]: v for w, v in f.items() if w.startswith("Adresse") or w == "Übersicht|Notiz"}
             for k, f in L._xlsx_lesen(self.d / L.XLSX)["zeilen"].items()}
        kopf, *rest = self._db()
        d = {z[kopf.index("ID")]: {n: L._glatt(v) for n, v in zip(kopf, z) if n in L.FREI} for z in rest if z[kopf.index("ID")]}
        self.assertEqual(x, d)
        return d

    def test_abgleich_in_beide_richtungen(self):
        b, an = belege(KONTO, PLAN), {}
        m, _ = L.schreiben(self.d, b, {}, HEUTE, an)
        self.assertEqual(L.schreiben(self.d, b, m, HEUTE, an), (m, []))       # nichts zu tun
        self._tab(lambda setze: (setze("Übersicht", "1.1", "Notiz", "angerufen"), setze("ID 2", "2.1", "Telefon", "0999 1")))
        db = D.Datenbank.oeffnen(self.d / L.NEMIDB)                           # ein Reiter zeigt sie gerade
        self.addCleanup(db.schliessen)
        db.feld_dazu("Ordner", "text")
        db.eintrag_setzen(1, {"Bank": "Neue Bank", "Ordner": "blau"})
        db.eintrag_dazu({"Gläubiger": "eigener Eintrag"})
        m, h = L.schreiben(self.d, b, m, HEUTE + dt.timedelta(1), an)
        self.assertEqual(h, ["🔄 2 Änderungen aus der Excel-Liste übernommen", "🔄 1 Änderung aus der Datenbank übernommen"])
        s = self._stand()
        self.assertEqual((s["1.1"]["Notiz"], s["1.1"]["Bank"], s["2.1"]["Telefon"]), ("angerufen", "Neue Bank", "0999 1"))
        kopf, eins, zwei, drei = self._db()
        self.assertEqual((eins[kopf.index("Ordner")], eins[kopf.index("Bearbeitet am")], drei[kopf.index("Gläubiger")]),
                         ("blau", "21.12.2026", "eigener Eintrag"))
        self.assertIn("angerufen", U.uebersicht_text(b, HEUTE, an))
        self.assertEqual(len(list(self.d.iterdir())), 2)
        self.assertEqual(L.schreiben(self.d, b, m, HEUTE + dt.timedelta(2), an), (m, []))      # „Bearbeitet am“ bleibt stehen

    def test_beide_geaendert_verliert_nichts(self):
        b, an = belege(KONTO), {}
        m, _ = L.schreiben(self.d, b, {}, HEUTE, an)
        self._tab(lambda setze: (setze("Übersicht", "1.1", "Notiz", "aus Excel"), setze("Adresse und Bank", "1.1", "Telefon", "111"),
                                 setze("Adresse und Bank", "1.1", "IBAN", IBAN[:-1] + "1")))
        db = D.Datenbank.oeffnen(self.d / L.NEMIDB)
        db.eintrag_setzen(1, {"Notiz": "aus der Datenbank", "Telefon": "222"})
        db.schliessen()
        m, h = L.schreiben(self.d, b, m, HEUTE, an)
        s = self._stand()["1.1"]
        self.assertEqual((s["Telefon"], s["IBAN"]), ("222", IBAN))
        self.assertTrue(all(x in s["Notiz"] for x in ("aus Excel", "aus der Datenbank", "Telefon vorher: 111")), s["Notiz"])
        self.assertTrue(any("Prüfziffer" in x for x in h))

    def test_alte_fassung_gespeichert_holt_nichts_zurueck(self):
        b, an = belege(KONTO), {}
        m, _ = L.schreiben(self.d, b, {}, HEUTE, an)
        alt = (self.d / L.XLSX).read_bytes()                                  # so steht sie noch in einem offenen Fenster
        db = D.Datenbank.oeffnen(self.d / L.NEMIDB)
        db.eintrag_setzen(1, {"Notiz": "wichtig"})
        db.schliessen()
        m, _ = L.schreiben(self.d, b, m, HEUTE, an)
        (self.d / L.XLSX).write_bytes(alt)
        self._tab(lambda setze: setze("Adresse und Bank", "1.1", "Bank", "Andere Bank"))
        m, _ = L.schreiben(self.d, b, m, HEUTE, an)
        s = self._stand()["1.1"]
        self.assertEqual((s["Notiz"], s["Bank"]), ("wichtig", "Andere Bank"))

    def test_neuerer_brief_schlaegt_eigene_angabe(self):
        b, an = belege(KONTO), {}
        m, _ = L.schreiben(self.d, b, {}, HEUTE, an)
        self._tab(lambda setze: setze("Übersicht", "1.1", "Notiz", "bleibt") or setze("ID 1", "1.1", "Telefon", "777"))
        m, _ = L.schreiben(self.d, b, m, HEUTE, an)
        self.assertEqual(self._stand()["1.1"]["Telefon"], "777")
        b.append({**belege({**KONTO, "datum": "18.12.2026", "telefon": "888"})[0], "nr": 2})
        m, _ = L.schreiben(self.d, b, m, HEUTE, an)
        self.assertEqual((self._stand()["1.1"]["Telefon"], self._stand()["1.1"]["Notiz"]), ("888", "bleibt"))
        self.assertIn("„777“", U.uebersicht_text(b, HEUTE, an))

    def test_telefon_gilt_fuer_alle_rechnungen_des_glaeubigers(self):
        r = {**KONTO, "art": "rechnung"}
        b, an = belege(r, {**r, "aktenzeichen": "R-2026-2000", "offen": "10"}, {**r, "absender": "Muster AG", "aktenzeichen": "M-9000"}), {}
        m, _ = L.schreiben(self.d, b, {}, HEUTE, an)
        self._tab(lambda setze: setze("ID 1", "1.2", "Telefon", "777") or setze("ID 1", "1.2", "Bank", "B2"))
        L.schreiben(self.d, b, m, HEUTE, an)
        self.assertEqual([(k, z["Telefon"], z["Bank"]) for k, z in sorted(self._stand().items())],
                         [("1.1", "777", "Musterbank"), ("1.2", "777", "B2"), ("2.1", "0123 456", "Musterbank")])

    def test_betrag_von_hand_bleibt_als_eigene_fassung(self):
        b, an = belege(KONTO), {}
        m, _ = L.schreiben(self.d, b, {}, HEUTE, an)
        self._tab(lambda setze: setze("Übersicht", "1.1", "Noch offen", "1") or setze("Übersicht", "1.1", "Notiz", "bar"))
        db = D.Datenbank.oeffnen(self.d / L.NEMIDB)
        db.eintrag_setzen(1, {"Noch offen": "2"})
        db.schliessen()
        m, h = L.schreiben(self.d, b, m, HEUTE, an)
        self.assertEqual((sum("daneben" in x for x in h), len(list(self.d.iterdir()))), (2, 4))
        self.assertEqual(self._stand()["1.1"]["Notiz"], "bar")
        kopf, eins = self._db()
        self.assertEqual(eins[kopf.index("Noch offen")], "420,78")

    def test_liste_ohne_ids_wird_umgestellt(self):
        b = belege(KONTO, PLAN)
        self.d.mkdir()
        m = L.Mappe()
        m.setzen(m.blaetter[0], 0, 0, "Gläubiger")
        ablage.tabelle_speichern(self.d / L.XLSX, m)
        db = D.Datenbank.anlegen(self.d / L.NEMIDB, name="Gläubiger")
        db.feld_dazu("Gläubiger", "text")
        db.eintrag_dazu({"Gläubiger": "Beispiel GmbH"})
        db.schliessen()
        marken = {n: {"stand": "alt", "datei": L._marke(self.d / n)} for n in (L.XLSX, L.NEMIDB)}
        _m, h = L.schreiben(self.d, b, marken, HEUTE, {})
        self.assertEqual((h, len(list(self.d.iterdir())), sorted(self._stand()), len(self._db())), ([], 2, ["1.1", "2.1"], 3))
        self.assertEqual(self._db()[0][:2], ["ID", "Gläubiger"])

    def test_gesperrte_datei_wird_spaeter_nachgeholt(self):
        b, an = belege(KONTO), {}
        m, _ = L.schreiben(self.d, b, {}, HEUTE, an)
        b += [{**belege(PLAN)[0], "nr": 2}]
        echt = Path.replace
        with mock.patch.object(Path, "replace", lambda p, z: (_ for _ in ()).throw(PermissionError()) if z.name == L.XLSX else echt(p, z)):
            m, h = L.schreiben(self.d, b, m, HEUTE, an)
        self.assertTrue(any("gerade offen" in x for x in h))
        self._tab(lambda setze: setze("Übersicht", "1.1", "Notiz", "spät"))
        m, h = L.schreiben(self.d, b, m, HEUTE, an)
        self.assertEqual((self._stand()["1.1"]["Notiz"], len(self._stand()), len(list(self.d.iterdir()))), ("spät", 2, 2))


    def test_fehler_in_einer_datei_laesst_die_andere_und_die_angaben(self):
        b, an = belege(KONTO), {}
        m, _ = L.schreiben(self.d, b, {}, HEUTE, an)
        self._tab(lambda setze: setze("Übersicht", "1.1", "Notiz", "wichtig"))
        with mock.patch.object(L, "_db_auffrischen", side_effect=RuntimeError("x")):
            m, h = L.schreiben(self.d, b, m, HEUTE, an)
        self.assertEqual((an["1.1"]["notiz"], any("ließ sich nicht" in x for x in h)), ("wichtig", True))
        L.schreiben(self.d, b, m, HEUTE, an)
        self.assertEqual(self._stand()["1.1"]["Notiz"], "wichtig")

    def test_beschaedigte_datenbank_wird_einmal_beiseitegelegt(self):
        b, an = belege(KONTO), {}
        m, _ = L.schreiben(self.d, b, {}, HEUTE, an)
        (self.d / L.NEMIDB).write_bytes(b"kaputt")
        for _ in range(2):
            m, _h = L.schreiben(self.d, b, m, HEUTE, an)
        self.assertEqual((sorted(self._stand()), len(list(self.d.iterdir()))), (["1.1"], 3))


class Ki(unittest.TestCase):
    def test_lesen(self):
        self.assertEqual(K.gelesen('Gern:\n```json\n{"art": "mahnung", "offen": "1"}\n```')["art"], "mahnung")
        self.assertIsNone(K.gelesen("Das kann ich nicht lesen."))

    def test_antwort_mit_aktion(self):
        text, akt = K.antwort_teilen('Mach ich.\n```aktion\n{"tool": "berichtigen", "beleg": 1, "feld": "offen", '
                                     '"wert": "60"}\n```\n{"tool": "datei_loeschen"} {offen}')
        self.assertEqual([a["tool"] for a in akt], ["berichtigen"])
        self.assertTrue(text.startswith("Mach ich.") and "aktion" not in text)

    def test_aktionen_geprueft(self):
        b = belege(MAHNUNG)
        for a in ({"tool": "berichtigen", "beleg": 9, "feld": "offen", "wert": "1"}, {"tool": "weglegen"},
                  {"tool": "berichtigen", "beleg": 1, "feld": "nr", "wert": "5"},
                  {"tool": "berichtigen", "beleg": 1, "feld": "offen", "wert": "viel"},
                  {"tool": "zuordnen", "beleg": 1, "zu_beleg": 1}):
            self.assertTrue(K.ausfuehren(b, a), a)
        self.assertEqual(U.auswerten(b, HEUTE)["offen"], 42078)
        self.assertIsNone(K.ausfuehren(b, {"tool": "weglegen", "beleg": "Beleg 1"}))
        self.assertEqual(U.auswerten(b, HEUTE)["posten"], [])


@unittest.skipUnless(os.name == "nt" and tresor.verfuegbar(), "braucht die Windows-Kryptografie")
class FachTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name) / "Unterlagen"
        self.fach = U.Fach(self.d)
        self.fach.anlegen()

    def test_verschluesselt_und_wieder_lesbar(self):
        nr = self.fach.bild_ablegen(b"Foto Beispiel GmbH")
        self.fach.speichern({"belege": belege(MAHNUNG), "gespraech": []})
        roh = b"".join(p.read_bytes() for p in self.d.rglob("*") if p.is_file())
        self.assertNotIn(b"Beispiel", roh)
        neu = U.Fach(self.d)
        neu.oeffnen()
        self.assertEqual((neu.bild(nr), neu.lesen()["belege"][0]["offen"]), (b"Foto Beispiel GmbH", 42078))

    def test_anderes_konto(self):
        self.fach.speichern({"belege": belege(MAHNUNG), "gespraech": []})
        neu = U.Fach(self.d)
        with mock.patch.object(tresor, "_dpapi", side_effect=ValueError):
            self.assertRaises(U.Unlesbar, neu.oeffnen)
        neu.oeffnen()
        self.assertEqual(len(neu.lesen()["belege"]), 1)

    def test_beschaedigt_loescht_nichts(self):
        self.fach.speichern({"belege": belege(MAHNUNG), "gespraech": []})
        self.fach.speichern({"belege": belege(MAHNUNG, PLAN), "gespraech": []})
        p = self.d / U.STAND_DATEI
        p.write_bytes(p.read_bytes()[:-3] + b"xyz")
        self.assertEqual(len(self.fach.lesen()["belege"]), 1)                  # vorige Fassung
        p.with_name(p.name + ".bak").write_bytes(b"kaputt")
        vorher = {q: q.read_bytes() for q in self.d.rglob("*") if q.is_file()}
        self.assertRaises(U.Unlesbar, self.fach.lesen)
        self.assertRaises(U.Unlesbar, U.Fach(self.d).anlegen)
        self.assertEqual(vorher, {q: q.read_bytes() for q in self.d.rglob("*") if q.is_file()})

    def test_gesperrt_ist_nicht_beschaedigt(self):
        self.fach.speichern({"belege": belege(MAHNUNG), "gespraech": []})
        self.fach.speichern({"belege": belege(MAHNUNG, PLAN), "gespraech": []})
        echt, wie_oft = Path.read_bytes, []

        def lesen(p):
            if p.name == U.STAND_DATEI:
                wie_oft.append(1)
                if len(wie_oft) <= sperren:
                    raise PermissionError
            return echt(p)
        with mock.patch.object(Path, "read_bytes", lesen), mock.patch.object(U.time, "sleep"):
            sperren = 99
            self.assertRaises(U.Unlesbar, self.fach.lesen)                     # nicht still die alte Fassung nehmen
            wie_oft.clear()
            sperren = 2
            self.assertEqual(len(self.fach.lesen()["belege"]), 2)

    def test_nur_ein_fenster(self):
        self.assertTrue(self.fach.belegen())
        self.assertFalse(U.Fach(self.d).belegen())
        self.fach.freigeben()
        zweites = U.Fach(self.d)
        self.assertTrue(zweites.belegen())
        zweites.freigeben()


if __name__ == "__main__":
    unittest.main()
