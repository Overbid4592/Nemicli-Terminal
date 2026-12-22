"""gefuehle.py – Bewegte Gefühle: kurze Schleifen (animiertes WebP) aus den Kugel-Bildern der Persönlichkeit.

Gerechnet wird nur auf dem Prozessor (Pillow, unter einer Sekunde), deshalb gehen sie mitten im Gespräch – anders
als portraet_bewegen, das Mimik rechnet und dafür die Grafikkarte braucht. Fertige Schleifen liegen in
Profile/<Name>/Gefuehle/ und werden wiederverwendet, bis sich das Kugel-Bild ändert.

Zu sehen sind sie dort, wo das Gespräch läuft: /gui, /buehne und Chrome-Leiste zeigen die Schleife im Chat, die
Kugel macht die Bewegung selbst, im Terminal winkt die sitzende Figur mit; läuft keine Kugel, öffnet sich dort kurz
ein kleines Fenster.
"""
from __future__ import annotations

import hashlib
import math
import re
import time
from dataclasses import dataclass
from pathlib import Path

KANTE = 320                     # Bildgröße der Schleife
FIGUR = 0.78                    # Anteil der Figur am Bild, der Rest ist Platz für die Bewegung
BILDER, MS = 32, 50             # Bilder je Schleife und Dauer eines Bildes
ABSTAND_S = 20                  # so lange liegt mindestens zwischen zwei Gefühlen
KURZ_S = 6                      # so lange bleibt im Terminal das kleine Fenster offen
ORDNER = "Gefuehle"
FASSUNG = 1                     # hochzählen, wenn sich eine Bewegung ändert


@dataclass(frozen=True)
class Gefuehl:
    satz: str                   # „Nemi …“
    motive: tuple[str, ...]     # Kugel-Motive, das erste vorhandene gilt
    stimmung: str               # sonst dieses Stimmungsbild, sonst das Grundbild
    bewegung: str
    kugel: str                  # Bewegung der Kugel (steuerung.BEWEGUNGEN)
    pose: str = ""              # Pose der sitzenden Figur im Terminal (figur.POSEN)


GEFUEHLE: dict[str, Gefuehl] = {
    "freude": Gefuehl("hüpft vor Freude", ("jubelt", "begeistert", "gluecklich"), "froh", "huepfen", "huepfen", "freude"),
    "lachen": Gefuehl("lacht", ("lacht", "kichert"), "froh", "beben", "wackeln", "freude"),
    "winken": Gefuehl("winkt", ("winkt",), "froh", "wiegen", "wackeln", "winken"),
    "herz": Gefuehl("schickt ein Herz", ("herzmithaenden", "verliebt"), "froh", "herzschlag", "huepfen", "herz"),
    "kuss": Gefuehl("schickt einen Luftkuss", ("luftkuss", "verliebt"), "froh", "herzschlag", "nicken", "herz"),
    "umarmung": Gefuehl("breitet die Arme aus", ("kleineumarmungsgeste", "geruehrt"), "froh", "naeher", "nicken", "herz"),
    "zwinkern": Gefuehl("zwinkert", ("zwinkert", "frecherblick", "grinst"), "froh", "kippen", "wackeln", "grinsen"),
    "ja": Gefuehl("nickt", ("daumenhoch", "laecheltsanft"), "froh", "nicken", "nicken", "freude"),
    "nein": Gefuehl("schüttelt den Kopf", ("daumenrunter", "skeptischerblick"), "ernst", "schuetteln", "wackeln"),
    "staunen": Gefuehl("staunt", ("staunt", "ueberrascht", "augenweitoffen"), "ueberrascht", "aufschrecken", "huepfen"),
    "neugierig": Gefuehl("legt den Kopf schief", ("neugierig",), "denkt", "kippen", "wackeln", "neugierig"),
    "traurig": Gefuehl("lässt den Kopf hängen", ("traurig", "enttaeuscht"), "traurig", "sinken", "nicken"),
    "verlegen": Gefuehl("wird rot", ("erroetet", "verlegen"), "froh", "wiegen", "wackeln", "grinsen"),
    "muede": Gefuehl("gähnt", ("gaehnt", "augenhalbgeschlossen"), "muede", "atmen", "nicken", "schlafen"),
    "applaus": Gefuehl("applaudiert", ("applaudiert", "jubelt"), "stolz", "beben", "huepfen", "freude"),
}
_ANDERE = {"froh": "freude", "glücklich": "freude", "hüpfen": "freude", "huepfen": "freude", "lacht": "lachen",
           "hallo": "winken", "liebe": "herz", "verliebt": "herz", "umarmen": "umarmung", "nicken": "ja",
           "kopfschütteln": "nein", "überrascht": "staunen", "ueberrascht": "staunen", "müde": "muede",
           "klatschen": "applaus", "stolz": "applaus", "küssen": "kuss"}

