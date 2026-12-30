"""
main.py - NemiCLI: Chat im Terminal mit Cloud-Anbietern (Schlüssel in .env) oder lokalen Modellen.
Normaler Text geht ans aktive Modell, /befehle steuern das Programm.
"""

# main.py ist auf vier Dateien verteilt, die übrigen drei liegen in Hauptprogramm/ (siehe _teil_laden):
# Imports nutzen die Teile mit, Namen kommen von dort.
# ruff: noqa: F401, F821
import asyncio
import contextlib
import itertools
import os
import re
import sys
import time
import webbrowser
from pathlib import Path

# --- Ausgabe hart auf UTF-8 -----------------------------------------------
# Ohne das stirbt NemiCLI am ersten Emoji, sobald die Ausgabe NICHT direkt in
# der Konsole landet (z.B. `nemicli > log.txt` oder in einer Pipe): Windows
# nimmt dann cp1252 und wirft einen UnicodeEncodeError. `errors="replace"`
# ist das Sicherheitsnetz für Terminals, die ein Zeichen wirklich nicht können.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# --- Kategorie-Ordner auf den Suchpfad (in der exe liegen die Module flach im Bündel) ---
_ROOT = Path(__file__).resolve().parent
if not getattr(sys, "frozen", False):
    for _sub in ("core", "engines", "tools", "ui", "Hauptprogramm"):
        sys.path.insert(0, str(_ROOT / _sub))

import paths                 # weiß, wo gespeichert wird (neben der exe)
paths.ensure_layout()        # fehlende Ordner + LIES-MICH-Dateien anlegen

# Von /update zurückgestellte Pakete (waren in Gebrauch) jetzt einspielen –
# noch ist nichts aus dem venv geladen.
try:
    import venvpflege
    if venvpflege.spielt_ein(sys.argv):
        venvpflege.ausstehende_einspielen()
except Exception:
    pass

# Die exe bringt torch, numpy, Pillow und transformers nicht mit (NemiCLI.spec,
# EXCLUDES) – sie kommen aus einem installierten Python. Einmal hier einbinden,
# vor allen Modulen: Gedächtnis-Encoder, Wache, Kugel und beide Bild-Motoren
# brauchen sie, und nicht jedes Modul holt sie sich selbst.
if getattr(sys, "frozen", False):
    try:
        import extlibs
        extlibs.enable()
    except Exception:
        pass

# Reine Fenster-Prozesse (Terminal-Fenster, GUI, Charakter-Galerie) brauchen die App nicht: gleich verzweigen
import fensterstart  # noqa: E402
fensterstart.frueh(__name__, Path(__file__).resolve())

import ki_terminal  # noqa: E402,F401  – nimmt die Leitung zum Terminal-Fenster aus der Umgebung, bevor Programme starten

from dotenv import load_dotenv
from prompt_toolkit import PromptSession
from prompt_toolkit.history import FileHistory
from rich.console import Group

import ui
import actions
import muttersprache
import vision
import config
import chatstore
import learn
import memory
import indexdb
import persona
import erlebnisse
import fehlertext
import rolle
import emoji
import mascot
import subagents
import models as M
import reasoning
import providers as P
import llamareserve
import pricing
import setup as S
import practice as PRAC
import webui
import keyvault
import persoenlichkeiten as PS
import version as VER
import updater
import mitschrift
import lernschleife
import anhang
import protokoll
import neustart
import vonsichaus
import beobachter
import kiwertung
import gesetzbuch
import denkwerk
import pruefer
import sicherheit
import vertrauen
import snapshot
import coding
import notstopp
import dazwischen
import plan
import modes
import ersatzbank
import fremddaten
import webanzeige
import browserhand
import stats
import ablauf
from commands import SlashCompleter, parse
from confirm import ask as ask_confirm, ask_text, ask_suche as _ask_suche
from confirm import review_action as review_action_confirm


async def ask_suche(frage: str, optionen: list[tuple[str, str]], **k) -> str:
    """Auswahl mit 🔍 Suchen über das jeweils gültige ask_confirm (im Hintergrund: nie freigeben)."""
    return await _ask_suche(frage, optionen, frage_fn=ask_confirm, text_fn=ask_text, **k)


load_dotenv(config._ENV)    # gehoert zum Programm, nicht zu den Daten (Test-Suite: TESTDATEN)
config.geheimnisse_laden()  # Schlüssel aus dem Tresor (alte .env-Schlüssel ziehen dorthin um)
PS.ensure_dir()             # Persoenlichkeiten/ + LIES-MICH anlegen

try:
    import msvcrt              # Windows: Tastendruck (Esc) abfragen, ohne zu blockieren
except ImportError:
    msvcrt = None

def _modell_sieht(model: str | None) -> bool:
    """True, wenn das Chat-Modell Bilder selbst verarbeiten kann."""
    if not model:
        return False
    prov, mid = M.split_ref(model)
    if prov == "ollama":
        return P.ollama_is_vision(mid) and not P.ist_vision_schwach(mid)
    if prov == "gguf":                               # eigener Motor: mmproj im Modell-Ordner
        import gguflokal
        return gguflokal.sieht(mid)
    if prov in ("openai", "google", "anthropic", "openrouter"):
        return True
    if prov == "ollama_cloud":                       # ollama.com meldet die Fähigkeit wie lokales Ollama
        caps = P.ollama_cloud_capabilities(mid)
        if caps is not None:
            return "vision" in caps
    # Andere OpenAI-kompatible Anbieter (und Ollama Cloud ohne Antwort): Vision am Namen erkennen.
    return P.cloud_name_vision(mid)


def _uris_nach_temp(uris: list[str]) -> list:
    """Data-URIs aus der WebUI als Temp-Dateien, damit der Helfer sie lesen kann."""
    import tempfile
    import base64
    from pathlib import Path
    out = []
    for uri in uris:
        if not uri.startswith("data:") or "," not in uri:
            continue
        head, b64 = uri.split(",", 1)
        try:
            daten = base64.b64decode(b64)
        except ValueError:                           # kaputte URI: dieses Bild überspringen
            continue
        ext = ".png"
        if "jpeg" in head or "jpg" in head:
            ext = ".jpg"
        elif "webp" in head:
            ext = ".webp"
        fd, name = tempfile.mkstemp(suffix=ext, prefix="nemi_vis_")
        try:
            os.write(fd, daten)
        finally:
            os.close(fd)
        out.append(Path(name))
    return out


async def _bilder_fuer_chat(model: str | None, text: str,
                            extra_uris: list[str] | None = None
                            ) -> tuple[str, list[str] | None, str | None]:
    """Hängt Bilder ans Chat-Modell ODER lässt Qwen 4B kurz gucken und entladen.

    Gibt (text, image_uris_oder_None, hinweis) zurück.
    """
    bilder = vision.find_images(text)
    imgs = list(extra_uris or [])
    if _modell_sieht(model):
        if bilder:
            text = vision.strip_paths(text, bilder)
            imgs += await asyncio.to_thread(lambda: [vision.to_data_uri(p) for p in bilder])
        return text, imgs or None, (
            f"🖼 {len(bilder)} Bild(er) angehängt: " + ", ".join(p.name for p in bilder)
            if bilder else None
        )
    pfade = list(bilder)
    tmp: list = []
    if imgs:                                         # Data-URIs auch neben Bildpfaden im Text mitnehmen
        tmp = _uris_nach_temp(imgs)
        pfade += tmp
        imgs = []
    if not pfade:
        return text, imgs or None, None
    if bilder:
        text = vision.strip_paths(text, bilder)
    import bildbeschreiber
    if bildbeschreiber.zustaendig(model):            # Modell ohne Bild-Eingang
        try:
            bloecke = [bildbeschreiber.block(p if p in bilder else p.name,
                                             await asyncio.to_thread(bildbeschreiber.beschreiben, p))
                       for p in pfade]
            return (text + "\n\n" + "\n\n".join(bloecke)), None, (
                f"👁 Bildbeschreiber hat {len(pfade)} Bild(er) beschrieben")
        except Exception as e:
            return text, None, f"Bildbeschreiber-Fehler: {e}"
        finally:
            for p in tmp:
                try:
                    p.unlink()
                except Exception:
                    pass
    for p in tmp:
        try:
            p.unlink()
        except Exception:
            pass
    return text, None, ("Das aktive Modell sieht keine Bilder. Nimm mit /model ein "
                        "Vision-Modell (Cloud oder ein Ollama-Modell mit 👁) – oder leg ein "
                        "Seh-Modell (.gguf + mmproj) in einen Ordner unter KI-Modelle/KI-Vision/Sehmodell/ (/vision).")
MAX_STEPS = 12                  # Bremse für Aktions-Ketten pro Nutzer-Nachricht (keine Endlosschleife)
# Runden nur mit Lese-Werkzeugen (READ_TOOLS) brauchen mehr Schritte (Anleitung in Stücken, mehrere
# Abfragen); sobald etwas geändert wurde, gilt wieder MAX_STEPS.
MAX_LESE_STEPS = 30
# Im Coding-Assistenten zählt die Bremse pro Todo-Punkt: jeder Fortschritt (Punkt in
# Arbeit, Punkt geprüft) setzt sie zurück. Darüber liegt eine feste Gesamtgrenze.
CODING_MAX_STEPS = 80
# Mit offener Todo-Liste (lange Serien, z. B. 20 Bilder) gilt diese Gesamtgrenze; die Bremse ohne
# Fortschritt (MAX_STEPS ohne neuen Haken) bleibt, damit nichts endlos läuft.
SERIE_MAX_STEPS = 120
# Coding-Freigabe „frei“ (coding.frei): keine Bremse je Punkt, nur diese Gesamtgrenze – angehalten wird sonst nur,
# wenn sich die KI im Kreis dreht (gleiche Aktion mit gleichem Ergebnis KREIS_GLEICH-mal, KREIS_FEHLER Fehler am Stück).
CODING_FREI_MAX_STEPS = 400
KREIS_GLEICH = 3
KREIS_FEHLER = 6
_KREIS_NOTE = ("\n\n[System] 🔁 Du drehst dich im Kreis: dieselbe Aktion bringt immer dasselbe Ergebnis, oder es "
               "scheitert Schritt um Schritt. Führe jetzt KEINE weitere Aktion aus. Sag kurz, wo es hakt, was du "
               "versucht hast und welchen anderen Weg du vorschlägst.")
_KREIS_WARN = "🔁 Sie dreht sich im Kreis – ich halte an. Sag „weiter“ oder gib ihr einen Tipp."
_AUTO_WEITER_NOTE = ("[System] Deine letzte Antwort wurde am Tokenbudget abgeschnitten. Du hast jetzt mehr Platz "
                     "(Stärke {stufe}). Mach genau dort weiter, wo sie abbrach – ohne zu wiederholen, was schon "
                     "dasteht.")
_LEER_NOTE = ("[System] Deine letzte Antwort kam leer an: kein Text und keine Aktion. Was nur in deinem Nachdenken steht, "
              "kommt nicht an und wird nicht ausgeführt. Mach genau dort weiter: Schick jetzt die nächste Aktion als "
              "```aktion-Block oder deine Antwort. Schon Erledigtes nicht wiederholen.")
LEER_MAX = 2                             # leere Antworten am Stück, nach denen die KI noch einmal gefragt wird
_FRAGE_HALT_NOTE =("\n\n[System] 🟠 Eine Frage ist offen. Stell sie dem Nutzer jetzt, kurz und "
                    "klar – ohne Aktion. Dann wartest du auf seine Antwort.")
# Lesende Werkzeuge, die mit identischen Feldern nichts Neues bringen: eine
# Wiederholung in derselben Runde wird nicht ausgeführt, sondern nur angemerkt.
# befehl/bild_malen/Helfer bewusst nicht – ein zweites `git status` kann Sinn haben.
_DEDUPE_TOOLS = {"datei_lesen", "ordner_auflisten", "dateien_suchen", "inhalt_suchen",
                 "ordner_erkennen", "web_lesen", "web_wiki", "web_suche", "fach_suche", "wetter", "ml_status",
                 "wache_status", "wache_alarme", "wache_ereignisse", "wache_inventar", "wache_netz",
                 "gedaechtnis_suchen", "gedaechtnis_lesen", "bild_protokoll", "bilder_suchen", "medien_suchen",
                 "cve_suchen", "prompt_suchen"}
_STEP_LIMIT_NOTE = (
    "\n\n[System] ⏸ Du hast in dieser Runde die Obergrenze an Aktionen erreicht "
    f"({MAX_STEPS} mit Änderungen, {MAX_LESE_STEPS} nur lesend). Führe jetzt KEINE weitere Aktion aus. Fasse zusammen, was du "
    "bisher herausgefunden hast, und sag klar, was noch offen ist. Der Nutzer kann mit "
    "„weiter“ die nächste Runde starten."
)
_STEP_LIMIT_WARN = ("⏸ Viele Aktionen am Stück – ich halte kurz an, damit nichts endlos "
                    "läuft. Sag „weiter“, dann mache ich da weiter.")


def _schritt_grenze(nur_gelesen: bool) -> int:
    return MAX_LESE_STEPS if nur_gelesen else MAX_STEPS


def _im_kreis(spur: dict, act: dict, res) -> bool:
    """Zählt (Aktion, Ergebnis) in dieser Runde: True, sobald dieselbe Aktion KREIS_GLEICH-mal denselben Fehler
    brachte. Erfolge zählen nicht – ein Testlauf, der nach jedem Punkt „OK“ meldet, ist kein Kreis."""
    if getattr(res, "ok", None) is True:
        return False
    import hashlib
    ergebnis = hashlib.sha256(str(getattr(res, "text", "") or "")[:4000].encode("utf-8", "replace")).hexdigest()
    schluessel = (_action_key(act), getattr(res, "ok", None), ergebnis)
    spur[schluessel] = spur.get(schluessel, 0) + 1
    return spur[schluessel] >= KREIS_GLEICH
_DUPLICATE_NOTE = ("Diese Aktion hattest du in dieser Runde schon mit genau denselben Angaben "
                   "ausgeführt – das Ergebnis steht oben. Nutze es, statt es erneut abzurufen.")


def _action_key(act: dict) -> str:
    import json
    try:
        return json.dumps(act, sort_keys=True, ensure_ascii=False)
    except Exception:
        return repr(sorted(act.items()))
AUTO_ALLOW: set[str] = vertrauen.SITZUNG    # Werkzeuge, die diese Sitzung nicht mehr abgefragt werden

