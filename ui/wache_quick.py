"""wache_quick.py – 🛡 Wache-Fenster in Qt Quick (/wache fenster): dieselben Funktionen wie wache_fenster.py, das
Aussehen steht in ui/qml/WacheFenster.qml.

Python hält den Stand (Lage, Alarme, Steckbrief, Vorprüfer) und reicht ihn als fertige Ansichten an QML: Dicts mit
Texten und Farbnamen aus design.py („orange“ mischt QML aus warn und fehler). Jeder Klick in QML ruft einen Slot der
Brücke. Die Nemi-Kugel (WacheAI), die Rückfragen und die Bestätigung zum Zurücksetzen bleiben Widgets aus
wache_fenster.py. Lädt das QML nicht sauber – oder steht `wache_fenster_alt` in der Config –, öffnet starten() das
bisherige Fenster.
"""
from __future__ import annotations

from pathlib import Path

import quickbasis
import rueckfrage
import wache_fenster as WF
from gui_fenster import _dunkler_rahmen, app_vorbereiten
import threading
import time

from PySide6.QtCore import Property, QObject, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QVBoxLayout, QWidget

from design import FARBE

QML_DATEI = "WacheFenster.qml"
MAX_ZEILEN = 30                                       # Alarme je aufgeklappter Gruppe
# Leiste: Übersicht · Schutz · Alarme · Werkzeuge · Einstellungen -> Seite im Inhalt.
# Seiten: 0 Alarme, 1 Vorprüfer, 2 Zurücksetzen, 3 Übersicht, 4 Schutz, 5 Werkzeuge, 6 Einstellungen, 7 Ordnerwache
UEBERSICHT, SCHUTZ_LEISTE, ALARME, WERKZEUGE = 0, 1, 2, 3
LEISTE_SEITE = {0: 3, 1: 4, 2: 0, 3: 5, 4: 6}
# Unterseiten, die aus Karten heraus geöffnet werden: Name -> (Leiste, Seite, Reiter der Ordnerwache)
UNTERSEITE = {"vorpruefer": (WERKZEUGE, 1, 0), "zuruecksetzen": (WERKZEUGE, 2, 0),
              "ordnerwache": (SCHUTZ_LEISTE, 7, 0), "quarantaene": (WERKZEUGE, 7, 1)}
OW_TAKT_MS = 2000

# Schutz-Karten: Schlüssel, Symbol, Titel, Text, Schalter (Schlüssel in justierung.SCHALTER, "" = läuft immer),
# Unterseite für „Öffnen“ ("" = keine)
SCHUTZ = [
    ("programme", "🧭", "Programme im Blick", "Merkt, welche Programme starten, was sie tun und was eine KI auf "
                                             "diesem PC anfasst.", "", ""),
    ("startorte", "📂", "Startorte und Downloads", "Achtet auf neue Programme in Autostart, Temp und Downloads.", "",
     ""),
    ("netz", "🌐", "Netzwächter", "Lernt, wohin Programme Verbindungen aufbauen, und erkennt ungewöhnliche Ziele.",
     "netz", ""),
    ("protokolle", "📜", "Windows-Protokolle", "Liest mit, wenn Dienste, geplante Aufgaben oder Firewall-Regeln "
                                              "dazukommen.", "protokolle", ""),
    ("dl", "🔗", "Folgen-Netz", "Bewertet ganze Abläufe: welches Programm welches startet und was danach passiert.",
     "dl", ""),
    ("agenten", "🕵️", "Agent-Wächter", "21 kleine Modelle, je drei pro Bereich, stimmen ab. Die KI sieht das Ergebnis als "
                                        "Hinweis, einen eigenen Alarm gibt es nicht.", "agenten", ""),
    ("gefahrenrunde", "🩹", "Schwachstellen-Runde", "Schlägt einmal am Tag nach, welche Lücken gerade angegriffen "
                                                   "werden und ob deine Python-Pakete betroffen sind.",
     "gefahrenrunde", ""),
    ("selbst_scannen", "⏱️", "Von selbst scannen", "Schnellscan alle 6 Stunden, Vollscan alle 7 Tage. Pausiert, solange "
                                                  "ein Bild entsteht; ein eigener Zeitplan geht vor.", "selbst_scannen", "scans"),
    ("vollscan_plan", "🔍", "Vollscan nach Plan", "Durchsucht die Laufwerke zu den Zeiten, die du festgelegt hast.",
     "vollscan_plan", "scans"),
    ("ordnerwache", "📁", "Ordnerwache", "Bewacht ausgewählte Ordner, merkt sich jede Datei und isoliert "
                                       "Veränderungen.", "ordnerwache", "ordnerwache"),
    ("nachpruefen", "🔁", "Unklares nachprüfen", "Sucht zu unklaren Alarmen selbst nach neuen Belegen und legt sie der "
                                                "KI noch einmal vor.", "nachpruefen", ""),
    ("vorpruefer", "🧠", "Vorprüfer", "Ein kleines Modell auf diesem PC schließt einfache Fehlalarme selbst.", "",
     "vorpruefer"),
]
# Was später kommt: Symbol, Titel, Text – blass und nicht klickbar
GHOST_SCHUTZ = [
    ("📷", "Kamera- und Mikro-Wache", "Meldet, welches Programm Kamera oder Mikrofon benutzt."),
    ("⛏️", "Schürf-Wache", "Erkennt Programme, die heimlich Kryptogeld schürfen."),
    ("📧", "Post-Prüfer", "Prüft Anhänge und Links in E-Mails."),
]
# Werkzeuge: Symbol, Titel, Text, Ziel (Unterseite oder „verlauf“)
WERKZEUG_KARTEN = [
    ("🕓", "Alle Alarme", "Jeder Alarm, auch die erledigten und harmlosen – zum Nachschauen.", "verlauf"),
    ("🧠", "Vorprüfer einrichten", "Grundmodell laden, aus deinen Urteilen lernen, einschalten.", "vorpruefer"),
    ("🔒", "Quarantäne", "Was die Ordnerwache isoliert hat: ansehen, übernehmen, zurückholen oder drin lassen.",
     "quarantaene"),
    ("♻️", "Zurücksetzen", "Liegt die Wache daneben, lernt sie hier neu an – nur mit getippter Bestätigung.",
     "zuruecksetzen"),
]
GHOST_WERKZEUGE: list[tuple[str, str, str]] = []
# Einstellungen: Schalter (Schlüssel, Titel, Text) und Ghosts
EINSTELL_SCHALTER = [("kugel", "Schwebekugel auf dem Desktop", "Zeigt die Wache als Kugel, wenn kein Terminal offen ist.")]
GHOST_EINSTELLUNGEN = [
    ("🔑", "Einstellungen absperren", "Nur du kannst die Wache umstellen – mit einem eigenen Schlüssel."),
    ("🎮", "Spielruhe", "Keine Störungen, solange ein Spiel im Vollbild läuft."),
]
VP_STAND = {"bereit": "aktiv", "lernt": "lernt gerade", "aus": "aus", "modell": "nicht eingerichtet",
            "sammeln": "sammelt Urteile", "lernen": "kann lernen", "pakete": "Pakete fehlen"}


def _zahl(wert, vorgabe: int = 0) -> int:
    try:
        return int(wert)
    except (TypeError, ValueError):
        return vorgabe


def _zeichen(name: str) -> str:
    """Erster Buchstabe oder erste Ziffer (bei „.git-credentials“ das G), sonst das erste Zeichen."""
    text = str(name or "?").strip() or "?"
    return next((c for c in text if c.isalnum()), text[0]).upper()


# ---------------------------------------------------------------------------------------------- Ansichten


