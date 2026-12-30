"""
plan.py - Gelbe Todo-Liste: bei Aufgaben mit mehreren Schritten steht vorher fest, was die KI vorhat.

Hat eine Nutzer-Runde mehr als einen Arbeitsschritt, schreibt die KI mit dem
Werkzeug `plan` vorher die Schritte auf. Ohne Liste läuft je Runde nur EIN Arbeitsschritt;
Nachsehen (Lese-Werkzeuge) und Begleiten (Gedächtnis, Kugel, Stimme) zählen nicht mit –
Plaudern soll keine Liste erzeugen.
Bilder und Videos brauchen nie eine Liste, zusammen aber höchstens MAX_MEDIEN Stück je Nachricht; ohne Liste
malt die KI nach einem geklappten Bild höchstens NEU_MALEN-mal von sich aus neu.
Ausnahme: der Coding-Assistent, der seine eigene Todo-Liste führt (coding.py).

Die Liste gilt, bis alle Punkte erledigt oder gestrichen sind – auch über mehrere Nutzer-Runden
(lange Serien, „weiter“). Ein neuer Chat verwirft sie. Sie liegt nur im Speicher.

Ziel: steht über der Liste und überdauert fertige oder ersetzte Teillisten, bis die KI es als erreicht
meldet oder streicht. So geht der große Auftrag nicht verloren, wenn Zwischenaufgaben eigene Listen bekommen.

Beleg: Punkte, die etwas prüfen oder testen, werden erst grün, wenn seit dem Anlegen der Liste eine passende
Aktion geklappt hat, die noch keinen anderen Punkt belegt – zum Prüfen reicht Nachsehen, ein Test oder Probelauf braucht eine ausführende Aktion.

Status eines Punktes:
    offen       🔴  noch nicht begonnen
    (aktuell)   🟠  der erste offene Punkt – daran wird gerade gearbeitet
    erledigt    🟢  von der KI abgehakt
    gestrichen  ⚪  weggelassen (mit Grund)
"""

from __future__ import annotations

import copy
import re
import sys

OFFEN, ERLEDIGT, GESTRICHEN = "offen", "erledigt", "gestrichen"
ZEICHEN = {OFFEN: "🔴", ERLEDIGT: "🟢", GESTRICHEN: "⚪"}
IN_ARBEIT = "🟠"
MAX_PUNKTE = 20
MAX_TEXT = 160

# Werkzeuge, die keine Liste brauchen: die Liste selbst und der Coding-Assistent.
# Ohne Liste frei: die Liste selbst und Bedienhilfe (Anleitung lesen, Menü für den Nutzer öffnen).
FREI = {"plan", "coding_start", "todo", "anleitung_lesen", "menue_oeffnen", "charakter_entwurf"}
# Begleiten im Gespräch: kein Arbeitsschritt, also auch ohne Liste frei. wache_bewerten ist ein Urteil
# in der Antwort (oft mehrere hintereinander), kein Projektschritt.
BEGLEITEN = {"merken", "netz_merken", "kugel", "erinnern", "vorlesen", "stimme_schalter", "modell_schalter", "emoji_stufe", "aufgaben", "lora", "coding_lora",
             "denkweise", "tagebuch", "zuhause", "ideenkasten", "gefuehl", "lieblingsbild", "profilbild", "vorschau_schliessen", "wache_bewerten",
             "kugel_motive"}
EINZELN = 1                   # so viele Arbeitsschritte je Nachricht laufen ohne Liste
# Bilder und Videos: nie eine Liste, aber je Nachricht zusammen höchstens MAX_MEDIEN Stück (Grafikkarte).
MEDIEN = {"bild_malen", "bild_serie", "comic_malen", "portraet_bewegen"}
MAX_MEDIEN = 10
KUGEL_MEDIEN = 5              # in der Kugel: so viele Bilder je Nachricht, nacheinander
NEU_MALEN = 1                 # so oft malt die KI je Nachricht von sich aus neu (ohne Liste): Strom und Rechenzeit

