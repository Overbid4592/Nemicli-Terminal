"""
pricing.py - Kontext-Größen & grobe Kosten je Modell.

Zwei kleine Nachschlage-Tabellen, nach Modell-Namen (Teilstring) gematcht:

  • context_window(ref) -> wie viele Tokens passen ins Modell-Gedächtnis
  • cost(ref, in_tok, out_tok) -> grobe Kosten EINES Zuges in US-Dollar

Lokale Modelle & Ollama kosten nichts (cost = 0). Die Cloud-Preise sind
Richtwerte (Stand 2026, $ je 1 Mio. Tokens) – nur als Orientierung gedacht,
keine exakte Abrechnung. Neue Modelle einfach unten in die Tabellen eintragen.
"""

from __future__ import annotations

import re

import models as M

# --- Kontext-Größen (Tokens) ----------------------------------------------
# Reihenfolge zählt: das ERSTE passende Teilstück gewinnt.
_CTX: list[tuple[str, int]] = [
    ("claude",      200_000),
    ("gpt-5",       400_000),
    ("gpt-4.1",     1_000_000),
    ("gpt-4o",      128_000),
    ("o3",          200_000),
    ("o4",          200_000),
    ("gpt",         128_000),
    ("gemini",      1_000_000),
    ("grok",        131_072),
    ("deepseek",    131_072),
    ("mistral",     131_072),
    ("llama",       131_072),
    ("qwen",        131_072),
    ("glm",         131_072),
    ("gemma",       128_000),
]

# Fallback, wenn wir ein Cloud-Modell nicht kennen
DEFAULT_CTX = 128_000

# Gemessene Kontexte (lokales Ollama: so, wie Ollama das Modell geladen hat) gelten vor den Richtwerten.
_GEMESSEN: dict[str, int] = {}


def kontext_merken(ref: str, n: int) -> None:
    if ref and n > 0:
        _GEMESSEN[ref] = int(n)


def context_window(ref: str | None) -> int:
    """Wie viele Tokens passen ins Gedächtnis dieses Modells: gemessen (lokales Ollama), sonst wie der
    Anbieter sie nennt (providers.kontext), sonst der Richtwert nach dem Namen."""
    if not ref:
        return DEFAULT_CTX
    if ref in _GEMESSEN:
        return _GEMESSEN[ref]
    _prov, mid = M.split_ref(ref)
    low = mid.lower()
    if _prov == "gguf":                       # eigener Motor: eingestellter Kontext
        import gguflokal
        return gguflokal.wirksamer_kontext(mid)
    try:                                      # wie der Anbieter sie nennt (Modell-Liste, /api/show, Server)
        import providers
        if (n := providers.kontext(_prov, mid)):
            return n
    except Exception:
        pass
    if _prov == "ollama_cloud":               # Rückfall ohne Antwort von ollama.com: Stand der Tabelle
        import reasoning
        info = reasoning.cloud_info(reasoning.ollama_family(low))
        if info and info.get("ctx"):
            return int(info["ctx"])
    for needle, n in _CTX:
        if needle in low:
            return n
    return DEFAULT_CTX


