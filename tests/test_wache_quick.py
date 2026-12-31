"""Wache-Fenster in Qt Quick: Ansichten, Brücke (Klicks -> Aufträge, Ereignisse -> Stand) und QML ohne Warnung."""
import os
import sys
import time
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
from PySide6.QtWidgets import QApplication                 # noqa: E402

import wache_quick as WQ                                  # noqa: E402

APP = QApplication.instance() or QApplication([])

ALARME = [
    {"id": "a1", "programm": "pwsh.exe", "titel": "Verdächtige Kommandozeile", "zeit": "30.11. 08:24", "regel": "R001",
     "art": "harmlos", "anzahl": 21},
    {"id": "a2", "programm": ".git-credentials", "titel": "KI greift auf Geheimnisse zu", "zeit": "30.11. 08:18",
     "regel": "R019", "art": "offen"},
    {"id": "a4", "programm": "PWSH.exe", "titel": "Zweiter", "zeit": "30.11. 07:00", "regel": "R001", "art": "echt"},
]


class FalschesFenster:
    def __init__(self, ja=True, eingabe="Confirm01012026"):
        self.gesendet, self.ja, self.eingabe = [], ja, eingabe
        self.nemi = mock.Mock()
        self.vorne = mock.Mock()

    def senden(self, auftrag):
        self.gesendet.append(auftrag)

    def frage(self, _titel, _text):
        return self.ja

    def bestaetigung(self, _art):
        return self.eingabe