SPERR_TEXT = (
    "Nicht ausgeführt: {tools}. Regel: Pro Nachricht des Nutzers ist ein Arbeitsschritt ohne Todo-Liste frei – "
    "diesmal war das schon: {schon}. Frei bleiben Nachsehen, Begleiten (z. B. merken, kugel, wache_bewerten), "
    "Bilder und Videos und ein neuer Versuch eines Werkzeugs, das gerade fehlgeschlagen ist. Für weitere Schritte schreib zuerst auf, "
    "was du vorhast, z. B. {{\"tool\": \"plan\", \"punkte\": [\"Ordner ansehen\", \"Datei anlegen\"]}} – im selben "
    "Zug darfst du direkt danach die Aktion schicken. Hake Punkte mit {{\"tool\": \"plan\", \"erledigt\": 1}} ab.")

MEDIEN_TEXT = (
    "Nicht ausgeführt: {tools}. Regel: Je Nachricht des Nutzers höchstens {max} Bilder oder Videos zusammen "
    "(jedes Bild einer Serie und jedes Comic-Feld zählt einzeln) – diesmal schon {schon}. Weitere erst nach der "
    "nächsten Nachricht des Nutzers.")

NEU_TEXT = (
    "Nicht ausgeführt: {tools}. Regel: Je Nachricht des Nutzers malst du von dir aus höchstens {neu}× neu – "
    "das ist schon passiert. Ein Bild, das dir nicht gefällt, ist kein Fehler: Es bleibt liegen, und der Nutzer "
    "entscheidet. Zeig ihm, was du hast, und frag, ob er ein neues möchte. Mehrere Bilder auf einmal gehören in "
    "EINEN Zug (oder bild_serie); für eine lange Reihe leg vorher eine Todo-Liste mit plan an.")

# Beleg-Punkte. LAUF vor PRUEF: „Probelauf und Binaries prüfen“ braucht eine ausführende Aktion.
_LAUF = re.compile(r"(?i)probelauf|test(?:en|e|et|s|lauf)?\b|ausprobier|starten|laufen lassen|ausführ|ausfuehr|antwortet")
_PRUEF = re.compile(r"(?i)prüf|pruef|kontroll|verifi|check|vergleich|nachseh")
# Ausführende Werkzeuge: starten ein Programm oder Skript.
LAUF_WERKZEUGE = {"befehl", "code_ausfuehren", "code_pruefen", "app_ansehen", "app_pruefen", "app_aufrufen",
                  "llamacpp_holen", "selbstdiagnose", "stimme_probe"}

BELEG_TEXT = {
    "lauf": ("bleibt offen: Für einen Test oder Probelauf muss vorher wirklich etwas laufen (z. B. befehl) und "
             "klappen – Nachsehen oder Suchen reicht nicht."),
    "pruef": "bleibt offen: Zum Prüfen gehört vorher eine Aktion, die nachsieht (lesen, suchen, Befehl).",
}
BELEG_SCHLUSS = " Geht es nicht, streich den Punkt mit \"streichen\" + \"grund\"."

ZIEL_OFFEN_NOTE = ("\n\n[System] Dein Ziel ist noch nicht erreicht: 🎯 {ziel}\n"
                   "Mach dort weiter (nächste Schritte mit plan \"punkte\"). Ist es erreicht: plan \"ziel_erreicht\": "
                   "true. Passt es nicht mehr zur neuen Nachricht: plan \"ziel_streichen\": true + \"grund\".")

_liste: dict | None = None
_ziel: str = ""
_listen = 0                   # angelegte Listen in diesem Chat (Hinweis aufs Ziel ab der zweiten)
_belege = {"lesen": 0, "lauf": 0}   # geklappte Aktionen seit dem Anlegen der Liste; je Beleg-Punkt eine
_abgelehnt: list[str] = []    # über das Feld „abhaken“ abgelehnte Punkte, für die nächste Rückmeldung
_gezeigt: tuple | None = None
_ohne_liste = 0               # Arbeitsschritte dieser Nachricht ohne Liste
_erster: str = ""             # der freie Arbeitsschritt dieser Nachricht (für die Sperr-Meldung)
_fehlgeschlagen: set[str] = set()   # Werkzeuge, die in dieser Nachricht fehlschlugen: ein neuer Versuch ist frei
_medien = 0                   # Bilder/Videos dieser Nachricht
_malzuege = 0                 # Züge dieser Nachricht, in denen ein Bild/Video geklappt hat
_gemalt = False               # im laufenden Zug hat ein Bild/Video geklappt
_grund = ""                   # warum medien_begrenzen zuletzt etwas zurückhielt: "zahl" | "neu"


