"""
muttersprache.py - Werkzeugaufrufe in der Muttersprache eines Modells, für alle Anbieter (lokal und Cloud).

NemiCLI lehrt ```aktion-Blöcke. Viele Modelle fallen trotzdem in das Format zurück, auf das sie trainiert sind
(z. B. <tool_call>{…}). Der Erkenner ordnet ein Modell am Namen seiner Familie zu und bestimmt, welche Formate
zuerst geprüft werden; der Filter übersetzt jeden vollständigen Aufruf eines bekannten Formats in einen
```aktion-Block. Bekannt sind die Werkzeug-Formate der Modell-Datenbank (werkzeugsprache), die JSON-Form
<tool_call>{…} mit oder ohne Ende-Marke („tool“ samt Feldern oder „name“/„arguments“) und Kimis Marken.

Aufrufe in Code-Blöcken und `Inline-Code` (Beispiele, zitierte Dokus) bleiben Text, es zählen nur bekannte
Werkzeugnamen. Rechte kommen keine dazu: jede Aktion läuft danach durch dieselben Prüfungen wie ein
```aktion-Block.
"""
from __future__ import annotations

import json
import re
from typing import Callable

# Modellname → Formate in der Reihenfolge, in der sie zuerst geprüft werden. Danach kommen alle übrigen.
FAMILIEN: tuple[tuple[re.Pattern, tuple[str, ...]], ...] = (
    (re.compile(r"(?i)mimo|qwen|hermes|nous|hunyuan|internlm"), ("tool_call_json", "qwen_xml", "llmon_json")),
    (re.compile(r"(?i)glm|zhipu"), ("glm_xml", "tool_call_json")),
    (re.compile(r"(?i)gemma"), ("gemma4",)),
    (re.compile(r"(?i)mistral|devstral|magistral|codestral|pixtral"), ("mistral_v7",)),
    (re.compile(r"(?i)granite"), ("llmon_json", "qwen_xml_granite", "tool_call_json")),
    (re.compile(r"(?i)lfm"), ("lfm3_xml",)),
    (re.compile(r"(?i)kimi|moonshot"), ("kimi",)),
)
DATENBANK = ("llmon_json", "qwen_xml", "qwen_xml_granite", "lfm3_xml", "glm_xml", "gemma4", "mistral_v7")
EIGENE = ("tool_call_json", "kimi")
ALLE = EIGENE + DATENBANK
# Anfangsmarken: steht eine davon außerhalb von Code und wurde nichts gelesen, war der Aufruf kaputt.
ANFAENGE = ("<tool_call>", "<|tool_call>", "[TOOL_CALLS]", "<|tool_call_begin|>", "<|tool_calls_section_begin|>")
MODELL: Callable[[], str] = lambda: ""        # noqa: E731 – das aktive Modell, setzt das Hauptprogramm

_CODE = re.compile(r"```.*?(?:```|\Z)|`[^`\n]+`|(?m:^[ \t]*>[^\n]*)", re.DOTALL)   # Code und Zitat-Zeilen (> …)
_LEER = r"[\s\u200b-\u200d\u2060\ufeff]*"           # Leerraum samt unsichtbarer Zeichen (Nullbreite, BOM)
_AKTION_TAG = r"(?:<aktion>" + _LEER + r")?"         # Mischform: <tool_call><aktion>{…}</aktion>
_TOOL_CALL_JSON = re.compile(r"<tool_call>" + _LEER + _AKTION_TAG + r"(?:(?P<wort>[A-Za-z_]\w*)" + _LEER + r")?(?=\{)")   # auch <tool_call>zeichnen {…}
# <tool_call> als Aufruf-Anfang: danach JSON oder das Textende (abgeschnitten) – sonst ist nur von der Marke die Rede.
_TOOL_CALL_ANFANG = re.compile(r"<tool_call>" + _LEER + _AKTION_TAG + r"(?:[A-Za-z_]\w*" + _LEER + r")?(?:\{|\Z)")
_TOOL_CALL_ENDE = re.compile(r"\s*</aktion>(?:\s*</tool_call>)?|\s*</tool_call>")
_KIMI = re.compile(r"<\|tool_call_begin\|>\s*(?:functions\.)?([\w.-]+?)(?::\d+)?\s*<\|tool_call_argument_begin\|>\s*")
_KIMI_ENDE = re.compile(r"\s*<\|tool_call_end\|>")
_KIMI_HUELLE = re.compile(r"<\|tool_calls_section_(?:begin|end)\|>")
# Direkt hinter einem Aufruf: ein leerer Zaun („```“ + „```“) oder ein einzelner Zaun bis zum Ende.
_LEERER_ZAUN = re.compile(r"[ \t]*\n?[ \t]*```[\w-]*[ \t]*\n[ \t]*```[ \t]*(?=\n|\Z)|\s*```[\w-]*\s*\Z")


