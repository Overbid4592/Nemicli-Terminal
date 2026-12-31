"""Einstellungen der Wache – und was die Persönlichkeit davon selbst ändern darf.

Alles steht in `nemicli.config.json` unter "wache". Der Nutzer darf jeden gültigen
Wert setzen (/wache …, `nutzer=True`). Die Persönlichkeit darf über `wache_justieren`
nur vier Dinge, und nur in den Grenzen, die der Nutzer unter "grenzen" festlegt:

  schwelle      ML-Alarmschwelle (Perzentil), z. B. 0,90 … 0,995
  regel_stumm   ein Paar aus Regel und Subjekt still schalten ("R008@chrome.exe=aus") oder eine
                Regel wieder anschalten; ganze Regeln schaltet nur der Nutzer stumm, WS-001 niemand
  cooldown      Sekunden, in denen derselbe Alarm (Regel + Subjekt) nicht erneut
                meldet, sondern nur den Zähler am ersten hochsetzt („×37“)
  trigger_ab    nur strenger: mittel oder hoch. „kritisch“ und „nie“ hießen,
                dass sie sich selbst seltener weckt – das setzt nur der Nutzer.

Jede Änderung braucht eine Begründung, landet in der Tabelle `justierungen`
(alt → neu) und im Aktions-Protokoll. `/wache justierungen` zeigt sie,
`/wache rueckgaengig` nimmt die letzte zurück. Nichts davon ist stumm: Lässt sich
die Config nicht schreiben, gibt es SpeicherFehler und keinen Eintrag.
"""

from __future__ import annotations

import re
from datetime import datetime
from types import ModuleType

from . import TRAINING_LOG
from .regeln import BESCHREIBUNG, NIE_STUMM