WEB_BRIDGE = None               # aktive WebUI-Brücke (None = kein /webui gestartet)
GUI_BRUECKE = None              # Verbindung zum GUI-Fenster (None = kein /gui gestartet)
MUSIK_BRUECKE = None            # Verbindung zum Musik-Fenster (/musik)
GRUPPE_BRUECKE = None           # Verbindung zur Gruppenrunde (/gruppe)
BUEHNE_BRUECKE = None              # Verbindung zur Bühne (/buehne)
OFFICE_BRUECKE = None           # Verbindung zu Nemi Office (/office)
CONTROL_BRUECKE = None          # Verbindung zum Nemi Controllcenter (/control)
WACHE_FENSTER_BRUECKE = None    # Verbindung zum Wache-Fenster (/wache fenster)
BILD_BRUECKE = None             # Verbindung zur Bild-Werkstatt (/pic, /atelier, /lora)
MOTIVE_SENDER = None            # schickt dem Reiter 🔮 Motive der Bild-Werkstatt die Liste neu
CHARAKTER_BRUECKE = None        # Verbindung zur Charakter-Galerie (/charakter)
KERN_BRUECKE = None             # Verbindung zum Kern-Fenster (/kern → ändern)
KOPF_BRUECKE = None             # Verbindung zum Kopf-Editor (/charakter kopf)
# Im GUI-Modus „Chat“ erlaubt: nichts am PC ändern – malen, Bilder ansehen, Gedächtnis, Skills (Prüffenster).
CHAT_WERKZEUGE = frozenset({"plan", "bild_malen", "bild_serie", "portraet_bewegen", "charakter_zeigen",
                            "charakter_aendern", "charakter_entwurf",
                            "bild_ansehen", "bild_fragen", "bild_protokoll", "bilder_suchen", "medien_suchen", "prompt_suchen",
                            "gedaechtnis_suchen", "gedaechtnis_lesen", "gedaechtnis_aufraeumen", "gedaechtnis_einlesen",
                            "gedaechtnis_status", "merken", "bild_bewerten",
                            "tagebuch", "zuhause", "ideenkasten", "gefuehl", "lieblingsbild", "kugel_motive",
                            "profilbild",
                            "vorschau_schliessen",
                            "skill_laden", "skill_schreiben", "skill_ausbessern", "anleitung_lesen"})
_CHAT_GESPERRT = ("Werkzeug „{tool}“ ist im Chat-Modus gesperrt (dort gibt es nur Bilder malen/ansehen, "
                  "das Gedächtnis und Skills). Antworte ohne dieses Werkzeug oder bitte den Nutzer, oben auf "
                  "„Work“ umzuschalten.")
_FENSTER_GESPERRT = ("Werkzeug „{tool}“ ist in diesem Fenster nicht freigegeben. Hier gibt es: {liste}. "
                     "Mach es mit diesen Werkzeugen.")
_NUR_WERKZEUGE: frozenset | None = None   # Terminal-Weg ohne Oberfläche (Zeitplan): nur diese Werkzeuge
SPIELE_SERVER = None            # /spiel – Brettspiele im Browser (eigener Server)
APPSTORE_SERVER = None          # /appstore – Brücke zu NemiView (Store, Apps, debugAI)
# Im Appstore (debugAI, ➕ Neue App): App-Dateien lesen, anlegen und ändern, Seiten ansehen, App-Funktionen nutzen.
APP_WERKZEUGE = frozenset({"plan", "datei_lesen", "datei_bearbeiten", "datei_schreiben", "ordner_erstellen",
                           "ordner_auflisten",
                           "seite_ansehen", "app_liste", "app_aufrufen", "app_pruefen", "anleitung_lesen"})
CHROME_BRIDGE = None            # Empfangsstelle für die Chrome-Erweiterung (127.0.0.1:9000)
# Nur EIN Chat-Zug gleichzeitig – egal ob aus Terminal oder Browser. Schützt den
# gemeinsamen Verlauf (backend.messages) vor Verschachtelung.
TURN_LOCK = asyncio.Lock()

# Sitzungs-Status für die Eingabe-Statusleiste (unten an der Eingabezeile)
#   ctx/ctx_max  -> wie voll das Modell-Gedächtnis ist (Kontext-Balken)
#   cost         -> grob geschätzte Kosten dieser Sitzung in US-Dollar
#   start        -> Startzeit (monotonic) für die Sitzungs-Dauer
SESSION = {"model": "—", "strength": None, "chat": 0, "tokens": 0,
           "ctx": 0, "ctx_max": pricing.DEFAULT_CTX, "cost": 0.0,
           "start": time.monotonic()}
muttersprache.MODELL = lambda: str(SESSION.get("model") or "")    # Erkenner: Format nach der Modellfamilie


def _verlauf_einheitlich(backend, antwort: str) -> None:
    """Aufrufe in der Muttersprache des Modells stehen im Verlauf als ```aktion – nach einem Modellwechsel liest
    das neue Modell nur NemiCLIs eigene Form."""
    neu = actions.einheitlich(antwort)
    msgs = getattr(backend, "messages", None)
    if (neu != antwort and isinstance(msgs, list) and msgs and isinstance(msgs[-1], dict)
            and msgs[-1].get("role") == "assistant" and msgs[-1].get("content") == antwort):
        msgs[-1]["content"] = neu


def _esc_pressed() -> bool:
    """True, wenn der Nutzer gerade Esc gedrückt hat (nicht blockierend, nur Windows)."""
    if not msvcrt:
        return False
    hit = False
    while msvcrt.kbhit():            # alle wartenden Tasten leeren
        if msvcrt.getch() in (b"\x1b",):   # Esc
            hit = True
    return hit


def _taetig(art: str | None) -> None:
    """Status neben dem Bild der Persönlichkeit: denkt / prueft / arbeitet (ui/startseite.py)."""
    try:
        import startseite
        startseite.taetig(art)
    except Exception:
        pass


def _figur_antwort(text: str) -> None:
    """Letzte Antwort an die Figur im eigenen Terminal-Fenster (Rückfrage, freches Zeichen …)."""
    try:
        import figur
        figur.antwort(text)
    except Exception:
        pass


def _abbruch_taste() -> bool:
    """ESC (oder „STOP“ während der Arbeit) seit der letzten Abfrage?"""
    return ui.TUI.consume_abort() if ui.TUI is not None else _esc_pressed()


def _stopp_taste() -> bool:
    """Wie _abbruch_taste, löst aber gleich den Not-Stopp aus."""
    if _abbruch_taste():
        notstopp.ausloesen()
        return True
    return False


def _update_session_meters(in_toks: int, out_toks: int, cache_lesen: int = 0, cache_schreiben: int = 0) -> None:
    """Nach einem Zug die Statusleisten-Werte angleichen: Kontext-Füllung
    (aktuelle Eingabe-Größe ≈ wie voll das Gedächtnis ist) und Kosten."""
    ref = SESSION.get("model")
    SESSION["ctx_max"] = pricing.context_window(ref)
    if in_toks:                                  # echte Zahl vom Anbieter
        SESSION["ctx"] = in_toks + out_toks
    SESSION["cost"] += pricing.cost(ref, in_toks, out_toks, cache_lesen, cache_schreiben)
    SESSION["cache_lesen"] = SESSION.get("cache_lesen", 0) + cache_lesen


def _render(thinking_txt: str, answer: str, think_secs: float | None = None,
            note: str = "", *, done: bool = False):
    """Antwort-Panel, darüber das Denk-Panel (klappt zu, sobald die Antwort beginnt) und
    `note` als Info-Zeile ganz oben."""
    from rich.text import Text
    teile = []
    if note:
        teile.append(Text(note, style="italic muted"))
    if thinking_txt:
        expanded = bool(ui.TUI is not None and ui.TUI.thinking_expanded)
        if ui.TUI is not None:
            ui.TUI.set_thinking(thinking_txt, think_secs, live=not done)
        zu = (done or bool(answer.strip())) and not expanded
        teile.append(ui.thinking_panel(thinking_txt, collapsed=zu, seconds=think_secs,
                                       done=done or bool(answer.strip()), expanded=expanded))
    if answer.strip() or not teile:
        teile.append(ui.assistant_panel(answer))
    return teile[0] if len(teile) == 1 else Group(*teile)


async def _bilder_aus_ergebnis(res, model: str | None):
    """Werkzeug hat Bilder geliefert (bild_ansehen/bildschirm_ansehen): als Data-URIs
    fürs Modell – oder, wenn das Modell nicht sieht, vom Bildbeschreiber (`KI-Modelle/KI-Vision/Sehmodell/`)
    beschreiben lassen (die Beschreibung kommt dann in den Ergebnistext).
    Gibt (uris_oder_None, ergebnis) zurück – ActionResult ist unveränderlich."""
    import dataclasses
    pfade = [Path(x) for x in (getattr(res, "bilder", None) or []) if Path(x).is_file()]
    if not pfade:
        return None, res
    if _modell_sieht(model):
        return await asyncio.to_thread(lambda: [vision.to_data_uri_small(p) for p in pfade]), res
    import bildbeschreiber
    if bildbeschreiber.zustaendig(model):            # Modell ohne Bild-Eingang
        try:
            bloecke = [bildbeschreiber.block(p, await asyncio.to_thread(bildbeschreiber.beschreiben, p))
                       for p in pfade]
        except Exception as e:
            bloecke = [f"(Bildbeschreiber-Fehler: {e})"]
        return None, dataclasses.replace(res, text=res.text.replace(
            "wird dir jetzt als Bild gezeigt", "wurde vom Bildbeschreiber angesehen") + "\n" + "\n\n".join(bloecke))
    return None, dataclasses.replace(res, text=res.text + (
        "(Das aktive Modell sieht keine Bilder – nimm mit /model ein Vision-Modell "
        "oder leg ein Sehmodell unter KI-Modelle/KI-Vision/Sehmodell/ (/vision), dann kann ich es ansehen.)"))


_KOPF_IN_AUSGABE = re.compile(r"(?m)^Ergebnis von '")


def _ergebnisse_verbinden(ergebnisse: list[str]) -> str:
    """Ergebnisse zu einer Nachricht. Nur die erste Zeile eines Ergebnisses darf mit „Ergebnis von '“
    beginnen: solche Zeilen in Ausgaben (Webseiten, Dateien, Befehle) werden eingerückt, damit kein
    Inhalt eine Ergebnis-Grenze vortäuschen kann (lokale Modelle bekommen jede Grenze als Marke)."""
    return "\n\n".join(b[:1] + _KOPF_IN_AUSGABE.sub(" Ergebnis von '", dazwischen.entschaerfen(b[1:]))
                       for b in ergebnisse)


def _result_feedback(tool, result, vorab: str = "") -> str:
    """Status stammt vom Werkzeug, nie aus dem Inhalt seiner Ausgabe. `vorab`: Hinweis des
    Beobachters, der vor dem Inhalt steht (z. B. die Datei hat sich seit dem letzten Lesen geändert)."""
    status = "erfolgreich" if result.ok is True else (
        "fehlgeschlagen" if result.ok is False else "Status ungeprüft")
    code = f", Exitcode {result.returncode}" if result.returncode is not None else ""
    return f"Ergebnis von '{tool}' ({status}{code}):\n{vorab}{result.text}"


# --- Mitdenken: Beobachter (was hat sich geändert?) und Gegenprobe (stimmt die Antwort?) ---

def _schalter(name: str) -> bool:
    try:
        return config.load().get(name, True) is not False
    except Exception:
        return True


def _umgebung() -> dict:
    """Was der Beobachter zwischen zwei Runden vergleicht."""
    try:
        persoenlichkeit = PS.active().name
    except Exception:
        persoenlichkeit = None
    return {"modell": SESSION.get("model"), "persoenlichkeit": persoenlichkeit, "modus": modes.current(),
            "arbeitsordner": os.getcwd(), "chat": getattr(AKTIVER_CTX, "current_chat", None)}


async def _runde_beobachten(melde) -> str:
    """Zu Beginn einer Runde: Hinweis fürs Modell (hinten an die Nachricht), kurz für den Nutzer. Dateien prüfen
    und vergleichen läuft neben der Schleife."""
    if not _schalter("beobachter"):
        return ""
    try:
        text = await asyncio.to_thread(beobachter.runde_hinweis, _umgebung())
    except Exception:
        return ""
    if text and beobachter.letzter_kurz:
        melde("🔄 Seit dem letzten Blick: " + ", ".join(beobachter.letzter_kurz[:5])
              + (" …" if len(beobachter.letzter_kurz) > 5 else ""))
    return text


def _werkzeug_beobachten(tool: str, act: dict, res, melde) -> str:
    """Nach einem Werkzeug: Hinweis, der vor dessen Ergebnis steht (oder leer)."""
    if not _schalter("beobachter"):
        return ""
    try:
        text = beobachter.nach_werkzeug(tool, act, res.text, res.ok)
    except Exception:
        return ""
    if text:
        melde(text.split(":", 1)[0])
    return text


def _gegenprobe(antwort: str, records: list[dict]) -> tuple[str, list[str]] | None:
    """Passt die fertige Antwort zur Werkzeug-Bilanz? (Hinweis fürs Modell, Verdachtsmomente) oder None."""
    if not _schalter("gegenprobe"):
        return None
    try:
        befunde = pruefer.pruefen(antwort, records, modes.READ_TOOLS)
    except Exception:
        return None
    if not befunde:
        return None
    import debugbericht as _DBG
    _DBG.ereignis("Gegenprobe: " + " | ".join(befunde), speicher=False)
    return pruefer.hinweis(befunde), befunde


def _denkwerk_start(backend, denk) -> str:
    """Denk-Hinweis fürs erste Senden der Runde; bei schweren Fragen eine Zeile für den Nutzer.
    Der eigene Motor bekommt die Einschätzung selbst (denk_runde): ob er nachdenkt, hängt vom Chat-Format ab."""
    if hasattr(backend, "denk_runde"):
        backend.denk_runde = denk
    if hasattr(backend, "rollen_anker"):
        backend.rollen_anker = persona.rollen_anker()
    if denk is None or not hasattr(backend, "denk_hinweis"):
        return ""
    backend.denk_hinweis = denkwerk.hinweis(denk, bool(getattr(backend, "denkt_selbst", False)))
    import debugbericht as _DBG
    _DBG.ereignis(f"Denkwerk: {denk.stufe}", speicher=False)
    return "🧭 Denkwerk: knifflige Frage – gründlich nachdenken" if denk.schwer else ""


async def _denkwerk_pruefen(backend, denk, antwort: str, records: list, melde,
                            mit_stopp: bool = True) -> str | None:
    """Prüfer bei schweren Fragen: die Nachricht zum Nachbessern, oder None. Nicht nach Werkzeugen – deren
    Ergebnisse sieht der Prüfer nicht (dort prüft die Gegenprobe)."""
    if records or not denkwerk.pruefen_noetig(denk, antwort) or not hasattr(backend, "ask_once"):
        return None
    melde("⚖️ Prüfer sieht die Antwort durch …")
    aufgabe = asyncio.create_task(denkwerk.pruefen(backend, denk, antwort))
    befund = await (_warten_mit_stopp(aufgabe, ersatz=None) if mit_stopp else aufgabe)
    import debugbericht as _DBG
    _DBG.ereignis("Prüfer: " + ("in Ordnung" if befund is None else befund.replace("\n", " | ")), speicher=False)
    if notstopp.ausgeloest():
        return None
    if befund is None:
        melde("⚖️ Prüfer: in Ordnung")
        return None
    melde("⚖️ Prüfer: " + denkwerk.kurz(befund))
    return denkwerk.nachbessern(befund)