def erkennen(modell: str) -> tuple[str, ...]:
    """Alle Formate, die zur Familie des Modells zuerst."""
    zuerst: tuple[str, ...] = ()
    for muster, formate in FAMILIEN:
        if muster.search(modell or ""):
            zuerst = formate
            break
    return zuerst + tuple(f for f in ALLE if f not in zuerst)


def _maskiert(text: str) -> str:
    """Code-Blöcke, Inline-Code und Zitat-Zeilen durch Leerzeichen ersetzt – gleiche Länge, Stellen bleiben gültig."""
    return _CODE.sub(lambda m: " " * len(m.group(0)), text)


def _json_ab(text: str, pos: int):
    while pos < len(text) and text[pos].isspace():
        pos += 1
    try:
        from werkzeugsprache import json_ab      # mit Reparatur für Windows-Pfade mit einfachem Backslash
    except ImportError:
        json_ab = json.JSONDecoder().raw_decode
    try:
        return json_ab(text, pos)
    except (ValueError, RecursionError):   # auch riesige Zahlen (int-Grenze)
        return None, pos


def _tool_call_json(text: str) -> list[tuple[int, int, str, dict]]:
    """<tool_call>{"tool": …, Felder} oder <tool_call>{"name": …, "arguments": {…}}, </tool_call> darf fehlen. Steht
    ein Wort davor (<tool_call>zeichnen {…}), ist es der Werkzeugname, wenn das JSON keinen nennt."""
    raus = []
    for m in _TOOL_CALL_JSON.finditer(text):
        obj, ende = _json_ab(text, m.end())
        if not isinstance(obj, dict):
            continue
        wort = m.group("wort") or ""
        if isinstance(obj.get("tool"), str):
            name, felder = obj["tool"], {k: v for k, v in obj.items() if k != "tool"}
        elif wort and wort.lower() not in ("aktion", "json", "tool", "function") and "name" not in obj:
            name, felder = wort, obj
        elif isinstance(obj.get("name"), str):
            felder = obj.get("arguments", obj.get("parameters", {}))
            if isinstance(felder, str):
                try:
                    felder = json.loads(felder) if felder.strip() else {}
                except (ValueError, RecursionError):   # auch riesige Zahlen (int-Grenze)
                    continue
            name = obj["name"]
        else:
            continue
        if not isinstance(felder, dict):
            continue
        if (e := _TOOL_CALL_ENDE.match(text, ende)) is not None:
            ende = e.end()
        raus.append((m.start(), ende, name.strip(), felder))
    return raus


def _kimi(text: str) -> list[tuple[int, int, str, dict]]:
    """<|tool_call_begin|>functions.name:0<|tool_call_argument_begin|>{…}<|tool_call_end|>"""
    raus = []
    for m in _KIMI.finditer(text):
        felder, ende = _json_ab(text, m.end())
        if not isinstance(felder, dict):
            continue
        if (e := _KIMI_ENDE.match(text, ende)) is not None:
            ende = e.end()
        raus.append((m.start(), ende, m.group(1), felder))
    return raus


