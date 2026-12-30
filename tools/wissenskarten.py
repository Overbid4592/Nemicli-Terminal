"""wissenskarten.py – kurze Karten zu Werkzeugen und Befehlen, die NemiCLI passend zur Nachricht dazulegt.

Die Karten entstehen aus der laufenden Anleitung (persona.base_prompt) und der Befehlsliste (commands.py) und
veralten so nicht. Gesucht wird von NemiCLI, nicht vom Modell: Suchworte je Werkzeug, bei Befehlen der getippte
Name. Eine Karte ersetzt keine Regel, sie ergänzt die Anleitung. Gilt für jedes Modell gleich.

Schalter: Config `wissenskarten` (Vorgabe aus), Seite „Wissenskarten“ im Controllcenter und in den Einstellungen.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

MAX_KARTEN = 3                  # Werkzeug-Karten je Nachricht
MAX_BEFEHLE = 2                 # Befehls-Karten je Nachricht
MINDEST = 3                     # so viele Punkte braucht ein Werkzeug
KURZ = 200                      # Zeichen für „wofür“
FELDER_MAX = 420                # Zeichen für die Felder
LANG = 1200                     # Zeichen der Beschreibung nach einem Fehlschlag
TEXT_MAX = 2000                 # Zeichen der Nachricht, die durchsucht werden

MARKE = "Karte „{}“ (von NemiCLI dazugelegt; nur nutzen, wenn sie zur Nachricht passt):"
MARKE_FEHLER = "Karte „{}“ (der letzte Aufruf schlug fehl – Felder vergleichen):"

# Suchworte in der Sprache des Nutzers. Ein Wort trifft Wortanfänge („kopier“ → „kopiere“), „=wort“ nur das ganze
# Wort; stehen mehrere Wörter in einem Eintrag, müssen alle vorkommen.
SUCHWORTE: dict[str, tuple[str, ...]] = {
    "netz_merken": ("merk wissensnetz", "schreib wissensnetz", "ins wissensnetz"),
    "netz_suchen": ("such wissensnetz", "steht wissensnetz", "schau wissensnetz"),
    "datei_lesen": ("lies datei", "lese datei", "datei lesen", "öffne lies", "inhalt datei", "steht datei",
                    "schau datei", "lies =txt", "lies =md", "lies =log", "zusammenfass datei"),
    "bild_ansehen": ("schau bild", "sieh bild", "siehst bild", "bild ansehen", "beschreib bild", "beschreib foto",
                     "schau foto", "schau screenshot", "screenshot ansehen", "erkenn bild"),
    "ordner_auflisten": ("ordner zeig", "ordner liegt", "ordner inhalt", "ordner auflist", "dateien ordner",
                         "ordner drin", "ordner schau", "was desktop", "liegt desktop", "schau desktop"),
    "dateien_suchen": ("such datei", "find datei", "wo datei", "dateien endung", "such =pdf", "find =pdf"),
    "inhalt_suchen": ("such text", "text dateien", "wort dateien", "steht welcher datei", "kommt vor dateien",
                      "durchsuch dateien"),
    "abfragen": ("prozess", "dienste", "autostart", "festplatte", "speicherplatz", "arbeitsspeicher", "registry",
                 "ereignisprotokoll", "läuft programm", "=hash", "=hashes", "sha256", "sha-256", "signatur", "prüfsumme",
                 "ports", "netzwerkverbindung"),
    "zeitplan_anzeigen": ("zeitplan", "geplante aufgaben", "aufgabenplanung"),
    "zeitplan": ("jeden tag", "täglich uhr", "jede woche", "jeden morgen", "jeden abend", "zeitplan"),
    "datei_schreiben": ("schreib datei", "erstell datei", "leg datei", "speicher datei", "neue datei",
                        "erstell =txt", "erstell =md", "speicher als"),
    "datei_bearbeiten": ("änder datei", "bearbeit datei", "ersetz datei", "ändere zeile", "füge datei",
                         "korrigier datei"),
    "ordner_erstellen": ("erstell ordner", "leg ordner", "neuen ordner", "neuer ordner", "mach ordner"),
    "pdf_erstellen": ("erstell =pdf", "mach =pdf", "als =pdf", "schreib =pdf", "=pdf erzeug"),
    "verschieben": ("verschieb", "umbenenn", "benenn um", "=pack ordner"),
    "datei_kopieren": ("kopier datei", "kopier ordner", "kopier nach", "kopie datei", "kopie ordner"),
    "oeffnen": ("öffne datei", "öffne ordner", "öffne bild", "mach auf datei", "öffne =pdf", "öffne dokument"),
    "loeschen": ("lösch datei", "lösch ordner", "entfern datei", "lösch bild"),
    "befehl": ("powershell", "terminalbefehl", "konsole ausführ", "befehl ausführ"),
    "theme_erstellen": ("theme erstell", "theme mach", "farbschema", "eigenes theme", "neues theme"),
    "code_ausfuehren": ("führ python", "berechne", "rechne aus", "sandbox"),
    "paket_installieren": ("installier paket", "pip install", "paket sandbox"),
    "updates_suchen": ("updates programm", "update programm", "programme aktuell", "winget", "aktualisier programm",
                       "such updates"),
    "updates_installieren": ("installier update", "installier updates"),
    "bildschirm_ansehen": ("schau bildschirm", "sieh bildschirm", "siehst bildschirm", "auf meinem bildschirm",
                           "bildschirmfoto"),
    "atelier_oeffnen": ("bild-werkstatt", "bildwerkstatt", "atelier"),
    "portraet_bewegen": ("beweg porträt", "beweg bild", "animier bild", "bild lebendig", "beweg dich"),
    "aufgaben": ("hintergrund aufgabe", "läuft hintergrund", "wie weit training", "wie weit serie",
                 "wie weit download"),
    "bild_bewerten": ("bild gefällt", "bild gefallen", "bild hässlich"),
    "tagesrueckblick": ("tagesrückblick", "rückblick tag"),
    "musik_machen": ("mach musik", "mach lied", "mach song", "schreib lied", "schreib song", "komponier",
                     "erstell lied", "erstell song", "erstell musik"),
    "musik_cover": ("cover lied", "cover song", "cover mach", "coverversion"),
    "charakter_zeigen": ("zeig charakter", "dein charakter", "charakter-datei"),
    "charakter_aendern": ("änder charakter", "änder aussehen", "neues outfit", "neue frisur"),
    "charakter_entwurf": ("zusammen wachsen", "charakter entwurf", "charakter vorschlag"),
    "backup_erstellen": ("mach backup", "erstell backup", "sicherung mach", "sicherung erstell", "backup =jetzt",
                         "volles backup"),
    "backup_liste": ("welche backups", "backups zeig", "backup prüf", "backup liste", "sicherungen zeig"),
    "chat_backup": ("chat sicher", "chats sicher", "chat backup"),
    "modell_schalter": ("grafikkarte leerlauf", "modell entlad"),
    "emoji_stufe": ("weniger emoji", "mehr emoji", "keine emoji", "weniger smiley", "mehr smiley"),
    "denkweise": ("denk länger", "denk weniger", "denk mehr", "immer nachdenken", "nicht nachdenken"),
    "menue_oeffnen": ("öffne menü", "zeig menü", "farben umstellen", "modell wechseln", "wechsel modell"),
}

# Wofür ein Werkzeug da ist, in einem Halbsatz; ohne Eintrag gilt der Anfang der Beschreibung
ZWECK: dict[str, str] = {
    "netz_merken": "hilfreiches Wissen für alle KIs festhalten", "netz_suchen": "in den gemeinsamen Notizen nachsehen",
    "datei_lesen": "eine Datei lesen", "bild_ansehen": "ein Bild oder einen Screenshot selbst ansehen",
    "ordner_auflisten": "zeigen, was in einem Ordner liegt", "dateien_suchen": "Dateien nach Namen oder Endung finden",
    "inhalt_suchen": "Text in Dateien finden",
    "abfragen": "am PC nachsehen, ohne etwas zu ändern: Prozesse, Dienste, Autostart, Laufwerke, Signatur, Hash …",
    "zeitplan_anzeigen": "geplante Aufträge zeigen", "zeitplan": "einen Auftrag zu festen Zeiten laufen lassen",
    "datei_schreiben": "eine Datei neu anlegen oder ganz ersetzen",
    "datei_bearbeiten": "eine Stelle in einer Datei ändern (vorher lesen)", "ordner_erstellen": "einen Ordner anlegen",
    "pdf_erstellen": "aus Text ein PDF machen", "verschieben": "Datei oder Ordner verschieben oder umbenennen",
    "datei_kopieren": "Datei oder Ordner kopieren", "oeffnen": "Datei oder Ordner mit dem Standardprogramm öffnen",
    "loeschen": "Datei oder Ordner löschen", "befehl": "einen PowerShell-Befehl ausführen, wenn kein Werkzeug passt",
    "theme_erstellen": "ein eigenes Farbschema entwerfen", "code_ausfuehren": "Python in der Sandbox rechnen lassen",
    "paket_installieren": "ein Python-Paket für die Sandbox holen",
    "updates_suchen": "nachsehen, welche Programme ein Update haben",
    "updates_installieren": "Programme aktualisieren, die der Nutzer genannt hat",
    "bildschirm_ansehen": "den Bildschirm des Nutzers ansehen", "atelier_oeffnen": "die Bild-Werkstatt öffnen",
    "portraet_bewegen": "ein gemaltes Porträt bewegen", "aufgaben": "Stand der Hintergrund-Aufgaben zeigen",
    "bild_bewerten": "merken, was dem Nutzer an einem Bild gefällt oder nicht",
    "tagesrueckblick": "ein Video aus den Bildern des Tages mit Erzähltext",
    "musik_machen": "einen neuen Song komponieren", "musik_cover": "einen vorhandenen Song in anderem Stil einspielen",
    "charakter_zeigen": "die eigene Charakter-Datei ansehen",
    "charakter_aendern": "Aussehen, Outfits oder Posen des eigenen Charakters ändern",
    "charakter_entwurf": "eine Änderung am eigenen Charakter vorschlagen; der Nutzer trägt sie ein",
    "backup_erstellen": "eine Sicherung anlegen", "backup_liste": "vorhandene Sicherungen zeigen oder prüfen",
    "chat_backup": "die Chats sichern", "modell_schalter": "einstellen, wann das lokale Modell die Grafikkarte räumt",
    "emoji_stufe": "einstellen, wie viele Emojis vorkommen", "denkweise": "einstellen, wann vor der Antwort nachgedacht wird",
    "menue_oeffnen": "dem Nutzer ein Auswahlmenü öffnen",
}

# Was oft zusammen gebraucht wird (Verweis „passt zu“)
GRUPPEN: tuple[tuple[str, ...], ...] = (
    ("dateien_suchen", "inhalt_suchen", "datei_lesen", "ordner_auflisten"),
    ("datei_lesen", "datei_bearbeiten", "datei_schreiben"),
    ("ordner_erstellen", "verschieben", "datei_kopieren", "loeschen"),
    ("datei_schreiben", "pdf_erstellen", "oeffnen"),
    ("zeitplan", "zeitplan_anzeigen"),
    ("updates_suchen", "updates_installieren"),
    ("code_ausfuehren", "paket_installieren"),
    ("musik_machen", "musik_cover"),
    ("backup_erstellen", "backup_liste", "chat_backup"),
    ("charakter_zeigen", "charakter_aendern", "charakter_entwurf"),
)

# Beispielwerte: ganze Aufrufe, wo die Pflichtfelder allein keinen brauchbaren ergeben, sonst je Feld
BEISPIELE: dict[str, dict] = {
    "abfragen": {"was": "hash", "pfad": "<Datei>"},
    "musik_machen": {"titel": "<Titel>", "stil": "acoustic pop, warm piano, female vocals",
                     "text": "[Verse]\n<Zeilen>\n[Chorus]\n<Zeilen>"},
    "musik_cover": {"vorlage": "letzter", "stil": "jazz, soft drums"},
    "tagesrueckblick": {"text": "<Erzähltext über den Tag>"},
    "ordner_auflisten": {"pfad": "<Ordner>"},
    "dateien_suchen": {"muster": "*.pdf", "pfad": "<Ordner>"},
    "inhalt_suchen": {"muster": "<gesuchter Text>", "pfad": "<Ordner>"},
    "datei_bearbeiten": {"pfad": "<Datei>", "suchen": "<alter Text, genau>", "ersetzen": "<neuer Text>"},
    "ordner_erstellen": {"pfad": "<neuer Ordner>"},
    "pdf_erstellen": {"pfad": "<Datei>.pdf", "inhalt": "# Titel\nText"},
    "befehl": {"befehl": "<PowerShell-Befehl>"},
    "code_ausfuehren": {"code": "print(2 + 3)"},
    "zeitplan": {"aktion": "anlegen", "name": "<Name>", "wann": "täglich 08:00", "auftrag": "<was zu tun ist>"},
    "backup_erstellen": {"art": "teil"},
    "emoji_stufe": {"stufe": "low"},
    "denkweise": {"stufe": "auto"},
    "menue_oeffnen": {"befehl": "/theme"},
    "charakter_aendern": {"outfits": {"<Name>": "<Beschreibung>"}},
    "charakter_entwurf": {"dazu": ["<neue Zeile>"]},
    "portraet_bewegen": {"bild": "kugel", "ablauf": "lebendig"},
    "bild_bewerten": {"warum": "<Worte des Nutzers>", "urteil": "gut"},
    "updates_installieren": {"ids": ["<Id aus updates_suchen>"]},
    "paket_installieren": {"pakete": ["<Paketname>"]},
    "theme_erstellen": {"name": "mitternacht", "label": "Blau / Gold", "brand": "#8b7cff", "accent": "#ffd166"},
}
FELD_BEISPIEL = {"pfad": "<voller Pfad>", "inhalt": "<Text>", "von": "<alter Pfad>", "nach": "<neuer Pfad>"}


@dataclass(frozen=True)
class Karte:
    art: str                            # "werkzeug" | "befehl"
    name: str
    wofuer: str
    felder: str = ""
    beispiel: str = ""
    passt_zu: tuple[str, ...] = ()
    fragt: bool = False                 # der Nutzer bestätigt vorher
    lang: str = ""                      # ganze Beschreibung

    def text(self) -> str:
        zeilen = [MARKE.format(self.name), f"- wofür: {self.wofuer}"]
        if self.felder:
            zeilen.append(f"- {'Felder' if self.art == 'werkzeug' else 'Eingabe'}: {self.felder}")
        if self.beispiel:
            zeilen.append(f"- Beispiel (<…> ersetzen): {self.beispiel}")
        if self.fragt:
            zeilen.append("- der Nutzer bestätigt vorher")
        if self.passt_zu:
            zeilen.append("- passt zu: " + ", ".join(self.passt_zu))
        return "\n".join(zeilen)

    def text_fehler(self) -> str:
        zeilen = [MARKE_FEHLER.format(self.name), _kuerzen(self.lang or self.wofuer, LANG)]
        if self.beispiel:
            zeilen.append(f"Beispiel (<…> ersetzen): {self.beispiel}")
        return "\n".join(zeilen)


def an() -> bool:
    try:
        import config
        return bool(config.load().get("wissenskarten", False))
    except Exception:
        return False


# --- Karten bauen -------------------------------------------------------------------------------------------

def _kuerzen(text: str, n: int) -> str:
    text = " ".join(text.split())
    if len(text) <= n:
        return text
    return text[:n].rsplit(" ", 1)[0].rstrip(" ,;:–—-") + " …"


def _verwandt(name: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(w for g in GRUPPEN if name in g for w in g if w != name))


def _beispiel(name: str, felder: list[str]) -> str:
    werte = BEISPIELE.get(name) or {f: FELD_BEISPIEL.get(f, f"<{f}>") for f in felder}
    return json.dumps({"tool": name, **werte}, ensure_ascii=False)


def _werkzeug_karte(name: str, beschreibung: str, aktion: dict) -> Karte:
    rest = " ".join(beschreibung.split()).removeprefix(f"- {name}").strip()
    m = re.match(r"Felder(?: \([^)]*\))?:\s*(.*)", rest)
    felder = m.group(1) if m else ""
    return Karte("werkzeug", name, ZWECK.get(name) or _kuerzen(rest, KURZ), _kuerzen(felder, FELDER_MAX),
                 _beispiel(name, list(aktion.get("felder", []))), _verwandt(name), bool(aktion.get("confirm")), rest)


_gebaut: tuple[str, dict[str, Karte]] | None = None     # (Anleitung, Karten daraus)


def werkzeug_karten() -> dict[str, Karte]:
    """Karten aller Werkzeuge, die in der aktuellen Anleitung beschrieben sind."""
    global _gebaut
    import actions
    import persona
    basis = persona.base_prompt()
    if _gebaut is not None and _gebaut[0] == basis:
        return _gebaut[1]
    karten: dict[str, Karte] = {}
    block: list[str] = []
    for zeile in [*basis.splitlines(), ""]:
        if block and zeile.strip() and zeile[0].isspace():
            block.append(zeile)
            continue
        if block:
            name = re.match(r"- ([a-z_]+)", block[0]).group(1)
            karten.setdefault(name, _werkzeug_karte(name, "\n".join(block), actions.ACTIONS[name]))
            block = []
        m = re.match(r"- ([a-z_]+)(?:\s|$)", zeile)
        if m and m.group(1) in actions.ACTIONS:
            block = [zeile]
    _gebaut = (basis, karten)
    return karten


def befehls_karte(name: str) -> Karte | None:
    """Karte zu einem Slash-Befehl; None für unbekannte und für Befehle, die nur den Nutzer angehen."""
    import commands
    name = commands.ALIASSE.get(name.lower(), name.lower())
    if name in commands.NUR_NUTZER:
        return None
    c = next((c for c in commands.COMMAND_LIST if c.name == name), None)
    if c is None:
        return None
    return Karte("befehl", c.name, _kuerzen(c.short, KURZ), _kuerzen(c.usage, KURZ) + " · tippt der Nutzer selbst",
                 lang=c.help_text)


# --- Suchen -------------------------------------------------------------------------------------------------

def _falten(text: str) -> str:
    text = text.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    return text


def _trifft(eintrag: str, worte: set[str]) -> bool:
    for w in _falten(eintrag).split():
        if w.startswith("="):
            if w[1:] not in worte:
                return False
        elif not any(x.startswith(w) for x in worte):
            return False
    return True


def _worte(text: str) -> set[str]:
    """Wörter der Nachricht; bei „a-b“ und „datei.pdf“ auch die Teile."""
    ganz = set(re.findall(r"\w+(?:[-.]\w+)*", _falten(text)))
    return ganz | {t for w in ganz for t in re.split(r"[-.]", w) if t}


def _bewertet(text: str) -> list[tuple[int, str]]:
    worte = _worte(text[:TEXT_MAX])
    raus = []
    for name, eintraege in SUCHWORTE.items():
        punkte = [2 + len(e.split()) for e in eintraege if _trifft(e, worte)]
        if punkte:
            raus.append((max(punkte) + len(punkte) - 1, name))
    return sorted(raus, key=lambda p: -p[0])            # gleiche Punkte: Reihenfolge der Liste


def finden(text: str, ohne_themen: tuple | list = ()) -> list[Karte]:
    """Karten zu einer Nachricht. `ohne_themen`: Themen, deren ganze Anleitung ohnehin mitkommt."""
    import persona
    raus = []
    karten = werkzeug_karten()
    for punkte, name in _bewertet(text):
        if punkte < MINDEST or len(raus) >= MAX_KARTEN:
            break
        if name in karten and not (ohne_themen and persona.thema_fuer_werkzeug(name) in ohne_themen):
            raus.append(karten[name])
    # „/wort“ am Anfang oder nach einem Leerzeichen; Pfade wie /usr/bin zählen nicht
    befehle = re.findall(r"(?<![\w/.:\\])(/[a-zäöüß]+)(?![\w/\\.]*[/\\])", text[:TEXT_MAX].lower())
    gefunden = [k for b in dict.fromkeys(befehle) if (k := befehls_karte(b))]
    return raus + list(dict.fromkeys(gefunden))[:MAX_BEFEHLE]


_FEHLSCHLAG = re.compile(r"(?m)^Ergebnis von '(\w+)' \(fehlgeschlagen")
_zuletzt: list[str] = []


def zuletzt() -> list[str]:
    """Namen der zuletzt dazugelegten Karten (für die Anzeige)."""
    return list(_zuletzt)


def teile(text: str, ohne_themen: tuple | list = ()) -> list[str]:
    """Fertige Karten-Texte: zu einer Nachricht die passenden, zu Werkzeug-Ergebnissen die der fehlgeschlagenen
    Werkzeuge. Der übrige Inhalt eines Ergebnisses löst nie Karten aus. Leer, wenn der Schalter aus ist."""
    if not text or not an():
        return []
    try:
        if text.lstrip().startswith("Ergebnis von '"):
            alle = werkzeug_karten()
            karten = [alle[n] for n in dict.fromkeys(_FEHLSCHLAG.findall(text)) if n in alle
                      and f"werkzeug:{n}" not in ohne_themen][:MAX_KARTEN]
            raus = [k.text_fehler() for k in karten]
        else:
            karten = finden(text, ohne_themen)
            raus = [k.text() for k in karten]
        if karten:
            _zuletzt[:] = [k.name for k in karten]
        return raus
    except Exception as exc:                    # Karten sind eine Zugabe: die Nachricht geht immer hinaus
        try:
            import debugbericht
            debugbericht.ereignis(f"Wissenskarten übersprungen: {type(exc).__name__}: {exc}", speicher=False)
        except Exception:
            pass
        return []