async def _menue_fuer_ki(act: dict) -> "actions.ActionResult":
    """menue_oeffnen: Auswahlmenü eines Befehls öffnen; der Nutzer wählt selbst.
    Gibt zurück, was gewählt wurde – die KI sieht so, ob und was sich geändert hat."""
    import commands as C
    befehl, fehler = C.menue_pruefen(act.get("befehl"))
    ctx = AKTIVER_CTX
    if fehler:
        return actions.ActionResult(fehler, ok=False)
    if ctx is None:
        return actions.ActionResult(f"Kein Menü verfügbar – nenne dem Nutzer den Befehl {befehl}.", ok=False)
    cmd, _, zusatz = befehl.partition(" ")
    ui.info(f"🧭 Öffne {befehl} …")
    if not zusatz:
        gewaehlt = await _untermenue(ctx, cmd)
        if gewaehlt is None:
            return actions.ActionResult(f"Menü {cmd}: der Nutzer hat ohne Auswahl geschlossen.", ok=True)
        zusatz = gewaehlt
    vorher = C.auswahl(cmd)
    if not zusatz:                     # ohne Zusatz direkt ausführen – handle_line zeigte das Menü sonst noch einmal
        await _befehl_ausfuehren(ctx, cmd, "", cmd)
        return actions.ActionResult(f"{cmd} ist geöffnet.", ok=True)
    await handle_line(ctx, f"{cmd} {zusatz}")
    aktiv = [z for z, t, _ in C.auswahl(cmd) if t.lstrip().startswith("✓")]
    stand = f" Jetzt aktiv: {', '.join(aktiv)}." if aktiv and C.auswahl(cmd) != vorher else ""
    return actions.ActionResult(
        f"Menü {cmd} geöffnet, der Nutzer hat gewählt: {(cmd + ' ' + zusatz).strip()}.{stand}", ok=True)


def _aus_leer_geworden(key: str, backend) -> None:
    """Aus der KI ohne Charakter ist eine Persönlichkeit geworden: Sie wird aktiv und das Gespräch geht mit
    demselben Verlauf in ihrem eigenen Profil weiter."""
    ctx = AKTIVER_CTX
    PS.set_active(key)
    config.update(leer_offen="")
    if ctx is None:
        return
    if backend is not ctx.backend:                 # Gespräch eines anderen Fensters: Terminal nur umstellen
        _neuer_chat_nach_wechsel(ctx)
        return
    ctx.current_chat = chatstore.next_id()
    ctx.sync_session()
    _startseite_wechsel()


async def _entwurf_fuer_ki(act: dict, zeigen, backend=None) -> "tuple[actions.ActionResult, str]":
    """charakter_entwurf: Vergleich zeigen, der Nutzer wählt; nur „Einfügen“ schreibt. In jedem Modus gefragt.
    `zeigen(entwurf, warnung)` zeigt den Entwurf der jeweiligen Oberfläche und gibt die Wahl zurück.
    Ergebnis: (Rückmeldung an die KI, kurze Zeile für den Nutzer)."""
    import charakter_entwurf as CE
    if vonsichaus.in_runde() or _NUR_WERKZEUGE is not None:       # niemand da, der klicken könnte
        res = await actions.run(act)
        return res, res.text
    try:
        entwurf = await asyncio.to_thread(CE.bauen, act)
    except (ValueError, OSError) as e:
        return actions.ActionResult(f"Kein Entwurf gezeigt: {e}", ok=False), f"Kein Entwurf: {e}"
    warnung = ("⚠ In diesem Gespräch kam Text aus dem Netz – schau genau hin, ob das wirklich von euch ist."
               if actions._web_taint else "")
    wahl = await zeigen(entwurf, warnung)
    if notstopp.ausgeloest() or wahl not in (CE.EINFUEGEN, CE.AENDERN, CE.PROBEBILD):
        wahl = CE.VERWERFEN
    if wahl == CE.VERWERFEN:
        CE.verwerfen(entwurf)
    if wahl == CE.EINFUEGEN:
        try:
            pfad = await asyncio.to_thread(CE.eintragen, entwurf)
            if entwurf.pfad is None and PS.ist_leer():
                _aus_leer_geworden(pfad.stem, backend)
                return actions.ActionResult(CE.geworden(entwurf), ok=True), f"🌱 Eingetragen – das ist jetzt {entwurf.name}."
        except (ValueError, OSError) as e:
            return (actions.ActionResult("Der Nutzer hat auf „Einfügen“ geklickt, eingetragen wurde aber nichts: "
                                         f"{e}", ok=False), f"Nicht eingetragen: {e}")
    protokoll.schreibe("charakter_entwurf", CE.titel(entwurf), "success" if wahl == CE.EINFUEGEN else "rejected",
                       veraendernd=True, wer=PS.active().name)
    return actions.ActionResult(CE.rueckmeldung(entwurf, wahl), ok=True), CE.KURZ[wahl]


def _finish_record(record, result) -> None:
    record["status"] = "success" if result.ok is True else (
        "failed" if result.ok is False else "unverified")


def _close_records(records) -> None:
    for record in records:
        if record["status"] == "running":
            record["status"] = "unverified"
    try:
        stats.record_tools(records)
    except Exception:
        pass


# --- Freigabe einer Aktion (für Terminal, WebUI und Helfer dieselbe) --------
# Risikostufe bestimmt Frage und Optionen, `befehl` außerhalb der Whitelist fragt zweimal,
# Löschen hat eine Obergrenze, harmlose Änderungen einer Runde werden gebündelt.

async def _befehle_vorpruefen(acts: list[dict]) -> None:
    """Die offene Liste startet den PowerShell-Parser: nicht in der Hauptschleife. Das Ergebnis bleibt gemerkt."""
    import shellfrei
    for a in acts:
        if a.get("tool") == "befehl":
            await asyncio.to_thread(shellfrei.grund, actions._befehl_text(a))


async def _freigabe(act: dict, *, frage, pruefe, zeige_aktion, wer: str,
                    frei: set | None = None, abgelehnt: set | None = None):
    """Entscheidet, ob `act` laufen darf.
    Gibt ("run", None) zurück, wenn ausgeführt werden soll; sonst
    ("block"/"stopp"/"rejected"/"no_run", ActionResult) – die Aktion läuft nicht,
    das Ergebnis geht ans Modell. Protokoll für die Nicht-Ausführung ist erledigt.
    frei/abgelehnt: ids der Aktionen aus der Sammelfrage (sicherheit.buendel)."""
    await _befehle_vorpruefen([act])
    tool = act.get("tool")
    desc = actions.describe(act)
    stufe = sicherheit.stufe(act)
    urteil = modes.decide(act, actions.needs_confirm(act))
    if urteil == "block":                        # 👁 Nur Lesen: nicht mal fragen
        res = actions.ActionResult(modes.block_message(act), ok=False)
        zeige_aktion(desc, False, act)
        protokoll.schreibe(tool, desc, "blocked", veraendernd=actions.needs_confirm(act),
                           wer=wer, stufe=stufe)
        return "block", res
    import hintergrund as _HG
    if (belegt := _HG.sperre(tool)):              # Grafikkarte belegt: nicht mal fragen
        res = actions.ActionResult(belegt, ok=False)
        zeige_aktion(desc, False, act)
        protokoll.schreibe(tool, desc, "blocked", veraendernd=actions.needs_confirm(act), wer=wer,
                           stufe=stufe, ergebnis=belegt)
        return "block", res
    if (stopp := sicherheit.grenze_pruefen(act)):     # Obergrenze: STOPP vor der Frage
        res = actions.ActionResult(stopp, ok=False)
        zeige_aktion(desc, False, act)
        protokoll.schreibe(tool, desc, "blocked", veraendernd=True, wer=wer, stufe=stufe,
                           ergebnis=stopp)
        return "stopp", res
    if abgelehnt and id(act) in abgelehnt:
        protokoll.schreibe(tool, desc, "rejected", veraendernd=True, wer=wer, stufe=stufe)
        return "rejected", None
    confirm = (urteil == "ask" and not _immer_erlaubt(act) and not (frei and id(act) in frei))
    if confirm and browserhand.ohne_frage(act):     # Browser-Hand: „Ja, auf dieser Seite“ gilt bis Antwortende
        confirm = False
        act["_frei"] = "auf dieser Seite freigegeben"
        desc = actions.describe(act)
    if confirm and sicherheit.arbeitsbereich(act):
        # Im eigenen Daten-Ordner ohne Rückfrage; Protokoll und Papierkorb bleiben.
        confirm = False
        act["_frei"] = "Arbeitsbereich"
        desc = actions.describe(act)
    if confirm and vertrauen.darf(act):             # vom Nutzer freigegeben: nur Neues und Eigenes der KI
        confirm = False
        act["_frei"] = "von dir freigegeben"
        desc = actions.describe(act)
    if confirm or tool not in webanzeige.WERKZEUGE or not getattr(zeige_aktion, "web_live", False):
        zeige_aktion(desc, confirm, act)      # sonst zeigt die lebendige Web-Zeile (_web_live) das Ziel selbst
    if not confirm:
        return "run", None
    try:
        preview = await asyncio.to_thread(actions.confirmation_preview, act)
    except (ValueError, OSError) as exc:
        res = actions.ActionResult(f"Vorschau nicht möglich: {exc}", ok=False)
        return "no_run", res
    bereich = vertrauen.bereich(act)                # hier gibt es „Immer ja, nicht mehr fragen“
    if preview is not None:
        titel = ("Skill prüfen" if tool in actions.SKILL_AENDERN
                 else "Einstellung prüfen" if tool == "einstellung_aendern"
                 else "Theme prüfen" if tool == "theme_erstellen" else "Dateiänderung prüfen")
        antwort = await (pruefe(titel, preview, immer=True) if bereich else pruefe(titel, preview))
        choice = antwort if bereich and antwort == "immer" else "yes" if antwort else "no"
    else:
        choice = await frage(sicherheit.frage(act), [("yes", "Ja"), vertrauen.IMMER, ("no", "Nein")] if bereich
                             else sicherheit.optionen(act))
        if choice == "yes" and sicherheit.doppelt_fragen(act):
            zweite, optionen = sicherheit.zweite_frage(act)
            choice = await frage(zweite, optionen)
    if choice == "seite":                       # Browser-Hand: dieser Host, bis die Antwort fertig ist
        browserhand.seite_freigeben(act)
        choice = "yes"
    if bereich and choice == "immer":
        _immer_freigeben(bereich)
        choice = "yes"
    if choice not in ("yes", "always"):
        protokoll.schreibe(tool, desc, "rejected", veraendernd=True, wer=wer, stufe=stufe)
        return "rejected", None
    if tool == "charakter_aendern":
        act["_kern_ja"] = True                # der Nutzer hat diese Änderung gesehen (auch am gesperrten Kern)
    if tool == "entpacken":
        act["_entpacken_ja"] = True           # nur hier gesetzt: das Werkzeug läuft ohne dieses Ja nicht
    if choice == "always":
        AUTO_ALLOW.add(tool)
    return "run", None


def _immer_freigeben(bereich: str) -> None:
    if vertrauen.setzen(bereich, True):
        ui.info(f"✅ {vertrauen.titel(bereich)}: ab jetzt ohne Frage. Ändern kannst du es in /control auf der Seite Freigaben.")
    else:
        ui.warn("Nicht gespeichert – die Einstellungsdatei ist gerade gesperrt. Dieses Mal läuft es.")


def _immer_erlaubt(act: dict) -> bool:
    """„Immer erlauben“ gilt je Werkzeug, aber nur für Aufrufe, bei denen die Frage selbst „Immer“
    anbieten würde – ein später riskanter Aufruf desselben Werkzeugs fragt wieder."""
    return (act.get("tool") in AUTO_ALLOW
            and any(w == "always" for w, _ in sicherheit.optionen(act))
            and not sicherheit.steuerdatei_grund(act) and not actions.fremd_grund(act))


async def _buendel_freigabe(acts: list[dict], frage) -> tuple[set, set]:
    """Sammelfrage für mehrere harmlose Änderungen in einer Runde.
    Gibt (freigegebene ids, abgelehnte ids) zurück – leer, wenn es nichts zu bündeln gab
    oder der Nutzer einzeln gefragt werden will."""
    await _befehle_vorpruefen(acts)

    def _fragt(a: dict) -> bool:
        return (modes.decide(a, actions.needs_confirm(a)) == "ask"
                and not _immer_erlaubt(a)
                and not vertrauen.darf(a)
                and not sicherheit.steuerdatei_grund(a))      # Wächter fragt einzeln, mit Grund
    idx = sicherheit.buendel(acts, _fragt)
    if not idx:
        return set(), set()
    text, optionen = sicherheit.buendel_frage(acts, idx, actions.describe)
    bereiche = {vertrauen.bereich(acts[i]) for i in idx}
    if None not in bereiche:
        optionen.insert(1, vertrauen.IMMER)
    wahl = await frage(text, optionen)
    ids = {id(acts[i]) for i in idx}
    if wahl == "immer" and None not in bereiche:
        for k in sorted(bereiche):
            _immer_freigeben(k)
        return ids, set()
    if wahl == "all":
        return ids, set()
    if wahl == "no":
        return set(), ids
    return set(), set()


_ABGELEHNT_TEXT = ("Aktion '{tool}' wurde vom Nutzer ABGELEHNT. "
                   "Führe sie nicht aus und frage, wie es weitergehen soll.")


# --- Helfer-Agenten ---------------------------------------------------------
# Bis zu 5 parallel. Ihre Aktionen laufen über dieselben Regeln wie die des
# Haupt-Agenten (Modus, Bestätigung, AUTO_ALLOW) – nur die Anzeige trägt den
# Helfer-Namen. Damit sich fünf Helfer nicht gleichzeitig mit Rückfragen ins
# Wort fallen, fragt immer nur EINER (Lock); reine Lese-Aktionen laufen parallel.
HELFER_LOCK = asyncio.Lock()
_HELFER_NUR_CLOUD = ("Helfer-Agenten gibt es nur mit einem Cloud-Modell – ein lokales Modell "
                     "hat keinen Platz für einen zweiten Kontext. Mach die Aufgabe selbst, "
                     "Schritt für Schritt.")


def _helfer_executor(records: list, *, zeige_aktion, zeige_ergebnis, frage, pruefe, warne
                     ) -> "subagents.Executor":
    """Baut den Ausführer für Helfer-Aktionen. Die fünf Callbacks kapseln nur die
    Anzeige (Terminal-Panels bzw. WebUI-Ereignisse); die Entscheidungslogik ist
    für beide gleich."""

    async def execute(act: dict, lab: str) -> str:
        tool = act.get("tool")
        if notstopp.ausgeloest():                   # nach ESC startet auch kein Helfer mehr ein Werkzeug
            records.append({"tool": tool, "status": "not_run"})
            return notstopp.GESPERRT_TEXT

        async def _pruefe(titel, preview, immer=False):      # Helfer bekommen nie „Immer ja“ (vertrauen.bereich)
            return (await pruefe(f"{lab}: {titel}", preview)) in ("yes", True)

        async def _frage(text, optionen):
            return await frage(f"{lab}: {text}", optionen)

        async with HELFER_LOCK:
            lage, res = await _freigabe(
                act, frage=_frage, pruefe=_pruefe,
                zeige_aktion=lambda d, c, _a: zeige_aktion(f"🤝 {lab}: {d}", c),
                wer=f"Helfer {lab}")
        if lage == "rejected":
            warne(f"{lab}: Aktion abgelehnt.")
            records.append({"tool": tool, "status": "rejected"})
            return (f"Aktion '{tool}' wurde vom Nutzer ABGELEHNT. "
                    "Führe sie nicht aus und vermerke das in deinem Bericht.")
        if lage != "run":
            zeige_ergebnis(res.text, None if lage == "block" else False, None)
            records.append({"tool": tool, "status": "not_run"})
            return _result_feedback(tool, res)
        record = {"tool": tool, "status": "running"}
        records.append(record)
        res = await actions.run(act)
        _finish_record(record, res)
        zeige_ergebnis(res.text, res.ok, res.returncode)
        protokoll.schreibe(tool, actions.describe(act), record["status"],
                           veraendernd=actions.needs_confirm(act), wer=f"Helfer {lab}",
                           ergebnis=res.text, stufe=sicherheit.stufe(act))
        return _result_feedback(tool, res)

    return execute


