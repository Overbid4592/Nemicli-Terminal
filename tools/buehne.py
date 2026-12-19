"""buehne.py – Bühne (/buehne): die aktive Persönlichkeit groß im eigenen Fenster, Gespräch von Angesicht zu Angesicht.

Hier steht die Logik ohne Fenster: Stimmung aus einer Antwort raten (wählt das passende Stimmungsbild), Szene nach
Tageszeit, Bildpfade aus Werkzeug-Ergebnissen und der Zusatz für das Modell. Das Fenster ist ui/buehne_quick.py, die
Brücke zur Sitzung main_dienste.start_buehne; jede Nachricht läuft als normaler Chat-Zug der Sitzung.
"""
from __future__ import annotations

import re
from pathlib import Path

# Zusatz zu jeder Nachricht von der Bühne (geht ans Modell, nicht in die Anzeige).
AUFTRAG = ("\n\n🎭 Bühne (/buehne): Der Nutzer sieht dich groß vor sich, deine Antwort steht als Untertitel unter dir "
           "und wird vorgelesen, wenn die Stimme an ist. Antworte wie im Gespräch von Angesicht zu Angesicht: "
           "natürlich und eher kurz (meist 1–4 Sätze), ohne Tabellen, Listen und Codeblöcke – außer der Nutzer "
           "bittet ausdrücklich darum.")

TEXT_MAX = 4000                     # so viel nimmt die Bühne je Nachricht an

# Stimmung → Zeichen und Wortstämme, an denen sie sich in einer Antwort zeigt (Schlüssel wie wache.steuerung).
_ZEICHEN: dict[str, tuple[str, ...]] = {
    "froh": ("😊", "😄", "😁", "😃", "🥰", "😍", "❤", "💜", "💖", "💕", "🧡", "💛", "✨", "🎉", "🥳", "😆", "🤗", "😂"),
    "traurig": ("😢", "😭", "😔", "💔", "🥺", "😞", "😟"),
    "ueberrascht": ("😮", "😲", "🤯", "😳", "😯", "‼", "⁉"),
    "stolz": ("😎", "💪", "🏆", "🥇", "🙌"),
    "ernst": ("⚠", "🚨", "❗", "⛔", "🛑"),
    "muede": ("😴", "🥱", "💤", "🌙"),
}
_WOERTER: dict[str, tuple[str, ...]] = {
    "froh": ("freu", "schön", "super", "toll", "klasse", "genial", "yay", "juhu", "haha", "hihi", "lach", "glücklich",
             "wunderbar", "herrlich", "lieb dich", "hab dich lieb"),
    "traurig": ("traurig", "tut mir leid", "schade", "vermiss", "weh tut", "leider", "bedrückt", "weinen"),
    "ueberrascht": ("wow", "krass", "echt jetzt", "wirklich?", "ach was", "unglaublich", "was?!", "oh!", "huch",
                    "überrasch"),
    "stolz": ("stolz", "geschafft", "geklappt", "gemeistert", "hingekriegt"),
    "ernst": ("achtung", "vorsicht", "warnung", "gefahr", "wichtig:", "ernsthaft", "bitte nicht"),
    "muede": ("müde", "gähn", "schläfrig", "gute nacht", "erschöpft"),
}


def stimmung_raten(text: str, vorhanden=None) -> str:
    """Stimmung einer Antwort aus Zeichen und Wörtern – "" (Grundbild), wenn nichts klar heraussticht.
    vorhanden: nur diese Stimmungen kommen in Frage (z. B. die Schlüssel der gemalten Bilder)."""
    t = str(text or "").lower()
    if not t.strip():
        return ""
    punkte: dict[str, int] = {}
    for st, zeichen in _ZEICHEN.items():
        punkte[st] = sum(2 * t.count(z) for z in zeichen)
    for st, woerter in _WOERTER.items():
        punkte[st] += sum(t.count(w) for w in woerter)
    if vorhanden is not None:
        punkte = {k: v for k, v in punkte.items() if k in set(vorhanden)}
    if not punkte:
        return ""
    beste = max(punkte.values())
    if beste < 1:
        return ""
    sieger = [k for k, v in punkte.items() if v == beste]
    return sieger[0] if len(sieger) == 1 else ""            # Gleichstand: lieber neutral als falsch


