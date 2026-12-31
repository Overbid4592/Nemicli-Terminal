# 📅 Änderungen – NemiCLI

Kurzfassung je Version, neueste zuerst. Die ausführlichen Einträge stehen in der Git-Historie dieses
Repositorys. Überblick: [README](README.md) · Beschreibung: [Handbuch](docs/Handbuch.md).

## Thema suchen

Welche Version hat etwas geändert? Nummer merken, dann mit `Strg+F` suchen.

| Thema | Versionen |
|---|---|
| 🔮 Kugel | 11.91 · 11.90 · 11.89 · 11.68 · 11.47 · 11.42 · 11.41 · 11.40 · 11.39 · 11.36 · 11.35 · 11.29 · 11.25 · 11.23 · 11.17 · 11.05 |
| 🎨 Bilder | 11.89 · 11.87 · 11.85 · 11.75 · 11.74 · 11.71 · 11.70 · 11.66 · 11.65 · 11.60 · 11.59 · 11.58 · 11.57 · 11.55 · 11.50 · 11.48 · 11.40 |
| 🛡 Wache und Scans | 11.96 · 11.95 · 11.94 · 11.90 · 11.85 · 11.75 · 11.63 · 11.45 · 11.42 · 11.36 · 11.34 · 11.33 · 11.32 · 11.17 · 11.14 · 11.13 · 11.11 · 11.09 |
| 🔒 Schutz und Freigaben | 11.91 · 11.69 · 11.68 · 11.65 · 11.64 · 11.62 · 11.61 · 11.46 · 11.41 · 11.39 · 11.38 · 11.35 · 11.33 · 11.24 · 11.21 |
| 🚀 Lokale Modelle | 11.93 · 11.92 · 11.86 · 11.85 · 11.78 · 11.77 · 11.74 · 11.56 · 11.34 · 11.33 · 11.30 · 11.20 · 11.19 |
| 🧠 Gedächtnis | 11.88 · 11.87 · 11.85 · 11.76 · 11.38 · 11.33 · 11.24 · 11.21 · 11.05 |
| 🎭 Charaktere | 11.75 · 11.73 · 11.72 · 11.71 · 11.54 · 11.49 · 11.43 |
| 🖥 Terminal und Bedienung | 11.99 · 11.98 · 11.93 · 11.92 · 11.91 · 11.90 · 11.87 · 11.85 · 11.68 · 11.67 · 11.63 · 11.61 · 11.54 · 11.53 · 11.52 · 11.51 · 11.50 · 11.49 · 11.48 · 11.47 · 11.44 · 11.43 |
| 🔧 Werkzeuge und Helfer | 11.97 · 11.88 · 11.87 · 11.86 · 11.85 · 11.56 · 11.41 · 11.34 · 11.33 · 11.22 · 11.15 · 11.13 · 11.08 |
| 🖇 Office und Chrome | 11.85 · 11.84 · 11.83 · 11.82 · 11.81 · 11.80 · 11.79 · 11.35 · 11.33 · 11.16 · 11.05 · 11.00 |

## Versionen

### 11.99 – 31.12.2026: Erster Vollscan nach der Installation, Anbieter-Liste vollständig

- **☁ Alle Anbieter in der Liste:** „Cloud-Anbieter hinzufügen“ zeigt jetzt auch Anbieter, für die schon ein Schlüssel da ist, zum Beispiel Ollama Cloud. Sie stehen oben mit ✅, und die Suche findet sie.
- **Schlüssel ersetzen:** Bei einem eingerichteten Anbieter lässt sich dort ein Modell wählen oder ein anderer API-Key eintragen.
- **Erster Start:** Ist schon ein Schlüssel vorhanden, steht dieser Anbieter in `/model` ganz oben.
- **🛡 Erster Vollscan:** Nach einer Neuinstallation macht die Wache einmalig einen Vollscan, sobald Einrichten fertig ist. Erst danach beginnen die Schnellscans, damit sie den PC schon kennt.
- **Rücksicht beim Malen:** Entsteht ein Bild, pausiert ein laufender Scan und läuft danach von selbst weiter. Beim Spielen läuft er mit niedriger Priorität weiter.

### 11.98 – 31.12.2026: Deinstallieren, Apps und PATH

- **🧹 Echter Deinstallierer:** Entfernt Programm, venv, Autostart, Rechtsklick-Menü, Verknüpfungen, PATH, Sandbox und Temp-Dateien, dazu Einträge eines NemiCLI, das von Hand gelöscht wurde.
- **Auswahl:** „Private Daten behalten?“ (Chats, Bilder, Persönlichkeiten, Einstellungen, API-Schlüssel) und „KI-Modelle behalten?“ sind vorgewählt. Vor dem Löschen fragt er noch einmal nach.
- **Fremdes bleibt:** Gelöscht wird nach festen Listen. Andere Dateien im Ordner bleiben stehen und werden genannt.
- **Eintrag unter „Apps“:** NemiCLI steht in den Windows-Einstellungen mit Version und Größe und lässt sich dort deinstallieren.
- **Start im Terminal:** Das Setup trägt NemiCLI auf Wunsch in den PATH ein; danach startet es in jedem neuen Terminal mit `nemicli`.

### 11.97 – 31.12.2026: Nemi-Doktor

- **🩺 Nemi-Doktor:** Zwei kleine lernende Modelle merken, wenn NemiCLI sich anders verhält als sonst. Der Stand steht im Controllcenter unter „Gesundheit“ und in der Selbstdiagnose der KI.
- **Werte-Doktor:** Vergleicht jede Minute Speicher, Fehler, Startzeit und Schreibtempo mit früheren Starts und nennt den auffälligen Wert.
- **Ablauf-Doktor:** Kennt die übliche Reihenfolge der Schritte und meldet zum Beispiel, wenn das Laden eines Modells nicht zum Ende kommt.
- **Lernt erst, urteilt dann:** Ab 5 Starts, 600 Minuten und 3 Tagen, nach einem Update nach einer weiteren Stunde. Er ändert nichts und speichert nur Zahlen und Schrittnamen auf dem PC. Ein Knopf schaltet ihn ab.
- **Gesundheit im schmalen Fenster:** Die Knöpfe brechen um, statt abgeschnitten zu werden.

### 11.96 – 31.12.2026: 21 Agent-Wächter

- **Agent-Wächter:** 21 kleine lernende Modelle in sieben Bereichen. Je Bereich stimmen drei verschiedener Bauart ab. Die KI sieht das Ergebnis am Alarm als Hinweis, einen eigenen Alarm gibt es nicht. Schalter im Wache-Fenster unter „Schutz“.
- **Lernen wartet beim Spielen:** Läuft ein Spiel im Vordergrund, lernt die Wache nicht von selbst. Die Modelle für Abläufe lernen nacheinander statt gleichzeitig.
- **Nachbilder genauer:** Völlig gleiche Ereignisse gelten nicht mehr wegen eines Rundungsrests als auffällig.
- **Wache-Fenster:** Die Balken der letzten Tage bleiben beim Öffnen in ihrer Karte, und eine leere Alarmliste meldet sich nur einmal.
- **Fenster öffnen dunkel:** Die Zeichenfläche startet in der Farbe des Fensters statt in Weiß.

### 11.95 – 31.12.2026: Die Wache scannt von selbst

- **Scannen in Abständen:** Schnellscan alle 6 Stunden, Vollscan alle 7 Tage, ohne Zutun. Nie während eines Spiels; der Vollscan wartet auf eine Pause am PC, höchstens zwei Tage. Ein eigener Zeitplan geht beim Vollscan vor. Schalter im Wache-Fenster unter „Schutz“.
- **Symbol zeigt den Scan:** Läuft einer, dreht sich im Schild neben der Uhr ein Radarstrahl. Der Hinweistext nennt den Fortschritt.
- **Scans per Rechtsklick:** Voll- und Schnellscan am Schild starten, pausieren, fortsetzen und anhalten.
- **🔎 Jetzt überprüfen:** Ein Klick am Schild legt alle offenen und unklaren Alarme der KI vor. Das Ergebnis erzählt sie im nächsten offenen Chat, auch wenn die Prüfung scheiterte.

### 11.94 – 31.12.2026: Der Wächter arbeitet selbstständiger

- **Belege selbst sammeln:** Vor jedem Weckruf prüft die Wache, ob die Datei noch dieselbe ist, wer sie gestartet hat, ob sie noch läuft und wie dieselbe Datei früher beurteilt wurde.
- **Unklares nachprüfen:** Bleibt ein Alarm unklar, sucht die Wache alle 30 Minuten nach neuen Belegen und legt ihn der KI dann noch einmal vor, höchstens zweimal. Schalter im Wache-Fenster unter „Schutz“.
- **Vergleich mit der Installation:** Liegt eine NemiCLI-exe an einem anderen Ort, erkennt die Wache, ob sie bytegleich mit der installierten ist.
- **Signierter Nachweis für Bauproben:** `bauprobe.py` legt neben eine Testkopie einen Nachweis. Die Wache prüft Zertifikat, exe, Programmordner, Ort und Frist; die KI kann die Echtheit damit bestätigen.
- **Unverändert:** Kein Alarm wird unterdrückt, das Urteil fällen weiter die KI oder du.

### 11.93 – 30.12.2026: Einrichten mit einem Klick

- **Neue Seite 🧭 Einrichten im Controllcenter:** Sechs Schritte zeigen, was da ist und was fehlt: Python und venv, PyTorch, Pakete, KI zum Reden, Modelle, Persönlichkeit.
- **Alles Empfohlene einrichten:** Ein Knopf holt alles Fehlende nacheinander. Größen und Lizenzen stehen vorher da, bestätigt wird einmal. Anhalten geht jederzeit, angefangene Modelle laden später dort weiter.
- **PyTorch ohne Befehle:** Es installiert sich jetzt selbst, passend zur Grafikkarte, und wird danach geprüft. „Von Hand“ öffnet weiter das venv-Fenster.
- **Fortschritt berichtigt:** Beim Laden von PyTorch und Paketen blieb die Anzeige fast stehen, obwohl der Download lief.
- **Neue Installation:** Fehlt das venv, öffnet sich die Seite beim ersten Start einmal von selbst. `/einrichten` führt immer dorthin, `/einrichten terminal` zum bisherigen Ablauf.

### 11.92 – 30.12.2026: Freihändig reden mit /voice call

- **Gespräch wie am Telefon:** Im Controllcenter unter „Stimme & Musik“ auf 📞 Gespräch klicken oder `/voice call` eingeben und losreden. Eine kurze Pause schließt den Satz ab, die Persönlichkeit antwortet mit ihrer Stimme und hört danach wieder zu.
- **Auflegen:** Esc unterbricht die Antwort, noch einmal Esc, „auflegen“ oder „tschüss“ beendet das Gespräch. Nach 10 Minuten Stille endet es von selbst.
- **Grüner Punkt auf dem Desktop:** Er blinkt, solange das Mikrofon offen ist, und bleibt dunkelgrün, während die Persönlichkeit denkt oder spricht. Zu sehen im eigenen NemiCLI-Fenster.
- **Nur auf diesem PC:** Whisper large-v3-turbo wandelt die Sprache lokal in Text um, die Aufnahme wird nicht gespeichert. Das Modell (1,6 GB) lädt ein Knopf im Controllcenter oder `/einrichten modelle`.
- **Sicher:** Nur der Nutzer startet ein Gespräch, und Rückfragen beantwortet nie das Mikrofon.

### 11.91 – 30.12.2026: Installations-Assistent und schlankere exe

- **Installations-Assistent:** So heißt jetzt der Helfer hinter `/einrichten`. Er führt mit festen Menüs durch alles Nötige, auf Wunsch übernimmt Gemma 4 das Gespräch.
- **Schlankere exe:** Ungenutzte Qt-Teile (rund 46 MB) und toter Code sind raus.
- **Keine Hänger bei langen Texten:** Suchmuster, die sich an ungewöhnlichen Texten festrechnen konnten, antworten jetzt in Millisekunden.
- **Freistellen bleibt heil:** Ein zu neues numpy konnte `/kugel malen` lahmlegen. `/update` nimmt Neues erst, wenn alle Pakete damit klarkommen, die Meldung nennt den echten Grund, und der Selbsttest prüft es mit.
- **Schutz verbessert:** Inhalte aus dem Netz lösen die Netz-Sperre auch über Befehle, Sandbox und Hintergrund-Aufgaben aus. Die git-Prüfung erkennt abgekürzte Schalter.
- **Cloud-Modelle ohne Ruckler:** Die Bibliothek des Anbieters lädt im Hintergrund, die Oberfläche läuft weiter.

### 11.90 – 30.12.2026: Kugel und Terminal laufen flüssig

- **Kugel ohne Ruckeln:** Die Wache las alle drei Sekunden jeden laufenden Prozess komplett neu und hielt dabei das Zeichnen der Kugel auf. Im Messaufbau stieg die Bildrate von 15 auf 30 Bilder je Sekunde, der längste Hänger sank von 308 auf 36 ms.
- **Sparsamere Wache:** Alle Prozesse kommen aus einer einzigen Windows-Abfrage, Pfad und Befehl werden einmal je Prozess gelesen. Die beiden Prozess-Sensoren brauchen statt rund 30 % noch 0,6 % eines Kerns und überwachen dasselbe.
- **Genauer Takt:** Kugel, Randleiste, Office-Kugel und Terminal nutzen den genauen Zeitgeber von Windows.
- **Schnelleres Terminal:** Farben und Text werden in einem Schritt eingelesen statt Zeichen für Zeichen, bei großen Fenstern etwa fünfmal so schnell.
- **Größeres Terminal-Fenster:** Die Schrift hat als Vorgabe 16 px (12 Punkt), das Fenster wächst mit. Eine eigene Wahl bleibt.

### 11.89 – 29.12.2026: Guthaben hält, was es sagt

- **0 oder aus heißt kein Bild:** War das Guthaben ausgeschaltet, durfte die Persönlichkeit im freien Moment trotzdem malen. Jetzt entsteht ohne Guthaben kein Bild mehr von sich aus.
- **0 bleibt 0:** Setzt der Nutzer die Zahl auf 0, ist es ausgeschaltet und füllt sich nicht am nächsten Tag wieder auf. Eine neue Zahl schaltet es wieder ein.
- **11 GB frei statt 5 GB:** So viel Grafikspeicher muss frei sein, bevor sie von sich aus malt. Der Wert steht im Controllcenter unter Guthaben, bei kleineren Karten reichen drei Viertel ihres Speichers.
- **Spiel startet, Serie endet:** Guthaben und fremde Programme werden vor jedem Bild einer Serie geprüft.
- **Freier Moment:** Dort stellt sie sich keinen eigenen Wecker mehr, und auf der Bühne redet sie von sich aus nur.