def verlauf_ansicht(verlauf) -> list[dict]:
    """Balken je Tag mit fertigem `anteil` (0 … 1) am stärksten Tag. In QML berechnet, lägen die neuen Zahlen kurz am
    alten Höchstwert an, und die Balken schössen beim Öffnen über das ganze Fenster."""
    tage = [{"tag": str(t.get("tag", "")), "alle": max(0, _zahl(t.get("alle"))), "offen": max(0, _zahl(t.get("offen")))}
            for t in verlauf or [] if isinstance(t, dict)]
    hoechst = max((t["alle"] for t in tage), default=0) or 1
    return [{**t, "anteil": t["alle"] / hoechst} for t in tage]


def lage_ansicht(lage: dict) -> dict:
    """Kopf links (Schild, Titel, Verlauf), Chips und Statuszeile aus dem Ereignis „lage“."""
    zahl = lage.get("zahl") or {}
    echt, warten = _zahl(zahl.get("echt")), _zahl(lage.get("warten"))
    unklar, tage = _zahl(lage.get("unklar_tage")), _zahl(lage.get("tage"), 7)
    if echt:
        schild, zeichen = "fehler", str(echt)
        titel = f"{echt} echte Auffälligkeit{'en' if echt != 1 else ''} – bitte ansehen"
    elif warten:
        schild, zeichen = "warn", str(warten) if warten < 1000 else "999+"
        titel = f"{warten} Alarm{'e warten' if warten != 1 else ' wartet'} auf dich"
    elif unklar:
        schild, zeichen, titel = "ok", "✓", "Alles geprüft – einiges wird beobachtet"
    else:
        schild, zeichen, titel = "ok", "✓", "Alles ruhig"
    wache = {"laeuft": "Wache läuft", "still": "Wache meldet sich nicht mehr", "aus": "Wache läuft nicht"}.get(
        str(lage.get("wache")), "Wache")
    heute = lage.get("heute") or {}
    teile = [wache]
    if unklar:
        teile.append(f"{unklar} unklar in {tage} Tagen (wird beobachtet)")
    if _zahl(heute.get("vorpruefer")):
        teile.append(f"Vorprüfer hat heute {heute['vorpruefer']} Fehlalarm(e) selbst geschlossen")
    chips = []
    for schluessel, text, fb in WF.CHIPS:
        n = zahl.get(schluessel)
        chips.append({"schluessel": schluessel, "farbe": fb,
                      "text": f"{text} {n}" if n and schluessel not in ("harmlos", "erledigt") else text})
    vp = lage.get("vorpruefer") or {}
    bereit = vp.get("schritt") == "lernen" or (
        vp.get("schritt") == "modell" and _zahl(vp.get("urteile")) >= _zahl(vp.get("noetig"), 1))
    return {
        "schild_farbe": schild, "schild_zeichen": zeichen, "titel": titel, "text": " · ".join(teile),
        "verlauf": verlauf_ansicht(lage.get("verlauf")),
        "chips": chips,
        "wache_text": f"● {wache}",
        "wache_farbe": {"laeuft": "ok", "still": "warn", "aus": "fehler"}.get(str(lage.get("wache")), "dim"),
        "zahlen": f"Ereignisse heute {_zahl(heute.get('ereignisse')):,}".replace(",", ".")
                  + f"   ·   Offen {_zahl(zahl.get('offen'))}   ·   Unklar {unklar} ({tage} Tage)",
        "vp_text": "Vorprüfer: " + VP_STAND.get(str(vp.get("schritt")), "–"),
        "vp_hinweis": (f"💡 Genug Urteile gesammelt ({vp.get('urteile', 0)}) – der Vorprüfer kann jetzt lernen und "
                       "dir Fehlalarme abnehmen.") if bereit else "",
        "warten": warten,
        **seiten_ansicht(lage),
    }


def _ghosts(liste) -> list[dict]:
    return [{"zeichen": z, "titel": t, "text": x} for z, t, x in liste]


def seiten_ansicht(lage: dict) -> dict:
    """Karten für Übersicht, Schutz, Werkzeuge und Einstellungen aus dem Stand der Schalter."""
    schalter = lage.get("schalter") or {}
    vp = VP_STAND.get(str((lage.get("vorpruefer") or {}).get("schritt")), "–")
    schutz = []
    for schluessel, zeichen, titel, text, schalt, ziel in SCHUTZ:
        an = bool(schalter.get(schalt, True)) if schalt else True
        if schluessel in ("netz", "dl") and an and schalter.get(f"{schluessel}_still", False):
            stand = "läuft still mit – meldet noch nicht"
        elif schluessel == "vorpruefer":
            stand = vp
        else:
            stand = ("an" if an else "aus") if schalt else "immer an"
        schutz.append({"schluessel": schluessel, "zeichen": zeichen, "titel": titel, "text": text, "schalter": schalt,
                       "an": an, "stand": stand, "ziel": ziel})
    aktiv = sum(1 for k in schutz if k["an"] and k["schluessel"] != "vorpruefer")
    gesamt = sum(1 for k in schutz if k["schluessel"] != "vorpruefer")
    warten = _zahl(lage.get("warten"))
    kacheln = [
        {"zeichen": "🔔", "titel": "Alarme", "wert": f"{warten} warten" if warten else "nichts offen",
         "farbe": "warn" if warten else "ok", "ziel": "alarme"},
        {"zeichen": "🛡️", "titel": "Schutz", "wert": f"{aktiv} von {gesamt} an", "farbe": "ok" if aktiv == gesamt else
         "warn", "ziel": "schutz"},
        {"zeichen": "🧠", "titel": "Vorprüfer", "wert": vp, "farbe": "ok" if vp == "aktiv" else "dim",
         "ziel": "vorpruefer"},
        {"zeichen": "🕓", "titel": "Alle Alarme", "wert": "Verlauf ansehen", "farbe": "dim", "ziel": "verlauf"},
    ]
    return {
        "schutz": schutz, "schutz_ghosts": _ghosts(GHOST_SCHUTZ), "kacheln": kacheln,
        "werkzeuge": [{"zeichen": z, "titel": t, "text": x, "ziel": ziel} for z, t, x, ziel in WERKZEUG_KARTEN],
        "werkzeug_ghosts": _ghosts(GHOST_WERKZEUGE),
        "einstellungen": [{"schalter": s, "titel": t, "text": x, "an": bool(schalter.get(s, True))}
                          for s, t, x in EINSTELL_SCHALTER],
        "einstell_ghosts": _ghosts(GHOST_EINSTELLUNGEN),
    }


def _uhr(t) -> str:
    try:
        t = float(t)
    except (TypeError, ValueError):
        return ""
    if t <= 0:
        return ""
    return time.strftime("%H:%M" if time.time() - t < 86400 else "%d.%m. %H:%M", time.localtime(t))


OW_STATUS = {"bewacht": ("🟢 bewacht", "ok"), "aus": ("⚪ aus", "dim"), "pause": ("⏸ pausiert", "dim")}
OW_KNOEPFE = {
    "geaendert": [("uebernehmen", "✅ Änderung übernehmen", "ok"), ("bleibt", "🔒 Drin lassen", "warn")],
    "neu": [("uebernehmen", "✅ In den Ordner legen", "ok"), ("bleibt", "🔒 Drin lassen", "warn")],
    "geloescht": [("zurueck", "↩️ Zurückholen", "cyan"), ("uebernehmen", "✅ Gelöscht lassen", "dim")],
}
OW_ART = {"geaendert": ("✏️", "Geändert – die neue Fassung ist isoliert"),
          "neu": ("🆕", "Neu dazugekommen – isoliert"), "geloescht": ("🗑", "Gelöscht")}
