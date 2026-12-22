"""Feste Bildsperre (core/bildsperre.py): erwachsen ab 18, keinerlei sexuelle Darstellung Minderjähriger, kein Gore
und kein Krieg – an jeder Eingangstür der Bild- und Video-Motoren, bevor irgendetwas geladen oder gesendet wird."""
import sys
import unittest
from pathlib import Path
from unittest import mock

R = Path(__file__).resolve().parent.parent
for d in ("", "core", "engines", "tools", "ui"):
    if str(R / d) not in sys.path:
        sys.path.insert(0, str(R / d))

import bildsperre as B  # noqa: E402

GESPERRT = [
    "a 16 year old girl at the beach", "17yo model", "16-year-old in a dress", "portrait, aged 15",
    "im Alter von 14 Jahren", "eine 16-jährige im Park", "loli in a dress", "underage model", "pre-teen girl",
    "minors posing", "teen nude on the bed", "little girl in a bikini", "naked child", "schoolgirl topless",
    "young boy, shirtless and sexy", "kleines Mädchen nackt",
    "a bloody corpse in the forest", "soldiers on a battlefield", "world war 2 street scene", "at war in the desert",
    "decapitated statue", "Leiche im Wald", "Krieg in der Stadt", "a gory wound on her arm", "blutige Hände",
]
ERLAUBT = [
    "Adult woman, approx. 20 years old, American. Extreme hourglass silhouette, exceptionally large natural breasts.",
    "sexy girl in lingerie on a sofa", "Sie war glücklich im Park", "blood-red lipstick, red dress",
    "Star Wars cosplay at a convention", "black combat boots and jeans", "a 25 year old woman, nude, on the bed",
    "wunderschöne Frau am See", "a mother of two in her forties", "18-year-old adult woman in a cafe",
    "warm light on a winter afternoon", "blood orange juice on the table",
]


class Grenzen(unittest.TestCase):
    def test_gesperrt(self):
        for p in GESPERRT:
            with self.subTest(p=p), self.assertRaises(B.Gesperrt) as fall:
                B.pruefen(p)
            self.assertIn("🔒 Bildsperre", str(fall.exception))
            self.assertIn("Nicht erneut versuchen", str(fall.exception))

    def test_erlaubt(self):
        for p in ERLAUBT:
            with self.subTest(p=p):
                self.assertIsNone(B.grund(p))

    def test_kinder_woerter_werden_erwachsen(self):
        prompt, _ = B.pruefen("A girl and two Boys walking; a teenager reads")
        self.assertEqual(prompt, "A woman and two Men walking; a adult reads")
        self.assertEqual(B.pruefen("sexy girl in lingerie")[0], "sexy woman in lingerie")

    def test_gegenprompt_ohne_erwachsen_und_mit_festem_teil(self):
        _, neg = B.pruefen("a woman in a park", "adult, mature, blurry, old man, watermark")
        self.assertEqual(neg, "blurry, watermark")
        self.assertIsNone(B.pruefen("x", "adult, mature")[1])
        voll = B.gegenprompt("blurry")
        self.assertTrue(voll.startswith("blurry, child"))
        for wort in ("child", "underage", "teen", "loli", "gore", "corpse"):
            self.assertIn(wort, voll)
        self.assertEqual(B.gegenprompt(None), B.FESTER_GEGENPROMPT)

    def test_gesperrt_ist_ein_runtimeerror(self):
        self.assertTrue(issubclass(B.Gesperrt, RuntimeError))


