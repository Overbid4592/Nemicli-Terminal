"""
bildmotoren - Bild-Modelle neben Krea 2, je Bauart ein eigener Motor.

Ordner `KI-Modelle/KI-Bild/BildgenKI/` (früher `Models/Bildmodelle/` im Daten- und Programmordner):

    <Name>/                Modell: eine .safetensors (auch in Teilen) oder .gguf mit dem DiT und das Zubehör,
                           lose daneben oder in Unterordnern (auch split_files/, text_encoder/, tokenizer_2/ …)
    <datei>.gguf|.safetensors   ein DiT direkt im Ordner zählt ebenso als Modell
    text_encoders/ vae/ tokenizer/   geteilt von allen Modellen (freiwillig)

Gesucht wird im Modellordner, dann in den geteilten Ordnern, dann bei den Nachbarn (auch Krea 2).
Die Bauart wird an den Tensornamen erkannt, nicht am Dateinamen; Text-Encoder und VAE an ihrer
Form, Tokenizer am Inhalt. Bekannte Dateien (Liste je Bauart) werden einmal je Dateistand per SHA-256 geprüft;
eine Abweichung sperrt die Datei. Unbekannte Dateien laufen, gelten aber als ungeprüft.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from bildordner import ORDNERNAMEN, flux2_art, ist_lora_ordner

from . import chroma, flux1, flux2, qwenimage, sd, zimage
from .gewichte import FormatFehler, ist_folgeteil, namen, ohne_praefix

try:
    from paths import INSTALL as _INSTALL, ROOT as _ROOT
except Exception:
    _ROOT = _INSTALL = Path(__file__).resolve().parents[2]

BAUARTEN = {"zimage": zimage, "flux2": flux2, "qwenimage": qwenimage, "flux1": flux1, "chroma": chroma, "sd": sd}
try:
    import modellorte as _MO
    ORDNER = _MO.orte("bild")                          # KI-Modelle/KI-Bild/BildgenKI, dann frühere Orte
    _KREA = _MO.KREA
except Exception:                                      # Selbsttest ohne Bootstrap
    ORDNER, _KREA = [_ROOT / "Models" / "Bildmodelle", _INSTALL / "Models" / "Bildmodelle"], "Krea2"
# Unterordner, die kein eigenes Modell dieser Motoren sind (Krea 2 hat einen eigenen Motor)
GETEILT = ("text_encoders", "vae", "tokenizer", "tokenizer_t5", "tokenizer_clip")
FREMD = (_KREA,)
# Ordner, die Modelle nur sammeln (ComfyUI-Aufteilung): ihr Name ist kein Modellname
SAMMEL = ("diffusion_models", "unet", "checkpoints", "split_files")
GETEILT_AUCH = ("text_encoder", "text_encoder_2", "tokenizer_2", "clip", "split_files")   # so heißen sie im Original
TIEFE = 3                                              # so viele Ebenen unter dem Modellordner
TRENNER = " · "                                        # „Ordner · Datei“, wenn ein Ordner mehrere Modelle enthält
GEPRUEFT = ".geprueft.json"
BACKEND = "motor"
MAX_KANTE = 2048
ENTLADEN_NACH = 300


# ===========================================================================
#  Finden
# ===========================================================================

def ordner() -> Path:
    """Der erste vorhandene Bildmodell-Ordner (sonst der neue Ort)."""
    for o in ORDNER:
        if o.is_dir():
            return o
    return ORDNER[0]


def bauart_von(pfad: Path) -> str | None:
    try:
        k = ("bauart", str(pfad), pfad.stat().st_mtime_ns)
    except OSError:
        return None
    if k not in _PASST:
        alle, _ = ohne_praefix(namen(pfad))
        _PASST[k] = next((name for name, modul in BAUARTEN.items() if modul.erkennen(alle)), None)
    return _PASST[k]


def _kandidaten(d: Path) -> list[Path]:
    if not d.is_dir():
        return []
    return [p for p in sorted(d.iterdir())
            if p.is_file() and p.suffix.lower() in (".gguf", ".safetensors") and not ist_folgeteil(p)]


def _baum(d: Path, tiefe: int = TIEFE) -> list[Path]:
    """`d` und seine Unterordner, die oberen zuerst; versteckte bleiben außen vor."""
    try:
        if not d.is_dir():
            return []
        aus, ebene = [d], [d]
        for _ in range(tiefe):
            ebene = [x for e in ebene for x in sorted(e.iterdir()) if x.is_dir() and not x.name.startswith(".")
                     and not ist_lora_ordner(x.name)]
            aus += ebene
        return aus
    except OSError:
        return []


def _stamm(p: Path) -> str:
    return re.sub(r"-00001-of-\d{5}$", "", p.stem)


_CACHE: dict = {}


def modelle() -> dict[str, dict]:
    """Name -> {name, bauart, dit, ordner} aller erkannten Bild-Modelle."""
    stand = []
    for o in ORDNER:
        if o.is_dir():
            stand += [(str(p), p.stat().st_mtime_ns) for p in o.rglob("*") if p.suffix.lower()
                      in (".gguf", ".safetensors")]
    schluessel = tuple(sorted(stand))
    if _CACHE.get("schluessel") == schluessel:
        return _CACHE["modelle"]
    aus: dict[str, dict] = {}
    for o in ORDNER:
        if not o.is_dir():
            continue
        for p in _kandidaten(o):
            if (b := bauart_von(p)) and p.stem not in aus:
                aus[p.stem] = {"name": p.stem, "bauart": b, "dit": p, "ordner": o}
        for unter in sorted(x for x in o.iterdir() if x.is_dir() and x.name not in GETEILT + FREMD):
            funde = [(p, b) for d in _baum(unter) for p in _kandidaten(d) if (b := bauart_von(p))]
            sammel = unter.name in SAMMEL
            for p, b in funde:
                name = (_stamm(p) if sammel else unter.name if len(funde) == 1
                        else f"{unter.name}{TRENNER}{_stamm(p)}")
                if name in aus:
                    name += p.suffix
                if name not in aus:
                    aus[name] = {"name": name, "bauart": b, "dit": p, "ordner": o if sammel else unter}
    _CACHE.update(schluessel=schluessel, modelle=aus)
    return aus


_PASST: dict = {}                     # (pfad, mtime, prüfung) -> bool: Dateiköpfe nur einmal lesen


def _passt(p: Path, passt, dit: Path) -> bool:
    try:
        k = (str(p), p.stat().st_mtime_ns, passt, str(dit), dit.stat().st_mtime_ns)
        if k not in _PASST:
            _PASST[k] = bool(passt(p, dit))
        return _PASST[k]
    except Exception:
        return False


def _krea_ordner() -> list[Path]:
    try:
        import krea
        return list(krea.KREA_DIRS)
    except Exception:
        return []


def _orte(m: dict, art: str) -> list[Path]:
    """Wo Zubehör liegen darf, der Reihe nach: Modellordner, geteilte Ordner, Nachbarn. `art` zuerst."""
    eigen = [m["ordner"] / art, *_baum(m["ordner"])] if m["ordner"] not in ORDNER else []
    geteilt = [o / art for o in ORDNER] + [d for o in ORDNER for n in GETEILT + GETEILT_AUCH for d in _baum(o / n)]
    nachbarn = [d for x in [*(n["ordner"] for n in modelle().values() if n["ordner"] not in ORDNER), *_krea_ordner(),
                            *(o / n for o in ORDNER for n in ORDNERNAMEN)] for d in _baum(x)]
    return list(dict.fromkeys([*eigen, *geteilt, *ORDNER, *nachbarn]))


def _suche(m: dict, art: str, passt, extra: list | None = None) -> Path | None:
    """Zubehör (text_encoders/vae), das zum DiT passt – erkannt an der Form, nicht am Namen."""
    for o in [*_orte(m, art), *(extra or [])]:
        for p in _kandidaten(o):
            if p != m["dit"] and _passt(p, passt, m["dit"]):
                return p
    return None


_TOK_ART: dict = {}


def tokenizer_art(d: Path) -> str | None:
    """„qwen3“, „qwen2“, „t5“, „clip“ oder None – am Inhalt, denn im Original heißen sie alle „tokenizer“."""
    da = {n: d / n for n in ("tokenizer.json", "vocab.json", "merges.txt", "tokenizer_config.json") if (d / n).is_file()}
    try:
        k = (str(d), tuple((n, p.stat().st_mtime_ns) for n, p in da.items()))
        if k in _TOK_ART:
            return _TOK_ART[k]
        ganz = da["tokenizer.json"].read_bytes() if "tokenizer.json" in da else b""
        paar = "vocab.json" in da and "merges.txt" in da
        cfg = da["tokenizer_config.json"].read_bytes() if "tokenizer_config.json" in da else b""
        if b'"Unigram"' in ganz:
            art = "t5"
        elif paar and b"<|startoftext|>" in da["vocab.json"].read_bytes():
            art = "clip"
        elif b"<|im_start|>" in (ganz or (cfg if paar else b"")):
            art = "qwen3" if b"<think>" in (ganz or cfg) else "qwen2"
        else:
            art = None
    except OSError:
        return None
    _TOK_ART[k] = art
    return art


def _tokenizer(m: dict, art: str) -> Path:
    """Ordner des Tokenizers: am Inhalt erkannt, sonst der mit dem passenden Namen; fehlt er, der Ort dafür."""
    modul = BAUARTEN[m["bauart"]]
    soll = {"tokenizer_t5": ("t5",), "tokenizer_clip": ("clip",)}.get(art, getattr(modul, "TOKENIZER_ART", ("qwen3", "qwen2")))
    orte = _orte(m, art)
    unklar = [o for o in orte if o.name == art and tokenizer_art(o) is None
              and any((o / n).is_file() for n in ("tokenizer.json", "vocab.json"))]
    erkannt = [o for o in orte if tokenizer_art(o) in soll]
    eigen = [o for o in unklar if m["ordner"] in o.parents and m["ordner"] not in ORDNER]
    fehlt = m["ordner"] / art
    if tokenizer_art(fehlt) is not None:               # dort liegt schon der eines anderen Text-Encoders
        fehlt = m["ordner"] / f"{art}_{soll[0]}"
    return next(iter([*eigen, *erkannt, *unklar]), fehlt)


def teile(name: str | None = None) -> dict:
    """dit, text, vae, tokenizer und bauart des Modells."""
    m = modelle().get(name or gewaehlt() or "")
    if m is None:
        return {}
    modul = BAUARTEN[m["bauart"]]
    aus = {"name": m["name"], "bauart": m["bauart"], "dit": m["dit"],
           "ordner": m["ordner"], "text": None, "vae": None}
    if not hasattr(modul, "eigene_teile"):
        aus.update(text=_suche(m, "text_encoders", modul.text_passt),
                   vae=_suche(m, "vae", modul.vae_passt, getattr(modul, "vae_orte", list)()))
    if hasattr(modul, "clip_passt"):
        aus["clip"] = _suche(m, "text_encoders", modul.clip_passt)
    if hasattr(modul, "eigene_teile"):                 # ganzer Checkpoint: Text-Encoder und VAE stecken darin
        aus.update(modul.eigene_teile(m["dit"]))
    for art in ("tokenizer",) + tuple(getattr(modul, "TOKENIZER", {})):
        aus[art] = _tokenizer(m, art)
    return aus


def _kurz(p: Path) -> str:
    for o in ORDNER:
        if p.is_relative_to(o):
            return p.relative_to(o).as_posix()
    return str(p)


def bericht() -> list[tuple[str, str | None, list[str]]]:
    """Je Modell (Name, was fehlt oder None, Zeilen „Teil: Fundort“); zuletzt Dateien, die kein Modell nutzt."""
    aus, benutzt = [], set()
    for name in modelle():
        t = teile(name)
        zeilen = []
        for art, nett in (("dit", "Modell"), ("text", "Text-Encoder"), ("clip", "CLIP"), ("vae", "VAE")):
            if t.get(art) is not None:
                benutzt.add(t[art])
                zeilen.append(f"{nett}: {_kurz(t[art])}")
        aus.append((name, missing_reason(name), list(dict.fromkeys(zeilen))))
    fremd = [d for o in ORDNER for n in FREMD for d in _baum(o / n)]
    import krea
    krea_dits = set(krea.discover().values())
    rest = [p for o in ORDNER for d in _baum(o, TIEFE + 1) if d not in fremd for p in _kandidaten(d)
            if p not in benutzt and p not in krea_dits]
    if rest:
        aus.append(("Von keinem Modell genutzt", None, [_kurz(p) for p in dict.fromkeys(rest)]))
    return aus


# ===========================================================================
#  Wahl
# ===========================================================================

def gewaehlt() -> str | None:
    try:
        import config
        g = config.load().get("bild_motor_modell") or None
    except Exception:
        g = None
    alle = modelle()
    if g and g not in alle:                             # der Ordner enthält inzwischen mehrere Modelle
        ordner_, _, datei = g.partition(TRENNER)        # … oder nur noch eines, oder die Datei wurde einsortiert
        g = (next((n for n in alle if n.startswith(g + TRENNER)), None)
             or next((n for n, m in alle.items() if _stamm(m["dit"]) == (datei or ordner_)), None)
             or (ordner_ if ordner_ in alle else None))
    return g if g in alle else next(iter(alle), None)


def waehlen(name: str) -> None:
    import config
    config.update(bild_motor_modell=name, bild_backend=BACKEND)


def titel(name: str | None = None) -> str:
    m = modelle().get(name or gewaehlt() or "")
    if m is None:
        return "?"
    modul = BAUARTEN[m["bauart"]]
    return f"{modul.SYMBOL} {modul.TITEL}"


def vorgaben(name: str | None = None) -> dict:
    """Schritte, Größe (und CFG) des Modells – je Fassung (z. B. destilliert oder „base“)."""
    m = modelle().get(name or gewaehlt() or "")
    if m is None:
        return dict(zimage.STANDARD)
    return BAUARTEN[m["bauart"]].vorgaben(m["dit"])


def nimmt_gegenprompt(name: str | None = None) -> bool:
    m = modelle().get(name or gewaehlt() or "")
    return bool(m) and bool(getattr(BAUARTEN[m["bauart"]], "NEGATIV", False))


def schritte(name: str | None = None) -> int:
    """Gespeicherte Schrittzahl der Bauart (`bild_<bauart>_schritte`), sonst die Vorgabe des Modells."""
    m = modelle().get(name or gewaehlt() or "")
    bauart = m["bauart"] if m else "zimage"
    modul = BAUARTEN[bauart]
    standard = vorgaben(name)["schritte"]
    if m and hasattr(modul, "config_name"):
        bauart = modul.config_name(m["dit"])
    try:
        import config
        n = int(config.load().get(f"bild_{bauart}_schritte") or standard)
    except Exception:
        n = standard
    lo, hi = modul.SCHRITTE
    return min(max(n, lo), hi)


# ===========================================================================
#  Prüfen
# ===========================================================================

PRUEF_TAKT = 256 << 20                   # so oft (Bytes) beim Prüfen Fortschritt melden und ESC prüfen


def _abbruch_pruefen() -> None:
    try:
        import notstopp
    except Exception:                    # Selbsttest ohne core/ im Pfad
        return
    notstopp.pruefen()


def _sha256(pfad: Path, on_status=None) -> str:
    h = hashlib.sha256()
    gesamt = max(1, pfad.stat().st_size)
    gelesen, naechste = 0, PRUEF_TAKT
    with open(pfad, "rb") as f:
        for stueck in iter(lambda: f.read(1 << 22), b""):
            h.update(stueck)
            gelesen += len(stueck)
            if gelesen >= naechste:
                naechste += PRUEF_TAKT
                _abbruch_pruefen()
                if on_status:
                    on_status(f"Prüfe {pfad.name} (SHA-256, einmalig) … {min(100, gelesen * 100 // gesamt)} %")
    return h.hexdigest()


def _bekannt(pfad: Path) -> tuple | None:
    for modul in BAUARTEN.values():
        if pfad.name in modul.BEKANNT:
            return modul.BEKANNT[pfad.name]
    return None


def geprueft(pfad: Path) -> bool | None:
    """True: bekannt und geprüft · False: Abweichung · None: unbekannt oder noch nicht geprüft."""
    soll = _bekannt(pfad)
    if soll is None:
        return None
    if pfad.stat().st_size != soll[0]:
        return False
    try:
        stand = json.loads((pfad.parent / GEPRUEFT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    st = pfad.stat()
    return True if stand.get(pfad.name) == [st.st_size, st.st_mtime_ns, soll[1]] else None


def pruefen(pfad: Path, on_status=None) -> None:
    """Bekannte Datei: SHA-256 einmal je Dateistand prüfen; wirft bei Abweichung."""
    soll = _bekannt(pfad)
    if soll is None or geprueft(pfad):
        return
    st = pfad.stat()
    if st.st_size != soll[0]:
        raise RuntimeError(f"{pfad.name}: Größe stimmt nicht ({st.st_size:,} statt {soll[0]:,} Bytes) – "
                           "unvollständig oder eine andere Datei".replace(",", "."))
    if on_status:
        on_status(f"Prüfe {pfad.name} (SHA-256, einmalig) …")
    if _sha256(pfad, on_status) != soll[1]:
        raise RuntimeError(f"{pfad.name}: SHA-256 stimmt nicht – beschädigt oder verändert. Bitte neu laden.")
    merker = pfad.parent / GEPRUEFT
    try:
        stand = json.loads(merker.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        stand = {}
    stand[pfad.name] = [st.st_size, st.st_mtime_ns, soll[1]]
    try:
        merker.write_text(json.dumps(stand, indent=1), encoding="utf-8")
    except OSError:
        pass


def missing_reason(name: str | None = None) -> str | None:
    """None, wenn das Modell malen kann – sonst, was fehlt."""
    for mod, nett in (("torch", "PyTorch"), ("safetensors", "safetensors"), ("tokenizers", "tokenizers"),
                      ("PIL", "Pillow"), ("numpy", "numpy")):
        try:
            __import__(mod)
        except Exception:
            return f"Es fehlt: {nett}."
    if not modelle():
        return f"Kein Bild-Modell in {ordner()}."
    t = teile(name)
    if not t:
        return f"Bild-Modell '{name}' nicht gefunden."
    modul = BAUARTEN[t["bauart"]]
    if hasattr(modul, "eigene_teile") and (t["text"] is None or t["vae"] is None):
        return f"{t['dit'].name}: {modul.ZUBEHOER['text' if t['text'] is None else 'vae']}"
    if t["text"] is None:
        return f"Text-Encoder fehlt: {modul.ZUBEHOER['text']} nach {t['ordner']}"
    if t["vae"] is None:
        return f"VAE fehlt: {modul.ZUBEHOER['vae']} nach {t['ordner']}"
    if "clip" in t and t["clip"] is None:
        return f"CLIP fehlt: {modul.ZUBEHOER['clip']} nach {t['ordner']}"
    for art, inhalt in getattr(modul, "TOKENIZER", {}).items():
        if not any((t[art] / d).exists() for d in ("tokenizer.json", "vocab.json")):
            return f"Tokenizer fehlt: {t[art]} ({inhalt})"
    if not hasattr(modul, "TOKENIZER") and t["text"].suffix.lower() != ".gguf":
        from .textenc import tokenizer_da
        if not tokenizer_da(t["tokenizer"]):
            return (f"Tokenizer fehlt: {t['tokenizer']} (tokenizer.json) – oder den Text-Encoder als .gguf "
                    "nehmen, dort steckt er drin")
    for p in (t["dit"], t["text"], t["vae"], t.get("clip")):
        if p is not None and geprueft(p) is False:
            return f"{p.name}: Größe stimmt nicht – unvollständig oder eine andere Datei."
    return None


# ===========================================================================
#  Malen
# ===========================================================================

def _entladen_nach() -> float:
    try:
        import config
        return float(config.load().get("bild_motor_entladen", ENTLADEN_NACH))
    except Exception:
        return float(ENTLADEN_NACH)


def entladen() -> None:
    from . import gemeinsam
    gemeinsam.entladen()


def im_ram() -> list[str]:
    from . import gemeinsam
    return gemeinsam.im_ram()


# ===========================================================================
#  LoRAs aus der Ablage (loraablage) – für alle Bauarten dieser Motoren
# ===========================================================================

LORAS_MAX = 3                                          # LoRAs je Bild
MINDESTANTEIL = 0.5                                    # so viele Schichten einer LoRA muss das Modell kennen
# Dateiformen, die der wahren Form der Matrix entsprechen (gepackte Formate wie NVFP4 speichern weniger Spalten)
_ECHTE_FORM = frozenset({"F16", "BF16", "F32", "F64", "F8_E4M3", "F8_E5M2", "I8"})


def lora_bauart(name: str | None = None) -> str | None:
    """Bauart der LoRA-Ablage, die zum Modell passt (sdxl, sd15, flux1, flux2klein4b, zimage …)."""
    m = modelle().get(_aufloesen(name) or "")
    if m is None:
        return None
    if m["bauart"] == "flux2":
        return flux2_art(m["dit"])
    return sd.art_von(m["dit"]) if m["bauart"] == "sd" else m["bauart"]


def _schichten(dit: Path) -> tuple[set[str], dict[str, tuple]]:
    """(Schichtnamen des Bildnetzes ohne Vorsatz und „.weight“, {Name: wahre Form}) – nur aus den Dateiköpfen."""
    from .gewichte import st_kopf, teile_von
    roh: dict[str, tuple] = {}
    if dit.suffix.lower() == ".gguf":
        roh = namen(dit)                                   # GGUF nennt die logische Form, auch gepackt
    else:
        for teil in teile_von(dit):
            for k, v in st_kopf(teil).items():
                if k != "__metadata__" and isinstance(v, dict):
                    roh[k] = tuple(v.get("shape", ())) if v.get("dtype") in _ECHTE_FORM else ()
    alle, _ = ohne_praefix(roh)
    gewichte = {k[:-len(".weight")]: f for k, f in alle.items() if k.endswith(".weight")}
    return set(gewichte), {k: f for k, f in gewichte.items() if f}


def loras_lesen(dit: Path, loras: list[tuple[Path, float]], faltung: bool = False) -> tuple[dict, list[str]]:
    """{Schichtname: [lora.Teil …]} für lora.aktiv und Hinweise (übersprungene Teile). Passt eine LoRA nicht zum
    Modell (zu wenige Schichten bekannt, andere Form, nicht unterstützte Bauart): RuntimeError."""
    import lora as L
    if len(loras) > LORAS_MAX:
        raise RuntimeError(f"Höchstens {LORAS_MAX} LoRAs je Bild")
    namen_, formen = _schichten(dit)
    schichten: dict[str, list] = {}
    hinweise: list[str] = []
    for pfad, staerke in loras:
        try:
            teile_, info = L.fremd_lesen(pfad, namen_, formen=formen, lycoris=True, faltung=faltung)
        except L.LoraFehler as e:
            raise RuntimeError(f"LoRA {pfad.stem}: {e}") from None
        gesamt = info["schichten"] + info["unbekannt"]
        if not teile_ or info["schichten"] < MINDESTANTEIL * gesamt:
            raise RuntimeError(f"LoRA {pfad.stem} passt nicht zu diesem Modell ({info['schichten']} von {gesamt} "
                               "Schichten bekannt) – sie gehört zu einem anderen Grundmodell oder einer anderen "
                               "Schreibweise")
        for name, teil in teile_.items():
            schichten.setdefault(name, []).append(L.als_teil(teil, staerke))
        if info["unbekannt"]:
            hinweise.append(f"{pfad.stem}: {info['unbekannt']} Schichten gibt es in diesem Modell nicht, übersprungen")
        if info["text_encoder"]:
            hinweise.append(f"{pfad.stem}: Teil für den Text-Encoder übersprungen")
    return schichten, hinweise


def generate(prompt: str, *, model: str | None = None, steps: int | None = None,
             size: tuple[int, int] | None = None, seed: int | None = None, on_status=None,
             neg: str | None = None, loras: list | None = None, cfg: float | None = None,
             ueber: dict | None = None) -> str:
    """Malt EIN Bild mit dem gewählten Bild-Modell und gibt den Pfad zurück. Blockiert.
    `neg`: Gegen-Prompt – nur Bauarten mit NEGATIV nehmen ihn (dort kommt er zum festgenagelten dazu).
    `loras`: freigegebene LoRAs aus der Ablage [(Pfad, Stärke)] (loraablage.aufloesen) – sie rechnen neben den
    Gewichten mit, die Gewichte selbst bleiben unverändert. `cfg`: nur Bauarten mit CFG (z. B. eine Tempo-LoRA).
    `ueber`: shift, sampler, zeitplan, negativ für dieses Bild statt der gespeicherten (nur Bauarten mit `werte`);
    `negativ` ersetzt den gespeicherten Gegen-Prompt, `neg` kommt dazu."""
    import bildsperre
    prompt, neg = bildsperre.pruefen(prompt, neg)          # feste Grenzen, vor jedem Motor
    from . import gemeinsam
    name = _aufloesen(model)
    grund = missing_reason(name)
    if grund:
        raise RuntimeError(grund)
    t = teile(name)
    modul = BAUARTEN[t["bauart"]]
    n = int(steps or schritte(name))
    lo, hi = modul.SCHRITTE
    n = min(max(n, lo), hi)
    W, H = size or vorgaben(name)["groesse"]
    raster = int(getattr(modul, "RASTER", 16))
    W = (min(max(int(W), 256), MAX_KANTE) // raster) * raster
    H = (min(max(int(H), 256), MAX_KANTE) // raster) * raster
    if seed is None:
        seed = int(time.time() * 1000) & 0x7FFFFFFF

    import inspect
    import lora as L
    import notstopp
    loras = [(Path(pf), float(st)) for pf, st in (loras or [])]
    schichten, hinweise = loras_lesen(t["dit"], loras, faltung=t["bauart"] == "sd") if loras else ({}, [])
    for h in hinweise:
        if on_status:
            on_status(h)
    fehler, abbruch = None, False
    with gemeinsam.SPERRE:
        gemeinsam.uhr_halt()
        gemeinsam.durchgang_beginnt()
        try:
            for p in (t["dit"], t["text"], t["vae"], t.get("clip")):
                if p is not None:
                    pruefen(p, on_status)
            device, dtype = gemeinsam.geraet()
            extra = {"neg": neg} if neg and getattr(modul, "NEGATIV", False) else {}
            if hasattr(modul, "werte"):                 # alles einstellbar: je Bild, sonst aus der Config
                extra = modul.werte({**(ueber or {}), "cfg": cfg}, t["dit"])
                neg = extra["negativ"] = ", ".join(dict.fromkeys(x for x in (neg, extra["negativ"]) if x))
            elif cfg is not None and "cfg" in inspect.signature(modul.malen).parameters:
                extra["cfg"] = float(cfg)
            with L.aktiv(schichten):
                arr = modul.malen(prompt, t, schritte=n, breite=W, hoehe=H, seed=seed,
                                  device=device, dtype=dtype, on_status=on_status, **extra)
        except FormatFehler as e:
            fehler = str(e)
        except Exception as e:
            fehler = f"{type(e).__name__}: {e}"         # nur der Text: der Traceback hielte Tensoren fest
        except notstopp.Abgebrochen:
            abbruch = True                              # ESC: erst aufräumen, dann ohne Traceback weiter
        finally:                                        # auch bei Strg+C und Beenden
            try:
                gemeinsam.aufraeumen()
            except Exception:
                pass
            gemeinsam.uhr_neu(_entladen_nach())
        if abbruch:
            raise notstopp.Abgebrochen()
        if fehler:
            raise RuntimeError(f"{modul.TITEL}: {fehler}")
        gemeinsam.fremde_freigeben()

    from PIL import Image, PngImagePlugin
    import profilordner as _profil
    out = _profil.bild_ziel(_ROOT / "Bilder", ".png")
    meta = PngImagePlugin.PngInfo()
    import loraablage
    meta.add_text("prompt", loraablage.ohne_loras(prompt))        # LoRA-Spuren nur im Malprompt
    meta.add_text("model", t["name"])
    if neg and getattr(modul, "NEGATIV", False):
        meta.add_text("neg", " ".join(str(neg).split())[:2000])
    rechnung = "".join(f", {k}={extra[k]}" for k in ("sampler", "zeitplan") if k in extra)
    if "shift" in extra:
        rechnung += f", shift={extra['shift']:g}"
    meta.add_text("params", f"steps={n}, size={W}x{H}, seed={seed}, backend={t['bauart']}"
                  + (f", cfg={float(extra['cfg']):g}" if "cfg" in extra else "") + rechnung)
    import bildstempel
    bildstempel.speichern(arr, out, meta)
    return str(out)


def _aufloesen(model: str | None) -> str | None:
    """Ein ungenauer Name soll das Bild nicht verhindern: Teilstring, sonst das gewählte Modell."""
    alle = modelle()
    if model and model not in alle:
        kurz = Path(str(model).replace("\\", "/")).stem.lower()
        treffer = [k for k in alle if kurz and kurz in k.lower()]
        model = treffer[0] if len(treffer) == 1 else None
    return model or gewaehlt()


# ===========================================================================
#  Ordner-Hinweis
# ===========================================================================

LIES_MICH = """\
=== Welches Modell braucht welche Dateien? ===

