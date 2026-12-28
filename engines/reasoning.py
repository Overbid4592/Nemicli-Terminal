"""Reine Auswahl von Denkparametern und Gesamtbudgets, ohne Modellaufrufe.

Ollama: https://docs.ollama.com/api/openai-compatibility
GPT-OSS: https://docs.ollama.com/capabilities/thinking
Kimi: https://platform.kimi.ai/docs/guide/kimi-k2-6-quickstart
Kimi 2.5: https://huggingface.co/moonshotai/Kimi-K2.5
OpenAI: https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create

Kimi bietet Thinking an/aus, aber keine belegten getrennten Denkstufen.
Die vier NemiCLI-Einstellungen ändern dort nur das Gesamtbudget.
"""

from __future__ import annotations

import re


DEFAULT_STRENGTH = "normal"
BUDGETS = {"schnell": 4096, "low": 6144, "normal": 8192, "stark": 16384, "max": 32768}
UNKNOWN_BUDGET = 65536      # Deckel für Modelle ohne Denkstufen-Profil (Haupt-Agent)
HELPER_BUDGET = 4096        # Helfer schreiben keine Romane – kurz helfen, Bericht abgeben
EFFORTS = {"schnell": "low", "low": "low", "normal": "medium", "stark": "high", "max": "high"}
NEUTRINO_EFFORTS = {"schnell": "none", "low": "none", "normal": "none", "stark": "medium", "max": "high"}
NEUTRINO_BUDGET = 12288     # Denken und Antwort zusammen; der Rest des Kontexts gehört dem Gespräch
# Ollama-Cloud-Modelle, die nur Denken an/aus kennen: die Stufen unterscheidet der gemeinsame Deckel für Denken
# und Antwort (schnell denkt nicht, max lässt die volle Länge).
AN_AUS_BUDGETS = {"schnell": 4096, "low": 6144, "normal": 8192, "stark": 16384, "max": UNKNOWN_BUDGET}

# Bewusst eine Liste bekannter Chat-Modelle: pro/chat/preview/codex und
# unbekannte Varianten bekommen nicht aufgrund eines Präfixes Parameter.
# Neuere Modellstufen und der gpt-5.6-Alias sind in den API-Modellseiten belegt:
# https://developers.openai.com/api/docs/models/gpt-5.4-nano
# https://developers.openai.com/api/docs/models/gpt-5.5
# https://developers.openai.com/api/docs/models/gpt-5.6-sol
# https://developers.openai.com/api/docs/models/gpt-6-astra · …/gpt-6.1-sol (o1 ist abgeschaltet)
_OPENAI_MODELS = {
    "o3", "o3-mini", "o4-mini",
    "gpt-5", "gpt-5-mini", "gpt-5-nano",
    "gpt-5.1", "gpt-5.2", "gpt-5.2-pro",
    "gpt-5.4", "gpt-5.4-mini", "gpt-5.4-nano", "gpt-5.4-pro",
    "gpt-5.5", "gpt-5.5-pro", "gpt-5.6", "gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna",
    "gpt-6-astra", "gpt-6-sol", "gpt-6-luna", "gpt-6.1-sol", "gpt-6.1-terra",
}
# Familien mit den Stufen low … xhigh, max (Modellseiten): „max“ in NemiCLI ist dort die echte Stufe max.
_OPENAI_BIS_MAX = ("gpt-5.6", "gpt-6", "gpt-6.1")
# Responses API: max_output_tokens zählt das Denken mit (OpenAI rät zu mindestens 25.000). None = Modell-Maximum.
RESPONSES_BUDGETS = {"schnell": 16384, "low": 24576, "normal": 32768, "stark": 65536, "max": None}
RESPONSES_HELFER = 16384