_zuletzt = 0.0


def lage(bewegung: str, t: float) -> tuple[float, float, float, float]:
    """(x, y, Drehung in Grad, Größe) zum Zeitpunkt t (0–1); bei 0 und 1 gleich, damit die Schleife nicht springt."""
    s = lambda n: math.sin(2 * math.pi * n * t)              # noqa: E731
    if bewegung == "huepfen":
        return 0.0, -0.10 * abs(s(1)), 3 * s(1), 1.0
    if bewegung == "beben":
        return 0.0, -0.02 * abs(s(3)), 2.5 * s(3), 1.0
    if bewegung == "wiegen":
        return 0.02 * s(1), 0.0, 7 * s(1), 1.0
    if bewegung == "herzschlag":
        return 0.0, 0.0, 0.0, 1 + 0.08 * max(0.0, s(2)) ** 2
    if bewegung == "naeher":
        return 0.0, 0.0, 0.0, 1 + 0.06 * (1 - math.cos(2 * math.pi * t))
    if bewegung == "kippen":
        return 0.0, 0.0, 6 * math.sin(math.pi * t) ** 2, 1.0
    if bewegung == "nicken":
        return 0.0, 0.045 * abs(s(1)), 0.0, 1.0
    if bewegung == "schuetteln":
        return 0.045 * s(2), 0.0, 2 * s(2), 1.0
    if bewegung == "aufschrecken":
        return 0.0, -0.05 * math.sin(math.pi * t) ** 8, 0.0, 1 + 0.10 * math.sin(math.pi * t) ** 8
    if bewegung == "sinken":
        return 0.0, 0.03 * (1 - math.cos(2 * math.pi * t)), -2 * (1 - math.cos(2 * math.pi * t)), 1.0
    return 0.0, 0.0, 0.0, 1 + 0.03 * math.sin(math.pi * t) ** 2          # atmen


def finden(text: str) -> str:
    k = str(text or "").strip().lower()
    k = _ANDERE.get(k, k)
    if k not in GEFUEHLE:
        raise ValueError(f"das Gefühl „{text}“ kenne ich nicht – {' · '.join(GEFUEHLE)}")
    return k


def bild_fuer(name: str, gefuehl: str) -> tuple[str, Path] | None:
    """(Schlüssel, Pfad) des Kugel-Bilds zu diesem Gefühl, im aktiven Outfit; None ohne jedes Bild."""
    from wache import steuerung
    da = steuerung.bilder(name)
    g = GEFUEHLE[gefuehl]
    for k in (*g.motive, g.stimmung, ""):
        if k in da:
            return k, Path(da[k])
    return None


