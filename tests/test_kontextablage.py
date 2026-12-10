"""Kontext-Ordner (engines/kontextablage.py): verschlüsselte Ablage des Gesprächsspeichers, Echtheitsprüfung,
Index nur mit Hashes, Suche nach dem längsten passenden Anfang – und Engine.kontext_sichern/kontext_laden.

python -m unittest tests.test_kontextablage
"""

import json
import os
import secrets
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT, ROOT / "core", ROOT / "engines"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import torch                                            # noqa: E402

import kontextablage as KA                              # noqa: E402
import tresor                                           # noqa: E402
from ggufengine.engine import Engine                    # noqa: E402
from ggufengine.models.common import KVCache            # noqa: E402

SCHLUESSEL = secrets.token_bytes(32)
KENNUNG = "eigen|test|modell.gguf"


@unittest.skipUnless(tresor.verfuegbar(), "Windows-Kryptografie fehlt")
class Grundlage(unittest.TestCase):
    def setUp(self):
        self.ordner = Path(tempfile.mkdtemp(prefix="kontextablage_"))
        self.stueck = mock.patch.object(KA, "STUECK", 1000)     # viele Stücke schon bei kleinen Dateien
        self.stueck.start()

    def tearDown(self):
        self.stueck.stop()
        shutil.rmtree(self.ordner, ignore_errors=True)

    def ablegen(self, ids, nutzlast=b"", zustaende=(), frei=True, kopf=None, kennung=KENNUNG):
        return KA.schreiben(self.ordner, kennung, list(ids), list(zustaende), frei, kopf or {"a": 1}, nutzlast,
                            schluessel=SCHLUESSEL)


class Verschluesselung(Grundlage):
    def test_hin_und_zurueck(self):
        nutzlast = os.urandom(5555)
        e = self.ablegen(range(3000), nutzlast, kopf={"tokens": list(range(10))})
        self.assertIsNotNone(e)
        roh = (self.ordner / e["datei"]).read_bytes()
        self.assertNotIn(nutzlast[:64], roh)                 # nichts im Klartext
        self.assertNotIn(b"tokens", roh)
        kopf, daten = KA.lesen(self.ordner, e, schluessel=SCHLUESSEL)
        self.assertEqual(kopf, {"tokens": list(range(10))})
        self.assertEqual(daten, nutzlast)

    def test_nutzlast_aus_datei_und_in_datei(self):
        quelle = self.ordner / "quelle.bin"
        quelle.write_bytes(os.urandom(4321))
        e = self.ablegen(range(3000), quelle)
        ziel = self.ordner / "ziel.bin"
        kopf, daten = KA.lesen(self.ordner, e, ziel=ziel, schluessel=SCHLUESSEL)
        self.assertIsNone(daten)
        self.assertEqual(ziel.read_bytes(), quelle.read_bytes())

    def test_leere_nutzlast_und_genau_ein_stueck(self):
        for laenge in (0, 1000 - 4 - len(b'{"a": 1}')):
            e = self.ablegen(range(3000 + laenge), b"x" * laenge)
            self.assertEqual(KA.lesen(self.ordner, e, schluessel=SCHLUESSEL)[1], b"x" * laenge)

    def _kaputt(self, aendern):
        e = self.ablegen(range(3000), os.urandom(3000))
        datei = self.ordner / e["datei"]
        datei.write_bytes(aendern(datei.read_bytes()))
        self.assertIsNone(KA.lesen(self.ordner, e, schluessel=SCHLUESSEL))
        self.assertFalse(datei.exists())                     # weg samt Eintrag
        self.assertEqual(KA.stand(self.ordner), (0, 0))

    def test_veraendertes_byte(self):
        self._kaputt(lambda b: b[:40] + bytes([b[40] ^ 1]) + b[41:])

    def test_letztes_stueck_fehlt(self):
        stueck = 4 + 1000 + KA.TAG
        self._kaputt(lambda b: b[:12 + 2 * stueck])

    def test_angehaengt(self):
        stueck = 4 + 1000 + KA.TAG
        self._kaputt(lambda b: b + b[12:12 + stueck])

    def test_vertauschte_stuecke(self):
        stueck = 4 + 1000 + KA.TAG
        self._kaputt(lambda b: b[:12] + b[12 + stueck:12 + 2 * stueck] + b[12:12 + stueck] + b[12 + 2 * stueck:])

    def test_falscher_schluessel(self):
        e = self.ablegen(range(3000), b"abc")
        self.assertIsNone(KA.lesen(self.ordner, e, schluessel=secrets.token_bytes(32)))

    def test_ohne_schluessel_nichts(self):
        with mock.patch.object(KA, "_schluessel", return_value=None):
            self.assertIsNone(KA.schreiben(self.ordner, KENNUNG, list(range(3000)), [], True, {}, b""))
        self.assertEqual(list(self.ordner.glob("*.kv")), [])


