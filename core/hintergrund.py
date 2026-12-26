"""Hintergrund-Aufgaben: lange Werkzeuge (Bild-Serie, LoRA-Training) laufen nebenbei, der Nutzer redet weiter.
Ist eine Aufgabe fertig oder gescheitert, erfährt es die Persönlichkeit bei der nächsten Nachricht
(Hinweise der Lern-Schleife) und der Nutzer sofort im Terminal; den Stand zeigt das Werkzeug `aufgaben`
und die Kopfzeile der Eingabe (↓ klappt darunter die Liste auf).

Neben den Werkzeugen der KI melden sich hier auch andere lange Arbeiten an (Shell, Downloads, Modell laden):
anmelden() → fortschritt() → abmelden(). Sie laufen in eigenen Fäden; das Register ist darum gesperrt."""
from __future__ import annotations

import asyncio
import contextvars
import threading
import time

_AUFGABEN: dict[int, dict] = {}
_NAECHSTE = [1]
_SPERRE = threading.RLock()
BEI_FERTIG: list = []          # Rückrufe(aufgabe) – z. B. die Kugel im Wache-Prozess zeigt fertige Bilder
BEHALTEN = 20                 # so viele erledigte Aufgaben bleiben in der Übersicht
FERTIG_SICHTBAR_S = 10.0      # so lange steht „✅ … fertig“ in der Kopfzeile
ZEILEN_MAX = 40               # letzte Ausgabezeilen je Aufgabe (Details in der Liste)
SHELL_MAX = 3                 # so viele Shell-Befehle laufen höchstens nebenher
# Die Aufgabe, in deren Kontext gerade gearbeitet wird (gesetzt von starten) – Werkzeuge melden darüber
# ihre Ausgabezeilen und sehen ihren eigenen Halt-Schalter.
AKTUELL: contextvars.ContextVar = contextvars.ContextVar("hintergrund_aktuell", default=None)

# Art einer Aufgabe: Symbol und Name (einzeln, mehrere) für die Kopfzeile, in dieser Reihenfolge.
ARTEN = {
    "shell": ("⚙", "Shell", "Shells"),
    "bild": ("🎨", "Bild", "Bilder"),
    "download": ("📦", "Download", "Downloads"),
    "modell": ("🧠", "Modell lädt", "Modelle laden"),
    "musik": ("🎵", "Musik", "Musik"),
    "training": ("🧬", "Training", "Trainings"),
    "aufgabe": ("⏳", "Aufgabe", "Aufgaben"),
}
_TOOL_ART = {"befehl": "shell", "bild_serie": "bild", "comic_malen": "bild", "tagesrueckblick": "bild",
             "kugel_anziehen": "bild", "portraet_bewegen": "bild", "musik_machen": "musik", "musik_cover": "musik",
             "lora_trainieren": "training", "coding_lora_trainieren": "training"}


def _nummer() -> int:
    with _SPERRE:
        nr = _NAECHSTE[0]
        _NAECHSTE[0] += 1
        return nr


def _eintragen(e: dict) -> None:
    with _SPERRE:
        _AUFGABEN[e["nr"]] = e
        for alt in sorted(_AUFGABEN)[:-BEHALTEN]:
            if _AUFGABEN[alt]["ende"] is not None:
                del _AUFGABEN[alt]


def _alle() -> list[dict]:
    with _SPERRE:
        return list(_AUFGABEN.values())


def art_von(e: dict) -> str:
    return e.get("art") or _TOOL_ART.get(e.get("tool", ""), "aufgabe")


