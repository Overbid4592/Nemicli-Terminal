"""Wurzel-Module: Controllcenter ohne doppeltes TURN_LOCK, Löschen der aktiven Persönlichkeit, Antwort einfügen
nach gekürztem Verlauf, neuer WebUI-Chat, Zertifikat-Aufräumen und Signieren mit vollem PowerShell-Pfad."""
import ast
import asyncio
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for d in ("core", "tools", "engines", "ui"):
    p = str(ROOT / d)
    if p not in sys.path:
        sys.path.insert(0, p)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _funktionen(datei: str, namen: tuple, ns: dict) -> dict:
    """Die genannten Funktionen einer Datei in einen eigenen Namensraum laden."""
    baum = ast.parse((ROOT / datei).read_text(encoding="utf-8-sig"))
    knoten = [n for n in baum.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in namen]
    exec(compile(ast.Module(body=knoten, type_ignores=[]), datei, "exec"), ns)
    return ns


class ControllcenterSperre(unittest.TestCase):
    def setUp(self):
        self.holt = _funktionen("Hauptprogramm/main_dienste.py", ("_holt_turn_lock",), {})["_holt_turn_lock"]

    def test_befehle_mit_eigenem_lock(self):
        for befehl, zusatz in (("/compact", ""), ("/compact", "jetzt"), ("/kompakt", "jetzt"), ("/uebung", "jetzt"),
                               ("/code", "ein kleines Skript bauen"), ("/lernen", "uebung jetzt"), ("/update", "")):
            self.assertTrue(self.holt(befehl, zusatz), (befehl, zusatz))

    def test_ablauf_abspielen_holt_den_lock_selbst(self):
        with mock.patch.dict(sys.modules, {"ablauf": NS(namen=lambda: ["morgen"])}):
            self.assertTrue(self.holt("/ablauf", "Morgen"))
            for zusatz in ("", "liste", "stopp", "aufnehmen morgen", "loeschen morgen"):
                self.assertFalse(self.holt("/ablauf", zusatz), zusatz)

    def test_unbekannter_befehl_wird_chat_nachricht(self):
        self.assertTrue(self.holt("/gibtsnicht", "erkläre das"))
        self.assertFalse(self.holt("/quit", ""))                 # anderer Name eines bekannten Befehls

    def test_andere_bleiben_unter_dem_lock(self):
        for befehl, zusatz in (("/compact", "zeigen"), ("/uebung", "an"), ("/uebung", ""), ("/code", "status"),
                               ("/code", "frei"), ("/code", "end"), ("/code", ""), ("/theme", "jetzt")):
            self.assertFalse(self.holt(befehl, zusatz), (befehl, zusatz))

    def test_ausfuehren_nutzt_die_pruefung(self):
        quelle = (ROOT / "Hauptprogramm" / "main_dienste.py").read_text(encoding="utf-8")
        self.assertIn("contextlib.nullcontext() if _holt_turn_lock(befehl, zusatz) else TURN_LOCK", quelle)


class AktiveLoeschen(unittest.TestCase):
    def _lauf(self, aktiv_key: str) -> list:
        nemi = NS(key="nemi", name="Nemi")
        p = NS(key="persona", name="PersonA", label="PersonA", eingebaut=False, path=Path("a.md"))
        stand = {"aktiv": p if aktiv_key == "persona" else nemi}
        wechsel = []

        def loeschen(q):
            if stand["aktiv"] is q:
                stand["aktiv"] = nemi
            return None

        antworten = iter(["del", "ja"])

        async def frage(*_a, **_k):
            return next(antworten)

        async def nichts(*_a, **_k):
            return None

        ns = {"PS": NS(active=lambda: stand["aktiv"], delete=loeschen), "ask_confirm": frage, "ask_text": nichts,
              "ui": NS(success=lambda *_a: None, info=lambda *_a: None), "_sprueche_im_hintergrund": lambda: None,
              "_neuer_chat_nach_wechsel": lambda: wechsel.append(True), "profil_zips_pruefen": nichts,
              "_ps_bearbeiten": nichts}
        asyncio.run(_funktionen("Hauptprogramm/main_befehle.py", ("_ps_profil",), ns)["_ps_profil"](p))
        return wechsel

    def test_aktive_geloescht_neuer_chat(self):
        self.assertEqual([True], self._lauf("persona"))

    def test_andere_geloescht_chat_bleibt(self):
        self.assertEqual([], self._lauf("nemi"))


