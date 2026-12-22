"""Prompt-Schmied: Erkenner für Krea-2-Prompts, einmalige Rückgabe an die KI, Lerner aus Bildurteilen."""
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for d in ("core", "tools", "engines", "ui"):
    p = str(ROOT / d)
    if p not in sys.path:
        sys.path.insert(0, p)

from PIL import Image, PngImagePlugin   # noqa: E402

import actions                           # noqa: E402
import imagegen                          # noqa: E402
import krea                              # noqa: E402
import promptschmied as PS               # noqa: E402

GUT = ("A portrait photograph of an adult woman with long wavy hair sitting by a café window. Soft window "
       "light falls across her face, sharp focus on the eyes, shallow depth of field, 85mm lens.")


def _kennungen(prompt):
    return [k for k, _h in PS.pruefen(prompt)]


class Erkenner(unittest.TestCase):
    def test_guter_prompt_ohne_funde(self):
        self.assertEqual(_kennungen(GUT), [])

    def test_harte_funde(self):
        self.assertIn("liste", _kennungen("woman, red hair, smile, cafe, window, bokeh, soft light, 85mm"))
        self.assertIn("verneinung", _kennungen(GUT + " There is no blur anywhere."))
        self.assertIn("gewicht", _kennungen(GUT + " (freckles:1.4)"))
        self.assertIn("qualitaet", _kennungen("masterpiece, " + GUT))
        self.assertIn("kurz", _kennungen("a cat in soft light, sharp focus"))
        self.assertIn("sprache", _kennungen("Eine Frau mit roten Haaren sitzt im Café und trägt eine Brille, "
                                            "das Licht ist weich und die Kamera ist nah dran"))

    def test_ansicht_von_hinten_widerspricht_vorne(self):
        hinten = ("A photograph of an adult woman kneeling on a bed, viewed from behind, soft lamp light, "
                  "sharp focus, 50mm lens.")
        self.assertNotIn("ansicht", _kennungen(hinten))
        self.assertNotIn("ansicht", _kennungen(hinten + " She is looking back over her shoulder with a smile."))
        for vorne in (" Her breasts are clearly visible through the fabric.",
                      " The dress is showing her bare chest.",
                      " She is looking directly at the camera.",
                      " Warm eye contact."):
            funde = dict(PS.pruefen(hinten + vorne))
            self.assertIn("ansicht", funde, vorne)
            self.assertIn("from behind", funde["ansicht"])
        self.assertNotIn("ansicht", _kennungen(GUT + " Her chest is visible above the table."))   # ohne „hinten“

    def test_text_im_bild_zaehlt_nicht(self):
        self.assertNotIn("verneinung", _kennungen(GUT + ' A sign on the wall reads "NO ENTRY".'))

    def test_licht_und_fokus_weich(self):
        prompt = "An adult woman with long wavy hair sits at a wooden table in a small café and reads a book."
        self.assertEqual(set(_kennungen(prompt)), {"licht", "fokus"})
        gezeichnet = "A watercolor illustration of a fox in a snowy forest at dawn with pine trees around it."
        self.assertNotIn("fokus", _kennungen(gezeichnet))


class Rueckgabe(unittest.TestCase):
    def setUp(self):
        PS._offen.clear()
        p = mock.patch.object(PS, "modus", return_value="an")
        p.start()
        self.addCleanup(p.stop)
        q = mock.patch.object(PS, "hinweise", return_value="")
        q.start()
        self.addCleanup(q.stop)

    def test_einmal_zurueck_dann_malen(self):
        text, vorher = PS.vorpruefen(["cat, cute, fluffy, bed, pillow, cozy"], "m")
        self.assertIn("noch nicht gemalt", text)
        self.assertIn("Schlagwortliste", text)
        text2, vorher2 = PS.vorpruefen(["cat, cute, fluffy, bed, pillow, cozy"], "m")
        self.assertIsNone(text2)                       # zweiter Aufruf malt in jedem Fall
        self.assertEqual(vorher2, "cat, cute, fluffy, bed, pillow, cozy")

    def test_weiche_funde_halten_nicht_auf(self):
        prompt = "An adult woman with long wavy hair sits at a wooden table in a small café and reads a book."
        self.assertEqual(PS.vorpruefen([prompt], "m"), (None, ""))
        self.assertIn("Kein Licht", PS.nachher([prompt]))

    def test_alte_rueckgabe_verfaellt(self):
        PS.vorpruefen(["cat, cute, fluffy, bed, pillow, cozy"], "m")
        PS._offen["zeit"] = time.time() - PS.OFFEN_S - 1
        text, _ = PS.vorpruefen(["cat, cute, fluffy, bed, pillow, cozy"], "m")
        self.assertIsNotNone(text)

    def test_aus_und_zeigen(self):
        with mock.patch.object(PS, "modus", return_value="aus"):
            self.assertEqual(PS.vorpruefen(["cat, cute, fluffy, bed, pillow, cozy"], "m"), (None, ""))
            self.assertEqual(PS.nachher(["cat"]), "")
        with mock.patch.object(PS, "modus", return_value="zeigen"):
            self.assertEqual(PS.vorpruefen(["cat"], "m"), (None, ""))
            self.assertIn("Sehr kurz", PS.nachher(["cat"]))


