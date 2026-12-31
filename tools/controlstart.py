"""controlstart.py – Daten der Startseite im Nemi Controllcenter: Lage, Lösungen, Kacheln. Läuft ohne KI.

lage() fasst kontrollzentrum.befunde() zusammen: was Aufmerksamkeit braucht und mit welchem Klick es sich lösen lässt.
kacheln() ordnet den Schnellzugriff nach der Nutzung (stats: Seiten im Controllcenter, Befehle im Terminal) und füllt
mit STANDARD auf. werte() liefert die lebenden Texte und Balken dazu. Ausgeführt wird hier nichts.
"""
from __future__ import annotations

import math
import re

KACHELN_MAX = 6
AB_PUNKTEN = 2.0                       # so viel Nutzung verdrängt eine Standard-Kachel
STANDARD = (("gesundheit", "🩺", "Gesundheit", "Alles prüfen und reparieren"),
            ("system", "💻", "System", "Grafikkarte, Speicher, Python"),
            ("bild", "🖼", "Bilder", "Motor, Kennzeichnung, Nachmalen"),
            ("modelle", "📦", "Heruntergeladenes", "Modelle und ihre Größe"),
            ("tresor", "🔐", "Tresor", "Schlüssel und Konten"),
            ("befehl:/version", "🔢", "Version & Updates", "Stand und Aktualisieren"))
# Kein Ziel für den Schnellzugriff: Sitzungsbefehle ohne eigene Einstellung
OHNE_KACHEL = frozenset({"/control", "/exit", "/quit", "/restart", "/neustart", "/start", "/help", "/clear", "/reset",
                         "/undo", "/nemi"})
SAETZE = {
    "favoriten": "Deine Lieblingsbefehle", "netz": "Notizen für dich und alle KIs", "wissen": "Hilfekarten für die KI", "rangliste": "Deine Wertungen",
    "einrichten": "Installieren und Modelle laden", "hub": "Modelle suchen und laden", "guthaben": "Bilder von sich aus", "kennzeichnung": "Stempel auf Bildern",
    "krea": "Schritte, CFG, Gegen-Prompt", "nachbearbeitung": "Bilder verfeinern", "krea_raw": "Krea 2 ohne Turbo",
    "sd": "SDXL, Pony, Illustrious", "motoren": "Weitere Bildmodelle", "loras": "Stile und Figuren",
    "passt": "Welche Dateien zusammengehören", "freigaben": "Was die KI allein darf",
    "privatschutz": "Was die Cloud nie sieht", "gesetzbuch": "Deine Regeln für die KI",
    "office": "Büro-Fenster einstellen", "terminal": "Sichtbare Befehle", "ressourcen": "Speicher ansehen und leeren",
    "thema:Version & Updates": "Stand und Aktualisieren", "thema:Chat & Verhalten": "Modus, Kontext, Denken",
    "thema:Modelle & Wissen": "KI-Modell, Gedächtnis, Skills", "thema:Charakter & Kugel": "Persönlichkeit und Aussehen",
    "thema:Stimme & Musik": "Vorlesen und Lieder", "thema:Malen & Modell": "Bildmodell und Größe",
    "thema:Wache & Web": "Schutz und Internet", "thema:Schutzregeln": "Grenzen und Protokoll",
    "thema:Apps & Werkzeuge": "Office, Spiele, Code", "thema:Verbindungen": "Browser, Zeitplan, Ordner",
    "thema:Aussehen": "Farben, Schrift, Anzeige", "thema:Sichern & Zurückholen": "Backups und Rückgängig",
    "thema:Start & Beenden": "Starten und Neustart",
}


# -- Lage --------------------------------------------------------------------------------------

def loesung(b: dict) -> dict:
    """Der Klick zu einem Befund: {"art": ausfuehren|frage|seite|"", "knopf", …}."""
    if b.get("zusatz") is not None and b.get("befehl"):
        return {"art": "ausfuehren", "knopf": b.get("knopf") or "Beheben", "befehl": b["befehl"], "zusatz": b["zusatz"]}
    if b.get("frage"):
        return {"art": "frage", "knopf": b.get("knopf") or "Erklären", "frage": b["frage"]}
    if b.get("seite") or b.get("befehl"):
        return {"art": "seite", "knopf": b.get("knopf") or "Öffnen", "seite": b.get("seite") or f"befehl:{b['befehl']}"}
    return {"art": "", "knopf": ""}


def lage(befunde: list[dict]) -> dict:
    """{"stufe": ok|warn|fehler, "titel", "satz", "punkte": [{"bereich", "stufe", "text", "loesung"}]} – Fehler zuerst.
    Befunde mit `nebenbei` (freiwillig oder nur zur Kenntnis) zählen nicht als Aufgabe."""
    auf = [b for b in befunde if b.get("stufe") in ("warn", "fehler")]
    echt = sorted((b for b in auf if not b.get("nebenbei")), key=lambda b: b["stufe"] != "fehler")
    neben = len(auf) - len(echt)
    punkte = [{"bereich": b["bereich"], "stufe": b["stufe"], "text": b.get("kurz") or b["text"], "loesung": loesung(b)} for b in echt]
    if not punkte:
        titel = "Alles in Ordnung"
    else:
        titel = "1 Sache braucht dich" if len(punkte) == 1 else f"{len(punkte)} Dinge brauchen dich"
    satz = "" if not neben else ("1 Hinweis" if neben == 1 else f"{neben} Hinweise") + " unter Gesundheit"
    return {"stufe": "ok" if not punkte else punkte[0]["stufe"], "titel": titel, "satz": satz, "punkte": punkte}