def runde_neu() -> bool:
    """Neue Nutzer-Runde. Eine Liste mit offenen Punkten bleibt (lange Arbeit über mehrere Runden),
    eine fertige weicht. True = eine offene Liste läuft weiter."""
    global _liste, _gezeigt
    _gezeigt = None
    _zaehler_leeren()
    if _liste is not None and aktuell() is not None:
        return True
    _liste = None
    return False


def runden_hinweis() -> str:
    """System-Notiz zu Beginn einer Nutzer-Runde (nach runde_neu): offene Liste bzw. offenes Ziel."""
    if _liste is not None and aktuell() is not None:
        return ("\n\n[System] Deine Todo-Liste aus der letzten Runde ist noch offen:\n" + text_fuer_modell() +
                "\nArbeite sie weiter ab. Passt sie nicht mehr zur neuen Nachricht: neue Liste mit plan \"punkte\" "
                "oder Punkte mit \"streichen\" + \"grund\" weglassen.")
    return ZIEL_OFFEN_NOTE.format(ziel=_ziel) if _ziel else ""


def ziel() -> str:
    return _ziel


def verwerfen() -> None:
    """Neuer Chat: keine Liste und kein Ziel mitnehmen."""
    global _liste, _gezeigt, _ziel, _listen
    _zaehler_leeren()
    _liste, _gezeigt, _ziel, _listen = None, None, "", 0
    _belege.update(lesen=0, lauf=0)
    _abgelehnt.clear()


def _zaehler_leeren() -> None:
    global _ohne_liste, _erster, _medien, _malzuege, _gemalt, _grund
    _ohne_liste, _erster, _medien, _malzuege, _gemalt, _grund = 0, "", 0, 0, False, ""
    _fehlgeschlagen.clear()


def abhaken_nach(act: dict, ok) -> bool:
    """Nach jeder Aktion. Fehlgeschlagen: ein neuer Versuch desselben Werkzeugs ist frei. Feld `abhaken`:
    Punkt(e) sofort abhaken, wenn sie geklappt hat. True, wenn sich die Liste geändert hat.
    Ein fehlgeschlagenes Bild oder Video zählt nicht zu den Grenzen je Nachricht."""
    global _medien, _gemalt
    if ok is False and act.get("tool"):
        _fehlgeschlagen.add(str(act["tool"]))
        if act["tool"] in MEDIEN:
            _medien = max(0, _medien - medien_zahl(act))
    if ok is True and act.get("tool") in MEDIEN:
        _gemalt = True
    if ok is True:
        beleg_merken(str(act.get("tool") or ""))
    if ok is not True or _liste is None or act.get("tool") == "plan" or act.get("abhaken") in (None, ""):
        return False
    nrn = _nummern(act.get("abhaken"))
    if nrn == "alle" or not nrn:
        return False
    vorher = marke()
    for p in _liste["punkte"]:
        if p["nr"] in nrn and p["status"] == OFFEN:
            if (fehlt := _beleg_fehlt(p)):
                _abgelehnt.append(fehlt)
                continue
            p["status"] = ERLEDIGT
    return marke() != vorher


def beleg_merken(tool: str) -> None:
    """Eine geklappte Aktion: Beleg für den nächsten Prüf- oder Test-Punkt."""
    if not tool or tool in FREI or tool in BEGLEITEN or tool in MEDIEN:
        return
    _belege["lauf" if tool in LAUF_WERKZEUGE else "lesen"] += 1


def beleg_art(text: str) -> str:
    """'lauf' (Test, Probelauf), 'pruef' (prüfen, kontrollieren) oder '' (kein Beleg nötig)."""
    if _LAUF.search(text or ""):
        return "lauf"
    return "pruef" if _PRUEF.search(text or "") else ""


def _beleg_fehlt(p: dict) -> str:
    """Leer, wenn der Punkt abgehakt werden darf (verbraucht dann seinen Beleg); sonst die Meldung."""
    art = beleg_art(p["text"])
    if not art:
        return ""
    if art == "lauf" and _belege["lauf"]:
        _belege["lauf"] -= 1
        return ""
    if art == "pruef" and _belege["lesen"] + _belege["lauf"]:
        _belege["lesen" if _belege["lesen"] else "lauf"] -= 1
        return ""
    return f"Punkt {p['nr']} „{p['text']}“ {BELEG_TEXT[art]}"


