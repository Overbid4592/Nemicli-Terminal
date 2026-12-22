"""Randleiste und Auge der Kugel: Andocken, gewählter Bereich, Schutz vor und nach jedem Foto, rotes Zeichen."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

WURZEL = Path(__file__).resolve().parents[1]
for _d in ("tests", "core", "engines", "tools", "ui"):
    sys.path.insert(0, str(WURZEL / _d))

import test_kugel_lebendig as TL  # noqa: E402
from wache import auge as A  # noqa: E402
from wache import lebendig as L  # noqa: E402

LAGE = (100, 100, 1100, 700)


def fenster(titel="Beispielseite", exe=r"C:\Programme\chrome.exe", lage=LAGE):
    return {"hwnd": 7, "titel": titel, "exe": exe, "klasse": "X", "lage": lage, "werkzeug": False}


class Einordnen(unittest.TestCase):
    def test_heikle_fenster(self):
        for titel, grund in (("Meine Sparkasse – Übersicht", "Banking"), ("Onlinebanking", "Banking"),
                             ("Kontostand", "Banking"), ("PayPal: Übersicht", "Bezahlen"),
                             ("Zur Kasse – Laden", "Bezahlen"), ("Anmelden – Forum", "Anmelden oder Passwort"),
                             ("Passwort ändern", "Anmelden oder Passwort"), ("Sign in to Example", "Anmelden oder Passwort"),
                             ("Neuer Tab - InPrivate", "privates Fenster"), ("Seite (Inkognito)", "privates Fenster")):
            self.assertEqual(grund, A.heikel("chrome.exe", titel), titel)
        self.assertTrue(A.heikel(r"C:\x\KeePassXC.exe", "Datei"))

    def test_harmlose_fenster(self):
        for titel in ("Katzenvideo – YouTube", "Datenbank-Entwurf", "main.py – Editor", "Parkbank bauen", "Rezept"):
            self.assertEqual("", A.heikel("chrome.exe", titel), titel)

    def test_unbekannt_ist_tabu(self):
        self.assertTrue(A.heikel("", "Seite"))
        self.assertTrue(A.heikel("chrome.exe", " "))

    def test_zaehler_im_titel_ist_keine_neue_seite(self):
        self.assertEqual(A.seite("Video"), A.seite("(3) Video"))
        self.assertNotEqual(A.seite("Video"), A.seite("Anderes"))


class Augentest(unittest.TestCase):
    def setUp(self):
        self.jetzt = fenster()
        self.zu, self.feld = False, False
        for name, wert in (("info", lambda h: self.jetzt), ("verdeckt", lambda *a: self.zu),
                           ("passwortfeld", lambda: self.feld)):
            p = patch.object(A, name, wert); p.start(); self.addCleanup(p.stop)
        self.a = A.Auge()

    def test_zu_nach_dem_start(self):
        self.assertFalse(self.a.offen)
        self.assertEqual("zu", self.a.pruefen(set())[0])

    def test_stufen_und_mitwandern(self):
        self.assertEqual("", self.a.oeffnen(fenster()))
        self.assertEqual(LAGE, self.a.bereich())
        self.a.weiter()
        self.assertEqual((600, 100, 1100, 700), self.a.bereich())
        self.jetzt = fenster(lage=(0, 0, 1000, 600))
        self.assertEqual((500, 0, 1000, 600), self.a.bereich())
        self.a.weiter()
        self.assertEqual((0, 0, 500, 600), self.a.bereich())

    def test_eigener_bereich_bleibt_im_fenster(self):
        self.assertEqual("", self.a.oeffnen(fenster(), (0, 0, 400, 300)))
        self.assertEqual((100, 100, 400, 300), self.a.bereich())
        self.assertIn("klein", self.a.oeffnen(fenster(), (100, 100, 120, 120)))
        self.assertFalse(self.a.offen)

    def test_oeffnet_nicht_bei_heiklem(self):
        self.assertIn("Banking", self.a.oeffnen(fenster("Onlinebanking")))
        self.feld = True
        self.assertIn("Passwort", self.a.oeffnen(fenster()))
        self.assertFalse(self.a.offen)

    def test_geht_zu(self):
        for neu, grund in ((fenster("Onlinebanking"), "Banking"), (fenster("Andere Seite"), "andere Seite"),
                           (fenster(exe="fremd.exe"), "anderes Programm")):
            self.jetzt = fenster()
            self.a.oeffnen(fenster())
            self.assertEqual("frei", self.a.pruefen(set())[0])
            self.jetzt = neu
            self.assertEqual(("zu", grund), self.a.pruefen(set()))

    def test_verdeckt_erst_warten_dann_zu(self):
        self.a.oeffnen(fenster())
        self.zu = True
        self.assertEqual("warten", self.a.pruefen(set(), 100.0)[0])
        self.assertEqual("zu", self.a.pruefen(set(), 100.0 + A.VERDECKT_ZU_S)[0])
        self.jetzt = None                                              # minimiert oder geschlossen
        self.assertEqual("zu", self.a.pruefen(set(), 200.0)[0])

    def test_gleiches_bild_ist_nichts_neues(self):
        self.assertTrue(self.a.neu(bytes(576)))
        self.assertFalse(self.a.neu(bytes(576)))
        self.assertTrue(self.a.neu(bytes([90]) * 576))


class _Basis(unittest.TestCase):
    """Aufbau wie in test_kugel_lebendig, ohne dessen Tests noch einmal laufen zu lassen."""

    def setUp(self):
        spender = next(k for k in vars(TL).values() if isinstance(k, type) and hasattr(k, "warten") and hasattr(k, "bild"))
        self.bild = spender.bild.__get__(self)
        self.warten = spender.warten.__get__(self)
        spender.setUp(self)


class Andocken(_Basis):
    def an_den_rand(self, seite):
        f = self.k.fenster
        g = self.K._schirm(f.geometry().center())
        f.move({"links": g.left() - 10, "rechts": g.right() - f.width() + 12, "oben": 300}[seite],
               g.top() - 10 if seite == "oben" else 200)
        return f, g

    def test_alle_drei_raender(self):
        for seite in ("links", "rechts", "oben"):
            f, g = self.an_den_rand(seite)
            self.assertEqual(seite, f.rand_treffer())
            f.andocken(seite, animiert=False)
            self.assertTrue(g.contains(f.geometry()), seite)
            self.assertEqual(seite == "oben", f.width() > f.height())
            for k in f.knoepfe.values():
                self.assertTrue(f.rect().contains(k.geometry()))
                self.assertFalse(k.isHidden())
            f.abloesen()
            self.assertEqual(f.width(), f.height())
            self.assertEqual(self.K.GROESSE, f.groesse)
            self.assertTrue(all(k.isHidden() for k in f.knoepfe.values()))

    def test_mitten_im_bild_kein_andocken(self):
        self.k.fenster.move(300, 200)
        self.assertEqual("", self.k.fenster.rand_treffer())

    def test_lage_ueberlebt_den_neustart(self):
        f, _ = self.an_den_rand("rechts")
        f.andocken("rechts", animiert=False)
        self.k._lage_speichern()
        self.assertEqual("rechts", json.loads(self.K.LAGE_DATEI.read_text(encoding="utf-8"))["rand"])
        stelle = f.geometry()
        f.abloesen()
        f.move(300, 200)
        self.k._rand_laden()
        self.assertEqual(stelle, f.geometry())

    def test_groesse_gilt_erst_nach_dem_abloesen(self):
        f, _ = self.an_den_rand("links")
        f.andocken("links", animiert=False)
        f.groesse_setzen(90)
        self.assertEqual(self.K.RAND_KOPF, f.groesse)
        f.abloesen()
        self.assertEqual(90, f.groesse)

    def test_fenster_oeffnen_neben_der_leiste(self):
        for seite in ("links", "rechts", "oben"):
            f, g = self.an_den_rand(seite)
            f.andocken(seite, animiert=False)
            self.k.blase("Hallo", 5)
            self.assertFalse(self.k._blase.geometry().intersects(f.geometry()), seite)
            p = self.k._neben_leiste(380, 58, 200)
            self.assertFalse(self.K.QRect(p.x(), p.y(), 380, 58).intersects(f.geometry()), seite)
            f.abloesen()


    def test_blase_deckt_das_schreibfeld_nie_zu(self):
        f, g = self.k.fenster, self.K._schirm(self.k.fenster.geometry().center())
        lang = "Eine längere Antwort mit vielen Worten. " * 9
        for seite in ("links", "rechts", "oben", ""):
            for stelle in (120, g.height() // 2, g.height() - 120):
                f.abloesen()
                f.move({"links": 0, "rechts": g.right() - f.width(), "oben": 300, "": 300}[seite],
                       0 if seite == "oben" else stelle)
                if seite:
                    f.andocken(seite, animiert=False)
                for zuerst in ("feld", "blase"):
                    self.k._blase_weg()
                    self.k._feld_weg()
                    self.k._gezeigt = True
                    if zuerst == "blase":
                        self.k.blase(lang, 30)
                    self.k._feld_zeigen(aktiv=False)
                    if zuerst == "feld":
                        self.k.blase(lang, 30)
                    b, feld = self.k._blase.geometry(), self.k._feld.geometry()
                    self.assertFalse(b.intersects(feld), (seite, stelle, zuerst, b, feld))
        self.k._feld_weg()


class Taetigkeit(_Basis):
    def test_anzeige_sagt_was_sie_tut(self):
        import taetigkeit as T
        self.assertEqual("denkt nach", T.aktuell())
        with T.waehrend("bild_malen"):
            self.assertEqual("malt gerade", T.aktuell())
            with T.waehrend("plan"):                                   # ohne eigenen Text: weiter das Malen
                self.assertEqual("malt gerade", T.aktuell())
            with T.waehrend(T.ALARME):
                self.assertIn("Alarme", T.aktuell())
        self.assertEqual("denkt nach", T.aktuell())

    def test_texte_gehoeren_zu_echten_werkzeugen(self):
        import actions
        import taetigkeit as T
        self.assertEqual(set(), set(T._TEXTE) - {T.ALARME} - set(actions.ACTIONS))

    def test_denkblase_und_vorrang(self):
        import taetigkeit as T
        self.k._gezeigt = True
        self.assertGreater(self.k.chat_ruhe_s(), 1000)
        self.k._beschaeftigt = self.k._antwortet = True
        self.assertEqual(0.0, self.k.chat_ruhe_s())
        self.k.blase("💭 denkt nach …", 300, titel="Test")
        with T.waehrend("bild_malen"):
            self.k._denkblase_auffrischen()
            self.assertEqual("💭 malt gerade …", self.k._blase.label.text())
        self.k._antwort("Fertig!", [])
        self.k._denkblase_auffrischen()
        self.assertEqual("Fertig!", self.k._blase.label.text())
        self.assertLess(self.k.chat_ruhe_s(), 5)


class Blicke(_Basis):
    def setUp(self):
        super().setUp()
        self.jetzt, self.felder = fenster(), [False, False]
        self.K.O.anwendung()

        def suchen(_hwnd, warten=0):
            return self.felder.pop(0)
        for name, wert in (("info", lambda h: self.jetzt), ("verdeckt", lambda *a: False),
                           ("passwortfeld", lambda: False), ("ziel_fenster", lambda *a: self.jetzt),
                           ("passwort_im_fenster", suchen)):
            p = patch.object(A, name, wert); p.start(); self.addCleanup(p.stop)
        self.aufnahmen = 0

        def foto():
            from PySide6.QtGui import QColor, QImage
            self.aufnahmen += 1
            b = QImage(320, 180, QImage.Format.Format_RGB32); b.fill(QColor(90, 140, 60))
            return b
        p = patch.object(self.k, "_bereich_foto", foto); p.start(); self.addCleanup(p.stop)
        self.addCleanup(self.k._auge_schliessen)

    def oeffnen(self):
        self.k._randknopf("auge")
        self.k._auge.naechster = 0
        self.k._blase_weg()

    def ruhe(self):
        self.warten(lambda: not self.k._beschaeftigt)

    def test_blick_mit_zeichen_und_geloeschtem_foto(self):
        self.oeffnen()
        self.assertTrue(self.k._zeichen.isVisible())
        self.k._auge_pruefen(self.lage)
        self.assertTrue(self.warten(lambda: self.k._blase is not None))
        text, pfad, da = self.geschaut[0]
        self.assertTrue(text.startswith("[Auge") and da)
        self.assertFalse(Path(pfad).exists())
        self.assertGreater(self.k._zeichen._blitz, 0)
        self.k._randknopf("auge_zu")
        self.assertFalse(self.k._zeichen.isVisible())
        self.assertFalse(self.k._rahmen.isVisible())

    def test_passwortfeld_vor_dem_foto(self):
        self.felder = [True]
        self.oeffnen()
        self.k._auge_pruefen(self.lage)
        self.assertTrue(self.warten(lambda: not self.k._auge.offen))
        self.assertEqual((0, []), (self.aufnahmen, self.geschaut))

    def test_passwortfeld_nach_dem_foto(self):
        self.felder = [False, True]
        self.oeffnen()
        self.k._auge_pruefen(self.lage)
        self.assertTrue(self.warten(lambda: not self.k._auge.offen))
        self.ruhe()
        self.assertEqual((1, []), (self.aufnahmen, self.geschaut))
        self.assertFalse(self.k._beschaeftigt)

    def test_nicht_pruefbar_heisst_kein_foto(self):
        self.felder = [None] * A.UNGEPRUEFT_ZU
        self.oeffnen()
        for _ in range(A.UNGEPRUEFT_ZU):
            self.k._auge.naechster = 0
            self.k._auge_pruefen(self.lage)
            self.ruhe()
        self.assertFalse(self.k._auge.offen)
        self.assertEqual((0, []), (self.aufnahmen, self.geschaut))

    def test_schliessen_waehrend_der_pruefung(self):
        self.oeffnen()
        self.k._auge_pruefen(self.lage)
        self.k._randknopf("auge_zu")
        self.ruhe()
        self.assertEqual((0, []), (self.aufnahmen, self.geschaut))

    def test_seitenwechsel_waehrend_der_aufnahme(self):
        def foto():
            self.jetzt = fenster("Onlinebanking")
            return self.K.O.foto_aufnehmen()
        self.oeffnen()
        with patch.object(self.k, "_bereich_foto", foto):
            self.k._auge_pruefen(self.lage)
            self.ruhe()
        self.assertEqual([], self.geschaut)

    def test_zeichen_bleibt_ohne_rahmen(self):
        self.oeffnen()
        self.k._randknopf("rahmen")
        self.assertFalse(self.k._rahmen.isVisible())
        self.assertTrue(self.k._zeichen.isVisible())

    def test_zeichen_beim_zuschauen_im_spiel(self):
        self.k._gezeigt, self.k._spiel = True, "Beispielspiel"
        with patch.object(L, "zuschauen_an", return_value=True):
            self.k._zeichen_pruefen()
            self.assertTrue(self.k._zeichen.isVisible())
        with patch.object(L, "zuschauen_an", return_value=False):
            self.k._zeichen_pruefen()
            self.assertFalse(self.k._zeichen.isVisible())

    def test_auge_im_chatfenster(self):
        self.k._panel_oeffnen()
        p = self.k._panel
        self.assertEqual({"auge", "bereich", "rahmen"}, set(p.augen))
        p.augen["auge"].click()
        self.assertTrue(self.k._auge.offen and p.augen["auge"].an and self.k.fenster.knoepfe["auge"].an)
        p.eingabe.setPlainText("Moment")                               # Ungesendetes geht vor
        self.k._auge.naechster = 0
        self.k._auge_pruefen(self.lage)
        self.assertFalse(self.k._beschaeftigt)
        p.eingabe.clear()
        self.k._auge_pruefen(self.lage)
        self.assertTrue(self.warten(lambda: self.geschaut and not self.k._beschaeftigt))
        self.assertIn("Bosskampf", self.k._verlauf[-1]["text"])        # Antwort steht im Verlauf, nicht als Blase
        self.assertIsNone(self.k._blase)
        p.augen["auge"].lang.emit()
        self.assertFalse(self.k._auge.offen or p.augen["auge"].an)

    def test_text_bleibt_stehen_solange_sie_antwortet(self):
        self.k._panel_oeffnen()
        self.k._panel.eingabe.setPlainText("Moment")
        self.k._beschaeftigt = True
        self.k._senden_klick()
        self.assertEqual("Moment", self.k._panel.eingabe.toPlainText())
        self.k._beschaeftigt = False
        self.k._senden_klick()
        self.assertEqual("", self.k._panel.eingabe.toPlainText())
        self.ruhe()

    def test_chatfenster_weicht_beim_aufziehen(self):
        self.k._panel_oeffnen()
        self.k._panel.auge.emit("bereich")
        self.assertFalse(self.k._panel.isVisible())
        self.k._auswahl.abgebrochen.emit()
        self.assertTrue(self.k._panel.isVisible())

    def test_modell_ohne_augen_sagt_es(self):
        self.oeffnen()
        self.k._impuls_antwort(A.BLIND, [], "")
        self.assertFalse(self.k._auge.offen)
        self.assertIn("keine Bilder", self.k._blase.label.text())


@unittest.skipUnless(sys.platform == "win32", "nur Windows")
class Windowsabfrage(unittest.TestCase):
    def test_ungueltiges_fenster_ist_nicht_pruefbar(self):
        self.assertIsNone(A.passwort_im_fenster(1))
        self.assertIsNone(A.info(1))


if __name__ == "__main__":
    unittest.main()