Regel: ein Ordner je Modell, darin alle Teile. Die Namen der Unterordner sind frei,
auch die aus dem Original gehen (split_files/, text_encoder/, tokenizer_2/ ...).
NemiCLI erkennt jede Datei am Inhalt. Was im Ordner fehlt, sucht es in den geteilten
Ordnern (text_encoders/, vae/, tokenizer/ ...) und bei den Nachbarn: Was ein Modell
schon hat, muss das naechste nicht noch einmal haben.
Pruefen: /bildmodel -> Ordner pruefen.

Z-Image-Turbo (9 Schritte, CFG 1):
  Z-Image/z_image_turbo_bf16.safetensors       (oder NVFP4, oder eine GGUF Q4…Q8)
  Z-Image/text_encoders/qwen_3_4b.safetensors  (oder Qwen3-4B-Q8_0.gguf)
  Z-Image/vae/ae.safetensors
  Z-Image/tokenizer/tokenizer.json             (geht auch der von Krea 2; bei GGUF unnoetig)
  von: huggingface.co/Comfy-Org/z_image_turbo, Tokenizer: huggingface.co/Tongyi-MAI/Z-Image-Turbo

FLUX.2 klein 4B oder 9B (4 Schritte; „base“ im Namen: 50 Schritte mit CFG 4):
  FLUX.2-klein-4B/flux-2-klein-4b.safetensors          (oder FP8, oder eine GGUF Q2…Q8)
  FLUX.2-klein-4B/text_encoders/qwen_3_4b.safetensors  (9B: qwen_3_8b.safetensors oder Qwen3-8B-Q8_0.gguf)
  FLUX.2-klein-4B/vae/flux2-vae.safetensors            (eigene VAE, nicht ae.safetensors)
  FLUX.2-klein-4B/tokenizer/tokenizer.json             (wie bei Z-Image)
  von: huggingface.co/Comfy-Org/Flux-2-Klein-4B · 9B nur nach Anmeldung und Zustimmung zur Lizenz

