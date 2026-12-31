"""
commands.py - Slash-Befehle (/theme, /model, ...) inkl. Autovervollständigung.

Alle Befehle beginnen mit "/".  Beim Tippen von "/" erscheint ein Menü,
bei "/m" bleibt nur noch "/model" usw. Argumente (Theme-Namen, Modelle)
werden ebenfalls vorgeschlagen.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from prompt_toolkit.completion import Completer, Completion


# ---------------------------------------------------------------------------
# Die Befehlsliste - EINZIGE Quelle
# ---------------------------------------------------------------------------
# Vorschlags-Menü und Hilfe bauen sich beide hieraus.


@dataclass(frozen=True)
class Cmd:
    name: str            # "/model"
    short: str           # kurze Fassung fürs Vorschlags-Menü beim Tippen
    arg: str = ""        # Argument-Hinweis für die Hilfe, z.B. "[name]"
    long: str = ""       # ausführlichere Fassung für /help (leer = short)

    @property
    def usage(self) -> str:
        return f"{self.name} {self.arg}".strip()

    @property
    def help_text(self) -> str:
        return self.long or self.short


COMMAND_LIST: list[Cmd] = [
    Cmd("/control", "🎛 Nemi Controllcenter: alle Einstellungen, Gesundheit, System und Favoriten an einem Ort",
        "",
        "🎛 Öffnet das Nemi Controllcenter (eigenes Fenster): links die Leiste nach Sachen – Überblick, Chat & "
        "KI, Persönlichkeit, 🖼 Bilder (Allgemein, Krea 2, Stable Diffusion, weitere Motoren, LoRAs), Sicherheit, Apps, "
        "Programm; zusammengehörige Seiten als Reiter; oben die Suche über Befehle und Einstellungen; ⚖️ Gesetzbuch (deine Richtlinien für alle KIs mit höchstem Rang – nur du trägst ein und gewichtest "
        "mit − und +, die KI hilft beim Formulieren und schlägt aus deinen Gesprächen vor), ⭐ Favoriten, 🩺 "
        "Gesundheit, 💻 System, ⬇️ Hugging Face (Modelle suchen und laden – Chat, Bild, "
        "Sehen, Stimme, Musik, Gedächtnis; die Verbindung öffnet sich erst nach deinem OK und schließt sich mit dem "
        "Fenster, jede Datei wird geprüft, Pickle-Dateien bleiben weg; mit eigenem Schlüssel HF_TOKEN im Tresor auch "
        "Modelle mit Bedingungen; jedes Modell bringt seine Lizenz mit, sie steht dabei), 📦 Heruntergeladenes "
        "(Modelle unter KI-Modelle/), 🎛 Krea 2 (CFG, fester Gegen-Prompt, Sampler euler/euler_ancestral, Verschiebung und Schritte zum Ausprobieren) und ⌨ "
        "Terminal-Befehle. In der Mitte steht zuerst die KI; ein Klick im Baum macht aus dem Eingabefeld die Kugel "
        "unten rechts und zeigt die Einstellung mit ihren Knöpfen. Die KI dort hilft, berät und stellt ein: "
        "Änderungen schlägt sie vor, du bestätigst; den gesperrten Bereich (Sicherheit, Kern …) schaltest nur du. "
        "Sie macht eine Selbstdiagnose (✅/⚠/❌) und behebt nach deinem Ja. Bilder malt sie nicht – nur ein festes "
        "Regenbogen-Testbild, einmal je Öffnen. Sie kennt alle Befehle und findet sie auch falsch geschrieben "
        "(„reflecktieren“ → /reflektieren) oder nach dem, was du vorhast („Bilder malen“). Im Terminal gibt es "
        "dann nur /control und deine Favoriten (⌨ "
        "Terminal-Befehle: „Nur Favoriten“ oder „Alle Befehle“). 🔐 Tresor: alle API-Schlüssel (Chat-Anbieter, "
        "Bild-Cloud, Websuche, eigene) und das ChatGPT-Konto – nur hier sichtbar und nur hier "
        "einzutragen; man sieht nur, ob ein Schlüssel gesetzt ist. Verschlüsselt mit AES-256 und dem "
        "Windows-Schloss, jede Änderung bekommt ein neues Siegel; wird der Tresor von außen verändert, "
        "vernichtet der Wächter sofort alle Schlüssel. Die KI sieht den Tresor nie."),
    Cmd("/help", "Befehle nach Thema · /help <thema> · /help /befehl erklärt einen", "[thema · /befehl · alle]",
        "Ohne Zusatz: je Thema eine Zeile mit seinen Befehlen. '/help erschaffen' (oder chat, aussehen, modell, "
        "persoenlichkeit, sicherheit, wartung, verbindungen, updates, oft) zeigt die Befehle eines Themas mit Beschreibung, "
        "'/help /bild' erklärt einen Befehl samt Unterpunkten, '/help alle' zeigt alles auf einmal. Nur „/“ "
        "getippt zeigt die Themen, weitertippen sucht in allen Befehlen."),
    Cmd("/model", "KI-Modell wechseln (Cloud oder Lokal) · Modell von Hugging Face holen · Ersatzbank",
        "[name · chatgpt · huggingface · ersatz]",
        "KI-Modell wechseln (Cloud oder Lokal) – ohne Name: Auswahl-Menü mit 37 Cloud-Anbietern; lange Listen "
        "(Anbieter, Modelle) haben oben 🔍 Suchen. '/model huggingface' holt ein "
        "lokales Modell: Größe und MoE wählen, Q4_K_M vorgeschlagen, Prüfung per SHA-256, fortsetzbar. "
        "'/model ersatz' legt bis zu zwei Cloud-Modelle auf die Ersatzbank: Scheitert das aktive Modell "
        "innerhalb von 30 Minuten fünfmal an einer Schutzsperre (geschützter Befehl, gesperrter Bereich), "
        "wird es herausgefiltert und der erste Ersatz "
        "springt ein – im Terminal, in der Kugel und beim Weckruf der Wache. "
        "Das laufende Gespräch geht weiter – das neue Modell liest den Verlauf als Text neu; "
        "frisch anfangen mit /reset. "
        "🔐 ChatGPT-Konto (Plus/Pro): unter „Cloud-Anbieter hinzufügen“ oder '/model chatgpt' – Anmeldung im Browser "
        "(Sign in with ChatGPT), es zählt dein ChatGPT-Plan statt eines API-Schlüssels; '/model chatgpt abmelden' "
        "löscht den Zugang. OpenAI-Modelle laufen über die Responses API (Denkstufen bis max bei GPT-5.6/6.x)."),
    Cmd("/llamacpp", "llama.cpp-Reserve 🦙: Stand · holen · aktualisieren · wechseln · einrichten · vergleich",
        "[holen [auto|cuda-13.5|cuda-12.4|vulkan|cpu] · aktualisieren · wechseln [build] · einrichten · "
        "vergleich [frage]]",
        "🦙 llama.cpp als Reserve neben dem eigenen Motor: genau ein Build ist aktiv, jede Datei per SHA-256 "
        "geprüft. '/llamacpp holen' wählt das Paket nach der Grafikkarte, lädt es nur von GitHub (Ladebalken, Esc "
        "bricht ab, ein neuer Aufruf setzt fort) und richtet es ein; mit einem Cloud-Modell kann das auch die KI "
        "(nach deinem OK). '/llamacpp aktualisieren' holt den neuesten Build (SHA-256 aus den GitHub-Release-Daten), "
        "richtet ihn neben dem aktiven ein, prüft per Probelauf, dass er jeden festen Schalter kennt, und schaltet "
        "ihn erst dann ein. Drei Builds bleiben, der älteste wandert in den Papierkorb; '/llamacpp wechseln <build>' "
        "schaltet zurück. Von Hand: die offiziellen Pakete nach Motoren/llama.cpp im Datenordner legen, dann "
        "'/llamacpp einrichten' – es prüft und entpackt sie. Danach steht im /model-Menü jedes lokale Modell auch mit 🦙 "
        "(über llama.cpp; mit mmproj-Datei im Ordner sieht es auch dort Bilder). Kann der eigene Motor ein Modell "
        "nicht laden, fragt NemiCLI, ob die Reserve "
        "übernehmen darf. Der Server läuft nur auf 127.0.0.1 mit zufälligem Schlüssel, ohne Web-Oberfläche, Jinja, "
        "Werkzeuge, RPC, Slot-Speicher und Schlafmodus. '/llamacpp vergleich [frage]' stellt dem aktiven lokalen "
        "Modell dieselbe Frage in beiden Motoren (gierig): wo weichen die Token ab, was hätte llama.cpp gewählt, "
        "wie schnell ist jeder – das Ergebnis steht auch in Debugbericht/motorvergleich.md. Gesprächsspeicher (KV): "
        "llama_kv in nemicli.config.json = auto (Vorgabe: f16, wenn er für den Kontext passt, sonst q8_0, q4_0 erst "
        "wenn auch q8_0 keine 4096 Token schafft) | f16 | q8_0 | q4_0; gepresst läuft er mit Flash Attention, scheitert "
        "das, startet der Server einmal mit f16. Nach 'wechseln' beendet jeder NemiCLI-Prozess den alten Server vor "
        "seiner nächsten Anfrage. Esc bricht auch während des Einlesens eines langen Prompts ab. MTP: liegt beim "
        "Modell ein Hilfskopf (mtp-….gguf, auch im Unterordner MTP), schlägt er je Schritt bis zu 4 Token vor "
        "(Code bis etwa doppelt so schnell); nur mit Gesprächsspeicher f16, abschalten mit gguf_hilfskopf: false."),
    Cmd("/staerke", "Denk-Stärke oder Denkbudget wählen", "[stufe]",
        "Stufen: auto · schnell · low · normal · stark · max. auto beginnt bei jeder Nachricht bei low und geht eine "
        "Stufe höher (normal, stark, max), wenn eine Antwort abgeschnitten wird; die KI macht dann dort weiter – "
        "Anzeige „auto · normal“ (nicht beim eigenen Motor). Zeigt die passenden Werte für dein Modell. Bei Kimi und "
        "bei Ollama-Cloud-Modellen mit Denken an/aus (z. B. MiMo, GLM) steuern sie das gemeinsame Tokenbudget für "
        "Denken und Antwort – bei an/aus: schnell 4.096 ohne Denken · low 6.144 · normal 8.192 · stark 16.384 · "
        "max 65.536. "
        "Eigener Motor: das Denk-Budget (schnell 1.024 · low 3.072 · normal 8.192 · stark 16.384 · max ohne Grenze)."),
    Cmd("/denken", "Denken 🧭: ob und wie tief die KI nachdenkt · Denkstärke · Auto-Stark",
        "auto · an · aus · staerke [stufe] · autostark [an|aus]",
        "staerke = Denkstärke oder Budget (früher /staerke), autostark = bei schweren Fragen aufs große Gemma "
        "(früher /auto). "
        "auto (Vorgabe): denkt nach, wenn es etwas bringt – bei kniffligen Fragen und bei Bitten, etwas zu tun "
        "(malen, zeigen, lesen, nochmal probieren); Plaudern bleibt schnell. an: vor jeder Antwort. aus: nie. "
        "Gilt für jedes Modell: schaltbares Nachdenken (eigener Motor) wird eingeschaltet, sonst gibt das Denkwerk "
        "den Denkanstoß. Jede Persönlichkeit merkt sich ihre eigene Denkweise. Wie tief: /staerke. "
        "Kündigt die KI etwas an („ich male jetzt …“), ohne es aufzurufen, bekommt sie einmal einen Stups 🤝."),
    Cmd("/theme", "Farbschema wechseln", "[name]",
        "Eingebaut: cyan · matrix · amber · cyber (nur Terminal), nachtglas · pastell · neon · tigra · funke (Terminal und alle Fenster; tigra: Violett und Cyan, dazu Rosé und Gold, ♥ neben der Version; funke: Glut aus Koralle und Bernstein auf tiefer Tinte). Die Wahl bleibt nach einem Neustart. Eigene Themes legt die KI mit theme_erstellen an. Text hat in jedem Theme mindestens 4,5 : 1 Kontrast, auch wenn der Hintergrund des Terminal-Fensters durchscheint; Rahmen dürfen leiser sein. Schrift größer: /schriftgröße."),
    Cmd("/anzeige", "Werkzeug-Anzeige: kompakt oder mit Rahmen", "kompakt · rahmen",
        "kompakt (Vorgabe): eine Zeile „● Befehl(git status)“, darunter eingerückt „⎿ Ergebnis“; "
        "nach einer Dateiänderung ein rot/grüner Diff mit Zeilennummern. Im Vollbild klappt ein Klick "
        "die ganze Ausgabe auf. rahmen: die bisherigen Kästen. Rückfragen bleiben immer groß."),
    Cmd("/modus", "Arbeitsmodus: chat · lesen · normal · auto · autoan (Shift+Tab)", "[name]",
        "💬 Chatten (alles fragt, Merken frei) · 👁 Nur Lesen (Ändern gesperrt) · "
        "⚙ Normal (Ändern fragt) · ⚡ Auto (ohne Rückfragen im Ordner, 5-min-Zünder) · "
        "🚀 Auto ON (wie Auto, bleibt an bis zum Umschalten). "
        "In beiden Auto-Modi läuft Riskantes nur von der Gästeliste (/whitelist): sonst hält "
        "NemiCLI an und fragt. Shift+Tab schaltet durch. Jeder Bereich hat seine eigene Stufe: 💬 Chat = dieser "
        "Modus; 🟦 Coding = frei (im Projekt durcharbeiten) oder vorsicht – solange der Coding-Assistent an ist, "
        "schaltet Shift+Tab diese Stufe, unten steht sie neben dem Projekt; 🎨 Bilder = frei (malen ohne Rückfrage, "
        "in jedem Bereich) oder fragen. Zusätze: coding frei|vorsicht · bild frei|fragen (auch unter ⚙ Einstellungen)."),
    Cmd("/bild", "Bilder 🎨: malen · Krea-Atelier · Bild-Modell · Schritte · Gesichts-Korrektur",
        "<beschreibung> [--figur] | atelier | galerie | modell [name] | schritte | gesicht [an|aus]",
        "Ohne Zusatz ein Menü. `/bild atelier` öffnet die Bild-Werkstatt (Malen, Galerie und LoRA, auch /pic), "
        "`/bild galerie` gleich die Galerie (Bilder markieren und mit 👍/👎 bewerten, Kugel-Bilder getrennt, je Motiv "
        "eine Karte), `/bild modell` wählt den "
        "Bild-Motor (früher /bildmodel). "
        "Malt ein Bild mit dem aktiven Motor, den Prompt genau so, wie er dasteht. Mit --figur malt es die Figur der "
        "aktiven Persönlichkeit: der 🔒 Kern steht davor, dazu ihr Seed und die gebundene Bild-LoRA (Kern · [name] · "
        "Prompt). '/bild schritte' stellt die Krea-2-Schritte dauerhaft ein (8 bis 16, Auswahl mit Enter). "
        "'/bild gesicht an|aus' schaltet die Gesichts-Korrektur für alle Bilder (Gesichter nach dem Malen vergrößert "
        "nachmalen); --ohne-gesicht lässt sie für ein Bild weg. Bei Z-Image gehen --neg \"...\" zusammen mit --cfg 2 und --sampler. Jedes Bild trägt fest "
        "„AI-generated by …“ und den KI-Vermerk in der PNG-Datei; Text, Design, Größe und Ecke stellt der Nutzer im "
        "Controllcenter ein (Kennzeichnung). Deepfakes macht NemiCLI nicht: Ein Prompt danach schaltet den "
        "Bildgenerator ab, einschalten kann ihn nur der Nutzer dort. "
        "'/bild prompts' zeigt die Prompt-Bibliothek "
        "(alle Krea-Prompts mit Urteil, für die KI eine Hilfe vor dem Malen), '/bild prompts einlesen' holt die "
        "vorhandenen Bilder dazu."),
    Cmd("/bildmodel", "Bild-Modell wählen 🎨 (Krea 2, Z-Image, FLUX.2, Stable Diffusion, WebUI/ComfyUI oder Cloud)", "[name|cloud …]",
        "🟣 Krea 2 (eigene Pipeline) ODER weitere eigene Bild-Motoren (🟩 Z-Image, 🟦 FLUX.2 klein, 🟧 Qwen-Image, "
        "🟪 FLUX.1, 🟥 Chroma, 🟫 Stable Diffusion (SDXL und SD 1.5 als ganzer Checkpoint); Dateien in "
        "KI-Modelle/KI-Bild/BildgenKI/<Name>/, alle Teile in diesen einen Ordner, siehe Anleitung.txt; 🔎 Ordner prüfen zeigt, was fehlt; "
        "bf16/FP8/MXFP8/NVFP4/INT8 oder GGUF – auch für Krea 2, dort mehrere Modelle im Krea2-Ordner, "
        "Raw mit 52 Schritten und CFG; Menüpunkt 'Bild-Modelle-Ordner öffnen') ODER "
        "🌐 Modelle einer laufenden Forge/A1111-WebUI bzw. "
        "🧩 ComfyUI ODER ☁ Cloud ohne Grafikkarte (OpenAI, Google, xAI, Together mit dem Schlüssel von /model; "
        "Black Forest Labs/FLUX.2, Ideogram, Runway, fal.ai, Stability, Recraft, Replicate, Luma mit eigenem Schlüssel – "
        "'/bildmodel cloud neu' richtet ihn ein; "
        "'/bildmodel cloud <anbieter>|aus'). Ohne Name: Menü (mit 🔍 Suchen). Die Wahl bleibt gespeichert; "
        "'/bildmodel webui-adresse' ändert den WebUI-Host."),
    Cmd("/venv", "Fenster mit NemiCLIs venv öffnen 🪟 (torch selbst installieren)", "",
        "Öffnet eine Konsole mit aktiviertem venv und zeigt den torch-Befehl für diese Grafikkarte (NVIDIA: der "
        "installierte CUDA-Bau, wenn er passt, sonst der neueste im PyTorch-Index bis zur Grenze des Treibers). "
        "Einfacher: /update torch."),
    Cmd("/wissen", "Zeigt, was NemiCLI gelernt hat"),
    Cmd("/wächter", "Wächter 🛡: die letzte Antwort der KI mit ➕ oder ➖ werten (nur du)", "+ | - [Grund]",
        "🛡 Wertet die letzte Antwort des aktiven Modells: '/wächter +' (gut) oder '/wächter -' (nicht optimal), "
        "gern mit Grund dahinter ('/wächter - hat geraten statt nachgesehen'). Der Grund bleibt bei dir. Die KI "
        "erfährt nur, dass sie ein ➕ oder ➖ bekam – den Befehl, den Grund und die Rangliste sieht sie nie. Aus "
        "allen Wertungen rechnet der Wächter Werte: Punkte je Modell, Stärken je Thema, Verlauf und welche "
        "Temperatur am besten ankommt – zu sehen in /control unter 🏆 Toplist-KI. Dort schaltest du auch, ob "
        "NemiCLI die Temperatur der Cloud-Modelle aus deinen Wertungen selbst wählt (Vorgabe aus)."),
    Cmd("/gedaechtnis",
        "Gedächtnis 🧠: Erinnerungen · Archiv · einlesen · aufräumen · Wissen · Embedding-Modell",
        "[archiv · zurueck <Nr> · einlesen · aufraeumen · wissen · embeddings]",
        "Ohne Zusatz ein Menü. Erinnerungen ansehen und löschen, `archiv` = Ersetztes und Vergessenes, "
        "`zurueck <Nr>` holt aus dem Archiv zurück. Dazu, was früher eigene Befehle waren: `einlesen` (Einlese-"
        "Speicher jetzt einlesen), `aufraeumen` (Gedächtnis verdichten), `wissen` (gelernte Schnipsel und "
        "Notizen), `embeddings` (Embedding-Modell wählen) – die alten Namen gehen weiter."),
    Cmd("/einlesen", "Einlese-Speicher jetzt ins Gedächtnis einlesen 📦 · stand", "[stand]",
        "📦 Chats, Notizen, Skills, Berichte, Wissen und Bilder sammeln sich im Einlese-Speicher: gleich nach "
        "Stichworten findbar, nach Bedeutung erst nach dem Einlesen. Der Balken zeigt den Stand („38k │ 500k“) und füllt sich "
        "in halben Feldern, ändert er sich, leuchtet er kurz auf: bis 250k grün, dann orange, ab 400k dunkelrot. Bei 495k startet das Einlesen von selbst, sobald keine Antwort "
        "läuft und die GPU Platz hat. Es rechnet nur auf der GPU (höchstens 25 % des Grafikspeichers, Config "
        "embedding_vram_anteil, ohne Grafikkarte auf der CPU) und trennt einen festen Block ab: Was du danach "
        "schreibst, sammelt der nächste Speicher. /einlesen startet es früher. Ein Bild zählt 800 Token, Text "
        "Zeichen / 4."),
    Cmd("/embeddings", "Embedding-Modell fürs Gedächtnis 🧬: wählen · Hugging Face",
        "[<Ordner>|huggingface]",
        "🧬 Welches Modell aus KI-Modelle/KI-Gedaechtnis/Suchmodell die Texte fürs Gedächtnis in Vektoren "
        "umrechnet: ein Ordner mit safetensors (transformers) oder mit genau einer .gguf "
        "(eigener Motor, gepackt auf der GPU). Empfohlen: EmbeddingGemma 2 (klein, ~310 MB in Q8, lädt "
        "/einrichten modelle; eine mmproj-….gguf daneben ist der Bild- und Ton-Teil: Bilder, Videos und Ton werden nach "
        "Inhalt auffindbar, Werkzeug medien_suchen). Qwen3-Embedding geht weiterhin. Config embedding_dim 512/256/128 "
        "kürzt die Vektoren von EmbeddingGemma 2 (Matryoshka, weniger Platz; danach rechnet NemiCLI das Gedächtnis neu). Ein Wechsel rechnet das Gedächtnis "
        "nach und nach neu um. 'huggingface' öffnet die Modellsuche."),
    Cmd("/reflektieren", "Über das Gespräch nachdenken & Lehren merken 🪞 · auto an|aus · selbst",
        "[auto an|aus · selbst [verlauf|zurueck|an|aus]]",
        "🪞 Reflexion über das Gespräch; danach sieht die Persönlichkeit ihren Selbstentwurf an (nur Cloud oder lokal "
        "ab 6B). Im Takt zusätzlich morgens, mittags und abends je einmal im Leerlauf. 'selbst' zeigt den Stand, "
        "'selbst zurueck' holt den vorigen zurück."),
    Cmd("/ablauf", "Befehlsfolgen aufnehmen und abspielen ▶ · erkennt Wiederkehrendes und lernt beim Abspielen",
        "[<name> · aufnehmen <name> · stopp · speichern <name> · liste · anhaengen <name> · loeschen <name> · "
        "vorschlaege an|aus · vergessen]",
        "▶ Abläufe: '/ablauf aufnehmen morgen' nimmt jede folgende Eingabe auf (auch Chat-Nachrichten), "
        "'/ablauf stopp' speichert, '/ablauf morgen' spielt sie nacheinander ab wie getippt – Esc bricht ab. "
        "NemiCLI merkt sich deine Slash-Befehle: Machst du dieselbe Folge von 2–6 Befehlen in drei Sitzungen, "
        "schlägt es vor, sie mit '/ablauf speichern <name>' zu sichern. Beim Abspielen lernt der Ablauf mit: "
        "Schritte mit Fehlermeldung stehen in '/ablauf liste', und tippst du danach oft denselben Befehl, "
        "hängt '/ablauf anhaengen <name>' ihn an. Nur deine eigenen Eingaben zählen, nicht die der KI; /schluessel "
        "und alles, was nach einem Schlüssel oder Token aussieht, wird nie gespeichert. "
        "'/ablauf vergessen' leert den Verlauf, 'vorschlaege aus' schaltet die Vorschläge ab. "
        "Die KI startet keine Abläufe."),
    Cmd("/lernen", "Lernen 🌱: Lern-LoRA (nachts) · Lehren ziehen (reflektieren) · Übungsmodus",
        "[an|aus · jetzt · anhalten · nacht <0–23>|aus · staerke <0–2> · vergessen · reflektieren … · uebung …]",
        "`reflektieren` = Lehren ziehen und Selbstentwurf (früher /reflektieren), `uebung` = Übungsmodus "
        "(früher /uebung). "
        "🌙 Lern-LoRA (nur lokale GGUF-Modelle im eigenen Motor, Bauarten qwen35 und gemma4): Aus den Gesprächen "
        "der aktiven Persönlichkeit entstehen Beispiele – Frage und direkte Antwort, nur Runden ohne Werkzeug und "
        "ohne Korrektur danach; was im Gedächtnis als neu galt, zählt mehr. Die Fragen werden nach Thema "
        "gruppiert (bis 4), jedes Thema bekommt ein eigenes LoRA. Vor jeder Antwort wird das passende Thema "
        "angeklinkt; es wechselt nur, wenn ein anderes deutlich besser passt (ein Wechsel liest das Gespräch neu "
        "ein). Im Coding-Assistenten gilt das Coding-LoRA. '/lernen an' schaltet Training und Anklinken ein "
        "(Vorgabe aus), trainiert wird nachts ab 3 Uhr im Leerlauf, einmal je Nacht und nur mit genug Neuem – "
        "eine Eingabe hält es an, es macht beim nächsten Mal weiter. '/lernen jetzt' trainiert sofort (Esc hält "
        "an), 'nacht 2' verschiebt die Uhrzeit, 'staerke 0.7' dämpft, 'vergessen' löscht die gelernten Dateien. "
        "Ablage: Profile/<Name>/LoRA/Sprache/<Modell>/ – die Daten verlassen den Rechner nie."),
    Cmd("/aufraeumen", "Gedächtnis verdichten: mit Cloud-KI ähnliche und alte Notizen prüfen, sonst doppelte "
        "verschmelzen (alles ins Archiv) 🗜"),
    Cmd("/start", "📁 Wo dein NemiCLI-Ordner liegt (Chats, Bilder, Modelle)", "",
        "📁 Öffnet das Fenster, in dem du deinen NemiCLI-Ordner wählst – den Ort "
        "für Chats, Bilder, Modelle und alles Gelernte. Der ist absichtlich vom "
        "Programm-Ordner getrennt: so darf NemiCLI umziehen oder neu gebaut "
        "werden, ohne dass deine Daten das mitmachen. Es wird nichts gelöscht – "
        "beim Wechsel wird kopiert, das Original bleibt liegen."),
    Cmd("/einrichten", "Einrichten 🧭: Seite im Controllcenter – Python, PyTorch, Pakete, Modelle mit einem Klick",
        "[modelle · venv · doku · terminal]",
        "🧭 Öffnet die Seite Einrichten im Controllcenter: sechs Schritte mit Stand (Python und venv, PyTorch, Pakete, "
        "KI zum Reden, Modelle, Persönlichkeit). „Alles Empfohlene einrichten“ holt nach einer Bestätigung alles, was "
        "fehlt, mit Fortschritt und Anhalten; Angefangenes geht später weiter. "
        "`terminal` startet stattdessen den Ablauf hier im Terminal, `venv` öffnet das Fenster mit dem venv für torch (früher /venv), `doku` lädt die Offline-Doku für den "
        "Coding-Assistenten (früher /doku). "
        "Im Terminal installierst du torch selbst im venv-Fenster, das er dir öffnet (/venv). Ist das LoRA eines "
        "Gemma-Helfers mitgeliefert, wählst du am Anfang Gemma 4 E2B/E4B (Grundmodell Q4_K_M von unsloth, "
        "lädt /einrichten; braucht torch): Gemma fragt im Gespräch Anrede, Persönlichkeit und Cloud/lokal ab. "
        "Sonst läuft der klassische Ablauf Schritt für Schritt. `/einrichten modelle`: "
        "die Modelle der Motoren freiwillig nachladen – Gedächtnis, Reranker, Bildbeschreiber, Stimme, Musik, "
        "Porträt – mit Lizenz und Größe vorab, aus der offiziellen Quelle, SHA-256 geprüft, direkt in "
        "den richtigen Ordner; Esc hält an, nochmal wählen setzt fort. Krea 2 nur als Hinweis (Ordner und "
        "Link). Sprach-Modelle: /model."),
    Cmd("/selbsttest", "Selbsttest 🔧: Module, Ordner, Einrichtung prüfen", "",
        "🔧 Prüft ohne Neustart, ob alle Module laden, die Ordner da sind und die "
        "Einrichtung stimmt – dasselbe wie `NemiCLI.exe --selftest`, nur im Chat."),
    Cmd("/statistik", "📊 Was du mit NemiCLI machst (lokal, alle Sitzungen)", "[reset]",
        "📊 Sammelt lokal, wie du NemiCLI nutzt: Befehle, Werkzeuge, Modelle, "
        "Persönlichkeiten, Modi, Tokens, Kosten, Bilder, aktivste Zeiten. Keine "
        "Chat-Inhalte. '/statistik reset' setzt zurück."),
    Cmd("/version", "Version, Python, Modell anzeigen"),
    Cmd("/protokoll", "Aktions-Protokoll 📜: was wann lief, mit Befehl", "[anzahl]",
        "📜 Jede Aktion steht dauerhaft in learned/aktionen.log – Zeit, ändert/liest, "
        "Werkzeug, ausgeführt/abgelehnt/gesperrt, wer (auch Helfer), Beschreibung. "
        "Auch lesende Aktionen, denn die fragen nicht nach. Ohne Zahl: die letzten 30."),
    Cmd("/doku", "Offline-Doku 📚: Python und MDN für den Coding-Assistenten", "[laden python|mdn · loeschen <quelle>]",
        "📚 Lädt die offizielle Python-Doku (~4 MB, passend zur Python-Version) oder MDN (HTML, CSS, "
        "JavaScript, Web-APIs; großer Download) und legt einen Volltext-Index an. Die KI sucht darin mit "
        "doku_suchen, statt aus dem Gedächtnis zu raten. Ohne Zusatz: was geladen ist."),
    Cmd("/charakter", "Charakter 🎭: deine Charaktere wählen, Kern, Aussehen, Kopf-Editor, neue erschaffen",
        "[name · neu · chat · bearbeiten · liste · kopf · oeffnen · zeigen]",
        "🎭 Ein Befehl für alles rund um die Charaktere (Persönlichkeiten). Ohne Zusatz öffnet sich das Fenster: oben "
        "deine Charaktere mit Bild – ein Klick macht einen aktiv, ➕ Neu führt zur Galerie. Darunter "
        "für den aktiven: 🧬 Kern (der Körper ohne Kleidung) mit ✏️ Kern & Sprechweise ändern (Kern-Fenster), "
        "🔒 sperren und ⏪ zurückholen · 🙂 Kopf-Editor (neue Gesichts-Varianten, ein Klick übernimmt Kern und "
        "Seed) · 🎨 Aussehen, Stil und Seed mit Vorschau · 📝 Name, Wesen und Ton (im Terminal) · 🗝️ eigener "
        "Bereich · 📄 Charakter-Datei · 📋 Kopie · 🗑 Löschen (mit Rückfrage). Die Knöpfe laufen wie "
        "getippte Befehle, mit denselben Sperren. "
        "Galerie: 🎲 Zufall – die KI erfindet 3, 6 oder 9 (wer, Alter ab 18 und Wünsche wählbar), Krea malt je ein "
        "Porträt. ⚡ Schnell – Geschlecht, Alter, Aussehen und bis zu 8 Eigenschaften anklicken, daraus 6 Varianten. "
        "💬 Frei mit der KI – einfach erzählen, sie schreibt den Steckbrief mit. Danach ansehen, mit ✨ verbessern, "
        "neu malen, Namen wählen und übernehmen: Das legt Persönlichkeit, Charakter-Datei und Profilbild an. "
        "`/charakter <name>` macht einen Charakter direkt aktiv (gilt sofort, bleibt gespeichert). `/charakter chat` öffnet "
        "einen frischen Chat ohne Charakter, er entsteht beim Reden. `/charakter neu` "
        "legt per Fragen eine neue Persönlichkeit an, als Markdown-Datei in Persoenlichkeiten/, die du frei umschreiben "
        "kannst. `/charakter bearbeiten` ändert Name, Kurzbeschreibung, Geschlecht, Ton und Zeilen der aktiven im "
        "Terminal, `/charakter liste` zeigt die Auswahl im Terminal. "
        "`/charakter kopf` öffnet den Kopf-Editor direkt, "
        "`/charakter oeffnen` die Charakter-Datei (Profile/<Name>/<name>.json: Seed, Stil, Outfits, Posen, Regeln) "
        "im Editor, `/charakter zeigen` zeigt sie im Terminal. Anlegen und ändern kann auch die KI "
        "(charakter_aendern, mit Bestätigung). Oder ihr entwickelt den Charakter im Gespräch: Die KI schreibt ihn vor, "
        "du siehst alt und neu und trägst ihn mit „Einfügen“ selbst ein."),
    Cmd("/kugel", "Schwebekugel 🔮: Gesicht der Persönlichkeit malen, ansehen, entfernen",
        "[malen [beschreibung|bereich|alle] · motive · impuls an|aus · ankommen an|aus · leben an|aus · "
        "musik an|aus · zuschauen an|aus · auto an|aus · vorne an|aus · erinnerungen · weg · ordner]",
        "🔮 Zwei Striche oben in der Terminal-Leiste: Das Terminal wird zur Kugel; Doppelklick auf die Kugel öffnet es "
        "wieder oder startet es. Die Kugel zeigt das Gesicht rund im Leuchtring (ohne Bild den Anfangsbuchstaben): Türkis-Lila-Pink in "
        "Ruhe, orange bei offenen Alarmen, rot bei echten, der Ring dreht sich, solange sie arbeitet. Maus kurz "
        "ruhen lassen oder klicken klappt eine Leiste aus der Kugel: Name, Lage (denkt nach, offene Hinweise …) und "
        "Eingabe, der Rand glüht in den Ringfarben (Enter sendet, Esc klappt sie ein, 💬 öffnet das Chatfenster "
        "mit dem Verlauf – im selben Stil: glühender Rand, Profilbild im Kopf und neben ihren Antworten, Eingabe "
        "als Pille mit ➤, runde Knöpfe 📸 Screenshot, 🩺 Alles ok?, 🖥 NemiCLI öffnen); kommt die Antwort, läuft eine Lichtwelle um die Kugel. Mit der Maus kreisen streichelt "
        "sie weiterhin. "
        "`/kugel malen` lässt die aktive Persönlichkeit sich "
        "selbst beschreiben und malt vier Stimmungsbilder (neutral, froh, ernst, denkt) mit festem "
        "Seed über den Bild-Motor, stellt sie frei und legt sie in Persoenlichkeiten/<Name>/ ab. "
        "`/kugel malen <beschreibung>` nimmt deine Beschreibung; der Seed bleibt der feste aus der Charakter-Datei. `/kugel motive` öffnet den Reiter 🔮 Motive der "
        "Bild-Werkstatt: 20 Bereiche mit rund 400 Motiven und „Eigene Motive“, je Persönlichkeit eine eigene "
        "Auswahl, oben 👗 dein Outfit-Wunsch (Oberteil, Hose/Rock, Schuhe – leer wählt sie selbst; „Einkleiden & malen“ malt ihn als eigenes Outfit) – ein Klick schaltet ein Motiv an oder aus, ausgeschaltete malt niemand und die Kugel zeigt sie "
        "nicht (gemalte Bilder bleiben liegen); besprechen, an- und ausschalten und eigene Motive anlegen geht "
        "auch im Gespräch mit der KI (Werkzeug kugel_motive, mit Bestätigung). `/kugel malen <nummer|bereich>` "
        "oder `alle` malt die fehlenden eingeschalteten mit derselben Figur (10 Schritte je Bild). `/kugel malen figur` malt dieselbe Figur ganz und sitzend in 10 Posen "
        "(sitzt, winkt, denkt nach, prüft, arbeitet, freut sich, Herz, grinst, neugierig, döst) für die Figur rechts "
        "im eigenen Terminal-Fenster (Persoenlichkeiten/<Name>/Figur/, /terminal figur an|aus). `/kugel impuls an`: ab und an (alle 1–3 h) ein freier Moment – "
        "sie entscheidet selbst, ob sie etwas sagt, malt oder still bleibt; das steht auch im NemiCLI-Chat, und schaust "
        "du nicht hin, kommt ein Hinweis neben der Uhr. Malen nur mit Guthaben und genug freiem Grafikspeicher (Controllcenter › Guthaben, Vorgabe 11 GB). `/kugel ankommen` (Vorgabe an): kommst du nach "
        "mindestens 3 Stunden zurück, gibt es vielleicht eine Begrüßung an der Kugel. `/kugel leben` (Vorgabe an): "
        "sie schläft, wenn du weg bist, gähnt nachts und morgens, freut sich übers Streicheln (Maus kreisen, langsam "
        "drüberstreichen), kichert beim Anstupsen (Rechtsklick), wird schwindelig, wenn man wild hin und her fährt, "
        "neigt sich zum Mauszeiger, zeigt ein passendes Motiv zu dem, was du machst (Spiel, Code, Video, Langeweile), "
        "zieht nachts ihren Schlafanzug an, wenn sie einen hat, und setzt sich ab "
        "und zu auf die Kante des aktiven Fensters. `/kugel musik` (Vorgabe an): läuft Musik länger, sagt sie ab und zu "
        "etwas zum Lied (Spotify, YouTube, VLC …). `/kugel zuschauen an` (Vorgabe aus): läuft ein Spiel, schaut sie "
        "alle paar Minuten auf den Bildschirm und sagt etwas, wenn es spannend ist (Cloud-Modell mit Bild-Eingang; "
        "lokal nur, wenn genug Grafikspeicher frei ist) – sie ist dann auch beim Spielen da, wenn NemiCLI offen ist. "
        "Zieh sie an den linken, rechten oder oberen Bildschirmrand: Sie wird zur Randleiste und bleibt auch neben "
        "dem Terminal; wegziehen macht sie wieder rund. Dort 👁 Auge: ein Klick, und sie sieht das vorderste Fenster, "
        "jeder weitere wechselt den Bereich (rechte Hälfte, linke Hälfte, ganz), lang drücken oder Rechtsklick "
        "schließt es. ＋ zieht den Bereich selbst auf, daneben der Rahmen an/aus; alle drei auch unten im Chatfenster. Sie sieht nur diesen Bereich und "
        "sagt ab und zu etwas dazu; ein roter Punkt oben rechts blinkt, solange sie hinschaut. Bei Banking, "
        "Bezahlen, Anmelden, Passwortfeldern, privaten Fenstern und beim Seitenwechsel geht das Auge zu. Bei einem "
        "Cloud-Modell geht das Foto des Bereichs an den Anbieter. "
        "Strg+Alt+N öffnet ihr Fenster jederzeit, auch über einem Spiel: Fragen zum Spiel schlägt sie im Netz nach "
        "(Config kugel_frage_taste, \"aus\" schaltet ab; kugel_zuschauen_min = Minuten zwischen zwei Blicken). "
        "Im exklusiven Vollbild zeigt Windows nichts darüber – „Randloses Fenster“ im Spiel wählen. Was ihre Figur trägt, wählt sie selbst (Outfits). Bilder und Dateien kannst du ihr auf die Kugel ziehen. "
        "`/kugel erinnerungen` zeigt offene Erinnerungen („erinnere mich in 20 Minuten an …“). "
        "`/kugel auto an|aus` schaltet Freier Moment, Begrüßen, Desktop-Leben, Musik und Zuschauen auf einmal "
        "(die einzelnen Schalter gibt es weiter); Erinnerungen kommen immer. `/kugel vorne` (Vorgabe an): die Kugel "
        "bleibt über allen Fenstern, NemiCLI holt sie zurück, wenn etwas sie verdeckt – aus: ein normales Fenster. "
        "`/kugel weg` = zurück zur Kugel."),
    Cmd("/wache", "Systemwache 🛡: Sensoren, Regeln, lernendes Modell – im Hintergrund",
        "[fenster · status · alarme · start · stop · …]",
        "🛡 '/wache fenster' – oder ein Klick auf das Wache-Symbol in der Taskleiste – öffnet das Wache-Fenster: links die Alarme (Filter, Suche), rechts der Steckbrief mit "
        "Pfad, Elternprozess, Kommandozeile und live geprüfter Signatur, darunter die Knöpfe fürs Urteil (harmlos, "
        "gesehen, unklar, echt) – damit änderst du jedes Urteil. Unten rechts die Wache-KI mit eigenem Prompt und "
        "eigenem Cloud-Modell (oben wählbar, läuft neben dem Chat): sie prüft mit Belegen statt Vermutungen, "
        "recherchiert im Netz und bewertet selbst – nach Netz-Text „harmlos“ nur bei gültiger Signatur auf diesem "
        "Rechner; was du besser selbst entscheidest, legt sie dir als Karte mit Ja/Nein vor. "
        "Die Wache läuft als Hintergrund-Prozess mit Symbol in der Taskleiste: Prozesse, "
        "Netz und Dateien werden beobachtet, feste Regeln (R001 ff.) und ein eigener Isolation Forest "
        "bewerten, ab 200 Ereignissen wird trainiert, dann alle 200 von selbst. Dazu ein "
        "Folgen-Netz (GRU), das ungewöhnliche Abläufe in Prozess-Ketten erkennt – zuerst im "
        "Schattenmodus (nur Protokoll); scharf schaltest nur du mit /wache dl warnen. Bei Alarm "
        "wird die aktive Persönlichkeit geweckt, prüft nach, urteilt und darf in deinen "
        "Grenzen justieren – alles im Protokoll. Ohne Zusatz: Lage. Weitere: alarme [id], "
        "ereignisse [prozess], inventar [art] (Schutzlage: schutz, firewall, zertifikat, konto, freigabe, geraet, erweiterung, udp – Alarme R025–R033), regeln, justierungen, rueckgaengig, bestaetigen (Pausen und Aufträge ohne gültige Unterschrift ansehen und übernehmen), schwelle <x>, "
        "trigger <mittel|hoch|kritisch|nie>, trigger <5–20> (ab so vielen ungeprüften Alarmen jeder "
        "Stufe wird sie geweckt und muss jeden bewerten; Standard 5), stumm/laut <R00x> oder ein Paar <R00x@programm.exe> "
        "(die KI darf nur Paare stumm schalten, nie ganze Regeln; R007, R012, SIGMA, WS-001 und CVE-001 nie), "
        "anleitung ok (eine außerhalb von NemiCLI geänderte wache_alarm.md bzw. Agenten/systemwache.md als deinen "
        "Stand übernehmen – bis dahin warnt der Weckruf und zeigt sie nur als fremde Daten; WS-001 meldet fremd "
        "veränderte Lern-Dateien der Wache), grenzen, training, selbsttest, "
        "dl [schatten|warnen|aus|an|zurueck|schwelle <x>] (Folgen-Netz: Stand, Schatten-Funde, Version zurückdrehen), "
        "programm [<name> [tage] · stop <name> · status <name> · erlauben <name> <prozess>] (Programm-Absolvierung: die Wache lernt, welche Hintergrund-Prozesse ein Programm startet, und meldet danach Neues als R015 – oder der KI sagen „pass auf Steam auf“), "
        "netz [adresse|Meldung einfügen|warnen|schatten|aus|an|zurueck|register an|aus] (Netzwächter: wer steckt hinter einer Adresse – Name, Besitzer laut Adressregister, ob NemiCLI selbst sie nutzt; ohne Zusatz die Verbindungen nach draußen mit Ampel; ML + DL beginnen im Schattenmodus), "
        "ki [name] [stunden] · warnen|schatten|an|aus · ml warnen|schatten|an|aus (KI-Tracker: welche KIs aktiv waren – Claude Code, Codex, NemiCLI, "
        "Programme, die mit KI-Diensten sprechen –, ihre Zeitleiste aus den eigenen Protokollen und von außen gesehen, "
        "Alarme R019–R024; der Gegencheck R024 – Programm gestartet, das im Protokoll der KI fehlt – beginnt im "
        "Schattenmodus, scharf schaltest nur du; das KI-Modell ML-003 lernt je KI, was sie sonst tut, und meldet "
        "Ungewöhnliches – auch im Schattenmodus, bis du „ki ml warnen“ wählst), "
        "ml zurueck (Isolation Forest auf die vorige Version; nach jedem Zurückdrehen lernt das Modell erst nach deinem nächsten Training (Tray oder /wache training) wieder von selbst), "
        "start, stop, an, aus, autostart an|aus, kugel an|aus, "
        "reset [teil|voll] (teil: nur die ML-Modelle, sie lernen aus den Ereignissen neu; voll: die Wache komplett "
        "auf null samt Sicherungen – beides erst nach getipptem Confirm + heutigem Datum, z. B. Confirm30112026; "
        "im Wache-Fenster unter ♻). "
        "termin [status] (Auto-Vollscan: ein Fenster, in dem du Wochentage, Uhrzeit und „bei Systemstart“ wählst; "
        "der Plan liegt, wo die KI nicht hinkommt; geplante Scans zählen nicht gegen die Wochengrenze), "
        "fullscan [status|termin] (zeigt Stand und Zeitplan und öffnet das Scan-Fenster; Start, Pause und Stopp gibt es nur dort; „termin“ wie /wache termin): jede Festplatte mit Partitionen und Volumes (auch ohne "
        "Laufwerksbuchstaben, auch versteckte) als Ausgangsstand – jede Datei mit Attributen, für Programme "
        "und Skripte Hash, Signatur und Download-Herkunft (Änderungen zum letzten Lauf im Bericht), "
        "zusätzliche Datenströme, Verweise und nicht lesbare Ordner mit Grund; je Laufwerk Dateiarten und "
        "größte Ordner; dazu Autostart, Dienste, Aufgaben, Treiber und Netz mit Ampel; mit Windows-Build "
        "und Updates, fortsetzbar, das Modell lernt den Stand mit. Von Windows gesperrte Systembereiche "
        "sind Revier des Virenschutzes und bleiben zu. Die Schwebekugel schwebt "
        "auf dem Desktop, wenn kein Terminal offen ist – Maus kurz darauf ruhen lassen oder klicken klappt eine "
        "Leiste mit Name, Lage und Eingabe aus der Kugel, die Antwort kommt als Blase; 💬 öffnet das Chatfenster "
        "mit dem Verlauf."),
    Cmd("/cve", "CVE-Liste ⚠: bekannte Schwachstellen als Gefahrenwissen",
        "[status · laden <ordner> [voll] · stopp · suchen <…>]",
        "⚠ Lädt die offizielle CVE-Liste (cvelistV5, entpackt, Ordner mit Unterordner cves) als Gefahrenwissen nach "
        "learned/gefahren.db – nie als harmlos oder normal, nie ins Gedächtnis. Import nur von Hand, im eigenen "
        "Prozess, abbrechbar (stopp); wiederholt liest er nur Neueres (deltaLog.json), voll liest alles neu. Ist die "
        "Liste einmal geladen, holt /update die fehlenden Tagespakete von GitHub (SHA-256 geprüft). Danach "
        "prüft die Wache installierte Software (CVE-001: Version sicher betroffen, CVSS ab 7; je Programm ein Alarm, "
        "nie gedämpft, die KI kann ihn nie stumm schalten oder als harmlos schließen). Die KI liest die Liste nur "
        "mit cve_suchen, gerahmt als Daten. Ohne Zusatz: Stand. suchen <text|CVE-ID|produkt version>. Unabhängig "
        "davon holt die Wache einmal am Tag die aktiv angegriffenen Lücken (CISA-KEV über die NVD) und prüft die "
        "Python-Pakete bei OSV.dev und die Sicherheitsmeldungen lokaler KI-Server (KoboldCpp, text-generation-webui) bei GitHub (Einstellung gefahrenrunde)."),
    Cmd("/kompass", "Kompass 🧭: beim Tippen von / ein Fenster mit allen Befehlen daneben",
        "[an · aus]",
        "🧭 Ist der Kompass an, öffnet sich beim Tippen von / neben dem Terminal ein Fenster mit allen Befehlen. "
        "Tippst du weiter, leuchtet der passende Befehl auf, seine Unterpunkte stehen als Knöpfe darunter. Ein Klick "
        "setzt den Befehl in die Eingabe – ausgeführt wird erst mit Enter. Das Fenster nimmt dir die Tastatur nicht "
        "weg und verschwindet, sobald die Eingabe nicht mehr mit / beginnt. Ohne Zusatz: Stand."),
    Cmd("/zeitplan", "Zeitplan 📅: Aufträge, die NemiCLI zu festen Zeiten von selbst erledigt – im Fenster mit Kalender",
        "[liste]",
        "📅 Öffnet das Zeitplan-Fenster: links ein Kalender (Tage mit Läufen sind markiert, ein Klick zeigt, was dann "
        "startet) und die Aufträge, rechts Name, Auftrag und Zeit (täglich, wöchentlich, alle … Minuten/Stunden, "
        "einmal, bei Anmeldung). Speichern trägt den Auftrag in die Windows-Aufgabenplanung ein, Löschen nimmt ihn "
        "heraus; der Bericht jedes Laufs landet in Berichte/. Schlägt die KI einen Auftrag vor, geht das Fenster mit "
        "dem Vorschlag auf – eingetragen wird erst mit deinem Klick. 'liste' zeigt alles als Text."),
    Cmd("/backup", "Backup 💾: Teil (Bilder, Persönlichkeiten, Profile) oder vollständig – Zip mit SHA-256, danach Nachträge · auspacken",
        "[teil · voll · voll modelle · … ganz · auto [jetzt] · pruefen · auspacken <name> · datei <pfad> · ordner]",
        "💾 Sichert als Zip mit .sha256 daneben in den Ordner Backup/ im Daten-Ordner. 'teil' = Bilder, "
        "Persönlichkeiten, Profile, Assistenz. 'voll' = ganzer Daten-Ordner und Programm (ohne venv, Cache, Modelle); "
        "'voll modelle' auch mit Modelldateien (sehr groß). Gibt es schon ein volles Backup derselben Art "
        "(höchstens 30 Tage alt), entsteht ein Nachtrag mit nur dem, was seitdem neu oder geändert ist; "
        "'ganz' sichert trotzdem alles neu. 'auspacken <name>' stellt in einen neuen Ordner wieder her "
        "(Nachtrag + sein volles Backup, jede Datei geprüft). 'pruefen' rechnet die Prüfsummen nach. "
        "Esc bricht ab. Ohne Zusatz: vorhandene Backups. 'auto': einmal am Tag sichert NemiCLI von selbst "
        "Gedächtnis, Profile, Persönlichkeiten, Agenten, Skills, Zeitplan und Config (ohne Bilder, Modelle, "
        "Datenbanken) und überschreibt dabei NemiCLI_auto_aktuell.zip – der Stand davor bleibt als "
        "NemiCLI_auto_vorher.zip. Ist das Gedächtnis kaputt oder plötzlich halb leer, hält sie an und sagt es; "
        "'auto jetzt' sichert sofort, auch dann. 'datei <pfad>' zeigt die 🕰 Zeitleiste einer Datei: alle "
        "älteren Stände aus Papierkorb und Backups; '… vergleich <nr>' zeigt, was sich seitdem geändert hat, "
        "'… holen <nr>' legt den alten Stand als Kopie daneben (überschreibt nichts)."),
    Cmd("/undo", "Papierkorb 🗑: Gelöschtes/Überschriebenes zurückholen", "",
        "🗑 Vor jedem loeschen, datei_schreiben, datei_bearbeiten und Überschreiben beim "
        "verschieben landet der alte Stand in Papierkorb/ (im Daten-Ordner). Hier siehst du "
        "die letzten zehn Sicherungen und holst eine zurück. Nach 30 Tagen räumt sich der "
        "Papierkorb selbst auf."),
    Cmd("/schluessel", "Schlüssel 🔑: Programm-Ordner auf Zeit für die KI öffnen (jede Änderung fragt)",
        "<minuten> [aufgabe] · aus",
        "🔑 Im NemiCLI-Programm-Ordner darf die KI Quelltext und KI-Modelle/ nur ansehen, nie ändern. '/schluessel 30 Tippfehler in ui.py' öffnet "
        "ihn 30 Minuten für genau diese Aufgabe – jede Änderung fragt dich trotzdem einzeln, danach ist "
        "wieder zu. '/schluessel aus' schließt sofort. Ihr Daten-Ordner ist davon unabhängig: dort "
        "schreibt sie ohne Rückfrage (Protokoll + Papierkorb)."),
    Cmd("/limit", "Obergrenze 🛑: wie viele Dateien die KI pro Sitzung löschen darf", "[zahl]",
        "🛑 Mehr als das Limit (Standard 20) auf einmal oder in Summe → STOPP, ohne Rückfrage. "
        "Nur du änderst es: '/limit 50'. Die KI hat dafür kein Werkzeug."),
    Cmd("/whitelist", "Befehls-Whitelist ✅: welche `befehl`-Kommandos als harmlos gelten", "[befehl]",
        "🟢 Reine Abfragen von der offenen Liste (Get-Process, nvidia-smi --query, git status …) laufen in jedem Modus "
        "ohne Frage; die Liste steht hier und in tools/shellfrei.py. "
        "✅ Sonst fragt `befehl` einmal, wenn das Kommando nur liest oder auf der Whitelist steht "
        "(git status, pip list …) – sonst zweimal, rot markiert. Im Modus Auto laufen dazu die "
        "Einträge der Auto-Liste und Python-Skripte im Arbeitsordner; alles andere hält an. "
        "'/whitelist git push' prüft einen Befehl. Die Liste liegt in befehl_whitelist.json "
        "im Programm-Ordner (Quelltext: Einstellungen/)."),
    Cmd("/update", "Aktualisieren ⬇: venv prüfen – Lücken, fehlende Pakete, Updates · torch = nur PyTorch",
        "[torch]",
        "⬇ Prüft das venv neben NemiCLI gegen requirements.txt und die Bild-Bausteine: fehlt etwas, "
        "passt eine Version nicht, stimmt der torch-Bau nicht zur Grafikkarte, gibt es erlaubte Updates? "
        "Dazu bekannte Sicherheitslücken und Schadpakete aller Pakete (OSV.dev) – behoben wird mit der "
        "ersten reparierten Version. Ist die CVE-Liste geladen, holt /update ihre fehlenden Tagespakete "
        "(GitHub, SHA-256 geprüft). Zeigt eine Liste und fragt; nach dem Installieren prüft ein Import-Test, "
        "ob alles lädt, sonst kommt die alte Version zurück. Mit Cloud-Modell kann die KI die Lücken erklären. "
        "Pakete, die gerade benutzt werden, kommen beim nächsten Start. 🔥 torch (NVIDIA): neuere Version oder "
        "höherer CUDA-Bau, den der Treiber kann, vom PyTorch-Index – eigener Menüpunkt, nur auf Wunsch; ist torch "
        "geladen, beim nächsten Start; danach Prüfung (lädt, Karte, rechnet, FP4), sonst alte Fassung zurück. "
        "Dazu prüft es den aktiven llama.cpp-Build gegen OSV.dev (Lücken im GGUF-Lesen zuerst). "
        "Im Quelltext-Modus mit Git-Remote vorher git pull – nur von einem https- oder SSH-Remote; mit "
        "update_signaturen_pruefen: true in nemicli.config.json nur signierte Commits. '/update torch' holt nur "
        "PyTorch, ohne Menü: den neuesten Bau, den Karte und Treiber können (kein fester CUDA-Bau)."),
    Cmd("/code", "Coding-Assistent 🟦: Programmieren auf festem Weg mit Todo-Liste", "[aufgabe · status · frei · vorsicht]",
        "🟦 Startet den Coding-Assistenten (startet sonst auch von selbst bei Coding-Aufgaben): "
        "Auftragskarte → Recherche → Todo-Liste (🔴 offen · 🟠 Frage · 🟢 geprüft) → Punkt für Punkt "
        "abarbeiten. Grün setzt nur die Prüfung, nie die KI. Ablage im Projekt unter .nemicli/ "
        "(mit memory.md fürs Projekt-Gedächtnis). Dateiaktionen außerhalb des Projekts legt "
        "NemiCLI dir in jedem Modus zur Freigabe vor. "
        "Eigene Stufe, unabhängig vom Arbeitsmodus – im Coding schaltet Shift+Tab sie um, unten steht 🚀 frei bzw. "
        "🛡 vorsicht: frei (Vorgabe) – im Projekt arbeitet sie ohne "
        "Rückfrage und ohne feste Schrittgrenze durch (lesen, schreiben, Tests, Prüfskripte, pip ins venv, git außer "
        "push); fragen tut nur die Rote Liste (außerhalb des Projekts, ganze Ordner löschen, git push oder Verlauf "
        "umschreiben, Downloads, Zeitpläne, Installieren für den ganzen Rechner); dreht sie sich im Kreis, hält sie "
        "an. vorsicht – fragt wie der Arbeitsmodus. Ihre Werkstatt ist .nemicli/ im Projekt (tests/, "
        "probe/, cache/ – auch der Python-Cache landet dort). Fenster-Programme sieht sie sich mit app_ansehen an: "
        "Start auf einem eigenen, unsichtbaren Desktop, Foto nur vom Fenster – bei dir geht nichts auf. "
        "Bleibt an, bis du /codeend tippst oder „Coding aus“ sagst. '/code status' zeigt die Liste."),
    Cmd("/codeend", "Coding-Assistent beenden", "",
        "🟦 Schaltet den Coding-Assistenten ab. Die Ablage .nemicli/ bleibt beim Projekt liegen."),
    Cmd("/systemcheck", "PC prüfen 🩺: CPU, Grafikkarten, RAM, Pakete, was noch fehlt",
        "",
        "🩺 Steckbrief des PCs (CPU mit AVX, alle Grafikkarten, RAM, Windows, womit lokale Modelle "
        "rechnen), prüft die Grafikkarte (auch die Rechen-Stufe wie sm_120), sagt den "
        "passenden torch-Installationsbefehl für genau diesen PC und listet, "
        "welche Modelle und Pakete noch fehlen"),
    Cmd("/ml", "ML-Bericht: was mein Ordner-Sinn erkennt & gelernt hat"),
    Cmd("/ordner", "Ordner 📁: Typ per ML einschätzen (aktueller oder [pfad]) · ML-Bericht", "[pfad · ml]",
        "Ordner-Typ per ML einschätzen; `ml` zeigt, was der Ordner-Sinn erkannt und gelernt hat (früher /ml)."),
    Cmd("/vision", "Bildbeschreiber 👁: Seh-Modell für Modelle, die selbst nicht sehen",
        "[<ordner>|restart|debug|protokoll|ordner]",
        "👁 Sieht das aktive Modell (lokal, Ollama oder Cloud) keine Bilder, schaut ein Seh-Modell aus "
        "KI-Modelle/KI-Vision/Sehmodell/<Ordner>/ (.gguf + mmproj-*.gguf) hin und gibt ihm die Beschreibung als Text – das Bild selbst "
        "geht nirgendwohin. Je Modell ein eigener Ordner; '/vision <ordner>' wählt dauerhaft, ohne Zusatz: "
        "Liste und Stand. Nach 2 Minuten ohne Bild wird er ganz entladen. 'restart': entladen und neu laden. "
        "'debug': Fehlerbericht nach Debugbericht/vision_bericht.txt. 'protokoll': welche Bilder beschrieben "
        "wurden – je Persönlichkeit; dasselbe Bild mit derselben Frage kommt von dort, ohne neu zu laden."),
    Cmd("/voice", "Stimme 🔊: an (jede Antwort) · knopf (nur auf Anfrage) · aus · jetzt · text · call",
        "[an|knopf|aus|jetzt|text|call]",
        "🔊 Stimme der Persönlichkeit (Qwen3-TTS unter KI-Modelle/KI-Stimme/Stimmmodell/). 'an': jede Antwort wird vorgelesen, auf dem "
        "Bildschirm steht nur der Anfang. 'knopf' (Vorgabe): spricht nur auf Anfrage – '/voice jetzt' "
        "oder 🔊 unter einer Antwort im /gui-Fenster liest die Antwort einmal vor – und gibt den Grafikspeicher danach sofort frei. 'aus': bleibt aus, bis du "
        "wieder einschaltest; nichts lädt, auch nicht auf Wunsch der KI. '/voice text' zeigt die letzte Antwort "
        "ganz, Esc stoppt das Sprechen. '/voice call': 📞 freihändig reden wie am Telefon – kurze Pause = Satz fertig, sie "
        "antwortet mit ihrer Stimme; das Mikrofon ist zu, während sie denkt und spricht. Die Sprache wird auf diesem PC "
        "zu Text (Hörmodell unter KI-Modelle/KI-Stimme/Hoermodell/, /einrichten modelle). Ein grüner Punkt oben rechts auf dem Desktop blinkt, solange das Mikrofon offen ist. "
        "Ende: Esc, „auflegen“ oder noch "
        "einmal /voice call."),
    Cmd("/web", "Web-Allowlist zeigen/filtern · erlauben/sperren · key = Ollama-Suche · fremdseiten · schutz",
        "[wort · erlauben <seite> · sperren <seite> · eigen · key · fremdseiten frei|fragen|aus · "
        "schutz an|aus|aktualisieren · lokal [weg] <port>]",
        "🌐 Erlaubte Internet-Seiten nach Vertrauens-Tier. '/web python' filtert, "
        "'/web erlauben <seite>' fügt eine Seite hinzu (Stufe 2, NemiCLI lädt sie dann direkt), '/web sperren <seite>' "
        "nimmt sie weg, '/web eigen' zeigt deine eigenen Einträge – erlauben und sperren nur von Hand getippt, nie "
        "durch die KI; Paste-Dienste, Kurz-Links, freies Hosting und lokale Adressen bleiben gesperrt, bei "
        "Cloud-Speichern kommt eine Warnung. "
        "'/web key' öffnet den 🔐 Tresor im Controllcenter für den Ollama-API-Key (Web-Suche). '/web fremdseiten frei|fragen|aus': "
        "Seiten außerhalb der Allowlist über Ollama lesen (als unbekannte Seite, niedrigstes Vertrauen) – frei "
        "(Vorgabe, aus Suchtreffern ohne Rückfrage), fragen (jede vorher) oder aus. '/web schutz': Schutzliste "
        "bekannter Schad- und Phishing-Adressen (Sicherheitslisten von uBlock Origin) – solche Seiten werden nie "
        "gelesen, Suchtreffer und Anhänge mit ihnen fehlen; erneuert sich täglich, 'aktualisieren' sofort; einmal gesperrt, immer gesperrt, jede exe bringt eine Momentaufnahme mit. "
        "'/web lokal': Netz-Zwang – ins Netz nur https://, unverschlüsselt nur zu 127.0.0.1 auf freigegebenen "
        "Ports (Ollama, LM Studio, ComfyUI …); '/web lokal 5000' gibt einen Port frei, 'weg 5000' nimmt ihn "
        "zurück. Die KI schreibt für lokale Dienste das Codewort lokal:PORT."),
    Cmd("/name", "Über dich 👤: Name, Wunsch-Anrede, was die KI wissen soll – gilt ab der ersten Nachricht",
        "[zeigen|loeschen]"),
    Cmd("/skills", "Skills 🧩: Liste mit Bilanz und Wächter-Bericht · selbst an|aus · alte Notizen übernehmen",
        "[selbst an|aus | alte]",
        "🧩 Skills sind Anleitungen für die KI. Sie legt sie selbst an und bessert sie aus – ohne Prüffenster; "
        "der Skill-Wächter hält Unsinniges auf (u. a. riskante Aktionen, private Daten, Doppelte, nach Inhalt "
        "aus dem Netz) und fragt eine KI-Zweitmeinung. Jeder Skill hat eine Strichliste (benutzt · Probleme · "
        "verbessert); nach Problemen wird er im Hintergrund nachgebessert. '/skills selbst aus' holt das "
        "Prüffenster zurück. 'alte' zeigt alte Notizen aus learned/skills zum Übernehmen."),
    Cmd("/gui", "Desktop-Fenster öffnen (Chat | Work, Galerie, Persönlichkeiten, ⚙ Einstellungen) · browser = WebUI",
        "[browser]", "🖥 Öffnet das Desktop-Fenster, mit dieser Sitzung verbunden. `/gui browser` öffnet die "
        "Browser-Oberfläche mit Lesehilfen (früher /webui)."),
    Cmd("/aussehen", "Aussehen ✨: Farben · Emojis · Werkzeug-Anzeige · Schrift · Terminal-Fenster · Startart · "
        "Kompass", "[farben · emoji · anzeige · schrift · terminal · startart · kompass]",
        "✨ Ohne Zusatz ein Menü mit allem, was das Aussehen betrifft; jeder Punkt öffnet seine eigene Auswahl. "
        "Früher eigene Befehle, die weiter gehen: /theme, /emoji, /anzeige, /schriftgröße, /terminal, /startart, "
        "/kompass."),
    Cmd("/system", "System 🩺: PC-Steckbrief · Selbsttest · Version · Debugbericht · Statistik",
        "[pc · selbsttest · version · debug … · statistik …]",
        "🩺 Ohne Zusatz ein Menü. Früher eigene Befehle, die weiter gehen: /systemcheck (pc), /selbsttest, "
        "/version, /debug, /statistik."),
    Cmd("/freigaben", "Schutzregeln 🛡: Befehls-Whitelist · Lösch-Limit · Schlüssel auf Zeit · Sandbox · Aktions-Protokoll",
        "[whitelist · limit · schluessel · sandbox · protokoll]",
        "🛡 Ohne Zusatz ein Menü – nur für dich, eine KI öffnet es nicht. Was die KI allein darf, steht in /control "
        "auf der Seite „Freigaben ✅“. Früher eigene Befehle, die weiter "
        "gehen: /whitelist, /limit, /schluessel, /sandbox, /protokoll."),
    Cmd("/schriftgröße", "Schrift größer oder kleiner 🔠: ganze Oberfläche · KI · du · Terminal (in px)",
        "[oberflaeche|ki|du|terminal] <px> · zurück",
        "🔠 Ohne Zusatz: erst die Rolle wählen, dann die Größe (✔️ = so ist es gerade). Rollen: 🪟 oberflaeche "
        "(die ganzen Fenster, Vorgabe 14 px), 🤖 ki (nur die Antworten der KI, Vorgabe 15 px), 💬 du (deine "
        "Nachrichten, Vorgabe 15 px), 🖥 terminal (das eigene Terminal-Fenster, Vorgabe 16 px, ab dem nächsten "
        "Start). Beispiele: '/schriftgröße ki 18' – nur die KI größer; '/schriftgröße 16' – alles größer; "
        "'/schriftgröße zurück' – alles auf die Vorgabe. Gilt in Desktop-Fenster, Kugel, Charakter-, Musik- und "
        "Store-Fenster; neue Nachrichten sofort, schon offene Fenster beim nächsten Öffnen."),
    Cmd("/schriftgroesse", "Schriftgröße (ohne Umlaut getippt)", "[rolle] <px>"),
    Cmd("/terminal", "Eigenes Terminal-Fenster 🖥: Leuchten, weiches Rollen, geteilte Ansicht, Figur, Schweif",
        "[leuchten|weich|geteilt|figur|schweif an|aus · thema auto|breeze|mint · tempo 30|60]",
        "🖥 Schalter für das eigene Terminal-Fenster (NemiCLI.exe). leuchten: sanftes Leuchten im Hintergrund, das "
        "atmet, solange die KI arbeitet, und kurz aufleuchtet, wenn sie fertig ist. weich: weiches Rollen und gleitender Cursor. geteilt: der Reiter „KI“ steht "
        "rechts neben dem Chat (auch Strg+Umschalt+G). schweif: ein kurzes Leuchten folgt dem Cursor. figur: die aktive Persönlichkeit sitzt rechts auf der "
        "Eingabe und zeigt, was gerade passiert (sitzt, winkt, denkt nach, prüft, arbeitet, freut sich, Herz, "
        "grinst, legt den Kopf schief, döst nach 10 Minuten Ruhe); für sie bleiben rechts ein paar Spalten "
        "frei; unter 80 Spalten Text ist sie weg. Bilder: ganz und sitzend nach /kugel malen figur, sonst ihre "
        "Kugel-Bilder. Diese vier wirken sofort. thema: auto nimmt die Farben von "
        "/theme, breeze und mint sind feste Farben – ab dem nächsten Start. tempo: Bilder je Sekunde der "
        "Oberfläche im Fenster (30 sparsam, Vorgabe; 60 flüssig) – ab dem nächsten Start oder /restart. Das Fenster "
        "malt nur geänderte Zeilen neu und ruht versteckt, minimiert oder im Tray."),
    Cmd("/startart", "Wie NemiCLI startet 🚀: im Terminal oder gleich im Desktop-Fenster", "terminal · fenster",
        "🚀 terminal (Vorgabe): wie bisher. fenster: beim Start öffnet sich das Desktop-Fenster (/gui) von selbst, "
        "das Terminal wartet im Tray. Gilt ab dem nächsten Start."),
    Cmd("/kern", "Kern 🧬: Körper und Sprechweise der Figur ansehen, ändern, sperren (nur du) – auch in /charakter",
        "[aendern · sprechweise · sperren · entsperren · zurueck]",
        "🧬 Der Kern ist alles, was zum Körper der Figur gehört: Gesicht, Augenfarbe, Haarfarbe und -länge, Haut, "
        "Körperform (Brust, Po, Taille, Statur), Tattoos, Piercings, Narben, Schmuck – bis 2.500 Zeichen. Alles "
        "davon gibt es auch im Fenster /charakter. Kleidung gehört nie hinein – ein "
        "Kern mit Kleidung wird nicht gespeichert, aus älteren Kernen fällt sie beim Malen weg. Er liegt in einer "
        "eigenen Datei neben der Charakter-Datei (mit Sicherung) und steht vor JEDEM "
        "Selbstbild – bei bild_malen, Serien, Comics und /kugel malen, mit Bild-LoRA zusammen mit ihrem [name]. "
        "Kleidung spricht die Persönlichkeit je Bild mit dir ab (`outfit`, auch \"keins\"); Frisur, Make-up, Pose und "
        "Szene bleiben je Bild frei. 🔒 Gesperrt ändert ihn nur der Nutzer: Will "
        "eine KI ihn mit charakter_aendern ändern, fragt NemiCLI in jedem Modus und zeigt alt → neu. ⏪ holt einen der "
        "letzten fünf Stände zurück. ✏️ aendern öffnet das Kern-Fenster (ganzer Stand als JSON, Speichern ohne KI). "
        "🙂 Neue Gesichter findet der Kopf-Editor unter /charakter kopf. 🗣 Die Sprechweise (wie die Figur redet, z. B. frech, duzt, kurze Sätze) gehört "
        "dazu, ist mit dem Kern gesperrt und geht mit jeder Nachricht an die KI. Diesen Befehl nutzt nur der Nutzer "
        "selbst; eine KI kann ihn nicht aufrufen."),
    Cmd("/lora", "LoRA-Werkstatt 🧬: aus eigenen Bildern eine Bild-LoRA (Krea 2) trainieren und an einen Charakter binden",
        "",
        "Öffnet die 🎨 Bild-Werkstatt im Reiter 🧬 LoRA (daneben der Reiter 🎨 Malen, wie /pic). "
        "Freie LoRA ohne Charakter: im Reiter 📸 LoRA-Bilder frei beschreiben, was sie lernen soll und wie es aussieht, "
        "Bilder malen (die KI plant wechselnde Ansichten), schlechte per Klick herausnehmen → 🧬 Damit trainieren. Nach dem Training läuft 7 Tage die Testwoche: Bilder, 👍/👎 und Fehler zählen mit, danach "
        "🟢 Bestanden oder 🔴 Nicht bestanden mit einer Einschätzung der KI. 🧩 In die Auswahl stellt sie beim Malen unter "
        "＋ LoRA, 📦 Für Civitai packen legt LoRA, Lizenz, Hinweise und Beispiele in einen Ordner (hochgeladen wird nichts). "
        "Bilder hineinziehen oder wählen, 🔍 prüfen (doppelt, unscharf, kein oder mehrere Gesichter – "
        "mit Seh-Modell), auswählen, Namen geben, trainieren mit Fortschritt in Prozent, Schritt und Restzeit; "
        "⏸ Pause sichert den Stand, ▶ Weiter macht dort weiter. Mit Seh-Modell bekommt jedes Bild vorher einen Satz "
        "(Kleidung, Pose, Ort, Licht – texte/<kennung>.txt, von Hand änderbar): so lernt der Name nur die Person, "
        "nicht Kleidung und Hintergrund. Hoch-, Quer- und quadratische Bilder lernen in ihrem Format statt "
        "beschnitten. Wahlweise ein Testbild alle 200 Schritte und danach "
        "Probebilder bei Stärke 0,6 · 0,8 · 1,0. Ablage LoRA/Bild/<name>/ im Daten-Ordner, die Originalbilder bleiben "
        "unberührt. Binden an einen Charakter schreibt die SHA-256 in seine Charakter-Datei (lora_bild): malt er sich "
        "selbst, kommt die LoRA immer zu seinem Kern dazu (Kern · [name] · was passiert); fehlt sie oder hat sie sich "
        "verändert, gilt nur der Kern. Im Prompt: [name] Szene – [name] wählt die LoRA, der Rest sagt nur, was passiert. "
        "Nur Bilder mit Krea 2."),
    Cmd("/gruppe", "👥 Gruppenrunde: 2–4 Persönlichkeiten im Gruppenchat – mit dir und untereinander",
        "",
        "Eigenes Fenster: Persönlichkeiten als Karten wählen (2 bis 4), auf Wunsch ein Thema eintippen – leer "
        "begrüßen sie sich erst. Jede antwortet mit ihrem eigenen Text, ihrer Sprechweise und Rolle; wer "
        "angesprochen wird (@Name), kommt zuerst dran, sonst wer am längsten still war. Nach jeder Nachricht kommt "
        "jede einmal zu Wort oder bleibt still. 🍿 Passen: du hörst nur zu, die Runde redet ein paar Beiträge ohne "
        "dich weiter (auch mit Widerspruch). ⏹ Stopp oder ESC hält sofort an. Rollen (💡 Ideen, 🤔 Kritik, 📋 Plan, "
        "✍ Protokoll) nehmen sie sich selbst, wenn ihr etwas plant – ein Klick auf das Abzeichen ändert sie. Malen: "
        "eine Persönlichkeit malt sich selbst oder zusammen mit einer anderen aus der Runde (höchstens zwei "
        "Personen, Aussehen aus den Charakter-Dateien, Bildsperre wie immer); das Bild erscheint im Verlauf und "
        "liegt in ihrem Bilder-Ordner. Jede merkt sich die Runde (Erlebnisse, im Terminal und an der Kugel), das "
        "Protokoll liegt in Profile/<Name>/Gespraeche/Gruppe_….md."),
    Cmd("/buehne", "🎭 Bühne: deine Persönlichkeit groß im eigenen Fenster – reden wie von Angesicht zu Angesicht",
        "",
        "Eigenes Fenster im Funke-Look: Die aktive Persönlichkeit steht groß in der Mitte, rund im drehenden "
        "Glut-Ring, vor einem Himmel nach Tageszeit (Morgen, Tag, Abend, Nacht) mit steigenden Funken. Ihre Antwort "
        "läuft als Untertitel unter ihr mit; ihr Bild wechselt mit der Stimmung der Antwort (froh, traurig, "
        "überrascht, stolz, ernst, müde – die Stimmungsbilder der Kugel, sonst ihr Profilbild), beim Nachdenken "
        "dreht der Ring schneller und das Denk-Bild erscheint, jede Antwort schickt Lichtwellen. Tippst du, beugt "
        "sie sich ein wenig vor. 🔊 Stimme an: Sie liest ihre Antworten mit ihrer Stimme vor (Stimm-Modell nötig, "
        "/voice aus gilt auch hier) und wiegt sich dabei; ein bewegtes Porträt spielt beim Sprechen. Bilder, die "
        "sie malt, liegen als Karten neben ihr (Klick öffnet). Es ist dasselbe Gespräch wie im Terminal und in "
        "/gui, mit den Werkzeugen des Chat-Modus; Freigaben fragt die Bühne selbst. Esc oder ⏹ hält an. "
        "Gesten aus ihren Kugel-Motiven: Sie winkt beim Öffnen, arbeitet sichtbar bei Aktionen und antwortet mit "
        "einer kurzen Geste (Herz zurück, Kopf schief bei einer Rückfrage, Grinsen, Freude). ✨ Von sich aus (an): "
        "Ist es auf der offenen Bühne ein paar Minuten still, darf sie von sich aus etwas sagen – höchstens einmal "
        "je Stille, nie beim Tippen oder minimiert; sie darf auch still bleiben. ⏰ Aufträge: Sie stellt sich "
        "Wecker (erinnern) und schlägt Zeitplan-Aufträge vor; ist die Bühne offen, arbeitet sie ihre Wecker hier ab "
        "(mit denselben Werkzeugen und Freigaben wie im Terminal). Öffnest du die Bühne, erzählt sie von neuen "
        "Zeitplan-Berichten seit deinem letzten Besuch (gehört zu „Von sich aus“). Hier schreibst du, sie "
        "spricht; mit dem Mikrofon geht es im Terminal (/voice call)."),
    Cmd("/musik", "Musik 🎵: Fenster für Songwünsche – die KI arbeitet Stil und Liedtext aus, dann komponieren",
        "",
        "🎵 Wunsch auf Deutsch eintippen (Länge, mit oder ohne Gesang). ✨ Ausarbeiten: die KI macht daraus einen "
        "englischen Stil und einen Liedtext mit [Verse]/[Chorus]-Marken – beides lässt sich ändern. 🎵 Komponieren: "
        "der Musik-Motor (oben wählbar: ACE Music V1 Flash bis 10 Minuten, ACE-Step 1.5 bis 4 Minuten; Modelle in KI-Modelle/KI-Musik/Musikmodell) rechnet den Song als WAV nach Profile/<Name>/Musik/. "
        "🎙 Als Cover: den markierten Song (oder eine eigene Datei: WAV, MP3, M4A, FLAC) im Stil oben neu "
        "einspielen – Melodie und Aufbau bleiben, „Nähe“ hält auch den Klang näher am Original. "
        "Ohne Fenster: einfach der KI sagen, welchen Song sie machen oder covern soll."),
    Cmd("/atelier", "🎨 Bild-Werkstatt: Malen mit allen Einstellungen von Krea 2 und Z-Image, Galerie, A/B-Vergleich – und LoRAs",
        "",
        "Ein Fenster mit drei Reitern: 🎨 Malen (hier beschrieben), 🖼 Galerie (alle Bilder, je Motiv eine Karte, "
        "Kugel-Bilder getrennt; markieren und mit 👍/👎 bewerten, einzeln oder mehrere auf einmal – auch /bild galerie) "
        "und 🧬 LoRA (wie /lora: eigene LoRAs trainieren). Malen mit Krea 2 oder Z-Image, je nach Bildmodell; der Wechsel bringt die passenden Werte mit. Links Klappgruppen: 📐 Format & Seed (Kacheln für die "
        "Seitenverhältnisse, Breite, Höhe, Seed mit 🎲 zufällig und 📌 letzten festhalten, Chips ✨ Detail, 😊 Gesicht "
        "nachmalen, 🧍 Figur), ⚙ Rechnen (Sampler euler/euler_ancestral, Zeitplan simple/beta, Schritte, CFG, "
        "Verschiebung), 🧠 Modelle (Bildmodell, Text-Encoder, VAE), ⚖ A/B-Vergleich (gleicher Seed, eine Einstellung "
        "anders, beide Bilder nebeneinander), 🚫 Gegen-Prompt (wirkt erst mit CFG über 1) und Detail-Satz. In der Mitte das große Bild mit "
        "👍/👎 für den Prompt-Schmied, „↩ Werte übernehmen“, „🧬 Seed für <Figur>“ (Referenz-Seed der Figur aus dem Bild) und „🔐 SeedKern“ (dasselbe mit Rückfrage alt → neu), Öffnen und Ordner, darunter „Gerade gemalt“ und der Prompt "
        "(Token-Zahl, Hinweise des Prompt-Schmieds, 🧩 LoRA-Chips: ＋ LoRA setzt eine freigegebene Krea-LoRA ein, Klick "
        "ändert die Stärke, ✕ nimmt sie heraus) mit dem großen 🎨 Malen-Knopf und Fortschritt (ESC hält an). Rechts die "
        "Galerie der aktiven Persönlichkeit: Strg+Klick wählt mehrere, 🔲 Als Raster setzt sie zu einem Bild zusammen. "
        "Vorlagen als Chips im Kopf (＋ merken), ⭐ als Standard für alle Bilder mit diesem Motor. Unten rechts die Kugel: die KI verbessert den Prompt, "
        "stellt ein, malt, vergleicht und schaut sich das Ergebnis an – ihr lila Zeiger fliegt sichtbar zu jedem "
        "Feld. Auch /pic und /bild atelier."),
    Cmd("/pic", "🎨 Kurz für /atelier: die Bild-Werkstatt öffnen (Malen, Galerie und LoRA)", ""),
    Cmd("/office", "Nemi Office 🗂: ✍️ Schreiben, 📊 Tabelle, 🎨 Malen, 🗃 Datenbank, 📅 Planer und 🤝 Assistenz – die 🔮 OfficeAI-Kugel "
        "arbeitet selbst im Dokument",
        "",
        "🖇 /office verknüpfung an legt „Nemi Office“ auf den Desktop, … aus nimmt es wieder weg (auch in /control); "
        "es startet dann auch ohne NemiCLI. "
        "🗂 Startseite mit App-Kacheln und „zuletzt benutzt“ (mit Vorschau), Reiter für mehrere offene Dokumente, "
        "Dateien einfach ins Fenster ziehen. Oben ☀ Hell · 🌙 Dunkel · 🖥 System (folgt Windows), dazu vier "
        "Farbschemas (Lila, Rosé, Minze, Sonne) – gemerkt fürs nächste Mal. Die Werkzeuge stehen in einem Band mit "
        "Reitern (Schreiben: Start · Einfügen · Layout · Verweise · Prüfen · Ansicht; Tabelle: Start · Einfügen · "
        "Daten · Ansicht), jeder Knopf mit Zeichen und Wort. ✍️ Schreiben: Schriftart und -größe, hoch-/tiefgestellt, "
        "Formatvorlagen (Text, Titel 1–3, Zitat, Beschriftung), 🔍 Suchen & Ersetzen (Strg+H), 🏷 Beschriftungen "
        "„Abbildung n:“/„Tabelle n:“ zählen von selbst, ¹ Fußnoten (Text am Ende des Dokuments), 📑 "
        "Inhaltsverzeichnis mit Seitenzahlen, ▤ Kopf- und Fußzeile mit Seitenzahl (auch in .docx, .odt, .rtf und "
        "PDF), ✓ Rechtschreibung mit der Prüfung von Windows (rote Wellenlinie, Rechtsklick für Vorschläge), 🔊 "
        "Vorlesen mit der eigenen Stimme, 📖 Lesemodus (Esc beendet ihn), Gliederung links und Eigenschaften rechts. "
        "📊 Tabelle: Zahlenformate (zwei Stellen, Tausenderpunkt, €, %, Datum), Rahmen, SVERWEIS, Diagramme "
        "(Balken, Linie, Torte – mit Titel, als PNG oder zum Einfügen), Rückgängig auch nach Zeilen, Spalten und "
        "Blättern. 🛟 Alle zwei Minuten wird Ungespeichertes gesichert; nach einem Absturz bietet die Startseite es "
        "zum Wiederherstellen an. ✍️ Schreiben öffnet .md .txt .html .docx .odt .rtf (.pdf als Text) und "
        "speichert als Markdown, Word, OpenDocument (.odt), Text, HTML, RTF oder PDF; Formatleiste (Überschriften, "
        "Fett/Kursiv, Textfarbe, 🖍 Textmarker, 📄 Papierfarbe der Seite, Listen, Ausrichtung, Tabellen, Bilder) und "
        "Umschalter „</> Markdown“ für den Quelltext; Farben bleiben in .docx .odt .html und PDF (.rtf ohne Papier). "
        "Markdown wird beim Tippen sofort Format: # Überschrift, - oder 1. Liste, > Zitat (mit Balken), - [ ] "
        "Checkbox (zum Abhaken anklicken), --- und Enter Trennlinie, **fett**, *kursiv*, ~~durch~~, `code` – Strg+Z "
        "holt die Zeichen zurück; dieselben Bausteine auch als Knöpfe (☐ ❝ ― `). Zitat, Checkbox, Linie und Code "
        "bleiben in .docx und .odt erhalten, Tabellen haben Polster und behalten in .md ihre Spaltenausrichtung. "
        "Geschrieben wird auf A4-Blättern wie im Druck (2 cm Rand, Eckwinkel, cm-Lineal, „Seite 1 von 3“), der "
        "Text bricht genauso um wie im PDF; 📄 Seiten schaltet auf ein durchgehendes Blatt. Speichern als .md mit "
        "Bildern fragt: mit Bildern (PNG im Ordner „Name_Bilder“ daneben) oder nur Text; .html bettet Bilder ein."
        " 🎨 Bild malen: die OfficeAI schreibt einen Krea-Prompt, malt im "
        "Hintergrund (das Terminal bleibt frei) und setzt das Bild an der Schreibmarke ein."
        " 🎨 Malen: Leinwand mit Pinsel, Sprühdose, Radierer, Linie, Pfeil, Rechteck, Ellipse, Stern, Herz, Sechseck (gefüllt oder Rahmen), Farbeimer, Pipette, Text und Auswahl (verschieben, ausschneiden, kopieren, einfügen, zuschneiden), Drehen um 90° und Spiegeln (Auswahl oder ganze Leinwand), Strichstärke, Zoom mit Strg+Mausrad, Rückgängig; öffnet und speichert PNG, JPEG, WebP und BMP. Die OfficeAI malt selbst Form für Form wie eine Künstlerin (du siehst den lila Zeiger): weiche Kurven, Bögen, Sterne, Herzen, Vielecke, Sprühfarbe, Farbverläufe, gestrichelte Linien, Drehung, Deckkraft und Pinselarten (Bleistift, Marker, Kalligrafie, weich); sie bessert nach mit radieren, verschieben, skalieren, drehen, spiegeln, umfärben und zuschneiden und prüft Farben an einer Stelle. Sie schaut sich mit dem Seh-Modell an, was auf der Leinwand ist, malt mit dem Bild-Motor ein Bild hinein oder zeichnet die Leinwand mit Krea 2 in einem Stil um. Unter ihrer Antwort steht kurz, was sie getan hat. "
        "📊 Tabelle öffnet .ods .xlsx .csv .tsv und Markdown-Tabellen, speichert als .ods .xlsx .csv .tsv .md .html "
        ".pdf; Formelzeile, deutsche und englische Formeln (=SUMME(B2:B9), =WENN, =ZÄHLENWENN, =SUMMEWENN, "
        "=MITTELWERT, =RUNDEN, =DATUM, =HEUTE …), Datum rechnet (=C2+14), mehrere Blätter (Blatt2!A1), Σ-Knopf, "
        "gestrichelte Linien zeigen, wo eine gedruckte A4-Seite endet (das PDF teilt genau dort; 📄 Seiten blendet "
        "sie aus), "
        "Zeilen/Spalten einfügen (Formeln wandern mit), Sortieren, Kopieren/Einfügen mit anderen Tabellenprogrammen, "
        "Rückgängig; markierte Bereiche einfärben (🎨 Füllung, z. B. grau), Schriftfarbe, Fett, ⌫ Format weg – "
        "Farben wandern beim Sortieren und Einfügen mit. Formeln und Farben bleiben in .ods/.xlsx erhalten. "
        "🔮 OfficeAI: unten rechts sitzt eine kleine Kugel mit dem Gesicht der aktiven Persönlichkeit – drüberfahren "
        "oder klicken klappt ein Eingabefeld aus, die Antwort steht in einer Blase darüber (dazu Knöpfe wie "
        "Verbessern, Kürzer, Als Brief, Schön machen bzw. Summen, Erklären, Auswerten). Sie arbeitet selbst im "
        "Dokument, in dem sie gefragt wurde: Text ersetzen, einfügen, formatieren, Papierfarbe; Zellen eintragen, "
        "einfärben, leeren, Zeilen/Spalten, sortieren, Blatt wechseln – ein lila Geist-Zeiger zeigt live, wo. "
        "„ansehen“ ist ihr Selbstblick zur Orientierung (was sichtbar ist). Sie kann keine Dateien öffnen, "
        "speichern oder löschen; alles geht mit Rückgängig zurück, ESC hält sie sofort an. Gefragt wird das Modell "
        "der Sitzung (bis 12 Runden je Auftrag). Ablage: Profile/<Name>/Office/. "
        "🗃 Datenbank: eigene Felder (Text, Notiz, Zahl, Datum, Ja/Nein, Auswahl, Bild), Vorlagen (Kontakte, Rezepte, "
        "Bücher & Filme, leer), 📋 Liste mit Suche in allen Feldern, Filter und Sortieren per Klick auf die Spalte, "
        "📝 Formular für einen Eintrag nach dem anderen; jede Änderung landet sofort in der Datei (.nemidb), "
        "Rückgängig geht trotzdem. 📥 Tabelle oder CSV anhängen, 📤 Export als CSV, Excel, OpenDocument, Markdown, "
        "HTML; in der Tabelle macht „🗃 Datenbank“ (Daten) aus einem Blatt eine Datenbank. Die OfficeAI sucht, trägt "
        "ein, ändert, legt Felder an und sortiert. 📅 Planer: Monat und Woche mit Terminen (ganztägig oder mit "
        "Uhrzeit, Ort, Wiederholung täglich bis jährlich), 🔔 Erinnerung im Office-Fenster und im Terminal, solange "
        "NemiCLI läuft; daneben der gewählte Tag und ✅ Aufgaben mit Fälligkeit und Wichtigkeit zum Abhaken. Die "
        "OfficeAI trägt Termine und Aufgaben ein, ändert, hakt ab und blättert. 🤝 Assistenz: auf der Startseite eine "
        "Aufgabe geben, auch mit Fotos und Dateien. Die aktive Persönlichkeit erledigt sie selbstständig mit allen "
        "Bereichen und dem Internet; zu sehen sind ihre Schritte und am Ende die Dateien. „Bisherige Aufgaben“ zeigt, was "
        "gemacht wurde, dort geht das Gespräch weiter. Briefe und Rechnungen kommen gerechnet und mit geprüfter IBAN in "
        "eine Excel-Liste und eine Datenbank. Sie löscht, verschickt und überweist nichts. Fotos liest ein Cloud-Modell "
        "nach einmaliger Zustimmung; Gespräch und Fotos liegen verschlüsselt, die Ergebnisse nicht. Nicht dabei: Makros und "
        "Pivot-Tabellen."),
    Cmd("/webui", "Browser-Oberfläche öffnen (gut lesbar, mit Vorlesen) – das Desktop-Fenster /gui kann das auch",
        "", "Die ältere Oberfläche im Browser. Ihre Stärken hat jetzt auch das Desktop-Fenster (/gui): gut lesbare, "
        "größere Schrift mit /schriftgröße, Vorlesen per 🔊 an jeder Antwort, dazu Galerie, Persönlichkeiten und ⚙."),
    Cmd("/spiel", "Spielen 🎲: Schach · Mühle · Dame · TicTacToe im Browser gegen die Persönlichkeit"),
    Cmd("/appstore", "Appstore 🛍: Apps aus HTML/CSS/JS, deren Funktionen die KI nutzt · 🐞 debugAI",
        "[<app> | debug <app> | liste | ordner]",
        "🛍 Öffnet den Store in NemiView – NemiCLIs eigener Engine (eigenes JavaScript, HTML, CSS, Zeichnen; kein "
        "Chrome, kein Internet, keine Grafikkarte): Kacheln mit Icon, „Öffnen“ und „🐞 debugAI“. Eine App ist ein "
        "Ordner unter Apps/ (app.json, index.html, style.css, app.js, icon.svg); ihre Funktionen ruft die KI mit "
        "app_aufrufen auf, app_pruefen meldet Fehler. In jeder App sitzt unten rechts ein 🐞: debugAI zeigt, welche "
        "App es ist (ID, Version, Dateien), fragt, was stört, und du tippst auf die Stelle (oder schickst ohne "
        "Stelle). Die KI ändert sie (Rückfragen im debugAI-Bereich); vorher wird die App gesichert. Danach ⇆ vorher "
        "→ nachher nebeneinander, ✓ Behalten oder ↶ Zurück. Zwei Beispiel-Apps kommen mit (Würfel, Farbmischer)."),
    Cmd("/chrome", "Chrome-Erweiterung 🐈: Seitenleisten-Chat + Rechtsklick · Port & Schlüssel · an/aus · 'neu' = Schlüssel neu",
        "[an · aus · neu]",
        "🐈 Seitenleiste: Klick aufs Symbol in Chrome öffnet einen Chat mit dieser Sitzung (wie /gui im Modus "
        "„Chat“, Antwort live, Kugel-Bild der Persönlichkeit). 📄 Seite schickt die Seite oder den markierten "
        "Text mit, 📸 Foto ein Bildschirmfoto – beides als Fremdinhalt. Vorgeschriebene Texte stehen dort als "
        "Entwurf mit „Ins Textfeld“ und „Kopieren“. Auf Chromes eigenen Seiten (Neuer Tab, chrome://, Web "
        "Store) erlaubt Chrome weder Lesen noch Foto. Rechtsklick in Chrome → „Nemi antwortet“ / „Nemi, "
        "erklär mir das“. Die Erweiterung "
        "liegt in chrome-erweiterung/ (chrome://extensions → Entwicklermodus → Entpackte "
        "Erweiterung laden). NemiCLI hört dafür NUR auf 127.0.0.1 (Port aus der Config, "
        "Standard 9000) und verlangt den Geheimschlüssel. '/chrome neu' würfelt ihn neu. Wer die Erweiterung nicht "
        "braucht, schaltet den Empfang mit '/chrome aus' ab (nur der Nutzer): Dann lauscht der Port gar nicht."),
    Cmd("/emoji", "Wie viele Emojis die KI nimmt · Kürzel-Liste", "low · middle · strong · frei · kuerzel",
        "low: selten, höchstens eins · middle: ab und zu · strong: gerne und lebendig, aber passend · "
        "frei (Vorgabe): die Persönlichkeit entscheidet. kuerzel: Smileys & :kürzel: zum Tippen."),
    Cmd("/nemi", "Maskottchen sagt was 💬"),
    Cmd("/eigenes", "Eigener Bereich 🗝️: wo die KI ihre Notizen und Ideen ablegt, und euer Zuhause 🏡",
        "[oeffnen · zuhause · zettel [text] · geschichte · ideen [nr [erledigt|abgelehnt|offen]] · freigeben]",
        "🗝️ Jede Persönlichkeit hat unter Profile/<Name>/Eigenes/ einen Bereich nur für sich: Dort legt die KI ohne "
        "Rückfrage Notizen, Ideen, Pläne und Entwürfe in eigenen Ordnern ab. Jeder Ordner, den sie mit ihren "
        "Werkzeugen anlegt, bekommt ein Siegel (HMAC-SHA256 über Pfad und Kennung, mit einem Schlüssel je "
        "Persönlichkeit, per Windows DPAPI an das Konto gebunden). Ordner ohne gültiges Siegel – von außen angelegt, "
        "hineingeschoben oder mit kopiertem Siegel – sind für die KI gesperrt und unsichtbar. Ohne Zusatz: Ort, "
        "Stand und gesperrte Ordner. oeffnen: im Explorer. freigeben: nach eigenem Nachsehen gesperrte Ordner "
        "versiegeln. Grenzen: 6 Ordner tief, 500 MB. Diesen Befehl nutzt nur der Nutzer selbst."),
    Cmd("/uebung", "Übungsmodus: im Leerlauf selbst üben & lernen 🎓", "an · aus · jetzt",
        "🎓 Übungsmodus: im Leerlauf (~10 min) baut & testet NemiCLI Code "
        "in NemiSandbox/ und lernt daraus. 'aus' bleibt gespeichert – auch nach Neustart"),
    Cmd("/kontext", "Kontext 📊: wie voll (Anleitung, Gedächtnis, Skills, Nachrichten) · lokal: max (Vorgabe) "
        "· 8k … 128k",
        "[anzeigen|8k|16k|32k|64k|128k|max|anleitung schlank|anleitung voll|ablage an|ablage aus|ablage leeren|ablage 3 5gb]",
        "📊 Zeigt, womit der Kontext gefüllt ist – wie /context bei Claude Code. 📘 anleitung schlank (Vorgabe) | "
        "voll: Cloud-Modelle bekommen die Anleitung schlank wie lokale – Werkzeug-Zeilen, die Details passend zur "
        "Runde (Stichworte, benutzte Werkzeuge) oder per anleitung_lesen –, mit voll alles bei jeder Nachricht. "
        "📇 Wissenskarten (Testphase, Vorgabe aus) schaltet der Nutzer im Nemi Controllcenter unter Chat & KI oder in "
        "den Einstellungen des Fensters: NemiCLI legt dann zur Nachricht passende Werkzeug-Karten dazu. "
        "🕸 Wissensnetz (gleiche Stelle, Vorgabe an): Notizen, die der Nutzer und alle KIs teilen, mit Sternenkarte. "
        "Beim lokalen Modell "
        "stellt es außerdem ein, wie viele Token es hält (Vorgabe max: so viel, wie das Modell kann – "
        "mit 🦙 so viel, wie in den Grafikspeicher passt). Ist er nach einer Antwort zu drei "
        "Vierteln voll, räumt NemiCLI im Hintergrund auf (Doppelpuffer, Preview; eigener Motor und lokales "
        "Ollama): die KI schreibt einen „Stand des Gesprächs“ (Ziel, Wünsche, Erledigtes, Fehler, Offenes, "
        "nächster Schritt, Fakten – dazu deine Nachrichten wörtlich), die ältesten Nachrichten wandern ins "
        "Gedächtnis und bleiben auffindbar, die neuesten bleiben. Der Stand wird mit dem Chat gespeichert. "
        "Bei Ollama gilt der Kontext, mit dem Ollama das Modell geladen hat. "
        "Alles andere entscheidet NemiCLI beim Laden selbst, damit der eingestellte Kontext ganz gilt: "
        "passt alles in die Grafikkarte, bleibt es dort; sonst wird erst der Gesprächsspeicher kleiner: 8 Bit "
        "(halber Platz), 6 Bit, 4 Bit (gut ein Viertel, Werte vorher gedreht), dann wandern Schichten in den RAM (Hybrid, über PCIe, langsamer) – bei MoE-Modellen bleiben "
        "die meistgebrauchten Experten in der Grafikkarte (Experten-Lager, lernt im Gespräch mit), zuletzt ein "
        "Teil des Gesprächsspeichers. Die Anzeige zeigt, was gewählt wurde. 💾 ablage an (Vorgabe) | aus | leeren | <Anzahl> <GB>gb: "
        "Kontext-Ordner – beim Laden bekommt jedes lokale Modell neben seiner Datei einen Ordner <Modell>_kontext. "
        "Lange Gespräche (ab 2.048 Token) legt NemiCLI dort beim Modellwechsel, Entladen, Beenden, Gesprächswechsel "
        "und mit 🦙 llama.cpp vor einem Bild verschlüsselt ab (AES-256-GCM, Schlüssel im Tresor) und holt den "
        "Gesprächsspeicher beim Weitermachen von dort zurück, statt alles neu zu lesen; je Chat eine Datei, je Modell "
        "höchstens 3 Gespräche und 5 GB (z. B. „ablage 4 8gb“), das älteste fällt zuerst."),
    Cmd("/compact", "Gespräch jetzt zusammenfassen 📌 (Stand des Gesprächs) · zeigen", "[jetzt|zeigen]",
        "📌 Wie /compact bei Claude Code: die KI fasst das bisherige Gespräch im „Stand des Gesprächs“ zusammen "
        "(Ziel, Wünsche, Erledigtes, Fehler & Lösungen, Offenes, nächster Schritt, Fakten – deine Nachrichten "
        "wörtlich dazu), nur die neuesten Nachrichten bleiben im Kontext. Nichts geht verloren: alles bleibt im "
        "Chat gespeichert und im Gedächtnis auffindbar. Macht NemiCLI bei lokalen Modellen auch selbst, wenn der "
        "Kontext voll wird. 'zeigen': den aktuellen Stand anzeigen. Auch als /kompakt."),
    Cmd("/debug", "Debugbericht 🐞: läuft immer – die KI liest ihn (Cloud) · aus · an · motor", "aus · an · motor an|aus",
        "🐞 NemiCLI schreibt immer mit, was es mit dem Grafikspeicher macht – Modelle, Stimme, Bildbeschreiber, "
        "Embedding, Bildmotor, Runden, Werkzeuge, alle Fehler – dazu alle 10 s den Stand je Prozess, auch den "
        "Arbeitsspeicher (eigener RAM, festgenagelter RAM, größte RAM-Nutzer aller Programme). Eine Datei je "
        "Programm-Start unter Debugbericht/ (die 30 neuesten bleiben), auch für die Wache. Mit einem Cloud-Modell "
        "liest die KI ihn selbst: frag einfach „Was sagt der Debug?“ – ihre Auswertung legt sie als Markdown unter "
        "Berichte/ ab. 'aus' schaltet ab; 'motor an' schreibt zusätzlich jeden Prompt des lokalen Motors mit."),
    Cmd("/sandbox", "Sandbox 🧪: Status · Projektordner freigeben/entziehen",
        "[freigeben <Ordner> [schreiben] | entziehen <Ordner>]",
        "🧪 Code, den die KI ausführt, läuft im Windows-AppContainer: Internet ja, deine Dateien, "
        "Registry und andere Programme nein. '/sandbox freigeben <Ordner>' lässt Code aus diesem "
        "Projekt dort laufen (nur lesen, mit 'schreiben' auch ändern); nur du kannst freigeben."),
    Cmd("/kontextmenue", "Rechtsklick-Menü von Windows 🖱: Bildschirm erfassen · Bild ansehen",
        "an · aus",
        "🖱 Trägt NemiCLI ins Windows-Rechtsklick-Menü ein (nur dein Benutzer, kein Admin): "
        "Desktop/Ordner → „Bildschirm erfassen“ (Screenshot + Pfad in die Zwischenablage), "
        "auf Bildern → „Mit NemiCLI ansehen“. Ein Klick öffnet NemiCLI und schickt „Schau dir "
        "dieses Bild an“ sofort ab (nemicli --sag). Windows 11: unter „Weitere Optionen anzeigen“."),
    Cmd("/zip", "Archive entpacken 📦: an (fragt) · auto · aus · <pfad> entpackt selbst",
        "[an · auto · aus · <pfad zum archiv>]",
        "📦 Entpackt Archive (zip, 7z, rar, tar …) in einen neuen Ordner, sortiert nach Art und prüft jede Datei "
        "(Größe, CRC32, SHA-256) – in einem eigenen Fenster mit Ladebalken und Abbrechen. Aus dem Entpackten startet "
        "nichts. Ein Archiv direkt im Profilordner der aktiven Persönlichkeit (Profile/<Name>/) bemerkt NemiCLI vor "
        "der nächsten Antwort: an = fragt „Entpacken?“ · auto = entpackt sofort · aus = nichts. Entpacktes aus dem "
        "Profilordner kommt ins Gedächtnis. Die KI kann mit dem Werkzeug entpacken vorschlagen, ein Archiv zu "
        "entpacken – das fragt in jedem Modus, geht bei aus gar nicht und nur im Gespräch. '/zip <pfad>' entpackt "
        "ein Archiv nach Entpackt/ im Daten-Ordner. Ohne Zusatz: Stand."),
    Cmd("/subagenten", "Helfer-Agenten 🤝: an (fragt) · auto (nach Bedarf) · off",
        "an · auto · off",
        "🤝 Helfer-Agenten: bis zu 5 eigenständige Helfer, die der Haupt-Agent bei "
        "Bedarf losschickt. an = du wirst vor jedem Losschicken gefragt · auto = "
        "ohne Nachfrage · off = gesperrt. Bleibt über Neustarts gespeichert."),
    Cmd("/auto", "Auto-Stark 🧠: bei schweren Fragen aufs große Gemma schalten",
        "an · aus",
        "🧠 Auto-Stark: läuft ein leichtes Gemma (e4b), schätzt es vor jeder "
        "Antwort selbst ein – bei kniffligen Fragen übernimmt automatisch das "
        "große Gemma (12b). Bleibt über Neustarts gespeichert."),
    Cmd("/reset", "Neuen Chat starten"),
    Cmd("/clear", "Bildschirm leeren"),
    Cmd("/restart", "NemiCLI und Wache neu starten", "",
        "🔄 Beendet die Wache und startet NemiCLI im selben Fenster neu – nach Updates oder wenn etwas "
        "hängt. Greift sofort, auch mitten in der Arbeit. Nur über deine eigene Eingabe."),
    Cmd("/exit", "NemiCLI beenden"),
]

# Name -> Kurzbeschreibung (das Vorschlags-Menü beim Tippen nutzt genau das)
COMMANDS: dict[str, str] = {c.name: c.short for c in COMMAND_LIST}

# Themen für das /-Menü und /help statt einer langen Liste. Ein Befehl ohne Thema landet im letzten Thema;
# VERSTECKT erscheint nur beim Tippen des Namens (Gegenstück eines anderen Befehls).
THEMEN: list[tuple[str, str, tuple[str, ...]]] = [
    ("💬", "Chat", ("/help", "/reset", "/compact", "/kontext", "/clear", "/undo", "/modus", "/voice", "/restart",
                    "/exit")),
    ("✨", "Aussehen & Bedienung", ("/control", "/gui", "/aussehen", "/ablauf")),
    ("🧠", "Modell & Wissen", ("/model", "/denken", "/vision", "/gedaechtnis", "/lernen", "/skills", "/subagenten")),
    ("🎨", "Erschaffen", ("/bild", "/lora", "/musik", "/office", "/appstore", "/spiel", "/code")),
    ("👤", "Persönlichkeit", ("/charakter", "/kugel", "/buehne", "/gruppe", "/name", "/eigenes", "/nemi")),
    ("🛡️", "Sicherheit", ("/wache", "/wächter", "/cve", "/web", "/freigaben", "/backup", "/zip")),
    ("🔧", "Wartung", ("/llamacpp", "/einrichten", "/system")),
    ("🔌", "Ordner & Verbindungen", ("/start", "/ordner", "/zeitplan", "/chrome", "/kontextmenue")),
    ("🔢", "Version & Updates", ("/update",)),      # steht immer zuletzt
]
REST_THEMA = "Ordner & Verbindungen"          # hierhin kommen Befehle, die noch kein Thema haben
# Kurzwort je Thema für „/help <thema>“ (Titel → Wort)
THEMA_KURZ: dict[str, str] = {"Chat": "chat", "Aussehen & Bedienung": "bedienung", "Modell & Wissen": "modell",
                              "Erschaffen": "erschaffen", "Persönlichkeit": "persoenlichkeit",
                              "Sicherheit": "sicherheit", "Wartung": "wartung", "Ordner & Verbindungen": "verbindungen",
                              "Version & Updates": "updates"}
OFT = ("/model", "/bild", "/office", "/kugel", "/charakter", "/aussehen", "/reset", "/wache", "/update")
# Sammelbefehle: ein Befehl je Thema. „/sammel stichwort …“ führt den Befehl dahinter aus (weiterleiten),
# ohne Zusatz zeigt der Sammelbefehl sein Menü. Die alten Namen bleiben tippbar, stehen aber nicht mehr im Menü.
SAMMEL: dict[str, dict[str, str]] = {
    "/bild": {"modell": "/bildmodel"},
    "/denken": {"staerke": "/staerke", "autostark": "/auto"},
    "/gedaechtnis": {"einlesen": "/einlesen", "aufraeumen": "/aufraeumen", "wissen": "/wissen",
                     "embeddings": "/embeddings"},
    "/lernen": {"reflektieren": "/reflektieren", "uebung": "/uebung"},
    "/aussehen": {"farben": "/theme", "theme": "/theme", "emoji": "/emoji", "anzeige": "/anzeige",
                  "schrift": "/schriftgröße", "terminal": "/terminal", "startart": "/startart", "kompass": "/kompass"},
    "/system": {"pc": "/systemcheck", "systemcheck": "/systemcheck", "selbsttest": "/selbsttest", "version": "/version",
                "debug": "/debug", "statistik": "/statistik"},
    "/einrichten": {"venv": "/venv", "doku": "/doku"},
    "/freigaben": {"whitelist": "/whitelist", "limit": "/limit", "schluessel": "/schluessel", "sandbox": "/sandbox",
                "protokoll": "/protokoll"},
    "/ordner": {"ml": "/ml"},
    "/gui": {"browser": "/webui", "webui": "/webui"},
}
SAMMEL_OHNE_EIGENES = frozenset({"/aussehen", "/system", "/freigaben"})     # nur Menü und Weiterleitung
# In einem Sammelbefehl aufgegangen oder Gegenstück eines anderen: tippbar wie bisher, aber nicht im Menü.
VERSTECKT = frozenset({"/codeend", "/schriftgroesse", "/kern", "/atelier", "/pic"}
                      | {ziel for ziele in SAMMEL.values() for ziel in ziele.values()})
# Nur für den Nutzer: kommt in keine Hilfe, Befehlsliste oder Suche, die eine KI liest.
NUR_NUTZER = frozenset({"/wächter"})


def thema_von(name: str) -> tuple[str, str]:
    """(Zeichen, Titel) des Themas eines Befehls."""
    for zeichen, titel, namen in THEMEN:
        if name in namen:
            return zeichen, titel
    return next((z, t) for z, t, _ in THEMEN if t == REST_THEMA)


def nach_themen() -> list[tuple[str, str, list[Cmd]]]:
    """Alle sichtbaren Befehle, nach Thema geordnet: (Zeichen, Titel, Befehle)."""
    nach_name = {c.name: c for c in COMMAND_LIST}
    gruppen = [(z, t, [nach_name[n] for n in namen if n in nach_name]) for z, t, namen in THEMEN]
    vergeben = {n for _, _, namen in THEMEN for n in namen} | VERSTECKT
    rest = [c for c in COMMAND_LIST if c.name not in vergeben]
    if rest:
        i = next(i for i, g in enumerate(gruppen) if g[1] == REST_THEMA)
        z, t, befehle = gruppen[i]
        gruppen[i] = (z, t, befehle + rest)
    return gruppen


def thema_finden(wort: str) -> tuple[str, str, list[Cmd]] | None:
    """Thema zu einem Wort aus „/help <wort>“: Kurzwort oder Titel, auch angefangen, Umlaute egal."""
    w = _fold(wort.strip().lstrip("/"))
    if len(w) < 2:
        return None
    for z, t, befehle in nach_themen():
        if THEMA_KURZ.get(t, "").startswith(w) or _fold(t).startswith(w):
            return z, t, befehle
    return None


def oft_gebraucht() -> list[Cmd]:
    nach_name = {c.name: c for c in COMMAND_LIST}
    return [nach_name[n] for n in OFT if n in nach_name]


def uebersicht() -> list[tuple[str, str]]:
    """Das /-Menü bei nur „/“: eine Zeile für die oft gebrauchten Befehle, dann eine je Thema. Jede Zeile setzt
    „/help <thema>“ ein, das zeigt die Befehle dahinter. (Einzusetzen, Beschreibung)"""
    raus = [("/help oft", "⭐ Oft gebraucht: " + " ".join(c.name for c in oft_gebraucht()))]
    for z, t, befehle in nach_themen():
        raus.append((f"/help {THEMA_KURZ.get(t, _fold(t).split()[0])}",
                     f"{z} {t} · {len(befehle)}: " + " ".join(c.name for c in befehle)))
    return raus

# Andere Namen für /charakter: führen immer dorthin, auch mit Zusatz.
CHARAKTER_NAMEN = ("/persönlichkeiten", "/persoenlichkeiten", "/persönlichkeit", "/persoenlichkeit", "/persona",
                   "/charaktere", "/galerie")


# ---------------------------------------------------------------------------
# Terminal: nur /control und die Favoriten – oder alle Befehle (eingestellt im Controllcenter)
# ---------------------------------------------------------------------------
TERMINAL_SCHALTER = "befehle_terminal"          # "favoriten" (Vorgabe) | "alle"
FAVORITEN_SCHALTER = "befehle_favoriten"
FAVORITEN_VORGABE = ("/einrichten", "/model", "/reset", "/exit")   # was man zum Einrichten braucht
IMMER_DA = ("/control", "/einlesen")
ALIASSE = {"/quit": "/exit", "/schlüssel": "/schluessel", "/neustart": "/restart",
           "/einstellungen": "/control",
           **dict.fromkeys(CHARAKTER_NAMEN, "/charakter")}


def _cfg() -> dict:
    try:
        import config
        return config.load()
    except Exception:
        return {}


def terminal_modus() -> str:
    return "alle" if str(_cfg().get(TERMINAL_SCHALTER) or "favoriten") == "alle" else "favoriten"


def favoriten() -> list[str]:
    """Die Favoriten in ihrer Reihenfolge (nur bekannte Befehle); noch nie gesetzt: FAVORITEN_VORGABE."""
    roh = _cfg().get(FAVORITEN_SCHALTER)
    liste = roh if isinstance(roh, list) else list(FAVORITEN_VORGABE)
    namen = {c.name for c in COMMAND_LIST}
    return [n for n in dict.fromkeys(grundname(str(x)) for x in liste) if n in namen and n not in IMMER_DA]


def favorit_setzen(name: str, an: bool) -> list[str]:
    import config
    liste = [n for n in favoriten() if n != name]
    if an and name in {c.name for c in COMMAND_LIST} and name not in IMMER_DA:
        liste.append(name)
    config.update(**{FAVORITEN_SCHALTER: liste})
    return liste


def terminal_modus_setzen(modus: str) -> str:
    import config
    config.update(**{TERMINAL_SCHALTER: "alle" if modus == "alle" else "favoriten"})
    return terminal_modus()


def grundname(name: str) -> str:
    return ALIASSE.get(name, name)


def weiterleiten(cmd: str | None, arg: str) -> tuple[str | None, str]:
    """Sammelbefehl mit Stichwort → der Befehl dahinter: („/system“, „debug an“) → („/debug“, „an“). Alles
    andere bleibt, wie es ist (auch der eigene Zusatz eines Sammelbefehls, z. B. „/bild a fox“)."""
    ziele = SAMMEL.get(cmd or "")
    wort, _, rest = (arg or "").strip().partition(" ")
    ziel = ziele.get(_fold(wort)) if ziele and wort else None
    return (ziel, rest.strip()) if ziel else (cmd, arg)


def im_terminal(name: str) -> bool:
    """Darf der Nutzer diesen Befehl im Terminal tippen? Intern (Controllcenter, Menüs, Abläufe) geht immer alles."""
    if terminal_modus() == "alle":
        return True
    n = grundname(name)
    return n in IMMER_DA or n in favoriten()


def ausgeblendet_text(name: str) -> str:
    return (f"{name} ist im Terminal ausgeblendet – öffne /control: dort findest du es im Baum, kannst es mit ⭐ "
            "zum Favoriten machen oder unter ⌨ Terminal-Befehle „Alle Befehle“ wählen.")


# ---------------------------------------------------------------------------
# Auswahl, wenn ein Befehl ohne Zusatz getippt wird (↑/↓, 1–9, Enter, Esc)
# ---------------------------------------------------------------------------
# Eintrag: (Zusatz, Anzeige, Frage). Zusatz "" = wie ohne Zusatz (Status/Anzeige).
# "{}" im Zusatz wird durch die Antwort auf die Frage ersetzt; leere Antwort bricht ab.
UNTERMENUES: dict[str, list[tuple[str, str, str | None]]] = {
    "/lernen": [
        ("", "🌙 Stand: Themen, letztes Training", None),
        ("an", "🌙 Lern-LoRA an", None), ("aus", "🌙 Lern-LoRA aus", None),
        ("jetzt", "▶ Jetzt trainieren", None),
        ("anhalten", "⏸ Training anhalten", None),
        ("nacht {}", "🕒 Nachts ab … Uhr (0–23 oder aus)", "Ab welcher Stunde (0–23) oder „aus“?"),
        ("staerke {}", "🎚 Stärke (0–2)", "Stärke 0–2, z. B. 0.7?"),
        ("vergessen", "🗑 Gelerntes löschen", None),
        ("reflektieren", "🪞 Lehren ziehen · Selbstentwurf", None),
        ("uebung", "🎓 Übungsmodus: im Leerlauf selbst üben", None),
    ],
    "/wache": [
        ("fenster", "🛡 Wache-Fenster: Alarme mit Belegen, Wache-KI hilft", None),
        ("status", "🛡 Lage: Sensoren, Modell, offene Alarme", None),
        ("alarme", "🚨 Alarme ansehen", None),
        ("ereignisse", "📋 Letzte Ereignisse", None),
        ("inventar", "📦 Systeminventar", None),
        ("inventar schutz", "🔒 Schutzlage: Firewall, Virenschutz, Fernzugriff …", None),
        ("fullscan", "🔍 Vollscan (ganzes System)", None),
        ("termin", "📅 Auto-Vollscan: Tage und Uhrzeit wählen", None),
        ("start", "▶ Wache starten", None),
        ("stop", "⏹ Wache stoppen", None),
        ("regeln", "📏 Regeln", None),
        ("bekannt", "✅ Bekanntes (als harmlos gemerkt)", None),
        ("trigger {}", "⏰ Prüfen ab … Alarmen (5–20)", "Ab wie vielen ungeprüften Alarmen prüfen? (5–20)"),
        ("justierungen", "🎚 Justierungen", None),
        ("rueckgaengig", "↶ Letzte Justierung zurücknehmen", None),
        ("grenzen", "🧱 Grenzen der Justierung", None),
        ("training", "🧠 Modell neu lernen", None),
        ("ml zurueck", "↶ ML-Modell zurückdrehen", None),
        ("dl", "🔗 Folgen-Netz (Prozess-Ketten)", None),
        ("netz", "🌐 Netzwächter (Verbindungen)", None),
        ("ki", "🤖 KI-Tracker: welche KI was getan hat", None),
        ("autostart", "🚀 Autostart", None),
        ("selbsttest", "🧪 Selbsttest", None),
    ],
    "/cve": [
        ("status", "⚠ Stand: Einträge, letzter Import, betroffene Programme", None),
        ("laden {}", "📥 CVE-Liste laden (cvelistV5-Ordner)", "Welcher Ordner? (z. B. C:\\daten\\cvelistV5)"),
        ("laden {} voll", "📥 Alles neu einlesen", "Welcher Ordner?"),
        ("stopp", "⏹ Import anhalten", None),
        ("suchen {}", "🔎 Suchen", "Was suchen? (Text, CVE-ID oder „produkt version“)"),
    ],
    "/llamacpp": [
        ("", "🦙 Stand: aktiver Build, eingerichtete Builds", None),
        ("aktualisieren", "⬆ Aktualisieren: neuester Build von GitHub, geprüft", None),
        ("wechseln {}", "↶ Build wechseln", "Welcher Build? (z. B. b12722)"),
        ("holen", "📦 Holen: Paket für diese Grafikkarte", None),
        ("einrichten", "🔧 Einrichten: Pakete in der Ablage prüfen", None),
        ("vergleich", "⚖ Motorvergleich", None),
    ],
    "/sandbox": [
        ("", "🧪 Status: Ordner, Python, Projekte, Pakete", None),
        ("freigeben {}", "📂 Projekt freigeben – nur lesen", "Welcher Ordner?"),
        ("freigeben {} schreiben", "✏ Projekt freigeben – lesen + schreiben", "Welcher Ordner?"),
        ("entziehen {}", "🔒 Freigabe entziehen", "Welcher Ordner?"),
    ],
    "/reflektieren": [
        ("", "🪞 Jetzt reflektieren", None),
        ("auto", "Automatisch: Stand anzeigen", None),
        ("auto an", "Automatisch: an (nach Korrekturen, Fehlern, größeren Aufgaben)", None),
        ("auto aus", "Automatisch: aus", None),
        ("selbst", "🪞 Selbstentwurf ansehen", None),
        ("selbst verlauf", "📜 Selbstentwurf: frühere Stände", None),
        ("selbst zurueck", "↶ Selbstentwurf: alten Stand zurück", None),
        ("selbst an", "Selbstentwurf im Takt: an (morgens, mittags, abends)", None),
        ("selbst aus", "Selbstentwurf im Takt: aus", None),
    ],
    "/name": [
        ("", "✏ Eintragen oder ändern", None),
        ("zeigen", "👤 Anzeigen", None),
        ("loeschen", "🗑 Alles löschen", None),
    ],
    "/skills": [
        ("", "🧩 Liste: Name, Beschreibung, wann", None),
        ("alte", "📝 Alte Notizen (learned/skills) durchsehen und übernehmen", None),
        ("selbst an", "Selbst anlegen/ändern: an (ohne Rückfrage)", None),
        ("selbst aus", "Selbst anlegen/ändern: aus (Prüffenster)", None),
    ],
    "/uebung": [
        ("", "🎓 Status", None),
        ("jetzt", "▶ Jetzt eine Übung", None),
        ("an", "An", None),
        ("aus", "Aus", None),
    ],
    "/kontextmenue": [
        ("", "🖱 Status", None),
        ("an", "Ins Rechtsklick-Menü eintragen", None),
        ("aus", "Aus dem Rechtsklick-Menü entfernen", None),
    ],
    "/web": [
        ("", "🌐 Allowlist zeigen", None),
        ("key", "🔑 Ollama-Schlüssel eintragen (Suche + Fremdseiten)", None),
        ("fremdseiten frei", "◐ Seiten außerhalb der Allowlist über Ollama lesen", None),
        ("fremdseiten fragen", "❓ Seiten außerhalb der Allowlist nur nach Rückfrage", None),
        ("fremdseiten aus", "✗ Nur Allowlist-Seiten lesen", None),
        ("erlauben {}", "➕ Seite erlauben (nur du)", "Welche Seite? (z. B. example.org)"),
        ("sperren {}", "➖ Seite sperren", "Welche Seite?"),
        ("eigen", "📋 Deine eigenen Einträge", None),
        ("schutz", "⛔ Schutzliste: Stand", None),
        ("schutz aktualisieren", "⛔ Schutzliste jetzt neu laden", None),
        ("lokal", "🔒 Netz-Zwang: freigegebene lokale Ports", None),
        ("schutz an", "An", None),
        ("schutz aus", "Aus", None),
    ],
    "/voice": [
        ("", "🔊 Status", None),
        ("an", "An – jede Antwort hören", None),
        ("knopf", "Knopf – nur auf Anfrage, danach sofort entladen", None),
        ("aus", "Aus – bleibt aus, nichts lädt", None),
        ("jetzt", "🔊 Letzte Antwort einmal vorlesen", None),
        ("text", "📄 Letzte Antwort ganz lesen", None),
        ("call", "📞 Gespräch – einfach reden, sie antwortet mit Stimme", None),
    ],
    "/zip": [
        ("", "📦 Stand: Modus, Zielordner", None),
        ("an", "An – fragt „Entpacken?“", None),
        ("auto", "Auto – Archive im Profilordner sofort entpacken", None),
        ("aus", "Aus – nichts entpacken", None),
        ("{}", "📂 Archiv entpacken …", "Pfad zum Archiv?"),
    ],
    "/subagenten": [
        ("", "🤝 Status", None),
        ("an", "An – fragt vor jedem Helfer", None),
        ("auto", "Auto – Helfer nach Bedarf", None),
        ("off", "Aus – gesperrt", None),
    ],
    "/auto": [
        ("", "Status", None),
        ("an", "Auto-Stark an", None),
        ("aus", "Auto-Stark aus", None),
    ],
    "/bild": [
        ("", "🎨 Status: Bild-Motor und Nutzung", None),
        ("{}", "🖌 Bild malen", "Was soll gemalt werden?"),
        ("schritte", "🔢 Krea-2-Schritte einstellen (8 bis max. 16, bleibt gespeichert)", None),
        ("gesicht an", "✨ Gesichts-Korrektur an (Gesichter nach dem Malen vergrößert nachmalen)", None),
        ("gesicht aus", "✨ Gesichts-Korrektur aus", None),
        ("atelier", "🎨 Bild-Werkstatt öffnen (Malen mit allen Einstellungen, A/B-Vergleich · Galerie · LoRA)", None),
        ("galerie", "🖼 Galerie: alle Bilder ansehen, markieren und bewerten", None),
        ("modell", "🖌 Bild-Modell wählen (Krea 2, Z-Image, FLUX.2 … oder Cloud)", None),
        ("prompts", "📚 Prompt-Bibliothek: Stand", None),
        ("prompts einlesen", "📚 Prompts vorhandener Krea-Bilder einlesen und vektorisieren", None),
        ("schmied an", "🔨 Prompt-Schmied an – fehlerhafte KI-Prompts gehen einmal zurück", None),
        ("schmied zeigen", "🔨 Prompt-Schmied zeigt nur – malt sofort, Hinweise im Ergebnis", None),
        ("schmied aus", "🔨 Prompt-Schmied aus", None),
    ],
    "/gedaechtnis": [
        ("", "🧠 Erinnerungen ansehen und löschen", None),
        ("archiv", "🗄 Archiv: Ersetztes und Vergessenes", None),
        ("einlesen", "📦 Einlese-Speicher jetzt einlesen", None),
        ("aufraeumen", "🧹 Gedächtnis aufräumen (verdichten)", None),
        ("wissen", "📚 Wissen: gelernte Schnipsel und Notizen", None),
        ("embeddings", "🧬 Embedding-Modell wählen", None),
    ],
    "/ordner": [
        ("", "📁 Diesen Ordner einschätzen", None),
        ("ml", "📊 ML-Bericht: was der Ordner-Sinn gelernt hat", None),
    ],
    "/aussehen": [
        ("farben", "🎨 Farben (Theme)", None),
        ("emoji", "😀 Emojis", None),
        ("anzeige", "🧾 Werkzeug-Anzeige: kompakt oder mit Rahmen", None),
        ("schrift", "🔠 Schriftgröße", None),
        ("terminal", "🖥 Eigenes Terminal-Fenster", None),
        ("startart", "🚀 Wie NemiCLI startet", None),
        ("kompass", "🧭 Kompass neben dem Terminal", None),
    ],
    "/system": [
        ("pc", "🩺 PC-Steckbrief: CPU, Grafikkarten, RAM, Pakete", None),
        ("selbsttest", "🔧 Selbsttest: Module, Ordner, Einrichtung", None),
        ("version", "🔢 Version, Build, Python, Modell", None),
        ("debug", "🐞 Debugbericht", None),
        ("statistik", "📊 Statistik: was du mit NemiCLI machst", None),
    ],
    "/freigaben": [
        ("whitelist", "✅ Befehls-Whitelist", None),
        ("limit", "🛑 Lösch-Limit je Sitzung", None),
        ("schluessel", "🔑 Programm-Ordner auf Zeit für die KI öffnen", None),
        ("sandbox", "🧪 Sandbox: Projektordner freigeben oder entziehen", None),
        ("protokoll", "📜 Aktions-Protokoll", None),
    ],
    "/doku": [
        ("", "📚 Was ist geladen?", None),
        ("laden python", "🐍 Python-Doku laden (~4 MB)", None),
        ("laden mdn", "🌐 MDN laden: HTML, CSS, JavaScript, Web-APIs (großer Download)", None),
    ],
    "/eigenes": [
        ("", "🗝️ Stand: Ort, versiegelt, gesperrte Ordner", None),
        ("oeffnen", "📂 Im Explorer öffnen", None),
        ("zuhause", "🏡 Euer Zuhause öffnen: Momente, Zettel, Bilder, Jahrestage, Geschichte", None),
        ("zettel", "💌 Zettel lesen", None),
        ("zettel {}", "✍️ Der KI einen Zettel hinlegen", "Was soll auf dem Zettel stehen?"),
        ("geschichte", "📖 Eure Geschichte lesen", None),
        ("ideen", "💡 Ideen-Kasten: Fehler und Wünsche der Persönlichkeiten", None),
        ("ideen {}", "✅ Eintrag lesen oder abhaken", "Nummer, dazu optional erledigt, abgelehnt oder offen (z. B. 3 erledigt)"),
        ("freigeben", "🔓 Gesperrte Ordner nach Prüfung freigeben", None),
    ],
    "/kompass": [
        ("an", "🧭 Kompass einschalten", None),
        ("aus", "⏸ Kompass ausschalten", None),
    ],
    "/zeitplan": [
        ("", "📅 Zeitplan-Fenster öffnen", None),
        ("liste", "📋 Alle Aufträge als Text", None),
    ],
    "/backup": [
        ("", "💾 Vorhandene Backups", None),
        ("teil", "🖼 Teilbackup: Bilder, Persönlichkeiten, Profile, Assistenz", None),
        ("voll", "📦 Vollständig: Daten-Ordner und Programm (ohne Modelle)", None),
        ("voll modelle", "🧱 Vollständig mit Modellen (sehr groß)", None),
        ("teil ganz", "🖼 Teilbackup ganz neu statt Nachtrag", None),
        ("voll ganz", "📦 Vollständig ganz neu statt Nachtrag", None),
        ("auto", "🔁 Automatische Sicherung: Stand", None),
        ("auto jetzt", "🔁 Automatische Sicherung jetzt", None),
        ("pruefen", "🔍 Prüfsummen aller Backups nachrechnen", None),
        ("auspacken", "♻ Wiederherstellen in einen neuen Ordner (Name aus der Liste)", None),
        ("ordner", "📁 Backup-Ordner öffnen", None),
    ],
    "/terminal": [
        ("leuchten an", "✨ Leuchten im Hintergrund an", None),
        ("leuchten aus", "✨ Leuchten im Hintergrund aus", None),
        ("weich an", "🌊 Weiches Rollen an", None),
        ("weich aus", "🌊 Weiches Rollen aus", None),
        ("geteilt an", "🪟 Reiter „KI“ neben dem Chat an", None),
        ("geteilt aus", "🪟 Reiter „KI“ neben dem Chat aus", None),
        ("schweif an", "☄ Leuchtschweif am Cursor an", None),
        ("schweif aus", "☄ Leuchtschweif am Cursor aus", None),
        ("figur an", "🐾 Figur der Persönlichkeit an", None),
        ("figur aus", "🐾 Figur der Persönlichkeit aus", None),
        ("thema auto", "🎨 Farben von /theme", None),
        ("thema breeze", "🎨 Feste Farben: Breeze", None),
        ("thema mint", "🎨 Feste Farben: Mint", None),
        ("tempo 30", "🎞 Bildrate 30 (sparsam)", None),
        ("tempo 60", "🎞 Bildrate 60 (flüssig)", None),
    ],
    "/kugel": [
        ("", "🔮 Status", None),
        ("malen {}", "🎨 Gesicht malen lassen", "Wie soll sie aussehen? (leer = aus der Charakter-Datei, sonst beschreibt sie sich selbst)"),
        ("motive", "🔮 Motive: an- und ausschalten, was schon gemalt ist", None),
        ("motive {}", "🎨 Motive malen", "Bereich (Nummer oder Name) oder alle"),
        ("malen figur", "🐾 Figur fürs Terminal malen (beweglicher Körper vorn/hinten + 10 Posen)", None),
        ("auto an", "✨ AUTO an", None),
        ("auto aus", "✨ AUTO aus", None),
        ("vorne an", "📌 Immer vorne an", None),
        ("vorne aus", "📌 Immer vorne aus", None),
        ("weg", "⚪ Zurück zur Kugel", None),
        ("ordner", "📁 Ordner öffnen", None),
    ],
    "/code": [
        ("status", "🟨 Todo-Liste zeigen", None),
        ("{}", "🟦 Mit Aufgabe starten", "Was soll gebaut werden?"),
        ("frei", "🚀 Freigabe frei: im Projekt durcharbeiten", None),
        ("vorsicht", "🛡 Freigabe vorsicht: fragt wie der Arbeitsmodus", None),
        ("end", "Coding-Assistent beenden", None),
    ],
    "/schluessel": [
        ("{}", "🔑 Programm-Ordner auf Zeit öffnen", "Wie viele Minuten? (danach optional die Aufgabe)"),
        ("aus", "🔒 Schlüssel abziehen", None),
    ],
    "/anzeige": [
        ("kompakt", "● Kompakt (Werkzeug-Zeile, ⎿ Ergebnis, Diff)", None),
        ("rahmen", "▢ Mit Rahmen (bisherige Kästen)", None),
    ],
    "/limit": [
        ("", "🛑 Lösch-Limit anzeigen", None),
        ("{}", "Limit ändern", "Wie viele Dateien pro Sitzung?"),
    ],
    "/protokoll": [
        ("", "📜 Letzte 30", None),
        ("10", "Letzte 10", None),
        ("100", "Letzte 100", None),
    ],
    "/statistik": [
        ("", "📊 Anzeigen", None),
        ("reset", "Zurücksetzen", None),
    ],
    "/chrome": [
        ("", "🐈 Port und Schlüssel anzeigen", None),
        ("an", "🟢 Empfang an – Port lauscht auf 127.0.0.1", None),
        ("aus", "⭘ Empfang aus – Port geschlossen", None),
        ("neu", "Neuen Schlüssel erzeugen", None),
    ],
}
UNTERMENUES["/schlüssel"] = UNTERMENUES["/schluessel"]
ZURUECK = "__zurueck__"


def help_gruppen() -> list[tuple[str, list[tuple[str, str]]]]:
    """/help nach Themen: (Überschrift, [(Befehl mit Argument, Kurztext)])."""
    return [(f"{z} {t}", [(c.usage, c.short) for c in befehle]) for z, t, befehle in nach_themen()]


def _fold(s: str) -> str:
    """Vergleichsform: klein, Umlaute ausgeschrieben."""
    s = s.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    return s


def find_commands(text: str, ausfuehrlich: bool = False) -> list[tuple[str, str]]:
    """Befehle zu einer Eingabe wie "/mod": erst Treffer am Namensanfang, dann
    im Namen, dann im Kurztext (ab 3 Zeichen; `ausfuehrlich`: auch im langen Text).
    Liefert (Name, Kurztext)."""
    q = _fold(text.lstrip("/"))
    if not q:                                    # nur „/“: Themen statt aller Befehle (uebersicht)
        return uebersicht()
    anfang, im_namen, in_text = [], [], []
    for c in COMMAND_LIST:
        name = _fold(c.name[1:])
        if name.startswith(q):
            anfang.append(c)
        elif q in name or any(ziel == c.name and _fold(alt[1:]).startswith(q) for alt, ziel in ALIASSE.items()):
            im_namen.append(c)
        elif len(q) >= 3 and q in _fold(f"{c.short} {c.long}" if ausfuehrlich else c.short):
            in_text.append(c)
    return [(c.name, c.short) for c in anfang + im_namen + in_text]


_SUCH_LISTE: list | None = None
_BEKANNT = frozenset(c.name for c in COMMAND_LIST) | frozenset(UNTERMENUES) | frozenset(CHARAKTER_NAMEN) | {"/einstellungen"}


def _such_liste() -> list:
    """Alle Befehle und ihre Unterpunkte für die /-Suche (feste Menüs, einmal aufgebaut)."""
    global _SUCH_LISTE
    if _SUCH_LISTE is None:
        try:
            import palette
            _SUCH_LISTE = palette.eintraege(auswahl=lambda n: UNTERMENUES.get(n, []))
        except Exception:
            _SUCH_LISTE = []
    return _SUCH_LISTE


def _nur_erlaubte(frage: str, n: int) -> list[tuple[str, str]]:
    """/-Vorschläge im Modus „Nur Favoriten“: /control und die Favoriten, getippt wird darin gesucht."""
    namen = [*IMMER_DA, *favoriten()]
    wort = _fold(frage.lstrip("/").split(" ")[0])
    raus = [(name, COMMANDS.get(name, "")) for name in namen if not wort or _fold(name[1:]).startswith(wort)]
    raus += [(name, COMMANDS.get(name, "")) for name in namen if wort and wort in _fold(name[1:])
             and (name, COMMANDS.get(name, "")) not in raus]
    return raus[:n]


def vorschlaege(text: str, n: int = 12) -> list[tuple[str, str]]:
    """/-Suche: erst die Befehle selbst (find_commands), dann Unterpunkte aller Befehle über die Suche der
    Palette – „/fullscan“ findet „/wache fullscan“, „/wachter fullscann“ auch; mehrere Wörter und Tippfehler
    gehen. Liefert (einzusetzender Befehl, Beschreibung)."""
    frage = text.strip()
    if terminal_modus() == "favoriten":
        return _nur_erlaubte(frage, n)
    raus = find_commands(frage) if " " not in frage else []
    if not frage.lstrip("/"):
        return raus
    try:
        import palette
        treffer = palette.suchen(_such_liste(), frage, n=max(n, 40))   # breit suchen, unten wieder kürzen
    except Exception:
        treffer = []
    # Ein Unterpunkt, der genau so heißt wie das Getippte („/termin“ → „/wache termin“), kommt gleich nach
    # dem gleichnamigen Befehl – vor Befehlen, die nur so anfangen („/terminal“).
    wort = _fold(frage.lstrip("/"))
    genau = [e for e in treffer if " " not in wort and len(e.zeile.split()) > 1
             and _fold(e.zeile.split()[1]) == wort]
    if genau:
        vorn = [r for r in raus if _fold(r[0].lstrip("/")) == wort]
        raus = vorn + [(e.befehl, e.beschreibung) for e in genau] + [r for r in raus if r not in vorn]
    gesehen = {b.strip() for b, _ in raus}
    dazu = 0
    for e in treffer:
        if e.befehl.strip() in gesehen or dazu >= n:
            continue
        gesehen.add(e.befehl.strip())
        raus.append((e.befehl, e.beschreibung))
        dazu += 1
    return raus


TASTEN = ("Enter senden · Strg+J neue Zeile · Esc abbrechen · F2 Denktext · F8 Änderung freigeben · "
          "F12 Gespräch sichern · Shift+Tab Modus · Tab/↑↓ im /-Menü (/ + Wort findet auch Unterpunkte, z. B. /fullscan → /wache fullscan) · Strg+C markierten Text kopieren · "
          "Strg+K Suche (alle Befehle, Einstellungen, Modelle; Tippfehler okay) · F3 Cockpit als eigenes Fenster "
          "(Grafikkarte, Tempo, Kontext, Hintergrund-Aufgaben, Todo, Wache) · Klick auf ✓/⚙-Zeilen klappt Werkzeug-Ergebnisse auf · "
          "Strg+F im Verlauf suchen (Enter/↑ älterer Treffer, ↓ neuerer, Esc schließt) · Rechtsklick kopiert die "
          "Markierung, ohne Markierung den ganzen Block (ohne Umbrüche der Fensterbreite) · Klick auf die Titelzeile einer Antwort klappt sie ein und auf · "
          "Alt+↑/↓ von Antwort zu Antwort · Bild↑/↓ blättert")

EINSTELLUNGEN = """\
## Einstellungen und Dateien
Selbst ändern (nur auf direkten Wunsch, der Nutzer bestätigt): einstellung_aendern mit
was "internet_erlauben" oder "internet_sperren" und wert = Domain. Eigene Einträge liegen in
allowlist_eigen.json im Programm-Ordner, die mitgelieferte Liste in allowlist.json; /web zeigt alle.
Gefällt kein Farbschema: mit theme_erstellen ein eigenes entwerfen (themes_eigen.json im Programm-Ordner),
danach /theme mit menue_oeffnen öffnen.
Nur der Nutzer selbst – nenne ihm den Weg:
- Im Nemi Controllcenter (/control, /einstellungen führt dorthin) oder im Desktop-Fenster (/gui) unter ⚙ Einstellungen per Klick: Stimme,
  Arbeitsweise, Denkstufe, Farben, Schriftgröße je Rolle (/schriftgröße), Start im Terminal oder Fenster (/startart),
  Terminal-Fenster (/terminal: Leuchten, weiches Rollen, geteilte Ansicht, Farben); unter
  „Für Profis“ Kontext, Gedächtnis-Modell, Gedächtnis-Takt, Reflektieren, Skills, Übung, Helfer, Fremdseiten, Kugel,
  Rechtsklick-Menü, Debugbericht
