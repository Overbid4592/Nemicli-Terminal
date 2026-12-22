"""Werkzeugaufrufe in der Muttersprache des Modells: Erkenner nach Modellfamilie, Filter für alle bekannten
Formate, Code bleibt Text, unbekannte Werkzeuge und kaputte Aufrufe melden sich."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for d in ("", "core", "tools", "engines"):
    if str(ROOT / d) not in sys.path:
        sys.path.insert(0, str(ROOT / d))

import actions          # noqa: E402
import muttersprache    # noqa: E402
import werkzeugsprache  # noqa: E402

URL = "https://example.org/docs/prompting.md"


class Filter(unittest.TestCase):
    def setUp(self):
        muttersprache.MODELL = lambda: "ollama:mimo-v2.6-flash"

    def eine(self, text: str) -> tuple[dict, str]:
        acts, rest = actions.parse_actions(text)
        self.assertEqual(len(acts), 1, text)
        return acts[0], rest

    def test_json_ohne_ende_marke(self):
        a, rest = self.eine(f'Ich lese die Doku komplett durch! 💜<tool_call> {{"tool": "web_lesen", "url": "{URL}"}}')
        self.assertEqual(a, {"tool": "web_lesen", "url": URL})
        self.assertEqual(rest, "Ich lese die Doku komplett durch! 💜")

    def test_mischform_mit_aktion_tag(self):
        for ende in ("\n</aktion>", "</aktion></tool_call>", "\n</aktion>\n</tool_call>", ""):
            a, rest = self.eine('Ich prüfe.<tool_call><aktion>\n{"tool": "abfragen", "was": "proxy"}' + ende)
            self.assertEqual({"tool": "abfragen", "was": "proxy"}, a)
            self.assertEqual("Ich prüfe.", rest)

    def test_leerer_zaun_dahinter_verschwindet(self):
        for zaun in ("\n```", "\n```\n```", "\n```text\n```\n"):
            a, rest = self.eine(f'Los! <tool_call> {{"tool": "web_lesen", "url": "{URL}", "teil": 2}}{zaun}')
            self.assertEqual(a["teil"], 2)
            self.assertEqual(rest, "Los!", repr(zaun))

    def test_hermes_name_und_arguments(self):
        for args in (f'{{"url": "{URL}"}}', f'"{{\\"url\\": \\"{URL}\\"}}"'):
            a, _ = self.eine(f'<tool_call>\n{{"name": "web_lesen", "arguments": {args}}}\n</tool_call>')
            self.assertEqual(a, {"tool": "web_lesen", "url": URL})

    def test_werkzeugname_vor_dem_json(self):
        a, _ = self.eine(f'<tool_call>web_lesen {{"url": "{URL}"}}</tool_call>')
        self.assertEqual(a, {"tool": "web_lesen", "url": URL})
        a, _ = self.eine(f'<tool_call>aktion\n{{"tool": "web_lesen", "url": "{URL}"}}')       # Füllwort davor
        self.assertEqual(a, {"tool": "web_lesen", "url": URL})
        acts, _ = actions.parse_actions(f'<tool_call>aktion {{"url": "{URL}"}}')             # kein Name: nichts
        self.assertEqual(acts, [])

    def test_windows_pfad_mit_einfachem_backslash(self):
        pfad = r"E:\Beispiel\Profile\Test\Bilder\neu\bild_2026.png"
        a, rest = self.eine('Moment, ich schau 😘<tool_call>{"tool": "bild_ansehen", "pfad": "' + pfad + '"}')
        self.assertEqual(a, {"tool": "bild_ansehen", "pfad": pfad})
        self.assertEqual(rest, "Moment, ich schau 😘")
        a, _ = self.eine('<tool_call>{"name": "bild_ansehen", "arguments": {"pfad": "' + pfad + '"}}</tool_call>')
        self.assertEqual(a["pfad"], pfad)
        for name in ("llmon_json", "mistral_v7"):
            aufruf = werkzeugsprache.dialekt(name).aufruf("bild_ansehen", {"pfad": pfad}).replace("\\\\", "\\")
            self.assertIn(pfad, aufruf, name)
            a, _ = self.eine(aufruf)
            self.assertEqual(a["pfad"], pfad, name)

    def test_formate_der_datenbank(self):
        for name in muttersprache.DATENBANK:
            aufruf = werkzeugsprache.dialekt(name).aufruf("web_lesen", {"url": URL})
            a, rest = self.eine(f"Schau ich mir an. {aufruf}")
            self.assertEqual(a, {"tool": "web_lesen", "url": URL}, name)
            self.assertEqual(rest, "Schau ich mir an.", name)

    def test_kimi(self):
        a, rest = self.eine('Moment. <|tool_calls_section_begin|><|tool_call_begin|>functions.web_lesen:0'
                            f'<|tool_call_argument_begin|>{{"url": "{URL}"}}<|tool_call_end|><|tool_calls_section_end|>')
        self.assertEqual(a, {"tool": "web_lesen", "url": URL})
        self.assertEqual(rest, "Moment.")

    def test_beispiele_in_code_bleiben_text(self):
        for text in (f'So sieht es aus:\n```\n<tool_call> {{"tool": "web_lesen", "url": "{URL}"}}\n```',
                     f'Das Format ist `<tool_call> {{"tool": "web_lesen", "url": "x"}}` – nur ein Beispiel.'):
            acts, rest = actions.parse_actions(text)
            self.assertEqual(acts, [])
            self.assertIn("<tool_call>", rest)
            self.assertIsNone(actions.unparsed_action_note(text, acts))

    def test_zitat_bleibt_text(self):
        text = f'Du hattest geschrieben:\n> <tool_call> {{"tool": "web_lesen", "url": "{URL}"}}\nDas lasse ich.'
        acts, rest = actions.parse_actions(text)
        self.assertEqual(acts, [])
        self.assertIn("<tool_call>", rest)

    def test_backticks_im_wert_bleiben(self):
        a, _ = self.eine('<tool_call> {"tool": "web_lesen", "url": "' + URL + '", "notiz": "Befehl `ls` und `dir`"}')
        self.assertEqual(a["notiz"], "Befehl `ls` und `dir`")

    def test_werkzeugname_wird_nicht_ueberschrieben(self):
        a, _ = self.eine(f'<tool_call> {{"name": "web_lesen", "arguments": {{"tool": "shell", "url": "{URL}"}}}}')
        self.assertEqual(a["tool"], "web_lesen")

    def test_riesige_zahl_bringt_nichts_zum_absturz(self):
        riesig = "9" * 5000
        self.assertEqual(actions.parse_actions('<tool_call> {"tool": "web_lesen", "teil": ' + riesig + "}")[0], [])
        self.assertEqual(werkzeugsprache._wert_lesen(riesig), riesig)              # bleibt Text
        for name in muttersprache.DATENBANK:
            d = werkzeugsprache.dialekt(name)
            d.aufrufe_finden(d.aufruf("web_lesen", {"url": URL}).replace(URL, riesig))
            werkzeugsprache.aktion_teile(d, '```aktion\n{"tool": "web_lesen", "teil": ' + riesig + "}\n```")

    def test_unbekanntes_werkzeug_und_kaputtes_json_melden_sich(self):
        for text in ('<tool_call> {"tool": "gibt_es_nicht_xyz", "a": 1}',
                     f'<tool_call> {{"tool": "web_lesen", "url": "{URL}"'):
            acts, rest = actions.parse_actions(text)
            self.assertEqual(acts, [])
            self.assertIn("<tool_call>", actions.unparsed_action_note(text, acts))
            self.assertIn("<tool_call>", actions.unlesbar_fuer_ki(text))

    def test_eingeschraenkte_werkzeuge(self):
        text = f'<tool_call> {{"tool": "web_lesen", "url": "{URL}"}}'
        self.assertEqual(actions.parse_actions(text, ["zeigen"])[0], [])
        self.assertEqual(len(actions.parse_actions(text, ["web_lesen"])[0]), 1)

    def test_unsichtbare_zeichen_hinter_der_marke(self):
        for zeichen in ("\u200b", "\ufeff", "\u2060"):
            text = f'Gleich 😘<tool_call>{zeichen}{{"tool": "web_lesen", "url": "{URL}"}}'
            with self.subTest(zeichen=repr(zeichen)):
                self.assertEqual(actions.parse_actions(text)[0], [{"tool": "web_lesen", "url": URL}])

    def test_marke_im_satz_ist_kein_aufruf(self):
        text = "Ich nutze jetzt <tool_call> statt des alten Formats – klappt!"
        acts, _ = actions.parse_actions(text)
        self.assertIsNone(actions.unparsed_action_note(text, acts))
        for kaputt in ("Moment <tool_call>", '<tool_call>{"tool": "web_lesen", "ur'):
            with self.subTest(kaputt=kaputt):
                self.assertIsNotNone(actions.unparsed_action_note(kaputt, actions.parse_actions(kaputt)[0]))

    def test_aufruf_im_zitat_oder_code_meldet_sich(self):
        aufruf = f'<tool_call>{{"tool": "web_lesen", "url": "{URL}"}}'
        for text in (f"Gleich:\n> {aufruf}", f"Gleich: `{aufruf}`", f"Gleich: `{aufruf}</tool_call>`\n"):
            with self.subTest(text=text):
                acts, _ = actions.parse_actions(text)
                self.assertEqual(acts, [])                                 # Schutz bleibt: nie ausgeführt
                self.assertIn("Zitat oder Code-Block (web_lesen)", actions.unparsed_action_note(text, acts))
                self.assertIn("nie", actions.unlesbar_fuer_ki(text))
        self.assertIsNone(actions.unparsed_action_note("Hallo `code` und > Zitat", []))
        for still in (f"Beispiel:\n```\n{aufruf}\n```", f"Format: `{aufruf}` – nur ein Beispiel."):
            self.assertIsNone(actions.unparsed_action_note(still, []), still)
        frei = f"Mach ich: {aufruf}"
        self.assertIsNone(actions.unparsed_action_note(frei, actions.parse_actions(frei)[0]))

    def test_ohne_marke_bleibt_alles_wie_es_war(self):
        text = 'Hallo!\n```aktion\n{"tool": "web_lesen", "url": "https://example.org"}\n```'
        self.assertEqual(actions.einheitlich(text), text)
        self.assertEqual(len(actions.parse_actions(text)[0]), 1)

    def test_verlauf_einheitlich(self):
        roh = f'Gleich. <tool_call> {{"tool": "web_lesen", "url": "{URL}"}}'
        self.assertEqual(actions.einheitlich(roh),
                         f'Gleich. ```aktion\n{{"tool": "web_lesen", "url": "{URL}"}}\n```')


class Erkenner(unittest.TestCase):
    def test_familie_zuerst_dann_alle(self):
        self.assertEqual(muttersprache.erkennen("ollama:mimo-v2.6-flash")[0], "tool_call_json")
        self.assertEqual(muttersprache.erkennen("zai:glm-5.3")[0], "glm_xml")
        self.assertEqual(muttersprache.erkennen("gguf:gemma-4-e4b")[0], "gemma4")
        self.assertEqual(muttersprache.erkennen("mistral:devstral-small")[0], "mistral_v7")
        self.assertEqual(muttersprache.erkennen("moonshot:kimi-k3")[0], "kimi")
        for modell in ("ollama:mimo-v2.6-flash", "unbekannt:modell", ""):
            self.assertEqual(sorted(muttersprache.erkennen(modell)), sorted(muttersprache.ALLE))


if __name__ == "__main__":
    unittest.main()
