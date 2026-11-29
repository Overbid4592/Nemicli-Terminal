"""
coding.py - Coding-Assistent: führt die KI bei Programmieraufgaben auf einem festen Weg.

Kein eigenes Modell. Das Programm hält Auftrag und Todo-Liste im Projekt
(`<Projekt>/.nemicli/`), zeigt sie an und legt sie der KI bei jeder Runde im
System-Prompt vor. So driftet das Ziel nicht weg, auch wenn der Verlauf lang wird.

Status eines Punktes:
    offen       🔴  noch nicht fertig
    frage       🟠  wartet auf eine Antwort des Nutzers
    fertig      🟢  geprüft – setzt NUR das Programm
    gestrichen  ⚪  vom Nutzer freigegeben weggelassen

Grün entsteht auf genau zwei Wegen: der Prüfbefehl des Punktes läuft mit
Exitcode 0 (und enthält ggf. den erwarteten Text), oder der Nutzer bestätigt
das Prüfkriterium selbst. Die KI kann einen Punkt nicht als fertig setzen.

Eingeschaltet wird per Werkzeug `coding_start` (die KI bei jeder Coding-Aufgabe)
oder `/code`. Aus nur durch den Nutzer: `/codeend` oder eine klare Ansage.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path

import config

ABLAGE = ".nemicli"
WERKSTATT = ("tests", "probe", "cache")    # in der Ablage: Tests, Prüfskripte und Python-Cache der KI
FREIGABE_SCHALTER = "coding_freigabe"       # nemicli.config.json: "frei" (Vorgabe) | "vorsicht"
TODO_JSON = "todo.json"
TODO_MD = "Todo.md"
AUFTRAG_MD = "Auftrag.md"
MEMORY_MD = "memory.md"

OFFEN, FRAGE, FERTIG, GESTRICHEN = "offen", "frage", "fertig", "gestrichen"
ZEICHEN = {OFFEN: "🔴", FRAGE: "🟠", FERTIG: "🟢", GESTRICHEN: "⚪"}

# Aktionen von `todo`, die der Nutzer immer selbst freigibt (in jedem Modus):
# die Liste festlegen, ein abgesegnetes Kriterium ändern, einen Punkt streichen.
_NUTZER_ENTSCHEIDET = {"anlegen", "aendern", "streichen"}

_ENDE_ANSAGE = re.compile(
    r"\b(coding|coding[- ]?assistent(?:in)?|coding[- ]?modus)\s+(aus|beenden|stopp|stop|ende)\b"
    r"|\b(beende|stopp|stoppe)\s+(den\s+)?coding",
    re.IGNORECASE)


# ---------------------------------------------------------------------------
# Zustand (in der Config, damit er einen Neustart überlebt)
# ---------------------------------------------------------------------------

def _zustand() -> dict:
    z = config.load().get("coding")
    return z if isinstance(z, dict) else {}


def aktiv() -> bool:
    return bool(_zustand().get("aktiv"))


def projekt() -> Path | None:
    roh = str(_zustand().get("projekt") or "").strip()
    return Path(roh) if roh and aktiv() else None


def arbeitsordner() -> Path | None:
    """Projektordner für `befehl`, sobald es ihn gibt."""
    p = projekt()
    return p if p is not None and p.is_dir() else None


def ablage(p: Path | None = None) -> Path | None:
    p = p or projekt()
    return (p / ABLAGE) if p else None


def frei() -> bool:
    """Coding-Freigabe „frei“: Im Projekt arbeitet die KI ohne Rückfrage und ohne feste Schrittgrenze – nur die
    Rote Liste (sicherheit.coding_grund) fragt. Eigener Schalter, unabhängig vom Arbeitsmodus; das Projekt selbst
    gibt der Nutzer beim Start frei. „vorsicht“: wie der Arbeitsmodus."""
    return aktiv() and str(config.load().get(FREIGABE_SCHALTER) or "frei").lower() != "vorsicht"


def werkstatt(p: Path | None = None) -> Path | None:
    """Werkstatt der KI im Projekt (.nemicli/): tests/, probe/ und cache/ – legt sie an, sobald es das Projekt gibt."""
    a = ablage(p)
    if a is None or not a.parent.is_dir():
        return None
    for name in WERKSTATT:
        try:
            (a / name).mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
    return a


def befehl_umgebung() -> dict[str, str]:
    """Zusätze für die Umgebung von `befehl` im Projekt: der Python-Cache liegt in der Werkstatt, nicht im Projekt."""
    a = werkstatt()
    return {"PYTHONPYCACHEPREFIX": str(a / "cache")} if a is not None else {}


def _sammelordner() -> list[Path]:
    """Desktop, Benutzerprofil & Co.: Sammelbecken, keine Projekte. Ein Ordner darin schon."""
    heim = Path.home()
    orte = [Path(p) for p in (os.environ.get("USERPROFILE"), os.environ.get("HOME")) if p]
    orte.append(heim)
    orte += [heim / name for name in ("Desktop", "Downloads", "Dokumente", "Documents", "Bilder",
                                      "Pictures", "Musik", "Music", "Videos", "OneDrive")]
    raus = []
    for p in orte:
        try:
            raus.append(p.resolve())
        except Exception:
            pass
    return raus


def _netzpfad(roh: str) -> bool:
    """Freigabe eines anderen Rechners oder Gerätepfad (actions.pfad_vorpruefen)? Schon resolve() darauf schickt
    die Windows-Anmeldung an diesen Rechner."""
    try:
        import actions
        return actions.pfad_vorpruefen(roh) is not None
    except ImportError:
        return roh.strip().strip("\"'").replace("/", "\\").startswith(("\\\\", "\\??\\"))


def drin(kandidat: str | os.PathLike) -> bool:
    """Liegt der Pfad im Projekt (oder ist er es)? Ohne aktiven Assistenten immer ja."""
    p = projekt()
    if p is None:
        return True
    if _netzpfad(str(kandidat)):
        return False
    try:
        k = Path(os.path.expandvars(str(kandidat))).expanduser().resolve()
        p = p.resolve()
    except Exception:
        return False
    return k == p or p in k.parents


def pruefe_projekt(ziel: str) -> tuple[Path | None, str]:
    """Taugt der Ordner als Projekt? Er muss noch nicht existieren."""
    if not str(ziel or "").strip():
        return None, "Kein Projektordner angegeben (Feld `projekt`)."
    if _netzpfad(str(ziel)):
        return None, "Ein Projekt liegt auf diesem Rechner (C:\\…) – keine Freigabe eines anderen Rechners."
    try:
        p = Path(os.path.expandvars(str(ziel))).expanduser().resolve()
    except Exception as e:
        return None, f"Mit diesem Pfad kann ich nichts anfangen: {e}"
    if p.parent == p:
        return None, "Ein ganzes Laufwerk ist kein Projekt. Nimm einen Ordner darin."
    if p.exists() and not p.is_dir():
        return None, f"Das ist eine Datei, kein Ordner: {p}"
    if p in _sammelordner():
        return None, (f"'{p.name}' ist ein Sammelordner, kein Projekt. "
                      f"Nimm einen Ordner darin, z.B. {p / 'MeinProjekt'}.")
    return p, ""


def starten(ziel: str, aufgabe: str = "") -> dict:
    """Schaltet den Assistenten an. {projekt, neu, liste} – oder ValueError."""
    p, fehler = pruefe_projekt(ziel)
    if p is None:
        raise ValueError(fehler)
    vorher = projekt()
    config.update(coding={"aktiv": True, "projekt": str(p),
                          "aufgabe": aufgabe.strip() or _zustand().get("aufgabe", ""),
                          "seit": datetime.now().isoformat(timespec="seconds")})
    return {"projekt": p, "neu": vorher != p, "liste": laden(p)}


def beenden() -> Path | None:
    """Schaltet ab. Die Ablage im Projekt bleibt liegen."""
    alt = projekt()
    config.update(coding={})
    return alt


def ist_ende_ansage(text: str) -> bool:
    return bool(_ENDE_ANSAGE.search(text or ""))


def memory_anhaengen(text: str, ueberschrift: str = "") -> Path | None:
    """Datierter Eintrag in `.nemicli/memory.md` – Wissen, das nur dieses Projekt betrifft."""
    a = ablage()
    if a is None or not str(text or "").strip():
        return None
    a.mkdir(parents=True, exist_ok=True)
    ziel = a / MEMORY_MD
    if not ziel.exists():
        ziel.write_text("# Projekt-Gedächtnis\n\nEntscheidungen und Fallstricke dieses Projekts.\n",
                        encoding="utf-8")
    kopf = f"\n## {datetime.now().strftime('%d.%m.%Y, %H:%M')}"
    if ueberschrift.strip():
        kopf += f" — {ueberschrift.strip()}"
    with open(ziel, "a", encoding="utf-8") as f:
        f.write(f"{kopf}\n\n{str(text).strip()}\n")
    return ziel


# ---------------------------------------------------------------------------
# Todo-Liste
# ---------------------------------------------------------------------------

def laden(p: Path | None = None) -> dict | None:
    a = ablage(p)
    if a is None:
        return None
    try:
        daten = json.loads((a / TODO_JSON).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return daten if isinstance(daten, dict) and isinstance(daten.get("punkte"), list) else None


def _speichern(daten: dict) -> None:
    a = ablage()
    if a is None:
        raise ValueError("Der Coding-Assistent ist nicht an.")
    a.mkdir(parents=True, exist_ok=True)
    from atomar import text_schreiben                  # halb geschrieben hieße: Liste weg
    text_schreiben(a / TODO_JSON, json.dumps(daten, ensure_ascii=False, indent=2))
    text_schreiben(a / TODO_MD, _todo_markdown(daten))
    text_schreiben(a / AUFTRAG_MD, _auftrag_markdown(daten))


def _liste(wert) -> list[str]:
    if isinstance(wert, str):
        wert = [z for z in wert.splitlines()]
    if not isinstance(wert, list):
        return []
    return [str(z).strip().lstrip("-• ").strip() for z in wert if str(z).strip()]


def _punkt(roh, nr: int) -> dict:
    if isinstance(roh, str):
        roh = {"text": roh}
    if not isinstance(roh, dict):
        raise ValueError(f"Punkt {nr}: erwartet ein Objekt mit text und pruefung.")
    text = str(roh.get("text") or "").strip()
    pruefung = str(roh.get("pruefung") or "").strip()
    if not text:
        raise ValueError(f"Punkt {nr}: `text` fehlt.")
    if not pruefung:
        raise ValueError(f"Punkt {nr} ('{text}'): `pruefung` fehlt – woran erkennt man, "
                         "dass er erfüllt ist?")
    return {"nr": nr, "text": text, "pruefung": pruefung,
            "befehl": str(roh.get("befehl") or "").strip(),
            "erwartet": str(roh.get("erwartet") or "").strip(),
            "seite": str(roh.get("seite") or "").strip(),
            "status": OFFEN, "frage": "", "notiz": "", "geprueft": ""}


_NUR_DA = re.compile(r"test-path\s+(\"[^\"]*\"|'[^']*'|\S+)", re.I)
_RAHMEN = re.compile(r"\"[^\"]*\"|'[^']*'|\b(if|else|exit\s+\d+)\b|-(and|or|not)\b|[(){};!]", re.I)


_GROESSE = re.compile(r"\(\s*get-item\s+(\"[^\"]*\"|'[^']*'|[^)\s]+)\s*\)\.length\b", re.I)
_VERGLEICH = re.compile(r"-(gt|ge|lt|le|eq|ne)\b|\b\d+(\.\d+)?\s*(kb|mb)?\b", re.I)


def nur_vorhanden(befehl: str) -> bool:
    """Prüft der Befehl nur, ob Dateien da sind – Test-Path, auch mit Dateigröße, ohne sonst etwas?"""
    befehl = befehl or ""
    if not (_NUR_DA.search(befehl) or _GROESSE.search(befehl)):
        return False
    rest = _RAHMEN.sub(" ", _GROESSE.sub(" ", _NUR_DA.sub(" ", befehl)))
    return not _VERGLEICH.sub(" ", rest).strip()


def _schwache(daten: dict) -> list[int]:
    """Punkte, deren einzige Prüfung „Datei vorhanden“ ist."""
    return [p["nr"] for p in daten["punkte"] if not p.get("seite") and nur_vorhanden(p["befehl"])]


def _offen_text(daten: dict) -> str:
    """„Noch offen: …“ – bearbeitete, aber ungeprüfte Punkte zuerst."""
    offen = [p for p in daten["punkte"] if p["status"] in (OFFEN, FRAGE)]
    if not offen:
        return "Alle Punkte geprüft."
    liegen = [p["nr"] for p in offen if p.get("bearbeitet") and p["nr"] != daten.get("aktuell")]
    z = "Noch offen: " + ", ".join(str(p["nr"]) for p in offen) + "."
    if liegen:
        z += (f" ⚠ Schon bearbeitet, aber nie geprüft: {', '.join(map(str, liegen))} – "
              "todo \"pruefen\", sonst bleibt der Punkt rot.")
    return z


def neue_liste(a: dict) -> dict:
    """Aus den Feldern von `todo anlegen` eine Liste bauen (ohne zu speichern)."""
    ziel = str(a.get("ziel") or "").strip()
    if not ziel:
        raise ValueError("`ziel` fehlt – was soll am Ende da sein?")
    roh = a.get("punkte")
    if not isinstance(roh, list) or not roh:
        raise ValueError("`punkte` fehlt – eine Liste aus {text, pruefung, befehl}.")
    return {"ziel": ziel, "muss": _liste(a.get("muss")), "nicht": _liste(a.get("nicht")),
            "recherche": str(a.get("recherche") or "").strip(),
            "punkte": [_punkt(r, i) for i, r in enumerate(roh, 1)],
            "aktuell": None,
            "angelegt": datetime.now().isoformat(timespec="seconds")}


def _finde(daten: dict, nr) -> dict:
    try:
        n = int(nr)
    except (TypeError, ValueError):
        raise ValueError("`nr` fehlt oder ist keine Zahl.")
    for p in daten["punkte"]:
        if p["nr"] == n:
            return p
    raise ValueError(f"Punkt {n} gibt es nicht.")


def _brauche_liste() -> dict:
    if not aktiv():
        raise ValueError("Der Coding-Assistent ist nicht an. Erst coding_start.")
    daten = laden()
    if daten is None:
        raise ValueError("Es gibt noch keine Todo-Liste. Erst todo mit aktion \"anlegen\".")
    return daten


def zaehlen(daten: dict) -> tuple[int, int]:
    """(geprüft, gesamt) – gestrichene zählen nicht mit."""
    punkte = [p for p in daten["punkte"] if p["status"] != GESTRICHEN]
    return sum(p["status"] == FERTIG for p in punkte), len(punkte)


def marke() -> tuple | None:
    """Fortschritt der Liste (Punkt in Arbeit, Anzahl geprüft) – ändert er sich,
    beginnt die Schrittbremse der Agent-Schleife neu."""
    if not aktiv():
        return None
    daten = laden()
    if daten is None:
        return ("ohne Liste",)
    return (daten.get("aktuell"), zaehlen(daten)[0])


def fertig(daten: dict) -> bool:
    gepr, gesamt = zaehlen(daten)
    return gesamt > 0 and gepr == gesamt


def braucht_bestaetigung(a: dict) -> bool:
    """Für actions.needs_confirm: diese `todo`-Aktionen entscheidet der Nutzer."""
    aktion = str(a.get("aktion") or "").lower()
    if aktion in _NUTZER_ENTSCHEIDET:
        return True
    if aktion == "pruefen":
        # mit Prüfbefehl wie `befehl` (auch zusammen mit Seite); nur Seite: liest bloß (wie seite_ansehen);
        # ohne beides urteilt der Nutzer
        return bool(pruefbefehl(a)) or not pruefseite(a)
    return False


def pruefseite(a: dict) -> str:
    """Die Seite des Punktes, die `todo pruefen` lädt – sonst ''."""
    if a.get("tool", "todo") != "todo" or str(a.get("aktion") or "").lower() != "pruefen":
        return ""
    try:
        return _finde(_brauche_liste(), a.get("nr")).get("seite", "")
    except ValueError:
        return ""


def seite_pruefen(seite: str) -> tuple[bool, str]:
    """Seite des Punktes (relativ zum Projekt) laden: (bestanden, Text). Nur Dateien im Projekt."""
    import seite as S
    ziel = seite.strip()
    if not re.match(r"^https?://", ziel, re.I):              # Adressen lehnt seite.adresse mit Begründung ab
        p = Path(os.path.expandvars(ziel)).expanduser()
        p = p if p.is_absolute() else (projekt() or Path.cwd()) / p
        if not drin(p):
            return False, f"Die Seite {ziel} liegt nicht im Projektordner."
        ziel = str(p)
    return S.pruefen(ziel)


def pruefbefehl(a: dict) -> str:
    """Der Prüfbefehl des Punktes, den `todo pruefen` ausführen würde – sonst ''."""
    if a.get("tool") != "todo" or str(a.get("aktion") or "").lower() != "pruefen":
        return ""
    try:
        return _finde(_brauche_liste(), a.get("nr"))["befehl"]
    except ValueError:
        return ""


def ausfuehren(a: dict, befehl_ausfuehren) -> str:
    """Die Werkzeug-Seite von `todo`. `befehl_ausfuehren(cmd)` -> (ok, text)."""
    aktion = str(a.get("aktion") or "").lower().strip()
    if aktion == "anlegen":
        if not aktiv():
            raise ValueError("Der Coding-Assistent ist nicht an. Erst coding_start.")
        daten = neue_liste(a)
        _speichern(daten)
        text = (f"Todo-Liste angelegt ({len(daten['punkte'])} Punkte) in {ablage()}. "
                "Setz jetzt den ersten Punkt mit todo \"arbeiten\" in Arbeit.")
        if schwach := _schwache(daten):
            text += (f"\n⚠ Punkt {', '.join(map(str, schwach))}: Der Prüfbefehl sieht nur nach, ob die Datei da ist "
                     "(oder wie groß sie ist) – "
                     "das Kriterium prüft er nicht, grün hieße nur „Datei vorhanden“. Besser ein Befehl, der das "
                     "Verhalten testet; bei Webseiten das Feld `seite` (lädt die Seite, grün nur ohne Konsolenfehler "
                     "und ohne fehlende Dateien). Ändern: todo \"aendern\".")
        return text
    if aktion == "zeigen":
        return text_fuer_modell(_brauche_liste())

    daten = _brauche_liste()
    if aktion == "neu":
        nr = max((p["nr"] for p in daten["punkte"]), default=0) + 1
        daten["punkte"].append(_punkt(a, nr))
        _speichern(daten)
        return f"Punkt {nr} hinzugefügt."

    punkt = _finde(daten, a.get("nr"))
    nr = punkt["nr"]
    if aktion == "arbeiten":
        if punkt["status"] in (FERTIG, GESTRICHEN):
            raise ValueError(f"Punkt {nr} ist schon {punkt['status']}.")
        if punkt["status"] == FRAGE:
            raise ValueError(f"Punkt {nr} wartet auf eine Antwort. Erst klären, dann "
                             "todo \"geklaert\".")
        vorher = daten.get("aktuell")
        daten["aktuell"] = nr
        punkt["bearbeitet"] = True
        _speichern(daten)
        text = f"▶ Punkt {nr} in Arbeit: {punkt['text']}\nPrüfung: {punkt['pruefung']}"
        alt = next((p for p in daten["punkte"] if p["nr"] == vorher), None) if vorher != nr else None
        if alt is not None and alt["status"] == OFFEN:
            text += (f"\n⚠ Punkt {alt['nr']} war in Arbeit und ist noch nicht geprüft (🔴). Immer nur ein Punkt: "
                     f"ist er fertig, erst todo \"pruefen\" ({alt['nr']}).")
        return text
    if aktion == "frage":
        frage = str(a.get("frage") or "").strip()
        if not frage:
            raise ValueError("`frage` fehlt.")
        punkt.update(status=FRAGE, frage=frage)
        if daten.get("aktuell") == nr:
            daten["aktuell"] = None
        _speichern(daten)
        return (f"🟠 Punkt {nr} wartet auf den Nutzer. Stell ihm jetzt genau diese Frage und "
                "warte auf seine Antwort – keine weitere Aktion in dieser Runde.")
    if aktion == "geklaert":
        if punkt["status"] != FRAGE:
            raise ValueError(f"Punkt {nr} hat keine offene Frage.")
        notiz = str(a.get("antwort") or a.get("notiz") or "").strip()
        punkt.update(status=OFFEN, frage="",
                     notiz=(punkt["notiz"] + " " if punkt["notiz"] else "") + notiz)
        _speichern(daten)
        return f"Punkt {nr} ist wieder offen. Antwort notiert: {notiz or '–'}"
    if aktion == "aendern":
        for feld in ("text", "pruefung", "befehl", "erwartet", "seite"):
            if feld in a:
                punkt[feld] = str(a.get(feld) or "").strip()
        if not punkt["text"] or not punkt["pruefung"]:
            raise ValueError("text und pruefung dürfen nicht leer sein.")
        punkt.update(status=OFFEN, geprueft="")
        _speichern(daten)
        return f"Punkt {nr} geändert und wieder offen."
    if aktion == "streichen":
        grund = str(a.get("grund") or "").strip()
        if not grund:
            raise ValueError("`grund` fehlt – warum fällt der Punkt weg?")
        punkt.update(status=GESTRICHEN, notiz=grund)
        if daten.get("aktuell") == nr:
            daten["aktuell"] = None
        _speichern(daten)
        return f"Punkt {nr} gestrichen: {grund}"
    if aktion == "pruefen":
        if punkt["status"] == GESTRICHEN:
            raise ValueError(f"Punkt {nr} ist gestrichen.")
        if punkt["befehl"] or punkt.get("seite"):
            ausgaben, grund = [], ""
            if punkt["befehl"]:
                ok, ausgabe = befehl_ausfuehren(punkt["befehl"])
                ausgaben.append(ausgabe)
                if not ok:
                    grund = "Prüfbefehl fehlgeschlagen"
                elif punkt["erwartet"] and punkt["erwartet"] not in ausgabe:
                    grund = f"erwarteter Text '{punkt['erwartet']}' fehlt in der Ausgabe"
            if punkt.get("seite") and not grund:
                ok, ausgabe = seite_pruefen(punkt["seite"])
                ausgaben.append(ausgabe)
                if not ok:
                    grund = "Seitenprüfung nicht bestanden"
            ausgabe = "\n".join(ausgaben)
            if not grund:
                durch = " + ".join(w for w, da in (("Prüfbefehl", punkt["befehl"]), ("Seite", punkt.get("seite"))) if da)
                _gruen(daten, punkt, durch)
                hinweis = ("\nDie Seitenprüfung heißt nur: lädt ohne Konsolenfehler und ohne fehlende Dateien. Ob die "
                           "Seite das Kriterium erfüllt, zeigt erst seite_ansehen – vorher nicht „sieht aus wie "
                           "verlangt“ melden." if punkt.get("seite") else "")
                return f"🟢 Punkt {nr} geprüft: {durch} erfolgreich. {_offen_text(daten)}{hinweis}\n{ausgabe}"
            punkt["status"] = OFFEN
            _speichern(daten)
            return (f"🔴 Punkt {nr} NICHT bestanden: {grund}. Finde die Ursache, "
                    f"behebe sie und prüfe erneut.\n{ausgabe}")
        # Ohne Prüfbefehl: diese Aktion läuft nur, wenn der Nutzer Ja gesagt hat.
        _gruen(daten, punkt, "Nutzer")
        return f"🟢 Punkt {nr} geprüft: vom Nutzer bestätigt. {_offen_text(daten)}"
    raise ValueError(f"Unbekannte aktion '{aktion}'. Erlaubt: anlegen, neu, arbeiten, frage, "
                     "geklaert, aendern, streichen, pruefen, zeigen.")


def _gruen(daten: dict, punkt: dict, durch: str) -> None:
    punkt.update(status=FERTIG, frage="",
                 geprueft=f"{durch}, {datetime.now().strftime('%d.%m. %H:%M')}")
    if daten.get("aktuell") == punkt["nr"]:
        daten["aktuell"] = None
    _speichern(daten)
    try:                                 # Code zu diesem Punkt gilt in der Coding-Sammlung als geprüft
        import codesammlung
        codesammlung.punkt_geprueft(projekt(), punkt["nr"])
    except Exception:
        pass


def kontext() -> tuple[str, str, int | None]:
    """(Auftrag, Punkt in Arbeit, dessen Nummer) – für die Coding-Sammlung."""
    daten = laden()
    if daten is None:
        return str(_zustand().get("aufgabe") or ""), "", None
    nr = daten.get("aktuell")
    punkt = next((p["text"] for p in daten["punkte"] if p["nr"] == nr), "") if nr else ""
    return str(daten.get("ziel") or ""), punkt, nr


# ---------------------------------------------------------------------------
# Texte: Freigabe, Anzeige, Prompt
# ---------------------------------------------------------------------------

def beschreibung(a: dict) -> str:
    """Für actions.describe – bei `anlegen` die ganze Liste zum Abnicken."""
    aktion = str(a.get("aktion") or "").lower()
    if aktion == "anlegen":
        try:
            return "Auftragskarte und Todo-Liste festlegen:\n\n" + text_fuer_modell(neue_liste(a))
        except ValueError as e:
            return f"Todo-Liste anlegen (unvollständig: {e})"
    nr = a.get("nr", "?")
    if aktion == "pruefen":
        try:
            p = _finde(_brauche_liste(), nr)
        except ValueError:
            return f"Todo-Punkt {nr} prüfen"
        if p["befehl"] or p.get("seite"):
            return (f"Todo-Punkt {nr} prüfen: {p['text']}"
                    + (f"\n    Prüfbefehl: {p['befehl']}" if p["befehl"] else "")
                    + (f"\n    erwartet: {p['erwartet']}" if p["erwartet"] else "")
                    + (f"\n    Seite: {p['seite']} (Konsole ohne Fehler, keine fehlenden Dateien)"
                       if p.get("seite") else ""))
        return (f"Todo-Punkt {nr} prüfen: {p['text']}\n    Kriterium: {p['pruefung']}\n"
                "    Es gibt keinen Prüfbefehl – nur du kannst den Punkt grün machen.")
    if aktion == "aendern":
        felder = ", ".join(f"{k}={a[k]!r}" for k in ("text", "pruefung", "befehl", "erwartet", "seite") if k in a)
        return f"Todo-Punkt {nr} ändern (wird wieder 🔴): {felder}"
    if aktion == "streichen":
        return f"Todo-Punkt {nr} streichen – Grund: {a.get('grund', '?')}"
    if aktion == "frage":
        return f"Todo-Punkt {nr}: Frage an dich – {a.get('frage', '?')}"
    if aktion == "neu":
        return f"Todo-Punkt hinzufügen: {a.get('text', '?')}"
    return f"Todo: {aktion or '?'} {nr if 'nr' in a else ''}".rstrip()


def frage_und_optionen(a: dict) -> tuple[str, list[tuple[str, str]]]:
    """Rückfrage für `todo` – nie mit „immer erlauben“."""
    aktion = str(a.get("aktion") or "").lower()
    if aktion == "anlegen":
        return ("So abarbeiten?", [("yes", "Ja, so abarbeiten"), ("no", "Nein, ändern")])
    if aktion == "pruefen":
        return ("Ist das Kriterium wirklich erfüllt?",
                [("yes", "Ja, erfüllt → 🟢"), ("no", "Nein, noch nicht")])
    if aktion == "streichen":
        return ("Punkt streichen?", [("yes", "Ja, streichen"), ("no", "Nein, bleibt drin")])
    return ("Änderung übernehmen?", [("yes", "Ja"), ("no", "Nein")])


def _zeile(p: dict, aktuell) -> str:
    pfeil = "▶ " if p["nr"] == aktuell else "  "
    z = f"{pfeil}{ZEICHEN.get(p['status'], '?')} {p['nr']}. {p['text']}"
    if p["status"] == FRAGE and p["frage"]:
        z += f"\n       ? {p['frage']}"
    elif p["status"] == GESTRICHEN:
        z += f"\n       gestrichen: {p['notiz']}"
    else:
        z += (f"\n       ✓ {p['pruefung']}" + (f"  [{p['befehl']}]" if p["befehl"] else "")
              + (f"  [Seite {p['seite']}]" if p.get("seite") else ""))
        if not p.get("seite") and nur_vorhanden(p["befehl"]):
            z += "  (prüft nur: Datei vorhanden)"
        if p["status"] == FERTIG and p["geprueft"]:
            z += f"  – geprüft ({p['geprueft']})"
        elif p["status"] == OFFEN and p.get("bearbeitet") and p["nr"] != aktuell:
            z += "  – bearbeitet, nie geprüft"
    return z


def text_fuer_modell(daten: dict) -> str:
    gepr, gesamt = zaehlen(daten)
    teile = [f"Ziel: {daten['ziel']}"]
    if daten.get("muss"):
        teile.append("Muss:\n" + "\n".join(f"  - {m}" for m in daten["muss"]))
    if daten.get("nicht"):
        teile.append("Nicht-Ziele:\n" + "\n".join(f"  - {m}" for m in daten["nicht"]))
    if daten.get("recherche"):
        teile.append(f"Recherche: {daten['recherche']}")
    teile.append(f"Todo ({gepr}/{gesamt} geprüft):\n"
                 + "\n".join(_zeile(p, daten.get("aktuell")) for p in daten["punkte"]))
    return "\n".join(teile)


def _auftrag_markdown(daten: dict) -> str:
    z = ["# Auftrag", "", f"**Ziel:** {daten['ziel']}", ""]
    if daten.get("muss"):
        z += ["## Muss", *[f"- {m}" for m in daten["muss"]], ""]
    if daten.get("nicht"):
        z += ["## Nicht-Ziele", *[f"- {m}" for m in daten["nicht"]], ""]
    if daten.get("recherche"):
        z += ["## Recherche", daten["recherche"], ""]
    return "\n".join(z)


def _todo_markdown(daten: dict) -> str:
    gepr, gesamt = zaehlen(daten)
    z = ["# Todo", "", f"{gepr}/{gesamt} geprüft · 🔴 offen · 🟠 Frage offen · "
         "🟢 geprüft · ⚪ gestrichen", "",
         "Geführt von NemiCLI (todo.json). Grün setzt nur die Prüfung.", ""]
    for p in daten["punkte"]:
        z.append(_zeile(p, daten.get("aktuell")).replace("\n       ", "\n    - "))
    return "\n".join(z) + "\n"


_WEG = """\
## Der Weg (Schritt für Schritt)
1. **Verstehen:** Auftrag in eigenen Worten, kurz. Ist etwas offen (Aussehen, Tasten, Technik), nimm eine
   sinnvolle Vorgabe und nenne sie – der Nutzer kann sie danach ändern. Frag nur, wenn du ohne Antwort
   wirklich nicht anfangen kannst, und dieselbe Frage nie zweimal.
