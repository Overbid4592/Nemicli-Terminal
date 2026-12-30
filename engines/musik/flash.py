"""flash.py – Text zu Musik mit ACE Music V1 Flash (bis 10 Minuten, 48 kHz Stereo).

Ablauf: Planer schreibt den Plan (Tempo, Tonart, Länge) und 25 Musik-Codes je Sekunde -> zwei Textleser lesen
Beschreibung und Liedtext -> DiT macht aus den Codes Latents -> Klangdecoder -> WAV.
Die Teile liegen nacheinander auf der Karte, nie alle zugleich. Die Netze stehen in flashnetze.py.

Modellordner (am Inhalt erkannt, der Name ist frei) unter KI-Modelle/KI-Musik/Musikmodell/: lm/ · dit/ · decoder/.
"""
from __future__ import annotations

import json
import math
import random
import re
import time
from pathlib import Path

import torch

from . import gewichte, motor
from .wunsch import INSTRUMENTAL, titel_vorschlag

NAME = "ACE Music V1 Flash"
MIN_SEKUNDEN, MAX_SEKUNDEN, VORGABE_SEKUNDEN = 10, 600, 120
CODES_JE_SEKUNDE = 25
CODE_ZAHL = 32768
SCHRITTE = 16                                  # Mittelpunkt-Schritte im DiT, je zwei Rechnungen
PLAN_VERSUCHE = 5
PLAN_MAX = 1024
TEXT_MAX = 4096                                # Zeichen für Beschreibung und Liedtext zusammen
LESER_MAX = {"prompt": 512, "lyrics": 2048}
# Würfeln je Abschnitt: Temperatur, top-k, top-p, Wiederholungsstrafe und ihr Fenster
WUERFEL = {"plan": (1.0, 30, 0.9, 1.0, 0), "musik": (1.0, 100, 0.95, 1.2, 50)}
GLEICHE_MAX = 16                               # so oft derselbe Code in Folge: hängengeblieben, neu ansetzen
NEUANSAETZE = 3
PLANFELDER = ("bpm", "caption", "duration", "keyscale", "language", "timesignature")

# Datei -> (Bytes, SHA-256) laut huggingface.co/ACE-Music/ACE-Music-V1-Flash
SHA256: dict[str, tuple[int, str]] = {
    "decoder/config.json": (144, "f1a440488800691f618fa7a8141dab9802a286f539e0a1ab6be0c885f36fd080"),
    "decoder/weights.safetensors": (724341928, "e36eb8810b8eb80ab82de01996c911a3633eeb4b7ddb0c54c7ca469219790d77"),
    "dit/config.json": (2580, "4a99c114858753c95bc1a11f5a5abcb3b5d3373dd9adbc8c4575ba08682979b4"),
    "dit/tokenizer/tokenizer.json": (12807982, "5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42"),
    "dit/weights.safetensors": (5875962576, "338b34787ac0dd4b35310de62f6025bd0a1fd4a33e89daf0aa602cc2f1252db9"),
    "lm/config.json": (2671, "fc4de93e15cbfeda620e3bc1d9d149005fab6d785988f68235aa57f03a7c9a45"),
    "lm/loop/config.json": (105, "f29204824559f53becbb0ac54f29e12ffcc2ea61339c6b63314dbffe9e66a4cf"),
    "lm/loop/weights.safetensors": (8397032, "c89242cc2f040dc5c845f7c200cc2eb699a5158362968727b1d09ee0beb42c75"),
    "lm/model.safetensors": (3896914424, "f0349b60748138c2fb4cfade8c14ef9bfb6cb42336664b50470fef64fd213f88"),
    "lm/tokenizer.json": (26084173, "180dc437638af067d84fa6fc44cc14a0073785b6451684dd2a0c25115b4814e9"),
}


# ===========================================================================
#  Modell finden und prüfen
# ===========================================================================

def _ist_modell(d: Path) -> bool:
    try:
        return all((d / n).is_file() and (d / n).stat().st_size == g for n, (g, _) in SHA256.items())
    except OSError:
        return False


def ordner() -> Path | None:
    """Der erste vollständige Modellordner."""
    for o in gewichte.ORDNER:
        if o.is_dir():
            for d in sorted(x for x in o.iterdir() if x.is_dir()):
                if _ist_modell(d):
                    return d
    return None