# --- Preise ($ je 1 Mio. Tokens: Eingabe, Ausgabe) ------------------------
# Richtwerte, Stand 2026 – nur zur groben Orientierung. Das erste passende Teilstück gewinnt: kleine
# Varianten (mini/nano) stehen vor ihrer Familie. Eine kleine Variante ohne eigenen Eintrag bekommt keinen
# Preis (None) statt des Grundpreises der Familie (_KLEIN).
_PRICE: list[tuple[str, float, float]] = [
    ("claude-fable-5-2",  8.0,  40.0),
    ("claude-fable",     10.0,  50.0),
    ("claude-mythos-5-2", 8.0,  40.0),
    ("claude-mythos",    10.0,  50.0),
    ("claude-opus-5-5",   4.0,  20.0),
    ("claude-opus-5",     5.0,  25.0),
    ("claude-opus-4-8",   5.0,  25.0),
    ("claude-opus-4-7",   5.0,  25.0),
    ("claude-opus-4-6",   5.0,  25.0),
    ("claude-opus-4-5",   5.0,  25.0),
    ("claude-opus",     15.0,   75.0),
    ("claude-sonnet-5",  2.0,   10.0),
    ("claude-sonnet",    3.0,   15.0),
    ("claude-haiku-5",   0.10,   0.50),
    ("claude-haiku-4-5", 1.0,    5.0),
    ("claude-haiku",     0.80,   4.0),
    ("claude",           3.0,   15.0),
    ("gpt-4.1-mini",     0.40,   1.60),
    ("gpt-4o-mini",      0.15,   0.60),
    ("o4-mini",          1.10,   4.40),
    ("gpt-5",            1.25,  10.0),
    ("gpt-4.1",          2.0,    8.0),
    ("gpt-4o",           2.50,  10.0),
    ("o3",               2.0,    8.0),
    ("gemini-2.5-pro",   1.25,  10.0),
    ("gemini-2.5-flash", 0.30,   2.50),
    ("gemini",           0.30,   2.50),
    ("grok",             3.0,   15.0),
    ("deepseek",         0.27,   1.10),
    ("mistral",          0.40,   2.0),
]
_KLEIN = re.compile(r"(?:^|[-_.:/])(?:mini|nano)(?=$|[-_.:/])")   # eigenes Namensglied, nicht „gemini“/„ministral“


def price_per_million(ref: str | None) -> tuple[float, float] | None:
    """(Eingabe, Ausgabe) in $ je 1 Mio. Tokens – oder None (kostenlos/unbekannt)."""
    if not ref:
        return None
    prov, mid = M.split_ref(ref)
    if prov in ("ollama", "gguf"):            # lokal (Ollama, eigener GGUF-Motor) -> kostenlos
        return None
    if prov in ("ollama_cloud", "chatgpt"):   # Ollama Cloud, ChatGPT-Konto: Abo/Kontingent statt Token-Preis
        return None
    low = mid.lower()
    for needle, pin, pout in _PRICE:
        if needle in low:
            if _KLEIN.search(low) and not _KLEIN.search(needle):
                return None                   # z. B. gpt-5-mini, o3-mini: Preis unbekannt
            return pin, pout
    return None


# --- Verlauf kappen (nach geschätzter Größe, nicht nach Anzahl) ------------

IMG_TOKENS = 800        # grober Ansatz für EIN Bild im Verlauf
HISTORY_SHARE = 0.55    # so viel vom Kontextfenster darf der Verlauf belegen
MIN_KEEP = 3            # so viele Nachrichten bleiben nach dem Aufräumen stehen
HARD_MAX = 200          # Notbremse gegen endlos wachsende Listen
START_TOKENS = 20_000   # so viel vom letzten Gespräch lädt der Start; der Rest bleibt durchsuchbar

# Aufräumen statt gleitend kürzen: erst beim Überlauf bleiben die letzten MIN_KEEP Nachrichten – so
# bleibt der Gesprächsanfang für den Präfix-Cache stabil. Der Rest bleibt im Chat durchsuchbar.


def est_tokens(content) -> int:
    """Grobe Token-Schätzung (~4 Zeichen = 1 Token). Bilder zählen pauschal.
    `content` ist entweder ein String oder eine Liste von Blöcken (Vision)."""
    if isinstance(content, str):
        return len(content) // 4 + 1
    total = 0
    for part in content or []:
        if not isinstance(part, dict):
            total += len(str(part)) // 4 + 1
            continue
        if part.get("type") in ("image_url", "image"):
            total += IMG_TOKENS
        else:
            total += len(str(part.get("text") or "")) // 4 + 1
    return total