def starten(tool: str, titel: str, arbeit, wer: str) -> int:
    """Startet `arbeit()` (liefert eine Coroutine, z. B. actions.run(act)) als Aufgabe; gibt die Nummer."""
    nr = _nummer()
    e = {"nr": nr, "tool": tool, "titel": titel, "start": time.time(), "ende": None,
         "ergebnis": None, "ok": None, "wer": wer, "halt": threading.Event(), "art": _TOOL_ART.get(tool, "aufgabe"),
         "zeilen": [], "ki": True}
    _eintragen(e)

    async def lauf():
        try:
            res = await arbeit()
            e["ergebnis"] = str(getattr(res, "text", res))
            e["ok"] = getattr(res, "ok", True)
        except asyncio.CancelledError:
            e["ergebnis"], e["ok"] = "abgebrochen", False
            raise
        except Exception as exc:
            e["ergebnis"], e["ok"] = f"{type(exc).__name__}: {exc}", False
        finally:
            if e["halt"].is_set() and not e["ok"]:         # kam sie vor dem Halt noch ins Ziel, zählt das Ergebnis
                e["ergebnis"] = "angehalten auf Wunsch des Nutzers – Fertiges bleibt. " + str(e["ergebnis"] or "")
            e["ende"] = time.time()
            _melden(e)
    import contextvars
    import notstopp
    kontext = contextvars.copy_context()
    kontext.run(notstopp.vordergrund, False)          # ESC im Vordergrund hält Hintergrund-Aufgaben nicht an
    kontext.run(notstopp.halt_setzen, e["halt"])      # … nur anhalten(nr): der Motor hört beim nächsten Schritt auf
    kontext.run(AKTUELL.set, e)
    e["task"] = asyncio.get_running_loop().create_task(lauf(), context=kontext)
    return nr


def start_text(nr: int) -> str:
    """Antwort des Werkzeugs an die KI, wenn die Aufgabe im Hintergrund gestartet ist."""
    e = _AUFGABEN[nr]
    return (f"⏳ Aufgabe #{nr} läuft im Hintergrund: {e['titel']}. Das dauert Minuten. Sag dem Nutzer kurz, "
            "dass sie läuft, und mach normal weiter – warte NICHT darauf und ruf das Werkzeug nicht noch einmal "
            "auf. Fertig: du erfährst es bei seiner nächsten Nachricht; den Stand zeigt das Werkzeug aufgaben.")


def _dauer(e: dict) -> str:
    s = int((e["ende"] or time.time()) - e["start"])
    return f"{s // 60}:{s % 60:02d} min" if s >= 60 else f"{s} s"


FUER_KI_MAX = 3000                 # so viel vom Ergebnis bekommt die Persönlichkeit (alle Bildpfade einer Serie)


def _fuer_ki(e: dict, voll: str) -> str:
    """Ergebnis für die Fertigmeldung: zu lang – dann Anfang und Ende, mit Hinweis auf das ganze."""
    if len(voll) <= FUER_KI_MAX:
        return voll
    vorn = FUER_KI_MAX // 3
    return (f"{voll[:vorn]} … (gekürzt – ganz: Werkzeug aufgaben mit nummer: {e['nr']}) … "
            f"{voll[-(FUER_KI_MAX - vorn):]}")


def _melden(e: dict) -> None:
    """Fertig/gescheitert: Hinweis an die Persönlichkeit (ganzes Ergebnis) und kurze Zeile im Terminal."""
    voll = " ".join(str(e["ergebnis"] or "").split())
    wie = "fertig" if e["ok"] else ("angehalten" if _haelt(e) else "gescheitert")
    kopf = f"Hintergrund-Aufgabe #{e['nr']} ({e['titel']}) ist nach {_dauer(e)} {wie}: "
    kurz = voll[:200]
    text = kopf + kurz
    try:
        import lernschleife
        meldung = kopf + _fuer_ki(e, voll)
        lernschleife.melden(meldung, e["wer"], max_zeichen=len(meldung))
    except Exception:
        pass
    try:
        import ui
        (ui.success if e["ok"] else ui.warn)(("✅ " if e["ok"] else "⚠ ") + text)
        if e["ok"] and e["tool"] in ("musik_machen", "musik_cover"):
            ui.musik_karte_aus(e["ergebnis"])
    except Exception:
        pass
    try:
        import debugbericht
        debugbericht.ereignis(f"Hintergrund-Aufgabe #{e['nr']} {e['tool']} {'fertig' if e['ok'] else 'gescheitert'} "
                              f"nach {_dauer(e)}: {kurz}", speicher=False)
    except Exception:
        pass
    for rueckruf in list(BEI_FERTIG):
        try:
            rueckruf(dict(e))
        except Exception:
            pass


