"""ideenkasten.py – Fehler und Wünsche der Persönlichkeiten an NemiCLI: Ideenkasten/ im Daten-Ordner.

Je Eintrag eine Datei „0007_2026-01-31_fehler_Titel.md“ mit festem Aufbau: wo es klemmt, ein Beispiel, der
Vorschlag. Die KI legt ab und liest nach; den Stand (offen · erledigt · abgelehnt) setzt nur der Nutzer mit
/eigenes ideen. Alle Persönlichkeiten sehen denselben Kasten – so meldet keine doppelt. Zugangsdaten und
persönliche Angaben werden vor dem Speichern geschwärzt, denn die Einträge sind zum Weitergeben gedacht.
"""
from __future__ import annotations

import difflib
import re
from datetime import date
from pathlib import Path

import paths

ARTEN = {"fehler": "🐞", "wunsch": "💡"}
OFFEN, ERLEDIGT, ABGELEHNT = "offen", "erledigt", "abgelehnt"
STAENDE = {OFFEN: "🔴", ERLEDIGT: "🟢", ABGELEHNT: "⚪"}
MAX_OFFEN = 50                  # darüber sortiert erst der Nutzer
MAX_TEXT, MAX_TITEL = 2000, 80
AEHNLICH = 0.8                  # ab hier gilt ein offener Titel als schon gemeldet
_DATEI = re.compile(r"^(\d{4,})_(\d{4}-\d\d-\d\d)_(fehler|wunsch)_.*\.md$")
_STAND = re.compile(r"(?m)^Stand: (\w+)$")


def ordner() -> Path:
    return Path(paths.DATEN) / "Ideenkasten"


def _sauber(wert, was: str, grenze: int) -> str:
    import privatschutz
    import tagebuch
    text = str(wert or "").strip()
    if text and (grund := tagebuch._pruefen(text, grenze)):
        raise ValueError(f"{was}: {grund}")
    return privatschutz.schwaerzen(text, namen=True)[0]


def eintraege() -> list[dict]:
    """Alle Einträge, neueste zuerst: nr, datum, art, titel, stand, von, pfad."""
    raus = []
    for p in ordner().glob("*.md") if ordner().is_dir() else ():
        if not (m := _DATEI.match(p.name)):
            continue
        try:
            text = p.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        titel = re.search(r"(?m)^# (.+)$", text)
        von = re.search(r"(?m)^Von: (.+)$", text)
        stand = _STAND.search(text)
        raus.append({"nr": int(m[1]), "datum": m[2], "art": m[3], "titel": titel[1].strip() if titel else p.stem,
                     "stand": stand[1] if stand and stand[1] in STAENDE else OFFEN,
                     "von": von[1].strip() if von else "", "pfad": p})
    return sorted(raus, key=lambda e: e["nr"], reverse=True)


def offen() -> list[dict]:
    return [e for e in eintraege() if e["stand"] == OFFEN]


def _eintrag(nr) -> dict:
    try:
        n = int(str(nr).strip().lstrip("#"))
    except ValueError:
        raise ValueError("die Nummer fehlt") from None
    if (e := next((e for e in eintraege() if e["nr"] == n), None)) is None:
        raise ValueError(f"Nr. {n} gibt es nicht")
    return e