class Lerner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "schmied.db"

    def test_bausteine(self):
        b = PS.bausteine("A photo of a woman, shot on 85mm f/1.8 with shallow depth of field.")
        for teil in ("85mm", "f/1.8", "shallow depth", "depth field", "woman"):
            self.assertIn(teil, b)
        self.assertNotIn("of", b)

    def test_urteile_fuer_die_galerie(self):
        self.assertEqual(PS.urteile(["C:/b/x.png"], db=self.db), {})          # ohne Datenbank: nichts
        PS.merken(["C:/b/a.png", "C:/b/b.png", "C:/b/c.png"], "v8", "soft light portrait", db=self.db)
        PS.urteil("C:/b/a.png", "gut", db=self.db)
        PS.urteil("C:/B/B.PNG", "schlecht", db=self.db)                       # Groß/klein egal
        self.assertEqual(PS.urteile(["C:/b/a.png", "C:/b/b.png", "C:/b/c.png", "C:/b/fremd.png"], db=self.db),
                         {"C:/b/a.png": "gut", "C:/b/b.png": "schlecht"})

    def test_lernt_je_modell_und_ersetzt_urteil(self):
        for i in range(3):
            PS.merken([f"C:/b/gut{i}.png"], "v8", "soft window light, 85mm lens portrait", db=self.db)
            PS.merken([f"C:/b/schlecht{i}.png"], "v8", "harsh flash lighting portrait", db=self.db)
            PS.urteil(f"C:/b/gut{i}.png", "gut", db=self.db)
            PS.urteil(f"C:/b/schlecht{i}.png", "schlecht", db=self.db)
        gut, schlecht = PS.gelernt("v8", db=self.db)
        self.assertIn("window light", gut)
        self.assertIn("harsh flash", schlecht)
        self.assertEqual(PS.gelernt("v7", db=self.db), ([], []))        # anderes Modell weiß nichts
        self.assertIn("bei v8", PS.hinweise("v8", db=self.db))
        for i in range(3):                                                # Meinung geändert: zählt um
            PS.urteil(f"C:/b/gut{i}.png", "schlecht", db=self.db)
        gut, _schlecht = PS.gelernt("v8", db=self.db)
        self.assertNotIn("window light", gut)
        with PS._verbinden(self.db) as c:
            zaehler = c.execute("SELECT gut, schlecht FROM baustein WHERE modell = 'v8' AND baustein = "
                                "'window light'").fetchone()
        self.assertEqual(tuple(zaehler), (0, 3))

    def test_unbekanntes_bild_aus_png_daten(self):
        self.assertFalse(PS.urteil("C:/b/x.png", "gut", db=self.db))
        self.assertTrue(PS.urteil("C:/b/x.png", "gut", "v7", "neon glow street", db=self.db))
        self.assertFalse(PS.urteil("C:/b/x.png", "egal", db=self.db))