2. **Recherche**, wenn das Thema neu ist: web_suche / web_lesen (z.B. GitHub). README und Code
   LESEN, nichts kopieren – Ideen und Aufbau übernehmen, Code selbst schreiben. Lässt du die
   Recherche weg, schreib in `recherche` einen Satz, warum.
3. **Auftragskarte + Todo-Liste:** todo mit aktion "anlegen". Kleine Punkte. Jeder Punkt braucht
   ein Prüfkriterium; wo es geht einen Prüfbefehl, der bei Erfolg Exitcode 0 liefert (z.B. ein
   Testlauf). Bei Freigabe „vorsicht“ nickt der Nutzer die Liste ab, bei „frei“ geht es gleich los.
4. **Agentloop:** todo "arbeiten" (nr) → umsetzen → todo "pruefen" (nr) → nächster Punkt.
   Immer nur EIN Punkt in Arbeit. Läuft die Prüfung nicht durch: Ursache suchen, beheben, erneut.
   Jede Antwort kostet Zeit: pack, was zusammengehört, in EINE Antwort mit mehreren Aktionsblöcken
   (z. B. todo "arbeiten" + datei_schreiben + todo "pruefen"). Mehrere Dateien lesen: in einer Antwort.
5. **Abschluss,** wenn alle Punkte 🟢 oder ⚪ sind – in dieser Form:
   ✅ Fertig und geprüft: …
   ❌ Nicht geschafft: …
   ⚠️ Abweichung vom Auftrag: …
   ❓ Ungetestet: …