class Index(Grundlage):
    def test_nur_hashes(self):
        self.ablegen(range(5000), b"", kopf={"geheim": "nachricht"})
        text = (self.ordner / KA.INDEX).read_text(encoding="utf-8")
        self.assertNotIn("geheim", text)
        self.assertNotIn("4999", text.replace('"4999"', ""))    # keine Token-Liste

    def test_finden_laengster_anfang(self):
        self.ablegen(range(5000))
        ids = list(range(5000)) + [7, 8, 9]
        t = KA.finden(self.ordner, KENNUNG, ids)
        self.assertEqual(t["pos"], 5000)
        abweichend = list(range(3500)) + [1] * 2000           # weicht bei 3500 ab: Stelle 3072 (frei)
        self.assertEqual(KA.finden(self.ordner, KENNUNG, abweichend)["pos"], 3072)

    def test_mit_zustand_nur_an_stellen(self):
        self.ablegen(range(5000), zustaende=[1500, 4200], frei=False)
        abweichend = list(range(4500)) + [1] * 100
        self.assertEqual(KA.finden(self.ordner, KENNUNG, abweichend)["pos"], 4200)
        self.assertIsNone(KA.finden(self.ordner, KENNUNG, list(range(1400)) + [1] * 100))

    def test_ein_token_bleibt_und_gewinn(self):
        self.ablegen(range(5000))
        self.assertEqual(KA.finden(self.ordner, KENNUNG, list(range(5000)))["pos"], 4096)   # nicht 5000 selbst
        self.assertIsNone(KA.finden(self.ordner, KENNUNG, list(range(5001)), schon=4500))   # < MIN_GEWINN mehr
        self.assertIsNone(KA.finden(self.ordner, "andere|kennung", list(range(5001))))

    def test_kurz_wird_nicht_abgelegt(self):
        self.assertIsNone(self.ablegen(range(KA.MIN_TOKEN - 1)))

    def test_aelterer_stand_faellt_weg_gleicher_bleibt(self):
        alt = self.ablegen(range(3000))
        neu = self.ablegen(range(4000))
        self.assertFalse((self.ordner / alt["datei"]).exists())
        self.assertTrue(KA.schon_da(self.ordner, KENNUNG, list(range(4000))))
        gleich = self.ablegen(range(4000))
        self.assertEqual(gleich["datei"], neu["datei"])
        anderes = self.ablegen([5] + list(range(1, 4000)))    # anderes Gespräch: beide bleiben
        self.assertEqual(KA.stand(self.ordner)[0], 2)
        self.assertNotEqual(anderes["datei"], neu["datei"])

    def test_hoechstens_max_dateien(self):
        for i in range(KA.MAX_DATEIEN + 2):
            self.ablegen([i] + list(range(1, 3000)))
        self.assertEqual(KA.stand(self.ordner)[0], KA.MAX_DATEIEN)
        self.assertEqual(len(list(self.ordner.glob("*.kv"))), KA.MAX_DATEIEN)

    def test_manipulierter_index_zeigt_nicht_hinaus(self):
        draussen = self.ordner.parent / f"{self.ordner.name}_draussen.kv"
        draussen.write_bytes(b"bleibt")
        try:
            e = self.ablegen(range(3000))
            daten = json.loads((self.ordner / KA.INDEX).read_text(encoding="utf-8"))
            daten["eintraege"].append(dict(e, datei=f"../{draussen.name}"))
            (self.ordner / KA.INDEX).write_text(json.dumps(daten), encoding="utf-8")
            self.assertEqual(KA.stand(self.ordner)[0], 1)    # der fremde Eintrag gilt nicht
            KA.entfernen(self.ordner)
            self.assertTrue(draussen.exists())
            self.assertIsNone(KA.lesen(self.ordner, dict(e, datei=f"../{draussen.name}"), schluessel=SCHLUESSEL))
        finally:
            draussen.unlink(missing_ok=True)

    def test_anlegen_raeumt_alte_reste(self):
        modell = self.ordner / "Modell" / "m.gguf"
        modell.parent.mkdir()
        pfad = KA.anlegen(modell, "gemma4")
        self.assertEqual(pfad.name, "gemma4_kontext")
        alt, frisch, waise = pfad / "roh_alt.bin", pfad / "roh_neu.bin", pfad / f"{'a' * 16}.kv"
        for d in (alt, frisch, waise):
            d.write_bytes(b"x")
        os.utime(alt, (1, 1))
        os.utime(waise, (1, 1))
        KA.anlegen(modell, "gemma4")
        self.assertFalse(alt.exists())
        self.assertFalse(waise.exists())
        self.assertTrue(frisch.exists())                     # ein anderer Prozess schreibt sie gerade
        self.assertEqual(KA.ordner(modell, "a/b:c").name, "a_b_c_kontext")