# -- Kacheln -----------------------------------------------------------------------------------

def _katalog(baum: list[dict]) -> dict[str, tuple[str, str, str, str]]:
    """{id: (id, Zeichen, Titel, Satz)} aller Seiten, Bereiche und Befehle der Leiste."""
    raus: dict[str, tuple[str, str, str, str]] = {}
    for ast in baum:
        kennung = str(ast.get("id") or "")
        if ast.get("gruppe") or not kennung:
            continue
        zeichen, _, titel = str(ast.get("titel") or "").partition(" ")
        raus[kennung] = (kennung, zeichen, titel or kennung, SAETZE.get(kennung, ""))
        if kennung == "favoriten":
            continue
        for kind in ast.get("kinder") or []:
            name = str(kind.get("name") or "")
            if name and name not in OHNE_KACHEL:
                kurz = re.split(r"[:(·]", str(kind.get("kurz") or ""))[0]
                kurz = re.sub(r"[^\w\s\-&/.,]", "", kurz).strip()
                raus.setdefault(f"befehl:{name}", (f"befehl:{name}", zeichen, kurz or name, name))
    raus.update({k[0]: k for k in STANDARD})
    return raus


def punkte(seiten: dict[str, float], befehle: dict[str, int]) -> dict[str, float]:
    """Nutzung je Ziel. Terminal-Befehle zählen gedämpft: dort laufen sie oft, ohne dass man etwas einstellt."""
    raus = {k: float(v) for k, v in seiten.items()}
    for name, n in befehle.items():
        kennung = f"befehl:{name}"
        raus[kennung] = raus.get(kennung, 0.0) + math.sqrt(max(0, n)) / 4
    return raus


def kacheln(baum: list[dict], nutzung: dict[str, float]) -> list[dict]:
    katalog = _katalog(baum)
    oft = sorted((k for k, p in nutzung.items() if p >= AB_PUNKTEN and k in katalog), key=lambda k: (-nutzung[k], k))
    ids = oft[:KACHELN_MAX]
    ids += [k[0] for k in STANDARD if k[0] not in ids][:KACHELN_MAX - len(ids)]
    return [dict(zip(("id", "zeichen", "titel", "text"), katalog[k])) | {"gelernt": k in oft} for k in ids]


# -- lebende Werte -----------------------------------------------------------------------------

def _gb(n: float) -> str:
    return f"{n / 2 ** 30:.1f}".replace(".", ",")


def _anteil(belegt: float, gesamt: float) -> float:
    return round(min(1.0, max(0.0, belegt / gesamt)), 3) if gesamt else -1.0


def grafik() -> dict | None:
    """{"text", "balken"} des Grafikspeichers der ganzen Karte; None, wenn er sich nicht messen lässt."""
    import cockpit
    g = cockpit.gpu()
    if not g or not g.get("gesamt"):
        return None
    return {"text": f"{_gb(g['gesamt'] - g['belegt'])} von {g['gesamt'] / 2 ** 30:.0f} GB frei",
            "balken": _anteil(g["belegt"], g["gesamt"])}


def _platte() -> dict:
    import shutil

    import paths
    p = shutil.disk_usage(paths.ROOT)
    return {"text": f"{p.free / 2 ** 30:.0f} GB frei auf dem Laufwerk", "balken": _anteil(p.used, p.total)}


def _bilder() -> dict | None:
    import stats
    n = int(stats._load().get("images") or 0)
    return {"text": "1 Bild gemalt" if n == 1 else f"{n} Bilder gemalt", "balken": -1} if n else None


def _tresor() -> dict:
    import config
    n = len(config.tresor_namen())
    return {"text": "Noch leer" if not n else "1 Schlüssel sicher verwahrt" if n == 1
            else f"{n} Schlüssel sicher verwahrt", "balken": -1}


def _version() -> dict:
    import version
    return {"text": f"NemiCLI {version.kurz()}", "balken": -1}


QUELLEN = {"system": grafik, "ressourcen": grafik, "modelle": _platte, "bild": _bilder, "tresor": _tresor,
           "befehl:/version": _version, "thema:Version & Updates": _version}


def werte(ids: list[str], stand: dict | None = None) -> dict[str, dict]:
    """{id: {"text", "balken"}} für die sichtbaren Kacheln; balken -1 = keiner. Ohne Messwert fehlt der Eintrag."""
    raus = {}
    for k in ids:
        try:
            if (fn := QUELLEN.get(k)) is not None and (w := fn()):
                raus[k] = w
        except Exception:                               # ein fehlender Messwert nimmt nur dieser Kachel den Text
            continue
    if stand and "gesundheit" in ids:
        raus["gesundheit"] = {"text": stand["titel"], "balken": -1}
    return raus


def fakten(modell: str, wache_laeuft: bool | None = None) -> list[dict]:
    """Die Zeile unter der Lage: aktives Modell, Grafikspeicher, Wache."""
    raus = [{"zeichen": "🧠", "text": modell or "Kein Modell gewählt", "seite": "befehl:/model", "balken": -1}]
    try:
        if (g := grafik()) is not None:
            raus.append({"zeichen": "🎞", "text": g["text"], "seite": "ressourcen", "balken": g["balken"]})
    except Exception:
        pass
    if wache_laeuft is not None:
        raus.append({"zeichen": "🛡", "text": "Wache läuft" if wache_laeuft else "Wache läuft nicht",
                     "seite": "befehl:/wache", "balken": -1})
    return raus
