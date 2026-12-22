"""
rasterbild.py - Fertige Bilder (z. B. einer Serie mit gleichem Seed) zu einem Raster zusammensetzen: 2×2, 3×3 …

Jedes Bild behält seine volle Auflösung im Feld (bis die Gesamtkante KANTE_MAX erreicht ist) und wird ins Feld
eingepasst, nicht beschnitten. Das Raster kommt als neues PNG in den Bilder-Ordner der aktiven Persönlichkeit;
die Einzelbilder bleiben.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

MIN_BILDER = 2
MAX_BILDER = 16
RAND = 12                                      # Abstand zwischen den Feldern und zum Rand (px)
HINTERGRUND = (12, 12, 16)
KANTE_MAX = 6144                               # längste Seite des ganzen Rasters
_FORM = re.compile(r"^\s*(\d)\s*[x×*]\s*(\d)\s*$", re.IGNORECASE)


class RasterFehler(ValueError):
    """Aus diesen Bildern lässt sich kein Raster machen."""


def spalten(anzahl: int, wunsch=None) -> int:
    """Spalten des Rasters: aus „2x2“, „3x3“, „4x2“ (Spalten × Zeilen) oder einer Zahl – sonst so quadratisch wie
    möglich (4 Bilder → 2, 5–9 → 3)."""
    if isinstance(wunsch, str) and (m := _FORM.match(wunsch)):
        return max(1, min(int(m.group(1)), anzahl))
    if isinstance(wunsch, int) and not isinstance(wunsch, bool) and wunsch > 0:
        return min(wunsch, anzahl)
    return max(1, math.ceil(math.sqrt(anzahl)))


def plaetze(wunsch) -> int | None:
    """Wie viele Felder „2x2“ & Co. haben (None: kein festes Raster)."""
    if isinstance(wunsch, str) and (m := _FORM.match(wunsch)):
        return int(m.group(1)) * int(m.group(2))
    return None


def zusammensetzen(pfade: list, wunsch=None, ziel: Path | None = None) -> str:
    """Raster aus den Bildern in `pfade` (Reihenfolge bleibt) – gibt den Pfad des neuen PNG zurück."""
    from PIL import Image, PngImagePlugin
    import bildstempel
    pfade = [Path(p) for p in pfade if p]
    if (n := plaetze(wunsch)) is not None:
        pfade = pfade[:n]
    if not MIN_BILDER <= len(pfade) <= MAX_BILDER:
        raise RasterFehler(f"Ein Raster braucht {MIN_BILDER} bis {MAX_BILDER} Bilder (hier {len(pfade)}).")
    bilder, ki = [], False
    try:
        for p in pfade:
            with Image.open(p) as im:
                ki = ki or bildstempel.ist_ki_bild(im)
                bilder.append(bildstempel.sauber(im).convert("RGB"))
    except (OSError, ValueError) as e:
        raise RasterFehler(f"Bild nicht lesbar: {e}") from None
    sp = spalten(len(bilder), wunsch)
    zeilen = math.ceil(len(bilder) / sp)
    fw, fh = max(b.width for b in bilder), max(b.height for b in bilder)
    breite, hoehe = sp * fw + (sp + 1) * RAND, zeilen * fh + (zeilen + 1) * RAND
    faktor = min(1.0, KANTE_MAX / max(breite, hoehe))
    fw, fh, rand = int(fw * faktor), int(fh * faktor), max(4, int(RAND * faktor))
    leinwand = Image.new("RGB", (sp * fw + (sp + 1) * rand, zeilen * fh + (zeilen + 1) * rand), HINTERGRUND)
    for i, b in enumerate(bilder):
        s = min(fw / b.width, fh / b.height)
        klein = b.resize((max(1, int(b.width * s)), max(1, int(b.height * s))), Image.LANCZOS)
        x0 = rand + (i % sp) * (fw + rand) + (fw - klein.width) // 2
        y0 = rand + (i // sp) * (fh + rand) + (fh - klein.height) // 2
        leinwand.paste(klein, (x0, y0))
    if ziel is None:
        import paths
        import profilordner
        ziel = profilordner.bild_ziel(Path(paths.DATEN) / "Bilder", ".png")
    meta = PngImagePlugin.PngInfo()
    meta.add_text("raster", f"{sp}x{zeilen}")
    meta.add_text("raster_bilder", "\n".join(p.name for p in pfade))
    if ki:                                     # ein lesbarer Stempel für das ganze Raster statt vieler kleiner
        bildstempel.speichern(leinwand, ziel, meta)
    else:
        leinwand.save(ziel, pnginfo=meta)
    return str(ziel)