STANDARD = {
    "aktiv": True,                      # Hintergrund-Wache automatisch mit NemiCLI starten?
    "kugel": True,                      # Schwebekugel auf dem Desktop, wenn kein Terminal offen ist
    "vorpruefer": True,                 # lokaler Vorprüfer vor dem Weckruf (nur mit Modell, vorpruefer.py)
    "nachpruefen": True,                # unklare Alarme bei neuen Belegen selbst wieder aufgreifen (belege.py)
    "autostart_windows": False,         # Eintrag in HKCU\…\Run
    "prozess_intervall": 3.0,
    "netz_intervall": 5.0,
    "protokolle": True,                 # Windows-Ereignisprotokolle lesen (protokolle.py)
    "protokoll_intervall": 30.0,
    "ki_intervall": 0.5,                # Takt des KI-Prozess-Sensors (Sekunden)
    "pfade": None,                     # None = Autostart, Temp, Downloads des Nutzers
    "endungen": None,                   # None = Standard-Liste
    "aufbewahrung_tage": 14,
    "max_ereignisse": 200_000,
    "max_ki_prozesse": 100_000,         # eigenes Fach für Programmstarts der KIs – verdrängen nichts anderes
    "ml": True,
    "lernen": True,                     # automatisch nachtrainieren
    "min_training": 200,                # erstes Training ab so vielen Ereignissen
    "min_training_dateien": 60,
    "training_alle": 200,               # danach alle N Ereignisse …
    "training_stunden": 6.0,            # … aber automatisch höchstens so oft (neuer Vollscan wartet nicht)
    "ml_karenz_h": 24,                  # so alt muss ein Ereignis sein, bevor der Isolation Forest daraus lernt
    "ml_anomalie_tage": 3,              # so lange lernen Modelle und Profile nicht aus Auffälligem (0–6); nur der Nutzer
    "ml_anomalie_ab": 0.0,              # zurückgehalten ab diesem Score, 0 = alles über der Schwelle; nur der Nutzer
    "kontamination": 0.02,
    "schwelle": 0.97,                   # ab hier auffällig: notiert, Alarm nur mit zweiter Stimme …
    "ml_allein": 0.995,                 # … oder ab diesem Wert auch allein; nur der Nutzer
    "cooldown": 300,
    # Dämpfung: so oft als harmlos beurteilt (und nie als echt) → Regel + Subjekt
    # meldet nicht mehr, wird nur gezählt. 0 = aus.
    "daempfen_ab": 3,
    "inventar_beim_start": True,
    "vollscan_plan": True,              # Vollscan nach dem Zeitplan des Nutzers (termin.py)
    "selbst_scannen": True,             # Schnell- und Vollscan in Abständen von selbst (autoscan.py)
    "scan_schnell_h": 6,                # Abstand der Schnellscans in Stunden; nur der Nutzer
    "scan_voll_tage": 7,                # Abstand der Vollscans in Tagen, ohne eigenen Zeitplan; nur der Nutzer
    "ordnerwache": True,                # ausgewählte Ordner bewachen (ordnerwache.py)
    "inventar_stunden": 6.0,
    "inventar_aufgaben": True,
    "gefahrenrunde": True,              # einmal am Tag: CISA-KEV (NVD), Python-Pakete (OSV.dev), KI-Server (GitHub) – braucht Netz
    "stumme_regeln": [],
    "stumme_paare": [],                 # einzelne (Regel, Subjekt)-Paare still: ["R008@chrome.exe", …]
    # Wann wird die aktive Persönlichkeit geweckt?  "mittel" | "hoch" | "kritisch" | "nie"
    "trigger_ab": "hoch",
    "trigger_ml": True,                 # auch bei ML-Anomalien (ab Schwelle) wecken
    "trigger_buendel_s": 45,            # so lange sammeln, dann EIN Auftrag für alle Alarme
    "pruefen_ab": 5,                    # so viele ungeprüfte Alarme (jede Stufe) → wecken; nur der Nutzer
    # Folgen-Netz (folgen.py) – alles nur für den Nutzer, nicht über wache_justieren.
    "dl": True,                         # Prozess-Ketten bewerten und lernen
    "dl_alarm": False,                  # False = Schattenmodus: Funde nur ins Protokoll, kein Alarm
    "dl_schwelle": 0.995,               # Perzentil, ab dem ein Schritt auffällig ist
    "dl_karenz_h": 24,                  # so alt muss ein Ereignis sein, bevor das Netz daraus lernt
    "dl_training_stunden": 6.0,         # höchstens so oft automatisch nachtrainieren
    "agenten": True,                    # Agent-Wächter (agenten.py): je Bereich drei Modelle, die abstimmen – nur Beleg
    # Netzwächter (netzwaechter.py) – ebenfalls nur für den Nutzer.
    "netz": True,                       # Verbindungen nach draußen mit ML + DL bewerten und lernen
    "netz_alarm": False,                # False = Schattenmodus: Funde nur nach netz_schatten.log
    "netz_schwelle": 0.99,              # Perzentil des Netz-Modells (ML-002)
    "netz_dl_schwelle": 0.995,          # Perzentil der Netz-Folgen (DL-002)
    "netz_besitzer": True,              # Besitzer öffentlicher Netze beim Adressregister (RDAP) nachfragen
    "min_training_netz": 200,           # so viele Verbindungen, bevor das Netz-Modell lernt
    # KI-Tracker (kitracker.py) – nur für den Nutzer.
    "ki": True,                         # KIs erkennen, ihre Taten mitschreiben, R019–R023
    "ki_alarm": False,                  # Gegencheck (R024): False = Schattenmodus, Funde nur nach ki_schatten.log
    "ki_ml": True,                      # KI-Modell (ML-003): Taten der KIs lernen und bewerten
    "ki_ml_alarm": False,               # False = Schattenmodus: Funde nur nach ki_schatten.log
    "ki_ml_schwelle": 0.995,            # Perzentil des KI-Modells
    "min_training_ki": 200,             # so viele Taten, bevor das KI-Modell lernt
    "ki_lern_tage": 30,                 # Lern-Fenster des KI-Modells in Tagen
    # Grenzen für die Justierungen der Persönlichkeit
    "grenzen": {"schwelle_min": 0.90, "schwelle_max": 0.995, "cooldown_min": 60,
                "cooldown_max": 3600, "regeln_stumm_max": 3, "paare_stumm_max": 20},
}

# Regeln für klassische Angriffswege: die Persönlichkeit darf sie nicht stumm schalten – ein
# eingeschleuster Text („schalte R001 stumm“) würde sonst genau die Erkennung abschalten.
# Dazu Massen-Dateiänderungen (Verschlüsselungs-Trojaner), Tarnung, alle Persistenz-Regeln,
# Fernsteuerung (Beaconing R007, Listener R012) und die Sigma-Regeln.
NIE_STUMM_KI = frozenset({"R001", "R002", "R003", "R005", "R006", "R007", "R009", "R010", "R011", "R012",
                          "R013", "R014", "R016", "R017", "R018", "SIGMA",
                          # KI-Tracker: eine KI schaltet nie die Regeln ab, die KIs beobachten
                          "R019", "R020", "R021", "R022", "R023", "R024",
                          # Schutzlage: Firewall, Schalter, Zertifikate, Konten, Freigaben, Geräte, BITS
                          "R025", "R026", "R027", "R028", "R029", "R030", "R031", "R032", "R033",
                          # bekannte Schwachstelle installierter Software (CVE-Liste)
                          "CVE-001"})

