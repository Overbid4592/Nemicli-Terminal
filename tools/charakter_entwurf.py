"""charakter_entwurf.py – Charakter-Änderungen, die die KI vorschlägt und nur der Nutzer einträgt.

Die KI legt einen Entwurf vor (vorlegen), der Nutzer sieht alt und neu und wählt eine Taste. Geschrieben wird
ausschließlich in eintragen(), und das ruft nur die Rückfrage in main.py nach der Wahl „Einfügen“ auf – das
Werkzeug selbst schreibt nie. Eingetragen wird genau der gezeigte Entwurf: Haben sich Datei oder Kern seitdem
geändert, gilt er nicht mehr. Der Stand davor liegt im Papierkorb und als Kopie für aktion „zurueck“ bereit.
"""
from __future__ import annotations

import difflib
import json
import re
import threading
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import charakter
import persoenlichkeiten as PS

EINFUEGEN, AENDERN, PROBEBILD, VERWERFEN = "einfuegen", "aendern", "probebild", "verwerfen"
FRAGE = "Soll ich das in {name} eintragen?"
OPTIONEN = [(EINFUEGEN, "✅ Einfügen"), (AENDERN, "✏ Noch etwas ändern"),
            (PROBEBILD, "🎨 Erst ein Probebild malen"), (VERWERFEN, "❌ Verwerfen")]      # letzte = Esc
MAX_TEXT = 20_000                  # Zeichen der ganzen Persönlichkeits-Datei
MAX_KURZ = 200
MAX_NAME = 40
FELDER = ("text", "dazu", "weg", "kurz", "aussehen", "sprechweise")
NUR_AENDERN = ("stil", "outfits", "posen", "frisuren", "ausdruecke", "regeln")      # Felder von charakter_aendern

_SPERRE = threading.Lock()
_offen: dict[str, Entwurf] = {}  # Name -> zuletzt gezeigter Entwurf
_LORA = re.compile(r"<lora:[^<>]+>", re.I)
_KOMMENTAR = re.compile(r"<!--.*?-->", re.S)


@dataclass(frozen=True)
class Entwurf:
    name: str
    pfad: Path | None              # None = neue Persönlichkeit
    alt: str                       # Datei-Inhalt beim Vorlegen
    neu: str
    kern_alt: str
    kern: str                      # gleich kern_alt = unverändert
    sprech_alt: str
    sprech: str
    zurueck: bool = False          # früherer Stand: der Kern wird nicht erneut geprüft
    offen: tuple[str, ...] = ()    # mitgeschickte Felder, die nicht in den Entwurf gehören (NUR_AENDERN)


# ---------------------------------------------------------------------------
# Entwurf bauen
# ---------------------------------------------------------------------------

def _sauber(text) -> str:
    """Ohne Chat-Vorlagen-Marken und unsichtbare Zeichen – der Nutzer soll alles sehen, was er einträgt."""
    import selbstentwurf
    t = selbstentwurf._STEUER.sub("", str(text or "").replace("\r\n", "\n").replace("\r", "\n"))
    return "".join(z for z in t if z in "\n\t\u200d" or unicodedata.category(z) not in ("Cc", "Cf"))


def _zeile(text) -> str:
    return " ".join(_sauber(text).split())


def _punkt(text) -> str:
    z = _zeile(text)
    return z if not z or z.startswith(("- ", "* ", "• ", "#")) else f"- {z}"


def _liste(wert) -> list:
    if wert in (None, ""):
        return []
    return list(wert) if isinstance(wert, (list, tuple)) else str(wert).splitlines()


def _kern_wort(zeile: str) -> str:
    return " ".join(zeile.strip().lstrip("-*•").split()).lower()


def _roh_zuordnung(zeilen: list[str], name: str) -> dict[str, str]:
    """Die KI kennt die Datei mit eingesetzten Platzhaltern: Zeile, wie sie sie sieht -> Zeile in der Datei."""
    return {PS.render(z, name).strip(): z for z in zeilen if z.strip()}


def _ende(zeilen: list[str]) -> int:
    """Stelle für neue Zeilen am Ende: vor einem abschließenden Kommentar und Leerzeilen."""
    i = next((n for n, z in enumerate(zeilen) if "<!--" in z), len(zeilen))
    while i > 0 and not zeilen[i - 1].strip():
        i -= 1
    return i


