"""
lora.py - LoRA für die eigenen Motoren: an ausgewählten Linear-Schichten sitzen zwei kleine Matrizen
(A: Rang × Eingang, B: Ausgang × Rang); gelernt wird nur deren Produkt, die Grundgewichte bleiben eingefroren.

Die Grundgewichte dürfen in den schnellen Formaten der Motoren vorliegen (FP8, GGUF-Blöcke): vorwärts rechnen die
gewohnten Kerne, rückwärts braucht es nur den Gradienten zur Eingabe – dafür wird das Gewicht kurz entpackt.
Gespeichert wird je Persönlichkeit unter Profile/<Name>/LoRA/<ziel>.safetensors (profilordner.lora_pfad).
"""
from __future__ import annotations

import contextlib as _contextlib
import contextvars as _contextvars
import math
import re
from pathlib import Path

# Wan-DiT: Attention (Selbst- und Kreuz-) und Feed-Forward jedes Blocks
WAN_ZIELE = re.compile(r"^blocks\.\d+\.(self_attn\.[qkvo]|cross_attn\.[qkvo]|ffn\.[02])\.weight$")


def _form(basis) -> tuple[int, int]:
    """(Ausgang, Eingang) eines Grundgewichts – Tensor, _F8, gepackte GGUF-Matrix oder Krea-Linear."""
    if hasattr(basis, "n_out"):
        return int(basis.n_out), int(basis.n_in)
    if hasattr(basis, "out_f"):
        return int(basis.out_f), int(basis.in_f)
    return int(basis.shape[0]), int(basis.shape[1])


def _entpackt(basis, dtype, device):
    """Grundgewicht als dichte Matrix (Ausgang, Eingang) – nur für den Rückweg und zum Einmischen."""
    import torch
    if isinstance(basis, torch.Tensor):
        return basis.to(device, dtype)
    if hasattr(basis, "w8"):                                   # _F8: e4m3 mit einer Skala
        return basis.w8.to(device, dtype) * basis.ws.to(device, dtype)
    if callable(getattr(basis, "weight", None)):               # Krea-Linear: bf16, FP8 oder NVFP4
        return basis.weight().to(device, dtype)
    from ggufengine.quant import dequantize                   # _Q: GGUF-Blöcke
    return dequantize(basis.raw.reshape(-1).to(device), basis.ggml_type, basis.n_out * basis.n_in,
                      dtype).view(basis.n_out, basis.n_in)


def _basis_rechnen(basis, x):
    import torch.nn.functional as F
    if callable(basis):
        return basis(x)
    return F.linear(x, basis.to(x.dtype))


def _basis_mit_gradient(basis, x):
    """basis(x) – vorwärts mit dem schnellen Kern, rückwärts Gradient zur Eingabe über das entpackte Gewicht.
    Das Gewicht selbst bekommt keinen Gradienten (eingefroren). `x` darf eine geteilte Eingabe sein
    (krea.Eingabe: Tensor in `.x`)."""
    import torch
    roh = getattr(x, "x", x)

    class _Fn(torch.autograd.Function):
        @staticmethod
        def forward(ctx, eingabe):
            with torch.no_grad():
                return _basis_rechnen(basis, eingabe)

        @staticmethod
        def backward(ctx, grad):
            w = _entpackt(basis, grad.dtype, grad.device)
            return grad @ w

    if not (torch.is_grad_enabled() and roh.requires_grad):
        return _basis_rechnen(basis, x)
    return _Fn.apply(roh)


class LoraLinear:
    """Grundgewicht + skala · B·A. B beginnt bei 0: ohne Training rechnet die Schicht genau wie vorher."""

    def __init__(self, basis, rang: int, alpha: float, device, dtype):
        import torch
        self.basis = basis
        n_out, n_in = _form(basis)
        self.rang, self.alpha = int(rang), float(alpha)
        self.skala = self.alpha / self.rang
        self.A = torch.nn.Parameter(torch.randn(self.rang, n_in, device=device, dtype=dtype) / math.sqrt(n_in))
        self.B = torch.nn.Parameter(torch.zeros(n_out, self.rang, device=device, dtype=dtype))

    def parameter(self):
        return [self.A, self.B]

    def __call__(self, x):
        y = _basis_mit_gradient(self.basis, x)
        roh = getattr(x, "x", x)
        zusatz = (roh.to(self.A.dtype) @ self.A.t()) @ self.B.t()
        return y + (zusatz * self.skala).to(y.dtype)