def fehlt() -> str | None:
    if ordner() is None:
        return (f"{NAME} fehlt unter {gewichte.ORDNER[0]}: ein Ordner mit lm/, dit/ und decoder/ von "
                "huggingface.co/ACE-Music/ACE-Music-V1-Flash")
    return None


def pruefen(d: Path, melden=None, abbruch=None) -> None:
    """SHA-256 aller Dateien, einmal je Dateistand."""
    for name, (_, soll) in SHA256.items():
        gewichte.pruefen(d / name, melden, abbruch, soll=soll)


# ===========================================================================
#  Eingaben im Trainingsformat
# ===========================================================================

def ist_instrumental(text: str) -> bool:
    """Kein Wort außerhalb von [Abschnitts-Marken]."""
    return not re.sub(r"\[[^\]]*\]", " ", text or "").strip()


def chat(stil: str, text: str) -> str:
    zeilen = "\n".join(z.strip() for z in text.replace("\r\n", "\n").replace("\r", "\n").splitlines())
    nutzer = f"# Caption\n{stil.strip()}\n\n# Lyric\n{INSTRUMENTAL if ist_instrumental(zeilen) else zeilen}\n"
    if len(nutzer) > TEXT_MAX:
        raise ValueError(f"Beschreibung und Liedtext sind zusammen zu lang (höchstens {TEXT_MAX} Zeichen).")
    return ("<|im_start|>system\n# Instruction\nGenerate audio semantic tokens based on the given conditions:<|im_end|>\n"
            f"<|im_start|>user\n{nutzer}\n\n# Reference\nnone\nuse_abc: false<|im_end|>\n<|im_start|>assistant\n")


def plan_lesen(plan: str) -> dict:
    """Die Felder des Plans (YAML zwischen <think> und </think>)."""
    import yaml
    try:
        d = yaml.safe_load(plan.replace("<think>", "").replace("</think>", "").strip())
    except yaml.YAMLError as e:
        raise ValueError(f"Plan nicht lesbar: {e}") from None
    if not isinstance(d, dict):
        raise ValueError("Plan nicht lesbar")
    return {k: d[k] for k in PLANFELDER if d.get(k) not in (None, "", "N/A")}


def plan_anfang(plan: str, vorgaben: dict[str, str]) -> str | None:
    """Der Plan bis zum ersten Feld, das von den Vorgaben abweicht, mit dem gewünschten Wert – von dort schreibt der
    Planer weiter. None: alle Vorgaben stehen so darin."""
    felder = [(m.start(), m.group(1), m.group(2).strip()) for m in re.finditer(r"(?m)^([a-z_]+):(.*)$", plan)]
    for k in PLANFELDER:
        if k not in vorgaben:
            continue
        da = next((f for f in felder if f[1] == k), None)
        if da is not None and da[2] == vorgaben[k]:
            continue
        if da is not None:
            schnitt = da[0]
        else:
            spaeter = [f[0] for f in felder if f[1] in PLANFELDER and PLANFELDER.index(f[1]) > PLANFELDER.index(k)]
            schnitt = min(spaeter) if spaeter else plan.index("</think>")
        return plan[:schnitt] + f"{k}: {vorgaben[k]}\n"
    return None


def leser_texte(plan: dict, stil: str, text: str, sekunden: float, sprache: str | None) -> dict[str, str]:
    """Eingaben der beiden Textleser."""
    def wert(k):
        v = str(plan.get(k) if plan.get(k) is not None else "N/A").strip()
        return "N/A" if v in ("", "-1", "None", "none", "null") else v
    spr = "zxx" if ist_instrumental(text) else str(plan.get("language") or "").split(",")[0].strip()
    if spr in ("", "unknown", "und", "None", "none", "null", "N/A"):
        spr = sprache or "en"
    return {"prompt": "# Instruction\nGenerate audio semantic tokens based on the given conditions:\n\n"
                      f"# Caption\n{plan.get('caption') or stil}\n\n# Metas\n- bpm: {wert('bpm')}\n"
                      f"- timesignature: {wert('timesignature').replace('time signature', '').strip() or 'N/A'}\n"
                      f"- keyscale: {wert('keyscale')}\n- duration: {math.ceil(sekunden)} seconds\n<|endoftext|>\n",
            "lyrics": f"# Languages\n{spr}\n\n# Lyric\n{text}<|endoftext|>\n"}