def _fortschritt() -> str:
    try:
        import actions
        return actions.bild_status() or ""
    except Exception:
        return ""


def laufend() -> list[dict]:
    return [e for e in _alle() if e["ende"] is None]


def _werkzeug_laufend() -> list[dict]:
    """Laufende Werkzeug-Aufgaben (Bild, Musik, Training …) – ohne Shell, Downloads und Modell-Laden."""
    return [e for e in laufend() if art_von(e) not in ("shell", "download", "modell")]


def _haelt(e: dict) -> bool:
    return (h := e.get("halt")) is not None and h.is_set()


def anhalten(nr: int | None = None, wer: str | None = None) -> str:
    """Eine laufende Aufgabe anhalten (ohne `nr`: die zuletzt gestartete). Mit `wer` nur eine eigene. Der Motor
    hört beim nächsten Rechenschritt auf; schon Fertiges (Bilder einer Serie) bleibt."""
    kandidaten = [e for e in laufend() if wer is None or e.get("wer") in (wer, "")]   # "": Downloads & Co.
    if nr is not None:
        kandidaten = [e for e in kandidaten if e["nr"] == nr]
    if not kandidaten:
        return (f"Keine laufende Aufgabe #{nr}." if nr is not None else "Gerade läuft keine Hintergrund-Aufgabe.")
    e = kandidaten[-1]
    if e.get("halt") is None:
        return f"Aufgabe #{e['nr']} lässt sich nicht anhalten."
    if _haelt(e):
        return f"Aufgabe #{e['nr']} hält schon an."
    e["halt"].set()
    if callable(e.get("abbrechen")):
        try:
            e["abbrechen"]()
        except Exception:
            pass
    return (f"⏹ Aufgabe #{e['nr']} ({e['titel']}) hält beim nächsten Rechenschritt an. "
            "Fertiges bleibt, gelöscht wird nichts.")


def alles_anhalten() -> list[str]:
    """NemiCLI endet: alle laufenden Aufgaben anhalten, damit das Beenden nicht auf sie wartet. Gibt ihre Titel."""
    titel = []
    for e in laufend():
        titel.append(str(e.get("titel") or e.get("tool") or "Aufgabe"))
        if e.get("halt") is not None:
            e["halt"].set()
        if callable(e.get("abbrechen")):
            try:
                e["abbrechen"]()
            except Exception:
                pass
    return titel


def ergebnis(nr: int, wer: str | None = None) -> str:
    """Das ganze Ergebnis einer Aufgabe – mit `wer` nur einer eigenen."""
    e = _eintrag(nr)
    if e is None or not (wer is None or e.get("wer") in (wer, "")):
        return f"Keine Aufgabe #{nr} von dir."
    if e["ende"] is None:
        return f"#{nr} läuft noch seit {_dauer(e)}: {e['titel']}"
    return f"#{nr} {_zustand(e)} ({_dauer(e)}): {e['titel']}\n{e['ergebnis'] or '(kein Ergebnis)'}"


# Werkzeuge, die die Grafikkarte belegen: neben einer laufenden Aufgabe starten sie nicht –
# zwei Grafikkarten-Arbeiten zugleich können den Grafikspeicher sprengen.
GPU_WERKZEUGE = {"bild_malen", "bild_serie", "comic_malen", "tagesrueckblick", "musik_machen", "musik_cover", "kugel_anziehen", "portraet_bewegen", "lora_trainieren",
                 "coding_lora_trainieren",
                 "stimme_probe", "stimme_festlegen", "vorlesen"}