OW_ZUSTAND = {"bleibt": "🔒 bleibt in der Quarantäne", "uebernommen": "✅ übernommen", "zurueck": "↩️ zurückgeholt"}


def ordnerwache_ansicht(liste: list[dict], stand: dict, eintraege: list[dict], laeuft: bool) -> dict:
    """Seite der Ordnerwache und ihre Kacheln aus den Dateien der Ordnerwache."""
    je = stand.get("ordner") or {}
    ordner = []
    for o in liste:
        s = je.get(o["id"]) or {}
        status = str(s.get("status") or "")
        if not laeuft:
            text, fb = "🔴 Wache läuft nicht – nicht bewacht", "fehler"
        elif not o.get("an", True):
            text, fb = OW_STATUS["aus"]
        elif status == "liest_ein":
            pr = _zahl(s.get("fortschritt"), -1)
            text, fb = "🟡 liest ein" + (f" … {pr} %" if pr >= 0 else " …"), "warn"
        elif status == "fehler":
            text, fb = "🔴 " + str(s.get("text") or "Fehler"), "fehler"
        elif status in OW_STATUS:
            text, fb = OW_STATUS[status]
        else:
            text, fb = "🟡 wartet auf die Wache", "warn"
        teile = [f"{_zahl(s.get('dateien')):,} Dateien".replace(",", ".")] if s.get("dateien") else []
        if _uhr(s.get("geprueft")):
            teile.append(f"zuletzt geprüft {_uhr(s.get('geprueft'))}")
        ordner.append({"id": o["id"], "name": str(o.get("name") or o["pfad"]), "pfad": str(o["pfad"]),
                       "an": bool(o.get("an", True)), "status": text, "farbe": fb, "unter": " · ".join(teile)})
    zeilen, offen = [], 0
    for e in eintraege[:200]:
        art, zustand = str(e.get("art") or ""), str(e.get("zustand") or "")
        offen += zustand == "offen"
        zeichen, text = OW_ART.get(art, ("•", art))
        knoepfe = []
        if zustand in ("offen", "bleibt"):
            for wert, ktext, fb in OW_KNOEPFE.get(art, []):
                if wert == "bleibt" and zustand == "bleibt":
                    continue
                if wert == "zurueck" and "Keine Kopie" in str(e.get("hinweis") or ""):
                    continue
                knoepfe.append({"art": wert, "text": ktext, "farbe": fb})
        zeilen.append({"id": str(e["id"]), "zeichen": zeichen, "name": Path(str(e.get("rel") or "?")).name,
                       "unter": f"{e.get('ordner_name', '')} · {_uhr(e.get('zeit'))} · {e.get('pfad', '')}",
                       "text": " – ".join(x for x in (text, str(e.get("hinweis") or "")) if x) if zustand == "offen"
                               else OW_ZUSTAND.get(zustand, text),
                       "farbe": {"offen": "warn", "bleibt": "lila"}.get(zustand, "dim"),
                       "offen": zustand in ("offen", "bleibt"), "knoepfe": knoepfe})
    bewacht = sum(1 for o in ordner if o["farbe"] == "ok")
    if not laeuft:
        hinweis = "Die Wache läuft gerade nicht – die Ordner werden erst wieder bewacht, wenn sie läuft."
    elif stand.get("aktiv") is False:
        hinweis = "Die Ordnerwache ist ausgeschaltet oder die Wache pausiert."
    else:
        hinweis = ""
    return {
        "ordner": ordner, "eintraege": zeilen, "offen": offen, "hinweis": hinweis,
        "reiter": [f"📁 Ordner ({len(ordner)})" if ordner else "📁 Ordner",
                   f"🔒 Quarantäne ({offen})" if offen else "🔒 Quarantäne"],
        "kacheln": [
            {"zeichen": "📁", "titel": "Ordnerwache", "ziel": "ordnerwache",
             "wert": f"{bewacht} von {len(ordner)} Ordnern bewacht" if ordner else "noch kein Ordner",
             "farbe": "ok" if ordner and bewacht == len(ordner) else "warn" if ordner else "dim"},
            {"zeichen": "🔒", "titel": "Quarantäne", "ziel": "quarantaene",
             "wert": f"{offen} warten auf dich" if offen else "nichts isoliert", "farbe": "warn" if offen else "ok"},
        ],
    }


SCHNELL_SCHRITT = {"prozesse": "laufende Programme", "system": "Autostart, Dienste, Aufgaben, Treiber, Netz",
                   "dateien": "Code in Temp, Downloads und Autostart-Ordnern"}
SCAN_TEXT = {
    "schnell": ("⚡", "Schnellscan", "Laufende Programme, Autostart, Dienste, Aufgaben, Treiber, Netz und Code in Temp "
                                   "und Downloads – dauert ein paar Minuten."),
    "voll": ("🔍", "Vollscan", "Jede Datei auf allen Laufwerken, ein Fingerabdruck von allem Code, danach der "
                              "Systemstand – dauert Stunden, läuft leise im Hintergrund und macht nach dem Anhalten "
                              "dort weiter."),
}


def _schnell_stand(z: dict, laeuft: bool) -> tuple[str, str, float]:
    """(Text, Farbe, Anteil 0–1 oder -1) für den Schnellscan."""
    phase = str(z.get("phase") or "")
    if laeuft:
        teil = f" · {z['teil']}" if z.get("teil") else ""
        return (f"⏳ Schritt {_zahl(z.get('schritt'), 1)} von 3: {SCHNELL_SCHRITT.get(phase, phase)}{teil}", "cyan",
                (_zahl(z.get("schritt"), 1) - 0.5) / 3)
    if phase == "fertig":
        e = z.get("ergebnis") or {}
        rot, gelb = _zahl(e.get("rot")), _zahl(e.get("gelb"))
        text = (f"Zuletzt {_uhr(z.get('ende'))}: {_zahl(e.get('prozesse'))} Programme, {_zahl(e.get('system'))} "
                f"Einträge und {_zahl(e.get('dateien'))} Dateien geprüft – ")
        text += f"{rot} rot, {gelb} gelb" if rot or gelb else "alles grün ✓"
        if (n := _zahl(e.get("alarme"))):
            text += " · 1 neuer Alarm" if n == 1 else f" · {n} neue Alarme"
        return text, "fehler" if rot else "warn" if gelb else "ok", -1
    if phase in ("abgebrochen", "fehler"):
        return ("⏸ Angehalten." if phase == "abgebrochen" else f"⚠ Fehler: {z.get('fehlertext', '')}"[:200],
                "dim" if phase == "abgebrochen" else "fehler", -1)
    return "Noch nie gelaufen.", "dim", -1


def _voll_stand(z: dict, laeuft: bool, anzeige) -> tuple[str, str, float]:
    phase = str(z.get("phase") or "")
    if laeuft:
        anteil = -1.0
        if phase == "liste" and z.get("belegt"):
            anteil = min(0.99, _zahl(z.get("bytes")) / max(1, _zahl(z.get("belegt"))))
        elif phase == "code" and z.get("code_gesamt"):
            anteil = _zahl(z.get("code_fertig")) / max(1, _zahl(z.get("code_gesamt")))
        return "⏳ " + anzeige(z), "cyan", anteil
    if phase == "fertig":
        return f"Zuletzt fertig {_uhr(z.get('ende'))} – der Bericht liegt bei den Berichten der Wache.", "ok", -1
    if phase == "abgebrochen":
        return "⏸ Angehalten – „Starten“ macht dort weiter.", "dim", -1
    if phase == "fehler":
        return f"⚠ Fehler: {z.get('fehlertext', '')}"[:200], "fehler", -1
    return "Noch nie gelaufen.", "dim", -1


