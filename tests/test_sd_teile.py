"""Teile des Stable-Diffusion-Bild-Motors (bildmotoren/sd_netz, sd_text, sd_vae) gegen die Referenz aus
diffusers und transformers.

Gerechnet wird mit winzigen Zufallsnetzen im Arbeitsspeicher – keine Modelldatei, keine Grafikkarte.
"""
import re
import sys
import unittest
from pathlib import Path

R = Path(__file__).resolve().parent.parent
for d in ("", "core", "engines", "tools", "ui"):
    if str(R / d) not in sys.path:
        sys.path.insert(0, str(R / d))

try:
    import torch
    import diffusers  # noqa: F401
    REFERENZ = True
except Exception:
    REFERENZ = False

_RES = {"norm1": "in_layers.0", "conv1": "in_layers.2", "time_emb_proj": "emb_layers.1", "norm2": "out_layers.0",
        "conv2": "out_layers.3", "conv_shortcut": "skip_connection"}


def _res_name(rest: str) -> str:
    kopf, _, ende = rest.partition(".")
    return f"{_RES[kopf]}.{ende}"


def original_namen(unet) -> dict:
    """Gewichte eines diffusers-Bildnetzes unter den Namen ganzer Checkpoints (input_blocks.…)."""
    lagen = unet.config.layers_per_block
    stufen = len(unet.config.block_out_channels)
    aus = {}
    for k, v in unet.state_dict().items():
        if k.startswith("time_embedding.linear_"):
            neu = f"time_embed.{0 if k.split('.')[1] == 'linear_1' else 2}.{k.split('.')[-1]}"
        elif k.startswith("add_embedding.linear_"):
            neu = f"label_emb.0.{0 if k.split('.')[1] == 'linear_1' else 2}.{k.split('.')[-1]}"
        elif k.startswith("conv_in."):
            neu = "input_blocks.0.0." + k.split(".", 1)[1]
        elif k.startswith("conv_norm_out."):
            neu = "out.0." + k.split(".", 1)[1]
        elif k.startswith("conv_out."):
            neu = "out.2." + k.split(".", 1)[1]
        elif (m := re.match(r"down_blocks\.(\d+)\.(resnets|attentions)\.(\d+)\.(.+)", k)):
            b, art, lage, rest = int(m[1]), m[2], int(m[3]), m[4]
            i = 1 + b * (lagen + 1) + lage
            neu = f"input_blocks.{i}.0.{_res_name(rest)}" if art == "resnets" else f"input_blocks.{i}.1.{rest}"
        elif (m := re.match(r"down_blocks\.(\d+)\.downsamplers\.0\.conv\.(.+)", k)):
            neu = f"input_blocks.{(int(m[1]) + 1) * (lagen + 1)}.0.op.{m[2]}"
        elif (m := re.match(r"mid_block\.resnets\.(\d)\.(.+)", k)):
            neu = f"middle_block.{int(m[1]) * 2}.{_res_name(m[2])}"
        elif k.startswith("mid_block.attentions.0."):
            neu = "middle_block.1." + k.split(".", 3)[3]
        elif (m := re.match(r"up_blocks\.(\d+)\.(resnets|attentions)\.(\d+)\.(.+)", k)):
            b, art, lage, rest = int(m[1]), m[2], int(m[3]), m[4]
            i = b * (lagen + 1) + lage
            neu = f"output_blocks.{i}.0.{_res_name(rest)}" if art == "resnets" else f"output_blocks.{i}.1.{rest}"
        elif (m := re.match(r"up_blocks\.(\d+)\.upsamplers\.0\.conv\.(.+)", k)):
            b = int(m[1])
            hat_text = "CrossAttn" in unet.config.up_block_types[b]
            neu = f"output_blocks.{b * (lagen + 1) + lagen}.{2 if hat_text else 1}.conv.{m[2]}"
        else:
            raise AssertionError(f"unbekannter Name: {k}")
        aus[neu] = v
    assert stufen >= 2
    return aus