### 11.88 – 29.12.2026: Das Wissensnetz ist gefüllt

- **213 Notizen von Anfang an:** Bildprompts für Licht, Kamera, Stile und Motive, Tipps zu den Werkzeugen, Lösungen für häufige Probleme und Anleitungen für NemiCLI, Windows, Programmieren, Tabellen und Briefe. NemiCLI legt sie nach dem Start von selbst ins Netz.
- **Eigenes bleibt:** Notizen des Nutzers und der KIs werden dabei nicht verändert. Gelöschte mitgelieferte Notizen kommen nicht wieder.
- **Sternenkarte:** Sie passt sich ins Fenster ein, bis selbst gezoomt oder geschoben wird, und zeigt bis zu 600 Notizen statt 220.

### 11.87 – 29.12.2026: Wissensnetz und mitdenkende Startseite

- **Wissensnetz:** Notizen, die der Nutzer und alle KIs gemeinsam benutzen: Bildprompts, Werkzeuge, Lösungen, Anleitungen. Ähnliches verbindet sich von selbst, und was zusammen gebraucht wird, hängt fester zusammen. Zu einer Nachricht legt NemiCLI die passenden Notizen dazu, bei jedem Modell gleich.
- **Sternenkarte:** Im Controllcenter unter Chat & KI → Wissensnetz ist jede Notiz ein Stern. Dort lässt sich lesen, schreiben, suchen und löschen, ein Klick schaltet das Netz für alle KIs aus.
- **Was nie hineinkommt:** Namen und Beschreibungen von Charakteren, Persönliches, Schlüssel und Passwörter. Lässt sich eine Notiz nicht prüfen, bleibt sie draußen. Notizen des Nutzers ändert keine KI.
- **Gelobte Bilder:** Bekommt ein Krea-Bild Lob, wandern Licht, Kamera, Aufbau und Umgebung seines Prompts ins Netz, nie die Figur.
- **Startseite im Controllcenter:** Oben steht, ob alles in Ordnung ist oder was zu tun ist, mit dem passenden Knopf daneben. Der Schnellzugriff lernt, was oft benutzt wird, und die Kacheln zeigen lebende Werte wie den freien Grafikspeicher.
- **Suche im Controllcenter:** Sie findet auch bei Tippfehlern und halb getippten Wörtern das Richtige.

### 11.86 – 29.12.2026: Wissenskarten zum Testen

- **Wissenskarten:** NemiCLI sucht zu einer Nachricht selbst die passenden Werkzeuge und Befehle heraus und legt der KI kurze Karten dazu: wofür, Felder, Beispiel, was dazu passt. Schlägt ein Werkzeug fehl, kommt seine Karte. Das gilt für jedes Modell gleich.
- **Schalter:** Die Karten sind ein Test und stehen auf aus. Einschalten geht mit einem Klick: im Controllcenter unter Chat & KI → Wissenskarten oder in den Einstellungen des Fensters. Dort steht auch, welche Karten zuletzt dazukamen.
- **Leere Antworten:** Schickte ein Modell mitten in einer Aufgabe eine leere Antwort, war die Runde zu Ende. Jetzt bittet NemiCLI die KI bis zu zweimal, weiterzumachen.
- **Meldungen und Spiele:** Fehler beim eigenen Bereich, bei Backups und beim Auspacken stehen jetzt als verständlicher Satz da. Der Spiele-Server lehnt einen falschen Zugang sauber ab, statt manchmal die Verbindung abzubrechen.

### 11.85 – 29.12.2026: Große Durchsicht, AMD und Intel erkannt

- **Ordnerwache:** Wurde das erste Einlesen eines Ordners unterbrochen, galten seine Dateien danach als neu und kamen in die Quarantäne. Jetzt zählt nur ein vollständig eingelesener Ordner. Ungültige Zeichen in Dateinamen halten die Wache nicht mehr an.
- **Gespräch und Chats:** Ein Stopp im Fenster behält die halbe Antwort, und eine abgebrochene Runde wird gespeichert. Eine beschädigte Chat-Datenbank hält den Start nicht mehr auf. Getipptes bleibt beim Wechsel zwischen Hell und Dunkel stehen.
- **Dateien und Sicherungen:** Gelöschtes verlässt seinen Platz erst, wenn es vollständig im Papierkorb liegt. Umzug und Sicherungen nehmen die Assistenz mit, die Unterlagen bleiben verschlüsselt.
- **Nemi Office:** Eine Mahnung landet bei der richtigen Rechnung statt doppelt zu zählen, ein Guthaben zählt nicht mehr als Schuld. Beim Speichern gehen offene Zellen und Bilder nicht mehr verloren.
- **Bilder, LoRA und Gedächtnis:** Scheitert das Nachmalen des Gesichts, bleibt das Bild. Eine fertige LoRA bleibt auch bei Fehlern danach gültig, Krea Raw malt mit eigenen Werten. Kurze Notizen sind wieder über die Suche zu finden.
- **AMD und Intel:** Grafikkarten beider Hersteller werden erkannt, lokale Modelle laufen dort über llama.cpp. Bilder rechnet dort der Prozessor. Auf echten Karten ist das noch nicht getestet.

### 11.84 – 28.12.2026: Gleiche Beträge fallen auf

- **Hinweis in der Liste:** Haben zwei Einträge desselben Absenders denselben Betrag, steht „Bitte prüfen: gleicher Betrag wie bei 1.1“ jetzt auch in der Excel-Liste und der Datenbank. Bisher wusste es nur die KI.
- **Weniger „unklar“:** Seiten ohne Betrag, die schon fest zu einem Eintrag gehören, gelten nicht mehr als unklar. Ein unlesbarer Betrag wird weiter gemeldet.
- **IDs für alles:** Die KI behandelt die Nummern als Einträge, egal ob Rechnung, Vertrag oder etwas anderes.

### 11.83 – 28.12.2026: Feste IDs, Excel und Datenbank verbunden

- **Zwei Rechnungen, zwei Einträge:** Mehrere Rechnungen eines Absenders zählten nur einmal, wenn eine Nummer fehlte. Die Summe war dann zu niedrig. Jetzt zählt jede, und bei Zweifeln steht „Bitte prüfen“ dabei.
- **Feste IDs:** Jeder Eintrag bekommt eine Nummer, zum Beispiel 2.1, und behält sie für immer. In der Excel-Liste hat jede ID ein eigenes Blatt.
- **Abgleich:** Notiz, Adresse und Bankdaten lassen sich in der Excel-Liste oder in der Datenbank ändern. Mit der nächsten Nachricht an die Assistenz steht es in beiden. Wurde beides geändert, bleiben beide Angaben erhalten.
- **Notiz und „Bearbeitet am“:** Die Assistenz schreibt auf Wunsch eine Notiz zu einer Rechnung. Das Datum setzt das Programm.
- **Zusammenlegen nur auf Ansage:** Zwei verschiedene Rechnungen fasst die KI nur zusammen, wenn der Nutzer es sagt.
- **Zuverlässiger mit vielen Modellen:** Aufrufe im eingebauten Format eines Cloud-Modells gehen nicht mehr verloren, und die KI sieht nur noch den neuesten Stand.

### 11.82 – 28.12.2026: Ratenpläne zählen nur einmal

- **Mehrere Seiten, eine Forderung:** Einzeln fotografierte Seiten eines Ratenplans zählten mehrfach, wenn Name oder Nummer darauf verschieden standen. Gleicher Gläubiger und gleicher offener Betrag ergeben jetzt einen Eintrag. Vorhandene Listen berichtigen sich mit der nächsten Nachricht an die Assistenz.

### 11.81 – 28.12.2026: Assistenz mit Ordnern, Verlauf und Kopierknopf

- **Ordner mitgeben:** Ein ganzer Ordner lässt sich in das Gespräch ziehen oder über 📎 wählen. Die Assistenz schaut selbst hinein, liest und holt sich Fotos. Sie ändert dort nichts, zu sehen ist nur der Ordnername. Dateien mit Passwörtern und Schlüsseln bleiben gesperrt.
- **Verlauf:** Links stehen alle Gespräche, ein Klick setzt eines fort. Die Assistenz erinnert sich an deutlich längere Gespräche und kann in früheren nachlesen.
- **💾 Sichern:** Ein Gespräch als PDF zum Nachlesen oder als MD zur Fehlersuche speichern, auf Wunsch mit verdeckten privaten Angaben. Diese Dateien sind nicht verschlüsselt.
- **Zum Kopieren:** Kontodaten, Nummern, Adressen und fertige Texte stehen in einem Rahmen. Der Knopf daneben kopiert genau dessen Inhalt.
- **Nichts zählt doppelt:** Steht ein Gläubiger mal abgekürzt und mal ausgeschrieben in den Briefen, wird daraus ein Eintrag. Vorhandene Listen berichtigen sich mit der nächsten Nachricht. Technische Zeichen wie `<tool_call>` erscheinen nicht mehr im Gespräch.
- **Datenbank:** Die Spalten sind beim Öffnen so breit wie ihr Inhalt.

### 11.80 – 28.12.2026: Assistenz in Nemi Office

- **Aufgabe geben:** Auf der Office-Startseite nimmt die aktive Persönlichkeit als Assistentin oder Assistent ganze Aufgaben an, auch mit Fotos und Dateien. Sie arbeitet selbstständig weiter, auch bei geschlossenem Fenster, und zeigt nur ihre Schritte.
- **Alle Bereiche und Internet:** Sie schreibt Texte, legt Tabellen und Datenbanken an, malt, trägt Termine ein und schaut im Internet nach. Die Ergebnisse stehen als Knöpfe im Gespräch.
- **Bisherige Aufgaben:** Die Startseite zeigt laufende und fertige Aufgaben. Ein Klick öffnet, was gemacht wurde, dort geht das Gespräch weiter.
- **Schutz:** Sie löscht, verschickt und überweist nichts und überschreibt keine fremden oder geänderten Dateien. Suchen mit Kontodaten, E-Mail-Adressen oder Angaben aus gelesenen Briefen werden gesperrt.
- **Ersetzt „Unterlagen“:** Briefe und Rechnungen liest und ordnet jetzt die Assistenz. Excel-Liste und Datenbank entstehen von selbst.
- **Kein Notfall-Code mehr:** Gespräche und Fotos bleiben verschlüsselt und öffnen sich nur mit dem Windows-Konto. Nach einer Neuinstallation von Windows sind sie nicht mehr lesbar; die fertigen Dateien schon.

### 11.79 – 28.12.2026: Meine Unterlagen in Nemi Office

- **Neuer Bereich 🗂 Unterlagen:** Fotos von Briefen, Rechnungen und Überweisungen hineinziehen. Ein Cloud-Modell mit Bildverständnis liest und ordnet sie ein, daneben läuft ein eigenes Gespräch.
- **Übersicht:** Zeigt, was schon bezahlt ist, was offen bleibt und wann die nächste Rate kommt. Gerechnet wird im Programm, nicht von der KI.
- **Geschützt:** Fotos, Angaben und Gespräch liegen verschlüsselt auf dem PC. Das Windows-Konto öffnet sie ohne Passwort, nach einer Neuinstallation hilft ein Notfall-Code. Zum Lesen gehen Fotos erst nach Zustimmung an den Anbieter des Modells.
- **Adresse und Bankverbindung:** Jede IBAN wird mit ihrer Prüfziffer geprüft, ein geändertes Konto fällt auf.
- **Excel-Liste und Datenbank:** Auf Wunsch entstehen beide aus den Unterlagen und bleiben von selbst aktuell. Diese zwei Dateien sind nicht verschlüsselt.
- **Spaltenbreiten:** Excel-Dateien behalten sie beim Speichern und Öffnen.

### 11.78 – 28.12.2026: Neutrino-2 mit vollem Kontext

- **Bilder im Verlauf:** Neutrino-2 liest nur Text und brach bei Gesprächen mit Bildern mit „Error code: 400“ ab. Es bekommt jetzt einen Hinweis statt des Bildes; andere Modelle sehen die Bilder weiter.
- **Voller Kontext:** 131.072 statt 65.536 Token. Der gepackte Gesprächsspeicher braucht dafür weniger Grafikspeicher als vorher.
- **Platz auf der Grafikkarte:** Auch der Bildbeschreiber und `/einlesen` bekommen ihn frei, wenn Neutrino-2 läuft. Es startet ab 10 GB freiem Grafikspeicher.

### 11.77 – 28.12.2026: Neutrino-2 als Testmodell

- **Neu unter `/model`:** Neutrino-2 (Fermion Research) läuft lokal über das Programm `fermion-research`. Es steht dort, sobald es eingerichtet ist, und startet mit der ersten Frage.
- **Einrichten:** `neutrino-2-server.weights` und ein `venv` mit `fermion-research` gehören nach `KI-Modelle/KI-Chat/Chatmodell/Neutrino-2/`, oder `neutrino_ordner` in der Config zeigt auf einen anderen Ordner.
- **Bilder:** Vor jedem Bild macht es die Grafikkarte frei und startet mit der nächsten Frage neu.
- **Zu wenig Grafikspeicher:** Unter 9 GB frei startet es nicht und nennt den Grund.
- **Datenschutz:** Es ist nur auf diesem PC erreichbar und bekommt keine API-Schlüssel.

### 11.76 – 27.12.2026: /einlesen startet sofort

- **Kein falsches „gerade wird gemalt“ mehr:** `/einlesen` wartete nach jedem Bild noch drei Minuten. Jetzt wartet es nur, solange wirklich ein Bild entsteht, und startet gleich danach von selbst.
- **Immer da:** `/einlesen` geht im Terminal auch dann, wenn es kein Favorit ist.
- **Lokales Sprachmodell:** Belegt es den Grafikspeicher, geht es für das Einlesen kurz in den Arbeitsspeicher.
- **Ebenso behoben:** `/bild prompts einlesen` und das Einlesen beim Entpacken.

### 11.75 – 27.12.2026: Nichts doppelt im Bild

- **Bilder:** Beschreibt die KI etwas noch einmal, das schon im Kern oder im Outfit steht (z. B. ein Tattoo), sagt NemiCLI es ihr nach dem Bild. Das gilt für alle Charaktere, auch wenn der Prompt-Schmied aus ist.
- **Bildserie:** Fehlt ein Bild, steht der Grund jetzt vorne in der Meldung und wird nicht mehr abgeschnitten.
- **Charakter-Entwurf:** Outfits, Posen und Stil gehen nicht mehr still verloren. Die KI erfährt, was noch einzutragen ist.
- **Flüssiger:** Der Chat bleibt beim ersten Werkzeug-Aufruf nicht mehr kurz stehen, und die Wache liest beim Wecken im Hintergrund.
- **Gemeinsame Erlebnisse:** Ganz neue Einträge werden nicht mehr übersehen.

