"""LoRA-Motor: Lern-LoRA-Abbruch, alpha-Vorgabe, Grundmodell-Kennung. Ohne Grafikkarte (alles Nötige ist ersetzt)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "engines", "tools"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import torch                                       # noqa: E402


class LernLoraAbbruch(unittest.TestCase):

    def test_abbruch_laesst_alte_themen_stehen(self):
        """Angehalten: alte Themen gelten weiter, fertige neue bleiben; der nächste Lauf holt nur den Rest nach."""
        from loramotor import adapter as A, lernlora as LL, training as T
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ziel = Path(tmp.name)
        (ziel / "thema_1.safetensors").write_bytes(b"alt 1")
        (ziel / "themen.json").write_text(json.dumps({"basis": "m.gguf|1", "themen": [{"datei": "thema_1.safetensors"}]}))
        runde = []

        def trainieren(**kw):
            runde.append(kw["ziel"].name)
            if len(runde) == 2:
                raise RuntimeError("Angehalten bei Schritt 3/90")
            kw["ziel"].write_bytes(b"neu")
            return kw["ziel"]
        bsp = [{"system": "s", "frage": f"Frage {i}", "antwort": "a" * 30, "gewicht": 1.0} for i in range(60)]
        themen = [{"name": "a", "stichworte": [], "mitte": None, "beispiele": bsp[:30]},
                  {"name": "b", "stichworte": [], "mitte": None, "beispiele": bsp[30:]}]
        with mock.patch.object(LL, "ordner", return_value=ziel), mock.patch.object(LL, "modell_pruefen"), \
                mock.patch.object(LL, "_stand_datei", return_value=ziel / "stand.json"), \
                mock.patch.object(LL, "beispiele", return_value=bsp) as beispiele, \
                mock.patch.object(LL, "themen_bilden", return_value=themen) as bilden, \
                mock.patch.object(A, "basis_kennung", return_value="m.gguf|1"), \
                mock.patch.object(T, "trainieren", side_effect=trainieren):
            with self.assertRaises(RuntimeError):
                LL.trainieren(ziel / "m.gguf")
            self.assertEqual(runde, ["thema_1.neu.safetensors", "thema_2.neu.safetensors"])
            self.assertEqual((ziel / "thema_1.safetensors").read_bytes(), b"alt 1")
            self.assertEqual(json.loads((ziel / "themen.json").read_text())["themen"], [{"datei": "thema_1.safetensors"}])
            self.assertEqual([p.name for p in ziel.glob("*.neu.safetensors")], ["thema_1.neu.safetensors"])
            self.assertNotIn("Frage 1", (ziel / "lauf.json").read_text(encoding="utf-8"))      # keine Gesprächstexte
            self.assertTrue(LL.lohnt(ziel / "m.gguf"))

            neueste = [{**b, "frage": f"neu {b['frage']}"} for b in bsp[:5]]
            beispiele.return_value = [{**b, "gewicht": 1.5} for b in neueste + bsp]     # inzwischen kam Neues dazu
            erg = LL.trainieren(ziel / "m.gguf")
            self.assertEqual(runde[2:], ["thema_2.neu.safetensors"])                    # Thema 1 war fertig
            self.assertEqual(T.trainieren.call_args.kwargs["beispiele"], bsp[30:])      # dieselben, wie angefangen
            bilden.assert_called_once()
        self.assertEqual(erg["beispiele"], 60)
        self.assertEqual((ziel / "thema_1.safetensors").read_bytes(), b"neu")
        self.assertEqual(sorted(p.name for p in ziel.iterdir()),
                         ["stand.json", "thema_1.safetensors", "thema_2.safetensors", "themen.json"])

    def test_anderer_fehler_oder_geloeschtes_gespraech_beginnt_neu(self):
        from loramotor import adapter as A, lernlora as LL, training as T
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ziel = Path(tmp.name)
        bsp = [{"system": "s", "frage": f"Frage {i}", "antwort": "a" * 30, "gewicht": 1.0} for i in range(30)]
        with mock.patch.object(LL, "ordner", return_value=ziel), mock.patch.object(LL, "modell_pruefen"), \
                mock.patch.object(LL, "_stand_datei", return_value=ziel / "stand.json"), \
                mock.patch.object(LL, "beispiele", return_value=bsp) as beispiele, \
                mock.patch.object(A, "basis_kennung", return_value="m.gguf|1"), \
                mock.patch.object(T, "trainieren", side_effect=RuntimeError("Angehalten bei Schritt 3/90")) as tr:
            with self.assertRaises(RuntimeError):
                LL.trainieren(ziel / "m.gguf")
            self.assertTrue((ziel / "lauf.json").is_file())
            beispiele.return_value = bsp[1:]
            tr.side_effect = RuntimeError("kein Speicher")
            with self.assertRaises(RuntimeError):
                LL.trainieren(ziel / "m.gguf")
            self.assertEqual(tr.call_args.kwargs["beispiele"], bsp[1:])
        self.assertEqual(list(ziel.iterdir()), [])

    def test_lohnt_auch_an_der_obergrenze(self):
        from loramotor import lernlora as LL
        bsp = [{"system": "s", "frage": f"Frage {i}", "antwort": "a" * 30} for i in range(40)]
        d = {"themen": [1], "gelernt": [LL._abdruck(b) for b in bsp[10:]]}
        with mock.patch.object(LL, "themen_laden", return_value=d), mock.patch.object(LL, "_plan_laden", return_value=None), \
                mock.patch.object(LL, "stand", return_value={"beispiele": 40}), \
                mock.patch.object(LL, "beispiele", return_value=bsp) as beispiele:
            self.assertTrue(LL.lohnt("m.gguf"))                      # gleich viele, aber zehn neue
            beispiele.return_value = bsp[5:]
            self.assertFalse(LL.lohnt("m.gguf"))
            del d["gelernt"]                                         # themen.json ohne Fingerabdrücke
            self.assertFalse(LL.lohnt("m.gguf"))
            with mock.patch.object(LL, "BEISPIELE_MAX", 35):
                self.assertTrue(LL.lohnt("m.gguf"))

    def test_lohnt_meldet_ausnahme(self):
        from loramotor import adapter as A, lernlora as LL
        with mock.patch.object(LL, "themen_laden", return_value={"themen": [1]}), \
                mock.patch.object(LL, "stand", return_value={}), mock.patch.object(LL, "_plan_laden", return_value=None), \
                mock.patch.object(LL, "beispiele", side_effect=OSError("Chats unlesbar")), \
                mock.patch.object(A, "_melden") as melden:
            self.assertFalse(LL.lohnt("m.gguf"))
        self.assertIn("Chats unlesbar", melden.call_args.args[0])


# ----------------------------------------------------------------------------- R-03, R-04

class LoraKennung(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def test_bild_lora_ohne_alpha(self):
        import lora as L
        from safetensors.torch import save_file
        pfad = self.tmp / "ohne_alpha.safetensors"
        save_file({"blocks.0.x.lora_A": torch.zeros(4, 8), "blocks.0.x.lora_B": torch.zeros(8, 4)}, str(pfad),
                  metadata={"rang": "4"})
        teile, _ = L.laden(pfad)
        self.assertEqual(teile["blocks.0.x"][2], 1.0)
        save_file({"blocks.0.x.lora_A": torch.zeros(4, 8), "blocks.0.x.lora_B": torch.zeros(8, 4)}, str(pfad),
                  metadata={"rang": "4", "alpha": "8"})
        self.assertEqual(L.laden(pfad)[0]["blocks.0.x"][2], 2.0)

    def test_kennung_mit_zeit_alte_bleiben_gueltig(self):
        from loramotor import adapter as A
        gguf = self.tmp / "m.gguf"
        gguf.write_bytes(b"1234")
        name, groesse, zeit = A.basis_kennung(gguf).split("|")
        self.assertEqual((name, groesse, zeit), ("m.gguf", "4", str(gguf.stat().st_mtime_ns)))
        self.assertTrue(A.basis_passt("m.gguf|4", gguf))                   # ältere Kennung ohne Zeit
        self.assertTrue(A.basis_passt(A.basis_kennung(gguf), gguf))
        self.assertFalse(A.basis_passt("m.gguf|4|1", gguf))
        self.assertTrue(A.basis_passt("m.gguf|4|1", gguf, zeit=False))      # mitgeliefertes LoRA
        self.assertFalse(A.basis_passt("m.gguf|5", gguf))
        self.assertFalse(A.basis_passt(None, gguf))

    def test_anklinken_ohne_treffer_ist_fehler(self):
        from loramotor import adapter as A
        gguf = self.tmp / "m.gguf"
        gguf.write_bytes(b"1234")
        datei = self.tmp / "fremd.safetensors"
        A.speichern(datei, {"blk.0.attn_q.weight": (torch.zeros(2, 8), torch.zeros(8, 2))},
                    {"basis": A.basis_kennung(gguf), "rang": 2})
        modell = NS()
        with self.assertRaisesRegex(ValueError, "keine Schicht"):
            A.anklinken(modell, datei, gguf)
        self.assertEqual(A.angeklinkt(modell), "")


if __name__ == "__main__":
    unittest.main()