class GespraechUndGrenzen(Grundlage):
    def ablegen(self, ids, nutzlast=b"", gespraech=None, anleitung=None, **k):
        return KA.schreiben(self.ordner, KENNUNG, list(ids), [], True, {"a": 1}, nutzlast, schluessel=SCHLUESSEL,
                            gespraech=gespraech, anleitung=anleitung)

    def test_ein_chat_eine_datei(self):
        alt = self.ablegen(range(3000), gespraech="chat-1")
        fremd = self.ablegen([9] + list(range(1, 3000)), gespraech="chat-2")
        neu = self.ablegen([7] + list(range(1, 3500)), gespraech="chat-1")   # anderer Anfang, derselbe Chat
        self.assertFalse((self.ordner / alt["datei"]).exists())
        self.assertTrue((self.ordner / fremd["datei"]).exists())
        self.assertEqual(KA.stand(self.ordner)[0], 2)
        self.assertEqual(neu["gespraech"], KA.gespraech_hash("chat-1"))
        self.assertNotIn("chat-1", (self.ordner / KA.INDEX).read_text(encoding="utf-8"))

    def test_anleitung_liegt_verschluesselt_daneben(self):
        e = self.ablegen(range(3000), gespraech="chat-1", anleitung="# Anleitung\ngeheimer Satz")
        anl = self.ordner / (e["datei"][:-3] + ".anl")
        self.assertNotIn(b"geheimer", anl.read_bytes())
        self.assertEqual(KA.anleitung(self.ordner, KENNUNG, "chat-1", schluessel=SCHLUESSEL),
                         "# Anleitung\ngeheimer Satz")
        self.assertIsNone(KA.anleitung(self.ordner, KENNUNG, "chat-2", schluessel=SCHLUESSEL))
        self.assertIsNone(KA.anleitung(self.ordner, "andere|kennung", "chat-1", schluessel=SCHLUESSEL))
        self.assertIsNone(KA.anleitung(self.ordner, KENNUNG, "chat-1", schluessel=secrets.token_bytes(32)))
        self.ablegen(range(3500), gespraech="chat-1", anleitung="# Anleitung\nneu")
        self.assertFalse(anl.exists())                       # mit dem alten Stand weg
        KA.entfernen(self.ordner)
        self.assertEqual([p.name for p in self.ordner.iterdir()], [KA.INDEX])

    def test_grenze_anzahl(self):
        with mock.patch.object(KA, "_config", return_value={"kontext_ablage_anzahl": 2}):
            for i in range(4):
                self.ablegen([i] + list(range(1, 3000)), gespraech=f"chat-{i}")
            self.assertEqual(KA.stand(self.ordner)[0], 2)
            self.assertIsNotNone(KA.finden(self.ordner, KENNUNG, [3] + list(range(1, 3001))))   # die neuesten
            self.assertIsNone(KA.finden(self.ordner, KENNUNG, [0] + list(range(1, 3001))))

    def test_grenze_bytes_neuester_bleibt_immer(self):
        groesse = self.ablegen([0] + list(range(1, 3000)), os.urandom(2000), gespraech="a")["bytes"]
        with mock.patch.object(KA, "grenzen", return_value=(10, 2 * groesse)):
            self.ablegen([1] + list(range(1, 3000)), os.urandom(2000), gespraech="b")
            self.ablegen([2] + list(range(1, 3000)), os.urandom(2000), gespraech="c")
            self.assertEqual(KA.stand(self.ordner)[0], 2)    # die älteste fällt
            riesig = self.ablegen([3] + list(range(1, 3000)), os.urandom(9000), gespraech="d")
            self.assertEqual([e["datei"] for e in KA._index(self.ordner)], [riesig["datei"]])

    def test_grenzen_aus_der_config(self):
        for cfg, erwartet in (({}, (KA.MAX_DATEIEN, KA.MAX_GB)),
                              ({"kontext_ablage_anzahl": 4, "kontext_ablage_gb": 2.5}, (4, 2.5)),
                              ({"kontext_ablage_anzahl": 0, "kontext_ablage_gb": "viel"}, (KA.MAX_DATEIEN, KA.MAX_GB)),
                              ({"kontext_ablage_anzahl": True, "kontext_ablage_gb": 0.1}, (KA.MAX_DATEIEN, KA.MAX_GB))):
            with mock.patch.object(KA, "_config", return_value=cfg):
                self.assertEqual(KA.grenzen(), (erwartet[0], int(erwartet[1] * (1 << 30))), cfg)


