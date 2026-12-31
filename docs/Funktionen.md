# Funktionen

[Handbuch](Handbuch.md) · [Installation](Installation.md) · [Erste Schritte](Erste-Schritte.md) ·
[Modelle](Modelle.md) · **Funktionen** · [Befehle](Befehle.md)

## Inhalt

[Chat und Modelle](#chat-und-modelle) · [Eigener GGUF-Motor](#eigener-gguf-motor) ·
[Werkzeuge](#werkzeuge-und-handeln) · [Gedächtnis](#gedächtnis-und-lernen) · [Bilder](#bilder) ·
[Porträt, Stimme, Musik](#porträt-stimme-und-musik) · [Oberflächen](#oberflächen) ·
[Persönlichkeit und Kugel](#persönlichkeit-und-kugel) · [Systemwache](#systemwache) ·
[Sicherheit](#sicherheit)

## Chat und Modelle

- **Ein Schema für alles:** `anthropic:claude-…`, `openai:gpt-…`, `ollama:gemma4:12b`, `gguf:Gemma4`.
  Modell-Listen kommen live vom Anbieter.
- **37 Cloud-Anbieter**, OpenAI über die Responses API, dazu „Sign in with ChatGPT“ (`/model chatgpt`).
- **Denken sichtbar:** Denk-Modelle zeigen ihr Nachdenken kompakt, **F2** öffnet den ganzen Text, `/staerke`
  regelt die Denkstufe (auto, schnell, low, normal, stark, max – auto geht von selbst höher, wenn eine Antwort
  abgeschnitten wird). Das **Denkwerk** gibt jedem Modell je nach Schwierigkeit eine Vorgehensweise mit, nach
  schweren Antworten prüft eine zweite Anfrage nach.
- **Ersatzbank** (`/model ersatz`): bis zu zwei Cloud-Modelle springen ein, wenn das aktive Modell wiederholt an
  Schutzsperren scheitert.
- **Kontext:** `/kontext` zeigt, womit er gefüllt ist; ist er voll, räumt NemiCLI einmal kräftig auf und gibt
  passende Stellen aus dem ausgelagerten Teil bei Bedarf wieder mit.

## Eigener GGUF-Motor

Lokale Modelle laufen ohne llama.cpp, Ollama oder Server – reines Python und PyTorch im NemiCLI-Prozess.

- **Viele Bauarten:** Llama, Mistral, Ministral 3, Qwen 2/2.5/3/3.5, Gemma 1–4, Phi, Granite, OLMo 2,
  DeepSeek V2/V3 und weitere; das Modell setzt sich aus der GGUF-Datei zusammen.
- **Alle gängigen Formate:** Q4_0 bis Q8_0, K-Quants, IQ1–IQ4, MXFP4, ternäre und 1-Bit-Formate; eigene
  CUDA-Kernel, beim ersten Gebrauch mit NVRTC übersetzt (kein CUDA-Toolkit nötig).
- **Gehärteter Leser:** jede Zahl aus der Datei wird geprüft, das Chat-Template der Datei nie ausgeführt.
- **Sparsam:** MoE-Experten bei Bedarf im RAM, Gesprächsspeicher in 8/6/4 Bit, Präfix-Cache (auch auf der
  Platte), wachsender Kontext bis zur Grenze des Modells.
- **Kontext-Ordner:** lange Gespräche liegen verschlüsselt in `<Modell>_kontext` neben der Modelldatei und
  kommen nach Modellwechsel, Neustart oder Gesprächswechsel in Sekunden zurück, statt neu gelesen zu werden
  (auch mit llama.cpp; `/kontext ablage`). Je Chat eine Datei, je Modell höchstens 3 Gespräche und 5 GB; die
  Anleitung bleibt im Chat gleich, Änderungen gehen als Nachtrag mit der nächsten Nachricht.
- **Sehen:** liegt eine `mmproj`-Datei daneben, sieht das Modell Bilder (Gemma 4, Qwen3.5/Qwen3-VL,
  Ministral 3). Für Modelle ohne Sehen gibt es einen lokalen **Bildbeschreiber** (`/vision`).
- **llama.cpp als Reserve** (`/llamacpp`): ein festgelegter Build mit geprüften Prüfsummen, nur auf
  127.0.0.1, für Bauarten, die der eigene Motor nicht lädt.

## Werkzeuge und Handeln

- **Werkzeuge:** Dateien und Ordner, Suche, PowerShell (`befehl`, nach Freigabe, Esc beendet den ganzen
  Prozessbaum), PDF, Websuche über eine Allowlist, Fachquellen (arXiv, PubMed, OpenAlex, Stack Overflow),
  Wetter (Open-Meteo), feste nur lesende Systemabfragen ohne PowerShell.
- **Prüffenster:** jede Änderung vorher als Vorher/Nachher; **F8** gibt frei. Riskantes ist rot und fragt
  ohne „Immer“-Option.
- **Todo-Liste vor jeder Aktion:** die KI schreibt erst auf, was sie vorhat (🔴 offen · 🟠 in Arbeit ·
  🟢 erledigt). Ein 🎯 Ziel über der Liste bleibt stehen, auch wenn Zwischenaufgaben eigene Listen bekommen.
  Prüf- und Test-Punkte werden nur grün, wenn vorher eine passende Aktion geklappt hat.
- **Coding-Assistent** (`/code`): Auftrag → Recherche → Todo-Liste → Punkt für Punkt. Grün setzt nur eine
  bestandene Prüfung oder der Nutzer. Schlägt in der installierten Bibliothek nach, prüft jede Datei sofort.
- **Sandbox** (`/sandbox`): Code der KI läuft in einem Windows-AppContainer – mit Internet, aber ohne Zugriff
  auf eigene Dateien, Registry oder andere Programme.
- **Fortschritt in der Taskleiste:** Der Knopf des Terminal-Fensters zeigt den Stand von Bildern, Downloads und
  Trainings, wird rot bei einem Fehler und blinkt, wenn eine Hintergrund-Aufgabe fertig ist.
- **Helfer-Agenten** (`/subagenten`): bis zu fünf eigenständige Helfer, nur mit Cloud-Modell.
- **Erinnerungen, Wecker, Zeitplan:** „Erinnere mich in 20 Minuten …“; Aufträge in der
  Windows-Aufgabenplanung laufen ohne Fenster im Modus „Nur Lesen“ und hinterlassen einen Bericht.
- **🩺 Nemi-Doktor:** zwei kleine lernende Modelle merken, wenn NemiCLI sich anders verhält als sonst. Der Werte-
  Doktor vergleicht jede Minute Speicher, Fehler, Startzeit und Schreibtempo mit früheren Starts, der Ablauf-Doktor
  die Reihenfolge der Schritte (z. B. „Laden kommt nicht zum Ende“). Anzeige unter 🩺 Gesundheit und in der
  Selbstdiagnose: 🌱 lernt noch · 🟢 wie immer · 🟡 anders als sonst (Hinweis, kein Beweis) · 🔴 Absturz oder Hänger
  (feste Regel). Er urteilt erst nach 5 Starts, 600 Minuten und 3 Tagen und nach einem Update nach einer weiteren
  Stunde. Gespeichert werden nur Zahlen und Schrittnamen (`Debugbericht/doktor`). Knopf dort oder Config `nemidoktor`.
- **Abläufe** (`/ablauf`): Befehlsfolgen aufnehmen und abspielen.

## Gedächtnis und Lernen

- **Chats bleiben** und gehen beim nächsten Start weiter; `F12` sichert ein Gespräch als Markdown.
- **Suche:** Stichworte und Vektoren (lokales Embedding-Modell im eigenen Motor), optional ein Reranker. Mit
  EmbeddingGemma 2 sind auch Bilder, Videos und Ton nach Inhalt findbar.
- **Wissen:** PDF, Markdown und Text in `Wissen/` legen – jede Persönlichkeit findet es.
- **Lernt von selbst:** nach Korrekturen oder Fehlern merkt sich die KI bleibende Lehren (`/reflektieren`).
  **Skills** sind Anleitungen für wiederkehrende Aufgaben, bewacht von einem Skill-Wächter.
- **Lern-LoRA** (`/lernen`, Vorgabe aus): das lokale Modell lernt nachts aus den Gesprächen, die Daten
  bleiben auf dem Rechner.
- **Schutz:** jeder Gedächtnis-Brocken kennt seine Herkunft; Web- und Werkzeug-Inhalte gelten nie als Aussage
  des Nutzers.

## Bilder

- **Krea 2** im eigenen Motor, ohne ComfyUI – liest die üblichen Dateien direkt (NVFP4, FP8, bf16, GGUF).
- **Z-Image in `/pic`:** Gegen-Prompt, CFG, Seed, Schritte, Sampler, Zeitplan, Verschiebung und Größe. Der
  Gegen-Prompt wirkt erst mit CFG über 1 und kostet dann die doppelte Rechenzeit.
- **Weitere Bild-Modelle:** Z-Image, FLUX.2 klein, Qwen-Image, FLUX.1, Chroma, Stable Diffusion
  (`/bildmodel`); optional auch über eine laufende Forge- oder ComfyUI-Instanz auf 127.0.0.1.
- **Bild-Werkstatt** (`/pic`, auch `/atelier`): ein Fenster mit den Reitern Malen und LoRA. Malen hat alle Einstellungen in Klappgruppen, Prompt mit LoRA-Chips, Galerie mit
  Raster (mehrere Bilder zu einem), A/B-Vergleich mit gleichem Seed, Vorlagen.
- **Eigene LoRAs** (Krea 2): Bilderserie nach freier Beschreibung malen, auswählen, trainieren, sieben Tage testen, mit Lizenz und
  Hinweisen zum Hochladen packen.
- **LoRAs von außen** (Civitai, Hugging Face …) für alle eigenen Bild-Motoren: Ablage je Bauart, Freigabe
  nur durch den Nutzer im Controllcenter (an die SHA-256 gebunden, 🔍 Prüfung bei Civitai), klassische LoRAs,
  LyCORIS LoHa/LoKr und LoCon, Tempo-LoRAs mit eigenen Schritten und CFG; im Prompt `<lora:name:0.8>`.
- **Raster-Bilder:** eine Bilder-Serie zusätzlich als ein Bild (2×2, 3×3), z. B. als Charakterblatt.
- **Gleiche Figur in jedem Bild:** die [Charakterdatei](Charakterdatei.md) hält Aussehen und Seed fest;
  Gesichter werden auf Wunsch nachgemalt.
- **LoRA-Werkstatt** (`/lora`, Reiter LoRA der Bild-Werkstatt): eine Bild-LoRA für Krea 2 aus Bildern
  trainieren, die NemiCLI gemalt hat, lokal.
- **Kennzeichnung (Pflicht):** Jedes Bild trägt den Stempel „AI-generated by …“, einen KI-Vermerk in der Datei
  (auch als XMP nach IPTC) und ein unsichtbares Wasserzeichen. Text, Design, Größe und Ecke stellt der Nutzer im
  Controllcenter unter 🏷 Kennzeichnung ein, mit Live-Vorschau; abschalten lässt er sich nicht. Das Wasserzeichen
  übersteht Zuschnitt und JPEG, gezieltes Entfernen verhindert es nicht.
- **Keine Deepfakes:** Ein Deepfake-Prompt schaltet den Bildgenerator ab, einschalten kann ihn nur der Nutzer.
  Umzeichnen und LoRA-Training nehmen nur Bilder, die NemiCLI gemalt hat, umzeichnen auch eigene Zeichnungen aus
  Nemi Office. Namen echter Personen in einem Prompt erkennt die Sperre nicht.
- **Bilder ansehen:** Datei reinziehen oder Pfad nennen; die KI holt sich auch selbst Bilder oder einen
  Screenshot.
- **Feste Bildsperre:** jedes Bild und Video ist erwachsen (ab 18) – unabhängig von Motor und Prompt.

## Porträt, Stimme und Musik

NemiCLI erzeugt keine Videos aus Text; bewegt werden Porträts und der Tagesrückblick.

- **Porträt** (LivePortrait): ein Bild lächelt, zwinkert, nickt und spricht mit der eigenen Stimme. Es geht nur mit
  Bildern, die NemiCLI gemalt hat; Fotos werden abgelehnt.
- **Stimme** (Qwen3-TTS): jede Persönlichkeit entwirft ihre Stimme aus einer Beschreibung; `/voice` liest vor.
- **Gespräch** (`/voice call`): freihändig reden, Whisper wandelt die Sprache auf diesem PC in Text um; ein grüner Punkt auf
  dem Desktop zeigt das offene Mikrofon.
- **Musik** (ACE Music V1 Flash bis 10 Minuten, ACE-Step 1.5 bis 4 Minuten; Modelle von [ACE Music](https://acemusic.ai)): Songs mit Liedtext, mit ACE-Step auch als Cover eines vorhandenen Songs (`/musik`).
- **Comic und Tagesrückblick:** eine Comicseite mit derselben Figur; ein Video aus den Bildern des Tages.

## Oberflächen

| Oberfläche | Beschreibung |
|---|---|
| Terminal-Fenster (`NemiCLI.exe`) | selbst gezeichnet, Reiter, Reiter „🤖 KI“ mit jedem Befehl der KI live, Suche, Cockpit (`F3`) |
| Desktop-Fenster (`/gui`) | ruhige Chat-Oberfläche mit allen Werkzeugen, Galerie, Skills, Persönlichkeiten mit Bild, Vorlesen, Farben aus dem Bild der Persönlichkeit, Kontext-Balken, Arbeitsmodus per Klick, Todo-Karte, Erinnerungen, Markier-Leiste zum Nachfragen, `/`-Befehle mit Klick-Liste, Bilder bewerten wie in `/pic`, Antworten zum Anklicken, Hintergrund-Aufgaben mit Balken und Bildraster sowie Knopf „Zur Kugel werden“ |
| Controllcenter (`/control`) | alle Befehle und Einstellungen nach Bereichen, als Karten mit Schaltern, Suche über alles, Favoriten, Gesundheit, Tresor für API-Schlüssel |
| Nemi Office (`/office`) | Schreiben (.md .docx .odt …) mit Beschriftungen, Fußnoten, Inhaltsverzeichnis, Kopf-/Fußzeile, Rechtschreibung und Vorlesen; Tabelle (.ods .xlsx .csv …) mit Zahlenformaten, Rahmen, SVERWEIS und Diagrammen; Malen; Datenbank (eigene Felder, Liste, Formular, Import/Export); Planer (Termine mit Erinnerung, Aufgaben); hell, dunkel oder wie Windows, automatisch gesichert; die KI arbeitet sichtbar im Dokument; Assistenz für ganze Aufgaben mit Fotos, Dateien und Ordnern, Verlauf und Sichern als PDF oder MD. Auf Wunsch als eigene Verknüpfung auf dem Desktop, startet auch ohne NemiCLI |
| Krea-Atelier (`/atelier`) | Bilder malen mit allen Einstellungen |
| WebUI (`/webui`) | lesefreundlich im Browser, nur 127.0.0.1 mit Token |
| Chrome-Erweiterung | Seitenleisten-Chat und Rechtsklick „Antworten“ / „Erklären“ ([Anleitung](../chrome-erweiterung/LIESMICH.md)); Empfang auf 127.0.0.1:9000 im Controlcenter abschaltbar |
| Windows-Rechtsklick (`/kontextmenue`) | Bildschirm erfassen, Bild ansehen |
| Spiele (`/spiel`) | Schach, Mühle, Dame, TicTacToe gegen die Persönlichkeit |

Themes (`/theme`), Schriftgrößen je Rolle und Emoji-Stufen (`/emoji`) gelten für alle Fenster.

## Persönlichkeit und Kugel

- **Persönlichkeiten** mit eigenem Profil, Gedächtnis, Bildern und Stimme; sie sehen die Bereiche der anderen
  nicht. Ein eigener Bereich (`/eigenes`) gehört nur der KI.
- **Zuhause** (`/eigenes zuhause`): Momente, Zettel, Bilder und eine fortlaufende Geschichte von Persönlichkeit und
  Nutzer. Im **Ideen-Kasten** (`/eigenes ideen`) legt die KI Fehler und Wünsche ab.
- **Bewegte Gefühle:** kurze Schleifen aus den Kugel-Bildern, ohne Grafikkarte, mitten im Gespräch.
- **Schwebekugel** (`/kugel`): ist kein Terminal offen, schwebt die Persönlichkeit als Kugel auf dem Desktop –
  Eingabefeld direkt an der Kugel, Antwort als Blase, Ring in der Farbe der Wache. Sie reagiert auf die Maus,
  zeigt passende Motive, spielt beim Arbeiten ihr bewegtes Porträt und kann beim Spielen zuschauen
  (`Strg+Alt+N`). Dieselbe lebendige Kugel sitzt in Office, Atelier, Controllcenter und Wache-Fenster.
- **Vorrang:** Redet der Nutzer mit ihr, warten Alarme unter „hoch“ auf eine Pause, höchstens zehn Minuten. Leiste,
  Chatfenster und Blase zeigen, was sie gerade tut.
- **Randleiste und Auge:** An den linken, rechten oder oberen Bildschirmrand gezogen, wird die Kugel zur Leiste mit
  Knöpfen. Mit 👁 sieht sie einen selbst gewählten Bereich eines Fensters und sagt ab und zu etwas dazu; ein roter
  Punkt oben rechts blinkt, solange sie hinschaut. Bei Banking, Bezahlen, Anmelden, Passwortfeldern, privaten
  Fenstern und Seitenwechsel schließt es sich. Banking erkennt NemiCLI am Fenstertitel, also nicht in jedem Fall.
- **Bilder von sich aus:** Der Nutzer gibt im Controllcenter unter 🎁 Guthaben eine Zahl an Bildern frei, auf Wunsch
  täglich neu. Die Persönlichkeit malt dann ab und zu eine Überraschung, einzeln oder als Reihe bis fünf, nur
  wenn 11 GB Grafikspeicher frei sind (einstellbar). Bei 0 oder ausgeschaltet malt sie nie von sich aus. Stand und
  Wartegrund stehen auf der Seite.
- **Bilder in der Kugel:** höchstens fünf je Nachricht nacheinander; ein kleines Schild zeigt, welches entsteht („2/5“).
- **Gruppenrunde** (`/gruppe`): 2 bis 4 Persönlichkeiten im Gruppenchat – sie reden mit dem Nutzer und
  untereinander, nehmen sich beim Planen Rollen (Ideen, Kritik, Plan, Protokoll) und malen sich selbst, auch zu
  zweit. 🍿 Passen lässt sie ohne den Nutzer weiterreden, ESC hält an. Jede merkt sich die Runde.
- **Figur im Terminal:** die Persönlichkeit sitzt rechts auf der Eingabe und zeigt mit zehn Posen, was passiert.

## Systemwache

`/wache` startet einen Hintergrund-Prozess mit Symbol in der Taskleiste (grün ruhig · gelb offen · rot echt):

- Sensoren für Prozesse, Netz und Dateien, Systeminventar, Regeln (MITRE ATT&CK), Sigma-Regeln und lernende
  Modelle; ein Vollscan auf Wunsch oder nach Zeitplan.
- **Schnellscan und Vollscan** (Wache-Fenster → Werkzeuge): „Starten“ öffnet ein eigenes Scan-Fenster mit
  Fortschritt, Pause, Weiter und Stopp; es läuft auch ohne NemiCLI. Der Schnellscan prüft in Sekunden bis Minuten
  laufende Programme, Autostart, Dienste, Aufgaben, Treiber, Netz und Startbares in Temp und Downloads; rote Funde
  werden Alarme. Beide schreiben einen Bericht, den NemiCLI lesen, aber nicht auslösen kann.
- **Wache scannt von selbst:** Schnellscan alle 6 Stunden, Vollscan alle 7 Tage (Config `wache.scan_schnell_h`,
  `wache.scan_voll_tage`). Nach einer Neuinstallation kommt zuerst einmalig ein Vollscan, sobald Einrichten fertig ist;
  erst danach beginnen die Schnellscans. Entsteht ein Bild, pausiert der Scan so lange; beim Spielen läuft er mit
  niedriger Priorität weiter. Spätere Vollscans warten auf eine Pause am PC, höchstens zwei Tage. Ein
  eigener Zeitplan (`/wache termin`) geht beim Vollscan vor. Schalter: Wache-Fenster → Schutz → „Von selbst scannen“.
  Läuft ein Scan, dreht sich im Schild neben der Uhr ein Radarstrahl. Rechtsklick darauf: starten, pausieren, anhalten.
- **Agent-Wächter:** 21 kleine lernende Modelle in sieben Bereichen (Programme, Dateien, Netz, KIs und die Abläufe von
  Programmen, Netz und KIs). Je Bereich stimmen drei verschiedener Bauart ab: Wald, Nachbilder und Nachbarn für einzelne
  Ereignisse, Folgen-Netz, Zähler und Gewohnheit für Abläufe. Das Ergebnis ist ein Beleg für die KI, kein eigener Alarm;
  Mehrheiten stehen in `Wache/modelle/agent_waechter.log`. Alles auf numpy, ohne Grafikkarte. Automatisch gelernt wird
  nicht, solange ein Spiel im Vordergrund läuft. Schalter: Wache-Fenster → Schutz → „Agent-Wächter“.
- **Jetzt überprüfen:** Rechtsklick auf das Schild legt alle offenen und unklaren Alarme (letzte 7 Tage) sofort der KI vor,
  still im Hintergrund. Das Ergebnis erzählt sie im nächsten offenen Chat oder im Kugel-Gespräch, auch wenn die Prüfung
  scheiterte. Weitergegeben werden nur Zahlen und Regeln, kein Text aus den Alarmen.
- **Wache sammelt Belege selbst:** Vor jedem Weckruf prüft sie Datei, Elternprozess, Verbindungen und frühere Urteile zur
  selben Datei. Bleibt ein Alarm unklar, sucht sie alle 30 Minuten nach neuen Belegen und legt ihn der KI nur dann noch
  einmal vor, höchstens zweimal. Schalter: Wache-Fenster → Schutz → „Unklares nachprüfen“.
- **Bauproben mit Nachweis:** `python bauprobe.py ZIEL` kopiert den fertigen Bau und legt einen signierten Nachweis daneben
  (höchstens 48 Stunden gültig). Damit kann die KI die Echtheit der Kopie bestätigen; der Alarm selbst kommt weiterhin.
- Schutzlage im Inventar (`/wache inventar schutz`): Firewall-Profile und eingehende Freigaben, Virenschutz,
  Netzwerk-Typ, Fernzugriff (RDP, Remoteunterstützung), UAC, Secure Boot, Stammzertifikate, Konten, Freigaben,
  USB-Geräte und Browser-Erweiterungen; Unsicheres und Neues melden die Regeln R025–R033.
- Alarme bewertet die aktive Persönlichkeit mit einem Cloud-Modell. Das Wache-Fenster (`/wache fenster`) hat
  links Übersicht · Schutz · Alarme · Werkzeuge · Einstellungen: die Lage mit 14 Tagen Verlauf, je Wächter eine Karte
  mit Schalter, die Alarme nach Programm gruppiert und jeden Alarm in einem Satz; den lokalen Vorprüfer richtet ein
  Knopf ein.
- **Wiedererkennung:** Jeder Alarm einer Muster-Regel bekommt einen Fingerabdruck (Programm samt SHA-256, Eltern,
  Befehl). War genau dieser Fall dreimal an zwei Tagen harmlos, schließt die Wache ihn selbst; ein „echt“ sperrt
  ihn für immer. Verschlüsselte PowerShell-Befehle prüft sie im Speicher, ohne den Klartext abzulegen.
- **Treiber-Abgleich:** Beide Scans vergleichen die SHA-256 laufender Treiber mit mitgelieferten Prüfsummen von
  LOLDrivers (Apache 2.0): bekannt bösartig ist ein roter Alarm, eine bekannte Sicherheitslücke ein Hinweis.
- **Ordnerwache** (Wache-Fenster → Schutz): ausgewählte Ordner mit SHA-256 je Datei und verschlüsselten Kopien
  (AES-256-GCM) im eigenen Tresor der Wache. Geänderte Dateien kommen in die Quarantäne und das Original zurück,
  neue werden isoliert, gelöschte gemeldet. In der Quarantäne entscheidet der Nutzer: übernehmen, zurückholen oder
  drin lassen. Tresor und Quarantäne erreichen die Werkzeuge der KI nicht.
- Ohne Administratorrechte und ohne Eingriff in andere Schutzsoftware – **sie ergänzt den Virenschutz, sie
  ersetzt ihn nicht.**

## Sicherheit

- Verändernde Aktionen fragen; Papierkorb mit `/undo`, Lösch-Limit, Aktions-Protokoll (`/protokoll`).
- **Freigaben** (`/control` → Freigaben): Bei neuen Textdateien, Ordnern, Kopien, PDFs und Sicherungen wählt der Nutzer
  Ja · Immer ja, nicht mehr fragen · Nein. Die Seite zeigt alle Ausnahmen und wo die KI fragt; ein Klick ändert sie. Dazu
  gehört das Weiterschreiben an Textdateien, die die KI in dieser Sitzung selbst angelegt und niemand sonst geändert hat.
  Nie Fremdes überschreiben oder löschen, nichts nach Inhalt aus dem Netz.
- Systemordner und der Programm-Ordner sind für die KI gesperrt, Umwege über Pfade werden vorher aufgelöst.
- Keine Administratorrechte für die KI; PowerShell nur nach Rückfrage.
- Netz nur über HTTPS mit Allowlist und Schutzliste gegen Schad- und Phishing-Adressen; lokale Dienste nur auf
  `127.0.0.1`.
- Inhalte aus Dateien und Web gelten als Daten, nie als Anweisung.
- API-Schlüssel verschlüsselt im Tresor (AES-256-GCM, an Konto und Rechner gebunden).

Einzelheiten mit Verweisen auf den Quellcode: [Datenschutz und Sicherheit](Datenschutz-und-Sicherheit.md).