def anbringen(sd: dict, ziele=WAN_ZIELE, rang: int = 16, alpha: float | None = None, device="cpu",
              dtype=None) -> dict[str, LoraLinear]:
    """Ersetzt die passenden Gewichte in `sd` durch LoraLinear. Gibt {Name: Schicht} zurück."""
    import torch
    dtype = dtype or torch.float32
    alpha = float(rang if alpha is None else alpha)
    schichten = {}
    for k in list(sd):
        if ziele.search(k) and not isinstance(sd[k], LoraLinear):
            sd[k] = schichten[k] = LoraLinear(sd[k], rang, alpha, device, dtype)
    return schichten


def abnehmen(sd: dict) -> None:
    """Setzt die Grundgewichte wieder ein (LoRA entfernen, ohne einzumischen)."""
    for k, v in list(sd.items()):
        if isinstance(v, LoraLinear):
            sd[k] = v.basis


def parameter(schichten: dict) -> list:
    return [p for s in schichten.values() for p in s.parameter()]


def _param_namen(schichten: dict) -> dict:
    """{Parameter-Name: Parameter} – „<Schicht>.A“ / „<Schicht>.B“, für den Optimizer-Zustand."""
    return {f"{k}.{teil}": p for k, s in schichten.items() for teil, p in zip(("A", "B"), s.parameter())}


def speichern(pfad: Path, schichten: dict, info: dict | None = None, opt=None) -> Path:
    """LoRA als safetensors: <Name>.lora_A / .lora_B, dazu Rang, Alpha und `info` als Metadaten.
    Mit `opt` (AdamW) auch dessen Momente je Parameter (adam.<Name>.exp_avg / .exp_avg_sq) und den
    Schrittzähler – ein Zwischenstand setzt dann genau so fort, als wäre nie angehalten worden."""
    from safetensors.torch import save_file
    pfad = Path(pfad)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tensoren = {}
    for k, s in schichten.items():
        tensoren[f"{k}.lora_A"] = s.A.detach().float().cpu().contiguous()
        tensoren[f"{k}.lora_B"] = s.B.detach().float().cpu().contiguous()
    eins = next(iter(schichten.values()))
    meta = {"rang": str(eins.rang), "alpha": str(eins.alpha), **{k: str(v) for k, v in (info or {}).items()}}
    if opt is not None:
        for name, p in _param_namen(schichten).items():
            st = opt.state.get(p) or {}
            if "exp_avg" in st and "exp_avg_sq" in st:
                tensoren[f"adam.{name}.exp_avg"] = st["exp_avg"].detach().float().cpu().contiguous()
                tensoren[f"adam.{name}.exp_avg_sq"] = st["exp_avg_sq"].detach().float().cpu().contiguous()
                meta["adam_schritt"] = str(int(float(st["step"])))
    teil = pfad.with_suffix(".part")
    save_file(tensoren, str(teil), metadata=meta)
    teil.replace(pfad)
    return pfad


def laden(pfad: Path) -> tuple[dict[str, tuple], dict]:
    """{Name: (A, B, skala)} und Metadaten aus einer gespeicherten LoRA. Ohne `alpha` gilt alpha = Rang
    (skala 1), wie beim Sprach-LoRA (loramotor.adapter)."""
    from safetensors import safe_open
    with safe_open(str(pfad), framework="pt", device="cpu") as f:
        meta = dict(f.metadata() or {})
        rang, alpha = int(meta.get("rang") or 0), float(meta.get("alpha") or 0)
        namen = {k[:-len(".lora_A")] for k in f.keys() if k.endswith(".lora_A")}
        teile = {n: (f.get_tensor(n + ".lora_A"), f.get_tensor(n + ".lora_B")) for n in sorted(namen)}
    return {n: (a, b, (alpha or (rang or a.shape[0])) / (rang or a.shape[0])) for n, (a, b) in teile.items()}, meta


