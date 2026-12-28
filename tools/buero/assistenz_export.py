"""assistenz_export.py – eine Aufgabe der 🤝 Assistenz als lesbarer Text: HTML zum Nachlesen (PDF), Markdown mit allen
Werkzeug-Aufrufen zur Fehlersuche, wahlweise mit verdeckten privaten Angaben. Die Dateien sind nicht verschlüsselt.
"""
from __future__ import annotations

import datetime as _dt
import html
import re
from pathlib import Path

from buero import assistenz as A
from buero import unterlagen_ki as UK

STATUS = {"fertig": "fertig", "laeuft": "läuft noch", "angehalten": "angehalten", "fehler": "nicht geklappt"}
WERT_MAX = 2_000
VERDECKT = "••••"
PRIVAT_FELDER = ("empfaenger", "aktenzeichen", "bezug", "anschrift", "telefon", "email", "kontoinhaber", "iban", "bic", "zweck")


def verdecken(text: str, belege: list[dict]) -> str:
    """Konten, E-Mail-Adressen, Beträge, lange Nummern und alle Personen- und Kontaktangaben aus den Belegen."""
    t = text.replace(str(Path.home()), "~").replace(str(Path.home()).replace("\\", "\\\\"), "~")
    werte = {w.strip() for b in belege for f in PRIVAT_FELDER for w in (str(b.get(f) or ""), *re.split(r"[,;\n]", str(b.get(f) or "")))}
    for w in sorted((w for w in werte if len(w) >= 4), key=len, reverse=True):
        t = re.sub(r"\s+".join(map(re.escape, w.split())), VERDECKT, t, flags=re.IGNORECASE)
    t = re.sub(r"(?i)\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,}(?:\s?[A-Z0-9]{1,3})?\b", VERDECKT, t)
    t = re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", VERDECKT, t)
    t = re.sub(r"\d[\d.]*,\d{2}\b|\b\d[\d.]*\s?(?:€|EUR\b|Euro\b)", VERDECKT, t)
    return re.sub(r"(?<![\d.:-])\+?\d(?:[\s/-]?\d){6,}(?![\d.:])", VERDECKT, t)


def _zeit(g: dict) -> str:
    try:
        return f"{_dt.datetime.fromisoformat(g['zeit']):%d.%m.%Y %H:%M}"
    except (KeyError, ValueError):
        return ""


def _ohne_marken(t: str) -> str:
    return re.sub(r"(?i)</?kopieren>", "", UK.ohne_aufrufreste(t))


def _wer(g: dict) -> str:
    return "Du" if g["von"] == "du" else g.get("wer") or "Assistenz"


def _dateien(g: dict) -> str:
    return ", ".join("Planer" if d == "planer" else Path(d).name for d in g.get("dateien") or [])


def als_markdown(a: dict, version: str = "") -> str:
    """Gespräch, Schritte und die technischen Einzelheiten (letzte Werkzeug-Aufrufe mit Ergebnis)."""
    z = [f"# {a['titel'] or 'Aufgabe'}", "", f"- Stand: {STATUS.get(a['status'], a['status'])}", f"- Übernommen von: {a['wer']}",
         f"- Modell: {a.get('modell') or 'unbekannt'}", f"- NemiCLI: {version or 'unbekannt'}",
         f"- Begonnen: {a['erstellt']}, zuletzt: {a['geaendert']}"]
    if a.get("fehler"):
        z.append(f"- Fehler: {a['fehler']}")
    z += ["", "## Gespräch", ""]
    for g in a["gespraech"]:
        if g["von"] == "schritte":
            z += [*(f"- ✓ {s['text']}" for s in g["schritte"]), ""]
            continue
        z += [f"**{_wer(g)}**" + (f" ({_zeit(g)})" if _zeit(g) else ""), "", g["text"], ""]
        for titel, wert in (("Mitgegeben", ", ".join(g.get("anhaenge") or [])), ("Ging nicht", g.get("hinweis")),
                            ("Ergebnisse", _dateien(g))):
            if wert:
                z += [f"{titel}: {wert}", ""]
    z += ["## Technik", ""]
    for i, v in enumerate(a["verlauf"], 1):
        aktion, text = A.als_json(v["aktion"]), str(v["text"])
        kuerzer = [t if len(t) <= WERT_MAX else f"{t[:WERT_MAX]} … ({len(t)} Zeichen)" for t in (aktion, text)]
        z += [f"### {i}. {v['aktion'].get('tool')}: {'ok' if v['ok'] else 'GING NICHT'}", "", "````text", kuerzer[0],
              "→ " + kuerzer[1].replace("````", "'''"), "````", ""]
    return "\n".join(z if a["verlauf"] else [*z, "Keine Werkzeug-Aufrufe."]).rstrip() + "\n"


def als_html(a: dict) -> str:
    """Zum Nachlesen: Gespräch, Schritte, Namen der Ergebnisse."""
    def text(t: str) -> str:
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(_ohne_marken(t)))
        return re.sub(r"(?m)^#{1,6}\s+(.+)$", r"<b>\1</b>", t).replace("\n", "<br>")
    z = [f"<h2>{html.escape(a['titel'] or 'Aufgabe')}</h2>",
         f"<p style='color:#666'>Erledigt von {html.escape(a['wer'])} · {_zeit({'zeit': a['geaendert']})}</p>"]
    for g in a["gespraech"]:
        if g["von"] == "schritte":
            z.append("<table width='100%' cellpadding='7' bgcolor='#f3f2f7'><tr><td>"
                     + "<br>".join(f"✓ {html.escape(s['text'])}" for s in g["schritte"]) + "</td></tr></table>")
            continue
        z.append(f"<p><b style='color:{'#6d28d9' if g['von'] == 'du' else '#0e7490'}'>{html.escape(_wer(g))}</b> "
                 f"<span style='color:#888'>{_zeit(g)}</span><br>{text(g['text'])}</p>")
        for titel, wert in (("📎", ", ".join(g.get("anhaenge") or [])), ("📁", _dateien(g))):
            if wert:
                z.append(f"<p style='color:#555'>{titel} {html.escape(wert)}</p>")
    return "".join(z)