### 11.74 – 27.12.2026: Krea 2 ohne TensorRT

- **TensorRT ausgebaut:** Krea 2 malt nur noch mit dem eigenen Motor. Im Alltag ist das schneller und braucht deutlich weniger Arbeitsspeicher. Bild-Einstellungen bleiben, wie sie sind.
- **Lokale Chat-Modelle:** Auch dort liest nur noch der eigene Motor. Der Ordner `Models/TensorRT-RTX` wird nicht mehr benutzt und kann von Hand gelöscht werden.
- **ESC in einer Serie:** Wird beim Nachmalen des Gesichts abgebrochen, bleibt das fertige Bild in der Liste.
- **Detail-Satz:** Endet ein Prompt ohne Satzzeichen, wird er jetzt sauber vom Detail-Satz getrennt.

### 11.73 – 27.12.2026: „Im Chat“ beginnt ohne Charakter

- **Frischer Chat:** Ein Klick auf „💬 Im Chat“ öffnet im Terminal einen normalen, leeren Chat ohne Charakter und ohne Persönlichkeit. Der Nutzer schreibt zuerst, die feste Startnachricht ist weg. Auch als `/charakter chat`.
- **Die KI weiß Bescheid:** Eine Anweisung im Hintergrund sagt ihr, dass sie liebevoll ist, Emojis nutzt und sich merkt, wie der Nutzer sie haben möchte.
- **Charakter auf Zuruf:** Erst wenn der Nutzer es sagt, legt sie aus dem Gespräch einen neuen Charakter vor. Vorhandene Charaktere bleiben unberührt.
- **Gespräch geht weiter:** Nach „Einfügen“ ist die KI dieser Charakter und der Chat läuft ohne Wechsel weiter.
- **Später weitermachen:** Ein angefangener Chat lässt sich beim nächsten Klick fortsetzen oder neu beginnen.

### 11.72 – 27.12.2026: „Im Chat“ im Charakter-Fenster

- **Neue Karte „💬 Im Chat“:** Sie steht im Charakter-Fenster neben „➕ Neu“. Ein Klick startet im Terminal das Gespräch, in dem der Charakter wächst.
- **Neu oder weiter:** Ist NemiCLI selbst aktiv, geht es um einen neuen Charakter. Ist ein eigener Charakter aktiv, wird dieser weiterentwickelt.
- **Nichts geht verloren:** Arbeitet die KI gerade, sagt das Fenster Bescheid. Angefangener Text in der Eingabe bleibt stehen.

### 11.71 – 27.12.2026: Zusammen wachsen

- **Charakter im Gespräch entwickeln:** Der Nutzer sagt, was er mag, und probiert mit der KI herum. Hat sich etwas gefestigt, schreibt sie den Charakter vor und zeigt alt und neu nebeneinander.
- **Einfügen nur mit Klick:** Unter dem Entwurf stehen vier Tasten: Einfügen, Noch etwas ändern, Erst ein Probebild malen, Verwerfen. Eingetragen wird genau das Gezeigte, in jedem Modus nur mit dem Klick des Nutzers.
- **Zurück möglich:** Der alte Stand wird vorher gesichert. Auf Wunsch legt die KI ihn wieder zum Einfügen vor.
- **Wo:** Terminal, GUI, Bühne, Browser und Chrome-Leiste. Beim Chat in der Kugel erscheinen die Tasten im Terminal.
- **Bildgrößen für Krea 2:** Die KI wählt aus sechs Größen passend zum Ausschnitt. Stehende Ganzkörperbilder bekommen ein hohes Format und eine Kamera auf Hüfthöhe, damit die Beine nicht gestaucht wirken.

### 11.70 – 26.12.2026: Krea 2 malt mit TensorRT schneller

- **Kein Schreiben nach jedem Bild:** Die übersetzten TensorRT-Kerne (mehrere Gigabyte) kamen nach jedem Bild und jeder Gesichts-Nachbesserung neu auf die Platte. Jetzt bleiben sie im Arbeitsspeicher und werden einmal beim Entladen gesichert. Serien laufen spürbar schneller, die Bilder bleiben gleich.
- **Nur bei Neuem:** Ist nichts dazugekommen, wird auch beim Entladen nichts geschrieben. Das schont die SSD.
- **Unlesbarer Zwischenspeicher:** Eine beschädigte Datei wird beim nächsten Sichern ersetzt.

### 11.69 – 26.12.2026: Gesetzbuch erinnert nach einem Verstoß

- **Deutliche Erinnerung:** Benutzt eine KI ein Emoji, das ein Gesetz verbietet, steht bei der nächsten Nachricht im Terminal-Chat dabei, welches Gesetz sie gebrochen hat. Gilt für jede Persönlichkeit und jedes Modell; aus der Antwort wird nichts gefiltert.
- **Checkliste im Chat:** Schreibt eine KI die Gesetze als Liste in die Antwort, obwohl ein Gesetz das verbietet, wird sie genauso erinnert.
- **Stilles Prüfen:** Der Prüfauftrag am Ende jeder Anleitung verlangt jetzt, nur im Denken zu prüfen und nichts davon in die Antwort zu schreiben.

### 11.68 – 26.12.2026: Kugel-Chat aufgeräumt, Kopien lesbar

- **Blasen bleiben im Fenster:** Ein zu breiter Eintrag im Chat der Kugel schob eigene Nachrichten rechts aus dem Bild. Jeder Eintrag hat jetzt eine Höchstbreite.
- **Farben wie im Terminal:** Eigene Nachrichten sind grau, Antworten der KI lavendel. Mehrere Nachrichten hintereinander rücken zusammen, Name und Profilbild stehen nur einmal da.
- **Todo-Kasten vollständig:** Lange Überschriften brechen um, und keine Zeile fällt mehr weg.
- **NemiCLI-Kopien ansehen:** Quelltext und `SHA256SUMS.txt` anderer Kopien und Bautests darf die KI lesen und so Prüfsummen vergleichen. Ändern bleibt gesperrt; Schlüssel, Einstellungen, Profile und Modelle bleiben zu.

### 11.67 – 26.12.2026: Gespräch und Technik auf einen Blick

- **Nachrichten hinterlegt:** Im Terminal liegen eigene Nachrichten auf Grau und Antworten der KI auf gedämpftem Lavendel, bei NemiCLI ohne Persönlichkeit und im Coding-Assistenten auf Blaugrau.
- **Technik bleibt schlicht:** Befehle, Werkzeuge und Meldungen haben keinen Hintergrund. Fläche heißt Gespräch, keine Fläche heißt Technik.
- **Verlauf rollt ganz nach unten:** Er blieb manchmal um den letzten Block zurück. Wer hochgescrollt hat, bleibt an seiner Stelle.

### 11.66 – 26.12.2026: Bausteine kommen von selbst

- **Bausteine von selbst:** Geht es in einer Nachricht ums Malen, legt NemiCLI der KI passende Bausteine dazu, bei „Disco“ zum Beispiel Bühnenlicht und Konfetti. Ohne Thema wechseln sie, damit nicht jedes Bild gleich aussieht. Die KI entscheidet, was sie nimmt.
- **Ruhe im Chat:** „Seit dem letzten Blick: Ordner .nemicli geändert“ kam bei jeder Nachricht, sobald die KI den Ordner einmal angesehen hatte. NemiCLI meldet seine eigenen Merkdateien nicht mehr.

### 11.65 – 26.12.2026: Prompt-Pakete für schönere Bilder

- **Prompt-Pakete für Krea 2:** 299 fertige Bausteine in 19 Paketen, zum Beispiel Licht, Atmosphäre, Wetter, Farben, Kamera, Material, Orte und Stile.
- **Im Atelier:** Der Knopf „✨ Prompt-Pakete“ öffnet sie mit Suche. Ein Klick setzt den Satz in den Prompt, noch ein Klick nimmt ihn heraus. Was sich widerspricht, wird ersetzt.
- **Für die KI:** Sie holt sich passende Pakete mit dem neuen Werkzeug `prompt_pakete` und formuliert sie auf die Szene um.
- **Klarere Sperr-Meldung:** Sie nennt jetzt, was die KI im eigenen Ordner ansehen darf und womit.

### 11.64 – 26.12.2026: NemiCLI darf sich selbst ansehen

- **Nur ansehen:** Die KI darf ihren eigenen Quelltext und den Ordner `KI-Modelle` lesen, auflisten und durchsuchen.
- **Nie ändern:** Schreiben, Löschen, Verschieben, Kopieren und Öffnen bleiben dort gesperrt, ebenso jeder Befehl dazu.
- **Weiter ganz zu:** Schlüssel, Tresor, Einstellungen, versteckte Dateien und andere NemiCLI-Kopien.
- **In der exe:** Dort liegt kein Quelltext als Datei. Sichtbar ist also vor allem `KI-Modelle`.

### 11.63 – 26.12.2026: Verständliche Fehler, schnellere Fenster

- **Verständliche Fehler:** Statt roher Meldungen steht da ein deutscher Satz, was los ist und was hilft. Das Original steht kurz dahinter.
- **Fenster:** Sie merken sich Größe, Lage und Maximiert und passen beim ersten Öffnen auf den Bildschirm. Office, Musik, Bild-Werkstatt und andere öffnen schneller, weil sie nicht mehr die ganze App laden.
- **Schneller bereit:** Muss die Wache beim Start erst neu gestartet werden, läuft das nebenher. Das hielt den Start bis zu 21 Sekunden auf.
- **Wache:** Sie meldet sich nicht mehr selbst als KI-Prozess. Das waren rund 12.000 überflüssige Einträge je Stunde.
- **Chat speichern:** Chats mit vielen Bildern speichern mehr als doppelt so schnell.
- **Mehrere Prozesse:** Sitzungen und Wache überschreiben sich die Statistik nicht mehr. Zurückgestellte Updates spielt immer nur ein Prozess ein.

### 11.62 – 26.12.2026: Weitere Sperren geschlossen

- **Zugangsdaten:** Die Rückfrage vor dem Lesen greift auch bei Schreibweisen wie `.env .`.
- **git ohne Rückfrage:** Nur noch als einzelner Aufruf am Anfang des Befehls, weil nur dort die Härtung greift.
- **Programme mit vollem Pfad:** winget, git, schtasks und cmd starten nie aus dem aktuellen Ordner.
- **Lauschen:** Ein Programm darf nur auf dem eigenen Rechner lauschen, nicht auf einer Adresse im Netz.
- **Text in Fenstern:** Angezeigter Text lädt keine Bilder von fremden Adressen nach.
- **PDF-Ziel:** `pdf_erstellen` nimmt das Ziel nur noch aus dem Feld `pfad`.

### 11.61 – 26.12.2026: Dichtere Sperren, einheitliche Rückfragen