class Ansichten(unittest.TestCase):
    def test_lage(self):
        v = WQ.lage_ansicht({"zahl": {"echt": 2, "aktiv": 5}, "wache": "laeuft", "heute": {"ereignisse": 11190}})
        self.assertEqual((v["schild_farbe"], v["schild_zeichen"]), ("fehler", "2"))
        self.assertIn("2 echte Auffälligkeiten", v["titel"])
        self.assertIn("11.190", v["zahlen"])
        self.assertEqual(v["chips"][0]["text"], "Aktiv 5")
        self.assertEqual(WQ.lage_ansicht({"warten": 1})["titel"], "1 Alarm wartet auf dich")
        self.assertEqual(WQ.lage_ansicht({})["titel"], "Alles ruhig")
        bereit = WQ.lage_ansicht({"vorpruefer": {"schritt": "modell", "urteile": 50, "noetig": 40}})
        self.assertTrue(bereit["vp_hinweis"])

    def test_seiten_aus_schaltern(self):
        v = WQ.lage_ansicht({"warten": 2, "vorpruefer": {"schritt": "bereit"},
                             "schalter": {"netz": True, "netz_still": True, "dl": False, "kugel": False}})
        schutz = {k["schluessel"]: k for k in v["schutz"]}
        self.assertEqual(schutz["programme"]["stand"], "immer an")
        self.assertEqual(schutz["netz"]["stand"], "läuft still mit – meldet noch nicht")
        self.assertEqual((schutz["dl"]["an"], schutz["dl"]["stand"]), (False, "aus"))
        self.assertEqual(schutz["vorpruefer"]["ziel"], "vorpruefer")
        self.assertEqual(v["kacheln"][0]["wert"], "2 warten")
        self.assertEqual(v["einstellungen"][0], {"schalter": "kugel", "titel": "Schwebekugel auf dem Desktop",
                                                 "text": WQ.EINSTELL_SCHALTER[0][2], "an": False})
        self.assertTrue(all(g["titel"] for g in v["schutz_ghosts"] + v["werkzeug_ghosts"] + v["einstell_ghosts"]))
        from wache import justierung as J
        self.assertTrue({k[4] for k in WQ.SCHUTZ if k[4]} <= set(J.SCHALTER))

    def test_ordnerwache_ansicht(self):
        liste = [{"id": "o1", "pfad": "D:\\x\\Dokumente", "name": "Dokumente", "an": True},
                 {"id": "o2", "pfad": "D:\\x\\Fotos", "name": "Fotos", "an": False}]
        stand = {"aktiv": True, "ordner": {"o1": {"status": "bewacht", "dateien": 1200}}}
        q = [{"id": "q1", "art": "geloescht", "zustand": "offen", "rel": "a\\b.txt", "hinweis": "Keine Kopie im Tresor"},
             {"id": "q2", "art": "neu", "zustand": "bleibt", "rel": "c.exe"},
             {"id": "q3", "art": "geaendert", "zustand": "uebernommen", "rel": "d.txt"}]
        v = WQ.ordnerwache_ansicht(liste, stand, q, True)
        self.assertEqual([o["status"] for o in v["ordner"]], ["🟢 bewacht", "⚪ aus"])
        self.assertIn("1.200 Dateien", v["ordner"][0]["unter"])
        self.assertEqual(v["offen"], 1)
        e1, e2, e3 = v["eintraege"]
        self.assertEqual([k["art"] for k in e1["knoepfe"]], ["uebernehmen"])          # ohne Kopie kein Zurückholen
        self.assertEqual([k["art"] for k in e2["knoepfe"]], ["uebernehmen"])          # „Drin lassen“ schon gewählt
        self.assertEqual((e3["knoepfe"], e3["text"]), ([], "✅ übernommen"))
        self.assertEqual(v["kacheln"][1]["wert"], "1 warten auf dich")
        aus = WQ.ordnerwache_ansicht(liste, stand, [], False)
        self.assertTrue(aus["hinweis"])
        self.assertTrue(all(o["farbe"] == "fehler" for o in aus["ordner"]))

    def test_gruppen_nach_programm_und_stufe(self):
        g = WQ.gruppen_ansicht(ALARME, {"pwsh.exe"}, "a4")
        self.assertEqual([x["name"] for x in g], ["pwsh.exe", ".git-credentials"])
        pwsh = g[0]
        self.assertEqual(pwsh["anzahl"], "22")                     # 21 + 1
        self.assertEqual(pwsh["stufe"], "fehler")                  # schlimmster Stand: echt
        self.assertTrue(pwsh["aktiv"])
        self.assertEqual([z["id"] for z in pwsh["zeilen"]], ["a1", "a4"])
        self.assertIn("×21", pwsh["zeilen"][0]["titel"])
        self.assertEqual(g[1]["zeilen"], [])                       # zugeklappt
        self.assertEqual(g[1]["zeichen"], "G")                     # erster Buchstabe, nicht der Punkt

    def test_steckbrief(self):
        a = {**ALARME[1], "satz": "Satz", "kacheln": [("Ort", "unbekannt", "warn")], "felder": [("Prozess", "x")],
             "regel_text": "Text", "signatur": "signiert: Beispiel", "aufgabe": "\\Aufgabe", "aufgabe_zustand": "Bereit",
             "verlauf": [ALARME[0]], "status": "offen"}
        s = WQ.steckbrief_ansicht(a, {"id": "a2", "urteil": "harmlos", "grund": "weil"})
        self.assertEqual(s["kacheln"], [{"titel": "Ort", "wert": "unbekannt", "farbe": "warn", "zusatz": ""}])
        self.assertEqual(s["belege"][-1], ["Regel", "R019 – Text"])
        self.assertEqual(s["signatur"]["farbe"], "ok")
        self.assertEqual([k["art"] for k in s["aufgabe"]["knoepfe"]], ["deaktivieren", "loeschen"])
        self.assertIn("übernehmen", s["vorschlag"]["ja"])
        self.assertEqual(s["reiter"][1], "Verlauf dieses Programms (1)")
        self.assertNotIn("erledigt", [u["wert"] for u in s["urteile"]])
        self.assertIsNone(WQ.steckbrief_ansicht(a, {"id": "anderer"})["vorschlag"])

    def test_vorpruefer_und_modelle(self):
        v = WQ.vorpruefer_ansicht({"schritt": "lernen"}, laedt=False)
        self.assertEqual([s["stand"] for s in v["schritte"]], ["fertig", "fertig", "jetzt", "spaeter"])
        self.assertTrue(v["knopf_an"])
        self.assertFalse(WQ.vorpruefer_ansicht({"schritt": "lernen"}, laedt=True)["knopf_an"])
        eintraege, i = WQ.modell_ansicht({"aktiv": "x", "auswahl": ["a", "b"], "gewaehlt": "b"})
        self.assertEqual((len(eintraege), i), (3, 2))


