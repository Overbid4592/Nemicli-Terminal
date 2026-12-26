"""lorazertifikat.py – Testwoche einer eigenen Bild-LoRA.

LoRA/Bild/<name>/zertifikat.json hält ab dem Trainingsende TAGE Tage lang fest: Bilder, die mit der LoRA gemalt wurden,
deren 👍/👎 und Fehler beim Malen. Danach entscheidet der Nutzer (bestanden oder nicht), die KI schreibt eine
Einschätzung dazu. Das Zertifikat gilt für genau diese Datei (SHA-256): ändert sie sich, ist es ungültig.
Es bescheinigt einen Praxistest auf diesem PC, mehr nicht.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

DATEI = "zertifikat.json"
TAGE = 7
MIN_BILDER = 10                                # so viele Bilder braucht ein Test, um etwas zu sagen
FEHLER_MAX = 50
ZEICHEN = {"ohne": "⚪", "test": "🟡", "bereit": "🔵", "geprueft": "🟢", "durchgefallen": "🔴", "ungueltig": "⚠"}
_LOCK = threading.Lock()


def _pfad(name: str) -> Path:
    import lorabild
    return lorabild.ordner(name) / DATEI


def _lesen(name: str) -> dict:
    try:
        d = json.loads(_pfad(name).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _schreiben(name: str, d: dict) -> None:
    from atomar import text_schreiben
    text_schreiben(_pfad(name), json.dumps(d, ensure_ascii=False, indent=1))


def beginnen(name: str, jetzt: float | None = None) -> dict:
    """Testwoche (neu) beginnen – für die Datei, wie sie jetzt ist."""
    import lorabild
    f = lorabild.finden(name)
    if f is None:
        raise ValueError(f"Die LoRA „{name}“ gibt es nicht.")
    with _LOCK:
        _schreiben(name, {"sha256": lorabild.sha256(f), "beginn": time.time() if jetzt is None else jetzt,
                          "bilder": {}, "fehler": []})
    return stand(name, jetzt)


def _im_test(loras) -> list[str]:
    """Namen eigener LoRAs im Test, deren Datei unter `loras` ist (auch als Kopie in der LoRA-Auswahl)."""
    import lorabild
    summen = {lorabild.sha256(Path(p)) for p in loras if p and Path(p).is_file()}
    if not summen:
        return []
    return [e["name"] for e in lorabild.liste()
            if (d := _lesen(e["name"])).get("sha256") in summen and "ergebnis" not in d]


def gemalt(loras, bild) -> None:
    """Ein Bild ist mit diesen LoRA-Dateien entstanden."""
    for name in _im_test(loras):
        with _LOCK:
            d = _lesen(name)
            d.setdefault("bilder", {})[str(bild)] = ""
            _schreiben(name, d)


def fehler(loras, text: str) -> None:
    for name in _im_test(loras):
        with _LOCK:
            d = _lesen(name)
            d["fehler"] = [*d.get("fehler", []), {"zeit": time.time(), "text": str(text)[:300]}][-FEHLER_MAX:]
            _schreiben(name, d)


def urteil(pfad, wertung: str) -> None:
    """👍/👎 zu einem Bild – zählt für jede LoRA, die daran beteiligt war und noch im Test ist."""
    import lorabild
    if wertung not in ("gut", "schlecht"):
        return
    for e in lorabild.liste():
        d = _lesen(e["name"])
        if str(pfad) in d.get("bilder", {}) and "ergebnis" not in d:
            with _LOCK:
                d = _lesen(e["name"])
                d["bilder"][str(pfad)] = wertung
                _schreiben(e["name"], d)


def stand(name: str, jetzt: float | None = None) -> dict:
    """{phase, zeichen, text, bilder, gut, schlecht, fehler, rest_tage, …} – phase: ohne · test · bereit ·
    geprueft · durchgefallen · ungueltig."""
    import lorabild
    jetzt = time.time() if jetzt is None else jetzt
    d = _lesen(name)
    werte = list((d.get("bilder") or {}).values())
    s = {"bilder": len(werte), "gut": werte.count("gut"), "schlecht": werte.count("schlecht"),
         "fehler": len(d.get("fehler") or []), "beginn": d.get("beginn"), "ende": d.get("ende"),
         "notiz": str(d.get("notiz") or ""), "ki": d.get("ki") or {}, "tester": str(d.get("tester") or ""),
         "sha256": str(d.get("sha256") or ""), "rest_tage": 0}
    zahlen = f"{s['bilder']} Bilder · 👍 {s['gut']} · 👎 {s['schlecht']} · {s['fehler']} Fehler"
    f = lorabild.finden(name)
    if d.get("beginn") is None:
        phase, text = "ohne", "noch nicht getestet"
    elif f is None or lorabild.sha256(f) != d.get("sha256"):
        phase, text = "ungueltig", "die Datei hat sich seit dem Test geändert"
    elif d.get("ergebnis"):
        phase = "geprueft" if d["ergebnis"] == "bestanden" else "durchgefallen"
        text = ("Testwoche bestanden" if phase == "geprueft" else "Test nicht bestanden") + f" · {zahlen}"
    else:
        rest = d["beginn"] + TAGE * 86400 - jetzt
        s["rest_tage"] = max(0, -(-int(rest) // 86400))
        fehlen = max(0, MIN_BILDER - s["bilder"])
        if rest > 0 or fehlen:
            phase = "test"
            text = "in Testwoche" + (f" · noch {s['rest_tage']} Tag{'e' if s['rest_tage'] != 1 else ''}" if rest > 0 else "") \
                + (f" · noch {fehlen} Bild{'er' if fehlen != 1 else ''} nötig" if fehlen else "") + f" · {zahlen}"
        else:
            phase, text = "bereit", f"Testwoche vorbei – jetzt entscheiden · {zahlen}"
    return {**s, "phase": phase, "zeichen": ZEICHEN[phase], "text": text}


def frage_an_ki(name: str) -> str:
    """Auftrag an die KI: das Testergebnis einordnen (nur aus diesen Zahlen)."""
    s = stand(name)
    texte = "; ".join(str(x.get("text")) for x in (_lesen(name).get("fehler") or [])[-5:]) or "keine"
    return (f"Eine selbst trainierte Bild-LoRA wurde {TAGE} Tage im Alltag getestet. Ergebnis: {s['bilder']} Bilder gemalt, "
            f"{s['gut']} mit Daumen hoch, {s['schlecht']} mit Daumen runter, {s['bilder'] - s['gut'] - s['schlecht']} ohne "
            f"Urteil, {s['fehler']} Fehler beim Malen (letzte: {texte}). Ordne das in höchstens drei kurzen deutschen Sätzen "
            "ehrlich ein: Was sagen die Zahlen, was sagen sie nicht? Du hast die Bilder nicht gesehen; behaupte nichts "
            "anderes. Antworte nur mit diesen Sätzen.")


def abschliessen(name: str, bestanden: bool, notiz: str = "", ki_name: str = "", ki_text: str = "",
                 jetzt: float | None = None) -> dict:
    """Entscheidung des Nutzers. Bestehen geht erst nach der Testwoche mit genug Bildern, durchfallen jederzeit."""
    s = stand(name, jetzt)
    if s["phase"] not in ("test", "bereit"):
        raise ValueError(f"„{name}“: {s['text']} – es läuft keine Testwoche.")
    if bestanden and s["phase"] != "bereit":
        raise ValueError(f"„{name}“: {s['text']}.")
    with _LOCK:
        d = _lesen(name)
        d.update(ergebnis="bestanden" if bestanden else "durchgefallen", ende=time.time() if jetzt is None else jetzt,
                 notiz=" ".join(str(notiz or "").split())[:500], tester="Nutzer",
                 ki={"name": str(ki_name)[:60], "text": " ".join(str(ki_text or "").split())[:800]} if ki_text else {})
        _schreiben(name, d)
    return stand(name, jetzt)
