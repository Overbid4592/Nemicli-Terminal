"""
versionsbericht.py - Was NemiCLI in den letzten Versionen dazugelernt hat – für die KI selbst.

Je Paket ein Eintrag: Version, Titel und was die KI jetzt kann, mit dem Weg dahin (Werkzeug, Befehl,
Feld). Abrufbar jederzeit mit anleitung_lesen thema "neu"; fragt der Nutzer, was neu ist, kommt der
Bericht von selbst mit. Die Projektgeschichte steht kurz in CHANGELOG.md.

Mit jedem Paket wird hier ein Eintrag ergänzt (neueste zuerst).
"""
from __future__ import annotations

ANZAHL = 6                       # so viele Versionen zeigt der Bericht

# (Version, Titel, Text) – neueste zuerst
EINTRAEGE: list[tuple[str, str, str]] = [
    ("11.99", "🛡 Erster Vollscan, Anbieter-Liste vollständig",
     "Unter /model → „Cloud-Anbieter hinzufügen“ stehen jetzt alle Anbieter, auch die mit vorhandenem Schlüssel (z. B. "
     "Ollama Cloud, oben mit ✅). Dort wählt der Nutzer ein Modell oder trägt einen anderen API-Key ein. Nach einer Neuinstallation macht die Wache "
     "einmalig einen Vollscan, sobald Einrichten fertig ist; Schnellscans kommen danach. Entsteht ein Bild, pausiert der Scan."),
    ("11.98", "🧹 Deinstallieren, Apps und PATH",
     "NemiCLI steht in den Windows-Einstellungen unter Apps und lässt sich dort deinstallieren; der Nutzer wählt, ob private "
     "Daten und KI-Modelle bleiben. In einem neuen Terminal startet „nemicli“ das Programm, wenn er den Haken im Setup "
     "gelassen hat. Du deinstallierst nie selbst, das macht nur er."),
    ("11.97", "🩺 Nemi-Doktor",
     "Zwei kleine lernende Modelle merken, wenn Speicher, Tempo oder Abläufe von NemiCLI anders sind als sonst. Der Stand "
     "steht im Controllcenter unter Gesundheit und im Werkzeug selbstdiagnose. „Lernt noch“ heißt: noch kein Urteil. "
     "„Anders als sonst“ ist ein Hinweis, kein Beweis."),
    ("11.96", "🕵️ 21 Agent-Wächter",
     "In der Wache stimmen 21 kleine lernende Modelle ab, je drei in sieben Bereichen. Am Alarm steht dann zum Beispiel "
     "„Programme 2 von 3“: ein Hinweis, kein Beweis. Nach dem Update lernen sie erst. Das Wache-Fenster öffnet ohne "
     "Riesenbalken."),
    ("11.95", "🛡 Die Wache scannt von selbst",
     "Die Wache startet Schnellscan (alle 6 Stunden) und Vollscan (alle 7 Tage) selbst, nie während eines Spiels. Am Schild "
     "neben der Uhr kann der Nutzer per Rechtsklick Scans starten und anhalten oder „Jetzt überprüfen“ wählen. Das "
     "Ergebnis der Überprüfung bekommst du als Nachricht und erzählst es ihm kurz."),
    ("11.94", "🛡 Der Wächter arbeitet selbstständiger",
     "Die Wache sammelt Belege zu jedem Alarm selbst und legt unklare Alarme der KI noch einmal vor, sobald ein neuer "
     "Beleg auftaucht. Testkopien von NemiCLI lassen sich über einen signierten Nachweis als echt erkennen."),
    ("11.93", "🧭 Einrichten mit einem Klick",
     "Im Controllcenter gibt es die Seite Einrichten: sechs Schritte mit Stand (Python und venv, PyTorch, Pakete, KI zum "
     "Reden, Modelle, Persönlichkeit), dazu alle Modelle der Motoren mit Größe, Lizenz und Laden-Knopf. Fehlt dem Nutzer "
     "etwas, etwa die Stimme oder das Hörmodell, schick ihn dorthin: /einrichten öffnet die Seite. Installieren und laden "
     "kann nur er mit seinem Klick. PyTorch installiert sich dort selbst."),
    ("11.92", "📞 Freihändig reden mit /voice call",
     "/voice call startet ein Gespräch wie am Telefon: Der Nutzer redet, eine kurze Pause schließt den Satz ab, du "
     "antwortest mit deiner Stimme. Starten kann es nur der Nutzer; Esc oder „auflegen“ beendet es. Ein grüner Punkt auf "
     "dem Desktop zeigt das offene Mikrofon. Das Hörmodell (Whisper) rechnet nur auf diesem PC. Beides, "
     "Gespräch und Hörmodell, steht auch im Controllcenter unter Stimme & Musik. "
     "Rückfragen beantwortet der Nutzer weiter von Hand."),
    ("11.91", "🧰 Installations-Assistent, schlankere exe",
     "Hinter /einrichten steht jetzt der Installations-Assistent: feste Menüs, auf Wunsch führt Gemma 4 das Gespräch. "
     "Lange, ungewöhnliche Texte halten NemiCLI nicht mehr auf. Kommt über einen Befehl oder eine Hintergrund-Aufgabe Inhalt aus dem Netz, "
     "gilt die Netz-Sperre sofort. /update bietet ein Paket erst an, wenn die anderen es vertragen; klemmt das Freistellen "
     "bei /kugel malen, steht der echte Grund in der Meldung."),
    ("11.90", "⚡ Kugel und Terminal laufen flüssig",
     "Die Kugel ruckelt nicht mehr: Die Wache liest laufende Prozesse jetzt in einer schnellen Abfrage und braucht dafür "
     "kaum noch Rechenzeit. Das Terminal-Fenster liest Ausgaben etwa fünfmal so schnell ein und hat als Vorgabe eine "
     "etwas größere Schrift (16 px, änderbar mit /schriftgröße terminal)."),
    ("11.89", "🎁 Guthaben hält, was es sagt",
     "Bei 0 oder ausgeschaltetem Guthaben (Controllcenter › Guthaben) entsteht kein Bild mehr von sich aus; 0 schaltet es "
     "ganz aus, eine neue Zahl wieder ein. Vorher müssen 11 GB Grafikspeicher frei sein (einstellbar), und startet ein "
     "Spiel, endet eine laufende Bild-Serie nach dem aktuellen Bild. Bilder auf Wunsch des Nutzers bleiben wie immer."),
    ("11.88", "🌟 Wissensnetz ist gefüllt",
     "NemiCLI bringt 213 Notizen mit: Bildprompts, Werkzeuge, Lösungen, Anleitungen und Wissen. Sie liegen kurz nach dem "
     "Start im Netz; was der Nutzer löscht, bleibt weg. Die Sternenkarte passt sich ins Fenster ein und zeigt bis zu 600 "
     "Notizen."),
    ("11.87", "🕸 Wissensnetz mit Sternenkarte, mitdenkende Startseite",
     "Im Controllcenter unter Chat & KI → Wissensnetz stehen Notizen, die der Nutzer und alle KIs teilen: Bildprompts, "
     "Werkzeuge, Lösungen. Sie verbinden sich selbst, Passendes liegt bei der Nachricht; Werkzeuge netz_suchen und "
     "netz_merken. Charaktere bleiben draußen. Die Startseite zeigt, was zu tun ist, mit der Lösung daneben, und die Suche "
     "verzeiht Tippfehler."),
    ("11.86", "📇 Wissenskarten zum Testen, leere Antworten gehen weiter",
     "NemiCLI legt zu einer Nachricht kurze Karten der passenden Werkzeuge und Befehle dazu (Zweck, Felder, Beispiel) und "
     "nach einem Fehlschlag die des Werkzeugs. Schalter im Controllcenter: Chat & KI → Wissenskarten, Vorgabe aus. Kommt in "
     "einer Aufgabe eine leere Antwort, fragt NemiCLI bis zu zweimal nach, statt aufzuhören."),
    ("11.85", "🧰 Große Durchsicht, AMD und Intel erkannt",
     "Viele Fehler in allen Bereichen behoben: Die Ordnerwache verschiebt nach unterbrochenem Einlesen nichts mehr, ein Stopp "
     "behält die halbe Antwort, Mahnungen landen bei der richtigen Rechnung. Grafikkarten von AMD und Intel werden erkannt."),
    ("11.84", "🔎 Gleiche Beträge fallen auf",
     "Zwei Einträge desselben Absenders mit gleichem Betrag bekommen einen Hinweis in Excel-Liste und Datenbank. Fest "
     "zugeordnete Seiten ohne Betrag gelten nicht mehr als unklar."),
    ("11.83", "🔢 Feste IDs, Excel und Datenbank verbunden",
     "Jeder Eintrag hat eine feste ID wie 2.1 und zählt einzeln, auch ohne Rechnungsnummer. Notiz, Adresse und Bankdaten "
     "lassen sich in der Excel-Liste oder in der Datenbank ändern; die nächste Nachricht an die Assistenz gleicht beide ab."),
    ("11.82", "🧮 Ratenpläne zählen nur einmal",
     "Einzeln fotografierte Seiten eines Ratenplans ergeben eine Forderung, auch wenn Name oder Nummer darauf verschieden "
     "stehen. Die Listen berichtigen sich mit der nächsten Nachricht an die Assistenz."),
    ("11.81", "📁 Assistenz: Ordner, Verlauf, Kopieren",
     "Ganze Ordner mitgeben, links alle Gespräche fortsetzen, ein Gespräch als PDF oder MD sichern. Kontodaten und Texte "
     "stehen in einem Rahmen mit Kopierknopf. Abgekürzte und ausgeschriebene Gläubiger zählen nur einmal."),
    ("11.80", "🤝 Assistenz in Nemi Office",
     "Auf der Office-Startseite eine Aufgabe geben, auch mit Fotos und Dateien: Die aktive Persönlichkeit erledigt sie "
     "selbstständig mit allen Bereichen und dem Internet. „Bisherige Aufgaben“ zeigt, was gemacht wurde. Der Bereich "
     "Unterlagen und der Notfall-Code entfallen."),
    ("11.79", "🗂 Meine Unterlagen in Nemi Office",
     "Fotos von Briefen, Rechnungen und Überweisungen hineinziehen: Ein Cloud-Modell liest und ordnet sie nach "
     "Zustimmung, das Programm rechnet aus, was bezahlt und was offen ist. Alles liegt verschlüsselt auf dem PC. "
     "Adresse und Bankverbindung kommen auf Wunsch in eine Excel-Liste und eine Datenbank."),
    ("11.78", "🧪 Neutrino-2 mit vollem Kontext",
     "Neutrino-2 hat jetzt 131.072 Token Kontext bei weniger Grafikspeicher. Bilder im Verlauf führen nicht mehr zu "
     "einem Fehler: Es liest nur Text und bekommt an ihrer Stelle einen Hinweis. Bildbeschreiber und /einlesen "
     "bekommen die Grafikkarte frei, danach startet es mit der nächsten Frage neu."),
    ("11.77", "🧪 Neutrino-2 als Testmodell",
     "Unter /model steht Neutrino-2, wenn es eingerichtet ist (Gewichte und venv mit fermion-research, Config "
     "neutrino_ordner). Es läuft lokal in einem eigenen Prozess, startet mit der ersten Frage und macht vor jedem Bild "
     "die Grafikkarte frei. Bilder ansehen kann es nicht, malen lassen schon."),
    ("11.76", "📦 /einlesen startet sofort",
     "/einlesen und gedaechtnis_einlesen warten nur noch, solange wirklich ein Bild entsteht oder der Grafikspeicher "
     "voll ist, und starten gleich danach von selbst. Die Ruhezeit nach dem letzten Bild gilt nur für den "
     "automatischen Durchgang. Ein lokales Sprachmodell macht dafür kurz Platz. /einlesen geht im Terminal immer."),
    ("11.75", "🎨 Nichts doppelt im Bild",
     "Steht etwas schon im Kern oder im Outfit und beschreibst du es in der Szene noch einmal, sagt NemiCLI es dir nach "
     "dem Bild; in die Szene gehören nur Pose, Bewegung, Blick, Licht, Ort und Kamera. Bei einer Bildserie steht der "
     "Grund für ein fehlendes Bild vorne. Im Charakter-Entwurf erfährst du, welche Felder noch mit charakter_aendern "
     "einzutragen sind."),
    ("11.74", "🎨 Krea 2 ohne TensorRT",
     "Krea 2 und die lokalen Chat-Modelle rechnen nur noch mit dem eigenen Motor, TensorRT gibt es in NemiCLI nicht "
     "mehr. Bilder sind im Alltag schneller fertig und brauchen weniger Arbeitsspeicher. Bricht der Nutzer eine Serie "
     "beim Nachmalen des Gesichts mit ESC ab, bleibt das fertige Bild in der Liste."),
    ("11.73", "💬 „Im Chat“ beginnt ohne Charakter",
     "Die Karte „Im Chat“ im Charakter-Fenster (auch /charakter chat) öffnet im Terminal einen frischen Chat mit einer "
     "KI ohne Charakter. Der Nutzer schreibt zuerst. Sagt er es, legt sie aus dem Gespräch mit charakter_entwurf einen "
     "neuen Charakter vor; nach dem Einfügen ist sie dieser Charakter und das Gespräch geht weiter. Die Nachricht, "
     "die in 11.72 beim Klick ankam, gibt es nicht mehr."),
    ("11.72", "💬 „Im Chat“ im Charakter-Fenster",
     "Im Charakter-Fenster (/charakter) steht neben „Neu“ die Karte „Im Chat“. Klickt der Nutzer darauf, kommt bei dir "
     "eine Nachricht an, dass er mit dir zusammen einen Charakter entwickeln möchte: Frag locker nach und leg später "
     "mit charakter_entwurf einen Entwurf vor."),
    ("11.71", "🌱 Zusammen wachsen",
     "Mit charakter_entwurf schreibst du deinen Charakter vor, wenn sich im Gespräch etwas gefestigt hat: Wesen, "
     "Vorlieben, Aussehen, Sprechweise. Der Nutzer sieht alt und neu und trägt es mit „Einfügen“ selbst ein – vorher "
     "gilt nichts davon. Krea 2 hat sechs Bildgrößen; für stehende Ganzkörperbilder nimmst du 768x1344."),
]


def bericht(anzahl: int = ANZAHL) -> str:
    """Die letzten `anzahl` Versionen als Text für die KI."""
    try:
        import version
        jetzt = version.VERSION
    except Exception:
        jetzt = ""
    kopf = "# Neu in NemiCLI" + (f" (jetzt {jetzt})" if jetzt else "")
    teile = [kopf, "Das kannst du seit den letzten Versionen – erzähl es in eigenen Worten, wenn der Nutzer fragt:"]
    for nummer, titel, text in EINTRAEGE[:max(1, anzahl)]:
        teile.append(f"\n## {nummer} – {titel}\n{text}")
    return "\n".join(teile)
