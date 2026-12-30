"""netz_grundstock.py – mitgelieferte Notizen für das Wissensnetz (wissensnetz.grundstock).

Je Notiz: "## <art> | <Titel>", darunter der Text. Neue Notizen anhängen und STAND erhöhen; ein geänderter Titel gilt
als neue Notiz. Nur Geprüftes, neutral und ohne Charaktere.
"""
from __future__ import annotations

import re

STAND = 1

_TEXT = r"""## bild | Krea 2: so liest es den Prompt
Krea 2 liest mit einem Sprachmodell. Ganze englische Sätze wirken, Schlagwortlisten nicht. Reihenfolge: Bildart und Einstellung, Motiv, Details, Licht, Hintergrund. Gewichtsklammern wie (word:1.3) und Qualitätswörter wie masterpiece oder 8k bringen nichts.
## bild | Krea 2: Verneinungen vermeiden
Krea 2 Turbo hat keinen Gegen-Prompt, „no“ und „without“ wirken kaum und holen das Unerwünschte oft erst ins Bild. Positiv sagen, was zu sehen sein soll: statt „no blur“ besser „sharp focus throughout“, statt „no people“ besser „an empty, deserted street“.
## bild | Krea 2: Länge des Prompts
Unter 12 Wörtern wird das Bild beliebig. Gut sind 40 bis 80 Wörter mit genauen Dingen: Material, Lichtrichtung, Objektiv, Ort. Das Wichtigste steht vorn. Mehr als 120 Wörter verwässern die Szene.
## bild | Krea 2: Ansicht nicht widersprechen
Eine Ansicht von hinten und zugleich ein Blick direkt in die Kamera widersprechen sich, das Modell malt dann meist von vorn. Eine Richtung wählen. Mit „seen from behind, glancing over the shoulder“ geht beides zusammen.
## bild | Schrift im Bild
Text, der im Bild stehen soll, kurz halten und in Anführungszeichen setzen, dazu Ort und Art nennen: A wooden shop sign above the door reads "Open", painted in simple white capital letters. Ein bis drei Wörter gelingen am sichersten.
## bild | Z-Image: kurze Prompts
Z-Image Turbo rechnet 9 Schritte ohne CFG und mag kurze, klare englische Sätze. Ein Gegen-Prompt wirkt erst mit CFG über 1, dann dauert jeder Schritt doppelt so lang.
## bild | Stable Diffusion: anders prompten als Krea
SDXL und SD 1.5 arbeiten gut mit kurzen Schlagwortgruppen und einem Gegen-Prompt (Feld neg). SDXL in 1024×1024 mit 28 Schritten und CFG 5, SD 1.5 in 512×768 mit 25 Schritten und CFG 7. Viel größere Formate erzeugen leicht doppelte Motive.
## bild | Licht: weiches Fensterlicht
Soft natural window light falls from the left, with gentle shadows on the opposite side and a calm, quiet mood. Passt zu Porträts, Stillleben und Innenräumen. Die Seite des Lichts immer nennen, sonst wirkt es flach.
## bild | Licht: goldene Stunde
Warm golden hour light comes from low behind the scene, long shadows stretch across the ground, and dust glows in the air. Passt zu Feldern, Strand und Straßen. Kurz nach Sonnenaufgang oder vor Sonnenuntergang.
## bild | Licht: blaue Stunde
Blue hour after sunset, deep blue sky, warm lights glowing in the windows, soft reflections on the ground. Der Gegensatz aus kaltem Himmel und warmen Fenstern trägt das Bild. Stark bei Städten, Häfen und Schnee.
## bild | Licht: Neon bei Nacht
A narrow street at night after rain, pink and cyan neon signs reflecting on wet asphalt, light haze, 35mm lens, cinematic mood. Der nasse Boden verdoppelt das Licht. Zwei Neonfarben reichen, mehr wirkt unruhig.
## bild | Licht: Kerzen
The room is lit only by candles, warm flickering light, deep soft shadows, the background fading into darkness. Lichtquelle im Bild nennen, dann stimmen Richtung und Farbe. Für gemütliche oder geheimnisvolle Szenen.
## bild | Licht: Gegenlicht mit Randlicht
Strong backlight outlines the subject with a thin bright rim, the background glows, the foreground stays slightly dark. Trennt das Motiv klar vom Hintergrund. Gut mit Nebel, Staub oder Regen.
## bild | Licht: Studio mit einer Softbox
Clean studio photograph, one large softbox from the upper left, plain light grey background, soft shadow under the object, sharp focus. Das ruhige Licht für Produkte und einfache Porträts.
## bild | Licht: Rembrandt
Dramatic portrait light from a high side angle, one side bright, the other in shadow with a small triangle of light, dark background. Wirkt ernst und malerisch. Nur eine Lichtquelle nennen.
## bild | Licht: bedeckter Himmel
Overcast daylight, soft and even, with muted colors and hardly any shadows. Zeigt Farben und Material ehrlich. Gut für Architektur, Natur und ruhige Dokumentarbilder.
## bild | Licht: Mondlicht im Wald
Cold moonlight falls through tall trees, thin mist between the trunks, cool blue highlights, deep shadows, a quiet mysterious mood. Ein kleiner warmer Lichtpunkt, etwa eine Laterne, gibt dem Blick ein Ziel.
## bild | Licht: Lichtstrahlen
Visible sunbeams fall through a high window into a dusty room, bright shafts of light, floating dust particles, dark corners. Staub, Nebel oder Rauch erwähnen, sonst bleiben Strahlen unsichtbar.
## bild | Kamera: 85 mm für Porträts
Portrait photograph with an 85mm lens at f/1.8, shallow depth of field, sharp focus on the subject, softly blurred background. Natürliche Proportionen, das Motiv löst sich vom Hintergrund.
## bild | Kamera: 35 mm für Szenen
Documentary photograph with a 35mm lens, the subject placed in its surroundings, natural perspective, deep enough focus to read the room. Für Straße, Alltag und Menschen in ihrer Umgebung.
## bild | Kamera: Weitwinkel
Wide angle shot with a 20mm lens from a low position, strong foreground, large sky, great sense of space. Etwas Interessantes nah in den Vordergrund setzen, sonst wirkt das Bild leer.
## bild | Kamera: Makro
Extreme macro close-up, tiny details clearly visible, very shallow depth of field, soft creamy background. Für Tropfen, Blüten, Insekten und Münzen. Nur einen scharfen Punkt nennen.
## bild | Kamera: Tele staucht den Raum
Telephoto shot with a 200mm lens, compressed perspective, layers of the landscape stacked behind each other, distant background appears large. Für Berge, Straßenschluchten und Tiere.
## bild | Blickwinkel: tief und hoch
Low angle shot: Das Motiv wirkt groß und mächtig. High angle shot: Es wirkt klein und zart. Overhead view straight down: grafisch, gut für Tische, Essen und Karten. Den Winkel am Anfang des Prompts nennen.
## bild | Einstellungsgrößen auf Englisch
Close-up: ganz nah. Medium shot: bis zur Mitte. Full-length shot: von Kopf bis Fuß. Wide shot: viel Umgebung. Establishing shot: der ganze Ort. Für ganze Menschen Hochformat wählen und den Boden erwähnen.
## bild | Bildaufbau: Drittelregel
The subject stands in the left third of the frame, with open space on the right in the direction of the gaze. Freiraum in Blickrichtung wirkt ruhig, eine Mitte mit Symmetrie wirkt feierlich.
## bild | Bildaufbau: führende Linien
A long road leads the view from the foreground to the subject in the distance. Auch Geländer, Flure, Schienen und Ufer führen den Blick. Gibt flachen Szenen Tiefe.
## bild | Bildaufbau: Rahmen im Rahmen
The scene is framed by a dark doorway in the foreground, with a bright garden beyond. Türen, Fenster, Äste oder Bögen als Rahmen geben Tiefe und lenken auf das Motiv.
## bild | Bildaufbau: drei Ebenen
Vordergrund, Mitte und Hintergrund getrennt beschreiben: Blurred flowers in the foreground, a wooden bridge in the middle, misty mountains in the background. So entsteht räumliche Tiefe.
## bild | Stimmung: Nebel über dem See
Early morning fog drifts over a still lake, soft diffused light, muted blue and grey palette, a lonely wooden pier, very calm atmosphere. Nebel vereinfacht den Hintergrund und verzeiht viel.
## bild | Stimmung: Regen
Heavy rain at dusk, drops streaking down the window glass, blurred city lights behind, cool tones with one warm lamp. Regen braucht Licht von hinten oder nasse Flächen, damit man ihn sieht.
## bild | Stimmung: Winter
Fresh snow covers a quiet village, warm light glowing from the windows, light snowfall, blue shadows, clear cold air. Warmes Licht gegen blauen Schnee ist der Kern der Stimmung.
## bild | Farben: Orange und Blau
Cinematic color grading with warm orange highlights and teal shadows. Der Klassiker aus dem Kino, weil sich die Farben ergänzen. Passt zu Abendszenen, Städten und Action.
## bild | Farben: eine Farbe trägt das Bild
A muted, almost grey scene with one single red umbrella as the only strong color. Ein kräftiger Farbpunkt lenkt den Blick sicherer als jedes Detail.
## bild | Farben: Pastell
Soft pastel palette of light pink, mint and cream, bright even light, clean shapes, dreamy atmosphere. Für Süßes, Kinderzimmer, Frühling und verspielte Szenen. Harte Schatten weglassen.
## bild | Stil: analoger Film
Shot on analog 35mm film, visible fine grain, slightly faded colors, warm highlights, soft contrast. Nimmt den glatten Computer-Look weg und wirkt sofort echter.
## bild | Stil: Schwarzweiß
Black and white photograph, high contrast, rich dark tones, strong side light, visible texture. Ohne Farbe tragen Form, Licht und Oberfläche. Ein klares Hauptmotiv wählen.
## bild | Stil: Aquarell
Loose watercolor painting on textured paper, soft wet edges, light washes, white paper showing through, delicate pencil lines. Papierstruktur und freie Stellen erwähnen, sonst wird es ein glattes Digitalbild.
## bild | Stil: Ölgemälde
Classical oil painting, visible thick brush strokes, warm varnished tones, dramatic side light, dark background, canvas texture. Pinselstriche und Leinwand nennen macht den Unterschied zum Foto.
## bild | Stil: Anime-Szene
Anime illustration, clean line art, cel shading, vivid sky with large clouds, detailed background, soft evening light. Bei gezeichneten Bildern keine Kamera-Technik mischen, das zieht Richtung Foto.
## bild | Stil: Comic
Comic book panel, bold ink outlines, flat colors, halftone dots, dynamic low angle, strong shadows. Für mehrere Felder mit gleicher Hauptperson ist comic_malen besser als ein einzelnes Bild.
## bild | Stil: isometrische Miniatur
Isometric miniature scene, a tiny cozy bookshop on a floating square base, soft studio light, clean pastel background, clay-like material. Ein einzelnes Gebäude oder Zimmer wirkt am besten.
## bild | Stil: Pixelgrafik
Pixel art scene in 16-bit video game style, limited color palette, crisp square pixels, side view of a small castle at sunset. Wenige Farben und eine einfache Ansicht nennen.
## bild | Stil: Logo und Icon
Simple flat vector icon of a fox head, bold clean shapes, two colors, centered on a plain white background, generous empty space. Kein Verlauf, keine Szene, nur ein Motiv.
## bild | Stil: Papierschnitt
Layered paper cut illustration, several depth levels of colored paper, soft shadows between the layers, a forest with a small deer in the middle. Die Schatten zwischen den Lagen erzeugen den Effekt.
## bild | Motiv: Essen
Food photograph of a bowl of ramen on a dark wooden table, steam rising, soft side light from a window, 50mm lens, shallow depth of field, small garnish in sharp focus. Seitenlicht und Dampf machen appetitlich.
## bild | Motiv: Produktfoto
Product photograph of a glass perfume bottle on a stone surface, clean gradient background, softbox light from the side, crisp reflections, sharp focus. Ein Gegenstand, ein Untergrund, ein Licht.
## bild | Motiv: gemütliches Zimmer
A cozy living room in the evening, warm lamp light, knitted blanket on the sofa, books on wooden shelves, rain on the window, 35mm lens, calm mood. Drei bis fünf konkrete Dinge reichen.
## bild | Motiv: Altbau und Architektur
Architectural photograph of an old staircase, straight vertical lines, soft daylight from above, symmetrical composition, worn wood and wrought iron, sharp focus throughout.
## bild | Motiv: Landschaft
Wide landscape at sunrise, a winding river leading to snowy mountains, wildflowers in the foreground, layers of mist, soft warm light on the peaks. Weg, Fluss oder Zaun führen den Blick.
## bild | Motiv: Weltraum
A small astronaut stands on a grey rocky plain, a giant ringed planet filling the sky, hard sunlight from the side, black space, tiny stars, sense of enormous scale. Kleines Motiv, riesiger Himmel.
## bild | Motiv: Fantasy-Burg
A huge castle on a cliff above the clouds, narrow stone bridge, warm lights in the towers, stormy evening sky with one break of golden light, epic wide shot. Eine Lichtlücke lenkt auf die Burg.
## bild | Motiv: Cyberpunk-Stadt
Dense futuristic city at night, towering buildings with glowing signs, flying traffic, wet street market below, steam, cyan and magenta light, wide shot from a balcony, cinematic.
## bild | Motiv: Unterwasser
Underwater scene, sunbeams falling through clear turquoise water, colorful coral in the foreground, a sea turtle gliding past, floating particles, soft blue background fading into depth.
## bild | Motiv: Katze am Fenster
A grey cat sits on a windowsill, soft morning light from outside, dust in the air, blurred plants in the background, 85mm lens, shallow depth of field, peaceful mood.
## bild | Motiv: Hund in Bewegung
A happy dog runs through shallow water at the beach, drops frozen in the air, fast shutter speed, low angle, warm evening light, blurred sea in the background.
## bild | Motiv: Auto
A classic car parked on a wet city street at night, reflections of neon signs on the polished paint, low angle, 50mm lens, light fog, cinematic mood. Spiegelungen zeigen die Form.
## bild | Pose: ruhig stehend
The person stands relaxed with the weight on one side, hands in the pockets, looking calmly to the side, full-length shot with the floor visible. Gewicht auf einer Seite wirkt natürlicher als gerade stehen.
## bild | Pose: sitzend am Tisch
The person sits at a small café table, leaning forward slightly, both hands around a warm cup, gentle smile, looking out of the window. Hände mit einer Aufgabe gelingen besser als leere Hände.
## bild | Pose: in Bewegung
The person walks towards the camera through falling leaves, mid-step, wind blowing, natural candid moment, 85mm lens. „Mid-step“ und „candid“ nehmen das Gestellte.
## bild | Hände im Bild gelingen besser
Hände eine einfache Aufgabe geben: holding a cup, resting on the table, in the pockets. Verschränkte Finger und viele Gegenstände meiden. Im weiten Bild fallen Fehler weniger auf als in der Nahaufnahme.
## bild | Hintergrund einfach halten
Der Hintergrund braucht einen Ort und zwei, drei Dinge, mehr nicht: a quiet library with tall shelves and one green lamp. Lange Listen führen zu Durcheinander und nehmen dem Hauptmotiv Schärfe.
## bild | Material genau benennen
Statt „detailed“ das Material nennen: rough stone, brushed metal, cracked paint, frosted glass, worn wood, wet asphalt. Genaues Material bringt sichtbar mehr als jedes Qualitätswort.
## bild | Gleiches Bild gezielt ändern
Den Seed festhalten und nur eine Sache im Prompt ändern, zum Beispiel das Licht. So sieht man, was diese Änderung bewirkt. Neuer Seed nur, wenn der Aufbau insgesamt nicht passt.
## bild | Format passend wählen
Hochformat für stehende Menschen und Türme, Querformat für Landschaft und Gruppen, Quadrat für Icons und Produkte. Ein stehender Mensch im Querformat wird oft abgeschnitten oder klein.
## bild | Baukasten für Bildprompts
[Bildart und Einstellung] of [Motiv mit einer Handlung], [zwei genaue Details], in [Ort mit zwei Dingen]. [Lichtquelle, Richtung, Farbe]. [Objektiv und Schärfe]. [Stimmung und Farbpalette]. Beispiel: Medium shot of a baker lifting fresh bread from a stone oven, flour in the air, in a small village bakery. Warm firelight from the right. 50mm lens, shallow depth of field. Cozy, earthy palette.
## werkzeug | datei_lesen: lange Dateien in Stücken
datei_lesen (pfad) liefert lange Dateien in Stücken. Die Kürzung nennt die Zeile, bei der es weitergeht: denselben pfad noch einmal mit ab. Nicht Get-Content nehmen.
## werkzeug | datei_bearbeiten: erst lesen, dann ersetzen
datei_bearbeiten braucht pfad, suchen, ersetzen. suchen muss Zeichen für Zeichen zum Dateitext passen, mit Einrückung. Deshalb die Stelle vorher mit datei_lesen holen und eine kurze, eindeutige Stelle wählen.
## werkzeug | datei_schreiben überschreibt alles
datei_schreiben (pfad, inhalt) legt an oder ersetzt die ganze Datei. Für kleine Änderungen datei_bearbeiten nehmen. Überschriebenes liegt 30 Tage im NemiCLI-Papierkorb, der Nutzer holt es mit /undo zurück.
## werkzeug | dateien_suchen und inhalt_suchen
dateien_suchen findet Dateinamen (muster „*.py“, optional pfad). inhalt_suchen findet Text in Dateien (muster als Text oder Regex, optional pfad und glob). Name unbekannt: erst nach dem Inhalt suchen.
## werkzeug | verschieben, datei_kopieren, oeffnen
verschieben (von, nach) verschiebt oder benennt um. datei_kopieren (von, nach) kopiert Dateien und Ordner. oeffnen (pfad) zeigt Bild, Dokument oder Ordner im Standardprogramm, startet aber keine Programme oder Skripte.
## werkzeug | loeschen mit Netz
loeschen (pfad) fragt vorher. Gelöschtes liegt 30 Tage im NemiCLI-Papierkorb, /undo holt es zurück. Wie viele Dateien je Sitzung gelöscht werden dürfen, legt der Nutzer mit /limit fest.
## werkzeug | befehl: PowerShell richtig nutzen
befehl führt PowerShell aus, keine cmd-Syntax (start "", dir /s und copy gehen schief). Mehrzeiliges direkt ins Feld schreiben, nie eine .ps1 dafür anlegen. Mehrere Befehle mit ; trennen. Nur nehmen, wenn kein festes Werkzeug passt.
## werkzeug | befehl im Hintergrund
Lange Befehle wie Tests, Builds und Installationen mit hintergrund: true starten. Die Antwort kommt sofort, das Ergebnis bei einer der nächsten Nachrichten. Stand und Anhalten über aufgaben. Endet NemiCLI, endet auch der Befehl.
## werkzeug | Lokale Dienste ansprechen
In befehl ist http:// gesperrt. Ein Dienst auf dem eigenen Rechner geht mit dem Codewort lokal:PORT, zum Beispiel Invoke-RestMethod lokal:11434/api/tags. Welche Ports frei sind, bestimmt der Nutzer mit /web lokal.
## werkzeug | abfragen: den Rechner nur lesend ansehen
abfragen mit was: prozesse, prozess (pid), verbindungen, dienste, autostart, aufgaben, software, signatur, hash, datei, registry, laufwerke, system, netz, ereignisse, nutzer, umgebung, proxy. Läuft ohne Rückfrage und ist sicherer als PowerShell. Eine Sache je Aufruf.
## werkzeug | code_ausfuehren: fremden Code testen
code_ausfuehren startet Python in der Sandbox: mit Internet, ohne Zugriff auf Dateien des Nutzers. Zum gefahrlosen Ausprobieren. Eigene Projekte laufen über befehl. Zeitgrenze höchstens 300 Sekunden.
## werkzeug | Pakete: Sandbox oder Projekt
paket_installieren legt Pakete nur in die Sandbox. Für ein Projekt über befehl ins venv: venv\Scripts\python.exe -m pip install NAME. Meldet ein Projekt ModuleNotFoundError, liegt das Paket meist am falschen Ort.
## werkzeug | pdf_erstellen: schönes PDF aus Markdown
pdf_erstellen (pfad, inhalt, optional titel) setzt Markdown als PDF mit Seitenzahlen: Überschriften, Listen, Tabellen, Code, Trennlinien und Bilder als PNG oder JPEG. Für .md und .txt dagegen datei_schreiben.
## werkzeug | web_suche und web_lesen zusammen
web_suche liefert nur Titel und Schnipsel. Zahlen, Versionen, Preise und Zitate erst mit web_lesen auf der Seite nachlesen. Lange Seiten kommen in Teilen: teil: 2 oder ganz: true. Am Ende die wirklich gelesene Adresse nennen.
## werkzeug | web_wiki für Definitionen
web_wiki (suche) ist der schnellste Weg für Begriffe, Personen, Orte und Überblick. Für aktuelle Nachrichten, Preise und Fehlermeldungen besser web_suche.
## werkzeug | fach_suche: die richtige Quelle
quelle arxiv für Forschung und KI, pubmed für Medizin, github für Projekte, stackoverflow für Programmierfehler, openalex für Fachliteratur allgemein. Suchbegriffe auf Englisch bringen mehr Treffer.
## werkzeug | recherche: gründlich mit Bericht
recherche (frage, tiefe 1–3) plant Teilfragen, liest mehrere Quellen und schreibt einen Bericht mit Quellen nach Berichte/. Für Vergleiche und Kaufentscheidungen. Für eine einzelne Zahl reicht web_suche.
## werkzeug | wetter abfragen
wetter (ort, bei Postleitzahl auch land wie DE, tage 1–7) zeigt jetzt und Vorhersage mit Temperatur, Regenwahrscheinlichkeit und Wind. Der Ort geht an Open-Meteo, deshalb nur einen Ort nehmen, den der Nutzer nennt.
## werkzeug | erinnern: Wecker im Chat
erinnern mit text und in_minuten oder um („14:30“, „morgen 8:00“). Wiederholen mit alle („täglich“, „2 tage“). Ohne fuer gilt es dem Nutzer, mit fuer: "selbst" arbeitet die KI den Text zur Zeit ab. Ohne Felder: offene zeigen, loeschen=Nummer entfernt.
## werkzeug | zeitplan: Aufträge ohne offenes Fenster
zeitplan anlegen mit name, wann („täglich 09:00“, „wöchentlich montag 08:30“) und auftrag. Läuft nur mit Suchen und Lesen, ohne Dateien und Befehle. Den Auftrag vollständig schreiben, es gibt niemanden zum Nachfragen. Eingetragen ist er erst nach dem Klick des Nutzers.
## werkzeug | erinnern oder zeitplan?
Kurze Erinnerung, solange NemiCLI offen ist: erinnern. Regelmäßiger Bericht, auch bei geschlossenem Fenster: zeitplan. Ein Termin im Kalender gehört in den Planer von Nemi Office (/office).
## werkzeug | bild_ansehen und bild_fragen
bild_ansehen (pfad) holt ein Bild ins Gespräch, in der nächsten Runde ist es zu sehen. Sieht das Modell selbst keine Bilder, beantwortet bild_fragen eine gezielte Frage. Genau fragen: „Welche Zahl steht rechts unten?“
## werkzeug | bildschirm_ansehen
Macht nach Bestätigung ein Foto vom Bildschirm. Nur nehmen, wenn der Nutzer darum bittet. Mit alle_monitore: true kommen alle Bildschirme. Eine Fehlermeldung als kopierter Text ist genauer als ein Foto.
## werkzeug | bild_malen: Grundregeln
prompt immer auf Englisch, nur lateinische Buchstaben, keine Emojis. Welche Felder gelten, hängt vom aktiven Bildmodell ab und steht unter „Womit du gerade malst“. Das fertige Bild wird gespeichert und geöffnet.
## werkzeug | bild_serie statt vieler Einzelbilder
bild_serie (varianten als Liste) malt bis zu 10 Bilder in einem Auftrag mit gleichem Seed. Mit raster „2x2“ oder „3x3“ entsteht dazu ein Übersichtsbild, mit pruefen sieht der Bildbeschreiber jedes Bild nach.
## werkzeug | comic_malen: Bildgeschichte
panels ist eine Liste aus 1–9 Feldern: szene auf Englisch, text auf Deutsch, art sprechblase oder erzaehler. Gleicher Seed in allen Feldern. Je Feld eine klare Handlung und ein kurzer Satz.
## werkzeug | bild_bewerten: Geschmack merken
Sagt der Nutzer, was an einem Bild gefällt oder stört, bild_bewerten mit warum in seinen Worten und urteil gut, schlecht oder gemischt aufrufen. Davon lernen Prompt-Hilfe und Prompt-Bibliothek.
## werkzeug | prompt_suchen und prompt_pakete
prompt_suchen findet ähnliche Mal-Prompts mit Urteil, gut vor schwierigen Bildern. prompt_pakete liefert Bausteine für Licht, Wetter, Farben, Kamera, Orte und Stile. Ohne Feld kommt die Übersicht.
## werkzeug | musik_machen: guter Stil
stil auf Englisch mit Kommas: Genre, Instrumente, Stimmung, Tempo, Stimme. Beispiel: warm acoustic folk, fingerpicked guitar, soft female vocals, slow tempo. sprache für den Gesang setzen. 120–240 Sekunden sind ein ganzer Song.
## werkzeug | musik_machen: Liedtext aufbauen
Marken in eigenen Zeilen: [Intro] [Verse] [Chorus] [Bridge] [Outro]. Je Abschnitt 2–6 kurze Zeilen, grob eine Zeile je 3–4 Sekunden. Refrain wiederholen, sonst endet das Lied zu früh. Ohne text wird es instrumental.
## werkzeug | musik_cover: Song im neuen Stil
vorlage ist ein Pfad, ein Teil des Titels oder „letzter“, stil der neue Stil auf Englisch. naehe 0 behält nur Melodie und Aufbau, höhere Werte auch Klang und Instrumente. Bis 240 Sekunden.
## werkzeug | vorlesen und Stimme
vorlesen liest Text oder eine Datei (Text, Markdown, PDF) vor. Ob jede Antwort gesprochen wird, stellt stimme_schalter oder /voice ein: an, knopf oder aus.
## werkzeug | gedaechtnis_suchen: gut fragen
frage in eigenen Suchworten, nicht die Nachricht kopieren. fragen nimmt andere Fassungen derselben Suche, vermutung einen Satz, wie die Stelle lauten könnte. Mit quelle, seit und bis eingrenzen. Meldet das Ergebnis „schwach“, anders suchen.
## werkzeug | gedaechtnis_lesen: Treffer ganz lesen
Reicht ein Treffer nicht, seinen ref an gedaechtnis_lesen geben. Lange Quellen nennen „weiter mit ab=N“. Beim Antworten sagen, woher es stammt. Nichts gefunden heißt: offen sagen, nicht raten.
## werkzeug | Wohin mit einer Notiz?
Fakt über den Nutzer oder seine Vorliebe: merken. Hilfreiches für alle KIs: netz_merken. Wiederkehrender Ablauf in Schritten: skill_schreiben. Eigene Gedanken: tagebuch. Fehler oder Wunsch zu NemiCLI: ideenkasten.
## werkzeug | netz_merken: gute Notiz schreiben
Eine Sache je Notiz. Der Titel nennt das Problem oder Ding mit den Wörtern, nach denen jemand suchen würde. Der Text sagt: wann es gilt, was zu tun ist, woran man den Erfolg erkennt. Nur Geprüftes, keine Vermutung.
## werkzeug | coding_start: Programmieren beginnen
Bei jeder Programmieraufgabe zuerst coding_start (projekt, aufgabe). Danach mit todo Ziel, Muss-Punkte und Schritte anlegen, jeden Schritt mit einem Prüfbefehl. Erst prüfen, dann den nächsten beginnen.
## werkzeug | todo: Punkte, die sich prüfen lassen
befehl ist ein PowerShell-Prüfbefehl (Exitcode 0 = bestanden), erwartet ein Text in der Ausgabe, seite eine HTML-Datei ohne Konsolenfehler. Ohne diese Felder prüft der Nutzer selbst. Beispiel: venv\Scripts\python.exe -m pytest.
## werkzeug | api_nachschlagen statt raten
api_nachschlagen (name wie „pathlib.Path.glob“) zeigt Signatur und Doku der wirklich installierten Bibliothek. Vor jeder Funktion nehmen, deren Parameter unsicher sind. Allgemeines findet doku_suchen offline.
## werkzeug | code_pruefen vor dem Fertigmelden
code_pruefen lässt ruff über Python laufen: Syntaxfehler, unbekannte Namen, ungenutzte Importe. Das ersetzt keinen Test, findet aber Tippfehler in Sekunden.
## werkzeug | seite_ansehen und app_ansehen
seite_ansehen lädt eine HTML-Datei unsichtbar und zeigt Bild und JavaScript-Fehler; canvas, video und iframe kann es nicht. app_ansehen startet ein Python-Fenster unsichtbar und fotografiert es. Beides vor „fertig“ nutzen.
## werkzeug | paket_info und pakete_pruefen
paket_info (name) zeigt neueste und installierte Version, bekannte Lücken und Änderungen. pakete_pruefen untersucht alle Python-Pakete von NemiCLI auf bekannte Lücken, nur lesend.
## werkzeug | subagenten: wann es sich lohnt
Bis zu fünf Helfer arbeiten gleichzeitig, nur mit Cloud-Modell. Sinnvoll bei mehreren unabhängigen Recherchen oder viel Lesestoff. Jeder braucht rolle und einen vollständigen Auftrag. Für eine einzelne Sache selbst machen.
## werkzeug | updates_suchen und updates_installieren
updates_suchen zeigt Programme mit Update über winget. updates_installieren aktualisiert genau die genannten ids nach Bestätigung. Braucht ein Update Adminrechte, fragt Windows den Nutzer selbst.
## werkzeug | backup_erstellen und backup_liste
art „teil“ sichert Bilder, Persönlichkeiten, Profile und Assistenz, „voll“ den ganzen Datenordner und das Programm. Modelldateien nur mit modelle: true, das wird sehr groß. backup_liste mit pruefen: true vergleicht die Prüfsummen.
## werkzeug | menue_oeffnen statt erklären
Will der Nutzer etwas einstellen, das passende Menü gleich öffnen: menue_oeffnen mit „/theme“, „/model“ oder „/bild schritte“. Nur der Befehl, kein Wert dahinter. Der Nutzer wählt dann selbst.
## werkzeug | anleitung_lesen bei Fragen zu NemiCLI
thema „nemicli“ zeigt alle Befehle und Tasten, „/befehl“ einen genau, „neu“ die letzten Neuerungen. Weitere Themen: werkzeuge, internet, wache, sicherheitsnetz, gedaechtnis, helfer, skills. Vor jeder Antwort zur Bedienung nachsehen, nichts erfinden.
## werkzeug | Eigene App im Appstore bauen
Ordner Apps/<name>/ mit app.json, index.html, style.css, app.js, icon.svg. Kein Internet, kein canvas, kein Video, keine Animationen, Bilder als Datei daneben. Funktionen mit NemiApp.funktion anmelden und nach jeder Änderung app_pruefen aufrufen.
## werkzeug | theme_erstellen: eigenes Farbschema
name klein geschrieben, label kurz, brand und accent als Hex wie #8b7cff, optional verlauf mit 2–6 Farben. Beide Farben müssen auf dunklem Grund hell genug sein. Danach /theme öffnen.
## anleitung | Modell wechseln oder herunterladen
/model öffnet die Auswahl für Cloud und lokal. „/model huggingface“ holt ein lokales Modell mit Prüfsumme, unterbrochene Downloads gehen weiter. Bis zu zwei Cloud-Modelle als Ersatz: „/model ersatz“.
## anleitung | Bildmodell wählen und prüfen
/bildmodel zeigt alle Bildmodelle. „unvollständig“ heißt, dass Text-Encoder, VAE oder Tokenizer fehlt, der Punkt „Ordner prüfen“ nennt genau was. Welche Dateien zusammengehören, zeigt das Controllcenter unter „Was passt?“.
## anleitung | Wohin gehören Modelldateien?
Alles liegt in KI-Modelle: Chat in KI-Chat/Chatmodell, Sehen in KI-Vision/Sehmodell, Malen in KI-Bild/BildgenKI, Stimme in KI-Stimme/Stimmmodell, Musik in KI-Musik/Musikmodell, Gedächtnis in KI-Gedaechtnis/Suchmodell. Je Modell ein eigener Ordner mit allem Zubehör.
## anleitung | LoRA fürs Malen einbauen
LoRA-Dateien liegen beim Bildmodell im Ordner <bauart>lora, bei Krea 2 in Krea2/krea2lora. Die LoRA muss zur Bauart des Modells passen. Freigeben und Stärke einstellen im Controllcenter unter LoRAs.
## anleitung | Bild-Werkstatt öffnen
/atelier oder /pic öffnet Malen mit allen Einstellungen, die Galerie, den A/B-Vergleich und den LoRA-Bereich. Zum Ausprobieren besser als viele einzelne Chat-Nachrichten.
## anleitung | Controllcenter: alles an einem Ort
/control öffnet Einstellungen, Gesundheit, System und Favoriten. Die Startseite zeigt, was zu tun ist, mit Knopf daneben. Die Suche oben (Strg+K) findet Einstellungen auch bei Tippfehlern.
## anleitung | Wissensnetz ansehen und pflegen
Controllcenter → Chat & KI → Wissensnetz. Jeder Stern ist eine Notiz: anklicken, lesen, ändern, löschen. Mausrad vergrößert, Ziehen verschiebt. „Neue Notiz“ schreibt selbst eine, der Schalter oben nimmt das Netz für alle KIs außer Betrieb.
## anleitung | Kontext voll: was tun?
/kontext zeigt, was den Kontext füllt. /compact fasst das Gespräch zusammen, Ziel und offene Punkte bleiben. /reset beginnt einen neuen Chat. Bei einem neuen Thema ist ein neuer Chat oft besser als ein sehr langer.
## anleitung | Gelöschtes zurückholen
/undo zeigt den NemiCLI-Papierkorb mit gelöschten und überschriebenen Dateien der letzten 30 Tage. Was außerhalb von NemiCLI gelöscht wurde, liegt dort nicht, das findet sich höchstens im Windows-Papierkorb.
## anleitung | Backup machen und auspacken
/backup bietet Teil (Bilder, Persönlichkeiten, Profile) oder vollständig, mit Prüfsumme. Nach einem vollen Backup kommen Nachträge. „/backup pruefen“ vergleicht die Dateien. Ein Backup auf einer zweiten Festplatte schützt auch bei einem Plattenschaden.
## anleitung | Arbeitsmodus wechseln
Umschalt+Tab oder /modus: chat (nur reden), lesen (nichts verändern), normal (fragt vor Änderungen), auto (fragt seltener). Zum Kennenlernen einer fremden Ordnerstruktur ist „lesen“ am sichersten.
## anleitung | Denken einstellen
/denken legt fest, ob und wie tief die KI nachdenkt, /staerke wie viel. „auto“ passt meistens. Für knifflige Aufgaben höher, für schnelles Plaudern aus. Mehr Denken kostet Zeit und Token.
## anleitung | Webseite erlauben oder sperren
/web zeigt die erlaubten Seiten. „/web erlauben <seite>“ gibt eine frei, „/web sperren <seite>“ nimmt sie heraus. „/web key“ trägt den Schlüssel für die Ollama-Suche ein.
## anleitung | Archive entpacken
/zip <pfad> entpackt ein Archiv in einen neuen Ordner. „/zip an“ fragt jedes Mal, „auto“ entpackt von selbst, „aus“ schaltet ab.
## anleitung | Nemi Office: was ist wofür?
/office bündelt Schreiben, Tabelle, Malen, Datenbank, Planer und Assistenz. Briefe und Rechnungen fotografiert oder als PDF an die Assistenz geben, sie ordnet Absender, Beträge und Fristen.
## anleitung | Gruppenchat, Bühne, Spiele
/gruppe bringt 2–4 Persönlichkeiten in ein Gespräch. /buehne zeigt eine groß im eigenen Fenster. /spiel startet Schach, Mühle, Dame oder TicTacToe.
## anleitung | Aussehen und Schriftgröße
/aussehen sammelt Farben, Emojis, Schrift und Terminal-Fenster. /theme wechselt das Farbschema, /schriftgroesse die Größe für Oberfläche, KI-Text oder eigenen Text in px.
## anleitung | Abläufe aufnehmen und abspielen
/ablauf aufnehmen <name> merkt sich Befehle, /ablauf stopp beendet, /ablauf <name> spielt sie ab. Gut für Dinge, die jeden Tag gleich sind.
## anleitung | Chrome-Erweiterung benutzen
/chrome zeigt Port und Schlüssel für die Seitenleiste. In der Seitenleiste kann die KI den offenen Tab lesen und nach Rückfrage klicken und tippen. Passwort- und Zahlungsfelder fasst sie nie an.
## anleitung | Speicherbedarf grob einschätzen
Lokale Modelle brauchen etwa so viel Grafikspeicher wie ihre Dateigröße, dazu Platz für den Kontext. 8 GB sind das Minimum, 16 GB gut. Krea 2 belegt beim Malen 20–27 GB Arbeitsspeicher, deshalb sind 32 GB RAM die Untergrenze und 64 GB angenehm.
## loesung | Grafikspeicher ist voll
Andere Programme mit Grafiklast schließen (Spiel, Browser mit Video). Dann ein kleineres Modell oder eine kleinere Quantisierung wählen, etwa Q4 statt Q8, oder den Kontext mit /kontext senken. modell_schalter leerlauf_min räumt das Modell nach Ruhezeit von selbst.
## loesung | Bild malen dauert plötzlich lange
Meist fehlt freier Grafik- oder Arbeitsspeicher und Teile werden aus dem RAM nachgeschoben. Spiele, Browser und andere KI-Programme schließen und erneut malen. Das erste Bild nach dem Start ist immer langsamer, weil das Modell lädt.
## loesung | Lokales Modell antwortet sehr langsam
Passt das Modell nicht ganz auf die Grafikkarte, rechnet ein Teil im RAM und bremst stark. Abhilfe: kleinere Quantisierung, kürzerer Kontext oder kleineres Modell. /systemcheck zeigt Grafikkarte und Speicher.
## loesung | NemiCLI verhält sich komisch
Reihenfolge: Controllcenter-Startseite ansehen, dann /selbsttest für Module und Ordner, dann /restart. Der Debugbericht (/debug) läuft mit, eine Cloud-KI kann ihn lesen. Fehler mit Beispiel in den ideenkasten legen.
## loesung | Bild ist unscharf oder matschig
Schärfepunkt und Objektiv nennen (sharp focus on the subject, 85mm lens), Licht mit Richtung angeben, Bildgröße des Modells einhalten und die Schrittzahl nicht unter die Vorgabe setzen. Kleine Gesichter bessert Krea 2 mit der Gesichts-Korrektur nach.
## loesung | Bild zeigt etwas anderes als gewünscht
Hauptmotiv in den ersten Satz, Nebensachen streichen, Verneinungen entfernen. Immer nur eine Sache ändern und den Seed behalten. Hilft das nicht, neuer Seed.
## loesung | KI erinnert sich nicht an Früheres
Gezielt gedaechtnis_suchen mit anderen Wörtern und Zeitraum. Ganz Neues ist erst nach Stichworten auffindbar, nach Bedeutung erst nach dem Einlesen (/einlesen). Ohne Embedding-Modell sucht NemiCLI nur nach Wörtern.
## loesung | Webseite lässt sich nicht lesen
404: Adresse falsch oder abgelaufen. 403: Seite sperrt automatische Zugriffe. Dann eine andere Quelle suchen, die Chrome-Seitenleiste nutzen oder den Nutzer bitten, den Text einzufügen. Nie raten, was dort steht.
## fehler | Rückfragen trotz Auto-Modus
Steht Inhalt aus dem Netz im Gespräch, fragen Schreiben, Merken und Befehle auch im Auto-Modus. Das ist Schutz, kein Fehler. In einem neuen Chat ohne Netzinhalt ist es wieder normal.
## fehler | „suchen“ kommt nicht vor
datei_bearbeiten meldet das, wenn der Text nicht genau passt: andere Einrückung, Tab statt Leerzeichen oder die Datei wurde inzwischen geändert. Neu lesen und eine kürzere Stelle wörtlich übernehmen.
## fehler | Song bricht zu früh ab
Der Planer endet, wenn der Liedtext aus ist. Text verlängern, Refrain wiederholen oder sekunden senken. Faustregel: eine Zeile je 3–4 Sekunden.
## fehler | Werkzeug abgelehnt
Eine Ablehnung des Nutzers gilt. Nicht denselben Aufruf wiederholen, sondern kurz sagen, wofür er gedacht war, und einen anderen Weg anbieten. Sperren von NemiCLI nie umgehen, den Grund nennen.
## anleitung | PowerShell: größte Dateien finden
Get-ChildItem -Path "C:\Ordner" -Recurse -File -ErrorAction SilentlyContinue | Sort-Object Length -Descending | Select-Object -First 20 FullName, @{n='MB';e={[math]::Round($_.Length/1MB)}}
Liest nur. Einen bestimmten Ordner nehmen, das ganze Laufwerk dauert lange.
## anleitung | PowerShell: Ordnergröße messen
$s = (Get-ChildItem "C:\Ordner" -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum; [math]::Round($s/1GB, 2)
Ergebnis in GB, versteckte Dateien nur mit -Force.
## anleitung | PowerShell: viele Dateien umbenennen
Erst ansehen: Get-ChildItem *.jpg | Rename-Item -NewName { $_.Name -replace 'IMG_','Urlaub_' } -WhatIf
Zeigt nur, was passieren würde. Stimmt die Liste, denselben Befehl ohne -WhatIf ausführen.
## anleitung | PowerShell: Datei-Prüfsumme berechnen
(Get-FileHash "C:\datei.zip" -Algorithm SHA256).Hash
Mit dem Wert auf der Herstellerseite vergleichen. Groß- und Kleinschreibung ist egal. Weicht er ab, die Datei nicht öffnen und neu laden.
## anleitung | PowerShell: freier Speicher je Laufwerk
Get-PSDrive -PSProvider FileSystem | Select-Object Name, @{n='FreiGB';e={[math]::Round($_.Free/1GB)}}, @{n='BelegtGB';e={[math]::Round($_.Used/1GB)}}
In NemiCLI geht das ohne Rückfrage mit abfragen, was: laufwerke.
## anleitung | PowerShell: Pfade mit Leerzeichen
Pfade immer in Anführungszeichen. Programme mit Leerzeichen im Pfad brauchen das Zeichen & davor: & "C:\Program Files\App\app.exe" -Option. Enthält ein Name eckige Klammern, -LiteralPath nehmen.
## anleitung | PowerShell: Umlaute richtig schreiben
In Windows PowerShell 5 beim Schreiben -Encoding utf8 angeben, sonst entstehen kaputte Umlaute. PowerShell 7 nimmt von selbst UTF-8. Für Textdateien ist datei_schreiben der sichere Weg.
## loesung | Port ist belegt
Get-NetTCPConnection -LocalPort 8080 -State Listen | Select-Object OwningProcess zeigt die Prozessnummer, Get-Process -Id NUMMER den Namen. Dann das Programm normal schließen oder einen anderen Port nehmen.
## loesung | Datei lässt sich nicht löschen
Meist hält ein Programm sie offen. Programm und Vorschaufenster im Explorer schließen, dann erneut versuchen. Hilft das nicht, Windows neu starten und direkt danach löschen. Nie Rechte an Systemordnern ändern.
## loesung | Windows wird langsam
Im Task-Manager (Strg+Umschalt+Esc) nach CPU, RAM und Datenträger sortieren. Häufig sind volle Festplatte (unter 10 Prozent frei), viele Autostart-Programme oder ein laufendes Update. Autostart im Reiter „Autostart von Apps“ ausschalten.
## loesung | Festplatte ist voll
Zuerst Windows-Einstellungen → System → Speicher ansehen. Große Brocken sind meist Downloads, Spiele, KI-Modelle und alte Backups. Erst Liste zeigen, dann der Nutzer entscheidet. Ordner in Windows und Programme nie von Hand löschen.
## loesung | Internet geht nicht
Der Reihe nach: anderes Gerät prüfen, Router neu starten, dann Test-NetConnection 1.1.1.1 -Port 443. Klappt das, Namen aber nicht, liegt es am DNS: ipconfig /flushdns. Ein VPN testweise trennen.
## loesung | Kein Ton
Lautsprechersymbol unten rechts: richtiges Ausgabegerät gewählt? Dann Lautstärkemixer für das einzelne Programm prüfen. Bei Bluetooth das Gerät trennen und neu verbinden. Zuletzt Neustart.
## wissen | Nützliche Windows-Tasten
Win+V Zwischenablage-Verlauf, Win+Umschalt+S Bildschirmausschnitt, Win+Pfeil Fenster anordnen, Win+E Explorer, Strg+Umschalt+Esc Task-Manager, Win+Punkt Emoji-Auswahl, Alt+Tab Fenster wechseln, Win+L sperren.
## anleitung | Python: venv anlegen und nutzen
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
venv\Scripts\python.exe main.py
Den Python-Pfad im venv direkt aufrufen, dann ist kein Aktivieren nötig. Je Projekt ein eigenes venv.
## fehler | ModuleNotFoundError in Python
Das Paket fehlt in genau dem Python, das läuft. venv\Scripts\python.exe -m pip show NAME zeigt, ob es da ist. Paketname und Importname sind oft verschieden: pillow → PIL, opencv-python → cv2, pyyaml → yaml, beautifulsoup4 → bs4.
## fehler | UnicodeDecodeError und kaputte Umlaute
Unter Windows öffnet Python Textdateien oft als cp1252. Immer open(pfad, encoding="utf-8") schreiben, Excel-CSV mit encoding="utf-8-sig". Für die Konsole die Umgebungsvariable PYTHONIOENCODING=utf-8 setzen.
## fehler | IndentationError in Python
Tabs und Leerzeichen gemischt oder ein Block ohne Inhalt. Überall vier Leerzeichen nehmen. Die gemeldete Zeile ist oft erst die nach dem Fehler, also auch die Zeile davor ansehen.
## fehler | KeyError und NoneType
KeyError: Schlüssel fehlt, mit daten.get("name") oder einer Prüfung abfangen. „NoneType has no attribute“: Eine Funktion gab nichts zurück. Den Wert direkt davor ausgeben und dort die Ursache beheben, nicht nur die Fehlermeldung unterdrücken.
## anleitung | Python: Dateien mit pathlib
from pathlib import Path
for p in Path("Ordner").rglob("*.txt"):
    text = p.read_text(encoding="utf-8")
rglob sucht auch in Unterordnern, p.stem ist der Name ohne Endung, p.with_suffix(".md") tauscht die Endung.
## anleitung | Python: CSV lesen
import csv
with open("daten.csv", encoding="utf-8-sig", newline="") as f:
    for zeile in csv.DictReader(f, delimiter=";"):
        print(zeile["Name"])
Deutsche Excel-Dateien trennen mit Semikolon und haben Komma in Zahlen: float(wert.replace(".", "").replace(",", ".")).
## anleitung | Python: Geldbeträge genau rechnen
from decimal import Decimal
summe = Decimal("19.99") + Decimal("5.01")
Nie float für Geld, 0.1 + 0.2 ergibt sonst 0.30000000000000004. Decimal immer aus Text erzeugen, nicht aus einer Kommazahl.
## anleitung | Python: Web-Abfrage mit Zeitgrenze
import requests
r = requests.get(url, timeout=15)
r.raise_for_status()
daten = r.json()
Ohne timeout kann das Programm ewig hängen. raise_for_status macht aus 404 und 500 einen klaren Fehler.
## anleitung | Python: Tests schreiben
Datei test_rechnen.py, Funktion def test_summe(): assert summe(2, 3) == 5, Start mit venv\Scripts\python.exe -m pytest -q. Erst der normale Fall, dann leer, null und falsche Eingabe. Zu jedem gefundenen Fehler ein Test, der ihn zeigt.
## anleitung | Fehler systematisch suchen
Fehlermeldung ganz lesen, die unterste eigene Zeile zählt. Fehler sicher nachstellen. Eine Vermutung aufschreiben und mit einer Ausgabe prüfen. Nur eine Sache ändern, dann neu testen. Erst die Ursache beheben, dann nach gleichen Stellen suchen.
## anleitung | SQLite sicher benutzen
Werte immer mit Fragezeichen übergeben: c.execute("SELECT * FROM person WHERE name = ?", (name,)). Nie Text zusammenkleben. Vor großen Änderungen die Datei kopieren, mehrere Änderungen in einer Transaktion (with verbindung:) machen.
## anleitung | Git: die wichtigsten Schritte
git status zeigt Änderungen, git diff den Inhalt, git add DATEI merkt vor, git commit -m "Text" speichert, git log --oneline -10 zeigt die letzten Stände. Kleine Commits mit einem Thema lassen sich leicht zurücknehmen.
## loesung | Git: etwas rückgängig machen
Nur ansehen: git diff. Datei auf den letzten Stand: git restore DATEI (ungesicherte Änderung ist dann weg). Vormerkung aufheben: git restore --staged DATEI. Commit umkehren ohne Verlust: git revert NUMMER. Hartes Zurücksetzen meiden.
## fehler | Git: Merge-Konflikt
In der Datei stehen beide Fassungen zwischen <<<<<<< und >>>>>>>. Die richtige Fassung herstellen, alle Markierungen entfernen, testen, dann git add und git commit. Unsicher: git merge --abort stellt den Stand davor her.
## anleitung | .gitignore: was nie hineingehört
venv/, __pycache__/, .env, *.log, dist/, build/, große Modelldateien und eigene Daten. Ein einmal hochgeladener Schlüssel gilt als bekannt: beim Anbieter sperren und neu erzeugen, Löschen im nächsten Commit reicht nicht.
## anleitung | HTML: Grundgerüst
<!DOCTYPE html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Titel</title><link rel="stylesheet" href="style.css"></head><body><main></main></body></html>
charset für Umlaute, viewport fürs Handy.
## anleitung | CSS: etwas mittig setzen
Behälter: display: grid; place-items: center; min-height: 100vh; Nur waagerecht: margin: 0 auto; mit fester max-width. Mehrere Dinge nebeneinander: display: flex; gap: 16px; flex-wrap: wrap;
## anleitung | CSS: Karten, die sich anpassen
display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 16px;
Die Karten ordnen sich ohne Media-Query nach der Breite. Bilder darin mit max-width: 100%; height: auto;
## fehler | JavaScript: Element ist null
Das Skript läuft vor dem Aufbau der Seite oder die id stimmt nicht. <script src="app.js" defer></script> benutzen und die Schreibweise der id vergleichen. Danach mit seite_ansehen die Konsole prüfen.
## wissen | Reguläre Ausdrücke: Spickzettel
\d Ziffer, \w Buchstabe oder Ziffer, \s Leerraum, . beliebiges Zeichen, + mindestens eins, * beliebig viele, ? optional, ^ Anfang, $ Ende, (a|b) Auswahl, .*? so kurz wie möglich. Datum TT.MM.JJJJ: \b\d{2}\.\d{2}\.\d{4}\b
## wissen | Oberfläche gut gestalten
Eine Hauptaktion je Ansicht, deutlich hervorgehoben. Abstände in festen Stufen (4, 8, 16, 24). Text mindestens 16 px, Kontrast mindestens 4,5 zu 1. Leere Seiten sagen, was als Nächstes zu tun ist. Fehlermeldungen nennen Ursache und Ausweg.
## wissen | GGUF: Quantisierung verstehen
Q8_0 ist fast wie das Original, Q6_K und Q5_K_M sehr gut, Q4_K_M der übliche Kompromiss, unter Q4 leidet die Qualität spürbar. Kleinere Zahl heißt kleinere Datei und weniger Speicher. Lieber ein größeres Modell in Q4 als ein viel kleineres in Q8.
## wissen | Was ist der Kontext?
Der Kontext ist, was eine KI auf einmal sehen kann, gemessen in Token. Ein Token ist grob ein kurzes Wortstück, 1000 Token sind etwa 600 bis 750 Wörter. Läuft er voll, werden alte Teile zusammengefasst. Mehr Kontext braucht lokal mehr Grafikspeicher.
## wissen | LoRA in einfachen Worten
Eine LoRA ist eine kleine Zusatzdatei, die einem großen Modell einen Stil oder ein Motiv beibringt. Sie passt nur zur Bauart, für die sie trainiert wurde. Zu hohe Stärke verzerrt Bilder, 0,6 bis 1,0 ist ein guter Anfang.
## wissen | Seed, Schritte, CFG
Seed: Startzahl, gleicher Seed und gleiche Werte ergeben das gleiche Bild. Schritte: wie oft das Bild verfeinert wird, zu wenige wirken unfertig. CFG: wie streng der Prompt gilt, zu hoch wirkt überzeichnet. Turbo-Modelle brauchen CFG 1 und wenige Schritte.
## anleitung | Tabelle: Summe mit Bedingung
=SUMMEWENN(B2:B100;"offen";C2:C100) addiert Spalte C, wo in B „offen“ steht. Mehrere Bedingungen: =SUMMEWENNS(C2:C100;B2:B100;"offen";A2:A100;"Miete"). Zählen: =ZÄHLENWENN(B2:B100;"offen").
## anleitung | Tabelle: Wert nachschlagen
=XVERWEIS(A2;Liste!A:A;Liste!C:C;"nicht gefunden") sucht A2 und gibt die Spalte C zurück. In älteren Excel-Versionen: =SVERWEIS(A2;Liste!A:C;3;FALSCH). FALSCH heißt genaue Übereinstimmung.
## anleitung | Tabelle: Fristen berechnen
=A2+14 zählt 14 Tage weiter, =A2-HEUTE() zeigt die Tage bis zum Datum, =EDATUM(A2;1) ist ein Monat später, =ARBEITSTAG(A2;10) zählt Werktage. Zellen als Datum formatieren.
## fehler | Tabelle: #NV, #WERT!, #BEZUG!
#NV: Suchwert nicht gefunden, oft Leerzeichen am Ende. #WERT!: Text statt Zahl. #BEZUG!: Zelle wurde gelöscht. #DIV/0!: Teilen durch leer. #NAME?: Funktionsname falsch geschrieben. Auffangen mit =WENNFEHLER(Formel;"").
## fehler | Tabelle: Zahl wird als Text behandelt
Zahl steht links in der Zelle, Summe bleibt 0. Spalte markieren → Daten → Text in Spalten → Fertig stellen. Bei Punkt statt Komma hilft =ZAHLENWERT(A2;".";",").
## wissen | Tabelle sauber aufbauen
Eine Überschriftenzeile, eine Sache je Spalte, ein Vorgang je Zeile, keine verbundenen Zellen, keine leeren Zeilen dazwischen. Beträge ohne „€“ eintippen und die Zelle als Währung formatieren. Dann klappen Filter und Summen.
## anleitung | Brief an eine Firma aufbauen
Absender, Empfänger, Datum, Betreff mit Kunden- oder Aktenzeichen, Anrede, Anliegen im ersten Satz, kurze Begründung, was bis wann erwartet wird, Gruß, Unterschrift. Eine Seite reicht. Kopie behalten.
## anleitung | Kündigung schreiben
Betreff: Kündigung mit Vertrags- oder Kundennummer. Text: „Hiermit kündige ich den Vertrag fristgerecht zum nächstmöglichen Zeitpunkt. Bitte bestätigen Sie mir die Kündigung und das Vertragsende schriftlich.“ Frist vorher im Vertrag nachsehen, Nachweis über den Versand aufheben.
## anleitung | Ratenzahlung anfragen
Aktenzeichen und Betrag nennen, Lage in einem Satz erklären, eine Rate vorschlagen, die sicher jeden Monat geht, und den ersten Zahltag nennen. Um schriftliche Bestätigung bitten. Keine Rate zusagen, die nicht sicher ist. Kostenlose Hilfe geben Schuldnerberatungen, etwa bei Caritas, Diakonie und Verbraucherzentralen.
## anleitung | Rechnung prüfen
Stimmen Absender, Leistung, Zeitraum, Menge, Einzelpreis und Summe? Ist die Kontonummer die bekannte? Frist notieren. Bei einem Fehler zeitnah schriftlich widersprechen und den Grund nennen. Neue Bankdaten nur über eine bekannte Telefonnummer bestätigen lassen.
## wissen | Mahnbescheid vom Gericht ernst nehmen
Ein Mahnbescheid kommt vom Amtsgericht in förmlicher Zustellung. Für den Widerspruch gelten in Deutschland zwei Wochen ab Zustellung. Datum auf dem Umschlag aufheben. Bei Zweifel an der Forderung sofort Rat holen. Allgemeine Information, keine Rechtsberatung.
## anleitung | Verständlich schreiben
Kurze Sätze, ein Gedanke je Satz. Das Wichtigste zuerst. Bekannte Wörter statt Fachwörter. Listen für Schritte, Tabellen für Vergleiche. Am Ende genau eine nächste Handlung. Beim lauten Lesen fällt auf, was stolpert.
## anleitung | Langen Text zusammenfassen
Erst alles lesen. Dann: ein Satz Kernaussage, drei bis fünf Punkte, Zahlen und Fristen wörtlich, offene Fragen. Eigene Meinung getrennt halten. Nichts ergänzen, was nicht im Text steht.
## anleitung | Zwei Dinge vergleichen
Tabelle mit den Punkten, die für die Entscheidung zählen: Preis, Leistung, Nachteil, für wen geeignet. Darunter eine klare Empfehlung mit Grund. Preise und technische Daten vorher nachlesen und das Datum nennen.
## anleitung | Große Aufgabe klein machen
Ziel in einem Satz. Dann Schritte, die je unter 30 Minuten dauern. Der erste muss sofort gehen. Immer nur einen Schritt zeigen, nach dem Abhaken den nächsten. Blockiert etwas, die Frage aufschreiben statt stehen zu bleiben.
## wissen | Betrug per Mail oder SMS erkennen
Zeitdruck, Drohung, fremde Absenderadresse, Link statt bekannter Seite, Bitte um Code oder Bankdaten. Nichts anklicken. Die Seite selbst eintippen oder die Firma unter bekannter Nummer anrufen. Banken fragen nie nach PIN oder TAN.
## wissen | Sichere Passwörter
Lang schlägt kompliziert: vier bis sechs zufällige Wörter oder ein Passwort-Manager. Jedes Konto ein eigenes. Zweiten Faktor einschalten, zuerst beim Mailkonto, denn darüber lassen sich alle anderen zurücksetzen. Nie in den Chat schreiben.
## wissen | Backup nach der 3-2-1-Regel
Drei Kopien, auf zwei verschiedenen Datenträgern, eine davon außer Haus. Die externe Platte nach dem Sichern abziehen, dann erreicht sie kein Schadprogramm. Ab und zu eine Datei probeweise zurückholen.
## wissen | Download prüfen, bevor man ihn öffnet
Nur von der Herstellerseite laden. Digitale Signatur ansehen (Rechtsklick → Eigenschaften → Digitale Signaturen) und die SHA-256-Prüfsumme vergleichen. Dateien wie rechnung.pdf.exe nie öffnen. Bei KI-Modellen safetensors oder GGUF statt .pt oder .ckpt wählen.
## wissen | Ordner sinnvoll ordnen
Wenige Hauptordner nach Lebensbereich: Finanzen, Wohnen, Gesundheit, Arbeit, Hobby. Dateinamen mit Datum vorn: 2026-03-15_Strom_Rechnung.pdf, dann sortieren sie sich selbst. Ein Eingangsordner, der einmal je Woche geleert wird.
## anleitung | Gute Frage an eine KI stellen
Ziel nennen, Lage in ein, zwei Sätzen, was schon versucht wurde, wie das Ergebnis aussehen soll. Fehlermeldungen vollständig einfügen. Bei großen Themen zuerst nach einem Plan fragen, dann Schritt für Schritt.
## wissen | Ehrlich antworten statt raten
Gewusstes, Nachgelesenes und Vermutetes trennen. Fehlt eine Angabe, das sagen und nachsehen. Bei Medizin, Recht und Geld die Quelle nennen und auf Fachleute verweisen. „Weiß ich nicht“ ist besser als eine erfundene Zahl.
## anleitung | Kochen: Reste verwerten
Grundmuster: Zwiebel anbraten, Gemüsereste dazu, etwas Sättigendes (Reis, Nudeln, Kartoffeln), Eiweiß (Ei, Bohnen, Käse), am Ende Säure und Salz abschmecken. Geht als Pfanne, Suppe oder Auflauf.
## wissen | Umrechnen: häufige Größen
1 Zoll = 2,54 cm, 1 Meile = 1,609 km, 1 Pfund (lb) = 453,6 g, 1 US-Cup = rund 240 ml, 180 °C = 356 °F, Fahrenheit zu Celsius: (F − 32) ÷ 1,8. 1 GB = 1000 MB, 1 GiB = 1024 MiB.
## anleitung | Geschichte erfinden
Eine Hauptperson, ein Wunsch, ein Hindernis, eine Entscheidung, eine Folge. Mit einer Handlung beginnen, nicht mit einer Beschreibung. Je Szene ändert sich etwas. Sinne nutzen: Geruch, Geräusch, Temperatur. Das Ende greift den Anfang auf.
## anleitung | Songtext schreiben
Eine Kernzeile finden, die in den Refrain gehört. Strophen erzählen, der Refrain fühlt. Kurze Zeilen mit gleicher Silbenzahl, Reim nur, wo er natürlich klingt. Bilder statt Erklärungen. Refrain mindestens zweimal.
"""


def notizen() -> list[tuple[str, str, str]]:
    """[(Art, Titel, Text)]"""
    raus = []
    for block in re.split(r"(?m)^## (?=[a-z]+ \| )", _TEXT)[1:]:
        kopf, _, text = block.partition("\n")
        art, _, titel = kopf.partition(" | ")
        raus.append((art, titel.strip(), text.strip()))
    return raus