class Bruecke(unittest.TestCase):
    def setUp(self):
        self.f = FalschesFenster()
        self.b = WQ.Bruecke(self.f)

    def test_klicks_werden_auftraege(self):
        self.assertEqual((self.b.zustand["leiste"], self.b.zustand["seite"]), (WQ.UEBERSICHT, 3))
        self.b.oeffnen("verlauf")
        self.assertEqual(self.f.gesendet[-1], {"op": "filtern", "filter": "alle", "suche": ""})
        self.assertEqual((self.b.zustand["leiste"], self.b.zustand["seite"]), (WQ.ALARME, 0))
        self.assertEqual(self.b.zustand["liste_titel"], "ALLE ALARME · NACH PROGRAMM")
        self.b.suchen("pwsh")
        self.assertEqual(self.f.gesendet[-1]["suche"], "pwsh")
        self.b.leisteWahl(WQ.SCHUTZ_LEISTE)
        self.assertEqual((self.f.gesendet[-1], self.b.zustand["seite"]), ({"op": "lage"}, 4))
        self.b.oeffnen("vorpruefer")
        self.assertEqual((self.b.zustand["leiste"], self.b.zustand["seite"]), (WQ.WERKZEUGE, 1))
        self.b.oeffnen("zuruecksetzen")
        self.assertEqual(self.b.zustand["seite"], 2)
        self.b.schalten("netz", False)
        self.assertEqual(self.f.gesendet[-1], {"op": "schalter", "was": "netz", "an": False})
        self.b.leisteWahl(WQ.ALARME)
        self.assertEqual(self.f.gesendet[-1]["op"], "filtern")
        self.b.liste_setzen(ALARME)
        self.b.gruppeKlick(".git-credentials")
        self.assertEqual(self.f.gesendet[-1], {"op": "steckbrief", "id": "a2"})
        self.assertEqual(self.b.zustand["seite"], 0)               # Gruppenklick wechselt die Seite nicht

    def test_steckbrief_urteil_und_vorschlag(self):
        self.b.liste_setzen(ALARME)
        self.b.waehlen("a2")
        self.b.ereignis({"t": "steckbrief", "alarm": {**ALARME[1], "exe": "C:\\x.exe"}})
        self.assertEqual(self.b.steckbrief["name"], ".git-credentials")
        self.b.urteilen("harmlos", "weil", "Git")
        self.assertEqual(self.f.gesendet[-1], {"op": "urteilen", "id": "a2", "urteil": "harmlos", "grund": "weil",
                                               "bezeichnung": "Git"})
        self.b.ereignis({"t": "vorschlag", "id": "a2", "urteil": "echt", "grund": "g"})
        self.assertIsNotNone(self.b.steckbrief["vorschlag"])
        self.b.vorschlagUebernehmen()
        self.assertEqual(self.f.gesendet[-1]["urteil"], "echt")
        self.b.ordnerZeigen()
        self.assertEqual(self.f.gesendet[-1], {"op": "ordner", "id": "a2"})
        self.b.ereignis({"t": "geurteilt", "ok": True, "text": "gespeichert"})
        self.assertEqual(self.b.zustand["meldung"], "✅ gespeichert")

    def test_rueckfragen_entscheiden(self):
        self.b.liste_setzen(ALARME)
        self.b.waehlen("a2")
        self.b.ereignis({"t": "steckbrief", "alarm": ALARME[1]})
        self.f.ja = False
        self.b.loeschen()
        self.assertNotEqual(self.f.gesendet[-1].get("op"), "loeschen")
        self.f.ja = True
        self.b.loeschen()
        self.assertEqual(self.f.gesendet[-1], {"op": "loeschen", "id": "a2"})
        self.b.ereignis({"t": "geloescht", "ok": True, "id": "a2", "text": "weg"})
        self.assertEqual((self.b.steckbrief, self.b.gewaehlt), ({}, ""))

    def test_zuruecksetzen_nur_mit_bestaetigung(self):
        self.f.eingabe = None
        self.b.zuruecksetzen("voll")
        self.assertEqual(self.f.gesendet, [])
        self.f.eingabe = "Confirm30112026"
        self.b.zuruecksetzen("voll")
        self.assertEqual(self.f.gesendet[-1], {"op": "zuruecksetzen", "art": "voll", "bestaetigung": "Confirm30112026"})
        self.assertFalse(self.b.zustand["rs_an"])
        self.b.ereignis({"t": "zurueckgesetzt", "ok": True, "text": "fertig"})
        self.assertTrue(self.b.zustand["rs_an"])

    def test_vorpruefer_einrichten(self):
        self.b.vp_setzen({"schritt": "aus"})
        self.b.einrichten()
        self.assertEqual(self.f.gesendet[-1], {"op": "einrichten"})
        self.b.ereignis({"t": "einrichtung", "phase": "lade", "prozent": 40, "text": "lädt"})
        self.assertTrue(self.b.zustand["vp_laedt"])
        self.assertIn("40 %", self.b.zustand["vp_meldung"])

    def test_nemi_und_modell(self):
        self.b.ereignis({"t": "antwort", "id": 3, "text": "hallo"})
        self.f.nemi.antwort.assert_called_once_with(3, "hallo")
        self.b.auftrag(0)
        self.f.nemi.fragen.assert_called_once()
        self.b.ereignis({"t": "modell", "aktiv": "x", "auswahl": ["m1"]})
        self.b.modellWaehlen(1)
        self.assertEqual(self.f.gesendet[-1], {"op": "modell", "ref": "m1"})
        self.b.ereignis({"t": "vorne"})
        self.f.vorne.assert_called_once()

    def test_ordnerwache_klicks(self):
        OW = mock.Mock()
        OW.ordner_hinzufuegen.return_value = (True, "eingelesen")
        OW.dienst_laeuft.return_value = True
        OW.liste.return_value = [{"id": "o1", "pfad": "D:\\x", "name": "x"}]
        OW.stand.return_value, OW.eintraege.return_value = {}, []
        self.f.ordner_waehlen = mock.Mock(return_value="D:\\x")
        self.f.text_fragen = mock.Mock(return_value="Neu")
        with mock.patch.dict(sys.modules, {"wache.ordnerwache": OW}), mock.patch("wache.ordnerwache", OW, create=True):
            self.b.oeffnen("quarantaene")
            self.assertEqual((self.b.zustand["leiste"], self.b.zustand["seite"], self.b.zustand["ow_reiter"]),
                             (WQ.WERKZEUGE, 7, 1))
            self.b.owHinzufuegen()
            OW.ordner_hinzufuegen.assert_called_once_with("D:\\x")
            self.assertEqual(self.b.zustand["ow_meldung"], "✅ eingelesen")
            self.b.owUmbenennen("o1")
            OW.ordner_umbenennen.assert_called_once_with("o1", "Neu")
            self.f.ja = False
            self.b.owEntfernen("o1")
            OW.ordner_entfernen.assert_not_called()
            self.f.ja = True
            self.b.owEntfernen("o1")
            OW.ordner_entfernen.assert_called_once_with("o1")
            self.b.owAuftrag("q1", "zurueck")
            OW.auftrag.assert_called_once_with("q1", "zurueck")
            OW.dienst_laeuft.return_value = False
            self.b.owAuftrag("q1", "bleibt")
            self.assertEqual(OW.auftrag.call_count, 1)
            self.assertIn("läuft gerade nicht", self.b.zustand["ow_meldung"])
        self.assertEqual(self.f.gesendet, [])                      # nichts davon läuft über NemiCLI

    def test_gruppen_bleiben_beim_waehlen_erhalten(self):
        self.b.liste_setzen(ALARME)
        modell = self.b.gruppenModell
        resets = []
        modell.modelReset.connect(lambda: resets.append(1))
        self.b.waehlen("a2")                                       # nur aktiv/offen ändern sich
        self.assertEqual(resets, [])
        self.b.liste_setzen(ALARME[:1])                            # andere Gruppen -> neu
        self.assertEqual(resets, [1])