class FesteAnleitung(unittest.TestCase):
    """Die Anleitung bleibt im Gespräch gleich; Änderungen gehen als Nachtrag mit der Nachricht."""

    ALT = "Persönlichkeit\n\n# Hinweise\nA\n\n# Hintergrund\nfrei\n"

    def setUp(self):
        import gguflokal
        self.G = gguflokal
        self.chat = self.G.GgufChat("kein-modell")
        self.chat.chat_kennung = lambda: "chat-1"

    def test_nachtrag_nur_geaenderte_abschnitte(self):
        neu = self.ALT.replace("frei", "Grafikkarte belegt")
        text, namen = self.G.anleitung_nachtrag(self.ALT, neu)
        self.assertEqual(namen, ["# Hintergrund"])
        self.assertIn("Grafikkarte belegt", text)
        self.assertNotIn("# Hinweise", text)
        self.assertEqual(self.G.anleitung_nachtrag(self.ALT, self.ALT), ("", []))
        weg = self.G.anleitung_nachtrag(self.ALT, "Persönlichkeit\n\n# Hinweise\nA\n")
        self.assertIn("Nicht mehr gültig: # Hintergrund", weg[0])
        self.assertEqual(self.G.anleitung_nachtrag(self.ALT, "Andere\n\n" + self.ALT.split("\n\n", 1)[1])[1],
                         ["Anfang"])

    def test_nachtrag_ohne_bekannte_zeilen(self):
        nachsatz = "Fester Nachsatz am Ende."
        alt = "Persönlichkeit\n\n# Prüfen\nGesetz 1 prüfen.\n" + nachsatz + "\n"
        text, namen = self.G.anleitung_nachtrag(alt, alt.replace("Gesetz 1 prüfen", "Gesetz 1–2 prüfen"))
        self.assertEqual(namen, ["# Prüfen"])
        self.assertIn("jetzt: Gesetz 1–2 prüfen.", text)
        self.assertNotIn(nachsatz, text)                     # auch kleiner Abschnitt: nur die geänderte Zeile
        ohne = "Persönlichkeit\n" + nachsatz + "\n"          # Abschnitt kommt neu, der Nachsatz wandert mit
        text, _ = self.G.anleitung_nachtrag(ohne, alt)
        self.assertIn("# Prüfen\nGesetz 1 prüfen.", text)
        self.assertNotIn(nachsatz, text)                     # schon bekannt: weder neu noch „entfällt“
        self.assertEqual(self.G.anleitung_nachtrag("A\n\n# X\nZeile\n", "A\nZeile\n\n# X\n"), ("", []))

    def test_grosser_abschnitt_nur_geaenderte_zeilen(self):
        zeilen = [f"Regel {i}: immer freundlich bleiben und genau arbeiten." for i in range(80)]
        alt = "Persönlichkeit\n" + "\n".join(zeilen) + "\nAlarme offen: 4\n\n# Hinweise\nA\n"
        neu = alt.replace("Alarme offen: 4", "Alarme offen: 5")
        text, namen = self.G.anleitung_nachtrag(alt, neu)
        self.assertEqual(namen, ["Anfang"])
        self.assertIn("jetzt: Alarme offen: 5", text)
        self.assertNotIn("Regel 3:", text)                    # nur die geänderte Zeile
        self.assertLess(len(text), 300)
        self.assertLess(self.G._abweichung(alt, neu), 100)
        self.chat._anleitung_fest(None, alt)
        self.assertEqual(self.chat._anleitung_fest(None, neu)[0], alt)   # Seite 1 bleibt trotz großem Abschnitt

    def test_anleitung_bleibt_fest(self):
        neu = self.ALT.replace("frei", "belegt")
        self.assertEqual(self.chat._anleitung_fest(None, self.ALT), (self.ALT, ""))
        anleitung, nachtrag = self.chat._anleitung_fest(None, neu)
        self.assertEqual(anleitung, self.ALT)                # Seite 1 bleibt
        self.assertIn("belegt", nachtrag)
        self.assertEqual(self.chat._anleitung_fest(None, neu), (self.ALT, ""))      # nicht doppelt
        self.assertEqual(self.chat._anleitung_fest(None, self.ALT), (self.ALT, self.G.NACHTRAG_WIEDER))
        self.assertEqual(self.chat._anleitung_fest(None, self.ALT), (self.ALT, ""))

    def test_zu_viel_geaendert_oder_anderer_chat_neu(self):
        self.chat._anleitung_fest(None, self.ALT)
        gross = self.ALT + "\n# Neu\n" + "x" * (self.G.NACHTRAG_MAX + 10)
        self.assertEqual(self.chat._anleitung_fest(None, gross), (gross, ""))
        self.chat.chat_kennung = lambda: "chat-2"
        self.assertEqual(self.chat._anleitung_fest(None, self.ALT), (self.ALT, ""))
        self.chat.reset()
        self.assertIsNone(self.chat._anleitung)

    def test_anleitung_des_abgelegten_gespraechs(self):
        gespeichert = self.ALT.replace("frei", "damals")
        with mock.patch.object(self.G, "ablage_anleitung", return_value=gespeichert) as holen:
            anleitung, nachtrag = self.chat._anleitung_fest(None, self.ALT)
        holen.assert_called_once_with("kein-modell", None, "chat-1")
        self.assertEqual(anleitung, gespeichert)             # Prompt beginnt wie der abgelegte Cache
        self.assertIn("frei", nachtrag)
        self.chat.reset()
        fremd = "Ganz andere Persönlichkeit\n" + "y" * (self.G.NACHTRAG_MAX + 10)
        with mock.patch.object(self.G, "ablage_anleitung", return_value=fremd):
            self.assertEqual(self.chat._anleitung_fest(None, self.ALT), (self.ALT, ""))


