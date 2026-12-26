"""Desktop-Fenster wie ein Messenger: Antworten zum Anklicken, Hintergrund-Aufgaben mit Balken und Fertig-Meldung
samt Bildraster, Bilder der Persönlichkeiten, immer alle Werkzeuge."""
import os
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools", "engines", "ui"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import qt_testhilfe                                       # noqa: E402
from PySide6.QtCore import QObject, Signal                # noqa: E402
from PySide6.QtGui import QImage                          # noqa: E402
from PySide6.QtWidgets import QApplication                # noqa: E402

import antwortknoepfe as AK                               # noqa: E402
import gui_fenster as GF                                  # noqa: E402
import gui_quick as GQ                                    # noqa: E402
import hintergrund as H                                   # noqa: E402

APP = QApplication.instance() or QApplication([])
tearDownModule = qt_testhilfe.aufraeumen


class Leitung(QObject):
    ereignis = Signal(object)
    getrennt = Signal()

    def __init__(self):
        super().__init__()
        self.gesendet: list[dict] = []

    def senden(self, auftrag):
        self.gesendet.append(auftrag)


class Knoepfe(unittest.TestCase):
    def test_trennen(self):
        text, k = AK.trennen("Was magst du?\n[[Knöpfe: Tee | Kaffee | Tee | ]]")
        self.assertEqual(("Was magst du?", ["Tee", "Kaffee"]), (text, k))
        self.assertEqual(("ohne", []), AK.trennen("ohne"))
        self.assertEqual(3, len(AK.trennen("x [[Knoepfe: a|b|c|d]]")[1]))

    def test_halbe_zeile_beim_schreiben_unsichtbar(self):
        for teil in ("[", "[[", "[[Kn", "[[Knöpfe: Te", "[[ knoepfe: a | b"):
            self.assertEqual("Frage?", AK.ohne("Frage? " + teil))
        self.assertEqual("Liste [[1]] fertig", AK.ohne("Liste [[1]] fertig"))     # anderes bleibt


