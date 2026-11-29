"""figur.py – die Figur der aktiven Persönlichkeit im eigenen Terminal-Fenster.

Sie sitzt rechts auf der Kopfzeile der Eingabe und zeigt, was gerade passiert: ruhig sitzen, nachdenken,
prüfen, arbeiten, sich freuen, winken. Das Fenster malt sie (ui/terminal_fenster.py); von hier kommen nur
Steuerbefehle über denselben Weg wie Puls und Bilder:

  posen=<base64 JSON>   {"art": "figur"|"buste", "bilder": {pose: Pfad}} – leer: keine Figur
  pose=<name>           aktuelle Pose (kurze Posen wie „freude“ gehen im Fenster von selbst zurück)
  sitz=<n>              Zeilen vom unteren Rand bis zur Kopfzeile der Eingabe, auf der sie sitzt

Bilder: „figur“ = ganze sitzende Figur je Pose (Persoenlichkeiten/<Name>/Figur/<pose>.png, malt
/kugel malen figur). Fehlen sie, „buste“: passende Kugel-Motive oder Stimmungsbilder, die es schon gibt.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

# Pose: (Wort, Satz für das Bildmodell, kurz?, passende Kugel-Motive, Kugel-Stimmung als Ersatz)
POSEN: dict[str, tuple[str, str, bool, tuple[str, ...], str]] = {
    "sitzen": ("sitzt und lächelt", "sitting relaxed with a soft, warm smile, hands resting in the lap",
               False, ("laecheltsanft", "bereit", "zufrieden"), ""),
    "winken": ("winkt", "waving hello with one hand raised, smiling brightly",
               True, ("winkt", "begruesstmorgens"), "froh"),
    "nachdenken": ("denkt nach", "thinking, one hand on the chin, looking slightly upward",
                   False, ("denktuebercodenach", "gluehbirneueberkopf", "vertraeumt"), "denkt"),
    "pruefen": ("prüft", "concentrating, looking closely at a small glowing tablet held in both hands",
                False, ("schautlupe", "analysiert", "recherchiert", "konzentrierterblick"), "ernst"),
    "arbeiten": ("arbeitet", "typing on a small laptop resting on the knees, focused",
                 False, ("tipptamlaptop", "programmiert", "sitztampc"), "ernst"),
    "freude": ("freut sich", "cheering with both arms raised, laughing happily",
               True, ("jubelt", "aufgabeerledigt", "victorypose", "daumenhoch"), "froh"),
    "herz": ("Herz-Moment", "forming a heart shape with both hands, smiling lovingly",
             True, ("herzmithaenden", "verliebt", "luftkuss"), "froh"),
    "grinsen": ("grinst frech", "grinning cheekily with a playful wink",
                True, ("grinst", "frech", "schelmischesgrinsen", "zwinkert"), "froh"),
    "neugierig": ("legt den Kopf schief", "tilting the head to one side, curious and attentive",
                  True, ("neugierig", "stelltfrage", "fragezeichen"), "denkt"),
    "schlafen": ("döst", "dozing peacefully with closed eyes, head slightly lowered",
                 False, ("schlaeft", "sitztverschlafen", "gaehnt"), ""),
}
KURZ = frozenset(k for k, v in POSEN.items() if v[2])
# Status der Startseite (startseite.taetig) -> Pose
STATUS_POSE = {"denkt": "nachdenken", "prueft": "pruefen", "arbeitet": "arbeiten"}
HERZ = ("❤", "♥", "💜", "💖", "💕", "😍", "🥰", "<3")
FRECH = ("😏", "😜", "😝", "😉", "😈", "🤭")

_STAND = {"pose": None, "posen": None, "herz": False, "antwort": "", "art": ""}


def ordner(name: str) -> Path:
    import kugelbilder as KB
    return KB.motiv_ordner(name) / "Figur"


def bilder(name: str) -> tuple[str, dict[str, Path]]:
    """("figur", {pose: Bild}) mit gemalten Ganzkörper-Posen, sonst ("buste", …) aus Kugel-Motiven und
    Stimmungsbildern, sonst ("", {})."""
    fig = ordner(name)
    ganz = {k: fig / f"{k}.png" for k in POSEN if (fig / f"{k}.png").is_file()}
    if "sitzen" in ganz:
        return "figur", {k: ganz.get(k, ganz["sitzen"]) for k in POSEN}
    try:
        import kugelbilder as KB
        motive = KB.motiv_ordner(name)
        stimmungen = KB.vorhandene(name)
    except Exception:
        return "", {}
    raus = {}
    for k, (_w, _s, _kurz, kandidaten, stimmung) in POSEN.items():
        treffer = next((motive / f"{m}.png" for m in kandidaten if (motive / f"{m}.png").is_file()), None)
        treffer = treffer or stimmungen.get(stimmung) or stimmungen.get("")
        if treffer is not None:
            raus[k] = Path(treffer)
    return ("buste", raus) if "sitzen" in raus else ("", {})


def _senden(befehl: str) -> None:
    try:
        import startseite
        if startseite.echtes_fenster():
            startseite.STEUERN(befehl)
    except Exception:
        pass


def _kodiert(daten: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(daten, ensure_ascii=False).encode("utf-8")).decode("ascii")


def melden(name: str | None = None) -> None:
    """Bilder der aktiven Persönlichkeit ans Fenster; neue Persönlichkeit (oder Start): sie winkt."""
    if name is None:
        try:
            import persoenlichkeiten as PS
            name = PS.active().name
        except Exception:
            return
    art, liste = bilder(name)
    daten = {"art": art, "bilder": {k: str(v) for k, v in liste.items()}} if art else {}
    if daten == _STAND["posen"]:
        return
    _STAND["posen"], _STAND["art"] = daten, art
    _senden("posen=" + (_kodiert(daten) if daten else ""))
    _STAND["pose"] = None
    pose("winken" if daten else "sitzen")


def pose(name: str) -> None:
    if name in POSEN and name != _STAND["pose"]:
        _STAND["pose"] = name
        _senden(f"pose={name}")


def status(art: str | None) -> None:
    """Status der Startseite (denkt/prueft/arbeitet, sonst Ruhe)."""
    pose(STATUS_POSE.get(art or "", "sitzen"))


def nutzer(text: str) -> None:
    """Die Nachricht des Nutzers: Herz darin? Dann gibt es am Ende des Zugs einen Herz-Moment."""
    _STAND["herz"] = any(z in (text or "") for z in HERZ)
    _STAND["antwort"] = ""


def antwort(text: str) -> None:
    _STAND["antwort"] = text or ""


def pose_nach_zug(herz: bool, text: str) -> str:
    """Kurze Pose am Ende eines Zugs: Herz zurück, Rückfrage, freches Zeichen – sonst Freude."""
    rest = (text or "").rstrip()
    if herz:
        return "herz"
    if rest.endswith("?"):
        return "neugierig"
    if any(z in rest[-40:] for z in FRECH):
        return "grinsen"
    return "freude"


def fertig() -> None:
    """Der Zug ist zu Ende: eine kurze Pose; das Fenster kehrt danach von selbst zum Sitzen zurück."""
    _STAND["pose"] = None                     # danach gilt wieder „sitzen“, auch wenn es vorher schon saß
    pose(pose_nach_zug(_STAND["herz"], _STAND["antwort"]))
    _STAND["pose"] = "sitzen"
    _STAND["herz"] = False


def sitz(zeilen: int) -> None:
    _senden(f"sitz={max(1, min(99, int(zeilen)))}")