# Ollama Cloud: Rückfall, solange ollama.com/api/show nicht geantwortet hat (cloudprovider liest live).
# Schlüssel = Modellfamilie (alles vor dem ":"). ctx = Kontextfenster in Tokens,
# think = welche Denk-Werte reasoning_effort annimmt (None = an/aus geht nicht,
# False in der Liste = abschaltbar → "none"), default = Voreinstellung.
# reasoning_effort = none/low/medium/high/max (https://docs.ollama.com/api/openai-compatibility).
# Werte wie ollama.com/api/show sie meldet (thinking.values/default, model_info.*.context_length); live
# abgefragt gehen sie vor (cloudprovider.cloud_denken), die Tabelle gilt, wenn die Abfrage nicht geht.
OLLAMA_CLOUD: dict[str, dict] = {
    "beam":                {"ctx": 1_048_576, "think": ("low", "medium", "high", "xhigh", "max"), "default": "max"},
    "deepseek-v4-pro":     {"ctx": 1_048_576, "think": (False, "low", "high", "max"), "default": "low"},
    "deepseek-v4.1-flash": {"ctx": 1_048_576, "think": (False, "low", "high", "max"), "default": "high"},
    "gemma4":              {"ctx":   262_144, "think": (False, True), "default": False},
    "glm-5.2":             {"ctx": 1_048_576, "think": (False, "high", "max"), "default": "high"},
    "glm-5.3":             {"ctx": 1_048_576, "think": ("low", "high", "max"), "default": "max"},
    "glm-5.3-flash":       {"ctx": 1_048_576, "think": ("low", "high", "max"), "default": "max"},
    "gpt-oss":             {"ctx":   131_072, "think": ("low", "medium", "high"), "default": "medium"},
    "kimi-k2.6":           {"ctx":   262_144, "think": (False, True), "default": True},
    "kimi-k2.7-code":      {"ctx":   262_144, "think": (False, True), "default": True},
    "kimi-k3":             {"ctx": 1_048_576, "think": (False, "low", "high", "max"), "default": "max"},
    "kimi-k3.1-pro":       {"ctx": 1_048_576, "think": (False, "low", "medium", "high", "max"), "default": "max"},
    "mimo-v2.6-flash":     {"ctx": 1_048_576, "think": (False, True), "default": True},
    "mimo-v2.6-pro":       {"ctx": 1_048_576, "think": (False, True), "default": True},
    "minimax-m2.7":        {"ctx":   196_608, "think": (True,), "default": True},
    "minimax-m3":          {"ctx":   512_000, "think": (True,), "default": True},
    "minimax-m3.1-flash":  {"ctx": 1_000_000, "think": (True,), "default": True},
    "mistral-large-3":     {"ctx":   262_144, "think": None, "default": None},
    "mistral-large-4":     {"ctx": 1_048_576, "think": (True,), "default": True},
    "muse-spark-open":     {"ctx": 1_048_576, "think": (False, "low", "medium", "high", "max"), "default": "high"},
    "nemotron-3-nano":     {"ctx":   262_144, "think": (False, True), "default": True},
    "nemotron-3-super":    {"ctx":   262_144, "think": (False, True), "default": True},
    "nemotron-3-ultra":    {"ctx":   262_144, "think": (False, True), "default": True},
    # nicht mehr in der Modell-Liste von ollama.com – bleiben für bestehende Einstellungen
    "deepseek-v4-flash":   {"ctx": 1_048_576, "think": (False, "low", "high", "max"), "default": "low"},
    "glm-5.1":             {"ctx":   202_752, "think": (False, True), "default": True},
    "kimi-k2.5":           {"ctx":   262_144, "think": (False, True), "default": True},
    "kimi-k3.1-pro-highspeed": {"ctx": 1_048_576, "think": ("low", "high", "max"), "default": "max"},
    "qwen3.5":             {"ctx":   262_144, "think": (False, True), "default": True},
}
# Helfer auf Denk-Modellen: das Nachdenken zählt ins Budget – daher mehr Luft und die niedrigste Denkstufe.
CLOUD_HELPER_BUDGET = 16384


def cloud_info(family: str) -> dict | None:
    """Werte eines Ollama-Cloud-Modells: live aus ollama.com/api/show, sobald abgefragt
    (cloudprovider.cloud_denken), sonst die Tabelle OLLAMA_CLOUD."""
    try:
        import cloudprovider
        live = cloudprovider.cloud_denken(family)
    except Exception:
        live = None
    if live is None:
        return OLLAMA_CLOUD.get(family)
    if not live.get("ctx") and family in OLLAMA_CLOUD:
        live = dict(live, ctx=OLLAMA_CLOUD[family]["ctx"])
    return live


def ollama_family(model: str) -> str:
    """'deepseek-v4-flash:0731' → 'deepseek-v4-flash', 'kimi-k2.5:cloud' → 'kimi-k2.5'."""
    family = model.lower().removeprefix("library/").partition(":")[0]
    return family.removesuffix("-cloud")


