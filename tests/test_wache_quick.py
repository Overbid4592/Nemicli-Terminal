"""Wache-Fenster in Qt Quick: Ansichten, Brücke (Klicks -> Aufträge, Ereignisse -> Stand) und QML ohne Warnung."""
import os
import sys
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
        self.assertEqual(s["kacheln"], [{"titel": "Ort", "wert": "unbekannt", "farbe": "warn"}])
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
        self.b.leisteWahl(1)
        self.assertEqual(self.f.gesendet[-1], {"op": "filtern", "filter": "alle", "suche": ""})
        self.assertEqual(self.b.zustand["liste_titel"], "ALLE ALARME · NACH PROGRAMM")
        self.b.suchen("pwsh")
        self.assertEqual(self.f.gesendet[-1]["suche"], "pwsh")
        self.b.leisteWahl(2)
        self.assertEqual((self.f.gesendet[-1], self.b.zustand["seite"]), ({"op": "lage"}, 1))
        self.b.liste_setzen(ALARME)
        self.b.gruppeKlick(".git-credentials")
        self.assertEqual(self.f.gesendet[-1], {"op": "steckbrief", "id": "a2"})
        self.assertEqual(self.b.zustand["seite"], 1)               # Gruppenklick wechselt die Seite nicht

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
            for nr in (2, 3, 0):
                f.bruecke.leisteWahl(nr)
                APP.processEvents()
            self.assertEqual(f.warnungen, [])
            wurzel = f.ansicht.rootObject()
            self.assertTrue(wurzel.property("hatSteckbrief"))
        finally:
            f.close()
            f.deleteLater()

    def test_leiste_folgt_der_bruecke(self):
        # Die Leiste meldet Klicks nur; die Markierung kommt per Bindung aus dem Zustand der Brücke.
        quelle = (WQ.quickbasis.qml_ordner() / "Nemi" / "Leiste.qml").read_text(encoding="utf-8")
        self.assertNotRegex(quelle, r"leiste\.aktuell\s*=(?!=)")       # Zuweisung, nicht Vergleich ===
        f = WQ.WacheQuickFenster()
        try:
            from PySide6.QtCore import QObject
            leiste = f.ansicht.rootObject().findChild(QObject, "leiste")
            self.assertIsNotNone(leiste)
            for nr in (2, 0, 3):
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