def _zufall(modell) -> None:
    """Auch die mit Null beginnenden Ausgänge würfeln – sonst prüft der Vergleich diese Schichten nicht."""
    g = torch.Generator().manual_seed(7)
    with torch.no_grad():
        for p in modell.parameters():
            p.copy_(torch.randn(p.shape, generator=g) * 0.05)


@unittest.skipUnless(REFERENZ, "torch und diffusers nur in der Entwicklungs-Umgebung")
class Bildnetz(unittest.TestCase):
    def _sd15(self):
        from diffusers import UNet2DConditionModel
        unet = UNet2DConditionModel(
            sample_size=8, in_channels=4, out_channels=4, block_out_channels=(32, 64), layers_per_block=2,
            down_block_types=("CrossAttnDownBlock2D", "DownBlock2D"),
            up_block_types=("UpBlock2D", "CrossAttnUpBlock2D"), cross_attention_dim=768, attention_head_dim=8)
        _zufall(unet)
        return unet.eval()

    def _sdxl(self):
        from diffusers import UNet2DConditionModel
        unet = UNet2DConditionModel(
            sample_size=8, in_channels=4, out_channels=4, block_out_channels=(64, 128), layers_per_block=2,
            down_block_types=("DownBlock2D", "CrossAttnDownBlock2D"),
            up_block_types=("CrossAttnUpBlock2D", "UpBlock2D"), cross_attention_dim=2048,
            attention_head_dim=(1, 2), transformer_layers_per_block=(1, 2), use_linear_projection=True,
            addition_embed_type="text_time", addition_time_embed_dim=256,
            projection_class_embeddings_input_dim=2816)
        _zufall(unet)
        return unet.eval()

    def test_sd15_einzelbild_wie_die_referenz(self):
        from bildmotoren import sd_netz
        unet = self._sd15()
        sd = original_namen(unet)
        formen = {k: tuple(v.shape) for k, v in sd.items()}
        self.assertEqual(sd_netz.bauart(formen), "sd15")
        self.assertIsNone(sd_netz.bauart({**formen, "input_blocks.0.0.weight": (32, 9, 3, 3)}))   # Inpainting
        g = torch.Generator().manual_seed(1)
        x, text = torch.randn(2, 4, 8, 8, generator=g), torch.randn(2, 77, 768, generator=g)
        t = torch.tensor([10, 900])
        with torch.no_grad():
            soll = unet(x, t, text).sample
            ist = sd_netz.Netz(sd)(x, t, text)
        self.assertLess((soll - ist).abs().max().item(), 2e-6)

    def test_sdxl_einzelbild_wie_die_referenz(self):
        from bildmotoren import sd_netz
        unet = self._sdxl()
        sd = original_namen(unet)
        self.assertEqual(sd_netz.bauart({k: tuple(v.shape) for k, v in sd.items()}), "sdxl")
        g = torch.Generator().manual_seed(2)
        x, text = torch.randn(1, 4, 8, 8, generator=g), torch.randn(1, 77, 2048, generator=g)
        gepoolt = torch.randn(1, 1280, generator=g)
        t = torch.tensor([500])
        zeit_ids = torch.tensor([[64.0, 96.0, 0.0, 0.0, 64.0, 96.0]])
        with torch.no_grad():
            soll = unet(x, t, text, added_cond_kwargs={"text_embeds": gepoolt, "time_ids": zeit_ids}).sample
            zusatz = sd_netz.zusatz_sdxl(gepoolt, 64, 96, x.device, torch.float32)
            ist = sd_netz.Netz(sd)(x, t, text, zusatz=zusatz)
        self.assertLess((soll - ist).abs().max().item(), 2e-6)

    def test_stufen(self):
        from bildmotoren import sd_netz
        self.assertEqual(sd_netz.stufen({k: () for k in original_namen(self._sd15())}), 2)


