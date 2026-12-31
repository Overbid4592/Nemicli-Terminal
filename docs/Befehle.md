# Befehle

[Handbuch](Handbuch.md) · [Installation](Installation.md) · [Erste Schritte](Erste-Schritte.md) ·
[Modelle](Modelle.md) · [Funktionen](Funktionen.md) · **Befehle**

Tippe `/` für die Themen, weitertippen sucht in allen Befehlen. `/help <befehl>` erklärt einen Befehl, `Strg+K`
sucht auch in Einstellungen und Modellen. Befehle mit Unterpunkten öffnen ohne Zusatz eine Auswahl. Oder frag
einfach die KI – sie kennt alle Befehle. Alles zusammen in einem Fenster: `/control`.

**Ein Befehl je Thema:** ohne Zusatz ein Menü, mit Stichwort direkt (z. B. `/system debug`). Frühere Namen wie
`/theme`, `/staerke` oder `/webui` funktionieren weiter, stehen aber nicht mehr im Menü.

## Chat und Modelle

| Befehl | Zweck |
|---|---|
| `/model [name\|huggingface\|chatgpt\|ersatz]` | Modell wählen, Cloud-Schlüssel, Modell laden, Ersatzbank |
| `/kontext [8k…128k\|max\|ablage an\|aus\|leeren\|3 5gb]` | Kontext ansehen, Größe für lokale Modelle, Kontext-Ordner |
| `/denken [auto\|an\|aus\|staerke\|autostark]` | ob und wie tief die KI nachdenkt · Denkstärke · Auto-Stark |
| `/charakter` · `/name` | Charakter-Fenster: Charaktere wählen und anlegen, Kern, Aussehen · Angaben über dich |
| `/reset` · `/clear` | neues Gespräch · Bildschirm leeren |
| `/subagenten [an\|auto\|off]` | Helfer-Agenten |

## Arbeiten

| Befehl | Zweck |
|---|---|
| `/modus [chat\|lesen\|normal\|auto\|autoan]` | Arbeitsmodus (auch `Shift+Tab`) |
| `/code [aufgabe\|status]` · `/codeend` | Coding-Assistent starten · beenden |
| `/zip` | Archive entpacken |
| `/llamacpp` | llama.cpp-Reserve holen, einrichten, vergleichen |
| `/skills` · `/ablauf` | Skills · Befehlsfolgen aufnehmen und abspielen |
| `/zeitplan` | Aufträge in der Windows-Aufgabenplanung |

## Bilder, Musik

| Befehl | Zweck |
|---|---|
| `/bild <prompt>` · `/bild atelier` · `/bild modell` | Bild malen · Bild-Werkstatt · Bild-Motor wählen |
| `/pic` · `/atelier` | Bild-Werkstatt, Reiter Malen |
| `/musik` | Musik-Fenster |
| `/lora` | Bild-Werkstatt, Reiter LoRA |
| `<lora:name:0.8>` im Bild-Prompt | LoRA aus der Ablage `KI-Modelle/KI-Bild/BildgenKI/<Modell>/<bauart>lora/` – freigeben im Controllcenter (🧩 LoRAs) |
| `/charakter [name\|neu\|bearbeiten\|kopf]` | Charakter-Fenster, mit Name direkt aktiv machen: Galerie, Kern (der Körper, ohne Kleidung), Kopf-Editor, Aussehen |
| `/gruppe` | Gruppenrunde: 2–4 Persönlichkeiten im Gruppenchat, mit Rollen, Passen und Bildern |
| `/office [verknüpfung an\|aus]` | Nemi Office · Verknüpfung auf dem Desktop |
| `/kugel` | Schwebekugel |

## Gedächtnis

| Befehl | Zweck |
|---|---|
| `/gedaechtnis [archiv\|einlesen\|aufraeumen\|wissen\|embeddings]` | Erinnerungen · Archiv · einlesen · verdichten · gelernte Notizen · Embedding-Modell |
| `/lernen [reflektieren\|uebung]` | Lern-LoRA · Lehren ziehen · Übungsmodus |

## Sicherheit und System

| Befehl | Zweck |
|---|---|
| `/wache [fenster\|status\|alarme\|fullscan\|netz]` | Systemwache |
| `/backup` · `/undo` | Sicherung · Papierkorb |
| `/freigaben [whitelist\|limit\|schluessel\|sandbox\|protokoll]` | Befehls-Whitelist · Lösch-Limit · Programm-Ordner auf Zeit · Sandbox · Aktions-Protokoll |
| `/web` | Allowlist, eigene Seiten, Schutzliste |
| `/cve` | CVE-Liste als Gefahrenwissen (aktuell über `/update`) |
| `/vision` · `/voice` | Bildbeschreiber · Stimme |
| `/voice call` | freihändig reden wie am Telefon |
| `/start` | Daten-Ordner |
| `/einrichten [modelle\|venv\|doku\|terminal]` · `/update` | Seite 🧭 Einrichten im Controllcenter, Arbeitsumgebung, Offline-Doku · aktualisieren |
| `/system [pc\|selbsttest\|version\|debug\|statistik]` | Rechner · Installation · Version · Debugbericht · Statistik |

## Oberflächen

| Befehl | Zweck |
|---|---|
| `/control` · `/gui` · `/gui browser` | Controllcenter · Desktop-Fenster · Browser-Oberfläche |
| `/chrome` · `/kontextmenue` | Chrome-Erweiterung · Windows-Rechtsklick |
| `/aussehen [farben\|emoji\|anzeige\|schrift\|terminal\|startart\|kompass]` | Farben · Emojis · Anzeige · Schrift · Terminal-Fenster · Start · Kompass |
| `/appstore` · `/spiel` | Apps in NemiView · Spiele |
| `/restart` · `/exit` | neu starten · beenden |

## Tasten

| Taste | Wirkung |
|---|---|
| `Enter` · `Strg+J` | senden · neue Zeile |
| `Esc` | Not-Stopp – hält alles sofort an, löscht nichts |
| `F8` | Änderung im Prüffenster freigeben |
| `Shift+Tab` | Arbeitsmodus wechseln |
| `Strg+K` · `Strg+F` | Suche in Befehlen · Suche im Verlauf |
| Markieren, dann Rechtsklick oder `Strg+C` | Markierung kopieren – ohne Umbrüche der Fensterbreite; Rechtsklick ohne Markierung kopiert den ganzen Block |
| `F2` · `F3` · `F12` | Denktext · Cockpit · Gespräch sichern |
| `Strg+Umschalt+T` · `Strg+Umschalt+K` | neuer Reiter · Reiter „🤖 KI“ |

## Ohne Oberfläche

`--version` · `--selftest` · `--systemcheck` · `--bild "a fox"` · `--sag "…"` · `--auftrag <name>`
(Zeitplan-Auftrag ohne Fenster, nur lesend, Antwort als Bericht).