def cloud_effort(family: str, strength: str, *, helper: bool = False) -> str | None:
    """reasoning_effort für ein Ollama-Cloud-Modell – oder None (nichts schicken).

    Stufen-Modelle (low/high/max): schnell und low → niedrigste Stufe, normal → die
    Voreinstellung des Modells, stark → high, max → max (oder high, wenn es
    kein max gibt). An/aus-Modelle: schnell → "none" (Denken aus), sonst wie
    voreingestellt (die Stufen trennt dort der Deckel, AN_AUS_BUDGETS). Helfer nehmen immer die niedrigste Stufe."""
    info = cloud_info(family)
    if not info or not info["think"]:
        return None
    werte = info["think"]
    stufen = [w for w in werte if isinstance(w, str)]
    if not stufen:                                   # nur an/aus
        if False in werte and (helper is False and strength == "schnell"):
            return "none"
        return None
    if helper or strength in ("schnell", "low"):
        return stufen[0]
    if strength == "normal":
        d = info["default"]
        return d if isinstance(d, str) else stufen[0]
    if strength == "stark":
        return "high" if "high" in stufen else stufen[-1]
    return "max" if "max" in stufen else ("high" if "high" in stufen else stufen[-1])


def _nur_an_aus(family: str) -> bool:
    """Denk-Modell ohne Stufen (nur Denken an/aus)?"""
    info = cloud_info(family)
    return bool(info and info["think"] and not any(isinstance(w, str) for w in info["think"]))


AUTO = "auto"
AUTO_LEITER = ("low", "normal", "stark", "max")   # auto beginnt unten und steigt, wenn eine Antwort abgeschnitten wird
_auto = {"stufe": AUTO_LEITER[0]}


def auto_stufe() -> str:
    return _auto["stufe"]


def auto_neu() -> None:
    """Neue Nachricht des Nutzers: auto beginnt wieder unten."""
    _auto["stufe"] = AUTO_LEITER[0]


def auto_hoeher() -> str | None:
    """Eine Stufe höher (Antwort war abgeschnitten) – die neue Stufe, oder None, wenn schon max."""
    i = AUTO_LEITER.index(_auto["stufe"]) if _auto["stufe"] in AUTO_LEITER else 0
    if i + 1 >= len(AUTO_LEITER):
        return None
    _auto["stufe"] = AUTO_LEITER[i + 1]
    return _auto["stufe"]


def wirksam(strength: str | None) -> str | None:
    """Die Stufe, die gerade gilt: bei auto die aktuelle der Leiter."""
    return _auto["stufe"] if strength == AUTO else strength


def normalize_strength(strength: str | None) -> str:
    strength = wirksam(strength)
    return strength if strength in BUDGETS else DEFAULT_STRENGTH


def profile(ref: str | None) -> str | None:
    """Nur belegte Kombinationen von Anbieter und Modell freischalten."""
    provider, _, model = (ref or "").partition(":")
    model = model.lower()
    if provider in ("ollama", "ollama_cloud"):
        # :cloud / :20b / Quantisierungs-Tags ändern nicht die Modellfamilie.
        family = model.removeprefix("library/").partition(":")[0]
        family = family.removesuffix("-cloud")
        if family in ("kimi-k2.5", "kimi-k2.6"):
            return "kimi"
        if family in ("gpt-oss", "gpt-oss-20b", "gpt-oss-120b"):
            return "ollama_effort"
        if provider == "ollama_cloud" and cloud_info(family) is not None:
            return "ollama_cloud"
    if provider == "moonshot" and cloud_info(ollama_family(model)) is not None:
        return "moonshot"            # Kimi direkt beim Hersteller: dieselben Stufen, reasoning_effort oben
    if provider == "neutrino":
        return "neutrino"
    if provider in ("openai", "chatgpt"):
        # Offizielle datierte Snapshots derselben bekannten Modellfamilien (ChatGPT-Konto: dieselben Namen).
        if _openai_basis(model) in _OPENAI_MODELS:
            return "openai_effort"
    return None


def _openai_basis(model: str) -> str:
    return re.sub(r"-\d{4}-\d{2}-\d{2}$", "", (model or "").lower())


def openai_effort(model: str, strength: str | None) -> str:
    """reasoning.effort für ein OpenAI-Modell: low/medium/high, bei „max“ die echte Stufe max, wo es sie gibt."""
    strength = normalize_strength(strength)
    basis = _openai_basis(model)
    if strength == "max" and any(basis == f or basis.startswith(f + "-") for f in _OPENAI_BIS_MAX):
        return "max"
    return EFFORTS[strength]


