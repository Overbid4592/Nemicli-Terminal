"""Nemi-Doktor: lernt aus früheren Starts, bleibt im Alltag still, nennt Speicherleck, Hänger im Ablauf und
langsames Schreiben beim Namen und speichert keine Texte."""
import json
import os
import random
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("", "core", "engines", "tools"):
    p = str(ROOT / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import debugbericht as D          # noqa: E402
import nemidoktor as N            # noqa: E402
import version                    # noqa: E402


def minute(r: random.Random, zeit: float, nr: int = 60, **anders) -> dict:
    geladen = int(nr > 5)
    z = {"zeit": round(zeit), "version": version.VERSION, "modell": "m1", "geladen": geladen,
         "privat": int(900 + 2500 * geladen + r.gauss(0, 60)), "wachstum": int(abs(r.gauss(0, 40))),
         "vram": int(9000 * geladen + r.gauss(0, 50) * geladen), "faeden": 60 + r.randint(0, 8),
         "griffe": 1500 + r.randint(0, 150), "fehler": int(r.random() < 0.03), "bremsen": int(r.random() < 0.05),
         "start": 6 + r.random() if nr < 10 else None, "antwort": None,
         "tempo": 40 + r.gauss(0, 2) if geladen and r.random() < 0.5 else None}
    return z | anders


def folge(r: random.Random, runden: int = 12) -> list[str]:
    f = ["gestartet", "modell_laden", "modell_da"]
    for _ in range(runden):
        f += ["runde", "suche"]
        for _ in range(r.choice((0, 0, 1, 2))):
            f += ["werkzeug", "werkzeug_fehler" if r.random() < 0.03 else "werkzeug_fertig"]
        f.append("runde_ende")
        if r.random() < 0.1:
            f += ["modell_ram", "bild_laden", "bild_weg", "modell_gpu"]
    return f + ["modell_weg"]


class Grundlage(unittest.TestCase):
    def setUp(self):
        self.ordner = Path(tempfile.mkdtemp())
        for ziel, name, wert in ((N, "ordner", lambda: self.ordner), (N, "an", lambda: True)):
            p = mock.patch.object(ziel, name, wert)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(N.beenden)

    def frueher(self, starts: int = 12, minuten: int = 90) -> None:
        r = random.Random(1)
        for i in range(starts):
            beginn = time.time() - (starts - i) * 86400
            zeilen = [{"w": minute(r, beginn + 60 * m, m)} for m in range(minuten)] + [{"s": s} for s in folge(r)]
            (self.ordner / f"start_2026-01-{i + 1:02d}_10-00-00_1.jsonl").write_text(
                "\n".join(map(json.dumps, zeilen)), encoding="utf-8")

    def doktor(self) -> N.Doktor:
        d = N._doktor = N.Doktor(self.ordner / "start_2026-02-01_10-00-00_2.jsonl")
        d.lernen()
        return d


class Lernen(Grundlage):
    def test_sagt_ehrlich_dass_er_noch_lernt(self):
        self.frueher(starts=2)
        d = self.doktor()
        self.assertFalse(d.werte.bereit or d.ablauf.bereit)
        self.assertEqual(N.lage()["stufe"], "lernt")
        self.assertIn("2 von 5 Starts", N.lage()["text"])

    def test_alltag_bleibt_still(self):
        self.frueher()
        d, r = self.doktor(), random.Random(77)
        for m in range(6, 1500):
            d.minute(minute(r, time.time(), m))
        for _ in range(20):
            for s in folge(r):
                if s not in N.UNGUT:
                    d._schritt(s, time.time())
        self.assertEqual(d.hinweise, {})
        self.assertEqual(N.lage()["stufe"], "gut")

    def test_nach_einem_update_wird_nur_mitgelernt(self):
        self.frueher()
        with mock.patch.object(version, "VERSION", "99.0"):
            d, r = self.doktor(), random.Random(3)
            for _ in range(5):
                d.minute(minute(r, time.time(), privat=20000, version="99.0"))
        self.assertEqual(d.hinweise, {})
        self.assertIn("neue Version", N.lage()["text"])

    def test_auffaellige_minuten_lernt_er_erst_spaeter(self):
        self.frueher()
        r = random.Random(4)
        zeilen = [{"w": minute(r, time.time(), auffaellig=1, privat=20000)} for _ in range(50)]
        (self.ordner / "start_2026-01-30_10-00-00_1.jsonl").write_text("\n".join(map(json.dumps, zeilen)), encoding="utf-8")
        self.assertEqual(self.doktor().gelernt["minuten"], 12 * 90)

    def test_kaputte_datei_stoert_nicht(self):
        self.frueher()
        (self.ordner / "start_2026-01-31_10-00-00_1.jsonl").write_text('{"s": "runde"}\n{"w": {"pri\n[]\n', encoding="utf-8")
        self.assertTrue(self.doktor().werte.bereit)


class Erkennen(Grundlage):
    def setUp(self):
        super().setUp()
        self.frueher()
        self.d, self.r = self.doktor(), random.Random(5)

    def minuten(self, n: int = 3, **anders):
        for _ in range(n):
            self.d.minute(minute(self.r, time.time(), **anders))

    def test_wachsender_speicher(self):
        self.minuten(2, privat=5200, wachstum=1400)
        self.assertEqual(self.d.hinweise, {})                    # zwei Minuten sind noch kein Hinweis
        self.minuten(1, privat=5300, wachstum=1500)
        self.assertEqual(N.lage()["stufe"], "anders")
        self.assertIn("Speicher wächst", N.lage()["text"])

    def test_langsames_schreiben_nur_beim_selben_modell(self):
        self.minuten(4, tempo=9.0, modell="neu")
        self.assertEqual(self.d.hinweise, {})
        self.minuten(4, tempo=9.0)
        self.assertIn("Schreibtempo 9", N.lage()["text"])

    def test_weniger_speicher_ist_kein_hinweis(self):
        self.minuten(5, privat=1500, faeden=20, griffe=600)
        self.assertEqual(self.d.hinweise, {})

    def test_laden_ohne_ende(self):
        t = time.time()
        for s in ("gestartet", "modell_laden"):
            self.d._schritt(s, t)
        self.d.verarbeiten(t + N.STILL_S + 1)
        self.assertIn("Laden kommt nicht zum Ende", N.lage()["text"])

    def test_runde_ohne_antwort(self):
        t = time.time()
        for s in ("runde", "suche"):
            self.d._schritt(s, t)
        self.d.verarbeiten(t + N.STILL_S + 1)
        self.assertIn("minutenlang nichts", N.lage()["text"])

    def test_hinweis_verblasst(self):
        self.minuten(4, privat=20000)
        self.assertTrue(self.d.aktive())
        self.assertFalse(self.d.aktive(time.time() + N.NACHKLANG_S + 1))

    def test_absturz_ist_feste_regel(self):
        import fehlerwaechter as FW
        b = {"zeit": "2026-01-01T10:00:00", "pid": os.getpid(), "art": "absturz", "text": "Probe"}
        with mock.patch.object(FW, "befunde", return_value=[b]):
            self.assertEqual(N.lage()["stufe"], "fehler")


class Anschluss(Grundlage):
    def test_jeder_schritt_hat_ein_eigenes_muster(self):
        for text, soll in (("Modell laden: x (Kontext 1)", "modell_laden"), ("Werkzeug befehl …", "werkzeug"),
                           ("Werkzeug befehl fertig (1.0 s)", "werkzeug_fertig"), ("FEHLER Werkzeug befehl", "werkzeug_fehler"),
                           ("Modell entladen: 3.0 GB zurück", "modell_weg"), ("Irgendwas", None)):
            self.assertEqual(N.schritt(text), soll)
        self.assertEqual(len(N.NUMMER), len(N.SCHRITTE))

    def test_hoert_den_debugbericht_und_die_runde_mit_ohne_texte_zu_speichern(self):
        import notstopp
        d = N._doktor = N.Doktor(self.ordner / "start_x.jsonl")
        with mock.patch.object(D, "_datei", self.ordner / "bericht.log"), mock.patch.object(D, "beobachter", d.hoeren):
            notstopp.runde_aktiv(True)
            D.ereignis("Modell laden: geheimes-modell", speicher=False)
            D.ereignis("Anfrage: Systemprompt 0.1 s · Anbieter antwortet 2.5 s", speicher=False)
            try:
                raise ValueError("privater Text")
            except ValueError as e:
                D.fehler("Werkzeug geheim", e)
            notstopp.runde_aktiv(False)
        d.verarbeiten()
        zeile = d.messen(time.time())
        d.minute(zeile)
        self.assertEqual((zeile["antwort"], zeile["fehler"]), (2.5, 1))
        text = d.pfad.read_text(encoding="utf-8")
        self.assertEqual(N.lesen(d.pfad)["schritte"], ["runde", "modell_laden", "anfrage", "werkzeug_fehler", "runde_ende"])
        self.assertNotIn("geheim", text)
        self.assertNotIn("privat", text.replace('"privat"', ""))

    def test_gesundheit_und_selbstdiagnose_zeigen_ihn(self):
        import kontrollzentrum as KZ
        import selbstdiagnose as S
        with mock.patch.object(N, "lage", return_value={"stufe": "anders", "text": "🟡 anders", "hinweise": ["x"]}):
            b = next(b for b in KZ.befunde("m") if b["bereich"] == "Nemi-Doktor")
            self.assertEqual((b["stufe"], b["nebenbei"]), ("warn", True))
            self.assertIn("🟡 anders", "\n".join(S._doktor()))


if __name__ == "__main__":
    unittest.main()