class Fenster(unittest.TestCase):
    def setUp(self):
        self.lt = Leitung()
        self.f = GQ.GuiQuick(self.lt)
        self.addCleanup(self.f.deleteLater)
        self.c = self.f.chat

    def test_eingabe_waechst_nach_oben(self):
        """Lange Nachricht: Die Eingabe wird höher, ihr unterer Rand bleibt stehen, der Chat rückt nach oben."""
        from PySide6.QtCore import QPoint
        self.f.resize(1200, 800)
        self.f.show()
        self.addCleanup(self.f.hide)
        self.f.ereignis({"t": "nutzer", "text": "hallo"})
        self.f.ereignis({"t": "answer", "delta": "Antwort " * 300})
        self.f.ereignis({"t": "answer_end"})
        e = self.c.eingabe

        def stand():
            for _ in range(6):
                APP.processEvents()
            return e.mapTo(self.f, QPoint(0, e.height())).y(), e.height(), e.parentWidget().height()
        unten, hoehe, _ = stand()
        e.feld.setPlainText("eine lange Zeile mit vielen Worten, damit sie umbricht " * 12)
        unten2, hoehe2, huelle2 = stand()
        self.assertGreater(hoehe2, hoehe)
        self.assertEqual((unten, hoehe2), (unten2, huelle2))

    def test_knopf_sendet_wie_getippt_und_verschwindet(self):
        self.f.ereignis({"t": "answer", "delta": "Lust auf Musik?\n[[Knöpfe: Ja | Lieber nicht]]"})
        self.f.ereignis({"t": "answer_end"})
        block = self.c.aktuell
        self.assertEqual("Lust auf Musik?", block.antwort)
        knoepfe = [block.knoepfe.itemAt(i).widget() for i in range(block.knoepfe.count())]
        knoepfe = [k for k in knoepfe if k is not None]
        self.assertEqual(["Ja", "Lieber nicht"], [k.text() for k in knoepfe])
        knoepfe[0].click()
        self.assertEqual("Ja", self.lt.gesendet[-1]["text"])
        self.assertTrue(block.knoepfe_w.isHidden())

    def test_neue_nachricht_nimmt_alte_knoepfe_weg(self):
        self.f.ereignis({"t": "answer", "delta": "Und?\n[[Knöpfe: A | B]]"})
        self.f.ereignis({"t": "answer_end"})
        block = self.c.aktuell
        self.f.ereignis({"t": "nutzer", "text": "selbst getippt"})
        self.assertTrue(block.knoepfe_w.isHidden())

    def test_aufgabe_mit_balken_und_bildraster(self):
        self.f.ereignis({"t": "aufgaben", "liste": [{"nr": 4, "symbol": "🎨", "titel": "Serie", "anteil": 0.3,
                                                     "stand": "3/10 · 40 s"}]})
        karte = self.c.aufgaben_karten[4]
        self.assertAlmostEqual(0.3, karte.anteil)
        self.assertIn("3/10", karte.text.text())
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ordner:   # QML hält Bilder offen
            pfade = []
            for i in range(7):
                p = Path(ordner) / f"b{i}.png"
                bild = QImage(40, 30, QImage.Format.Format_RGB32)
                bild.fill(0x336699)
                bild.save(str(p))
                pfade.append(str(p))
            vorher = self.c.liste.count()
            self.f.ereignis({"t": "aufgabe_fertig", "nr": 4, "titel": "Serie", "ok": True, "dauer": "7:24 min",
                             "ergebnis": "Fertig: " + ", ".join(pfade)})
            self.assertNotIn(4, self.c.aufgaben_karten)
            self.assertEqual(1.0, karte.anteil)
            self.assertIn("7:24 min", karte.text.text())
            self.assertEqual(vorher + 1, self.c.liste.count())                     # ein Raster, alle Bilder
            raster = self.c.liste.itemAt(self.c.liste.count() - 3).widget()
            self.assertEqual(7, len(raster.findChildren(GF.BildKachel)))

    def test_aufgabe_ohne_meldung_beendet(self):
        self.f.ereignis({"t": "aufgaben", "liste": [{"nr": 1, "titel": "Download", "anteil": None, "stand": "5 s"}]})
        karte = self.c.aufgaben_karten[1]
        self.f.ereignis({"t": "aufgaben", "liste": []})
        self.assertEqual(({}, 1.0), (self.c.aufgaben_karten, karte.anteil))

    def test_persoenlichkeit_mit_bild(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ordner:   # QML hält Bilder offen
            p = Path(ordner) / "a.png"
            QImage(8, 8, QImage.Format.Format_RGB32).save(str(p))
            self.f.bruecke.personas_fuellen([{"key": "a", "name": "Alpha", "bild": {"pfad": str(p), "stand": 5}},
                                             {"key": "b", "name": "Beta"}])
            liste = self.f.bruecke._personas
            self.assertTrue(liste[0]["bild"].startswith("file:") and liste[0]["bild"].endswith("?v=5"))
            self.assertEqual(("", "B"), (liste[1]["bild"], liste[1]["buchstabe"]))


def _bild(ordner: str, links: str, rechts: str) -> str:
    """Testbild: links eine Farbe, rechts eine andere, dazwischen grau."""
    from PySide6.QtGui import QColor, QPainter
    bild = QImage(120, 60, QImage.Format.Format_RGB32)
    bild.fill(QColor("#777777"))
    p = QPainter(bild)
    p.fillRect(0, 0, 50, 60, QColor(links))
    p.fillRect(80, 0, 40, 60, QColor(rechts))
    p.end()
    pfad = str(Path(ordner) / f"b{links[1:]}{rechts[1:]}.png")
    bild.save(pfad)
    return pfad


class FarbenAusDemBild(unittest.TestCase):
    def setUp(self):
        self.addCleanup(GQ.design.akzent_setzen, None)

    def test_zwei_kraeftigste_toene(self):
        import bildfarben
        from PySide6.QtGui import QColor
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ordner:
            a = bildfarben.akzente(_bild(ordner, "#c03aff", "#18c8b0"))
            self.assertLess(abs(QColor(a["cyan"]).hsvHue() - QColor("#c03aff").hsvHue()), 12)   # die größere Fläche
            self.assertLess(abs(QColor(a["lila"]).hsvHue() - QColor("#18c8b0").hsvHue()), 12)
            self.assertIsNone(bildfarben.akzente(_bild(ordner, "#808080", "#202020")))         # nur grau
            self.assertIsNone(bildfarben.akzente(str(Path(ordner) / "fehlt.png")))

    def test_lesbar_in_hell_und_dunkel_und_zurueck(self):
        from kontrast import kontrast
        D = GQ.design
        vorher = dict(D.FARBE)
        self.assertTrue(D.akzent_setzen({"cyan": "#3a0d5c", "lila": "#ffee00", "boese": "#000000"}))
        self.assertNotIn("boese", D.AKZENT)
        for hell in (False, True):
            if hell and not D.hell_moeglich():
                continue
            D.hell_setzen(hell)
            for rolle in ("cyan", "lila"):
                self.assertGreaterEqual(kontrast(D.FARBE[rolle], D.FARBE["flaeche"]), D.AKZENT_KONTRAST)
        D.hell_setzen(False)
        self.assertFalse(D.akzent_setzen(dict(D.AKZENT)))                  # gleich: nichts zu tun
        D.akzent_setzen(None)
        self.assertEqual((vorher["cyan"], vorher["lila"]), (D.FARBE["cyan"], D.FARBE["lila"]))

    def test_fenster_faerbt_um_aber_nicht_mitten_in_der_antwort(self):
        lt = Leitung()
        f = GQ.GuiQuick(lt)
        self.addCleanup(f.deleteLater)
        f.farben_aus_bild = True
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ordner:
            pfad = _bild(ordner, "#ff5a1f", "#2a7fff")
            f.ereignis({"t": "busy", "on": True})
            with unittest.mock.patch.object(GQ, "neu_bauen") as bauen:
                f.ereignis({"t": "profilbild", "bild": {"pfad": pfad, "stand": 1}})
                APP.processEvents()
                self.assertFalse(any(a.get("op") == "akzent" for a in lt.gesendet))   # erst nach der Antwort
                f.ereignis({"t": "busy", "on": False})
                APP.processEvents()
                self.assertEqual("akzent", lt.gesendet[-1]["op"])
                bauen.assert_called_once()
                f.ereignis({"t": "profilbild", "bild": {"pfad": pfad, "stand": 1}})    # dasselbe Bild: nichts
                APP.processEvents()
                bauen.assert_called_once()

    def test_neue_eintraege_blenden_ein(self):
        lt = Leitung()
        f = GQ.GuiQuick(lt)
        self.addCleanup(f.deleteLater)
        f.ereignis({"t": "erinnerung", "text": "Test"})
        karte = [w for i in range(f.chat.liste.count()) if isinstance(w := f.chat.liste.itemAt(i).widget(), GF.Karte)][-1]
        self.assertIsNotNone(karte.graphicsEffect())
        import time
        ende = time.monotonic() + 2
        while karte.graphicsEffect() is not None and time.monotonic() < ende:
            APP.processEvents()
        self.assertIsNone(karte.graphicsEffect())                          # danach ohne Effekt
        f.ereignis({"t": "verlauf", "eintraege": [{"rolle": "ki", "text": "alt"}]})
        self.assertTrue(all(f.chat.liste.itemAt(i).widget() is None or
                            f.chat.liste.itemAt(i).widget().graphicsEffect() is None
                            for i in range(f.chat.liste.count())))         # Verlauf ohne Einblenden


class WieImTerminal(unittest.TestCase):
    """Kontext-Balken, Arbeitsmodus, Todo-Liste, Aufgaben anhalten, Erinnerungen."""

    def setUp(self):
        self.lt = Leitung()
        self.f = GQ.GuiQuick(self.lt)
        self.addCleanup(self.f.deleteLater)
        self.c = self.f.chat
        self.b = self.f.bruecke

    def test_kontext_balken_mit_ampel(self):
        self.f.ereignis({"t": "kontext", "genutzt": 12400, "max": 200000})
        k = self.b.kopf["kontext"]
        self.assertEqual((True, "12.4k / 200k", GQ.design.FARBE["ok"]), (k["an"], k["text"], k["farbe"]))
        self.f.ereignis({"t": "kontext", "genutzt": 190000, "max": 200000})
        self.assertEqual(GQ.design.FARBE["fehler"], self.b.kopf["kontext"]["farbe"])
        self.f.ereignis({"t": "kontext", "genutzt": 0, "max": 0})
        self.assertFalse(self.b.kopf["kontext"]["an"])

    def test_arbeitsmodus_mit_zuender_und_menue(self):
        modi = [["chat", "💬 Chatten"], ["normal", "⚙ Normal"], ["auto", "⚡ Auto"]]
        self.f.ereignis({"t": "modus_stand", "key": "auto", "text": "⚡ Auto", "rest": 272, "modi": modi})
        self.assertEqual("⚡ Auto · 4:32", self.b.kopf["modus_text"])
        menue = self.f.arbeitsmodus_menue(self.b.kopf["modi"], self.b.kopf["modus_key"], GF.QPoint(10, 10))
        eintraege = [a for a in menue.actions() if a.isEnabled()]
        self.assertTrue(eintraege[2].text().startswith("✓"))
        eintraege[1].trigger()
        self.assertEqual({"op": "arbeitsmodus", "key": "normal"}, self.lt.gesendet[-1])
        menue.close()

    def test_todo_karte_laeuft_mit(self):
        d = {"ziel": "Ordner aufräumen", "erledigt": 1, "gesamt": 3,
             "punkte": [{"nr": 1, "text": "ansehen", "zeichen": "🟢", "gestrichen": False, "dran": False},
                        {"nr": 2, "text": "sortieren", "zeichen": "🟠", "gestrichen": False, "dran": True},
                        {"nr": 3, "text": "löschen", "zeichen": "⚪", "gestrichen": True, "dran": False}]}
        self.f.ereignis({"t": "plan", "daten": d})
        karte = self.c.todo
        self.assertIn("1/3", karte.kopf.text())
        self.assertIn("▶", karte.punkte.text())
        self.assertIn("<s>", karte.punkte.text())
        self.f.ereignis({"t": "plan", "daten": {**d, "erledigt": 2}})
        self.assertIs(karte, self.c.todo)                                  # dieselbe Karte läuft mit
        self.assertIn("2/3", karte.kopf.text())
        self.f.ereignis({"t": "plan", "daten": {**d, "ziel": "Neues Ziel"}})
        self.assertIsNot(karte, self.c.todo)
        self.f.ereignis({"t": "plan", "daten": None})
        self.assertIsNone(self.c.todo)

    def test_aufgabe_anhalten(self):
        self.f.ereignis({"t": "aufgaben", "liste": [{"nr": 7, "titel": "Serie", "anteil": 0.2, "stand": "2/10",
                                                     "anhaltbar": True}]})
        karte = self.c.aufgaben_karten[7]
        self.assertFalse(karte.halt.isHidden())
        karte.halt.click()
        self.assertEqual({"op": "aufgabe_anhalten", "nr": 7}, self.lt.gesendet[-1])
        self.f.ereignis({"t": "aufgaben", "liste": []})
        self.assertTrue(karte.halt.isHidden())

    def test_erinnerung_als_karte(self):
        self.f.ereignis({"t": "erinnerung", "text": "⏰ Mira wird erinnert: Wäsche"})
        karten = [w for i in range(self.c.liste.count()) if isinstance(w := self.c.liste.itemAt(i).widget(), GF.Karte)]
        self.assertIn("Wäsche", " ".join(l.text() for l in karten[-1].findChildren(GF.QLabel)))

    def test_sitzung_meldet_den_stand(self):
        import ui
        gesehen = []
        ui.FENSTER_ERINNERUNG = gesehen.append
        self.addCleanup(setattr, ui, "FENSTER_ERINNERUNG", None)
        with unittest.mock.patch.object(ui.console, "print"):
            ui.erinnerung("🔔 Erinnerung: Termin")
        self.assertEqual(["🔔 Erinnerung: Termin"], gesehen)
        quelle = (ROOT / "Hauptprogramm" / "main_dienste.py").read_text(encoding="utf-8")
        for teil in ('melden("kontext"', 'melden("modus", _gui_modus_stand)', 'melden("plan", _gui_plan)',
                     '"arbeitsmodus": lambda a:', '"aufgabe_anhalten": lambda a:', "ui.FENSTER_ERINNERUNG = "):
            self.assertIn(teil, quelle)


class Markieren(unittest.TestCase):
    def setUp(self):
        self.lt = Leitung()
        self.f = GQ.GuiQuick(self.lt)
        self.addCleanup(self.f.deleteLater)
        self.c = self.f.chat
        self.f.resize(1200, 800)
        self.f.ereignis({"t": "state", "persona": {"name": "Mira"}, "model": "m", "modus": "lokal"})

    def test_eingabefeld_nennt_die_persoenlichkeit(self):
        self.assertEqual("Frag Mira …", self.c.eingabe.feld.placeholderText())

    def _markieren(self):
        self.f.ereignis({"t": "answer", "delta": "dwm.exe frisst viel Grafikspeicher. Das ist normal."})
        self.f.ereignis({"t": "answer_end"})
        md = next(m for m in self.c.aktuell.findChildren(GF.Markdown) if "dwm" in m.toPlainText())
        cursor = md.textCursor()
        cursor.setPosition(0)
        cursor.setPosition(7, GF.QTextCursor.MoveMode.KeepAnchor)
        md.setTextCursor(cursor)
        self.assertIs(self.c, md._chat_seite())
        self.c.markiert_zeigen(cursor.selectedText(), GF.QPoint(40, 300), md)
        return md

    def test_leiste_mit_namen_und_fragen_ins_eingabefeld(self):
        self._markieren()
        leiste = self.c.markier_leiste
        self.assertFalse(leiste.isHidden())
        self.assertEqual("Frag Mira", leiste.fragen.text())
        leiste.fragen.click()
        self.assertEqual("„dwm.exe“\n", self.c.eingabe.feld.toPlainText())
        self.assertTrue(leiste.isHidden())
        self.assertFalse(any(a.get("op") == "senden" for a in self.lt.gesendet))     # er tippt selbst weiter

    def test_erklaeren_und_sprechen_senden_gleich(self):
        self._markieren()
        self.c.markier_leiste.erklaeren.click()
        self.assertEqual("Erklär mir das genauer: „dwm.exe“", self.lt.gesendet[-1]["text"])
        self._markieren()
        self.c.markier_leiste.sprechen.click()
        self.assertEqual("Lass uns darüber sprechen: „dwm.exe“", self.lt.gesendet[-1]["text"])

    def test_auswahl_weg_leiste_weg(self):
        md = self._markieren()
        cursor = md.textCursor()
        cursor.clearSelection()
        md.setTextCursor(cursor)
        self.assertTrue(self.c.markier_leiste.isHidden())


class BildBewerten(unittest.TestCase):
    def test_daumen_mit_gruenden_und_beschreibung(self):
        gesendet = []
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ordner:
            p = Path(ordner) / "b.png"
            QImage(64, 64, QImage.Format.Format_RGB32).save(str(p))
            d = GF.BildDialog(str(p), bewerten=gesendet.append)
            self.addCleanup(d.deleteLater)
            self.assertTrue(d.grund_w.isHidden())
            d.gut.click()
            self.assertFalse(d.grund_w.isHidden())
            next(k for k in d.gruende if k.text() == "Licht").click()
            d.beschreibung.setText("  schöne Farben ")
            d.beschreibung.returnPressed.emit()
            self.assertEqual([{"op": "urteil", "pfad": str(p), "wertung": "gut", "gruende": ["Licht"],
                               "text": "schöne Farben"}], gesendet)
            d2 = GF.BildDialog(str(p), bewerten=gesendet.append)
            self.addCleanup(d2.deleteLater)
            d2.schlecht.click()
            d2.nur.click()                                               # ohne Grund
            self.assertEqual({"op": "urteil", "pfad": str(p), "wertung": "schlecht", "gruende": [], "text": ""},
                             gesendet[-1])

    def test_ohne_bewerten_keine_daumen(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ordner:
            p = Path(ordner) / "b.png"
            QImage(16, 16, QImage.Format.Format_RGB32).save(str(p))
            d = GF.BildDialog(str(p))
            self.addCleanup(d.deleteLater)
            self.assertFalse(hasattr(d, "gut"))

    def test_sitzung_merkt_wie_im_atelier(self):
        quelle = (ROOT / "Hauptprogramm" / "main_dienste.py").read_text(encoding="utf-8")
        gui = quelle.split("async def start_gui(ctx")[1].split("\nasync def ")[0]
        self.assertIn('"urteil": lambda a: plane(bild_urteil(a))', gui)
        self.assertIn("asyncio.to_thread(_bild_urteil, a)", gui)
        self.assertIn("(erg := _bild_urteil(a)) is None", quelle)          # das Atelier nutzt dieselbe Stelle


class Befehle(unittest.TestCase):
    def setUp(self):
        self.lt = Leitung()
        self.f = GQ.GuiQuick(self.lt)
        self.addCleanup(self.f.deleteLater)
        self.c = self.f.chat
        self.f.resize(1200, 800)

    def test_liste_nur_zum_getippten_und_klick_fuehrt_aus(self):
        self.c.eingabe.feld.setPlainText("/con")
        self.c._befehle_fragen()
        self.assertEqual({"op": "befehle", "text": "/con"}, self.lt.gesendet[-1])
        self.f.ereignis({"t": "befehle", "text": "/c", "liste": [["/control", "Controllcenter"]]})   # veraltet
        self.assertTrue(self.c.befehl_liste.isHidden())
        self.f.ereignis({"t": "befehle", "text": "/con", "liste": [["/control", "Controllcenter"],
                                                                   ["/config", "Einstellungen"]]})
        self.assertFalse(self.c.befehl_liste.isHidden())
        knoepfe = self.c.befehl_liste.findChildren(GF.Knopf)
        self.assertEqual(2, len(knoepfe))
        knoepfe[0].click()
        self.assertEqual(("senden", "/control"), (self.lt.gesendet[-1]["op"], self.lt.gesendet[-1]["text"]))
        self.assertTrue(self.c.befehl_liste.isHidden())
        self.assertEqual("", self.c.eingabe.feld.toPlainText())

    def test_ohne_schraegstrich_keine_liste(self):
        self.c.eingabe.feld.setPlainText("Hallo /control")
        self.c._befehle_fragen()
        self.assertFalse(any(a.get("op") == "befehle" for a in self.lt.gesendet))

    def test_ausgabe_als_karte(self):
        self.f.ereignis({"t": "befehl_aus", "zeile": "/version", "ok": True, "ausgabe": "NemiCLI v11.51"})
        karten = [w for i in range(self.c.liste.count())
                  if isinstance(w := self.c.liste.itemAt(i).widget(), GF.Karte)]
        self.assertEqual(1, len(karten))
        karte = karten[0]
        self.assertIn("NemiCLI v11.51", " ".join(l.text() for l in karte.findChildren(GF.QLabel)))

    def test_sitzung_erkennt_nur_bekannte_befehle(self):
        quelle = (ROOT / "Hauptprogramm" / "main_dienste.py").read_text(encoding="utf-8")
        ns: dict = {}
        exec("def _gui_ist_befehl" + quelle.split("def _gui_ist_befehl")[1].split("\n\n\n")[0], ns)
        ist = ns["_gui_ist_befehl"]
        self.assertTrue(ist("/control") and ist("  /pic ") and ist("/einstellungen"))
        self.assertFalse(ist("/gibtsnicht") or ist("Hallo /control") or ist("/control\nzweite Zeile"))
        gui = quelle.split("async def start_gui(ctx")[1]
        self.assertIn("_CONF.UMLEITUNG.set(gui_rueckfrage), OHNE_MENUE.set(True)", gui)   # nie im Terminal hängen
        self.assertIn('"befehle": lambda a:', gui)


class AufgabenStand(unittest.TestCase):
    def setUp(self):
        H._test_reset()
        self.addCleanup(H._test_reset)

    def test_fuer_fenster(self):
        nr = H.anmelden("download", "📦 Modell", wer="x")
        H.fortschritt(nr, 0.5)
        stand = H.fuer_fenster()
        self.assertEqual([(nr, "📦", "Modell", 0.5)],
                         [(s["nr"], s["symbol"], s["titel"], s["anteil"]) for s in stand])
        self.assertTrue(stand[0]["stand"].startswith("50 %"))
        H.abmelden(nr)
        self.assertEqual([], H.fuer_fenster())


class ImmerAlleWerkzeuge(unittest.TestCase):
    def test_gui_zug_ohne_sperre_und_mit_knopf_hinweis(self):
        quelle = (ROOT / "Hauptprogramm" / "main_dienste.py").read_text(encoding="utf-8")
        src = quelle.split("async def start_gui(ctx")[1]
        zug = src.split("async def zug(")[1].split("async def ")[0]
        self.assertIn("erlaubt=None", zug)
        self.assertNotIn("CHAT_WERKZEUGE", zug)
        self.assertIn("antwortknoepfe.HINWEIS", zug)
        self.assertIn("hintergrund.BEI_FERTIG.append", src)


if __name__ == "__main__":
    unittest.main()
