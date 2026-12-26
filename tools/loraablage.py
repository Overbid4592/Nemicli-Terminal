"""
loraablage.py - LoRAs von außen (Civitai, Hugging Face …): Ablage je Bauart, Erkennung, Freigabe, Prompt-Syntax.

Ablage:  KI-Modelle/KI-Bild/BildgenKI/<Modell>/<bauart>lora/<name>.safetensors, z. B. Krea2/krea2lora/
         Ein Ordner je Bauart (bildordner.FAMILIEN), direkt beim Modell. Am Kopf der Datei wird erkannt, wohin sie
         gehört; liegt sie falsch, steht ein Hinweis dabei. Der frühere Ort KI-Bild/LoRA/<bauart>/ wird weiter gelesen.

Benutzt wird eine LoRA erst nach der Freigabe durch den Nutzer (Controllcenter 🧩 LoRAs). Die Freigabe gilt für genau
diese Datei (SHA-256), ändert sich die Datei, ist sie weg – auch zwischen Anzeigen und Klick (`sha` muss stimmen).
Name, Auslösewörter und alle Trainings-Tags laufen vorher durch die Bildsperre; schlägt sie an, gibt es keine
Freigabe. Negative Stärke gibt es nur bei LoRAs, die der Nutzer als Slider markiert, und nie aus einem Prompt der KI.
Tempo-LoRAs (Lightning, Turbo, Hyper …): je Freigabe eigene Schritte und CFG (tempo).

Im Prompt:  <lora:name:0.8>   (Stärke optional, sonst die eingestellte; Auslösewörter kommen von selbst dazu)
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

BAUARTEN: dict[str, str] = {"krea2": "Krea 2", "sdxl": "SDXL · Pony · Illustrious", "sd15": "SD 1.5",
                            "flux1": "FLUX.1", "flux2klein4b": "FLUX.2 klein 4B",
                            "flux2klein9b": "FLUX.2 klein 9B", "zimage": "Z-Image", "qwenimage": "Qwen-Image",
                            "chroma": "Chroma"}
FLUX2 = frozenset({"flux2klein4b", "flux2klein9b"})
FLUX2_ALT = "flux2"                            # früher eine Bauart für alle Größen: Ordner und Freigaben gelten weiter
MALT_SCHON = frozenset(BAUARTEN)               # Bauarten, deren Motor LoRAs aus der Ablage einsetzt
ENDUNG = ".safetensors"
VORGABE_STAERKE = 0.8
STAERKE = (0.0, 4.0)
SLIDER_STAERKE = (-4.0, 4.0)
TEMPO_SCHRITTE = (1, 80)                       # eigene Schritte einer Tempo-LoRA (0 = wie eingestellt)
TEMPO_CFG = (1.0, 20.0)                        # eigene CFG einer Tempo-LoRA (0 = wie eingestellt)
AUSLOESER_MAX = 200
TAGS_ZEIGEN = 15
TAGS_PRUEFEN = 5000                            # so viele Trainings-Tags prüft die Bildsperre höchstens (alle üblichen)
FREIGABEN = "lora_freigaben"                   # Config: {sha: {name, bauart, staerke, slider, ausloeser, ki, …}}
PRUEFSUMMEN = "lora_pruefsummen.json"          # im Datenordner (nicht in der Ablage): {Pfad: [Größe, mtime_ns, sha]}

_TAG = re.compile(r"<lora:([^:<>]{1,80}?)(?::\s*([-+]?(?:\d+(?:[.,]\d*)?|[.,]\d+)))?\s*>", re.IGNORECASE)
# Alle anderen Netz-Tags der WebUI-Welt (auch <lora:…> mit mehreren Werten): kein Motor bekommt sie – WebUI und
# ComfyUI würden sie an der Ablage vorbei selbst laden.
_FREMD_TAG = re.compile(r"<\s*(?:lora|lyco|lycoris|locon|loha|lokr|hypernet|hypernetwork|embedding|ti|textual"
                        r"[_ ]?inversion|dora|lcm)\s*:[^<>]{0,200}>", re.IGNORECASE)
# Merkmale der Bauarten in den Schlüsseln (Punkte und Unterstriche gleich behandelt)
_MERKMALE: tuple[tuple[str, re.Pattern], ...] = (
    ("krea2", re.compile(r"(?:^|[._])blocks[._]\d+[._]attn[._](?:wq|wk|wv|wo)(?:[._]|$)|txtfusion")),
    ("chroma", re.compile(r"distilled_guidance_layer")),
    ("flux", re.compile(r"double_blocks|single_blocks|single_transformer_blocks")),
    ("qwenimage", re.compile(r"transformer_blocks[._]\d+[._](?:img_mod|txt_mod|img_mlp|txt_mlp)")),
    ("zimage", re.compile(r"context_refiner|noise_refiner|layers[._]\d+[._]attention[._](?:qkv|to_q)")),
    ("sd", re.compile(r"input_blocks[._]\d+[._]\d+[._]transformer_blocks|down_blocks[._]\d+[._]attentions")),
)


class AblageFehler(RuntimeError):
    """Eine LoRA im Prompt lässt sich nicht benutzen (fehlt, nicht freigegeben, Stärke nicht erlaubt)."""


def wurzel() -> Path:
    """Darunter liegt je Modellfamilie ein Ordner mit ihren LoRAs."""
    import modellorte
    return modellorte.lora_ordner()


def ordner(bauart: str, anlegen: bool = False) -> Path:
    if bauart not in BAUARTEN:
        raise ValueError(f"Bauart {bauart!r} gibt es nicht – {', '.join(BAUARTEN)}")
    from bildordner import NACH_ID
    d = wurzel() / NACH_ID[bauart].ordner / NACH_ID[bauart].lora
    if anlegen:
        d.mkdir(parents=True, exist_ok=True)
    return d


def alle_ordner(bauart: str) -> list[Path]:
    """Alle Orte, an denen LoRAs dieser Bauart liegen dürfen: der eigene Ordner, weitere „…lora“-Ordner im
    Modellordner und der frühere Ort."""
    import modellorte
    from bildordner import ist_lora_ordner
    haupt = ordner(bauart)
    weitere = []
    try:
        weitere = [d for d in sorted(haupt.parent.iterdir()) if d.is_dir() and ist_lora_ordner(d.name)]
    except OSError:
        pass
    alt = modellorte.lora_alt()
    frueher = [alt / bauart, *([alt / FLUX2_ALT] if bauart in FLUX2 else [])]
    return list(dict.fromkeys([haupt, *weitere, *frueher]))


def ordner_anlegen() -> Path:
    """Alle Ordner der Ablage anlegen (beim Öffnen der Seite im Controllcenter)."""
    for b in BAUARTEN:
        ordner(b, anlegen=True)
    return wurzel()


def erkennen(schluessel) -> set[str]:
    """Bauarten, zu denen die Schlüssel einer LoRA passen (leer: unbekannt)."""
    text = "\n".join(list(schluessel)[:400])
    raus: set[str] = set()
    for art, muster in _MERKMALE:
        if muster.search(text):
            raus |= {"flux": {"flux1", "chroma", *FLUX2},
                     "sd": {"sdxl"} if re.search(r"lora_te2_|text_encoder_2|te2[._]", text) else {"sdxl", "sd15"}
                     }.get(art, {art})
            break
    return raus


def _meta_tags(meta: dict, n: int = TAGS_ZEIGEN) -> list[str]:
    """Die `n` häufigsten Trainings-Tags (kohya: ss_tag_frequency)."""
    try:
        roh = json.loads(meta.get("ss_tag_frequency") or "{}")
    except (ValueError, TypeError):
        return []
    zaehler: dict[str, int] = {}
    for gruppe in roh.values() if isinstance(roh, dict) else ():
        if isinstance(gruppe, dict):
            for tag, anzahl in gruppe.items():
                t = " ".join(str(tag).split())[:60]
                if t and isinstance(anzahl, (int, float)):
                    zaehler[t] = zaehler.get(t, 0) + int(anzahl)
    return [t for t, _ in sorted(zaehler.items(), key=lambda kv: -kv[1])[:n]]


def _typ(schluessel) -> str:
    """Wie die Datei gebaut ist – zum Anzeigen (LoRA, LoCon, LoHa, LoKr)."""
    text = "\n".join(list(schluessel)[:4000])
    for merkmal, name in (("hada_w1_a", "LoHa"), ("lokr_w1", "LoKr")):
        if merkmal in text:
            return name
    return "LoRA"


def _meta_ausloeser(meta: dict) -> str:
    for k in ("modelspec.trigger_phrase", "trigger_phrase", "trigger_word", "ss_activation_text"):
        if (wert := " ".join(str(meta.get(k) or "").split())):
            return wert[:AUSLOESER_MAX]
    return ""


def _pruefsummen_pfad() -> Path:
    """Zwischenspeicher der Prüfsummen im Datenordner – in der Ablage könnte ihn jeder ändern, der eine LoRA
    hineinlegt (und so eine getauschte Datei mit der alten Prüfsumme erscheinen lassen)."""
    try:
        from paths import DATEN
    except Exception:                                    # Selbsttest ohne Bootstrap
        return wurzel().parent / PRUEFSUMMEN
    return Path(DATEN) / PRUEFSUMMEN


def _pruefsummen() -> dict:
    try:
        d = json.loads(_pruefsummen_pfad().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def sha256(pfad: Path, merken: bool = True) -> str:
    """SHA-256 der Datei, zwischengespeichert nach Größe und Änderungszeit."""
    st = pfad.stat()
    cache = _pruefsummen()
    alt = cache.get(str(pfad))
    if isinstance(alt, list) and len(alt) == 3 and alt[0] == st.st_size and alt[1] == st.st_mtime_ns:
        return str(alt[2])
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for stueck in iter(lambda: f.read(1 << 20), b""):
            h.update(stueck)
    sha = h.hexdigest()
    if merken:
        cache[str(pfad)] = [st.st_size, st.st_mtime_ns, sha]
        try:
            from atomar import text_schreiben
            text_schreiben(_pruefsummen_pfad(), json.dumps(cache, ensure_ascii=False))
        except (OSError, ImportError):
            pass
    return sha


def umgezogen(paare: list[tuple[Path, Path]]) -> None:
    """Gemerkte Prüfsummen verschobener Dateien unter dem neuen Pfad weiterführen (Größe und Zeit bleiben gleich)."""
    cache = _pruefsummen()
    neu = {str(z): cache.pop(str(q)) for q, z in paare if str(q) in cache}
    if neu:
        from atomar import text_schreiben
        text_schreiben(_pruefsummen_pfad(), json.dumps({**cache, **neu}, ensure_ascii=False))


def _freigaben() -> dict:
    import config
    d = config.load().get(FREIGABEN)
    return d if isinstance(d, dict) else {}


def sperrgrund(name: str, ausloeser: str, tags: list[str]) -> str | None:
    """Warum diese LoRA nicht freigegeben werden darf (Bildsperre über Name, Auslösewörter, Tags) – sonst None."""
    import bildsperre
    for teil in (name.replace("_", " ").replace("-", " "), ausloeser, ", ".join(tags)):
        if teil and (g := bildsperre.grund(teil)):
            return g
    return None


_KOPF_CACHE: dict = {}                         # (Pfad, Größe, mtime_ns, Bauart) -> Angaben aus dem Dateikopf


def _kopf_angaben(pfad: Path, bauart: str) -> dict:
    """Was der Dateikopf sagt (Bauart der Matrizen, Erkennung, Tags, Auslöser, Sperrgrund) – je Dateistand einmal
    gelesen; die Anleitung der KI fragt das bei jedem Gespräch."""
    import lora as L
    st = pfad.stat()
    k = (str(pfad), st.st_size, st.st_mtime_ns, bauart)
    if k in _KOPF_CACHE:
        return dict(_KOPF_CACHE[k])
    schluessel, meta = L.kopf_lesen(pfad)
    alle_tags = _meta_tags(meta, TAGS_PRUEFEN)
    angaben = {"art": L.bauart_der_matrizen(schluessel, lycoris=True), "typ": _typ(schluessel),
               "erkannt": sorted(erkennen(schluessel)), "tags": alle_tags[:TAGS_ZEIGEN],
               "ausloeser": _meta_ausloeser(meta), "_sperre_tags": sperrgrund(pfad.stem, "", alle_tags) or ""}
    if len(_KOPF_CACHE) > 512:
        _KOPF_CACHE.clear()
    _KOPF_CACHE[k] = angaben
    return dict(angaben)


def _tempo_wert(wert, grenzen: tuple, ganz: bool):
    """Eigene Schritte/CFG einer Freigabe: 0 oder leer = keine; sonst in den Grenzen."""
    try:
        z = float(wert or 0)
    except (TypeError, ValueError):
        return 0
    if z <= 0:
        return 0
    z = min(max(z, grenzen[0]), grenzen[1])
    return int(round(z)) if ganz else round(z, 2)


def eintrag(pfad: Path, bauart: str, sha: bool = True) -> dict:
    """Alles zu einer LoRA-Datei für die Liste und die Prüfung."""
    e = {"name": pfad.stem, "datei": pfad.name, "pfad": str(pfad), "bauart": bauart, "erkannt": [], "warnung": "",
         "art": "", "typ": "", "groesse": 0, "sha": "", "freigegeben": False, "staerke": VORGABE_STAERKE,
         "slider": False, "ausloeser": "", "tags": [], "gesperrt": "", "malt": bauart in MALT_SCHON, "ki": False,
         "schritte": 0, "cfg": 0}
    try:
        e["groesse"] = pfad.stat().st_size
        angaben = _kopf_angaben(pfad, bauart)
    except Exception as exc:
        e["warnung"] = f"Datei nicht lesbar: {type(exc).__name__}"
        return e
    sperre_tags = angaben.pop("_sperre_tags")
    e.update(angaben)
    erkannt = set(e["erkannt"])
    if erkannt and bauart not in erkannt:
        e["warnung"] = ("passt wohl zu " + " / ".join(BAUARTEN[b] for b in sorted(erkannt))
                        + f", liegt aber im Ordner {bauart}")
    elif e["art"] != "lora":
        e["warnung"] = f"{e['art']} wird noch nicht unterstützt"
    if sha:
        e["sha"] = sha256(pfad)
        f = _freigaben().get(e["sha"])
        if isinstance(f, dict) and (f.get("bauart") == bauart or f.get("bauart") == FLUX2_ALT and bauart in FLUX2):
            e.update(freigegeben=True, slider=bool(f.get("slider")), ausloeser=str(f.get("ausloeser") or ""),
                     ki=bool(f.get("ki", True)),                  # ältere Freigaben: die KI darf
                     schritte=_tempo_wert(f.get("schritte"), TEMPO_SCHRITTE, True),
                     cfg=_tempo_wert(f.get("cfg"), TEMPO_CFG, False))
            e["staerke"] = _staerke(f.get("staerke"), e["slider"])
    e["gesperrt"] = sperre_tags or sperrgrund(e["name"], e["ausloeser"], []) or ""
    return e


def eintraege(sha: bool = True) -> list[dict]:
    """Alle LoRAs der Ablage, je Bauart nach Namen."""
    raus = []
    for b in BAUARTEN:
        dateien: dict[str, Path] = {}                  # derselbe Name an zwei Orten: der eigene Ordner zuerst
        for d in alle_ordner(b):
            if d.is_dir():
                for p in d.glob("*" + ENDUNG):
                    dateien.setdefault(p.name.lower(), p)
        raus += [eintrag(dateien[n], b, sha) for n in sorted(dateien)]
    return raus


def _staerke(wert, slider: bool) -> float:
    lo, hi = SLIDER_STAERKE if slider else STAERKE
    try:
        return round(min(max(float(wert), lo), hi), 2)
    except (TypeError, ValueError):
        return VORGABE_STAERKE


def _in_ablage(pfad: Path) -> tuple[Path, str] | None:
    """(echter Pfad, Bauart), wenn `pfad` eine .safetensors direkt in einem Ordner der Ablage ist."""
    try:
        echt = Path(pfad).resolve(strict=True)
    except (OSError, RuntimeError):
        return None
    if echt.suffix.lower() != ENDUNG or not echt.is_file():
        return None
    for b in BAUARTEN:
        try:
            if any(echt.parent == d.resolve() for d in alle_ordner(b)):
                return echt, b
        except OSError:
            continue
    return None


_AUSLOESER_ALLE: dict = {"zeit": 0.0, "woerter": ()}
AUSLOESER_FRISCH_S = 60                        # Auslösewörter der Ablage so lange gemerkt (Index liest viele Bilder)


def freigeben(pfad: str, an: bool, staerke=None, slider: bool = False, ausloeser: str = "",
              ki: bool = True, sha: str | None = None, schritte=0, cfg=0) -> str | None:
    """Freigabe setzen oder entziehen (nur der Nutzer, aus dem Controllcenter). `ki`: auch die KIs dürfen sie
    nutzen – sonst nur Wege des Nutzers. `sha`: die Prüfsumme, die der Nutzer gesehen hat – hat sich die Datei
    seitdem geändert, gibt es keine Freigabe. `schritte`/`cfg`: Tempo-LoRA (0 = wie eingestellt).
    Fehlertext oder None."""
    import config
    ort = _in_ablage(Path(pfad))
    if ort is None:
        return "Diese Datei liegt nicht in der LoRA-Ablage."
    echt, bauart = ort
    ist = sha256(echt)
    alle = dict(_freigaben())
    _AUSLOESER_ALLE["zeit"] = 0.0                     # Auslösewörter beim nächsten Gebrauch neu lesen
    if not an:
        alle.pop(ist, None)
        if sha:
            alle.pop(str(sha), None)
        config.update(**{FREIGABEN: alle})
        return None
    if sha is not None and str(sha).lower() != ist:
        return ("Die Datei hat sich geändert, seit sie angezeigt wurde (andere SHA-256) – neu einlesen und die "
                "Prüfsumme noch einmal vergleichen.")
    e = eintrag(echt, bauart)
    if e["art"] != "lora":
        return f"{e['art']} wird noch nicht unterstützt."
    if e["erkannt"] and bauart not in e["erkannt"]:
        return f"Die LoRA {e['warnung']} – erst in den passenden Ordner legen."
    ausloeser = " ".join(str(ausloeser or "").split())[:AUSLOESER_MAX]
    if (grund := e["gesperrt"] or sperrgrund(e["name"], ausloeser, [])):
        return f"🔒 Bildsperre: {grund} – diese LoRA wird nicht freigegeben."
    alle[ist] = {"name": e["name"], "bauart": bauart, "staerke": _staerke(staerke if staerke is not None
                                                                          else e["staerke"], slider),
                 "slider": bool(slider), "ausloeser": ausloeser, "ki": bool(ki),
                 "schritte": _tempo_wert(schritte, TEMPO_SCHRITTE, True), "cfg": _tempo_wert(cfg, TEMPO_CFG, False)}
    config.update(**{FREIGABEN: alle})
    return None


def tempo(loras: list[tuple[Path, float]]) -> dict:
    """Eigene Schritte/CFG der ersten Tempo-LoRA unter `loras` ({"schritte": n, "cfg": x}, nur gesetzte)."""
    raus: dict = {}
    if not loras:
        return raus
    pfade = {str(Path(p)) for p, _ in loras}
    for e in eintraege():
        if e["pfad"] in pfade and e["freigegeben"]:
            if e["schritte"] and "schritte" not in raus:
                raus["schritte"] = e["schritte"]
            if e["cfg"] and "cfg" not in raus:
                raus["cfg"] = e["cfg"]
    return raus


def prompt_lesen(prompt: str) -> tuple[str, list[tuple[str, float | None]]]:
    """(Prompt ohne <lora:…> und andere Netz-Tags, [(Name, Stärke oder None)]) – ohne Tag bleibt der Prompt, wie
    er ist."""
    wuensche = []
    for m in _TAG.finditer(prompt or ""):
        st = float(m.group(2).replace(",", ".")) if m.group(2) else None
        wuensche.append((m.group(1).strip(), st))
    if not wuensche and not _FREMD_TAG.search(prompt or ""):
        return prompt, []
    rest = " ".join(_FREMD_TAG.sub(" ", _TAG.sub(" ", prompt)).split())
    rest = re.sub(r",(?:\s*,)+", ",", re.sub(r"\s+([,.;:])", r"\1", rest))
    return rest.strip(" ,"), wuensche


_HINWEISE: list[str] = []                      # weggelassene LoRAs des letzten Bildes (Wege der KI)


def letzte_hinweise() -> list[str]:
    """Was beim letzten Bild weggelassen wurde – für das Ergebnis an die KI (gemalt wird nacheinander)."""
    return list(_HINWEISE)


def weglassen(text: str) -> None:
    _HINWEISE.append(text)


def neues_bild() -> None:
    """Vor jedem Bild: die Hinweise des vorigen gelten nicht mehr."""
    _HINWEISE.clear()


def aus_gesperrtem_kern(name: str | None = None) -> dict[str, float | None]:
    """LoRAs im Kern der Figur `name` (None: die aktive), wenn der Kern gesperrt ist (dann ändert ihn nur der
    Nutzer): {Name klein: Stärke aus dem Kern}. Sie gelten als Wahl des Nutzers, auch wenn die KI sich malt."""
    try:
        import charakter
        if not charakter.kern_gesperrt(name):
            return {}
        return {n.lower(): st for n, st in prompt_lesen(charakter.kern(name))[1]}
    except Exception:
        return {}


def aufloesen(wuensche: list[tuple[str, float | None]], bauart: str, von_ki: bool = True,
              vom_nutzer: dict[str, float | None] | None = None) -> tuple[list[tuple[Path, float]], list[str]]:
    """[(Pfad, Stärke)] und Auslösewörter der gewünschten LoRAs. Fehlt eine, ist sie nicht (für die KI)
    freigegeben oder ist ihre Stärke nicht erlaubt: auf Wegen der KI wird sie weggelassen und das Bild trotzdem
    gemalt (Grund in letzte_hinweise), auf Wegen des Nutzers AblageFehler. `vom_nutzer`: LoRAs aus dem gesperrten
    Kern (aus_gesperrtem_kern) – auf Wegen der KI wie eine Wahl des Nutzers, mit der Stärke aus dem Kern."""
    _HINWEISE.clear()
    if not wuensche:
        return [], []
    if bauart not in MALT_SCHON:
        grund = f"Für {BAUARTEN.get(bauart, bauart)} gibt es keine LoRAs aus der Ablage"
        if von_ki:
            weglassen(f"{grund}; gemalt ohne LoRA")
            return [], []
        raise AblageFehler(grund)
    vorhanden = {e["name"].lower(): e for e in eintraege() if e["bauart"] == bauart}
    nutzbar = [x for x in vorhanden.values() if x["freigegeben"] and not x["gesperrt"] and (x["ki"] or not von_ki)]
    frei = ", ".join(f"<lora:{x['name']}>" for x in nutzbar) or "noch keine"
    loras, ausloeser, gesehen = [], [], set()
    for name, st in wuensche:
        e = vorhanden.get(name.lower())
        aus_kern = von_ki and bool(vom_nutzer) and name.lower() in vom_nutzer
        if aus_kern:
            st = vom_nutzer[name.lower()]              # die Zahl im Kern gilt, nicht die der KI
        nutzer = not von_ki or aus_kern
        staerke = (e["staerke"] if st is None else st) if e else 0.0
        if e is None:
            grund = f"Eine LoRA „{name}“ gibt es für {BAUARTEN[bauart]} nicht. Nutzbar: {frei}"
        elif not e["freigegeben"] or e["gesperrt"]:
            grund = (f"LoRA „{e['name']}“ ist nicht freigegeben – das macht der Nutzer im Controllcenter "
                     "(🧩 LoRAs)")
        elif not nutzer and not e["ki"]:
            grund = f"Die LoRA „{e['name']}“ hat der Nutzer nur für sich freigegeben, nicht für die KI. Nutzbar: {frei}"
        elif staerke < 0 and (not nutzer or not e["slider"]):
            grund = (f"Negative Stärke bei „{e['name']}“ geht nur bei einem Slider und nur, wenn der Nutzer sie "
                     "selbst wählt")
        else:
            grund = ""
        if grund:
            if not von_ki:
                raise AblageFehler(grund)
            weglassen(f"{grund} – weggelassen, das Bild ist ohne sie gemalt")
            continue
        if e["name"].lower() in gesehen:
            continue
        gesehen.add(e["name"].lower())
        loras.append((Path(e["pfad"]), _staerke(staerke, e["slider"])))
        if e["ausloeser"]:
            ausloeser.append(e["ausloeser"])
    return loras, ausloeser


def mit_ausloesern(prompt: str, ausloeser: list[str]) -> str:
    """Auslösewörter vorn in den Prompt, soweit sie noch nicht darin stehen."""
    fehlt = [a for a in ausloeser if a and a.lower() not in prompt.lower()]
    return ", ".join([*fehlt, prompt]) if fehlt else prompt




def _alle_ausloeser() -> tuple[str, ...]:
    import time
    if time.monotonic() - _AUSLOESER_ALLE["zeit"] > AUSLOESER_FRISCH_S:
        try:
            w = {" ".join(e["ausloeser"].split()) for e in eintraege() if e.get("ausloeser")}
        except Exception:
            w = set()
        _AUSLOESER_ALLE.update(zeit=time.monotonic(), woerter=tuple(sorted((x for x in w if len(x) >= 3), key=len,
                                                                            reverse=True)))
    return _AUSLOESER_ALLE["woerter"]


def ohne_loras(text: str) -> str:
    """Text ohne LoRA-Spuren: Netz-Tags und Auslösewörter aller LoRAs der Ablage. Für alles, was nach dem Malen
    gespeichert oder gezeigt wird (Bild-Angaben, Gedächtnis, Prompt-Bibliothek)."""
    roh = str(text or "")
    text = prompt_lesen(roh)[0]
    for a in _alle_ausloeser():
        text = re.sub(rf"(?i)(?<!\w){re.escape(a)}(?!\w)", " ", text)
    if text == roh:
        return roh
    text = re.sub(r",(?:\s*,)+", ",", re.sub(r"\s+([,.;:])", r"\1", " ".join(text.split())))
    return text.strip(" ,")


def fuer_ki(prompt: str) -> tuple[str, list[tuple[str, float | None]], int]:
    """Was die KI von einem Prompt mit LoRA-Tags (etwa ihrem Kern) sehen darf: (Text ohne Netz-Tags, die für sie
    freigegebenen LoRAs daraus, Zahl der verdeckten). Nur für den Nutzer freigegebene, gesperrte und unbekannte
    LoRAs bleiben ungenannt, ihre Auslösewörter fallen aus dem Text."""
    text, loras = prompt_lesen(prompt)
    if not loras:
        return text, [], 0
    try:
        alle = {e["name"].lower(): e for e in eintraege()}
    except Exception:
        alle = {}
    offen = [(n, st) for n, st in loras if (e := alle.get(n.lower())) and e["freigegeben"] and e["ki"]
             and not e["gesperrt"]]
    frei = {n.lower() for n, _ in offen}
    for n, _ in loras:
        if n.lower() not in frei and (a := (alle.get(n.lower()) or {}).get("ausloeser")):
            text = re.sub(rf"(?i)(?<!\w){re.escape(a)}(?!\w)", " ", text)
    text = re.sub(r",(?:\s*,)+", ",", re.sub(r"\s+([,.;:])", r"\1", " ".join(text.split())))
    return text.strip(" ,"), offen, len(loras) - len(offen)


KI_ZEIGEN = 12                                # so viele LoRAs je Liste stehen in der Anleitung der KI
KI_TAGS = 6                                    # so viele Trainings-Tags je LoRA
# Texte aus fremden Dateien (Tags, Auslösewörter, Namen) kommen in die Anleitung der KI: nur kurze, schlichte
# Wörter – ein präparierter Dateikopf soll ihr keine Sätze unterschieben können.
_SCHLICHT = re.compile(r"^[\w][\w \-'.()]{0,39}$")


_NAME_SCHLICHT = re.compile(r"^[\w][\w\-'.()+\[\] ]{0,79}$")


def _schlicht(text: str, woerter: int = 4) -> str:
    t = " ".join(str(text or "").split())
    return t if _SCHLICHT.match(t) and len(t.split()) <= woerter else ""


def _name_schlicht(name: str) -> str:
    """Dateinamen für die Anleitung der KI: schlicht, höchstens 6 Wörter – sonst nicht gezeigt."""
    t = " ".join(str(name or "").split())
    return t if _NAME_SCHLICHT.match(t) and len(t.split()) <= 6 else ""


def ki_hinweis(bauart: str = "krea2") -> str:
    """Zeilen für die KI: für sie freigegebene LoRAs der Bauart mit Auslösewörtern und Trainings-Tags (wofür sie
    sind), bereitliegende ohne Freigabe nur mit Namen (damit sie den Nutzer darauf hinweisen kann); gesperrte und
    nur für den Nutzer freigegebene nie. Ohne LoRA ein Satz, wo sie hinkommen."""
    try:
        alle = [e for e in eintraege() if e["bauart"] == bauart and not e["gesperrt"]]
    except Exception:
        return ""
    frei = [e for e in alle if e["freigegeben"] and e["ki"] and _name_schlicht(e["name"])]
    wartend = [e for e in alle if not e["freigegeben"] and e["art"] == "lora" and _name_schlicht(e["name"])
               and not (e["erkannt"] and bauart not in e["erkannt"])]
    titel = BAUARTEN[bauart]
    if not frei and not wartend and any(e["freigegeben"] for e in alle):
        return f"- LoRAs ({titel}): der Nutzer hat bisher keine für dich freigegeben.\n"
    if not frei and not wartend:
        ort = "/".join(ordner(bauart).parts[-2:])
        return (f"- LoRAs ({titel}): noch keine. Der Nutzer legt sie in KI-Modelle/KI-Bild/BildgenKI/{ort}/ und gibt "
                "sie im Controllcenter (🧩 LoRAs) frei; danach stehen sie hier und du nutzt sie mit <lora:name:0.8> "
                "im prompt.\n")
    zeilen = []
    if frei:
        teile = []
        for e in frei[:KI_ZEIGEN]:
            mehr = []
            if (a := _schlicht(e["ausloeser"], 6)):
                mehr.append(f"Auslöser: {a}")
            if (tags := [t for t in (_schlicht(t) for t in e["tags"]) if t][:KI_TAGS]):
                mehr.append("trainiert auf: " + ", ".join(tags))
            teile.append(f"<lora:{e['name']}:{e['staerke']:g}>" + (f" ({'; '.join(mehr)})" if mehr else ""))
        zeilen.append(
            f"- LoRAs ({titel}), vom Nutzer freigegeben: " + " · ".join(teile)
            + ". Schreib den Tag in den prompt, z. B. \"<lora:name:0.8> szene …\"; Auslösewörter setzt NemiCLI "
              f"selbst dazu. Höchstens 3 je Bild, deine Figuren-LoRA zählt mit; Stärke wählst du je Bild von "
              f"{STAERKE[0]:g} bis {STAERKE[1]:g} (über 1,5 wirkt sie oft schon sehr stark).")
    if wartend:
        zeilen.append(
            "- LoRAs, die bereitliegen, aber noch nicht freigegeben sind (nicht nutzbar): "
            + ", ".join(e["name"] for e in wartend[:KI_ZEIGEN])
            + ". Passt eine zum Wunsch des Nutzers, sag ihm, dass er sie im Controllcenter (🧩 LoRAs) freigeben kann.")
    return "\n".join(zeilen) + "\n"
