"""
gguflokal.py - Lokale Sprachmodelle über den eigenen GGUF-Motor (ggufengine).

Kein Server, kein Kindprozess: das Modell läuft im NemiCLI-Prozess auf torch.
Referenz: `gguf:<Ordner>` – jeder Modellordner unter `KI-Modelle/KI-Chat/Chatmodell/` (früher `ModelGGUF/`)
ist ein Modell (die .gguf darin; eine .gguf mit „mmproj“ im Namen ist der Bild-/Audio-Teil).
Ein Ordner ohne eigene .gguf fasst eine Familie zusammen: `gguf:<Familie>-<Unterordner>`.

Der Motor bleibt nach dem ersten Laden im Speicher, damit der Präfix-Cache wirkt:
Systemprompt und bisheriges Gespräch werden nur einmal gelesen. Der Systemprompt
bleibt dafür ohne Gedächtnis-Treffer; die stehen vor der Nutzernachricht.

Bildermalen: `gpu_fuer_bild()` lagert das Sprachmodell für die Dauer in den RAM
aus, das Bildmodell hat die GPU allein; danach kommt es zurück.

Sehen: liegt eine mmproj-Datei im Modell-Ordner, kann das Modell Bilder ansehen.
Der Bild-Encoder bleibt im RAM und kommt nur zum Kodieren eines Bildes auf die GPU.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
import sys
import threading
import time
import weakref
from pathlib import Path

try:
    import debugbericht as _DBG
except Exception:                                    # Selbsttest ohne core/ im Pfad
    class _DBG:                                      # type: ignore[no-redef]
        @staticmethod
        def ereignis(*a, **k): pass

        @staticmethod
        def fehler(*a, **k): pass

        @staticmethod
        def motor_log(): pass

        class messen:
            def __init__(self, *a): pass

            def __enter__(self): return self

            def __exit__(self, *a): return False
from typing import AsyncIterator, NamedTuple

import gespraechsstand as GS
import wiederholung

try:
    import gpuzustand
except Exception:                                    # Selbsttest ohne core/ im Pfad
    class gpuzustand:                                # type: ignore[no-redef]
        @staticmethod
        def kaputt(): return False

        @staticmethod
        def sicherstellen(): pass

        @staticmethod
        def pruefen(*a): return False

try:
    from paths import INSTALL as _INSTALL
except Exception:                                    # Selbsttest ohne Bootstrap
    _INSTALL = Path(__file__).resolve().parent.parent

try:
    import modellorte as _MO
    ORDNER = _MO.ordner("chat")                       # neue Modelle kommen hierher
    ALTE_ORDNER = _MO.alte("chat")                    # frühere Orte, nur lesen
except Exception:                                    # Selbsttest ohne Bootstrap
    ORDNER, ALTE_ORDNER = _INSTALL / "KI-Modelle" / "KI-Chat" / "Chatmodell", []
PROVIDER = "gguf"
VORGABE_KONTEXT = 0                    # 0 = so viel, wie das Modell kann; wird es voll, räumen Doppelpuffer und /compact auf
KONTEXT_UNBEKANNT = 131072             # Modell ohne Kontext-Angabe
MAX_ANTWORT = 8192
ANLEITUNG_MARKE = GS.ANLEITUNG_MARKE
# Stehen Treffer oder Anleitungen vor der Nachricht, markiert das, worauf geantwortet wird.
NACHRICHT_MARKE = GS.NACHRICHT_MARKE
# Werkzeug-Ergebnisse vor der letzten echten Nachricht: nur der Anfang bleibt im Kontext
ERGEBNIS_LANG = 1200                # ab so vielen Zeichen wird gekürzt
ERGEBNIS_ANFANG = 400               # so viel bleibt stehen
# Stand des Gesprächs: Zusammenfassung des ausgelagerten Teils, vor der ersten Nachricht (gespraechsstand)
STAND_MARKE = GS.MARKE
STAND_SYSTEM = GS.SYSTEM
# Doppelpuffer: belegen die Nachrichten mehr als PUFFER_AB des Platzes (Kontext ohne Anleitung und
# Antwort-Reserve), wandert Älteres im Hintergrund in den Stand; PUFFER_BEHALTEN bleibt, vorgelesen wird vorab.
PUFFER_AB = GS.PUFFER_AB
PUFFER_BEHALTEN = GS.PUFFER_BEHALTEN


def _ergebnis_kurz(text: str) -> str:
    """Langes Werkzeug-Ergebnis → Anfang + Vermerk (gespraechsstand.ergebnis_kurz mit den Grenzen des eigenen
    Motors)."""
    return GS.ergebnis_kurz(text, ERGEBNIS_LANG, ERGEBNIS_ANFANG)

# Ein fertiger Werkzeug-Block: Zaun, JSON mit "tool", schließender Zaun
_BLOCK_FERTIG = re.compile(r'```(?:aktion|json)?[ \t]*\n\s*\{.*?"tool".*?\}\s*```', re.DOTALL)

_lock = threading.Lock()                             # ein Modell, eine Rechnung zur Zeit
_lade_lock = threading.Lock()                        # ein Ladevorgang zur Zeit
_stopp = threading.Event()                           # entladen() läuft an: Hintergrund-Arbeit hört auf
_motor = None                                        # (Pfad, Kontext, Engine)
# Jedes entladen() zählt hoch: ein Ladevorgang, der währenddessen lief (Modellwechsel mitten im Laden),
# behält sein Modell danach nicht, sonst bliebe es im Grafikspeicher, obwohl es keiner mehr will.
_abbestellt = 0


# ---------------------------------------------------------------------------
# Einstellungen und Modelle
# ---------------------------------------------------------------------------

def _config() -> dict:
    try:
        import config
        return config.load()
    except Exception:
        return {}


# Wählbare Stufen bis 1M; was nicht in die Grafikkarte passt, legt der Erkenner (verteilen) in den RAM
KONTEXT_STUFEN = (8192, 16384, 32768, 65536, 131072, 262144, 524288, 1048576)


def kontext_text(n: int) -> str:
    """Token-Zahl kurz: 128k, 256k, 1M."""
    return f"{n // 1048576}M" if n >= 1048576 and n % 1048576 == 0 else f"{n // 1024}k"


def kontext_einstellung() -> int:
    """Config `gguf_kontext` in Token; 0 = max (Vorgabe)."""
    try:
        return int(_config().get("gguf_kontext", VORGABE_KONTEXT))
    except (TypeError, ValueError):
        return VORGABE_KONTEXT


def kontext(name: str | None = None) -> int:
    """Eingestellter Kontext (`gguf_kontext`, 0 = so viel, wie das Modell trainiert ist). Mehr als die
    Trainingslänge ist erlaubt: der Motor streckt RoPE dann mit YaRN (bis zur größten Stufe)."""
    wert = kontext_einstellung()
    grenze = kontext_max(name) if name else None
    if wert <= 0:
        return grenze or KONTEXT_UNBEKANNT
    return min(max(2048, wert), max(KONTEXT_STUFEN[-1], grenze or 0))


def gestreckt(name: str, n: int) -> bool:
    """Liegt `n` über der Trainingslänge des Modells (dann streckt der Motor RoPE mit YaRN)?"""
    grenze = kontext_max(name)
    return bool(grenze) and n > grenze


def setze_kontext(token: int) -> None:
    """0 = so viel, wie das Modell kann."""
    import config
    config.update(gguf_kontext=int(token))


_kennwerte: dict = {}              # (Datei, Änderungszeit) -> (max, KV/Token, Gewichte im VRAM)


def _kopf_werte(name: str) -> tuple[int | None, int | None, int | None, int | None]:
    """(Kontextgrenze, KV-Bytes pro Token, Gewichte im VRAM, davon Experten) aus dem Kopf der
    Modelldatei, je Datei gemerkt."""
    datei = modelle().get(name)
    if datei is None:
        return None, None, None, None
    try:
        schluessel = (str(datei), datei.stat().st_mtime)
    except OSError:                                  # Datei inzwischen weg oder gesperrt
        return None, None, None, None
    if schluessel not in _kennwerte:
        try:
            from ggufengine.gguf import GGUFFile
            gg = GGUFFile(str(datei), fremde_typen=True)    # nur Kopf und Größen, auch für die llama.cpp-Reserve
            try:
                grenze = gg.get(f"{gg.architecture}.context_length")
                _kennwerte[schluessel] = (int(grenze) if grenze else None, _kv_bytes(gg), _gewichte_bytes(gg),
                                          _gewichte_bytes(gg, nur_experten=True))
            finally:
                gg.close()
        except Exception:
            _kennwerte[schluessel] = (None, None, None, None)
    return _kennwerte[schluessel]


def kontext_max(name: str) -> int | None:
    return _kopf_werte(name)[0]


def kv_bytes_pro_token(name: str, bits: int = 16) -> int | None:
    """Wie viel der Gesprächsspeicher (KV) pro Token Kontext belegt – nur die Schichten,
    die mit dem Kontext wachsen (Gemma 4: Voll-Schichten mit eigenem KV, Qwen3.5: jede
    `full_attention_interval`-te Schicht). Je 32 Werte: int8 32 Byte + bf16-Skala (17/32 von bf16),
    4 Bit 16 Byte + Skala (9/32); 6 Bit = Schlüssel int8, Werte 4 Bit."""
    bf16 = _kopf_werte(name)[1]
    teil = {8: 17 + 17, 6: 17 + 9, 4: 9 + 9}.get(bits)
    return bf16 * teil // 64 if bf16 and teil else bf16


def kv_stufen() -> tuple:
    """Bit-Stufen des Gesprächsspeichers, die der Erkenner nacheinander probiert (`gguf_kv_4bit`,
    Vorgabe an: nach 8 Bit noch 6 und 4 Bit mit gedrehten 4-Bit-Werten, bevor Schichten in den RAM wandern)."""
    return (16, 8, 6, 4) if bool(_config().get("gguf_kv_4bit", True)) else (16, 8)


def werkzeug_nativ() -> bool:
    """Werkzeuge in der Muttersprache des Modells (`gguf_werkzeug_nativ`, Vorgabe an): Modelle mit
    eigenem Werkzeug-Format in der Vorlage rufen Werkzeuge darin auf (engines/werkzeugsprache.py) –
    das trifft verlässlicher als das ```aktion-Format."""
    return bool(_config().get("gguf_werkzeug_nativ", True))


def sprache(engine):
    """Der Werkzeug-Dialekt des geladenen Modells (None: ```aktion wie bisher)."""
    if not werkzeug_nativ():
        return None
    if not hasattr(engine, "_nemicli_sprache"):
        try:
            import werkzeugsprache
            engine._nemicli_sprache = werkzeugsprache.erkennen(engine.gg.get("tokenizer.chat_template"))
        except Exception:
            engine._nemicli_sprache = None
    return engine._nemicli_sprache


DRY_STAERKE = 2.5                      # Floskel-Bremse bei Temperatur 1 (siehe _sampler)


def _getrennt(engine) -> bool:
    """Bekommt das Modell den Hintergrund einer Nachricht als eigenen System-Zug (ChatFormatter)?"""
    return bool(getattr(getattr(engine, "chat_format", None), "hintergrund_getrennt", False))


def _dry_marken(dialekt) -> tuple:
    """Marken eines Werkzeug-Aufrufs im Format des Modells: dazwischen bleibt die Floskel-Bremse aus."""
    if dialekt is None or not getattr(dialekt, "anfang", ""):
        return ()
    return ((dialekt.anfang.encode("utf-8"), (dialekt.ende or "").encode("utf-8")),)


def system_nachricht(system: str, dialekt=None):
    """Die System-Nachricht für die Engine; mit Dialekt samt Werkzeugliste und Beispielen in der
    Muttersprache des Modells (als Teile: die Marken des Formats werden Sonder-Token)."""
    from ggufengine import Message
    if dialekt is None:
        return Message("system", system)
    import werkzeugsprache
    liste = werkzeugsprache.werkzeug_liste()
    teile = dialekt.system_teile(system, liste)
    return Message("system", werkzeugsprache.als_text(teile), teile=teile, danach=dialekt.system_danach(liste))


def doppelpuffer() -> bool:
    """Hintergrund-Aufräumen ab PUFFER_AB (`gguf_doppelpuffer`, Preview, Vorgabe an; gilt auch für Ollama)."""
    return bool(_config().get("gguf_doppelpuffer", True))


def kv_gpu_token(name: str, ctx: int, frei: int | None = None, budget: int | None = None,
                 schichten: int | None = None, bits: int = 16) -> int | None:
    """Wie viele Positionen des Gesprächsspeichers in den freien VRAM passen (None: alle `ctx`)."""
    datei = modelle().get(name)
    pro_token = kv_bytes_pro_token(name, bits)
    frei = _frei_vram() if frei is None else frei
    if frei is None or datei is None or not pro_token:
        return None
    passt = max(1024, (frei - _gewichte_im_vram(name, datei, budget, schichten) - _reserve(name, ctx)) // pro_token)
    return None if passt >= ctx else int(passt)


def experten_vram(name: str) -> int | None:
    """Anteil der MoE-Experten an `gewichte_vram`."""
    return _kopf_werte(name)[3]


def gewichte_vram(name: str) -> int | None:
    """VRAM der Gewichte in der Engine (nicht die Dateigröße, s. `_gewichte_bytes`)."""
    return _kopf_werte(name)[2]


def _gewichte_bytes(gg, nur_experten: bool = False) -> int | None:
    """Gewichte, wie die Engine sie im VRAM ablegt (ggufengine.schichten.vram_bytes).
    `nur_experten`: nur die MoE-Experten (`*_exps`)."""
    try:
        from ggufengine import schichten
        return schichten.gewichte_bytes(gg, nur_experten)
    except Exception:
        return None


def _kv_bytes(gg) -> int | None:
    try:
        a = gg.architecture
        n = int(gg.require(f"{a}.block_count"))
        if a == "deepseek2":                      # MLA: je Schicht nur Latent + RoPE-Teil (als K und V)
            breite = int(gg.require(f"{a}.attention.kv_lora_rank")) + int(gg.require(f"{a}.rope.dimension_count"))
            return n * breite * 2 * 2
        kv = gg.get(f"{a}.attention.head_count_kv", gg.get(f"{a}.attention.head_count", 1))
        kv = [int(x) for x in kv] if isinstance(kv, list) else [int(kv)] * n       # je Schicht möglich
        d = int(gg.get(f"{a}.attention.key_length", 0))
        if not d:
            koepfe = gg.require(f"{a}.attention.head_count")
            d = int(gg.require(f"{a}.embedding_length")) // int(koepfe[0] if isinstance(koepfe, list) else koepfe)
        if a == "gemma4":
            fenster = gg.require(f"{a}.attention.sliding_window_pattern")
            eigene = n - int(gg.get(f"{a}.attention.shared_kv_layers", 0))
            schichten = [i for i in range(eigene) if not fenster[i]]
        elif a in ("qwen35", "qwen35moe", "qwen3next"):          # nur jede n-te Schicht mit Attention
            schritt = int(gg.get(f"{a}.full_attention_interval", 4))
            schichten = [i for i in range(n) if (i + 1) % schritt == 0]
        elif a == "lfm3":                                       # Fenster-Schichten: fester Ring
            fenster = gg.get(f"{a}.attention.sliding_window_pattern") or [False] * n
            schichten = [i for i in range(n) if not fenster[i]]
        else:
            schichten = range(n)
        return sum(kv[i] for i in schichten) * d * 2 * 2
    except Exception:
        return None


def denken() -> bool:
    """Alte Config `gguf_denken`; heute entscheidet die Denkweise der Persönlichkeit (denkweise.py)."""
    return bool(_config().get("gguf_denken", False))


VORGABE_DENK_BUDGET = 8192
# Denk-Budget je Stärke (/staerke); 0 = ohne Grenze
STAERKE_BUDGET = {"schnell": 1024, "low": 3072, "normal": VORGABE_DENK_BUDGET, "stark": 16384, "max": 0}


def denk_budget(staerke: str | None = None) -> int | None:
    """Höchstens so viele Denk-Token je Antwort, dann wird der Denkblock geschlossen und das
    Modell antwortet. Eine feste Config `gguf_denk_budget` geht vor, sonst die Stärke; 0 = ohne Grenze."""
    roh = _config().get("gguf_denk_budget")
    try:
        wert = int(roh) if roh is not None else STAERKE_BUDGET.get(staerke or "", VORGABE_DENK_BUDGET)
    except (TypeError, ValueError):
        wert = VORGABE_DENK_BUDGET
    return wert if wert > 0 else None


def _ist_mmproj(p: Path) -> bool:
    """Bild-/Audio-Teil: „mmproj“ irgendwo im Namen (mmproj-….gguf, …-BF16-mmproj.gguf)."""
    return "mmproj" in p.name.lower()


def _ist_beiwerk(p: Path) -> bool:
    """Keine Sprachmodell-Datei: Bild-Teil, Wichtigkeits-Matrix der Quantisierung (imatrix…gguf), MTP-Kopf
    (mtp-….gguf: als Hilfskopf über hilfskopf_datei), Hilfskopf (…assistant….gguf)."""
    name = p.name.lower()
    return _ist_mmproj(p) or "imatrix" in name or name.startswith("mtp-") or _ist_hilfsname(p)


_HILFSNAME = re.compile(r"[-_.]assistant[-_.]")


def _ist_hilfsname(p: Path) -> bool:
    return bool(_HILFSNAME.search(p.name.lower()))


def hilfskopf_datei(datei: Path) -> Path | None:
    """Hilfskopf (MTP-Assistent) zum Modell: eine GGUF mit „assistant“ im Namen oder „mtp-“ davor (im Modell-
    Ordner oder dessen Unterordner MTP) oder eine safetensors-Datei im Modell-Ordner oder einem Unterordner davon,
    die nach ihrem Inhalt ein Hilfskopf ist (GGUF: arch gemma4-assistant)."""
    from ggufengine.models.gemma4hilfe import ist_hilfskopf
    ordner = datei.parent
    kandidaten = sorted(p for p in [*ordner.glob("*.gguf"), *ordner.glob("MTP/*.gguf")]
                        if _ist_hilfsname(p) or p.name.lower().startswith("mtp-"))
    kandidaten += sorted(ordner.glob("*.safetensors")) + sorted(ordner.glob("*/*.safetensors"))
    return next((p for p in kandidaten if ist_hilfskopf(p)), None)


def _hilfskopf_anbinden(engine, datei: Path) -> None:
    """Liegt ein Hilfskopf beim Modell, schlägt er Tokens vor (das Modell prüft sie, die Antwort bleibt
    gleich). Abschalten: Config gguf_hilfskopf = false."""
    setzen = getattr(getattr(engine, "model", None), "hilfskopf_setzen", None)
    if setzen is None or _config().get("gguf_hilfskopf", True) is False:
        return
    pfad = hilfskopf_datei(datei)
    if pfad is None:
        return
    from ggufengine.models.common import GPU_SPERRE
    try:
        with GPU_SPERRE:
            setzen(str(pfad))
        _DBG.ereignis(f"Hilfskopf geladen: {pfad.name}")
    except Exception as e:
        _DBG.ereignis(f"Hilfskopf nicht nutzbar ({pfad.name}): {e}")


def _gguf_in(ordner: Path) -> Path | None:
    """Die Sprachmodell-Datei eines Modell-Ordners (Beiwerk wie mmproj ausgenommen)."""
    dateien = sorted(p for p in ordner.glob("*.gguf") if not _ist_beiwerk(p))
    return dateien[0] if dateien else None


def wurzeln() -> list[Path]:
    """Alle Orte mit Modellordnern: der neue zuerst, dann die früheren."""
    return list(dict.fromkeys([ORDNER, *ALTE_ORDNER]))


def _modellordner() -> list[Path]:
    """Unterordner aller Wurzeln; bei gleichem Namen gilt der erste Ort."""
    raus: dict[str, Path] = {}
    for w in wurzeln():
        if w.is_dir():
            for d in sorted(w.iterdir()):
                if d.is_dir():
                    raus.setdefault(d.name, d)
    return list(raus.values())


def familien() -> dict[str, dict[str, Path]]:
    """{Familie: {Mitglied: .gguf}} – Modellordner ohne eigene Modelldatei, deren Unterordner
    je ein Modell halten (eine Ebene tiefer wird nicht gesucht – dort liegt, was keine Chat-Modelle sind)."""
    raus = {}
    for d in _modellordner():
        if _gguf_in(d) is not None:
            continue
        mitglieder = {u.name: datei for u in sorted(d.iterdir()) if u.is_dir() and (datei := _gguf_in(u)) is not None}
        if mitglieder:
            raus[d.name] = mitglieder
    return raus


def _kopf(mitglieder: dict[str, Path]) -> Path:
    """Wer in einer Familie chattet: das erste Mitglied ohne Bild-/Audio-Teil (reines Sprachmodell),
    sonst das erste."""
    return next((p for p in mitglieder.values() if not any(_ist_mmproj(m) for m in p.parent.glob("*.gguf"))),
                next(iter(mitglieder.values())))


def modelle() -> dict[str, Path]:
    """{Name: .gguf} für alle Modellordner mit einer Modelldatei. Eine Familie erscheint
    als ganzes Team (ihr Name, gerechnet wird mit dem Kopf) und mit jedem Mitglied als „Familie-Mitglied“."""
    raus = {}
    for d in _modellordner():
        if (datei := _gguf_in(d)) is not None:
            raus[d.name] = datei
    for name, mitglieder in familien().items():
        raus.setdefault(name, _kopf(mitglieder))
        for m, datei in mitglieder.items():
            raus.setdefault(f"{name}-{m}", datei)
    return dict(sorted(raus.items(), key=lambda kv: kv[0].lower()))


def aktive_familie() -> str | None:
    """Die Familie, wenn das gewählte Chat-Modell (Config `model`) eine ist."""
    ref = str(_config().get("model") or "")
    if not ref.startswith(PROVIDER + ":"):
        return None
    name = ref.split(":", 1)[1]
    return name if name in familien() else None


def familien_augen(familie: str) -> tuple[Path, Path] | None:
    """(Modell, mmproj) des Mitglieds, das für die Familie Bilder ansieht: eine mmproj mit bekanntem
    Bild-Encoder, am liebsten ohne Audio-Teil (der reine Seher ist auf Bilder trainiert)."""
    kandidaten = []
    for datei in familien().get(familie, {}).values():
        for mm in sorted(p for p in datei.parent.glob("*.gguf") if _ist_mmproj(p)):
            if projektor_bekannt(mm):
                kandidaten.append((_projektor_info(mm)[1], datei, mm))
                break
    if not kandidaten:
        return None
    _, datei, mm = min(kandidaten, key=lambda k: k[0])
    return datei, mm


def _mmproj(name: str) -> Path | None:
    datei = modelle().get(name)
    if datei is None:
        return None
    treffer = sorted(p for p in datei.parent.glob("*.gguf") if _ist_mmproj(p))
    return treffer[0] if treffer else None


_mmproj_typ: dict = {}                                # (Datei, Änderungszeit) -> Projektor-Typ


def sieht(name: str) -> bool:
    """Kann das Modell Bilder ansehen? Nur mit einer mmproj, deren Bild-Encoder der
    Motor kennt (vision.ENCODERS, aus der Datei erkannt) – andere bleiben unbenutzt."""
    mm = _mmproj(name)
    return mm is not None and projektor_bekannt(mm)


def _projektor_info(mm: Path) -> tuple[str | None, bool]:
    """(Bild-Projektor-Typ, hat einen Audio-Teil) aus dem Kopf der mmproj, je Datei gemerkt."""
    schluessel = (str(mm), mm.stat().st_mtime)
    if schluessel not in _mmproj_typ:
        try:
            from ggufengine.gguf import GGUFFile
            from ggufengine.vision import projector_type
            gg = GGUFFile(str(mm))
            try:
                _mmproj_typ[schluessel] = (projector_type(gg), bool(gg.get("clip.has_audio_encoder")))
            finally:
                gg.close()
        except Exception:
            _mmproj_typ[schluessel] = (None, False)
    return _mmproj_typ[schluessel]


def projektor_bekannt(mm: Path) -> bool:
    """Kennt der Motor den Bild-Encoder dieser mmproj?"""
    from ggufengine.vision import ENCODERS
    return _projektor_info(mm)[0] in ENCODERS


def beschreibung(name: str) -> str:
    datei = modelle().get(name)
    if datei is None:
        return name
    if name in (fam := familien()):
        gb = sum(f.stat().st_size for d in fam[name].values() for f in d.parent.glob("*.gguf")) / 2**30
        augen = "  ·  👁 sieht Bilder" if familien_augen(name) else ""
        return (f"🧬 {name}  ·  Team: {' · '.join(fam[name])}  ·  {gb:.1f} GB, "
                f"geladen wird nur, wer gerade gebraucht wird{augen}")
    gb = datei.stat().st_size / 2**30
    sehen = "  ·  👁 sieht Bilder" if sieht(name) else ""
    return f"{name}  ·  {datei.name}  ·  {gb:.1f} GB{sehen}"


# ---------------------------------------------------------------------------
# Motor laden / behalten / entladen
# ---------------------------------------------------------------------------

def _torch_bereit() -> None:
    import extlibs
    zustand = extlibs.enable()
    if not zustand.get("aktiv"):
        raise RuntimeError("Für lokale Modelle fehlt torch: " + zustand.get("grund", "") +
                           " – /einrichten installiert es.")


RESERVE = int(1.5 * 2**30)
_rope_werte: dict = {}             # (Datei, Änderungszeit) -> Bytes je Position


def rope_bytes_pro_token(name: str) -> int:
    """Die RoPE-Tabellen (cos und sin, float32) liegen für den ganzen Kontext im VRAM – bei 1M Positionen
    bis zu einigen GB. Volle und Fenster-Schichten können eigene Tabellen haben."""
    datei = modelle().get(name)
    if datei is None:
        return 0
    try:
        schluessel = (str(datei), datei.stat().st_mtime)
    except Exception:                                # gesperrt, weg oder kein Pfad
        return 0
    if schluessel not in _rope_werte:
        wert = 0
        try:
            from ggufengine.gguf import GGUFFile
            gg = GGUFFile(str(datei), fremde_typen=True)
            try:
                a = gg.architecture
                for endung in ("", "_swa"):
                    dim = gg.get(f"{a}.rope.dimension_count{endung}") or gg.get(f"{a}.attention.key_length{endung}")
                    if not dim and not endung:
                        koepfe = gg.get(f"{a}.attention.head_count") or 1
                        dim = int(gg.get(f"{a}.embedding_length") or 0) // int(
                            koepfe[0] if isinstance(koepfe, list) else koepfe)
                    wert += int(dim or 0) * 4            # dim/2 Frequenzen × cos und sin × 4 Byte
            finally:
                gg.close()
        except Exception:
            wert = 0
        _rope_werte[schluessel] = wert
    return _rope_werte[schluessel]


def _reserve(name: str, ctx: int) -> int:
    """Fester Abstand zum vollen VRAM samt den RoPE-Tabellen für `ctx` Positionen."""
    return RESERVE + rope_bytes_pro_token(name) * ctx


def _frei_vram() -> int | None:
    try:
        import torch
        if not torch.cuda.is_available():
            return None
        # plus den Vorrat, den torch in diesem Prozess hält, aber nicht nutzt (z. B. nach Embeddings)
        return torch.cuda.mem_get_info()[0] + max(0, torch.cuda.memory_reserved() - torch.cuda.memory_allocated())
    except Exception:
        return None


def experten_budget(name: str, ctx: int, frei: int | None = None, bits: int = 16) -> int | None:
    """VRAM für MoE-Experten (None: alle im VRAM, 0: alle im RAM). `gguf_experten` in der Config:
    "vram", "ram" oder "auto" – passt das Modell samt Kontext nicht, bleiben so viele Experten im
    VRAM, wie neben den übrigen Gewichten, dem Kontext, dem Bild-Teil und der Reserve Platz haben."""
    modus = str(_config().get("gguf_experten", "auto")).lower()
    if modus == "vram":
        return None
    gesamt, experten = gewichte_vram(name), experten_vram(name)
    if not experten or gesamt is None:
        return None
    if modus == "ram":
        return 0
    frei = _frei_vram() if frei is None else frei
    if frei is None:
        return None
    kv = (kv_bytes_pro_token(name, bits) or 0) * ctx + _sehen_bytes(name)
    reserve = _reserve(name, ctx)
    if gesamt + kv + reserve <= frei:
        return None
    return max(0, frei - (gesamt - experten) - kv - reserve)


SCHICHTEN_MODI = ("auto", "vram", "ram")


def schichten_modus() -> str:
    """Wo die Schichten dichter Modelle liegen. Vorgabe "auto" (kein Menüpunkt): erst der
    eingestellte Kontext, was vom Modell daneben nicht in den Grafikspeicher passt, bleibt im RAM
    (die GPU holt es über PCIe, langsamer). Nur über die Config (`gguf_schichten`): "vram" – alles
    in der Grafikkarte, der Kontext wird kleiner; "ram" – alles Auslagerbare im RAM."""
    modus = str(_config().get("gguf_schichten", "auto")).lower()
    return modus if modus in SCHICHTEN_MODI else "auto"


def modell_ort(name: str) -> str:
    """Wo das geladene Modell liegt, in Worten (für /kontext)."""
    if _motor is None or _motor[0] != modelle().get(name):
        return "wird beim Laden automatisch verteilt"
    engine = _motor[2]
    plan = getattr(engine, "schichten_plan", None)
    lager = engine._lager() if hasattr(engine, "_lager") else []
    if lager:
        ort = (f"Experten-Lager – je Schicht {lager[0].plaetze} von {lager[0].n_exp} Experten in der Grafikkarte "
               "(die meistgebrauchten, lernt mit), der Rest im RAM")
    elif plan is None or not plan.ram:
        ort = "ganz in der Grafikkarte – schnell"
    else:
        ort = (f"Hybrid – {plan.ram_bytes / 2**30:.1f} GB im RAM, die Grafikkarte holt sie über PCIe "
               "(langsamer, dafür passt der ganze Kontext)")
    bits = getattr(engine, "kv_bits_wahl", 16)
    ort += f"  ·  Gesprächsspeicher {bits} Bit" + (" (Schlüssel 8, Werte 4)" if bits == 6 else "")
    if (kv := getattr(engine, "kv_im_vram", None)):
        ort += f", davon {kv // 1024}k in der Grafikkarte, der Rest im RAM"
    return ort


def _sehen_bytes(name: str) -> int:
    """Grafikspeicher des Bild-Übersetzers (mmproj), wenn das Modell sieht."""
    try:
        mm = _mmproj(name) if sieht(name) else None
        return mm.stat().st_size if mm is not None else 0
    except Exception:
        return 0


def schichten_budget(name: str, ctx: int, frei: int | None = None, bits: int = 16) -> int | None:
    """VRAM für die Gewichte eines dichten Modells (None: alle im VRAM, 0: alles Auslagerbare im
    RAM), siehe `schichten_modus`. MoE-Modelle haben das Experten-Budget."""
    modus = schichten_modus()
    if modus == "vram" or experten_vram(name) or modelle().get(name) is None:
        return None
    if modus == "ram":
        return 0
    gesamt = gewichte_vram(name)
    frei = _frei_vram() if frei is None else frei
    if gesamt is None or frei is None:
        return None
    kv = (kv_bytes_pro_token(name, bits) or 0) * ctx
    platz = frei - kv - _reserve(name, ctx) - _sehen_bytes(name)
    return None if gesamt <= platz else max(0, platz)


def schichten_plan(name: str, budget: int | None):
    """Plan der Engine für `budget` (ggufengine.schichten.Plan) oder None."""
    datei = modelle().get(name)
    if budget is None or datei is None:
        return None
    try:
        from ggufengine import schichten
        from ggufengine.gguf import GGUFFile
        gg = GGUFFile(str(datei))
        try:
            return schichten.planen(gg, budget)
        finally:
            gg.close()
    except Exception:
        return None


def _gewichte_im_vram(name: str, datei, budget: int | None, schichten: int | None) -> int:
    """Gewichte im VRAM samt Bild-Teil (mmproj), nach Experten- und Schichten-Budget."""
    gewichte = gewichte_vram(name) or datei.stat().st_size
    if budget is not None and (experten := experten_vram(name)):
        gewichte = gewichte - experten + min(experten, budget)
    if (plan := schichten_plan(name, schichten)) is not None:
        gewichte = min(gewichte, plan.vram_bytes)
    return gewichte + _sehen_bytes(name)


def passender_kontext(name: str, ctx: int, frei: int | None = None, budget: int | None = None,
                      schichten: int | None = None, bits: int = 16) -> int:
    """Größte Stufe bis `ctx`, deren Gesprächsspeicher neben dem Modell in den freien
    VRAM passt (Gewichte wie die Engine sie ablegt, Experten nur bis `budget`, Schichten nach
    `schichten_budget`, 1,5 GB Reserve). Ohne GPU-Angaben: `ctx`."""
    datei = modelle().get(name)
    pro_token = kv_bytes_pro_token(name, bits)
    frei = _frei_vram() if frei is None else frei
    if frei is None or datei is None or not pro_token:
        return ctx
    platz = frei - _gewichte_im_vram(name, datei, budget, schichten) - _reserve(name, ctx)
    if pro_token * ctx <= platz:
        return ctx
    stufen = [s for s in KONTEXT_STUFEN if s < ctx and pro_token * s <= platz]
    return stufen[-1] if stufen else min(ctx, 4096)


class Verteilung(NamedTuple):
    bits: int                    # Gesprächsspeicher 16, 8, 6 oder 4 Bit
    experten: int | None         # VRAM-Budget der MoE-Experten (None: alle im VRAM)
    schichten: int | None        # VRAM-Budget der Gewichte dichter Modelle (None: alle im VRAM)
    n_ctx: int
    kv_vram: int | None          # Positionen des Gesprächsspeichers im VRAM (None: alle)


def verteilen(name: str, ctx: int, frei: int | None = None) -> Verteilung:
    """Der Erkenner: die schnellste Verteilung, mit der der eingestellte Kontext ganz gilt.
    1. alles in der Grafikkarte, Gesprächsspeicher 16 Bit
    2. alles in der Grafikkarte, Gesprächsspeicher 8 Bit (halber Platz, kaum langsamer)
    3. alles in der Grafikkarte, Gesprächsspeicher 6, dann 4 Bit (41 % bzw. 28 %, abschaltbar: kv_stufen)
    4. kleinste Stufe, Experten oder Schichten so weit nötig im RAM (über PCIe, langsamer)
    5. reicht auch das nicht: ein Teil des Gesprächsspeichers im RAM (ohne CUDA-Graphen)"""
    frei = _frei_vram() if frei is None else frei
    stufen = kv_stufen()
    for bits in stufen:
        if passender_kontext(name, ctx, frei, bits=bits) >= ctx:
            return Verteilung(bits, None, None, ctx, None)
    b = stufen[-1]
    budget, schicht = experten_budget(name, ctx, frei, b), schichten_budget(name, ctx, frei, b)
    if passender_kontext(name, ctx, frei, budget, schicht, b) >= ctx:
        return Verteilung(b, budget, schicht, ctx, None)
    return Verteilung(b, budget, schicht, ctx, kv_gpu_token(name, ctx, frei, budget, schicht, b))


def antwort_reserve(n_ctx: int) -> int:
    """So viel Kontext bleibt für die Antwort frei (ein Sechstel, 2.048 bis 8.192 Token)."""
    return min(MAX_ANTWORT, max(2048, n_ctx // 6))


def wirksamer_kontext(name: str) -> int:
    """Kontext, mit dem das Modell wirklich läuft (nach der VRAM-Automatik)."""
    if _motor is not None and _motor[0] == modelle().get(name):
        return _motor[2].n_ctx
    return kontext(name)


EIGEN, LLAMACPP = "eigen", "llamacpp"
# Ladefehler des eigenen Motors, die llama.cpp abfangen kann: unbekannte Bauart, RoPE-Art oder Zahlenformat
# (ggml-Typ unbekannt oder bekannt, aber ohne eigenen Rechenweg). Datei- und Tokenizer-Fehler nicht – die Datei
# muss durch den eigenen GGUF-Leser (llamamotor öffnet sie mit fremde_typen).
_RESERVE_FEHLER = re.compile(r"architecture .* is not supported|unsupported rope\.scaling\.type|unknown ggml type"
                             r"|tensor type \S+ is not supported by this engine")


def motor_vorgabe() -> str:
    """Motor ohne eigene Wahl: der eigene. Mit einer AMD- oder Intel-Karte (kein CUDA) und eingerichtetem llama.cpp
    dieses, denn der eigene Motor rechnete dort nur auf der CPU."""
    import systemprofil
    profil = systemprofil.erkennen()
    karte = profil.haupt_gpu
    if profil.nvidia or karte is None or karte.integriert or karte.hersteller not in ("amd", "intel"):
        return EIGEN
    import llamareserve
    return LLAMACPP if llamareserve.bereit() else EIGEN


def motor_wahl(name: str) -> str:
    """Config `gguf_motor` {Modell: "eigen"|"llamacpp"}; ohne Eintrag `motor_vorgabe`."""
    wahl = _config().get("gguf_motor")
    eintrag = wahl.get(name) if isinstance(wahl, dict) else None
    return eintrag if eintrag in (EIGEN, LLAMACPP) else motor_vorgabe()


def motor_setzen(name: str, wahl: str) -> None:
    import config
    alt = _config().get("gguf_motor")
    neu = dict(alt) if isinstance(alt, dict) else {}
    if wahl == LLAMACPP or motor_vorgabe() != EIGEN:
        neu[name] = wahl
    else:
        neu.pop(name, None)
    config.update(gguf_motor=neu)


def ist_fremd(engine) -> bool:
    return bool(getattr(engine, "fremd", False))


def laeuft_ueber_reserve(name: str) -> bool:
    """Ist Modell `name` gerade über llama.cpp geladen?"""
    return _motor is not None and ist_fremd(_motor[2]) and _motor[0] == modelle().get(name)


def _fehler_melden(wo: str, exc: BaseException, fremd: bool) -> None:
    """Fehler ins Protokoll. Von llama.cpp (eigener Prozess) ohne debugbericht.fehler: dessen Prüfung auf
    CUDA-Speicherfehler sperrte sonst wegen eines Fehlertexts des Servers die CUDA-Sitzung von NemiCLI."""
    if fremd:
        _DBG.ereignis(f"{wo} (llama.cpp): {type(exc).__name__}: {exc}")
    else:
        _DBG.fehler(wo, exc)


LLAMA_KV = ("auto", "f16", "q8_0", "q4_0")


def llama_kv() -> str:
    """Gesprächsspeicher des llama-servers (`llama_kv`: auto, f16, q8_0, q4_0; Vorgabe auto – feste Regel
    aus Kontext und freiem Grafikspeicher, siehe llamareserve.kv_stufe)."""
    wert = str(_config().get("llama_kv", "auto")).lower()
    return wert if wert in LLAMA_KV else "auto"


def _schluessel(name: str) -> tuple:
    """Einstellungen, mit denen eine geladene Engine weiterverwendet werden kann."""
    wahl = motor_wahl(name)
    return (kontext(name), str(_config().get("gguf_experten", "auto")).lower(), schichten_modus(),
            wahl, llama_kv() if wahl == LLAMACPP else "")


def _reserve_kv(name: str, datei: Path, ctx: int, mindest: int) -> str:
    """KV-Typ für den llama-server: Gewichte etwa in Dateigröße samt Bildteil, dazu RESERVE."""
    import llamareserve
    frei = _frei_vram()
    try:
        platz = None if frei is None else frei - datei.stat().st_size - _sehen_bytes(name) - RESERVE
    except OSError:
        platz = None
    return llamareserve.kv_stufe(llama_kv(), kv_bytes_pro_token(name, 16), ctx, platz, mindest)


def _reserve_laden(name: str, datei: Path, ctx: int, abbruch=None, ablage: Path | None = None):
    """Das Modell über die festgenagelte llama.cpp-Reserve (llamamotor) laden; mit mmproj im Ordner sieht es.
    Kontext „max“ (nicht eingestellt): llama.cpp kürzt ihn selbst, bis Modell und Kontext in den Grafikspeicher
    passen (--fit), statt Schichten auf die CPU zu legen; ein eingestellter Kontext gilt genau.
    `abbruch()` True beendet das Warten beim Start (Mal-Pause eines anderen Prozesses, Serverstart).
    `ablage`: Kontext-Ordner des Modells (Slot speichern und laden)."""
    import llamamotor
    import llamareserve
    bildteil = _mmproj(name) if sieht(name) else None
    voll = kontext_einstellung() <= 0
    kv = _reserve_kv(name, datei, ctx, min(llamareserve.FIT_CTX, ctx))
    entwurf = None
    if _config().get("gguf_hilfskopf", True) is not False:
        kopf = hilfskopf_datei(datei)
        entwurf = kopf if kopf is not None and kopf.suffix.lower() == ".gguf" else None   # llama.cpp liest nur GGUF
    _DBG.motor_log()
    _DBG.ereignis(f"Modell laden über {llamamotor.LlamaCppEngine.motor_name}: {name} (Kontext "
                  f"{'max ' + str(ctx) if voll else ctx}, KV {kv}"
                  + (f", Bildteil {bildteil.name})" if bildteil else ")"))
    meldung = None
    try:
        engine = llamamotor.LlamaCppEngine(str(datei), n_ctx=0 if voll else ctx,
                                           bildteil=str(bildteil) if bildteil else None, kv=kv, n_ctx_max=ctx,
                                           abbruch=abbruch, melden=_hinweis_setzen,
                                           entwurf=str(entwurf) if entwurf else None,
                                           ablage=str(ablage) if ablage else None)
    except Exception as e:
        meldung = str(e) or type(e).__name__
    if meldung is not None:
        raise RuntimeError(meldung)
    server = getattr(engine, "server", None)
    _DBG.ereignis(f"Modell geladen über llama.cpp: {name} (Kontext {engine.n_ctx}, KV "
                  f"{getattr(server, 'kv_wirksam', 'f16')}"
                  + (", Rückfall auf f16 nach Flash-Attention-Fehler)" if getattr(server, "kv_rueckfall", False)
                     else ")"))
    if entwurf is not None:
        _DBG.ereignis(f"MTP-Hilfskopf {entwurf.name}: "
                      + ("aktiv" if getattr(server, "entwurf_wirksam", False)
                         else f"aus – {getattr(server, 'entwurf_grund', '') or 'unbekannt'}"))
    return engine


_hinweis = ""                                        # worauf ein Laden gerade wartet (für die Anzeige)


def _hinweis_setzen(text: str) -> None:
    global _hinweis
    _hinweis = text or ""


def lade_hinweis() -> str:
    """Worauf das laufende Laden wartet ("" = auf nichts)."""
    return _hinweis


def _esc() -> bool:
    """Not-Stopp (ESC/STOP) in der Runde, zu der dieser Faden gehört?"""
    try:
        import notstopp
        return notstopp.abbrechen()
    except Exception:
        return False


BILD_WARTEN = "🎨 Ein Bild entsteht gerade – das Sprachmodell lädt, sobald die Grafikkarte frei ist (ESC bricht ab)."


def _ist_geladen(name: str) -> bool:
    return _motor is not None and _motor[0] == modelle().get(name) and _motor[1] == _schluessel(name)


def motor(name: str):
    """Die geladene Engine für Modell `name` (lädt beim ersten Mal, ~10 s). Ein Ladevorgang zur Zeit:
    eine Antwort und das Vorbereiten im Hintergrund laden nie zwei Modelle nebeneinander. Während ein Bild
    entsteht (gpu_fuer_bild), wird nichts geladen: gewartet wird bis zum Ende des Bildes, ESC bricht ab."""
    while True:
        with _lade_lock:                             # gpu_fuer_bild zählt unter derselben Sperre
            if not _bild_tiefe or _ist_geladen(name):
                _hinweis_setzen("")
                return _motor_laden(name)
        _hinweis_setzen(BILD_WARTEN)
        while _bild_tiefe:
            if _esc():
                _hinweis_setzen("")
                raise MotorWeg(f"Laden von {name} abgebrochen – ein Bild entstand gerade")
            time.sleep(0.2)


def _motor_laden(name: str):
    global _motor, _zuletzt
    datei = modelle().get(name)
    if datei is None:
        raise RuntimeError(f"Kein Modell '{name}' in {ORDNER} (Ordner mit einer .gguf darin).")
    ctx = kontext(name)
    if _motor is not None and _motor[0] == datei and _motor[1] == _schluessel(name):
        return _motor[2]
    gpuzustand.sicherstellen()
    entladen("Modellwechsel")
    auftrag = _abbestellt
    _torch_bereit()
    ablage = _ablage_anlegen(name, datei)             # <Modell>_kontext neben der Modelldatei
    if motor_wahl(name) == LLAMACPP:
        _stimme_platz_machen()
        try:
            engine = _reserve_laden(name, datei, ctx, abbruch=lambda: _abbestellt != auftrag or _esc(),
                                    ablage=ablage)
        except RuntimeError:
            if _abbestellt != auftrag:
                raise MotorWeg(f"{name} wurde während des Ladens abgewählt") from None
            raise
        finally:
            _hinweis_setzen("")
        _motor = (datei, _schluessel(name), engine)
        if _abbestellt != auftrag:
            del engine
            entladen("während des Ladens abgewählt")
            raise MotorWeg(f"{name} wurde während des Ladens abgewählt")
        _zuletzt = time.monotonic()                  # frisch geladen: der Leerlauf zählt ab jetzt
        _leerlauf_starten()
        return engine
    from ggufengine import Engine
    frei = _frei_vram()
    v = verteilen(name, ctx, frei)
    if frei is not None and v != Verteilung(16, None, None, ctx, None):
        frei = _stimme_platz_machen() or frei     # die Stimme räumt, dann neu verteilen
        v = verteilen(name, ctx, frei)
    _DBG.motor_log()
    _DBG.ereignis(f"Modell laden: {name} (Kontext {v.n_ctx}, Gesprächsspeicher {v.bits} Bit, KV im VRAM "
                  f"{v.kv_vram}, frei {frei}, Experten-Budget {v.experten}, Schichten-Budget {v.schichten})")
    meldung = None
    try:
        engine = Engine(str(datei), n_ctx=v.n_ctx, verbose=False, kv_bits=v.bits,
                        experts_vram=v.experten, kv_gpu_tokens=v.kv_vram, weights_vram=v.schichten)
    except Exception as e:
        # Nur den Text behalten: der Traceback hielte die halb geladene Engine (Datei-Abbild, festgenagelter
        # Speicher, Tensoren) fest – unter Windows bliebe sogar die GGUF-Datei gesperrt.
        meldung, art = str(e) or type(e).__name__, type(e)
    if meldung is not None:
        _nach_fehlschlag_aufraeumen()
        if _RESERVE_FEHLER.search(meldung):
            import llamareserve
            if llamareserve.bereit():
                raise llamareserve.ReserveFrage(name, meldung)
            meldung += (f" – die Reserve llama.cpp {llamareserve.aktiv()} könnte es laden "
                        "(/llamacpp zeigt, wie man sie einrichtet)")
        raise (art if art in (RuntimeError, ValueError, MemoryError, OSError) else RuntimeError)(meldung)
    engine.kv_im_vram = v.kv_vram
    engine.kv_bits_wahl = v.bits
    _DBG.ereignis(f"Modell geladen: {name}")
    if sieht(name) and (mm := _mmproj(name)) is not None:
        try:
            engine.enable_vision(str(mm))
        except Exception:
            engine.vision = None                  # Modell ohne Bildeingang: nur Text
    _hilfskopf_anbinden(engine, datei)
    if experten_laden(name, engine):
        _DBG.ereignis("Experten-Lager: Zählung vom letzten Mal übernommen")
    _motor = (datei, _schluessel(name), engine)
    if _abbestellt != auftrag:                       # während des Ladens abgewählt: gleich wieder frei
        del engine
        entladen("während des Ladens abgewählt")
        raise MotorWeg(f"{name} wurde während des Ladens abgewählt")
    _zuletzt = time.monotonic()                      # frisch geladen: der Leerlauf zählt ab jetzt
    _leerlauf_starten()
    _lora_abgleich(engine, datei)
    return engine


_ERGEBNIS = "Ergebnis von '"                 # Werkzeug-Ergebnisse stehen als Nachricht der Rolle user im Verlauf


def _letzte_frage(nachrichten) -> str:
    """Die letzte Nachricht des Nutzers – Werkzeug-Ergebnisse zählen nicht (sonst wechselte das Thema mitten
    in einer Aufgabe)."""
    for m in reversed(nachrichten or []):
        rolle = m.get("role") if isinstance(m, dict) else getattr(m, "role", None)
        if rolle != "user":
            continue
        c = m.get("content") if isinstance(m, dict) else getattr(m, "content", "")
        if isinstance(c, str) and not c.lstrip().startswith(_ERGEBNIS):
            return c
    return ""


def _lora_abgleich(engine, datei, nachrichten=None) -> None:
    """Der LoRA-Motor klinkt das passende LoRA an (Coding-Assistent: Coding-LoRA, sonst das Lern-LoRA zum
    Thema der letzten Frage) oder ab."""
    if ist_fremd(engine):
        return
    try:
        from loramotor import adapter
        if adapter.abgleich(engine, datei, _letzte_frage(nachrichten)):
            _DBG.ereignis(f"LoRA: {getattr(engine, '_nemicli_lora_soll', '') or 'abgeklinkt'}")
    except Exception as exc:
        _DBG.ereignis(f"LoRA-Abgleich fehlgeschlagen: {exc}")


def _stimme_platz_machen() -> int | None:
    """Passt das Modell mit dem eingestellten Kontext nicht neben Stimme und Gehör, räumen sie die GPU
    (sie laden beim nächsten Gebrauch neu). Gibt den neuen freien VRAM zurück."""
    import sys
    h = sys.modules.get("gehoer")
    try:
        geraeumt = h is not None and h.gpu_freigeben()
    except Exception:
        geraeumt = False
    st = sys.modules.get("stimme")
    if st is None or getattr(st, "_modell", None) is None:
        return _frei_vram() if geraeumt else None
    try:
        st.gpu_freigeben()
    except Exception:
        return None
    return _frei_vram()


def geladen() -> bool:
    return _motor is not None


class MotorWeg(RuntimeError):
    """Das Modell wurde inzwischen entladen (oder wird es gerade) – die Arbeit hört still auf."""


# Leihe (wie Ollamas refCount): wer mit dem Modell rechnet, leiht es sich; entladen() nimmt keine neuen Leihen
# mehr an, gibt das Stopp-Signal und wartet, bis alle zurück sind.
_leih = threading.Condition()
_leihen = 0
_entladen_laeuft = False
_zuletzt = time.monotonic()                          # letzte Leihe (fürs Entladen im Leerlauf)
_runden = 0                                          # laufende Runden: zwischen zwei Leihen kein Leerlauf
LEIHE_WARTEN_S = 5.0                                 # so lange wartet entladen() auf laufende Arbeit
FADEN_WARTEN_S = 5.0                                 # so lange wartet eine abgebrochene Antwort auf ihren Faden
LEERLAUF_PRUEFEN_S = 30.0


def _nach_fehlschlag_aufraeumen() -> None:
    """Nach einem gescheiterten Laden: Reste einsammeln, festgenagelten Speicher und CUDA-Zwischenspeicher frei."""
    import gc
    gc.collect()
    try:
        import gpuzustand
        if gpuzustand.kaputt():
            return
    except Exception:
        pass
    try:
        import torch
        from ggufengine.models.common import release_pinned_memory
        release_pinned_memory()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


OOM_MELDUNG = "Kontext voll für den Grafikspeicher – /kontext senken oder /compact"


def ist_oom(exc: BaseException) -> bool:
    """torch.OutOfMemoryError (Grafikspeicher voll), ohne torch dafür zu laden."""
    import sys
    torch = sys.modules.get("torch")
    art = getattr(torch, "OutOfMemoryError", None) or getattr(getattr(torch, "cuda", None), "OutOfMemoryError", None)
    return isinstance(art, type) and isinstance(exc, art)


def am_limit(engine, max_tokens: int) -> bool:
    """Endete die letzte Erzeugung an der Längengrenze (`max_tokens`) oder am Kontextende statt mit dem
    Stopp-Token des Modells?"""
    ids, pos, n_ctx = (getattr(engine, a, None) for a in ("last_ids", "_pos", "n_ctx"))
    if isinstance(ids, list) and len(ids) >= max_tokens:
        return True
    return isinstance(pos, int) and isinstance(n_ctx, int) and n_ctx > 0 and pos >= n_ctx - 1


def _nach_oom(engine) -> None:
    """Nach vollem Grafikspeicher mitten in einer Rechnung: Zwischenspeicher frei, Gesprächsstand der Engine
    verwerfen (der KV-Cache ist halb beschrieben; die nächste Antwort liest neu ein)."""
    try:
        if gpuzustand.kaputt() or ist_fremd(engine) or getattr(engine, "geleert", False):
            return
        with _lock:
            if hasattr(engine, "reset"):
                engine.reset()
            if hasattr(engine, "_release_scratch"):
                engine._release_scratch()
    except Exception as exc:
        _DBG.fehler("Nach vollem Grafikspeicher aufräumen", exc)


@contextlib.contextmanager
def geliehen(engine):
    """`with geliehen(engine):` – rechnen mit dem geladenen Modell. MotorWeg, wenn es nicht mehr das geladene
    ist oder gerade entladen wird."""
    global _leihen, _zuletzt
    with _leih:
        if _entladen_laeuft or _motor is None or _motor[2] is not engine:
            raise MotorWeg("Modell inzwischen entladen")
        _leihen += 1
        _zuletzt = time.monotonic()
    try:
        yield engine
    finally:
        with _leih:
            _leihen -= 1
            _zuletzt = time.monotonic()
            _leih.notify_all()


def _noch_geladen(engine) -> bool:
    """Unter `_lock`: Ist `engine` noch das geladene Modell? entladen() wartet auf Leihen nur LEIHE_WARTEN_S –
    wer mit seiner Leihe länger auf die Sperre wartete, bekommt sie womöglich erst nach dem Leeren."""
    return _motor is not None and _motor[2] is engine


@contextlib.contextmanager
def _geliehen_gesperrt(engine):
    """Geliehen und unter `_lock`; MotorWeg, wenn das Modell beim Warten auf die Sperre entladen wurde."""
    with geliehen(engine), _lock:
        if not _noch_geladen(engine):
            raise MotorWeg("Modell inzwischen entladen")
        yield engine


@contextlib.contextmanager
def versucht_geliehen(engine):
    """Wie geliehen(), ohne Ausnahme: liefert False, wenn das Modell nicht mehr das geladene ist."""
    try:
        leihe = geliehen(engine)
        leihe.__enter__()
    except MotorWeg:
        yield False
        return
    try:
        yield True
    finally:
        leihe.__exit__(None, None, None)


@contextlib.contextmanager
def runde():
    """Eine Runde (Antwort mit Werkzeugen) läuft: das Modell wird in der Zeit nicht wegen Leerlaufs entladen."""
    global _runden
    with _ZAEHLER_SPERRE:
        _runden += 1
    try:
        yield
    finally:
        with _ZAEHLER_SPERRE:
            _runden -= 1


def _belegt() -> int:
    try:
        import torch
        return torch.cuda.memory_allocated() if torch.cuda.is_available() else 0
    except Exception:
        return 0


def entladen(grund: str = "") -> None:
    """Gibt VRAM und RAM des Sprachmodells frei (Modellwechsel, Leerlauf), samt Bildbeschreiber – wie Ollama:
    keine neuen Leihen, laufende Arbeit hört auf (Stopp-Signal); auf offene Leihen wird höchstens LEIHE_WARTEN_S
    gewartet, auf eine laufende Rechnung unter `_lock` immer (Leeren mitten in einer Rechnung ist unsicher).
    Dann wird die Engine geleert. Ihr Speicher ist damit frei, auch wenn noch irgendwo jemand sie hält."""
    global _motor, _entladen_laeuft, _abbestellt
    _abbestellt += 1                                 # auch ohne geladenes Modell: ein laufendes Laden behält es nicht
    # Freigeben in einer unbrauchbaren CUDA-Sitzung kann abstürzen – nicht bei llama.cpp: dessen Server ist ein
    # eigener Prozess, ihn zu beenden berührt die CUDA-Sitzung von NemiCLI nicht.
    kaputt = gpuzustand.kaputt()
    if kaputt and (_motor is None or not ist_fremd(_motor[2])):
        if _motor is not None:
            _DBG.ereignis(f"Entladen übersprungen{' (' + grund + ')' if grund else ''}: CUDA-Sitzung unbrauchbar")
        return
    if not kaputt:
        try:
            import bildbeschreiber
            bildbeschreiber.entladen()
        except Exception:
            pass
    if _motor is None:
        return
    t0, vorher = time.monotonic(), 0 if kaputt else _belegt()
    with _leih:
        _entladen_laeuft = True
    _stopp.set()                                     # Doppelpuffer und Hintergrund-Arbeit hören auf
    try:
        with _leih:
            _leih.wait_for(lambda: _leihen == 0, timeout=LEIHE_WARTEN_S)
            offen = _leihen
        with _lock:
            if _motor is None:
                return
            datei, _, engine = _motor
            _motor = None
            try:
                experten_speichern(Path(datei).parent.name, engine)
            except Exception:                        # nur ein Vorteil fürs nächste Laden
                pass
            _ablegen(datei, engine, grund or "entladen")   # Gespräch in den Kontext-Ordner (fängt selbst ab)
            try:
                engine.leeren()
            except Exception as exc:
                _fehler_melden("Entladen: leeren", exc, ist_fremd(engine))
            gg = getattr(engine, "gg", None)
            bild_gg = getattr(getattr(engine, "vision", None), "gg", None)
            del engine
            import gc
            gc.collect()                             # erst ohne die Tensoren lässt sich die Datei schließen
            for datei_gg, was in ((gg, "Modelldatei"), (bild_gg, "Bildteil")):
                try:
                    if datei_gg is not None:
                        datei_gg.close()
                except Exception as exc:             # noch eine Sicht auf die Datei: sie bleibt offen
                    _DBG.fehler(f"Entladen: {was} schließen", exc)
    finally:
        _stopp.clear()
        with _leih:
            _entladen_laeuft = False
    if kaputt:
        _DBG.ereignis(f"llama.cpp entladen{' (' + grund + ')' if grund else ''} – CUDA-Sitzung von NemiCLI unbrauchbar")
        return
    try:
        import gc
        import torch
        gc.collect()
        torch.cuda.empty_cache()
        from ggufengine.models.common import release_pinned_memory
        release_pinned_memory()                      # Experten im RAM, ausgelagerte Gewichte
    except Exception:
        pass
    frei = max(0, vorher - _belegt())
    text = f"Modell entladen{' (' + grund + ')' if grund else ''}: {frei / 2**30:.1f} GB zurück in " \
           f"{time.monotonic() - t0:.1f} s"
    if offen:
        text += f" – {offen} Arbeit(en) hörten nach {LEIHE_WARTEN_S:.0f} s nicht auf, trotzdem geleert"
        try:
            import fehlerwaechter
            fehlerwaechter.befund("entladen", f"{offen} Arbeit(en) hörten beim Entladen nicht auf das Stopp-Signal")
        except Exception:
            pass
    _DBG.ereignis(text)


def leerlauf_minuten() -> int:
    """Config `gguf_leerlauf_min`: so viele Minuten ohne Arbeit, dann wird das Modell entladen (0 = nie)."""
    try:
        return max(0, min(1440, int(_config().get("gguf_leerlauf_min", 0) or 0)))
    except (TypeError, ValueError):
        return 0


def leerlauf_pruefen() -> bool:
    """Einmal nachsehen: Modell geladen, niemand rechnet, keine Runde, kein Bild, lange genug still? Dann
    entladen. True, wenn entladen wurde."""
    minuten = leerlauf_minuten()
    if not minuten or _motor is None or _leihen or _runden or _bild_tiefe:
        return False
    if time.monotonic() - _zuletzt < minuten * 60:
        return False
    entladen(f"{minuten} Min. ohne Arbeit")
    return True


_leerlauf_faden: threading.Thread | None = None


def _leerlauf_starten() -> None:
    global _leerlauf_faden
    if _leerlauf_faden is not None and _leerlauf_faden.is_alive():
        return

    def lauf():
        while True:
            time.sleep(LEERLAUF_PRUEFEN_S)
            try:
                leerlauf_pruefen()
            except Exception as exc:
                _DBG.fehler("Leerlauf-Entladen", exc)
    _leerlauf_faden = threading.Thread(target=lauf, daemon=True, name="gguf-leerlauf")
    _leerlauf_faden.start()


_bild_tiefe = 0
_ZAEHLER_SPERRE = threading.Lock()
_ausgelagert = None                                  # die Engine, die das laufende Bild in den RAM gelegt hat


def _bild_beginnt() -> None:
    """Erstes Bild (unter `_lade_lock`): Embedding-Modell räumt die GPU, das Sprachmodell geht in den RAM."""
    global _ausgelagert
    try:
        import memory
        memory.gpu_freigeben()
    except Exception:
        pass
    if (nt := sys.modules.get("neutrino")) is not None:
        nt.bild_beginnt()                            # eigener Prozess: endet, startet mit der nächsten Frage neu
    engine = _motor[2] if _motor is not None else None
    if engine is None:
        return
    with versucht_geliehen(engine) as da, _lock:
        if da := da and _noch_geladen(engine):
            _ausgelagert = engine
            if ist_fremd(engine) and _motor is not None:     # der Server endet fürs Bild: sein Cache auch
                _ablegen(_motor[0], engine, "Bild")
            engine.offload()
    if da:
        _DBG.ereignis("Sprachmodell für das Bild in den RAM")


def _bild_endet() -> None:
    """Letztes Bild zu Ende (unter `_lade_lock`, Zähler noch nicht herunter): das Sprachmodell zurück auf die
    GPU. Ist es inzwischen entladen, endet bei llama.cpp nur noch die Mal-Pause für andere Prozesse."""
    global _ausgelagert
    engine, _ausgelagert = _ausgelagert, None
    if engine is None:
        return
    with versucht_geliehen(engine) as da, _lock:
        if da := da and _noch_geladen(engine):
            engine.restore()
    if da:
        _DBG.ereignis("Sprachmodell zurück auf die GPU")
    elif ist_fremd(engine):
        engine.restore()                             # entladen: nur den Pause-Zettel räumen, kein Start


@contextlib.contextmanager
def gpu_fuer_bild():
    """Beim Bildermalen: Sprachmodell in den RAM, Bildmodell hat die GPU allein,
    danach zurück auf die GPU. Ein Embedding-Modell auf der GPU wird entladen.
    Verschachtelt oder gleichzeitig (Bildserie und Chat-Bild) zählt nur der äußerste Aufruf. Das Bild zählt
    auch ohne geladenes Sprachmodell: solange lädt motor() nichts nach. Beginn und Ende laufen unter
    `_lade_lock` – ein laufendes Laden endet erst, und Zurückholen und Auslagern überholen sich nicht."""
    global _bild_tiefe
    gpuzustand.sicherstellen()
    with _lade_lock:
        with _ZAEHLER_SPERRE:
            _bild_tiefe += 1
            erster = _bild_tiefe == 1
        try:
            if erster:
                _bild_beginnt()
        except BaseException:
            _bild_herunterzaehlen()
            raise
    try:
        yield
    finally:
        with _lade_lock:
            _bild_herunterzaehlen()


@contextlib.contextmanager
def _rechnen(engine, abbruch=None, hintergrund: bool = False):
    """`with _rechnen(engine):` – geliehen und unter `_lock`, erst wenn kein Bild mehr entsteht. Geprüft wird
    vor und nach dem Erhalt der Sperre (ein Bild kann sie dazwischen genommen haben); dann Sperre lösen und
    weiter warten. `abbruch()` True beendet das Warten (der Block prüft selbst, ob er rechnet); im
    `hintergrund` gibt es statt zu warten einen Fehler."""
    def ab() -> bool:
        return abbruch is not None and abbruch()
    while True:
        while _bild_tiefe and not ab():              # das Bildmodell hat die GPU allein
            if hintergrund:
                raise RuntimeError("Ein Bild entsteht gerade")
            time.sleep(0.2)
        with _geliehen_gesperrt(engine):
            if _bild_tiefe and not ab():
                continue                             # Bild kam zwischen Prüfung und Sperre: Sperre lösen, warten
            if not _bild_tiefe and getattr(engine, "offloaded", False):
                engine.restore()                     # Zurückholen nach dem Bild war gescheitert: jetzt nachholen
            yield engine
            return


def _bild_herunterzaehlen() -> None:
    """Unter `_lade_lock`: der Letzte holt das Sprachmodell zurück, erst dann sinkt der Zähler (bis dahin
    wartet jede Rechnung)."""
    global _bild_tiefe
    try:
        if _bild_tiefe == 1:
            _bild_endet()
    finally:
        with _ZAEHLER_SPERRE:
            _bild_tiefe -= 1


# ---------------------------------------------------------------------------
# Denktext abtrennen (Gemma 4: <|channel>thought … <channel|>)
# ---------------------------------------------------------------------------

class _Denktrenner:
    """Trennt Denktext von der Antwort: Gemma `<|channel>thought…<channel|>`,
    K2 `<ifm|think>…</ifm|think>`, gpt-oss Kanal `analysis` bis zum Beginn von `final`,
    Mistral `[THINK]…[/THINK]`, sonst `<think>…</think>`. `offen`: der Prompt hat den Denkblock schon geöffnet, die
    Antwort beginnt darin."""
    AUF, ZU = "<|channel>", "<channel|>"

    KANAL = "thought"
    weg: tuple = ()                                  # Marken, die in der Ausgabe nur entfernt werden

    def __init__(self, format: str = "gemma4", offen: bool = False):
        if format == "k2":
            self.AUF, self.ZU, self.KANAL = "<ifm|think>", "</ifm|think>", ""
        elif format == "harmony":
            from ggufengine.chat import HARMONY_FINAL
            from ggufengine.tokenizer import StreamDecoder
            self.AUF, self.ZU, self.KANAL = "<|channel|>analysis<|message|>", HARMONY_FINAL, ""
            self.weg = StreamDecoder.HARMONY         # übrige Kanalwechsel (z. B. commentary)
        elif format.startswith("mistral"):                  # Magistral / Ministral 3 Reasoning
            self.AUF, self.ZU, self.KANAL = "[THINK]", "[/THINK]", ""
        elif format == "seed_oss":
            self.AUF, self.ZU, self.KANAL = "<seed:think>", "</seed:think>", ""
        elif format == "inkling":                           # Inkling 2: jede Antwort beginnt mit <|content_text|>
            self.AUF, self.ZU, self.KANAL = "<|content_thinking|>", "<|content_text|>", ""
            self.weg = ("<|content_text|>",)
        elif format != "gemma4":
            self.AUF, self.ZU, self.KANAL = "<think>", "</think>", ""
        self.denkt = offen
        self.anfang = False
        self.rest = ""
        self.kopf = ""                               # Anfang des Denkkanals, bis der Name klar ist

    def __call__(self, stueck: str) -> list[tuple[str, str]]:
        raus: list[tuple[str, str]] = []
        text = self.rest + stueck
        self.rest = ""
        while text:
            marke = self.ZU if self.denkt else self.AUF
            i = text.find(marke)
            if i < 0:
                # eine angefangene Marke am Ende zurückhalten
                for n in range(min(len(marke) - 1, len(text)), 0, -1):
                    if marke.startswith(text[-n:]):
                        self.rest, text = text[-n:], text[:-n]
                        break
                self._raus(raus, text)
                break
            self._raus(raus, text[:i])
            if self.denkt and self.kopf and (kopf := self._kopf_fertig()):
                raus.append(("thinking", kopf))
            text = text[i + len(marke):]
            self.denkt = not self.denkt
            self.anfang = self.denkt
        return raus

    def _ohne_marken(self, text: str) -> str:
        for marke in self.weg:
            text = text.replace(marke, "")
        return text

    def _raus(self, raus, text):
        text = self._ohne_marken(text)
        if not text:
            return
        if self.denkt and self.anfang:               # Kanalname "thought" am Anfang
            self.kopf += text
            kopf = self.kopf.lstrip()
            if len(kopf) <= len(self.KANAL) and self.KANAL.startswith(kopf):
                return                               # noch unklar: weiter sammeln
            text = self._kopf_fertig()
            if not text:
                return
        raus.append(("thinking" if self.denkt else "text", text))

    def _kopf_fertig(self) -> str:
        kopf, self.kopf = self.kopf.lstrip(), ""
        self.anfang = False
        if kopf.startswith(self.KANAL):
            kopf = kopf[len(self.KANAL):]
        return kopf.lstrip("\n")

    def ende(self) -> list[tuple[str, str]]:
        raus = []
        if self.kopf:
            kopf = self._kopf_fertig()
            if kopf:
                raus.append(("thinking", kopf))
        rest, self.rest = self._ohne_marken(self.rest), ""
        if rest:
            raus.append(("thinking" if self.denkt else "text", rest))
        return raus


class _Kettentrenner:
    """Erst die eigenen Denk-Marken des Modells, im Antworttext danach <think>…</think> (Denkwerk:
    erbetenes Nachdenken bei Modellen, deren eigene Marken anders heißen)."""

    def __init__(self, erster: _Denktrenner):
        self.erster, self.zweiter = erster, _Denktrenner("plain")

    def _weiter(self, teile) -> list[tuple[str, str]]:
        raus: list[tuple[str, str]] = []
        for art, text in teile:
            raus += [(art, text)] if art == "thinking" else self.zweiter(text)
        return raus

    def __call__(self, stueck: str) -> list[tuple[str, str]]:
        return self._weiter(self.erster(stueck))

    def ende(self) -> list[tuple[str, str]]:
        return self._weiter(self.erster.ende()) + self.zweiter.ende()


def _trenner(engine, denkt: bool):
    """Trenner für eine Antwort mit (`denkt`) oder ohne eigenes Nachdenken. Das Chat-Format selbst bleibt
    unberührt – `thinking` setzt _erzeugen unter `_lock`; hier wird nur eine Kopie befragt."""
    import copy
    fmt = copy.copy(engine.chat_format)
    fmt.thinking = denkt
    eigen = _Denktrenner(fmt.fmt, offen=fmt.opens_thinking)
    return eigen if eigen.AUF == "<think>" else _Kettentrenner(eigen)


def _ist_ergebnis(inhalt) -> bool:
    """Werkzeug-Ergebnisse, die NemiCLI als Nutzernachricht zurückschickt (keine echte Nachricht)."""
    return isinstance(inhalt, str) and inhalt.startswith("Ergebnis von '")


# ---------------------------------------------------------------------------
# Backend
# ---------------------------------------------------------------------------

class _Zusatz:
    """Daten je Nachricht: erzeugte Token, gesendeter Text (mit Gedächtnis/Anleitung),
    Bild-Embeddings. Zugeordnet über die Nachricht selbst (Objekt-Identität), nicht über
    ihren Text – zwei gleiche Texte (z. B. zweimal nur ein Bild abgelegt) bleiben getrennt."""

    def __init__(self):
        self._eintraege: list = []                   # [(nachricht, daten)]

    def von(self, nachricht: dict) -> dict:
        for m, d in self._eintraege:
            if m is nachricht:
                return d
        d: dict = {}
        self._eintraege.append((nachricht, d))
        return d

    def get(self, nachricht: dict, schluessel: str, standard=None):
        for m, d in self._eintraege:
            if m is nachricht:
                return d.get(schluessel, standard)
        return standard

    def aufraeumen(self, verlauf: list) -> None:
        """Einträge von Nachrichten, die nicht mehr im Verlauf stehen, freigeben."""
        self._eintraege = [(m, d) for m, d in self._eintraege if any(m is v for v in verlauf)]

    def clear(self) -> None:
        self._eintraege.clear()


_KEINE_RUNDE = object()


class GgufChat:
    """Backend wie cloud.CloudChat: messages, reset, stream, ask_once, ask_messages."""

    def __init__(self, name: str):
        self.name = name
        self.model = f"{PROVIDER}:{name}"
        self.messages: list[dict] = []
        self.strength = None
        self._zusatz = _Zusatz()                     # je Nachricht: ids, gesendet, bilder
        self.stand = ""                              # Zusammenfassung des ausgelagerten Teils
        self._puffer: asyncio.Task | None = None    # laufendes Hintergrund-Aufräumen / Vorlesen
        self._puffer_hinweis = ""
        self._puffer_system = ""                     # Anleitung der letzten Antwort (fürs Vorlesen)
        self._kompakt_text = ""                      # Bilanz des letzten Aufräumens (/compact)
        self._platz_cache: tuple = (None, (0, 0))
        self.denk_hinweis = ""                       # Denkwerk: nur mit der nächsten gesendeten Nachricht
        self.rollen_anker = ""                       # Ich-Form/Sprechweise: ebenso, getrennt vom Denk-Hinweis
        self.denk_runde = _KEINE_RUNDE               # neue Nutzer-Runde (main): Denkwerk-Einschätzung, einmal abgeholt
        self._denkt_jetzt = False                    # eigenes Nachdenken in dieser Runde (denkweise.nativ)
        self._anleitung: str | None = None           # Anleitung dieses Gesprächs, bleibt fest (_anleitung_fest)
        self._anleitung_chat = None
        self._nachtrag_zuletzt = ""                  # zuletzt mitgeschickter Nachtrag zur Anleitung
        self.chat_kennung = _aktueller_chat          # wessen Gespräch (Kontext-Ordner); die Kugel hat ein eigenes

    @property
    def denkt_selbst(self) -> bool:
        """Eigenes Nachdenken des Modells ist in dieser Runde eingeschaltet."""
        return self._denkt_jetzt

    def _denken_vorgabe(self, engine) -> bool:
        import denkweise
        return denkweise.vorgabe(engine.chat_format)

    async def schliessen(self, warten_s: float = 5.0) -> None:
        """Modellwechsel: die Hintergrund-Arbeit (Doppelpuffer: Vorlesen, Zusammenfassen) anhalten – sie hält das
        Modell sonst fest, und entladen() gäbe den Grafikspeicher nicht frei. Erst das Stopp-Signal (ihr Faden
        hört nur darauf), dann abbrechen; höchstens `warten_s` warten, danach geht der Wechsel trotzdem weiter
        (entladen() räumt nach). Das Signal gilt nur fürs Warten: scheitert der Wechsel, arbeitet der Puffer weiter."""
        puffer, self._puffer = self._puffer, None
        if puffer is None or puffer.done():
            return
        _stopp.set()
        try:
            puffer.cancel()
            await asyncio.wait({puffer}, timeout=warten_s)
        finally:
            _stopp.clear()

    def reset(self) -> None:
        self.messages = []
        self._zusatz.clear()
        self.stand = ""
        if self._puffer is not None and not self._puffer.done():
            self._puffer.cancel()
        self._puffer, self._puffer_hinweis, self._puffer_system = None, "", ""
        self._anleitung, self._anleitung_chat, self._nachtrag_zuletzt = None, None, ""

    # -- intern ---------------------------------------------------------------
    def _anleitung_neu(self, system: str) -> None:
        """Das Gespräch wird ohnehin ganz neu gelesen (/compact, Vorbereiten): ab jetzt gilt diese Anleitung."""
        self._anleitung, self._anleitung_chat, self._nachtrag_zuletzt = system, self.chat_kennung(), ""

    def _anleitung_beginn(self, engine, system: str) -> str:
        """Die feste Anleitung dieses Gesprächs; beim ersten Mal (oder nach einem Chat-Wechsel) die des abgelegten
        Gesprächs, sonst `system`."""
        chat = self.chat_kennung()
        if self._anleitung is None or self._anleitung_chat != chat:
            alt = ablage_anleitung(self.name, engine, chat)
            # nur, wenn sie zu diesem Gespräch passt – weicht sie stark ab, gilt die neue
            self._anleitung = alt if alt and _abweichung(alt, system) <= NACHTRAG_MAX else system
            self._anleitung_chat, self._nachtrag_zuletzt = chat, ""
        return self._anleitung

    def _anleitung_fest(self, engine, system: str) -> tuple[str, str]:
        """Die Anleitung bleibt im ganzen Gespräch dieselbe – sonst liest das Modell nach jeder Änderung (Hinweis,
        Hintergrund-Aufgabe, Todo …) das ganze Gespräch dahinter neu, und kein Cache passt mehr. Was sich seither
        geändert hat, geht als Nachtrag mit dieser Nachricht; nach einem Neustart gilt die Anleitung des abgelegten
        Gesprächs. Ist der Nachtrag zu groß, gilt einmal die neue Anleitung. (Anleitung, Nachtrag oder "")."""
        nachtrag, abschnitte = anleitung_nachtrag(self._anleitung_beginn(engine, system), system)
        if len(nachtrag) > NACHTRAG_MAX:
            _DBG.ereignis(f"Anleitung: {len(abschnitte)} Abschnitte geändert – wird einmal ganz neu gelesen",
                          speicher=False)
            self._anleitung, nachtrag, self._nachtrag_zuletzt = system, "", ""
        if nachtrag == self._nachtrag_zuletzt:
            return self._anleitung, ""
        if abschnitte:
            _DBG.ereignis("Anleitung geändert, geht als Nachtrag mit: " + ", ".join(abschnitte), speicher=False)
        vorher, self._nachtrag_zuletzt = self._nachtrag_zuletzt, nachtrag
        return self._anleitung, nachtrag or (NACHTRAG_WIEDER if vorher else "")

    def _anleitungen_fuer(self, user_text: str) -> str:
        """Anleitungen, die zu dieser Nachricht passen und im Verlauf noch fehlen (gespraechsstand)."""
        return GS.anleitungen_fuer(user_text, [self._zusatz.get(m, "gesendet", "") for m in self.messages
                                               if m.get("role") == "user"])

    @staticmethod
    def _letzte_echte(verlauf: list[dict]) -> int:
        return max((i for i, m in enumerate(verlauf) if m.get("role") == "user"
                    and not _ist_ergebnis(m.get("content"))), default=-1)

    def _nachrichten(self, system: str, verlauf: list[dict], denk_weg: bool = False, stand: bool = False,
                     dialekt=None, getrennt: bool = False):
        """Verlauf für die Engine. Antworten tragen ihre erzeugten Token (samt Denktext).
        `denk_weg` (Vorlage verwirft alten Denktext): bei Antworten vor der letzten echten
        Nutzernachricht fällt er weg; innerhalb der laufenden Werkzeug-Kette (nur
        Werkzeug-Ergebnisse seither) bleibt er – das Modell kennt so noch den Grund für
        jeden Schritt (interleaved thinking, wie in den Vorlagen von Qwen3, GLM-4.5, gpt-oss).
        Werkzeug-Ergebnisse vor der letzten echten Nachricht sind gekürzt (`_ergebnis_kurz`);
        mit `stand` steht der Stand des Gesprächs vor der ersten Nachricht. Mit `dialekt` (Muttersprache
        des Modells): Antworten als Text und Werkzeug-Ergebnisse in seinem Werkzeug-Format. Mit `getrennt`
        (ChatFormatter.hintergrund_getrennt) steht der Hintergrund einer Nachricht (Stand, Gedächtnis-Treffer,
        nachgereichte Anleitungen) als eigener System-Zug davor – die Nutzer-Nachricht enthält nur das Gesagte."""
        verlauf = wiederholung.verlauf_entschaerfen(verlauf)   # Schleifen-Müll geht nie wieder hinaus
        from ggufengine import Message
        if dialekt is not None:
            import werkzeugsprache
        raus = [system_nachricht(system, dialekt)] if system else []
        letzte_echte = self._letzte_echte(verlauf)
        erste = next((i for i, m in enumerate(verlauf) if m.get("role") == "user"), -1) if stand and self.stand else -1
        for i, m in enumerate(verlauf):
            rolle, inhalt = m.get("role"), m.get("content")
            if not isinstance(inhalt, str):                  # Bilder o. Ä.: nur der Text
                inhalt = " ".join(b.get("text", "") for b in inhalt or [] if isinstance(b, dict))
            if rolle == "assistant":
                ids = self._zusatz.get(m, "ids")
                if denk_weg and i < letzte_echte and self._zusatz.get(m, "gedacht"):
                    ids = None                               # als Text, ohne Denktext
                if dialekt is not None and ids is None:
                    teile = werkzeugsprache.aktion_teile(dialekt, inhalt)
                    raus.append(Message("assistant", werkzeugsprache.als_text(teile), teile=teile))
                    continue
                raus.append(Message("assistant", inhalt, ids=ids, denkend=self._zusatz.get(m, "denkend")))
            elif rolle == "user":
                text = self._zusatz.get(m, "gesendet", inhalt)
                if i < letzte_echte and _ist_ergebnis(inhalt):
                    text = _ergebnis_kurz(text)
                if getrennt and not _ist_ergebnis(inhalt):
                    vor, marke, nach = text.rpartition(NACHRICHT_MARKE)
                    hinter = [STAND_MARKE + self.stand] if i == erste else []
                    if marke and vor.strip():
                        hinter.append(vor.strip())
                    if hinter:
                        raus.append(Message("system", "\n\n".join(hinter)))
                    raus.append(Message("user", nach if marke else text, images=self._zusatz.get(m, "bilder")))
                    continue
                if i == erste:
                    text = STAND_MARKE + self.stand + "\n\n" + text
                if dialekt is not None and _ist_ergebnis(inhalt):
                    teile = dialekt.ergebnisse_teile(text)
                    raus.append(Message("user", werkzeugsprache.als_text(teile), images=self._zusatz.get(m, "bilder"),
                                        teile=teile, werkzeug_antwort=True, fremd=True))
                    continue
                raus.append(Message("user", text, images=self._zusatz.get(m, "bilder"), fremd=_ist_ergebnis(inhalt)))
        return raus

    def sichtbar(self) -> list[dict]:
        """Der Verlauf, wie das Modell ihn sieht: ältere Werkzeug-Ergebnisse gekürzt."""
        letzte = self._letzte_echte(self.messages)
        return [dict(m, content=_ergebnis_kurz(m["content"])) if i < letzte and _ist_ergebnis(m.get("content"))
                else m for i, m in enumerate(self.messages)]

    def _kontext_melden(self) -> None:
        """Für die Suche „vorhin in diesem Chat“: was wirklich im Kontext steht (gekürzte
        Ergebnisse nur mit ihrem Anfang – der Rest ist so wieder auffindbar)."""
        try:
            import chatstore
            chatstore.im_kontext_setzen(self.sichtbar())
        except Exception:
            pass

    async def _stand_fortschreiben(self, weg: list[dict], n_ctx: int, hintergrund: bool = False,
                                   fehler_melden: bool = False) -> bool:
        """Stand des Gesprächs um die ausgelagerten Nachrichten `weg` ergänzen (eigener Modell-
        Aufruf ohne Denken). Schlägt er fehl, bleibt der alte Stand. True = fortgeschrieben.
        `fehler_melden`: Fehler des Modell-Aufrufs weitergeben statt False (/compact)."""
        grenze = max(4000, int((n_ctx - antwort_reserve(n_ctx) - 1000) * 2.5))   # Zeichen Eingabe

        async def fragen(system: str, text: str) -> str:
            return await self._einmal(system, [{"role": "user", "content": text}], max_tokens=GS.ANTWORT_TOKEN,
                                      denken_aus=True, hintergrund=hintergrund)
        try:
            neu = await GS.fortschreiben(fragen, self.stand, weg, grenze, kuerzen=_ergebnis_kurz)
        except Exception:
            if fehler_melden:
                raise
            return False
        if not neu:
            return False
        self.stand = neu
        return True

    def _behalten_ab(self, budget: int) -> int:
        """Index der ersten Nachricht, die stehen bleibt: die neuesten, zusammen höchstens `budget`
        Token (so wie sie gesendet werden), mindestens die letzten zwei."""
        import pricing
        return GS.behalten_ab(self.messages, budget,
                              lambda m: pricing.est_tokens(self._zusatz.get(m, "gesendet", m.get("content"))))

    def _naechster_anfang(self, system: str, engine) -> list:
        """Der Anfang des nächsten Prompts – so dargestellt, wie ihn die nächste echte Nachricht
        sieht (ältere Ergebnisse gekürzt, alter Denktext weg)."""
        platzhalter = {"role": "user", "content": ""}
        return self._nachrichten(system, self.messages + [platzhalter], engine.chat_format.drops_old_thinking,
                                 stand=True, dialekt=sprache(engine), getrennt=_getrennt(engine))[:-1]

    async def _vorlesen(self, engine, system: str) -> int:
        anfang = self._naechster_anfang(system, engine)

        def lesen():
            with versucht_geliehen(engine) as da, _lock:
                if (not da or not _noch_geladen(engine) or _stopp.is_set()         # entladen / Wechsel
                        or gpuzustand.kaputt()                                     # GPU-Fehler
                        or _bild_tiefe or engine.offloaded):                       # ein Bild entsteht gerade
                    return 0
                engine.chat_format.thinking = self._denken_vorgabe(engine)
                try:
                    _holen(self.name, engine, anfang, wechsel=False)
                except Exception as exc:                # dann eben lesen
                    _fehler_melden("Kontext holen", exc, ist_fremd(engine))
                with _DBG.messen("Doppelpuffer: vorlesen"):
                    gelesen = engine.vorlesen(anfang, abbruch=_stopp.is_set)
                _im_cache_setzen(engine, self._anleitung_chat, system)
                return gelesen
        return await asyncio.to_thread(lesen)

    async def _aufraeumen(self, engine, system: str, behalten: float = PUFFER_BEHALTEN,
                          kompakt: bool = False) -> int:
        """Doppelpuffer: Älteres in den Stand des Gesprächs (und über `weggefallen` ins Gedächtnis),
        die neuesten Nachrichten bleiben (`behalten` des Platzes), der neue Kontext wird schon vorgelesen.
        `kompakt` (/compact): Fehler beim Zusammenfassen gehen an den Aufrufer. Gibt die Zahl der
        ausgelagerten Nachrichten zurück."""
        import pricing
        t0, vorher = time.time(), engine._pos
        alt = self.messages
        n = pricing.schnitt(alt, self._behalten_ab(int(behalten * self._platz(engine, system)[1])))
        if n <= 0:
            return 0
        _DBG.ereignis(f"{'/compact' if kompakt else 'Doppelpuffer'}: {n} Nachrichten in den Stand, "
                      f"{len(alt) - n} bleiben")
        # erst der Stand, dann der Schnitt: bricht die Zusammenfassung ab (Entladen, Bild), fehlt nichts
        if (not await self._stand_fortschreiben(alt[:n], engine.n_ctx, hintergrund=True, fehler_melden=kompakt)
                or self.messages is not alt):
            if kompakt:
                raise RuntimeError("Das Modell hat keine Zusammenfassung geschrieben – der Verlauf bleibt, wie er war.")
            return 0
        gezaehlt = getattr(self, "aufgeraeumt", 0)
        pricing.abschneiden(self, n)
        self.aufgeraeumt = gezaehlt                  # eigener Hinweis statt „Kontext voll“
        self._zusatz.aufraeumen(self.messages)
        gelesen = await self._vorlesen(engine, system)
        self._kontext_melden()
        text = (f"{n} ältere Nachrichten stehen jetzt im Stand des Gesprächs (und im Gedächtnis), "
                f"{len(self.messages)} bleiben – {vorher:,} → {engine._pos:,} Token, {gelesen:,} vorgelesen in "
                f"{time.time() - t0:.1f} s.").replace(",", ".")
        self._puffer_hinweis = ("" if kompakt else "📌 Kontext im Hintergrund aufgeräumt: " + text)
        self._kompakt_text = text
        return n

    async def kompakt(self) -> str:
        """/compact: jetzt zusammenfassen – Älteres in den Stand des Gesprächs, nur die neuesten
        Nachrichten (KOMPAKT_BEHALTEN des Platzes, mindestens zwei) bleiben. "" = nichts zu tun."""
        import persona
        async for _ in self._puffer_abwarten():
            pass
        if len(self.messages) < 3:
            return ""
        with runde():
            engine = await self._laden()
            system = await persona.build_system_prompt_async("", kompakt_fuer_lokal=True, mit_gedaechtnis=False)
            vorher = (self._anleitung, self._anleitung_chat, self._nachtrag_zuletzt)
            self._anleitung_neu(system)
            n = await self._aufraeumen(engine, system, behalten=GS.KOMPAKT_BEHALTEN, kompakt=True)
            if not n:                                # nichts neu gelesen: die feste Anleitung bleibt
                self._anleitung, self._anleitung_chat, self._nachtrag_zuletzt = vorher
                return ""
            self._puffer_system = system
        return f"📌 Zusammengefasst: {self._kompakt_text}" if n else ""

    def _hintergrund(self, engine, system: str, aufraeumen: bool) -> None:
        """Aufräumen (ab PUFFER_AB) oder nur den Gesprächsanfang wieder vorlesen – im Hintergrund,
        hinter einer schon laufenden Arbeit; die nächste Nachricht wartet darauf (`_puffer_abwarten`)."""
        if not doppelpuffer() or not system or not self.messages or gpuzustand.kaputt():
            return
        if aufraeumen:
            anleitung, platz = self._platz(engine, system)
            aufraeumen = engine._pos - anleitung > PUFFER_AB * platz
        vorher = self._puffer

        async def laufen():
            if vorher is not None:
                with contextlib.suppress(Exception):
                    await vorher
            if _motor is None or _motor[2] is not engine or _bild_tiefe or gpuzustand.kaputt():
                return                                 # entladen, gewechselt, Bild, GPU-Fehler: nichts tun
            try:
                if aufraeumen:
                    await self._aufraeumen(engine, system)
                else:
                    await self._vorlesen(engine, system)
            except (asyncio.CancelledError, MotorWeg):
                return
            except Exception as exc:                   # ein Bonus: nie das Gespräch stören
                _fehler_melden("Doppelpuffer", exc, ist_fremd(engine))
                self._puffer_hinweis = f"⚠ Kontext im Hintergrund vorbereiten ging nicht: {exc}"
        self._puffer = asyncio.get_running_loop().create_task(laufen())

    def _platz(self, engine, system: str) -> tuple[int, int]:
        """(Anleitung, Platz für Nachrichten) in Token: der Kontext ohne die Anleitung und ohne die
        Antwort-Reserve, gezählt mit dem Tokenizer des Modells."""
        schluessel = (id(engine), engine.n_ctx, system)
        if self._platz_cache[0] != schluessel:
            fmt = engine.chat_format
            anleitung = len(fmt.encode([system_nachricht(system, sprache(engine))], add_generation_prompt=False))
            platz = max(1024, engine.n_ctx - anleitung - antwort_reserve(engine.n_ctx))
            self._platz_cache = (schluessel, (anleitung, platz))
        return self._platz_cache[1]

    def vorbereiten(self, fertig=None) -> bool:
        """Passt der Verlauf nicht in den Kontext (nach einem Modellwechsel, kleinerem Kontext, einem
        fortgesetzten Gespräch): Modell im Hintergrund laden und gleich aufräumen wie der Doppelpuffer,
        statt bis zur nächsten Nachricht zu warten. Die nächste Nachricht wartet darauf. `fertig` wird
        danach aufgerufen. True = gestartet."""
        if (not doppelpuffer() or not self.messages or gpuzustand.kaputt()
                or (self._puffer is not None and not self._puffer.done())):
            return False
        try:
            import hintergrund
            if hintergrund.gpu_belegt():               # Video/Bild-Serie rechnet: nicht dazwischen laden
                return False
        except ImportError:
            pass
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return False

        async def laufen():
            import persona
            try:
                engine = await self._laden()
                system = await persona.build_system_prompt_async("", kompakt_fuer_lokal=True, mit_gedaechtnis=False)
                system = self._anleitung_beginn(engine, system)    # Änderungen gehen mit der nächsten Nachricht
                await self._aufraeumen(engine, system)
                self._puffer_system = system
            except (asyncio.CancelledError, MotorWeg):
                return
            except Exception as exc:                   # die nächste Nachricht räumt dann selbst auf
                _fehler_melden("Kontext vorbereiten", exc, motor_wahl(self.name) == LLAMACPP)
            if fertig is not None:
                with contextlib.suppress(Exception):
                    fertig()
        self._puffer = loop.create_task(laufen())
        return True

    def _nach_nebenfrage(self) -> None:
        """Eine Einzelfrage (Reflexion, Recherche, Spiele …) hat den Zwischenspeicher mit ihrem
        eigenen Prompt belegt: den Gesprächsanfang im Hintergrund wieder vorlesen."""
        if _motor is not None and _motor[0] == modelle().get(self.name) and self._puffer_system:
            self._hintergrund(_motor[2], self._puffer_system, aufraeumen=False)

    async def _puffer_abwarten(self) -> AsyncIterator[dict]:
        """Vor einer neuen Nachricht: ein laufendes Aufräumen erst fertig werden lassen."""
        if self._puffer is not None:
            if not self._puffer.done():
                yield {"type": "note", "text": "📌 einen Moment – der Kontext wird gerade vorbereitet …"}
            with contextlib.suppress(Exception, asyncio.CancelledError):
                await self._puffer
            self._puffer = None
        if self._puffer_hinweis:
            yield {"type": "note", "text": self._puffer_hinweis}
            self._puffer_hinweis = ""

    def _einpassen(self, engine, system: str) -> None:
        """Anleitung + Verlauf + Platz für die Antwort müssen in den Kontext passen – gezählt mit
        dem Tokenizer des Modells. Sonst fallen die ältesten Nachrichten heraus (ins Gedächtnis,
        wie beim normalen Aufräumen). Passt nicht einmal die Anleitung: klare Meldung statt Absturz."""
        import pricing
        n_ctx, reserve = engine.n_ctx, antwort_reserve(engine.n_ctx)
        fmt = engine.chat_format
        anleitung = len(fmt.encode([system_nachricht(system, sprache(engine))], add_generation_prompt=False))
        if anleitung + reserve + 512 > n_ctx:
            raise RuntimeError(
                f"Der Kontext ({n_ctx // 1024}k) ist zu klein: die Anleitung allein braucht ~{anleitung:,} Token "
                f"und für die Antwort bleiben {reserve:,} frei. /kontext höher stellen oder Grafikspeicher "
                "freimachen.".replace(",", "."))

        def laenge() -> int:
            return len(fmt.encode(self._nachrichten(system, self.messages, fmt.drops_old_thinking, stand=True,
                                                    dialekt=sprache(engine), getrennt=_getrennt(engine))))
        n = laenge()                                 # der ganze Verlauf durch den Tokenizer: nur nach einem Schnitt neu
        while n + reserve > n_ctx and len(self.messages) > 1:
            if not pricing.abschneiden(self, max(1, len(self.messages) // 4)):
                break
            n = laenge()
        if n + reserve > n_ctx:
            raise RuntimeError(f"Die Nachricht ist zu lang für den Kontext ({n_ctx // 1024}k) – kürzer fassen "
                               "oder /kontext höher stellen.")

    @staticmethod
    def _sampler(engine):
        from ggufengine.sampling import empfohlen
        # Floskel-Bremse (DRY): früh und kräftig, nur am Wortanfang – schwächer oder mitten
        # im Wort weicht das Modell auf Tippfehler aus („Freundn“, „Präfix-Cape“). Gemessen bei
        # Temperatur 1; sampling.py gleicht kleinere Temperaturen aus, Familien können sie abschalten.
        dry = dict(dry_multiplier=DRY_STAERKE, dry_allowed_length=1)
        gg = getattr(engine, "gg", None)
        fmt = engine.chat_format
        return empfohlen(getattr(gg, "metadata", {}) or {}, fmt.fmt, getattr(gg, "architecture", "") or "",
                         bool(fmt.thinking), _config().get("gguf_sampling"), **dry)

    def _geladen(self):
        """Der Motor, wenn er schon mit diesem Modell (und diesen Einstellungen) läuft – lädt nie nach."""
        if _motor is not None and _motor[0] == modelle().get(self.name) and _motor[1] == _schluessel(self.name):
            return _motor[2]
        return None

    async def _laden(self):
        if (engine := self._geladen()) is not None:
            return engine
        return await asyncio.to_thread(motor, self.name)

    async def _laden_mit_hinweis(self):
        """Wie _laden; wartet das Laden (Bild, Mal-Pause eines anderen Prozesses), kommt zuerst je ein Hinweis
        als {"type": "note"}, zuletzt die Engine."""
        laden = asyncio.get_running_loop().create_task(self._laden())
        gezeigt = ""
        nr = None
        if self._geladen() is None:                  # wirklich laden: in der Hintergrund-Liste zeigen
            try:
                import hintergrund
                nr = hintergrund.anmelden("modell", f"🧠 {self.name}")
            except Exception:
                nr = None
        try:
            while not laden.done():
                await asyncio.wait({laden}, timeout=0.3)
                if not laden.done() and (text := lade_hinweis()) and text != gezeigt:
                    gezeigt = text
                    if nr is not None:
                        hintergrund.fortschritt(nr, zeile=text)
                    yield {"type": "note", "text": text}
        finally:
            if not laden.done():
                laden.cancel()
            if nr is not None:
                if not laden.done() or laden.cancelled():
                    hintergrund.abmelden(nr, None, "abgebrochen – lädt im Hintergrund fertig")
                elif (fehler := laden.exception()) is not None:
                    hintergrund.abmelden(nr, False, f"{type(fehler).__name__}: {fehler}")
                else:
                    hintergrund.abmelden(nr, True, "geladen")
        yield laden.result()

    async def _erzeugen(self, engine, nachrichten, max_tokens, abbruch: threading.Event, denken_aus: bool = False,
                        hintergrund: bool = False, sprache=None, denkt: bool | None = None):
        """Lässt die Engine in einem Thread laufen und reicht die Textstücke weiter. Im Hintergrund
        (Doppelpuffer) endet sie, sobald entladen() anläuft, und wartet nicht auf ein Bild.
        Mit `sprache` (Werkzeug-Dialekt) gehen Aufrufe in der Muttersprache als ```aktion-Block weiter."""
        loop = asyncio.get_running_loop()
        schlange: asyncio.Queue = asyncio.Queue()
        ENDE = object()

        def senden(x):
            try:
                loop.call_soon_threadsafe(schlange.put_nowait, x)
            except RuntimeError:                         # Schleife schon zu: niemand wartet mehr
                pass

        def gestoppt() -> bool:
            return abbruch.is_set() or (hintergrund and _stopp.is_set())

        def arbeiten():
            try:
                gpuzustand.sicherstellen()
                with _rechnen(engine, abbruch.is_set, hintergrund):
                    if hintergrund and _stopp.is_set():
                        raise MotorWeg("Modell wird entladen")
                    if abbruch.is_set():                 # Esc, während auf die Sperre gewartet wurde
                        return
                    if not hintergrund and _motor is not None and _motor[2] is engine:
                        _lora_abgleich(engine, _motor[0], nachrichten)
                    engine.chat_format.thinking = (False if denken_aus else
                                                   self._denken_vorgabe(engine) if denkt is None else denkt)
                    engine.denk_budget = denk_budget(self.strength)
                    engine.dry_frei = _dry_marken(sprache)
                    gen = engine.chat(nachrichten, max_tokens=max_tokens, sampler=self._sampler(engine),
                                      abbruch=gestoppt)
                    bisher = ""
                    import werkzeugsprache
                    strom = werkzeugsprache.Strom(sprache) if sprache is not None else None
                    zu_ende = False                      # mit Stopp-Token beendet (nicht abgebrochen)
                    try:
                        for stueck in gen:
                            if gestoppt():
                                break
                            if strom is not None:
                                stueck = strom(stueck)
                            if stueck:
                                senden(stueck)
                            # Nach einem fertigen Werkzeug-Block ist Schluss: was danach käme,
                            # wären vorweggenommene oder erfundene Ergebnisse.
                            bisher += stueck
                            # ``` kann über mehrere Stücke verteilt ankommen
                            if (strom is not None and strom.aufrufe) or ("```" in bisher[-len(stueck) - 2:]
                                                                         and werkzeug_block_fertig(bisher)):
                                break
                        else:
                            zu_ende = not gestoppt() and not am_limit(engine, max_tokens)
                    finally:
                        gen.close()
                        # Ein Aufruf ohne Schluss wird nur ergänzt, wenn das Modell selbst aufhörte – am
                        # Längen- oder Kontextende abgerissen fehlen ihm womöglich Felder (halbe Datei).
                        if strom is not None and (rest := strom.ende(abgeschnitten=not zu_ende,
                                                                     hinweis=not gestoppt())):
                            senden(rest)
            except BaseException as exc:                     # an den Aufrufer weiterreichen
                _fehler_melden("Erzeugen", exc, ist_fremd(engine))
                if ist_oom(exc):                             # Grafikspeicher voll: aufräumen, sagen, was hilft
                    _nach_oom(engine)
                    exc = RuntimeError(OOM_MELDUNG)
                elif not ist_fremd(engine) and gpuzustand.pruefen(exc):   # statt der CUDA-Meldung: was zu tun ist
                    exc = gpuzustand.GpuKaputt()
                senden(exc)
            finally:
                senden(ENDE)

        faden = threading.Thread(target=arbeiten, daemon=True)
        faden.start()
        try:
            while True:
                stueck = await schlange.get()
                if stueck is ENDE:
                    break
                if isinstance(stueck, BaseException):
                    raise stueck
                yield stueck
        finally:
            abbruch.set()
            # begrenzt: ein Stück, das gerade rechnet, hält sonst Anzeige und Not-Stopp fest;
            # der Faden endet danach von selbst und gibt die Sperre frei
            await asyncio.to_thread(faden.join, FADEN_WARTEN_S)

    async def _einmal(self, system: str, verlauf: list[dict], max_tokens: int = 2048,
                      denken_aus: bool = False, hintergrund: bool = False) -> str:
        """Ein Aufruf ohne Verlauf. `hintergrund` (Doppelpuffer): nur mit dem schon geladenen Motor,
        nie nachladen; wird er währenddessen entladen, ist das Ergebnis ungültig (Fehler)."""
        if hintergrund:
            engine = self._geladen()
            if engine is None:
                raise RuntimeError("Modell nicht geladen")
        else:
            engine = await self._laden()
        denkt = False if denken_aus else self._denken_vorgabe(engine)
        teile, trenner = [], _trenner(engine, denkt)
        async for stueck in self._erzeugen(engine, self._nachrichten(system, verlauf, engine.chat_format.drops_old_thinking,
                                                                     getrennt=_getrennt(engine)),
                                           max_tokens, threading.Event(), denken_aus, hintergrund, denkt=denkt):
            teile += [t for art, t in trenner(stueck) if art == "text"]
        teile += [t for art, t in trenner.ende() if art == "text"]
        if hintergrund and (_stopp.is_set() or self._geladen() is not engine):
            raise MotorWeg("Modell inzwischen entladen")
        return "".join(teile).strip()

    # -- Schnittstelle ----------------------------------------------------------
    async def ask_once(self, prompt: str, system: str) -> str:
        import persona
        system = persona.mit_gesetzbuch(system)
        return await self._nebenfrage(lambda: self._einmal(system, [{"role": "user", "content": prompt}]))

    async def ask_messages(self, system: str, messages: list[dict]) -> str:
        import persona
        system = persona.mit_gesetzbuch(system)
        return await self._nebenfrage(lambda: self._einmal(system, messages, max_tokens=4096))

    async def _nebenfrage(self, aufruf) -> str:
        """Eine Einzelfrage belegt den Cache mit ihrem eigenen Prompt. Das Gespräch im Cache wird vorher in den RAM
        gesichert und danach zurückgespielt (Sekunden statt alles neu lesen); geht das nicht, liest der
        Doppelpuffer den Gesprächsanfang wie bisher neu."""
        stand = await asyncio.to_thread(self._stand_sichern)
        _im_cache_setzen()                           # der Cache hält gleich eine Einzelfrage, kein Gespräch
        try:
            return await aufruf()
        finally:
            if stand is None or not await asyncio.to_thread(self._stand_zurueck, stand):
                self._nach_nebenfrage()

    NEBEN_RAM_ANTEIL = 4                         # die Sicherung belegt höchstens ein Viertel des freien RAMs

    def _stand_sichern(self):
        """Gespräch im Cache des eigenen Motors sichern -> (engine, Inhalt, Cache-Merker) oder None."""
        engine = self._geladen()
        if (engine is None or ist_fremd(engine) or getattr(engine, "_pos", 0) <= 0 or _bild_tiefe
                or not hasattr(engine, "kontext_sichern")):
            return None
        merk = dict(_im_cache)
        try:
            from ggufengine import hostmem
            frei = hostmem._ram_frei()
            groesse = sum(2 * c.heads * c.head_dim * engine._pos * c.k.element_size() for c in engine._full_caches())
            if frei is not None and groesse * self.NEBEN_RAM_ANTEIL > frei:
                return None
            with _rechnen(engine, lambda: _esc() or _bild_tiefe > 0):
                if _bild_tiefe or self._geladen() is not engine:
                    return None
                inhalt = engine.kontext_sichern()
        except Exception as exc:                       # dann eben neu lesen
            _fehler_melden("Gespräch sichern", exc, False)
            return None
        return (engine, inhalt, merk) if inhalt else None

    def _stand_zurueck(self, stand) -> bool:
        """Gesichertes Gespräch zurück in den Cache; False, wenn das Modell inzwischen gewechselt hat oder es scheitert."""
        engine, inhalt, merk = stand
        if self._geladen() is not engine:
            return False
        try:
            with _rechnen(engine, lambda: _esc() or _bild_tiefe > 0):
                if _bild_tiefe or self._geladen() is not engine:
                    return False
                n = engine.kontext_laden(inhalt["kopf"], inhalt["nutzlast"], int(inhalt["kopf"]["n"]))
        except Exception as exc:
            _fehler_melden("Gespräch zurückspielen", exc, False)
            return False
        if not n:
            return False
        _im_cache.update(merk)
        _DBG.ereignis(f"Nebenfrage: {_de(n)} Token Gespräch zurückgespielt statt neu gelesen")
        return True

    async def stream(self, user_text: str, images: list[str] | None = None) -> AsyncIterator[dict]:
        with runde():
            async for teil in self._stream(user_text, images):
                yield teil

    async def _stream(self, user_text: str, images: list[str] | None = None) -> AsyncIterator[dict]:
        import persona
        import pricing
        async for hinweis in self._puffer_abwarten():
            yield hinweis
        frage = {"role": "user", "content": user_text}
        self.messages.append(frage)
        bisher = list(self.messages)                 # was ausgelagert wird, kommt in den Stand
        pricing.kuerzen(self)
        self._zusatz.aufraeumen(self.messages)
        if hinweis := pricing.aufraeum_hinweis(self):
            yield {"type": "note", "text": hinweis}
        try:
            # schwacher Verweis: entladen() muss das alte Modell freigeben können
            vorher = weakref.ref(_motor[2]) if _motor is not None else None
            if _motor is None or _motor[0] != modelle().get(self.name):
                yield {"type": "note", "text": f"🧠 lade {self.name} in die Grafikkarte …"}
            zeiten, t = {}, time.time()
            engine = None
            async for hinweis in self._laden_mit_hinweis():
                if isinstance(hinweis, dict):
                    yield hinweis
                else:
                    engine = hinweis
            zeiten["laden"] = time.time() - t
            frisch = vorher is None or vorher() is not engine   # auch nach geänderten Einstellungen
            if frisch and getattr(engine, "kv_im_vram", None):
                yield {"type": "note", "text": f"🧠 Gesprächsspeicher: {engine.kv_im_vram // 1024}k im Grafikspeicher, "
                                               f"bis {engine.n_ctx // 1024}k im RAM – ab da langsamer."}
            if frisch and getattr(engine, "gestreckt", None):
                yield {"type": "note", "text": f"📐 Kontext {kontext_text(engine.n_ctx)} gestreckt (YaRN, trainiert "
                                               f"{kontext_text(engine.trainiert)})."}
            if engine.n_ctx < kontext(self.name):
                yield {"type": "note", "text": f"⚠ Kontext auf {engine.n_ctx // 1024}k begrenzt – mehr passt "
                                               "neben dem Modell nicht in den Grafikspeicher (/kontext)."}
            if images:
                if engine.vision is None:
                    yield {"type": "note", "text": "⚠ Dieses Modell sieht keine Bilder (keine mmproj im "
                                                   "Modell-Ordner) – ich gehe nur auf den Text ein."}
                else:
                    yield {"type": "note", "text": f"👁 sehe mir {len(images)} Bild(er) an …"}
                    self._zusatz.von(frage)["bilder"] = await asyncio.to_thread(_kodieren, engine, images)
            # Systemprompt ohne Gedächtnis-Treffer (bleibt gleich -> Präfix-Cache);
            # die Treffer und nachgereichte Anleitungen gehören zu dieser Nachricht.
            t = time.time()
            system = await persona.build_system_prompt_async("", kompakt_fuer_lokal=True, mit_gedaechtnis=False)
            system, nachtrag = self._anleitung_fest(engine, system)
            treffer = await asyncio.to_thread(_gedaechtnis, user_text)
            zeiten["vorbereitung"] = time.time() - t
            denk, self.denk_hinweis = self.denk_hinweis, ""
            runde_neu, self.denk_runde = self.denk_runde, _KEINE_RUNDE
            if runde_neu is not _KEINE_RUNDE:            # neue Nutzer-Runde: jetzt ist das Chat-Format bekannt
                import denkweise
                import denkwerk
                self._denkt_jetzt = denkweise.nativ(engine.chat_format, runde_neu)
                denk = denkwerk.hinweis(runde_neu, self._denkt_jetzt)
                _DBG.ereignis(f"Denkweise: {denkweise.stufe()} · eigenes Nachdenken "
                              f"{'an' if self._denkt_jetzt else 'aus'}", speicher=False)
            anker, self.rollen_anker = self.rollen_anker, ""
            denk = "\n\n".join(t for t in (denk, anker) if t)
            vorsatz = [t.strip() for t in (nachtrag, treffer, self._anleitungen_fuer(user_text)) if t and t.strip()]
            if vorsatz or denk:                          # Denkwerk-Hinweis hinter die Nachricht
                gesendet = "\n\n".join(vorsatz + [NACHRICHT_MARKE + user_text]) if vorsatz else user_text
                self._zusatz.von(frage)["gesendet"] = f"{gesendet}\n\n{denk}" if denk else gesendet
            zusammengefasst: set[int] = set()
            for _ in range(3):                           # der neue Stand braucht selbst etwas Platz
                await asyncio.to_thread(self._einpassen, engine, system)
                drin = {id(m) for m in self.messages}
                weg = [m for m in bisher if id(m) not in drin and id(m) not in zusammengefasst]
                if not weg:
                    break
                yield {"type": "note", "text": "📌 Kontext voll – ich schreibe den Stand des Gesprächs fort …"}
                await self._stand_fortschreiben(weg, engine.n_ctx)
                zusammengefasst |= {id(m) for m in weg}
            self._kontext_melden()
            if hinweis := pricing.aufraeum_hinweis(self):
                yield {"type": "note", "text": hinweis}
        except Exception:
            # nur bei Fehlern; bei Abbruch (Esc) bleibt die Frage, der Aufrufer hängt die Teilantwort an
            self.messages.pop()
            raise

        abbruch = threading.Event()
        try:
            nachrichten = self._nachrichten(system, self.messages, engine.chat_format.drops_old_thinking, stand=True,
                                            dialekt=sprache(engine), getrennt=_getrennt(engine))
            if meldung := await asyncio.to_thread(kontext_holen, self.name, engine, nachrichten,
                                                  self._anleitung_chat):
                for zeile in meldung.splitlines():
                    yield {"type": "note", "text": zeile}
            t = time.time()
            if await asyncio.to_thread(prefix_laden, self.name, engine, system):
                yield {"type": "note", "text": "⚡ Anleitung aus dem Zwischenspeicher – kein erneutes Einlesen."}
            zeiten["zwischenspeicher"] = time.time() - t
            if _bild_tiefe:                              # _erzeugen wartet, bis das Bildmodell die GPU freigibt
                yield {"type": "note", "text": "🎨 Ein Bild entsteht gerade – die Antwort beginnt, sobald es "
                                               "fertig ist (ESC bricht ab)."}
            trenner, voll = _trenner(engine, self._denkt_jetzt), ""
            gedacht = schleife = False
            waechter = wiederholung.Waechter()
            t = time.time()
            async for stueck in self._erzeugen(engine, nachrichten, MAX_ANTWORT, abbruch, sprache=sprache(engine),
                                               denkt=self._denkt_jetzt):
                zeiten.setdefault("erstes_token", time.time() - t)
                for art, text in trenner(stueck):
                    if art == "text":
                        voll += text
                    gedacht = gedacht or (art == "thinking" and bool(text.strip()))
                    yield {"type": art, "text": text}
                if (schnitt := waechter.pruefen(voll)) is not None:
                    abbruch.set()                        # der Motor hört auf zu rechnen
                    voll, schleife = voll[:schnitt].rstrip() + wiederholung.MARKE, True
                    break
            if schleife:
                yield {"type": "note", "text": "🔁 Die Antwort lief in eine Wiederholung – abgebrochen. Im Verlauf "
                                               "bleibt nur der Anfang, das Modell kopiert den Müll nicht weiter."}
            else:
                for art, text in trenner.ende():
                    if art == "text":
                        voll += text
                    gedacht = gedacht or (art == "thinking" and bool(text.strip()))
                    yield {"type": art, "text": text}
        except BaseException as exc:
            abbruch.set()
            if isinstance(exc, Exception) and self.messages and self.messages[-1]["role"] == "user":
                self.messages.pop()
            raise
        erzeugt = len(engine.last_ids)
        eingabe = max(0, engine._pos - erzeugt)
        if not schleife and "erstes_token" in zeiten:
            import nemidoktor
            nemidoktor.tempo(erzeugt, time.time() - t - zeiten["erstes_token"])
        yield {"type": "usage", "input": eingabe, "output": erzeugt}
        if frisch:
            zeiten["gelesen"] = max(0, eingabe - engine.last_cached)
            yield {"type": "note", "text": ladezeiten_text(engine, zeiten)}
        antwort = voll.strip() or "(keine Antwort)"
        erwiderung = {"role": "assistant", "content": antwort}
        # die erzeugten Token samt Denktext; ob er beim nächsten Mal mitgeht, entscheidet _nachrichten.
        # Nach einer Schleife nicht: die Token enthielten den Müll, der Text ist schon gekürzt.
        if not schleife:
            self._zusatz.von(erwiderung)["ids"] = list(engine.last_ids)
            self._zusatz.von(erwiderung)["denkend"] = bool(self._denkt_jetzt)   # Kopf, hinter dem die Token entstanden
        self._zusatz.von(erwiderung)["gedacht"] = gedacht
        self.messages.append(erwiderung)
        if engine.checkpoint_new:
            await asyncio.to_thread(prefix_speichern, self.name, engine)
        if _hat_lager(engine):
            await asyncio.to_thread(experten_speichern, self.name, engine)
        _im_cache_setzen(engine, self._anleitung_chat, system)
        self._puffer_system = system
        self._hintergrund(engine, system, aufraeumen=True)


