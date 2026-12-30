"""Assistenz in Nemi Office: Aufgaben, Werkzeuge, Schutz fremder Dateien und privater Angaben, Ablauf."""
import asyncio
import json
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

import tresor                                              # noqa: E402
from buero import ablage, assistenz as A, assistenz_lauf as AL, unterlagen as U   # noqa: E402
from buero import markdown_dok                             # noqa: E402

IBAN = "DE89 3704 0044 0532 0130 00"
MAHNUNG = {"art": "mahnung", "absender": "Beispiel GmbH", "empfaenger": "Erika Mustermann, Testgasse 7, 12345 Musterstadt",
           "aktenzeichen": "R-2026-1184", "datum": "03.12.2026", "offen": "420,78", "iban": IBAN}


@unittest.skipUnless(os.name == "nt" and tresor.verfuegbar(), "braucht die Windows-Kryptografie")
class Basis(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.ab = A.Ablage(self.d / "Assistenz")
        self.office = self.d / "Office"
        self.a = self.ab.neu("Nemi")
        self.w = A.Werkstatt(self.ab, self.a, self.office)

    def tun(self, tool, **felder):
        return self.w.ausfuehren({"tool": tool, **felder})

    def laufen(self, antworten, fotos=()):
        self.prompts, self.gesucht, fotos, antworten = [], [], list(fotos), list(antworten)

        async def fragen(p, s, mehr):
            self.prompts.append(p)
            x = antworten.pop(0)
            return x if isinstance(x, tuple) else (x, False)

        async def foto(daten, frage):
            return fotos.pop(0)

        async def malen(p):
            q = self.d / "m.png"
            q.write_bytes(b"\x89PNG")
            return True, "Gemalt", str(q)
        z = AL.Zugang(fragen, foto, malen, lambda t: self.gesucht.append(t) or "Treffer", lambda u, t: "Seite",
                      lambda a, t: None)
        asyncio.run(AL.Lauf(self.ab, self.a, self.office, z, "S").laufen())

    def schritte(self):
        return [s["text"] for g in self.a["gespraech"] if g["von"] == "schritte" for s in g["schritte"]]


class Werkzeuge(Basis):
    def test_tabelle_brief_datenbank(self):
        ok, text, schritt = self.tun("tabelle", datei="Plan", blaetter=[{"name": "A/B", "zeilen": [
            ["Was", "Preis"], ["Brot", "2,50 €"], ["Milch", 1.2], ["Summe", "=SUMME(B2:B3)"]]}])
        self.assertTrue(ok, text)
        m = ablage.tabelle_laden(self.office / "Plan.xlsx")
        m.berechnen()
        self.assertEqual(m.wert(m.blaetter[0], 3, 1), 3.7)
        self.assertEqual(m.anzeige(m.blaetter[0], 1, 1), "2,50 €")
        self.assertTrue(self.tun("zellen", datei="Plan.xlsx", zellen={"b2": "3"})[0])
        self.assertEqual([p.name for p in self.office.glob("*.xlsx")], ["Plan.xlsx"])
        self.assertTrue(self.tun("schreiben", datei="Brief.docx", text="# Titel\n\nHallo **Welt**\n- a\n\n|x|y|\n|-|-|\n|1|2|")[0])
        self.assertIn("Hallo Welt", A.datei_text(self.office / "Brief.docx"))
        self.assertTrue(self.tun("datenbank", datei="Leute", eintraege=[{"Name": "A"}])[0])
        self.assertTrue(self.tun("datenbank", datei="Leute.nemidb", eintraege=[{"Name": "B"}])[0])
        self.assertIn("B", self.tun("lesen", datei="Leute.nemidb")[1])
        self.assertIn("Fehler", self.tun("tabelle", datei="F", blaetter=[{"zeilen": [["=1/0"]]}])[1])

    def test_eurobetrag_mit_punkt(self):
        self.assertTrue(self.tun("tabelle", datei="P", blaetter=[{"zeilen": [["Was", "Preis"], ["a", "12.50 €"], ["b", "1.200 €"],
                                                                            ["c", "-1.234,50 EUR"]]}])[0])
        m = ablage.tabelle_laden(self.office / "P.xlsx")
        m.berechnen()
        self.assertEqual([m.wert(m.blaetter[0], z, 1) for z in (1, 2, 3)], [12.5, 1200, -1234.5])

    def test_gleicher_termin_zu_anderer_zeit(self):
        t = {"titel": "Tabletten", "datum": "01.02.2027"}
        self.assertTrue(self.tun("termin", **t, von="08:00")[2])
        self.assertIn("schon", self.tun("termin", **t, von="8:00")[1])
        self.assertIn("Eingetragen", self.tun("termin", **t, von="20:00")[1])

    def test_fremde_und_geaenderte_dateien_bleiben(self):
        self.office.mkdir()
        fremd = self.office / "Notiz.txt"
        fremd.write_text("meins", encoding="utf-8")
        self.assertTrue(self.tun("schreiben", datei="Notiz.txt", text="neu")[0])
        self.assertEqual((fremd.read_text(encoding="utf-8"), (self.office / "Notiz 2.txt").is_file()), ("meins", True))
        self.tun("schreiben", datei="Eigen.txt", text="1")
        self.tun("schreiben", datei="Eigen.txt", text="2")
        eigen = self.office / "Eigen.txt"
        self.assertEqual(eigen.read_text(encoding="utf-8"), "2")
        eigen.write_text("vom Nutzer", encoding="utf-8")
        self.tun("schreiben", datei="Eigen.txt", text="3")
        self.assertEqual(eigen.read_text(encoding="utf-8"), "vom Nutzer")
        for name in ("../x.txt", "C:\\x.txt", "a/b.txt", ".env", "x:y.txt"):
            self.assertFalse(self.tun("schreiben", datei=name, text="x")[0], name)
            self.assertFalse(self.tun("lesen", datei=name)[0], name)

    def test_planer(self):
        t = {"titel": "Rate", "datum": "01.02.2027", "wiederholung": "monatlich", "erinnern": 60}
        self.assertIn("Rate", self.tun("termin", **t)[2])
        self.assertIn("schon", self.tun("termin", **t)[1])
        self.assertTrue(self.tun("aufgabe", titel="Anrufen", faellig="05.01.2027")[0])
        self.assertFalse(self.tun("termin", titel="X", datum="irgendwann")[0])
        text = self.tun("planer", von="01.01.2027", bis="01.04.2027")[1]
        self.assertEqual((text.count("Rate"), "Anrufen" in text), (3, True))

    def test_markdown(self):
        d = markdown_dok.dokument("## A\n1. x\n- [x] y\n---\n*k* 3*4*5")
        self.assertEqual([type(b).__name__ for b in d.bloecke], ["Absatz", "Absatz", "Absatz", "Linie", "Absatz"])
        self.assertEqual((d.bloecke[0].stufe, d.bloecke[1].liste, d.bloecke[2].aufgabe), (2, "zahl", "erledigt"))
        self.assertEqual(d.bloecke[4].text, "k 3*4*5")

    def test_markdown_datum_ist_keine_liste(self):
        def art(md):
            return [(b.liste or "", b.text) for b in markdown_dok.dokument(md).bloecke]
        self.assertEqual(art("28. Dezember 2026\n3. Mahnung"), [("", "28. Dezember 2026"), ("", "3. Mahnung")])
        self.assertEqual(art("1. a\n\n2. b\n   - c\n3. d\n\nText"),
                         [("zahl", "a"), ("zahl", "b"), ("punkt", "c"), ("zahl", "d"), ("", ""), ("", "Text")])
        self.assertEqual(art("1. Januar 2027"), [("", "1. Januar 2027")])
        self.assertEqual(art("1. x\n28. Dezember"), [("zahl", "x"), ("", "28. Dezember")])
        self.assertEqual(art("1. x\n1. y"), [("zahl", "x"), ("zahl", "y")])


class Ordner(Basis):
    def setUp(self):
        super().setUp()
        self.o = self.d / "Meine Post"
        (self.o / "alt").mkdir(parents=True)
        (self.o / "alt" / "a.txt").write_text("Hallo", encoding="utf-8")
        (self.o / "foto.png").write_bytes(b"x")
        (self.o / ".env").write_text("KEY=1", encoding="utf-8")
        (self.d / "Meine Post geheim.txt").write_text("nein", encoding="utf-8")
        self.name = A.ordner_dazu(self.a, self.o)

    def test_schauen_und_lesen_ohne_pfad(self):
        self.assertEqual((self.name, A.ordner_dazu(self.a, self.o)), ("Meine Post", "Meine Post"))
        self.assertNotIn(str(self.d), json.dumps(A.fuers_fenster(self.a)) + AL.prompt(self.a))
        ok, text, schritt = self.tun("ordner", name="Meine Post")
        self.assertTrue(ok, text)
        self.assertIn("- alt/a.txt", text)
        self.assertIn("foto.png (Foto)", text)
        self.assertNotIn(".env", text)
        self.assertNotIn(str(self.d), text + schritt)
        self.assertIn("Hallo", self.tun("lesen", datei="Meine Post/alt/a.txt")[1])
        self.assertIn("holen", self.tun("lesen", datei="Meine Post/foto.png")[1])

    def test_nichts_ausserhalb(self):
        for z in ("Meine Post/../Meine Post geheim.txt", "Meine Post/C:/x.txt", "Meine Post/.env", "Andere/a.txt",
                  "Meine Post/a.txt:strom"):
            self.assertFalse(self.tun("lesen", datei=z)[0], z)
            self.assertFalse(self.tun("holen", dateien=[z])[0], z)
        with mock.patch.object(A, "gesperrt", lambda p: True):
            self.assertFalse(self.tun("lesen", datei="Meine Post/alt/a.txt")[0])
            self.assertRaises(A.Abgelehnt, A.ordner_dazu, self.a, self.d)

    def test_holen_und_foto_wird_gelesen(self):
        with mock.patch.object(A, "foto_jpeg", lambda *_a: b"j"):
            self.laufen(['{"tool": "holen", "dateien": ["Meine Post/foto.png", "Meine Post/alt/a.txt", "Meine Post/weg.png"]}',
                         "Fertig."], [json.dumps(MAHNUNG)])
        self.assertEqual([x["name"] for x in self.a["anhaenge"]], ["foto.png", "a.txt"])
        self.assertIn("420,78 €", self.prompts[1])

    def test_frueher(self):
        alt = self.ab.neu("Nemi")
        alt.update(titel="Kuchen", gespraech=[{"von": "ki", "text": "Mit Zimt", "dateien": []}])
        self.ab.speichern(alt)
        self.assertIn("Kuchen", self.tun("frueher")[1])
        self.assertIn("Zimt", self.tun("frueher", aufgabe=alt["id"])[1])
        self.assertFalse(self.tun("frueher", aufgabe="../x")[0])


class Export(Basis):
    def test_markdown_und_verdeckt(self):
        from buero import assistenz_export as AE
        A.anhang_daten(self.ab, self.a, "Brief.jpg", b"foto", "bild")
        self.a["gespraech"].append({"von": "du", "text": f"Erika Mustermann, {IBAN}, a@example.com <b>", "zeit": "2026-12-28T10:00:00"})
        self.laufen(['{"tool": "lesen", "datei": "fehlt.txt"}', "Offen sind 420,78 € bis 17.12.2026."], [json.dumps(MAHNUNG)])
        md = AE.als_markdown(self.a, "1.0")
        for t in ("GING NICHT", "fehlt.txt", "28.12.2026 10:00", "420,78"):
            self.assertIn(t, md)
        zu = AE.verdecken(md, self.ab.akte()["belege"])
        for t in ("420,78", "Erika", "Testgasse", "DE89", "example.com", "R-2026-1184"):
            self.assertNotIn(t, zu)
        self.assertIn("17.12.2026", zu)
        akte = {"belege": [], "angaben": {"1.1": {"notiz": "Geheime Notiz", "kontakt": {"telefon": {"wert": "0999 1", "brief": ""}}}}}
        self.assertEqual(AE.verdecken("Geheime Notiz 0999 1", U.privates(akte)), f"{AE.VERDECKT} {AE.VERDECKT}")
        self.assertIn("&lt;b&gt;", AE.als_html(self.a))


class Ablauf(Basis):
    def test_zweite_rechnung_notiz_und_trennen(self):
        r = {"art": "rechnung", "absender": "Beispiel GmbH", "offen": "50", "datum": "01.12.2026"}
        for n, w in (("a.jpg", b"foto1"), ("b.jpg", b"foto2")):
            A.anhang_daten(self.ab, self.a, n, w, "bild")
        self.laufen(['{"tool": "notiz", "id": "1.2", "text": "angerufen"}\n{"tool": "notiz", "id": "9.9", "text": "x"}\n'
                     '{"tool": "trennen", "beleg": 2}', "Fertig."],
                    [json.dumps(r), json.dumps({**r, "offen": "80", "datum": "05.12.2026"})])
        self.assertEqual([v["ok"] for v in self.a["verlauf"]], [True, False, True])
        akte = self.ab.akte()
        a = U.auswerten(akte["belege"], angaben=akte["angaben"])
        self.assertEqual([(p["kennung"], p["offen"], p["notiz"], p["pruefen"]) for p in a["posten"]],
                         [("1.1", 5000, "", []), ("1.2", 8000, "angerufen", [])])

    def test_rechnungen_legt_nur_der_nutzer_zusammen(self):
        r = {"art": "rechnung", "absender": "Beispiel GmbH", "offen": "50", "datum": "01.12.2026"}
        for n, w in (("a.jpg", b"foto1"), ("b.jpg", b"foto2")):
            A.anhang_daten(self.ab, self.a, n, w, "bild")
        self.a["gespraech"].append({"von": "du", "text": "Trag die bitte ein."})
        zu = {"tool": "zuordnen", "beleg": 2, "zu_beleg": 1}
        self.laufen([json.dumps(zu), json.dumps({**zu, "nutzer_sagt": "gehören zusammen"}), "Gehören sie zusammen?"],
                    [json.dumps(r), json.dumps({**r, "offen": "80", "datum": "05.12.2026"})])
        self.assertEqual([v["ok"] for v in self.a["verlauf"]], [False, False])
        self.assertEqual(U.auswerten(self.ab.akte()["belege"])["offen"], 13000)
        self.a["gespraech"].append({"von": "du", "text": "Ja, die gehören zusammen!"})
        self.laufen([json.dumps({**zu, "nutzer_sagt": "die gehören zusammen"}), "Gut."])
        self.assertEqual(U.auswerten(self.ab.akte()["belege"])["offen"], 8000)

    def test_nur_der_neueste_stand_steht_im_auftrag(self):
        A.anhang_daten(self.ab, self.a, "a.jpg", b"foto", "bild")
        self.laufen(['{"tool": "akte"}\n{"tool": "berichtigen", "beleg": 1, "feld": "telefon", "wert": "0111 11"}',
                     '{"tool": "berichtigen", "beleg": 1, "feld": "telefon", "wert": "0222 22"}', "Gut."], [json.dumps(MAHNUNG)])
        letzter = self.prompts[-1]
        self.assertEqual(letzter.count("telefon 0222 22"), 1)
        self.assertNotIn("telefon 0111 11", letzter)
        self.assertGreater(letzter.index("<stand>"), letzter.index("</schritte>"))

    def test_blockkopf_ohne_striche_und_titel(self):
        self.assertEqual(A.aktionen_teilen('Mach ich.aktion\n{"tool": "titel", "titel": "Liste"}\naktion\n{"tool": "dateien"}'),
                         ("Mach ich.", [{"tool": "titel", "titel": "Liste", "text": "Liste"}, {"tool": "dateien"}]))

    def test_leere_antwort_ist_kein_ende(self):
        self.laufen(["", '<aktion>\n{"tool": "dateien"}\n</aktion>', "Das ist alles."])
        self.assertEqual([g["text"] for g in self.a["gespraech"] if g["von"] == "ki"], ["Das ist alles."])
        self.assertIn("war leer", self.prompts[1])

    def test_eingebaute_aufrufe_der_cloud_gehen_nicht_verloren(self):
        from types import SimpleNamespace as N

        import cloud
        ruf = N(function=N(name="notiz", arguments='{"id": "1.1", "text": "x"}'))
        text = "Mach ich." + cloud._native_aufrufe(N(tool_calls=[ruf]))
        self.assertEqual(A.aktionen_teilen(text), ("Mach ich.", [{"tool": "notiz", "id": "1.1", "text": "x"}]))
        self.assertEqual(cloud._native_aufrufe(N(tool_calls=None)), "")

    def test_aufrufmarken_nie_im_gespraech(self):
        self.laufen(['Ich schaue nach.<tool_call>{"tool": "dateien"}</tool_call>', "<tool_call>kaputt", "Fertig."])
        self.assertEqual([g["text"] for g in self.a["gespraech"] if g["von"] == "ki"], ["Ich schaue nach.", "Fertig."])
        self.assertEqual(len(self.prompts), 3)

    def test_brief_wird_eingeordnet(self):
        A.anhang_daten(self.ab, self.a, "Brief.jpg", b"foto", "bild")
        self.a["gespraech"].append({"von": "du", "text": "bitte ordentlich", "anhaenge": ["Brief.jpg"]})
        self.laufen(['{"tool": "titel", "text": "Briefe"}\n{"tool": "suchen", "text": "Beispiel GmbH Öffnungszeiten"}',
                     '{"tool": "suchen", "text": "Erika Mustermann Mahnung"}',
                     '{"tool": "seite", "url": "https://boese.example/?x=1"}', "Alles fertig."], [json.dumps(MAHNUNG)])
        self.assertEqual((self.a["status"], self.a["titel"], self.gesucht), ("fertig", "Briefe", ["Beispiel GmbH Öffnungszeiten"]))
        self.assertIn("420,78 €", self.prompts[0])
        self.assertIn("private Angaben", self.prompts[2])
        self.assertIn("keinem Suchtreffer", self.prompts[3])
        namen = [Path(p).name for p in self.a["gespraech"][-1]["dateien"]]
        self.assertEqual(sorted(namen), ["Gläubiger.nemidb", "Gläubiger.xlsx"])
        roh = b"".join(p.read_bytes() for p in self.ab.ordner.rglob("*.nfach"))
        self.assertNotIn(b"Beispiel", roh)
        self.assertEqual(self.ab.laden(self.a["id"])["titel"], "Briefe")
        # dasselbe Foto in einer neuen Aufgabe zählt nicht doppelt
        self.a = self.ab.neu("Nemi")
        A.anhang_daten(self.ab, self.a, "Nochmal.jpg", b"foto", "bild")
        self.laufen(["Kenne ich."])
        self.assertEqual(len(self.ab.akte()["belege"]), 1)

    def test_anderes_foto_und_unlesbare_iban(self):
        A.anhang_daten(self.ab, self.a, "Zettel.jpg", b"1", "bild")
        A.anhang_daten(self.ab, self.a, "Brief.jpg", b"2", "bild")
        self.laufen(["Ok"], [json.dumps({"art": "sonstiges", "inhalt": "Einkaufszettel", "abschrift": "Milch"}),
                             json.dumps({**MAHNUNG, "iban": "DE1"}), json.dumps(MAHNUNG)])
        self.assertIn("Milch", self.prompts[0])
        self.assertEqual(self.ab.akte()["belege"][0]["unklar"], [])

    def test_nachricht_waehrend_der_arbeit(self):
        self.a["gespraech"].append({"von": "du", "text": "a"})
        a = self.a

        class Liste(list):
            def pop(self, i):
                if len(self) == 2:
                    a["gespraech"].append({"von": "du", "text": "und b"})
                return super().pop(i)
        with mock.patch.object(AL, "MAX_RUNDEN", 5):
            antworten = Liste(["Fertig a", "Fertig a und b"])
            self.prompts = []

            async def fragen(p, s, mehr):
                self.prompts.append(p)
                return antworten.pop(0), False
            z = AL.Zugang(fragen, None, None, None, None, lambda *_: None)
            asyncio.run(AL.Lauf(self.ab, a, self.office, z, "S").laufen())
        self.assertEqual([g["text"] for g in a["gespraech"] if g["von"] == "ki"], ["Fertig a und b"])
        self.assertIn("und b", self.prompts[1])

    def test_abgeschnitten_und_bild(self):
        self.a["gespraech"].append({"von": "du", "text": "mal was"})
        self.laufen([('{"tool": "bild", "prompt": "a house", "datei": "Haus.png"}\n{"tool": "schr', True), "Da ist es."])
        self.assertTrue((self.office / "Haus.png").is_file())
        self.assertIn("abgeschnitten", self.prompts[1])
        self.assertEqual(self.a["titel"], "mal was")

    def test_loeschen_laesst_ergebnisse_und_gebrauchte_fotos(self):
        A.anhang_daten(self.ab, self.a, "Brief.jpg", b"2", "bild")
        A.anhang_daten(self.ab, self.a, "Text.txt", b"3", "text")
        self.laufen(['{"tool": "schreiben", "datei": "E.txt", "text": "x"}', "Ok"], [json.dumps(MAHNUNG)])
        self.ab.loeschen(self.a["id"])
        self.assertEqual(self.ab.liste(), [])
        self.assertTrue((self.office / "E.txt").is_file())
        self.assertEqual([p.stem for p in (self.ab.ordner / U.BILDER).iterdir()], [self.a["anhaenge"][0]["nr"]])

    def test_netz_grund(self):
        geheim = A.geheimes([U.beleg(MAHNUNG)])
        for t in (IBAN, "Kontakt a@example.com", "R 2026 1184", "Testgasse 7", "erika mustermann", "Mahnung 420,78 €"):
            self.assertTrue(A.netz_grund(t, geheim), t)
        for t in ("Schuldnerberatung Musterstadt", "Beispiel GmbH Kundenservice Telefon", "Wetter 12345 Musterstadt"):
            self.assertIsNone(A.netz_grund(t, geheim), t)

    def test_fremdes_konto_wird_beiseitegelegt(self):
        self.ab.speichern(self.a)
        neu = A.Ablage(self.ab.ordner)
        with mock.patch.object(tresor, "_dpapi", side_effect=ValueError):
            self.assertRaises(U.Unlesbar, neu.oeffnen)
        alt = neu.neu_anfangen()
        self.assertEqual((neu.liste(), len(list((alt / A.AUFGABEN).iterdir()))), ([], 1))


if __name__ == "__main__":
    unittest.main()
