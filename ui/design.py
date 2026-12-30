"""design.py – das gemeinsame Aussehen aller NemiCLI-Fenster (Desktop-Fenster, Charakter, Musik, Kugel, App-Store,
Vorschau): Farben, Rundungen und Schrift an einer Stelle.

Schriftgröße je Rolle (/schriftgröße, Config `schriftgroesse` = {rolle: px}): die ganze Oberfläche, die Antworten
der KI, die eigenen Nachrichten und das Terminal-Fenster lassen sich einzeln größer oder kleiner stellen. Neue
Texte nehmen eine Änderung sofort, schon gezeichnete Fenster beim nächsten Öffnen.
"""
from __future__ import annotations

import time

# Farbschemata der Fenster. Rollen: grund … flaeche_hoch (Flächen von dunkel nach hell), rand, text/dim/blass,
# cyan = Akzent der Persönlichkeit, lila = Akzent des Nutzers, blase_a/blase_b = Verlauf der Nutzer-Blase.
# Gewählt wird mit /theme: heißt das Terminal-Theme wie eins hier, färbt es auch die Fenster, sonst gilt „klassik“.
PALETTEN: dict[str, dict[str, str]] = {
    "klassik": {
        "grund": "#0c0c10", "leiste": "#111116", "flaeche": "#1b1b22", "flaeche_hell": "#26262f",
        "flaeche_hoch": "#30303b", "rand": "#2c2c36", "text": "#ececf1", "dim": "#a3a3ae", "blass": "#8d8d97",
        "cyan": "#22d3ee", "lila": "#a855f7", "blase_a": "#4c1d95", "blase_b": "#155e75",
        "ok": "#34d399", "warn": "#fbbf24", "fehler": "#f87171",
    },
    "nachtglas": {
        "grund": "#0a0e1a", "leiste": "#0e1424", "flaeche": "#141b2e", "flaeche_hell": "#1c2540",
        "flaeche_hoch": "#263152", "rand": "#27324f", "text": "#e8ecf8", "dim": "#9aa6c4", "blass": "#848ca3",
        "cyan": "#5ee7ff", "lila": "#9d7bff", "blase_a": "#3b2a7a", "blase_b": "#134a66",
        "ok": "#4ade80", "warn": "#fcd34d", "fehler": "#fb7185",
    },
    "pastell": {
        "grund": "#14111a", "leiste": "#1a1622", "flaeche": "#221d2c", "flaeche_hell": "#2c2639",
        "flaeche_hoch": "#372f47", "rand": "#3a3247", "text": "#f3eef8", "dim": "#b9aec8", "blass": "#958ba4",
        "cyan": "#8be3c9", "lila": "#f5a6d0", "blase_a": "#6b3a63", "blase_b": "#2f5f57",
        "ok": "#9be7b0", "warn": "#f8d58c", "fehler": "#f49aa6",
    },
    "neon": {
        "grund": "#050507", "leiste": "#09090d", "flaeche": "#111117", "flaeche_hell": "#1a1a22",
        "flaeche_hoch": "#24242e", "rand": "#2e2e3a", "text": "#f5f5fa", "dim": "#a8a8b8", "blass": "#83838f",
        "cyan": "#00f0ff", "lila": "#ff2fd0", "blase_a": "#5a0f6e", "blase_b": "#00525c",
        "ok": "#39ff88", "warn": "#ffe14d", "fehler": "#ff4d6d",
    },
    "tigra": {
        "grund": "#101018", "leiste": "#15151f", "flaeche": "#191923", "flaeche_hell": "#222230",
        "flaeche_hoch": "#2c2c3c", "rand": "#302d40", "text": "#f6f2f7", "dim": "#c5bfd0", "blass": "#8d8799",
        "cyan": "#67e8f9", "lila": "#c084fc", "blase_a": "#5b2a86", "blase_b": "#13505c",
        "ok": "#67e8aa", "warn": "#ffd166", "fehler": "#ff7b8e",
    },
    # Tiefe Tinte mit warmem Glut-Verlauf: Koralle → Bernstein.
    "funke": {
        "grund": "#0e0d12", "leiste": "#121016", "flaeche": "#1a1722", "flaeche_hell": "#231f2c",
        "flaeche_hoch": "#2d2838", "rand": "#2a2633", "text": "#ece8f3", "dim": "#bab3c7", "blass": "#958ea3",
        "cyan": "#ff7a45", "lila": "#ffb547", "blase_a": "#3d2220", "blase_b": "#2c2418",
        "ok": "#3ddc97", "warn": "#fbbf24", "fehler": "#ff5d6c",
    },
    # Helles Gegenstück zu „funke“ (warmes Papier) – kein eigenes Terminal-Theme, nur Hell im Desktop-Fenster.
    "funke_hell": {
        "grund": "#fbf9f6", "leiste": "#f4f0ea", "flaeche": "#ffffff", "flaeche_hell": "#f3eee7",
        "flaeche_hoch": "#ebe4da", "rand": "#e6dfd5", "text": "#1f1a25", "dim": "#4b4453", "blass": "#6b6373",
        "cyan": "#b83c0a", "lila": "#a64b07", "blase_a": "#ffe1d3", "blase_b": "#fff0dd",
        "ok": "#127438", "warn": "#935805", "fehler": "#c81e1e",
    },
}
HELL: dict[str, str] = {"funke": "funke_hell"}          # Farbschema → sein helles Gegenstück
# Text in den Fenstern: text, dim und blass schaffen auf flaeche_hell mindestens 4,5 : 1 (WCAG AA),
# blass bleibt dabei die leiseste Stufe (Hinweise, Platzhalter, Abgeschaltetes).