## Regeln
- 🟢 setzt nur das Programm (Prüfbefehl) oder der Nutzer. Sag nie „fertig“ oder „läuft“ zu einem
  Punkt, der nicht 🟢 ist.
- Geht etwas nicht so, wie verlangt (Größe, Technik, Umfang): NICHT still kleiner oder anders
  bauen. todo "frage" am Punkt – der Nutzer entscheidet.
- Nach einem Umbau gehört ein Aufräum-Punkt dazu: alte Dateien weg, README, Startskripte und
  requirements an den echten Stand anpassen.
- Lies eine Datei, bevor du sie änderst.
- `befehl` läuft im Projektordner. Fürs Projekt immer das Python aus `venv\\Scripts`.
- **Deine Werkstatt ist `.nemicli\\`** im Projekt: Tests nach `.nemicli\\tests\\`, Prüf- und Probeskripte nach
  `.nemicli\\probe\\` – nicht zwischen die Dateien des Projekts. Der Python-Cache landet von selbst in
  `.nemicli\\cache\\`. Ein Prüfbefehl ist am besten ein kleines Skript dort, z. B.
  `venv\\Scripts\\python.exe .nemicli\\probe\\pruef_3.py` oder
  `venv\\Scripts\\python.exe -m unittest discover -s .nemicli\\tests -t .` – statt langer `python -c "…"`-Zeilen.
  Ob ein Text in einer Datei steht, prüfst du am schnellsten mit inhalt_suchen.
