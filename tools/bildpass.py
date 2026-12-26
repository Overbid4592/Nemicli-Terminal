"""bildpass.py – „Was passt?“: welche Bildmodelle, Dateiformate und LoRAs die Bild-Motoren von NemiCLI rechnen.

Familien und Ordner kommen aus bildordner, Formate und LoRA-Arten aus den Motoren selbst; tests/test_bildordner.py
schlägt an, wenn ein Motor dazukommt und hier fehlt. Die Texte nennen nur, was der Code rechnet:

    ja      eigener Motor vorhanden
    unklar  wird geladen oder erkannt, das Ergebnis ist aber nicht zugesichert
    nein    kein Motor oder das Zubehör passt nicht
"""
from __future__ import annotations

import bildordner as BO

ZEICHEN = {"ja": "✅", "unklar": "⚠️", "nein": "❌"}

# Bauart -> (Titel, Aufbau, Varianten, was unklar ist)
_FAMILIEN: dict[str, tuple[str, str, str, tuple[str, ...]]] = {
    "krea2": ("Krea 2", "Single-Stream-DiT mit Qwen3-VL-4B", "Turbo · Raw",
              ("Raw wird nur am „raw“ im Dateinamen erkannt; ohne rechnet NemiCLI wie bei Turbo.",)),
    "zimage": ("Z-Image", "Single-Stream-DiT mit Qwen3-4B", "Turbo · Grundmodell",
               ("Das Grundmodell wird nur am Namen erkannt („base“ oder genau „z_image“).",)),
    "flux1": ("FLUX.1", "Doppel- und Einzel-Blöcke mit T5-XXL und CLIP-L",
              "dev · schnell · Abwandlungen mit gleichem Aufbau",
              ("Fill, Kontext und Control brauchen Zusatzeingaben, die der Motor nicht hat.",)),
    "flux2klein4b": ("FLUX.2 klein 4B", "Gemeinsame Modulation mit Qwen3-4B", "klein 4B · klein base 4B",
                     ("LoRAs für klein 9B oder dev passen nicht, die Modelle sind verschieden groß.",)),
    "flux2klein9b": ("FLUX.2 klein 9B", "Gemeinsame Modulation mit Qwen3-8B", "klein 9B · klein base 9B",
                     ("LoRAs für klein 4B oder dev passen nicht, die Modelle sind verschieden groß.",)),
    "qwenimage": ("Qwen-Image", "MMDiT mit 60 Doppel-Blöcken und Qwen2.5-VL-7B", "Qwen-Image · Qwen-Image-2512",
                  ("Edit-Fassungen können erkannt werden, das Bearbeiten selbst fehlt aber.",)),
    "chroma": ("Chroma", "FLUX.1-Blöcke ohne eigene Modulation, nur T5-XXL", "Chroma1-HD",
               ("Andere Chroma-Fassungen mit gleichem Aufbau laden, geprüft ist nur Chroma1-HD.",)),
    "sdxl": ("SDXL", "Bildnetz mit CLIP-L und CLIP-G", "SDXL · Pony · Illustrious",
             ("V-Prediction-Modelle werden als SDXL erkannt, aber falsch gerechnet.",
              "LoRAs laden bei gleichem Aufbau überall; für Pony oder Illustrious trainierte wirken auf anderen "
              "SDXL-Modellen oft schlecht.", "Inpaint-Modelle und der SDXL-Refiner werden nicht unterstützt.")),
    "sd15": ("SD 1.5", "Bildnetz mit CLIP-L", "SD 1.5 und Abwandlungen",
             ("Inpaint-Modelle werden nicht unterstützt.",)),
}
OHNE_MOTOR = (("FLUX.2 dev", "braucht einen anderen Text-Encoder als klein, den der Motor nicht kennt"),
              ("Stable Diffusion 2 und 3", "kein Motor vorhanden"))
_GANZE = ("sdxl", "sd15")
_FORMATNAMEN = {"nvfp4": "NVFP4", "mxfp8": "MXFP8", "int8_tensorwise": "INT8", "float8_e4m3fn": "FP8",
                "float8_e5m2": "FP8"}


def formate(familie: str) -> str:
    """Dateiformate, die der Motor der Familie liest."""
    if familie in _GANZE:
        return ".safetensors als ganzer Checkpoint (Bildnetz, Text-Encoder und VAE in einer Datei)"
    from bildmotoren.gewichte import BEKANNTE_FORMATE
    gepackt = sorted({_FORMATNAMEN[f] for f in BEKANNTE_FORMATE if f})
    return ".safetensors (bf16, fp16, " + ", ".join(gepackt) + ") · .gguf"


def lora_arten(familie: str) -> str:
    return "LoRA, LoHa, LoKr" + (", LoCon" if familie in _GANZE else "")


def lora_abgelehnt() -> str:
    """LoRA-Arten, die alle Motoren ablehnen."""
    import lora
    erlaubt = {n for _, n in lora._LYCORIS}
    return ", ".join([*(n for _, n in lora._NICHT_UNTERSTUETZT if n not in erlaubt), "Voll-Differenz"])


def daten() -> dict:
    """Alles für die Seite 🧬 Was passt? im Controllcenter."""
    import modellorte
    basis = modellorte.ordner("bild")
    BO.anlegen(basis)
    familien = []
    for f in BO.FAMILIEN:
        titel, aufbau, varianten, unklar = _FAMILIEN[f.id]
        familien.append({"id": f.id, "titel": titel, "aufbau": aufbau, "varianten": varianten, "unklar": list(unklar),
                         "ordner": f.ordner, "lora_ordner": f.lora, "zubehoer": list(f.zubehoer),
                         "formate": formate(f.id), "loras": lora_arten(f.id)})
    return {"hinweis": BO.HINWEIS, "basis": str(basis), "familien": familien,
            "ohne_motor": [list(x) for x in OHNE_MOTOR], "lora_abgelehnt": lora_abgelehnt(),
            "verschoben": [str(z) for z in BO.stand(basis).get("verschoben") or []][:200]}