def aktiv() -> bool:
    return _liste is not None


def daten() -> dict | None:
    """Kopie der Liste für die Anzeige, mit dem Ziel (leer = keins)."""
    return {**copy.deepcopy(_liste), "ziel": _ziel} if _liste is not None else None


def aktuell(d: dict | None = None) -> dict | None:
    d = _liste if d is None else d
    if not d:
        return None
    return next((p for p in d["punkte"] if p["status"] == OFFEN), None)


def zeichen(p: dict, d: dict | None = None) -> str:
    a = aktuell(d)
    if a is not None and p["nr"] == a["nr"]:
        return IN_ARBEIT
    return ZEICHEN.get(p["status"], "?")


def zaehlen(d: dict | None = None) -> tuple[int, int]:
    """(erledigt, gesamt ohne gestrichene)."""
    d = _liste if d is None else d
    if not d:
        return 0, 0
    gueltig = [p for p in d["punkte"] if p["status"] != GESTRICHEN]
    return sum(p["status"] == ERLEDIGT for p in gueltig), len(gueltig)


def marke() -> tuple | None:
    """Fortschritts-Stand; ändert er sich, beginnt die Schrittbremse neu."""
    if _liste is None:
        return None
    return (_ziel, *((p["text"], p["status"]) for p in _liste["punkte"]))


def neu_seit_anzeige() -> bool:
    return _liste is not None and marke() != _gezeigt


def angezeigt() -> None:
    global _gezeigt
    _gezeigt = marke()


def _texte(wert) -> list[str]:
    if isinstance(wert, str):
        wert = wert.splitlines()
    if not isinstance(wert, list):
        return []
    raus = []
    for t in wert:
        t = " ".join(str(t.get("text", "") if isinstance(t, dict) else t).split())
        t = t.lstrip("-•*0123456789.) ").strip()
        if t:
            raus.append(t[:MAX_TEXT])
    return raus


def _nummern(wert) -> list[int] | str:
    if wert is None or wert == "":
        return []
    if isinstance(wert, str) and wert.strip().lower() in ("alle", "all"):
        return "alle"
    if not isinstance(wert, list):
        wert = str(wert).replace(",", " ").split() if isinstance(wert, str) else [wert]
    raus = []
    for n in wert:
        try:
            raus.append(int(n))
        except (TypeError, ValueError):
            pass
    return raus


