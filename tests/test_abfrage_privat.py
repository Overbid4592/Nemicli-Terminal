"""Reine Abfragen setzen keine Werte und rufen keine versteckten Methoden auf; eine Cloud-Anfrage, deren Inhalt
sich nicht lesen lässt, geht nicht ungeschwärzt hinaus."""
import json
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _d in ("", "core", "engines", "tools", "ui", "tests"):
    if str(ROOT / _d) not in sys.path:
        sys.path.insert(0, str(ROOT / _d))

import httpx                                            # noqa: E402
import actions as A                                     # noqa: E402
import privatschutz as PS                               # noqa: E402
import sicherheit                                       # noqa: E402
from test_privatschutz import _Umgebung                 # noqa: E402


class WerteSetzen(unittest.TestCase):
    AENDERT = [
        "(Get-Item a.txt).IsReadOnly = $true",
        "$d = Get-Item a.txt; $d.LastWriteTime = '2020-01-01'",
        "Get-ChildItem | ForEach-Object { $_.IsReadOnly=$false }",
        "$d = Get-Item a.txt; $d.Attributes += 'Hidden'",
        "$d = Get-Process -Id 1; $d.PriorityClass, $x = 'Idle', 1",
        "$d = Get-Item a.txt; $d.'IsReadOnly' = $true",
        "$n = 'IsReadOnly'; $d = Get-Item a.txt; $d.$n = $true",
        "[Console]::Title = 'x'",
        "$d = Get-Item a.txt; $d.Wert++",
        "$d = Get-Item a.txt; ++$d.Wert",
        "$d = Get-Item a.txt; ($d.IsReadOnly) = $true",
        "$d = Get-Item a.txt; $d.IsReadOnly `\n = $true",
        "$d = Get-Item a.txt; $d.Liste[0] = 1",
        "$d = Get-Item a.txt; $d.Liste[\n0] = 1",
        "$d = Get-Item a.txt; $x = $d.IsReadOnly = $true",
        "$d = Get-Item a.txt; ${d}.IsReadOnly = $true",
        "$env:TEMP = 'x'",
        "$alias:dir = 'x'",
        "${C:\\example\\a.txt} = 'x'",
    ]
    VERSTECKT = [
        "(Get-Item a.txt).'Refresh'()",
        "$n = 'Refresh'; (Get-Item a.txt).$n()",
        "(Get-Item a.txt).('Ref' + 'resh')()",
        "(Get-Item a.txt).Ref`resh()",
        "Get-Date # '\n(Get-Item a.txt).Refresh() # '",
        "Get-Date <# ' #>; (Get-Item a.txt).Refresh() <# ' #>",
    ]
    LIEST = [
        "$a = Get-Date; $a.Year",
        "$a = @{}; $a['x'] = 1; $a",
        "$i = 0; $i++; $i += 2; $global:x = 1",
        "Get-Process | Select-Object @{n='MB';e={$_.WS / 1MB}}, Name",
        "Get-Process | Where-Object { $_.Name -eq 'a.b = c' }",
        "$n = 'Name'; Get-Process | ForEach-Object { $_.$n }",
        "1..$n | ForEach-Object { $_ }",
        "Get-ChildItem *.txt | Sort-Object Length",
        "Get-ChildItem $env:TEMP",
        "Get-Process `\n | Select-Object Name  # nur Namen",
        "$p = Get-Process\n$p.Name, $p.Id\n$y = 1",
        "$i = 0; $i++\n$p.Name",
        "for ($i=0; $i -lt $a.Length; $i++) { $a[$i].Name }",
        "Get-Process | ForEach-Object { [pscustomobject]@{ n=$_.Name; m=[math]::Round($_.WS / 1MB, 1) } }",
    ]

    def test_wert_setzen_ist_keine_abfrage(self):
        for c in self.AENDERT:
            with self.subTest(c):
                self.assertIsNotNone(A._nur_lesend(c))
                self.assertFalse(sicherheit.befehl_harmlos(c))

    def test_versteckte_methode_ist_keine_abfrage(self):
        for c in self.VERSTECKT:
            with self.subTest(c):
                self.assertIsNotNone(A._nur_lesend(c))
                self.assertFalse(sicherheit.befehl_harmlos(c))

    def test_abfragen_bleiben_frei(self):
        for c in self.LIEST:
            with self.subTest(c):
                self.assertIsNone(A._nur_lesend(c))


    def test_kein_wert_gesetzt(self):
        for c in ("$x = 1; $y = $env:TEMP", "nvidia-smi.exe --query-gpu=name --format=csv", "$x = $a.b", "a.b -c"):
            self.assertIsNone(A._setzt_wert(c), c)

    def test_lange_befehle_bremsen_nicht(self):
        beginn = time.perf_counter()
        for teil in ("$a.b, ", "$a.b[", "++$a ", "${a", "a.b ", "$a.b = ", "'' "):
            A._setzt_wert(teil * 5000)
        self.assertLess(time.perf_counter() - beginn, 5)


class CloudAnfrage(_Umgebung):
    URL = "https://api.example.com/v1/chat/completions"
    LOKAL = "http://127.0.0.1:11434/v1/chat/completions"

    def _post(self, inhalt, url=URL, art="application/json"):
        return httpx.Request("POST", url, content=inhalt, headers={"content-type": art} if art else {})

    def test_unlesbares_json_wird_nicht_gesendet(self):
        for roh in (b'{"model": "x", "messages": "exampleKey1234567890abc"', b'{"a": "\xff exampleKey1234567890abc"}'):
            with self.assertRaises(PS.Gesperrt):
                PS.httpx_anfrage(self._post(roh), loopback=False)

    def test_ohne_json_kennzeichnung_trotzdem_geschwaerzt(self):
        gut = json.dumps({"model": "x", "messages": "exampleKey1234567890abc"}).encode()
        for art in (None, "text/plain"):
            self.assertNotIn(b"exampleKey", PS.httpx_anfrage(self._post(gut, art=art), loopback=False).content)

    def test_cloudmodell_hinter_langem_verlauf(self):
        roh = json.dumps({"messages": [{"role": "user", "content": "exampleKey1234567890abc " + "x" * 9000}],
                          "model": "gpt-oss:120b-cloud"}).encode()
        self.assertNotIn(b"exampleKey", PS.httpx_anfrage(self._post(roh, self.LOKAL), loopback=True).content)

    def test_lokal_und_ausgeschaltet_bleiben_unberuehrt(self):
        kaputt = self._post(b'{"model": "gemma3:4b", "messages": ', self.LOKAL)
        self.assertIs(kaputt, PS.httpx_anfrage(kaputt, loopback=True))
        self.schalter["privatschutz"] = False
        wolke = self._post(b"kein json")
        self.assertIs(wolke, PS.httpx_anfrage(wolke, loopback=False))


if __name__ == "__main__":
    unittest.main()
