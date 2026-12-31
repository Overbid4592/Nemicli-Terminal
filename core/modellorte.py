"""
modellorte.py - Wo liegen die KI-Modelle?  (Ein Ort, alle Motoren fragen hier.)

Ein Bereich je Art, darin ein Ordner je Modell (Ordnername = Modellname). Zubehör wie VAE,
Text-Encoder oder mmproj liegt im selben Modellordner, ebenso die LoRAs für Bilder (Ordnung: bildordner.py):

    <BASIS>/KI-Modelle/KI-Chat/Chatmodell/<Modell>/<modell>.gguf
    <BASIS>/KI-Modelle/KI-Bild/BildgenKI/<Modell>/<bauart>lora/<name>.safetensors

BASIS ist der Programmordner (als exe: der Ordner der exe) oder Config `modelle_ordner`.
Die früheren Orte (ModelGGUF/, Vision/, Models/...) werden weiter gelesen (`alte`), damit
bestehende Installationen ihre Modelle behalten. Neues landet nur im neuen Ort (`ordner`).
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import paths

WURZEL_NAME = "KI-Modelle"
ANLEITUNG = "Anleitung.txt"

#: Art -> (Bereich, Unterordner mit den Modellordnern)
BEREICHE: dict[str, tuple[str, str]] = {
    "chat":      ("KI-Chat", "Chatmodell"),
    "sehen":     ("KI-Vision", "Sehmodell"),
    "bild":      ("KI-Bild", "BildgenKI"),
    "stimme":    ("KI-Stimme", "Stimmmodell"),
    "hoeren":    ("KI-Stimme", "Hoermodell"),
    "musik":     ("KI-Musik", "Musikmodell"),
    "suche":     ("KI-Gedaechtnis", "Suchmodell"),
    "sortieren": ("KI-Gedaechtnis", "Sortiermodell"),
    "portraet":  ("KI-Portraet", "Portraetmodell"),
    "helfer":    ("KI-Helfer", "Helfermodell"),
    "wache":     ("KI-Wache", "Vorpruefer"),
}

#: Früherer Ort der LoRAs von außen (je Bauart ein Ordner); heute liegen sie beim Modell (bildordner.py)
LORA = ("KI-Bild", "LoRA")

# Modellordner mit festem Namen
KREA = "Krea2"                          # unter KI-Bild/BildgenKI
PORTRAET = "LivePortrait"               # unter KI-Portraet/Portraetmodell
VORPRUEFER = "granite-4.0-h-350m"      # unter KI-Wache/Vorpruefer


def _basis() -> Path:
    """Config `modelle_ordner`, sonst der Programmordner. In der Test-Suite TESTDATEN:
    Tests sehen keine echten Modelle."""
    if paths._testlauf():
        return paths.TESTDATEN
    try:
        d = json.loads(paths.CONFIG_DATEI.read_text(encoding="utf-8"))
        eigen = str(d.get("modelle_ordner") or "").strip() if isinstance(d, dict) else ""
    except Exception:
        eigen = ""
    if eigen:
        try:
            return Path(os.path.expandvars(eigen)).expanduser().resolve()
        except Exception:
            pass
    return paths.INSTALL


BASIS = _basis()
WURZEL = BASIS / WURZEL_NAME


def ordner(art: str) -> Path:
    """Der Ordner, in dem die Modellordner dieser Art liegen (neue Dateien kommen hierher)."""
    bereich, unter = BEREICHE[art]
    return WURZEL / bereich / unter


def anzeige(art: str) -> str:
    """Kurzform für Meldungen, z. B. „KI-Modelle/KI-Vision/Sehmodell/“."""
    bereich, unter = BEREICHE[art]
    return f"{WURZEL_NAME}/{bereich}/{unter}/"


def lora_ordner() -> Path:
    """Darunter hat jede Modellfamilie ihren LoRA-Ordner (<Modell>/<bauart>lora/)."""
    return ordner("bild")


def lora_alt() -> Path:
    return WURZEL.joinpath(*LORA)


def _alte_orte(schluessel: str) -> list[Path]:
    i, d = paths.INSTALL, paths.DATEN
    return {
        "chat":      [i / "ModelGGUF"],
        "sehen":     [i / "Vision"],
        "stimme":    [i / "Vision", i / "Sinne"],
        "bild":      [d / "Models" / "Bildmodelle", i / "Models" / "Bildmodelle"],
        "krea":      [d / "Models" / "Krea2", i / "Models" / "Krea2"],
        "musik":     [b / "Models" / n for b in (d, i) for n in ("Musik", "Music")],
        "suche":     [i / "Models" / "embeddings"],
        "sortieren": [i / "Models" / "reranker"],
        "portraet":  [d / "Models" / "LivePortrait", i / "Models" / "LivePortrait"],
        "helfer":    [i / "Models" / "helfer"],
        "hoeren":    [],
        "wache":     [],
    }[schluessel]


def alte(schluessel: str) -> list[Path]:
    """Frühere Orte (ohne Doppelte), nur zum Lesen. `schluessel`: eine Art aus BEREICHE oder „krea“.
    In der Test-Suite leer."""
    if paths._testlauf():
        return []
    return list(dict.fromkeys(_alte_orte(schluessel)))


def orte(art: str) -> list[Path]:
    """Neuer Ort zuerst, danach die früheren."""
    return list(dict.fromkeys([ordner(art), *alte(art)]))


# ===========================================================================
#  Anleitungen je Bereich
# ===========================================================================

_ANLEITUNGEN: dict[str, str] = {
    "chat": """=== Chatmodelle (eigener GGUF-Motor) ===