- Modell, Cloud-Key: /model → „Cloud-Anbieter hinzufügen“ (Key wird verschlüsselt gespeichert); ChatGPT-Konto
  (Plus/Pro) ohne Key: dort „ChatGPT-Konto“ oder /model chatgpt – Anmeldung im Browser, Abmelden mit
  /model chatgpt abmelden. Ist das Plan-Kontingent aufgebraucht, sagt NemiCLI das; Bilder malt weiter Krea 2
- Lösch-Limit /limit · Befehls-Whitelist /whitelist (befehl_whitelist.json) · Projekt für die
  Sandbox freigeben /sandbox · Programm-Ordner auf Zeit öffnen /schluessel · Sperrliste
  schreibsperre.json im Programm-Ordner (Quelltext: Einstellungen/, nur von Hand)
- Daten-Ordner wählen /start: chats, Bilder, Persoenlichkeiten, Skills, Papierkorb (/undo),
  Protokoll learned/aktionen.log
- Modellordner: KI-Modelle/ im Programm-Ordner (Config modelle_ordner setzt einen anderen Ort), ein Bereich je Art
  (KI-Chat, KI-Vision, KI-Bild, KI-Stimme, KI-Musik, KI-Gedaechtnis, KI-Portraet, KI-Helfer,
  KI-Wache; LoRAs für Bilder beim Modell, z. B. KI-Bild/BildgenKI/Krea2/krea2lora/),
  darin ein Ordner je Modell, je Bereich eine Anleitung.txt; frühere Orte (ModelGGUF/, Vision/, Models/…) gelten weiter
