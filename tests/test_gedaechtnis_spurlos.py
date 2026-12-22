"""Gedächtnis: Herkunft je Notiz und endgültiges Leeren ohne Reste (.bak, Archiv, Details, Papierkorb,
Such-Index, Sicherungs-Alarm)."""
import json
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

import autobackup   # noqa: E402
import indexdb      # noqa: E402
import memory       # noqa: E402
import snapshot     # noqa: E402

GEHEIM = "Zauberwortxyzq"


class _Notizbuch(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ordner = Path(self._tmp.name)
        self.datei = self.ordner / "memory.json"
        self.drops = []
        for p in (mock.patch.object(memory, "_FILE", self.datei),
                  mock.patch.object(memory, "herkunft_geber", None),
                  mock.patch.object(indexdb, "drop_ref", side_effect=self.drops.append),
                  mock.patch.object(indexdb, "drop_refs", side_effect=lambda refs: self.drops.extend(refs))):
            p.start()
            self.addCleanup(p.stop)


class HerkunftTests(_Notizbuch):
    def test_neue_notiz_traegt_modell_chat_und_figur(self):
        memory.herkunft_geber = lambda: {"von": "anbieter:modell-x", "chat": 7, "wer": "Testfigur", "fremd": 1}
        e = memory.remember("Der Nutzer mag Tee", "vorliebe")
        self.assertEqual(("anbieter:modell-x", 7, "Testfigur"), (e["von"], e["chat"], e["wer"]))
        self.assertNotIn("fremd", e)
        self.assertEqual("modell-x · Chat 7 · Testfigur", memory.herkunft_text(memory.all_entries()[0]))

    def test_ersetzen_bekommt_neue_herkunft_archiv_behaelt_alte(self):
        memory.herkunft_geber = lambda: {"von": "a:alt", "chat": 1, "wer": "Eins"}
        e = memory.remember("Wohnort: Beispielstadt", "fakt")
        memory.herkunft_geber = lambda: {"von": "b:neu", "chat": None, "wer": "Zwei"}
        memory.ersetzen(e["id"], "Wohnort: Anderstadt")
        jetzt = memory.all_entries()[0]
        self.assertEqual(("b:neu", "Zwei"), (jetzt["von"], jetzt["wer"]))
        self.assertNotIn("chat", jetzt)                       # unbekannt: kein Feld, auch nicht das alte
        alt = memory.archiv_liste()[0]
        self.assertEqual(("a:alt", 1, "Eins"), (alt["von"], alt["chat"], alt["wer"]))

    def test_ohne_oder_mit_kaputtem_geber_bleibt_die_notiz(self):
        e = memory.remember("Ohne Herkunft", "fakt")
        self.assertFalse(set(memory.HERKUNFT_FELDER) & set(e))
        self.assertEqual("", memory.herkunft_text(e))

        def kaputt():
            raise RuntimeError("kein Kontext")
        memory.herkunft_geber = kaputt
        self.assertIsNotNone(memory.remember("Trotzdem gemerkt", "fakt"))


class LeerenTests(_Notizbuch):
    def _befuellen(self):
        a = memory.remember(f"Alter Stand {GEHEIM}", "fakt")
        memory.ersetzen(a["id"], f"Neuer Stand {GEHEIM}")             # erzeugt einen Archiv-Eintrag
        b = memory.remember("Zweite Notiz", "projekt")
        memory.detail_schreiben("tee", f"# Tee\n{GEHEIM}")
        memory.ersetzen(b["id"], "Zweite Notiz", detail="tee")
        memory.remember("Dritte Notiz", "fakt")                       # .bak enthält jetzt alles Vorige
        return a["id"], b["id"]

    def test_alles_weg_auch_bak_archiv_details(self):
        a, b = self._befuellen()
        with mock.patch.object(memory, "_reste_entfernen") as reste:
            self.assertEqual(3, memory.clear())
        reste.assert_not_called()                             # umgelenktes Notizbuch: echte Daten unberührt
        daten = json.loads(self.datei.read_text(encoding="utf-8"))
        self.assertEqual(([], []), (daten["entries"], daten.get("archiv")))
        for p in self.ordner.rglob("*"):
            if p.is_file():
                self.assertNotIn(GEHEIM.encode(), p.read_bytes(), p.name)
        self.assertIsNone(memory.detail_pfad("tee"))
        self.assertIn(f"note:{a}", self.drops)
        self.assertIn(f"note:{b}", self.drops)
        self.assertIn("detail:tee", self.drops)
        self.assertEqual([], memory.archiv_liste())

    def test_echtes_notizbuch_raeumt_auch_die_reste(self):
        self._befuellen()
        with mock.patch.object(memory, "_STANDARD_FILE", self.datei), \
                mock.patch.object(memory, "_profil_datei", return_value=None), \
                mock.patch.object(memory, "_reste_entfernen") as reste:
            memory.clear()
        reste.assert_called_once()
        self.assertEqual([self.ordner / memory.DETAIL_ORDNER], reste.call_args.args[0])

    def test_reste_entfernen_ruft_alle_drei(self):
        with mock.patch.object(snapshot, "entfernen_aus") as papierkorb, \
                mock.patch.object(indexdb, "spurlos_nachputzen") as index, \
                mock.patch.object(autobackup, "absichtlich_geleert") as sicherung:
            memory._reste_entfernen([self.ordner])
        papierkorb.assert_called_once_with([self.ordner])
        index.assert_called_once()
        sicherung.assert_called_once()


class PapierkorbTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.t = Path(self._tmp.name)
        self.korb = self.t / "Papierkorb"
        self.korb.mkdir()
        p = mock.patch.object(snapshot, "ORDNER", self.korb)
        p.start()
        self.addCleanup(p.stop)

    def test_nur_kopien_aus_den_ordnern(self):
        details, anderes = self.t / "learned" / "Details", self.t / "Arbeit"
        zeilen = []
        for original in (details / "tee.md", anderes / "brief.txt"):
            kopie = self.korb / f"20261219_{original.name}"
            kopie.write_text("x", encoding="utf-8")
            zeilen.append(json.dumps({"original": str(original), "kopie": str(kopie)}))
        (self.korb / snapshot.INDEX_NAME).write_text("\n".join(zeilen) + "\n", encoding="utf-8")
        self.assertEqual(1, snapshot.entfernen_aus([details]))
        self.assertFalse((self.korb / "20261219_tee.md").exists())
        self.assertTrue((self.korb / "20261219_brief.txt").exists())
        rest = (self.korb / snapshot.INDEX_NAME).read_text(encoding="utf-8")
        self.assertNotIn("tee.md", rest)
        self.assertIn("brief.txt", rest)

    def test_kopie_ausserhalb_des_papierkorbs_bleibt(self):
        draussen = self.t / "draussen.md"
        draussen.write_text("x", encoding="utf-8")
        (self.korb / snapshot.INDEX_NAME).write_text(
            json.dumps({"original": str(self.t / "Details" / "a.md"), "kopie": str(draussen)}) + "\n",
            encoding="utf-8")
        snapshot.entfernen_aus([self.t / "Details"])
        self.assertTrue(draussen.exists())


class IndexSpurlosTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.db = Path(self._tmp.name) / "memory.db"
        for p in (mock.patch.object(indexdb, "_DB_NEW", self.db),
                  mock.patch.object(indexdb, "_DB_OLD", Path(self._tmp.name) / "index.sqlite")):
            p.start()
            self.addCleanup(p.stop)

    def _roh(self) -> bytes:
        return b"".join(p.read_bytes() for p in self.db.parent.glob("memory.db*") if p.is_file())

    def test_geloeschter_text_steht_nicht_mehr_in_der_datei(self):
        con = indexdb._connect()
        try:
            self.assertEqual(1, con.execute("PRAGMA secure_delete").fetchone()[0])
            for i in range(40):                               # mehrere Seiten, damit FTS-Segmente entstehen
                con.execute("INSERT INTO chunks(hash, kind, ref, text) VALUES (?, 'note', ?, ?)",
                            (f"h{i}", f"note:{i}", f"Notiz {i} mit {GEHEIM} und Fülltext " * 5))
            con.execute("INSERT INTO chunks(hash, kind, ref, text) VALUES ('b', 'note', 'note:99', 'bleibt da')")
            con.commit()
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            con.close()
        self.assertIn(GEHEIM.encode(), self._roh())
        indexdb.drop_refs([f"note:{i}" for i in range(40)])
        self.assertTrue(indexdb.spurlos_nachputzen())
        self.assertNotIn(GEHEIM.encode(), self._roh())
        self.assertNotIn(GEHEIM.lower().encode(), self._roh())    # auch nicht als Wort im Stichwort-Index
        con = sqlite3.connect(self.db)
        try:
            self.assertEqual([("note:99",)], con.execute("SELECT ref FROM chunks").fetchall())
            self.assertEqual(1, con.execute("SELECT count(*) FROM chunks_fts WHERE chunks_fts MATCH 'bleibt'")
                             .fetchone()[0])
        finally:
            con.close()

    def test_spaet_geschriebener_brocken_einer_geleerten_notiz_verschwindet(self):
        """Schreibt ein Bibliothekar noch nach dem Leeren eine alte Notiz zurück, räumt sein nächster Lauf sie ab."""
        con = indexdb._connect()
        try:
            con.execute("INSERT INTO chunks(hash, kind, ref, text) VALUES ('spaet', 'note', 'note:5', ?)",
                        (f"(fakt) {GEHEIM}",))
            con.commit()
        finally:
            con.close()
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(memory, "_FILE", Path(d) / "memory.json"), \
                mock.patch.object(memory, "_profil_datei", return_value=None), \
                mock.patch.object(indexdb, "_fremde_notizen", return_value=set()):
            indexdb.ingest_all_notes()
        con = sqlite3.connect(self.db)
        try:
            self.assertEqual(0, con.execute("SELECT count(*) FROM chunks WHERE ref='note:5'").fetchone()[0])
        finally:
            con.close()

    def test_ohne_datenbank_nichts_zu_tun(self):
        self.assertFalse(indexdb.spurlos_nachputzen())
        self.assertFalse(self.db.exists())


class SicherungTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ordner = Path(self._tmp.name)
        p = mock.patch.object(autobackup, "_ordner", return_value=self.ordner)
        p.start()
        self.addCleanup(p.stop)

    def test_kein_einbruch_alarm_nach_bewusstem_leeren(self):
        (self.ordner / autobackup.STAND_DATEI).write_text(
            json.dumps({"zeit": 1.0, "notizen": 50, "angehalten": "Einbruch"}), encoding="utf-8")
        autobackup.absichtlich_geleert()
        d = autobackup.stand()
        self.assertEqual((0, 1.0), (d["notizen"], d["zeit"]))
        self.assertNotIn("angehalten", d)

    def test_ohne_stand_wird_nichts_angelegt(self):
        autobackup.absichtlich_geleert()
        self.assertFalse((self.ordner / autobackup.STAND_DATEI).exists())


if __name__ == "__main__":
    unittest.main()