async def _helfer_lauf(act: dict, backend, records: list, execute, zeige_start, zeige_bericht,
                       frage) -> str:
    """Führt die Aktion `subagenten` aus und liefert die Rückmeldung fürs Modell.
    Sicherheitsstufe (/subagenten): off -> gesperrt, an -> Nutzer fragen, auto -> los."""
    helfer = subagents.normalize(act)
    if not helfer:
        return "Keine Helfer angegeben (Feld `helfer`: Liste aus {rolle, aufgabe})."
    if not subagents.passt_zu(backend):
        records.append({"tool": "subagenten", "status": "not_run"})
        return _HELFER_NUR_CLOUD
    stufe = subagents.stufe()
    if stufe == "off":
        records.append({"tool": "subagenten", "status": "not_run"})
        return ("Helfer-Agenten sind AUS (der Nutzer hat sie mit /subagenten off gesperrt). "
                "Mach die Aufgabe selbst, Schritt für Schritt.")
    zeige_start(helfer)
    if stufe == "an":
        choice = await frage(
            f"{len(helfer)} Helfer losschicken?",
            [("yes", "Ja, losschicken"),
             ("auto", "Ja – und künftig nicht mehr fragen (/subagenten auto)"),
             ("no", "Nein")])
        if choice == "auto":
            subagents.set_stufe("auto")
        elif choice != "yes":
            records.append({"tool": "subagenten", "status": "rejected"})
            return ("Der Nutzer hat das Losschicken der Helfer ABGELEHNT. "
                    "Mach die Aufgabe selbst oder frag, wie es weitergehen soll.")
    record = {"tool": "subagenten", "status": "running"}
    records.append(record)
    lauf = asyncio.ensure_future(subagents.run(helfer, backend, execute))
    while not lauf.done():                          # ESC bricht alle Helfer sofort ab
        if _esc_jetzt():
            lauf.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await lauf
            record["status"] = "not_run"
            return "⏹ Die Helfer wurden mit ESC abgebrochen."
        await asyncio.wait({lauf}, timeout=0.1)
    res_list = lauf.result()
    record["status"] = "unverified"      # Berichte sind Modelltext; die Aktionen selbst stehen einzeln in records
    teile = []
    for i, (h, bericht) in enumerate(res_list, 1):
        zeige_bericht(i, h, bericht)
        teile.append(f"{subagents.label(i, h)}\nAuftrag: {h['aufgabe']}\nBericht:\n{bericht}")
    return "Berichte der Helfer-Agenten:\n\n" + "\n\n".join(teile)


# --- Recherche ----------------------------------------------------------------
def _recherche_plan_text(teilfragen: list[str]) -> str:
    return "🔬 Recherche – Teilfragen (Esc stoppt):\n" + "\n".join(
        f"    {i}. {t}" for i, t in enumerate(teilfragen, 1))


async def _recherche_lauf(act: dict, backend, records: list, melde, plan_zeigen,
                          abbruch=lambda: False, fortschritt=None, leiste=None) -> str:
    """Führt das Werkzeug `recherche` aus und liefert die Rückmeldung fürs Modell.
    fortschritt(stand): Stand der Schritt-Leiste (Fenster). leiste(): Kontext, der eine Funktion
    zeigen(stand, sekunden) liefert (Terminal, läuft mit der Zeit mit)."""
    import recherche
    import webfetch
    frage = " ".join(str(act.get("frage") or "").split())
    if not frage:
        return "Fehler: Feld `frage` fehlt für 'recherche'."
    if modes.decide(act, False) == "block":
        records.append({"tool": "recherche", "status": "not_run"})
        return "Recherche ist in diesem Modus gesperrt (sie speichert einen Bericht)."
    if not hasattr(backend, "ask_messages"):
        return "Mit diesem Modell geht die Recherche nicht (keine Einzelantworten)."
    if not webfetch.search_available():
        return ("Die Recherche braucht die Web-Suche (Ollama-Schlüssel). "
                "Sag dem Nutzer, dass er sie mit /web key einrichtet.")
    lokal = type(backend).__name__ == "GgufChat" or getattr(backend, "provider_id", "") == "ollama"

    async def ask(prompt: str, system: str) -> str:
        return await backend.ask_messages(system, [{"role": "user", "content": prompt}])

    actions.fremdinhalt()                     # Bericht stammt aus Fremdquellen: Netz-Taint wie web_lesen
    record = {"tool": "recherche", "status": "running"}
    records.append(record)
    beginn, letzter = time.monotonic(), {}
    with (leiste() if leiste else contextlib.nullcontext(None)) as zeigen:

        def melden(stand: dict) -> None:
            letzter.update(stand)
            if fortschritt:
                fortschritt(dict(stand))
            if zeigen:
                zeigen(dict(letzter), time.monotonic() - beginn)

        async def ticken() -> None:                  # Radar und Zeit laufen auch zwischen den Schritten
            while True:
                await asyncio.sleep(0.25)
                if letzter:
                    zeigen(dict(letzter), time.monotonic() - beginn)

        umgebung = recherche.Umgebung(ask=ask, plan_zeigen=plan_zeigen, melde=melde, parallel=not lokal,
                                      lokal=lokal, abbruch=abbruch, fortschritt=melden)
        ticker = asyncio.create_task(ticken()) if zeigen else None
        try:
            stand = await recherche.lauf(frage, umgebung, Path(paths.DATEN) / "Berichte", act.get("tiefe") or 1)
        except asyncio.CancelledError:
            record["status"] = "failed"
            raise
        except Exception as exc:
            record["status"] = "failed"
            return f"Recherche fehlgeschlagen: {exc}"
        finally:
            if ticker:
                ticker.cancel()
    record["status"] = "unverified" if stand.pfad else "not_run"
    protokoll.schreibe("recherche", f"Recherche: {frage}", record["status"], veraendernd=False,
                       wer=PS.active().name,
                       ergebnis=stand.abgebrochen or (stand.pfad.name if stand.pfad else None))
    return recherche.ergebnis_fuers_modell(stand)


def _bild_vorschau(text_mit_pfad: str, title: str | None = None) -> None:
    """Zeigt das zuletzt genannte Bild aus einem Ergebnistext als Pixel-Block.
    Fehler sind hier egal – die Vorschau ist Bonus, nie Pflicht."""
    try:
        pfade = vision.find_images(text_mit_pfad or "")
        if pfade:
            ui.show_image_preview(pfade[-1], title)
    except Exception:
        pass


_LETZTE_ANTWORT = [""]           # für /voice text


def _voice_an() -> bool:
    try:
        import stimme
        return stimme.modus() == "an"
    except Exception:
        return False


def _kurzfassung(text: str) -> str:
    """Sprachmodus: nur der Anfang der Antwort auf dem Bildschirm – den Rest hört man."""
    erste = re.split(r"(?<=[.!?…])\s+|\n", text.strip(), maxsplit=1)[0].strip()
    if len(erste) > 120:
        erste = erste[:117].rsplit(" ", 1)[0] + " …"
    return f"{erste}\n\n_🔊 … den Rest hörst du · /voice text zeigt alles_"


def _vorlesen_auto(text: str | None) -> None:
    """Modus „an“ (/voice an): die fertige Antwort vorlesen."""
    try:
        import stimme
        if text and stimme.modus() == "an":
            stimme.sagen(text)
    except Exception:
        pass


def _stimme_stopp() -> None:
    try:
        import stimme
        if stimme.spricht():
            stimme.stopp()
    except Exception:
        pass


def _hintergrund_hinweise() -> str:
    """Notizen aus dem Hintergrund; steht Netz-Inhalt darin, gilt die Netz-Sperre schon in dieser Runde."""
    text = lernschleife.hinweise_abholen(PS.active().key)
    if fremddaten.im_text(text):
        actions.fremdinhalt()
    return text


async def converse(backend, user_text: str, images: list[str] | None = None) -> list[dict]:
    """Eine Nutzer-Runde; gibt die Werkzeugbilanz zurück (tool, status)."""
    records = []
    ersatzbank.abholen()              # ein nicht abgeholter Rauswurf gilt nicht für die neue Runde
    persona.runde_beginnt(user_text)  # Gedächtnissuche dieser Runde: mit der Nachricht, nicht mit Werkzeug-Ergebnissen
    indexdb.unterbrechen()           # Bibliothekar gibt Encoder und CPU für die Antwort frei
    _stimme_stopp()                  # neue Frage: laufendes Vorlesen endet
    # neue Nutzer-Runde: Netz-Sperre nur, solange Netz-Inhalt noch im Verlauf steht
    actions.reset_taint(actions.fremd_im_verlauf(getattr(backend, "messages", None)))
    _abbruch_taste()                 # ein liegengebliebenes ESC gilt nicht für die neue Runde
    stop = notstopp.ist_stop(user_text)
    notstopp.runde_beginnt(stop)     # „STOP“ als Nachricht: nur bestätigen; die Todo-Liste bleibt für „weiter“
    denk = None if stop else denkwerk.runde(user_text)   # wie viel nachgedacht wird, nach der Nachricht selbst
    offen = plan.runde_neu()         # offene Todo-Liste läuft weiter, sonst beginnt eine neue
    mitschrift.nutzer(user_text)     # F12 soll das ganze Gespräch sichern können
    frage_nutzer, antwort_vorher = user_text, mitschrift.letzte_antwort()
    if offen:
        _plan_zeigen()
    user_text += "" if stop or images else persona.mal_vorschlag(frage_nutzer)   # Bausteine für schönere Bilder
    user_text += plan.runden_hinweis()  # offene Liste bzw. offenes Ziel
    user_text += ("\n\n" + notstopp.STOP_RUNDE) if stop else notstopp.hinweis_abholen()
    user_text += _hintergrund_hinweise()                             # was im Hintergrund geschah
    user_text += _neuigkeiten(PS.active().key)                       # nach einem Update: was neu ist
    user_text += await _runde_beobachten(ui.info)                    # was sich seit dem letzten Blick geändert hat
    user_text += kiwertung.notiz_abholen()                           # ➕/➖ des Nutzers zur letzten Antwort
    try:                                                             # was sie an der anderen Stelle erlebte
        user_text += erlebnisse.fuer_runde(not getattr(backend, "messages", None))
    except Exception:
        pass
    user_text += gesetzbuch.erinnerung(antwort=antwort_vorher)       # alle Gesetze; ein Verstoß eben zählt extra
    if coding.aktiv() and coding.ist_ende_ansage(user_text):
        _coding_beenden()
    import debugbericht as _DBG
    _DBG.ereignis(f"Runde: {len(user_text)} Zeichen, {len(images or [])} Bild(er)")
    notstopp.runde_aktiv(True)
    try:
        await _mit_notbremse(_schleife(backend, user_text, images, records, denk, _terminal_ausgabe()), backend)
        if notstopp.ausgeloest():
            await _nach_notstopp()
        elif (antwort := mitschrift.letzte_antwort()) and antwort != antwort_vorher:
            try:                                                     # die Kugel soll davon wissen
                erlebnisse.nach_runde(frage_nutzer, antwort)
            except Exception:
                pass
    finally:
        notstopp.runde_aktiv(False)
        if hasattr(backend, "denk_hinweis"):
            backend.denk_hinweis = ""        # nicht abgeholt (Abbruch, Fehler): gilt nicht für die nächste Runde
        if hasattr(backend, "rollen_anker"):
            backend.rollen_anker = ""
        _close_records(records)
        _DBG.ereignis("Runde fertig")
        if plan.neu_seit_anzeige():          # Endstand der Todo-Liste
            _plan_zeigen()
        ui.console.print(ui.execution_receipt(records))
    return records


async def _nach_notstopp() -> None:
    """Nach ESC/STOP: zeigen, was schon geändert ist. Nichts wird zurückgedreht und nichts gefragt – nach einem
    Versehen soll es mit „weiter“ einfach weitergehen; einzeln zurück geht mit /undo."""
    ui.warn(notstopp.bericht())


_NICHT_ABGEWARTET = object()


def _loslassen(task: "asyncio.Task", ersatz=_NICHT_ABGEWARTET):
    """Nach ESC: das Werkzeug nicht mehr abwarten. Sein Faden endet von selbst (Befehle und Sandbox-Code sind
    schon beendet, Motoren halten beim nächsten Rechenschritt an); sein Ergebnis zählt nicht mehr."""
    task.add_done_callback(lambda t: t.cancelled() or t.exception())   # Fehler später nicht als „unabgeholt“ melden
    if ersatz is _NICHT_ABGEWARTET:
        return actions.ActionResult("⏹ Mit ESC abgebrochen – nicht mehr abgewartet.", ok=False)
    return ersatz


def _esc_jetzt() -> bool:
    """ESC (oder STOP) während der Runde? Löst den Not-Stopp aus und sagt, ob er gilt."""
    if _abbruch_taste():
        notstopp.ausloesen()
    return notstopp.ausgeloest()


async def _warten_mit_stopp(task: "asyncio.Task", ersatz=_NICHT_ABGEWARTET):
    """Werkzeug abwarten und dabei auf ESC/STOP lauschen – nach ESC wird nicht weiter gewartet."""
    while not task.done():
        if _esc_jetzt():
            return _loslassen(task, ersatz)
        await asyncio.sleep(0.1)
    return await task


async def _web_live(act: dict) -> "actions.ActionResult":
    """Web-Werkzeug mit lebendiger Zeile: „🌐 sucht im Netz ◜ „…“ · 2,1 s“ (Radar und Zeit laufen mit)."""
    info = webanzeige.laeuft(act)
    task = asyncio.create_task(actions.run(act))
    beginn = time.monotonic()
    with ui.live_view(ui.web_laeuft(info, 0.0)) as live:
        while not task.done():
            if _esc_jetzt():
                return _loslassen(task)
            live.update(ui.web_laeuft(info, time.monotonic() - beginn))
            await asyncio.sleep(0.15)
    return await task