def scans_ansicht(schnell: dict, schnell_laeuft: bool, voll: dict, voll_laeuft: bool, anzeige=None,
                  pausiert: tuple[bool, bool] = (False, False)) -> list[dict]:
    raus = []
    for art, (z, laeuft, stand) in (("schnell", (schnell, schnell_laeuft, _schnell_stand(schnell, schnell_laeuft))),
                                    ("voll", (voll, voll_laeuft,
                                              _voll_stand(voll, voll_laeuft, anzeige or (lambda z: ""))))):
        zeichen, titel, text = SCAN_TEXT[art]
        funde = []
        if art == "schnell" and not laeuft and z.get("phase") == "fertig":
            for f in (z.get("ergebnis") or {}).get("funde") or []:
                funde.append({"text": f"{'🔴' if f.get('ampel') == 'rot' else '🟡'} {f.get('art', '')} „{f.get('name', '')}“",
                              "unter": f"{f.get('pfad', '')} – {f.get('grund', '')}"})
        if laeuft and pausiert[art == "voll"]:
            stand = ("⏸ Pausiert – im Scan-Fenster geht es weiter.", "warn", stand[2])
        raus.append({"art": art, "zeichen": zeichen, "titel": titel, "text": text, "laeuft": laeuft,
                     "stand": stand[0], "farbe": stand[1], "anteil": stand[2],
                     "knopf": "🪟  Fenster öffnen" if laeuft else "▶  Starten", "funde": funde[:8],
                     "mehr": max(0, len(funde) - 8)})
    return raus


def gruppe_von(a: dict) -> str:
    return str(a.get("programm") or a.get("subjekt") or a.get("titel") or "–").strip().lower()


def gruppen(alarme: list[dict]) -> list[tuple[str, list[dict]]]:
    """Alarme nach Programm, in der Reihenfolge des jüngsten Alarms."""
    reihe: dict[str, tuple[str, list[dict]]] = {}
    for a in alarme:
        schluessel = gruppe_von(a)
        if schluessel not in reihe:
            reihe[schluessel] = (str(a.get("programm") or a.get("subjekt") or a.get("titel") or "–"), [])
        reihe[schluessel][1].append(a)
    return list(reihe.values())


def _zeile(a: dict, gewaehlt: str) -> dict:
    mal = f" ×{a['anzahl']}" if _zahl(a.get("anzahl"), 1) > 1 else ""
    return {"id": str(a.get("id", "")), "zeit": str(a.get("zeit", "")), "titel": f"{a.get('titel', '')}{mal}",
            "regel": str(a.get("regel", "")), "farbe": WF.ART_FARBE.get(str(a.get("art") or ""), "dim"),
            "aktiv": a.get("id") == gewaehlt, "symbol": str(a.get("symbol", "")),
            "stand": f"{a.get('status_text', '')} · {a.get('regel', '')}",
            "tipp": f"{a.get('symbol', '')} {a.get('status_text', '')} · {a.get('subjekt', '')}"}


def gruppen_ansicht(alarme: list[dict], offene: set[str], gewaehlt: str) -> list[dict]:
    raus = []
    for name, liste in gruppen(alarme):
        schluessel = name.strip().lower()
        offen = schluessel in offene
        neu = liste[0]
        schlimmste = max((str(a.get("art", "offen")) for a in liste), key=lambda x: WF.ART_RANG.get(x, 0))
        raus.append({
            "name": name, "schluessel": schluessel, "offen": offen,
            "aktiv": any(a.get("id") == gewaehlt for a in liste),
            "unter": f"{neu.get('titel', '')} · zuletzt {neu.get('zeit', '')}",
            "anzahl": str(sum(_zahl(a.get("anzahl"), 1) for a in liste)),
            "stufe": WF.ART_FARBE.get(schlimmste, "dim"), "avatar": WF._avatar_farbe(name), "zeichen": _zeichen(name),
            "tipp": f"{len(liste)} Alarm(e) · schlimmster Stand: {schlimmste}",
            "zeilen": [_zeile(a, gewaehlt) for a in liste[:MAX_ZEILEN]] if offen else [],
            "mehr": max(0, len(liste) - MAX_ZEILEN) if offen else 0,
        })
    return raus


def steckbrief_ansicht(a: dict, vorschlag: dict | None = None) -> dict:
    """Alles für die rechte Seite eines Alarms – Texte fertig, Farben als Namen."""
    name = str(a.get("programm") or a.get("subjekt") or a.get("titel") or "–")
    stand = f"{a.get('regel', '')} · zuletzt {a.get('zeit', '')}"
    if _zahl(a.get("anzahl"), 1) > 1:
        stand += f" · {a['anzahl']}× (zuerst {a.get('erstmals', '')})"
    art = str(a.get("art") or a.get("status") or "offen")
    aufgabe = None
    if a.get("aufgabe"):
        zustand = a.get("aufgabe_zustand")
        knoepfe = []
        if zustand is not None:
            if "deaktiv" not in str(zustand).lower():
                knoepfe.append({"art": "deaktivieren", "text": "⏸  Aufgabe deaktivieren"})
            knoepfe.append({"art": "loeschen", "text": "🗑  Aufgabe löschen"})
        aufgabe = {"text": f"📅 Aufgabe in Windows: {a['aufgabe']} · "
                           + (f"Zustand: {zustand or 'unbekannt'}" if zustand is not None else "gibt es nicht mehr"),
                   "farbe": "text" if zustand is not None else "dim", "knoepfe": knoepfe}
    vs = None
    if vorschlag and vorschlag.get("id") == a.get("id"):
        urteil = str(vorschlag.get("urteil") or "")
        text = WF.URTEIL_TEXT.get(urteil, urteil)
        vs = {"titel": f"💡 Vorschlag der Wache-KI: {text}", "sicherheit": str(vorschlag.get("sicherheit") or ""),
              "grund": str(vorschlag.get("grund") or ""),
              "bezeichnung": f"Was es ist: {vorschlag['bezeichnung']}" if vorschlag.get("bezeichnung") else "",
              "ja": f"✓  {WF.URTEIL_TEXT.get(urteil, 'Vorschlag')} übernehmen",
              "ja_farbe": {"harmlos": "ok", "echt": "fehler", "gesehen": "warn"}.get(urteil, "cyan")}
    zeilen = [[str(t), str(w)] for t, w in a.get("felder") or []]
    if a.get("regel_text"):
        zeilen.append(["Regel", f"{a.get('regel', '')} – {a['regel_text']}"])
    sig = str(a.get("signatur") or "")
    zahlen = {1: len(a.get("verlauf") or []), 2: len(a.get("aehnlich") or [])}
    return {
        "id": str(a.get("id", "")), "name": name, "zeichen": _zeichen(name), "avatar": WF._avatar_farbe(name),
        "pfad": str(a.get("pfad") or a.get("titel") or ""), "stand": stand,
        "pfad_zeile": f"Alarme  ›  {name}  ›  {a.get('zeit', '')}",
        "pille": f"{a.get('symbol', '')} {a.get('status_text', '')}".strip(), "pille_farbe": WF.ART_FARBE.get(art, "dim"),
        "satz": str(a.get("satz") or ""),
        "kacheln": [{"titel": str(t), "wert": str(w), "farbe": str(fb), "zusatz": str(z[0]) if z else ""}
                    for t, w, fb, *z in (a.get("kacheln") or [])[:4]],
        "aufgabe": aufgabe, "vorschlag": vs,
        "urteile": [{"wert": w, "zeichen": z, "text": t, "farbe": fb} for w, z, t, fb in WF.URTEIL_KNOEPFE
                    if w != "erledigt" or a.get("status") == "echt"],
        "exe": bool(a.get("exe")),
        "reiter": [f"{t} ({zahlen[i]})" if zahlen.get(i) else t for i, t in enumerate(WF.REITER)],
        "belege": zeilen,
        "signatur": {"text": f"🔐 {sig}", "farbe": WF.signatur_farbe(sig)} if sig else None,
        "bekannt": [f"✅ bekannt: {b}" for b in a.get("bekannt") or []],
        "einordnung": f"📊 {a['einordnung']}" if a.get("einordnung") else "",
        "urteil_von": f"Urteil von {a['urteil_von']}: {a.get('begruendung') or '–'}" if a.get("urteil_von") else "",
        "belege_leer": not zeilen and not sig,
        "verlauf": [_zeile(z, "") for z in (a.get("verlauf") or [])[:MAX_ZEILEN]],
        "aehnlich": [_zeile(z, "") for z in (a.get("aehnlich") or [])[:MAX_ZEILEN]],
    }