- Bleib im Projektordner. Dateiaktionen außerhalb legt NemiCLI dem Nutzer zur Freigabe vor – in jedem
  Modus, auch Auto. Brauchst du etwas von draußen, sag kurz, warum.
- Was nur dieses Projekt betrifft (Entscheidungen, Fallstricke): merken mit art "projektnotiz" – landet in
  `.nemicli/memory.md`. Nimmst du ein Projekt wieder auf, lies diese Datei. Paket-Lehren: skill_merken.
- Charme ja, Schönfärben nein. Ergebnisse mit Fakten beschreiben: was lief, was nicht, Zahlen.

## Aktuell bleiben (dein Wissen hat ein Datum, die Bibliotheken nicht)
- Schreib für die Versionen unter „Umgebung“, nicht für die aus deinem Gedächtnis.
- Bist du bei einer Funktion, Klasse oder einem Parameter unsicher: api_nachschlagen (z. B. "requests.get")
  – das liest Signatur und Doku aus der INSTALLIERTEN Version. Grundlagen zu Python, HTML, CSS, JS:
  doku_suchen. Neuere Version oder Lücken eines Pakets: paket_info.
- Ähnliches schon einmal gebaut? coding_sammlung mit frage durchsucht bewährten Code aus früheren
  Projekten (freigegeben und sauber, „geprüft“ = Todo-Punkt wurde grün) – als Vorlage für Stil und Weg.