def trim_history(messages: list[dict], ref: str | None,
                 share: float = HISTORY_SHARE) -> list[dict]:
    """Räumt den Verlauf auf, sobald er das Budget (Anteil `share` des Kontextfensters)
    übersteigt: dann bleiben die letzten MIN_KEEP Nachrichten. Der Rest des Fensters
    bleibt für System-Prompt und Antwort frei."""
    if len(messages) <= MIN_KEEP:
        return messages
    budget = max(2048, int(context_window(ref) * share))
    if len(messages) <= HARD_MAX and sum(est_tokens(m.get("content")) for m in messages) <= budget:
        return messages
    kept = messages[-MIN_KEEP:]
    # Nicht mit einer Antwort ohne zugehörige Frage anfangen – das verwirrt
    # manche Anbieter (Anthropic lehnt es sogar ab).
    while len(kept) > 1 and kept[0].get("role") == "assistant":
        kept = kept[1:]
    return kept


def _frage(m: dict) -> bool:
    """Eine Nachricht des Nutzers (kein Werkzeug-Ergebnis) – dort darf ein Verlauf beginnen."""
    if m.get("role") != "user":
        return False
    inhalt = m.get("content")
    return isinstance(inhalt, str) or not any(isinstance(t, dict) and t.get("type") == "tool_result"
                                              for t in inhalt or [])


def gespraechsende(messages: list[dict], budget: int = START_TOKENS) -> list[dict]:
    """Das Ende eines gespeicherten Gesprächs: höchstens `budget` Tokens, beginnend bei einer Frage des
    Nutzers. Ist schon die letzte Runde größer, ab ihrer Frage."""
    start, summe = len(messages), 0
    for i in range(len(messages) - 1, -1, -1):
        summe += est_tokens(messages[i].get("content"))
        if summe > budget:
            break
        start = i
    while start < len(messages) and not _frage(messages[start]):
        start += 1
    if start >= len(messages):
        start = next((i for i in range(len(messages) - 1, -1, -1) if _frage(messages[i])), len(messages))
    return list(messages[start:])


# Bilder zählen bei den Tokens pauschal, gehen aber als Data-URI mit (je Bild bis über 1 MB).
# Cloud-Anbieter lehnen zu große Anfragen ab (HTTP 413) – deshalb eine eigene Grenze in Bytes.
BILDER_MAX_BYTES = 6 * 1024 * 1024
BILD_ERSATZ = "[Bild aus dem älteren Verlauf entfernt – die Anfrage wäre sonst zu groß]"


def _bild_groesse(part) -> int:
    if not isinstance(part, dict) or part.get("type") not in ("image_url", "image"):
        return 0
    return len(str(part))


def bilder_begrenzen(messages: list[dict], max_bytes: int = BILDER_MAX_BYTES) -> int:
    """Ersetzt die ältesten Bilder im Verlauf durch einen Hinweis, bis alle Bilder zusammen
    höchstens max_bytes groß sind. Das neueste Bild bleibt immer. Gibt die Anzahl zurück."""
    bilder = [(i, j, g) for i, m in enumerate(messages) if isinstance(m.get("content"), list)
              for j, part in enumerate(m["content"]) if (g := _bild_groesse(part))]
    summe = sum(g for _, _, g in bilder)
    ersetzt = 0
    for i, j, g in bilder[:-1]:
        if summe <= max_bytes:
            break
        inhalt = list(messages[i]["content"])          # Kopie: gespeicherte Chats nicht mitändern
        inhalt[j] = {"type": "text", "text": BILD_ERSATZ}
        messages[i] = dict(messages[i], content=inhalt)
        summe -= g
        ersetzt += 1
    return ersetzt


def zu_gross(exc: Exception) -> bool:
    """Lehnt der Anbieter die Anfrage wegen ihrer Größe ab (HTTP 413)?"""
    text = str(exc).lower()
    return (getattr(exc, "status_code", None) == 413 or "error code: 413" in text
            or "too large" in text)