- Lokales Modell holen: /model → „Modell von Hugging Face holen“ (oder /model huggingface) –
  Größe und MoE wählen, landet in KI-Modelle/KI-Chat/Chatmodell/<Name>/; danach /model → Lokal.
  Modell-Familie: KI-Modelle/KI-Chat/Chatmodell/<Familie>/<Mitglied>/ (Ordner ohne eigene .gguf) erscheint in /model → Lokal
  als ein Team (🧬): es chattet das Mitglied ohne Bild-Teil, bei Bildern sieht das Mitglied mit Bild-Teil
  (der Seher wird nur dafür geladen); jedes Mitglied ist auch einzeln wählbar („Familie-Mitglied“).
  Gedächtnis-Modelle: KI-Modelle/KI-Gedaechtnis/Suchmodell (/embeddings); eingebettet wird gesammelt auf der GPU: /einlesen (Balken 500k);
  Config embedding_vram_anteil (Prozent VRAM für den Bibliothekar, Vorgabe 25)
- Charakter-LoRA beim Malen (Krea 2, nur wenn die Persönlichkeit selbst im Bild ist): Config-Schlüssel
  bild_lora (Vorgabe an) und bild_lora_staerke (Vorgabe 1.0)
- Prompt-Schmied (Krea 2): /bild schmied an|zeigen|aus (Config bild_schmied, Vorgabe an) – prüft KI-Prompts vor
  dem Malen (Schlagwortliste, Verneinung, Gewichtsklammern, Qualitätswörter, zu kurz, deutsch; Licht/Fokus nur als
  Hinweis); bei „an“ geht ein unpassender Prompt einmal zur Überarbeitung zurück. Bei /bild nur Tipps. Lernt aus
  bild_bewerten je Modell, welche Prompt-Bausteine gute Bilder bringen (learned/promptschmied.db)
