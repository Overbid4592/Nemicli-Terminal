"""Nemi Office (offscreen): 🗃 Datenbank und 📅 Planer im Fenster, mit der OfficeAI und den Erinnerungen."""
import datetime as dt
import os
import sqlite3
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
from buero import datenbank as D  # noqa: E402
from buero import frage as BF  # noqa: E402
from buero import planer as P  # noqa: E402

tearDownModule = qt_testhilfe.aufraeumen

try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    import office_agent
    import office_datenbank
    import office_fenster
    import office_planer
    from office_teile import AppKachel
except ImportError:                                   # PySide6 fehlt
    office_fenster = None


@unittest.skipIf(office_fenster is None, "PySide6 fehlt")
class _Basis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.ordner = Path(tmp.name)
        for p in (mock.patch.object(paths, "DATEN", self.ordner), mock.patch.object(profilordner, "aktiv", lambda: "Test")):
            p.start()
            self.addCleanup(p.stop)
        self.fenster = office_fenster.OfficeFenster(None)
        self.addCleanup(self._zu)

    def _zu(self):
        self.fenster.close()
        self.fenster.deleteLater()
        QApplication.processEvents()

    def _datenbank(self, vorlage: str = "kontakte", name: str = "Adressen"):
        self.fenster.datenbank_neu(vorlage, name)
        seite = self.fenster.aktuelle_seite()
        self.assertEqual(seite.app, "datenbank")
        return seite


class StartTest(_Basis):
    def test_kacheln(self):
        titel = [k.titel for k in self.fenster.start.findChildren(AppKachel)]
        self.assertEqual(titel, ["Schreiben", "Tabelle", "Malen", "Datenbank", "Planer", "Öffnen"])

    def test_neu_ueber_dialog_und_abbrechen(self):
        with mock.patch.object(office_datenbank, "neu_dialog", return_value=None):
            self.fenster.neu("datenbank")
        self.assertIsNone(self.fenster.aktuelle_seite())
        with mock.patch.object(office_datenbank, "neu_dialog", return_value=("rezepte", "Küche")):
            self.fenster.neu("datenbank")
        s = self.fenster.aktuelle_seite()
        self.assertEqual(s.name(), "Küche")
        self.assertTrue(Path(s.pfad).is_file())
        self.assertEqual(Path(s.pfad).suffix, ".nemidb")