def _datenbank(name: str, text: str) -> list[tuple[int, int, str, dict]]:
    try:
        import werkzeugsprache
        return werkzeugsprache.dialekt(name).aufrufe_finden(text)
    except Exception:                         # Datenbank fehlt oder Format kaputt: dieses Format fällt aus
        return []


def _finden(name: str, text: str) -> list[tuple[int, int, str, dict]]:
    if name == "tool_call_json":
        return _tool_call_json(text)
    if name == "kimi":
        return _kimi(text)
    return _datenbank(name, text)


def uebersetzen(text: str, bekannt: Callable[[str], bool], modell: str | None = None) -> tuple[str, int]:
    """(Text mit ```aktion-Blöcken statt Aufrufen in der Muttersprache, Zahl der übersetzten Aufrufe).
    `bekannt(name)`: ob es das Werkzeug gibt – andere Namen bleiben Text."""
    if not text or not any(a in text for a in ANFAENGE):
        return text, 0
    # Gelesen wird immer aus dem Originaltext (Werte mit Backticks bleiben, wie sie sind); ein Aufruf, der in Code
    # oder einem Zitat beginnt, ist ein Beispiel und bleibt Text.
    code = [m.span() for m in _CODE.finditer(text)]
    funde: list[tuple[int, int, str, dict]] = []
    for name in erkennen(MODELL() if modell is None else modell):
        for a, e, werkzeug, felder in _finden(name, text):
            if any(s <= a < z for s, z in code):
                continue
            if bekannt(werkzeug) and not any(a < fe and fa < e for fa, fe, _, _ in funde):
                funde.append((a, e, werkzeug, felder))
    if not funde:
        return text, 0
    teile, pos = [], 0
    for a, e, werkzeug, felder in sorted(funde):
        teile.append(text[pos:a])
        teile.append("```aktion\n" + json.dumps(
            {"tool": werkzeug, **{k: v for k, v in felder.items() if k != "tool"}}, ensure_ascii=False) + "\n```")
        pos = e
        if (z := _LEERER_ZAUN.match(text, pos)) is not None:
            pos = z.end()
    teile.append(text[pos:])
    return _KIMI_HUELLE.sub("", "".join(teile)), len(funde)


def im_code(text: str, bekannt: Callable[[str], bool], modell: str | None = None) -> list[str]:
    """Werkzeuge eines Aufrufs, der die Antwort beendet, aber in `…` oder einer Zitatzeile steht – er wird nie
    ausgeführt, soll aber nicht still liegen bleiben. Beispiele in Code-Blöcken oder mitten im Text bleiben still."""
    if not text or not any(a in text for a in ANFAENGE):
        return []
    code = [m.span() for m in _CODE.finditer(text) if not m.group(0).startswith("```")]
    namen: list[str] = []
    if not code:
        return namen
    for name in erkennen(MODELL() if modell is None else modell):
        for a, e, werkzeug, _f in _finden(name, text):
            am_ende = not _TOOL_CALL_ENDE.sub("", text[e:]).strip(" \t\r\n`")
            if (am_ende and bekannt(werkzeug) and werkzeug not in namen
                    and any(s <= a < z for s, z in code)):
                namen.append(werkzeug)
    return namen


def angefangen(text: str) -> str | None:
    """Die erste Anfangsmarke einer Muttersprache außerhalb von Code – None, wenn keine dasteht."""
    maske = _maskiert(text or "")
    treffer = [(maske.find(a), a) for a in ANFAENGE if a != "<tool_call>" and a in maske]
    if (m := _TOOL_CALL_ANFANG.search(maske)) is not None:
        treffer.append((m.start(), "<tool_call>"))
    return min(treffer)[1] if treffer else None