Ein Ordner je Modell, Ordnername = Modellname. Darin:
  - die .gguf des Modells (bei manchen Modellen mehrere Teile)
  - optional mmproj-*.gguf: dann sieht das Modell Bilder
  - optional ein Hilfskopf (MTP) mit "assistant" im Namen

Beispiel:
  Chatmodell/gemma-4-E4B/gemma-4-E4B-it-Q4_K_M.gguf

Familie: ein Ordner ohne eigene .gguf, darin je Mitglied ein Unterordner.
  Chatmodell/LFM3Familie/Text/...   erscheint als "LFM3Familie-Text"

Laden: /model huggingface (prueft jede Datei mit SHA-256). Waehlen: /model -> Lokal.
""",
    "sehen": """=== Sehmodelle: Augen fuer Modelle ohne Sehen ===

Sieht das aktive Modell selbst keine Bilder, beschreibt ein Sehmodell von hier das Bild als Text.

Ein Ordner je Modell, Ordnername = Modellname. Darin IMMER:
  - <modell>.gguf
  - mmproj-<modell>.gguf (der Bild-Teil)

Beispiel:
  Sehmodell/Qwen3-VL-4B/Qwen3VL-4B-Instruct-Q4_K_M.gguf
  Sehmodell/Qwen3-VL-4B/mmproj-Qwen3VL-4B-Instruct-F16.gguf

Mehrere Sehmodelle: /vision zeigt sie, /vision <ordner> waehlt eins.
""",
    "bild": """=== Bildmodelle (/bild) ===

Ein Ordner je Modell, Ordnername = Modellname. Darin alle Teile: die Modelldatei (.safetensors
oder .gguf), Text-Encoder, VAE und Tokenizer. NemiCLI erkennt die Bauart an der Datei, nicht am Namen.

Krea 2 (Turbo, oder Raw mit "raw" im Namen) liegt im Ordner "Krea2", auch mehrere Fassungen:
  BildgenKI/Krea2/krea2_turbo_nvfp4.safetensors        (oder bf16, FP8, MXFP8, INT8, GGUF)
  BildgenKI/Krea2/text_encoders/qwen3vl_4b_fp8_scaled.safetensors
  BildgenKI/Krea2/vae/qwen_image_vae.safetensors
  BildgenKI/Krea2/tokenizer/tokenizer.json
  von: huggingface.co/Comfy-Org/Krea-2, Tokenizer: huggingface.co/krea/Krea-2-Turbo (nur nach Anmeldung)
Ein Krea-2-Modell in einem eigenen Ordner wird auch gefunden; das Zubehoer nimmt es aus "Krea2".

Waehlen und pruefen: /bildmodel.

Fuer jede unterstuetzte Modellfamilie legt NemiCLI einen Ordner an (Krea2, Z-Image, FLUX.1, SDXL ...),
mit Plaetzen fuer das Zubehoer und einer LIES-MICH.txt. LoRAs liegen beim Modell, im Ordner mit "lora" am
Ende (z. B. Krea2/krea2lora/); freigeben kannst du sie im Controllcenter (LoRAs).
Welche Modelle und LoRAs passen: Controllcenter -> Was passt?
""",
    "stimme": """=== Stimmmodelle (/voice) ===

Ein Ordner je Modell, Ordnername = Modellname. Fuer Qwen3-TTS beide GGUF-Dateien:
  - der Talker (qwen3-tts)
  - der 12-Hz-Tokenizer (Klang-Decoder)

Beispiel:
  Stimmmodell/Qwen3-TTS/<talker>.gguf
  Stimmmodell/Qwen3-TTS/<tokenizer-12hz>.gguf
""",
    "hoeren": """=== Hoermodelle (/voice call) ===