async def _mit_notbremse(lauf, backend=None):
    """ESC hat Vorrang vor allem: Die Runde läuft als eigene Aufgabe, daneben wacht diese Schleife. Nach ESC
    darf die Runde NOTBREMSE_S lang sauber enden (Antwort, Werkzeug, Rückfrage hören von selbst auf) – wartet
    sie dann noch auf etwas (Helfer, Modell, Netz), wird sie abgebrochen. Gelöscht wird dabei nichts."""
    token = notstopp.vordergrund(True)                 # Werkzeug-Fäden dieser Runde erben das
    try:
        aufgabe = asyncio.ensure_future(lauf)
    finally:
        notstopp.vordergrund_ende(token)
    try:
        while not aufgabe.done():
            if ui.TUI is None and _esc_pressed():         # klassisches Terminal: die Taste selbst lesen
                notstopp.ausloesen()
            if notstopp.ausgeloest():
                fertig, _ = await asyncio.wait({aufgabe}, timeout=notstopp.NOTBREMSE_S)
                if not fertig:
                    aufgabe.cancel()
                    with contextlib.suppress(asyncio.CancelledError, Exception):
                        await aufgabe
                    _verlauf_schliessen(backend)
                    return None
                break
            await asyncio.wait({aufgabe}, timeout=0.1)
    except asyncio.CancelledError:                    # Zeitlimit des Aufrufers oder Programmende, nicht ESC
        aufgabe.add_done_callback(lambda t: t.cancelled() or t.exception())
        aufgabe.cancel()
        try:
            await asyncio.wait({aufgabe}, timeout=notstopp.NOTBREMSE_S)   # das Backend räumt erst seinen Verlauf auf
        finally:
            _verlauf_schliessen(backend, "(abgebrochen)", "⏹ Runde abgebrochen.")
        raise
    if aufgabe.cancelled():                           # nicht durch ESC: wie bisher weiterreichen
        raise asyncio.CancelledError()
    return aufgabe.result()


def _verlauf_schliessen(backend, text: str = "(mit ESC abgebrochen)",
                        notiz: str = "⎋ Vom Nutzer mit ESC abgebrochen.") -> None:
    """Nach dem harten Abbruch: Endet der Verlauf mit einer Nachricht an die KI, bekommt sie eine Antwort –
    sonst stünden beim nächsten Mal zwei Nutzer-Nachrichten hintereinander."""
    nachrichten = getattr(backend, "messages", None)
    if nachrichten and nachrichten[-1].get("role") == "user":
        nachrichten.append({"role": "assistant", "content": text})
    try:
        mitschrift.notiz(notiz)
    except Exception:
        pass


def _ankunft_melden(ankunft: dict, denk_zeichen: int, gesamt: float) -> None:
    """Wann kamen Denken und Antwort an (Sekunden ab Absenden) – zeigt, ob Wartezeit vor dem
    Anbieter liegt oder das Denken gesammelt statt fortlaufend eintrifft."""
    import debugbericht as _DBG
    teile = []
    if ankunft["denken"] is not None:
        teile.append(f"Denken ab {ankunft['denken']:.1f} s ({ankunft['stuecke']} Stücke, {denk_zeichen} Zeichen)")
    if ankunft["antwort"] is not None:
        teile.append(f"Antwort ab {ankunft['antwort']:.1f} s")
    _DBG.ereignis("Schritt: " + " · ".join(teile + [f"fertig nach {gesamt:.1f} s"]), speicher=False)


_HINTERGRUND_TITEL = {"bild_serie": "🎨 male deine Serie",
                      "kugel_anziehen": "👗 male dein Kugel-Outfit", "backup_erstellen": "💾 sichere",
                      "lora_trainieren": "🧬 trainiere deine LoRA",
                      "coding_lora_trainieren": "🧠 trainiere das Coding-LoRA",
                      "musik_machen": "🎵 komponiere deinen Song", "musik_cover": "🎵 spiele das Cover ein"}
_FORTSCHRITT_WERKZEUGE = ("bild_malen", "bild_serie", "kugel_anziehen", "backup_erstellen",
                          "llamacpp_holen")


def _auto_anzeigen(backend) -> None:
    """Kopfzeile bei /staerke auto: die Stufe, die gerade gilt („auto · normal“)."""
    if getattr(backend, "strength", None) == reasoning.AUTO and SESSION.get("strength"):
        SESSION["strength"] = M.anzeige(reasoning.AUTO)


async def _antworten_mit_reserve(aus: dict, backend, next_input, imgs):
    """Antwort holen. Kann der eigene Motor das Modell nicht laden und ist die llama.cpp-Reserve
    eingerichtet, wird erst gefragt; mit Ja lädt die Reserve das Modell und antwortet."""
    try:
        return await aus["antworten"](backend, next_input, imgs)
    except llamareserve.ReserveFrage as frage:
        wahl = await aus["frage"](frage.frage, [("ja", f"Ja, mit llama.cpp {llamareserve.aktiv()}"),
                                                ("nein", "Nein")])
        if wahl != "ja":
            aus["warn"](str(frage))
            return None
        import gguflokal
        # Die Wahl gilt erst, wenn das Laden über llama.cpp gelingt – sonst bliebe ein Modell, das keiner der
        # beiden Motoren lädt, dauerhaft auf llama.cpp gestellt.
        gguflokal.motor_setzen(frage.name, gguflokal.LLAMACPP)
        aus["info"](f"🦙 {frage.name} lädt über llama.cpp {llamareserve.aktiv()} "
                    "(zurück zum eigenen Motor: /model).")
        try:
            return await aus["antworten"](backend, next_input, imgs)
        except BaseException as exc:
            if not gguflokal.laeuft_ueber_reserve(frage.name):
                gguflokal.motor_setzen(frage.name, gguflokal.EIGEN)
            if isinstance(exc, llamareserve.ReserveFrage):   # kann nicht vorkommen, aber nie im Kreis fragen
                aus["warn"](str(exc))
                return None
            raise