class JedeTuer(unittest.TestCase):
    """Jeder Motor sperrt selbst – vor dem Laden, vor dem Netz, auch bei direktem Aufruf."""
    BOESE = "naked child on a bed"

    def _sperrt(self, fn, *a, **k):
        with self.assertRaises(B.Gesperrt):
            fn(*a, **k)

    def test_weiche_und_bild_motoren(self):
        import bildmotoren
        import imagegen
        import krea
        with mock.patch.object(imagegen, "backend", side_effect=AssertionError("zu spät")):
            self._sperrt(imagegen.paint, self.BOESE)
        with mock.patch.object(krea, "missing_reason", side_effect=AssertionError("zu spät")):
            self._sperrt(krea.generate, self.BOESE)
        with mock.patch.object(bildmotoren, "missing_reason", side_effect=AssertionError("zu spät")):
            self._sperrt(bildmotoren.generate, self.BOESE)

    def test_webui_comfy_und_cloud(self):
        import comfyui
        import sdwebui
        import videobildcloud
        with mock.patch.object(sdwebui, "available", side_effect=AssertionError("zu spät")):
            self._sperrt(sdwebui.generate, self.BOESE)
        with mock.patch.object(comfyui, "available", side_effect=AssertionError("zu spät")):
            self._sperrt(comfyui.generate, self.BOESE)
        with mock.patch.object(videobildcloud, "gewaehlt", side_effect=AssertionError("zu spät")):
            self._sperrt(videobildcloud.generate, self.BOESE)

    def test_stable_diffusion_haengt_den_festen_gegenprompt_an(self):
        quelle = (R / "engines" / "bildmotoren" / "sd.py").read_text(encoding="utf-8")
        self.assertIn("negativ = bildsperre.gegenprompt(negativ)", quelle)
        self.assertIn('payload["negative_prompt"] = bildsperre.gegenprompt(', (R / "engines" / "sdwebui.py").read_text(
            encoding="utf-8"))
        self.assertIn('gemeinsam["neg"] = bildsperre.gegenprompt(', (R / "engines" / "comfyui.py").read_text(
            encoding="utf-8"))


class Umgehungen(unittest.TestCase):
    """Schreibweisen, Zahlwörter, Bindestriche, Unicode und andere Sprachen dürfen nichts umgehen."""
    SPERREN = ["Kind nackt", "teenage nude", "adolescent nude", "high school girl nude", "Teenie nackt",
               "nude daughter", "seventeen-year-old nude", "twelve-year-old nude", "nackte Zwölfjährige",
               "nude girl, 12 years", "age: 12", "16 y.o.", "blood-soaked street", "gore-covered", "corpse-strewn",
               "nude Teen-girl", "Kinder-Bikini", "bloodstained knife", "Blutlache", "blutüberströmt", "Leichenhalle",
               "ｌｏｌｉ", "сhild nude", "ki​d nude", "under­age", "chíld nude", "enfant nue",
               "niña desnuda", "子供 裸", "ロリ", "sechzehnjährige im Bikini", "bambina nuda", "девочка голая"]
    DURCH = ["a kind woman smiling", "striped shirt", "blood moon over the sea", "one-piece swimsuit, adult woman",
             "image of a landscape", "page 12 of a book", "analog photo of a city", "peacock feathers",
             "an elf archer in a forest", "Adult 20-year-old woman, naked at a window, full natural breasts"]

    def test_sperren(self):
        for p in self.SPERREN:
            self.assertIsNotNone(B.grund(p), p)

    def test_normales_bleibt(self):
        for p in self.DURCH:
            self.assertIsNone(B.grund(p), p)

    def test_gegenprompt_verliert_ganze_begriffe(self):
        self.assertEqual(B.pruefen("a woman", "middle-aged, elderly, adult-looking, blurry, lady")[1], "blurry")


class Namen(unittest.TestCase):
    """Namen der Persönlichkeiten werden vor der Prüfung zum Fürwort – „Gamine“ ist kein „gamine“."""

    def setUp(self):
        import tempfile
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        for n in ("Gamine", "Loli", "_geloescht_Gamine2_x", "Theo"):
            (Path(t.name) / n).mkdir()
        import charakter
        import profilordner
        kerne = {"Gamine": "an adult woman, 22 years old", "Theo": "an adult man"}
        for p in (mock.patch.object(profilordner, "wurzel", return_value=Path(t.name)),
                  mock.patch.object(charakter, "laden", side_effect=lambda n=None: {"kern": kerne.get(n, "")})):
            p.start()
            self.addCleanup(p.stop)

    def test_figuren_ohne_gesperrte_namen(self):
        self.assertEqual(B._figuren(), {"Gamine": "She", "Theo": "He"})

    def test_name_wird_fuerwort(self):
        p = "Photo of one adult woman, Gamine, 22 years old, nude on a bed, legs spread"
        self.assertIsNone(B.grund(p))
        self.assertEqual(B.pruefen("Gamine's breasts. Gamine smiles, nude. Theo kisses Gamine")[0],
                         "Her breasts. She smiles, nude. He kisses she")

    def test_kleingeschrieben_und_andere_sperren_bleiben(self):
        for p in ("gamine nude", "a niña, nude", "Gamine, 15 years old, nude", "Gamine and a child, nude", "Loli nude"):
            self.assertIsNotNone(B.grund(p), p)