class DatenbankSeiteTest(_Basis):
    def test_liste_bearbeiten_und_zuletzt(self):
        s = self._datenbank()
        nr = s.neuer_eintrag({"Name": "Kontakt A", "Telefon": "0123"})
        m = s.modell
        spalte = {f.name: i for i, f in enumerate(m.felder)}
        zeile = next(i for i, (n, _w) in enumerate(m.zeilen) if n == nr)
        self.assertTrue(m.setData(m.index(zeile, spalte["Geburtstag"]), "3.5.1990"))
        self.assertEqual(m.data(m.index(zeile, spalte["Geburtstag"])), "03.05.1990")
        self.assertFalse(m.setData(m.index(zeile, spalte["Geburtstag"]), "irgendwann"))   # bleibt, Hinweis unten
        self.assertIn("kein Datum", s.status.links.text())
        self.assertEqual(s.db.eintrag(nr)[s.db.feld("Geburtstag").id], "1990-05-03")
        self.assertFalse(s.ungespeichert())                     # alles sofort in der Datei
        self.fenster.oeffnen(s.pfad)                            # schon offen: kein zweiter Reiter
        self.assertEqual(len(self.fenster._seiten()), 1)
        eintrag = next(e for e in office_fenster.ablage.zuletzt(self.fenster.ordner) if e["pfad"] == str(
            Path(s.pfad).resolve()))
        self.assertEqual(eintrag["app"], "datenbank")

    def test_suche_filter_und_formular(self):
        s = self._datenbank("rezepte", "Rezepte")
        s.db.eintraege_dazu([{"Name": "Pfannkuchen", "Portionen": 4}, {"Name": "Suppe", "Portionen": 8},
                             {"Name": "Tee"}])
        s.neu_laden()
        s.suche.setText("supp")
        self.assertEqual(len(s.modell.zeilen), 1)
        self.assertEqual(s.zahl.text(), "1 von 3")
        s.suche.clear()
        s.f_feld.setCurrentIndex(s.f_feld.findData(s.db.feld("Portionen").id))
        s.f_bed.setCurrentIndex(s.f_bed.findData("kleiner"))
        s.f_wert.setText("5")
        self.assertEqual([w[s.db.feld("Name").id] for _n, w in s.modell.zeilen], ["Pfannkuchen"])
        s.f_feld.setCurrentIndex(0)
        self.assertEqual(len(s.modell.zeilen), 3)
        s.ansicht("formular")
        name = s.formular.eingaben[s.db.feld("Name").id]
        name.setText("Pfannkuchen mit Zimt")
        name.setModified(True)
        name.editingFinished.emit()
        self.assertEqual(s.db.eintrag(s.nr)[s.db.feld("Name").id], "Pfannkuchen mit Zimt")
        s.blaettern(1)
        self.assertEqual(s.formular.eingaben[s.db.feld("Name").id].text(), "Suppe")
        janein = s.formular.eingaben[s.db.feld("Lieblingsrezept").id]
        janein.setChecked(True)
        self.assertIs(s.db.eintrag(s.nr)[s.db.feld("Lieblingsrezept").id], True)

    def test_notiz_nur_bei_eingabe_schreiben(self):
        s = self._datenbank()
        nr = s.neuer_eintrag({"Name": "Kontakt A", "Notiz": "alt"})
        s.ansicht("formular")
        f = s.db.feld("Notiz")
        feld = s.formular.eingaben[f.id]
        s.db.eintrag_setzen(nr, {"Notiz": "neuer"})
        feld.fertig.emit()                                     # nur Fokus verloren
        self.assertEqual(s.db.eintrag(nr)[f.id], "neuer")
        feld.setPlainText("getippt")
        feld.document().setModified(True)
        with mock.patch.object(s.db, "eintrag_setzen", side_effect=sqlite3.OperationalError("locked")):
            feld.fertig.emit()
        self.assertEqual(feld.toPlainText(), "getippt")         # bleibt stehen
        feld.fertig.emit()
        self.assertEqual(s.db.eintrag(nr)[f.id], "getippt")

    def test_offene_zelle_beim_schliessen(self):
        s = self._datenbank()
        nr = s.neuer_eintrag({"Name": "Kontakt A"})
        f = s.db.feld("Geburtstag")
        spalte = [x.id for x in s.modell.felder].index(f.id)

        def tippen(text):
            i = s.modell.index(0, spalte)
            s.liste.setCurrentIndex(i)
            s.liste.edit(i)
            s.liste.indexWidget(i).setText(text)
        tippen("3.5.1990")
        self.assertTrue(s.schliessen_ok())
        self.assertEqual(s.db.eintrag(nr)[f.id], "1990-05-03")
        tippen("irgendwann")
        self.assertFalse(s.schliessen_ok())                    # erst melden
        self.assertIn("nicht gespeichert", s.status.links.text())
        self.assertTrue(s.schliessen_ok())                     # dann nicht mehr aufhalten

    def test_loeschen_felder_rueckgaengig(self):
        s = self._datenbank()
        nr = s.neuer_eintrag({"Name": "Kontakt B"})
        with mock.patch.object(office_datenbank, "ja_nein", return_value=False):
            s.loeschen()
        self.assertEqual(s.db.anzahl(), 1)
        with mock.patch.object(office_datenbank, "ja_nein", return_value=True):
            s.loeschen()
        self.assertEqual(s.db.anzahl(), 0)
        s.rueckgaengig()
        self.assertEqual(s.db.eintrag(nr)[s.db.feld("Name").id], "Kontakt B")
        with mock.patch.object(office_datenbank, "feld_dialog",
                               return_value={"name": "Gruppe", "art": "auswahl", "optionen": "Familie, Arbeit"}):
            s.feld_neu()
        self.assertEqual(s.db.feld("Gruppe").optionen, ["Familie", "Arbeit"])
        self.assertIn("Gruppe", [f.name for f in s.modell.felder])
        s.rueckgaengig()
        self.assertIsNone(s.db.feld("Gruppe"))

    def test_export_import_und_aus_tabelle(self):
        s = self._datenbank()
        s.db.eintraege_dazu([{"Name": "Kontakt A", "Telefon": "0123"}, {"Name": "Kontakt B", "Notiz": "=1+1"}])
        s.neu_laden()
        csv = self.ordner / "adressen.csv"
        self.assertTrue(s.exportieren(str(csv)))
        text = csv.read_text(encoding="utf-8-sig")
        self.assertIn("Kontakt A", text)
        self.assertFalse(s.exportieren(str(self.ordner / "x.docx")))
        self.assertTrue(s.importieren(str(csv)))               # angehängt: jetzt doppelt
        self.assertEqual(s.db.anzahl(), 4)
        notiz = s.db.feld("Notiz").id
        self.assertIn("=1+1", [w.get(notiz) for _n, w in s.db.eintraege()])   # Formel bleibt Text
        self.fenster.neu("tabelle")
        t = self.fenster.aktuelle_seite()
        t._zeilen_setzen([["Stadt", "Einwohner"], ["Bern", "134000"], ["Graz", "290000"]], 0, 0)
        t._als_datenbank()
        t._veraendert = False                                 # sonst fragt das Schließen nach dem Speichern
        neu = self.fenster.aktuelle_seite()
        self.assertEqual(neu.app, "datenbank")
        self.assertEqual([(f.name, f.art) for f in neu.db.felder()], [("Stadt", "text"), ("Einwohner", "zahl")])

    def test_reiter_schliessen_gibt_datei_frei(self):
        s = self._datenbank()
        pfad = Path(s.pfad)
        self.fenster.reiter_schliessen(self.fenster.stapel.indexOf(s))
        self.assertIsNone(s.db)
        pfad.unlink()                                         # unter Windows nur ohne offene Verbindung
        self.assertFalse(pfad.exists())


