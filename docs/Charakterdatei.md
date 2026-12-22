# Charakter-Datei (persona.json) – so ist sie aufgebaut

Jede Persönlichkeit kann eine Charakter-Datei haben. Damit malt Krea 2 immer dieselbe Figur.

**Ort:** `Profile/<Name>/<name>.json` (z. B. `Profile/Beispiel/beispiel.json`)

Die Persönlichkeit legt sie selbst an und ändert sie selbst (Werkzeug `charakter_aendern`).
Man kann ihr einfach sagen, was sie ändern soll.

---

## Die Grundregel

> **Alles, was zum Körper gehört, steht im Kern.**
> **Kleidung steht nie im Kern – sie wird je Bild mit der Persönlichkeit abgesprochen.**

| In den `kern` | Je Bild in `outfit` |
|---|---|
| Gesicht, Augenfarbe, Haarfarbe und natürliche Länge, Haut | Kleidung |
| Körperform: Brust, Po, Taille, Größe, Statur | Schuhe |
| Tattoos, Piercings, Narben, Muttermale, Sommersprossen | Brille, Hut, Tasche |
| Schmuck und Körperschmuck | |

Der Kern liegt in einer eigenen Datei neben der Charakter-Datei: `Profile/<Name>/<name>_kern.json`
(mit Sicherung). In der Charakter-Datei steht er nur als Spiegel.

**Wichtig:**

- **Keine Kleidung in den Kern.** Ein Kern mit Kleidung wird nicht gespeichert, weder im Kern-Fenster
  (`/kern` → ändern) noch in der Galerie noch über die KI. Die Meldung nennt die Kleidungswörter.
- Ältere Kerne mit Kleidung bleiben, wie sie sind. Beim Malen fällt die Kleidung weg, und das Kern-Fenster
  zeigt beim Öffnen, was herausgehört.
- **Nicht „nackt“ in den Kern schreiben.** Die Kleidung einfach weglassen.
- Höchstens 2.500 Zeichen. Ein längerer Kern wird nicht still gekürzt, sondern abgewiesen.
- Alles rund um die Charaktere (Kern, Kopf-Editor, Aussehen, Kopie, Löschen) liegt im Fenster `/charakter`.

## Kleidung je Bild

Die Persönlichkeit spricht die Kleidung mit dem Nutzer ab und setzt sie beim Malen in `outfit`:

| `outfit` | Ergebnis |
|---|---|
| ein Schlüssel aus `outfits` (z. B. `"abend"`) | diese Kleidung |
| freier Text (oben UND unten) | genau diese Kleidung |
| `"keins"` | keine Kleidung, kein Standard-Outfit |
| fehlt | Outfit `standard` – außer die Szene kleidet die Figur selbst ganz ein oder sagt, dass sie (teilweise) unbekleidet ist (z. B. „topless“, „nackt“) |

Die feste Bildsperre gilt immer: alle im Bild sind erwachsen, kein Blut, kein Gore, kein Krieg, keine Deepfakes.

---

## Die Felder

| Feld | Was rein gehört |
|---|---|
| `name` | der Anzeigename |
| `kern` | der Körper der Person, **ein englischer Satz**, ohne Kleidung (eigene Datei, siehe oben) |
| `seed_referenz` | feste Zahl – gleicher Kern + gleicher Seed = gleiches Gesicht |
| `stil` | der Bildstil, kommt ans Ende |
| `outfits` | Kleidung zur Auswahl: `{Name: Beschreibung}` |
| `posen` | Haltungen zur Auswahl: `{Name: Beschreibung}` |
| `regeln` | feste Vorgaben für jedes Bild (höchstens 12) |
| `voice` | die Stimme (legt `stimme_festlegen` an) |

---

## So wird das Bild zusammengesetzt

Malt sich die Persönlichkeit selbst (`figur: true`), baut NemiCLI den Prompt so:

**Kern** → **Outfit** → **Pose** → **Szene** → **Stil**

Beispiel: Kern + Outfit „abend“ + Pose „sitzen“ + Szene „in a cozy cafe“ ergibt ungefähr:

```
One adult woman, long wavy red hair, green eyes, freckles, slim build, silver earrings.
Wearing a black evening dress. Sitting on a sofa.
In a cozy cafe. Photorealistic, soft warm light.
```

---

## Beispiel-Datei

```json
{
  "name": "Beispiel",
  "kern": "one adult woman, long wavy red hair, green eyes, freckles, slim build, small star tattoo on the left wrist, silver earrings",
  "seed_referenz": 123456789,
  "stil": "photorealistic, soft warm light",
  "outfits": {
    "alltag": "blue jeans, white blouse and sneakers",
    "abend": "a black evening dress",
    "sport": "grey leggings, a sports top and running shoes"
  },
  "posen": {
    "sitzen": "sitting on a sofa",
    "stehen": "standing, arms crossed, smiling"
  },
  "regeln": [
    "always exactly one adult woman in the picture"
  ]
}
```

---

## Ändern – einfach der KI sagen

| Du sagst | Was passiert |
|---|---|
| „Nimm die Kleidung aus deinem Kern und leg sie als Outfit an.“ | Kern wird sauber, Outfit kommt dazu (ist der Kern gesperrt, fragt NemiCLI) |
| „Leg dir ein Outfit für den Winter an.“ | neues Outfit |
| „Zieh dein Abendkleid an.“ | sie malt sich mit diesem Outfit |
| „Was ziehst du heute an?“ | ihr sprecht es ab, sie malt sich damit |
| „Mal dich mit neuem Gesicht.“ | Zufalls-Seed statt fester Seed |

Die alte Fassung landet bei jeder Änderung im Papierkorb.