- Nach dem Schreiben meldet NemiCLI Syntax- und Strukturfehler sofort. Vor todo "pruefen" eines
  Python-Punktes: code_pruefen (ruff: undefinierte Namen, veralteter Stil, typische Fehler).
- Fenster-Programme (PySide6, tkinter …): app_ansehen mit datei "gui.py" startet sie, fotografiert nur ihr Fenster
  und schließt sie wieder – sieh dir das Bild an, bevor du einen Oberflächen-Punkt prüfst. „Lädt ohne Fehler“
  heißt noch nicht „sieht richtig aus“. Das Foto liegt in `.nemicli\\probe\\`.
- Web-Punkte (HTML/CSS/JS): seite_ansehen zeigt dir die Seite als Bild – prüf, ob sie aussieht wie verlangt.
  Als Prüfung des Punktes das Feld `seite` (z. B. "chat.html"): todo "pruefen" lädt sie und wird nur grün
  ohne Konsolenfehler und ohne fehlende Dateien. `Test-Path` allein (oder die Dateigröße) beweist nur, dass die
  Datei da ist. Sieh dir die Seite mit seite_ansehen an, BEVOR du einen Punkt „sieht aus wie verlangt“ prüfst.
- Meldet etwas „⚠️ Veraltet“ oder stellst du fest, dass sich eine API geändert hat: modernisieren und mit
  skill_merken festhalten, Name „<Paket> <Version>: <Thema>“, Inhalt: was alt war, was jetzt gilt.