def _clip(breite: int, schichten: int, akt: str, projektion: bool = False):
    from transformers import CLIPTextConfig, CLIPTextModel, CLIPTextModelWithProjection
    cfg = CLIPTextConfig(vocab_size=49408, hidden_size=breite, intermediate_size=2 * breite,
                         num_hidden_layers=schichten, num_attention_heads=breite // 64, max_position_embeddings=77,
                         hidden_act=akt, projection_dim=breite, bos_token_id=0, eos_token_id=2, pad_token_id=1)
    modell = (CLIPTextModelWithProjection if projektion else CLIPTextModel)(cfg)
    _zufall(modell)
    return modell.eval()


def clip_namen(modell) -> dict:
    """Gewichte eines transformers-CLIP mit dem Vorsatz `text_model.`, wie sie im Checkpoint stehen
    (neuere transformers lassen ihn weg)."""
    return {(k if k.startswith(("text_model.", "text_projection.")) else "text_model." + k): v
            for k, v in modell.state_dict().items() if not k.endswith("position_ids")}


def openclip_namen(modell) -> dict:
    """Gewichte eines transformers-CLIP unter den Namen von OpenCLIP (wie CLIP-G im SDXL-Checkpoint)."""
    sd = clip_namen(modell)
    aus = {"token_embedding.weight": sd["text_model.embeddings.token_embedding.weight"],
           "positional_embedding": sd["text_model.embeddings.position_embedding.weight"],
           "ln_final.weight": sd["text_model.final_layer_norm.weight"],
           "ln_final.bias": sd["text_model.final_layer_norm.bias"],
           "text_projection": sd["text_projection.weight"].T.contiguous()}
    for i in range(modell.config.num_hidden_layers):
        a, n = f"text_model.encoder.layers.{i}.", f"transformer.resblocks.{i}."
        aus[n + "attn.in_proj_weight"] = torch.cat([sd[a + f"self_attn.{c}_proj.weight"] for c in "qkv"])
        aus[n + "attn.in_proj_bias"] = torch.cat([sd[a + f"self_attn.{c}_proj.bias"] for c in "qkv"])
        for alt, neu in (("self_attn.out_proj", "attn.out_proj"), ("layer_norm1", "ln_1"), ("layer_norm2", "ln_2"),
                         ("mlp.fc1", "mlp.c_fc"), ("mlp.fc2", "mlp.c_proj")):
            for teil in ("weight", "bias"):
                aus[f"{n}{neu}.{teil}"] = sd[f"{a}{alt}.{teil}"]
    return aus


def vae_namen(vae) -> dict:
    """Gewichte einer diffusers-VAE unter den Original-Namen (encoder.down.0.block.0 …)."""
    from bildmotoren import vae_flux
    stufen = len(vae.config.block_out_channels)
    aus = {}
    for k, v in vae.state_dict().items():
        if k.startswith("decoder."):
            k = vae_flux._original_name(k, stufen)
        elif k.startswith("encoder."):
            k = k.replace("encoder.conv_norm_out.", "encoder.norm_out.")
            k = re.sub(r"encoder\.mid_block\.resnets\.(\d)\.", lambda m: f"encoder.mid.block_{int(m[1]) + 1}.", k)
            k = k.replace("encoder.mid_block.attentions.0.group_norm.", "encoder.mid.attn_1.norm.")
            for alt, neu in (("to_q", "q"), ("to_k", "k"), ("to_v", "v"), ("to_out.0", "proj_out")):
                k = k.replace(f"encoder.mid_block.attentions.0.{alt}.", f"encoder.mid.attn_1.{neu}.")
            k = re.sub(r"encoder\.down_blocks\.(\d+)\.resnets\.(\d+)\.", r"encoder.down.\1.block.\2.", k)
            k = re.sub(r"encoder\.down_blocks\.(\d+)\.downsamplers\.0\.", r"encoder.down.\1.downsample.", k)
            k = k.replace(".conv_shortcut.", ".nin_shortcut.")
        aus[k] = v
    return aus


def _vae(stufen: int = 2):
    """Mini-VAE; mit vier Stufen verkleinert sie 8× wie die echte."""
    from diffusers import AutoencoderKL
    vae = AutoencoderKL(in_channels=3, out_channels=3, latent_channels=4,
                        block_out_channels=(32, 64) if stufen == 2 else (32,) * stufen,
                        down_block_types=("DownEncoderBlock2D",) * stufen,
                        up_block_types=("UpDecoderBlock2D",) * stufen, layers_per_block=1, norm_num_groups=32)
    _zufall(vae)
    return vae.eval()