class PngDaten(unittest.TestCase):
    def test_ergaenzen_ohne_neu_schreiben(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "b.png"
            meta = PngImagePlugin.PngInfo()
            meta.add_text("prompt", "kern + szene")
            Image.new("RGB", (8, 8), (10, 20, 30)).save(p, pnginfo=meta)
            vorher = p.read_bytes()
            self.assertTrue(PS.png_ergaenzen(p, {"prompt_ki": "Szene mit „Umlaut“ ä", "prompt_vorher": ""}))
            t = PS.png_text(p)
            self.assertEqual((t["prompt"], t["prompt_ki"]), ("kern + szene", "Szene mit „Umlaut“ ä"))
            self.assertNotIn("prompt_vorher", t)
            self.assertTrue(p.read_bytes().startswith(vorher[:-12]))
            with Image.open(p) as im:
                self.assertEqual(im.getpixel((0, 0)), (10, 20, 30))

    def test_kein_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "x.png"
            p.write_bytes(b"kein bild")
            self.assertFalse(PS.png_ergaenzen(p, {"a": "b"}))
            self.assertEqual(p.read_bytes(), b"kein bild")


class Werkzeug(unittest.TestCase):
    """bild_malen: erst zurück zur Überarbeitung, der zweite Aufruf malt und merkt sich den Vorgänger."""

    def setUp(self):
        PS._offen.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bild = Path(self.tmp.name) / "bild.png"
        meta = PngImagePlugin.PngInfo()
        meta.add_text("model", "krea-test")
        Image.new("RGB", (8, 8)).save(self.bild, pnginfo=meta)
        for ziel, attr, wert in ((imagegen, "missing_reason_aktiv", lambda: None),
                                 (imagegen, "backend", lambda: imagegen.KREA),
                                 (imagegen, "paint", mock.Mock(return_value=str(self.bild))),
                                 (imagegen, "gesicht_nachbessern", lambda *a, **k: None),
                                 (krea, "chosen_model", lambda: "krea-test"),
                                 (actions, "_figur_auto", lambda a, s: ""),
                                 (actions, "_figur", lambda a, s: (s, None, None, "")),
                                 (actions, "_ueberlang", lambda p: 0),
                                 (actions.os, "startfile", lambda p: None),
                                 (PS, "modus", lambda: "an"),
                                 (PS, "DB", Path(self.tmp.name) / "schmied.db")):
            p = mock.patch.object(ziel, attr, wert)
            p.start()
            self.addCleanup(p.stop)

    def test_zurueck_dann_gemalt(self):
        erst = actions._bild_malen({"prompt": "girl, cafe, smile, window, bokeh, coffee"})
        self.assertIsInstance(erst, actions.ActionResult)
        self.assertFalse(erst.ok)
        self.assertIn("noch nicht gemalt", erst.text)
        imagegen.paint.assert_not_called()
        dann = actions._bild_malen({"prompt": GUT})
        self.assertIn("Bild fertig", str(getattr(dann, "text", dann)))
        imagegen.paint.assert_called_once()
        t = PS.png_text(self.bild)
        self.assertEqual(t["prompt_ki"], GUT)
        self.assertEqual(t["prompt_vorher"], "girl, cafe, smile, window, bokeh, coffee")
        self.assertTrue(PS.urteil(self.bild, "gut"))

    def test_anderer_motor_ungeprueft(self):
        with mock.patch.object(imagegen, "backend", lambda: "webui"):
            erg = actions._bild_malen({"prompt": "girl, cafe, smile, window, bokeh, coffee"})
        self.assertIn("Bild fertig", str(getattr(erg, "text", erg)))


SZENE = "She is buckling a high heel on the edge of the bed, warm lamp light, soft shadows, candid 35mm photo."


def _figur_kennungen(szene, fw="She"):
    return [k for k, _h in PS.figur_pruefen(szene, fw)]


class Figur(unittest.TestCase):
    """Malt sich die Figur selbst: Szene mit ihrem Fürwort, ohne zweites Aussehen, nicht als Roman."""

    def test_gute_szene_ohne_funde(self):
        self.assertEqual([], _figur_kennungen(SZENE))
        self.assertEqual([], _figur_kennungen("She is sitting on a bed, warm light catches her hair, 35mm photo."))
        self.assertEqual([], _figur_kennungen("She kisses a man in the rain, he holds her waist, neon light."))
        self.assertEqual([], _figur_kennungen("He is fixing a bike in a garage, a woman hands him a wrench.", "He"))

    def test_fremde_person_statt_fuerwort(self):
        for szene in ("An adult woman is buckling a high heel on the bed, lamp light, 35mm photo.",
                      "A cinematic photograph of a young woman pressed against a window. She smiles.",
                      "Photograph from behind of one adult woman leaning over the bed, warm light."):
            funde = dict(PS.figur_pruefen(szene, "She"))
            self.assertIn("figur_fremd", funde, szene)
            self.assertIn("„She is …“", funde["figur_fremd"])
        self.assertIn("„They are …“", dict(PS.figur_pruefen("A person sits on a bench at dusk.", "They"))["figur_fremd"])

    def test_ich_form(self):
        self.assertIn("figur_ich", _figur_kennungen("I stand in the park at dusk, my jacket open, 35mm photo."))
        self.assertNotIn("figur_ich", _figur_kennungen(SZENE + ' A sign reads "I love you".'))

    def test_zweites_aussehen(self):
        funde = dict(PS.figur_pruefen("She, a 22-year-old with long wavy chestnut hair, freckles and a curvy "
                                      "figure, leans on the bar, her full natural breasts visible.", "She"))
        self.assertIn("figur_aussehen", funde)
        for wort in ("22-year-old", "long wavy chestnut hair", "freckles", "curvy figure"):
            self.assertIn(wort, funde["figur_aussehen"])

    def test_roman(self):
        lang = SZENE + " " + " ".join(["The room is quiet and warm."] * 20)
        self.assertIn("figur_roman", _figur_kennungen(lang))

    def test_rueckgabe_nur_mit_figur(self):
        PS._offen.clear()
        self.addCleanup(PS._offen.clear)
        szene = ("An adult woman is buckling a high heel on the edge of the bed, warm lamp light, soft shadows, "
                 "candid 35mm photograph, sharp focus on the hands.")
        with mock.patch.object(PS, "modus", return_value="an"), mock.patch.object(PS, "hinweise", return_value=""):
            self.assertEqual((None, ""), PS.vorpruefen([szene], "m"))            # ohne Figur: passt
            text, _ = PS.vorpruefen([szene], "m", ["She"])
            self.assertIn("zweite, fremde Person", text)
            PS._offen.clear()
            self.assertEqual((None, ""), PS.vorpruefen([SZENE.replace("35mm photo", "35mm photograph, sharp "
                                                                      "focus on the hands")], "m", ["She"]))
        with mock.patch.object(PS, "modus", return_value="zeigen"):
            self.assertIn("zweite, fremde Person", PS.nachher([szene], ["She"]))



class KameraVerneinung(unittest.TestCase):
    """„no tilt from above“ liest Krea als „from above“ – verneinte Kamerawinkel fallen weg, anderes bleibt."""

    def test_verneinte_winkel_fallen_weg(self):
        for roh, soll in (
                ("Camera at eye level, straight horizontal angle, no tilt from above, entire body in frame.",
                 "Camera at eye level, straight horizontal angle, entire body in frame."),
                ("She is kneeling on a bed. Not from above. Soft light.", "She is kneeling on a bed. Soft light."),
                ("A photo, avoid high-angle shots, warm tones", "A photo, warm tones"),
                ("Kamera auf Augenhöhe, nicht von oben, weiches Licht", "Kamera auf Augenhöhe, weiches Licht")):
            with self.subTest(roh):
                neu, weg = PS.kamera_verneinungen_streichen(roh)
                self.assertEqual(soll, neu)
                self.assertTrue(weg)

    def test_andere_verneinungen_bleiben(self):
        for roh in ("A woman without clothes, not smiling, no jewelry.", "Photo from above of a city at night.",
                    "She is not looking at the camera, soft light"):
            with self.subTest(roh):
                self.assertEqual((roh, []), PS.kamera_verneinungen_streichen(roh))

    def test_nur_prompts_der_ki(self):
        modul = mock.Mock()
        roh = "A woman on a sofa, no tilt from above, soft light"
        with mock.patch.object(imagegen, "backend", return_value="sdwebui"), \
                mock.patch.object(imagegen, "_EXTERN", {"sdwebui"}), \
                mock.patch.object(imagegen, "_extern_modul", return_value=modul):
            imagegen.paint(roh, von_ki=True)
            self.assertEqual("A woman on a sofa, soft light", modul.generate.call_args.args[0])
            imagegen.paint(roh, von_ki=False)                               # der Nutzer schreibt, was er will
            self.assertEqual(roh, modul.generate.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