def vorpruefer_ansicht(vp: dict, laedt: bool) -> dict:
    schritt = str(vp.get("schritt") or "")
    reihe = {"modell": 0, "pakete": 1, "sammeln": 1, "lernen": 2, "lernt": 2, "aus": 3, "bereit": 4}.get(schritt, 0)
    text = str(vp.get("text") or "")
    if schritt == "sammeln":
        text += " Jedes Urteil – von dir oder der Wache-KI – zählt. Die Wache sagt Bescheid, sobald es reicht."
    knopf = WF.VP_KNOPF.get(schritt)
    return {
        "schritte": [{"nr": "✓" if i < reihe else str(i + 1), "text": t,
                      "stand": "fertig" if i < reihe else "jetzt" if i == reihe else "spaeter"}
                     for i, (_s, t) in enumerate(WF.VP_SCHRITTE)],
        "text": text, "knopf": knopf or "Eingerichtet", "knopf_an": bool(knopf) and not laedt,
        "knopf_sichtbar": schritt not in ("bereit", "lernt"),
        "zeilen": [[str(t), str(w)] for t, w in vp.get("zeilen") or []],
    }


def modell_ansicht(ev: dict) -> tuple[list[dict], int]:
    aktiv = str(ev.get("aktiv") or "")
    eintraege = [{"text": f"Wie die Wache ({aktiv or 'kein Cloud-Modell'})", "ref": ""}]
    eintraege += [{"text": str(r), "ref": str(r)} for r in ev.get("auswahl") or []]
    gewaehlt = str(ev.get("gewaehlt") or "")
    return eintraege, next((i for i, e in enumerate(eintraege) if e["ref"] == gewaehlt), 0)


# ---------------------------------------------------------------------------------------------- Brücke