def _dazu(zeilen: list[str], wert) -> None:
    """Neue Zeilen einsetzen: Liste = ans Ende, {Abschnitt: [Zeilen]} = in diesen Abschnitt (fehlt er, neu)."""
    gruppen = wert.items() if isinstance(wert, dict) else [("", wert)]
    for abschnitt, eintraege in gruppen:
        neue = [p for e in _liste(eintraege) if (p := _punkt(e))]
        if not neue:
            continue
        titel = _zeile(abschnitt).lstrip("# ")
        start = next((i for i, z in enumerate(zeilen) if titel and i and z.startswith("#")
                      and z.lstrip("# ").strip().lower() == titel.lower()), None)
        if start is None:
            i = _ende(zeilen)
            zeilen[i:i] = ([""] if titel else []) + ([f"# {titel}"] if titel else []) + neue
            continue
        ende = next((i for i in range(start + 1, len(zeilen))
                     if zeilen[i].startswith("#") or "<!--" in zeilen[i]), len(zeilen))
        while ende > start + 1 and not zeilen[ende - 1].strip():
            ende -= 1
        zeilen[ende:ende] = neue


def _weg(zeilen: list[str], wert, name: str) -> None:
    for eintrag in _liste(wert):
        gesucht = _kern_wort(_zeile(eintrag))
        if not gesucht:
            continue
        treffer = [i for i, z in enumerate(zeilen) if z.strip() and not z.startswith(("# " + name, "> "))
                   and gesucht in (_kern_wort(z), _kern_wort(PS.render(z, name)))]
        if not treffer:
            raise ValueError(f"Diese Zeile steht nicht in der Datei: „{_zeile(eintrag)[:120]}“. In `weg` gehört "
                             "die ganze Zeile, wörtlich (datei_lesen zeigt sie).")
        for i in reversed(treffer):
            del zeilen[i]


def _ganzer_text(alt: list[str], text: str, name: str) -> tuple[list[str], str | None]:
    """(neue Zeilen ohne Kopf, Kurzbeschreibung aus dem Text). Unveränderte Zeilen behalten ihre Platzhalter,
    Kommentare der Datei bleiben stehen."""
    roh = _roh_zuordnung(alt, name)
    zeilen = [roh.get(z.strip(), z.rstrip()) for z in _sauber(text).strip().split("\n")]
    kurz = None
    if zeilen and PS.render(zeilen[0], name).strip().lower() == f"# {name}".lower():
        zeilen.pop(0)
        while zeilen and not zeilen[0].strip():
            zeilen.pop(0)
        if zeilen and zeilen[0].startswith("> "):
            kurz = zeilen.pop(0)[2:].strip()
    koerper = "\n".join(zeilen).strip("\n")
    for k in _KOMMENTAR.findall("\n".join(alt)):
        if k not in koerper:
            koerper += "\n\n" + k
    return koerper.split("\n"), kurz


def _kopf_setzen(zeilen: list[str], name: str, kurz: str) -> None:
    i = next((n for n, z in enumerate(zeilen) if z.strip().startswith("> ")), None)
    if i is not None:
        zeilen[i] = f"> {kurz}"
        return
    n = next((n for n, z in enumerate(zeilen) if z.strip().startswith("# ")), -1)
    zeilen.insert(n + 1, f"> {kurz}")


def _kern_neu(alt: str, wert) -> str:
    """Neuer Kern; LoRA-Tags im bisherigen, die die KI nicht sieht, bleiben erhalten."""
    neu = charakter._kern_text(_zeile(wert))
    if not neu:
        return alt
    fehlend = [t for t in _LORA.findall(alt) if t.lower() not in neu.lower()]
    return charakter._kern_text(" ".join([*fehlend, neu]))


