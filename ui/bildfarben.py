"""bildfarben.py – Akzentfarben aus dem Bild der Persönlichkeit (wie „Material You“).

Aus dem Profilbild werden die zwei kräftigsten Farbtöne gesucht: der stärkste wird `cyan` (Akzent der
Persönlichkeit), ein deutlich anderer `lila` (zweiter Akzent, Verläufe). design.akzent_setzen macht sie
lesbar für das helle oder dunkle Farbschema. Graue, fast schwarze und fast weiße Bildpunkte zählen nicht.
"""
from __future__ import annotations

KANTE = 64                           # das Bild wird vorher auf höchstens 64 × 64 Punkte verkleinert
FAECHER = 24                         # Farbkreis in 15°-Schritte
ABSTAND_MIN = 3                      # zweiter Ton mindestens 45° vom ersten entfernt
SAETTIGUNG_MIN = 0.22
HELL_MIN = 0.18                      # fast schwarz zählt nicht; fast weiß fällt über die Sättigung raus
ANTEIL_MIN = 0.04                    # so viel Gewicht braucht ein Ton, um zu zählen


def akzente(pfad: str) -> dict[str, str] | None:
    """{"cyan": "#rrggbb", "lila": "#rrggbb"} aus dem Bild; None, wenn es fehlt oder keine kräftige Farbe hat."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QImage
    bild = QImage(str(pfad or ""))
    if bild.isNull():
        return None
    bild = bild.scaled(KANTE, KANTE, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    gewicht = [0.0] * FAECHER
    summe = [[0.0, 0.0, 0.0] for _ in range(FAECHER)]         # gewichtete Sättigung, Helligkeit, Farbton
    gesamt = 0.0
    for y in range(bild.height()):
        for x in range(bild.width()):
            c = bild.pixelColor(x, y)
            h, s, v = c.hsvHueF(), c.hsvSaturationF(), c.valueF()
            if h < 0 or s < SAETTIGUNG_MIN or v < HELL_MIN:
                continue
            w = s * v
            fach = int(h * FAECHER) % FAECHER
            gewicht[fach] += w
            summe[fach][0] += w * s
            summe[fach][1] += w * v
            summe[fach][2] += w * h
            gesamt += w
    if gesamt <= 0:
        return None
    rangfolge = sorted(range(FAECHER), key=lambda i: gewicht[i], reverse=True)
    erster = rangfolge[0]
    if gewicht[erster] / gesamt < ANTEIL_MIN:
        return None
    zweiter = next((i for i in rangfolge[1:] if gewicht[i] / gesamt >= ANTEIL_MIN
                    and min((i - erster) % FAECHER, (erster - i) % FAECHER) >= ABSTAND_MIN), None)

    def ton(fach: int) -> QColor:
        w = gewicht[fach]
        return QColor.fromHsvF(summe[fach][2] / w, summe[fach][0] / w, summe[fach][1] / w)
    a = ton(erster)
    if zweiter is not None:
        b = ton(zweiter)
    else:                                                  # nur ein Ton im Bild: Nachbar im Farbkreis
        b = QColor.fromHsvF((a.hsvHueF() + 0.12) % 1.0, a.hsvSaturationF(), a.valueF())
    return {"cyan": a.name(), "lila": b.name()}