def responses_options(provider: str, model: str, strength: str | None, *, helper: bool = False) -> dict:
    """Optionen für die Responses API. Beim ChatGPT-Konto ist max_output_tokens nicht erlaubt (Plan-Kontingent)."""
    opts: dict = {}
    denkt = profile(f"{provider}:{model}") == "openai_effort"
    if denkt:
        opts["reasoning"] = {"effort": "low" if helper else openai_effort(model, strength)}
    if provider != "chatgpt":
        budget = (RESPONSES_HELFER if denkt else HELPER_BUDGET) if helper else             RESPONSES_BUDGETS[normalize_strength(strength)] if denkt else None
        if budget:
            opts["max_output_tokens"] = budget
    return opts


def request_options(provider: str, model: str, strength: str | None,
                    *, helper: bool = False) -> dict[str, int | str]:
    """API-Optionen. Unbekannte Ollama-Modelle bekommen einen hohen Deckel: Denk-Modelle zählen
    ihr Nachdenken mit, und bezahlt wird nur, was wirklich geschrieben wird."""
    kind = profile(f"{provider}:{model}")
    if kind is None:
        if provider not in ("ollama", "ollama_cloud"):
            # Andere Anbieter lehnen einen Deckel über dem Modell-Maximum ab (gpt-4o: 16k → 400);
            # ohne Angabe gilt ihr eigenes Maximum. Der kleine Helfer-Deckel passt überall.
            return {"max_tokens": HELPER_BUDGET} if helper else {}
        return {"max_tokens": HELPER_BUDGET if helper else UNKNOWN_BUDGET}
    if kind == "neutrino":
        # Stufen des Programms: none, low, medium, high. Ohne Denken hält das Modell eine Rolle am besten.
        strength = normalize_strength(strength)
        return {"max_tokens": HELPER_BUDGET if helper else min(BUDGETS[strength], NEUTRINO_BUDGET),
                "reasoning_effort": "none" if helper else NEUTRINO_EFFORTS[strength]}
    if kind == "moonshot":
        # Ohne Deckel gilt das Maximum des Herstellers (131.072); temperature & Co. sind dort fest.
        opts = {"max_completion_tokens": CLOUD_HELPER_BUDGET} if helper else {}
        effort = cloud_effort(ollama_family(model), normalize_strength(strength), helper=helper)
        if effort:
            opts["reasoning_effort"] = effort
        return opts
    if kind == "ollama_cloud":
        # Flatrate-Modelle mit riesigem Fenster: der Haupt-Agent behält den hohen
        # Deckel (Denken zählt mit), Helfer bekommen genug Luft und Stufe niedrig.
        strength = normalize_strength(strength)
        deckel = AN_AUS_BUDGETS[strength] if _nur_an_aus(ollama_family(model)) else UNKNOWN_BUDGET
        opts: dict[str, int | str] = {"max_tokens": CLOUD_HELPER_BUDGET if helper else deckel}
        effort = cloud_effort(ollama_family(model), strength, helper=helper)
        if effort:
            opts["reasoning_effort"] = effort
        return opts
    strength = normalize_strength(strength)
    budget = max(BUDGETS[strength], 8192) if helper else BUDGETS[strength]
    token_key = "max_completion_tokens" if kind == "openai_effort" else "max_tokens"
    # Bei Kimi fordert high Thinking an; es bezeichnet keine zusätzliche
    # modellinterne Stufe. Die Unterscheidung der Menüpunkte ist das Budget.
    effort = "high" if kind == "kimi" else EFFORTS[strength]
    return {token_key: budget, "reasoning_effort": effort}


ARBEIT_BUDGET = 32768       # Arbeits-Agenten (Office): Denken plus viele Aktionen in einer Antwort