Wandelt Gesprochenes auf diesem PC in Text um. Ein Ordner je Modell, Ordnername = Modellname, darin ein
Whisper-Modell im Format von transformers (safetensors, kein GGUF, kein CTranslate2):
  Hoermodell/whisper-large-v3-turbo/config.json
  Hoermodell/whisper-large-v3-turbo/model.safetensors
  Hoermodell/whisper-large-v3-turbo/tokenizer.json   (+ die uebrigen kleinen Dateien)

Laden: /einrichten modelle -> Zuhoeren. Rechnen braucht torch und transformers im venv.
Sprache: hoeren_sprache in der Konfiguration ("de", "en" ... oder "auto").
""",
    "musik": """=== Musikmodelle (/musik) ===

Ein Ordner je Modell, Ordnername = Modellname. Fuer ACE-Step 1.5 alle Teile in einen Ordner:
  Musikmodell/ACE-Step-1.5/acestep-v15-turbo-Q8_0.gguf
  Musikmodell/ACE-Step-1.5/Qwen3-Embedding-0.6B-Q8_0.gguf
  Musikmodell/ACE-Step-1.5/vae-BF16.gguf
  ...

ACE Music V1 Flash (bis 10 Minuten): die Ordner lm, dit und decoder von
huggingface.co/ACE-Music/ACE-Music-V1-Flash, nicht die Fassungen lm-mlx (nur Apple):
  Musikmodell/ACE-Music-V1-Flash/lm/model.safetensors      (dazu lm/loop/ und die kleinen Dateien)
  Musikmodell/ACE-Music-V1-Flash/dit/weights.safetensors   (dazu dit/tokenizer/)
  Musikmodell/ACE-Music-V1-Flash/decoder/weights.safetensors
Waehlen: oben im Musik-Fenster. Laden: /einrichten modelle.
""",
    "suche": """=== Suchmodelle fuers Gedaechtnis (Embedding, /embeddings) ===

Ein Ordner je Modell, Ordnername = Modellname. Darin genau eine .gguf
(optional mmproj-*.gguf fuer die Bildsuche) - oder ein safetensors-Modell mit Tokenizer.

Beispiel (EmbeddingGemma 2):
  Suchmodell/EmbeddingGemma2Q8_0/embeddinggemma-2-Q8_0.gguf
  Suchmodell/EmbeddingGemma2Q8_0/mmproj-BF16.gguf

Laden: /einrichten modelle -> Gedaechtnis. Waehlen: /embeddings.
""",
    "sortieren": """=== Sortiermodelle fuers Gedaechtnis (Reranker) ===

Sortiert die Treffer der Gedaechtnis-Suche nach. Ein Ordner je Modell,
Ordnername = Modellname, darin genau eine .gguf.

Beispiel:
  Sortiermodell/Qwen3-Reranker-0.6B/Qwen3-Reranker-0.6B-Q8_0.gguf
""",
    "portraet": """=== Portraetmodelle (Gesichter bewegen) ===

LivePortrait liegt im Ordner "LivePortrait", mit den Unterordnern wie im Original:
  Portraetmodell/LivePortrait/base_models/...
  Portraetmodell/LivePortrait/retargeting_models/...
""",
    "helfer": """=== Helfermodelle (Installations-Assistent) ===

Ein Ordner je Modell, Ordnername = Modellname, darin die .gguf.
  Helfermodell/gemma4-e2b/gemma-4-E2B-it-Q4_K_M.gguf
  Helfermodell/gemma4-e4b/gemma-4-E4B-it-Q4_K_M.gguf

Laden: /einrichten.
""",
    "wache": """=== Vorpruefer der Wache ===

Ein kleines Modell sieht Alarme vor dem Weckruf: einfache Fehlalarme schliesst es selbst, zu allen
anderen schreibt es der Cloud-KI einen Brief. Das Modell liegt im Ordner "granite-4.0-h-350m",
so wie es im Original-Repo steht (safetensors, kein GGUF):
  Vorpruefer/granite-4.0-h-350m/config.json
  Vorpruefer/granite-4.0-h-350m/model.safetensors
  Vorpruefer/granite-4.0-h-350m/tokenizer.json   (+ tokenizer_config.json, special_tokens_map.json)

Laden: /einrichten modelle -> Wache-Vorpruefer (prueft jede Datei mit SHA-256).
Die Anpassung (LoRA) lernt NemiCLI nur auf Wunsch auf diesem PC (/wache vorpruefer lernen);
sie liegt im Datenordner unter Wache/vorpruefer/. Rechnen braucht torch und transformers im venv.
""",
}

_ZWECK = {"chat": "Chatten (eigener GGUF-Motor)", "sehen": "Bilder ansehen", "bild": "Bilder malen",
          "stimme": "Sprechen", "hoeren": "Zuhoeren (Mikrofon)", "musik": "Musik", "suche": "Gedaechtnis: Suche",
          "sortieren": "Gedaechtnis: Treffer sortieren", "portraet": "Gesichter bewegen",
          "helfer": "Installations-Assistent", "wache": "Wache: Alarme vorpruefen"}

_UEBERSICHT = """=== KI-Modelle ===

