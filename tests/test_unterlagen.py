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
        self.assertEqual([x.name for x in m.blaetter], ["Übersicht", "Adresse und Bank", "Belege"])
        u, k = m.blaetter[:2]
        self.assertEqual((m.anzeige(u, 1, 3), m.anzeige(u, 3, 2), m.anzeige(u, 3, 3)), ("370,78 €", "286,45 €", "1.970,78 €"))
        self.assertEqual(m.anzeige(u, 2, 5), "01.02.2027")
        zeile = [m.wert(k, 1, s) for s in range(10)]
        self.assertEqual((zeile[2], zeile[3], zeile[6], zeile[9]),
                         ("Musterweg 1, 12345 Musterstadt", "0123456", IBAN, "=1+1"))
        self.assertEqual(k.breiten[2], 300)
        kopf, erste, *_ = self._db()
        d = dict(zip(kopf, erste))
        self.assertEqual((d["IBAN"], d["Noch offen"], d["Verwendungszweck"]), (IBAN, "370,78", "=1+1"))

    def test_aktualisieren_und_eigene_fassung(self):
        marken, _ = L.schreiben(self.d, belege(KONTO), {}, HEUTE)
        vorher = (self.d / L.XLSX).stat().st_mtime_ns
        self.assertEqual(L.schreiben(self.d, belege(KONTO), marken, HEUTE), (marken, []))
        self.assertEqual((self.d / L.XLSX).stat().st_mtime_ns, vorher)
        offen = D.Datenbank.oeffnen(self.d / L.NEMIDB)                        # ein Reiter zeigt sie gerade
        marken, h = L.schreiben(self.d, belege(KONTO, PLAN), marken, HEUTE)
        self.assertEqual((h, offen.anzahl()), ([], 2))
        offen.eintrag_setzen(1, {"Hinweis": "von Hand"})
        neu, h = L.schreiben(self.d, belege(KONTO), marken, HEUTE)
        self.assertTrue(any("gerade offen" in x for x in h))
        self.assertEqual(offen.anzahl(), 2)
        offen.schliessen()
        neu, h = L.schreiben(self.d, belege(KONTO), neu, HEUTE)
        self.assertEqual((len(h), len(list(self.d.iterdir()))), (1, 3))
        self.assertEqual(len(self._db()), 2)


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
        self.assertIsNone(K.ausfuehren(b, {"tool": "weglegen", "beleg": 1}))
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

    def test_nur_ein_fenster(self):
        self.assertTrue(self.fach.belegen())
        self.assertFalse(U.Fach(self.d).belegen())
        self.fach.freigeben()
        zweites = U.Fach(self.d)
        self.assertTrue(zweites.belegen())
        zweites.freigeben()


if __name__ == "__main__":
    unittest.main()