FLUX.1 dev, schnell und Abwandlungen (dev 28, schnell 4 Schritte):
  FLUX.1/flux1-dev.safetensors                (oder eine GGUF Q4…Q8)
  FLUX.1/text_encoders/t5xxl_fp8_e4m3fn_scaled.safetensors   (oder t5-v1_1-xxl-encoder-Q8_0.gguf)
  FLUX.1/text_encoders/clip_l.safetensors
  FLUX.1/vae/ae.safetensors                   (dieselbe wie bei Z-Image)
  FLUX.1/tokenizer_t5/tokenizer.json          (T5)
  FLUX.1/tokenizer_clip/vocab.json + merges.txt    (CLIP)
  von: huggingface.co/black-forest-labs (nur nach Anmeldung), huggingface.co/comfyanonymous/flux_text_encoders

Chroma (z. B. Chroma1-HD) - wie FLUX.1, aber ohne CLIP:
  Chroma/Chroma1-HD.safetensors                (oder eine GGUF)
  Chroma/text_encoders/t5xxl_fp8_e4m3fn_scaled.safetensors
  Chroma/vae/ae.safetensors
  Chroma/tokenizer_t5/tokenizer.json           (aus FLUX.1, Ordner tokenizer_2 - bei Chroma selbst fehlt sie)
  von: huggingface.co/lodestones/Chroma1-HD