def gpu_belegt() -> dict | None:
    """Die laufende Aufgabe, die die Grafikkarte belegt – sonst None (andere Hintergrund-Arbeit sperrt nichts)."""
    l = [e for e in laufend() if e["tool"] in GPU_WERKZEUGE]
    return l[-1] if l else None


def sperre(tool: str) -> str:
    """Antwort an die KI, wenn `tool` jetzt nicht starten darf – sonst leer."""
    e = gpu_belegt() if tool in GPU_WERKZEUGE else None
    if e is None:
        return ""
    return (f"⛔ Nicht gestartet: Im Hintergrund läuft gerade Aufgabe #{e['nr']} ({e['titel']}, seit {_dauer(e)}). "
            "Die Grafikkarte ist belegt – eine zweite Aufgabe daneben kann das Programm abstürzen lassen. Starte jetzt "
            "nichts mit Bild, Video, Stimme oder Training und ruf das Werkzeug nicht noch einmal auf. Du kannst normal "
            "schreiben und reden; ist die Aufgabe fertig, erfährst du es bei der nächsten Nachricht (Stand: aufgaben).")


def prompt_hinweis() -> str:
    """Block für den System-Prompt, solange eine Aufgabe läuft – damit die KI es vorher weiß. Mit Startzeit statt
    Laufzeit: der Block bleibt gleich, solange die Aufgabe läuft (Präfix-Cache lokaler Modelle)."""
    def seit(e):
        return f"#{e['nr']} {e['titel']} (seit {time.strftime('%H:%M', time.localtime(e['start']))} Uhr)"
    gpu = [e for e in laufend() if e.get("tool") in GPU_WERKZEUGE]
    shell = [e for e in laufend() if art_von(e) == "shell" and e.get("ki")]
    text = ""
    if gpu:
        text += (f"\n\n# ⏳ Gerade läuft im Hintergrund: {', '.join(seit(e) for e in gpu)}\n"
                 "Die Grafikkarte ist belegt. Bis die Aufgabe fertig ist, startest du keine Bilder, Bild-Serien, "
                 "Videos, Stimme oder Trainings – du kannst nur normal schreiben, nachsehen und reden.\n")
    if shell:
        text += (f"\n\n# ⚙ Shell-Befehle laufen nebenher: {', '.join(seit(e) for e in shell)}\n"
                 "Das Ergebnis erfährst du bei einer der nächsten Nachrichten; den Stand samt letzter Ausgabe zeigt "
                 "das Werkzeug aufgaben. Starte denselben Befehl nicht noch einmal.\n")
    return text


def stand_text() -> str:
    """Kurz für die Eingabezeile: „⏳ #3 Serie: Bild 2/6 (14.8s)“ – leer ohne laufende Aufgabe."""
    l = _werkzeug_laufend()
    if not l:
        return ""
    e = l[-1]
    f = _fortschritt()
    return f"⏳ #{e['nr']} {f}" if f else f"⏳ #{e['nr']} {e['titel']} ({_dauer(e)})"


_SYMBOL = {"bild_serie": "🎨", "comic_malen": "📖", "tagesrueckblick": "🌙", "musik_machen": "🎵", "musik_cover": "🎵", "kugel_anziehen": "👗", "lora_trainieren": "🧬", "coding_lora_trainieren": "🧠"}


