# 🐈 NemiCLI – Chrome-Erweiterung

**Seitenleiste:** Klick aufs 🐈-Symbol oben rechts → rechts öffnet sich ein Chat mit der aktiven
Persönlichkeit. Es ist derselbe Chat wie im NemiCLI-Fenster und in `/gui`.

- Farben wie `/gui`: das Farbschema von NemiCLI, mit hellem Modus.
- Oben ihr Profilbild im Glut-Ring, darunter, was sie gerade tut („denkt nach …“, „⚙ malt …“).
- Leerer Chat: drei Schnellknöpfe – **Seite zusammenfassen**, **Markiertes erklären**,
  **Auf diese Nachricht antworten**.
- **Seite** (Blatt-Symbol) schickt die Seite mit (oder nur den markierten Text, wenn du etwas markiert hast).
- **Foto** (Kamera-Symbol) macht ein Bildschirmfoto der Seite und schickt es mit.
- Die Antwort erscheint live. Gemalte Bilder siehst du direkt in der Leiste.
- Während sie antwortet, wird der Senden-Knopf zu **⏹ Stopp** (oder **Esc**).
- **＋** oben rechts startet einen neuen Chat.
- Schreibt sie dir einen Text vor (Antwort, Mail, Post), steht er umrandet da: **✍ Ins Textfeld**
  setzt ihn dort ein, wo auf der Seite zuletzt dein Cursor stand, **⧉ Kopieren** kopiert ihn.
- Hat die Persönlichkeit ein Denk-Bild für die Kugel, zeigt der Kopf es, solange sie nachdenkt.

**🖱 Browser-Hand:** Bitte sie in der Leiste, etwas auf der Seite zu erledigen („such mir …“, „klick auf
Weiter“). Sie sieht den offenen Tab als nummerierte Liste aus Links, Knöpfen und Feldern und kann klicken,
tippen, scrollen, zurückgehen, mit deiner Suchmaschine suchen oder eine https-Adresse öffnen. Ein leuchtender
Zeiger gleitet zum Ziel, deine echte Maus bleibt frei; oben auf der Seite steht „NemiCLI bedient diese Seite“.
- Klicken, Tippen, Suchen und Öffnen fragen vorher – in jedem Modus. **„Ja – auf dieser Seite“** gilt für
  Klicken und Tippen bis zum Ende ihrer Antwort und nur auf derselben Seite. Einzeln fragen trotzdem: Kaufen,
  Absenden, Löschen, Anmelden, Knöpfe ohne Beschriftung und Knöpfe wie „Weiter“ oder „OK“.
- Sie bleibt bis zum Ende ihrer Antwort in dem Tab, in dem sie angefangen hat – du kannst nebenher einen anderen ansehen.
- In Auswahllisten (Land, Größe …) wählt sie einen Eintrag aus.
- Passwort- und Zahlungsfelder fasst sie nie an, Werte aus Feldern liest sie nicht.
- **⏹** oder **Esc** (in der Leiste oder auf der Seite) hält sofort an, auch wenn der Zeiger schon unterwegs ist.

Sonst kann die Leiste wie der Modus „Chat“ in `/gui` reden, Bilder malen und ansehen, das Gedächtnis
und Skills nutzen. Am PC ändert sie nichts. Seiteninhalt gilt als Fremdinhalt: Will die KI danach
etwas merken, fragt eine Karte in der Leiste erst nach; Skills ändert sie in so einer Runde gar nicht.

**Rechtsklick:** **„Nemi antwortet (ins Textfeld)“** liest die Seite (E-Mail, Chat, Formular),
schreibt in deinem Namen eine Antwort und setzt sie in das Textfeld mit dem Cursor. Text markieren →
**„Nemi, erklär mir das“** zeigt eine Erklärung als Kästchen auf der Seite.

Die Erweiterung redet **nur** mit deinem laufenden NemiCLI auf `127.0.0.1` (Port 9000) und
braucht dafür einen Geheimschlüssel. Selbst schickt sie nichts ins Internet; Seiten lädt nur dein Tab, wenn die
Browser-Hand mit deinem Ja etwas öffnet oder sucht.

**Wohin geht der Seitentext?** An das Modell, das in NemiCLI gerade aktiv ist. Bei einem lokalen Modell bleibt er
auf deinem PC. Bei einem Cloud-Modell gehen Seitentext und Bildschirmfoto an dessen Anbieter.

## Einrichten (einmalig, 1 Minute)

1. NemiCLI starten, `/chrome` tippen → zeigt Port und Schlüssel.
2. Chrome → Adresse `chrome://extensions` → oben rechts **Entwicklermodus** an.
3. **„Entpackte Erweiterung laden“** → diesen Ordner (`chrome-erweiterung`) wählen.
4. 🐈-Symbol anklicken → die Leiste fragt nach Port und Schlüssel → eintragen → **Verbinden**.
   (Geht auch über **Details** → **Erweiterungsoptionen**.)
5. Tipp: Das Puzzle-Symbol in Chrome → 📌 bei NemiCLI, dann ist das 🐈-Symbol immer sichtbar.

War die Erweiterung schon geladen: unter `chrome://extensions` bei NemiCLI auf **↻ Neu laden**
klicken (Chrome fragt dann einmal nach dem Zugriff auf Seiten, das braucht das Bildschirmfoto).

Die Erweiterung hat eine feste ID (`hcohibkliiknikhanecidedfnehdoico`, aus `key` im Manifest).
NemiCLI antwortet nur ihr, keiner anderen Erweiterung. Wer eine Fassung vor 2.3.6 geladen hat,
entfernt sie einmal unter `chrome://extensions`, lädt den Ordner neu und trägt Port und Schlüssel
wieder ein.

Läuft NemiCLI nicht, sagt die Leiste: „NemiCLI läuft nicht“ – mit Port und Schlüssel zum Nachsehen.

## Dateien

- `manifest.json` – Beschreibung der Erweiterung (Chrome 116 oder neuer)
- `background.js` – Rechtsklick-Menü, Symbol öffnet die Seitenleiste
- `seitenleiste.html` / `.css` / `.js` – der Chat
- `markdown.js` – formatiert die Antworten (ohne fremde Bibliotheken)
- `seitentext.js` – sammelt den sichtbaren Text der Seite (für `content.js` und `hand.js`)
- `content.js` – liest die Seite, setzt die Antwort ins Feld, zeigt Hinweise; wird nur bei Bedarf eingespielt (Rechtsklick, offene Seitenleiste)
- `hand.js` – Browser-Hand: nummeriert Bedienbares, klickt, tippt, scrollt, zeigt Zeiger und Banner; wird nur eingespielt, wenn sie den Tab bedient
- `options.html` / `options.js` – Port und Schlüssel