Qwen-Image und Qwen-Image-2512 (20B, CFG 4 - bei wenig Grafikspeicher eine GGUF Q4_K_M):
  Qwen-Image/qwen_image_2512_fp8_e4m3fn.safetensors   (oder NVFP4, oder eine GGUF)
  Qwen-Image/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors   (oder Qwen2.5-VL-7B-Instruct-Q8_0.gguf)
  Qwen-Image/vae/qwen_image_vae.safetensors     (dieselbe wie bei Krea 2)
  Qwen-Image/tokenizer/vocab.json + merges.txt + tokenizer_config.json
  von: huggingface.co/Comfy-Org/Qwen-Image_ComfyUI, Tokenizer: huggingface.co/Qwen/Qwen-Image

Stable Diffusion (SDXL und SD 1.5) - ein ganzer Checkpoint, CLIP und VAE stecken darin:
  SDXL/<checkpoint>.safetensors
  SDXL/tokenizer_clip/vocab.json + merges.txt   (CLIP, derselbe wie bei FLUX.1)
  von: Tokenizer aus huggingface.co/stabilityai/stable-diffusion-xl-base-1.0
  Gegen-Prompt und CFG: Einstellungen bild_sd_negativ, bild_sd_sdxl_cfg (5) und bild_sd_sd15_cfg (7).

Liegen zwei Modelle in einem Ordner, heissen sie „Ordner · Datei“.
Bekannte Dateien prüft NemiCLI vor dem ersten Laden per SHA-256.

Wenig Grafikspeicher? Eine GGUF (Q4_K_M) nehmen. Was nicht auf die Karte passt,
schiebt NemiCLI Block für Block aus dem Arbeitsspeicher nach.

Danach: /bildmodel -> Modell wählen.
"""


def ordner_anlegen() -> Path:
    o = ordner()
    o.mkdir(parents=True, exist_ok=True)
    import modellorte
    modellorte.anleitung_schreiben(o / modellorte.ANLEITUNG, modellorte.anleitung("bild"))
    return o
