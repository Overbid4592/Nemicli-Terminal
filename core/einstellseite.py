"""einstellseite.py – Einstellungsseite des Desktop-Fensters: wenige Schalter vorne, der Rest unter
„Für Profis“. Jede Wahl ist ein vorhandener Befehl (/voice knopf, /theme mint …); die Sitzung führt ihn
aus wie im Terminal. Ausgeführt wird nur, was die Seite gerade selbst anbietet.
"""
from __future__ import annotations

import config

EINFACH, PROFI = "einfach", "profi"


def _schalter(schluessel: str, vorgabe: bool) -> str:
    return "an" if bool(config.load().get(schluessel, vorgabe)) else "aus"


def _stimme() -> str:
    import stimme
    return stimme.modus()


def _reflektieren() -> str:
    import lernschleife
    return "auto an" if lernschleife.an() else "auto aus"


def _skills() -> str:
    import skills
    return "selbst an" if skills.selbst() else "selbst aus"


def _helfer() -> str:
    import subagents
    return subagents.stufe()


def _fremdseiten() -> str:
    import webfetch
    return f"fremdseiten {webfetch.fremdseiten_modus()}"


def _rechtsklick() -> str:
    import kontextmenue
    st = kontextmenue.status()
    return "an" if st.get("bildschirm") and st.get("bild") else "aus"


def _tempo() -> str:
    wert = str(config.load().get("terminal_fps") or "")
    return "tempo " + (wert if wert in ("30", "60") else "30")


AN_AUS = (("an", "An"), ("aus", "Aus"))

# /schriftgröße je Rolle (ui/design.py): Wert „<rolle> <px>“
_SCHRIFT_ROLLEN = (("oberflaeche", "ganze Oberfläche"), ("ki", "Antworten der KI"), ("du", "deine Nachrichten"),
                   ("terminal", "Terminal-Fenster"))
_GROESSEN = (12, 13, 14, 15, 16, 18, 20, 22, 24, 28)


def _chatgpt() -> bool:
    import chatgpt_login
    return chatgpt_login.nutzbar()


def _px_von(rolle: str) -> int:
    import design
    return design.px("fenster" if rolle == "oberflaeche" else rolle)


def _kugel_auto() -> str:
    from wache import lebendig
    stand = lebendig.auto_stand()
    return "auto an" if stand is True else "auto aus" if stand is False else ""