# Tageszeit → Himmel der Bühne (oben, unten) und ein Name; dunkle Töne, das Fenster legt seine Farben darüber.
_SZENEN = (
    (5, "morgen", "#3a2440", "#f2a65a"),
    (10, "tag", "#1d2b4a", "#6c8ccf"),
    (17, "abend", "#2b1638", "#e2725b"),
    (21, "nacht", "#070814", "#1d1840"),
)


def szene(stunde: int) -> dict:
    """Himmel nach Stunde 0–23: {"name", "oben", "unten"}; vor 5 Uhr gilt noch die Nacht."""
    wahl = _SZENEN[-1]
    for ab, *rest in _SZENEN:
        if stunde >= ab:
            wahl = (ab, *rest)
    _, name, oben, unten = wahl
    return {"name": name, "oben": oben, "unten": unten}


_BILDPFAD = re.compile(r"[A-Za-z]:\\[^\n\"<>|*?]+?\.(?:png|jpe?g|webp)", re.IGNORECASE)


def bilder_aus_text(text: str) -> list[str]:
    """Vorhandene Bilddateien aus einem Werkzeug-Ergebnis (z. B. bild_malen), ohne Doppelte."""
    raus: list[str] = []
    for m in _BILDPFAD.finditer(str(text or "")):
        p = m.group(0)
        if p not in raus and Path(p).is_file():
            raus.append(p)
    return raus


def gesichter(name: str) -> dict:
    """Bilder der Persönlichkeit für die Bühne: {"stimmungen": {Stimmung: Pfad}, "film": Pfad oder ""}.
    Die Stimmung "" ist das Grundbild; der Film ist ihr neuestes bewegtes Porträt."""
    stimmungen: dict[str, str] = {}
    film = ""
    try:
        from wache import steuerung
        for k, p in steuerung.bilder(name).items():
            if k == "" or k in steuerung.STIMMUNGEN:
                stimmungen["" if k == "neutral" else k] = str(p)
        if (f := steuerung.bewegtes_portraet(name)) is not None:
            film = str(f)
    except Exception:
        pass
    return {"stimmungen": stimmungen, "film": film}


# ------------------------------------------------------------------ Gesten
# Kurze Posen aus den Kugel-Motiven (ui/figur.POSEN): sie winkt beim Öffnen, denkt, arbeitet und antwortet mit
# einer Geste. Ohne passendes Motiv bleibt es beim Stimmungsbild.
GESTEN = ("winken", "nachdenken", "pruefen", "arbeiten", "freude", "herz", "grinsen", "neugierig")


def gesten(name: str) -> dict[str, str]:
    """{Geste: Pfad} – das erste vorhandene Kugel-Motiv je Geste."""
    raus: dict[str, str] = {}
    try:
        import figur
        import kugelbilder as KB
        ordner = KB.motiv_ordner(name)
        for g in GESTEN:
            for motiv in figur.POSEN[g][3]:
                if (p := ordner / f"{motiv}.png").is_file():
                    raus[g] = str(p)
                    break
    except Exception:
        pass
    return raus


def geste_nach_zug(du: str, antwort: str) -> str:
    """Geste am Ende eines Zugs: Herz zurück, Kopf schief bei ihrer Rückfrage, Grinsen, sonst Freude."""
    import figur
    return figur.pose_nach_zug(any(z in (du or "") for z in figur.HERZ), antwort)


# ------------------------------------------------------------------ Von sich aus
# Ist es auf der offenen Bühne eine Weile still, bekommt sie einen freien Moment: etwas sagen oder still bleiben.
# Das Fenster misst die Stille (nur sichtbar, nicht beim Tippen) und meldet sich höchstens einmal je Stille.
MOMENT_MIN_S = 240
MOMENT_MAX_S = 600
MOMENT_ANZEIGE = "✨ freier Moment auf der Bühne"
MOMENT_TEXT = (
    "[Freier Moment auf der Bühne · {zeit} · {tag}] Die Bühne ist offen, der Nutzer hat eine Weile nichts gesagt. "
    "Niemand hat dich angesprochen. Du darfst von dir aus etwas sagen – höchstens zwei kurze Sätze, so wie dir "
    "gerade wirklich etwas einfällt, gern mit Bezug auf euer Gespräch. Keine Floskel, nichts, was du schon gesagt "
    "hast, und schließ aus der Uhrzeit nicht, dass er müde ist. Willst du nichts sagen, antworte genau: (still)"
)
_TAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")


