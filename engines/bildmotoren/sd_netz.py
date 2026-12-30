"""
sd_netz.py - Das Bildnetz von Stable Diffusion (SD 1.5 und SDXL).

Gewichte mit den Namen ganzer Checkpoints (`input_blocks.4.1.transformer_blocks.0.attn1.to_q`). Der Aufbau
(Stufen, Kanäle, Blöcke, Köpfe) kommt aus den Namen und Formen der Datei.
"""

from __future__ import annotations

import math
import re
import sys

GN_GRUPPEN = 32
KOPF_BREITE = 64                 # SDXL: Breite je Kopf; SD 1.5 rechnet fest mit 8 Köpfen
ADM_TEIL = 256                   # SDXL: Breite je Zusatzwert (Größe, Ausschnitt, Zielgröße)


def erkennen(alle: dict) -> bool:
    """Bildnetz von SD 1.5 oder SDXL (Namen ohne Vorsatz)."""
    return bauart(alle) is not None


def bauart(alle: dict) -> str | None:
    """„sd15“ oder „sdxl“ nach der Breite des Text-Eingangs – sonst None. Netze mit mehr als vier Eingangskanälen
    (Inpainting, Bearbeiten nach Anweisung) brauchen zusätzliche Eingaben und gehören nicht dazu."""
    eingang = alle.get("input_blocks.0.0.weight")
    if eingang is not None and len(eingang) == 4 and int(eingang[1]) != 4:
        return None
    form = alle.get("input_blocks.1.1.transformer_blocks.0.attn2.to_k.weight") \
        or alle.get("input_blocks.4.1.transformer_blocks.0.attn2.to_k.weight")
    if form is None or "time_embed.0.weight" not in alle or "out.2.weight" not in alle:
        return None
    if int(form[1]) == 768 and "label_emb.0.0.weight" not in alle:
        return "sd15"
    if int(form[1]) == 2048 and "label_emb.0.0.weight" in alle:
        return "sdxl"
    return None


def stufen(alle: dict) -> int:
    """Auflösungs-Stufen eines Bildnetzes: SD 1.5 hat vier, SDXL drei."""
    return 1 + sum(1 for k in alle if re.fullmatch(r"input_blocks\.\d+\.0\.op\.weight", k))


# ===========================================================================
#  Bausteine
# ===========================================================================

def zeit_einbettung(t, breite: int):
    """Sinus-Einbettung (Kosinus zuerst), wie im Original."""
    import torch
    halb = breite // 2
    freq = torch.exp(-math.log(10000.0) * torch.arange(halb, dtype=torch.float32, device=t.device) / halb)
    arg = t.float()[:, None] * freq[None]
    return torch.cat([torch.cos(arg), torch.sin(arg)], dim=-1)


def _gn(x, sd, p, eps=1e-5):
    import torch.nn.functional as F
    return F.group_norm(x, GN_GRUPPEN, sd[p + ".weight"], sd[p + ".bias"], eps)


def _lora():
    """Das LoRA-Modul, wenn gerade LoRAs angemeldet sind (lora.aktiv) – sonst None."""
    mod = sys.modules.get("lora")
    return mod if mod is not None and mod.angemeldet() else None


def _conv(x, sd, p, pad=1, schritt=1):
    import torch.nn.functional as F
    y = F.conv2d(x, sd[p + ".weight"], sd[p + ".bias"], stride=schritt, padding=pad)
    return y if (L := _lora()) is None else L.zusatz_faltung(p, x, y, schritt, pad)


def _lin(x, sd, p):
    import torch.nn.functional as F
    y = F.linear(x, sd[p + ".weight"], sd.get(p + ".bias"))
    return y if (L := _lora()) is None else L.zusatz(p, x, y)


def _ln(x, sd, p):
    import torch.nn.functional as F
    return F.layer_norm(x, (x.shape[-1],), sd[p + ".weight"], sd[p + ".bias"], 1e-5)


def _aufmerksamkeit(x, kontext, sd, p, koepfe: int):
    import torch.nn.functional as F
    b, n, _ = x.shape
    q = _lin(x, sd, p + ".to_q").view(b, n, koepfe, -1).transpose(1, 2)
    k = _lin(kontext, sd, p + ".to_k").view(b, kontext.shape[1], koepfe, -1).transpose(1, 2)
    v = _lin(kontext, sd, p + ".to_v").view(b, kontext.shape[1], koepfe, -1).transpose(1, 2)
    a = F.scaled_dot_product_attention(q, k, v).transpose(1, 2).reshape(b, n, -1)
    return _lin(a, sd, p + ".to_out.0")


def _vorwaerts(x, sd, p):
    """FeedForward mit GEGLU."""
    import torch.nn.functional as F
    h, tor = _lin(x, sd, p + ".net.0.proj").chunk(2, dim=-1)
    return _lin(h * F.gelu(tor), sd, p + ".net.2")


def _res(x, emb, sd, p):
    import torch.nn.functional as F
    h = _conv(F.silu(_gn(x, sd, p + ".in_layers.0")), sd, p + ".in_layers.2")
    h = h + _lin(F.silu(emb), sd, p + ".emb_layers.1")[:, :, None, None]
    h = _conv(F.silu(_gn(h, sd, p + ".out_layers.0")), sd, p + ".out_layers.3")
    if p + ".skip_connection.weight" in sd:
        x = _conv(x, sd, p + ".skip_connection", pad=0)
    return x + h


