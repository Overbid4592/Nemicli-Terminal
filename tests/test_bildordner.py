"""Bildmodell-Ordner: ein Ordner je Familie, Einsortieren nur durch Umbenennen, Seite „Was passt?“.

python -m unittest tests.test_bildordner
"""
import json
import os
import struct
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

import bildmotoren as B                                   # noqa: E402
import bildordner as BO                                   # noqa: E402
import bildpass                                           # noqa: E402
import loraablage as LA                                   # noqa: E402
import modellorte                                         # noqa: E402

SDXL = {"input_blocks.4.1.transformer_blocks.0.attn2.to_k.weight": (640, 2048), "time_embed.0.weight": (1280, 320),
        "out.2.weight": (4, 320, 3, 3), "label_emb.0.0.weight": (1280, 2816)}
ZIMAGE = {"cap_embedder.1.weight": (3840, 2560), "context_refiner.0.x": (1,), "noise_refiner.0.x": (1,)}


def flux2(breite: int) -> dict:
    return {"double_stream_modulation_img.lin.weight": (8, 8), "txt_in.weight": (8, breite)}


def modell(pfad: Path, tensoren: dict) -> Path:
    """Modelldatei, die nur aus dem Dateikopf besteht – mehr liest die Erkennung nicht."""
    kopf = json.dumps({k: {"dtype": "F16", "shape": list(f), "data_offsets": [0, 0]} for k, f in tensoren.items()})
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_bytes(struct.pack("<Q", len(kopf)) + kopf.encode())
    return pfad


def datei(pfad: Path, inhalt: bytes = b"x") -> Path:
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_bytes(inhalt)
    return pfad