# (Bereich, Befehl, Titel, Erklärung, feste Optionen oder None = aus dem Befehls-Menü, aktiver Wert, nur diese Werte)
EINTRAEGE: list[tuple] = [
    (EINFACH, "/voice", "🔊 Stimme", "Wann die Persönlichkeit vorliest.",
     (("an", "Jede Antwort"), ("knopf", "Nur auf Anfrage"), ("aus", "Aus")), _stimme, None),
    (EINFACH, "/modus", "🧭 Arbeitsweise", "Was die KI ohne Rückfrage tun darf.", None, None,
     ("chat", "lesen", "normal", "auto", "autoan")),
    (EINFACH, "/modus", "🟦 Coding: Freigabe", "Im Coding-Projekt durcharbeiten oder fragen (Shift+Tab im Coding).",
     (("coding frei", "Frei durcharbeiten"), ("coding vorsicht", "Vorsicht")),
     lambda: "coding " + ("vorsicht" if str(config.load().get("coding_freigabe") or "") == "vorsicht" else "frei"),
     None),
    (EINFACH, "/modus", "🎨 Bilder: Freigabe", "Ob die Persönlichkeit ohne Rückfrage malen darf.",
     (("bild frei", "Ohne Rückfrage"), ("bild fragen", "Vor jedem Bild fragen")),
     lambda: "bild " + ("fragen" if str(config.load().get("bild_freigabe") or "") == "fragen" else "frei"), None),
    (EINFACH, "/denken", "🧭 Nachdenken", "Ob die Persönlichkeit vor dem Antworten nachdenkt.", None, None,
     ("auto", "an", "aus")),
    (EINFACH, "/staerke", "🧠 Denkstufe", "Wie gründlich das Modell nachdenkt.", None, None, None),
    (EINFACH, "/theme", "🎨 Farben im Terminal", "Farbschema des Terminals.", None, None, None),
    *[(EINFACH, "/schriftgröße", f"🔠 Schrift: {_titel}", f"Schriftgröße für: {_titel}.",
       tuple((f"{_rolle} {_px}", f"{_px} px") for _px in _GROESSEN), (lambda r=_rolle: f"{r} {_px_von(r)}"), None)
      for _rolle, _titel in _SCHRIFT_ROLLEN],
    (EINFACH, "/startart", "🚀 Start", "Ob NemiCLI im Terminal oder gleich im Desktop-Fenster startet.",
     (("terminal", "Im Terminal"), ("fenster", "Im Desktop-Fenster")),
     lambda: str(config.load().get("startart", "terminal")), None),
    (EINFACH, "/terminal", "✨ Terminal: Leuchten", "Sanftes Leuchten im Hintergrund des Terminal-Fensters.",
     (("leuchten an", "An"), ("leuchten aus", "Aus")),
     lambda: "leuchten " + _schalter("terminal_leuchten", True), None),
    (EINFACH, "/terminal", "🪟 Terminal: KI neben dem Chat", "Der Reiter „KI“ steht rechts neben dem Chat.",
     (("geteilt an", "An"), ("geteilt aus", "Aus")),
     lambda: "geteilt " + _schalter("terminal_geteilt", False), None),
    (PROFI, "/terminal", "🌊 Terminal: weiches Rollen", "Weiches Rollen und gleitender Cursor.",
     (("weich an", "An"), ("weich aus", "Aus")), lambda: "weich " + _schalter("terminal_weich", True), None),
    (EINFACH, "/terminal", "☄ Terminal: Leuchtschweif", "Ein kurzes Leuchten in der Farbe des Themes folgt dem Cursor.",
     (("schweif an", "An"), ("schweif aus", "Aus")), lambda: "schweif " + _schalter("terminal_schweif", True), None),
    (PROFI, "/terminal", "🎞 Terminal: Bildrate", "Bilder je Sekunde der Oberfläche – ab dem nächsten Start.",
     (("tempo 30", "30 (sparsam)"), ("tempo 60", "60 (flüssig)")), _tempo, None),
    (PROFI, "/terminal", "🎨 Terminal: Farben", "Farben des Terminal-Fensters – ab dem nächsten Start.",
     (("thema auto", "Wie /theme"), ("thema breeze", "Breeze"), ("thema mint", "Mint")),
     lambda: "thema " + str(config.load().get("terminal_thema") or "auto").lower(), None),
    (EINFACH, "/kompass", "🧭 Kompass bei /", "Beim Tippen von / ein Fenster mit allen Befehlen neben dem Terminal.",
     AN_AUS, lambda: _schalter("kompass", False), None),
    (EINFACH, "/emoji", "😊 Emojis", "Wie viele Emojis die Persönlichkeit nimmt.", None, None,
     ("low", "middle", "strong", "frei")),
    (PROFI, "/kontext", "📏 Kontext (lokales Modell)", "Wie viel vom Gespräch das Modell im Blick hat.",
     None, None, None),
    (PROFI, "/embeddings", "🧩 Gedächtnis-Modell", "Modell für die Suche im Gedächtnis.", None, None, None),
    (PROFI, "/reflektieren", "🪞 Selbst reflektieren", "Nach Korrekturen, Fehlern und größeren Aufgaben lernen.",
     (("auto an", "An"), ("auto aus", "Aus")), _reflektieren, None),
    (PROFI, "/skills", "🧩 Skills selbst anlegen", "Neue Skills ohne Rückfrage anlegen und ändern.",
     (("selbst an", "An"), ("selbst aus", "Aus")), _skills, None),
    (PROFI, "/uebung", "🎓 Übungsmodus", "Nach längerer Ruhe eine Übung vorbereiten.",
     AN_AUS, lambda: _schalter("uebung", True), None),
    (PROFI, "/subagenten", "🤝 Helfer", "Ob die KI Helfer losschicken darf.",
     (("an", "Mit Rückfrage"), ("auto", "Nach Bedarf"), ("off", "Aus")), _helfer, None),
    (PROFI, "/web", "🌐 Seiten außerhalb der Allowlist", "Fremde Seiten über Ollama lesen.",
     (("fremdseiten frei", "Frei"), ("fremdseiten fragen", "Nachfragen"), ("fremdseiten aus", "Aus")),
     _fremdseiten, None),
    (EINFACH, "/kugel", "✨ Kugel: AUTO", "Freier Moment, Begrüßen, Leben, Musik und Zuschauen auf einmal.",
     (("auto an", "An"), ("auto aus", "Aus")), lambda: _kugel_auto(), None),
    (EINFACH, "/kugel", "📌 Kugel: immer vorne", "Über allen Fenstern bleiben.",
     (("vorne an", "An"), ("vorne aus", "Aus")), lambda: "vorne " + _schalter("kugel_vorne", True), None),
    (PROFI, "/kugel", "🌈 Kugel: freier Moment", "Ab und zu selbst etwas sagen oder malen.",
     (("impuls an", "An"), ("impuls aus", "Aus")), lambda: "impuls " + _schalter("kugel_impuls", False), None),
    (PROFI, "/kugel", "👋 Kugel: Begrüßen", "Nach längerer Pause begrüßen.",
     (("ankommen an", "An"), ("ankommen aus", "Aus")), lambda: "ankommen " + _schalter("kugel_ankommen", True),
     None),
    (PROFI, "/kugel", "🐾 Kugel: Desktop-Leben", "Schlafen, gähnen, herumgehen.",
     (("leben an", "An"), ("leben aus", "Aus")), lambda: "leben " + _schalter("kugel_leben", True), None),
    (PROFI, "/kugel", "🎵 Kugel: Musik spüren", "Auf Musik reagieren.",
     (("musik an", "An"), ("musik aus", "Aus")), lambda: "musik " + _schalter("kugel_musik", True), None),
    (PROFI, "/kugel", "🎮 Kugel: beim Spielen zuschauen", "Ab und zu aufs Spiel schauen und etwas dazu sagen.",
     (("zuschauen an", "An"), ("zuschauen aus", "Aus")), lambda: "zuschauen " + _schalter("kugel_zuschauen", False),
     None),
    (PROFI, "/model", "🔐 ChatGPT-Konto", "Mit deinem ChatGPT-Plan (Plus/Pro) antworten – An öffnet die Anmeldung "
     "im Browser, Aus löscht den Zugang.", (("chatgpt anmelden", "An"), ("chatgpt abmelden", "Aus")),
     lambda: "chatgpt anmelden" if _chatgpt() else "chatgpt abmelden", None),
    (PROFI, "/kontextmenue", "🖱 Rechtsklick-Menü", "NemiCLI im Rechtsklick-Menü von Windows.",
     AN_AUS, _rechtsklick, None),
    (PROFI, "/debug", "🐞 Debugbericht", "Bericht, in den die Cloud-KI hineinsehen kann.", None, None,
     ("an", "aus")),
    (PROFI, "/debug", "⚙ Motor-Log", "Jeder Prompt des lokalen Motors (groß, privat).", None, None,
     ("motor an", "motor aus")),
]