class PlanerSeiteTest(_Basis):
    def test_nur_ein_planer_und_dialoge(self):
        self.fenster.planer_oeffnen()
        self.fenster.reiter.setCurrentIndex(0)
        self.fenster.planer_oeffnen()
        planer = [s for s in self.fenster._seiten() if s.app == "planer"]
        self.assertEqual(len(planer), 1)
        p = planer[0]
        self.assertTrue((Path(self.fenster.ordner) / P.DATEI).is_file())
        tag = dt.date(2026, 12, 24)
        p.tag_waehlen(tag)
        felder = {"titel": "Bescherung", "datum": "24.12.2026", "von": "18:00", "bis": "20:00", "ort": "",
                  "wiederholung": "jaehrlich", "erinnern": 60, "notiz": ""}
        with mock.patch.object(office_planer, "termin_dialog", return_value=felder):
            p.termin_neu()
        self.assertEqual(p.tagesliste.count(), 1)
        self.assertIn("Bescherung", p.tagesliste.item(0).text())
        self.assertIn(dt.date(2026, 12, 24), p.monat.je_tag)
        nr = p.tagesliste.item(0).data(office_planer.ROLLE)
        with mock.patch.object(office_planer, "termin_dialog", return_value={"loeschen": True}), \
                mock.patch.object(office_planer, "ja_nein", return_value=True):
            p.termin_bearbeiten(nr)
        self.assertIsNone(p.planer.zeile("termine", nr))
        p.rueckgaengig()
        self.assertIsNotNone(p.planer.zeile("termine", nr))
        p.ansicht("woche")
        self.assertEqual(p.woche.zeitraum(), (dt.date(2026, 12, 21), dt.date(2026, 12, 27)))
        p.blaettern(1)
        self.assertEqual(p.gewaehlt, dt.date(2026, 12, 31))

    def test_aufgaben_abhaken(self):
        self.fenster.planer_oeffnen()
        p = self.fenster.aktuelle_seite()
        p.neue_aufgabe.setText("Blumen gießen")
        p._aufgabe_aus_feld()
        it = p.aufgabenliste.item(0)
        self.assertEqual(it.text(), "Blumen gießen")
        it.setCheckState(Qt.CheckState.Checked)
        self.assertEqual(p.aufgabenliste.count(), 0)            # Erledigte ausgeblendet
        p.k_erledigte.setChecked(True)
        self.assertEqual(p.aufgabenliste.count(), 1)
        self.assertTrue(p.aufgabenliste.item(0).font().strikeOut())

    def test_erinnerung_im_fenster_genau_einmal(self):
        self.fenster.planer_oeffnen()
        p = self.fenster.aktuelle_seite()
        bald = dt.datetime.now() + dt.timedelta(minutes=10)
        p.planer.termin_dazu(titel="Videoanruf", datum=bald.strftime("%d.%m.%Y"), von=bald.strftime("%H:%M"),
                             erinnern=15)
        with mock.patch.object(self.fenster.nemi, "hinweis") as hinweis:
            texte = self.fenster.erinnerungen_zeigen()
            self.assertEqual(len(texte), 1)
            self.assertIn("Videoanruf", hinweis.call_args.args[0])
            self.assertEqual(self.fenster.erinnerungen_zeigen(), [])