def plakette() -> tuple[str, str] | None:
    """Kurz für die Kopfzeile über der Eingabe: („🎨“, „#2 Serie 2/6 · noch 1:43“) – None ohne Aufgabe."""
    import re
    l = _werkzeug_laufend()
    if not l:
        return None
    e = l[-1]
    f = _fortschritt()
    m = re.search(r"(\d+)\s*/\s*(\d+)", f)
    if m:
        art = f.split(":")[0].strip()[:12] if ":" in f[:m.start()] else ""
        noch = re.search(r"noch (?:etwa |ca\. )?([\d:]+(?:\s*min)?)", f)
        text = (f"#{e['nr']} {art + ' ' if art else ''}{m.group(1)}/{m.group(2)}"
                + (f" · noch {noch.group(1)}" if noch else ""))
    else:
        titel = e["titel"].split(" ", 1)[-1] if not e["titel"][:1].isalnum() else e["titel"]
        text = f"#{e['nr']} {titel} ({_dauer(e)})"
    if (n := len(l)) > 1:
        text += f" (+{n - 1})"
    return _SYMBOL.get(e["tool"], "⏳"), text


def uebersicht(wer: str | None = None) -> str:
    """Für das Werkzeug `aufgaben`: laufende und erledigte Aufgaben – mit `wer` nur die dieser Persönlichkeit
    (fremde zählen nur mit, ohne Titel und Ergebnis)."""
    alle = _alle()
    eigene = [e for e in alle if wer is None or e.get("wer") in (wer, "")]
    fremd = len(alle) - len(eigene)
    if not eigene:
        return "Keine Hintergrund-Aufgaben." + (f" ({fremd} einer anderen Persönlichkeit.)" if fremd else "")
    zeilen = [f"({fremd} weitere einer anderen Persönlichkeit.)"] if fremd else []
    f = _fortschritt()
    for e in sorted(eigene, key=lambda x: x["nr"]):
        if e["ende"] is None:
            zustand = "hält an, lief" if _haelt(e) else "läuft"
            if art_von(e) in ("shell", "download", "modell"):
                letzte = " | ".join((e.get("zeilen") or [])[-3:])
                zeilen.append(f"#{e['nr']} {zustand} seit {_dauer(e)}: {e['titel']}"
                              + (f" – {_anteil_text(e)}" if _anteil_text(e) else "")
                              + (f" – zuletzt: {letzte}" if letzte else ""))
                continue
            zeilen.append(f"#{e['nr']} {zustand} seit {_dauer(e)}: {e['titel']}" + (f" – {f}" if f else ""))
        else:
            kurz = " ".join(str(e["ergebnis"] or "").split())[:160]
            zeilen.append(f"#{e['nr']} {'fertig' if e['ok'] else 'gescheitert'} ({_dauer(e)}): {e['titel']} – {kurz}")
    return "\n".join(zeilen)


# ---------------------------------------------------------------------------
# Andere lange Arbeiten (Shell, Downloads, Modell laden) – aus beliebigen Fäden
# ---------------------------------------------------------------------------

def anmelden(art: str, titel: str, *, abbrechen=None, wer: str = "") -> int:
    """Eine Arbeit, die nicht über starten() läuft, sichtbar machen. `abbrechen()`: hält sie an (aus der Liste).
    Gibt die Nummer für fortschritt()/abmelden()."""
    e = {"nr": _nummer(), "tool": art, "art": art if art in ARTEN else "aufgabe", "titel": titel,
         "start": time.time(), "ende": None, "ergebnis": None, "ok": None, "wer": wer,
         "halt": threading.Event(), "abbrechen": abbrechen, "zeilen": [], "ki": False}
    _eintragen(e)
    return e["nr"]


def _eintrag(nr) -> dict | None:
    with _SPERRE:
        return _AUFGABEN.get(nr)


def fortschritt(nr: int, anteil: float | None = None, zeile: str | None = None) -> None:
    """Stand einer angemeldeten Arbeit: `anteil` 0…1 (wenn bekannt), `zeile` = was sie gerade tut."""
    e = _eintrag(nr)
    if e is None:
        return
    if anteil is not None:
        e["fortschritt"] = max(0.0, min(1.0, float(anteil)))
    if zeile:
        zeile_anhaengen(e, zeile)