- **Maskierzeichen:** Ein ` im Befehl versteckt keinen Pfad und keinen Befehlsnamen mehr vor den Sperren.
- **Neues Projekt nach Netz-Inhalt:** Der Coding-Assistent fragt nach, bevor er nach Text aus dem Netz einen neuen Ordner zum Projekt macht.
- **Tresor:** Ist die Tresor-Datei kurz nicht erreichbar, bleibt alles, wie es ist.
- **Rückfragen:** Alle Fenster fragen mit Knöpfen, die die Aktion nennen. Enter und Esc sagen ab.
- **Schriftgröße:** Die eingestellte Schriftgröße gilt jetzt in allen Fenstern.
- **Tastatur:** Knöpfe in Atelier, Charakter, Office und Controllcenter gehen mit Tab, Enter und Leertaste.

### 11.60 – 25.12.2026: Warteschlange beim Malen

- **Einer nach dem anderen:** Solange ein NemiCLI-Prozess malt oder sein Bildmodell noch im Arbeitsspeicher hält, lädt kein zweiter. Er wartet, bis der erste fertig ist und den Speicher freigegeben hat.
- **Anlass:** Chat und Kugel hielten Krea 2 gleichzeitig im Speicher. 64 GB RAM liefen voll, der Rechner reagierte nicht mehr.
- **Chat geht vor:** Malt die Kugel, macht sie nur ihr aktuelles Bild fertig.
- **Längere Geduld:** Die Kugel wartet bis zu 30 Minuten statt 5, ESC bricht auch das Warten ab.

### 11.59 – 25.12.2026: Eigener Reiter LoRA-Bilder

- **Eigener Reiter:** Bilder für eine LoRA entstehen jetzt in der Bild-Werkstatt neben dem Reiter LoRA statt zwischen den Mal-Reglern.
- **Frei beschreiben:** Die feste Bereichsliste ist weg. Zwei Textfelder sagen, was die LoRA lernen und wie es aussehen soll.
- **Ansichten nach Plan:** Die KI schlägt Blickwinkel, Licht und Umgebung passend zum Text vor. Feste Listen gibt es dafür nicht mehr.
- **Alles an einem Ort:** Die Bilder erscheinen im Reiter, schlechte nimmt ein Klick heraus, „Damit trainieren“ übergibt den Rest.

### 11.58 – 25.12.2026: Bildangaben im LoRA-Paket

- **Modell je Bild:** Die Beschreibung zum Hochladen nennt, mit welchem Modell die Trainingsbilder und jedes Beispielbild gemalt wurden, dazu Seed, Schritte, CFG, Sampler, LoRA-Stärke und Prompt.
- **Probebilder:** Sie entstehen jetzt mit dem Modell, auf dem die LoRA trainiert wurde.

### 11.57 – 25.12.2026: Eigene LoRAs ohne Charakter

- **Bilder für eine LoRA:** Im Reiter Malen der Bild-Werkstatt einen Bereich wählen oder selbst eintippen, das Aussehen beschreiben und bis zu 60 Bilder in wechselnder Ansicht malen lassen.
- **Galerie → LoRA:** Die Serien haben eine eigene Gruppe. Gute Bilder markieren, „Daraus LoRA“ legt sie in den Reiter LoRA.
- **Nur ein Bereich:** Auslöser, Bildtexte und Prüfung richten sich nach dem gewählten Bereich. Das Grundmodell zum Trainieren ist wählbar.
- **Testwoche:** Sieben Tage zählen Bilder, 👍/👎 und Fehler mit. Danach entscheidet der Nutzer, die KI ordnet die Zahlen ein.
- **Zum Hochladen packen:** LoRA, Lizenztext, Pflichthinweise, Beschreibung und Prüfsumme liegen fertig in einem Ordner. Hochgeladen wird nichts.

### 11.56 – 25.12.2026: Neues Musikmodell ACE Music V1 Flash

- **Songs bis 10 Minuten:** ACE Music V1 Flash läuft im eigenen Motor, mit Gesang in 30 Sprachen und rund 5,5 GB Grafikspeicher. Tempo, Tonart und Aufbau plant das Modell selbst.
- **Auswahl im Musik-Fenster:** ACE-Step 1.5 bleibt daneben erhalten und spielt weiter die Cover. Die KI kann das Modell auch selbst nennen.
- **Laden mit Prüfung:** `/einrichten modelle` holt das Modell und prüft jede Datei per SHA-256.
- **Pakete prüfen:** Die KI prüft mit `pakete_pruefen` alle Python-Pakete von NemiCLI auf bekannte Lücken und Schadpakete, ohne etwas zu ändern.
- **Sichere Mindestversionen:** pypdf und transformers werden ab den Fassungen ohne bekannte Lücken verlangt.

### 11.55 – 25.12.2026: Aufgeräumte Bildmodelle und „Was passt?“

- **Ein Ordner je Modellfamilie:** Krea 2, Z-Image, FLUX.1, FLUX.2 klein 4B und 9B, Qwen-Image, Chroma, SDXL und SD 1.5 haben jeweils einen Ordner mit Plätzen fürs Zubehör und einem kurzen Hinweis, was hineingehört.
- **LoRAs liegen beim Modell:** zum Beispiel in `Krea2/krea2lora/`. Freigaben bleiben erhalten, der frühere Ort wird weiter gelesen.
- **Aufräumen beim Update:** Lose Modelle, Zubehör und LoRAs werden einmal je Version einsortiert. Dateien werden dabei nie überschrieben oder gelöscht, eigene Modellordner bleiben.
- **Neue Seite „Was passt?“:** Das Controllcenter zeigt unter LoRAs, welche Bildmodelle, Dateiformate und LoRA-Arten laufen und welche nicht. Die Angaben kommen aus den Motoren.

### 11.54 – 24.12.2026: Farben aus dem Bild der Persönlichkeit

- **Jede Persönlichkeit hat ihre eigene Farbwelt:** Das Desktop-Fenster nimmt die zwei kräftigsten Farben aus ihrem Profilbild für Leuchtring, Knöpfe, Balken und Verläufe. Sie werden für Hell und Dunkel lesbar gemacht.
- **Kein Umfärben mitten in einer Antwort:** Ein neues Bild färbt das Fenster erst neu, wenn die Antwort fertig ist. Die Farben bleiben für den nächsten Start gemerkt.
- **Sanftes Einblenden:** Neue Nachrichten und Karten blenden weich ein.

### 11.53 – 24.12.2026: Desktop-Fenster zeigt, was das Terminal zeigt

- **Kontext-Balken:** Die Kopfzeile zeigt, wie voll das Gedächtnis des Modells ist, etwa „124k / 200k“, grün, gelb oder rot.
- **Arbeitsmodus per Klick:** Ein Klick auf den Status öffnet die Wahl zwischen Chatten, Nur Lesen, Normal, Auto und Auto ON, wie Shift+Tab im Terminal. Bei Auto läuft die Restzeit mit.
- **Todo-Liste im Chat:** Plant die KI eine Aufgabe in Schritten, läuft die Liste als Karte mit, der aktuelle Schritt ist markiert.
- **Aufgaben anhalten:** Laufende Hintergrund-Aufgaben haben einen Knopf ⏹ Anhalten. Schon Fertiges bleibt.
- **Erinnerungen im Fenster:** Fällige Erinnerungen erscheinen als Karte im Chat, die Taskleiste blinkt.

### 11.52 – 24.12.2026: Markieren und nachfragen im Desktop-Fenster

- **Markier-Leiste:** Wer in einer Antwort Text markiert, sieht darüber „Frag <Name>“, „Erklären lassen“ und „Drüber sprechen“. Nachfragen setzt das Zitat ins Eingabefeld, die beiden anderen senden es gleich.
- **Eingabefeld mit Namen:** Dort steht jetzt „Frag …“ mit dem Namen der aktiven Persönlichkeit statt „Frag NemiCLI …“.
- **Eingabe wächst nach oben:** Lange Nachrichten ragten unten aus dem Fenster. Jetzt bleibt der untere Rand stehen, der Chat rückt nach oben.

### 11.51 – 24.12.2026: /-Befehle im Desktop-Fenster

- **Befehle wie im Terminal:** Was im Desktop-Fenster mit einem bekannten `/`-Befehl beginnt, läuft wie im Terminal. `/control`, `/pic` oder `/musik` öffnen ihr Fenster, Rückfragen erscheinen als Karte.
- **Antworten als Karte:** Was ein Befehl meldet, etwa `/version`, steht als Karte im Chat statt im versteckten Terminal.
- **Klick-Liste:** Beim Tippen von `/` erscheinen passende Befehle über dem Eingabefeld. Ein Klick führt den Befehl aus.

### 11.50 – 24.12.2026: Bilder bewerten im Desktop-Fenster

- **👍 und 👎 in der Galerie:** Ein Klick auf ein Bild im Desktop-Fenster zeigt es groß, darunter die Daumen wie im Atelier (`/pic`). Gründe zum Anklicken und eine eigene Beschreibung sind möglich, „Nur 👍“ geht auch ohne Grund.
- **Dieselbe Stelle wie `/pic`:** Das Urteil landet dort, wo auch das Atelier es speichert. Die KI sieht es vor dem nächsten Malen, der Prompt-Schmied lernt mit.

### 11.49 – 24.12.2026: Antworten zum Anklicken, immer alle Werkzeuge

- **Antworten zum Anklicken:** Im Desktop-Fenster setzt die Persönlichkeit unter ihre Frage bis zu drei Antworten in eigenen Worten. Ein Klick schickt sie wie getippt. Tippen bleibt immer möglich.
- **Kein Chat | Work mehr:** Das Desktop-Fenster hat alle Werkzeuge wie das Terminal. Rückfragen erscheinen weiter als Karte.
- **Persönlichkeiten mit Bild:** Die Karten im Desktop-Fenster zeigen das Bild jeder Figur. Ohne Bild bleibt der Anfangsbuchstabe.

### 11.48 – 24.12.2026: Hintergrund-Aufgaben im Desktop-Fenster

- **Fortschritt im Chat:** Laufende Hintergrund-Aufgaben stehen als Karte mit Balken und Stand im Gespräch, zum Beispiel „6/10 · 4:10 min“.
- **Fertig-Meldung mit allen Bildern:** Ist eine Aufgabe fertig, wird die Karte grün. Alle Bilder einer Serie erscheinen darunter als Raster, ein Klick zeigt ein Bild groß. Bisher waren es höchstens vier.

### 11.47 – 24.12.2026: Kugel-Knopf auch im Desktop-Fenster

- **Zur Kugel werden aus dem Desktop-Fenster:** Der Knopf sitzt wie im Terminal links neben den Fenster-Knöpfen. Solange das Desktop-Fenster offen ist, holt die Kugel dieses statt des Terminals. Arbeitet die KI, dreht sich der Ring der Kugel.
- **Eingabefeld wächst sofort mit:** Bei langen Nachrichten lag die Werkzeugleiste über der letzten Zeile. Jetzt wächst das Feld mit jeder Zeile nach oben, eine feine Linie trennt Text und Leiste.

### 11.46 – 23.12.2026: Tresor vor anderen NemiCLI-Kopien geschützt

- **Eine zweite NemiCLI-Kopie kann die Schlüssel nicht mehr löschen:** Mit umgelenktem Datenort entfernte sie das Siegel des Tresors, und das laufende NemiCLI vernichtete ihn. Jetzt gehört jedes Siegel zu seinem Ort.
- **Der Schutz bleibt gleich streng:** Ein veränderter oder ersetzter Tresor wird weiter sofort vernichtet. Vorhandene Tresore gelten ohne Umzug weiter.

### 11.45 – 23.12.2026: Wache zeigt Alarme klarer

- **Elternprozess mit vollem Pfad:** In den Belegen und in der Kachel „Gestartet von“ steht jetzt, wo das startende Programm liegt. Das gilt für beide Wache-Fenster.
- **Urteile enden nicht mehr mitten im Satz:** Der Text darf bis zu 2000 Zeichen lang sein und wird sonst am Satz- oder Wortende gekürzt. Statt des internen Wortes „unpruefbar“ steht dort „nicht prüfbar“.
- **Grün „signiert“ nur bei gültiger Signatur:** Ist nur der Name lesbar, steht neutral „Signierer laut Datei: …, nicht geprüft“ da. Veränderte Dateien und nicht vertraute Zertifikate bleiben eine Warnung.
- **Signatur wird bei jedem Alarm festgehalten:** Oft fehlte sie, weil das Ereignis erst nach dem Alarm gespeichert wurde. Jetzt kommt es zuerst, und die KI urteilt seltener zu Unrecht „nicht prüfbar“.
- **Die Wache lässt sich nicht mehr durch Namen oder Dateien täuschen:** Eigene Prozesse erkennt sie an einer Anmeldung statt am Namen. Gelernte Modelle, Pausen, Programm-Aufträge und das Stopp-Signal gelten nur mit Unterschrift. Ältere Pausen und Aufträge zeigt `/wache bestaetigen`, erst `/wache bestaetigen ok` übernimmt sie.
- **Auffälliges wird nicht so schnell normal:** Aus auffälligen Ereignissen lernt die Wache erst nach drei Tagen. `/wache status` zeigt, wie hoch ihr Anteil je Tag ist.

### 11.44 – 23.12.2026: „Einstellungen“ öffnet das Controllcenter

- **„Einstellungen“ öffnet das Controllcenter:** Der Knopf auf der Startseite und der Befehl `/einstellungen` führen jetzt direkt dorthin. Die alte Auswahl im Terminal entfällt.

### 11.43 – 23.12.2026: Alle Charaktere mit Bild, ein Befehl `/charakter`

- **Jeder Charakter zeigt sein Bild:** Im Charakter-Fenster hatte nur der aktive sein Profilbild, bei den anderen blieb die Karte leer. Die Karten zeigen jetzt den oberen Teil des Bildes, damit das Gesicht zu sehen ist.
- **Nur noch ein Befehl für Charaktere:** `/charakter` öffnet das Fenster, `/charakter <name>` wechselt direkt, `/charakter neu` legt an. Frühere Namen wie `/persönlichkeiten` und `/charaktere` führen dorthin.
- **Meldung beim Wechsel stimmt:** Nach „wird aktiv …“ steht jetzt „ist aktiv“ da.
- **`installer.bat` ersetzt `start.bat`:** Wer NemiCLI aus dem Quelltext nutzt, bekommt ein Fenster mit Begrüßung, Fortschritt und verständlicher Hilfe bei Fehlern. Ist alles eingerichtet, startet NemiCLI damit sofort.

### 11.42 – 22.12.2026: Terminal verschwindet als Kugel ganz, Ordnerwache abgesichert

- **Terminal verschwindet als Kugel ganz:** Es steht dann auch nicht mehr in der Taskleiste. Fehlt die Kugel plötzlich, kommt es dort von selbst zurück.
- **Ordnerwache verliert keine Kopien mehr:** War ihre Liste beschädigt oder kurz gesperrt, konnte sie den Tresor leeren. Jetzt löscht sie nur, was der Nutzer selbst entfernt hat, und sichert ihre Listen.
- **Hilfetexte berichtigt:** Bei `/bild`, `/wache fullscan` und der Rückfrage vor `/gedaechtnis leeren`.

### 11.41 – 22.12.2026: Terminal wird zur Kugel, PC-Prüfung nur lesend

- **Terminal wird zur Kugel:** Der Knopf mit den zwei Strichen neben „—“ verwandelt das Fenster. Ein Doppelklick auf die Kugel öffnet das Terminal wieder oder startet es. Die Kugel der Wache muss dafür an sein.
- **Kugel sagt Bescheid:** Sie zeigt, wenn im Terminal gearbeitet wird, eine Antwort fertig ist oder eine Frage wartet. Auch Erinnerungen kommen dann von ihr.
- **PC-Prüfung nur lesend:** Prüfen Helfer den PC, sind ändernde Werkzeuge und Befehle für sie gesperrt. Die KI soll den Virenschutz in Ruhe lassen und Unlesbares als „nicht geprüft“ melden.
- **Helfer hören nicht mehr still auf:** Sie verstehen jetzt auch Werkzeugaufrufe, die manche Cloud-Modelle in eigener Form schreiben.
- **Privatschutz erkennt die Kurzform des Benutzerordners:** Auch `NAME~1` wird für die Cloud ersetzt. Pfade mit dem Ersatznamen „user“ führen wieder in den echten Ordner.
- **Zwei neue Abfragen für die KI:** `umgebung` nennt Ordner und Systemangaben, `proxy` die Proxy-Einstellung. Zugangsdaten bleiben draußen.

### 11.40 – 22.12.2026: Bilderreihe in der Kugel repariert

- **Bilderreihe in der Kugel repariert:** In 11.39 war sie dort noch gesperrt. Jetzt malt die Kugel wirklich bis zu 5 Bilder nacheinander.
- **Neuigkeiten nach Versionen:** Nach einem Update erfährt jede Persönlichkeit nur, was für sie neu ist.

### 11.39 – 22.12.2026: Überraschungsbilder und Ziffer an der Kugel

- **Überraschungsbilder werden seltener aufgehalten:** Offene Alarme der Wache stören nicht mehr, nur ein echter (rot). Ist das Terminal offen, erscheinen die Bilder dort im Chat.
- **Guthaben und Wartegrund sichtbar:** Controllcenter › Persönlichkeit › Guthaben zeigt, wie viele Bilder übrig sind und worauf die Persönlichkeit wartet.
- **Ziffer für Bilderreihen an der Kugel:** Ein Schild zeigt, welches Bild gerade entsteht („2/5“). Auch Überraschungen dürfen eine Reihe sein, jedes Bild kostet eins vom Guthaben.
- **Porträts bewegen nur mit Bildern von NemiCLI:** Fotos werden abgelehnt. Neue Clips tragen den KI-Vermerk in der Datei.
- **Dokument zur KI-Kennzeichnung:** [Regeln und Grenzen](docs/KI-Kennzeichnung.md) auf Deutsch und Englisch.

### 11.38 – 22.12.2026: KI-Kennzeichnung ist Pflicht, weniger RAM

- **KI-Kennzeichnung ist Pflicht:** Jedes Bild trägt „AI-generated by …“, einen Vermerk in der Datei und ein unsichtbares Wasserzeichen. Text, Design, Größe und Ecke: Controllcenter › Bilder › Allgemein › Kennzeichnung.
- **Schutz vor Deepfakes:** Verlangt ein Prompt einen Deepfake oder Gesichtertausch, schaltet sich der Bild-Motor ab. Nur der Nutzer schaltet ihn wieder ein. Namen echter Personen erkennt die Sperre nicht.
- **Keine fremden Fotos, kein Blut:** Umzeichnen und LoRA-Training nehmen nur Bilder von NemiCLI, Umzeichnen auch eigene Zeichnungen aus Nemi Office. Blut in Bildern ist strenger gesperrt.
- **Gedächtnis braucht weniger RAM:** 244 statt 1.347 MB, gemessen bei 185.000 Einträgen. Eine Suche dauert dafür etwa 0,16 Sekunden länger.
- **Controllcenter neu geordnet:** Sieben Gruppen nach Thema, Zusammengehöriges steht als Reiter nebeneinander.
- **Ein Ordner je Bildmodell:** `/bild modell` → „Ordner prüfen“ zeigt, was fehlt. Z-Image ohne Turbo, Chroma und Qwen-Image laufen mit den Werten der Hersteller.

### 11.37 – 22.12.2026: Z-Image mit allen Reglern

- **Gegen-Prompt für Z-Image:** `/bild … --neg "…" --cfg 2` nennt, was nicht ins Bild soll. Er wirkt erst mit CFG (Prompt-Treue) über 1 und kostet dann die doppelte Rechenzeit.
- **Z-Image in der Bild-Werkstatt einstellbar:** In `/pic` gibt es Seed, Schritte, CFG, Sampler, Zeitplan, Verschiebung und Größe. ⭐ speichert die Werte je Motor.
- **Kurze Prompts für Z-Image:** Die KI schreibt ein bis drei Sätze statt langer Krea-Prompts.

### 11.36 – 22.12.2026: Kugel antwortet früher

- **Gespräch geht vor Alarmen:** Redest du mit der Kugel, warten normale Alarme auf zwei Minuten Ruhe, höchstens zehn Minuten. Hohe und kritische kommen sofort.
- **Zweites Bild startet schneller:** Malt die Kugel mehrere Bilder in einer Antwort, bleibt das Bildmodell geladen.
- **Kugel zeigt, was sie tut:** Zum Beispiel „malt gerade“, auch im Chatfenster.
- **Auge auch im Chatfenster:** Die Knöpfe für Auge, Bereich und Rahmen stehen dort unten.
- **Schreibfeld bleibt frei:** Die Sprechblase verdeckt es nicht mehr. Getippter Text bleibt stehen, wenn die Kugel noch antwortet.

### 11.35 – 22.12.2026: Kugel als Randleiste mit Auge

- **Kugel wird zur Randleiste:** Zieh sie an den linken, rechten oder oberen Bildschirmrand. Wegziehen macht sie wieder rund.
- **Auge schaut nur auf deinen Bereich:** 👁 öffnet, ＋ wählt den Bereich, Rechtsklick schließt. Etwa alle zwei Minuten schaut sie hin, wenn sich etwas geändert hat. Ein roter Punkt blinkt, solange es offen ist.
- **Schutz für Banking und Passwörter:** Dort, beim Bezahlen, Anmelden und in privaten Fenstern geht das Auge zu. Eine Bank mit nichtssagendem Fenstertitel erkennt es nicht. Bei Cloud-Modellen sieht der Anbieter das Foto.
- **Fester Seed bei `/kugel malen`:** Er gilt auch mit eigener Beschreibung, wenn die Persönlichkeit einen hat.
- **Chrome-Erweiterung 2.6.0** (in Chrome neu laden): Sie fragt auch bei Knöpfen ohne Beschriftung und beim Abschicken. Sie bleibt in ihrem Tab, hört sofort auf Esc und bedient Auswahllisten.

### 11.34 – 22.12.2026: Fortschritt in der Taskleiste, Code in Farbe

- **Fortschritt in der Taskleiste:** Der Knopf des Terminals zeigt Bilder, Downloads und Trainings, bei einem Fehler rot. Ist etwas fertig und das Fenster nicht vorn, blinkt er.
- **Geänderter Code in Farbe:** Das geänderte Stück einer Zeile ist hervorgehoben.
- **Leuchtschweif am Cursor:** Abschaltbar mit `/terminal schweif aus`.
- **Helfer nur mit Cloud-Modellen:** Bei lokalen Modellen starten keine mehr.
- **Wache unterscheidet gleichnamige Programme:** Es zählt auch, von welchem Ort das startende Programm kommt. Manche vertraute Fälle lernt sie dafür einmal neu.
- **Nachbesserung:** Tippen bei offener Hintergrund-Liste landet wieder in der Eingabe. Der lokale Motor rechnet nach dem Entladen nicht mehr weiter. Anleitungen im Ordner KI-Modelle bleiben aktuell.

### 11.33 – 22.12.2026: Privatschutz greift bei Cloud-Chats

- **Privatschutz wirkt wieder bei OpenAI und Anthropic:** Deren Bibliotheken hatten den Sendeweg gewechselt, Chats gingen ungeschwärzt hinaus. Jetzt werden Schlüssel, Benutzerordner und Namen ersetzt. Was sich nicht schwärzen lässt, wird nicht gesendet.
- **Mehr Rückfragen bei Befehlen:** Manche ändernden Befehle liefen als „nur lesend“ ohne Frage. Bei Persönlichkeiten und Anleitungen prüft der Wächter jetzt den neuen Text.
- **Wache prüft Treiber:** Beide Scans vergleichen laufende Treiber mit 319 bösartigen und 1.918 unsicheren (Liste: LOLDrivers). Sie melden nur und sperren nichts.
- **Einlese-Speicher fünfmal so groß:** 500.000 statt 100.000 Token, ab 495.000 wird von selbst eingelesen.
- **ESC hält mehr an:** Auch Einkleiden und Motive. Laufende Befehle enden mit NemiCLI.
- **Nachbesserung:** Office fragt vor dem Verwerfen ungespeicherter Arbeit. Gedächtnis leeren meldet, was nicht gelöscht wurde. Eine gesperrte Chat-Datenbank gilt nicht mehr als beschädigt.

### 11.32 – 21.12.2026: Die Wache erkennt Bekanntes wieder

- **Weniger wiederholte Alarme:** War derselbe Fall dreimal an mindestens zwei Tagen harmlos, schließt die Wache ihn selbst. Verglichen werden Programm mit Prüfsumme, startendes Programm und Befehl.
- **Kritisches schließt sie nie selbst:** Nach einem „echt“ geht der Fall immer wieder an die KI.
- **Verschlüsselte PowerShell-Befehle werden geprüft:** Lädt einer Code aus dem Netz nach, ist der Alarm kritisch.

### 11.31 – 21.12.2026: Kamera nicht mehr ungewollt von oben

- **Kein ungewollter Blick von oben:** Schrieb die KI „no tilt from above“, malte der Bild-Motor genau das. Solche Verneinungen fallen jetzt weg. Eigene Prompts bleiben unverändert.

### 11.30 – 21.12.2026: Schleifen-Wächter

- **Stoppt Endlos-Wiederholungen:** Hängt ein Modell fest („Wort Wort Wort …“), bricht NemiCLI ab: ab 40 Wörtern und mindestens 8 Wiederholungen. Lange Antworten bleiben erlaubt. Gilt für Cloud und den lokalen Motor.

### 11.29 – 20.12.2026: Outfit-Wunsch für die Kugel

- **Outfit für die Kugel wählen:** In `/kugel motive` Oberteil, Hose oder Rock und Schuhe eintragen. Was leer bleibt, wählt die Persönlichkeit. Vorher braucht es eine Figur aus `/kugel malen`.
- **Einkleiden und malen:** Es entstehen 4 neue Grundbilder, die bisherigen bleiben. „Grundkleidung“ wechselt zurück.

### 11.28 – 20.12.2026: SeedKern antwortet immer mit einem Fenster

- **SeedKern zeigt alten und neuen Seed:** Sind beide gleich, sagt das jetzt auch ein Fenster.

### 11.27 – 20.12.2026: SeedKern mit Rückfrage

- **Knopf „SeedKern“ fragt vor dem Überschreiben:** Er steht in `/pic` über dem Bild und setzt den festen Seed der Figur.

### 11.26 – 20.12.2026: Seed aus der Galerie für die Figur

- **Seed eines Bildes sehen:** `/pic` zeigt Seed, Sampler und Schritte, auch bei Bildern aus der Galerie.
- **Seed für die Figur übernehmen:** Ein Klick macht ihn zum festen Seed, `/bild --figur` malt dann damit. Die Charakter-Datei wird vorher gesichert.

### 11.25 – 20.12.2026: Guthaben – Bilder von sich aus

- **Guthaben für eigene Bilder:** So viele darf die Persönlichkeit von sich aus malen, höchstens 999. Bei 0 hört sie auf, auf Wunsch füllt es sich täglich auf. Ab Werk ist es aus.
- **Überraschungen an der Kugel:** Sie sucht in Chats und Notizen, was Freude macht, und malt frühestens alle 30 Minuten (einstellbar).
- **Sie stört nicht:** Von 23 bis 8 Uhr, bei Vollbild und bei belegter Grafikkarte wartet sie.
- **Kein Fehlalarm bei „baby tee“:** Das kurze T-Shirt löst die Bildsperre nicht mehr aus.

### 11.24 – 20.12.2026: Sicherheits- und Robustheits-Fixes

- **Löschlücke geschlossen:** Kurzformen wie `… | ForEach-Object Delete` galten als reine Abfrage. Jetzt fragt NemiCLI auch im Auto-Modus.
- **Tresor übersteht Lesefehler:** Ist er gerade nicht lesbar, wird nichts überschrieben.
- **Gesperrte Dateien werden nicht überschrieben:** Das gilt für Gedächtnis und Einstellungen. Kaputte Dateien bleiben als `.kaputt` liegen, dann gilt die letzte Sicherung.

### 11.23 – 20.12.2026: Lange Kugel-Antworten rollen

- **Lange Antworten bleiben im Fenster:** Bei der Kugel in Office, Wache und anderen Fenstern rutschten Name und ✕ aus dem Bild. Jetzt rollt der Text.

### 11.22 – 20.12.2026: Hintergrund auf einen Blick

- **Hintergrund-Anzeige über der Eingabe:** Zeigt mit Fortschritt, was nebenher läuft: Befehle, Downloads, Modell laden, Bilder, Musik, Trainings.
- **Liste mit ↓ oder Klick:** Enter zeigt die letzten Zeilen, Entf hält nach Rückfrage an.
- **Lange Befehle nebenher:** Die KI kann bis zu drei zugleich starten. Die Freigabe bleibt gleich, ESC im Gespräch beendet sie nicht.
- **Bilder und Musik nebenher nur mit Cloud-Modell:** Ein lokales Modell braucht die Grafikkarte selbst.

### 11.21 – 20.12.2026: Gedächtnis endgültig leeren, Herkunft je Erinnerung

- **Gedächtnis leeren ohne Reste:** `/gedaechtnis leeren` löscht die gemeinsamen Notizen und die der aktiven Persönlichkeit, samt Archiv und Such-Einträgen. Zurückholen geht nicht.
- **Was beim Leeren bleibt:** Alte Chats, und zwei automatische Sicherungen, bis sie überschrieben sind.
- **Herkunft je Notiz:** Neue Notizen merken sich Modell, Chat und Persönlichkeit.
- **Privatschutz sperrt im Zweifel:** Was sich nicht schwärzen lässt, geht nicht hinaus. Bei OpenAI und Anthropic wirkt das erst ab 11.33.

### 11.20 – 19.12.2026: Q5_K/Q8_0-Kerne, Kontext strecken, Nebenfrage ohne Neu-Lesen

- **Weniger Grafikspeicher für Q5_K und Q8_0:** Lokale Modelle in diesen Formaten brauchen 5,5 und 8,5 statt 10 Bit je Gewicht.
- **Kontext strecken bis 1M:** `/kontext` geht jetzt auch über das hinaus, wofür das Modell trainiert ist. Solche Stufen tragen „gestreckt“.
- **Nebenfragen ohne Neu-Lesen:** Das Gespräch wird im RAM gesichert und danach zurückgeholt. Das nutzt höchstens ein Viertel des freien RAMs.

### 11.19 – 18.12.2026: Motor ohne Bremse, Kontext bis 1M

- **Lokaler Motor wieder schnell:** Mit torch 2.16 fand er seine schnellen Rechenkerne nicht und nahm still den langsamen Weg.
- **Keine Token-Bremse mehr:** Die Einstellung `gguf_tok_s` entfällt.
- **Kontext bis 1M:** `/kontext` bietet Stufen ab 8k, damals bis zur Grenze des Modells. Was nicht in den Grafikspeicher passt, liegt im RAM.
- **Nachbesserung:** Keine doppelte Statusleiste und keine leeren ``` mehr.