- Prompt-Bibliothek (Krea 2): /bild prompts zeigt den Stand, /bild prompts einlesen holt die Prompts vorhandener
  Krea-Bilder aus den Bilder-Ordnern aller Persönlichkeiten (mit den Urteilen aus bild_bewerten) und rechnet die
  Vektoren. Jedes neue Krea-Bild trägt sich selbst ein (learned/krea_prompts.db). Vor dem Malen bekommt die KI
  ähnliche Einträge: eigene Prompts ganz, von anderen Figuren nur bewährte Technik, nie deren Aussehen; dazu das
  Werkzeug prompt_suchen
- Mausrad-Tempo im Vollbild: Config-Schlüssel scroll_zeilen (Zeilen je Raste, 1–20, Vorgabe 4),
  gilt ab dem nächsten Start
- Mitdenken: Config-Schlüssel beobachter (meldet der KI, was sich seit ihrem letzten Blick geändert hat:
  Dateien, Ordner, Modell, Persönlichkeit, lange Pause) und gegenprobe (prüft die fertige Antwort gegen die
  Werkzeug-Ergebnisse der Runde, z. B. „Erledigt!“ obwohl etwas scheiterte) – beide Vorgabe an, false schaltet ab
- Netz-Sperre: Config-Schlüssel netz_sperre – "verlauf" (Vorgabe: gilt, solange Netz-Inhalt im Gespräch
  steht) oder "runde" (nur die Runde mit dem Abruf). Fremdseiten: /web fremdseiten frei|fragen|aus.
  Seiten, die Befehle einschmuggeln wollten, stehen in web_verdaechtig.json im Programm-Ordner