Ein Bereich je Art, darin ein Ordner je Modell (Ordnername = Modellname).
Zubehoer (VAE, Text-Encoder, mmproj ...) gehoert in denselben Modellordner,
LoRAs fuer Bilder in den lora-Ordner beim Modell (Krea2/krea2lora ...).

{bereiche}

In jedem Bereich steht eine Anleitung.txt.
"""


def karte() -> list[tuple[str, str]]:
    """Alle Bereiche als (Ort unter KI-Modelle/, Zweck), dazu die LoRA-Ablage nach den Bildmodellen."""
    raus: list[tuple[str, str]] = []
    for art, teile in BEREICHE.items():
        raus.append(("/".join(teile) + "/", _ZWECK[art]))
        if art == "bild":
            raus.append(("/".join(teile) + "/<Modell>/<bauart>lora/", "LoRAs fuer Bilder"))
    return raus


# Prüfsummen (pruefsumme) aller je ausgelieferten Anleitungen. Nur eine Datei mit so einem Inhalt wird erneuert,
# eine vom Nutzer geänderte bleibt. Wer einen Text ändert, trägt die neue Summe hier nach (tests/test_modellorte.py
# nennt sie); die alten bleiben stehen.
AUSGELIEFERT: frozenset[str] = frozenset("""
d62636e7c1ab5cba 31dfc1b1896f8bfa
11bd4d2d6882c68b 7d605a9f9d0eba7c
24b9909dccf9e3de 65356783f3de1189 bf59026566a30f0f 771db6569ac55311 126e8da7681cf956 aa771d0cfcaef9f8
1f500d8b144657d5 4af646a0f22d50ce a9d936a5882c2a90 60ba5c84eb304770 b6ebce1a467ad7f7 2b39bb8fb0db93eb
c6d630999ecc51c9 83a7b5bad8414afc 8a5e4cdb27c9e0d9 7caa4ca669159fd9 0fd4ba2b1881814d 5480545e19a528f2
d916c774ebf6dbf3 855fc1ab1894ccd5 e4413567171a2962 86587d21438ca5bd 5b94c34e9de4eff7 35ed5fb7646e8b74
d6c932a2ebbd6097 ba6cbc5b9f997710 aaed98ed60d6a3fa 2006842281b6e3d1 6ca2bbfeeaf89d58 2683ddefe87e049f cb16bf5b7f77e36b
""".split())


def pruefsumme(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def anleitung_schreiben(path: Path, text: str) -> None:
    """Schreibt eine fehlende Anleitung und erneuert eine veraltete, die der Nutzer nicht geändert hat."""
    try:
        if path.exists():
            alt = path.read_text(encoding="utf-8")
            # Auch der neue Text muss bekannt sein: nie durch einen unvollständigen ersetzen (_ZUSATZ nicht ladbar)
            if alt == text or not {pruefsumme(alt), pruefsumme(text)} <= AUSGELIEFERT:
                return
        neu = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        try:
            neu.write_text(text, encoding="utf-8")
            os.replace(neu, path)
        finally:
            neu.unlink(missing_ok=True)
    except Exception:
        pass


# Ausführliche Motor-Hinweise, die an die Anleitung angehängt werden (Modul, Name)
_ZUSATZ = {"bild": ("bildmotoren", "LIES_MICH")}


def anleitung(art: str) -> str:
    text = _ANLEITUNGEN[art]
    if art in _ZUSATZ:
        try:
            import importlib
            modul, name = _ZUSATZ[art]
            text += "\n\n" + getattr(importlib.import_module(modul), name)
        except Exception:
            pass
    return text


def uebersicht() -> str:
    return _UEBERSICHT.format(bereiche="\n".join(f"  {ort:<34}{zweck}" for ort, zweck in karte()))


def anlegen() -> None:
    """Legt die Bereiche an und hält je Bereich die Anleitung aktuell (vom Nutzer geänderte bleiben)."""
    for art in BEREICHE:
        o = ordner(art)
        try:
            o.mkdir(parents=True, exist_ok=True)
        except Exception:
            continue
        anleitung_schreiben(o / ANLEITUNG, anleitung(art))
    anleitung_schreiben(WURZEL / ANLEITUNG, uebersicht())
    try:                                               # einmal je Version: Familienordner und Einsortieren
        import bildordner
        import version
        bildordner.einrichten(ordner("bild"), lora_alt(), version.VERSION)
    except Exception:
        pass