LADE_PHASEN = {"file": "Datei", "tokenizer": "Tokenizer", "weights": "Gewichte", "warmup": "Aufwärmen",
               "vision": "Bildteil", "llamacpp": "llama.cpp-Server"}


def _sek(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


def ladezeiten_text(engine, zeiten: dict) -> str:
    """Eine Zeile mit der Dauer jedes Schritts vom Laden bis zum ersten Token.
    `zeiten`: laden, vorbereitung, zwischenspeicher, erstes_token (Sekunden), gelesen (Token)."""
    phasen = getattr(engine, "load_phases", {}) or {}
    teile = [f"{LADE_PHASEN.get(k, k)} {_sek(v)}" for k, v in phasen.items()]
    rest = zeiten.get("laden", 0.0) - sum(phasen.values())
    if rest >= 0.05:
        teile.append(f"Sonstiges {_sek(rest)}")
    zeile = f"⏱ Laden {_sek(zeiten.get('laden', 0.0))} s: " + " · ".join(teile)
    danach = [f"Gedächtnis+Anleitung {_sek(zeiten.get('vorbereitung', 0.0))} s",
              f"Zwischenspeicher {_sek(zeiten.get('zwischenspeicher', 0.0))} s"]
    if "erstes_token" in zeiten:
        gelesen = f"{zeiten.get('gelesen', 0):,}".replace(",", ".")
        danach.append(f"{gelesen} Token gelesen bis zum ersten Wort {_sek(zeiten['erstes_token'])} s")
    return zeile + " │ " + " · ".join(danach)


def _prefix_datei(name: str) -> Path | None:
    try:
        from paths import DATEN
    except Exception:
        return None
    return Path(DATEN) / "Cache" / "gguf" / f"{name}.safetensors"


def _prefix_kennung(name: str, engine) -> str:
    """Modelldatei (Name, Größe, Zeitstempel) + Rechenweise – passt sie nicht, wird neu gelesen."""
    datei = modelle().get(name)
    st = datei.stat()
    return (f"{datei.name}|{st.st_size}|{st.st_mtime_ns}|{engine.dtype}|{engine.device.type}"
            f"|{getattr(engine, '_nemicli_lora_soll', '')}")


def _experten_datei(name: str) -> Path | None:
    pfad = _prefix_datei(name)
    return pfad.with_name(f"{name}.experten.json") if pfad is not None else None


def _modell_kennung(name: str) -> str:
    datei = modelle().get(name)
    st = datei.stat()
    return f"{datei.name}|{st.st_size}|{st.st_mtime_ns}"


def _hat_lager(engine) -> bool:
    lager = getattr(engine, "_lager", None)
    return bool(lager()) if callable(lager) else False


def experten_laden(name: str, engine) -> bool:
    """Zählung des Experten-Lagers vom letzten Mal: die meistgebrauchten Experten liegen gleich
    in der Grafikkarte (erste Antwort so schnell wie spätere). Nur für dieselbe Modelldatei."""
    pfad = _experten_datei(name)
    if pfad is None or not pfad.is_file() or not _hat_lager(engine):
        return False
    try:
        if pfad.stat().st_size > 16 * 2**20:
            return False
        daten = json.loads(pfad.read_text(encoding="utf-8"))
        if not isinstance(daten, dict) or daten.get("kennung") != _modell_kennung(name):
            return False
        return engine.experten_zaehlung_setzen(daten.get("zaehlung"))
    except (OSError, ValueError):
        return False


def experten_speichern(name: str, engine) -> bool:
    """Zählung des Experten-Lagers für den nächsten Start sichern (klein: Zahlen je Schicht)."""
    pfad = _experten_datei(name)
    zaehlung = engine.experten_zaehlung() if pfad is not None and _hat_lager(engine) else None
    if zaehlung is None:
        return False
    try:
        pfad.parent.mkdir(parents=True, exist_ok=True)
        neu = pfad.with_suffix(".tmp")
        neu.write_text(json.dumps({"kennung": _modell_kennung(name), "zaehlung": zaehlung}), encoding="utf-8")
        neu.replace(pfad)
        return True
    except OSError:
        return False


def prefix_laden(name: str, engine, system: str) -> bool:
    """Frisch geladenes Modell: gespeicherten Stand nach der Anleitung übernehmen,
    wenn Modell und Anleitung genau passen (spart das erste Einlesen)."""
    pfad = _prefix_datei(name)
    if engine._pos != 0 or pfad is None or not pfad.is_file() or not system:
        return False
    ids = engine.chat_format.encode([system_nachricht(system, sprache(engine))], add_generation_prompt=False)
    # Wie jede Rechnung: geliehen und unter der Sperre, nicht während eines Bildes – load_prefix setzt
    # KV-Speicher und Ringe zurück.
    with _rechnen(engine, _esc):
        if engine._pos != 0 or _bild_tiefe:
            return False
        try:
            return engine.load_prefix(str(pfad), _prefix_kennung(name, engine), ids)
        except Exception:
            # Unpassender oder kaputter Stand: weg damit, sonst scheitert jede Nachricht daran.
            engine.reset()
            pfad.unlink(missing_ok=True)
            return False


def prefix_speichern(name: str, engine) -> bool:
    """Neuen Stand nach der Anleitung auf die Platte schreiben (einmal je Anleitung)."""
    pfad = _prefix_datei(name)
    if pfad is None or not engine.checkpoint_new:
        return False
    try:
        pfad.parent.mkdir(parents=True, exist_ok=True)
        with _geliehen_gesperrt(engine):
            return engine.save_prefix(str(pfad), _prefix_kennung(name, engine))
    except Exception:
        return False


# -- Kontext-Ordner (kontextablage.py) ---------------------------------------------------

def _de(x: float, stellen: int = 0) -> str:
    """Zahl in deutscher Schreibweise (Tausenderpunkt, Dezimalkomma)."""
    return f"{x:,.{stellen}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def _name_von(datei) -> str | None:
    return next((n for n, d in modelle().items() if d == datei), None)


def ablage_ordner(name: str) -> Path | None:
    """Der Kontext-Ordner von Modell `name` (auch wenn es ihn noch nicht gibt)."""
    import kontextablage
    datei = modelle().get(name)
    return kontextablage.ordner(datei, name) if datei is not None else None


def _ablage_anlegen(name: str, datei: Path) -> Path | None:
    import kontextablage
    if not kontextablage.an():
        return None
    pfad = kontextablage.anlegen(datei, name)
    if pfad is None:
        _DBG.ereignis(f"Kontext-Ordner für {name} ließ sich nicht anlegen")
    return pfad


def _ablage_kennung(name: str, engine) -> str:
    """Wofür ein abgelegter Cache gilt: genau diese Modelldatei und dieser Motor samt Rechenweise."""
    datei = modelle().get(name)
    st = datei.stat()
    if ist_fremd(engine):
        return (f"llamacpp|1|{datei.name}|{st.st_size}|{st.st_mtime_ns}|{engine.server.kv_wirksam}"
                f"|{engine.motor_name}")
    return f"eigen|{engine.ABLAGE_FORMAT}|{engine.PREFIX_FORMAT}|{_prefix_kennung(name, engine)}"


def _gemeinsam(a: list, b: list) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


# Wessen Gespräch der Cache des geladenen Modells hält (Chat-Kennung und Anleitung); id der Engine, damit eine
# andere Engine nie einen fremden Eintrag erbt.
_im_cache: dict = {"engine": None, "gespraech": None, "anleitung": None}


def _im_cache_setzen(engine=None, gespraech=None, anleitung: str | None = None) -> None:
    _im_cache.update(engine=None if engine is None else id(engine), gespraech=gespraech, anleitung=anleitung)


def _cache_gespraech(engine) -> tuple:
    """(Chat-Kennung, Anleitung) des Gesprächs im Cache von `engine`; (None, None), wenn unbekannt."""
    if engine is None or _im_cache["engine"] != id(engine):
        return None, None
    return _im_cache["gespraech"], _im_cache["anleitung"]


def _aktueller_chat():
    try:
        import chatstore
        return chatstore.aktueller_chat()
    except Exception:
        return None


def ablage_anleitung(name: str, engine, gespraech) -> str | None:
    """Die Anleitung, mit der das abgelegte Gespräch `gespraech` begann (nach einem Neustart), oder None."""
    import kontextablage
    if gespraech is None or not kontextablage.an() or modelle().get(name) is None:
        return None
    try:
        return kontextablage.anleitung(ablage_ordner(name), _ablage_kennung(name, engine), gespraech)
    except Exception:
        return None


NACHTRAG_MAX = 8000                  # Zeichen; mehr geänderte Anleitung: einmal ganz neu lesen statt nachtragen
NACHTRAG_KOPF = ("[Anleitung aktualisiert – diese Abschnitte gelten ab jetzt statt der gleichnamigen Abschnitte "
                 "oben]")
NACHTRAG_WIEDER = "[Anleitung aktualisiert – es gilt wieder die Anleitung oben, unverändert]"
_ABSCHNITT = re.compile(r"(?m)^(?=# )")


def _anleitung_abschnitte(text: str) -> dict[str, str]:
    """Abschnitte der Anleitung nach Überschriften erster Ebene; "" = der Teil vor der ersten."""
    raus: dict[str, str] = {}
    for teil in _ABSCHNITT.split(text):
        kopf = teil.split("\n", 1)[0].strip() if teil.startswith("# ") else ""
        schluessel, n = kopf, 2
        while schluessel in raus:
            schluessel, n = f"{kopf} ({n})", n + 1
        raus[schluessel] = teil
    return raus


def _zeilen_diff(alt: str, neu: str, beide: bool = False) -> list[tuple[str, str]]:
    """Geänderte Zeilen eines Abschnitts: ("jetzt", Zeile) für neue oder geänderte, ("entfällt", Zeile) für
    weggefallene – mit `beide` auch die ersetzten alten Zeilen."""
    import difflib
    a, b = alt.splitlines(), neu.splitlines()
    raus = []
    for art, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if art in ("replace", "insert"):
            raus += [("jetzt", z) for z in b[j1:j2] if z.strip()]
        if art == "delete" or (beide and art == "replace"):
            raus += [("entfällt", z) for z in a[i1:i2] if z.strip()]
    return raus


def _abschnitt_nachtrag(kopf: str, alt: str | None, neu: str, alt_alle: set[str], neu_alle: set[str]) -> str:
    """Nur was das Modell noch nicht kennt: Zeilen, die schon irgendwo in der alten Anleitung standen, und
    verschobene Zeilen, die weiter gelten, gehen nicht mit."""
    if alt is None:
        kopfzeile, _, rest = neu.partition("\n")
        zeilen = [z for z in rest.splitlines() if z.strip() and z not in alt_alle]
        return "\n".join([kopfzeile.strip(), *zeilen]) if zeilen else ""
    diff = [(art, z) for art, z in _zeilen_diff(alt, neu)
            if not (art == "jetzt" and z in alt_alle) and not (art == "entfällt" and z in neu_alle)]
    zeilen = "\n".join(f"{art}: {z}" for art, z in diff)
    return f"{kopf or 'Anfang'} – nur diese Zeilen sind anders:\n{zeilen}" if zeilen else ""


def anleitung_nachtrag(alt: str, neu: str) -> tuple[str, list[str]]:
    """(Nachtrag, Namen der Abschnitte): was in `neu` anders ist als in `alt` – neue Abschnitte mit ihren neuen
    Zeilen, geänderte nur mit ihren geänderten Zeilen, weggefallene beim Namen. ("", []) bei gleichem Inhalt."""
    if alt == neu:
        return "", []
    a, b = _anleitung_abschnitte(alt), _anleitung_abschnitte(neu)
    geaendert = [k for k in b if a.get(k) != b[k]]
    weg = [k for k in a if k not in b and a[k].strip()]
    if not geaendert and not weg:
        return "", []
    alt_alle, neu_alle = set(alt.splitlines()), set(neu.splitlines())
    teile = [NACHTRAG_KOPF, *(t for k in geaendert
                              if (t := _abschnitt_nachtrag(k, a.get(k), b[k], alt_alle, neu_alle)))]
    if weg:
        teile.append("Nicht mehr gültig: " + ", ".join(k or "Anfang" for k in weg))
    if len(teile) == 1:                                # nur verschoben: nichts Neues für das Modell
        return "", []
    return "\n\n".join(teile), [k or "Anfang" for k in geaendert + weg]


def _abweichung(alt: str, neu: str) -> int:
    """Zeichen, in denen sich zwei Anleitungen unterscheiden: neue und weggefallene Abschnitte ganz, geänderte
    mit ihren geänderten Zeilen."""
    a, b = _anleitung_abschnitte(alt), _anleitung_abschnitte(neu)
    summe = 0
    for k in set(a) | set(b):
        if a.get(k) == b.get(k):
            continue
        if k in a and k in b:
            summe += sum(len(z) for _art, z in _zeilen_diff(a[k], b[k], beide=True))
        else:
            summe += len(a.get(k) or b.get(k) or "")
    return summe


def _ablegen(datei, engine, grund: str) -> str:
    """Unter `_lock`: den Cache von `engine` in den Kontext-Ordner legen. Meldung oder ""."""
    import kontextablage
    name = _name_von(datei)
    if (name is None or not kontextablage.an() or getattr(engine, "_pos", 0) < kontextablage.MIN_TOKEN
            or getattr(engine, "geleert", False) or getattr(engine, "offloaded", False)
            or (not ist_fremd(engine) and gpuzustand.kaputt())):
        return ""
    t0, inhalt, eintrag = time.time(), None, None
    try:
        kennung = _ablage_kennung(name, engine)
        pfad = kontextablage.anlegen(datei, name)
        if pfad is None or kontextablage.schon_da(pfad, kennung, list(engine._keys[:engine._pos])):
            return ""
        inhalt = engine.kontext_sichern()
        if inhalt:
            inhalt["kopf"]["kennung"] = kennung      # verschlüsselt mit drin: beim Holen geprüft
            gespraech, anleitung = _cache_gespraech(engine)
            eintrag = kontextablage.schreiben(pfad, kennung, inhalt["ids"], inhalt["zustaende"], inhalt["frei"],
                                              inhalt["kopf"], inhalt["nutzlast"], gespraech=gespraech,
                                              anleitung=anleitung)
    except Exception as exc:
        _fehler_melden("Kontext ablegen", exc, ist_fremd(engine))
        return ""
    finally:
        roh = inhalt.get("nutzlast") if inhalt else None
        if isinstance(roh, Path):                    # Zwischendatei des llama-servers
            roh.unlink(missing_ok=True)
    if eintrag is None:
        return ""
    text = (f"💾 Gespräch im Kontext-Ordner abgelegt ({grund}): {_de(len(inhalt['ids']))} Token, "
            f"{_de(eintrag['bytes'] / 2**30, 1)} GB in {_de(time.time() - t0, 1)} s")
    _DBG.ereignis(text)
    return text


def _holen(name: str, engine, nachrichten, wechsel: bool, chat=None) -> str:
    """Unter `_lock`: beginnt der Prompt aus `nachrichten` mit einem abgelegten Gespräch, das mehr hält als der
    Cache, den Cache von dort holen. `wechsel`: hält der Cache ein anderes langes Gespräch (andere Chat-Kennung;
    unbekannt: weniger als die Hälfte gemeinsam), wird es vorher abgelegt. Meldungen (Zeilen) oder ""."""
    import kontextablage
    if (modelle().get(name) is None or not hasattr(engine, "chat_format") or not hasattr(engine, "_keys")
            or any(getattr(m, "images", None) for m in nachrichten)):
        return ""
    pfad = ablage_ordner(name)
    kennung = _ablage_kennung(name, engine)
    alt = list(engine._keys[:engine._pos])
    pruefen_wechsel = wechsel and len(alt) >= kontextablage.MIN_TOKEN
    if not pruefen_wechsel and not kontextablage.hat_eintraege(pfad, kennung):
        return ""                                    # nichts abgelegt: den Prompt gar nicht erst zerlegen
    ids = engine.chat_format.encode(nachrichten, add_generation_prompt=False)
    schon = _gemeinsam(alt, ids)
    meldungen = []
    if pruefen_wechsel:
        bekannt, jetzt = _cache_gespraech(engine)[0], chat
        anders = bekannt != jetzt if bekannt is not None and jetzt is not None else schon < len(alt) // 2
        if anders:
            meldungen.append(_ablegen(modelle().get(name), engine, "Gesprächswechsel"))
    treffer = kontextablage.finden(pfad, kennung, ids, schon)
    if treffer is not None:
        t0, roh = time.time(), None
        try:
            if ist_fremd(engine):
                roh = pfad / kontextablage.roh_name()
                inhalt = kontextablage.lesen(pfad, treffer["eintrag"], ziel=roh)
            else:
                inhalt = kontextablage.lesen(pfad, treffer["eintrag"])
            # Der Index ist nicht geschützt: erst der entschlüsselte Inhalt zählt – Kennung und Token bis zur Stelle
            # müssen genau zu diesem Modell und diesem Prompt gehören, sonst fällt die Datei weg.
            if inhalt is not None and inhalt[0].get("kennung") != kennung:
                kontextablage.entfernen(pfad, [treffer["eintrag"]["datei"]])
                inhalt = None
            n = (engine.kontext_laden(inhalt[0], roh if roh is not None else inhalt[1], treffer["pos"], ids)
                 if inhalt is not None else 0)
            del inhalt
        finally:
            if roh is not None:
                roh.unlink(missing_ok=True)
        if n:
            text = (f"💾 {_de(n)} Token aus dem Kontext-Ordner geholt in {_de(time.time() - t0, 1)} s – "
                    "nicht neu gelesen.")
            _DBG.ereignis(text)
            meldungen.append(text)
    return "\n".join(m for m in meldungen if m)


def kontext_holen(name: str, engine, nachrichten, chat=None) -> str:
    """Vor einer Antwort (eigener Thread): _holen unter der Sperre. Während eines Bildes wird nichts geholt und nie
    gewartet – die Antwort wartet dann selbst und sagt es. Ein Fehler stört die Antwort nie – das Modell liest dann
    wie bisher. Meldung oder ""."""
    import kontextablage
    if not kontextablage.an() or _bild_tiefe:
        return ""
    try:
        with _rechnen(engine, lambda: _esc() or _bild_tiefe > 0):
            if _bild_tiefe or _esc():
                return ""
            return _holen(name, engine, nachrichten, wechsel=True, chat=chat)
    except MotorWeg:
        return ""
    except Exception as exc:
        _fehler_melden("Kontext holen", exc, ist_fremd(engine))
        return ""


def beim_beenden(warten_s: float = 10.0) -> str:
    """NemiCLI endet: den Cache des geladenen Modells ablegen (der llama-server endet mit dem Prozess).
    Hintergrund-Arbeit hört auf; auf eine laufende Rechnung wird höchstens `warten_s` gewartet."""
    m = _motor
    if m is None:
        return ""
    _stopp.set()
    try:
        if not _lock.acquire(timeout=warten_s):
            return ""
        try:
            return _ablegen(m[0], m[2], "Beenden") if _motor is m else ""
        finally:
            _lock.release()
    finally:
        _stopp.clear()


def ablage_stand(name: str) -> tuple[Path | None, int, int]:
    """(Kontext-Ordner, abgelegte Gespräche, Bytes) von Modell `name`."""
    import kontextablage
    pfad = ablage_ordner(name)
    return (pfad, *kontextablage.stand(pfad))


def ablage_leeren(name: str) -> int:
    """Alle abgelegten Gespräche von Modell `name` löschen; gibt die Zahl zurück."""
    import kontextablage
    pfad = ablage_ordner(name)
    return kontextablage.entfernen(pfad) if pfad is not None and pfad.is_dir() else 0


VERGLEICH_TOKEN = 64
VERGLEICH_FRAGE = "Erkläre in drei Sätzen, wie ein Regenbogen entsteht."
VERGLEICH_KANDIDATEN = 5
VERGLEICH_DATEI = "motorvergleich.md"


def _rate(n: int, sekunden: float) -> float:
    return n / sekunden if sekunden and sekunden > 0 else 0.0


def motorvergleich(name: str, frage: str = "", n: int = VERGLEICH_TOKEN) -> dict:
    """Dieselbe Frage gierig an den eigenen Motor und an llama.cpp (gleiche Token-Folge, ohne Denken):
    erste abweichende Stelle samt den Kandidaten von llama.cpp und das Tempo beider. Der eigene Motor
    liegt im RAM, solange llama.cpp rechnet. Das Gespräch wird danach einmal neu gelesen."""
    import llamamotor
    import llamareserve
    from ggufengine.chat import Message
    from ggufengine.sampling import SamplerConfig
    if (grund := llamareserve.pruefen()) is not None:
        raise RuntimeError(grund)
    if motor_wahl(name) == LLAMACPP:
        raise RuntimeError("Der Vergleich braucht den eigenen Motor – im /model-Menü das Modell ohne 🦙 wählen.")
    datei = modelle().get(name)
    if datei is None:
        raise RuntimeError(f"Kein lokales Modell '{name}'")
    frage = (frage or VERGLEICH_FRAGE).strip()
    eng = motor(name)
    gierig = SamplerConfig(temperature=0.0, top_k=1, top_p=1.0, repeat_penalty=1.0, dry_multiplier=0.0,
                           quelle="Motorvergleich")
    nachrichten = [Message("user", frage)]
    with _geliehen_gesperrt(eng):
        denken_vorher = eng.chat_format.thinking
        eng.chat_format.thinking = False
        try:
            ids = eng.chat_format.encode(nachrichten, add_generation_prompt=True)
            for _ in eng.chat(nachrichten, reuse=False, checkpoint_system=False, max_tokens=n, sampler=gierig):
                pass
            eigen_ids, eigen_st = list(eng.last_ids), dict(eng.last_stats)
        finally:
            eng.chat_format.thinking = denken_vorher
    with gpu_fuer_bild():                            # das eigene Modell geht so lange in den RAM
        fremd = llamamotor.LlamaCppEngine(str(datei), n_ctx=max(4096, len(ids) + n + 64))
        try:
            lauf = fremd.gierig(ids, n, VERGLEICH_KANDIDATEN)
        finally:
            fremd.leeren()
            fremd.gg.close()
    tok = eng.tokenizer
    fremd_ids = lauf["tokens"]
    stelle = next((i for i, (a, b) in enumerate(zip(eigen_ids, fremd_ids)) if a != b), None)
    if stelle is None and len(eigen_ids) != len(fremd_ids):
        stelle = min(len(eigen_ids), len(fremd_ids))
    kandidaten = []
    if stelle is not None and stelle < len(lauf["kandidaten"]):
        import math
        kandidaten = [(tok.decode([t], skip_special=False) if 0 <= t < tok.n_vocab else "?", math.exp(lp),
                       t == (eigen_ids[stelle] if stelle < len(eigen_ids) else None))
                      for t, lp in lauf["kandidaten"][stelle]]
    zeiten = lauf["timings"]
    ergebnis = {
        "modell": name, "frage": frage, "prompt_token": len(ids), "token": n, "gleich_bis": stelle,
        "eigen_text": tok.decode(eigen_ids), "fremd_text": tok.decode(fremd_ids),
        "eigen_n": len(eigen_ids), "fremd_n": len(fremd_ids),
        "eigen_tok_s": _rate(eigen_st.get("generated", 0), eigen_st.get("decode_seconds", 0)),
        "eigen_lesen_tok_s": _rate(eigen_st.get("prompt_tokens", 0), eigen_st.get("prefill_seconds", 0)),
        "fremd_tok_s": float(zeiten.get("predicted_per_second") or 0.0),
        "fremd_lesen_tok_s": float(zeiten.get("prompt_per_second") or 0.0),
        "eigen_token_dort": (tok.decode([eigen_ids[stelle]], skip_special=False)
                             if stelle is not None and stelle < len(eigen_ids) else None),
        "kandidaten": kandidaten, "build": llamareserve.aktiv(),
    }
    _vergleich_ablegen(ergebnis)
    return ergebnis


def vergleich_zeilen(e: dict) -> list[str]:
    """Das Ergebnis von motorvergleich() als Tabelle für Anzeige und Bericht."""
    gleich = (f"alle {e['eigen_n']} Token gleich" if e["gleich_bis"] is None
              else f"gleich bis Token {e['gleich_bis']} von {max(e['eigen_n'], e['fremd_n'])}")
    zeilen = [f"⚖ Motorvergleich · {e['modell']} · eigener Motor gegen llama.cpp {e['build']} · gierig, "
              f"{e['prompt_token']} Token Frage",
              f"Ergebnis: {gleich}",
              "| | Eigener Motor | llama.cpp |", "|---|---|---|",
              f"| Schreiben | {e['eigen_tok_s']:.1f} Token/s | {e['fremd_tok_s']:.1f} Token/s |",
              f"| Lesen | {e['eigen_lesen_tok_s']:.0f} Token/s | {e['fremd_lesen_tok_s']:.0f} Token/s |"]
    if e["gleich_bis"] is not None and e["kandidaten"]:
        zeilen.append(f"An der Stelle schrieb der eigene Motor {e['eigen_token_dort']!r}; llama.cpp hätte gewählt:")
        zeilen += [f"  {'➜' if eigen else ' '} {text!r}  {p * 100:.1f} %" for text, p, eigen in e["kandidaten"]]
    zeilen += [f"Eigener Motor: {e['eigen_text'][:300]}", f"llama.cpp: {e['fremd_text'][:300]}"]
    return zeilen


def _vergleich_ablegen(e: dict) -> None:
    """Hängt das Ergebnis an Debugbericht/motorvergleich.md an (zum Nachlesen und Auswerten)."""
    try:
        import debugbericht
        pfad = debugbericht.ordner() / VERGLEICH_DATEI
        pfad.parent.mkdir(parents=True, exist_ok=True)
        if pfad.is_file() and pfad.stat().st_size > 1 << 20:
            pfad.unlink()
        with open(pfad, "a", encoding="utf-8") as f:
            f.write(f"\n## {time.strftime('%Y-%m-%d %H:%M')}\n\n" + "\n".join(vergleich_zeilen(e)) + "\n")
    except Exception as exc:
        _DBG.fehler("Motorvergleich ablegen", exc)


def werkzeug_block_fertig(text: str) -> bool:
    """Steht im Text ein vollständiger Werkzeug-Block?"""
    return _BLOCK_FERTIG.search(text) is not None


def _bild_aus_uri(uri: str):
    """data:image/…;base64,… -> PIL-Bild (aufgerichtet, Transparenz auf Weiß)."""
    import base64
    import io
    from PIL import Image
    import vision
    kopf, _, daten = uri.partition(",")
    if not kopf.startswith("data:image/") or ";base64" not in kopf:
        raise ValueError("kein Bild (data:image/…;base64 erwartet)")
    return vision.aufrecht(Image.open(io.BytesIO(base64.b64decode(daten))))


def _kodieren(engine, uris: list[str]) -> list:
    """Bilder -> Embeddings; der Bild-Encoder ist nur dafür auf der GPU – nicht, während ein Bild entsteht."""
    with _rechnen(engine, _esc):
        if _bild_tiefe:                              # ESC, während auf das Bild gewartet wurde
            raise MotorWeg("Bild ansehen abgebrochen")
        return [engine.encode_image(_bild_aus_uri(u)) for u in uris]


def _gedaechtnis(frage: str) -> str:
    """Gedächtnis-Treffer zur Nachricht aus der Suche der Runde (persona, läuft schon seit dem Absenden im
    Hintergrund, gewartet wird höchstens GS.TREFFER_WARTEN_S). Bei Kurzem ohne Frage keine, bei Werkzeug-
    Ergebnissen auch nicht – die Treffer stehen schon an der Nachricht der Runde."""
    if GS.ohne_treffer(frage) or GS.ist_ergebnis(frage):
        return ""
    try:
        import persona
        return persona.gedaechtnis_treffer(frage, GS.TREFFER_WARTEN_S) or ""
    except Exception:
        return ""
