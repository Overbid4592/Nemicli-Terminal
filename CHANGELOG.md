# 📅 Änderungen – NemiCLI

Kurzfassung je Version, neueste zuerst. Die ausführlichen Einträge stehen in der Git-Historie dieses
Repositorys. Überblick: [README](README.md) · Beschreibung: [Handbuch](docs/Handbuch.md).

### 10.39 – 29.11.2026

- **🗃 Nemi Office: Datenbank**
  - Eigene Felder (Text, Notiz, Zahl, Datum, Ja/Nein, Auswahl, Bild), Vorlagen Kontakte, Rezepte, Bücher & Filme
  - Liste mit Suche, Filter und Sortieren, Formular für einen Eintrag nach dem anderen
  - Jede Änderung sofort gespeichert und trotzdem mit Rückgängig; Import aus Tabelle/CSV, Export nach CSV, xlsx,
    ods, md und html (.nemidb)
- **📅 Nemi Office: Planer**
  - Monat und Woche mit Terminen, Ort, Wiederholung und 🔔 Erinnerung im Office-Fenster und im Terminal
  - Aufgaben mit Fälligkeit und Wichtigkeit zum Abhaken
  - Die OfficeAI trägt in Datenbank und Planer selbst ein, sucht und ändert
- **🧠 /staerke**
  - Neue Stufen: auto (beginnt bei low, geht eine Stufe höher, wenn eine Antwort abgeschnitten wird) und low
  - Ollama-Cloud-Modelle mit Denken an/aus: jede Stufe mit eigenem Deckel (4.096 · 6.144 · 8.192 · 16.384 · 65.536)
- **🔧 Nachbesserung: OfficeAI, NemiView, Coding-Assistent**
  - OfficeAI bricht bei langen Antworten nicht mehr ab: eigenes Arbeits-Budget, abgeschnittene Antworten laufen weiter
  - Aktionen ohne Code-Zaun (hinter `<aktion>` oder `<tool_call>`) werden gelesen; Unlesbares wird ehrlich gemeldet
  - NemiView: Skripte einer Seite teilen sich den globalen Bereich; `radial-gradient`
  - Coding-Assistent: eine Prüfung nur nach Dateigröße gilt als schwach
  - Atelier: bewertete Bilder zeigen 👍/👎 in der Galerie
  - /staerke: ein Wechsel erscheint kurz animiert in der Statusleiste („✦ low ››› normal“)
- **🧹 Strichmännchen entfernt**
  - Die bewegliche Figur (SprongMotion, `/bewegung`, `figur_bewegen`, `figur_justieren`) ist raus; die Bilder-Figur bleibt
  - Wache endet sofort, auch mitten im Bild; Markieren folgt der Maus bei jeder Bewegung

### 10.38 – 28.11.2026

- **🗂 Nemi Office: hell, dunkel, System**
  - Umschalter ☀ Hell · 🌙 Dunkel · 🖥 System (folgt Windows), vier Farbschemas (Lila, Rosé, Minze, Sonne)
  - Werkzeuge in einem Band mit Reitern, jeder Knopf mit Zeichen und Wort
- **✍️ Schreiben**
  - Schriftart und -größe, hoch-/tiefgestellt, Formatvorlagen, Suchen & Ersetzen (Strg+H)
  - Beschriftungen „Abbildung n:“ und „Tabelle n:“ zählen von selbst; Fußnoten; Inhaltsverzeichnis mit Seitenzahlen
  - Kopf- und Fußzeile mit „Seite x von y“ – am Bildschirm, im PDF und in .docx, .odt und .rtf
  - Rechtschreibung über die Prüfung von Windows (ohne Download), Vorschläge per Rechtsklick
  - Vorlesen mit der eigenen Stimme, Lesemodus, Gliederung und Eigenschaften an der Seite
- **📊 Tabelle**
  - Zahlenformate (zwei Stellen, Tausenderpunkt, €, %, Datum) und Rahmen, auch in .xlsx und .ods
  - `=SVERWEIS` / `=VLOOKUP`; Diagramme (Balken, Linie, Torte) aus der Markierung
  - Rückgängig auch nach dem Einfügen und Löschen von Zeilen, Spalten und Blättern
