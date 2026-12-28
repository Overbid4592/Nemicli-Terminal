"""erlebnisse.py – gemeinsames Kurzzeit-Gedächtnis von Kugel, Terminal und Office, je Persönlichkeit.

Schwebekugel, Terminal und OfficeAI führen getrennte Gespräche, teils in getrennten Prozessen. Was die
Persönlichkeit an einer Stelle erlebt, steht als Eintrag in Profile/<Name>/erlebnisse.jsonl:

    kugel       Gespräch an der Kugel (Frage des Nutzers, ihre Antwort)
    zuschauen   Blick aufs Spiel (welches Spiel, was sie sagte) – stille Runden zählen nicht
    terminal    Runde im Terminal
    gruppe      eigener Beitrag in einer Gruppenrunde (/gruppe), mit wem und worauf er antwortete
    office      Auftrag an die OfficeAI, mit dem Namen des Dokuments

fuer_runde() hängt an die Nachricht, was sie an der jeweils anderen Stelle erlebt hat: zuerst die letzten Tage, danach
nur Neues (der Stand liegt in erlebnisse_stand.json, damit nichts doppelt im Verlauf landet). fuer_office() zeigt der
OfficeAI bei jeder Frage die letzten Einträge, denn sie behält keinen Verlauf im Modell. ins_gedaechtnis() legt
Kugel-Erlebnisse einmal je Tag zusätzlich als Notiz ins Langzeit-Gedächtnis.
"""
from __future__ import annotations

import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

DATEI, STAND = "erlebnisse.jsonl", "erlebnisse_stand.json"
AUFHEBEN_S = 14 * 86400          # älter fällt beim Aufräumen weg (im Langzeit-Gedächtnis steht es dann schon)
FENSTER_S = 3 * 86400            # so weit zurück zeigt der erste Block eines Gesprächs
HOECHSTENS = 400                 # Einträge in der Datei, darüber wird aufgeräumt
ZEIGEN = {"terminal": 12, "kugel": 6, "office": 6}   # so viele Einträge zeigt ein Block höchstens
ARTEN = ("kugel", "zuschauen", "terminal", "gruppe", "office")
FRAGE_MAX, ANTWORT_MAX = 240, 360
_SPIEL = re.compile(r"spielt gerade „([^“]{1,80})“")


def _ordner(name: str | None = None) -> Path:
    import profilordner
    return profilordner.ordner(name=name)


def _kurz(text: str, n: int) -> str:
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    return t if len(t) <= n else t[:n - 1].rstrip() + "…"


def spiel_aus(text: str) -> str:
    """Name des Spiels aus dem Auftrag eines Blicks aufs Spiel (lebendig.SPIEL_TEXT) – leer, wenn keiner drinsteht."""
    m = _SPIEL.search(text or "")
    return m.group(1) if m else ""


def eintragen(wo: str, frage: str, antwort: str, *, spiel: str = "", mit: str = "", datei: str = "",
              jetzt: float | None = None, name: str | None = None) -> bool:
    """Ein Erlebnis anhängen. Leere oder stille Antworten werden nicht eingetragen. `mit`: wer in der
    Gruppenrunde dabei war, `datei`: an welchem Dokument die OfficeAI arbeitete."""
    antwort = _kurz(antwort, ANTWORT_MAX)
    if wo not in ARTEN or antwort.strip("()[]. *_").lower() in ("", "still"):
        return False
    # abgerundet: aufgerundet läge der Eintrag kurz in der Zukunft und fiele aus „bis jetzt“ heraus
    eintrag = {"zeit": int((jetzt if jetzt is not None else time.time()) * 1000) / 1000, "wo": wo,
               "frage": "" if wo == "zuschauen" else _kurz(frage, FRAGE_MAX), "antwort": antwort}
    if spiel:
        eintrag["spiel"] = _kurz(spiel, 80)
    if mit:
        eintrag["mit"] = _kurz(mit, 120)
    if datei:
        eintrag["datei"] = _kurz(datei, 80)
    try:
        ablage = _ordner(name) / DATEI
        with open(ablage, "a", encoding="utf-8") as f:
            f.write(json.dumps(eintrag, ensure_ascii=False) + "\n")
        if ablage.stat().st_size > HOECHSTENS * 900:
            _aufraeumen(ablage, eintrag["zeit"])
    except OSError:
        return False
    return True