### 11.18 – 18.12.2026: Bilder malen mit torch 2.16

- **Malen geht wieder mit torch 2.16:** Die exe fand dessen NVIDIA-Dateien nicht und meldete „Es fehlt: PyTorch“.

### 11.17 – 18.12.2026: Mehr Schutz für Zugangsdaten, günstigere Cloud

- **Zugangsdaten nur nach Rückfrage:** Das gilt für SSH-Schlüssel, `.env`, Passwort-Datenbanken und Browser-Profile. Die Textsuche überspringt sie.
- **Coding „frei“ fragt öfter:** Bei `git pull`, `fetch` und `clone`, Web-Adressen und Python ohne Netz-Sperre.
- **Cloud günstiger:** Claude liest Wiederholtes aus dem Zwischenspeicher, die Kostenanzeige rechnet das ein. Lange alte Werkzeug-Ergebnisse werden gekürzt.
- **Wache ruhiger:** NemiCLI meldet sich nach einem Update nicht mehr selbst. Je Scan-Art läuft nur ein Scan. Die schlafende Kugel zeichnet 10 statt 30 Bilder je Sekunde.
- **ESC hält auch in den neuen Fenstern an.**

### 11.16 – 17.12.2026: Chrome-Empfang abschaltbar

- **Chrome-Empfang an oder aus:** Controllcenter › Apps › Verbindungen oder `/chrome an|aus`. „Aus“ schließt den Port (Vorgabe 9000, nur dieser PC) sofort und dauerhaft. Vorgabe ist an.

### 11.15 – 17.12.2026: Aufruf im Zitat bleibt nicht mehr still

- **Hinweis statt Stille:** Steht ein Werkzeugaufruf am Ende nur in `…` oder einem Zitat, läuft er nicht. Jetzt steht „NICHTS ausgeführt“ da, und die KI erfährt den Grund.

### 11.14 – 17.12.2026: Eigenes Scan-Fenster der Wache