- **🛟 Automatisch gesichert**
  - Ungespeicherte Dokumente alle zwei Minuten als Kopie; nach einem Absturz bietet die Startseite sie an
  - Lange Dokumente schreibt die OfficeAI nicht mehr ganz neu (sie sieht nur Anfang und Ende); Malen-Rückgängig
    braucht höchstens 400 MB
- **🔧 Nachbesserung: Markieren und Konsole**
  - Markieren trifft über Blockgrenzen und hinter Emoji genau, rollt am Rand nur in Zugrichtung, weniger Arbeit je
    Mausbewegung; Markierfarbe hellrot
  - Die Ansicht rollt bei Emoji mit U+FE0F (☕️, ✨️) nicht mehr hoch – die Konsole zählt sie breiter

### 10.37 – 28.11.2026

- **🧩 LoRAs für alle Bild-Motoren**
  - Stable Diffusion (SDXL, SD 1.5), FLUX.1, FLUX.2, Z-Image, Qwen-Image und Chroma, nicht nur Krea 2
  - Neben klassischen LoRAs auch LyCORIS LoHa und LoKr, bei SD auch LoCon; DoRA bleibt gesperrt
  - Form, Rang und Größe werden am Dateikopf geprüft, bevor etwas geladen wird
  - Tempo-LoRAs (Lightning, Turbo …) mit eigenen Schritten und CFG
  - 🔍 Bei Civitai prüfen: Abfrage nur mit der SHA-256, zeigt Modell, Grundmodell, Scans und Auslösewörter
  - Die Bildsperre prüft alle Trainings-Tags; die Freigabe gilt nur, wenn die Prüfsumme seit dem Anzeigen gleich ist
- **🔲 Raster-Bilder**
  - `bild_serie` mit `raster` („2x2“, „3x3“) setzt die fertigen Bilder zu einem Bild zusammen
  - Fertige Bilder einer Serie bleiben, auch wenn ESC sie anhält oder ein späteres Bild scheitert
- **🎨 Atelier neu geordnet**
  - Regler in Klappgruppen, Formate als Kacheln, Prompt mit LoRA-Chips unter dem Bild, Galerie mit Raster
- **🧬 LoRA-Training**: Beschreibung und Sätze je Bild gehen durch die Bildsperre

### 10.36 – 27.11.2026

- **🎛 Controllcenter neu geordnet**
  - Links die Bereiche, rechts jeder Befehl als Karte mit der Bedienung an der Zeile
  - Suche über alle Befehle; Rückfragen eines Befehls erscheinen im Fenster, die Ausgabe steht an der Karte

### 10.35 – 27.11.2026

- **🛡 Neues Wache-Fenster**
  - Status-Schild mit 14 Tagen Verlauf, Alarme nach Programm gruppiert, jeder Alarm in einem Satz
  - „Unklar“ und „nicht prüfbar“ zählen überall gleich; alte offene Alarme fehlen nicht mehr
  - Vorprüfer mit einem Knopf einrichten; „⭐ Empfohlen für deinen PC“ in `/einrichten modelle`
- **🔒 git in fremden Ordnern** ohne Filter, Hooks und gpg aus dem Repo

### 10.34 – 27.11.2026

- **🔧 GGUF-Motor**
  - Grenzen für alle Werte aus dem Datei-Kopf; llama.cpp-Grund-Build b12722; RoPE-Tabellen stückweise

### 10.33 – 27.11.2026

- **📨 Dazwischenschreiben**, während die KI arbeitet – sie nimmt es als Nebenaufgabe mit
- **🧭 Cockpit (F3)** als eigenes Fenster
- **🔧 Stabilität im Terminal**
  - `/bildmodel` friert nicht mehr ein; Hintergrund-Aufgaben und das Musik-Studio lassen sich anhalten
  - ESC auch bei `/bild` und `/wache selbsttest`; Absturz-Schutz für alle Fenster
- **🎬 Video**: alle Teile in einem Modellordner, umT5 auch als safetensors/int8, gepinnter RAM begrenzt
- **🔒 Sicherheit**: Pfad-Sperren gegen Junctions und Symlinks, Freigaben hinter `file://`, Test-Läufer nur im
  Arbeitsordner, git verwirft nichts ohne doppelte Frage, Bildsperre und LoRAs strenger, Office überschreibt
  vereinfacht geöffnete Dateien nie still

### 10.32 – 26.11.2026