class TresorSchluessel(unittest.TestCase):
    def test_wert_bleibt(self):
        bereich = "test_kontextablage"
        try:
            a = tresor.wert_oder_neu(bereich, "schluessel", lambda: secrets.token_hex(32))
            b = tresor.wert_oder_neu(bereich, "schluessel", lambda: "anders")
            self.assertEqual(a, b)
        finally:
            tresor.bereich_setzen(bereich, None)


# -- Engine ---------------------------------------------------------------------------

class _Modell:
    """Zwei volle KV-Caches; `rekurrent`: ein Zustand, der nur am Ende gilt."""

    def __init__(self, rekurrent: bool):
        self.caches = [KVCache(2, 32, 16384, "cpu", torch.bfloat16) for _ in range(2)]
        self.rekurrent = rekurrent
        self.zustand = torch.zeros(4)
        self.graph = None

    def checkpoint_state(self):
        return self.zustand.clone() if self.rekurrent else None

    def restore_checkpoint(self, st):
        self.zustand = st.clone()

    def reset(self):
        self.zustand = torch.zeros(4)


def _engine(rekurrent: bool) -> Engine:
    e = Engine.__new__(Engine)
    e.model = _Modell(rekurrent)
    e.device = torch.device("cpu")
    e.n_ctx = 16384
    e._mrope = False
    e._checkpoint = e._answer_checkpoint = None
    e._vorrat = []
    e.reset()
    return e


def _fuellen(e: Engine, n: int) -> list:
    keys = list(range(100, 100 + n))
    e._kv_room(n)
    for c in e._full_caches():
        c.fill(torch.randn(c.heads, n, 32, dtype=torch.bfloat16), torch.randn(c.heads, n, 32, dtype=torch.bfloat16))
    e._pos, e._keys, e._history, e._own = n, list(keys), list(keys), [i % 3 == 0 for i in range(n)]
    return keys