# Bereiche der Einstellungsseite in /gui: (id, Titel, Symbol aus Ikon.qml, Satz, Befehle oder Controllcenter-Seiten)
GRUPPEN: tuple[tuple, ...] = (
    ("ki", "Persönlichkeit", "brain", "Wie die KI arbeitet, nachdenkt und spricht.",
     ("/voice", "/modus", "/denken", "/staerke", "/emoji", "/reflektieren", "/skills", "/uebung", "/subagenten")),
    ("aussehen", "Aussehen", "palette", "Farben, Schrift und wie NemiCLI startet.",
     ("/theme", "/schriftgröße", "/startart")),
    ("terminal", "Terminal", "keyboard", "Das Terminal-Fenster und der Befehls-Kompass.", ("/terminal", "/kompass")),
    ("kugel", "Kugel", "spark", "Was die Kugel auf dem Desktop von selbst tut.", ("/kugel",)),
    ("modell", "Modell & Gedächtnis", "database", "Kontext, Gedächtnis-Modell und Konten.",
     ("/kontext", "/embeddings", "/model")),
    ("wissen", "Wissenskarten", "database", "Kurze Karten, die der KI beim passenden Werkzeug helfen.", ("wissen",)),
    ("system", "Netz & System", "plug", "Fremde Seiten, Windows und Berichte.", ("/web", "/kontextmenue", "/debug")),
    ("bilder", "Bilder", "image", "Gilt ab dem nächsten Bild.", ("bild", "kennzeichnung", "nachbearbeitung", "krea_raw", "motoren")),
    ("freigaben", "Freigaben", "check", "Was die KI allein darf und wo sie dich fragt.", ("freigaben",)),
    ("privatschutz", "Privatschutz", "lock", "Was Cloud-Sprachmodelle von deinem Rechner nicht zu sehen bekommen.",
     ("privatschutz",)),
    ("ressourcen", "Speicher & Ressourcen", "gauge", "Was geladen ist, wer wie viel Speicher belegt – und Freigeben.",
     ("ressourcen",)),
    ("office", "Nemi Office", "file", "Schreiben, Tabelle, Malen, Datenbank, Planer und Assistenz.", ("office",)),
    ("guthaben", "Guthaben", "spark", "Wie viele Bilder die Persönlichkeit dir von sich aus malen darf.",
     ("guthaben",)),
)
_GRUPPE_VON = {befehl: g[0] for g in GRUPPEN for befehl in g[4] if befehl.startswith("/")}