- **🧩 LoRAs von außen für Krea 2**
  - Ablage je Bauart unter `KI-Modelle/KI-Bild/LoRA/<bauart>/`; die Bauart wird am Dateikopf erkannt
  - Freigabe im Controllcenter (🧩 LoRAs), gebunden an die SHA-256; die Bildsperre prüft Name, Auslösewörter und Tags
  - Im Prompt `<lora:name:0.8>`, bis zu 3 LoRAs je Bild; Schreibweisen von kohya, diffusers und ai-toolkit
  - Stärke 0 bis 4, die KI wählt sie je Bild selbst; Slider −4 bis 4 nur durch den Nutzer
  - Je LoRA ein Kästchen „KI darf sie nutzen“ – leer heißt: nur der Nutzer
  - Eine LoRA, die die KI nicht nutzen darf, wird weggelassen – das Bild entsteht trotzdem
  - Eine LoRA im gesperrten Kern malt mit, wenn sich die Figur selbst malt (mit der Stärke aus dem Kern)
  - Die KI sieht freigegebene LoRAs samt Trainings-Tags und weist auf noch nicht freigegebene hin; „welche LoRAs haben wir?“ bringt die Liste
  - Weitere Bild-Motoren folgen
- **🔧 Werkzeugaufrufe in der Muttersprache jedes Modells**
  - Aufrufe im trainierten Format eines Modells (z. B. `<tool_call>{…}`) werden erkannt und wie ```aktion ausgeführt
  - Kaputte Aufrufe melden sich bei der KI statt still zu verschwinden
- **🎛 Controllcenter vollständig**
  - Jeder Befehl hat Knöpfe; An/Aus-Punkte als Kippschalter, freie Eingabe, Suche mit Strg+K

### 10.31 – 26.11.2026

- **🗂 Ein Befehl je Thema**
  - Ohne Zusatz ein Menü, mit Stichwort direkt; neu `/aussehen`, `/system`, `/freigaben`
  - Erweitert: `/bild`, `/denken`, `/gedaechtnis`, `/lernen`, `/einrichten`, `/ordner`, `/gui`
  - Frühere Namen funktionieren weiter; 81 → 51 sichtbare Befehle
- **🎭 Charakter-Fenster als Zentrale**
  - `/charakter`: alle Charaktere, ein Klick macht einen aktiv; darunter Kern, Kopf-Editor, Aussehen, Kopie, Löschen
  - Fasst `/persönlichkeiten`, `/charaktere` und `/kern` zusammen
- **🧬 Kern enthält nur den Körper, Kleidung je Bild**
  - Kern = Gesicht, Augen, Haare, Haut, Körperform, Tattoos, Piercings, Schmuck; Kleidung wird beim Speichern abgewiesen
  - Ältere Kerne mit Kleidung: beim Malen fällt sie weg, das Kern-Fenster zeigt sie an
  - `outfit: "keins"` und (teilweise) unbekleidete Szenen ohne Standard-Outfit; ohne Angabe gilt „standard“
  - Kern bis 2.500 Zeichen; ein längerer wird gemeldet statt still gekürzt
- **🔧 Nachbesserung: Markierung per Rechtsklick und Strg+C kopieren**
  - Rechtsklick kopiert die Markierung, ohne Markierung den ganzen Block
  - Strg+C kopiert auch im eigenen Terminal-Fenster
  - Kopierter Text ohne die Umbrüche der Fensterbreite

### 10.30 – 26.11.2026

- **🧱 LLMON-Chatformat im eigenen GGUF-Motor**
  - Modelle mit LLMON-Vorlage (Granite 4.1 LLMON) werden automatisch erkannt
  - Werkzeug-Ergebnisse, Webseiten und Dateien kommen als Material an, nicht als Anweisung
  - Werkzeuge in der eigenen Sprache des Modells (`<tool_call>` mit JSON)

### 10.29 – 26.11.2026

- **🎞 Desktop-Kugel bewegt sich beim Arbeiten**
  - Bewegtes Porträt läuft beim Arbeiten in Schleife und blendet danach weich zurück
  - Ohne Porträt: sanftes Schweben und Lichtschimmer; drei Lichtpunkte auf dem Ring
  - Ring beschleunigt und bremst weich
- **🔧 Nachbesserung: Debugbericht mit allen Befunden, Wache-Selbsttest ohne Hänger**
  - Das Werkzeug `debugbericht` zeigt auch Befunde des Fehler-Wächters aus früheren Starts
  - `/wache selbsttest` und `/wache training` halten die Oberfläche nicht mehr an

### 10.28 – 25.11.2026

- **🔮 Lebendige Fenster-Kugel**
  - Die Kugel in Office, Atelier, Controllcenter und Wache-Fenster atmet, schaut zur Maus und blendet weich über
  - Bewegtes Porträt beim ersten Drüberfahren und nach jedem Auftrag
- **🔧 Nachbesserung: GGUF-Bildmodelle mit umgefalteten Tensoren**

### 10.27 – 25.11.2026

- **🎨 Krea-Atelier**
  - Eigenes Fenster `/atelier` mit allen Einstellungen von Krea 2, Galerie und A/B-Vergleich
  - Zeitplan beta, Text-Encoder und VAE frei wählbar
- **🔧 Nachbesserung: Atelier öffnet sich auch aus der exe**

### 10.26 – 25.11.2026

- **Gesetzbuch nummeriert, ähnliche Gesetze zusammenführen**
  - Gesetze tragen Nummern
  - Im Controllcenter markiert die KI ähnliche Gesetze; zusammengeführt wird nur nach Bestätigung
- **🔧 Nachbesserung: Geplante Aufgabe aus dem Wache-Fenster deaktivieren oder löschen**
- **🔧 Nachbesserung: Alarm-Einträge im Wache-Fenster löschen**

### 10.25 – 24.11.2026

- **Wache-Fenster**
  - Eigenes Fenster `/wache fenster`: Alarme mit Steckbrief und live geprüfter Signatur
  - Urteil per Klick, eigene Wache-KI mit Cloud-Modell
- **🔧 Nachbesserung: Zeichensperre für alle KIs**
- **🔧 Nachbesserung: Prompt-Schmied erkennt Widersprüche in der Ansicht**
- **🔧 Nachbesserung: Detail-Satz bei Ansicht von hinten**
- **🔧 Nachbesserung: ✨ Detail-Satz für Krea 2**
- **🔧 Nachbesserung: Aussehen auch mitten im Satz nicht doppelt**
- **🔧 Nachbesserung: Aussehen nicht doppelt im Bild-Prompt**
- **🔧 Nachbesserung: Inkling 2 spricht**
- **🔧 Nachbesserung: Motoren-TÜV**
- **🔧 Nachbesserung: Ansicht verrutscht nicht mehr bei Flaggen & Co**
- **🔧 Nachbesserung: Die Wache-KI recherchiert und bewertet selbst**
- **🔧 Nachbesserung: Ein Klick aufs Wache-Symbol öffnet das Wache-Fenster**

### 10.24 – 24.11.2026

- **Seiten selbst erlauben**
  - `/web erlauben <seite>` und `/web sperren <seite>` – nur von Hand, nicht durch die KI
- **🔧 Nachbesserung: Unbekanntes Zahlenformat fragt nach der Reserve**

### 10.23 – 24.11.2026

- **Krea 2 einstellen**
  - Im Controllcenter: CFG, fester Gegen-Prompt, Sampler, Verschiebung und Schritte für Krea 2

### 10.22 – 23.11.2026

- **Gesetzbuch**
  - Richtlinien des Nutzers für alle KIs, ganz oben in jeder Anleitung
  - Ändern nur im Controllcenter; die KI hilft auf Wunsch beim Formulieren
- **🔧 Nachbesserung: Seed-Feld mit Vorschau in der Charakter-Galerie**
- **🔧 Nachbesserung: Git-Prüfsumme als Abgleich markiert**
- **🔧 Nachbesserung: Gesundheit, Prompt-Vektoren, Startbremse**

### 10.21 – 23.11.2026

- **Wertungen des Nutzers und Toplist-KI**
  - Antworten lassen sich mit ➕ oder ➖ werten; die KI berücksichtigt das in den folgenden Antworten

### 10.20 – 23.11.2026

- **Prompt-Bibliothek für Krea 2**
  - Jeder Krea-Prompt kommt mit Modell, Seed, Bewertung und Vektor in eine Datenbank
  - Vor dem Malen bekommt die KI ähnliche bewährte Prompts; `/bild prompts` zeigt den Stand
- **🔧 Nachbesserung: Markieren im Terminal**

### 10.19 – 23.11.2026

- **Schreibschutz für Persönlichkeits-Dateien**
  - Persönlichkeits-Dateien ändert, verschiebt und löscht nur der Nutzer – auch nicht per Befehl

### 10.18 – 23.11.2026

- **Hugging Face im Controllcenter**
  - Modelle suchen, Dateien anhaken und mit Fortschritt laden; Verbindung erst nach Bestätigung
  - Jede Datei wird geprüft (SHA-256 bzw. Git-Prüfsumme), Pickle-Dateien werden nicht geladen
- **🔧 Nachbesserung: Anleitung und Charakter-Datei verhärtet**

### 10.17 – 23.11.2026

- **Controllcenter modern und sortiert**
  - Baum in Gruppen, Kacheln auf der Startseite, Auswahl als Karten
  - Eigenes Thema für Version und Updates

### 10.16 – 23.11.2026

- **Malen wie ein Malprogramm**
  - Die OfficeAI malt Kurven, Bögen, Sterne, Verläufe, gestrichelte Linien und mit Pinselarten
  - Nachbessern: radieren, verschieben, drehen, spiegeln, umfärben; für den Nutzer Sprühdose, Stern, Herz

### 10.15 – 22.11.2026

- **Anleitungen für die KI überarbeitet**
  - Cloud-Modelle bekommen eine schlanke Anleitung, Details passend zur Runde
  - `/kontext anleitung voll` stellt die volle Fassung wieder her
- **🔧 Nachbesserung: Bild- und Stimm-Regeln richten sich nach dem Geschlecht der Persönlichkeit**

### 10.14 – 22.11.2026

- **Charaktere per Zufall**
  - Die Charakter-Galerie erfindet Charaktere nach Wahl (Anzahl, Alter ab 18, Wünsche) samt Porträt

### 10.13 – 22.11.2026

- **Malen in Nemi Office**
  - Dritte App 🎨 Malen: Pinsel, Formen, Farbeimer, Text, Auswahl; PNG, JPEG, WebP, BMP
  - Die OfficeAI zeichnet selbst, schaut mit dem Seh-Modell hin und malt mit Krea 2 um
- **🔧 Nachbesserung: Werkzeugaufrufe in Auszeichnungsform werden ausgeführt**
- **🔧 Nachbesserung: Die KI im Controllcenter kennt alle Befehle und denkt mit**

### 10.12 – 22.11.2026

- **Feste Bildsperre**
  - Für jedes Bild und Video fest im Programm: alle Personen erwachsen, kein Gore, kein Krieg

### 10.11 – 22.11.2026

- **Stable Diffusion als Bild-Motor**
  - SDXL und SD 1.5 als ganzer Checkpoint, Wahl über `/bildmodel`
  - Lange Prompts in Stücken statt abgeschnitten; Gegen-Prompt, CFG und Stil-Vorlagen im Controllcenter
- **🔧 Nachbesserung: Kleidung bleibt an, Gesichts-Details am Ausschnitt geprüft, Verneinung im Kern**
- **🔧 Nachbesserung: Gegen-Prompt der KI, 1024×1024 und lange Charakter-Prompts für Stable Diffusion**

### 10.10 – 21.11.2026

- **Der Tresor**
  - Alle API-Schlüssel und das ChatGPT-Konto verschlüsselt im Tresor (AES-256-GCM, DPAPI)
  - Eintragen nur im Controllcenter; von außen veränderte Tresore werden verworfen

### 10.09 – 21.11.2026

- **Nemi Controllcenter**
  - Alle Einstellungen in einem Fenster `/control`: Befehle nach Thema, Favoriten, Gesundheit, System
  - KI-Kugel als Helfer: schlägt vor, der Nutzer bestätigt
  - `/update torch` holt den neuesten passenden PyTorch-Bau
- **🔧 Nachbesserung: Controllcenter öffnet nur ein Fenster und hat eine eigene Schriftgröße**

### 10.08 – 21.11.2026

- **Lernen aus Erfahrung**
  - Abläufe aufnehmen und abspielen (`/ablauf`)
  - Gedächtnissuche folgt Verknüpfungen und gewichtet Neues
  - Lern-LoRA für lokale Modelle (`/lernen`, Vorgabe aus)

### 10.07 – 21.11.2026

- **Befehle aufgeräumt**
  - Befehle in acht Themen; `/` zeigt zuerst die Themen, `/help <thema>` die Befehle eines Themas

### 10.06 – 21.11.2026

- **Die Kugel im neuen Look**
  - Schwebekugel mit rundem Gesicht im Leuchtring in der Farbe der Wache
  - Eingabefeld direkt an der Kugel, Antwort als Blase
- **🔧 Nachbesserung: Eingabefeld an der Kugel nicht mehr blockiert**

### 10.05 – 21.11.2026

- **Office: Markdown live und Bilder malen**
  - Markdown wird beim Tippen zu Format
  - Die OfficeAI malt Bilder ins Dokument; A4-Seiten wie im Druck
- **🔧 Nachbesserung: A4-Seiten wie im Druck und Markdown mit oder ohne Bilder**

### 10.04 – 21.11.2026

- **OfficeAI: die Kugel arbeitet selbst im Dokument**
  - Die OfficeAI ersetzt, formatiert, trägt ein und sortiert selbst im Dokument
  - Lila Zeiger zeigt jeden Schritt; alles mit Rückgängig, ESC hält an
- **🔧 Nachbesserung: Office-Antwort ohne alten „Übernehmen“-Satz**
- **🔧 Nachbesserung: OfficeAI kennt Datum und Uhrzeit**

### 10.03 – 21.11.2026

- **Nemi Office in Farbe**
  - Zellen färben, Schriftfarbe, Textmarker und Papierfarbe; bleibt in .ods, .xlsx, .docx, .odt und PDF erhalten

### 10.02 – 21.11.2026

- **Nemi Office: Schreiben und Tabelle**
  - `/office` mit ✍️ Schreiben (.md .docx .odt .rtf .txt .html, PDF) und 📊 Tabelle (.ods .xlsx .csv .tsv)
  - Formeln deutsch und englisch

### 10.01 – 20.11.2026

- **Prompt-Schmied, ESC hat Vorrang, sicherer Zeitplan**
  - Prompt-Schmied prüft Krea-Prompts vor dem Malen und lernt aus Bewertungen
  - ESC hält alles sofort an, nichts wird gelöscht
  - Zeitplan-Läufe nur mit lesenden Werkzeugen
- **🔧 Nachbesserung: ESC hat Vorrang vor allem**
- **🔧 Nachbesserung: Zeitplan nur mit sicheren Werkzeugen**
- **🔧 Nachbesserung: Regex aus fremden Daten gehärtet**

### 10.00 – 19.11.2026

- **Werke geschützt, Profil-Grenze, Zeitplan-Fenster, Kompass**
  - Bilder, Videos, Musik und Stimmen ändert und löscht nur der Nutzer
  - Zeitplan-Vorschläge öffnen ein Fenster mit Kalender, eingetragen wird erst per Klick
  - `/kompass an` zeigt alle Befehle neben dem Terminal

## Frühere Versionen

#### 9.x

- 9.99 (19.11.2026) – PyTorch über /update
- 9.98 (18.11.2026) – Krea 2 versteht mehr Modelle
- 9.97 (18.11.2026) – Coding frei: durcharbeiten
- 9.96 (18.11.2026) – CVE-Liste als Gefahrenwissen
- 9.95 (18.11.2026) – Kontext max und gepresster Gesprächsspeicher für llama.cpp
- 9.94 (18.11.2026) – Leichteres Terminal-Fenster
- 9.93 (18.11.2026) – Härtung nach der Gesamtprüfung
- 9.92 (17.11.2026) – Einfache /-Suche
- 9.91 (17.11.2026) – Datei-Scan im Rechtsklick-Menü
- 9.90 (17.11.2026) – Auto-Vollscan nach Zeitplan
- 9.89 (17.11.2026) – Schutzliste: einmal gesperrt, immer gesperrt
- 9.88 (17.11.2026) – KI-Modell in der Wache
- 9.87 (17.11.2026) – KI-Tracker in der Wache
- 9.86 (17.11.2026) – Netz-Zwang: nur https, lokal mit Codewort
- 9.85 (17.11.2026) – Schutzliste und offizielle KI-Anbieter
- 9.84 (17.11.2026) – Selbstentwurf der Persönlichkeit
- 9.83 (17.11.2026) – Archive entpacken, Chat-Exporte erinnern
- 9.82 (16.11.2026) – llama.cpp aktualisieren
- 9.81 (15.11.2026) – Eigener Bereich der KI
- 9.80 (15.11.2026) – Gesichts-Korrektur schaltbar
- 9.79 (15.11.2026) – Ein neues Gesicht finden
- 9.78 (15.11.2026) – Der Nutzer ändert den Kern selbst
- 9.77 (15.11.2026) – Vorprüfer für die Wache
- 9.76 (15.11.2026) – Setup findet NemiCLI wieder
- 9.75 (13.11.2026) – Das Gedächtnis sieht und hört
- 9.64 (12.11.2026) – Ein Wecker für die KI selbst
- 9.63 (11.11.2026) – Video aus Stable Diffusion
- 9.62 (11.11.2026) – Terminal mit Suche, Blöcken und Leuchten
- 9.50 (07.11.2026) – Bildgeschmack, Prompt-Bausteine, Serien-Prüfung, Gedächtnis-Zahlen
- 9.49 (07.11.2026) – Offene Liste für reine Abfragen, weniger falsche Stupser, ruhigere Kugel
- 9.48 (05.11.2026) – Einlese-Speicher mit 100k-Balken, nur noch die GPU rechnet
- 9.47 (04.11.2026) – Gedächtnis: genauere Suche, Pflege durch die Cloud-KI, Archiv
- 9.46 (02.11.2026) – Modell-Familien und LFM3 im eigenen Motor
- 9.34 (31.10.2026) – ⚖️ Große Modelle mit wenig Grafikspeicher
- 9.33 (30.10.2026) – 🎨 Viele Bild-Modelle und 🎞 Video mit Ton
- 9.32 (30.10.2026) – ✔️ Menüs auf einen Blick
- 9.31 (30.10.2026) – 🧍 Figur automatisch
- 9.30 (29.10.2026) – 🔮 Die Kugel lebt mehr, 🎮 Spiel-Begleiterin
- 9.29 (29.10.2026) – 🧩 Eigene Prozesse und eine Agenten-Schleife
- 9.28 (28.10.2026) – 📖 Angehängte Dateien ganz lesen
- 9.27 (28.10.2026) – 📎 Mehr Dateien reinziehen, 😊 Emojis nach Maß
- 9.26 (28.10.2026) – 🧬 Gedächtnis-Modell schlanker und klüger

#### 8.x

- 8.6 (18.10.2026) – Reiter im eigenen Terminal und der Reiter „🤖 KI“
- 8.5 (17.10.2026) – NemiCLI macht Musik
- 8.4 (17.10.2026) – Netz-Sperre – die Firewall für alles, was aus dem Internet kommt
- 8.3 (16.10.2026) – Fehlererkennung: NemiCLI erkennt selbst, wenn etwas schiefläuft
- 8.2 (16.10.2026) – Der GGUF-Motor schreibt schneller, braucht weniger VRAM und rechnet genauer
- 8.1 (16.10.2026) – TensorRT-RTX als Zusatz
- 8.0 (15.10.2026) – Die Kugel lebt

#### 7.x

- 7.9 (15.10.2026) – Die Wache bekommt Deep Learning – ein Folgen-Netz für Prozess-Ketten
- 7.1 (12.10.2026) – Python 3.14
- 7.0 (11.10.2026) – neue Startseite

#### 6.x

- 6.9 (11.10.2026) – Wache weckt nach Anzahl offener Alarme, Vollscan bis in die Partitionen, eigener LoRA-Motor für lokale Modelle
- 6.8 (09.10.2026) – Großes Paket für den GGUF-Motor: Qwen 3.5/3.6 MoE, Qwen3-Next, Mamba-2-Hybride, LFM2, Llama 4, spekulatives Dekodieren
- 6.7 (06.10.2026) – `/backup`: Teil- und Vollsicherung als Zip mit SHA-256
- 6.6 (06.10.2026) – Versionsnummer an den Stand angeglichen

#### 5.x

- 5.1 (20.09.2026) – Die Persönlichkeit bekommt ein Gesicht und steuert es selbst; Desktop-Kugel, Chatfenster und Symbol auf Qt
- 5.0 (19.09.2026) – Arbeitsbereich ohne Rückfrage, Schlüssel auf Zeit, die Wache lernt „bekannt“, Spiele im Browser