class Bruecke(QObject):
    """Stand des Fensters für QML. Das Fenster (WacheQuickFenster) liefert senden(), frage(), bestaetigung(), nemi."""

    lageGeaendert = Signal()
    steckbriefGeaendert = Signal()
    vpGeaendert = Signal()
    zustandGeaendert = Signal()
    owGeaendert = Signal()
    scansGeaendert = Signal()

    def __init__(self, fenster):
        super().__init__()
        self.fenster = fenster
        self.alarme: list[dict] = []
        self.alarm: dict = {}
        self.vorschlag: dict = {}
        self.vp: dict = {}
        self.offene: set[str] = set()
        self.gewaehlt = ""
        self.filter = "aktiv"
        self.suche = ""
        self._laedt = False
        self._lage = lage_ansicht({})
        self._steckbrief: dict = {}
        self._vp = vorpruefer_ansicht({}, False)
        self._zustand = {
            "leiste": UEBERSICHT, "seite": LEISTE_SEITE[UEBERSICHT], "filter": "aktiv", "liste_titel": "NACH PROGRAMM",
            "leer": "Wähl links einen Alarm.", "meldung": "", "meldung_farbe": "dim",
            "rs_meldung": "", "rs_farbe": "dim", "rs_an": True,
            "vp_meldung": "", "vp_farbe": "dim", "vp_prozent": -1, "vp_laedt": False, "vp_balken": False,
            "modelle": [{"text": "Wie die Wache", "ref": ""}], "modell_index": 0, "liste_leer": "",
            "rs_texte": {art: WF.ruecksetz_text(art) for art in ("teil", "voll")},
            "ow_reiter": 0, "ow_meldung": "", "ow_farbe": "dim", "scan_meldung": "",
        }
        self._ow = ordnerwache_ansicht([], {}, [], True)
        self._ow_takt: QTimer | None = None
        self._scans = scans_ansicht({}, False, {}, False)
        self._scan_antwort = ""
        self._gruppen = quickbasis.ListenModell(["name", "schluessel", "offen", "aktiv", "unter", "anzahl", "stufe",
                                                 "avatar", "zeichen", "tipp", "zeilen", "mehr"], self)

    # -- Eigenschaften für QML
    def _hol_lage(self):
        return self._lage

    def _hol_steckbrief(self):
        return self._steckbrief

    def _hol_vp(self):
        return self._vp

    def _hol_zustand(self):
        return self._zustand

    def _hol_gruppen(self):
        return self._gruppen

    def _hol_ow(self):
        return self._ow

    def _hol_scans(self):
        return self._scans

    lage = Property("QVariant", _hol_lage, notify=lageGeaendert)
    steckbrief = Property("QVariant", _hol_steckbrief, notify=steckbriefGeaendert)
    vorpruefer = Property("QVariant", _hol_vp, notify=vpGeaendert)
    zustand = Property("QVariant", _hol_zustand, notify=zustandGeaendert)
    gruppenModell = Property(QObject, _hol_gruppen, constant=True)
    ordnerwache = Property("QVariant", _hol_ow, notify=owGeaendert)
    scans = Property("QVariant", _hol_scans, notify=scansGeaendert)

    def _setzen(self, **werte) -> None:
        self._zustand = {**self._zustand, **werte}
        self.zustandGeaendert.emit()

    def _leer(self, text: str) -> None:
        self._steckbrief = {}
        self.steckbriefGeaendert.emit()
        self._setzen(leer=text, meldung="")

    def _senden(self, auftrag: dict) -> None:
        self.fenster.senden(auftrag)

    # -- Leiste, Filter, Liste
    @Slot(int)
    def leisteWahl(self, nr: int) -> None:  # noqa: N802 – Name in QML
        self._setzen(leiste=nr, seite=LEISTE_SEITE.get(nr, 3))
        if nr == ALARME:
            self.neuLaden()
        elif nr in (UEBERSICHT, SCHUTZ_LEISTE):
            self._senden({"op": "lage"})

    @Slot(str)
    def oeffnen(self, ziel: str) -> None:
        """Karte oder Kachel: Alarme, Schutz, alle Alarme (Verlauf) oder eine Unterseite."""
        if ziel == "verlauf":
            self._setzen(leiste=ALARME, seite=0)
            self.filterSetzen("alle")
        elif ziel == "alarme":
            self._setzen(leiste=ALARME, seite=0)
            self.filterSetzen("aktiv")
        elif ziel == "schutz":
            self.leisteWahl(SCHUTZ_LEISTE)
        elif ziel == "scans":
            self.leisteWahl(WERKZEUGE)
        elif ziel in UNTERSEITE:
            leiste, seite, reiter = UNTERSEITE[ziel]
            self._setzen(leiste=leiste, seite=seite, ow_reiter=reiter, ow_meldung="")
            if ziel == "vorpruefer":
                self._senden({"op": "lage"})
            elif seite == 7:
                self.owNeu()

    @Slot(str, bool)
    def schalten(self, was: str, an: bool) -> None:
        """Ein/Aus einer Schutz-Karte oder Einstellung; der neue Stand kommt mit der nächsten Lage zurück."""
        self._senden({"op": "schalter", "was": was, "an": bool(an)})

    @Slot(str)
    def filterSetzen(self, schluessel: str) -> None:  # noqa: N802
        self.filter = schluessel
        self._setzen(filter=schluessel,
                     liste_titel="ALLE ALARME · NACH PROGRAMM" if schluessel == "alle" else "NACH PROGRAMM")
        self.neuLaden()

    @Slot(str)
    def suchen(self, text: str) -> None:
        self.suche = text
        self.neuLaden()

    @Slot()
    def neuLaden(self) -> None:  # noqa: N802
        self._senden({"op": "filtern", "filter": self.filter, "suche": self.suche})

    def liste_setzen(self, alarme: list[dict], zahl: dict | None = None) -> None:
        self.alarme = [a for a in alarme if isinstance(a, dict) and a.get("id")]
        if self.gewaehlt:
            g = next((gruppe_von(a) for a in self.alarme if a["id"] == self.gewaehlt), "")
            if g:
                self.offene.add(g)
        self._gruppen_bauen()
        self._setzen(liste_leer="" if self.alarme else "Keine Alarme in dieser Ansicht. 🎉")
        if not self.alarme and not self.alarm:
            self._leer("Sobald es hier einen Alarm gibt, steht alles dazu an dieser Stelle.")

    def _gruppen_bauen(self) -> None:
        self._gruppen.angleichen(gruppen_ansicht(self.alarme, self.offene, self.gewaehlt), "schluessel")

    @Slot(str)
    def gruppeKlick(self, schluessel: str) -> None:  # noqa: N802
        """Kopf einer Gruppe: auf- oder zuklappen; beim Aufklappen den jüngsten Alarm zeigen."""
        schluessel = schluessel.strip().lower()
        if schluessel in self.offene:
            self.offene.discard(schluessel)
            self._gruppen_bauen()
            return
        self.offene.add(schluessel)
        erster = next((a for a in self.alarme if gruppe_von(a) == schluessel), None)
        if erster is not None:
            self.waehlen(erster["id"])
        else:
            self._gruppen_bauen()

    @Slot(str)
    def waehlen(self, aid: str) -> None:
        self.gewaehlt = aid
        self._gruppen_bauen()
        self._leer("Steckbrief wird geladen – die Signatur wird gerade geprüft …")
        self._senden({"op": "steckbrief", "id": aid})

    @Slot(str)
    def auswaehlen(self, aid: str) -> None:
        a = next((x for x in self.alarme if x["id"] == aid), None)
        if a is not None:
            self.offene.add(gruppe_von(a))
        if self._zustand["seite"] != 0:
            self._setzen(leiste=ALARME, seite=0)
        self.waehlen(aid)

    # -- Ordnerwache: liest und schreibt ihre Dateien selbst, ohne die Sitzung von NemiCLI
    def ow_starten(self) -> None:
        self._ow_takt = QTimer(self)
        self._ow_takt.timeout.connect(self.owNeu)
        self._ow_takt.start(OW_TAKT_MS)
        self.owNeu()

    @Slot()
    def owNeu(self) -> None:  # noqa: N802
        try:
            from wache import ordnerwache as OW
            st = OW.stand()
            neu = ordnerwache_ansicht(OW.liste(), st, OW.eintraege(), OW.dienst_laeuft(st))
        except Exception as exc:
            neu = {**ordnerwache_ansicht([], {}, [], True), "hinweis": f"Ordnerwache nicht lesbar: {exc}"}
        if neu != self._ow:
            self._ow = neu
            self.owGeaendert.emit()
        self.scansNeu()

    def scansNeu(self) -> None:  # noqa: N802
        try:
            from wache import scanlauf, schnellscan as SS, vollscan as VS
            neu = scans_ansicht(SS.stand_lesen(), SS.laeuft() is not None, VS.stand_lesen(), VS.laeuft() is not None,
                                VS.anzeige, (scanlauf.pausiert("schnell"), scanlauf.pausiert("voll")))
        except Exception:
            return
        if neu != self._scans:
            self._scans = neu
            self.scansGeaendert.emit()
        if self._scan_antwort:
            antwort, self._scan_antwort = self._scan_antwort, ""
            self._setzen(scan_meldung=antwort)

    @Slot(str)
    def scanKnopf(self, art: str) -> None:  # noqa: N802
        """Starten öffnet das Scan-Fenster der Wache; läuft der Scan schon, holt es nur das Fenster."""
        scan = next((s for s in self._scans if s["art"] == art), None)
        if scan is None:
            return
        import scan_fenster
        if not scan["laeuft"]:
            from wache import scanlauf
            self._setzen(scan_meldung=f"⏳ {scan['titel']} startet …")

            def los():
                self._scan_antwort = scanlauf.starten(art)
            threading.Thread(target=los, daemon=True, name=f"wache-{art}scan").start()
        scan_fenster.oeffnen(art)

    def _ow_melden(self, text: str, ok: bool) -> None:
        self._setzen(ow_meldung=("✅ " if ok else "⚠ ") + text, ow_farbe="ok" if ok else "fehler")
        self.owNeu()

    @Slot(int)
    def owReiter(self, nr: int) -> None:  # noqa: N802
        self._setzen(ow_reiter=nr, ow_meldung="")

    @Slot()
    def owHinzufuegen(self) -> None:  # noqa: N802
        pfad = self.fenster.ordner_waehlen()
        if not pfad:
            return
        from wache import ordnerwache as OW
        self._ow_melden(*reversed(OW.ordner_hinzufuegen(pfad)))

    @Slot(str, bool)
    def owSchalten(self, oid: str, an: bool) -> None:  # noqa: N802
        from wache import ordnerwache as OW
        OW.ordner_schalten(oid, an)
        self.owNeu()

    @Slot(str)
    def owUmbenennen(self, oid: str) -> None:  # noqa: N802
        o = next((x for x in self._ow["ordner"] if x["id"] == oid), None)
        if o is None:
            return
        name = self.fenster.text_fragen("✏️ Name ändern", "Wie soll der Ordner in der Wache heißen?", o["name"])
        if name:
            from wache import ordnerwache as OW
            OW.ordner_umbenennen(oid, name)
            self.owNeu()

    @Slot(str)
    def owEntfernen(self, oid: str) -> None:  # noqa: N802
        o = next((x for x in self._ow["ordner"] if x["id"] == oid), None)
        if o is None or not self.fenster.frage(
                "📁 Nicht mehr bewachen", f"„{o['name']}“ nicht mehr bewachen?\n\n{o['pfad']}\n\nDie Dateien im "
                "Ordner bleiben, wie sie sind. Die Kopien, die die Wache von diesem Ordner hat, werden gelöscht."):
            return
        from wache import ordnerwache as OW
        OW.ordner_entfernen(oid)
        self._ow_melden(f"„{o['name']}“ wird nicht mehr bewacht.", True)

    @Slot(str, str)
    def owAuftrag(self, eintrag: str, art: str) -> None:  # noqa: N802
        from wache import ordnerwache as OW
        if not OW.dienst_laeuft():
            self._ow_melden("Die Wache läuft gerade nicht – das geht erst, wenn sie wieder läuft.", False)
            return
        if OW.auftrag(eintrag, art):
            self._setzen(ow_meldung="⏳ Die Wache kümmert sich darum …", ow_farbe="dim")

    # -- Lage und Vorprüfer
    def lage_setzen(self, lage: dict) -> None:
        self._lage = lage_ansicht(lage)
        self.lageGeaendert.emit()
        self.vp_setzen(lage.get("vorpruefer") or {})

    def vp_setzen(self, vp: dict) -> None:
        self.vp = vp
        self._vp = vorpruefer_ansicht(vp, self._laedt)
        self.vpGeaendert.emit()

    @Slot()
    def einrichten(self) -> None:
        schritt = str(self.vp.get("schritt") or "")
        groesse = _zahl(self.vp.get("groesse"))
        if schritt == "modell":
            frage = (f"Das Grundmodell laden? IBM Granite 4.0 H 350M · {groesse / 2**20:.0f} MB · Apache 2.0 – "
                     "aus der offiziellen Quelle, SHA-256 geprüft.\n\n")
            if _zahl(self.vp.get("urteile")) >= _zahl(self.vp.get("noetig"), 1):
                frage += ("Danach lernt der Vorprüfer gleich aus den Urteilen zu Alarmen auf DIESEM PC (Programmnamen, "
                          "Befehlszeilen, Begründungen) – etwa eine Stunde im Hintergrund. Die Anpassung bleibt hier.")
            else:
                frage += "Gelernt wird später, sobald genug Urteile da sind – das Fenster sagt Bescheid."
        elif schritt == "lernen":
            frage = ("Der Vorprüfer lernt aus den Urteilen zu Alarmen auf DIESEM PC (Programmnamen, Befehlszeilen, "
                     "Begründungen). Die Anpassung bleibt im Datenordner und wird nie weitergegeben. Etwa eine Stunde "
                     "im Hintergrund; eingeschaltet wird sie nur, wenn sie in der Prüfung keinen Alarm schließt, der "
                     "nicht harmlos ist.\n\nJetzt lernen?")
        elif schritt == "aus":
            frage = "Den Vorprüfer einschalten? Er gilt ab dem nächsten Weckruf der Wache."
        else:
            return
        if not self.fenster.frage("🧠 Vorprüfer", frage):
            return
        self._vp = {**self._vp, "knopf_an": False}
        self.vpGeaendert.emit()
        self._setzen(vp_meldung="⏳ Los geht's …", vp_farbe="dim")
        self._senden({"op": "einrichten"})

    @Slot()
    def einrichtenStopp(self) -> None:  # noqa: N802
        self._senden({"op": "einrichten_stopp"})

    def einrichtung(self, ev: dict) -> None:
        phase, text = str(ev.get("phase") or ""), str(ev.get("text") or "")
        prozent = ev.get("prozent") if isinstance(ev.get("prozent"), int) else -1
        self._laedt = phase == "lade" and prozent < 100
        zeichen = {"fehler": "⚠ ", "fertig": "✅ ", "lernt": "🧠 "}.get(phase, "")
        self._setzen(vp_laedt=self._laedt, vp_balken=self._laedt or (phase == "lade" and prozent == 100),
                     vp_prozent=prozent,
                     vp_meldung=zeichen + text + (f" · {prozent} %" if self._laedt and prozent >= 0 else ""),
                     vp_farbe="fehler" if phase == "fehler" else "dim")
        if phase != "lade":
            self._vp = vorpruefer_ansicht(self.vp, False)
            self.vpGeaendert.emit()

    # -- Steckbrief und Urteil
    def steckbrief_setzen(self, a: dict) -> None:
        self.alarm = a
        self._steckbrief = steckbrief_ansicht(a, self.vorschlag)
        self.steckbriefGeaendert.emit()
        self._setzen(meldung="")

    @Slot(str, str, str)
    def urteilen(self, urteil: str, grund: str, bezeichnung: str) -> None:
        aid = self.alarm.get("id")
        if not aid:
            return
        self.vorschlag = {}
        self._senden({"op": "urteilen", "id": aid, "urteil": urteil, "grund": grund, "bezeichnung": bezeichnung})

    @Slot()
    def vorschlagUebernehmen(self) -> None:  # noqa: N802
        vs = self.vorschlag
        if not vs.get("id"):
            return
        self.vorschlag = {}
        self._senden({"op": "urteilen", "id": vs["id"], "urteil": vs.get("urteil"), "grund": vs.get("grund") or "",
                      "bezeichnung": vs.get("bezeichnung") or ""})

    @Slot()
    def vorschlagWeg(self) -> None:  # noqa: N802
        self.vorschlag = {}
        if self.alarm:
            self.steckbrief_setzen(self.alarm)

    def vorschlag_setzen(self, ev: dict) -> None:
        self.vorschlag = {k: ev.get(k) for k in ("id", "urteil", "grund", "bezeichnung", "sicherheit")}
        if self.alarm.get("id") == self.vorschlag["id"]:
            self.steckbrief_setzen(self.alarm)
        else:
            self.auswaehlen(str(self.vorschlag["id"]))

    @Slot()
    def steckbriefNeu(self) -> None:  # noqa: N802
        if self.gewaehlt:
            self.waehlen(self.gewaehlt)

    @Slot()
    def ordnerZeigen(self) -> None:  # noqa: N802
        if self.alarm.get("id"):
            self._senden({"op": "ordner", "id": self.alarm["id"]})

    @Slot()
    def loeschen(self) -> None:
        aid = self.alarm.get("id")
        if not aid:
            return
        frage = (f"Diesen Eintrag aus der Wache löschen?\n\n{self.alarm.get('titel', '')}\n"
                 f"{self.alarm.get('regel', '')} · {self.alarm.get('status_text', '')}\n\n"
                 "Das lässt sich nicht rückgängig machen.")
        if self.fenster.frage("🗑 Eintrag löschen", frage):
            self.vorschlag = {}
            self._senden({"op": "loeschen", "id": aid})

    @Slot(str)
    def aufgabe(self, art: str) -> None:
        aid, name = self.alarm.get("id"), self.alarm.get("aufgabe")
        if not aid or not name:
            return
        if art == "deaktivieren":
            frage = (f"Diese geplante Aufgabe in Windows deaktivieren?\n\n{name}\n\nSie läuft dann nicht mehr, "
                     "bleibt aber erhalten – in der Aufgabenplanung lässt sie sich wieder aktivieren.")
        else:
            frage = (f"Diese geplante Aufgabe in Windows LÖSCHEN?\n\n{name}\n\nDas lässt sich nicht rückgängig "
                     "machen. Deaktivieren wäre die vorsichtigere Wahl.")
        if not self.fenster.frage("📅 Geplante Aufgabe", frage):
            return
        self._setzen(meldung="⏳ Windows wird gefragt – vielleicht musst du die Adminrechte bestätigen …",
                     meldung_farbe="dim")
        self._senden({"op": "aufgabe", "id": aid, "art": art})

    def meldung(self, text: str, ok: bool | None) -> None:
        self._setzen(meldung=("✅ " if ok else "⚠ ") + text if ok is not None else text,
                     meldung_farbe="ok" if ok else "fehler" if ok is False else "dim")

    @Slot(str, str)
    def fragen(self, auftrag: str, text: str) -> None:
        self.fenster.nemi.fragen(auftrag, text)

    @Slot(int)
    def auftrag(self, nr: int) -> None:
        if 0 <= nr < len(WF.AUFTRAEGE):
            _z, text, auftrag = WF.AUFTRAEGE[nr]
            self.fenster.nemi.fragen(auftrag, text)

    @Slot(str)
    def kopieren(self, text: str) -> None:
        QGuiApplication.clipboard().setText(text)

    # -- Zurücksetzen
    @Slot(str)
    def zuruecksetzen(self, art: str) -> None:
        eingabe = self.fenster.bestaetigung(art)
        if eingabe is None:
            return
        self._setzen(rs_an=False, rs_meldung="⏳ Die Wache wird zurückgesetzt …", rs_farbe="dim")
        self._senden({"op": "zuruecksetzen", "art": art, "bestaetigung": eingabe})

    def zurueckgesetzt(self, ev: dict) -> None:
        ok = bool(ev.get("ok"))
        self._setzen(rs_an=True, rs_meldung=("✅ " if ok else "⚠ ") + str(ev.get("text") or "")[:600],
                     rs_farbe="ok" if ok else "fehler")
        if ok:
            self.gewaehlt, self.alarm = "", {}
            self._leer("Wähl links einen Alarm.")

    # -- Modell der Wache-KI
    def modelle_setzen(self, ev: dict) -> None:
        eintraege, index = modell_ansicht(ev)
        self._setzen(modelle=eintraege, modell_index=index)

    @Slot(int)
    def modellWaehlen(self, index: int) -> None:  # noqa: N802
        eintraege = self._zustand["modelle"]
        if 0 <= index < len(eintraege):
            self._setzen(modell_index=index)
            self._senden({"op": "modell", "ref": eintraege[index]["ref"]})

    # -- Ereignisse der Sitzung
    def ereignis(self, ev: dict) -> None:
        t = ev.get("t")
        nemi = self.fenster.nemi
        if t == "stand":
            nemi.stand(str(ev.get("name") or ""), True, ev.get("gesichter"))
        elif t == "modell":
            self.modelle_setzen(ev)
        elif t == "liste":
            self.liste_setzen(ev.get("alarme") or [], ev.get("zahl") or {})
        elif t == "lage":
            self.lage_setzen(ev)
        elif t == "einrichtung":
            self.einrichtung(ev)
        elif t == "zurueckgesetzt":
            self.zurueckgesetzt(ev)
        elif t == "steckbrief" and isinstance(ev.get("alarm"), dict):
            if ev["alarm"].get("id") == self.gewaehlt:
                self.steckbrief_setzen(ev["alarm"])
        elif t == "geurteilt":
            if ev.get("von_ki"):
                if self.gewaehlt and self.gewaehlt in str(ev.get("text") or "") + str(ev.get("id") or ""):
                    self._senden({"op": "steckbrief", "id": self.gewaehlt})
                return
            self.meldung(str(ev.get("text") or "")[:400], bool(ev.get("ok")))
        elif t == "geloescht":
            if ev.get("ok") and ev.get("id") == self.gewaehlt:
                self.gewaehlt, self.alarm = "", {}
                self._leer("🗑 " + str(ev.get("text") or "Eintrag gelöscht."))
            elif self.alarm:
                self.meldung(str(ev.get("text") or ""), False)
        elif t == "zeigen":
            self.auswaehlen(str(ev.get("id") or ""))
        elif t == "vorschlag":
            self.vorschlag_setzen(ev)
        elif t == "status":
            nemi.status(ev.get("id"), str(ev.get("text") or ""))
        elif t == "antwort":
            nemi.antwort(ev.get("id"), str(ev.get("text") or ""))
        elif t == "fehler":
            nemi.fehler(ev.get("id"), str(ev.get("text") or ""))
        elif t == "hinweis":
            if self.alarm:
                self.meldung(str(ev.get("text") or ""), False)
            else:
                nemi.hinweis(str(ev.get("text") or ""))
        elif t == "vorne":
            self.fenster.vorne()