IDS = [49406, 320, 1125, 539, 49407] + [49407] * 72


@unittest.skipUnless(REFERENZ, "torch und diffusers nur in der Entwicklungs-Umgebung")
class TextUndVae(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.ordner = Path(tempfile.mkdtemp(prefix="sd_teile_"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.ordner, ignore_errors=True))

    def _datei(self, gewichte: dict) -> Path:
        from safetensors.torch import save_file
        pfad = self.ordner / "probe.safetensors"
        save_file({k: v.contiguous() for k, v in gewichte.items()}, str(pfad))
        return pfad

    def test_clip_l_wie_transformers(self):
        from bildmotoren import sd_text
        modell = _clip(128, 3, "quick_gelu")
        pfad = self._datei({"cond_stage_model.transformer." + k: v for k, v in clip_namen(modell).items()})
        with torch.no_grad():
            soll = modell(torch.tensor([IDS]), output_hidden_states=True)
        letzter, vorletzter, gepoolt = sd_text.zustaende(sd_text.laden_l(pfad), IDS, "cpu")
        self.assertLess((soll.last_hidden_state[0] - letzter).abs().max().item(), 1e-5)
        self.assertLess((soll.hidden_states[-2][0] - vorletzter).abs().max().item(), 1e-5)
        self.assertIsNone(gepoolt)
        self.assertEqual(tuple(sd_text.text_sd15(sd_text.laden_l(pfad), IDS, "cpu", torch.float32).shape), (1, 77, 128))

    def test_clip_g_wie_transformers(self):
        from bildmotoren import sd_text
        modell = _clip(128, 3, "gelu", projektion=True)
        pfad = self._datei({sd_text.VORSATZ_G + k: v for k, v in openclip_namen(modell).items()})
        ids = sd_text.ids_g(IDS)
        self.assertEqual(ids[:6], [49406, 320, 1125, 539, 49407, 0])
        with torch.no_grad():
            soll = modell(torch.tensor([ids]), output_hidden_states=True)
        _letzter, vorletzter, gepoolt = sd_text.zustaende(sd_text.laden_g(pfad), ids, "cpu")
        self.assertLess((soll.hidden_states[-2][0] - vorletzter).abs().max().item(), 1e-5)
        self.assertLess((soll.text_embeds[0] - gepoolt).abs().max().item(), 1e-5)

    def test_vae_ein_und_auspacken_wie_die_referenz(self):
        from bildmotoren import sd_vae
        vae = _vae()
        pfad = self._datei({sd_vae.VORSATZ + k: v for k, v in vae_namen(vae).items()})
        sd = sd_vae.laden(pfad)
        g = torch.Generator().manual_seed(4)
        bild = (torch.rand(32, 48, 3, generator=g) * 255).round().to(torch.uint8)
        with torch.no_grad():
            x = bild.float().permute(2, 0, 1)[None] / 127.5 - 1.0
            soll_latent = vae.encode(x).latent_dist.mean * sd_vae.SKALA["sd15"]
            latent = sd_vae.einpacken(sd, bild.numpy(), "sd15", "cpu")
            self.assertLess((soll_latent - latent).abs().max().item(), 1e-5)
            stapel = torch.randn(5, 4, 16, 24, generator=g)                  # die Mini-VAE verkleinert nur 2×
            soll = vae.decode(stapel / sd_vae.SKALA["sdxl"]).sample
            soll = ((soll.permute(0, 2, 3, 1).clamp(-1, 1) + 1) * 127.5).round().to(torch.uint8).numpy()
            ist = sd_vae.auspacken(sd, stapel, "sdxl", "cpu")
        self.assertEqual(ist.shape, (5, 32, 48, 3))
        self.assertLessEqual(int(abs(soll.astype(int) - ist.astype(int)).max()), 1)


if __name__ == "__main__":
    unittest.main()