def _aufraeumen(datei: Path, jetzt: float) -> None:
    behalten = [e for e in lesen(datei=datei) if jetzt - e["zeit"] <= AUFHEBEN_S][-HOECHSTENS:]
    from atomar import text_schreiben
    text_schreiben(datei, "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in behalten))


def lesen(name: str | None = None, *, datei: Path | None = None) -> list[dict]:
    """Alle lesbaren Einträge, älteste zuerst."""
    try:
        zeilen = (datei or _ordner(name) / DATEI).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    raus = []
    for z in zeilen:
        try:
            e = json.loads(z)
        except ValueError:
            continue
        if isinstance(e, dict) and isinstance(e.get("zeit"), (int, float)) and e.get("wo"):
            raus.append(e)
    return sorted(raus, key=lambda e: e["zeit"])


def _stand(name: str | None = None) -> dict:
    try:
        d = json.loads((_ordner(name) / STAND).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _stand_setzen(werte: dict, name: str | None = None) -> None:
    d = _stand(name) | werte
    try:
        from atomar import text_schreiben
        text_schreiben(_ordner(name) / STAND, json.dumps(d))
    except OSError:
        pass


def _uhr(zeit: float, jetzt: float) -> str:
    t = datetime.fromtimestamp(zeit)
    return t.strftime("%H:%M") if t.date() == datetime.fromtimestamp(jetzt).date() else t.strftime("%d.%m. %H:%M")


def zeile(e: dict, jetzt: float) -> str:
    uhr = _uhr(e["zeit"], jetzt)
    if e["wo"] == "zuschauen":
        if not e.get("spiel"):
            return f"- {uhr} 👁 Mit offenem Auge zugeschaut – du sagtest: „{e['antwort']}“"
        spiel = f" („{e['spiel']}“)"
        return f"- {uhr} 🎮 Beim Spielen zugeschaut{spiel} – du sagtest: „{e['antwort']}“"
    if e["wo"] == "gruppe":
        mit = f" mit {e['mit']}" if e.get("mit") else ""
        vorher = f" – auf „{e['frage']}“" if e.get("frage") else ""
        return f"- {uhr} 👥 In der Gruppenrunde{mit}{vorher} · du: „{e['antwort']}“"
    if e["wo"] == "office":
        wo = "🗂 In Nemi Office" + (f" („{e['datei']}“)" if e.get("datei") else "")
    else:
        wo = "💬 An der Kugel" if e["wo"] == "kugel" else "📟 Im Terminal"
    return f"- {uhr} {wo} – er: „{e.get('frage', '')}“ · du: „{e['antwort']}“"


KOPF = {
    "terminal": ("# 🔮 Was du zuletzt als Kugel auf dem Desktop, in Nemi Office und in Gruppenrunden erlebt hast\n"
                 "Das warst du selbst, in einem anderen Fenster – du erinnerst dich daran wie an eigenes Erleben. "
                 "Streite es nicht ab und schau nicht neu nach, nur um es zu bestätigen:"),
    "kugel": ("# 📟 Was du zuletzt im Terminal, in Nemi Office und in Gruppenrunden erlebt hast\n"
              "Das warst du selbst, im großen NemiCLI – knüpf daran an, wenn es passt:"),
    "office": ("# 🔮 Was du zuletzt im Terminal, als Kugel und in Gruppenrunden erlebt hast\n"
               "Das warst du selbst – knüpf daran an, wenn es passt. Dein Auftrag steht in der Nachricht, nicht hier:"),
}


def _ort() -> str:
    """Wo diese Runde läuft: „kugel“ (Kugel-Gespräch), „terminal“ – oder „“ (Weckruf und andere Hintergrund-Runden)."""
    modes = sys.modules.get("modes")
    if getattr(modes, "_kugel_runde", False):
        return "kugel"
    return "" if getattr(modes, "_wache_dienst", False) else "terminal"


def fuer_runde(neues_gespraech: bool, *, jetzt: float | None = None, name: str | None = None) -> str:
    """Block für die Nachricht dieser Runde: was die Persönlichkeit an der anderen Stelle erlebt hat. Im neuen
    Gespräch die letzten Tage, sonst nur, was seit dem letzten Block dazukam."""
    ort = _ort()
    if not ort:
        return ""
    jetzt = jetzt if jetzt is not None else time.time()
    if ort == "terminal":
        try:
            ins_gedaechtnis(jetzt=jetzt, name=name)
        except Exception:
            pass
    schluessel = f"gezeigt_{ort}"
    seit = jetzt - FENSTER_S if neues_gespraech else max(jetzt - FENSTER_S, float(_stand(name).get(schluessel, 0)))
    andere = ("kugel", "zuschauen", "gruppe", "office") if ort == "terminal" else ("terminal", "gruppe", "office")
    neu = [e for e in lesen(name) if e["wo"] in andere and seit < e["zeit"] <= jetzt][-ZEIGEN[ort]:]
    if not neu:
        return ""
    _stand_setzen({schluessel: neu[-1]["zeit"]}, name)
    return "\n\n" + KOPF[ort] + "\n" + "\n".join(zeile(e, jetzt) for e in neu)


def fuer_office(*, jetzt: float | None = None, name: str | None = None) -> str:
    """Block für das System der OfficeAI: die letzten Erlebnisse an den anderen Stellen – „“, wenn es keine gibt."""
    jetzt = jetzt if jetzt is not None else time.time()
    letzte = [e for e in lesen(name) if e["wo"] != "office" and jetzt - FENSTER_S < e["zeit"] <= jetzt][-ZEIGEN["office"]:]
    return "\n\n" + KOPF["office"] + "\n" + "\n".join(zeile(e, jetzt) for e in letzte) if letzte else ""


def nach_runde(frage: str, antwort: str, *, jetzt: float | None = None, name: str | None = None) -> bool:
    """Terminal-Runde eintragen (Kugel-Runden trägt der Wache-Dienst selbst ein, mit ihrer Art)."""
    if _ort() != "terminal":
        return False
    return eintragen("terminal", frage, antwort, jetzt=jetzt, name=name)


def ins_gedaechtnis(*, jetzt: float | None = None, name: str | None = None) -> int:
    """Erlebnisse an der Kugel und im Office, die noch nicht im Langzeit-Gedächtnis stehen, als eine Notiz je Tag dorthin. Heute erst,
    wenn der Tag vorbei ist – bis dahin zeigt der Block sie. Rückgabe: angelegte Notizen."""
    jetzt = jetzt if jetzt is not None else time.time()
    heute = datetime.fromtimestamp(jetzt).date()
    bis = float(_stand(name).get("gemerkt_bis", 0))
    offen = [e for e in lesen(name) if e["wo"] in ("kugel", "zuschauen", "office") and e["zeit"] > bis
             and datetime.fromtimestamp(e["zeit"]).date() < heute]
    if not offen:
        return 0
    tage: dict = {}
    for e in offen:
        tage.setdefault(datetime.fromtimestamp(e["zeit"]).date(), []).append(e)
    try:
        import memory
    except Exception:
        return 0
    angelegt = 0
    for tag, eintraege in sorted(tage.items()):
        teile = []
        spiele = {}
        for e in eintraege:
            if e["wo"] == "zuschauen" and e.get("spiel"):      # Blicke des Auges bleiben aus dem Langzeit-Gedächtnis
                spiele.setdefault(e["spiel"], []).append(e["antwort"])
        for spiel, saetze in spiele.items():
            teile.append(f"beim Spielen von „{spiel}“ zugeschaut ({len(saetze)}×), u. a. gesagt: „{_kurz(saetze[-1], 160)}“")
        fragen = [e["frage"] for e in eintraege if e["wo"] == "kugel" and e.get("frage")]
        if fragen:
            teile.append("an der Kugel gesprochen über: " + "; ".join(f"„{_kurz(f, 80)}“" for f in fragen[-4:]))
        wann = f"Am {tag.strftime('%d.%m.%Y')}"
        notizen = [f"{wann} als Kugel auf dem Desktop: " + " · ".join(teile)] if teile else []
        auftraege = [(e.get("datei"), e["frage"]) for e in eintraege if e["wo"] == "office" and e.get("frage")]
        if auftraege:
            notizen.append(f"{wann} in Nemi Office geholfen: " + "; ".join(
                f"„{_kurz(f, 80)}“" + (f" ({d})" if d else "") for d, f in auftraege[-4:]))
        angelegt += sum(1 for n in notizen if memory.remember(n, "sonstiges"))
    _stand_setzen({"gemerkt_bis": offen[-1]["zeit"]}, name)
    return angelegt