def schleife(quelle: Path, bewegung: str, ziel: Path) -> Path:
    """Animiertes, durchsichtiges WebP in Endlosschleife schreiben."""
    import io
    from PIL import Image
    import bildsperre
    import bildstempel
    from atomar import bytes_schreiben
    mehr = {"xmp": bildstempel.XMP.encode("utf-8")} if bildsperre.eigenes_gesicht(quelle) else {}
    with Image.open(quelle) as roh:
        figur = roh.convert("RGBA")
    figur.thumbnail((round(KANTE * FIGUR),) * 2, Image.Resampling.LANCZOS)
    bilder = []
    for i in range(BILDER):
        x, y, grad, gross = lage(bewegung, i / BILDER)
        teil = figur if gross == 1.0 else figur.resize((round(figur.width * gross), round(figur.height * gross)),
                                                       Image.Resampling.BICUBIC)
        blatt = Image.new("RGBA", (KANTE, KANTE))
        # unten verankert: Platz für Sprünge bleibt oben, Drehungen gehen um die Füße bzw. den Bildrand
        unten = round(KANTE * 0.97)
        blatt.paste(teil, ((KANTE - teil.width) // 2, unten - teil.height))
        if grad:
            blatt = blatt.rotate(-grad, Image.Resampling.BICUBIC, center=(KANTE / 2, unten))
        if x or y:
            blatt = blatt.transform((KANTE, KANTE), Image.Transform.AFFINE, (1, 0, -x * KANTE, 0, 1, -y * KANTE),
                                    Image.Resampling.BICUBIC)
        bilder.append(blatt)
    puffer = io.BytesIO()
    bilder[0].save(puffer, "WEBP", save_all=True, append_images=bilder[1:], duration=MS, loop=0, quality=82, method=2,
                   **mehr)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    bytes_schreiben(ziel, puffer.getvalue())
    return ziel


def clip(name: str, gefuehl: str) -> Path | None:
    """Fertige Schleife aus dem Speicher oder neu gerechnet; None, wenn es kein Kugel-Bild gibt."""
    import profilordner
    if (treffer := bild_fuer(name, gefuehl)) is None:
        return None
    _k, quelle = treffer
    st = quelle.stat()
    kennung = hashlib.sha256(f"{FASSUNG}|{quelle}|{st.st_mtime_ns}|{st.st_size}".encode()).hexdigest()[:10]
    ziel = profilordner.ordner(ORDNER, name, anlegen=False) / f"{gefuehl}_{kennung}.webp"
    return ziel if ziel.is_file() else schleife(quelle, GEFUEHLE[gefuehl].bewegung, ziel)


def ist_clip(pfad) -> bool:
    """Liegt der Pfad in Profile/<Name>/Gefuehle/?"""
    import profilordner
    try:
        p = Path(pfad).resolve()
        teile = p.relative_to(profilordner.wurzel().resolve()).parts
    except (OSError, ValueError):
        return False
    return len(teile) == 3 and teile[1] == ORDNER and p.suffix.lower() == ".webp"


def _kugel(name: str, gefuehl: str) -> bool:
    """Die Kugel zeigt Bild und Bewegung – False, wenn keine läuft oder sie versteckt ist."""
    try:
        from wache import steuerung, zugang
        if not zugang.laeuft() or steuerung.lesen().get("versteckt"):
            return False
        schluessel = bild_fuer(name, gefuehl)[0]
        steuerung.steuern({"stimmung": schluessel or "neutral", "bewegung": GEFUEHLE[gefuehl].kugel}, wer=name)
        return True
    except Exception:
        return False


def zeigen(name: str, text: str) -> str:
    """Werkzeug `gefuehl`: Schleife bereitstellen, Kugel bewegen. Der Pfad im Ergebnis bringt sie in den Chat."""
    global _zuletzt
    gefuehl = finden(text)
    if (rest := ABSTAND_S - (time.monotonic() - _zuletzt)) > 0 and _zuletzt:
        raise ValueError(f"gerade erst eins gezeigt – in {math.ceil(rest)} s wieder")
    pfad = clip(name, gefuehl)
    if pfad is None:
        raise ValueError("von dir gibt es noch kein Kugel-Bild – der Nutzer malt sie mit /kugel malen")
    _zuletzt = time.monotonic()
    mit = " Die Kugel macht mit." if _kugel(name, gefuehl) else ""
    return f"🎞 {name} {GEFUEHLE[gefuehl].satz}.{mit} {pfad}"


def im_terminal(gefuehl: str, ergebnis: str) -> None:
    """Terminal: die sitzende Figur macht mit; ohne Kugel öffnet sich kurz das kleine Fenster."""
    pose = GEFUEHLE[finden(gefuehl)].pose
    if pose:
        import figur
        figur.pose(pose)
    from wache import zugang
    pfad = ergebnis[m.start():] if (m := re.search(r"[A-Za-z]:\\[^\n]+\.webp$", ergebnis)) else ""
    if pfad and ist_clip(pfad) and not zugang.laeuft():
        import vorschau_fenster
        vorschau_fenster.starten(pfad, sekunden=KURZ_S)