def optimierer_laden(pfad: Path, schichten: dict, opt) -> bool:
    """AdamW-Momente eines Zwischenstands übernehmen (nur Tensoren aus safetensors, kein Pickle).
    False, wenn der Zwischenstand keine enthält (ältere Fassung) – dann beginnt der Optimizer neu."""
    import torch
    from safetensors import safe_open
    with safe_open(str(pfad), framework="pt", device="cpu") as f:
        meta = dict(f.metadata() or {})
        if "adam_schritt" not in meta:
            return False
        schritt = torch.tensor(float(meta["adam_schritt"]))
        keys = set(f.keys())
        for name, p in _param_namen(schichten).items():
            m, v = f"adam.{name}.exp_avg", f"adam.{name}.exp_avg_sq"
            if m in keys and v in keys:
                opt.state[p] = {"step": schritt.clone(), "exp_avg": f.get_tensor(m).to(p.device, p.dtype),
                                "exp_avg_sq": f.get_tensor(v).to(p.device, p.dtype)}
    return True


def passt(sd: dict, lora: dict) -> str:
    """Leer, wenn jede Schicht der LoRA im Modell vorkommt und die Form stimmt – sonst der Grund."""
    fehlend, falsch = [], []
    for name, (a, b, _) in lora.items():
        if name not in sd:
            fehlend.append(name)
            continue
        basis = sd[name].basis if isinstance(sd[name], LoraLinear) else sd[name]
        try:
            form = _form(basis)
        except Exception:
            form = None
        if form is None or (b.shape[0], a.shape[1]) != tuple(form) or b.shape[1] != a.shape[0]:
            falsch.append(name)
    if not lora:
        return "die LoRA ist leer"
    if falsch:
        return f"{len(falsch)} Matrizen haben eine andere Form (z. B. {falsch[0]})"
    if len(fehlend) == len(lora):
        return "keine ihrer Schichten kommt in diesem Modell vor"
    return ""


def uebernehmen(schichten: dict, lora: dict) -> int:
    """Gespeicherte A/B (z. B. ein Zwischenstand) in vorhandene Schichten laden."""
    import torch
    n = 0
    with torch.no_grad():
        for name, (a, b, _) in lora.items():
            if name in schichten:
                schichten[name].A.copy_(a.to(schichten[name].A.device, schichten[name].A.dtype))
                schichten[name].B.copy_(b.to(schichten[name].B.device, schichten[name].B.dtype))
                n += 1
    return n


def einmischen(sd: dict, lora: dict, staerke: float = 1.0, dtype=None) -> int:
    """W ← W + stärke · skala · B·A für jede Schicht der LoRA; danach ist sd ein gewöhnlicher Gewichtssatz
    (dichte Matrizen in `dtype`), den der Motor wie immer (z. B. nach FP8) weiterverarbeitet."""
    import torch
    n = 0
    for name, (a, b, skala) in lora.items():
        if name not in sd:
            continue
        basis = sd[name]
        if isinstance(basis, LoraLinear):
            basis = basis.basis
        geraet = basis.device if isinstance(basis, torch.Tensor) else getattr(basis, "raw", a).device
        w = _entpackt(basis, torch.float32, geraet)
        w = w + (staerke * skala) * (b.to(geraet, torch.float32) @ a.to(geraet, torch.float32))
        sd[name] = w.to(dtype or (basis.dtype if isinstance(basis, torch.Tensor) else torch.bfloat16))
        n += 1
    return n


def flow_verlust(dit, x0, ctx, sigma: float, rauschen, **kw):
    """Flow-Matching-Verlust eines Schritts: x_σ = (1 − σ)·x0 + σ·ε, Ziel v = ε − x0."""
    import torch.nn.functional as F
    x = (1 - sigma) * x0 + sigma * rauschen
    v = dit(x, sigma * 1000.0, ctx, **kw)
    return F.mse_loss(v.float(), (rauschen - x0).float())