# ===========================================================================
#  Planer
# ===========================================================================

def wuerfeln(logits: torch.Tensor, art: str, verlauf: list[int], g: torch.Generator) -> int:
    """Eine Zeile aus `logits`: Wiederholungsstrafe, Temperatur, top-k, top-p. `verlauf`: bisherige Zeilen."""
    temperatur, top_k, top_p, strafe, fenster = WUERFEL[art]
    if fenster and strafe != 1 and verlauf:
        zahl: dict[int, int] = {}
        for z in verlauf[-fenster:]:
            zahl[z] = zahl.get(z, 0) + 1
        wo = torch.tensor(list(zahl), device=logits.device)
        f = torch.tensor([strafe ** n for n in zahl.values()], device=logits.device)
        w = logits[wo]
        logits = logits.index_put((wo,), torch.where(w < 0, w * f, w / f))
    werte, wo = logits.div(temperatur).topk(min(top_k, len(logits)))
    p = torch.softmax(logits / temperatur, -1)[wo] if top_k >= len(logits) else torch.softmax(werte, -1)
    p = p.masked_fill(p.cumsum(0) - p >= top_p, 0.0)          # das Token über der Schwelle bleibt drin
    return int(wo[torch.multinomial(p, 1, generator=g)])


class _Schreiber:
    """Planer samt Tokenizer: schreibt Plan und Musik-Codes."""

    def __init__(self, d: Path, geraet, abbruch):
        from tokenizers import Tokenizer

        from . import flashnetze
        self.tok = Tokenizer.from_file(str(d / "lm" / "tokenizer.json"))
        self.erster = self._id("<|00000|>")
        if self._id(f"<|{CODE_ZAHL - 1}|>") != self.erster + CODE_ZAHL - 1:
            raise RuntimeError("Der Tokenizer passt nicht zu diesem Musikmodell.")
        self.denkende = self._id("</think>")
        self.stopp = [self._id("<|im_end|>"), self._id("<|endoftext|>")]
        self.netz = flashnetze.Planer(d / "lm", geraet)
        self.geraet, self.abbruch = geraet, abbruch

    def _id(self, marke: str) -> int:
        i = self.tok.token_to_id(marke)
        if i is None:
            raise RuntimeError(f"Der Tokenizer kennt {marke} nicht.")
        return i

    def ids(self, text: str) -> list[int]:
        return self.tok.encode(text, add_special_tokens=False).ids

    def _strom(self, anfang: list[int], art: str, hoechstens: int, seed: int, verlauf: list[int]):
        """Token für Token (als Zeile der Auswahl); `verlauf` wird mitgeführt."""
        g = torch.Generator(device=self.geraet).manual_seed(seed)
        logits = self.netz.lesen(anfang)
        pos = len(anfang)
        for i in range(hoechstens):
            if self.abbruch and self.abbruch():
                raise gewichte.Abbruch("Musik abgebrochen.")
            zeile = wuerfeln(logits, art, verlauf, g)
            verlauf.append(zeile)
            yield zeile
            if i + 1 < hoechstens:
                logits = self.netz.schritt(int(self._auswahl[zeile]), pos)
                pos += 1

    def _waehlen(self, ids: list[int]) -> None:
        self._auswahl = ids
        self.netz.auswahl(torch.tensor(ids, dtype=torch.long))

    def plan(self, kopf: str, vorgaben: dict[str, str], seed: int) -> str:
        n = self.netz.tabelle.shape[0]
        self._waehlen([i for i in range(n) if not self.erster <= i < self.erster + CODE_ZAHL])
        vorn = self.ids(kopf)
        for versuch in range(PLAN_VERSUCHE):
            text = f"<think>\nbpm: {vorgaben['bpm']}\n" if "bpm" in vorgaben else ""
            for _ in range(len(vorgaben) + 1):
                ids, verlauf = self.ids(text) if text else [], []
                for zeile in self._strom(vorn + ids, "plan", PLAN_MAX, seed + versuch * 1_000_003, verlauf):
                    ids.append(self._auswahl[zeile])
                    if ids[-1] == self.denkende or ids[-1] in self.stopp:
                        break
                plan = self.tok.decode(ids, skip_special_tokens=False)
                if "</think>" not in plan:
                    break
                plan = plan.split("</think>", 1)[0] + "</think>"
                text = plan_anfang(plan, vorgaben)
                if text is None:
                    try:
                        if float(plan_lesen(plan).get("duration") or 0) > 0:
                            return plan
                    except (TypeError, ValueError):
                        pass
                    break
        raise RuntimeError("Das Musikmodell hat keinen lesbaren Plan geschrieben – bitte noch einmal versuchen.")

    def codes(self, kopf: str, plan: str, hoechstens: int, seed: int, melden) -> list[int]:
        self._waehlen([*range(self.erster, self.erster + CODE_ZAHL), *self.stopp])
        vorn, raus = self.ids(kopf + plan + "\n\n"), []
        for ansatz in range(NEUANSAETZE + 1):
            verlauf, haengt = list(raus), False
            for zeile in self._strom(vorn + [self.erster + c for c in raus], "musik", hoechstens - len(raus),
                                     seed + 1 + ansatz, verlauf):
                if zeile >= CODE_ZAHL:
                    break
                raus.append(zeile)
                if len(raus) % CODES_JE_SEKUNDE == 0:
                    melden(f"Musik: schreibe {len(raus) // CODES_JE_SEKUNDE} von {hoechstens // CODES_JE_SEKUNDE} s")
                if len(raus) >= GLEICHE_MAX and len(set(raus[-GLEICHE_MAX:])) == 1:
                    del raus[-GLEICHE_MAX:]
                    haengt = True
                    break
            if not haengt:
                return raus
        raise RuntimeError("Das Musikmodell ist hängengeblieben – bitte mit einem anderen Seed versuchen.")


