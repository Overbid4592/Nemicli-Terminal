"""Guthaben für Bilder von sich aus: Der Nutzer legt fest, wie viele Bilder die Persönlichkeit ihm von selbst malen
darf (Controllcenter › Guthaben). Jedes Bild, das sie in einer spontanen Runde malt, kostet eins; bei 0 malt sie nicht
mehr von sich aus. Auf Wunsch füllt sich das Guthaben jeden Tag von selbst auf.

Gemalt wird nur, wenn kein fremdes Programm (z. B. ein Spiel) mehr Grafikspeicher belegt als die eingestellte Grenze –
Windows selbst und NemiCLI zählen nicht. Die Zahl bestimmt nur der Nutzer; nichts hier setzt sie von selbst hoch,
außer dem täglichen Auffüllen, wenn er es eingeschaltet hat.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path

AN, BILDER, AUTO, TAEGLICH, ABSTAND, FREMD_GB, TAG, FREI_GB = (
    "guthaben_an", "guthaben_bilder", "guthaben_auto", "guthaben_taeglich", "guthaben_abstand_min",
    "guthaben_fremd_gb", "guthaben_tag", "guthaben_frei_gb")
VORGABE = {AN: False, BILDER: 0, AUTO: False, TAEGLICH: 5, ABSTAND: 30, FREMD_GB: 1.0, FREI_GB: 11.0}
BILDER_MAX = 999

# Windows-eigene Prozesse mit Grafikspeicher (Desktop-Fenstermanager & Co.) – kein „fremdes Programm“.
SYSTEM = frozenset({
    "dwm.exe", "csrss.exe", "winlogon.exe", "explorer.exe", "searchhost.exe", "searchapp.exe",
    "shellexperiencehost.exe", "startmenuexperiencehost.exe", "textinputhost.exe", "applicationframehost.exe",
    "lockapp.exe", "widgets.exe", "widgetservice.exe", "systemsettings.exe", "phoneexperiencehost.exe",
    "ctfmon.exe", "sihost.exe", "nvcontainer.exe", "nvdisplay.container.exe", "?"})

_lock = threading.Lock()


def _cfg() -> dict:
    import config
    return config.load()


def _zahl(wert, vorgabe, typ=int):
    try:
        return typ(wert) if wert is not None and not isinstance(wert, bool) else vorgabe
    except (TypeError, ValueError):
        return vorgabe


def stand(cfg: dict | None = None) -> dict:
    """{an, bilder, auto, taeglich, abstand_min, fremd_gb, tag} mit Vorgaben für fehlende Werte."""
    c = _cfg() if cfg is None else cfg
    return {"an": c.get(AN) is True, "bilder": max(0, _zahl(c.get(BILDER), 0)),
            "auto": c.get(AUTO) is True, "taeglich": max(0, _zahl(c.get(TAEGLICH), VORGABE[TAEGLICH])),
            "abstand_min": max(1, _zahl(c.get(ABSTAND), VORGABE[ABSTAND])),
            "fremd_gb": max(0.0, _zahl(c.get(FREMD_GB), VORGABE[FREMD_GB], float)),
            "frei_gb": max(0.0, _zahl(c.get(FREI_GB), VORGABE[FREI_GB], float)),
            "tag": str(c.get(TAG) or "")}


def an() -> bool:
    try:
        return stand()["an"]
    except Exception:
        return False


def _heute() -> str:
    return time.strftime("%Y-%m-%d")


def auffuellen_wenn_faellig() -> bool:
    """Tägliches Auffüllen (nur, wenn Guthaben und Auffüllen an sind): einmal je Kalendertag auf die eingestellte
    Zahl. True = aufgefüllt."""
    import config
    erledigt = []

    def aendern(d: dict) -> None:
        s = stand(d)
        if s["an"] and s["auto"] and s["tag"] != _heute():
            d[BILDER] = min(BILDER_MAX, s["taeglich"])
            d[TAG] = _heute()
            erledigt.append(True)
    with _lock:
        s = stand()
        if not (s["an"] and s["auto"]) or s["tag"] == _heute():        # nichts fällig: die Config nicht anfassen
            return False
        return config.aendern(aendern) and bool(erledigt)


def nach_eingabe(werte: dict) -> dict:
    """Eingaben des Nutzers ergänzen: Setzt er die Zahl auf 0, ist es ausgeschaltet – sonst füllte das tägliche
    Auffüllen sie wieder. Von 0 nach oben schaltet es ein. Eine neue Zahl gilt bis zum nächsten Tag."""
    if BILDER not in werte:
        return werte
    vorher, neu = stand(), stand({BILDER: werte[BILDER]})["bilder"]
    if neu == vorher["bilder"]:
        return werte
    raus = {**werte, TAG: _heute()}
    if neu == 0:
        raus[AN] = False
    elif vorher["bilder"] == 0 and werte.get(AN, vorher["an"]) == vorher["an"]:
        raus[AN] = True
    return raus


def verfuegbar() -> int:
    """Bilder, die sie gerade von sich aus malen darf (0, wenn ausgeschaltet)."""
    try:
        auffuellen_wenn_faellig()
        s = stand()
    except Exception:
        return 0
    return s["bilder"] if s["an"] else 0


def abbuchen(anzahl: int = 1) -> int:
    """Gemalte Bilder abziehen (nie unter 0). Gibt das neue Guthaben zurück."""
    import config
    neu = []

    def aendern(d: dict) -> None:
        d[BILDER] = max(0, stand(d)["bilder"] - max(0, int(anzahl)))
        neu.append(d[BILDER])
    with _lock:
        if anzahl <= 0 or not config.aendern(aendern):
            return stand()["bilder"]
    return neu[0]


# ---------------------------------------------------------------------------
# Grafikkarte: belegt ein fremdes Programm viel Grafikspeicher?
# ---------------------------------------------------------------------------

def _eigene_orte() -> list[Path]:
    """Ordner, aus denen NemiCLI-Prozesse laufen: Programm, venv des laufenden Python und ~/.nemicli."""
    orte = []
    try:
        import paths
        orte.append(Path(paths.INSTALL))
    except Exception:
        pass
    orte += [Path(sys.prefix), Path(sys.executable).resolve().parent, Path.home() / ".nemicli"]
    return list(dict.fromkeys(o.resolve() for o in orte if str(o) not in ("", ".")))


def _unter(pfad: str, orte: list[Path]) -> bool:
    """Liegt `pfad` in einem der Orte? Nur volle Pfade – ein relativer würde gegen den eigenen Arbeitsordner
    aufgelöst und passte dann immer."""
    try:
        roh = Path(str(pfad).strip('"'))
        if not roh.is_absolute():
            return False
        p = roh.resolve()
    except (OSError, ValueError):
        return False
    return any(p == o or o in p.parents for o in orte)


def _ist_eigen(pid: int, orte: list[Path], tiefe: int = 4) -> bool:
    """Gehört der Prozess zu NemiCLI? Programmdatei, Startbefehl oder Arbeitsordner liegen in einem eigenen Ordner –
    oder ein Elternprozess gehört dazu. Ein venv-Python meldet unter Windows die Programmdatei des Basis-Python,
    darum reicht die Programmdatei allein nicht."""
    try:
        import psutil
        p = psutil.Process(pid)
    except Exception:
        return False
    for _ in range(tiefe + 1):
        try:
            if _unter(p.exe(), orte):
                return True
            if any(_unter(a, orte) for a in p.cmdline()[1:] if len(a) > 3 and ("\\" in a or "/" in a)):
                return True
            if _unter(p.cwd(), orte):
                return True
            p = p.parent()
        except Exception:
            return False
        if p is None:
            return False
    return False


def fremde_programme(grenze_mb: int | None = None) -> list[tuple[str, int]]:
    """[(Name, MB)] fremder Programme, die mehr Grafikspeicher belegen als die Grenze – größte zuerst."""
    if grenze_mb is None:
        grenze_mb = int(stand()["fremd_gb"] * 1024)
    try:
        import debugbericht
        liste = debugbericht.prozesse()
    except Exception:
        return []
    orte = _eigene_orte()
    return [(name, mb) for name, pid, mb in liste
            if mb > grenze_mb and name.lower() not in SYSTEM and not _ist_eigen(pid, orte)]


def _gb(mb: int) -> str:
    return f"{mb / 1024:.1f}".replace(".", ",")


def bild_erlaubt() -> tuple[bool, str]:
    """(erlaubt, Grund) – Guthaben da und kein fremdes Programm auf der Grafikkarte?"""
    if not an():
        return False, "Bilder von sich aus sind im Controllcenter (Guthaben) ausgeschaltet"
    if verfuegbar() <= 0:
        return False, "das Guthaben für Bilder ist aufgebraucht"
    if (fremd := fremde_programme()):
        name, mb = fremd[0]
        return False, f"{name} belegt gerade {_gb(mb)} GB Grafikspeicher – es wird gewartet"
    return True, ""


def stand_text() -> str:
    """Guthaben für Controllcenter, Kugel und Wache-Menü – die Zahl steht auch da, wenn es ausgeschaltet ist."""
    s = stand()
    n = verfuegbar() if s["an"] else s["bilder"]
    teile = [f"Noch {n} Bild{'er' if n != 1 else ''}"]
    if not s["an"]:
        teile.append("ausgeschaltet")
    elif s["auto"]:
        teile.append(f"jeden Tag wieder {s['taeglich']}")
    return " · ".join(teile)


# ---------------------------------------------------------------------------
# Lage: warum gerade (k)ein Bild kommt – die Kugel meldet sie, das Controllcenter zeigt sie
# ---------------------------------------------------------------------------

LAGE_ALT_S = 180                  # so lange nichts gemeldet: Wache oder Kugel läuft nicht


def _lage_datei() -> Path:
    import paths
    return Path(paths.ROOT) / "Wache" / "guthaben_lage.json"


def lage_melden(grund: str, naechstes: float = 0.0, zuletzt: str = "") -> None:
    """Aus dem Wache-Prozess: `grund` des Wartens (leer = nichts steht im Weg), frühester Zeitpunkt des nächsten
    Bildes und das Ergebnis der letzten Überraschung."""
    datei = _lage_datei()
    neu = datei.with_name(f"{datei.name}.{os.getpid()}")
    try:
        datei.parent.mkdir(parents=True, exist_ok=True)
        neu.write_text(json.dumps({"zeit": time.time(), "grund": grund, "naechstes": naechstes, "zuletzt": zuletzt},
                                  ensure_ascii=False), encoding="utf-8")
        os.replace(neu, datei)
    except OSError:
        neu.unlink(missing_ok=True)


def lage_text() -> str:
    """Ein Satz: malt sie bald, oder worauf wartet sie?"""
    if not an():
        return "Ausgeschaltet – sie malt nicht von sich aus."
    if verfuegbar() <= 0:
        return "Das Guthaben ist aufgebraucht."
    try:
        d = json.loads(_lage_datei().read_text(encoding="utf-8"))
        zeit, naechstes = float(d.get("zeit") or 0), float(d.get("naechstes") or 0)
        grund, zuletzt = str(d.get("grund") or ""), str(d.get("zuletzt") or "")
    except (OSError, ValueError, TypeError, AttributeError):
        zeit, naechstes, grund, zuletzt = 0.0, 0.0, "", ""
    if time.time() - zeit > LAGE_ALT_S:
        return "Wartet: Die Kugel meldet sich nicht. Sie malt nur, wenn Wache und Kugel laufen."
    if grund:
        text = f"Wartet: {grund}."
    elif naechstes > time.time() + 60:
        text = f"Nächstes Bild frühestens um {time.strftime('%H:%M', time.localtime(naechstes))}."
    else:
        text = "Alles frei – das nächste Bild kommt gleich."
    return text + (f" Zuletzt: {zuletzt}." if zuletzt else "")


def grafik_text() -> str:
    fremd = fremde_programme()
    if not fremd:
        return "Frei – kein anderes Programm über der Grenze ✅"
    return "Wartet: " + ", ".join(f"{n} ({_gb(mb)} GB)" for n, mb in fremd[:3])