def ausfuehren(a: dict) -> tuple[str, bool]:
    """Werkzeug `plan`. Felder: punkte (neue Liste), neu (anhängen),
    erledigt / streichen (Nummern oder "alle"), grund (zum Streichen),
    ziel (Ziel über der Liste), ziel_erreicht / ziel_streichen (true; Streichen mit grund)."""
    global _liste, _ziel, _listen
    zusatz: list[str] = []
    if _wahr(a.get("ziel_erreicht")) or _wahr(a.get("ziel_streichen")):
        if _ziel:
            zusatz.append(f"🎯 Ziel {'erreicht' if _wahr(a.get('ziel_erreicht')) else 'gestrichen'}: {_ziel}")
        _ziel = ""
    if (neues_ziel := " ".join(str(a.get("ziel") or "").split())[:MAX_TEXT]):
        _ziel = neues_ziel
    punkte = _texte(a.get("punkte"))
    if punkte:
        if _liste is not None and (offen := [p for p in _liste["punkte"] if p["status"] == OFFEN]):
            zusatz.append("Ersetzt – aus der alten Liste noch offen: " +
                          "; ".join(f"{p['nr']}. {p['text']}" for p in offen) +
                          ". Gehört davon etwas noch zum Auftrag, nimm es in die neue Liste auf.")
        _listen += 1
        if _listen > 1 and not _ziel:
            zusatz.append("Schon die zweite Liste in diesem Gespräch: Gehört sie zu einem größeren Auftrag, "
                          "schreib ihn als \"ziel\" dazu – das Ziel bleibt stehen, wenn Teillisten fertig werden.")
        _liste = {"punkte": [{"nr": i, "text": t, "status": OFFEN, "notiz": ""}
                             for i, t in enumerate(punkte[:MAX_PUNKTE], 1)]}
        _belege.update(lesen=0, lauf=0)
    elif a.get("punkte") is not None:
        return "Fehler: 'punkte' ist leer. Schreib die Schritte als Liste von kurzen Sätzen.", False
    if _liste is None:
        if zusatz or neues_ziel:
            return "\n".join([text_fuer_modell() or "(keine Todo-Liste)", *zusatz]), True
        return ("Fehler: Es gibt noch keine Todo-Liste. Leg sie an mit "
                "{\"tool\": \"plan\", \"punkte\": [\"…\", \"…\"]}."), False
    for t in _texte(a.get("neu")):
        if len(_liste["punkte"]) >= MAX_PUNKTE:
            break
        _liste["punkte"].append({"nr": len(_liste["punkte"]) + 1, "text": t, "status": OFFEN, "notiz": ""})

    unbekannt, ohne_beleg = [], []
    vorher = marke()
    for feld, status in (("streichen", GESTRICHEN), ("erledigt", ERLEDIGT)):
        nrn = _nummern(a.get(feld))
        if nrn == "alle":
            nrn = [p["nr"] for p in _liste["punkte"] if p["status"] == OFFEN]
        for nr in nrn:
            p = next((p for p in _liste["punkte"] if p["nr"] == nr), None)
            if p is None:
                unbekannt.append(str(nr))
                continue
            if status == ERLEDIGT and p["status"] == OFFEN and (fehlt := _beleg_fehlt(p)):
                ohne_beleg.append(fehlt)
                continue
            p["status"] = status
            if status == GESTRICHEN:
                p["notiz"] = " ".join(str(a.get("grund") or "").split())[:MAX_TEXT]
    text = "\n".join([text_fuer_modell(), *zusatz])
    if unbekannt:
        text += f"\n(Punkt {', '.join(unbekannt)} gibt es nicht.)"
    if ohne_beleg:
        text += "\n⚠ " + "\n⚠ ".join(ohne_beleg) + BELEG_SCHLUSS
        if marke() == vorher and not punkte and not zusatz and not neues_ziel:
            return text, False                    # nichts geändert: als Fehlschlag sichtbar
    return text, True


def _wahr(wert) -> bool:
    return wert is True or str(wert).strip().lower() in ("true", "ja", "1", "yes")


def text_fuer_modell(d: dict | None = None) -> str:
    d = _liste if d is None else d
    z = d.get("ziel", _ziel) if d else _ziel
    kopf = [f"🎯 Ziel: {z}"] if z else []
    if not d:
        return "\n".join(kopf)
    erl, ges = zaehlen(d)
    zeilen = kopf + [f"🟨 Todo · {erl}/{ges} erledigt"]
    for p in d["punkte"]:
        z = f"{zeichen(p, d)} {p['nr']}. {p['text']}"
        if p["status"] == GESTRICHEN and p.get("notiz"):
            z += f" (gestrichen: {p['notiz']})"
        zeilen.append(z)
    return "\n".join(zeilen)


def kurzstand() -> str:
    """Rückmeldung an die KI nach ausgeführten Aktionen: Stand der Liste, offenes Ziel, abgelehnte Haken."""
    zeilen = ["⚠ " + t + BELEG_SCHLUSS for t in _abgelehnt]
    _abgelehnt.clear()
    a = aktuell()
    if _liste is not None:
        erl, ges = zaehlen()
        if a is None:
            zeilen.append(f"🟨 Todo: {erl}/{ges} erledigt – alles abgehakt.")
        else:
            zeilen.append(f"🟨 Todo: {erl}/{ges} erledigt · jetzt {a['nr']}. {a['text']} – "
                          "fertige Punkte mit plan \"erledigt\" abhaken.")
    if _ziel and a is None:
        zeilen.append(f"🎯 Ziel noch offen: {_ziel} – nächste Schritte mit plan \"punkte\", "
                      "oder plan \"ziel_erreicht\": true, wenn es geschafft ist.")
    return "\n".join(zeilen)