- **Eigenes Fenster je Scan:** Schnellscan und Vollscan zeigen Fortschritt, Zahlen und Bericht. Sie laufen weiter, auch wenn NemiCLI schließt.
- **Scans lassen sich anhalten:** Sie machen genau dort weiter.
- **Nur der Nutzer startet Scans:** Start, Pause und Stopp gibt es nur im Scan-Fenster. `/wache fullscan` zeigt Stand und Zeitplan und öffnet es.
- **Bericht des Schnellscans:** Er liegt im Ordner `Berichte`, die KI kann ihn lesen.

### 11.13 – 17.12.2026: Schnellscan und Vollscan per Klick

- **Schnellscan in Sekunden bis Minuten** (Wache-Fenster › Werkzeuge): Er prüft laufende Programme, Autostart, Dienste, Treiber, Netz und startbare Dateien in Temp und Downloads. Er liest nur.
- **Ampel für Funde:** Rot heißt: Signatur kaputt, oder ein Programm ohne Signatur läuft aus Temp, Downloads oder Autostart. Gelb heißt: ohne gültige Signatur und noch unbekannt.
- **Rote Programme werden Alarme:** Rote Dateien, die nur daliegen, stehen nur im Ergebnis.
- **Nachbesserung:** Unsichtbare Zeichen in einem `<tool_call>` stören nicht mehr.

### 11.11 – 17.12.2026: Ordnerwache mit Tresor und Quarantäne

- **Ordner bewachen** (Wache-Fenster › Schutz › Ordnerwache): Bis zu 20 Ordner samt Unterordnern, solange die Wache läuft. Ganze Laufwerke und Systemordner gehen nicht.
- **Verschlüsselte Sicherungskopien:** Es gibt sie für Dateien bis 512 MB. Größere werden nur geprüft und gemeldet.
- **Geändertes kommt in Quarantäne:** Das Original wird zurückgelegt. Neue Dateien kommen auch hinein, gelöschte werden gemeldet. Das gilt auch für eigene Änderungen des Nutzers.
- **Der Nutzer entscheidet per Klick:** Übernehmen, drin lassen oder Gelöschtes zurückholen. Die Werkzeuge der KI kommen nicht heran.

### 11.09 – 17.12.2026: Wache-Fenster neu geordnet

- **Neue Leiste in `/wache fenster`:** Übersicht, Schutz, Alarme, Werkzeuge, Einstellungen.
- **Schutz einzeln schaltbar:** Netzwächter, Windows-Protokolle, Programmketten, Schwachstellen-Runde und Vollscan nach Plan. Das geht nur im Wache-Fenster, die KI hat dafür kein Werkzeug.

### 11.08 – 17.12.2026: Pfade im eigenen Werkzeug-Format

- **Windows-Pfade in Werkzeugaufrufen repariert:** Bei Modellen mit `<tool_call>` führte `E:\Ordner\bild.png` zu „Aktionsblock nicht lesbar“.

### 11.07 – 17.12.2026: Immer ja – und eine Seite für alle Freigaben

- **Drei Antworten bei Rückfragen:** Ja · Immer ja, nicht mehr fragen · Nein. Das gilt für neue Textdateien, neue Ordner, Kopien, PDFs und Sicherungen.
- **Eine Seite für alle Freigaben:** `/control` › Sicherheit zeigt, was die KI allein darf. Dort nimmt der Nutzer Freigaben zurück.
- **KI darf eigene neue Textdateien weiterschreiben:** Nur in derselben Sitzung. Hat jemand anderes sie geändert, fragt sie wieder.
- **Grenzen von „Immer ja“:** Überschreiben, Verschieben und Löschen gehören nie dazu. Bei Text aus dem Internet fragt die KI trotzdem.
- **Mehr Abfragen ohne Rückfrage:** Zum Beispiel geplante Aufgaben, Geräte, installierte Apps und Netzwerkkarten.

### 11.06 – 17.12.2026: Emojis ohne Reste