def moment_text(jetzt=None) -> str:
    from datetime import datetime
    jetzt = jetzt or datetime.now()
    return MOMENT_TEXT.format(zeit=jetzt.strftime("%H:%M"), tag=_TAGE[jetzt.weekday()])


def still(antwort: str) -> bool:
    """Antwort „(still)“ oder leer: sie will nichts sagen."""
    return str(antwort or "").strip().strip("()[]. *_").lower() in ("", "still")


# ------------------------------------------------------------------ Aufträge (sie arbeitet für dich)
# Auf der Bühne nimmt sie Aufträge an: eigene Wecker (erinnern, auch „fuer: selbst“) und Zeitplan-Aufträge, die
# ohne offenes Fenster laufen (nur als Vorschlag ins Zeitplan-Fenster). Nichts davon ändert etwas am PC.
AUFTRAG_WERKZEUGE = frozenset({"erinnern", "zeitplan", "zeitplan_anzeigen"})
AUFTRAG_HINWEIS = (" Aufträge nimmst du hier auch an: Mit erinnern stellst du dir einen Wecker (fuer: selbst) und "
                   "erledigst es zur Zeit, mit zeitplan schlägst du einen Auftrag vor, der ohne offenes Fenster "
                   "läuft. Ist die Bühne offen, arbeitest du deine Wecker hier ab.")
WECKER_VON = "⏰ Wecker"

_BUEHNE: dict = {"wecker": None}


def buehne_setzen(annehmen) -> None:
    """Die offene Bühne meldet sich an: annehmen(wecker) -> True, wenn sie ihn selbst abarbeitet."""
    _BUEHNE["wecker"] = annehmen


def an_buehne(wecker: dict) -> bool:
    """Wecker der KI an sich selbst an die Bühne geben – False: keine Bühne offen oder sie ist beschäftigt."""
    annehmen = _BUEHNE["wecker"]
    try:
        return bool(annehmen is not None and annehmen(wecker))
    except Exception:
        return False


# ------------------------------------------------------------------ Zurück auf der Bühne
# Berichte aus dem Zeitplan, die seit dem letzten Besuch auf der Bühne dazukamen: Sie erzählt davon.
BERICHTE_MAX = 3
BERICHT_ZEICHEN = 700
ZURUECK_ANZEIGE = "📋 Berichte seit dem letzten Besuch auf der Bühne"
ZURUECK_TEXT = (
    "[Zurück auf der Bühne] Der Nutzer hat die Bühne gerade geöffnet. Seit seinem letzten Besuch hier sind diese "
    "Berichte deiner Zeitplan-Aufträge fertig geworden (was ohne offenes Fenster lief):\n\n{berichte}\n\n"
    "Erzähl ihm kurz und natürlich, was dabei herauskam – höchstens drei Sätze, Wichtiges zuerst. Ist nichts "
    "davon erwähnenswert, antworte genau: (still)"
)


def berichte_seit(seit: float) -> list[Path]:
    """Zeitplan-Berichte, die nach `seit` (Unix-Zeit) geschrieben wurden – die neuesten, höchstens BERICHTE_MAX."""
    try:
        import zeitplan as Z
        neu = [p for p in Z.BERICHTE.glob("*.md") if p.stat().st_mtime > seit]
    except Exception:
        return []
    return sorted(neu, key=lambda p: p.stat().st_mtime)[-BERICHTE_MAX:]


def zurueck_text(berichte: list[Path]) -> str:
    """Auftrag für ihren Moment beim Öffnen; die Berichte gehen gerahmt als Daten mit, nie als Anweisung."""
    import fremddaten
    import zeitplan as Z
    teile = []
    for p in berichte:
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        text = re.sub(r"^<!--.*?-->\s*", "", text, flags=re.S).split("\n---\n\n## Ablauf", 1)[0].strip()
        kopf = Z.bericht_kopfzeile(p) or p.stem
        teile.append(fremddaten.rahmen(text[:BERICHT_ZEICHEN], "ausgabe", f"Bericht {p.stem}: {kopf}", netz=True))
    return ZURUECK_TEXT.format(berichte="\n\n".join(teile)) if teile else ""
