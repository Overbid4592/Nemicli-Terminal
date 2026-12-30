"""Ordnerwache: Einlesen, Quarantäne, Aufträge aus dem Fenster – in Temp-Ordnern, ohne watchdog."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "tools"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

from wache import ordnerwache as OW          # noqa: E402


@unittest.skipUnless(OW.verfuegbar(), "Windows-Kryptografie fehlt")
class Ordnerwache(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        t = Path(self._tmp.name)
        self.ablage, self.ordner = t / "ablage", t / "bewacht"
        (self.ordner / "unter").mkdir(parents=True)
        (self.ordner / "brief.txt").write_text("Original", encoding="utf-8")
        (self.ordner / "unter" / "notiz.txt").write_text("Notiz", encoding="utf-8")
        self.patches = [mock.patch.object(OW, "basis", return_value=self.ablage),
                        mock.patch.object(OW, "_geschuetzte_orte", return_value=[]),
                        mock.patch.object(OW, "RUHE_S", 0),
                        mock.patch.object(OW.Ordnerwache, "_beobachter_abgleichen")]
        for p in self.patches:
            p.start()
        OW._SCHLUESSEL.clear()
        self.meldungen = []
        self.w = OW.Ordnerwache(melden=lambda t, x: self.meldungen.append(x))
        ok, _ = OW.ordner_hinzufuegen(str(self.ordner))
        self.assertTrue(ok)
        self.w.takt()
        self.o = next(iter(self.w.ordner.values()))

    def tearDown(self):
        for p in self.patches:
            p.stop()
        OW._SCHLUESSEL.clear()
        self._tmp.cleanup()

    def _melde(self, rel):
        self.w._ereignis(str(self.ordner / rel))
        self.w.takt()

    def _letzter(self):
        return OW.eintraege()[0]

    def test_einlesen_legt_verschluesselte_kopien_an(self):
        self.assertEqual(set(self.o.index), {"brief.txt", os.path.join("unter", "notiz.txt")})
        kopie = self.o.tresor / self.o.index["brief.txt"]["s"]
        self.assertNotIn(b"Original", kopie.read_bytes())
        self.assertNotIn(b"brief", (self.o.tresor / "index.bin").read_bytes())
        self.assertEqual(OW.stand()["ordner"][self.o.id]["status"], "bewacht")
        self.assertIn("eingelesen", self.meldungen[0])

    def test_geaendert_kommt_in_quarantaene_original_zurueck(self):
        (self.ordner / "brief.txt").write_text("Verschluesselt!", encoding="utf-8")
        self._melde("brief.txt")
        self.assertEqual((self.ordner / "brief.txt").read_text(encoding="utf-8"), "Original")
        e = self._letzter()
        self.assertEqual((e["art"], e["zustand"]), ("geaendert", "offen"))
        blob = self.ablage / "quarantaene" / e["datei"]
        self.assertNotIn(b"Verschluesselt", blob.read_bytes())
        self._melde("brief.txt")                                   # eigenes Zurücklegen: kein neuer Eintrag
        self.assertEqual(len(OW.eintraege()), 1)
        OW.auftrag(e["id"], "uebernehmen")
        self.w.takt()
        self.assertEqual((self.ordner / "brief.txt").read_text(encoding="utf-8"), "Verschluesselt!")
        self.assertEqual(self._letzter()["zustand"], "uebernommen")
        self.assertFalse(blob.exists())
        self._melde("brief.txt")
        self.assertEqual(len(OW.eintraege()), 1)

    def test_neue_datei_wird_isoliert_und_auf_klick_zurueckgelegt(self):
        (self.ordner / "fremd.exe").write_bytes(b"MZ fremd")
        self._melde("fremd.exe")
        self.assertFalse((self.ordner / "fremd.exe").exists())
        e = self._letzter()
        self.assertEqual(e["art"], "neu")
        OW.auftrag(e["id"], "bleibt")
        self.w.takt()
        self.assertEqual(self._letzter()["zustand"], "bleibt")
        OW.auftrag(e["id"], "uebernehmen")
        self.w.takt()
        self.assertEqual((self.ordner / "fremd.exe").read_bytes(), b"MZ fremd")
        self.assertIn("fremd.exe", self.o.index)

    def test_quarantaene_merkt_den_abgelegten_inhalt(self):
        """Ändert sich eine Datei zwischen Erkennen und Isolieren, gilt der SHA-256 der Ablage – sonst ginge
        „Übernehmen“ nie."""
        p = self.ordner / "spaet.txt"
        p.write_bytes(b"Inhalt beim Ablegen")
        self.w._neu(self.o, "spaet.txt", p, "0" * 64)
        e = self._letzter()
        self.assertNotEqual("0" * 64, e["sha_neu"])
        OW.auftrag(e["id"], "uebernehmen")
        self.w.takt()
        self.assertEqual(self._letzter()["zustand"], "uebernommen")
        self.assertEqual(p.read_bytes(), b"Inhalt beim Ablegen")

    def test_geloescht_wird_gemeldet_und_auf_klick_zurueckgeholt(self):
        (self.ordner / "unter" / "notiz.txt").unlink()
        self._melde(os.path.join("unter", "notiz.txt"))
        self.assertFalse((self.ordner / "unter" / "notiz.txt").exists())   # nie von selbst zurück
        e = self._letzter()
        self.assertEqual(e["art"], "geloescht")
        self.o.geprueft = 0                                         # Vollprüfung meldet es nicht doppelt
        self.w.takt()
        self.assertEqual(len(OW.eintraege()), 1)
        OW.auftrag(e["id"], "zurueck")
        self.w.takt()
        self.assertEqual((self.ordner / "unter" / "notiz.txt").read_text(encoding="utf-8"), "Notiz")

    def test_vollpruefung_findet_was_ohne_ereignis_geschah(self):
        (self.ordner / "unter" / "neu.txt").write_text("x", encoding="utf-8")
        (self.ordner / "Thumbs.db").write_bytes(b"x")              # Arbeitsdatei von Windows: kein Alarm
        self.o.geprueft = 0
        self.w.takt()
        arten = [(e["art"], e["rel"]) for e in OW.eintraege()]
        self.assertEqual(arten, [("neu", os.path.join("unter", "neu.txt"))])

    def test_index_ueberlebt_neustart(self):
        w2 = OW.Ordnerwache()
        w2.takt()
        o2 = next(iter(w2.ordner.values()))
        self.assertEqual(o2.index.keys(), self.o.index.keys())

    def _zweiter_ordner(self, anzahl=4):
        """Ein weiterer bewachter Ordner in einem frischen Dienst, noch nicht eingelesen."""
        ordner = self.ordner.parent / "zweiter"
        ordner.mkdir()
        for i in range(anzahl):
            (ordner / f"datei{i}.txt").write_text(f"Inhalt {i}", encoding="utf-8")
        self.assertTrue(OW.ordner_hinzufuegen(str(ordner))[0])
        w = OW.Ordnerwache()
        w._liste_abgleichen()
        return ordner, w, next(o for o in w.ordner.values() if o.pfad == ordner.resolve())

    def test_abgebrochenes_einlesen_macht_nichts_neu(self):
        ordner, w, o = self._zweiter_ordner()
        aufnehmen = w._aufnehmen

        def eine_dann_ende(*a):
            w._ende.set()
            return aufnehmen(*a)
        with mock.patch.object(w, "_aufnehmen", side_effect=eine_dann_ende):
            w._einlesen(o)
        w.beenden()
        self.assertFalse((o.tresor / "index.bin").exists())
        neu = OW.Ordnerwache()
        neu.takt()
        neu.takt()
        self.assertEqual(4, len(list(ordner.iterdir())))
        self.assertEqual([], OW.eintraege())

    def test_beim_einlesen_gesperrte_datei_ist_spaeter_nicht_neu(self):
        ordner, w, o = self._zweiter_ordner()
        aufnehmen = w._aufnehmen

        def gesperrt(o_, rel):
            if rel == "datei1.txt":
                raise PermissionError("gesperrt")
            return aufnehmen(o_, rel)
        with mock.patch.object(w, "_aufnehmen", side_effect=gesperrt):
            w._einlesen(o)
        self.assertEqual({"datei1.txt"}, o.unklar)
        neu = OW.Ordnerwache()                                         # der Vermerk übersteht den Neustart
        neu.takt()
        neu.takt()
        o2 = neu.ordner[o.id]
        self.assertTrue((ordner / "datei1.txt").exists())
        self.assertIn("datei1.txt", o2.index)
        self.assertEqual(set(), o2.unklar)
        (ordner / "wirklich_neu.txt").write_text("x", encoding="utf-8")
        o2.geprueft = 0
        neu.takt()
        self.assertEqual(["wirklich_neu.txt"], [e["rel"] for e in OW.eintraege()])

    def test_altes_unvollstaendiges_verzeichnis_wird_ergaenzt(self):
        ordner, w, o = self._zweiter_ordner(30)
        w._einlesen(o)
        for i in range(1, 30):
            del o.index[f"datei{i}.txt"]
        o.schmutzig = True
        o.index_speichern()
        (o.tresor / "rest.bin").unlink()                                # so liegt ein älterer Stand
        neu = OW.Ordnerwache()
        neu.takt()
        neu.takt()
        self.assertEqual(30, len(list(ordner.iterdir())))
        self.assertEqual(30, len(neu.ordner[o.id].index))
        self.assertTrue((o.tresor / "rest.bin").exists())
        self.assertEqual([], OW.eintraege())

    def test_auftrag_vor_dem_laden_ueberschreibt_das_verzeichnis_nicht(self):
        (self.ordner / "fremd.txt").write_text("F", encoding="utf-8")
        self._melde("fremd.txt")
        OW.auftrag(self._letzter()["id"], "uebernehmen")
        neu = OW.Ordnerwache()
        neu.takt()
        neu.takt()
        self.assertEqual({"brief.txt", "fremd.txt", os.path.join("unter", "notiz.txt")},
                         set(neu.ordner[self.o.id].index))
        self.assertTrue((self.ordner / "brief.txt").exists())
        self.assertEqual(1, len(OW.eintraege()))

    def test_dieselbe_aenderung_wird_wieder_behandelt(self):
        for _ in range(2):
            (self.ordner / "brief.txt").write_text("Anders", encoding="utf-8")
            (self.ordner / "fremd.txt").write_text("F", encoding="utf-8")
            self._melde("brief.txt")
            self._melde("fremd.txt")
            self.assertEqual("Original", (self.ordner / "brief.txt").read_text(encoding="utf-8"))
            self.assertFalse((self.ordner / "fremd.txt").exists())
        self.assertEqual(2, len(OW.eintraege()))
        self.assertEqual({e["datei"] for e in OW.eintraege()},
                         {p.name for p in (self.ablage / "quarantaene").iterdir()})

    def test_beschaedigte_kopie_haelt_nichts_auf(self):
        kopie = self.o.tresor / self.o.index["brief.txt"]["s"]
        daten = bytearray(kopie.read_bytes())
        daten[-3] ^= 1
        kopie.write_bytes(bytes(daten))
        (self.ordner / "brief.txt").write_text("Anders", encoding="utf-8")
        self._melde("brief.txt")
        self.o.geprueft = 0
        self.w.takt()
        self.assertEqual("Anders", (self.ordner / "brief.txt").read_text(encoding="utf-8"))
        self.assertEqual(1, len(OW.eintraege()))
        self.assertIn("beschädigt", self._letzter()["hinweis"])
        self.assertEqual([], list((self.ablage / "quarantaene").iterdir()))

    def test_gescheitertes_uebernehmen_behaelt_das_original(self):
        (self.ordner / "brief.txt").write_text("Anders", encoding="utf-8")
        self._melde("brief.txt")
        vorher = dict(self.o.index["brief.txt"])
        OW.auftrag(self._letzter()["id"], "uebernehmen")
        with mock.patch.object(OW, "herausholen", side_effect=PermissionError("gesperrt")):
            self.w.takt()
        self.assertEqual(vorher["s"], self.o.index["brief.txt"]["s"])
        self.assertTrue(self.o.index["brief.txt"]["k"])
        self.assertEqual("offen", self._letzter()["zustand"])

    def test_bleibt_geloescht_bei_wieder_vorhandener_datei(self):
        p = self.ordner / "brief.txt"
        p.unlink()
        self._melde("brief.txt")
        p.write_text("Original", encoding="utf-8")
        OW.auftrag(self._letzter()["id"], "uebernehmen")
        self.w.takt()
        self.w.takt()
        self.assertTrue(p.exists())
        self.assertIn("brief.txt", self.o.index)
        self.assertEqual(1, len(OW.eintraege()))

    def test_zu_grosser_ordner_wird_nicht_dauernd_gelesen(self):
        _ordner, w, o = self._zweiter_ordner()
        with mock.patch.object(OW, "MAX_DATEIEN", 2), \
                mock.patch.object(w, "_dateien", wraps=w._dateien) as lesen:
            for _ in range(3):
                w.takt()
        self.assertEqual("fehler", o.status)
        self.assertEqual(1, sum(1 for c in lesen.call_args_list if c.args[0] is o))

    def test_entfernen_raeumt_nur_den_tresor(self):
        tresor = self.o.tresor
        self.assertTrue(OW.ordner_entfernen(self.o.id))
        self.w.takt()
        self.assertFalse(tresor.exists())
        self.assertTrue((self.ordner / "brief.txt").exists())

    def _kopien(self):
        return [p for p in self.o.tresor.iterdir() if p.name not in ("index.bin", OW.ENTFERNT)]

    def test_unlesbare_liste_leert_den_tresor_nicht(self):
        n = len(self._kopien())
        for inhalt in ("", "{kaputt", "{}"):
            for name in ("liste.json", "liste.json.bak"):
                (self.ablage / name).write_text(inhalt, encoding="utf-8")
            self.w.takt()                                              # im Betrieb: bewacht weiter
            self.assertIn(self.o.id, self.w.ordner)
            OW.Ordnerwache().takt()                                    # nach einem Neustart
            self.assertEqual(n, len(self._kopien()))
        for name in ("liste.json", "liste.json.bak"):                  # ganz verschwunden
            (self.ablage / name).unlink()
        self.w.takt()
        OW.Ordnerwache().takt()
        self.assertEqual(n, len(self._kopien()))

    def test_sicherung_der_liste_springt_ein(self):
        (self.ablage / "liste.json").write_text("{kaputt", encoding="utf-8")
        self.assertEqual([self.o.id], [o["id"] for o in OW.liste()])
        neu = OW.Ordnerwache()
        neu.takt()
        self.assertIn(self.o.id, neu.ordner)

    def test_gesperrte_liste_wird_nicht_ueberschrieben(self):
        vorher = (self.ablage / "liste.json").read_bytes()
        anderer = self.ordner.parent / "zweiter"
        anderer.mkdir()
        with mock.patch.object(OW, "_liste_lesen", side_effect=PermissionError("gesperrt")):
            self.assertEqual((False, OW.NICHT_LESBAR), OW.ordner_hinzufuegen(str(anderer)))
            self.assertFalse(OW.ordner_entfernen(self.o.id))
            self.assertFalse(OW.ordner_schalten(self.o.id, False))
        self.assertEqual(vorher, (self.ablage / "liste.json").read_bytes())
        for name in ("liste.json", "liste.json.bak"):
            (self.ablage / name).write_text("{kaputt", encoding="utf-8")
        self.assertTrue(OW.ordner_hinzufuegen(str(anderer))[0])        # kaputt: neue Liste, die alte bleibt daneben
        self.assertTrue((self.ablage / "liste.json.kaputt").exists())

    def test_gesperrte_quarantaene_liste_haelt_alles_an(self):
        (self.ordner / "a.txt").write_text("A", encoding="utf-8")
        self._melde("a.txt")
        w = OW.Ordnerwache()
        (self.ordner / "b.txt").write_text("B", encoding="utf-8")
        with mock.patch.object(OW, "_liste_zum_aendern", side_effect=PermissionError("gesperrt")):
            w.takt()
            w.takt()
        self.assertTrue((self.ordner / "b.txt").exists())
        w.takt()                                                       # lädt das Verzeichnis
        w.takt()                                                       # prüft
        self.assertEqual({"a.txt", "b.txt"}, {e["rel"] for e in OW.eintraege()})

    def test_ordner_pruefen(self):
        self.assertIsNone(OW.ordner_pruefen(str(self.ordner / "unter"))[0])          # liegt im bewachten
        self.assertIsNone(OW.ordner_pruefen(Path(self.ordner.anchor).as_posix())[0])
        self.assertIsNone(OW.ordner_pruefen(str(self.ordner / "fehlt"))[0])
        with mock.patch.object(OW, "_geschuetzte_orte", return_value=[self.ordner.parent]):
            ort, grund = OW.ordner_pruefen(str(self.ordner))
            self.assertIsNone(ort)
            self.assertIn("Windows", grund)

    def test_manipulierte_ablage_faellt_auf(self):
        kopie = self.o.tresor / self.o.index["brief.txt"]["s"]
        daten = bytearray(kopie.read_bytes())
        daten[-3] ^= 1
        kopie.write_bytes(bytes(daten))
        with self.assertRaises(ValueError):
            OW.herausholen(kopie, self.ablage / "raus.txt")
        self.assertFalse((self.ablage / "raus.txt").exists())

    def test_leere_und_grosse_dateien(self):
        (self.ordner / "leer.txt").write_bytes(b"")
        groß = os.urandom(OW.STUECK + 10)
        (self.ordner / "gross.bin").write_bytes(groß)
        for name in ("leer.txt", "gross.bin"):
            ziel = self.ablage / name
            sha, _ = OW.ablegen(self.ordner / name, ziel)
            self.assertEqual(OW.herausholen(ziel, self.ablage / f"{name}.raus", sha), sha)
        self.assertEqual((self.ablage / "gross.bin.raus").read_bytes(), groß)


class Fenster(unittest.TestCase):
    def test_auftrag_nur_bekannte_arten(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(OW, "basis", return_value=Path(t)):
            self.assertFalse(OW.auftrag("e1", "loeschen"))
            self.assertTrue(OW.auftrag("e1", "bleibt"))
            self.assertEqual(len(list((Path(t) / "auftraege").glob("*.json"))), 1)
            self.assertFalse(OW.dienst_laeuft())


if __name__ == "__main__":
    unittest.main()