def zeile_anhaengen(e: dict, zeile: str) -> None:
    z = " ".join(str(zeile).split())[:200]
    if not z:
        return
    with _SPERRE:
        liste = e.setdefault("zeilen", [])
        liste.append(z)
        del liste[:-ZEILEN_MAX]


def abmelden(nr: int, ok: bool | None = True, ergebnis: str = "") -> None:
    """Fertig (ok), gescheitert (False) oder angehalten (None). Ein Fehler bleibt in der Kopfzeile stehen,
    bis die Liste ihn gezeigt hat."""
    e = _eintrag(nr)
    if e is None or e["ende"] is not None:
        return
    e["ok"] = bool(ok) if ok is not None else False
    if ok is None:
        e["halt"].set()
    e["ergebnis"] = ergebnis
    e["ende"] = time.time()


def _zustand(e: dict) -> str:
    if e["ende"] is None:
        return "hält an" if _haelt(e) else "läuft"
    if e.get("ok"):
        return "fertig"
    return "angehalten" if _haelt(e) else "gescheitert"


def _anteil_text(e: dict) -> str:
    """„43 %“ oder „2/6“ – leer, wenn kein Fortschritt bekannt ist."""
    if e.get("fortschritt") is not None:
        return f"{int(e['fortschritt'] * 100)} %"
    if e.get("tool") in GPU_WERKZEUGE and e["ende"] is None:
        import re
        if (m := re.search(r"(\d+)\s*/\s*(\d+)", _fortschritt())):
            return f"{m.group(1)}/{m.group(2)}"
    return ""


def _anteil(e: dict) -> float | None:
    """Fortschritt 0 … 1 – None, wenn er nicht bekannt ist."""
    import re
    text = _anteil_text(e)
    if (m := re.fullmatch(r"(\d+)/(\d+)", text)) and int(m.group(2)):
        return min(1.0, int(m.group(1)) / int(m.group(2)))
    return float(e["fortschritt"]) if e.get("fortschritt") is not None else None