def zurueckweisen(acts: list[dict], frei: bool = False) -> tuple[list[dict], list[dict]]:
    """Teilt die Aktionen eines Zuges in (laufen, gesperrt). Eine Aktion läuft, wenn
    schon eine Liste besteht oder im selben Zug vorher eine angelegt wird, wenn sie nur
    nachsieht oder begleitet – oder wenn sie der erste Arbeitsschritt der Runde ist.
    frei=True (Coding-Assistent an): alles läuft. Ein neuer Versuch eines gerade fehlgeschlagenen
    Werkzeugs läuft auch (einmal je Fehlschlag)."""
    global _ohne_liste, _erster
    if frei:
        return list(acts), []
    import modes
    liste_da = _liste is not None
    laufen, gesperrt = [], []
    for act in acts:
        tool = act.get("tool")
        if tool == "plan" and _texte(act.get("punkte")):
            liste_da = True
        if tool in FREI or tool in BEGLEITEN or tool in MEDIEN or tool in modes.READ_TOOLS or liste_da:
            laufen.append(act)
        elif tool in _fehlgeschlagen:
            _fehlgeschlagen.discard(tool)
            laufen.append(act)
        elif _ohne_liste < EINZELN:
            _ohne_liste += 1
            _erster = _erster or str(tool)
            laufen.append(act)
        else:
            gesperrt.append(act)
    return laufen, gesperrt


def sperr_text(gesperrt: list[dict]) -> str:
    tools = ", ".join(dict.fromkeys(str(a.get("tool", "?")) for a in gesperrt))
    return SPERR_TEXT.format(tools=tools, schon=_erster or "ein anderer Schritt im selben Zug")


def medien_zahl(act: dict) -> int:
    """Wie viele Bilder/Videos eine Aktion erzeugt: je Serienbild und Comic-Feld eins."""
    tool = act.get("tool")
    if tool == "bild_serie":
        teile = act.get("varianten") or act.get("bilder")
    elif tool == "comic_malen":
        teile = act.get("panels") or act.get("felder")
    else:
        return 1
    return len(teile) if isinstance(teile, list) and teile else 1


def medien_max() -> int:
    """Höchstzahl je Nachricht – in einer Runde der Kugel weniger als im Terminal."""
    return KUGEL_MEDIEN if getattr(sys.modules.get("modes"), "_kugel_runde", False) else MAX_MEDIEN


def medien_gesamt() -> int:
    """Bilder und Videos, die in dieser Nachricht bisher verlangt wurden."""
    return _medien


def medien_begrenzen(acts: list[dict]) -> tuple[list[dict], list[dict]]:
    """Einmal je Zug: teilt die Aktionen in (laufen, zurück). Bilder und Videos zusammen höchstens medien_max() je
    Nachricht (auch mit Liste oder Coding-Assistent). Ohne Liste malt die KI nach einem geklappten Mal-Zug höchstens
    NEU_MALEN weitere Züge lang von sich aus neu."""
    global _medien, _malzuege, _gemalt, _grund
    if _gemalt:                                   # der vorige Zug hat gemalt
        _malzuege, _gemalt = _malzuege + 1, False
    liste = _liste is not None or any(a.get("tool") == "plan" and _texte(a.get("punkte")) for a in acts)
    neu_zu = not liste and _malzuege > NEU_MALEN
    laufen, zurueck = [], []
    _grund = ""
    for act in acts:
        if act.get("tool") in MEDIEN:
            n = medien_zahl(act)
            if neu_zu or _medien + n > medien_max():
                zurueck.append(act)
                _grund = _grund or ("neu" if neu_zu else "zahl")
                continue
            _medien += n
        laufen.append(act)
    return laufen, zurueck


def medien_hinweis() -> str:
    """Kurzzeile für den Nutzer zur letzten Zurückhaltung."""
    if _grund == "neu":
        return f"🟨 Schon {NEU_MALEN}× neu gemalt – die KI fragt dich, bevor sie weitermalt."
    return f"🟨 Höchstens {medien_max()} Bilder oder Videos je Nachricht."


def medien_text(zurueck: list[dict]) -> str:
    tools = ", ".join(dict.fromkeys(str(a.get("tool", "?")) for a in zurueck))
    if _grund == "neu":
        return NEU_TEXT.format(tools=tools, neu=NEU_MALEN)
    return MEDIEN_TEXT.format(tools=tools, max=medien_max(), schon=_medien)