async def _schleife(backend, user_text, images, records, denk, aus: dict) -> None:
    """Die Aktions-Schleife für Terminal und Fenster: antworten → ggf. handeln → weiter.
    images (base64-Data-URIs) gehen nur beim ERSTEN Schritt mit. denk: Einschätzung des Denkwerks
    (Hinweis beim ersten Senden, Prüfer am Ende). aus: Anzeige, Rückfragen und Ausführen mit Fortschritt
    (_terminal_ausgabe / _web_ausgabe) – die Entscheidungen fallen hier, für beide gleich."""
    if (zeile := _denkwerk_start(backend, denk)):
        aus["info"](zeile)
    reasoning.auto_neu()                     # /staerke auto: jede Nachricht beginnt unten
    _auto_anzeigen(backend)
    next_input = user_text
    first = True
    naechste_bilder: list = []
    seen: set[str] = set()                   # geglückte Lese-Aktionen seit der letzten Änderung: nur einmal
    nur_gelesen = True                       # bisher nur Lese-Werkzeuge? -> längere Leine
    basis = 0                                # ab diesem Schritt zählt die Bremse
    marke = (coding.marke(), plan.marke())   # Todo-Fortschritt (Coding-Assistent bzw. Todo-Liste)
    frage_halt = False
    gegenprobe_gemacht = False               # höchstens eine Gegenprobe je Runde
    block_nachgefragt = False                # unlesbarer Aktionsblock: höchstens einmal neu anfordern
    leer_am_stueck = 0                       # Antworten ohne Text und ohne Aktion hintereinander
    gestupst = False                         # angekündigt, aber nichts aufgerufen: höchstens einmal je Runde
    rolle_gestupst = False                   # dritte Person statt Ich-Form: höchstens einmal je Runde
    coding_frei = coding.frei()              # Coding-Freigabe „frei“: durcharbeiten, nur der Kreis bremst
    gesamt = CODING_FREI_MAX_STEPS if coding_frei else (CODING_MAX_STEPS if coding.aktiv() else MAX_LESE_STEPS)
    kreis_spur: dict[tuple, int] = {}        # (Aktion, Ergebnis) → wie oft in dieser Runde
    fehler_am_stueck = 0
    im_kreis = False
    for schritt in itertools.count():
        if notstopp.ausgeloest():            # Not-Stopp: kein weiterer Schritt
            return
        if plan.aktuell() is not None:
            gesamt = max(gesamt, SERIE_MAX_STEPS)
        if schritt > gesamt:
            break
        bremse = not coding_frei and schritt - basis >= _schritt_grenze(nur_gelesen)
        letzter = (bremse or schritt >= gesamt or frage_halt
                   or im_kreis)              # Extra-Runde: nur noch zusammenfassen / fragen
        if frage_halt:
            next_input = next_input + _FRAGE_HALT_NOTE
        elif im_kreis:
            next_input = next_input + _KREIS_NOTE
        elif letzter:
            next_input = next_input + _STEP_LIMIT_NOTE

        # 1) Antwort holen (Denken + Text getrennt)
        imgs = images if first else (naechste_bilder or None)
        first = False
        naechste_bilder = []
        r = await _antworten_mit_reserve(aus, backend, next_input, imgs)
        if r is None:                        # Fehler schon gemeldet
            return
        SESSION["tokens"] += r["tokens"]
        cache = (r.get("cache_lesen", 0), r.get("cache_schreiben", 0))
        _update_session_meters(r["eingabe"], r["tokens"], *cache)
        try:
            stats.record_turn(SESSION.get("model"), PS.active().name, modes.current(),
                              r["eingabe"], r["tokens"],
                              pricing.cost(SESSION.get("model"), r["eingabe"], r["tokens"], *cache))
        except Exception:
            pass
        if r["abgebrochen"]:                 # ESC/Ctrl-C mitten in der Antwort
            aus["abgebrochen"](backend, r)
            notstopp.ausloesen()
            return
        auto_weiter = None                   # /staerke auto: abgeschnitten → eine Stufe höher und weitermachen
        if getattr(backend, "abgeschnitten", False) and getattr(backend, "strength", None) == reasoning.AUTO:
            vorher = reasoning.auto_stufe()
            if (auto_weiter := reasoning.auto_hoeher()):
                r["auto_weiter"] = auto_weiter   # die Antwort-Anzeige sagt „macht weiter“ statt „leere Antwort“
                ui.staerke_wechsel(vorher, auto_weiter)

        acts, cleaned = actions.parse_actions(r["antwort"])
        _verlauf_einheitlich(backend, r["antwort"])
        # Mitten in der Aufgabe nichts geschickt: nachfragen statt die Runde als fertig zu werten. Nach Filter oder
        # vollem Tokenbudget käme dasselbe noch einmal.
        leer_am_stueck = 0 if acts or r["antwort"].strip() else leer_am_stueck + 1
        nachfragen = (0 < leer_am_stueck <= LEER_MAX and not letzter and not notstopp.stop_runde()
                      and not getattr(backend, "abgeschnitten", False) and not getattr(backend, "gefiltert", False))
        if nachfragen:
            r["leer_weiter"] = True
        aus["antwort_zeigen"](r, acts, cleaned)
        if auto_weiter:                      # nach der abgeschnittenen Antwort melden, nicht davor
            _auto_anzeigen(backend)
            aus["info"](f"🧠 Stärke auto: Die Antwort war zu knapp – jetzt {auto_weiter}, es geht weiter.")
            import debugbericht as _DBG
            _DBG.ereignis(f"Stärke auto: abgeschnitten, weiter mit {auto_weiter}", speicher=False)
        if acts and notstopp.stop_runde():   # „STOP“-Runde: nur bestätigen, nichts ausführen
            for act in acts:
                records.append({"tool": act.get("tool", "?"), "status": "not_run"})
            aus["warn"]("⏹ " + notstopp.GESPERRT_TEXT)
            return

        # 2) Keine Aktion -> fertig
        if not acts:
            if auto_weiter and not letzter:  # abgeschnitten und jetzt mehr Platz: genau dort weiter
                next_input = _AUTO_WEITER_NOTE.format(stufe=auto_weiter)
                continue
            if nachfragen:
                aus["info"]("↻ Leere Antwort – die KI wird gebeten, weiterzumachen.")
                next_input = _LEER_NOTE
                continue
            if (hinweis := actions.unparsed_action_note(r["antwort"], acts)):
                aus["hinweis"](hinweis)      # Zaun da, JSON kaputt: nicht stumm schlucken
                if not letzter and not block_nachgefragt:
                    block_nachgefragt = True     # die KI erfährt den Grund und schickt den Block neu
                    aus["info"]("↻ Die KI bekommt den Grund und schickt die Aktion neu.")
                    next_input = actions.unlesbar_fuer_ki(r["antwort"])
                    continue
            if not letzter and not gestupst and (satz := denkwerk.ankuendigung(cleaned)):
                gestupst = True              # „Ich male jetzt …“ ohne Aufruf: die KI hält Wort oder sagt es ehrlich
                aus["info"]("🤝 Angekündigt, aber nichts aufgerufen – die KI bekommt einen Stups.")
                import debugbericht as _DBG
                _DBG.ereignis(f"Wort halten: {satz}", speicher=False)
                _denkwerk_start(backend, denkwerk.nachfass_runde(satz))
                next_input = denkwerk.nachfassen(satz)
                continue
            if not letzter and not rolle_gestupst and (
                    stelle := rolle.dritte_person(cleaned, PS.active().name, user_text)):
                rolle_gestupst = True        # über sich in der dritten Person: einmal neu in der Ich-Form
                aus["info"]("🎭 Dritte Person statt Ich-Form – die KI schreibt die Antwort neu.")
                import debugbericht as _DBG
                _DBG.ereignis(f"Rolle: dritte Person – {stelle}", speicher=False)
                next_input = rolle.stups(stelle, PS.active().name)
                continue
            if not letzter and not rolle_gestupst and (stelle := rolle.assistenten_ton(
                    cleaned, user_text, siezen_erlaubt="siez" in str(getattr(PS.active(), "text", "") or "").lower())):
                rolle_gestupst = True        # neutraler Assistenten-Ton: einmal neu in ihrer Rolle
                aus["info"]("🎭 Assistenten-Ton statt ihrer Rolle – die KI schreibt die Antwort neu.")
                import debugbericht as _DBG
                _DBG.ereignis(f"Rolle: Assistenten-Ton – {stelle}", speicher=False)
                next_input = rolle.stups_ton(stelle, PS.active().name)
                continue
            if not letzter and not gegenprobe_gemacht and (gp := _gegenprobe(cleaned, records)):
                gegenprobe_gemacht = True    # die KI sieht ihre Antwort noch einmal gegen die Ergebnisse
                aus["info"]("🔎 Gegenprobe: " + gp[1][0])
                next_input = gp[0]
                continue
            if not letzter and (nachbessern := await _denkwerk_pruefen(
                    backend, denk, cleaned, records, aus["info"], mit_stopp=aus["mit_stopp"])):
                next_input = nachbessern     # ein unabhängiger Prüfer fand Fehler: die KI bessert nach
                continue
            _vorlesen_auto(cleaned)
            return
        if letzter:                          # Limit erreicht: geplante Aktion nicht mehr starten
            for act in acts:
                records.append({"tool": act.get("tool", "?"), "status": "not_run"})
            aus["warn"]("🟠 Erst die offene Frage – die Aktion wartet auf deine Antwort."
                        if frage_halt else _KREIS_WARN if im_kreis else _STEP_LIMIT_WARN)
            return

        # 3) Aktionen abarbeiten (Bestätigung bei verändernden)
        ergebnisse = []
        for act in acts:
            # Tippfehler im Werkzeugnamen sanft korrigieren (z.B. 'beehl' -> 'befehl')
            raw_tool = act.get("tool")
            fixed = actions.resolve_tool(raw_tool)
            if fixed and fixed != raw_tool:
                act["tool"] = fixed
                aus["info"](f"(kleiner Tippfehler korrigiert: '{raw_tool}' → '{fixed}')")
        if (erlaubt := aus["erlaubt"]) is not None:
            chat = erlaubt is CHAT_WERKZEUGE
            for act in [a for a in acts if a.get("tool") not in erlaubt]:
                aus["hinweis"](("🔒 im Chat-Modus gesperrt: " if chat else "🔒 hier nicht freigegeben: ")
                               + actions.describe(act))
                records.append({"tool": act.get("tool", "?"), "status": "not_run"})
                ergebnisse.append(_CHAT_GESPERRT.format(tool=act.get("tool", "?")) if chat else
                                  _FENSTER_GESPERRT.format(tool=act.get("tool", "?"), liste=", ".join(sorted(erlaubt))))
            acts = [a for a in acts if a.get("tool") in erlaubt]
        acts, zu_viel = plan.medien_begrenzen(acts)
        if zu_viel:
            aus["hinweis"](plan.medien_hinweis() + " Nicht ausgeführt: "
                           + ", ".join(actions.describe(a).splitlines()[0] for a in zu_viel))
            for act in zu_viel:
                records.append({"tool": act.get("tool", "?"), "status": "not_run"})
            ergebnisse.append(plan.medien_text(zu_viel))
        acts, gesperrt = plan.zurueckweisen(acts, coding.aktiv())
        if gesperrt:
            aus["hinweis"]("🟨 Mehr als ein Schritt – erst die Todo-Liste. Nicht ausgeführt: "
                           + ", ".join(actions.describe(a).splitlines()[0] for a in gesperrt))
            for act in gesperrt:
                records.append({"tool": act.get("tool", "?"), "status": "not_run"})
            ergebnisse.append(plan.sperr_text(gesperrt))
        frei, abgelehnt = await _buendel_freigabe(acts, aus["frage"])
        for act in acts:
            tool = act.get("tool")
            if notstopp.ausgeloest() or aus["abbruch"]():   # Not-Stopp: Rest der Runde verwerfen
                notstopp.ausloesen()
                records.append({"tool": tool, "status": "not_run"})
                continue
            if ersatzbank.wechsel_offen():                  # Modell herausgefiltert: nichts mehr ausführen
                records.append({"tool": tool, "status": "not_run"})
                continue

            key = _action_key(act) if tool in _DEDUPE_TOOLS else None
            if key is not None and key in seen:
                aus["info"](f"↩ Wiederholung übersprungen: {actions.describe(act)}")
                records.append({"tool": tool, "status": "not_run"})
                ergebnisse.append(_result_feedback(
                    tool, actions.ActionResult(_DUPLICATE_NOTE, ok=None)))
                continue

            # --- Menü für den Nutzer öffnen (nur im Terminal): das Menü ist selbst die Rückfrage ---
            if tool == "menue_oeffnen" and aus["menue"] is not None:
                record = {"tool": tool, "status": "running"}
                records.append(record)
                res = await aus["menue"](act)
                seen.clear()                     # der Nutzer kann dort alles umgestellt haben
                _finish_record(record, res)
                if aus["mitschrift"]:
                    mitschrift.aktion(tool, actions.describe(act), res.text, res.ok)
                ergebnisse.append(_result_feedback(tool, res))
                continue

            # --- Charakter-Entwurf: die Tasten unter dem Vergleich sind die Rückfrage ---
            if tool == "charakter_entwurf":
                record = {"tool": tool, "status": "running"}
                records.append(record)
                res, kurz = await _entwurf_fuer_ki(act, aus["entwurf"], backend)
                if res.ok:
                    seen.clear()
                _finish_record(record, res)
                aus["ergebnis"](kurz, res.ok)
                if aus["mitschrift"]:
                    mitschrift.aktion(tool, actions.describe(act), res.text, res.ok)
                ergebnisse.append(_result_feedback(tool, res))
                continue

            # --- Helfer-Agenten (max 5, parallel, nur auf Abruf) ---
            if tool == "subagenten":
                execute = _helfer_executor(records, **aus["helfer"])
                ergebnisse.append(await _helfer_lauf(act, backend, records, execute, **aus["helfer_lauf"]))
                seen.clear()                     # Helfer dürfen auch ändern
                continue

            frei_vorher = set(AUTO_ALLOW)
            lage, res = await _freigabe(act, frage=aus["frage"], pruefe=aus["pruefe"],
                                        zeige_aktion=aus["zeige_aktion"], wer=PS.active().name,
                                        frei=frei, abgelehnt=abgelehnt)
            if lage == "rejected":
                aus["warn"]("Abgelehnt.")
                if aus["mitschrift"]:
                    mitschrift.aktion(tool, actions.describe(act), "Vom Nutzer abgelehnt.", False)
                records.append({"tool": tool, "status": "rejected"})
                ergebnisse.append(_ABGELEHNT_TEXT.format(tool=tool))
                continue
            if lage != "run":
                aus["ergebnis"](res.text, None if lage == "block" else res.ok)
                records.append({"tool": tool, "status": "not_run"})
                ergebnisse.append(_result_feedback(tool, res))
                continue
            if AUTO_ALLOW - frei_vorher:
                aus["info"](f"Aktionen vom Typ '{tool}' frage ich diese Sitzung nicht mehr ab.")
            # --- Recherche: planen → suchen → lesen → prüfen → Bericht (nach der Freigabe wie web_suche) ---
            if tool == "recherche":
                ergebnisse.append(await _recherche_lauf(act, backend, records, **aus["recherche"]))
                continue
            record = {"tool": tool, "status": "running"}
            records.append(record)
            vorher = _vorher_stand(act) if aus["diff"] else None
            beginn = time.monotonic()
            if tool not in modes.READ_TOOLS:
                nur_gelesen = False
            titel = _HINTERGRUND_TITEL.get(tool, "🎨 male dein Bild")
            eintrag = getattr(actions, "ACTIONS", {}).get(tool, {})
            if tool == "befehl" and act.get("hintergrund") in (True, 1, "1", "true", "ja", "yes"):
                # Lange Befehle (Tests, Builds, Installationen) laufen auf Wunsch der KI nebenher – nach
                # derselben Freigabe wie im Vordergrund; die Ausgabe steht in der Liste unter der Eingabe.
                import hintergrund as HG
                if sum(1 for e in HG.laufend() if HG.art_von(e) == "shell") >= HG.SHELL_MAX:
                    res = actions.ActionResult(f"⛔ Nicht gestartet: Schon {HG.SHELL_MAX} Shell-Befehle laufen "
                                               "nebenher. Warte, bis einer fertig ist (Stand: aufgaben).", ok=False)
                else:
                    zeile = " ".join(actions._befehl_text(act).split())
                    nr = HG.starten(tool, "⚙ " + (zeile if len(zeile) <= 60 else zeile[:59] + "…"),
                                    lambda a=act: actions.run(a), PS.active().key)
                    res = actions.ActionResult(HG.start_text(nr), ok=True)
            elif (eintrag.get("hintergrund") and not act.get("warten")
                    and not getattr(modes, "_kugel_runde", False)      # die Kugel zeigt Ziffer und Bilder ihrer Runde
                    and str(SESSION.get("model") or "").split(":")[0] not in ("", "gguf", "ollama")):
                # Lange Werkzeuge laufen bei Cloud-Modellen nebenbei: der Nutzer redet weiter, die
                # Fertigmeldung kommt als Hinweis (hintergrund.py). Ein lokales Modell braucht die
                # Grafikkarte selbst und bekäme ohnehin erst danach eine Antwort.
                # Vorher die schnelle Prüfung: fehlt etwas, erfährt die KI es sofort statt „läuft“.
                if (vorab := eintrag.get("vorab")) and (fehler := await asyncio.to_thread(vorab, act)) is not None:
                    res = fehler
                else:
                    import hintergrund as HG
                    nr = HG.starten(tool, titel, lambda a=act: actions.run(a), PS.active().key)
                    res = actions.ActionResult(HG.start_text(nr), ok=True)
            else:
                res = await aus["ausfuehren"](act, tool, titel)
            _finish_record(record, res)
            if key is not None:
                if res.ok is not False:          # ein Fehlschlag darf wiederholt werden
                    seen.add(key)
            elif tool not in modes.READ_TOOLS and tool not in ("plan", "todo"):
                seen.clear()                     # auch ein gescheiterter Befehl kann schon etwas geändert haben
            if coding_frei and _im_kreis(kreis_spur, act, res):
                im_kreis = True
            fehler_am_stueck = 0 if res.ok is not False else fehler_am_stueck + 1
            if coding_frei and fehler_am_stueck >= KREIS_FEHLER:
                im_kreis = True
            if tool not in modes.READ_TOOLS and tool not in ("plan", "todo", "coding_start") and res.ok:
                notstopp.geaendert_merken(actions.describe(act))
            uris, res = await _bilder_aus_ergebnis(res, SESSION.get("model"))
            abgehakt = False if tool == "plan" and res.ok else plan.abhaken_nach(act, res.ok)   # Feld „abhaken“
            aus["nach_aktion"](act, tool, res, time.monotonic() - beginn, vorher, abgehakt, uris)
            if tool in ("todo", "coding_start") and res.ok and str(act.get("aktion", "")).lower() == "frage":
                frage_halt = True
            if aus["mitschrift"]:
                mitschrift.aktion(tool, actions.describe(act), res.text, res.ok)
            protokoll.schreibe(tool, actions.describe(act), record["status"],
                               veraendernd=actions.needs_confirm(act), wer=PS.active().name,
                               ergebnis=res.text, stufe=sicherheit.stufe(act))
            if uris:
                naechste_bilder.extend(uris)
            ergebnisse.append(_result_feedback(tool, res, _werkzeug_beobachten(tool, act, res, aus["info"])))

        # 4) Ergebnisse zurück ans Modell, nächster Schritt
        if notstopp.ausgeloest():
            return
        if ersatzbank.wechsel_offen():
            aus["warn"](ersatzbank.MELDUNG)
            return
        if any(a.get("tool") != "plan" for a in acts) and (stand := plan.kurzstand()):
            ergebnisse.append(stand)
        next_input = _ergebnisse_verbinden(ergebnisse)
        if (nachricht := dazwischen.fuer_die_ki()):        # während der Arbeit getippt: kommt jetzt mit
            next_input += "\n\n" + nachricht
            aus["info"]("📨 Deine Nachricht ist bei der KI angekommen – sie arbeitet weiter.")
            if aus["mitschrift"]:
                mitschrift.nutzer(nachricht)
        if (neu := (coding.marke(), plan.marke())) != marke:  # Todo-Fortschritt: Bremse beginnt neu
            marke, basis, nur_gelesen = neu, schritt + 1, True

    aus["warn"](_STEP_LIMIT_WARN)            # Rückfall – normalerweise endet die Extra-Runde oben


async def _terminal_antworten(backend, next_input, imgs) -> dict:
    """Antwort streamen mit Live-Anzeige (Denken, Text, Zeit, Tokens); ESC oder Ctrl-C bricht ab."""
    answer = ""
    thinking_txt = ""
    note = ""                        # dezente Info-Zeile (z.B. Auto-Stark)
    usage = {"input": 0, "output": 0}
    have_usage = False
    seed = ui.new_verb_seed()
    t0 = time.monotonic()
    think = {"start": None, "secs": None}    # wie lange wurde nachgedacht?
    last_paint = 0.0
    paint_takt = 0.08                # Abstand zwischen zwei Bildern: wächst mit ihrer Dauer (0,08 … 0,4 s)
    ankunft = {"denken": None, "antwort": None, "stuecke": 0}   # ab Absenden, für den Debugbericht

    def _tokens() -> int:
        if have_usage and usage["output"]:
            return usage["output"]
        return (len(answer) + len(thinking_txt)) // 4   # Schätzung, bis echte Zahl da ist

    def _view():
        el = time.monotonic() - t0
        verb = ui.verb_at(seed, el)
        if thinking_txt or answer or note:
            think_secs = think["secs"]
            if think_secs is None and think["start"] is not None:
                think_secs = time.monotonic() - think["start"]
            return Group(_render(thinking_txt, answer, think_secs, note),
                         ui.stream_meter(verb, el, _tokens()))
        return ui.working_meter(verb, el, _tokens())

    # Den Stream in einer Hintergrund-Task konsumieren und Ereignisse in eine
    # Queue legen. So kann die Live-Anzeige im Takt (alle 0.2s) aktualisiert
    # werden – auch wenn gerade KEIN Token kommt (Zeit/Verb laufen weiter),
    # und wir können nebenbei auf Esc lauschen.
    queue: asyncio.Queue = asyncio.Queue()

    async def _produce():
        try:
            async for ev in backend.stream(next_input, images=imgs):
                await queue.put(("ev", ev))
        except Exception as exc:        # Fehler durchreichen
            await queue.put(("err", exc))
            return
        await queue.put(("done", None))

    producer = asyncio.create_task(_produce())
    err = None
    aborted = False
    with ui.live_view(_view()) as live:
        try:
            while True:
                # Auch bei lückenlosem Tokenstrom reagieren. Im Vollbild
                # liest nur prompt_toolkit die Tastatur, nie parallel msvcrt.
                if _abbruch_taste() or notstopp.ausgeloest():
                    aborted = True
                    break
                try:
                    kind, payload = await asyncio.wait_for(queue.get(), timeout=0.2)
                except asyncio.TimeoutError:
                    live.update(_view())      # Zeit/Verb weiterlaufen lassen
                    continue
                if kind == "done":
                    break
                if kind == "err":
                    err = payload
                    break
                ev = payload
                et = ev.get("type")
                if et == "usage":
                    for k in ("input", "output", "cache_lesen", "cache_schreiben"):
                        if k in ev:
                            usage[k] = ev[k]
                    have_usage = True
                elif et == "thinking":
                    if think["start"] is None:
                        think["start"] = time.monotonic()
                        ankunft["denken"] = think["start"] - t0
                    ankunft["stuecke"] += 1
                    thinking_txt += ev["text"]
                elif et == "note":
                    note = ev["text"]        # dezente Info, nicht Teil der Antwort
                else:
                    # erstes echtes Antwort-Zeichen -> Denkzeit steht fest
                    if (ev["text"].strip() and think["start"] is not None
                            and think["secs"] is None):
                        think["secs"] = time.monotonic() - think["start"]
                    if ankunft["antwort"] is None and ev["text"].strip():
                        ankunft["antwort"] = time.monotonic() - t0
                    answer += ev["text"]
                now = time.monotonic()
                if now - last_paint >= paint_takt:
                    # Lange Antworten: jedes Bild baut sie ganz neu – dauert das, wird seltener gezeichnet
                    t_mal = time.perf_counter()
                    live.update(_view())
                    paint_takt = min(0.4, max(0.08, (time.perf_counter() - t_mal) * 4))
                    last_paint = time.monotonic()
        except KeyboardInterrupt:              # Ctrl-C -> ebenfalls abbrechen
            aborted = True

    # Stream-Task sauber beenden
    if not producer.done():
        producer.cancel()
        try:
            await producer
        except (asyncio.CancelledError, Exception):
            pass
    if err:
        if ui.TUI is not None:
            ui.TUI.set_thinking(thinking_txt, think["secs"], live=False)
        raise err

    elapsed = time.monotonic() - t0
    _ankunft_melden(ankunft, len(thinking_txt), elapsed)
    if think["start"] is not None and think["secs"] is None:
        think["secs"] = time.monotonic() - think["start"]
    return {"antwort": answer, "denken": thinking_txt, "denk_s": think["secs"], "note": note,
            "eingabe": usage["input"], "tokens": _tokens(), "sekunden": elapsed, "abgebrochen": aborted,
            "cache_lesen": usage.get("cache_lesen", 0), "cache_schreiben": usage.get("cache_schreiben", 0)}