- Eigenes Terminal-Fenster (NemiCLI.exe): Reiter wie bei GNOME-Terminal – Strg+Umschalt+T neue
  Kommandozeile, Strg+Umschalt+W schließen, Strg+Bild↑/↓ wechseln. Reiter „🤖 KI“ (Strg+Umschalt+K)
  zeigt jeden Befehl der KI mit Ausgabe live, nur zum Lesen; geht beim ersten Befehl von selbst auf.
  Strg+Umschalt+G stellt ihn rechts neben den Chat (geteilte Ansicht, bleibt gemerkt). Im Reiter „KI“ und in
  der Kommandozeile sucht Strg+F (Treffer als Marken am rechten Rand); der Reiter „KI“ rollt weich mit
  Mausrad, Bild↑/↓, Pos1/Ende. Strg+Klick öffnet Web-Adressen und vorhandene Pfade aus dem Text – nur
  https; Ordner, Bilder, Text, PDF und Medien gehen auf, alles andere wird nur im Ordner gezeigt.
  Schalter mit /terminal (auch auf ⚙): leuchten, weich, geteilt, schweif an|aus wirken sofort, thema auto|breeze|mint
  ab dem nächsten Start. Nur in der Config: terminal_ki_reiter false (Reiter „KI“ aus), terminal_hintergrund
  (Durchsicht 0.3–1.0), terminal_schrift, terminal_groesse – ab dem nächsten Start"""


# Auswahl nach laufendem Stand (Theme, Modus, Stärke …); main.py setzt das beim Start.
AUSWAHL_JETZT: Callable[[str], list] | None = None


def auswahl(name: str) -> list[tuple[str, str, str | None]]:
    """Einträge des Auswahlmenüs eines Befehls: laufender Stand, sonst die festen."""
    if AUSWAHL_JETZT is not None:
        try:
            return list(AUSWAHL_JETZT(name) or [])
        except Exception:
            pass
    return list(UNTERMENUES.get(name, []))


# Werkzeug menue_oeffnen: Die KI öffnet ein Auswahlmenü, der Nutzer wählt selbst.
# Sicherheit, Modus und Arbeitsordner bleiben beim Nutzer.
# /compact und /uebung brauchen TURN_LOCK, den der Zug der KI selbst hält (asyncio.Lock ist nicht
# wiedereintrittsfähig).
MENUE_GESPERRT = {"/schluessel", "/schlüssel", "/limit", "/whitelist", "/sandbox", "/modus", "/auto",
                  "/wache", "/code", "/compact", "/uebung", "/restart", "/neustart", "/kern", "/eigenes", "/zip",
                  "/cve", "/ablauf", "/lernen", "/control", "/freigaben"}
# /appstore öffnet nur das Store-Fenster – Bauen, Entfernen und debugAI löst dort der Nutzer selbst aus.
MENUE_EIGENE = {"/theme", "/emoji", "/staerke", "/denken", "/kontext", "/embeddings", "/model",
                "/bildmodel",
                "/debug", "/vision", "/appstore", "/gruppe", "/buehne"}
MENUE_UNTERPUNKTE = {"/bild": {"schritte"}, "/model": {"huggingface", "ersatz"}}   # Zusatz öffnet ein weiteres Menü


def menue_befehle() -> list[str]:
    """Befehle, deren Menü die KI öffnen darf."""
    namen = (set(UNTERMENUES) | MENUE_EIGENE) - MENUE_GESPERRT
    return sorted(namen & {c.name for c in COMMAND_LIST})


def menue_pruefen(befehl) -> tuple[str | None, str]:
    """("/befehl [zusatz]", "") wenn die KI dieses Menü öffnen darf, sonst (None, Grund)."""
    teile = str(befehl or "").strip().split()
    if not teile:
        return None, "Feld 'befehl' fehlt (z. B. \"/theme\")."
    cmd = teile[0].lower()
    cmd = cmd if cmd.startswith("/") else "/" + cmd
    erlaubt = menue_befehle()
    if cmd not in erlaubt:
        return None, (f"{cmd} kann ich nicht öffnen – nenne dem Nutzer den Befehl. "
                      "Öffnen kann ich: " + " ".join(erlaubt))
    zusatz = " ".join(teile[1:]).lower()
    if zusatz and zusatz not in MENUE_UNTERPUNKTE.get(cmd, set()):
        return None, (f"'{cmd} {zusatz}' würde direkt etwas ändern – öffne nur '{cmd}', der Nutzer wählt selbst."
                      + "".join(f" Erlaubt: {cmd} {u}." for u in sorted(MENUE_UNTERPUNKTE.get(cmd, ()))))
    return f"{cmd} {zusatz}".strip(), ""


def _werte_kurz(name: str) -> str:
    """Gültige Werte eines Befehls in einer Zeile ("cyan (aktiv) · matrix"), nur bei kurzen,
    reinen Wertelisten; sonst leer."""
    eintraege = auswahl(name)
    if not eintraege or len(eintraege) > 8 or any(not z or "{}" in z or " " in z for z, _, _ in eintraege):
        return ""
    return " · ".join(z + (" (aktiv)" if t.lstrip().startswith("✓") else "") for z, t, _ in eintraege)


def terminal_hinweis() -> str:
    """Was der Nutzer gerade im Terminal tippen kann – für die Hilfe der KI."""
    if terminal_modus() == "alle":
        return "Im Terminal sind alle Befehle tippbar; /control öffnet das Nemi Controllcenter."
    return ("Im Terminal tippbar sind nur /control und die Favoriten (" + (" ".join(favoriten()) or "keine")
            + "). Alles andere findet der Nutzer im Nemi Controllcenter (/control) im Baum nach Thema – nenne ihm "
              "dort den Weg (Thema → Befehl → Knopf) oder öffne ihm das Menü mit menue_oeffnen; ⭐ macht einen "
              "Befehl zum Favoriten, „⌨ Terminal-Befehle“ schaltet alle wieder ein.")


def hilfe_fuer_ki(thema: str = "") -> str:
    """Bedienhilfe zu NemiCLI für das Modell. Leer: alle Befehle kurz, mit den gültigen Werten.
    "/befehl" oder Suchwort: die passenden Befehle ausführlich, mit Untermenü."""
    thema = (thema or "").strip()
    if not thema:
        zeilen = []
        for c in COMMAND_LIST:
            if c.name in NUR_NUTZER:
                continue
            werte = _werte_kurz(c.name)
            zeilen.append(f"- {c.usage} — {c.short}" + (f"  [Werte: {werte}]" if werte else ""))
        return ("# NemiCLI-Bedienung\n" + terminal_hinweis() + "\nSlash-Befehle tippt der Nutzer selbst. Diese "
                "Menüs kannst du ihm "
                "mit menue_oeffnen öffnen (er wählt selbst): " + " ".join(menue_befehle())
                + ", dazu /bild schritte und /model huggingface. Sonst nenne den passenden Befehl und was "
                "dort zu wählen ist. Bei [Werte: …] gibt es genau diese Werte – keine anderen nennen; die "
                "Werte anderer Befehle stehen unter anleitung_lesen \"/name\".\n\n"
                + "\n".join(zeilen)
                + f"\n\nTasten: {TASTEN}\n\n" + EINSTELLUNGEN
                + "\n\nDetails zu einem Befehl: anleitung_lesen mit thema \"/name\".")
    namen = [n for n, _ in find_commands(thema if thema.startswith("/") else "/" + thema,
                                         ausfuehrlich=True) if n not in NUR_NUTZER][:5]
    if not namen:
        return ""
    nach_name = {c.name: c for c in COMMAND_LIST}
    teile = []
    for n in namen:
        c = nach_name[n]
        teil = f"## {c.usage}\n{c.help_text}"
        eintraege = auswahl(c.name)
        if eintraege:
            teil += "\nAuswahl ohne Zusatz (✓ = jetzt aktiv): " + " · ".join(
                f"{c.name} {z}".replace("{}", "<…>").strip() + f" ({t.strip()})"
                for z, t, _ in eintraege)
        teile.append(teil)
    return "\n\n".join(teile)


# ---------------------------------------------------------------------------
# Der Vorschlags-Motor für prompt_toolkit
# ---------------------------------------------------------------------------

class SlashCompleter(Completer):
    """
    Zeigt Vorschläge:
      - "/..."        -> passende Befehle (mit Beschreibung)
      - "/theme ..."  -> Theme-Namen
      - "/model ..."  -> Modelle (Cloud + Lokal)
    Normaler Text (ohne "/" am Anfang) bekommt keine Vorschläge.
    """

    def __init__(self, get_themes: Callable[[], dict],
                 get_models: Callable[[], dict],
                 get_strengths: Callable[[], dict] | None = None,
                 get_checkpoints: Callable[[], dict] | None = None,
                 get_personas: Callable[[], dict] | None = None):
        self._get_themes = get_themes
        self._get_models = get_models
        self._get_strengths = get_strengths or (lambda: {})
        self._get_checkpoints = get_checkpoints or (lambda: {})
        self._get_personas = get_personas or (lambda: {})

    def get_completions(self, document, complete_event):
        text = document.text_before_cursor
        if not text.startswith("/"):
            return

        # Erstes Wort – oder ein unbekannter Befehl mit weiteren Wörtern („/wachter fullscann“):
        # Befehle und Unterpunkte aller Befehle vorschlagen, der Vorschlag ersetzt die ganze Eingabe.
        cmd, _, rest = text.partition(" ")
        if " " not in text or cmd.lower() not in _BEKANNT:
            for befehl, desc in vorschlaege(text):
                yield Completion(
                    befehl,
                    start_position=-len(text),
                    display=befehl.strip(),
                    display_meta=desc,
                )
            return

        # Zweites Wort -> Argumente zum jeweiligen Befehl
        arg = rest.split(" ")[-1]
        for name, meta in self._args_for(cmd):
            if name.startswith(arg):
                yield Completion(
                    name,
                    start_position=-len(arg),
                    display=name,
                    display_meta=meta,
                )

    def _args_for(self, cmd: str):
        if cmd == "/help":
            return ([("oft", "⭐ Oft gebraucht")]
                    + [(THEMA_KURZ.get(t, ""), f"{z} {t}") for z, t, _ in THEMEN]
                    + [("alle", "📜 Alle Befehle mit Beschreibung")])
        if cmd == "/theme":
            return [(k, v["label"]) for k, v in self._get_themes().items()]
        if cmd == "/model":
            return ([("huggingface", "🤗 Modell von Hugging Face holen"),
                     ("ersatz", "🪑 Ersatzbank: bis zu 2 Cloud-KIs, die einspringen")]
                    + list(self._get_models().items()))
        if cmd == "/staerke":
            return list(self._get_strengths().items())
        if cmd == "/bildmodel":
            return list(self._get_checkpoints().items())
        if cmd == "/kontextmenue":
            return [("an", "🖱 Einträge ins Rechtsklick-Menü eintragen"),
                    ("aus", "🖱 Einträge wieder entfernen")]
        if cmd == "/zip":
            return [("an", "📦 fragt vor dem Entpacken"),
                    ("auto", "📦 Archive im Profilordner sofort entpacken"),
                    ("aus", "📦 nichts entpacken")]
        if cmd == "/subagenten":
            return [("an", "🤝 fragt vor jedem Losschicken"),
                    ("auto", "🤝 Helfer nach Bedarf, ohne Frage"),
                    ("off", "🤝 gesperrt")]
        if cmd == "/modus":
            return [("chat", "💬 Chatten"), ("lesen", "👁 Nur Lesen"),
                    ("normal", "⚙ Normal"), ("auto", "⚡ Auto (5-min-Zünder)"),
                    ("autoan", "🚀 Auto ON (dauerhaft)")]
        if grundname(cmd) == "/charakter":
            return ([("neu", "Neue Persönlichkeit anlegen (Fragen beantworten)"),
                     ("bearbeiten", "Name, Wesen und Ton der aktiven ändern"),
                     ("kopf", "Kopf-Editor: Gesicht finden")]
                    + list(self._get_personas().items()))
        if cmd == "/bild":
            flags = [("schritte", "Krea-2-Schritte dauerhaft einstellen (8–16)"),
                     ("gesicht", "Gesichts-Korrektur an/aus (alle Bilder)"),
                     ("schmied", "Prompt-Schmied an/zeigen/aus (prüft KI-Prompts für Krea 2)"),
                     ("prompts", "Prompt-Bibliothek: Stand · prompts einlesen holt vorhandene Krea-Bilder"),
                     ("--ohne-gesicht", "Gesichts-Korrektur nur für dieses Bild weglassen"),
                     ("--steps", "Schritte nur für dieses Bild"),
                     ("--size", "Größe, z.B. 1024x1024"),
                     ("--seed", "Zufalls-Startwert"),
                     ("--model", "welches Bild-Modell (Liste: /bildmodel)"),
                     ("--neg", "Gegen-Prompt: was nicht ins Bild soll (Z-Image, Chroma, Qwen-Image, WebUI/ComfyUI; braucht --cfg über 1)"),
                     ("--cfg", "Prompt-Treue (Z-Image, Chroma, Qwen-Image, WebUI/ComfyUI)")]
            return flags                 # das erste Wort ist der Prompt – Modelle wählt /bildmodel
        return []


# ---------------------------------------------------------------------------
# Parsen  ->  (befehl, argument)  oder  (None, None) bei normalem Text
# ---------------------------------------------------------------------------

def parse(text: str) -> tuple[str | None, str]:
    """Zerlegt eine Eingabe in (Befehl, Argument). Kein Slash -> (None, text)."""
    text = text.strip()
    if not text.startswith("/"):
        return None, text
    teile = text.split(maxsplit=1)                    # an jedem Leerraum, auch am Zeilenumbruch
    return teile[0].lower(), (teile[1].strip() if len(teile) > 1 else "")