class EngineAblage(unittest.TestCase):
    def test_ohne_zustand_an_jeder_stelle(self):
        a = _engine(False)
        keys = _fuellen(a, 3000)
        a._checkpoint = (500, keys[:500], None)
        inhalt = a.kontext_sichern()
        self.assertTrue(inhalt["frei"])
        self.assertEqual(inhalt["ids"], keys)
        self.assertEqual(inhalt["zustaende"], [500, 3000])
        b = _engine(False)
        self.assertEqual(b.kontext_laden(inhalt["kopf"], inhalt["nutzlast"], 2048), 2048)
        self.assertEqual(b._pos, 2048)
        self.assertEqual(b._keys, keys[:2048])
        self.assertEqual(b._own, a._own[:2048])
        self.assertEqual(b._checkpoint[0], 500)
        for ca, cb in zip(a._full_caches(), b._full_caches()):
            for x, y in zip(ca.kv_echt(2048), cb.kv_echt(2048)):
                self.assertTrue(torch.equal(x, y))

    def test_mit_zustand_nur_an_seinen_stellen(self):
        a = _engine(True)
        keys = _fuellen(a, 3000)
        a.model.zustand = torch.arange(4.0)
        a._answer_checkpoint = (2500, keys[:2500], torch.full((4,), 7.0))
        inhalt = a.kontext_sichern()
        self.assertFalse(inhalt["frei"])
        self.assertEqual(inhalt["zustaende"], [2500, 3000])
        b = _engine(True)
        self.assertEqual(b.kontext_laden(inhalt["kopf"], inhalt["nutzlast"], 2048), 0)   # kein Zustand dort
        self.assertEqual(b._pos, 0)
        self.assertEqual(b.kontext_laden(inhalt["kopf"], inhalt["nutzlast"], 2500), 2500)
        self.assertTrue(torch.equal(b.model.zustand, torch.full((4,), 7.0)))
        self.assertEqual(b._answer_checkpoint[0], 2500)
        self.assertEqual(b.kontext_laden(inhalt["kopf"], inhalt["nutzlast"], 3000), 3000)
        self.assertTrue(torch.equal(b.model.zustand, torch.arange(4.0)))

    def test_passt_nicht_bleibt_wie_es_war(self):
        a = _engine(False)
        _fuellen(a, 3000)
        inhalt = a.kontext_sichern()
        b = _engine(False)
        b.model.caches = [KVCache(4, 32, 16384, "cpu", torch.bfloat16) for _ in range(2)]   # anderer Aufbau
        b._kv_list = None
        _fuellen(b, 100)
        self.assertEqual(b.kontext_laden(inhalt["kopf"], inhalt["nutzlast"], 3000), 0)
        self.assertEqual(b._pos, 100)
        c = _engine(False)
        c.n_ctx = 2000                                   # kleinerer Kontext
        self.assertEqual(c.kontext_laden(inhalt["kopf"], inhalt["nutzlast"], 3000), 0)
        self.assertEqual(c.kontext_laden(dict(inhalt["kopf"], format=99), inhalt["nutzlast"], 1000), 0)

    def test_token_muessen_zum_prompt_passen(self):
        a = _engine(False)
        keys = _fuellen(a, 3000)
        inhalt = a.kontext_sichern()
        b = _engine(False)
        _fuellen(b, 100)
        fremd = list(keys)
        fremd[1000] += 1                                 # vertauschte Datei: anderes Gespräch
        self.assertEqual(b.kontext_laden(inhalt["kopf"], inhalt["nutzlast"], 2048, fremd + [1, 2]), 0)
        self.assertEqual(b._pos, 100)                    # unverändert
        self.assertEqual(b.kontext_laden(inhalt["kopf"], inhalt["nutzlast"], 2048, keys + [1, 2]), 2048)

    def test_einfuellen_scheitert_ganz_oder_gar_nicht(self):
        a = _engine(True)
        _fuellen(a, 3000)
        inhalt = a.kontext_sichern()
        b = _engine(True)
        with mock.patch.object(KVCache, "fill", side_effect=RuntimeError("CUDA out of memory")):
            self.assertEqual(b.kontext_laden(inhalt["kopf"], inhalt["nutzlast"], 3000), 0)
        self.assertEqual((b._pos, b._keys, b._checkpoint, b._answer_checkpoint), (0, [], None, None))

    def test_nichts_zu_sichern(self):
        a = _engine(False)
        self.assertIsNone(a.kontext_sichern())
        _fuellen(a, 3000)
        a._keys[5] = ("img", 1, 0)                       # Bild im Cache
        self.assertIsNone(a.kontext_sichern())


if __name__ == "__main__":
    unittest.main()