def arbeit_options(provider: str, model: str, strength: str | None, *, mehr: bool = False) -> dict[str, int | str]:
    """Wie ein Helfer (niedrigste Denkstufe), aber mit mehr Luft für Antworten voller Aktionen; `mehr` (nach einer
    abgeschnittenen Antwort): die volle Länge des Haupt-Agenten. Nur Ollama (lokal und Cloud) und Moonshot bekommen
    den höheren Deckel – andere Anbieter lehnen Werte über ihrem Modell-Maximum ab."""
    opts = request_options(provider, model, strength, helper=True)
    kind = profile(f"{provider}:{model}")
    if provider in ("ollama", "ollama_cloud") or kind in ("ollama_cloud", "moonshot"):
        for k in ("max_tokens", "max_completion_tokens"):
            if k in opts:
                opts[k] = max(int(opts[k]), UNKNOWN_BUDGET if mehr else ARBEIT_BUDGET)
    return opts


def strength_menu(ref: str | None) -> dict[str, str]:
    kind = profile(ref)
    if kind is None:
        return {}
    if kind in ("ollama_cloud", "moonshot"):
        _prov, _, model = (ref or "").partition(":")
        fam = ollama_family(model)
        info = cloud_info(fam)
        try:                                         # live gelesen, sonst die Tabelle
            import pricing
            n = pricing.context_window(ref)
        except Exception:
            n = info["ctx"]
        ctx = f"{n:,}".replace(",", ".")
        out = {}
        for key in BUDGETS:
            e = cloud_effort(fam, key)
            if info["think"] is None:
                txt = "kein Denk-Modell"
            elif e == "none":
                txt = "Denken aus"
            elif e is None:
                txt = "Denken an (Voreinstellung)"
            else:
                txt = f"Denkstufe {e}"
            if kind == "moonshot":
                umfang = "Antwort bis 131.072"
            elif _nur_an_aus(fam):
                umfang = ("Antwort bis " if e == "none" else "bis ") + f"{AN_AUS_BUDGETS[key]:,}".replace(",", ".") \
                    + (" Tokens" if e == "none" else " Tokens für Denken und Antwort")
            else:
                umfang = "Antwort bis 65.536"
            out[key] = f"{txt} · Kontext {ctx} Tokens · {umfang}"
        return out
    if kind == "neutrino":
        stufen = {"none": "Denken aus", "medium": "mittlere Denkstufe", "high": "hohe Denkstufe"}
        return {key: f"{stufen[NEUTRINO_EFFORTS[key]]} · bis zu " + f"{min(b, NEUTRINO_BUDGET):,}".replace(",", ".")
                + " Tokens" for key, b in BUDGETS.items()}
    if kind == "kimi":
        return {key: "Thinking an · bis zu " + f"{budget:,}".replace(",", ".")
                + " Tokens für Denken und Antwort" for key, budget in BUDGETS.items()}
    if kind == "openai_effort":
        provider, _, model = (ref or "").partition(":")
        out = {}
        for key, budget in RESPONSES_BUDGETS.items():
            stufe = {"low": "niedrige", "medium": "mittlere", "high": "hohe", "max": "höchste"}[openai_effort(model, key)]
            if provider == "chatgpt":
                umfang = "aus dem ChatGPT-Plan"
            elif budget is None:
                umfang = "ohne Deckel (bis zum Modell-Maximum)"
            else:
                umfang = "bis zu " + f"{budget:,}".replace(",", ".") + " Tokens für Denken und Antwort"
            out[key] = f"{stufe} Denkstufe · {umfang}"
        return out
    return {
        "schnell": "niedrige Denkstufe · bis zu 4.096 Tokens für Denken und Antwort",
        "low": "niedrige Denkstufe · bis zu 6.144 Tokens für Denken und Antwort",
        "normal": "mittlere Denkstufe · bis zu 8.192 Tokens für Denken und Antwort",
        "stark": "hohe Denkstufe · bis zu 16.384 Tokens für Denken und Antwort",
        "max": "hohe Denkstufe wie stark · größeres Budget: 32.768 Tokens",
    }


def strength_note(ref: str | None, strength: str | None) -> str:
    kind = profile(ref)
    if kind is None:
        return ""
    strength = normalize_strength(strength)
    description = strength_menu(ref)[strength]
    if kind == "kimi":
        return description + ". Kimi bietet keine getrennten Denkstufen; geändert wird das Budget."
    if kind == "ollama_cloud":
        return description + " (Ollama Cloud)."
    if kind == "moonshot":
        return description + " (Moonshot)."
    if kind == "openai_effort" and openai_effort((ref or "").partition(":")[2], strength) == "max":
        return description + "."
    if strength == "max":
        return description + " für Denken und Antwort; keine zusätzliche Denkstufe."
    return description + "."
