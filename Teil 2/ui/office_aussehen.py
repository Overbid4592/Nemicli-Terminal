"""office_aussehen.py – Hell, Dunkel oder System (folgt Windows) und vier Farbschemas für Nemi Office.

Die Fenster bauen ihre Stylesheets aus design.FARBE. Ein Wechsel tauscht deshalb jede Farbe einer Rolle (grund,
flaeche, text …) in allen Stylesheets gegen die Farbe derselben Rolle im neuen Schema und schreibt das neue Schema in
FARBE – was danach entsteht oder neu gezeichnet wird, nimmt es von selbst. Damit der Tausch eindeutig bleibt, hat in
jedem Schema jede Rolle eine eigene Farbe. Gemerkt wird die Wahl in office_aussehen.json im Datenordner.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import design

MODI = ("hell", "dunkel", "system")
MODUS_TEXT = {"hell": "☀ Hell", "dunkel": "🌙 Dunkel", "system": "🖥 System"}
# Akzente je Schema: (lila, cyan) im Dunkeln und im Hellen (dort dunkler, damit Schrift darauf lesbar bleibt)
SCHEMAS = {
    "lila": {"titel": "Lila", "dunkel": None, "hell": ("#7c3aed", "#0e7490")},     # dunkel: wie das Terminal-Theme
    "rose": {"titel": "Rosé", "dunkel": ("#f472b6", "#f5b942"), "hell": ("#db2777", "#c2410c")},
    "minze": {"titel": "Minze", "dunkel": ("#2dd4bf", "#60a5fa"), "hell": ("#0f766e", "#1d4ed8")},
    "sonne": {"titel": "Sonne", "dunkel": ("#fb923c", "#facc15"), "hell": ("#ea580c", "#a16207")},
}
HELL = {
    "grund": "#f4f2fa", "leiste": "#ffffff", "flaeche": "#fefdff", "flaeche_hell": "#f1eef8",
    "flaeche_hoch": "#e7e1f6", "rand": "#e3deef", "text": "#1f1b2e", "dim": "#575169", "blass": "#6b657e",
    "cyan": "#0e7490", "lila": "#7c3aed", "blase_a": "#ede9fe", "blase_b": "#dff3fb",
    "ok": "#047857", "warn": "#b45309", "fehler": "#dc2626",
}
DATEI = "office_aussehen.json"
_HEX = re.compile(r"#[0-9a-fA-F]{6}\b")


def _pfad() -> Path:
    try:
        from paths import DATEN
    except Exception:
        return Path.home() / DATEI
    return Path(DATEN) / DATEI


def laden() -> tuple[str, str]:
    """(Modus, Schema) – unbekannte Werte: System und Lila."""
    try:
        d = json.loads(_pfad().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    modus = d.get("modus") if isinstance(d, dict) and d.get("modus") in MODI else "system"
    schema = d.get("schema") if isinstance(d, dict) and d.get("schema") in SCHEMAS else "lila"
    return modus, schema


def speichern(modus: str, schema: str) -> None:
    try:
        from atomar import text_schreiben
        text_schreiben(_pfad(), json.dumps({"modus": modus, "schema": schema}))
    except Exception:
        pass


def system_dunkel() -> bool:
    """Windows im dunklen Modus? (Ohne Angabe: dunkel, wie bisher.)"""
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QGuiApplication
        return QGuiApplication.styleHints().colorScheme() != Qt.ColorScheme.Light
    except Exception:
        return True


def ist_dunkel(modus: str) -> bool:
    return modus == "dunkel" or (modus == "system" and system_dunkel())


def palette(modus: str, schema: str) -> dict[str, str]:
    """Die Farben aller Rollen für Modus und Schema – jede Rolle mit eigener Farbe."""
    dunkel = ist_dunkel(modus)
    p = dict(design.PALETTEN[design.palette_name()] if dunkel else HELL)
    akzent = SCHEMAS.get(schema, SCHEMAS["lila"])["dunkel" if dunkel else "hell"]
    if akzent:
        p["lila"], p["cyan"] = akzent
    return _eindeutig(p)


def _eindeutig(p: dict[str, str]) -> dict[str, str]:
    """Teilen sich zwei Rollen eine Farbe, rückt die spätere um eine Stufe ab (sonst wäre der Tausch zweideutig)."""
    gesehen: set[str] = set()
    for rolle, wert in p.items():
        w = wert.lower()
        while w in gesehen:
            z = int(w[1:], 16)
            w = "#%06x" % (z + 1 if z < 0xFFFFFF else z - 1)
        gesehen.add(w)
        p[rolle] = w
    return p


def _rolle_von(farbe: str) -> str | None:
    """Rolle einer Farbe aus irgendeinem Schema (dunkel je Terminal-Theme, hell, Akzente der Farbschemas)."""
    for p in (*design.PALETTEN.values(), HELL):
        for rolle, wert in p.items():
            if wert.lower() == farbe:
                return rolle
    for schema in SCHEMAS.values():
        for teil in ("dunkel", "hell"):
            if schema[teil] and farbe in (schema[teil][0].lower(), schema[teil][1].lower()):
                return "lila" if farbe == schema[teil][0].lower() else "cyan"
    return None


def tauschen(text: str, alt: dict[str, str], neu: dict[str, str]) -> str:
    """Jede Rollenfarbe aus `alt` in `text` gegen dieselbe Rolle in `neu` tauschen (andere Farben bleiben)."""
    zuordnung = {alt[r].lower(): neu[r] for r in alt if r in neu}
    return _HEX.sub(lambda m: zuordnung.get(m.group(0).lower(), m.group(0)), text)


def anwenden(fenster, modus: str, schema: str) -> None:
    """Das neue Schema auf ein offenes Fenster samt aller Kinder (auch Menüs und Dialoge, die es kennt)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QApplication, QWidget
    alt = dict(design.FARBE)
    neu = palette(modus, schema)
    if neu == alt:
        return
    design.FARBE.update(neu)
    zuordnung = {alt[r].lower(): neu[r] for r in alt if r in neu}
    app = QApplication.instance()
    if app is not None:                                  # Grundfarben für alles ohne eigenes Stylesheet
        pal = app.palette()
        for rolle, name in ((QPalette.ColorRole.Window, "grund"), (QPalette.ColorRole.Base, "flaeche"),
                            (QPalette.ColorRole.AlternateBase, "flaeche_hell"), (QPalette.ColorRole.Text, "text"),
                            (QPalette.ColorRole.WindowText, "text"), (QPalette.ColorRole.Button, "flaeche"),
                            (QPalette.ColorRole.ButtonText, "text"), (QPalette.ColorRole.Highlight, "lila"),
                            (QPalette.ColorRole.ToolTipBase, "flaeche"), (QPalette.ColorRole.ToolTipText, "text"),
                            (QPalette.ColorRole.PlaceholderText, "blass")):
            pal.setColor(rolle, QColor(neu[name]))
        app.setPalette(pal)
    widgets = [fenster, *fenster.findChildren(QWidget)]
    widgets += [w for w in QApplication.topLevelWidgets() if w not in widgets]
    for w in widgets:
        stil = w.styleSheet()
        if stil and _HEX.search(stil):
            w.setStyleSheet(tauschen(stil, alt, neu))
        if w.testAttribute(Qt.WidgetAttribute.WA_SetPalette):     # eigens gesetzte Farben (z. B. label())
            pal = w.palette()
            for rolle in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
                c = pal.color(rolle).name().lower()
                # Qt setzt beim Neuzeichnen eines Stylesheets die allererste Palette wieder ein – darum die Rolle
                # der Farbe aus jedem bekannten Schema suchen, nicht nur aus dem vorigen
                if (ziel := zuordnung.get(c)) or ((r := _rolle_von(c)) and (ziel := neu.get(r))):
                    pal.setColor(rolle, QColor(ziel))
            w.setPalette(pal)
        auffrischen = getattr(w, "farben_neu", None)
        if callable(auffrischen):
            auffrischen()
        w.update()