def palette_name() -> str:
    """Name des Farbschemas der Fenster nach dem Terminal-Theme (Config `theme`)."""
    try:
        import config
        theme = config.load().get("theme")
    except Exception:
        theme = None
    return theme if theme in PALETTEN else "klassik"


# Ein Dict für alle: die Fenster lesen FARBE beim Aufbau. Das Schema gilt ab dem Öffnen eines Fensters.
FARBE: dict[str, str] = dict(PALETTEN[palette_name()])
_SCHEMA = [palette_name()]                             # gerade gezeigtes Schema (mit hellem Gegenstück)

# Akzente aus dem Bild der Persönlichkeit (bildfarben.py): roh gemerkt, in FARBE lesbar gemacht für das
# gezeigte Schema. Leer = die Akzente des Schemas.
AKZENT: dict[str, str] = {}
AKZENT_ROLLEN = ("cyan", "lila")
# Akzente stehen auf Flächen, auch als fette Knopfschrift: 3,5 : 1 hält sie lesbar und noch kräftig – höhere
# Werte bleichen dunkle Töne zu Pastell aus.
AKZENT_KONTRAST = 3.5


def _akzent_lesbar(roh: str) -> str:
    """Kräftig und auf der Fläche des Schemas lesbar: erst satter und heller (dunkles Schema) bzw. dunkler
    (helles), dann nur so viel zu Weiß bzw. Schwarz gemischt wie nötig. Der Farbton bleibt."""
    import colorsys
    from kontrast import kontrast, mischen
    r, g, b = (int(roh[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    hell = ist_hell()
    s = max(s, 0.6)
    v = min(v, 0.6) if hell else 1.0
    farbe = "#" + "".join(f"{round(c * 255):02x}" for c in colorsys.hsv_to_rgb(h, s, v))
    grund, ziel = FARBE["flaeche"], "#000000" if hell else "#ffffff"
    for schritt in range(101):
        kandidat = mischen(farbe, ziel, schritt / 100)
        if kontrast(kandidat, grund) >= AKZENT_KONTRAST:
            return kandidat
    return ziel


def _akzent_anwenden() -> None:
    for rolle in AKZENT_ROLLEN:
        FARBE[rolle] = PALETTEN[_SCHEMA[0]][rolle]
        if rolle in AKZENT:
            FARBE[rolle] = _akzent_lesbar(AKZENT[rolle])


def akzent_setzen(farben: dict | None) -> bool:
    """Akzente aus dem Bild übernehmen (None/leer: die des Schemas). True, wenn sich etwas geändert hat."""
    import re
    neu = {k: str(v) for k, v in (farben or {}).items()
           if k in AKZENT_ROLLEN and re.fullmatch(r"#[0-9a-fA-F]{6}", str(v))} if isinstance(farben, dict) else {}
    if neu == AKZENT:
        return False
    AKZENT.clear()
    AKZENT.update(neu)
    _akzent_anwenden()
    return True


def hell_moeglich() -> bool:
    """Hat das gewählte Farbschema ein helles Gegenstück?"""
    return palette_name() in HELL


def hell_setzen(hell: bool) -> str:
    """FARBE auf das helle Gegenstück (oder zurück); gilt für Teile, die danach entstehen. Gibt den Namen zurück."""
    name = palette_name()
    if hell:
        name = HELL.get(name, name)
    FARBE.clear()
    FARBE.update(PALETTEN[name])
    _SCHEMA[0] = name
    _akzent_anwenden()
    return name


def ist_hell() -> bool:
    from kontrast import helligkeit
    return helligkeit(FARBE["grund"]) > 0.5

# Sprechblasen im Chat der Kugel (dunkle Schemata): Grund, Rand und Name – gleiche Flächen wie im Terminal
# (ui.GRUND_NUTZER, ui.GRUND_KI).
BLASE_DU = ("#35383f", "#4a4e58", "#c9cdd6")
BLASE_KI = ("#302d3d", "#454059", "#c4b5fd")

RUND = {"klein": 8, "mittel": 12, "gross": 16}          # Ecken in px

# Rolle: (Zeichen, Titel, Vorgabe in px). „fenster“ skaliert die ganze Oberfläche (Vorgabe 14 px = 10,5 pt).
ROLLEN: dict[str, tuple[str, str, int]] = {
    "fenster": ("🪟", "Ganze Oberfläche", 14),
    "ki": ("🤖", "Antworten der KI", 15),
    "du": ("💬", "Deine Nachrichten", 15),
    "terminal": ("🖥", "Terminal-Fenster", 16),
    "control": ("🎛", "Nemi Controllcenter", 16),
}
GROESSEN = (12, 13, 14, 15, 16, 18, 20, 22, 24, 28)    # Auswahl im Menü
KLEINSTE, GROESSTE = 10, 36
_FAMILIEN = ("Segoe UI Variable Text", "Segoe UI")

_stand: dict = {}
_LESEN_ALLE_S = 2.0                                    # Config höchstens so oft neu lesen


def _einstellung() -> dict:
    if time.monotonic() - _stand.get("gelesen", -99.0) > _LESEN_ALLE_S:
        try:
            import config
            wert = config.load().get("schriftgroesse")
        except Exception:
            wert = None
        _stand["werte"] = wert if isinstance(wert, dict) else {}
        _stand["gelesen"] = time.monotonic()
    return _stand["werte"]


def px(rolle: str) -> int:
    """Schriftgröße der Rolle in px (eigene Wahl, sonst die Vorgabe)."""
    vorgabe = ROLLEN[rolle][2]
    try:
        wert = int(_einstellung().get(rolle, vorgabe))
    except (TypeError, ValueError):
        wert = vorgabe
    return max(KLEINSTE, min(GROESSTE, wert))


_FLAECHE = {"rolle": "fenster"}                       # welche Rolle die Oberfläche dieses Prozesses skaliert


def flaeche_setzen(rolle: str) -> None:
    """Ein Fenster-Prozess mit eigener Schriftgröße (z. B. das Controllcenter) skaliert nach seiner Rolle."""
    _FLAECHE["rolle"] = rolle if rolle in ROLLEN else "fenster"


def neu_lesen() -> None:
    """Die Schriftgrößen beim nächsten Zugriff gleich neu aus der Config lesen."""
    _stand["gelesen"] = -99.0


def faktor() -> float:
    """Wie viel größer die ganze Oberfläche ist als die Vorgabe."""
    return px(_FLAECHE["rolle"]) / ROLLEN["fenster"][2]


def groesse(punkt: float) -> float:
    return punkt * faktor()


def css_px(wert: int) -> int:
    """Pixelgröße für Stylesheets (font-size: …px) nach der Größe der Oberfläche."""
    return round(wert * faktor())


def familie() -> str:
    """Schriftfamilie für alle Fenster (leer = Qt-Vorgabe). Braucht eine laufende QApplication."""
    if "familie" not in _stand:
        from PySide6.QtGui import QFontDatabase
        da = set(QFontDatabase.families())
        _stand["familie"] = next((f for f in _FAMILIEN if f in da), "")
    return _stand["familie"]


def _font(fett: bool):
    from PySide6.QtGui import QFont
    name = familie()
    f = QFont(name) if name else QFont()
    if fett:
        f.setWeight(QFont.Weight.DemiBold)
    return f


def schrift(punkt: float = 10.5, fett: bool = False):
    """QFont in der gemeinsamen Familie, mit der Größe der Oberfläche mitgewachsen."""
    f = _font(fett)
    f.setPointSizeF(groesse(punkt))
    return f


def schrift_rolle(rolle: str, fett: bool = False):
    """QFont für eine Rolle (z. B. „ki“ für Antworten) in genau ihrer Pixelgröße."""
    f = _font(fett)
    f.setPixelSize(px(rolle))
    return f


def farbe(name: str, alpha: int | None = None):
    from PySide6.QtGui import QColor
    c = QColor(FARBE[name])
    if alpha is not None:
        c.setAlpha(alpha)
    return c


def verlauf_farbe(r, a: str = "cyan", b: str = "lila"):
    from PySide6.QtGui import QLinearGradient
    g = QLinearGradient(r.topLeft(), r.bottomRight())
    g.setColorAt(0.0, farbe(a))
    g.setColorAt(1.0, farbe(b))
    return g