def bauen(a: dict) -> Entwurf:
    """Entwurf aus den Werkzeug-Feldern. Ohne Felder: der zuletzt gezeigte noch einmal. ValueError mit Grund."""
    aktiv = PS.active()
    name = _zeile(a.get("name"))[:MAX_NAME] or aktiv.name
    if str(a.get("aktion") or "").lower().startswith("zur"):
        return _merken(_frueher(aktiv))
    leer = (None, "", [], {})
    if a.get("aussehen") in leer and a.get("kern") not in leer:       # so heißt das Feld bei charakter_aendern
        a = {**a, "aussehen": a["kern"]}
    offen = tuple(f for f in NUR_AENDERN if a.get(f) not in leer)
    if offen and not any(a.get(f) not in leer for f in FELDER):
        raise ValueError(f"{', '.join(offen)} gehört nicht in den Entwurf – das trägst du mit charakter_aendern ein.")
    if not any(a.get(f) not in leer for f in FELDER):
        e = _offen.get(name.lower())
        if e is None:
            raise ValueError("Es gibt keinen offenen Entwurf. Felder: " + ", ".join(FELDER) + ".")
        if (grund := veraltet(e)):
            raise ValueError(grund)
        return e
    neu = name.lower() != aktiv.name.lower()
    if neu:
        if any(p.name.lower() == name.lower() for p in PS.list_all().values()):
            raise ValueError(f"{name} gibt es schon und ist gerade nicht aktiv. Du änderst nur dich selbst; "
                             "der Nutzer wechselt mit /charakter.")
        name = PS._eindeutiger_name(name)
        if not _zeile(a.get("kurz")):
            raise ValueError("Für eine neue Persönlichkeit braucht es `kurz` (wer sie ist, ein Satz).")
        pfad, alt, kern_alt, sprech_alt = None, "", "", ""
        kurz = _zeile(a["kurz"])[:MAX_KURZ]
        zeilen = [f"# {name}", f"> {kurz}", "", f"Du bist {name} – {kurz.rstrip('.')}."]
    else:
        if PS.ist_leer(aktiv):
            raise ValueError("Du hast noch keinen Namen. Gib `name` und `kurz` an – einen Namen, den ihr zusammen "
                             "gefunden habt.")
        if aktiv.path is None:
            raise ValueError(f"{aktiv.name} ist eingebaut und bleibt, wie sie ist. Gib mit `name` und `kurz` eine "
                             "neue Persönlichkeit an – frag den Nutzer nach dem Namen.")
        name, pfad, alt = aktiv.name, aktiv.path, aktiv.path.read_text(encoding="utf-8")
        stand = charakter.kern_stand(name)
        kern_alt, sprech_alt = stand["kern"], stand["sprechweise"]
        zeilen = alt.splitlines()
    kurz_neu = _zeile(a.get("kurz"))[:MAX_KURZ]
    if _sauber(a.get("text")).strip():
        koerper, kurz_text = _ganzer_text(zeilen, a["text"], name)
        kopf = [f"# {name}"]
        kurz_neu = kurz_neu or kurz_text or ("" if neu else aktiv.kurz)
        zeilen = kopf + ([f"> {kurz_neu}"] if kurz_neu else []) + [""] + koerper
    _weg(zeilen, a.get("weg"), name)
    _dazu(zeilen, a.get("dazu"))
    if kurz_neu:
        _kopf_setzen(zeilen, name, kurz_neu)
    kern = _kern_neu(kern_alt, a.get("aussehen"))
    if kern != kern_alt and (fehler := charakter.kern_fehler(kern)):
        raise ValueError(fehler)
    sprech = _zeile(a.get("sprechweise")) or sprech_alt
    if len(sprech) > charakter.MAX_SPRECHWEISE:
        raise ValueError(f"Die Sprechweise ist zu lang (höchstens {charakter.MAX_SPRECHWEISE} Zeichen).")
    text = "\n".join(zeilen).rstrip("\n") + "\n"
    if len(text) > MAX_TEXT:
        raise ValueError(f"Die Datei würde {len(text)} Zeichen lang – höchstens {MAX_TEXT}. Bitte kürzen.")
    e = Entwurf(name, pfad, alt, text, kern_alt, kern, sprech_alt, sprech, offen=offen)
    if not unterschiede(e):
        raise ValueError("Der Entwurf ändert nichts – das steht alles schon so da.")
    return _merken(e)


def _merken(e: Entwurf) -> Entwurf:
    _offen[e.name.lower()] = e
    return e


def verwerfen(e: Entwurf) -> None:
    if _offen.get(e.name.lower()) is e:
        del _offen[e.name.lower()]


# ---------------------------------------------------------------------------
# Zeigen
# ---------------------------------------------------------------------------