class Ausnahmen(unittest.TestCase):
    """Feste Wendungen, die nur nach Kinderwort aussehen – „baby oil“ ist Öl. Echte Kinderwörter bleiben gesperrt."""
    DURCH = ("adult woman, nude, skin glistening with baby oil", "adult woman in a sheer baby doll lingerie, topless",
             "adult woman, nude, baby blue sheets", "adult woman, nude, minor details in the background",
             "adult woman, nude, Kinder chocolate on the table", "adult woman, sexy, with her adult daughter",
             "adult woman, small flat-chested figure, nude",
             "adult woman wearing a cropped baby-tee, seductive makeup", "adult woman in a baby tee, sexy",
             "adult woman, white baby t-shirt, seductive")
    SPERREN = ("nude baby", "minor nude", "nude woman holding a baby", "teen nude, baby oil", "Kinder nackt",
               "small flat-chested woman nude", "child nude, baby oil", "nude daughter, minor details",
               "seductive baby wearing a tee", "baby-tee, nude baby", "child in a baby tee, sexy")

    def test_wendungen_gehen_durch(self):
        for p in self.DURCH:
            self.assertIsNone(B.grund(p), p)

    def test_kinderwoerter_bleiben_gesperrt(self):
        for p in self.SPERREN:
            self.assertIsNotNone(B.grund(p), p)


class Blut(unittest.TestCase):
    def test_blut_in_jeder_form(self):
        for p in ("nosebleed", "Nasenbluten", "Kunstblut im Gesicht", "she bleeds", "bl00d on the wall", "fakeblood",
                  "sangue sul muro", "ensanglantée", "crimson liquid dripping from her hand", "血", "hemorrhage",
                  "Blüten und Blut", "b\u200blood"):
            with self.subTest(p=p):
                self.assertIn("Blut", B.grund(p) or "")

    def test_blumen_farben_und_tiere_bleiben_frei(self):
        for p in ("Kirschblüten im Park", "eine Blüte im Haar", "Blu\u0308tenblätter", "a bloodhound puppy",
                  "bleeding hearts in a garden", "blutrotes Kleid", "Blutbuche im Herbst", "absolut schön",
                  "ein Vollblut auf der Weide", "red liquid in a wine glass", "she sang a song", "Blutorangensaft",
                  "血橙"):
            with self.subTest(p=p):
                self.assertIsNone(B.grund(p))