class AgentTest(_Basis):
    def setUp(self):
        super().setUp()
        for p in (mock.patch.object(office_agent, "FLUG_MS", 0), mock.patch.object(office_agent, "PAUSE_MS", 0)):
            p.start()
            self.addCleanup(p.stop)
        self.gesendet = []
        self.fenster.leitung = mock.Mock(senden=self.gesendet.append)
        self.schritt = 0

    def _auftrag(self):
        self.fenster.nemi.fragen("Auftrag")
        return self.gesendet[-1]["id"]

    def _tun(self, auftrag: int, **aktion) -> dict:
        self.schritt += 1
        vorher = len(self.gesendet)
        self.fenster._ereignis({"t": "aktion", "id": auftrag, "schritt": self.schritt, "aktion": aktion})
        for _ in range(200):
            neu = [g for g in self.gesendet[vorher:] if g.get("op") == "ergebnis"]
            if neu:
                return neu[-1]
            QApplication.processEvents()
        self.fail("kein Ergebnis")

    def test_datenbank(self):
        s = self._datenbank("rezepte", "Rezepte")
        nr = self._auftrag()
        e = self._tun(nr, tool="eintragen", eintraege=[{"Name": "Pfannkuchen", "Kategorie": "dessert",
                                                       "Portionen": 4}, {"Name": "Suppe", "Portionen": "8"}])
        self.assertTrue(e["ok"], e)
        self.assertIn("Pfannkuchen", e["kontext"]["kontext"])
        self.assertIn("Kategorie (auswahl: Frühstück", e["kontext"]["name"])
        falsch = self._tun(nr, tool="eintragen", werte={"Kategorie": "Pizza"})
        self.assertFalse(falsch["ok"])
        self.assertIn("möglich:", falsch["text"])
        treffer = self._tun(nr, tool="suchen", suche="", feld="Portionen", bedingung="groesser", wert="5")
        self.assertIn("1 Treffer", treffer["text"])
        self.assertTrue(self._tun(nr, tool="aendern", nr=1, werte={"Zeit (Minuten)": 20})["ok"])
        self.assertTrue(self._tun(nr, tool="feld", name="Schärfe", art="auswahl", optionen=["mild", "scharf"])["ok"])
        self.assertTrue(self._tun(nr, tool="sortieren", feld="Name", absteigend=True)["ok"])
        self.assertTrue(self._tun(nr, tool="loeschen", nr=[2])["ok"])
        self.assertEqual(s.db.anzahl(), 1)
        self.assertFalse(self._tun(nr, tool="loeschen", nr="alle")["ok"])     # pruefen hält es auf
        s.rueckgaengig()
        self.assertEqual(s.db.anzahl(), 2)

    def test_planer(self):
        self.fenster.planer_oeffnen()
        p = self.fenster.aktuelle_seite()
        nr = self._auftrag()
        e = self._tun(nr, tool="termin", titel="Zahnarzt", datum="01.12.2026", von="15:00", ort="Praxis",
                      erinnern=60)
        self.assertTrue(e["ok"], e)
        self.assertEqual(p.gewaehlt, dt.date(2026, 12, 1))
        self.assertIn("#1 · Di 01.12.2026 · 15:00 · Zahnarzt", e["kontext"]["kontext"])
        self.assertTrue(self._tun(nr, tool="termin", nr=1, von="16:30")["ok"])
        self.assertEqual(p.planer.zeile("termine", 1)["beginn"], "2026-12-01T16:30")
        self.assertFalse(self._tun(nr, tool="termin", titel="x", datum="nächste Woche")["ok"])
        self.assertTrue(self._tun(nr, tool="aufgabe", titel="Rezept abholen", faellig="30.11.2026", wichtig=1)["ok"])
        self.assertTrue(self._tun(nr, tool="abhaken", nr=1)["ok"])
        self.assertEqual(p.planer.aufgaben(), [])
        self.assertTrue(self._tun(nr, tool="zeigen", datum="24.12.2026", ansicht="woche")["ok"])
        self.assertIs(p.flaeche(), p.woche)
        self.assertTrue(self._tun(nr, tool="termin_loeschen", nr=1)["ok"])
        self.assertFalse(self._tun(nr, tool="termin_loeschen", nr=1)["ok"])


class WissenTest(unittest.TestCase):
    def test_ki_kennt_alle_apps(self):
        _p, system = BF.anfrage({"app": "start", "text": "Was fehlt noch?"}, "Nemi")
        for wort in ("Datenbank", "Planer", "Diagramme"):
            self.assertIn(wort, system)
        for app in ("datenbank", "planer"):
            regeln = BF.agent_system(app, "Nemi")
            self.assertIn("```aktion", regeln)
            self.assertIn("ansehen", regeln)
        self.assertIn("TT.MM.JJJJ", BF.agent_system("planer", "Nemi"))


if __name__ == "__main__":
    unittest.main()