def gruppen() -> list[dict]:
    """Bereiche für die Seitennavigation; „seiten“ = Controllcenter-Seiten (kontrollzentrum.einstell_daten)."""
    return [{"id": i, "titel": t, "ikon": k, "satz": s, "seiten": [x for x in w if not x.startswith("/")]}
            for i, t, k, s, w in GRUPPEN]


_UEBERSPRINGEN = {"", "anzeigen", "huggingface", "jetzt", "text"}


def _aus_menue(befehl: str, nur) -> list[dict]:
    """Optionen aus dem Auswahlmenü des Befehls (Haken ✓ = aktiv); Einträge mit Eingabe fallen weg."""
    import commands
    optionen = []
    for wert, text, frage in commands.auswahl(befehl):
        if frage or "{}" in wert or wert in _UEBERSPRINGEN or (nur and wert not in nur):
            continue
        roh = text.strip()
        aktiv = roh.startswith("✓")
        optionen.append({"wert": wert, "text": roh.removeprefix("✓").strip(), "aktiv": aktiv})
    return optionen


def seite() -> list[dict]:
    """Einträge der Seite: bereich, befehl, titel, erklaerung, optionen [{wert, text, aktiv}].
    Befehle ohne Optionen (z. B. Denkstufe bei Modellen ohne Stufen) fehlen."""
    aus = []
    for bereich, befehl, titel, erklaerung, feste, aktiv_fn, nur in EINTRAEGE:
        try:
            if feste is None:
                optionen = _aus_menue(befehl, nur)
            else:
                aktiv = aktiv_fn() if aktiv_fn else None
                optionen = [{"wert": w, "text": t, "aktiv": w == aktiv} for w, t in feste]
        except Exception:
            continue
        if optionen:
            aus.append({"bereich": bereich, "befehl": befehl, "titel": titel, "erklaerung": erklaerung,
                        "optionen": optionen, "gruppe": _GRUPPE_VON.get(befehl, "system")})
    return aus


def befehl_fuer(befehl: str, wert: str) -> str | None:
    """Der auszuführende Befehl – nur, wenn die Seite genau diese Wahl gerade anbietet."""
    for e in seite():
        if e["befehl"] == befehl and any(o["wert"] == wert for o in e["optionen"]):
            return f"{befehl} {wert}"
    return None
