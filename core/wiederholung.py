"""wiederholung.py – Schleifen-Wächter für Modell-Antworten.

Manche Modelle rutschen in eine Wiederholung („Dessous Dessous Dessous …“) und schreiben bis zum Tokenbudget nichts
anderes mehr. Das ist keine Längengrenze: lange Antworten bleiben unbegrenzt. Erkannt wird nur dieselbe Einheit aus
1 bis EINHEIT_MAX Wörtern, die sehr oft direkt hintereinander steht und mindestens einen Buchstaben enthält
(Zahlenreihen wie „0, 0, 0“ in Code zählen nicht). Code ist oft gleichförmig (HTML-Raster, „None,“-Listen): in
Code- und Aktionsblöcken und bei Einheiten mit Code-Zeichen gilt die viel höhere Grenze CODE_WORTE.

  • `finden(text)`: die erste solche Schleife als (Anfang, Ende, Einheit) – sonst None.
  • `Waechter`: beim Streamen – meldet, wo die Antwort abgeschnitten werden soll.
  • `entschaerfen(text)`: für den Verlauf – jede Schleife wird zu einmal Einheit + MARKE. Sonst sieht das Modell
    seinen eigenen Müll in der nächsten Runde und schreibt ihn weiter.
"""
from __future__ import annotations

import functools
import re

EINHEIT_MAX = 10                  # Wörter je wiederholter Einheit
MIN_WORTE = 40                    # so viele Wörter muss die Schleife mindestens umfassen …
MIN_MAL = 8                       # … und die Einheit steht mindestens so oft hintereinander
PRUEF_ABSTAND = 200               # Zeichen zwischen zwei Prüfungen beim Streamen
CODE_WORTE = 1500                 # Mindestumfang in Code
SCHWANZ = 6000                    # nur so viele Zeichen am Ende werden beim Streamen geprüft
CODE_ABSTAND = 4000               # für Code zusätzlich seltener …
CODE_SCHWANZ = 40000              # … und über ein längeres Ende
MARKE = " […] [Antwort lief hier in eine Wiederholung und wurde abgebrochen – nicht fortsetzen.]"

# Beginn nur am Wortanfang: sonst wächst die Suche in langen Texten ohne Leerzeichen quadratisch
_SCHLEIFE = re.compile(r"(?<!\S)((?:\S+\s+){1,%d}?)\1+" % EINHEIT_MAX)
_CODE_ZEICHEN = re.compile(r"[<>{}\[\]=;|\\\"]")
_ZAUN = re.compile(r"^[ \t]*```", re.M)
_BUCHSTABE = re.compile(r"[^\W\d_]")


def _mal_noetig(worte: int, mindestens: int = MIN_WORTE) -> int:
    return max(MIN_MAL, -(-mindestens // worte))


def _in_code(text: str, stelle: int, einheit: str) -> bool:
    return bool(_CODE_ZEICHEN.search(einheit)) or len(_ZAUN.findall(text, 0, stelle)) % 2 == 1


def finden(text: str, ab: int = 0) -> tuple[int, int, str] | None:
    """(Anfang, Ende, Einheit) der ersten Wiederholungs-Schleife ab Zeichen `ab` – None, wenn es keine gibt."""
    text = text or ""
    for m in _SCHLEIFE.finditer(text, ab):
        einheit = m.group(1)
        if not _BUCHSTABE.search(einheit):
            continue
        mal = len(m.group(0)) // len(einheit)
        worte = len(einheit.split())
        if mal >= _mal_noetig(worte) and (mal >= _mal_noetig(worte, CODE_WORTE)
                                          or not _in_code(text, m.start(), einheit)):
            return m.start(), m.end(), einheit
    return None


def entschaerfen(text):
    """Jede Schleife einmal stehen lassen, den Rest durch MARKE ersetzen. Kein Text (Bildblöcke …): unverändert."""
    if not isinstance(text, str) or len(text) < MIN_WORTE * 2:
        return text
    return _entschaerfen(text)


def verlauf_entschaerfen(verlauf: list[dict]) -> list[dict]:
    """Antworten des Modells im Verlauf entschärfen (Kopien, der gespeicherte Verlauf bleibt)."""
    raus = []
    for m in verlauf:
        if isinstance(m, dict) and m.get("role") == "assistant" and isinstance(m.get("content"), str):
            neu = entschaerfen(m["content"])
            if neu is not m["content"]:
                m = dict(m, content=neu)
        raus.append(m)
    return raus


@functools.lru_cache(maxsize=512)                      # jede Runde geht der ganze Verlauf erneut hinaus
def _entschaerfen(text: str) -> str:
    raus, ab = [], 0
    while (f := finden(text, ab)) is not None:
        anfang, ende, einheit = f
        raus.append(text[ab:anfang] + einheit.rstrip() + MARKE + " ")
        ab = ende
        rest = text[ab:]                                  # die Schleife läuft oft ohne Leerzeichen aus („Dess“)
        if (m := re.match(r"\S*\s*", rest)) and einheit.strip().startswith(m.group(0).strip()):
            ab += m.end()
    return "".join(raus) + text[ab:] if raus else text


class Waechter:
    """Beim Streamen: `pruefen(volltext)` gibt die Stelle zurück, an der abgeschnitten werden soll (Ende der ersten
    Einheit) – None, solange keine Schleife da ist. Geprüft wird nur alle PRUEF_ABSTAND Zeichen und nur das Ende."""

    def __init__(self) -> None:
        self._zuletzt = self._code_zuletzt = 0

    def pruefen(self, volltext: str) -> int | None:
        if len(volltext) - self._zuletzt < PRUEF_ABSTAND:
            return None
        self._zuletzt = len(volltext)
        schwanz = SCHWANZ
        if len(volltext) - self._code_zuletzt >= CODE_ABSTAND:
            self._code_zuletzt, schwanz = len(volltext), CODE_SCHWANZ
        if (f := finden(volltext, max(0, len(volltext) - schwanz))) is None:
            return None
        anfang, _ende, einheit = f
        return anfang + len(einheit.rstrip())
