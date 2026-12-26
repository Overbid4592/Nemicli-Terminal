"""
bildordner.py - Ordnung unter KI-Modelle/KI-Bild/BildgenKI: ein Ordner je Modellfamilie, alles dazu darin.

    BildgenKI/Z-Image/            Modelldatei(en)
    BildgenKI/Z-Image/text_encoders/  vae/  tokenizer/
    BildgenKI/Z-Image/zimagelora/     LoRAs für diese Familie

Einmal je Programmversion (`einrichten`) werden fehlende Familienordner angelegt und lose Teile einsortiert:
LoRAs aus dem früheren KI-Bild/LoRA/<bauart>/, Zubehör und Modelldateien, die direkt in BildgenKI liegen.
Verschoben wird nur durch Umbenennen (dieselbe Platte, sofort fertig), nie über eine vorhandene Datei. Dateien
werden nie gelöscht, nur leere Ordner mit bekanntem Namen verschwinden. Was offen ist, bleibt liegen; der nächste
Start versucht es wieder. Eigene Modellordner mit anderen Namen bleiben unberührt und werden weiter gelesen.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

LIES_MICH = "LIES-MICH.txt"
STAND = ".ordnung.json"                        # in BildgenKI: Version und was zuletzt verschoben wurde
LORA_ENDE = "lora"                             # so enden die LoRA-Ordner in den Familien
ZUBEHOER_LOSE = ("text_encoders", "vae", "tokenizer", "tokenizer_t5", "tokenizer_clip")
MODELL_ENDUNGEN = (".safetensors", ".gguf")
HINWEIS = ("Bitte achte beim Herunterladen von Modellen oder LoRAs auf Civitai und Hugging Face auf die genaue "
           "Modellarchitektur und das benötigte Basismodell. Nicht jedes Modell innerhalb derselben Familie ist "
           "automatisch kompatibel.")


@dataclass(frozen=True)
class Familie:
    id: str                                    # Bauart der LoRA-Ablage
    ordner: str
    teile: tuple[str, ...]                     # Unterordner für das Zubehör
    modell: str                                # was in den Ordner gehört
    zubehoer: tuple[str, ...]                  # was sonst noch nötig ist

    @property
    def lora(self) -> str:
        return self.id + LORA_ENDE


_KLEIN = ("text_encoders", "vae", "tokenizer")
FAMILIEN: tuple[Familie, ...] = (
    Familie("krea2", "Krea2", _KLEIN, "Krea 2 Turbo oder Raw („raw“ im Dateinamen)",
            ("text_encoders: Qwen3-VL-4B", "vae: Qwen-Image-VAE", "tokenizer: Qwen-Tokenizer")),
    Familie("zimage", "Z-Image", _KLEIN, "Z-Image Turbo oder das Grundmodell („base“ im Dateinamen)",
            ("text_encoders: Qwen3-4B", "vae: ae.safetensors (Flux-VAE)", "tokenizer: Qwen3-Tokenizer")),
    Familie("flux1", "FLUX.1", ("text_encoders", "vae", "tokenizer_t5", "tokenizer_clip"),
            "FLUX.1 dev oder schnell und Abwandlungen",
            ("text_encoders: T5-XXL und CLIP-L", "vae: ae.safetensors (Flux-VAE)",
             "tokenizer_t5: tokenizer.json", "tokenizer_clip: vocab.json und merges.txt")),
    Familie("flux2klein4b", "FLUX.2-klein-4B", _KLEIN, "FLUX.2 klein 4B (auch base) – nicht FLUX.2 dev",
            ("text_encoders: Qwen3-4B", "vae: flux2-vae.safetensors", "tokenizer: Qwen3-Tokenizer")),
    Familie("flux2klein9b", "FLUX.2-klein-9B", _KLEIN, "FLUX.2 klein 9B (auch base) – nicht FLUX.2 dev",
            ("text_encoders: Qwen3-8B", "vae: flux2-vae.safetensors", "tokenizer: Qwen3-Tokenizer")),
    Familie("qwenimage", "Qwen-Image", _KLEIN, "Qwen-Image oder Qwen-Image-2512",
            ("text_encoders: Qwen2.5-VL-7B", "vae: Qwen-Image-VAE (dieselbe wie bei Krea 2)",
             "tokenizer: Qwen2-Tokenizer")),
    Familie("chroma", "Chroma", ("text_encoders", "vae", "tokenizer_t5"), "Chroma, z. B. Chroma1-HD",
            ("text_encoders: T5-XXL", "vae: ae.safetensors (Flux-VAE)", "tokenizer_t5: tokenizer.json")),
    Familie("sdxl", "SDXL", ("tokenizer_clip",), "SDXL, Pony oder Illustrious als ganzer Checkpoint (.safetensors)",
            ("tokenizer_clip: vocab.json und merges.txt", "Text-Encoder und VAE stecken im Checkpoint")),
    Familie("sd15", "SD1.5", ("tokenizer_clip",), "SD 1.5 als ganzer Checkpoint (.safetensors)",
            ("tokenizer_clip: vocab.json und merges.txt", "Text-Encoder und VAE stecken im Checkpoint")),
)
NACH_ID = {f.id: f for f in FAMILIEN}
ORDNERNAMEN = tuple(f.ordner for f in FAMILIEN)


def ist_lora_ordner(name: str) -> bool:
    """LoRA-Ordner in einem Modellordner – seine Dateien sind nie Bildmodelle."""
    return name.lower().endswith((LORA_ENDE, LORA_ENDE + "s"))


def lies_mich(f: Familie) -> str:
    zeilen = [f"=== {f.ordner} ===", "", f"Modell:  {f.modell}", "         direkt in diesen Ordner", "",
              "Dazu:    " + "\n         ".join(f.zubehoer), "",
              f"LoRAs:   in den Ordner {f.lora}, danach im Controllcenter unter LoRAs freigeben", "",
              "Zubehör, das schon bei einer anderen Modellfamilie liegt, findet NemiCLI dort von selbst.", "", HINWEIS]
    return "\n".join(zeilen) + "\n"


def anlegen(basis: Path) -> None:
    """Fehlende Familienordner mit Unterordnern und Hinweis; Vorhandenes bleibt, wie es ist."""
    for f in FAMILIEN:
        d = basis / f.ordner
        try:
            for unter in (*f.teile, f.lora):
                (d / unter).mkdir(parents=True, exist_ok=True)
            zettel = d / LIES_MICH
            if not zettel.exists():
                zettel.write_text(lies_mich(f), encoding="utf-8")
        except OSError:
            continue


# ===========================================================================
#  Einsortieren
# ===========================================================================

class _Lauf:
    """Ein Aufräum-Durchgang: merkt, was verschoben wurde und ob etwas liegen blieb, weil es gerade offen ist."""

    def __init__(self) -> None:
        self.verschoben: list[tuple[Path, Path]] = []
        self.offen = False

    def nach(self, quelle: Path, ordner: Path) -> bool:
        ziel = ordner / quelle.name
        if ziel.exists() or not quelle.is_file():
            return False                               # nie überschreiben
        try:
            ordner.mkdir(parents=True, exist_ok=True)
            os.rename(quelle, ziel)                    # nur umbenennen: andere Platte oder offene Datei -> OSError
        except OSError:
            self.offen = self.offen or quelle.exists()
            return False
        self.verschoben.append((quelle, ziel))
        return True


def _dateien(d: Path) -> list[Path]:
    try:
        return [p for p in sorted(d.iterdir()) if p.is_file() and not p.name.startswith((".", "_"))]
    except OSError:
        return []


def _leer_weg(d: Path) -> None:
    """Einen bekannten Ordner entfernen, wenn er leer ist (rmdir schlägt sonst fehl)."""
    try:
        d.rmdir()
    except OSError:
        pass


def flux2_art(dit: Path) -> str | None:
    """„flux2klein4b“ oder „flux2klein9b“ nach der Kontextbreite des Modells; None: andere Größe (z. B. dev)."""
    from bildmotoren import flux2
    return {3 * 2560: "flux2klein4b", 3 * 4096: "flux2klein9b"}.get(flux2._kontext_breite(dit) or 0)


def familie_des_modells(pfad: Path) -> str | None:
    """Familie einer Modelldatei nach ihren Tensoren, nie nach dem Namen."""
    import bildmotoren
    import krea
    if krea.ist_krea2(pfad):
        return "krea2"
    bauart = bildmotoren.bauart_von(pfad)
    if bauart == "flux2":
        return flux2_art(pfad)
    if bauart == "sd":
        return bildmotoren.sd.art_von(pfad)
    return bauart if bauart in NACH_ID else None


def _text_encoder(pfad: Path) -> str | None:
    from bildmotoren import flux1, textenc
    if flux1.text_passt(pfad) or flux1.clip_passt(pfad):
        return "flux1"
    form = textenc.qwen3_form(pfad) or {}
    return {("qwen3", 2560): "zimage", ("qwen3", 4096): "flux2klein9b",
            ("qwen2", 3584): "qwenimage"}.get((form.get("art"), form.get("hidden")))


def _vae(pfad: Path) -> str | None:
    from bildmotoren import flux2, qwenimage, zimage
    for familie, modul in (("flux2klein4b", flux2), ("zimage", zimage), ("qwenimage", qwenimage)):
        try:
            if modul.vae_passt(pfad):
                return familie
        except Exception:
            continue
    return None


_TOKENIZER = {"clip": ("sdxl", "tokenizer_clip"), "t5": ("flux1", "tokenizer_t5"), "qwen3": ("zimage", "tokenizer"),
              "qwen2": ("qwenimage", "tokenizer")}


def _loras(alt: Path, basis: Path, lauf: _Lauf) -> None:
    for f in FAMILIEN:
        d = alt / f.id
        for p in _dateien(d):
            lauf.nach(p, basis / f.ordner / f.lora)
        _leer_weg(d)
    _leer_weg(alt / "flux2")                           # früher ein Ordner für alle FLUX.2; mit Inhalt bleibt er
    _leer_weg(alt)


def _zubehoer(basis: Path, lauf: _Lauf) -> None:
    for name in ZUBEHOER_LOSE:
        d = basis / name
        dateien = _dateien(d)
        if dateien and name.startswith("tokenizer"):
            import bildmotoren
            platz = _TOKENIZER.get(bildmotoren.tokenizer_art(d) or "")
            ziel = basis / NACH_ID[platz[0]].ordner / platz[1] if platz else None
            if ziel is not None and not any((ziel / n).exists() for n in ("tokenizer.json", "vocab.json")):
                for p in dateien:
                    lauf.nach(p, ziel)
        elif dateien:
            erkennen = _text_encoder if name == "text_encoders" else _vae
            for p in dateien:
                try:
                    familie = erkennen(p) if p.suffix.lower() in MODELL_ENDUNGEN else None
                except Exception:
                    familie = None
                if familie:
                    lauf.nach(p, basis / NACH_ID[familie].ordner / name)
        _leer_weg(d)


def _modelle(basis: Path, lauf: _Lauf) -> None:
    for p in _dateien(basis):
        if p.suffix.lower() not in MODELL_ENDUNGEN:
            continue
        from bildmotoren.gewichte import ist_folgeteil, teile_von
        if ist_folgeteil(p):
            continue
        try:
            familie = familie_des_modells(p)
        except Exception:
            familie = None
        if familie:
            for teil in teile_von(p):
                lauf.nach(teil, basis / NACH_ID[familie].ordner)


def aufraeumen(basis: Path, lora_alt: Path) -> _Lauf:
    """Lose Teile in die Familienordner einsortieren. Unbekanntes bleibt liegen."""
    lauf = _Lauf()
    for schritt in (lambda: _loras(lora_alt, basis, lauf), lambda: _zubehoer(basis, lauf),
                    lambda: _modelle(basis, lauf)):
        try:
            schritt()
        except Exception:
            lauf.offen = True
    return lauf


def stand(basis: Path) -> dict:
    try:
        d = json.loads((basis / STAND).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def einrichten(basis: Path, lora_alt: Path, version: str) -> int:
    """Einmal je Version: Ordner anlegen und aufräumen. Gibt die Zahl der verschobenen Dateien zurück."""
    alt = stand(basis)
    if alt.get("version") == version:
        return 0
    anlegen(basis)
    lauf = aufraeumen(basis, lora_alt)
    if lauf.verschoben:
        try:
            import loraablage
            loraablage.umgezogen(lauf.verschoben)
        except Exception:
            pass
    zeilen = [f"{q.name} -> {z.parent.relative_to(basis).as_posix()}/" for q, z in lauf.verschoben]
    neu = {"version": alt.get("version", "") if lauf.offen else version,
           "verschoben": zeilen or alt.get("verschoben", [])}
    try:
        tmp = basis / f"{STAND}.{os.getpid()}.tmp"
        tmp.write_text(json.dumps(neu, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, basis / STAND)
    except OSError:
        pass
    return len(lauf.verschoben)