def kuerzen(backend) -> None:
    """trim_history für ein Backend. Was vorne herausfällt, sammelt `backend.weggefallen` –
    das Hauptprogramm sichert daraus Bleibendes, bevor es vergessen ist. Danach die
    Bilder-Grenze (bilder_begrenzen)."""
    alt = backend.messages
    neu = trim_history(alt, backend.model)
    if (n_bilder := bilder_begrenzen(neu)):
        backend.bilder_entfernt = getattr(backend, "bilder_entfernt", 0) + n_bilder
    n = len(alt) - len(neu)
    if n > 0:
        backend.weggefallen = (list(getattr(backend, "weggefallen", None) or []) + list(alt[:n]))[-60:]
        backend.aufgeraeumt = n
    backend.messages = neu
    try:                                             # für „vorhin in diesem Chat“ (indexdb)
        import chatstore
        chatstore.im_kontext_setzen(neu)
    except Exception:
        pass


def schnitt(messages: list, n: int) -> int:
    """Wie viele der ältesten Nachrichten `abschneiden(n)` wirklich auslagert: nie alle, und der
    Verlauf beginnt danach nicht mit einer Antwort."""
    n = max(0, min(n, len(messages) - 1))
    while n < len(messages) - 1 and messages[n].get("role") == "assistant":
        n += 1
    return n


def abschneiden(backend, n: int) -> int:
    """Die ältesten `n` Nachrichten auslagern (wie kuerzen: sie landen in `weggefallen`).
    Der Verlauf beginnt danach nie mit einer Antwort. Gibt die Zahl der ausgelagerten zurück."""
    alt = backend.messages
    n = schnitt(alt, n)
    if n <= 0:
        return 0
    backend.weggefallen = (list(getattr(backend, "weggefallen", None) or []) + list(alt[:n]))[-60:]
    backend.aufgeraeumt = getattr(backend, "aufgeraeumt", 0) + n
    backend.messages = alt[n:]
    try:
        import chatstore
        chatstore.im_kontext_setzen(backend.messages)
    except Exception:
        pass
    return n


def aufraeum_hinweis(backend) -> str | None:
    """Einmaliger Hinweis für die Oberfläche, nachdem kuerzen aufgeräumt hat."""
    n = getattr(backend, "aufgeraeumt", 0)
    b = getattr(backend, "bilder_entfernt", 0)
    if not n and not b:
        return None
    backend.aufgeraeumt = backend.bilder_entfernt = 0
    teile = []
    if n:
        teile.append(f"🧹 Kontext voll – aufgeräumt: {n} ältere Nachrichten ausgelagert. Das Wichtigste "
                     "kommt ins Gedächtnis, alles bleibt in diesem Chat auffindbar.")
    if b:
        teile.append(f"🖼 {b} ältere(s) Bild(er) aus dem Verlauf genommen – sonst wäre die Anfrage zu groß.")
    return " ".join(teile)


def weggefallen_holen(backend) -> list[dict]:
    """Seit dem letzten Abholen herausgekürzte Nachrichten (und leeren)."""
    weg = list(getattr(backend, "weggefallen", None) or [])
    if backend is not None:
        backend.weggefallen = []
    return weg


# Prompt-Cache (Anthropic): Lesen kostet ein Zehntel der Eingabe, Hineinlegen (5 Minuten) das 1,25-Fache.
CACHE_LESEN, CACHE_SCHREIBEN = 0.1, 1.25


def cost(ref: str | None, in_tok: int, out_tok: int, cache_lesen: int = 0, cache_schreiben: int = 0) -> float:
    """Grobe Kosten eines Zuges in US-Dollar (0.0 bei lokal/unbekannt). `in_tok` ist die ganze Eingabe; die
    Cache-Anteile darin werden mit ihrem Faktor gerechnet."""
    pp = price_per_million(ref)
    if pp is None:
        return 0.0
    pin, pout = pp
    normal = max(0, in_tok - cache_lesen - cache_schreiben)
    eingabe = normal + cache_lesen * CACHE_LESEN + cache_schreiben * CACHE_SCHREIBEN
    return (eingabe * pin + out_tok * pout) / 1_000_000