- **Kein „[0m“ mehr hinter Emojis:** Zusammengesetzte Emojis erscheinen im Terminal in einfacher Form.

### 11.05 – 16.12.2026: Kugel, Terminal und Office teilen ein Gedächtnis

- **Gemeinsames Gedächtnis:** Die OfficeAI kennt die letzten sechs Einträge aus Terminal, Kugel und Gruppenrunden (höchstens drei Tage alt). Terminal und Kugel wissen, woran im Office gearbeitet wurde.
- **OfficeAI bleibt ohne Terminal da:** Ausnahme: Die Wache ist aus, oder im Terminal lief ein lokales Modell.

### 11.04 – 16.12.2026: Eine Nummer reicht

- **Keine Build-Nummer mehr:** Jede neue exe zählt die Version um eins weiter.

### 11.00 – 16.12.2026: Nemi Office auf dem Desktop

- **Nemi Office direkt vom Desktop:** Auch ohne Terminal und mit OfficeAI. Einschalten mit `/office verknüpfung an`.
- **Kugel-Aktionen laufen sauber:** Schreibt ein Modell eine Aktion als Text, wird sie ausgeführt. Zu sehen ist nur der gesprochene Satz.
- **Wache hilft auf neuen Rechnern:** Fehlt die Arbeits-Umgebung, nennt sie `/einrichten` statt eines Fehlerfensters.

### 10.99 – 15.12.2026: Vertrauen, Stufe 1

- **🌱 Vertrauen:** Nach fünfmal Ja in Folge fragt NemiCLI einmal, ob die KI diesen Bereich künftig allein darf: neue Textdateien und Ordner, Kopien einzelner Dateien, PDFs, Sicherungen.
- **🛡 Grenzen:** nur Neues, nur Dokumente und Medien, nur im Modus Normal, nie nach Inhalt aus dem Netz. Überschreiben, Verschieben, Löschen und Befehle fragen wie bisher.
- **Zurück:** Ein Nein oder ein `/undo` nimmt die Freigabe. `/freigaben vertrauen` zeigt und schaltet den Stand, die KI hat kein Werkzeug dafür.

### 10.98 – 15.12.2026: Bewegte Gefühle im Gespräch

- **🎞 15 Gefühle** als kurze Schleife aus den Kugel-Bildern der Persönlichkeit, in unter einer Sekunde und ohne Grafikkarte. Zu sehen im Desktop-Fenster, auf der Bühne, an der Kugel, in der Chrome-Seitenleiste und im Terminal.
- Das Desktop-Fenster spielt bewegte WebP- und GIF-Bilder jetzt ab.

### 10.97 – 15.12.2026: Ideen-Kasten

- **💡 Ideen-Kasten:** Persönlichkeiten legen Fehler und Wünsche mit Beispiel und Vorschlag ab. Die Startseite zeigt offene Einträge, erledigen oder ablehnen kann sie nur der Nutzer (`/eigenes ideen`).

### 10.96 – 15.12.2026: Gemeinsames Zuhause

- **🏡 Zuhause** (`/eigenes zuhause`): Momente, Zettel, Bilder, Jahrestage und eine fortlaufende Geschichte, je Persönlichkeit getrennt.
- **🛡 Wache:** Nicht voll prüfbare Alarme lassen sich über Regel und Subjekt neu beurteilen.

### 10.95 – 15.12.2026: Mehr Leserechte

- **👀 Ansehen erlaubt:** Signatur, SHA-256 und Abfragen gehen auch bei Schutzsoftware und den Programmdateien von NemiCLI. Ändern bleibt gesperrt, jetzt auch auf anderen Laufwerken.

### 10.94.016 – 15.12.2026: Krea 2 schneller, Ganzkörper-Bilder repariert

- **⚡ Laden:** Krea 2 liest seine Modelle direkt von der Platte in den RAM, auf dem Testrechner in rund 9 statt 31 Sekunden, und belegt dabei rund 17 statt 24 GB RAM.
- **🎨 Detail-Satz:** Ganzkörper-Bilder werden nicht mehr zur Nahaufnahme. Angaben zu Gesicht und Augen gelten nur noch bei Nahaufnahmen und Porträts.
- **😊 Gesicht nachmalen** mit 6 statt 10 Schritten (einstellbar), die Gesichtssuche lädt das Seh-Modell nur einmal. Mehrere LoRAs rechnen zusammengelegt und damit schneller.

### 10.94.014 – 15.12.2026: Schnellerer erster Start des GGUF-Motors

- **⚡ GGUF-Motor:** Die Kernel werden beim ersten Mal auf mehreren Prozessorkernen übersetzt, auf dem Testrechner in gut 3 statt gut 10 Minuten. Fertige Kernel gelten weiter, Rechentempo und Ergebnisse sind unverändert.
- **🗂 Ordner:** Die Teile von `main.py` liegen in `Hauptprogramm/`, die Einstellungs-Dateien in `Einstellungen/`. Dateien am früheren Platz gelten weiter.
- **Python 3.14.11** in der exe.

### 10.94 – 14.12.2026: Browser-Hand in der Chrome-Seitenleiste

- **🖱 Browser-Hand:** In der Seitenleiste sieht die KI den offenen Tab als nummerierte Liste aus Links, Knöpfen und Feldern und kann klicken, tippen, scrollen, zurückgehen, mit der Suchmaschine aus Chrome suchen oder eine `https://`-Adresse öffnen. Ein leuchtender Zeiger gleitet zum Ziel, die echte Maus bleibt frei.
- **🛡 Kontrolliert:** Klicken, Tippen, Suchen und Öffnen fragen in jedem Modus; „Ja – auf dieser Seite“ gilt nur bis Antwortende, Kaufen, Absenden, Löschen und Anmelden fragen immer einzeln. Passwort- und Zahlungsfelder sind gesperrt, Seiteninhalt ist Fremdinhalt. ⏹ oder Esc hält sofort an.
- **🐈 Seitenleiste** springt beim Neuladen nicht mehr in die Mitte; ein gemaltes Bild erscheint nicht mehr doppelt.

### 10.93 – 14.12.2026: Chrome-Seitenleiste im neuen Stil

- **🐈 Seitenleiste wie das Fenster:** Farben aus dem Farbschema von NemiCLI (auch hell), oben das Profilbild im drehenden Glut-Ring mit dem, was die Persönlichkeit gerade tut, ihr kleines Bild neben jeder Antwort.
- **💊 Eingabe als Pille:** runde Knöpfe für Seite und Bildschirmfoto; während sie antwortet, wird Senden zu ⏹ Stopp (auch Esc).
- **✨ Startbild** mit drei Schnellknöpfen: Seite zusammenfassen, Markiertes erklären, Auf diese Nachricht antworten.
- **🔑 Einrichtung direkt in der Leiste:** Port und Schlüssel eintragen, verbinden. Sicherheit unverändert: nur `127.0.0.1`, nur mit Schlüssel, nur diese Erweiterung.
- **🎭 Die Bühne heißt jetzt `/buehne`** (vorher `/bot`); ältere Einträge unten nennen noch `/bot`.

### 10.92 – 14.12.2026: Auf der Bühne arbeitet sie für dich

- **⏰ Aufträge:** Auf der Bühne nimmt die Persönlichkeit Wecker (`erinnern`) und Zeitplan-Aufträge (nur als Vorschlag) an. Klingelt ihr eigener Wecker, während die Bühne offen ist, arbeitet sie ihn dort ab – mit denselben Werkzeugen und Freigaben wie im Terminal.
- **📋 Zurück auf der Bühne:** Beim Öffnen erzählt sie kurz, was Zeitplan-Aufträge seit dem letzten Besuch herausgefunden haben – oder bleibt still.

### 10.91 – 14.12.2026: Auf der Bühne lebt sie

- **👋 Gesten** aus den Kugel-Motiven: Sie winkt beim Öffnen, arbeitet sichtbar bei Aktionen und antwortet mit einer kurzen Geste (Herz zurück, Kopf schief bei einer Rückfrage, Grinsen, Freude).
- **✨ Von sich aus:** Ist es auf der offenen Bühne ein paar Minuten still, darf sie selbst etwas sagen – höchstens einmal je Stille, nie beim Tippen oder minimiert. Schalter „Von sich aus“ in der Kopfzeile.

### 10.90 – 14.12.2026: Bühne `/bot`

- **🎭 Bühne** – eigenes Fenster: die aktive Persönlichkeit groß in der Mitte, rund im drehenden Glut-Ring, vor einem Himmel nach Tageszeit mit steigenden Funken. Ihre Antwort läuft als Untertitel mit, ihr Bild wechselt mit der Stimmung der Antwort, beim Nachdenken dreht der Ring schneller, jede Antwort schickt Lichtwellen. Mit Stimme liest sie vor. Dasselbe Gespräch wie im Terminal, mit den Werkzeugen des Chat-Modus.
- Weil die Bühne ein besonderes Paket ist, springt die Version von 10.87 auf 10.90, und die Build-Nummer beginnt wieder bei 000.

### 10.86 – 14.12.2026: Kugel-Chatfenster im Stil der Leiste

- **💬 Chatfenster der Kugel** – Rand im wandernden Verlauf der Ringfarben, Profilbild im Kopf und neben jeder Antwort der Persönlichkeit, Lage mit laufenden Punkten beim Nachdenken, Eingabe als Pille mit ➤, runde Knöpfe 📸 🩺 🖥; blendet weich ein, mit Lichtwelle an der Kugel.
- **Leiste repariert** – ihre Knöpfe sind wieder runde 30 × 30 und liegen ganz in der Leiste.

### 10.84–10.85 – 14.12.2026: Profilbild im Desktop-Fenster, Kugel-Leiste

- **🖼 10.84 Profilbild in `/gui`** – das Profilbild der Persönlichkeit rund im Glut-Ring neben jeder Antwort, klein mit Namen in der Kopfleiste und groß über dem Gruß; wechselt sofort mit jeder Wahl und jedem Persönlichkeitswechsel. Ohne Bild bleibt das Glut-Zeichen.
- **🔮 10.85 Kugel-Leiste** – Maus auf der Schwebekugel oder Klick: eine Leiste gleitet aus der Kugel (Name, Lage, Eingabe), ihr Rand glüht in den Ringfarben; eine Lichtwelle läuft um die Kugel, wenn eine Antwort kommt.

### 10.83 – 14.12.2026: Kugel-Motive auswählen

- **🔮 10.83 Kugel-Motive je Persönlichkeit** – neuer Reiter 🔮 Motive der Bild-Werkstatt (`/kugel motive`): Motive per Klick an- und ausschalten, Suche, „Fehlende malen“; eigene Motive mit deutschem Namen und englischer Bildbeschreibung. Ausgeschaltete Motive malt niemand und die Kugel zeigt sie nicht, gemalte Bilder bleiben. Die KI bespricht die Liste mit dem Werkzeug `kugel_motive` und ändert sie nur mit Bestätigung.

### 10.75–10.82 – 14.12.2026: Desktop-Fenster `/gui` neu

- **🔥 10.75 Farbschema funke** – Glut aus Koralle und Bernstein auf tiefer Tinte für Terminal und alle Fenster (`/theme funke`), Kontrast mindestens 4,5 : 1; im Desktop-Fenster mit hellem Gegenstück.
- **📚 10.76 Chatverlauf** – die Seitenleiste listet frühere Gespräche der Persönlichkeit nach Tagen, Suche mit Strg+K; ein Klick führt ein Gespräch weiter.
- **🧭 10.77 Kopfleiste** – Modell per Menü wechseln, Status, Schalter Hell/Dunkel (`gui_hell`).
- **🌅 10.78 Startbildschirm** – Aurora, Datum und Uhrzeit, Gruß zur Tageszeit, Sätze der Persönlichkeit, 2×2 Vorschläge. Qt Quick glättet Schrift in Graustufen (keine farbigen Säume auf hellem Grund).
- **⌨ 10.79 Eingabe** – Anhänge, Bild-Modus (1–4 Bilder), Denkstufe, Stopp per Knopf oder ESC, Dateien auf den Chat ziehen.
- **💬 10.80 Antworten** – Avatar mit Name und Modell, dunkle Codekästen mit Sprache, Syntaxfarben und Kopieren, Zitate mit Akzentbalken.
- **⚙ 10.81 Einstellungen** – Bereiche und Suche links, Schalter, Segmente, Aufklapplisten und Zahlenfelder rechts; Bilder, Privatschutz und Ressourcen kommen aus dem Controllcenter und werden dort geprüft.
- **🗺 10.82 Karten** – die KI setzt `[[karte: Ort | Zoom]]`, das Fenster zeigt eine verschiebbare, zoombare Karte aus OpenStreetMap mit Nadel und Quellenangabe. Ortssuche und Kacheln nur über Allowlist, https und den Netz-Zwang; Kacheln 14 Tage im Zwischenspeicher (`tools/karte.py`).

### 10.71–10.74 – 13.12.2026

- **🕶 10.71 Privatschutz** – vor jeder Anfrage an ein Cloud-Sprachmodell werden Schlüssel und Passwörter zu `[GEHEIM]`, Benutzerordner zu `%USERPROFILE%`, Benutzer- und Rechnername zu `user`/`PC`; Aktionen der KI bekommen den echten Ordner zurück. Gilt am Transport (Netz-Zwang) für alle Anbieter. Verlauf der Verbindungen und Vorschau der letzten Cloud-Anfrage im Controllcenter (`core/privatschutz.py`).
- **⏱ 10.72 Tempo-Test** – misst Lese- und Schreibtempo, Zeit bis zum ersten Wort, Grafikspeicher-Spitze und Temperatur des aktiven Modells; Verlauf mit Vergleich zur letzten Messung (`tools/tempotest.py`).
- **🧮 10.73 Speicher & Ressourcen** – was gerade geladen ist, Grafikspeicher je Prozess, Knöpfe zum Freigeben (`tools/ressourcen.py`).
- **🕰 10.74 Zeitleiste einer Datei** – `/backup datei <pfad>` zeigt alle älteren Stände aus Papierkorb und Backups, mit Vergleich und Holen als Kopie (`tools/zeitreise.py`).

### 10.69–10.70 – 12.12.2026

- **🗂 10.69 Controllcenter neu geordnet** – Leiste nach Sachen (Einstellungen, 🖼 Bilder, Daten, Info & Prüfen), jede Einstellung an genau einem Ort, Suche auch über Einstellungen.
- **🖼 10.70 Galerie** – eigener Reiter der Bild-Werkstatt: je Motiv eine Karte, Kugel-Bilder getrennt, mehrere Bilder auf einmal bewerten (`ui/galerie_quick.py`).

### 10.68 – 12.12.2026

- **🏷 Kennzeichnung „Generated by NemiCLI“** – Jedes Bild der lokalen Bild-Motoren (Krea 2 samt Gesicht-Nachmalen, Z-Image, FLUX, Qwen-Image, Chroma, Stable Diffusion) trägt in der PNG-Datei `Software: NemiCLI` und einen maschinenlesbaren KI-Vermerk (`ki_erzeugt`). Dazu klein unten rechts „Generated by [Symbol] NemiCLI“ in einer halbtransparenten Pille; der Stempel ist nur im Controllcenter (🎛 Krea 2) schaltbar, es gibt keinen Befehl und kein KI-Werkzeug dafür. Die Pixel unter dem Stempel liegen komprimiert im PNG: Gesicht-Nachmalen, Weitermalen mit Vorlage, LoRA-Training und Bildtexte arbeiten ohne Stempel. Cloud-Bilder bleiben unverändert (`engines/bildstempel.py`).

### 10.67 – 10.12.2026

- **🎨 Bild-Werkstatt** – Krea-Atelier und LoRA-Werkstatt sind ein Fenster mit den Reitern 🎨 Malen und 🧬 LoRA. `/pic`, `/atelier` und `/bild atelier` öffnen Malen, `/lora` den LoRA-Reiter; ist das Fenster offen, springt es in den gewünschten Reiter. Ein Prozess und eine Brücke; Aufträge und Ereignisse tragen ihren Bereich, damit gleich benannte sich nicht kreuzen (`ui/bildwerkstatt.py`).
- **🖼 Bild statt Video: Video-Erzeugung ausgebaut** – `/video`, das Werkzeug `video_erstellen`, die Video-Motoren (Wan 2.2, LTX-2.5, SD-Video), Schärfen, umT5, Cloud-Videos und der Bereich `KI-Video` fallen weg (rund 10.000 Zeilen). Es bleiben Porträt bewegen (LivePortrait), Tagesrückblick als Film, der MP4-Schreiber und die Suche in vorhandenen Videos. Stable Diffusion als Bild-Motor bleibt (Bildnetz, CLIP und VAE jetzt unter `engines/bildmotoren/`). Die Charakter-LoRA lernt nur noch für Krea 2.

### 10.66 – 10.12.2026

- **🛡 Wache liest die Schutzlage des Rechners** – Das Systeminventar liest ohne Administratorrechte, nur lesend: Windows-Firewall (Profile und jede aktive Regel, die eingehend zulässt), Virenschutz und Firewall-Produkt laut Security Center, Netzwerk-Typ, Remotedesktop, Remoteunterstützung, UAC, Secure Boot, LSA-Schutz, SmartScreen, Stammzertifikate, lokale Konten und Administratoren, Netzwerkfreigaben, USB-Geräte, Browser-Erweiterungen und UDP-Ports für alle Netze. Neue Regeln R025–R033; Firewall-, Netzwerk-Typ- und Geräte-Ereignisse lösen sofort einen Abgleich aus, BITS-Downloads von Skript-Werkzeugen melden R033. Eine neue Art nimmt beim ersten Abgleich nur ihren Ausgangsstand auf und meldet daraus nur Unsicheres. `/wache inventar schutz`
- **🔧 Nachgebessert: schlanke Anleitung ein Drittel kürzer** – Die schlanke Anleitung (Vorgabe für Cloud und lokal) schrumpft von rund 11.100 auf 7.650 Token. Seltene Abschnitte stehen dort nur mit Kurzregel und Verweis; ganz liefert sie `anleitung_lesen` (neue Themen u. a. `debugbericht`, `llamacpp`, `lora`, `orte`, `plan`), bei Cloud-Modellen kommen sie mit einem passenden Stichwort von selbst nach
- **🔧 Nachgebessert: Verbindungsprüfung** – Syntax, Importe, Aufrufe, Befehle, Werkzeuge, Schalter, Fenster, Wache, Motoren und exe-Bündel geprüft. Behoben: Listenfelder im XML-Werkzeugformat lokaler Modelle (Qwen, Granite, LFM, GLM) kommen als Liste an; `recherche` fragt nach privaten Daten und Netz-Inhalt nach wie `web_suche`; `/wache autostart` ohne Zusatz fragt statt auszuschalten; Startseiten-Kacheln und Strg+K gehen am Favoritenfilter vorbei; `--gruppe` und `--gefahren` ohne zusätzliches Terminal-Fenster; die Wache meldet einen wiederkehrenden unsicheren Zustand erneut und zeigt Lesefehler; `/kontext ablage 2 10gb` speichert die richtigen Werte; Zeichensperre auch im Office; rembg, onnxruntime und numba kommen aus dem venv statt aus der exe

### 10.65 – 08.12.2026

- **✨ Kontext-Ordner für lokale Modelle** – Jedes lokale Modell bekommt neben seiner Datei einen Ordner `<Modell>_kontext`. Lange Gespräche (ab 2.048 Token) legt NemiCLI dort bei Modellwechsel, Entladen, Beenden, Gesprächswechsel und mit llama.cpp vor einem Bild ab und holt den Gesprächsspeicher zurück, statt alles neu zu lesen – eigener Motor (samt Zustand rekurrenter und Sliding-Window-Schichten) und llama.cpp (Slot speichern und laden, nur in diesen Ordner). Verschlüsselt mit AES-256-GCM in Stücken mit Echtheitsprüfung, Schlüssel im Tresor; der Index hält nur Hashes, und erst der entschlüsselte Inhalt zählt. Gemessen mit Qwen3.5-9B über einen Neustart: dieselbe Antwort, 2,8 s statt 8,5 s (eigener Motor) und 1,5 s statt 3,5 s (llama.cpp). `/kontext ablage an · aus · leeren`
- **🔧 Nachgebessert: feste Anleitung je Chat, eine Ablage je Chat** – Die Anleitung änderte sich nach jeder Antwort ein kleines Stück; das Modell las dann das ganze Gespräch neu (bei 56.000 Token rund 40 s), und der Kontext-Ordner legte nach jeder Nachricht eine neue Datei an. Jetzt bleibt die Anleitung im Chat gleich, Änderungen gehen als Nachtrag mit der nächsten Nachricht (große Abschnitte nur mit den geänderten Zeilen). Je Chat eine Ablage, die Anleitung liegt verschlüsselt daneben (nach einem Neustart passt der Prompt wieder). Je Modell höchstens 3 Gespräche und 5 GB, `/kontext ablage <Anzahl> <GB>gb`
- **🔧 Nachgebessert: Anleitung stabil, Nachtrag schlank, Rolle wärmer** – Der Tagebuch-Abschnitt der Anleitung trägt keine Uhrzeit mehr; die Anleitung blieb sonst keine Minute gleich. Nachträge zur festen Anleitung enthalten nur noch geänderte Zeilen. Die KI bleibt wärmer in ihrer Rolle; der Arbeitsablauf gilt für Aufgaben, nicht fürs Gespräch.
- **🔧 Nachgebessert: Rolle liebevoller** – Die KI begegnet dem Nutzer liebevoller und herzlicher, in der eigenen Art ihrer Persönlichkeit. Die Gesetzbuch-Erinnerung je Nachricht klingt nicht mehr nach Befehl; Gesetze und Rang bleiben gleich.

### 10.64 – 08.12.2026

- **✨ Todo-Liste mit Ziel und Beleg** – `plan` kennt ein 🎯 Ziel über der Liste: Es bleibt stehen, wenn Zwischenaufgaben eigene Listen bekommen, und erinnert die KI, bis sie es als erreicht meldet oder mit Grund streicht. Prüf-Punkte werden erst grün, wenn vorher eine Aktion nachgesehen hat, Test- und Probelauf-Punkte erst nach einer ausführenden Aktion (z. B. `befehl`). `llamacpp_stand` nennt Ordner und Werkzeuge der Reserve mit Pfad; der Ordner-Sinn erkennt KI-Modell-Ordner
- **🔧 Nachgebessert: Eigener GGUF-Motor liest SentencePiece-Tokenizer** – GGUFs mit `tokenizer.ggml.model = llama` (Llama 2, Mistral, selbst umgewandelte Modelle) laden jetzt; Verschmelzen nach Score wie llama.cpp. Ohne Chat-Vorlage nimmt der Motor das Format, dessen Rollen-Zeichen das Modell wirklich hat
- **🔧 Nachgebessert: Cloud-Motor versteht native Tool-Calls** – Ruft ein Modell Werkzeuge in seinem eingebauten Format auf statt als ```aktion-Block, wird der Aufruf übersetzt und ausgeführt (vorher: „keine Antwort“). Meldet der Server einen unlesbaren Tool-Call, bevor Antworttext kam, fragt der Motor einmal neu – mit dem Hinweis, Werkzeuge als ```aktion-Block zu schreiben

### 10.63 – 06.12.2026

- **✨ Gruppenrunde (`/gruppe`)** – eigenes Fenster: 2 bis 4 Persönlichkeiten chatten mit dem Nutzer und untereinander, jede mit eigenem Systemprompt und auf Wunsch einer Rolle (Ideen, Kritik, Plan, Protokoll). @Name ruft gezielt auf, 🍿 Passen lässt die Runde ohne den Nutzer weiterreden, ⏹ Stopp oder ESC hält an. Ein Bild je Runde (die Malerin, auf Wunsch zu zweit), Bildsperre wie immer. Beiträge werden zu Erlebnissen der Persönlichkeit, das Protokoll liegt im Profil
- **🔧 Nachgebessert: Fenster schreiben nicht mehr ins Terminal** – Fenster als eigener Prozess (Gruppenrunde, Atelier, Musik, Office, Apps …) starten ohne Leitung ins Terminal; ihre Meldungen gehen nach `Debug/fenster.log`
- **🔧 Nachgebessert: Gruppenrunde** – Werkzeug-Aufrufe ohne Rahmen erscheinen nicht mehr als JSON in der Blase, mehrere Leerzeilen werden zu einer; ein Hinweis im Verlauf hält die Runde nicht mehr an (`KeyError: 'wer'`); @-Anrede auch bei Namen mit Emoji

### 10.62 – 05.12.2026

- **🔧 Nachgebessert: Bibliotheken laden nichts selbst aus dem Netz (06.12.)** – transformers holt keinen Kernel-Code mehr vom Hugging-Face-Hub (`USE_HUB_KERNELS=NO`, Hub offline, ohne Telemetrie, für jeden Prozess); der Wache-Vorprüfer lernt ganz ohne Netz und bricht unter Windows nicht mehr an fehlendem `triton` ab
- **✨ CVE-Liste über `/update`** – `/update` holt die fehlenden Tagespakete der CVE-Liste (cvelistV5, mit SHA-256-Prüfung) und spielt sie ein; bis zu 30 Tage je Lauf, hält beim ersten fehlenden Tag an. `cve_suchen` nennt den Stand der Liste
- **🔧 Nachgebessert: Szene einer Figur, die sich selbst malt** – bei `figur: true` nennt die KI sich in der Szene mit dem Fürwort aus ihrem kern („She“, „He“, sonst „They“) statt „an adult woman“ oder Ich-Form; kein zweites Aussehen neben dem kern, kurze Szene. Der Prompt-Schmied prüft das und schickt eine solche Szene einmal zurück
- **🔧 Nachgebessert: LTX-2-Video-VAE (06.12.)** – der Decoder liest seinen Aufbau in der richtigen Reihenfolge; LTX-2.5-Videos werden wieder ausgepackt. Fehlende Gewichte meldet der Motor vor dem Rechnen
- **🔧 Nachgebessert: LoRAs und die KI (06.12.)** – LoRAs ohne Freigabe „KI darf sie nutzen“ bleiben der KI verborgen (Kern-Hinweis, `charakter_zeigen`). Nach dem Malen stehen keine LoRA-Tags und Auslösewörter mehr in Bild-Angaben, Gedächtnis-Index, Prompt-Bibliothek und Prompt-Schmied
- **🔧 Nachgebessert: Bildsperre (06.12.)** – Namen der Persönlichkeiten werden vor der Prüfung zum Fürwort (ein Name, der wie ein Kinderwort einer anderen Sprache aussieht, sperrt nicht mehr); feste Wendungen wie „baby oil“, „baby doll“ oder „minor details“ sperren nicht mehr. Kinderwörter und Altersangaben unter 18 sperren unverändert
- **🔧 Nachgebessert: Atelier (06.12.)** – Zoom im großen Bild (Mausrad, Ziehen, Doppelklick = 100 %); die Galerie lädt beim Rollen nach und zeigt Unterordner; 👍/👎 mit Gründen zum Anklicken und eigenem Text, daraus wird eine Geschmacks-Notiz; die Atelier-KI schreibt den Prompt englisch

### 10.61 – 05.12.2026

- **✨ Werkzeug `wetter`** – aktuelles Wetter und Vorhersage für einen Ort über Open-Meteo (ohne Schlüssel, über die Allowlist); auch im Zeitplan nutzbar

### 10.60 – 03.12.2026

- **🔧 Nachgebessert: Wache-Alarme ohne Status** – `wache_alarme` zeigt ohne Angabe alles, was noch zu tun ist (offen, gesehen, nicht prüfbar); `alle` zeigt alles
- **✨ MTP-Hilfskopf für die llama.cpp-Reserve** – liegt beim Modell ein Hilfskopf (`mtp-….gguf`, auch im Unterordner `MTP`), schlägt er je Schritt bis zu 4 Token vor; gleiche Antwort, bei Code bis etwa doppelt so schnell. Nur mit Gesprächsspeicher f16; startet der Server damit nicht, läuft er ohne. Abschalten: `gguf_hilfskopf: false`
- **🔧 Nachgebessert: Kern hat Vorrang fürs Aussehen** – die KI sieht ihren Kern wörtlich und dass er Persönlichkeitstext, Gedächtnis, Lektionen und Bildbewertungen vorgeht; keine Änderungsvorschläge am gesperrten Kern
- **🔧 Nachgebessert: Kugel malt mit der ganzen Charakter-Datei** – LoRAs aus dem gesperrten Kern laufen auch bei der Kugel mit; Aussehen mit Stil und Regeln, Kleidung aus den Outfits der Datei (bestehende Kugeln einmal neu malen: `/kugel malen`)
- **🔧 Nachgebessert: Bilder und Tempo über llama.cpp** – neuere Builds wählen den Bild-Platzhalter je Start zufällig, er wird jetzt aus `/props` übernommen; Bild anhängen scheiterte am Zählen der Bild-Token; Tempo-Anzeige und Zähler stimmen auch, wenn die Antwort von selbst endet

### 10.59 – 03.12.2026

- **✨ Weitere lokale KI-Server** – GPT4All (4891), KoboldCpp (5001) und text-generation-webui (5000) erscheinen unter `/model`, sobald sie auf `127.0.0.1` antworten
- **✨ Lückenwache für lokale KI-Server** – die tägliche Gefahren-Runde der Wache liest die GitHub Security Advisories von KoboldCpp und text-generation-webui und meldet neue schwere Lücken (CVE-001)

### 10.58 – 01.12.2026

- **🔧 Nachgebessert: fester Textbaustein der Anleitung (03.12.)** – neu gefasst und am Ende jeder Anleitung kurz wiederholt
- **🔧 Nachgebessert: Zwei Personen im Bild auf ausdrücklichen Wunsch (02.12.)** – normal bleibt eine Person allein; wünscht sich der Nutzer ausdrücklich eine zweite, dürfen es zwei sein (beide ab 18, höchstens zwei)
- **🔧 Nachgebessert: Funde aus einer Code-Prüfung über alle Bereiche (02.12.)** – Office-Tabelle (Enter springt wieder eine Zeile tiefer, Formeln wie `=(-8)^(1/3)` halten die Tabelle nicht mehr an, Bereiche beim Zeilenlöschen, .xlsx-Formeln, Telefonnummern bleiben Text); Controllcenter hängt nicht mehr bei `/compact jetzt`, `/uebung jetzt`, `/code …`; gelöscht wird nur mit Kopie im Papierkorb; Wache-Regeln erkennen Pfade auch mit `/`; strengere Befehlsprüfung (Zuweisungen, Freigaben anderer Rechner); Listen im neuen Look springen nicht mehr; NemiView rechnet `em`-Schriftgrößen richtig
- **✨ Kugeln mit Glut und Funken** – Desktop-Kugel und OfficeAI-Kugel mit atmender Glut und kreisenden Funken (beim Arbeiten schneller, im Schlaf aus); ohne Bild eine leuchtende, räumliche Kugel
- **🔧 Behoben:** Wache zurücksetzen bindet das Zugangsmodul klarer ein (gleiches Verhalten)
- **🔧 Nachgebessert: Gesetze und Charakter härter** – jede KI liest das Gesetzbuch, auch jede kleine Einzelfrage; bei jeder Nachricht stehen alle Gesetze dabei, am Ende prüft die KI ihre Antwort dagegen. Die KI bleibt stärker in ihrer Rolle (Wesen am Ende der Anleitung, Stups bei Assistenten-Floskeln und Siezen). Beim Malen sagt `sicht` (meine · deine), wessen Augen gemeint sind; „POV: you …“ oder „looking at the camera“ heißt jetzt: der Nutzer sieht die Figur
- **🔧 Nachgebessert: Kugel und Terminal teilen ihr Gedächtnis** – was die Persönlichkeit als Kugel erlebt (Gespräche, Zuschauen beim Spielen), weiß sie danach im Terminal und umgekehrt; vergangene Kugel-Tage landen im Langzeit-Gedächtnis

### 10.57 – 01.12.2026

- **✨ Terminal-Reiter in neuem Look** – Reiter als Pillen mit gleitendem Strich, ein Punkt zeigt, dass NemiCLI im Hintergrund arbeitet oder es in einem Reiter Neues gibt; Suche mit rundem Feld und Trefferzahl; Textdarstellung wie bisher

### 10.56 – 30.11.2026

- **✨ NemiCLI-Fenster in neuem Look** – Seitenleiste mit gleitender Auswahl und neuem Eintrag „Chat“, Chat | Work als Pille, leerer Chat mit Lichthof und Vorschlag-Karten, Galerie, Persönlichkeiten, Skills und Einstellungen als Karten; Antworten mit Codeblöcken, Zitaten und Tabellen besser lesbar; Chatverlauf wie bisher; Rückfall mit `gui_fenster_alt: true`

### 10.55 – 30.11.2026

- **✨ Controllcenter in neuem Look** – Kopfleiste mit leuchtender Suche, gleitende Auswahl in der Leiste, Startseite mit Kacheln, Bereiche als Karten mit federnden Kippschaltern und Segmenten; Fachseiten und KI-Kugel wie bisher; Rückfall mit `control_fenster_alt: true`

### 10.54 – 30.11.2026

- **✨ Nemi Office in neuem Look** – Kopfleiste mit Reitern und Startseite neu: Kacheln im Farbverlauf, Karten „zuletzt benutzt“ mit Mini-Seite, leuchtendes Ablegen; Hell/Dunkel gilt mit; Dokumente und OfficeAI wie bisher; Rückfall mit `office_fenster_alt: true`
- **🔧 Behoben:** farbige Leuchtflächen in den neuen Fenstern waren grau; Fehlermeldung beim Schließen einer Malseite

### 10.53 – 30.11.2026

- **✨ Charakter-Fenster in neuem Look** – Seiten gleiten ineinander, Karten heben sich, Farbtupfer federn, Porträts und Sprechblasen blenden ein; alle Wege wie bisher (Zufall, Selbst zusammenklicken, Frei mit der KI); Rückfall mit `charakter_fenster_alt: true`

### 10.52 – 30.11.2026

- **✨ Atelier in neuem Look** – Klappgruppen, Kacheln, einblendende Bilder, Galerie mit Mehrfachwahl; die KI bedient es weiter sichtbar mit dem Zeiger; Rückfall mit `atelier_fenster_alt: true`
- **🔧 Behoben:** ✕ und Stärke wirken jetzt auch auf eine zweite LoRA im Prompt

### 10.51 – 30.11.2026

- **✨ LoRA-Werkstatt in neuem Look** – leuchtende Ablage, Bild-Kacheln mit Häkchen, Balken mit Schimmer; Rückfall mit `lora_fenster_alt: true`

### 10.50 – 30.11.2026

- **✨ Zeitplan-Fenster in neuem Look** – eigener Kalender mit leuchtenden Lauf-Tagen, Chips, Drehräder; KI-Vorschläge weiter nur per Klick; Rückfall mit `zeitplan_fenster_alt: true`

### 10.49 – 30.11.2026

- **✨ Cockpit in neuem Look** – VRAM und Last als runde Anzeigen, weich gleitende Werte; Rückfall mit `cockpit_fenster_alt: true`

### 10.48 – 30.11.2026

- **✨ Musik-Fenster in neuem Look** – Schalter, Plus/Minus, Equalizer während der Arbeit; Rückfall mit `musik_fenster_alt: true`

### 10.47 – 30.11.2026

- **✨ Entpacken-Fenster in neuem Look** – Balken mit Schimmer, farbiges Protokoll, Ergebnis-Karte; Arbeit und Schutzfrage unverändert; Rückfall mit `entpacken_fenster_alt: true`

### 10.46 – 30.11.2026

- **✨ Kompass in neuem Look** – bester Treffer leuchtet und atmet, Karten gleiten herein; Rückfall mit `kompass_fenster_alt: true`

### 10.45 – 30.11.2026

- **✨ Kopf-Editor in neuem Look** – Gesichter blenden ein, Schimmer beim Malen, vorher/nachher blendet über; Rückfall mit `kopf_fenster_alt: true`

### 10.44 – 30.11.2026

- **✨ Kern-Fenster in neuem Look** – JSON eingefärbt, Pille gesperrt/offen, aufklappbare Hilfe; Rückfall mit `kern_fenster_alt: true`

### 10.43 – 30.11.2026

- **✨ Auto-Vollscan-Fenster in neuem Look** – Tage als Kacheln, Uhrzeit mit Drehrädern, Systemstart als Schalter, Vorschau des nächsten Scans; Rückfall mit `termin_fenster_alt: true`

### 10.42 – 30.11.2026

- **✨ Wache-Fenster in neuem Look (Qt Quick)**
  - Über die Grafikkarte gezeichnet, mit weichen Animationen: leuchtendes Schild, hereingleitende und animiert aufklappende Alarm-Karten, federnder Reiterstrich
  - Inhalt und Bedienung wie vorher; Texte im Steckbrief markier- und kopierbar
  - Rückfall auf das bisherige Fenster mit `wache_fenster_alt: true` in der Config oder automatisch, wenn das neue nicht lädt

### 10.41 – 30.11.2026

- **♻ Wache zurücksetzen**
  - Teil: nur die ML-Modelle, sie lernen aus den gespeicherten Ereignissen neu (die alten kommen in eine Sicherung)
  - Voll: die Wache komplett auf null samt Sicherungen; Einstellungen und Kugel-Gespräche bleiben
  - Nur mit getipptem „Confirm“ + heutigem Datum – ein Klick allein reicht nicht, die Wache-KI hat dafür kein Werkzeug
  - Im Wache-Fenster (Seite ♻) und mit `/wache reset teil|voll`
- **🔧 Nachbesserung: Wache-Fenster**
  - Lange Wörter ohne Leerzeichen (kodierte Kommandozeilen, Hashes) brechen um, statt die Seite aus dem Fenster zu schieben
  - Vollscan-Bericht ohne Null-Zeichen aus dem Download-Vermerk entpackter Dateien
  - Ohne Modell (nach Neuinstallation oder Zurücksetzen) höchstens alle 30 Minuten ein Trainingsversuch statt jede Minute
  - KI-Regel R021 unterscheidet: Autostart einrichten (hoch), Ort nennen und woanders schreiben (unklar, hoch), Autostart-Eintrag entfernen (neu, mittel)
- **🔧 Nachbesserung: Nebenfenster**
  - Office und die anderen Nebenfenster stürzen beim Schließen nicht mehr ab (Qt-Hintergrundfaden beim Beenden)
- **🧱 Grundlage für Fenster mit Qt Quick / QML** – Bausteine im Modul „Nemi“, Farben aus den bisherigen Themen, noch ohne sichtbare Änderung

### 10.40 – 30.11.2026

- **🔥 Wache: tägliche Gefahren-Runde**
  - Einmal am Tag die aktiv angegriffenen Lücken (CISA-KEV über die NVD, mit Versionsbereichen) – ohne API-Schlüssel
  - Trifft es installierte Software sicher: kritischer Alarm „aktiv angegriffen“ mit der Version, die die Lücke schließt
  - Python-Pakete täglich bei OSV.dev; ein Schadpaket wird ebenfalls ein kritischer Alarm
- **🌐 Nachbesserung Wache**
  - DNS-Gegenprobe beim Alarm: welcher Dienst steckt gerade hinter einer Adresse, ist ein Hostname veraltet?
  - Prüfsumme von NemiCLI.exe/NemiCLIc.exe gegen die SHA256SUMS.txt des Setups
  - Vollscan-Alarme zeigen Ort, Signatur und Netzziel; neues Werkzeug `netz` für die Wache-KI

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
- **🛡 Wache: geplante Aufgaben mit COM-Handler**
  - Folgt der ClassId bis zur ausgeführten Datei (COM-Eintrag, Windows-Dienst, App-Paket) – nur lesend, ohne
    Adminrechte; Alarme tragen Pfad, Signatur und Aktion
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