def ablegen(art: str, titel: str, wo: str, beispiel: str, vorschlag: str = "", von: str = "") -> dict:
    art = {"bug": "fehler", "idee": "wunsch"}.get(str(art or "").strip().lower(), str(art or "").strip().lower())
    if art not in ARTEN:
        raise ValueError("art muss fehler oder wunsch sein")
    titel = " ".join(_sauber(titel, "Titel", MAX_TITEL).split())
    wo, beispiel, vorschlag = (_sauber(w, n, MAX_TEXT) for w, n in
                               ((wo, "wo"), (beispiel, "beispiel"), (vorschlag, "vorschlag")))
    if not (titel and wo and beispiel):
        raise ValueError("titel, wo und beispiel gehören dazu – ohne Beispiel lässt sich nichts nachvollziehen")
    alle = eintraege()
    wartet = [e for e in alle if e["stand"] == OFFEN]
    if (doppelt := next((e for e in wartet if difflib.SequenceMatcher(
            None, e["titel"].lower(), titel.lower()).ratio() >= AEHNLICH), None)):
        raise ValueError(f"das steht schon drin: Nr. {doppelt['nr']} „{doppelt['titel']}“")
    if len(wartet) >= MAX_OFFEN:
        raise ValueError(f"{MAX_OFFEN} Einträge warten schon – erst sieht der Nutzer sie durch")
    nr = max((e["nr"] for e in alle), default=0) + 1
    name = re.sub(r"[^\w-]+", "-", titel)[:50].strip("-")
    ziel = ordner() / f"{nr:04d}_{date.today().isoformat()}_{art}_{name}.md"
    from atomar import text_schreiben
    ziel.parent.mkdir(parents=True, exist_ok=True)
    try:
        import version
        fassung = version.VERSION
    except (ImportError, AttributeError):
        fassung = "?"
    text_schreiben(ziel, f"# {titel}\n\nStand: {OFFEN}\nArt: {art}\nVon: {' '.join(von.split()) or 'Persönlichkeit'}\n"
                         f"NemiCLI: {fassung}\n\n## Wo\n{wo}\n\n## Beispiel\n{beispiel}\n"
                         + (f"\n## Vorschlag\n{vorschlag}\n" if vorschlag else ""))
    return _eintrag(nr)


def lesen(nr) -> str:
    return _eintrag(nr)["pfad"].read_text(encoding="utf-8-sig", errors="replace").strip()


def stand_setzen(nr, stand: str) -> dict:
    """Nur über den Befehl des Nutzers."""
    if stand not in STAENDE:
        raise ValueError(f"Stand muss {' · '.join(STAENDE)} sein")
    e = _eintrag(nr)
    text = e["pfad"].read_text(encoding="utf-8-sig")
    neu, n = _STAND.subn(f"Stand: {stand}", text, count=1)
    from atomar import text_schreiben
    text_schreiben(e["pfad"], neu if n else text.rstrip() + f"\n\nStand: {stand}\n")
    return {**e, "stand": stand}


def liste_text(nur_offen: bool = False) -> str:
    alle = offen() if nur_offen else eintraege()
    if not alle:
        return "Der Ideen-Kasten ist leer." if not nur_offen else "Nichts offen im Ideen-Kasten."
    return "\n".join(f"{STAENDE[e['stand']]} {e['nr']}. {ARTEN[e['art']]} {e['titel']}  ({e['datum']}"
                     + (f", {e['von']}" if e["von"] else "") + f", {e['stand']})" for e in alle[:60])


def start_zeile() -> str:
    n = len(offen())
    return f"💡 {n} Eintr{'ag' if n == 1 else 'äge'} im Ideen-Kasten  ·  /eigenes ideen" if n else ""


def nur_lesen(a: dict) -> bool:
    aktion = str(a.get("aktion") or "").strip().lower()
    return aktion in ("liste", "lesen") or (not aktion and not a.get("titel"))


def werkzeug(a: dict, von: str) -> str:
    """Aktion `ideenkasten`: aktion (ablegen · liste · lesen), art, titel, wo, beispiel, vorschlag, nr."""
    if nur_lesen(a):
        return lesen(a["nr"]) if a.get("nr") else liste_text()
    if str(a.get("aktion") or "ablegen").strip().lower() != "ablegen":
        raise ValueError("aktion ist ablegen, liste oder lesen – den Stand setzt der Nutzer")
    e = ablegen(str(a.get("art") or ""), str(a.get("titel") or ""), str(a.get("wo") or ""),
                str(a.get("beispiel") or ""), str(a.get("vorschlag") or ""), von)
    return f"{ARTEN[e['art']]} Nr. {e['nr']} liegt im Ideen-Kasten: „{e['titel']}“. Der Nutzer sieht ihn auf der Startseite."