def _paare(alt: list[str], neu: list[str]) -> list[tuple[str, int, str]]:
    """(„-“/„+“, Stelle, Text) in Lesereihenfolge."""
    aus = []
    for art, a1, a2, n1, n2 in difflib.SequenceMatcher(None, alt, neu, autojunk=False).get_opcodes():
        if art != "equal":
            aus += [("-", i, alt[i]) for i in range(a1, a2)] + [("+", i, neu[i]) for i in range(n1, n2)]
    return aus


def _abschnitte(zeilen: list[str]) -> list[str]:
    aus, jetzt, kopf = [], "Wesen", False
    for z in zeilen:
        if z.startswith("#"):
            if kopf:
                jetzt = z.lstrip("# ").strip() or jetzt
            kopf = True
        aus.append("Kurz" if z.startswith("> ") and jetzt == "Wesen" else jetzt)
    return aus


def unterschiede(e: Entwurf) -> list[tuple[str, str, str]]:
    """Alles, was sich ändert: (Bereich, „+“ neu | „-“ fällt weg, Text) – vollständig, nie gekürzt."""
    aus: list[tuple[str, str, str]] = []
    if e.kern != e.kern_alt:
        teile = [[t.strip() for t in k.split(",") if t.strip()] for k in (e.kern_alt, e.kern)]
        paare = _paare(*teile) or [("-", 0, e.kern_alt), ("+", 0, e.kern)]
        aus += [("Aussehen", z, t) for z, _, t in paare]
    if e.sprech != e.sprech_alt:
        aus += [("Sprechweise", z, t) for z, t in (("-", e.sprech_alt), ("+", e.sprech)) if t]
    alt, neu = e.alt.splitlines(), e.neu.splitlines()
    wo = {"-": _abschnitte(alt), "+": _abschnitte(neu)}
    paare = [p for p in _paare(alt, neu) if p[2].strip()]
    for n, (z, i, text) in enumerate(paare):
        bereich, text = wo[z][i], text.strip()
        if text.startswith("#"):
            folgt = paare[n + 1] if n + 1 < len(paare) else None
            if z == "+" and folgt and folgt[0] == "+" and wo["+"][folgt[1]] == bereich:
                continue                                  # neuer Abschnitt: sein Name steht schon als Bereich da
            text = f"Überschrift „{text.lstrip('# ')}“"
        aus.append((bereich, z, re.sub(r"^(?:[-*•>]\s+)", "", text)))
    return aus


def titel(e: Entwurf) -> str:
    return f"{'Neuer Charakter' if e.pfad is None else 'Charakter-Entwurf'}: {e.name}"


def als_text(e: Entwurf, warnung: str = "") -> str:
    """Der Vergleich als schlichter Text (Fenster ohne eigenen Kasten)."""
    zeilen, vorher = [warnung, ""] if warnung else [], None
    for bereich, zeichen, text in unterschiede(e):
        if bereich != vorher:
            zeilen += ([""] if vorher is not None else []) + [bereich]
            vorher = bereich
        zeilen.append(f"  {zeichen} {text}")
    return "\n".join(zeilen + ["", "+ neu   - fällt weg"])


# ---------------------------------------------------------------------------
# Eintragen (nur nach dem Klick des Nutzers) und zurück
# ---------------------------------------------------------------------------

def _vorher_datei(name: str) -> Path:
    b = charakter.sicherung(name)
    return b.with_name(b.stem + "_entwurf_vorher.json")


def veraltet(e: Entwurf) -> str | None:
    """Warum dieser Entwurf nicht mehr zum Stand auf der Platte passt – None, wenn er noch gilt."""
    if e.pfad is None:
        return None if PS._eindeutiger_name(e.name) == e.name else f"Den Namen {e.name} gibt es inzwischen schon."
    try:
        stand = charakter.kern_stand(e.name)
        gleich = (e.pfad.read_text(encoding="utf-8") == e.alt
                  and (stand["kern"], stand["sprechweise"]) == (e.kern_alt, e.sprech_alt))
    except OSError:
        gleich = False
    return None if gleich else "Der Charakter hat sich seit dem Entwurf geändert – leg einen neuen Entwurf vor."