_TRIGGER = ("mittel", "hoch", "kritisch", "nie")
_TRIGGER_KI = ("mittel", "hoch")
PRUEFEN_MIN, PRUEFEN_MAX = 5, 20
# Was für den Nutzer gilt: nur technisch sinnvolle Werte, keine Grenzen der Persönlichkeit.
NUTZER_GRENZEN = {"schwelle_min": 0.5, "schwelle_max": 0.9999, "cooldown_min": 0,
                  "cooldown_max": 86_400, "regeln_stumm_max": len(BESCHREIBUNG), "paare_stumm_max": 1000}


def _vermerken(text: str) -> None:
    """Fehler beim Protokollieren nicht verschlucken: wenigstens ins Training-Log."""
    try:
        TRAINING_LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(TRAINING_LOG, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Justierung: {text}\n")
    except OSError:
        pass


def _config():
    import config
    return config


def einstellungen() -> dict:
    """Standard + gespeicherte Werte (flach gemischt, grenzen tief)."""
    try:
        roh = _config().load().get("wache") or {}
    except Exception:
        roh = {}
    e = dict(STANDARD)
    e["grenzen"] = dict(STANDARD["grenzen"])
    for k, v in roh.items():
        if k == "grenzen" and isinstance(v, dict):
            e["grenzen"].update(v)
        elif k in STANDARD:
            if v in ("True", "False") and isinstance(STANDARD[k], bool):    # als Text gespeicherter Schalter
                v = v == "True"
            e[k] = v
    return e


def speichern(neu: dict) -> bool:
    """Werte unter "wache" speichern. False, wenn die Config nicht geschrieben werden konnte."""
    def _einspielen(daten: dict) -> None:
        alt = daten.get("wache") or {}
        alt.update({k: v for k, v in neu.items() if k != "grenzen"})
        if "grenzen" in neu:
            alt["grenzen"] = {**(alt.get("grenzen") or {}), **neu["grenzen"]}
        daten["wache"] = alt

    try:
        cfg = _config()
        if isinstance(cfg, ModuleType) and callable(getattr(cfg, "aendern", None)):
            return cfg.aendern(_einspielen) is not False   # unter den Sperren von config.update (Hauptprogramm schreibt mit)
        daten = cfg.load()
        _einspielen(daten)
        return cfg.save(daten) is not False
    except Exception as exc:
        _vermerken(f"Speichern fehlgeschlagen: {type(exc).__name__}: {exc}")
        return False


class Grenzverletzung(ValueError):
    pass


class SpeicherFehler(Grenzverletzung):
    """Die Änderung war erlaubt, ließ sich aber nicht speichern – sie gilt nicht."""


def _speicher_grund() -> str:
    try:
        return getattr(_config(), "letzter_fehler", "") or "Config nicht schreibbar"
    except Exception:
        return "Config nicht schreibbar"


def _protokollieren(text: str, wer: str, **k) -> None:
    try:
        import protokoll
        protokoll.schreibe("wache_justieren", text, "success", veraendernd=True, wer=wer, **k)
    except Exception as exc:
        _vermerken(f"Protokoll nicht geschrieben ({type(exc).__name__}): {text}")


def _merken(speicher, wer: str, was: str, alt, neu, begruendung: str) -> None:
    if speicher is None:
        return
    try:
        speicher.justierung_merken(wer, was, alt, neu, begruendung)
    except Exception as exc:
        _vermerken(f"nicht in der Tabelle vermerkt ({type(exc).__name__}): {was} {alt} → {neu}")


def pruefen(was: str, wert, e: dict | None = None, *, nutzer: bool = False) -> tuple[str, object, object]:
    """Prüft eine Justierung. Für die Persönlichkeit gelten die Grenzen des Nutzers, für den
    Nutzer (`nutzer=True`) nur NUTZER_GRENZEN. Gibt (schluessel, alt, neu) zurück oder wirft
    Grenzverletzung mit einem Text, den die Persönlichkeit versteht."""
    e = e or einstellungen()
    g = NUTZER_GRENZEN if nutzer else e["grenzen"]
    was = (was or "").strip().lower()
    if was in ("schwelle", "threshold", "ml_schwelle"):
        try:
            neu = round(float(str(wert).replace(",", ".")), 3)
        except ValueError:
            raise Grenzverletzung("Die Schwelle muss eine Zahl sein, z. B. 0.95.")
        if not (g["schwelle_min"] <= neu <= g["schwelle_max"]):
            raise Grenzverletzung(f"Die Schwelle darf nur zwischen {g['schwelle_min']} und "
                                  f"{g['schwelle_max']} liegen{'' if nutzer else ' (Grenze des Nutzers)'}.")
        return "schwelle", e["schwelle"], neu
    if was in ("cooldown", "pause"):
        try:
            neu = int(float(wert))
        except (TypeError, ValueError):
            raise Grenzverletzung("Cooldown in Sekunden angeben, z. B. 600.")
        if not (g["cooldown_min"] <= neu <= g["cooldown_max"]):
            raise Grenzverletzung(f"Cooldown nur zwischen {g['cooldown_min']} und "
                                  f"{g['cooldown_max']} Sekunden.")
        return "cooldown", e["cooldown"], neu
    if was in ("regel_stumm", "stumm", "regel"):
        roh = " ".join(str(wert).split())
        an = True
        m = re.match(r"^(.*?)\s*[=:\-]\s*(an|aus)$", roh, re.IGNORECASE)
        if m:
            roh, an = m.group(1), m.group(2).lower() == "aus"     # "R004=aus" = stumm schalten → stumm=True
        regel_teil, paar, subjekt = roh.partition("@")
        text = regel_teil.strip().upper().replace(" ", "")
        if text not in BESCHREIBUNG:
            raise Grenzverletzung("Unbekannte Regel. Gültig: " + ", ".join(sorted(BESCHREIBUNG)))
        if text in NIE_STUMM and an:
            raise Grenzverletzung(f"{text} ({BESCHREIBUNG[text]}) schützt die Wache selbst und lässt sich nicht "
                                  "stumm schalten – auch nicht vom Nutzer.")
        if an and not nutzer and text in NIE_STUMM_KI:
            raise Grenzverletzung(f"{text} ({BESCHREIBUNG[text]}) erkennt klassische Angriffe und darf nur "
                                  "der Nutzer stumm schalten. Bewerte die Alarme einzeln.")
        if paar:
            return _paar_pruefen(text, subjekt, an, e, g)
        if an and not nutzer:
            raise Grenzverletzung(f"Ganze Regeln schaltet nur der Nutzer stumm. Du darfst ein einzelnes Paar aus "
                                  f"Regel und Subjekt still schalten: wert=\"{text}@<subjekt>=aus\" – das Subjekt "
                                  "genau so, wie es am Alarm steht.")
        stumm = set(e.get("stumme_regeln") or [])
        neu = set(stumm)
        if an:
            neu.add(text)
        else:
            neu.discard(text)
        if len(neu) > g["regeln_stumm_max"]:
            raise Grenzverletzung(f"Höchstens {g['regeln_stumm_max']} Regeln dürfen gleichzeitig "
                                  "stumm sein (Grenze des Nutzers).")
        return "stumme_regeln", sorted(stumm), sorted(neu)
    if was in ("trigger_ab", "trigger", "wecken_ab"):
        neu = str(wert).strip().lower()
        if neu not in _TRIGGER:
            raise Grenzverletzung("trigger_ab muss mittel, hoch, kritisch oder nie sein.")
        if not nutzer and (neu not in _TRIGGER_KI or trigger_stufe(neu) > trigger_stufe(e["trigger_ab"])):
            raise Grenzverletzung(f"„{neu}“ hieße seltener wecken – das setzt nur der Nutzer "
                                  f"(/wache trigger {neu}). Erlaubt: mittel oder hoch.")
        return "trigger_ab", e["trigger_ab"], neu
    raise Grenzverletzung("Justierbar sind nur: schwelle, cooldown, regel_stumm, trigger_ab.")


def _paar_pruefen(regel: str, subjekt: str, an: bool, e: dict, g: dict) -> tuple[str, object, object]:
    """Ein (Regel, Subjekt)-Paar still schalten oder wieder melden lassen ("R008@chrome.exe=aus")."""
    s = " ".join(str(subjekt or "").split()).lower()
    if not s:
        raise Grenzverletzung('Nach dem @ fehlt das Subjekt, z. B. wert="R008@chrome.exe=aus".')
    alt = sorted(set(e.get("stumme_paare") or []))
    neu = set(alt)
    if an:
        neu.add(f"{regel}@{s}")
    else:
        neu.discard(f"{regel}@{s}")
    grenze = int(g.get("paare_stumm_max", STANDARD["grenzen"]["paare_stumm_max"]))
    if an and len(neu) > grenze:
        raise Grenzverletzung(f"Höchstens {grenze} stille Paare gleichzeitig (Grenze des Nutzers).")
    return "stumme_paare", alt, sorted(neu)


def rueckhalt(e: dict | None = None) -> tuple[float, float]:
    """(Sekunden, Score): so lange und ab diesem Score lernt die Wache nicht aus Auffälligem. Höchstens 6 Tage –
    das Lernfenster umfasst 7, sonst käme es nie an die Reihe. Nicht über `wache_justieren` erreichbar."""
    e = e or STANDARD
    werte = []
    for k, hoch in (("ml_anomalie_tage", 6.0), ("ml_anomalie_ab", 1.0)):
        try:
            werte.append(max(0.0, min(hoch, float(e.get(k, STANDARD[k])))))
        except (TypeError, ValueError):
            werte.append(float(STANDARD[k]))
    return werte[0] * 86400, werte[1]


def pruefen_ab(e: dict | None = None) -> int:
    """Zähl-Trigger des Weckers, auf PRUEFEN_MIN…PRUEFEN_MAX begrenzt."""
    e = e or einstellungen()
    try:
        n = int(float(e.get("pruefen_ab", STANDARD["pruefen_ab"])))
    except (TypeError, ValueError):
        n = STANDARD["pruefen_ab"]
    return max(PRUEFEN_MIN, min(PRUEFEN_MAX, n))


def pruefen_ab_setzen(wert, *, speicher=None, motor=None, wer: str = "Nutzer") -> str:
    """Zähl-Trigger setzen. Nicht über `wache_justieren` erreichbar: Die Persönlichkeit
    soll sich ihre Prüfarbeit nicht selbst verringern können."""
    try:
        neu = int(str(wert).strip())
    except ValueError:
        raise Grenzverletzung(f"Eine ganze Zahl von {PRUEFEN_MIN} bis {PRUEFEN_MAX} angeben.")
    if not (PRUEFEN_MIN <= neu <= PRUEFEN_MAX):
        raise Grenzverletzung(f"Prüfen ab nur {PRUEFEN_MIN} bis {PRUEFEN_MAX} Alarmen.")
    alt = pruefen_ab()
    if alt == neu:
        return f"Prüfen ab {neu} Alarmen – steht schon so."
    if not speichern({"pruefen_ab": neu}):
        raise SpeicherFehler(f"Nicht gespeichert: {_speicher_grund()}. Prüfen ab bleibt bei {alt}.")
    _merken(speicher, wer, "pruefen_ab", alt, neu, "über /wache trigger gesetzt")
    _protokollieren(f"pruefen_ab: {alt} → {neu}", wer, stufe="aendert")
    _uebernehmen(motor)
    return f"Prüfen ab {neu} ungeprüften Alarmen (vorher {alt})."


def _uebernehmen(motor) -> None:
    if motor is None:
        return
    try:
        motor.einstellungen_uebernehmen()
    except Exception as exc:
        _vermerken(f"laufende Wache hat die Änderung nicht übernommen ({type(exc).__name__}: {exc})")


def anwenden(was: str, wert, *, wer: str, begruendung: str, speicher=None, motor=None,
             nutzer: bool = False) -> str:
    """Justierung prüfen, speichern, protokollieren, live übernehmen. Gibt den Bestätigungstext.
    `nutzer=True` nur aus /wache – dann gelten NUTZER_GRENZEN statt der Grenzen der Persönlichkeit."""
    begruendung = " ".join(str(begruendung or "").split())
    if len(begruendung) < 10:
        raise Grenzverletzung('Jede Justierung braucht das Feld "begruendung" – ein ganzer Satz, warum '
                             '(Feldname genau so: begruendung).')
    schluessel, alt, neu = pruefen(was, wert, nutzer=nutzer)
    if alt == neu:
        return f"{schluessel} steht schon auf {neu} – nichts geändert."
    if not speichern({schluessel: neu}):
        raise SpeicherFehler(f"Nicht gespeichert: {_speicher_grund()}. {schluessel} bleibt {alt}.")
    _merken(speicher, wer, schluessel, alt, neu, begruendung)
    _protokollieren(f"{schluessel}: {alt} → {neu} – {begruendung}", wer, stufe="aendert")
    _uebernehmen(motor)
    return f"Justiert: {schluessel} {alt} → {neu}. Begründung festgehalten."


# Ein/Aus-Schalter, die nur der Nutzer im Wache-Fenster umlegt – nie über wache_justieren.
SCHALTER = ("netz", "protokolle", "dl", "gefahrenrunde", "vollscan_plan", "ordnerwache", "kugel",
            "nachpruefen", "selbst_scannen", "agenten")


def schalter_setzen(was: str, an: bool, *, speicher=None, wer: str = "Nutzer") -> str:
    """Einen Schalter aus SCHALTER setzen, vermerken und protokollieren. Die laufende Wache übernimmt ihn beim
    nächsten Blick auf die Einstellungen (dienst._einstellungen_pruefen)."""
    if was not in SCHALTER:
        raise Grenzverletzung(f"Unbekannter Schalter: {was}")
    alt, neu = bool(einstellungen().get(was, STANDARD[was])), bool(an)
    if alt == neu:
        return f"{was} ist schon {'an' if neu else 'aus'}."
    if not speichern({was: neu}):
        raise SpeicherFehler(f"Nicht gespeichert: {_speicher_grund()}. {was} bleibt {'an' if alt else 'aus'}.")
    _merken(speicher, wer, was, alt, neu, "Schalter im Wache-Fenster")
    _protokollieren(f"{was}: {'an' if alt else 'aus'} → {'an' if neu else 'aus'} (Wache-Fenster)", wer, stufe="aendert")
    return f"{was} ist jetzt {'an' if neu else 'aus'}."


_RUECKGAENGIG = "Rückgängig ("


def letzte_rueckgaengig(speicher, motor=None, wer: str = "Nutzer") -> str:
    """Die jüngste noch nicht zurückgenommene Justierung zurücknehmen (alt wieder setzen).
    Rücknahmen stehen selbst in der Tabelle – sie heben je eine ältere Justierung auf (Stapel)."""
    offen_zurueck, j = 0, None
    for x in speicher.justierungen(200):
        if str(x.get("begruendung") or "").startswith(_RUECKGAENGIG):
            offen_zurueck += 1
        elif offen_zurueck:
            offen_zurueck -= 1
        else:
            j = x
            break
    if j is None:
        return "Keine Justierung vorhanden."
    import ast
    liste = j["was"] in ("stumme_regeln", "stumme_paare")
    try:
        # Gemerkt ist str(list): als Python-Literal lesen – Subjekte mit Apostroph stehen dort in "…".
        alt = ast.literal_eval(j["alt"]) if liste else \
            str(j["alt"]).strip().lower() in ("true", "1", "an") if j["was"] in SCHALTER else \
            (float(j["alt"]) if j["was"] == "schwelle" else
             int(j["alt"]) if j["was"] in ("cooldown", "pruefen_ab") else j["alt"])
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        alt = None if liste else j["alt"]
    if liste and not (isinstance(alt, list) and all(isinstance(x, str) for x in alt)):
        return f"Nicht zurückgenommen: der alte Wert von {j['was']} ist nicht lesbar. {j['was']} bleibt {j['neu']}."
    if not speichern({j["was"]: alt}):
        return f"Nicht zurückgenommen: {_speicher_grund()}. {j['was']} bleibt {j['neu']}."
    _merken(speicher, wer, j["was"], j["neu"], alt, f"{_RUECKGAENGIG}{j['wer']}: {j['begruendung'][:80]})")
    _protokollieren(f"Rückgängig: {j['was']} → {alt}", wer)
    _uebernehmen(motor)
    return f"Zurückgenommen: {j['was']} steht wieder auf {alt}."


def trigger_stufe(name: str) -> int:
    return {"mittel": 2, "hoch": 3, "kritisch": 4, "nie": 99}.get((name or "hoch").lower(), 3)