# ---------------------------------------------------------------------------------------------- Fenster


class WacheQuickFenster(QWidget):
    """Hülle: QML-Oberfläche als QQuickWidget, darüber die Nemi-Kugel; Rückfragen als Widgets."""

    def __init__(self, qml: Path | None = None):
        super().__init__()
        self.leitung = None
        self.setObjectName("wache")
        self.setWindowTitle("Nemi Wache")
        self.resize(1400, 880)
        self.setStyleSheet(f"QWidget#wache {{ background: {FARBE['grund']}; }}")
        self.bruecke = Bruecke(self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.ansicht, self.warnungen = quickbasis.widget(qml or quickbasis.qml_ordner() / QML_DATEI,
                                                         {"wache": self.bruecke}, self)
        self.ansicht.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        lay.addWidget(self.ansicht)
        self.bruecke.ow_starten()
        self.nemi = WF.WacheAI(self, self._kontext)
        self.nemi.frage_senden.connect(self.senden)
        self.nemi.stopp.connect(lambda nr: self.senden({"op": "stopp", "id": nr}))
        self._esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self.nemi.anhalten)
        self._esc.setContext(Qt.ShortcutContext.WindowShortcut)

    def verbinden(self, leitung) -> None:
        self.leitung = leitung
        if leitung is not None:
            leitung.ereignis.connect(self.bruecke.ereignis)
            leitung.getrennt.connect(self._getrennt)
            leitung.senden({"op": "start"})

    # -- was die Brücke vom Fenster braucht
    def senden(self, auftrag: dict) -> None:
        if self.leitung is None:
            self.nemi.hinweis("Nicht mit NemiCLI verbunden – im Terminal /wache fenster eingeben.")
            return
        self.leitung.senden(auftrag)

    def frage(self, titel: str, text: str) -> bool:
        return rueckfrage.fragen(self, titel, text, nein="Nein")

    def ordner_waehlen(self) -> str:
        return QFileDialog.getExistingDirectory(self, "Ordner bewachen")

    def text_fragen(self, titel: str, text: str, vorgabe: str) -> str:
        wert, ok = QInputDialog.getText(self, titel, text, text=vorgabe)
        return wert if ok else ""

    def bestaetigung(self, art: str) -> str | None:
        dlg = WF.Bestaetigung(self, art)
        return dlg.eingabe() if dlg.exec() == QDialog.DialogCode.Accepted else None

    def vorne(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _kontext(self) -> dict:
        return {"app": "wache", "gewaehlt": self.bruecke.gewaehlt}

    def _getrennt(self) -> None:
        self.leitung = None
        self.nemi.fehler(self.nemi.laufend, "Verbindung zur Sitzung getrennt – im Terminal /wache fenster neu öffnen.")

    def resizeEvent(self, e):  # noqa: N802
        super().resizeEvent(e)
        self.nemi.anordnen()
        self.nemi.raise_()

    def showEvent(self, e):  # noqa: N802
        super().showEvent(e)
        self.nemi.anordnen()
        self.nemi.raise_()


def _alt_gewuenscht() -> bool:
    try:
        import config
        return bool(config.load().get("wache_fenster_alt"))
    except Exception:
        return False


def _vermerken(text: str) -> None:
    try:
        import debugbericht
        debugbericht.ereignis(text)
    except Exception:
        pass


def starten() -> int:
    app = app_vorbereiten("NemiCLI.Wache")
    leitung = WF._leitung()
    fenster: QWidget | None = None
    if not _alt_gewuenscht():
        try:
            neu = WacheQuickFenster()
            if neu.warnungen:
                _vermerken("Wache-Fenster (Qt Quick) nicht geladen, altes Fenster: " + " | ".join(neu.warnungen)[:800])
                neu.deleteLater()
            else:
                neu.verbinden(leitung)
                fenster = neu
        except Exception as e:                                   # nie ohne Fenster bleiben
            _vermerken(f"Wache-Fenster (Qt Quick) Fehler, altes Fenster: {e}")
    if fenster is None:
        fenster = WF.WacheFenster(leitung)
    import fensterlage
    fensterlage.anwenden(fenster, "NemiCLI.Wache")
    _dunkler_rahmen(fenster)
    fenster.show()
    return app.exec()