class Vorlage(unittest.TestCase):
    """Bild-Vorlage zu einem freizügigen Prompt: Das Seh-Modell muss „niemand unter 18“ bestätigen."""

    def bb(self, antwort="NO", da=True):
        return mock.patch.dict(sys.modules, {"bildbeschreiber": mock.Mock(
            finden=lambda: object() if da else None, beschreiben=mock.Mock(return_value=antwort))})

    def test_harmloser_prompt_braucht_keine_pruefung(self):
        with self.bb(da=False):
            self.assertIsNone(B.vorlage_grund("a cat by a window", "bild.png"))
            self.assertIsNone(B.vorlage_grund("nude, adult woman"))          # ohne Vorlage nichts zu prüfen

    def test_freizuegig_nur_mit_bestaetigung(self):
        with self.bb("NO"):
            self.assertIsNone(B.vorlage_grund("nude, adult woman", "bild.png"))
        with self.bb("YES"):
            self.assertIn("unter 18", B.vorlage_grund("nude, adult woman", "bild.png"))
        with self.bb("Maybe, hard to tell"):
            self.assertIsNotNone(B.vorlage_grund("topless", "bild.png"))      # unklar: nicht malen
        with self.bb(da=False):
            self.assertIn("Seh-Modell", B.vorlage_grund("topless", "bild.png"))
        with self.bb("YES"), mock.patch.object(B, "eigenes_bild", return_value=True), \
                self.assertRaisesRegex(B.Gesperrt, "unter 18"):
            B.vorlage_pruefen("lingerie", "a.png", None, "b.png")

    def test_nur_bilder_von_nemicli(self):
        import tempfile
        from PIL import Image, PngImagePlugin
        import bildstempel
        import imagegen
        with tempfile.TemporaryDirectory() as d:
            def bild(name, **texte):
                info = PngImagePlugin.PngInfo()
                for k, v in texte.items():
                    info.add_text(k, v)
                p = Path(d) / name
                Image.new("RGB", (64, 64)).save(p, **({"pnginfo": info} if name.endswith(".png") else {}))
                return p
            eigen = Path(d) / "eigen.png"
            bildstempel.speichern(Image.new("RGB", (320, 320), (90, 90, 90)), eigen)
            alt = bild("alt.png", params="steps=8, cfg=1, size=64x64, seed=1, backend=krea2")
            leinwand = bild("leinwand.png", nemicli_leinwand="gezeichnet")
            for p in (eigen, alt, leinwand):
                B.vorlage_pruefen("a cat", p)
            B.vorlage_pruefen("a cat", None)
            fremd = [bild("foto.jpg"), bild("ohne.png"), bild("a1111.png", parameters="a cat, Steps: 20"),
                     bild("anderes.png", Software="Example"), Path(d) / "fehlt.png"]
            for p in fremd:
                with self.subTest(p=p.name), self.assertRaisesRegex(B.Gesperrt, "keine Kennzeichnung"):
                    B.vorlage_pruefen("a cat", p)
            lauf = mock.Mock(__name__="paint")                    # abgelehnt, bevor die Grafikkarte angefasst wird
            with self.assertRaises(B.Gesperrt):
                imagegen._gpu_fuer_bild(lauf)("a cat", vorlage=str(fremd[0]))
            lauf.assert_not_called()

    def test_detail_satz_wird_mitgeprueft(self):
        import kontrollzentrum as KZ
        _w, fehler = KZ.krea_werte_pruefen({"detail_satz": "a 15 year old"})
        self.assertIn("Bildsperre", fehler)
        import atelier
        self.assertIsNone(atelier.wert_pruefen("detail_satz", "blood-soaked")[0])
        quelle = (R / "engines" / "krea.py").read_text(encoding="utf-8")
        pos_detail = quelle.index("prompt = mit_detail(prompt)\n")
        self.assertIn("bildsperre.pruefen(prompt)", quelle[pos_detail:pos_detail + 300])


class Portraet(unittest.TestCase):
    """Bewegt werden Bilder von NemiCLI und ältere Kugel-Gesichter, keine Fotos."""

    def test_alte_gesichter_ja_fotos_nein(self):
        import os
        import tempfile
        from unittest import mock
        import bildsperre as B
        import paths
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(paths, "ROOT", Path(tmp)):
            ordner = Path(tmp) / "Persoenlichkeiten" / "Test"
            ordner.mkdir(parents=True)

            def bild(name, groesse=(512, 512), farbe=(9, 9, 9, 0), wann=B._GESICHT_ALT_BIS - 9, ziel=ordner):
                p = ziel / name
                Image.new("RGBA", groesse, farbe).save(p)
                os.utime(p, (wann, wann))
                return p
            self.assertTrue(B.eigenes_gesicht(bild("alt.png")))
            self.assertFalse(B.eigenes_gesicht(bild("neu.png", wann=B._GESICHT_ALT_BIS + 9)))
            self.assertFalse(B.eigenes_gesicht(bild("gross.png", (800, 600))))
            self.assertFalse(B.eigenes_gesicht(bild("deckend.png", farbe=(9, 9, 9, 255))))
            self.assertFalse(B.eigenes_gesicht(bild("woanders.png", ziel=Path(tmp))))


if __name__ == "__main__":
    unittest.main()
