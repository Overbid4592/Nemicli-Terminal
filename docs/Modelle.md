# Modelle

[Handbuch](Handbuch.md) · [Installation](Installation.md) · [Erste Schritte](Erste-Schritte.md) · **Modelle** ·
[Funktionen](Funktionen.md) · [Befehle](Befehle.md)

Modelle liegen in `KI-Modelle/` im Programm-Ordner (anderer Ort: Config `modelle_ordner`), ein Bereich je Art,
darin ein Ordner je Modell. Jeder Bereich enthält eine `Anleitung.txt`. `/einrichten modelle` lädt die Modelle der
Motoren auf Wunsch – mit Lizenz und Größe vorab, aus der offiziellen Quelle und mit fester SHA-256.

```
KI-Modelle/
├─ KI-Chat/Chatmodell/            Sprachmodelle (eigener GGUF-Motor)
├─ KI-Vision/Sehmodell/           Bildbeschreiber (.gguf + mmproj)
├─ KI-Bild/BildgenKI/             Krea 2 (Ordner Krea2) und weitere Bild-Modelle
├─ KI-Stimme/Stimmmodell/         Qwen3-TTS
├─ KI-Stimme/Hoermodell/          Whisper (Zuhören)
├─ KI-Musik/Musikmodell/          ACE Music V1 Flash, ACE-Step 1.5
├─ KI-Gedaechtnis/Suchmodell/     Embedding fürs Gedächtnis (Sortiermodell/: Reranker)
├─ KI-Portraet/Portraetmodell/    LivePortrait
└─ KI-Wache/Vorpruefer/           Vorprüfer der Wache
```

| Was | Wie |
|---|---|
| Sprachmodell | `/model huggingface` (nur ladbare Modelle ab 4B, SHA-256, fortsetzbar); eine `mmproj-*.gguf` daneben = das Modell sieht |
| Bildbeschreiber | kleines sehendes Modell für Modelle ohne Sehen, Wahl mit `/vision` (z. B. Qwen3-VL-4B) |
| Gedächtnis | `/embeddings`; empfohlen EmbeddingGemma 2 (findet auch Bilder, Videos, Ton) |
| Krea 2 | Modell (`.safetensors`/`.gguf`), `text_encoders/`, `vae/`, `tokenizer/`; `/bildmodel` |
| Weitere Bild-Modelle | je Modell ein Unterordner, Text-Encoder und VAE geteilt; Bauart wird an der Datei erkannt |
| Stimme · Musik · Porträt | über `/einrichten modelle`, jede Datei vor dem ersten Laden per SHA-256 geprüft |
| Cloud | `/model` → „Cloud-Anbieter hinzufügen“ |
| Ollama · LM Studio · Jan · llama.cpp-Server · vLLM | laufen separat und erscheinen von selbst |

## Neutrino-2 (Test)

Läuft lokal über das Programm `fermion-research`, nur als Text. `neutrino-2-server.weights` und ein `venv` mit
`fermion-research` gehören nach `KI-Modelle/KI-Chat/Chatmodell/Neutrino-2/`, oder `neutrino_ordner` in der Config
zeigt auf einen anderen Ordner. Danach steht es unter `/model`. Es braucht 10 GB freien Grafikspeicher.
