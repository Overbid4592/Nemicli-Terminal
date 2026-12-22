"""privatschutz.py – Geheimnisse und persönliche Angaben verlassen den Rechner nicht im Klartext.

Vor jeder Anfrage an ein Cloud-Sprachmodell (JSON an einen Chat-Endpunkt; über ein lokales Ollama nur für
„…:cloud“-Modelle) ersetzt `httpx_anfrage` in allen Texten der Anfrage:
- Schlüssel und Tokens (bekannte Formen, die Werte der eigenen API-Keys, PEM-Blöcke, `passwort=…`) durch
  [GEHEIM]. Endgültig: die KI kennt den Wert nie und kann ihn daher auch nicht über ein Werkzeug weitergeben.
- den eigenen Benutzerordner (auch als 8.3-Kurzname) durch %USERPROFILE%; `zurueck` setzt ihn in Aktionen der KI wieder ein.
- Benutzer- und Rechnernamen durch user bzw. PC. Setzt die KI daraus einen Pfad zusammen (…/Users/user), führt
  `zurueck` ihn in Pfadfeldern auf den Benutzerordner zurück.

Einstellungen: `privatschutz` (alles, Vorgabe an) und `privatschutz_namen` (Ordner und Namen, Vorgabe an).
Lokale Motoren (eigener GGUF-Motor, lokales Ollama, LM Studio) sehen alles wie bisher.

Dazu ein Verlauf im Speicher (nichts auf der Platte): jede Verbindung über httpx mit Ziel, Art und auslösendem
Modul (`verlauf`) und der Schluss der letzten Cloud-Anfrage, wie sie hinausging (`vorschau`).
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from collections import deque

GEHEIM = "[GEHEIM]"
PROFIL = "%USERPROFILE%"
NAME_ERSATZ = "user"
RECHNER_ERSATZ = "PC"

# Endpunkte, an denen Sprachmodelle Text bekommen (OpenAI-Protokoll, Responses, Anthropic, Gemini)
_ENDPUNKT = re.compile(r"(/chat/completions|/completions|/responses|/messages|:generateContent|"
                       r":streamGenerateContent)$")
_CLOUD_UEBER_OLLAMA = re.compile(r"[-:]cloud\b", re.I)

_MUSTER = [re.compile(m) for m in (
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]+?-----END [A-Z ]*PRIVATE KEY-----",
    r"\bsk-(?:ant-|proj-|or-)?[A-Za-z0-9_\-]{20,}",
    r"\bgh[pousr]_[A-Za-z0-9]{30,}",
    r"\bgithub_pat_[A-Za-z0-9_]{30,}",
    r"\bhf_[A-Za-z0-9]{30,}",
    r"\bglpat-[A-Za-z0-9_\-]{20,}",
    r"\bAKIA[0-9A-Z]{16}\b",
    r"\bAIza[0-9A-Za-z_\-]{35}",
    r"\bxox[abprs]-[A-Za-z0-9\-]{10,}",
    r"\b(?:gsk|xai|pplx|csk|tvly|nvapi)[-_][A-Za-z0-9_\-]{20,}",
    r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}",      # JWT
    r"(?i)(?<=\bBearer )[A-Za-z0-9._\-]{20,}",
    r"(?<=://)[^/\s:@]+:[^/\s@]+(?=@)",                                           # user:pass@host
)]
# name = wert: nur Werte, die wie ein Geheimnis aussehen (Buchstaben und Ziffern, ab 12 Zeichen, kein Code)
# Der Name darf Vorsätze und Nachsätze mit _ oder - tragen (aws_secret_access_key, db_password), aber keine
# angehängten Buchstaben (tokenizer, max_tokens bleiben Text).
_ZUWEISUNG = re.compile(r"(?i)(?<![A-Za-z0-9_\-])((?:[A-Za-z0-9]+[_-])*"
                        r"(?:api[_-]?key|secret|token|passwor[dt]|pwd|client_secret|access[_-]?key)"
                        r"(?:[_-][A-Za-z0-9]+)*)"
                        r"(\"?\s*[:=]\s*[\"']?)([A-Za-z0-9_\-+/=]{12,})")
_NAMEN_UEBERGEHEN = {"user", "users", "admin", "administrator", "test", "nemicli", "pc", "desktop", "public",
                     "default", "home", "guest"}
GEHEIM_MIN = 12                 # kürzere Werte von API-Keys werden nicht gesucht (zu viele Zufallstreffer)

_sperre = threading.Lock()
_zaehler = {"anfragen": 0, "geheim": 0, "ordner": 0, "namen": 0}
VERLAUF_MAX = 40
VORSCHAU_ZEICHEN = 600
_verlauf: deque = deque(maxlen=VERLAUF_MAX)
_vorschau = {"zeit": 0.0, "ziel": "", "text": ""}
# Rahmen dieser Module gehören zum Weg, nicht zum Auslöser
_DURCHGANG = ("httpx", "httpx2", "httpcore", "httpcore2", "openai", "anthropic", "asyncio", "concurrent", "threading", "netzzwang",
              "privatschutz", "contextlib", "functools", "selectors", "site-packages", "runpy")


def _einstellung(name: str) -> bool:
    try:
        import config
        wert = config.load().get(name)
    except Exception:
        return True
    return wert is None or (wert is not False and str(wert).lower() not in ("aus", "false", "nein", "off", "0"))


def an() -> bool:
    return _einstellung("privatschutz")


def _eigene_schluessel() -> list[str]:
    """Die Werte der API-Keys dieses Prozesses (Tresor und .env landen in os.environ), längste zuerst."""
    werte = {v.strip() for k, v in os.environ.items()
             if k.upper().endswith(("API_KEY", "_TOKEN", "_SECRET")) and len(v.strip()) >= GEHEIM_MIN}
    return sorted(werte, key=len, reverse=True)


def _profil_muster() -> re.Pattern | None:
    heim = os.path.expanduser("~")
    teile = [t for t in re.split(r"[\\/]+", heim) if t]
    if len(teile) < 2 or not teile[-1] or teile[-1].lower() in _NAMEN_UEBERGEHEN:
        return None
    return re.compile(r"[\\/]+".join(re.escape(t) for t in teile) + r"(?![A-Za-z0-9_])", re.I)


def _kurzform(name: str) -> str | None:
    """Muster für den 8.3-Namen, den Windows zu langen Ordnernamen anlegt (langername → LANGER~1): steht z. B. in
    %TEMP%. Kurze Namen ohne Sonderzeichen haben keinen."""
    kern = re.sub(r"[ .]", "", name)
    if not kern or (len(name) <= 8 and kern == name):
        return None
    return re.escape(re.sub(r"[+,;=\[\]]", "_", kern)[:6]) + r"~\d{1,3}"


def _kurz_muster(mit_ordner: bool) -> re.Pattern | None:
    """Der Benutzerordner in Kurzform, ganz oder nur sein Name."""
    teile = [t for t in re.split(r"[\\/]+", os.path.expanduser("~")) if t]
    if _profil_muster() is None or (kurz := _kurzform(teile[-1])) is None:
        return None
    if mit_ordner:
        return re.compile(r"[\\/]+".join([*map(re.escape, teile[:-1]), kurz]) + r"(?![A-Za-z0-9_])", re.I)
    return re.compile(r"(?<![A-Za-z0-9_])" + kurz + r"(?![A-Za-z0-9_])", re.I)


def _wort_muster(wort: str) -> re.Pattern | None:
    wort = (wort or "").strip()
    if len(wort) < 3 or wort.lower() in _NAMEN_UEBERGEHEN:
        return None
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(wort) + r"(?![A-Za-z0-9])", re.I)


def _ersetzer(namen: bool) -> list[tuple[re.Pattern, str, str]]:
    raus = [(re.compile(re.escape(w)), GEHEIM, "geheim") for w in _eigene_schluessel()]
    raus += [(m, GEHEIM, "geheim") for m in _MUSTER]
    if namen:
        if (m := _profil_muster()) is not None:
            raus.append((m, PROFIL, "ordner"))
        if (m := _kurz_muster(True)) is not None:
            raus.append((m, PROFIL, "ordner"))
            raus.append((_kurz_muster(False), NAME_ERSATZ, "namen"))
        for wort, ersatz in ((os.environ.get("USERNAME") or os.environ.get("USER"), NAME_ERSATZ),
                             (os.environ.get("COMPUTERNAME"), RECHNER_ERSATZ)):
            if (m := _wort_muster(wort)) is not None:
                raus.append((m, ersatz, "namen"))
    return raus


def schwaerzen(text: str, namen: bool | None = None) -> tuple[str, dict]:
    """(Text ohne Geheimnisse und persönliche Angaben, {art: Anzahl}). `namen` None = Einstellung."""
    zahl = {"geheim": 0, "ordner": 0, "namen": 0}
    if not text:
        return text, zahl
    if namen is None:
        namen = _einstellung("privatschutz_namen")
    return _anwenden(text, _ersetzer(namen), zahl), zahl


def _anwenden(text: str, ersetzer, zahl: dict) -> str:
    def zuweisung(m: re.Match) -> str:
        if not _sieht_geheim_aus(m.group(3)):
            return m.group(0)
        zahl["geheim"] += 1
        return m.group(1) + m.group(2) + GEHEIM
    text = _ZUWEISUNG.sub(zuweisung, text)
    for muster, ersatz, art in ersetzer:
        text, n = muster.subn(ersatz, text)
        zahl[art] += n
    return text


def _sieht_geheim_aus(wert: str) -> bool:
    return any(c.isdigit() for c in wert) and any(c.isalpha() for c in wert)


# Nur hier wird auch …/Users/user ersetzt: In Inhalten und Befehlen kann es ein gewollter Platzhalter sein.
_PFADFELDER = {"pfad", "pfade", "path", "von", "nach", "ziel", "quelle", "quellen", "ordner", "datei", "dateien",
               "projekt"}


def _ersatzpfad_zurueck(wert):
    """…/Users/user am Pfadanfang -> Benutzerordner; nicht, wenn es ein Konto dieses Namens gibt."""
    if isinstance(wert, list):
        return [_ersatzpfad_zurueck(w) for w in wert]
    if not isinstance(wert, str) or _profil_muster() is None:
        return wert
    heim = os.path.expanduser("~")
    eltern = os.path.dirname(heim)
    muster = (r"\s*[\"']?" + r"[\\/]+".join(re.escape(t) for t in re.split(r"[\\/]+", eltern) if t)
              + r"[\\/]+" + NAME_ERSATZ + r"(?=[\\/\"']|\s*$)")
    if not (m := re.match(muster, wert, re.I)) or os.path.isdir(os.path.join(eltern, NAME_ERSATZ)):
        return wert
    return heim + wert[m.end():].rstrip("\"'")


# Modelle setzen den Platzhalter gern hinter …/Users/, obwohl er den ganzen Ordner meint.
_DOPPELT = r"(?:[A-Za-z]:[\\/]+Users[\\/]+)?"


def zurueck(wert):
    """%USERPROFILE% in Texten (auch in Listen und Dicts) wieder durch den Benutzerordner ersetzen, in
    Pfadfeldern auch den Ersatznamen."""
    if isinstance(wert, str):
        return re.sub(_DOPPELT + re.escape(PROFIL), lambda _m: os.path.expanduser("~"), wert, flags=re.I) \
            if "%" in wert else wert
    if isinstance(wert, list):
        return [zurueck(w) for w in wert]
    if isinstance(wert, dict):
        return {k: _ersatzpfad_zurueck(zurueck(v)) if k in _PFADFELDER else zurueck(v) for k, v in wert.items()}
    return wert


def _walk(obj, ersetzer, zahl: dict):
    if isinstance(obj, str):
        if obj.startswith("data:"):                       # Bilder als Base64: nichts darin ist Text
            return obj
        return _anwenden(obj, ersetzer, zahl)
    if isinstance(obj, list):
        return [_walk(x, ersetzer, zahl) for x in obj]
    if isinstance(obj, dict):
        return {k: _walk(v, ersetzer, zahl) for k, v in obj.items()}
    return obj


def koerper_schwaerzen(roh: bytes, namen: bool | None = None) -> tuple[bytes, dict]:
    """JSON-Körper einer Anfrage -> (neuer Körper, {art: Anzahl}). Unlesbares wirft ValueError."""
    zahl = {"geheim": 0, "ordner": 0, "namen": 0}
    if not roh.strip():
        return roh, zahl
    daten = json.loads(roh)
    if namen is None:
        namen = _einstellung("privatschutz_namen")
    neu = _walk(daten, _ersetzer(namen), zahl)
    if not any(zahl.values()):
        return roh, zahl
    return json.dumps(neu, ensure_ascii=False).encode("utf-8"), zahl


def betrifft(methode: str, host: str, pfad: str, koerper_modell: str = "", loopback: bool = False) -> bool:
    """Geht diese Anfrage an ein Cloud-Sprachmodell?"""
    if methode.upper() != "POST" or not _ENDPUNKT.search(pfad or ""):
        return False
    return not loopback or bool(_CLOUD_UEBER_OLLAMA.search(koerper_modell or ""))


def _modell_im_koerper(roh: bytes) -> str:
    """Das Modell der Anfrage. Es kann hinter dem ganzen Verlauf stehen; Unlesbares wird als Text durchsucht."""
    try:
        daten = json.loads(roh)
        return str(daten.get("model") or "") if isinstance(daten, dict) else ""
    except ValueError:
        return " ".join(m.decode("utf-8", "replace") for m in re.findall(rb'"model"\s*:\s*"([^"]{1,200})"', roh))


def _ausloeser() -> str:
    """Das NemiCLI-Modul, das die Verbindung angestoßen hat (erster Rahmen außerhalb der Bibliotheken)."""
    try:
        f = sys._getframe(2)
    except ValueError:
        return ""
    while f is not None:
        datei = "/" + f.f_code.co_filename.replace("\\", "/")
        name = os.path.splitext(os.path.basename(datei))[0]
        if name not in _DURCHGANG and not any(f"/{teil}/" in datei for teil in _DURCHGANG):
            return name
        f = f.f_back
    return ""


def _vorschau_merken(roh: bytes, ziel: str) -> None:
    """Der Schluss des letzten Texts der Anfrage – das, was die KI als Neuestes bekam."""
    try:
        daten = json.loads(roh)
    except (ValueError, UnicodeDecodeError):
        return
    texte: list[str] = []

    def sammeln(obj):
        if isinstance(obj, str):
            if not obj.startswith("data:"):
                texte.append(obj)
        elif isinstance(obj, list):
            for x in obj:
                sammeln(x)
        elif isinstance(obj, dict):
            for k, v in obj.items():
                if k not in ("model", "role", "type"):
                    sammeln(v)
    sammeln(daten.get("messages") or daten.get("input") or daten.get("contents") or daten)
    letzter = next((t for t in reversed(texte) if t.strip()), "")
    with _sperre:
        _vorschau.update(zeit=time.time(), ziel=ziel, text=letzter[-VORSCHAU_ZEICHEN:])


def _merken(request, art: str, zahl: dict | None = None) -> None:
    eintrag = {"zeit": time.time(), "methode": request.method, "ziel": request.url.host, "art": art,
               "modul": _ausloeser(), "geschwaerzt": sum((zahl or {}).values())}
    with _sperre:
        _verlauf.append(eintrag)


class Gesperrt(Exception):
    """Eine Anfrage an ein Cloud-Sprachmodell ließ sich nicht schwärzen; sie wird nicht gesendet."""


def httpx_anfrage(request, loopback: bool):
    """Die Anfrage, wie sie hinausgeht: geschwärzt, wenn sie ein Cloud-Sprachmodell erreicht.
    Lässt sich eine solche Anfrage nicht schwärzen, wirft sie `Gesperrt` – nie ungeschwärzt weiterreichen."""
    try:
        if request.method != "POST" or not ("json" in request.headers.get("content-type", "")
                                            or _ENDPUNKT.search(request.url.path)):
            _merken(request, "lokal" if loopback else "netz")
            return request
        roh = request.content                           # gestreamte Körper (Uploads) werfen hier
    except Exception:
        if an() and betrifft(request.method, request.url.host, request.url.path, "", loopback):
            raise Gesperrt("Inhalt der Anfrage nicht lesbar")
        _merken(request, "lokal" if loopback else "netz")
        return request
    if not betrifft(request.method, request.url.host, request.url.path,
                    _modell_im_koerper(roh) if loopback else "", loopback):
        _merken(request, "lokal" if loopback else "netz")
        return request
    if not an():
        _merken(request, "ki-cloud")
        _vorschau_merken(roh, request.url.host)
        return request
    try:
        neu, zahl = koerper_schwaerzen(roh)
    except Exception as e:
        raise Gesperrt(f"Schwärzen fehlgeschlagen ({type(e).__name__})") from e
    with _sperre:
        _zaehler["anfragen"] += 1
        for k, v in zahl.items():
            _zaehler[k] += v
    _merken(request, "ki-cloud", zahl)
    _vorschau_merken(neu, request.url.host)
    if neu is roh:
        return request
    kopf = request.headers.copy()
    kopf["content-length"] = str(len(neu))
    return type(request)(request.method, request.url, headers=kopf, content=neu, extensions=request.extensions)


def stand() -> dict:
    with _sperre:
        return dict(_zaehler)


def verlauf() -> list[dict]:
    """Die letzten Verbindungen, neueste zuerst."""
    with _sperre:
        return list(reversed(_verlauf))


def vorschau() -> dict:
    with _sperre:
        return dict(_vorschau)


ART_TEXT = {"ki-cloud": "☁ KI", "netz": "🌐 Netz", "lokal": "🏠 lokal"}


def verlauf_text(n: int = 12) -> str:
    zeilen = []
    for e in verlauf()[:n]:
        schwarz = f" · 🕶 {e['geschwaerzt']}" if e["geschwaerzt"] else ""
        von = f" · {e['modul']}" if e["modul"] else ""
        zeilen.append(f"{time.strftime('%H:%M:%S', time.localtime(e['zeit']))} · {ART_TEXT.get(e['art'], e['art'])}"
                      f" · {e['methode']} {e['ziel']}{von}{schwarz}")
    return "\n".join(zeilen) or "Seit dem Start noch keine Verbindung über NemiCLI."


def vorschau_text() -> str:
    v = vorschau()
    if not v["zeit"]:
        return "Noch keine Cloud-Anfrage seit dem Start."
    kopf = (f"{time.strftime('%H:%M:%S', time.localtime(v['zeit']))} an {v['ziel']} – der Schluss, so wie er "
            "hinausging:")
    return kopf + "\n…" + v["text"].strip()


def stand_text() -> str:
    s = stand()
    if not an():
        return "Aus – Cloud-Anfragen gehen ungeschwärzt hinaus."
    if not s["anfragen"]:
        return "An. Seit dem Start noch keine Cloud-Anfrage."
    return (f"An. Seit dem Start {s['anfragen']} Cloud-Anfragen geprüft: {s['geheim']}× Geheimnis, "
            f"{s['ordner']}× Benutzerordner, {s['namen']}× Name ersetzt.")