# ===========================================================================
#  Klang
# ===========================================================================

@torch.inference_mode()
def latents(dit, codes: list[int], text: torch.Tensor, lied: torch.Tensor, seed: int, je_schritt=None,
            schritte: int = SCHRITTE) -> torch.Tensor:
    """Flow-Matching mit der Mittelpunkt-Regel von t = 1 (Rauschen) nach 0."""
    dit.vorbereiten(codes, text, lied)
    g = torch.Generator(device="cpu").manual_seed(seed)
    x = torch.randn(len(codes), 128, generator=g).to(text.device)
    u = [1.0 - i / schritte for i in range(schritte + 1)]
    zeiten = [dit.shift * a / (1.0 + (dit.shift - 1.0) * a) for a in u]
    for i, (von, nach) in enumerate(zip(zeiten, zeiten[1:])):
        if je_schritt:
            je_schritt(i, schritte)
        h = von - nach
        x = x - h * dit(x - h / 2 * dit(x, von), von - h / 2)
    return x


@motor._aufraeumend
def komponieren(stil: str, text: str = INSTRUMENTAL, sekunden: float | None = None, bpm: int | None = None,
                tonart: str | None = None, takt: str | None = None, sprache: str | None = None,
                seed: int | None = None, ziel: Path | None = None, on_status=None, abbruch=None,
                geraet: str | None = None, titel: str = "", kuenstler: str = "", genre: str | None = None,
                **_andere) -> dict:
    """Einen Song erzeugen; Rückgabe wie motor.komponieren. Ohne `sekunden` wählt das Modell die Länge.
    Was der Plan offenlässt (Tempo, Tonart, Takt), entscheidet ebenfalls das Modell."""
    from . import flashnetze
    if (grund := fehlt()):
        raise RuntimeError(grund)
    d = ordner()
    melden = on_status or (lambda _m: None)

    def halt():
        if abbruch and abbruch():
            raise gewichte.Abbruch("Musik abgebrochen.")

    text = (text or "").strip() or INSTRUMENTAL
    titel = (titel or "").strip() or titel_vorschlag("" if ist_instrumental(text) else text, stil)
    seed = int(seed) if seed is not None else random.randrange(2 ** 31)
    geraet = geraet or ("cuda" if torch.cuda.is_available() else "cpu")
    start = time.perf_counter()
    if geraet == "cuda":
        torch.cuda.reset_peak_memory_stats()
    zeiten: dict[str, float] = {}

    def zeit(name, seit):
        if geraet == "cuda":
            torch.cuda.synchronize()
        zeiten[name] = round(time.perf_counter() - seit, 1)

    pruefen(d, melden, abbruch)
    vorgaben = {}
    if bpm:
        vorgaben["bpm"] = str(int(bpm))
    if sekunden:
        sekunden = float(min(MAX_SEKUNDEN, max(MIN_SEKUNDEN, sekunden)))
        vorgaben["duration"] = format(sekunden, ".15g")
    if tonart:
        vorgaben["keyscale"] = str(tonart).strip()
    if sprache and not ist_instrumental(text):
        vorgaben["language"] = json.dumps(sprache) if sprache in ("no", "on", "yes") else sprache
    if takt:
        vorgaben["timesignature"] = str(takt).strip()

    kopf = chat(stil, text)
    melden("Musik: lade den Planer …")
    t0 = time.perf_counter()
    schreiber = _Schreiber(d, geraet, abbruch)
    zeit("planer_laden", t0)
    t0 = time.perf_counter()
    melden("Musik: plane den Song …")
    plan_text = schreiber.plan(kopf, vorgaben, seed)
    plan = plan_lesen(plan_text)
    laenge = min(MAX_SEKUNDEN, sekunden or max(30.0, float(plan["duration"])))
    codes = schreiber.codes(kopf, plan_text, int((sekunden or MAX_SEKUNDEN) * CODES_JE_SEKUNDE), seed, melden)
    del schreiber
    motor._leeren()
    zeit("schreiben", t0)
    if len(codes) < 2:
        raise RuntimeError("Das Musikmodell hat keine Musik geschrieben – bitte noch einmal versuchen.")

    melden("Musik: lese Stil und Text …")
    t0 = time.perf_counter()
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(str(d / "dit" / "tokenizer" / "tokenizer.json"))
    gelesen = {}
    for art, inhalt in leser_texte(plan, stil, text, laenge, sprache).items():
        with torch.inference_mode():
            gelesen[art] = flashnetze.textleser(d / "dit", art, tok.encode(inhalt, add_special_tokens=False)
                                                .ids[:LESER_MAX[art]], geraet)
        motor._leeren()
        halt()
    dit = flashnetze.DiT(d / "dit", geraet)
    zeit("lesen_laden", t0)
    t0 = time.perf_counter()

    def je_schritt(i, n):
        halt()
        melden(f"Musik: Schritt {i + 1}/{n}")
    z = latents(dit, codes, gelesen["prompt"], gelesen["lyrics"], seed, je_schritt)
    del dit, gelesen
    motor._leeren()
    zeit("klang", t0)
    halt()

    t0 = time.perf_counter()

    def je_stueck(i, n):
        halt()
        melden(f"Musik: mache daraus Klang ({i + 1}/{n}) …")
    dec = flashnetze.Klangdecoder(d / "decoder", geraet)
    ton = motor.stille_kuerzen(dec.dekodieren(z, je_stueck).numpy())
    del dec, z
    zeit("decoder", t0)
    vram = torch.cuda.max_memory_allocated() / 2 ** 20 if geraet == "cuda" else 0.0
    motor._leeren()

    if ziel is None:
        import profilordner
        ziel = profilordner.musik_pfad(titel=titel)
    info = {"INAM": titel, "IART": kuenstler, "IGNR": (genre or stil)[:200],
            "ICMT": "" if ist_instrumental(text) else text, "ICRD": time.strftime("%Y-%m-%d"),
            "ISFT": f"NemiCLI ({NAME})"}
    pfad = motor.wav_schreiben(ton, Path(ziel), info)
    return {"pfad": pfad, "titel": titel, "codes": len(codes), "gewuenscht": sekunden or laenge,
            "sekunden": ton.shape[-1] / motor.ABTASTRATE, "seed": seed, "plan": plan, "zeiten": zeiten,
            "sekunden_rechnen": time.perf_counter() - start, "vram_mb": round(vram), "geraet": geraet}