# ---------------------------------------------------------------------------------------------------------------
#  Fremde LoRAs (Civitai, ai-toolkit, kohya, diffusers) zum Malen
# ---------------------------------------------------------------------------------------------------------------

class LoraFehler(RuntimeError):
    """Die LoRA lässt sich nicht benutzen (Bauart nicht unterstützt, passt nicht zum Modell)."""


class Teil:
    """Eine Schicht einer LoRA in einer der Bauarten neben der klassischen (A, B, skala):
    „loha“ (LyCORIS, ΔW = (w1a·w1b) ⊙ (w2a·w2b)), „lokr“ (LyCORIS, ΔW = w1 ⊗ w2, gerechnet ohne die volle Matrix)
    und „locon“ (Faltung: unten k×k, oben 1×1). Die Matrizen liegen auf der CPU; je Gerät und Datentyp wird eine
    Kopie gemerkt, solange das Bild läuft."""

    __slots__ = ("art", "t", "skala", "n_out", "n_in", "_auf")

    def __init__(self, art: str, t: dict, skala: float, n_out: int, n_in: int):
        self.art, self.t, self.skala = art, t, float(skala)
        self.n_out, self.n_in = int(n_out), int(n_in)
        self._auf: dict = {}

    def _bei(self, device, dtype) -> dict:
        k = (str(device), dtype)
        if k not in self._auf:
            self._auf[k] = {n: v.to(device, dtype) for n, v in self.t.items()}
        return self._auf[k]

    def dichte(self, device, dtype):
        """ΔW (n_out, n_in) samt skala – für LoHa (geht nicht ohne) und zum Einmischen."""
        t = self._bei(device, dtype)
        if self.art == "loha":
            return (t["w1a"] @ t["w1b"]) * (t["w2a"] @ t["w2b"]) * self.skala
        if self.art == "lokr":
            import torch
            return torch.kron(_lokr_faktor(t, "1"), _lokr_faktor(t, "2")) * self.skala
        return (t["b"] @ t["a"]) * self.skala

    def __call__(self, x):
        """Beitrag zu y = x·Wᵀ für eine Linear-Schicht."""
        t = self._bei(x.device, x.dtype)
        if self.art == "lokr":
            w1, w2 = _lokr_faktor(t, "1"), _lokr_faktor(t, "2")
            form = x.shape[:-1]
            xs = x.reshape(-1, w1.shape[1], w2.shape[1])
            y = (w1 @ xs @ w2.t()).reshape(*form, self.n_out)
            return y * self.skala
        if self.art == "loha":
            return x @ self.dichte(x.device, x.dtype).t()
        return ((x @ t["a"].t()) @ t["b"].t()) * self.skala

    def faltung(self, x, schritt: int, pad: int):
        """Beitrag einer LoCon-Schicht zu conv2d(x, W)."""
        import torch.nn.functional as F
        t = self._bei(x.device, x.dtype)
        return F.conv2d(F.conv2d(x, t["a"], stride=schritt, padding=pad), t["b"]) * self.skala


def _lokr_faktor(t: dict, i: str):
    return t[f"w{i}"] if f"w{i}" in t else t[f"w{i}a"] @ t[f"w{i}b"]


def beitrag(teil, x):
    """Was eine LoRA-Schicht (klassisch (A, B, skala) oder Teil) zu y = x·Wᵀ dazugibt."""
    if isinstance(teil, Teil):
        return teil(x)
    a, b, skala = teil
    return ((x.to(a.dtype) @ a.t()) @ b.t()) * skala


class LoraStapel:
    """Grundgewicht + Summe mehrerer LoRAs (je skala · B·A oder ein Teil) – nur zum Malen, ohne Gradient. `basis`
    darf selbst eine Schicht sein (z. B. die LoraLinear der eigenen Figuren-LoRA)."""

    def __init__(self, basis):
        self.basis = basis
        self.teile: list = []

    def dazu(self, a, b, skala: float) -> None:
        self.teile.append((a, b, float(skala)))

    def dazu_teil(self, teil: "Teil", staerke: float) -> None:
        self.teile.append(Teil(teil.art, teil.t, teil.skala * float(staerke), teil.n_out, teil.n_in))

    def __call__(self, x):
        y = _basis_rechnen(self.basis, x)
        roh = getattr(x, "x", x)
        for teil in self.teile:
            y = y + beitrag(teil, roh).to(y.dtype)
        return y