def eintragen(e: Entwurf) -> Path:
    """Den gezeigten Entwurf schreiben. ValueError, wenn er nicht mehr gilt oder der alte Stand nicht zu sichern ist."""
    import snapshot
    from atomar import text_schreiben
    with _SPERRE:
        if (grund := veraltet(e)):
            raise ValueError(grund)
        if e.pfad is None:
            pfad = PS.create(e.name, "", text=e.neu)
        else:
            pfad = e.pfad
            if e.neu != e.alt and snapshot.sichern(pfad, "charakter_entwurf") is None:
                raise ValueError("Der alte Stand ließ sich nicht sichern – nichts geändert.")
            v = _vorher_datei(e.name)
            v.parent.mkdir(parents=True, exist_ok=True)
            text_schreiben(v, json.dumps({"text": e.alt, "kern": e.kern_alt, "sprechweise": e.sprech_alt},
                                         indent=2, ensure_ascii=False))
            if e.neu != e.alt:
                text_schreiben(pfad, e.neu)
        try:
            if e.kern != e.kern_alt:                      # ein erster Kern ist gleich geschützt
                charakter.kern_setzen(e.kern, e.name, gesperrt=None if e.kern_alt else True,
                                      grund="charakter_entwurf", pruefen=not e.zurueck)
            if e.sprech != e.sprech_alt:
                charakter.sprechweise_setzen(e.sprech, e.name, "charakter_entwurf")
        except Exception:
            if e.pfad is not None and e.neu != e.alt:     # halb eingetragen gibt es nicht
                text_schreiben(pfad, e.alt)
            raise
        verwerfen(e)
        return pfad


def _frueher(p) -> Entwurf:
    """Der Stand vor dem letzten Einfügen, wieder als Entwurf – auch zurück geht es nur mit dem Klick."""
    d = charakter._json(_vorher_datei(p.name)) if p.path is not None else None
    if not d or not isinstance(d.get("text"), str) or not d["text"].strip():
        raise ValueError("Es gibt keinen früheren Stand.")
    stand = charakter.kern_stand(p.name)
    e = Entwurf(p.name, p.path, p.path.read_text(encoding="utf-8"), d["text"], stand["kern"],
                str(d.get("kern") or "") or stand["kern"], stand["sprechweise"], str(d.get("sprechweise") or ""),
                zurueck=True)
    if not unterschiede(e):
        raise ValueError("Der frühere Stand ist derselbe wie jetzt.")
    return e


KURZ = {EINFUEGEN: "✅ Eingetragen – gilt ab der nächsten Nachricht.", AENDERN: "✏ Noch nicht eingetragen.",
        PROBEBILD: "🎨 Erst ein Probebild – noch nicht eingetragen.", VERWERFEN: "Verworfen – nichts geändert."}


def _offen_hinweis(e: Entwurf) -> str:
    return (f" Nicht im Entwurf und noch nirgends gespeichert: {', '.join(e.offen)} – trag das jetzt mit "
            "charakter_aendern ein." if e.offen else "")


def geworden(e: Entwurf) -> str:
    """Rückmeldung, wenn aus der KI ohne Charakter eine Persönlichkeit geworden ist."""
    return (f"Der Nutzer hat auf „Einfügen“ geklickt. Du bist ab jetzt {e.name}, so wie es im Entwurf steht. Euer "
            "Gespräch geht einfach weiter." + _offen_hinweis(e))


def rueckmeldung(e: Entwurf, wahl: str) -> str:
    """Was die KI nach der Wahl des Nutzers erfährt."""
    if wahl == EINFUEGEN:
        return (f"Der Nutzer hat auf „Einfügen“ geklickt. {titel(e)} ist eingetragen und gilt ab der nächsten "
                "Nachricht." + (" Wechseln kann er mit /charakter." if e.pfad is None else _offen_hinweis(e)))
    if wahl == AENDERN:
        return ("Noch nicht eingetragen: Der Nutzer möchte noch etwas ändern. Frag ihn kurz, was, und leg dann "
                "einen neuen Entwurf vor.")
    if wahl == PROBEBILD:
        return ("Noch nicht eingetragen: Der Nutzer möchte erst ein Probebild. Male eins mit bild_malen, "
                "ohne `figur`; beschreib die Figur im prompt mit diesem Aussehen: "
                + (_LORA.sub("", e.kern).strip() or "(noch keins festgelegt – frag ihn)")
                + ". Ruf danach charakter_entwurf ohne Felder auf"
                + (f" (nur name: \"{e.name}\")" if e.pfad is None else "")
                + ", dann sieht er denselben Entwurf wieder.")
    return "Der Nutzer hat den Entwurf verworfen. Nichts wurde eingetragen; leg ihn nicht noch einmal vor."
