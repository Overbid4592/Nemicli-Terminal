"""Charakter-Fenster in Qt Quick: Übersicht, Zufall, Schnell-Weg mit Schritt-Leiste und Gespräch, freier Weg,
Ansehen/Name/Übernehmen – dieselben Aufträge an die Sitzung wie das bisherige Fenster."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import qt_testhilfe                                       # noqa: E402
from PySide6.QtCore import QEvent, QObject, Signal        # noqa: E402
from PySide6.QtWidgets import QApplication                 # noqa: E402

import charaktergalerie as CG                             # noqa: E402
import charakter_quick as CQ                              # noqa: E402

APP = QApplication.instance() or QApplication([])
tearDownModule = qt_testhilfe.aufraeumen

KERN = "an adult woman with long red hair and green eyes"
LISTE = {"t": "liste", "liste": [
    {"key": "nemi", "name": "Nemi", "kurz": "", "aktiv": False, "eingebaut": True, "bild": ""},
    {"key": "persona", "name": "PersonA", "kurz": "frech", "aktiv": True, "eingebaut": False, "bild": ""},
    {"key": "personb", "name": "PersonB", "kurz": "ruhig", "aktiv": False, "eingebaut": False, "bild": ""}],
    "aktiv": {"key": "persona", "name": "PersonA", "eingebaut": False, "kern": KERN, "sprechweise": "frech",
              "gesperrt": True, "vorher": 0, "kleidung": ["dress"], "datei": True}}
AUSSEHEN = {"haar_laenge": "lang", "haar_art": "gewellt", "haar_farbe": "#b5562c", "augen_farbe": "#4f8a4a",
            "busen_groesse": "groß", "busen_form": "natürlich", "taille": "schlank", "po_groesse": "groß",
            "po_form": "rund", "po_spannung": "normal"}
NAMEN = [{"name": n, "art": a, "warum": "klingt warm"} for n, a in
         (("Lumi", "passend"), ("Ava", "passend"), ("Ines", "passend"), ("Zora", "frei"), ("Keiko", "frei"),
          ("Ylva", "frei"))]
VORSCHLAEGE = [{"name": f"Figur{i}", "kurz": "ruhig und klug", "wesen": "Redet leise.", "ton": "sachlich",
                "kern": f"long dark hair number {i}, green eyes", "stil": "soft light"} for i in range(6)]
FREI = {"aussehen": "Pinke Locken mit einer silbernen Strähne.", "wesen": "Verträumt, summt beim Nachdenken.",
        "eigenheiten": "Liebt Regenwetter."}


class _Leitung(QObject):
    ereignis = Signal(object)
    getrennt = Signal()

    def __init__(self):
        super().__init__()
        self.gesendet = []

    def senden(self, a):
        self.gesendet.append(a)


class Fenster(unittest.TestCase):
    def setUp(self):
        self.lt = _Leitung()
        self.f, self.warnungen = CQ.bauen(self.lt)
        self.b = self.f.bruecke
        self.lt.ereignis.emit({"t": "start", "kategorien": CG.KATEGORIEN, "max_eigenschaften": CG.MAX_EIGENSCHAFTEN,
                               "alter_min": 18, "alter_max": 99, "aktiv": "PersonA"})
        self.lt.ereignis.emit(LISTE)
        APP.processEvents()

    def tearDown(self):
        self.f.close()
        self.f.deleteLater()

    def test_meldung_beim_wechsel(self):
        self.b.figurKlick(2)
        self.assertIn("PersonB wird aktiv", self.b.status[0])
        self.lt.ereignis.emit(LISTE)                                                 # noch der alte: weiter warten
        self.assertIn("wird aktiv", self.b.status[0])
        self.lt.ereignis.emit({**LISTE, "aktiv": {**LISTE["aktiv"], "key": "personb", "name": "PersonB"}})
        self.assertEqual("✅ PersonB ist aktiv.", self.b.status[0])
        self.b.figurKlick(2)
        self.lt.ereignis.emit({"t": "fehler", "text": "geht nicht"})
        self.lt.ereignis.emit({**LISTE, "aktiv": {**LISTE["aktiv"], "key": "personb", "name": "PersonB"}})
        self.assertIn("geht nicht", self.b.status[0])                                # der Fehler bleibt stehen

    @property
    def st(self):
        return self.b.stand

    def tippen(self, feld, text):
        """Wie eine Eingabe in QML: das Feld meldet seinen Text."""
        self.b.setzen(feld, text)

    def qml_feld(self, feld):
        """Feld im sichtbaren Baum suchen – Repeater-Kinder sind keine QObject-Kinder."""
        offen = [self.f.ansicht.rootObject()]
        while offen:
            item = offen.pop()
            if item.objectName() == "feld_" + feld:
                return item
            offen.extend(item.childItems())
        return None

    # -- Grundlagen -------------------------------------------------------------------------
    def test_qml_ohne_warnung_und_felder_im_gleichklang(self):
        self.assertEqual([], self.warnungen)
        self.b._text_setzen("alter", "31")
        self.assertEqual("31", self.qml_feld("alter").property("text"))            # Python → QML
        self.b._text_setzen("f_wesen", "Redet leise.")
        kasten = self.qml_feld("f_wesen")
        self.assertEqual("Redet leise.", kasten.property("text"))
        kasten.setProperty("text", "Redet laut.")                                  # QML → Python
        self.assertEqual("Redet laut.", self.b.texte["f_wesen"])

    def test_ohne_qml_das_bisherige_fenster(self):
        with mock.patch.object(CQ.quickbasis, "rueckfall_gewuenscht", return_value=False), \
                mock.patch.object(CQ, "bauen", return_value=(QObject(), ["kaputt"])), \
                mock.patch("gui_fenster.leitung_oeffnen", return_value=self.lt), \
                mock.patch.object(CQ.CF, "CharakterFenster") as alt, \
                mock.patch("gui_fenster._dunkler_rahmen"), mock.patch.object(APP, "exec", return_value=0):
            self.assertEqual(0, CQ.starten())
        alt.assert_called_once_with(self.lt)

    # -- Übersicht --------------------------------------------------------------------------
    def test_erst_die_uebersicht(self):
        self.assertEqual(0, self.st["seite"])
        self.assertEqual([{"op": "start"}, {"op": "liste"}], self.lt.gesendet[:2])
        figuren = self.b.figurenListe
        self.assertEqual(5, len(figuren))                                            # drei + ➕ Neu + 💬 Im Chat
        self.assertTrue(figuren[1]["aktiv"])
        self.assertTrue(figuren[3]["neu"])
        self.assertIn("PersonA", self.st["kopf"])
        self.assertIn(KERN, self.st["kern_text"])
        self.assertIn("dress", self.st["kern_info"])
        self.assertIn("Entsperren", self.st["knoepfe"]["sperre"]["titel"])
        self.assertFalse(self.st["knoepfe"]["kern_zurueck"]["an"])

    def test_klick_macht_aktiv_und_neu_fuehrt_zur_galerie(self):
        self.b.figurKlick(1)                                                         # der aktive: nichts
        self.assertEqual(2, len(self.lt.gesendet))
        self.b.figurKlick(2)
        self.assertEqual({"op": "aktion", "was": "aktivieren", "key": "personb"}, self.lt.gesendet[-1])
        self.b.figurKlick(3)
        self.assertEqual(CQ.SEITEN.index("start"), self.st["seite"])

    def test_im_chat_startet_das_gespraech(self):
        self.assertEqual("Im Chat", self.b.figurenListe[4]["titel"])
        self.b.figurKlick(4)
        self.assertEqual({"op": "chatten"}, self.lt.gesendet[-1])
        with mock.patch.object(self.f, "showMinimized") as klein:
            self.lt.ereignis.emit({"t": "fehler", "text": "beschäftigt"})
            klein.assert_not_called()                                                # Fenster bleibt, Meldung sichtbar
            self.lt.ereignis.emit({"t": "chat_laeuft"})
            klein.assert_called_once()

    def test_knoepfe(self):
        self.b.knopf("sperre")
        self.assertEqual({"op": "aktion", "was": "kern_entsperren"}, self.lt.gesendet[-1])
        self.b.knopf("kern_aendern")
        self.assertEqual({"op": "aktion", "was": "kern_aendern"}, self.lt.gesendet[-1])
        self.b.knopf("aussehen")
        self.assertEqual({"op": "laden", "name": "PersonA"}, self.lt.gesendet[-1])
        with mock.patch.object(self.f, "ja_nein", return_value=True):
            self.b.knopf("loeschen")
        self.assertEqual({"op": "loeschen", "key": "persona"}, self.lt.gesendet[-1])
        with mock.patch.object(self.f, "text_fragen", return_value="Kopie A"):
            self.b.knopf("kopie")
        self.assertEqual({"op": "kopie", "key": "persona", "name": "Kopie A"}, self.lt.gesendet[-1])
        n = len(self.lt.gesendet)
        with mock.patch.object(self.f, "text_fragen", return_value=None):          # abgebrochen
            self.b.knopf("kopie")
        self.assertEqual(n, len(self.lt.gesendet))

    def test_eingebaute_ist_schreibgeschuetzt(self):
        self.lt.ereignis.emit({**LISTE, "aktiv": {"key": "nemi", "name": "Nemi", "eingebaut": True, "kern": "",
                                                  "gesperrt": False, "vorher": 0, "kleidung": [], "datei": False}})
        k = self.st["knoepfe"]
        for was in ("bearbeiten", "loeschen", "datei", "aussehen", "sperre"):
            self.assertFalse(k[was]["an"], was)
        self.assertTrue(k["kopie"]["an"])
        self.assertIn("schreibgeschützt", k["loeschen"]["tipp"])
        n = len(self.lt.gesendet)
        self.b.knopf("loeschen")                                                    # gesperrt: kein Auftrag
        self.assertEqual(n, len(self.lt.gesendet))

    def test_langer_kern_gekuerzt_mit_tipp(self):
        lang = KERN + ", " + "freckles, " * 200
        self.lt.ereignis.emit({**LISTE, "aktiv": {**LISTE["aktiv"], "kern": lang}})
        self.assertTrue(self.st["kern_text"].endswith(" …"))
        self.assertEqual(lang, self.st["kern_tipp"])

    def test_beim_zurueckkommen_liste_auffrischen(self):
        self.b.zuletzt_geholt = 0
        with mock.patch.object(self.f, "isActiveWindow", return_value=True):
            self.f.changeEvent(QEvent(QEvent.Type.ActivationChange))
        self.assertEqual({"op": "liste"}, self.lt.gesendet[-1])

    # -- Schnell-Weg ------------------------------------------------------------------------
    def test_start_und_auswahl(self):
        self.b.erschaffen()
        self.tippen("alter", "30")
        self.b.personWeiter()
        self.assertEqual(CQ.SEITEN.index("person"), self.st["seite"])               # erst das Geschlecht
        self.b.geschlecht("w")
        self.assertIn("sie", self.st["alter_titel"])
        self.tippen("alter", "17")
        self.b.personWeiter()
        self.assertEqual(CQ.SEITEN.index("person"), self.st["seite"])               # unter 18 geht nicht
        self.assertIn("mindestens 18", self.st["status"])
        self.tippen("alter", "150")
        self.b.personWeiter()
        self.assertEqual("99", self.b.texte["alter"])                                # gekappt, Feld zeigt es
        self.assertEqual("99", self.qml_feld("alter").property("text"))
        self.assertEqual(CQ.SEITEN.index("aussehen"), self.st["seite"])
        self.assertFalse(self.st["brust_an"])
        self.b.aussehenWeiter()                                                      # alles „egal“ geht
        self.assertEqual({}, self.b.auswahl["aussehen"])
        self.assertFalse(self.st["eig_weiter_an"])                                  # noch keine Eigenschaft
        alle = [e for liste in CG.KATEGORIEN.values() for e in liste]
        for e in alle[:10]:
            self.b.chip(e)
        self.assertEqual(CG.MAX_EIGENSCHAFTEN, len(self.b.auswahl["eigenschaften"]))
        self.assertNotIn(alle[9], self.st["eig"])
        self.b.chip(alle[0])                                                         # noch einmal = ab
        self.assertNotIn(alle[0], self.st["eig"])
        self.b.vorschlaegeHolen()
        auftrag = self.lt.gesendet[-1]
        self.assertEqual(("vorschlaege", "w", 99, 7), (auftrag["op"], auftrag["geschlecht"], auftrag["alter"],
                                                      len(auftrag["eigenschaften"])))
        self.assertEqual(CQ.SEITEN.index("vorschlaege"), self.st["seite"])

    def test_schritt_leiste_und_steckbrief(self):
        self.assertFalse(self.st["leiste_an"])                                       # Übersicht: ohne Leiste
        self.b.erschaffen()
        self.assertTrue(self.st["leiste_an"])
        self.assertTrue(self.st["rechts_an"])
        self.assertFalse(self.st["schritte"][1]["offen"])                            # erst Person
        self.b.geschlecht("w")
        self.tippen("alter", "26")
        self.assertTrue(self.st["schritte"][2]["offen"])
        self.b.schritt(2)
        self.assertEqual(CQ.SEITEN.index("eig"), self.st["seite"])
        self.assertEqual("✓", self.st["schritte"][0]["symbol"])
        self.assertTrue(self.st["schritte"][2]["akzent"])
        self.b.chip("Musik")
        self.tippen("idee", "liebt Regenwetter")
        for teil in ("Weiblich", "26 Jahre", "Musik", "liebt Regenwetter"):
            self.assertIn(teil, self.st["steckbrief"])
        self.b.vorschlaegeHolen()
        self.assertEqual("liebt Regenwetter", self.lt.gesendet[-1]["idee"])
        self.b.zurueck()                                                             # Varianten → Wesen
        self.assertEqual(CQ.SEITEN.index("eig"), self.st["seite"])
        self.b.zurueck()                                                             # Wesen → Aussehen
        self.assertEqual(CQ.SEITEN.index("aussehen"), self.st["seite"])

    def test_steckbrief_maskiert_eingaben(self):
        self.b.erschaffen()
        self.tippen("idee", "<b>fett</b>")
        self.assertIn("&lt;b&gt;fett&lt;/b&gt;", self.st["steckbrief"])

    def test_gespraech(self):
        self.b.erschaffen()
        self.b.chatUmschalten()
        self.assertTrue(self.st["chat_offen"])
        self.tippen("chat", "Eine Frau, 24, lange lila Haare, verträumt")
        self.b.chatSenden()
        auftrag = self.lt.gesendet[-1]
        self.assertEqual(("editor", 1, []), (auftrag["op"], auftrag["nr"], auftrag["verlauf"]))
        self.assertEqual("", self.b.texte["chat"])                                   # Feld wieder leer
        self.lt.ereignis.emit({"t": "editor", "nr": 1, "antwort": "Schön! Welche Augenfarbe?",
                               "aenderungen": {"geschlecht": "w", "alter": 24, "eigenschaften": ["verträumt"],
                                               "aussehen": {"haar_laenge": "lang", "haar_farbe": "#7d4fc0"}}})
        self.assertEqual("w", self.st["geschlecht"])
        self.assertEqual("24", self.qml_feld("alter").property("text"))
        self.assertEqual(("lang", "#7d4fc0"), (self.b.wahlwerte["haar_laenge"], self.st["farben"]["haar_farbe"]["hex"]))
        self.assertIn("verträumt", self.st["eig"])
        self.assertIn("Lila", self.st["steckbrief"])
        self.assertEqual(2, self.b.gespraech.anzahl)
        self.assertIn("Haare", self.b.gespraech.zeile(1)["zusatz"])
        self.b.tupfer("haar_farbe", "#e0388f")                                       # selbst umstellen geht sofort
        self.assertEqual("#e0388f", self.b.auswahl["aussehen"]["haar_farbe"])
        self.assertTrue(self.st["rueck_an"])
        self.b.kiZurueck()                                                           # ↺
        self.assertEqual(("", "", []), (self.b.auswahl["geschlecht"], self.b.texte["alter"],
                                        self.b.auswahl["eigenschaften"]))
        self.assertFalse(self.st["rueck_an"])
        self.lt.ereignis.emit({"t": "editor", "nr": 0, "antwort": "alt", "aenderungen": {"geschlecht": "m"}})
        self.assertEqual("", self.b.auswahl["geschlecht"])                           # alte Antwort zählt nicht

    def test_aussehen_seite(self):
        self.b.erschaffen()
        self.b.geschlecht("m")
        self.tippen("alter", "40")
        self.b.personWeiter()
        self.assertFalse(self.st["busen_an"])
        self.assertTrue(self.st["brust_an"])
        self.b.wahl("haar_laenge", self.b.optionenListe["wahl"]["haar_laenge"].index("kurz"))
        self.b.wahl("brust", self.b.optionenListe["wahl"]["brust"].index("muskulös"))
        self.assertIn("Trainiert", self.st["form_info"])                             # live errechnet
        self.assertEqual("Trainiert", self.st["form"])
        self.b.tupfer("haar_farbe", "#151515")
        self.assertEqual("Schwarz", self.st["farben"]["haar_farbe"]["anzeige"])
        self.b.tupfer("haar_farbe", "#151515")                                       # noch einmal = egal
        self.assertEqual("", self.st["farben"]["haar_farbe"]["hex"])
        with mock.patch.object(self.f, "farbe_fragen", return_value="#123456"):
            self.b.eigeneFarbe("haar_farbe")
        self.assertIn("#123456", self.st["farben"]["haar_farbe"]["anzeige"])
        self.b.form("Normal")
        self.assertIn("Von dir gewählt: Normal", self.st["form_info"])
        self.b.aussehenWeiter()
        a = self.b.auswahl["aussehen"]
        self.assertEqual(("kurz", "muskulös", "#123456", "Normal", True),
                         (a["haar_laenge"], a["brust"], a["haar_farbe"], a["koerperform"], a["koerperform_fest"]))
        self.b.chip("ruhig")
        self.b.vorschlaegeHolen()
        self.assertEqual(a, self.lt.gesendet[-1]["aussehen"])
        self.b.personWeiter()                                                        # zurück: Angaben bleiben
        self.assertEqual(self.b.optionenListe["wahl"]["brust"].index("muskulös"), self.st["wahl"]["brust"])
        self.b.form("Normal")                                                        # noch einmal = automatisch
        self.assertIn("Automatisch", self.st["form_info"])

    # -- Ansehen, Name, Übernehmen ----------------------------------------------------------
    def _vorschlaege(self, nr=3, **zusatz):
        liste = [{**v, "geschlecht": "w", "alter": 25, "eigenschaften": ["ruhig"], "seed": 5, **zusatz}
                 for v in VORSCHLAEGE[:4]]
        self.lt.ereignis.emit({"t": "vorschlaege", "liste": liste, "nr": nr})

    def test_varianten_bild_meldet_nur_seine_zeile(self):
        # Ein neues Porträt darf das Raster nicht neu aufbauen (alle Karten blinkten sonst); eine neue Runde schon.
        self.b.erschaffen()
        self._vorschlaege()
        m = self.b.kartenModell
        self.assertEqual(4, m.anzahl)
        neu_gebaut, zeilen = [], []
        m.modelReset.connect(lambda: neu_gebaut.append(1))
        m.dataChanged.connect(lambda oben, *_: zeilen.append(oben.row()))
        with tempfile.TemporaryDirectory() as ordner:
            bild = Path(ordner) / "bild.png"
            bild.write_bytes(b"")                                                   # _url prüft nur, ob es die Datei gibt
            self.lt.ereignis.emit({"t": "vorschlag_bild", "index": 1, "pfad": str(bild), "nr": 3})
        self.assertEqual((neu_gebaut, zeilen), ([], [1]))
        self.assertTrue(m.zeile(1)["url"].startswith("file:///"))
        self._vorschlaege(nr=4)
        self.assertEqual(neu_gebaut, [1])

    def test_vorschlag_ansehen_verbessern_uebernehmen(self):
        self.b.erschaffen()
        self._vorschlaege()
        self.assertEqual(4, len(self.b.karten))
        self.lt.ereignis.emit({"t": "vorschlag_bild", "index": 1, "pfad": "x.png", "nr": 2})   # alter Auftrag
        self.assertEqual("", self.b.vorschlaege[1]["bild"])
        self.lt.ereignis.emit({"t": "vorschlag_bild", "index": 1, "pfad": "x.png", "nr": 3})
        self.assertEqual("x.png", self.b.vorschlaege[1]["bild"])
        self.b.vorschlagAnsehen(0)
        self.assertEqual(CQ.SEITEN.index("ansehen"), self.st["seite"])
        self.assertEqual("Figur0", self.b.texte["f_name"])
        self.assertNotIn("name", self.st["sichtbar"])                                # Name kommt zum Schluss
        self.assertEqual("→  Name wählen", self.st["uebernehmen"])
        self.tippen("wunsch", "mehr Locken")
        self.b.verbessern("kern")
        auftrag = self.lt.gesendet[-1]
        self.assertEqual(("verbessern", "kern", "mehr Locken"), (auftrag["op"], auftrag["feld"], auftrag["wunsch"]))
        self.assertIn("kern", self.st["funken_aus"])
        self.assertTrue(self.st["laeuft"])
        self.lt.ereignis.emit({"t": "verbessert", "feld": "kern", "text": "curly dark hair"})
        self.assertEqual("curly dark hair", self.qml_feld("f_kern").property("text"))
        self.assertNotIn("kern", self.st["funken_aus"])
        self.b.fertig()                                                              # → Name wählen
        self.assertEqual(CQ.SEITEN.index("namen"), self.st["seite"])
        self.b.namenFertig()
        auftrag = self.lt.gesendet[-1]
        self.assertEqual(("uebernehmen", "Figur0", "curly dark hair"),
                         (auftrag["op"], auftrag["entwurf"]["name"], auftrag["entwurf"]["kern"]))
        self.lt.ereignis.emit({"t": "uebernommen", "name": "Figur0"})
        self.assertEqual(0, self.st["seite"])                                       # zurück zur Übersicht
        self.assertEqual({"op": "liste"}, self.lt.gesendet[-1])
        self.assertIn("Figur0", self.st["status"])

    def test_ergebnis_gehoert_seinem_entwurf(self):
        self.b.erschaffen()
        self._vorschlaege()
        self.b.vorschlagAnsehen(0)
        self.b.setzen("f_wesen", "eigener Text")
        self.b.verbessern("kern")
        nr = self.lt.gesendet[-1]["nr"]
        self.b.neuMalen(True)
        self.assertEqual(nr, self.lt.gesendet[-1]["nr"])
        self.b.zurueck()
        self.b.vorschlagAnsehen(1)
        kern = self.b.texte["f_kern"]
        self.lt.ereignis.emit({"t": "verbessert", "feld": "kern", "text": "curly dark hair", "nr": nr})
        self.lt.ereignis.emit({"t": "bild", "pfad": "neu.png", "seed": 77, "nr": nr})
        self.assertEqual((kern, ""), (self.b.texte["f_kern"], self.b.bild))
        self.assertIn("Figur0", self.st["status"])
        self.b.zurueck()
        self.b.vorschlagAnsehen(0)
        self.assertEqual(("eigener Text", "curly dark hair", "77", "neu.png"),
                         (self.b.texte["f_wesen"], self.b.texte["f_kern"], self.b.texte["seed"], self.b.bild))
        self.lt.ereignis.emit({"t": "bild", "pfad": "x.png", "seed": 1, "nr": 9999})   # Entwurf gibt es nicht mehr
        self.assertEqual(("neu.png", "warn"), (self.b.bild, self.st["status_farbe"]))

    def test_ergebnis_kommt_nach_dem_zurueckgehen(self):
        self.b.erschaffen()
        self._vorschlaege()
        self.b.vorschlagAnsehen(0)
        self.b.verbessern("kern")
        nr = self.lt.gesendet[-1]["nr"]
        self.b.zurueck()
        self.lt.ereignis.emit({"t": "verbessert", "feld": "kern", "text": "curly dark hair", "nr": nr})
        self.b.vorschlagAnsehen(0)
        self.assertEqual("curly dark hair", self.b.texte["f_kern"])

    def test_name_waehlen(self):
        a = CG.aussehen_pruefen(AUSSEHEN, "w")
        entwurf = {**VORSCHLAEGE[0], "kern": CG.kern_aus(a) + ", freckles", "geschlecht": "w", "alter": 25,
                   "eigenschaften": ["ruhig"], "seed": 5, "aussehen": a, "outfit": "a black coat"}
        self.b.ansehen(entwurf, "", "vorschlaege")
        self.assertIn("outfit", self.st["sichtbar"])
        self.b.fertig()
        self.assertEqual(("namen", 1, []), (self.lt.gesendet[-1]["op"], self.lt.gesendet[-1]["nr"],
                                            self.lt.gesendet[-1]["bisher"]))
        self.assertEqual("Figur0", self.qml_feld("eigener_name").property("text"))
        self.assertIn("sie", self.st["namen_titel"])
        self.lt.ereignis.emit({"t": "namen", "liste": NAMEN, "nr": 0})               # alter Auftrag
        self.assertFalse(self.st["namen"][0]["an"])
        self.lt.ereignis.emit({"t": "namen", "liste": NAMEN, "nr": 1})
        self.assertEqual(("✨ Lumi", "🌈 Ylva"), (self.st["namen"][0]["titel"], self.st["namen"][5]["titel"]))
        self.b.nameWahl(3)
        self.assertEqual("Zora", self.b.texte["eigener_name"])
        self.assertTrue(self.st["namen"][3]["gewaehlt"])
        self.b.namenHolen()
        self.assertEqual(6, len(self.lt.gesendet[-1]["bisher"]))                     # 🎲: die gezeigten nicht wieder
        self.tippen("eigener_name", "  Nina!  ")
        self.b.namenFertig()
        auftrag = self.lt.gesendet[-1]
        self.assertEqual(("uebernehmen", "Nina", a, "a black coat"),
                         (auftrag["op"], auftrag["entwurf"]["name"], auftrag["entwurf"]["aussehen"],
                          auftrag["entwurf"]["outfit"]))
        self.tippen("eigener_name", "  ")
        self.b.namenFertig()
        self.assertIn("Wähl einen Namen", self.st["status"])

    def test_aussehen_spaeter_aendern(self):
        a = CG.aussehen_pruefen(AUSSEHEN, "w")
        kern = f"an adult woman around 25 years old, {CG.kern_aus(a)}, freckles"
        self.lt.ereignis.emit({"t": "bearbeiten", "name": "Nina", "bild": "",
                               "daten": {"name": "Nina", "kern": kern, "stil": "dark", "seed": 9, "geschlecht": "w",
                                         "aussehen": a}})
        self.assertTrue(self.st["aussehen_k_an"])
        self.b.aussehenAendern()
        self.assertEqual(CQ.SEITEN.index("aussehen"), self.st["seite"])
        self.assertFalse(self.st["leiste_an"])                                       # Ändern: ohne Schritt-Leiste
        self.assertEqual("gewellt", self.b.wahlwerte["haar_art"])                    # genau wieder geöffnet
        self.assertEqual("#b5562c", self.st["farben"]["haar_farbe"]["hex"])
        self.assertEqual("✔  Aussehen übernehmen", self.st["aussehen_weiter"])
        self.b.tupfer("haar_farbe", "#151515")
        self.b.aussehenWeiter()
        self.assertEqual(CQ.SEITEN.index("ansehen"), self.st["seite"])
        self.assertIn("long wavy black hair", self.b.texte["f_kern"])
        self.assertTrue(self.b.texte["f_kern"].endswith(", freckles"))
        self.b.fertig()
        auftrag = self.lt.gesendet[-1]
        self.assertEqual(("speichern", "#151515", "w"), (auftrag["op"], auftrag["aussehen"]["haar_farbe"],
                                                         auftrag["aussehen"]["geschlecht"]))
        self.b.zurueck()
        self.assertEqual(0, self.st["seite"])                                       # bearbeiten kam von der Übersicht

    def test_eigenen_charakter_bearbeiten_und_seed(self):
        self.b.knopf("aussehen")
        self.assertEqual({"op": "laden", "name": "PersonA"}, self.lt.gesendet[-1])
        self.lt.ereignis.emit({"t": "bearbeiten", "name": "PersonA", "bild": "",
                               "daten": {"name": "PersonA", "kern": "an adult woman", "stil": "dark", "seed": 77}})
        self.assertEqual(["kern", "stil"], self.st["sichtbar"])
        self.assertEqual("77", self.qml_feld("seed").property("text"))
        self.assertIn("PersonA", self.st["status"])
        self.tippen("seed", "123456")
        self.b.neuMalen(False)
        auftrag = self.lt.gesendet[-1]
        self.assertEqual(("neu_malen", "123456", False), (auftrag["op"], auftrag["entwurf"]["seed"],
                                                          auftrag["neues_gesicht"]))
        self.lt.ereignis.emit({"t": "bild", "pfad": "", "seed": 999})               # „Neues Gesicht“: Feld zeigt ihn
        self.assertEqual("999", self.b.texte["seed"])
        self.b.seedWuerfeln()
        self.assertTrue(1 <= int(self.b.texte["seed"]) <= CG.SEED_MAX)
        self.b.fertig()
        auftrag = self.lt.gesendet[-1]
        self.assertEqual(("speichern", "PersonA", "an adult woman", "dark", self.b.texte["seed"], None),
                         (auftrag["op"], auftrag["name"], auftrag["kern"], auftrag["stil"], auftrag["seed"],
                          auftrag["aussehen"]))
        self.lt.ereignis.emit({"t": "bearbeiten", "name": "Nemi", "daten": None, "bild": ""})
        self.assertIn("noch keine Charakter-Datei", self.st["status"])

    def test_bild_mit_neuem_stand_neu_laden(self):
        with mock.patch.object(CQ, "_url", side_effect=lambda p: f"file:///{p}" if p else ""):
            self.lt.ereignis.emit({"t": "bild", "pfad": "a.png", "seed": 1})
            erst = self.st["bild"]
            self.lt.ereignis.emit({"t": "bild", "pfad": "a.png", "seed": 2})        # gleiche Datei neu gemalt
            self.assertNotEqual(erst, self.st["bild"])

    # -- Zufall und freier Weg --------------------------------------------------------------
    def test_zufall(self):
        self.b.zeigen("start")
        self.b.zufallSenden()
        self.assertIn("Wähl, wen", self.st["status"])                               # erst wer
        self.assertEqual(["start", "liste"], [a["op"] for a in self.lt.gesendet])
        self.assertEqual(CG.ZUFALL_ANZAHLEN[1], self.st["anzahl"])                   # 6 ist vorgewählt
        self.b.zufallWer("gemischt")
        self.b.zufallAnzahl(9)
        self.tippen("zufall_von", "17")
        self.b.zufallSenden()
        self.assertIn("mindestens 18", self.st["status"])
        self.tippen("zufall_von", "25")
        self.tippen("zufall_bis", "35")
        self.tippen("wuensche", "lange Haare")
        self.b.zufallSenden()
        self.assertEqual({"op": "zufall", "wer": "gemischt", "anzahl": 9, "alter_von": "25", "alter_bis": "35",
                          "wuensche": "lange Haare"}, self.lt.gesendet[-1])
        self.assertEqual(CQ.SEITEN.index("vorschlaege"), self.st["seite"])
        self.assertFalse(self.st["leiste_an"])
        self.lt.ereignis.emit({"t": "vorschlaege", "nr": 1, "liste": [
            {**VORSCHLAEGE[0], "geschichte": "Kommt aus Ort 0.", "geschlecht": "w", "alter": 28, "zufall": True}]})
        self.assertEqual("Figur0, 28", self.b.karten[0]["titel"])
        self.b.vorschlagAnsehen(0)
        self.assertIn("name", self.st["sichtbar"])                                   # Name gleich änderbar
        self.assertFalse(self.st["aussehen_k_an"])
        self.assertEqual("✅  Übernehmen", self.st["uebernehmen"])
        self.tippen("f_name", "PersonY")
        self.b.fertig()
        auftrag = self.lt.gesendet[-1]
        self.assertEqual(("uebernehmen", "PersonY", 28), (auftrag["op"], auftrag["entwurf"]["name"],
                                                          auftrag["entwurf"]["alter"]))
        self.b.zurueck()                                                             # Ansehen → Varianten
        self.assertEqual(CQ.SEITEN.index("vorschlaege"), self.st["seite"])
        n = len(self.lt.gesendet)
        self.b.vorschlaegeHolen()                                                    # 🔄 = neuer Zufall
        self.assertEqual(("zufall", n + 1), (self.lt.gesendet[-1]["op"], len(self.lt.gesendet)))
        self.b.zurueck()
        self.assertEqual(CQ.SEITEN.index("start"), self.st["seite"])

    def test_freier_weg(self):
        self.b.freiStarten()
        self.assertEqual(CQ.SEITEN.index("frei"), self.st["seite"])
        self.assertFalse(self.st["leiste_an"])
        self.assertFalse(self.st["rechts_an"])                                       # eigener Steckbrief auf der Seite
        self.tippen("frei_eingabe", "Sie hat pinke Locken und ist 24")
        self.b.freiSenden()
        auftrag = self.lt.gesendet[-1]
        self.assertEqual(("frei", 1, "Sie hat pinke Locken und ist 24"), (auftrag["op"], auftrag["nr"], auftrag["text"]))
        self.lt.ereignis.emit({"t": "frei", "nr": 1, "antwort": "Wie süß! 💖",
                               "aenderungen": {"geschlecht": "w", "alter": 24, "aussehen": FREI["aussehen"]}})
        self.assertEqual((1, "24", FREI["aussehen"]), (self.st["frei_geschlecht"], self.b.texte["frei_alter"],
                                                       self.qml_feld("frei_aussehen").property("text")))
        self.tippen("frei_wesen", FREI["wesen"])                                     # selbst ergänzt
        self.tippen("frei_eingabe", "und sie mag Regen")
        self.b.freiSenden()
        self.assertEqual(FREI["wesen"], self.lt.gesendet[-1]["stand"]["wesen"])
        self.assertEqual(2, len(self.lt.gesendet[-1]["verlauf"]))
        self.lt.ereignis.emit({"t": "frei", "nr": 2, "antwort": "Regen!", "aenderungen": {"eigenheiten": "liebt Regen"}})
        self.b.freiZurueck()
        self.assertEqual("", self.b.texte["frei_eigenheiten"])
        self.assertEqual(FREI["wesen"], self.b.texte["frei_wesen"])                  # eigene Eingabe bleibt
        self.b.freiGeschlecht(2)
        self.assertEqual("m", self.b.frei_geschlecht)
        self.b.freiGeschlecht(1)
        self.b.vorschlaegeHolen()
        auftrag = self.lt.gesendet[-1]
        self.assertEqual(("vorschlaege", "w", 24, FREI["aussehen"]),
                         (auftrag["op"], auftrag["geschlecht"], auftrag["alter"], auftrag["frei"]["aussehen"]))
        self._vorschlaege(nr=1, frei=FREI)
        self.b.vorschlagAnsehen(0)
        self.assertFalse(self.st["aussehen_k_an"])                                   # frei: im Steckbrief ändern
        self.b.fertig()
        self.assertEqual(CQ.SEITEN.index("namen"), self.st["seite"])
        self.b.namenFertig()
        self.assertEqual(FREI, self.lt.gesendet[-1]["entwurf"]["frei"])
        self.b.zeigen("vorschlaege")
        self.b.zurueck()
        self.assertEqual(CQ.SEITEN.index("frei"), self.st["seite"])

    def test_status_fehler_und_trennung(self):
        self.b.ansehen({**VORSCHLAEGE[0]}, "", "vorschlaege")
        self.b.verbessern("wesen")
        self.lt.ereignis.emit({"t": "fehler", "text": "KI aus"})
        self.assertEqual(([], "fehler", False), (self.st["funken_aus"], self.st["status_farbe"], self.st["laeuft"]))
        self.lt.ereignis.emit({"t": "status", "text": "malt …", "laeuft": True})
        self.assertTrue(self.st["laeuft"])
        self.assertFalse(self.st["eig_weiter_an"])
        self.lt.getrennt.emit()
        self.assertIn("getrennt", self.st["status"])

    def test_vorne_holt_fenster_und_liste(self):
        with mock.patch.object(self.f, "nach_vorn") as vorn:
            self.lt.ereignis.emit({"t": "vorne"})
        vorn.assert_called_once()
        self.assertEqual({"op": "liste"}, self.lt.gesendet[-1])


if __name__ == "__main__":
    unittest.main()