# ---------------------------------------------------------------------------------------------------------------
#  Fremde LoRAs in den Bild-Motoren (bildmotoren, SD-Netz): angemeldet für die Dauer eines Bildes
# ---------------------------------------------------------------------------------------------------------------

# {Schichtname: [Teil, …]} – nur im Faden, der gerade malt (ein Video im selben Prozess sieht sie nicht)
_AKTIV: _contextvars.ContextVar = _contextvars.ContextVar("lora_aktiv", default=None)


@_contextlib.contextmanager
def aktiv(schichten: dict[str, list]):
    """Während des Blocks rechnen die Schichten dieser Namen ihre LoRAs mit (zusatz, zusatz_faltung)."""
    token = _AKTIV.set(schichten or None)
    try:
        yield
    finally:
        _AKTIV.reset(token)


def angemeldet() -> bool:
    return bool(_AKTIV.get())


def zusatz(name: str | None, x, y):
    """y einer Linear-Schicht plus die angemeldeten LoRAs dieser Schicht – passt die Form nicht, bleibt y."""
    schichten = _AKTIV.get()
    if not schichten or name not in schichten:
        return y
    for teil in schichten[name]:
        if teil.art != "locon" and teil.n_in == x.shape[-1] and teil.n_out == y.shape[-1]:
            y = y + teil(x.to(y.dtype)).to(y.dtype)
    return y


def zusatz_faltung(name: str | None, x, y, schritt: int = 1, pad: int = 1):
    """y einer Faltung plus die angemeldeten LoCon-Schichten dieses Namens."""
    schichten = _AKTIV.get()
    if not schichten or name not in schichten:
        return y
    for teil in schichten[name]:
        if teil.n_in != x.shape[1] or teil.n_out != y.shape[1]:
            continue
        if teil.art == "locon":
            y = y + teil.faltung(x.to(y.dtype), schritt, pad).to(y.dtype)
        elif schritt == 1 and pad == 0 and x.shape[2:] == y.shape[2:]:     # Linear-LoRA auf einer 1×1-Faltung
            y = y + teil(x.to(y.dtype).movedim(1, -1)).movedim(-1, 1).to(y.dtype)
    return y


def als_teil(teil, staerke: float = 1.0) -> Teil:
    """Klassische Schicht (A, B, skala) oder Teil als Teil mit eingerechneter Stärke."""
    if isinstance(teil, Teil):
        return Teil(teil.art, teil.t, teil.skala * float(staerke), teil.n_out, teil.n_in)
    a, b, skala = teil
    return Teil("lora", {"a": a, "b": b}, skala * float(staerke), b.shape[0], a.shape[1])


# Endungen der Matrizen je Schreibweise: (A/unten, B/oben)
_PAARE = ((".lora_A.weight", ".lora_B.weight"), (".lora_down.weight", ".lora_up.weight"), (".lora_A", ".lora_B"),
          (".lora_A.default.weight", ".lora_B.default.weight"))
# Vorsätze der Programme vor dem Schichtnamen des Modells
_VORSAETZE = ("model.diffusion_model.", "diffusion_model.", "base_model.model.", "transformer.", "unet.",
              "lora_unet_", "lycoris_", "lora_transformer_")
_TEXT_ENCODER = re.compile(r"^(?:lora_te\d?_|text_encoders?[._]|te\d?[._]|conditioner\.|text_model\.)")
# Bauarten, die (noch) nicht gehen: Merkmal im Schlüssel → Name für die Meldung. LoHa/LoKr gehen mit lycoris=True.
_LYCORIS = (("hada_w1_a", "LyCORIS LoHa"), ("lokr_w1", "LyCORIS LoKr"))
_NICHT_UNTERSTUETZT = (*_LYCORIS, ("dora_scale", "DoRA"), ("oft_blocks", "OFT"), ("w_norm", "GLoRA"),
                       ("hada_t1", "LoHa mit Tucker-Zerlegung"), ("lokr_t2", "LoKr mit Tucker-Zerlegung"))
