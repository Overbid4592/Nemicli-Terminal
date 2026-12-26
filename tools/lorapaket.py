"""lorapaket.py – eine eigene Krea-2-LoRA zum Hochladen packen: LoRA/Bild/<name>/Civitai/.

Die Krea 2 Community License verlangt beim Weitergeben einer abgeleiteten Datei: Name beginnt mit „Krea“, Lizenztext
liegt bei, eine Notice-Datei mit festem Satz und dem Hinweis auf die Änderung, kein Anschein eines offiziellen
Krea-Produkts. Es wird nur gepackt, nichts hochgeladen.
"""
from __future__ import annotations

import re
import shutil
import time
from pathlib import Path

ORDNER = "Civitai"
LIZENZ = "krea2_LICENSE.pdf"
NOTICE = ("Krea 2 is licensed under the Krea 2 Community License Agreement. For more information, visit "
          "https://krea.ai/krea-2-licensing.\n\nThis file is a derivative: a LoRA adapter trained on Krea 2. The Krea Model has "
          "been modified. It is not an official Krea product and is not endorsed by Krea.\n")


def _lizenz_pfad() -> Path:
    import sys
    if getattr(sys, "frozen", False):
        import paths
        return Path(paths.ASSETS) / "tools" / LIZENZ
    return Path(__file__).resolve().with_name(LIZENZ)


def titel(name: str) -> str:
    return "Krea 2 " + " ".join(w[:1].upper() + w[1:] for w in re.split(r"[_\s-]+", name) if w)


def _bericht(name: str) -> str:
    import lorazertifikat as Z
    s = Z.stand(name)
    if s["phase"] != "geprueft":
        return "Not finished yet."
    datum = lambda t: time.strftime("%Y-%m-%d", time.localtime(t))                           # noqa: E731
    return (f"Used in everyday work from {datum(s['beginn'])} to {datum(s['ende'])} on one PC: {s['bilder']} images, "
            f"{s['gut']} rated good, {s['schlecht']} rated bad, {s['fehler']} errors. Tested and approved by the author. "
            "This is a practical test, not a guarantee.")


def _bild_angaben(p: Path) -> dict:
    """{modell, prompt, seed, schritte, cfg, sampler, lora} aus den Textfeldern einer PNG; leer, was fehlt."""
    try:
        from PIL import Image
        with Image.open(p) as im:
            info = dict(getattr(im, "text", None) or im.info)
    except Exception:
        return {}
    werte = dict(re.findall(r"(\w+)=([^,]+)", str(info.get("params") or "")))
    return {"modell": str(info.get("model") or ""), "prompt": " ".join(str(info.get("prompt") or "").split()),
            "seed": werte.get("seed", ""), "schritte": werte.get("steps", ""), "cfg": werte.get("cfg", ""),
            "sampler": werte.get("sampler", ""), "lora": werte.get("lora", "")}


def bilder_text(name: str, beispiele: list[tuple[str, Path]]) -> str:
    """Mit welchem Modell die Trainingsbilder und jedes Beispielbild gemalt wurden (englisch, für die Modellseite)."""
    from collections import Counter

    import lorabild
    daten = [p for p in sorted((lorabild.ordner(name) / "daten").glob("*")) if p.is_file()]
    zahl = Counter(_bild_angaben(p).get("modell") or "unknown" for p in daten)
    zeilen = [f"Training images: {len(daten)}, all AI-generated with NemiCLI."]
    zeilen += [f"- {n} generated with `{m}`" for m, n in zahl.most_common()]
    for datei, p in beispiele:
        a = _bild_angaben(p)
        zeilen += ["", f"**{datei}**", f"- Model: `{a.get('modell') or 'unknown'}`"]
        zeilen += [f"- {titel}: {a[k]}" for titel, k in (("LoRA and strength", "lora"), ("Seed", "seed"), ("Steps", "schritte"),
                                                         ("CFG", "cfg"), ("Sampler", "sampler"), ("Prompt", "prompt")) if a.get(k)]
    return "\n".join(zeilen)


def packen(name: str) -> Path:
    """Ordner mit LoRA, Lizenz, NOTICE, Beschreibung, SHA-256 und Beispielbildern. Früheres Paket wird aktualisiert."""
    import lora as L
    import lorabild
    quelle = lorabild.finden(name)
    if quelle is None:
        raise ValueError(f"Die LoRA „{name}“ gibt es nicht.")
    lizenz = _lizenz_pfad()
    if not lizenz.is_file():
        raise RuntimeError("Der Lizenztext von Krea 2 fehlt in dieser Installation – ohne ihn wird nicht gepackt.")
    meta = L.kopf_lesen(quelle)[1]
    t = titel(name)
    d = lorabild.ordner(name) / ORDNER
    d.mkdir(parents=True, exist_ok=True)
    datei = d / f"{t.replace(' ', '_')}.safetensors"
    shutil.copy2(quelle, datei)
    sha = lorabild.sha256(datei)
    shutil.copy2(lizenz, d / "LICENSE.pdf")
    (d / "NOTICE.txt").write_text(NOTICE, encoding="utf-8")
    (d / (datei.name + ".sha256")).write_text(f"{sha}  {datei.name}\n", encoding="utf-8")
    bilder = [p for p in sorted((lorabild.ordner(name) / "proben").glob("*.png"))][:3]
    beispiele = [(f"example_{i}.png", p) for i, p in enumerate(bilder, 1)]
    for datei_neu, p in beispiele:
        shutil.copy2(p, d / datei_neu)
    (d / "README.md").write_text(
        f"# {t}\n\nLoRA for **Krea 2**.\n\n"
        f"- **Trigger:** `{lorabild.ausloeser(name)}`\n- **Strength:** 0.6 to 1.0, start with 0.8\n"
        f"- **Trained on:** {meta.get('modell') or 'Krea 2'}\n- **Steps / rank:** {meta.get('schritt') or '?'} / {meta.get('rang') or '?'}\n"
        "- **Training images:** AI-generated, showing fictional adults only\n"
        f"- **SHA-256:** `{sha}`\n\n## Images\n\n{bilder_text(name, beispiele)}\n\n## Test\n\n{_bericht(name)}\n\n"
        "## License\n\nKrea 2 Community License Agreement, see LICENSE.pdf and NOTICE.txt. This is not an official Krea "
        "product.\n", encoding="utf-8")
    return d