"""


def prompt_hinweis() -> str:
    """Block für den System-Prompt, solange der Assistent an ist."""
    p = projekt()
    if p is None:
        return ""
    daten = laden(p)
    if daten is None:
        stand = ("Noch keine Todo-Liste. Nächster Schritt: verstehen, ggf. recherchieren, dann "
                 "todo \"anlegen\".")
        aufgabe = str(_zustand().get("aufgabe") or "").strip()
        if aufgabe:
            stand = f"Aufgabe beim Start: {aufgabe}\n" + stand
    else:
        stand = text_fuer_modell(daten)
        if fertig(daten):
            stand += ("\n\nAlle Punkte sind geprüft → Abschluss-Bericht in der festen Form. Frag danach, "
                      "ob der Coding-Assistent aus soll (/codeend) – ausschalten kann nur der Nutzer.")
    return ("\n\n# 🟦 Coding-Assistent ist AN\n"
            f"Projekt: {p}  (Ablage und Werkstatt: {p / ABLAGE})\n"
            "Du arbeitest jetzt auf einem festen Weg. Das Programm führt die Todo-Liste und "
            "prüft; du denkst und baust. Der Modus bleibt an, bis der Nutzer ihn beendet.\n"
            + _freigabe_text() + "\n" + _WEG + _umgebung_block(p) + "\n## Aktueller Stand\n" + stand + "\n")


def _freigabe_text() -> str:
    if frei():
        return ("Freigabe: **frei** – im Projekt arbeitest du ohne Rückfrage und ohne feste Schrittgrenze bis zum "
                "Ende: lesen, schreiben, Tests, Prüfskripte, pip ins venv des Projekts, git (außer push) laufen "
                "einfach. Nachfragen kommen nur noch bei der Roten Liste (außerhalb des Projekts, ganze Ordner "
                "löschen, git push oder Verlauf umschreiben, Downloads, Zeitpläne) – dann sagst du kurz, warum. "
                "Drehst du dich im Kreis (gleiche Aktion, gleicher Fehler), hält NemiCLI an: such dann einen "
                "anderen Weg, statt dasselbe zu wiederholen.\n")
    return ("Freigabe: **vorsicht** – Änderungen und Befehle fragen wie im Arbeitsmodus; der Nutzer nickt die "
            "Todo-Liste ab.\n")


def _umgebung_block(p: Path) -> str:
    """Umgebung aus der Installation + passende Lehren. Leer, solange der Ordner fehlt."""
    if not p.is_dir():
        return ""
    try:
        import pyumgebung
        text = "\n## Umgebung (aus der Installation gelesen, nicht aus deinem Gedächtnis)\n" \
            + pyumgebung.umgebung_text(p) + "\n"
        pakete = list(pyumgebung.umgebung(p).get("relevant") or {})
    except Exception:
        return ""
    lehren = lehren_zu(pakete)
    if lehren:
        text += "\n## Deine Lehren zu diesen Paketen\n" + "\n".join(lehren) + "\n"
    return text


def lehren_zu(pakete: list[str], hoechstens: int = 5) -> list[str]:
    """Gemerkte Lehren (learn-Skills), deren Titel ein Paket nennt: '- Titel: Anfang des Inhalts'."""
    if not pakete:
        return []
    try:
        import learn
        liste = learn.list_skills()
    except Exception:
        return []
    muster = re.compile(r"\b(" + "|".join(re.escape(n) for n in pakete) + r")\b", re.I)
    raus = []
    for pfad, titel in liste:
        if not muster.search(titel or ""):
            continue
        try:
            inhalt = Path(pfad).read_text(encoding="utf-8").split("\n", 3)[-1]
        except OSError:
            inhalt = ""
        raus.append(f"- {titel.lstrip('# ').strip()}: {' '.join(inhalt.split())[:300]}")
        if len(raus) >= hoechstens:
            break
    return raus


def status_text() -> str:
    """Kurz für Statusleiste und /code status."""
    p = projekt()
    if p is None:
        return ""
    # Die Statusleiste fragt 5× je Sekunde: todo.json nur neu lesen, wenn sie sich geändert hat.
    a = ablage(p)
    try:
        st = (a / TODO_JSON).stat() if a is not None else None
        stand = (str(p), st.st_mtime_ns, st.st_size) if st else (str(p), None, None)
    except OSError:
        stand = (str(p), None, None)
    if _STATUS["stand"] == stand:
        return _STATUS["text"] + _freigabe_kurz()
    daten = laden(p)
    if daten is None:
        text = f"Coding · {p.name}"
    else:
        gepr, gesamt = zaehlen(daten)
        text = f"Coding · {p.name} · {gepr}/{gesamt}"
    _STATUS.update(stand=stand, text=text)
    return text + _freigabe_kurz()


def _freigabe_kurz() -> str:
    return " · 🚀 frei" if frei() else " · 🛡 vorsicht"


def freigabe_wechseln() -> str:
    """Shift+Tab im Coding-Bereich: frei ↔ vorsicht. Gibt die neue Stufe zurück."""
    neu = "vorsicht" if frei() else "frei"
    config.update(**{FREIGABE_SCHALTER: neu})
    return neu


_STATUS: dict = {"stand": None, "text": ""}