class Grundlage(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.b, self.alt = Path(t.name) / "BildgenKI", Path(t.name) / "LoRA"
        self.b.mkdir()
        for p in (mock.patch.object(B, "ORDNER", [self.b]), mock.patch.object(LA, "wurzel", return_value=self.b),
                  mock.patch.object(modellorte, "lora_alt", return_value=self.alt),
                  mock.patch.object(LA, "_pruefsummen_pfad", return_value=Path(t.name) / "summen.json")):
            p.start()
            self.addCleanup(p.stop)

    def einrichten(self, version="1"):
        return BO.einrichten(self.b, self.alt, version)


class Einsortieren(Grundlage):
    def test_neue_installation(self):
        self.assertEqual(0, self.einrichten())
        for f in BO.FAMILIEN:
            for unter in (*f.teile, f.lora):
                self.assertTrue((self.b / f.ordner / unter).is_dir(), (f.ordner, unter))
            self.assertIn(BO.HINWEIS, (self.b / f.ordner / BO.LIES_MICH).read_text(encoding="utf-8"))
        self.assertEqual(set(BO.ORDNERNAMEN), {d.name for d in self.b.iterdir() if d.is_dir()})   # nichts lose
        self.assertEqual({}, B.modelle())

    def test_loras_ziehen_um_und_behalten_ihre_pruefsumme(self):
        p = datei(self.alt / "krea2" / "stil.safetensors")
        datei(self.alt / "krea2" / "stil.preview.png")
        sha = LA.sha256(p)
        self.assertEqual(2, self.einrichten())
        neu = self.b / "Krea2" / "krea2lora" / "stil.safetensors"
        self.assertTrue(neu.is_file() and neu.with_name("stil.preview.png").is_file())
        self.assertFalse(self.alt.exists())                                # leer: weg
        with mock.patch("hashlib.sha256", side_effect=AssertionError("neu gerechnet")):
            self.assertEqual(sha, LA.sha256(neu))
        self.assertIn(neu, [Path(e["pfad"]) for e in LA.eintraege(sha=False) if e["bauart"] == "krea2"])

    def test_nie_ueberschreiben_und_unbekanntes_bleibt(self):
        alt = datei(self.alt / "sdxl" / "a.safetensors", b"alt")
        neu = datei(self.b / "SDXL" / "sdxllora" / "a.safetensors", b"neu")
        fremd = modell(self.b / "fremd.safetensors", {"irgendwas.weight": (2, 2)})
        kaputt = datei(self.b / "vae" / "kaputt.safetensors")
        self.assertEqual(0, self.einrichten())
        self.assertEqual((b"alt", b"neu"), (alt.read_bytes(), neu.read_bytes()))
        self.assertTrue(fremd.is_file() and kaputt.is_file())

    def test_lose_modelle_nach_inhalt_nicht_nach_namen(self):
        modell(self.b / "flux1-dev.safetensors", SDXL)                     # der Name lügt
        modell(self.b / "klein9.safetensors", flux2(12288))
        modell(self.b / "klein4.safetensors", flux2(7680))
        dev = modell(self.b / "dev.safetensors", flux2(15360))
        self.assertEqual(3, self.einrichten())
        self.assertTrue((self.b / "SDXL" / "flux1-dev.safetensors").is_file())
        self.assertTrue((self.b / "FLUX.2-klein-9B" / "klein9.safetensors").is_file())
        self.assertTrue((self.b / "FLUX.2-klein-4B" / "klein4.safetensors").is_file())
        self.assertTrue(dev.is_file())                                     # dev: kein Motor, bleibt liegen
        self.assertEqual("flux2klein9b", B.lora_bauart("FLUX.2-klein-9B"))
        self.assertIsNone(B.lora_bauart("dev"))

    def test_loser_tokenizer_und_leere_ordner(self):
        datei(self.b / "tokenizer_clip" / "vocab.json", b'{"<|startoftext|>": 1}')
        datei(self.b / "tokenizer_clip" / "merges.txt")
        (self.b / "text_encoders").mkdir()
        self.assertEqual(2, self.einrichten())
        self.assertTrue((self.b / "SDXL" / "tokenizer_clip" / "vocab.json").is_file())
        self.assertFalse((self.b / "tokenizer_clip").exists() or (self.b / "text_encoders").exists())
        modell(self.b / "SD1.5" / "m.safetensors", {"x": (1,)})
        orte = B._orte({"ordner": self.b / "SD1.5"}, "tokenizer_clip")
        self.assertIn(self.b / "SDXL" / "tokenizer_clip", orte)            # auch ohne Modell bei SDXL gefunden

    def test_offene_datei_kommt_spaeter_dran(self):
        p = datei(self.alt / "krea2" / "a.safetensors")
        with mock.patch.object(BO.os, "rename", side_effect=PermissionError):
            self.assertEqual(0, self.einrichten())
        self.assertTrue(p.is_file())
        self.assertIn(p, [Path(e["pfad"]) for e in LA.eintraege(sha=False)])    # alter Ort gilt weiter
        self.assertEqual(1, self.einrichten())

    def test_einmal_je_version(self):
        self.einrichten()
        p = datei(self.alt / "krea2" / "a.safetensors")
        (self.b / "Chroma" / BO.LIES_MICH).unlink()
        self.assertEqual(0, self.einrichten())
        self.assertTrue(p.is_file())
        self.assertFalse((self.b / "Chroma" / BO.LIES_MICH).exists())
        self.assertEqual(1, self.einrichten("2"))

    def test_eigene_ordner_bleiben(self):
        p = modell(self.b / "MeinModell" / "m.safetensors", SDXL)
        self.assertEqual(0, self.einrichten())
        self.assertTrue(p.is_file())
        self.assertIn("MeinModell", B.modelle())


class Wahl(Grundlage):
    def gewaehlt(self, name):
        with mock.patch("config.load", return_value={"bild_motor_modell": name}):
            return B.gewaehlt()

    def test_wahl_uebersteht_das_einsortieren(self):
        modell(self.b / "Z-Image" / "z.safetensors", ZIMAGE)
        modell(self.b / "schoen.safetensors", SDXL)
        self.assertEqual("schoen", self.gewaehlt("schoen"))
        self.einrichten()
        self.assertEqual("SDXL", self.gewaehlt("schoen"))
        modell(self.b / "SDXL" / "zweites.safetensors", SDXL)
        self.assertEqual("SDXL · schoen", self.gewaehlt("SDXL · schoen"))
        (self.b / "SDXL" / "zweites.safetensors").unlink()
        self.assertEqual("SDXL", self.gewaehlt("SDXL · schoen"))

    def test_lora_ist_nie_ein_bildmodell(self):
        modell(self.b / "SDXL" / "sdxllora" / "voll.safetensors", SDXL)
        modell(self.b / "Eigenes" / "WUNSCHLORA" / "voll.safetensors", SDXL)
        self.assertEqual({}, B.modelle())


class Ablage(Grundlage):
    def test_weitere_lora_ordner_beim_modell(self):
        p = datei(self.b / "Krea2" / "WUNSCHLORA" / "a.safetensors")
        self.assertIn(p, [Path(e["pfad"]) for e in LA.eintraege(sha=False)])
        self.assertEqual("krea2", LA._in_ablage(p)[1])

    def test_fruehere_flux2_freigabe_gilt_weiter(self):
        p = datei(self.b / "FLUX.2-klein-4B" / "flux2klein4blora" / "a.safetensors")
        with mock.patch.object(LA, "_freigaben", return_value={LA.sha256(p): {"bauart": "flux2"}}), \
                mock.patch.object(LA, "_kopf_angaben", side_effect=lambda *_: {
                    "erkannt": [], "art": "lora", "tags": [], "ausloeser": "", "typ": "", "_sperre_tags": ""}):
            self.assertTrue(LA.eintrag(p, "flux2klein4b")["freigegeben"])
            self.assertFalse(LA.eintrag(p, "krea2")["freigegeben"])


class WasPasst(Grundlage):
    def test_deckt_alle_motoren_ab(self):
        ids = {f.id for f in BO.FAMILIEN}
        self.assertEqual(ids, set(LA.BAUARTEN))
        self.assertEqual(ids, set(bildpass._FAMILIEN))
        motoren = {"flux2klein4b": "flux2", "flux2klein9b": "flux2", "sdxl": "sd", "sd15": "sd"}
        self.assertEqual(set(B.BAUARTEN) | {"krea2"}, {motoren.get(i, i) for i in ids})
        from bildmotoren.gewichte import BEKANNTE_FORMATE
        self.assertEqual(set(), {f for f in BEKANNTE_FORMATE if f} - set(bildpass._FORMATNAMEN))
        self.assertNotIn("LoHa,", bildpass.lora_abgelehnt())
        self.assertIn("DoRA", bildpass.lora_abgelehnt())

    def test_seite(self):
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        import control_fenster as CF
        import kontrollzentrum as KZ
        self.assertIn("passt", [k["id"] for k in KZ.baum()])
        lt = mock.MagicMock()
        f = CF.ControlFenster(lt)
        self.addCleanup(f.deleteLater)
        self.assertIs(f.passt, f.stapel.widget(CF.SEITEN["passt"]))
        with mock.patch.object(modellorte, "ordner", return_value=self.b):
            f._ereignis({"t": "passt", **json.loads(json.dumps(KZ.passt_daten()))})
        texte = " ".join(w.text() for w in f.passt.findChildren(CF.QLabel))
        for teil in ("FLUX.2 klein 9B", "FLUX.2 dev", "krea2lora", "V-Prediction", BO.HINWEIS):
            self.assertIn(teil, texte)


if __name__ == "__main__":
    unittest.main()
