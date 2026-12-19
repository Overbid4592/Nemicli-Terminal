"""vertrauen.py – Freigaben: Harmloses, das nichts Fremdes verändert, läuft nach „Immer ja“ ohne Rückfrage.

Bei jeder Frage in einem dieser Bereiche wählt der Nutzer Ja · Immer ja, nicht mehr fragen · Nein. Was er freigegeben
hat, sieht und ändert er im Controllcenter unter „Freigaben“.

Grenzen, auch nach „Immer ja“: nur der Arbeitsmodus „Normal“, nur im Vordergrund, nur neue Ziele, nur Dokumente und
Medien (Positivliste), keine System-, Programm-, Autostart-, Punkt- und Netzwerk-Ordner, nicht im Daten-Ordner, nicht
nach Inhalt aus dem Netz. Weiterschreiben gilt nur für Textdateien, die die KI in dieser Sitzung selbst neu angelegt hat
und die seitdem niemand sonst geändert hat (Prüfsumme). Löschen, Verschieben, Überschreiben und Befehle gehören nie dazu.
Der Stand liegt in der Konfiguration; die KI hat kein Werkzeug dafür.
"""
from __future__ import annotations

import hashlib
import time
from pathlib import Path

SCHLUESSEL = "vertrauen"
MAX_KOPIE = 2 * 1024 ** 3       # größere Kopien fragen
IMMER = ("immer", "Immer ja, nicht mehr fragen")
ALLEIN, FRAGT = "✅ Darf sie allein", "❓ Fragt dich jedes Mal"
FELD = "freigabe_"              # Schalter im Controllcenter: freigabe_<bereich>

BEREICHE: dict[str, tuple[str, str]] = {          # Schlüssel → (Werkzeuge, Titel)
    "dateien": ("datei_schreiben datei_bearbeiten", "Neue Textdateien anlegen und daran weiterschreiben"),
    "ordner": ("ordner_erstellen", "Neue Ordner anlegen"),
    "kopien": ("datei_kopieren", "Dateien kopieren"),
    "pdf": ("pdf_erstellen", "PDFs erstellen"),
    "sicherungen": ("backup_erstellen chat_backup", "Sicherungen machen"),
}
_VON_TOOL = {t: k for k, (tools, _titel) in BEREICHE.items() for t in tools.split()}
SITZUNG: set[str] = set()       # Werkzeuge, die der Nutzer nur bis zum Beenden freigegeben hat (main.AUTO_ALLOW)

TEXTE = frozenset({".txt", ".md", ".csv", ".srt"})
ENDUNGEN = TEXTE | {".pdf", ".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp", ".png", ".jpg", ".jpeg", ".webp",
                    ".gif", ".bmp", ".mp3", ".wav", ".flac", ".ogg", ".m4a", ".mp4", ".mkv", ".webm"}
# Textdateien, die andere Programme als Anweisung lesen
_STEUERNDE_NAMEN = frozenset({"claude.md", "agents.md", "gemini.md", "skill.md", "copilot-instructions.md",
                              "cmakelists.txt", "constraints.txt"})
_TABU = frozenset({"appdata", "programdata", "program files", "program files (x86)", "windows", "startup", "autostart",
                   "system volume information", "$recycle.bin"})
_EIGENE: dict[Path, str] = {}   # in dieser Sitzung neu angelegte Dateien → Prüfsumme nach dem letzten Schreiben der KI
_WOLKE = ("onedrive", "dropbox", "google drive", "googledrive", "icloud", "nextcloud")


# --- Stand -------------------------------------------------------------------
def stand() -> dict[str, dict]:
    """{"<bereich>": {"frei": bool, "seit": "JJJJ-MM-TT"}}"""
    import config
    roh = config.load().get(SCHLUESSEL)
    roh = roh if isinstance(roh, dict) and roh.get("an") is not False else {}      # „an“: früherer Hauptschalter
    aus: dict = {}
    for k in BEREICHE:
        e = roh.get(k) if isinstance(roh.get(k), dict) else {}
        aus[k] = {"frei": e.get("frei") is True, "seit": str(e.get("seit") or "")}
    return aus


def setzen(bereich_: str, frei: bool) -> bool:
    """Freigabe geben oder nehmen – nur auf Wahl des Nutzers. False, wenn die Konfiguration gesperrt ist."""
    import config
    if stand()[bereich_]["frei"] == bool(frei):
        return True

    def fn(daten: dict) -> None:
        alt = daten.get(SCHLUESSEL)
        neu = {k: v for k, v in alt.items() if k in BEREICHE} if isinstance(alt, dict) and alt.get("an") is not False else {}
        neu[bereich_] = {"frei": True, "seit": time.strftime("%Y-%m-%d")} if frei else {"frei": False}
        daten[SCHLUESSEL] = neu
    if config.aendern(fn) is False:
        return False
    import protokoll
    protokoll.schreibe("vertrauen", f"{titel(bereich_)}: {'ohne Rückfrage' if frei else 'fragt wieder'}", "success",
                       veraendernd=True, wer="Nutzer")
    return True


def titel(bereich_: str) -> str:
    return BEREICHE[bereich_][1]


# --- Grenzen -----------------------------------------------------------------
def eigene_merken(pfad) -> None:
    """Nach dem Schreiben einer Datei, die die KI selbst neu angelegt hat."""
    try:
        p = Path(pfad).resolve()
        _EIGENE[p] = _pruefsumme(p)
    except (OSError, ValueError):
        pass