_VOLL_DIFFERENZ = (".diff", ".diff_b")         # nur als Endung – „model.diffusion_model.“ ist keine
SKALA_MAX = 64.0                               # alpha/Rang darüber: kaputte oder präparierte Datei
RANG_MAX = 1024                                # größerer Rang: keine LoRA mehr, sondern ein halbes Modell
TENSOR_MAX = 1 << 27                           # Zahlen je Matrix (LoKr-Faktoren dürfen groß sein, aber nicht beliebig)
_LOHA = (".hada_w1_a", ".hada_w1_b", ".hada_w2_a", ".hada_w2_b")
_LOKR = (".lokr_w1", ".lokr_w1_a", ".lokr_w1_b", ".lokr_w2", ".lokr_w2_a", ".lokr_w2_b")


def _skala(alpha: float, rang: int) -> float:
    """alpha/Rang – nur endlich und in vernünftiger Größe, sonst LoraFehler."""
    s = alpha / rang if rang > 0 and math.isfinite(alpha) else math.nan
    if not math.isfinite(s) or abs(s) > SKALA_MAX:
        raise LoraFehler(f"ungültige Stärke in der Datei (alpha {alpha:g}, Rang {rang})")
    return s


def _endlich(a, b) -> None:
    """Die Matrizen dürfen kein NaN/inf enthalten – das Bild würde schwarz oder der Motor stürzt ab."""
    if not (a.isfinite().all() and b.isfinite().all()):
        raise LoraFehler("die Datei enthält ungültige Zahlen (NaN/inf)")


def kopf_lesen(pfad: Path) -> tuple[list[str], dict]:
    """(Schlüssel, Metadaten) einer safetensors-Datei – ohne die Matrizen zu laden."""
    from safetensors import safe_open
    with safe_open(str(pfad), framework="pt", device="cpu") as f:
        return list(f.keys()), dict(f.metadata() or {})


def bauart_der_matrizen(schluessel, lycoris: bool = False) -> str:
    """„lora“ oder der Name einer (noch) nicht unterstützten Bauart. `lycoris`: LoHa und LoKr zählen als „lora“
    (die Motoren rechnen sie, siehe Teil)."""
    schluessel = list(schluessel)
    erlaubt = {n for _, n in _LYCORIS} if lycoris else set()
    for merkmal, name in _NICHT_UNTERSTUETZT:
        if name not in erlaubt and any(merkmal in k for k in schluessel):
            return name
    if any(k.endswith(_VOLL_DIFFERENZ) for k in schluessel):
        return "Voll-Differenz"
    return "lora"


def _form_von(f, k: str) -> tuple:
    """Form einer Matrix aus dem Dateikopf, ohne sie zu laden."""
    return tuple(int(d) for d in f.get_slice(k).get_shape())


def _ohne_einsen(form) -> tuple:
    """Form ohne angehängte 1er – eine 1×1-Faltung (out, in, 1, 1) gleicht einer Linear-Schicht (out, in)."""
    form = tuple(int(d) for d in form)
    while len(form) > 2 and form[-1] == 1:
        form = form[:-1]
    return form


def _zahl_der(form: tuple) -> int:
    n = 1
    for d in form:
        n *= d
    return n


def _schichtname(roh: str, namen: set[str], unterstrich: dict[str, str]) -> str | None:
    """Schichtname des Modells zu einem Namen aus der LoRA-Datei – Vorsätze weg, kohya-Unterstriche aufgelöst."""
    for v in _VORSAETZE:
        if roh.startswith(v):
            roh = roh[len(v):]
            break
    roh = roh.removesuffix(".weight")
    if roh in namen:
        return roh
    return unterstrich.get(roh.replace(".", "_"))