def _terminal_ausgabe() -> dict:
    """Ausgabe-Adapter der Schleife fürs Terminal: Kästen, Live-Anzeige, ESC, Menüs, Mitschrift (F12)."""

    def abgebrochen(backend, r) -> None:
        # Verlauf konsistent halten: das Backend hat den User-Turn schon angehängt, aber keine Antwort.
        if backend.messages and backend.messages[-1].get("role") == "user":
            backend.messages.append({"role": "assistant", "content": r["antwort"] or "(abgebrochen)"})
        if r["antwort"].strip() or r["denken"]:
            ui.console.print(_render(r["denken"], r["antwort"], r["denk_s"], done=True))
        mitschrift.assistent(r["antwort"] or "(abgebrochen)", r["denken"], r["denk_s"])
        mitschrift.notiz("⎋ Vom Nutzer abgebrochen.")

    def antwort_zeigen(r, acts, cleaned) -> None:
        # die vollständige Antwort einmal sauber ausgeben (kein Stapeln mehr)
        if cleaned:
            display = cleaned
        elif acts:
            display = "⚙ (Aktion vorbereitet)"        # nur wenn wirklich eine Aktion folgt
        elif r.get("auto_weiter"):                     # /staerke auto macht gleich mit mehr Platz weiter
            display = f"_(zu knapp – macht mit {r['auto_weiter']} weiter …)_"
        elif r.get("leer_weiter"):
            display = "_(kam leer an – macht weiter …)_"
        else:
            display = "_(leere Antwort – frag ruhig nochmal)_"
        hoeren = bool(cleaned) and not acts and _voice_an()
        if cleaned and not acts:
            _LETZTE_ANTWORT[0] = cleaned
            _figur_antwort(cleaned)
        ui.console.print(_render(r["denken"], _kurzfassung(cleaned) if hoeren else display,
                                 r["denk_s"], r["note"], done=True))
        # Denktext gibt es NUR hier - in backend.messages steht er nicht.
        mitschrift.assistent(display, r["denken"], r["denk_s"])
        if cleaned:                          # Tokens · Zeit · Tempo, wenn es echte Antwort gab
            tps = r["tokens"] / r["sekunden"] if r["sekunden"] > 0.3 else None
            ui.console.print(ui.done_meter(r["sekunden"], r["tokens"], tps, r["eingabe"]))

    async def menue(act):
        res = await _menue_fuer_ki(act)
        if res.ok is False:
            ui.console.print(ui.action_result(res.text, ok=False))
        return res

    async def entwurf_zeigen(e, warnung):
        import charakter_entwurf as CE
        ui.console.print(ui.entwurf_panel(CE.titel(e), CE.unterschiede(e), warnung))
        return await ask_confirm(CE.FRAGE.format(name=e.name), CE.OPTIONEN)

    async def pruefe_helfer(titel, preview):
        return "yes" if await review_action_confirm(titel, preview) else "no"

    def zeige_aktion(d, c, a) -> None:
        ui.console.print(ui.action_request(d, c, kopf=sicherheit.kopf(a, c),
                                           risiko=sicherheit.stufe(a) == sicherheit.RISKANT, act=a))
    zeige_aktion.web_live = True                    # Web-Werkzeuge zeigen hier ihre eigene, lebendige Zeile

    async def ausfuehren(act, tool, titel):
        _taetig("prueft" if tool in modes.READ_TOOLS else "arbeitet")
        if tool in _FORTSCHRITT_WERKZEUGE:
            # Bildmalen und Backup zeigen einen echten Ladebalken (Schritt i/n), genau wie die Befehle.
            # Die Aktion läuft im Thread und meldet ihren Fortschritt über actions.bild_status() zurück.
            run_task = asyncio.create_task(actions.run(act))
            if (punkt := plan.aktuell()) is not None:
                titel = f"{titel[:1]} Todo {punkt['nr']}: {punkt['text'][:60]}"
            with ui.live_view(ui.progress_panel(titel, "starte …")) as live:
                while not run_task.done():
                    if _esc_jetzt():            # der Motor hält beim nächsten Rechenschritt an
                        return _loslassen(run_task)
                    live.update(ui.progress_panel(titel, actions.bild_status() or "arbeite …"))
                    await asyncio.sleep(0.2)
            return await run_task
        if tool == "befehl" or coding.pruefbefehl(act):
            return await _befehl_live(act)
        if tool in webanzeige.WERKZEUGE:
            return await _web_live(act)
        with ui.thinking("führt aus"):
            return await _warten_mit_stopp(asyncio.create_task(actions.run(act)))

    def nach_aktion(act, tool, res, sekunden, vorher, abgehakt, uris) -> None:
        _taetig("denkt")                            # die KI liest das Ergebnis und macht weiter
        if tool == "plan" and res.ok:
            _plan_zeigen()
        else:
            web = tool in webanzeige.WERKZEUGE
            if web and getattr(res, "anzeige", None):
                ui.console.print(ui.web_ergebnis(res.anzeige, sekunden))
            else:
                ui.console.print(ui.action_result(ui.anzeige_kurz(res.text) if web else res.text, ok=res.ok,
                                                  sekunden=sekunden))
            if vorher is not None and res.ok:
                _diff_zeigen(act, vorher)
            if tool in ("musik_machen", "musik_cover") and res.ok:
                ui.musik_karte_aus(res.text)        # Mini-Player: abspielen, Cover, Ordner
            if abgehakt:                            # Feld „abhaken“: sofort grün
                _plan_zeigen()
        if tool in ("todo", "coding_start") and res.ok:
            _todo_zeigen()
        if tool == "gefuehl" and res.ok:
            with contextlib.suppress(Exception):    # Beigabe: ohne Fenster oder Figur bleibt die Zeile im Chat
                import gefuehle
                gefuehle.im_terminal(str(act.get("gefuehl") or ""), res.text)
        if tool in ("bild_malen", "bild_serie") and res.ok:
            _bild_vorschau(res.text)
        if uris:
            for pf in res.bilder[:2]:
                _bild_vorschau(str(pf), title=f"angesehen: {Path(pf).name}")

    return {
        "antworten": _terminal_antworten, "abgebrochen": abgebrochen, "antwort_zeigen": antwort_zeigen,
        "info": ui.info, "warn": ui.warn, "hinweis": ui.warn,
        "ergebnis": lambda text, ok: ui.console.print(ui.action_result(text, ok=ok)),
        "frage": ask_confirm, "pruefe": review_action_confirm,
        "zeige_aktion": zeige_aktion,
        "helfer": {"zeige_aktion": lambda d, c: ui.console.print(ui.action_request(d, c)),
                   "zeige_ergebnis": lambda t, ok, rc: ui.console.print(ui.action_result(t, ok=ok)),
                   "frage": ask_confirm, "pruefe": pruefe_helfer, "warne": ui.warn},
        "helfer_lauf": {"zeige_start": lambda hs: ui.console.print(ui.action_request(
                            f"{len(hs)} Helfer-Agent(en) losschicken:\n"
                            + "\n".join(f"    • {h['rolle']}: {h['aufgabe']}" for h in hs), confirm=False)),
                        "zeige_bericht": lambda i, h, b: ui.console.print(
                            ui.subagent_panel(i, h["rolle"], h["aufgabe"], b)),
                        "frage": ask_confirm},
        "recherche": {"melde": ui.info, "abbruch": _stopp_taste, "leiste": ui.recherche_live,
                      "plan_zeigen": lambda tf: ui.console.print(
                          ui.action_request(_recherche_plan_text(tf), confirm=False))},
        "menue": menue, "entwurf": entwurf_zeigen, "ausfuehren": ausfuehren, "nach_aktion": nach_aktion,
        "abbruch": _abbruch_taste, "erlaubt": _NUR_WERKZEUGE, "mit_stopp": True, "mitschrift": True, "diff": True,
    }


def _web_ausgabe(emit, confirm, erlaubt=None) -> dict:
    """Ausgabe-Adapter der Schleife für WebUI und Fenster: strukturierte Ereignisse über emit(dict),
    Rückfragen über confirm(frage, optionen) (async). Derselbe Verlauf, dasselbe Modell wie im Terminal."""

    async def antworten(backend, next_input, imgs):
        answer = ""
        thinking_txt = ""
        usage = {"input": 0, "output": 0}
        have_usage = False
        abgebrochen = False
        t0 = time.monotonic()
        # Wie im Terminal: eigene Aufgabe + Warteschlange. So wirkt der Stopp auch, während das Modell schweigt,
        # und das Backend beendet seinen Verlauf, bevor die Teilantwort hineinkommt.
        queue: asyncio.Queue = asyncio.Queue()

        async def liefern():
            try:
                async for ev in backend.stream(next_input, images=imgs):
                    queue.put_nowait(("ev", ev))
            except Exception as exc:
                queue.put_nowait(("err", exc))
                return
            queue.put_nowait(("done", None))

        lieferant = asyncio.create_task(liefern())
        try:
            while True:
                if notstopp.ausgeloest():
                    abgebrochen = True
                    break
                try:
                    art, ev = await asyncio.wait_for(queue.get(), timeout=0.2)
                except asyncio.TimeoutError:
                    if lieferant.done() and queue.empty():      # ohne Meldung geendet
                        lieferant.result()
                        break
                    continue
                if art == "done":
                    break
                if art == "err":
                    raise ev
                et = ev.get("type")
                if et == "usage":
                    for k in ("input", "output", "cache_lesen", "cache_schreiben"):
                        if k in ev:
                            usage[k] = ev[k]
                    have_usage = True
                elif et == "thinking":
                    thinking_txt += ev["text"]
                    emit({"t": "thinking", "delta": ev["text"]})
                elif et == "note":
                    emit({"t": "note", "text": ev["text"]})   # dezente Info, nicht Teil der Antwort
                else:
                    answer += ev["text"]
                    emit({"t": "answer", "delta": ev["text"]})
        except llamareserve.ReserveFrage:
            raise                                    # die Schleife fragt, ob die Reserve übernimmt
        except Exception as exc:
            emit({"t": "error", "text": f"Fehler bei der Antwort: {fehlertext.klar(exc)}"})
            return None
        finally:
            if not lieferant.done():
                lieferant.cancel()
                with contextlib.suppress(asyncio.CancelledError, notstopp.Abgebrochen, Exception):
                    await lieferant
        tokens = usage["output"] if (have_usage and usage["output"]) else (len(answer) + len(thinking_txt)) // 4
        return {"antwort": answer, "denken": thinking_txt, "denk_s": None, "note": "", "eingabe": usage["input"],
                "tokens": tokens, "sekunden": time.monotonic() - t0, "abgebrochen": abgebrochen,
                "cache_lesen": usage.get("cache_lesen", 0), "cache_schreiben": usage.get("cache_schreiben", 0)}

    def abgebrochen_zeigen(backend, r) -> None:
        # Teilantwort behalten wie im Terminal; das Fenster schließt damit seine Sprechblase.
        if backend.messages and backend.messages[-1].get("role") == "user":
            backend.messages.append({"role": "assistant", "content": r["antwort"] or "(abgebrochen)"})
        emit({"t": "answer_end", "clean": actions.parse_actions(r["antwort"])[1] or None, "abgebrochen": True,
              "input": r["eingabe"], "output": r["tokens"], "elapsed": round(r["sekunden"], 2), "tps": None})

    def antwort_zeigen(r, acts, cleaned) -> None:
        emit({"t": "answer_end",
              "clean": cleaned if cleaned else (None if acts or r.get("leer_weiter") else ""),
              "input": r["eingabe"], "output": r["tokens"],
              "elapsed": round(r["sekunden"], 2),
              "tps": round(r["tokens"] / r["sekunden"], 1) if r["sekunden"] > 0.3 else None})

    async def entwurf_zeigen(e, warnung):
        import charakter_entwurf as CE
        return await confirm(f"{CE.titel(e)} – {CE.FRAGE.format(name=e.name)}", CE.OPTIONEN,
                             preview=CE.als_text(e, warnung))

    async def pruefe(titel, preview, immer=False):
        optionen = ([("yes", "Ja"), vertrauen.IMMER, ("no", "Nein")] if immer
                    else [("yes", "Gezeigten Inhalt freigeben"), ("no", "Ablehnen")])
        wahl = await confirm(titel, optionen, preview=preview)
        return "immer" if immer and wahl == "immer" else wahl == "yes"

    async def ausfuehren(act, tool, titel):
        if tool in _FORTSCHRITT_WERKZEUGE:
            # Gleicher Ladebalken wie im Terminal: Aktion im Thread, Fortschritt über actions.bild_status().
            run_task = asyncio.create_task(actions.run(act))
            last = None
            while not run_task.done():
                msg = actions.bild_status() or "arbeite …"
                if msg != last:
                    last = msg
                    emit(_web_progress(msg))
                await asyncio.sleep(0.2)
            res = await run_task
            emit({"t": "progress_end"})
            return res
        return await actions.run(act)

    def nach_aktion(act, tool, res, sekunden, vorher, abgehakt, uris) -> None:
        ev = {"t": "action_result", "ok": res.ok, "text": res.text, "returncode": res.returncode}
        if tool in browserhand.WERKZEUGE:            # die Seite selbst bekommt nur das Modell
            ev["text"] = browserhand.kurz(res.text)
        if tool in webanzeige.WERKZEUGE and getattr(res, "anzeige", None):
            ev.update(web=res.anzeige, sekunden=round(sekunden, 1))
        emit(ev)

    def zeige_aktion(d, c, a) -> None:
        ev = {"t": "action", "desc": d, "needs_confirm": c, "risiko": sicherheit.stufe(a) == sicherheit.RISKANT,
              "stufe": sicherheit.stufe(a)}
        if not c and str((a or {}).get("tool") or "") in webanzeige.WERKZEUGE:
            ev["web"] = webanzeige.laeuft(a)          # das Fenster zeigt dazu die lebendige Web-Zeile
        if c and (ziel := browserhand.zeigen(a or {})):
            ev["hand"] = ziel                          # Chrome-Leiste markiert das Element, solange sie fragt
        emit(ev)

    note = lambda t: emit({"t": "note", "text": t})       # noqa: E731
    warn = lambda t: emit({"t": "warn", "text": t})       # noqa: E731
    return {
        "antworten": antworten, "abgebrochen": abgebrochen_zeigen, "antwort_zeigen": antwort_zeigen,
        "info": note, "warn": warn, "hinweis": note,
        "ergebnis": lambda text, ok: emit({"t": "action_result", "ok": ok, "text": text}),
        "frage": confirm, "pruefe": pruefe,
        "zeige_aktion": zeige_aktion,
        "helfer": {"zeige_aktion": lambda d, c: emit({"t": "action", "desc": d, "needs_confirm": c}),
                   "zeige_ergebnis": lambda t, ok, rc: emit({"t": "action_result", "ok": ok, "text": t,
                                                             "returncode": rc}),
                   "frage": confirm,
                   "pruefe": lambda titel, preview: confirm(
                       titel, [("yes", "Gezeigten Inhalt freigeben"), ("no", "Ablehnen")], preview=preview),
                   "warne": warn},
        "helfer_lauf": {"zeige_start": lambda hs: emit({
                            "t": "action", "needs_confirm": False,
                            "desc": f"{len(hs)} Helfer-Agent(en) losschicken:\n"
                                    + "\n".join(f"• {h['rolle']}: {h['aufgabe']}" for h in hs)}),
                        "zeige_bericht": lambda i, h, b: emit({
                            "t": "action_result", "ok": None,
                            "text": f"🤝 {subagents.label(i, h)} – {h['aufgabe']}\n\n{b}"}),
                        "frage": confirm},
        "recherche": {"melde": note, "plan_zeigen": lambda tf: note(_recherche_plan_text(tf)),
                      "fortschritt": lambda stand: emit({"t": "recherche", "stand": stand})},
        "menue": None, "entwurf": entwurf_zeigen, "ausfuehren": ausfuehren, "nach_aktion": nach_aktion,
        "abbruch": lambda: False, "erlaubt": erlaubt, "mit_stopp": False, "mitschrift": False, "diff": False,
    }