def _bild_transformer(x, kontext, sd, p, koepfe: int):
    """Blöcke mit Selbst- und Text-Aufmerksamkeit über die Bildpunkte eines Bildes."""
    b, c, hh, ww = x.shape
    h = _gn(x, sd, p + ".norm", 1e-6)
    linear = sd[p + ".proj_in.weight"].dim() == 2
    if linear:
        h = _lin(h.flatten(2).transpose(1, 2), sd, p + ".proj_in")
    else:
        h = _conv(h, sd, p + ".proj_in", pad=0).flatten(2).transpose(1, 2)
    j = 0
    while f"{p}.transformer_blocks.{j}.norm1.weight" in sd:
        q = f"{p}.transformer_blocks.{j}"
        n = _ln(h, sd, q + ".norm1")
        h = h + _aufmerksamkeit(n, n, sd, q + ".attn1", koepfe)
        h = h + _aufmerksamkeit(_ln(h, sd, q + ".norm2"), kontext, sd, q + ".attn2", koepfe)
        h = h + _vorwaerts(_ln(h, sd, q + ".norm3"), sd, q + ".ff")
        j += 1
    if linear:
        h = _lin(h, sd, p + ".proj_out").transpose(1, 2).reshape(b, c, hh, ww)
    else:
        h = _conv(h.transpose(1, 2).reshape(b, c, hh, ww), sd, p + ".proj_out", pad=0)
    return x + h


# ===========================================================================
#  Das Netz
# ===========================================================================

class Netz:
    """Bildnetz auf dem Gerät. `sd`: Gewichte des Bildnetzes."""

    def __init__(self, sd: dict):
        self.sd = sd
        self.art = bauart({k: tuple(v.shape) for k, v in sd.items()})
        if self.art is None:
            raise RuntimeError("Kein Bildnetz von SD 1.5 oder SDXL.")
        self.breite = int(sd["time_embed.0.weight"].shape[1])
        self.eingaenge = self._zaehlen("input_blocks")
        self.ausgaenge = self._zaehlen("output_blocks")

    def _zaehlen(self, teil: str) -> int:
        return 1 + max(int(k.split(".")[1]) for k in self.sd if k.startswith(teil + "."))

    def _koepfe(self, kanaele: int) -> int:
        return 8 if self.art == "sd15" else kanaele // KOPF_BREITE

    def __call__(self, x, t, kontext, *, zusatz=None):
        """Rauschvorhersage. x: (Stapel, 4, h, w), t: (Stapel,) Zeitschritte 0…999,
        kontext: (Stapel, 77, Breite), zusatz (SDXL): (Stapel, 2816) gepoolter Text + Zusatzwerte."""
        import torch
        import torch.nn.functional as F
        sd = self.sd
        emb = zeit_einbettung(t, self.breite).to(x.dtype)
        emb = _lin(_silu(_lin(emb, sd, "time_embed.0")), sd, "time_embed.2")
        if "label_emb.0.0.weight" in sd:
            if zusatz is None:
                raise RuntimeError("SDXL braucht den gepoolten Text und die Zusatzwerte.")
            emb = emb + _lin(_silu(_lin(zusatz.to(x.dtype), sd, "label_emb.0.0")), sd, "label_emb.0.2")
        merker = []
        h = x
        for i in range(self.eingaenge):
            p = f"input_blocks.{i}"
            if i == 0:
                h = _conv(h, sd, p + ".0")
            elif p + ".0.op.weight" in sd:
                h = _conv(h, sd, p + ".0.op", schritt=2)
            else:
                h = _res(h, emb, sd, p + ".0")
                if p + ".1.norm.weight" in sd:
                    h = _bild_transformer(h, kontext, sd, p + ".1", self._koepfe(h.shape[1]))
            merker.append(h)
        h = _res(h, emb, sd, "middle_block.0")
        h = _bild_transformer(h, kontext, sd, "middle_block.1", self._koepfe(h.shape[1]))
        h = _res(h, emb, sd, "middle_block.2")
        for i in range(self.ausgaenge):
            p = f"output_blocks.{i}"
            h = _res(torch.cat([h, merker.pop()], dim=1), emb, sd, p + ".0")
            n = 1
            if p + ".1.norm.weight" in sd:
                h = _bild_transformer(h, kontext, sd, p + ".1", self._koepfe(h.shape[1]))
                n = 2
            if f"{p}.{n}.conv.weight" in sd:
                h = _conv(F.interpolate(h, scale_factor=2.0, mode="nearest"), sd, f"{p}.{n}.conv")
        return _conv(_silu(_gn(h, sd, "out.0")), sd, "out.2")

def _silu(x):
    import torch.nn.functional as F
    return F.silu(x)


def zusatz_sdxl(gepoolt, hoehe: int, breite: int, device, dtype):
    """SDXL-Zusatz (1, 2816): gepoolter Text (1280) + Größe, Ausschnitt (0, 0) und Zielgröße als Sinus-Werte."""
    import torch
    werte = torch.tensor([hoehe, breite, 0, 0, hoehe, breite], dtype=torch.float32, device=device)
    return torch.cat([gepoolt.reshape(1, -1).float().to(device),
                      zeit_einbettung(werte, ADM_TEIL).reshape(1, -1)], dim=1).to(dtype)