def ist_eigene(pfad) -> bool:
    """Von der KI in dieser Sitzung neu angelegt und seitdem von niemandem sonst geändert?"""
    try:
        p = Path(pfad).resolve()
        return p in _EIGENE and _EIGENE[p] == _pruefsumme(p)
    except (OSError, ValueError):
        return False


def _pruefsumme(p: Path) -> str:
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _ziel_ok(p: Path) -> bool:
    """Ein neuer Ort, an dem die KI ohne Frage etwas anlegen darf."""
    return _ort_ok(p) and not p.exists()


def _ort_ok(p: Path) -> bool:
    teile = [t.casefold() for t in p.parts[1:]]
    if not teile or str(p).startswith("\\\\") or _netzlaufwerk(p):
        return False
    if any(t in _TABU or t.startswith(".") or "{" in t for t in teile):        # {…}: Ordner mit Shell-Kennung
        return False
    import paths
    for tabu in (paths.DATEN, paths.INSTALL):        # im Daten-Ordner entscheidet sicherheit.arbeitsbereich
        if p.is_relative_to(Path(tabu).resolve()):
            return False
    return True


def _netzlaufwerk(p: Path) -> bool:
    import ctypes
    try:
        return ctypes.windll.kernel32.GetDriveTypeW(p.anchor) not in (2, 3)      # 2 Wechselträger, 3 fest
    except (AttributeError, OSError):
        return True


def _name_ok(p: Path, endungen) -> bool:
    name = p.name.casefold()
    return p.suffix.casefold() in endungen and name not in _STEUERNDE_NAMEN and not name.startswith("requirements")


def _datei_ok(p: Path, endungen) -> bool:
    return _name_ok(p, endungen) and _ziel_ok(p)


def _alle(pfad, pruefe) -> bool:
    import actions
    orte = actions._kandidaten(str(pfad or ""))
    return bool(orte) and all(pruefe(p) for p in orte) and actions._guard(str(pfad)) is None


def _kopie_ok(act: dict) -> bool:
    import actions
    von, nach = str(act.get("von") or ""), str(act.get("nach") or "")
    quellen = actions._kandidaten(von)
    if not nach or not quellen or len(quellen) != 1 or not quellen[0].is_file() or actions._read_guard(von):
        return False
    quelle = quellen[0]
    endung = quelle.suffix.casefold()
    if endung not in ENDUNGEN or quelle.stat().st_size > MAX_KOPIE:
        return False

    def ziel_ok(p: Path) -> bool:
        p = p / quelle.name if p.is_dir() else p
        return (p.suffix.casefold() == endung and _datei_ok(p, ENDUNGEN)
                and not any(w in t.casefold() for t in p.parts for w in _WOLKE))     # Wolke: trägt nach draußen
    return _alle(nach, ziel_ok)


def bereich(act: dict) -> str | None:
    """Der Bereich, zu dem diese Aktion gehört – None, wenn sie außerhalb der Grenzen liegt und immer fragt."""
    k = _VON_TOOL.get(str(act.get("tool") or ""))
    if k is None:
        return None
    try:
        import actions
        import modes
        import sicherheit
        if (modes.current() != "normal" or sicherheit.vordergrund_grund() or actions.web_tainted()
                or actions.fremd_grund(act) or modes._ausserhalb_projekt(act) is not None
                or sicherheit.steuerdatei_grund(act) or sicherheit.stufe(act) == sicherheit.RISKANT):
            return None
        if act.get("tool") == "datei_schreiben":
            ok = _alle(act.get("pfad"), lambda p: _datei_ok(p, TEXTE))
        elif act.get("tool") == "datei_bearbeiten":
            ok = _alle(act.get("pfad"), lambda p: _name_ok(p, TEXTE) and _ort_ok(p) and ist_eigene(p))
        elif k == "ordner":
            ok = _alle(act.get("pfad"), _ziel_ok)
        elif k == "pdf":
            roh = str(act.get("pfad") or act.get("datei") or "")
            ok = bool(roh) and _alle(actions._pdf_target(roh), lambda p: _datei_ok(p, {".pdf"}))
        elif k == "kopien":
            ok = _kopie_ok(act)
        else:                                   # „auto“ ersetzt die vorige Sicherung, „modelle“ wird sehr groß
            ok = act.get("tool") == "chat_backup" or (
                str(act.get("art") or "").strip().lower() in ("teil", "voll") and not act.get("modelle"))
        return k if ok else None
    except Exception:
        return None


# --- Für die Freigabe --------------------------------------------------------
def darf(act: dict) -> bool:
    k = bereich(act)
    return k is not None and stand()[k]["frei"]


# --- Anzeige -----------------------------------------------------------------
def stand_text(bereich_: str) -> str:
    e = stand()[bereich_]
    if not e["frei"]:
        return FRAGT
    seit = ".".join(reversed(e["seit"].split("-")))
    return ALLEIN + (f", seit {seit}" if seit else "")


def prompt_hinweis() -> str:
    s = stand()
    frei = [titel(k) for k in BEREICHE if s[k]["frei"]]
    if not frei:
        return ""
    return ("\n\n# Freigaben ✅\nDer Nutzer lässt dich das ohne Rückfrage machen: " + " · ".join(frei) + ". Es gilt nur "
            "für Neues (nie überschreiben), für Dokumente und Medien und nicht nach Inhalt aus dem Netz; weiterschreiben "
            "(datei_bearbeiten) nur an Textdateien, die du in dieser Sitzung selbst angelegt hast – sonst kommt "
            "die Frage wie immer. Sag ihm kurz, was du wo angelegt hast. Geben und nehmen kann es nur er.\n")