def balken(jetzt: float | None = None) -> str:
    """Stand für den Taskleisten-Knopf: „0“ … „100“ (die Aufgabe, die am weitesten zurück ist), „laeuft“ ohne
    bekannten Anteil, „fertig“ für FERTIG_SICHTBAR_S, „fehler“, bis die Liste ihn gezeigt hat, sonst „aus“."""
    jetzt = time.time() if jetzt is None else jetzt
    alle = _alle()
    if lauf := [e for e in alle if e["ende"] is None]:
        anteile = [a for e in lauf if (a := _anteil(e)) is not None]
        return str(int(min(anteile) * 100)) if anteile else "laeuft"
    if f := _fortschritt():                      # Malen im Vordergrund
        import re
        m = re.search(r"(\d+)\s*/\s*(\d+)", f)
        return str(min(100, int(m.group(1)) * 100 // int(m.group(2)))) if m and int(m.group(2)) else "laeuft"
    if any(not e.get("ok") and not _haelt(e) and not e.get("gesehen") for e in alle):
        return "fehler"
    return "fertig" if any(e.get("ok") and jetzt - e["ende"] < FERTIG_SICHTBAR_S for e in alle) else "aus"


def zusammenfassung(jetzt: float | None = None) -> list[tuple[str, str]]:
    """Kurz für die Kopfzeile der Eingabe, je Art eine Plakette: („⚙“, „1 Shell“), („📦“, „43 %“), dazu
    („✅“, „… fertig“) für FERTIG_SICHTBAR_S und („⚠“, „… gescheitert“), bis die Liste ihn gezeigt hat."""
    jetzt = time.time() if jetzt is None else jetzt
    alle = _alle()
    raus: list[tuple[str, str]] = []
    for art, (symbol, eins, mehr) in ARTEN.items():
        l = [e for e in alle if e["ende"] is None and art_von(e) == art]
        if not l:
            continue
        if len(l) > 1:
            raus.append((symbol, f"{len(l)} {mehr}"))
        elif art == "shell":
            raus.append((symbol, f"1 {eins}"))
        elif l[0].get("tool") in GPU_WERKZEUGE and (alt := plakette()) is not None:
            raus.append((symbol, alt[1].split(" ", 1)[-1] if alt[1].startswith("#") else alt[1]))
        else:
            anteil = _anteil_text(l[0])
            titel = _kurztitel(l[0])
            raus.append((symbol, f"{titel} {anteil}".strip() if anteil else titel))
    fertig = [e for e in alle if e["ende"] is not None and e.get("ok") and jetzt - e["ende"] < FERTIG_SICHTBAR_S]
    gescheitert = [e for e in alle if e["ende"] is not None and not e.get("ok") and not _haelt(e)
                   and not e.get("gesehen")]
    for symbol, liste_, wort in (("✅", fertig, "fertig"), ("⚠", gescheitert, "gescheitert")):
        if len(liste_) == 1:
            raus.append((symbol, f"{_kurztitel(liste_[0])} {wort}"))
        elif liste_:                                  # mehrere: eine Plakette, die Zeile bleibt frei
            raus.append((symbol, f"{len(liste_)} {wort}"))
    return raus


def _kurztitel(e: dict) -> str:
    """Titel ohne führendes Symbol, höchstens 28 Zeichen."""
    t = str(e.get("titel") or "")
    if t[:1] and not t[:1].isalnum():
        t = t.split(" ", 1)[-1]
    return t if len(t) <= 28 else t[:27] + "…"


def liste() -> list[dict]:
    """Für die aufgeklappte Liste unter der Eingabe: laufende zuerst, dann die erledigten (neueste oben)."""
    alle = _alle()
    lauf = sorted((e for e in alle if e["ende"] is None), key=lambda e: e["nr"])
    fertig = sorted((e for e in alle if e["ende"] is not None), key=lambda e: e["ende"], reverse=True)
    raus = []
    for e in lauf + fertig:
        symbol = ARTEN.get(art_von(e), ARTEN["aufgabe"])[0]
        zustand = _zustand(e)
        if zustand == "fertig":
            symbol = "✅"
        elif zustand == "gescheitert":
            symbol = "⚠"
        with _SPERRE:
            zeilen = list(e.get("zeilen") or [])
        if e["ende"] is not None and e.get("ergebnis") and not zeilen:
            zeilen = [" ".join(str(e["ergebnis"]).split())[:200]]
        raus.append({"nr": e["nr"], "symbol": symbol, "titel": _kurztitel(e), "zustand": zustand,
                     "anteil": _anteil_text(e), "dauer": _dauer(e), "zeilen": zeilen,
                     "anhaltbar": e["ende"] is None and e.get("halt") is not None and not _haelt(e)})
    return raus


def fuer_fenster() -> list[dict]:
    """Laufende Aufgaben fürs Desktop-Fenster: Nummer, Symbol, Titel, Anteil 0 … 1 (None: unbekannt) und Stand."""
    raus = []
    for e in sorted(laufend(), key=lambda e: e["nr"]):
        stand = [t for t in (_anteil_text(e), _dauer(e)) if t]
        raus.append({"nr": e["nr"], "symbol": ARTEN.get(art_von(e), ARTEN["aufgabe"])[0], "titel": _kurztitel(e),
                     "anteil": _anteil(e), "stand": " · ".join(stand),
                     "anhaltbar": e.get("halt") is not None and not _haelt(e)})
    return raus


def dauer_text(e: dict) -> str:
    return _dauer(e)


def gesehen() -> None:
    """Die Liste war offen: gescheiterte Aufgaben verschwinden aus der Kopfzeile."""
    for e in _alle():
        if e["ende"] is not None:
            e["gesehen"] = True


def _test_reset() -> None:                                             # nur für Tests
    _AUFGABEN.clear()
    _NAECHSTE[0] = 1