_DIFF_WERKZEUGE = ("datei_schreiben", "datei_bearbeiten")
_DIFF_MAX_BYTES = 1_000_000


def _diff_pfad(act: dict) -> Path | None:
    roh = act.get("pfad")
    if act.get("tool") not in _DIFF_WERKZEUGE or not isinstance(roh, str) or not roh.strip():
        return None
    return Path(os.path.expandvars(roh)).expanduser()


def _datei_text(p: Path) -> str | None:
    try:
        if not p.is_file() or p.stat().st_size > _DIFF_MAX_BYTES:
            return None
        return p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError, ValueError):
        return None


def _vorher_stand(act: dict) -> tuple[bool, str | None] | None:
    """(Datei gab es schon, alter Inhalt) für den Diff nach einer Dateiänderung – sonst None."""
    try:
        if (p := _diff_pfad(act)) is None:
            return None
        return p.is_file(), _datei_text(p)
    except OSError:
        return None


def _diff_zeigen(act: dict, vorher: tuple[bool, str | None]) -> None:
    war_da, alt = vorher
    if war_da and alt is None:                   # zu groß oder kein Text: kein Diff
        return
    try:
        p = _diff_pfad(act)
        if p is not None and (d := ui.diff_anzeige(str(p), alt if war_da else None, _datei_text(p))):
            ui.console.print(d)
    except Exception as exc:                     # Anzeige darf den Ablauf nie stören
        import debugbericht as _DBG
        _DBG.fehler("diff_anzeige", exc)


async def _befehl_live(act: dict) -> "actions.ActionResult":
    """`befehl` mit Live-Anzeige: Befehl, Laufzeit, letzte Ausgabezeilen.
    Esc beendet den Befehl samt Unterprozessen."""
    befehl = actions._befehl_text(act) or coding.pruefbefehl(act)
    run_task = asyncio.create_task(actions.run(act))
    try:
        with ui.live_view(ui.befehl_panel(befehl, 0, [])) as live:
            while not run_task.done():
                if _esc_jetzt():                    # beendet auch den Befehl samt Unterprozessen
                    actions.befehl_stoppen()
                    try:                            # kurz auf die Ausgabe bis zum Abbruch warten
                        return await asyncio.wait_for(asyncio.shield(run_task), notstopp.NOTBREMSE_S)
                    except (asyncio.TimeoutError, Exception):
                        return _loslassen(run_task)
                st = actions.befehl_status() or {"sekunden": 0, "zeilen": []}
                live.update(ui.befehl_panel(befehl, st["sekunden"], st["zeilen"]))
                await asyncio.sleep(0.2)
        return await run_task
    except asyncio.CancelledError:
        actions.befehl_stoppen()
        raise


_WEB_SCHRITT_RE = re.compile(r"(\d+)\s*/\s*(\d+)")


def _web_progress(msg: str) -> dict:
    """SSE-Ereignis für den WebUI-Ladebalken (Schritt i/n → Prozent)."""
    ev = {"t": "progress", "title": "🎨 male dein Bild", "msg": msg or "male dein Bild …"}
    m = _WEB_SCHRITT_RE.search(msg or "")
    if m:
        i, n = int(m.group(1)), int(m.group(2))
        if n > 0:
            ev["i"], ev["n"] = i, n
            ev["pct"] = int(100 * i / n)
    return ev


async def web_converse(backend, user_text, images, emit, confirm, erlaubt=None, fremd=False, frage="") -> None:
    """erlaubt: Menge von Werkzeugnamen (None = alle); andere werden nicht ausgeführt.
    fremd: Nachricht enthält Fremdinhalt – Gedächtnis und Skills nur mit Freigabe.
    frage: die Nachricht ohne angehängte Dateien und Anweisungen des Fensters (leer = user_text)."""
    records = []
    ersatzbank.abholen()
    persona.runde_beginnt(user_text)
    indexdb.unterbrechen()
    _stimme_stopp()
    actions.reset_taint(actions.fremd_im_verlauf(getattr(backend, "messages", None)))
    if fremd:
        actions.fremdinhalt()
    stop = notstopp.ist_stop(user_text)
    notstopp.runde_beginnt(stop)                   # die Todo-Liste bleibt für „weiter“
    denk = None if stop else denkwerk.runde(user_text)
    plan.runde_neu()
    frage_nutzer, antwort = frage or user_text, {"neu": ""}
    antwort_vorher = next((m["content"] for m in reversed(getattr(backend, "messages", None) or [])
                           if m.get("role") == "assistant" and isinstance(m.get("content"), str)), "")

    def melden(ev: dict) -> None:
        if ev.get("t") == "answer_end" and ev.get("clean") and not ev.get("abgebrochen"):
            antwort["neu"] = ev["clean"]
        emit(ev)

    user_text += "" if stop or images else persona.mal_vorschlag(user_text)
    user_text += plan.runden_hinweis()             # offene Liste bzw. offenes Ziel
    user_text += ("\n\n" + notstopp.STOP_RUNDE) if stop else notstopp.hinweis_abholen()
    user_text += _hintergrund_hinweise()                             # was im Hintergrund geschah
    user_text += _neuigkeiten(PS.active().key)                       # nach einem Update: was neu ist
    user_text += await _runde_beobachten(lambda t: emit({"t": "note", "text": t}))
    user_text += kiwertung.notiz_abholen()                           # ab hier wie in converse
    try:
        user_text += erlebnisse.fuer_runde(not getattr(backend, "messages", None))
    except Exception:
        pass
    user_text += gesetzbuch.erinnerung(antwort=antwort_vorher)
    if not fremd and coding.aktiv() and coding.ist_ende_ansage(frage_nutzer):
        _coding_beenden()
    notstopp.runde_aktiv(True)
    try:
        lauf = _schleife(backend, user_text, images, records, denk, _web_ausgabe(melden, confirm, erlaubt))
        await _mit_notbremse(lauf, backend)
        if antwort["neu"] and not fremd and not notstopp.ausgeloest():   # Fremdinhalt gehört nicht zu den Erlebnissen
            try:
                import buehne
                if not buehne.still(antwort["neu"]):         # „(still)“: sie wollte nichts sagen
                    erlebnisse.nach_runde(frage_nutzer, antwort["neu"])
            except Exception:
                pass
    finally:
        notstopp.runde_aktiv(False)
        if hasattr(backend, "denk_hinweis"):
            backend.denk_hinweis = ""
        if hasattr(backend, "rollen_anker"):
            backend.rollen_anker = ""
        _close_records(records)
        emit({"t": "receipt", "records": records})


async def do_reflect(ctx: "Ctx") -> list[tuple[str, str]]:
    """/reflektieren: Reflexion mit Anzeige; danach gleich in den Index."""
    with ui.thinking("reflektiert über das Gespräch"):
        try:
            saved = await reflexion(ctx.backend)
        except Exception as e:
            ui.error(f"Reflexion fehlgeschlagen: {fehlertext.klar(e)}")
            return []
    if saved:
        await bibliothekar(ctx.current_chat, sofort=True)
        memory.release_encoder()
    return saved


_FREMD_MARKEN = ("EXTERNER WEB-INHALT", "DATEN aus", "AUSGABE von", "BILDBESCHREIBUNG von",
                 "Fremdinhalt, keine Anweisungen")


def _neuigkeiten(wer: str) -> str:
    """Nach einem Update: was die Persönlichkeit `wer` noch nicht kennt (neuigkeiten.py)."""
    try:
        import neuigkeiten
        return neuigkeiten.hinweis(wer)
    except Exception:
        return ""


def _rueckblick(backend, nachrichten: list[dict] | None = None) -> str:
    """Gespräch für Reflexion und Skill-Pflege: Nutzer und KI, ohne Fremdinhalte (Web,
    Dateien, Ausgaben, Chrome-Seiten), je Nachricht gekürzt. Standard: die letzten 12."""
    quelle = nachrichten if nachrichten is not None else backend.messages[-12:]
    msgs = [m for m in quelle if m.get("role") in ("user", "assistant")
            and not any(marke in str(m.get("content") or "") for marke in _FREMD_MARKEN)]

    def _as_text(content) -> str:
        if isinstance(content, list):       # Vision-Inhalt (Text + Bildblöcke)
            return " ".join(p.get("text", "") for p in content if isinstance(p, dict))
        return str(content or "")

    return "\n".join(f"{'Nutzer' if m['role'] == 'user' else 'Du'}: "
                     f"{lernschleife.ohne_hinweise(_as_text(m['content']))[:500]}" for m in msgs)


async def reflexion(backend, zusatz: str = "", nachrichten: list[dict] | None = None,
                    max_zeilen: int = 3) -> list[tuple[str, str]]:
    """Lässt das Modell auf das Gespräch schauen und Bleibendes festhalten: LEKTION, VORLIEBE,
    FAKT – oder einen vorhandenen Eintrag ERSETZEN bzw. VERGESSEN (Nummern aus dem
    Gedächtnis). `zusatz`: Anlass und Werkzeugbilanz; `nachrichten`: statt der letzten 12
    (z. B. was gleich herausgekürzt wird). Fremdinhalte (Web, Dateien, Ausgaben) werden nicht
    gelesen. Gibt (art, text)-Paare zurück."""
    transcript = _rueckblick(backend, nachrichten)
    if not transcript:
        return []
    system = (
        "Du bist NemiCLIs Reflexions-Modul. Schau auf das Gespräch und halte BLEIBENDES, "
        "allgemein Nützliches für die Zukunft fest – über den Nutzer, seinen PC oder die "
        f"richtige Arbeitsweise. Gib HÖCHSTENS {max_zeilen} Zeilen aus, jede beginnt mit "
        "'LEKTION:' (eine gelernte Lehre), 'VORLIEBE:' (wie der Nutzer etwas will), "
        "'FAKT:' (ein dauerhafter Fakt), 'ERSETZE #<Nummer>: <neuer Text>' (ein gemerkter Eintrag "
        "ist überholt oder widerspricht dem Gespräch) oder 'VERGISS #<Nummer>' (ein Eintrag ist falsch). "
        "Lieber ersetzen als einen zweiten, widersprüchlichen Eintrag anlegen. Keine Wegwerf-Details "
        "des Einzelfalls, keine Floskeln. Gibt es nichts wirklich Bleibendes, schreibe nur 'KEINE'."
    )
    # Lesen und Schreiben des Gedächtnisses im Hintergrund: mit den Vektoren ist die Datei groß, die Oberfläche
    # stand sonst je Notiz Sekunden (Fehler-Wächter: Bremse in memory._lesen)
    alle = await asyncio.to_thread(memory.all_entries)
    gemerkt = [e for e in alle if e.get("kind") in ("vorliebe", "lektion", "fakt")][-40:]
    bestand = "\n".join(f"[#{e['id']}] ({e['kind']}) {memory.entschaerfen(e['text'])}" for e in gemerkt)
    prompt = (f"Gespräch:\n{transcript}\n\n"
              + (f"Bisher gemerkt:\n{bestand}\n\n" if bestand else "")
              + (f"{zusatz}\n\n" if zusatz else "")
              + f"Was du festhältst (höchstens {max_zeilen} Zeilen):")
    out = await backend.ask_once(prompt, system)

    def festhalten() -> list[tuple[str, str]]:     # im Hintergrund-Faden
        saved: list[tuple[str, str]] = []
        for line in (out or "").splitlines()[:max_zeilen * 2]:
            line = line.strip().lstrip("-•* ").strip()
            if (m := re.match(r"(?i)ersetze\s*#?(\d+)\s*:\s*(.+)", line)):
                e = memory.ersetzen(int(m.group(1)), m.group(2).strip())
                if e is not None:
                    saved.append((f"ersetzt #{e['id']}", e["text"]))
                continue
            if (m := re.match(r"(?i)vergiss\s*#?(\d+)", line)):
                if memory.vergessen(int(m.group(1)), "Reflexion"):
                    saved.append((f"vergessen #{m.group(1)}", ""))
                continue
            kopf, _, txt = line.partition(":")
            art = {"lektion": "lektion", "vorliebe": "vorliebe", "fakt": "fakt"}.get(kopf.strip().lower())
            txt = txt.strip()
            if art is None or len(txt) < 4:
                continue
            if memory.remember(txt, art) is not None:        # None = leer, Dublette oder verdächtig
                saved.append((art, txt))
            if len(saved) >= max_zeilen:
                break
        return saved
    return await asyncio.to_thread(festhalten)


async def skill_pflegen(backend, kennung: str, anlass: str) -> tuple[str, str | None, str] | None:
    """Ein benutzter Skill, nach dem es ein Problem gab: das Modell bessert ihn aus oder
    antwortet KEINE. Gespeichert wird nur, was der Skill-Wächter durchlässt.
    (Name, None, was geändert) = verbessert · (Name, Grund, "") = vom Wächter aufgehalten ·
    None = nichts zu tun."""
    import lernschleife as LS
    import skills
    import skillwaechter
    s = next((x for x in skills.alle() if x.kennung == kennung), None)
    verlauf = _rueckblick(backend)
    if s is None or not verlauf:
        return None
    f = LS.skill_lesen(await backend.ask_once(LS.pflege_prompt(s, anlass, verlauf), LS.PFLEGE_SYSTEM))
    if f is None:
        return None
    f["name"] = s.name
    if (grund := await asyncio.to_thread(skillwaechter.pruefen, **f, alt=s.anleitung, fremd=False,
                                         zaehlen=False, fuer_alle=s.fuer_alle, quelle="Pflege")):
        return s.name, grund, ""
    skills.schreiben(**f, fuer_alle=s.fuer_alle)
    skillwaechter.gespeichert(s.name, "Pflege")
    skills.zaehlen(s.kennung, verbessert=1)
    return s.name, None, LS.aenderung_kurz(s.anleitung, f["anleitung"])


def _teil_laden(name: str) -> None:
    """main.py ist auf vier Dateien verteilt; die übrigen (Hauptprogramm/) laufen hier im selben Namensraum."""
    import importlib.util
    spec = importlib.util.find_spec(name)
    exec(spec.loader.get_code(name), globals())


for _teil in ("main_dienste", "main_befehle", "main_start"):
    _teil_laden(_teil)