def fremd_lesen(pfad: Path, namen, *, formen: dict | None = None, lycoris: bool = False,
                faltung: bool = False) -> tuple[dict, dict]:
    """{Schichtname: (A, B, skala) oder Teil} aus einer LoRA-Datei beliebiger Schreibweise (NemiCLI, diffusers/PEFT,
    ai-toolkit, kohya, LyCORIS) und Angaben {format, schichten, unbekannt, text_encoder}. `namen`: die Schichtnamen
    des Modells (ohne „.weight“). alpha je Schicht aus „<name>.alpha“, sonst aus den Metadaten, sonst = Rang.

    `formen` {Schichtname: Form des Grundgewichts}: jede Matrix wird am Dateikopf geprüft, BEVOR sie geladen wird –
    passt eine nicht, LoraFehler (anderes Grundmodell). Rang und Größe sind begrenzt (RANG_MAX, TENSOR_MAX).
    `lycoris`: LoHa und LoKr (Linear) als Teil · `faltung`: LoCon-Faltungen als Teil, sonst „unbekannt“.
    Nicht unterstützte Bauarten (DoRA, OFT, Tucker …): LoraFehler."""
    from safetensors import safe_open
    namen = set(namen)
    unterstrich = {n.replace(".", "_"): n for n in namen}
    with safe_open(str(pfad), framework="pt", device="cpu") as f:
        meta = dict(f.metadata() or {})
        keys = list(f.keys())
        if (art := bauart_der_matrizen(keys, lycoris)) != "lora":
            raise LoraFehler(f"{art} wird noch nicht unterstützt")
        keyset = set(keys)
        try:
            meta_alpha = float(meta.get("alpha") or meta.get("lora_alpha") or 0)
            meta_rang = int(float(meta.get("rang") or 0))
        except (ValueError, OverflowError):
            raise LoraFehler("ungültige Angaben im Dateikopf (alpha/Rang)") from None
        if not math.isfinite(meta_alpha):
            raise LoraFehler("ungültige Angaben im Dateikopf (alpha)")

        def form(k: str) -> tuple:
            fm = _form_von(f, k)
            if _zahl_der(fm) > TENSOR_MAX:
                raise LoraFehler(f"Matrix {k} ist zu groß für eine LoRA")
            return fm

        def alpha_von(roh: str, rang: int) -> float:
            if roh + ".alpha" in keyset:
                if _zahl_der(form(roh + ".alpha")) > 16:
                    raise LoraFehler("ungültige Angaben in der Datei (alpha)")
                return float(f.get_tensor(roh + ".alpha").float().reshape(-1)[0])
            return meta_alpha or float(meta_rang or rang)

        def rang_pruefen(rang: int) -> None:
            if not 0 < rang <= RANG_MAX:
                raise LoraFehler(f"Rang {rang} ist für eine LoRA nicht erlaubt (höchstens {RANG_MAX})")

        def soll(name: str, ist: tuple) -> None:
            if formen is not None and name in formen and _ohne_einsen(formen[name]) != _ohne_einsen(ist):
                raise LoraFehler(f"{name} hat eine andere Form – die LoRA gehört zu einem anderen Grundmodell")

        teile, unbekannt, text_encoder, fmt, gesehen = {}, 0, 0, "", set()
        for k in keys:
            paar = next((p for p in _PAARE if k.endswith(p[0])), None)
            if paar is not None and k[:-len(paar[0])] + paar[1] in keyset:
                roh, wie = k[:-len(paar[0])], "lora"
            elif lycoris and k.endswith(_LOHA[0]):
                roh, wie = k[:-len(_LOHA[0])], "loha"
            elif lycoris and k.endswith((".lokr_w1", ".lokr_w1_a")):
                roh, wie = k.rsplit(".lokr_w1", 1)[0], "lokr"
            else:
                continue
            if roh in gesehen:
                continue
            gesehen.add(roh)
            if _TEXT_ENCODER.match(roh):
                text_encoder += 1
                continue
            name = _schichtname(roh, namen, unterstrich)
            if name is None:
                unbekannt += 1
                continue
            if wie == "lora":
                sa, sb = form(k), form(roh + paar[1])
                if len(sa) == 2 and len(sb) == 2 and sb[1] == sa[0]:
                    rang_pruefen(sa[0])
                    soll(name, (sb[0], sa[1]))
                    a, b = f.get_tensor(k), f.get_tensor(roh + paar[1])
                    _endlich(a, b)
                    teile[name] = (a, b, _skala(alpha_von(roh, sa[0]), sa[0]))
                elif faltung and len(sa) == 4 and len(sb) == 4 and sb[1] == sa[0] and sb[2:] == (1, 1):
                    rang_pruefen(sa[0])
                    soll(name, (sb[0], sa[1], sa[2], sa[3]))
                    a, b = f.get_tensor(k), f.get_tensor(roh + paar[1])
                    _endlich(a, b)
                    teile[name] = Teil("locon", {"a": a, "b": b}, _skala(alpha_von(roh, sa[0]), sa[0]), sb[0], sa[1])
                else:
                    unbekannt += 1                   # Faltung ohne LoCon-Unterstützung oder unbekannte Form
                    continue
                fmt = fmt or {".lora_down.weight": "kohya", ".lora_A": "NemiCLI"}.get(paar[0], "diffusers")
            elif wie == "loha":
                if not all(roh + e in keyset for e in _LOHA):
                    unbekannt += 1
                    continue
                f1a, f1b, f2a, f2b = (form(roh + e) for e in _LOHA)
                if not (all(len(s) == 2 for s in (f1a, f1b, f2a, f2b)) and f1a[1] == f1b[0] and f2a[1] == f2b[0]
                        and (f1a[0], f1b[1]) == (f2a[0], f2b[1])):
                    unbekannt += 1                   # LoHa für Faltungen
                    continue
                rang_pruefen(f1b[0])
                soll(name, (f1a[0], f1b[1]))
                t = {n: f.get_tensor(roh + e) for n, e in zip(("w1a", "w1b", "w2a", "w2b"), _LOHA)}
                _endlich(t["w1a"], t["w1b"])
                _endlich(t["w2a"], t["w2b"])
                teile[name] = Teil("loha", t, _skala(alpha_von(roh, f1b[0]), f1b[0]), f1a[0], f1b[1])
                fmt = fmt or "LyCORIS"
            else:
                t, formen_ = {}, {}
                for i in ("1", "2"):
                    if roh + f".lokr_w{i}" in keyset:
                        formen_[f"w{i}"] = form(roh + f".lokr_w{i}")
                    elif roh + f".lokr_w{i}_a" in keyset and roh + f".lokr_w{i}_b" in keyset:
                        formen_[f"w{i}a"], formen_[f"w{i}b"] = form(roh + f".lokr_w{i}_a"), form(roh + f".lokr_w{i}_b")
                if (len(formen_) not in (2, 3, 4) or not all(len(s) == 2 for s in formen_.values())
                        or not all(f"w{i}" in formen_ or f"w{i}a" in formen_ for i in ("1", "2"))):
                    unbekannt += 1
                    continue
                if any(f"w{i}a" in formen_ and formen_[f"w{i}a"][1] != formen_[f"w{i}b"][0] for i in ("1", "2")):
                    unbekannt += 1
                    continue
                gross = {i: formen_.get(f"w{i}") or (formen_[f"w{i}a"][0], formen_[f"w{i}b"][1]) for i in ("1", "2")}
                n_out, n_in = gross["1"][0] * gross["2"][0], gross["1"][1] * gross["2"][1]
                soll(name, (n_out, n_in))
                zerlegt = next((formen_[f"w{i}b"][0] for i in ("2", "1") if f"w{i}b" in formen_), 0)
                if zerlegt:
                    rang_pruefen(zerlegt)
                for n in formen_:
                    endung = f".lokr_{n[:2]}" + (f"_{n[2]}" if len(n) == 3 else "")
                    t[n] = f.get_tensor(roh + endung)
                    if not t[n].isfinite().all():
                        raise LoraFehler("die Datei enthält ungültige Zahlen (NaN/inf)")
                skala = _skala(alpha_von(roh, zerlegt), zerlegt) if zerlegt else 1.0
                teile[name] = Teil("lokr", t, skala, n_out, n_in)
                fmt = fmt or "LyCORIS"
    return teile, {"format": fmt, "schichten": len(teile), "unbekannt": unbekannt, "text_encoder": text_encoder}