class AntwortEinfuegen(unittest.TestCase):
    def _lauf(self, vorher: list, nachher: list) -> list:
        ablage = []
        km = NS(antwort_text=lambda t: t, einfuegen=lambda *_a: False, fenster_titel=lambda *_a: "",
                in_zwischenablage=ablage.append)
        ns = {"asyncio": asyncio, "ui": NS(success=lambda *_a: None, info=lambda *_a: None)}
        fn = _funktionen("Hauptprogramm/main_start.py", ("_antwort_einfuegen",), ns)["_antwort_einfuegen"]
        ctx = NS(backend=NS(messages=nachher))
        with mock.patch.dict(sys.modules, {"kontextmenue": km}):
            asyncio.run(fn(ctx, 0, vorher))
        return ablage

    def test_nach_gekuerztem_verlauf(self):
        vorher = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"alt {i}"} for i in range(40)]
        nachher = vorher[-10:] + [{"role": "user", "content": "Frage"}, {"role": "assistant", "content": "neue Antwort"}]
        self.assertEqual(["neue Antwort"], self._lauf(vorher, nachher))

    def test_ohne_neue_antwort_nichts(self):
        vorher = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]
        self.assertEqual([], self._lauf(vorher, vorher[1:]))


class WebuiNeuerChat(unittest.TestCase):
    def test_todo_liste_und_mitschrift_weg(self):
        baum = ast.parse((ROOT / "Hauptprogramm" / "main_dienste.py").read_text(encoding="utf-8-sig"))
        webui = next(n for n in baum.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "start_webui")
        neu = next(n for n in ast.walk(webui) if isinstance(n, ast.AsyncFunctionDef) and n.name == "do_newchat")
        aufrufe = {ast.unparse(n.func) for n in ast.walk(neu) if isinstance(n, ast.Call)}
        self.assertIn("plan.verwerfen", aufrufe)
        self.assertIn("mitschrift.leeren", aufrufe)


class ZertifikatAufraeumen(unittest.TestCase):
    def test_abgelehnt_raeumt_auch_den_herausgeber_auf(self):
        import zertifikat
        skripte = []
        with mock.patch.object(zertifikat, "_ps",
                               lambda s: skripte.append(s) or subprocess.CompletedProcess([], 1, "", "x")), \
                mock.patch("builtins.print"):
            zertifikat.anlegen()
        fang = next(z for z in skripte[0].splitlines() if z.startswith("} catch"))
        self.assertIn("CurrentUser\\My\\", fang)
        self.assertIn("CurrentUser\\TrustedPublisher\\", fang)


class SignierenVollerPfad(unittest.TestCase):
    def test_powershell_ueber_vollen_pfad(self):
        import build_exe
        import zertifikat
        aufrufe = []
        with mock.patch.object(zertifikat, "_powershell", lambda: "X:\\voll\\powershell.exe"), \
                mock.patch.object(build_exe.subprocess, "run",
                                  lambda befehl, **_k: aufrufe.append(befehl)
                                  or subprocess.CompletedProcess(befehl, 0, "kein-zertifikat", "")):
            self.assertIn("kein-zertifikat", build_exe.signieren([Path("test.exe")]))
        self.assertEqual("X:\\voll\\powershell.exe", aufrufe[0][0])


if __name__ == "__main__":
    unittest.main()