class Fenster(unittest.TestCase):
    def test_qml_laedt_ohne_warnung_und_zeigt_daten(self):
        f = WQ.WacheQuickFenster()
        try:
            self.assertEqual(f.warnungen, [])
            f.bruecke.ereignis({"t": "lage", "zahl": {"aktiv": 1}, "wache": "laeuft"})
            f.bruecke.liste_setzen(ALARME)
            f.bruecke.waehlen("a2")
            f.bruecke.ereignis({"t": "steckbrief", "alarm": {**ALARME[1], "satz": "Satz", "felder": [("A", "B")]}})
            for nr in (1, 2, 3, 4, 0):
                f.bruecke.leisteWahl(nr)
                APP.processEvents()
            self.assertEqual(f.warnungen, [])
            wurzel = f.ansicht.rootObject()
            self.assertTrue(wurzel.property("hatSteckbrief"))
        finally:
            f.close()
            f.deleteLater()

    def test_balken_bleiben_beim_oeffnen_in_ihrer_karte(self):
        def balken(o):
            for c in o.childItems():
                if c.property("radius") == 3 and c.x() == 3 and c.metaObject().className().startswith("QQuickRectangle"):
                    yield c.height()
                yield from balken(c)
        f = WQ.WacheQuickFenster()
        try:
            f.show()
            APP.processEvents()
            for faktor in (9, 1):                                       # erst viele, dann wenige Alarme
                f.bruecke.ereignis({"t": "lage", "verlauf": [{"tag": str(i), "alle": 40 + i * faktor} for i in range(14)]})
                ende, hoehen = time.time() + 0.8, []
                while time.time() < ende:
                    hoehen += balken(f.ansicht.rootObject())
                    APP.processEvents()
                    time.sleep(0.01)
                self.assertGreater(len(hoehen), 14)
                self.assertLessEqual(max(hoehen), 70.5)
                self.assertGreaterEqual(min(hoehen), 0)
            self.assertEqual(f.warnungen, [])
        finally:
            f.close()
            f.deleteLater()

    def test_verlauf_anteile(self):
        self.assertEqual([], WQ.verlauf_ansicht(None))
        self.assertEqual([0, 0], [t["anteil"] for t in WQ.verlauf_ansicht([{"alle": 0}, {}])])
        self.assertEqual([0.5, 1], [t["anteil"] for t in WQ.verlauf_ansicht([{"alle": 5}, {"alle": 10}])])

    def test_grund_ist_nie_weiss_und_leere_liste_steht_nur_einmal(self):
        f = WQ.WacheQuickFenster()
        try:
            self.assertEqual(WQ.FARBE["grund"].lower(), f.ansicht.quickWindow().color().name().lower())
            f.bruecke.liste_setzen([])
            z = f.bruecke._zustand
            self.assertTrue(z["liste_leer"] and z["leer"])
            self.assertNotEqual(z["liste_leer"], z["leer"])
        finally:
            f.close()
            f.deleteLater()

    def test_leiste_folgt_der_bruecke(self):
        # Die Leiste meldet Klicks nur; die Markierung kommt per Bindung aus dem Zustand der Brücke.
        for datei in ("Nemi/Leiste.qml", "WacheFenster.qml"):
            quelle = (WQ.quickbasis.qml_ordner() / datei).read_text(encoding="utf-8")
            self.assertNotRegex(quelle, r"leiste\.aktuell\s*=(?!=)")   # Zuweisung, nicht Vergleich ===
        f = WQ.WacheQuickFenster()
        try:
            from PySide6.QtCore import QObject
            leiste = f.ansicht.rootObject().findChild(QObject, "leiste")
            self.assertIsNotNone(leiste)
            for nr in (2, 0, 4):
                f.bruecke.leisteWahl(nr)
                APP.processEvents()
                self.assertEqual(leiste.property("aktuell"), nr)
        finally:
            f.close()
            f.deleteLater()

    def test_starten_faellt_auf_altes_fenster_zurueck(self):
        kaputt = mock.Mock(warnungen=["QML kaputt"])
        with mock.patch.object(WQ, "WacheQuickFenster", return_value=kaputt), \
                mock.patch.object(WQ.WF, "WacheFenster") as alt, mock.patch.object(WQ.WF, "_leitung", return_value=None), \
                mock.patch.object(WQ, "app_vorbereiten") as app, mock.patch.object(WQ, "_dunkler_rahmen"):
            app.return_value.exec.return_value = 0
            self.assertEqual(WQ.starten(), 0)
        alt.assert_called_once_with(None)
        kaputt.verbinden.assert_not_called()


def tearDownModule():
    qt_testhilfe.aufraeumen()


if __name__ == "__main__":
    unittest.main()
