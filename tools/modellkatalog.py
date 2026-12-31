"""
modellkatalog.py - Modelle für die Motoren von NemiCLI, freiwillig nachzuladen (/einrichten modelle).

Jeder Eintrag nennt die offizielle Quelle auf Hugging Face mit fester Revision, Größe und SHA-256 jeder
Datei und den Ordner, in dem der Motor sie sucht. Geladen wird über hfladen.laden: fortsetzbar, erst
nach bestandener Prüfung abgelegt. Ein geändertes Repo ändert nichts – es gilt die angeheftete Revision.

Krea 2 steht nur als Hinweis drin (eigene Lizenz, offizielles Repo mit Anmeldung): Ordner und Link.
Nichts davon ist Pflicht; ohne Modell meldet der jeweilige Motor nur, dass es fehlt.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

try:
    from paths import INSTALL as _INSTALL, ROOT as _ROOT
except Exception:
    _ROOT = _INSTALL = Path(__file__).resolve().parent.parent

HF = "https://huggingface.co"


@dataclass(frozen=True)
class Datei:
    repo: str
    revision: str
    pfad: str                # im Repo
    groesse: int
    sha256: str
    unter: str = ""          # Unterordner im Zielordner (vae, text_encoders …)

    @property
    def name(self) -> str:
        return self.pfad.rsplit("/", 1)[-1]


@dataclass(frozen=True)
class Teil:
    id: str
    titel: str
    wozu: str
    lizenz: str
    lizenz_link: str
    ziel: Callable[[], Path]          # Ordner, in den geladen wird
    da: Callable[[], bool]            # schon eingerichtet (auch mit eigenen Dateien)?
    dateien: tuple[Datei, ...] = ()
    link: str = ""                    # nur Hinweis: hier selbst laden

    @property
    def groesse(self) -> int:
        return sum(d.groesse for d in self.dateien)

    @property
    def ladbar(self) -> bool:
        return bool(self.dateien)


# ---------------------------------------------------------------------------
# Wo die Motoren suchen (ohne sie zu importieren – manche laden torch schon beim Import)
# ---------------------------------------------------------------------------

try:
    import modellorte as _MO
except Exception:                                    # Selbsttest ohne Bootstrap
    _MO = None


def _neu(art: str, name: str = "") -> list[Path]:
    """Der neue Ort einer Art (modellorte), optional mit festem Modellordner; ohne modellorte leer."""
    if _MO is None:
        return []
    return [_MO.ordner(art) / name if name else _MO.ordner(art)]


def _ziel(art: str, alt: Path) -> Path:
    """Wohin geladen wird: der neue Ort, ohne modellorte der frühere."""
    return (_neu(art) or [alt])[0]


def _unterordner(basis: Path) -> list[Path]:
    try:
        return sorted(p for p in basis.iterdir() if p.is_dir())
    except OSError:
        return []


def _ggufs(d: Path) -> list[str]:
    try:
        return [p.name.lower() for p in d.glob("*.gguf")]
    except OSError:
        return []


def _alle_unter(*wurzeln: Path) -> list[Path]:
    return [d for w in wurzeln for d in _unterordner(w)]


def _gedaechtnis_da() -> bool:
    return any(_ggufs(d) or (d / "config.json").is_file()
               for d in _alle_unter(*_neu("suche"), _INSTALL / "Models" / "embeddings"))


def _reranker_da() -> bool:
    return any(len(_ggufs(d)) == 1 for d in _alle_unter(*_neu("sortieren"), _INSTALL / "Models" / "reranker"))


def _sehen_da() -> bool:
    return any(any("mmproj" in n for n in g) and any("mmproj" not in n for n in g)
               for g in map(_ggufs, _alle_unter(*_neu("sehen"), _INSTALL / "Vision")))


def _stimme_da() -> bool:
    ordner = _alle_unter(*_neu("stimme"), _INSTALL / "Vision", _INSTALL / "Sinne")
    return any(any("talker" in n for n in g) and any("tokenizer" in n for n in g) for g in map(_ggufs, ordner))


def _hoeren_da() -> bool:
    return any((d / "config.json").is_file() and (d / "model.safetensors").is_file() for d in _alle_unter(*_neu("hoeren")))


_MUSIK = [*_neu("musik"), *(b / "Models" / n for b in (_ROOT, _INSTALL) for n in ("Musik", "Music"))]


def _musik_da() -> bool:
    namen = set()
    for o in _MUSIK:
        if o.is_dir():
            namen |= {p.name for p in o.rglob("*.gguf")}
    return all(any(n.startswith(a) for n in namen) for a in ("acestep-v15-", "Qwen3-Embedding-", "vae-"))


def _flash_da() -> bool:
    return any((d / "lm" / "model.safetensors").is_file() and (d / "dit" / "weights.safetensors").is_file()
               and (d / "decoder" / "weights.safetensors").is_file()
               for o in _MUSIK if o.is_dir() for d in o.iterdir() if d.is_dir())


_PORTRAET = [*_neu("portraet", _MO.PORTRAET if _MO else ""), _ROOT / "Models" / "LivePortrait",
             _INSTALL / "Models" / "LivePortrait"]
_PORTRAET_TEILE = ("appearance_feature_extractor", "motion_extractor", "spade_generator", "warping_module",
                   "stitching_retargeting_module")


def _portraet_da() -> bool:
    for o in _PORTRAET:
        if o.is_dir() and all(any(o.rglob(s + ".pth")) or any(o.rglob(s + ".safetensors")) for s in _PORTRAET_TEILE) \
                and any(o.rglob("landmark.onnx")):
            return True
    return False


def _vorpruefer_ordner() -> Path:
    return _ziel("wache", _INSTALL / "KI-Modelle" / "KI-Wache" / "Vorpruefer") / (
        _MO.VORPRUEFER if _MO else "granite-4.0-h-350m")


def _vorpruefer_da() -> bool:
    o = _vorpruefer_ordner()
    return all((o / n).is_file() for n in ("config.json", "model.safetensors", "tokenizer.json"))


_CHAT_ERSATZ = _INSTALL / "KI-Modelle" / "KI-Chat" / "Chatmodell"   # ohne modellorte


def _lfm3_da() -> bool:
    return any(_ggufs(w / "LFM3Familie" / "Text")
               for w in dict.fromkeys((*_neu("chat"), _CHAT_ERSATZ, _INSTALL / "ModelGGUF")))   # ModelGGUF: früher


def _krea_ordner() -> Path:
    try:
        import krea
        return krea.krea_dir()
    except Exception:
        return _ROOT / "Models" / "Krea2"


def _krea_da() -> bool:
    try:
        import syscheck
        return syscheck.model_stock()["bildmodelle"] > 0
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Der Katalog (Revisionen, Größen und SHA-256 laut Hugging Face-API)
# ---------------------------------------------------------------------------

_APACHE = ("Apache 2.0", "https://www.apache.org/licenses/LICENSE-2.0")
_MIT = ("MIT", "https://opensource.org/license/mit")

_EMB = ("unsloth/embeddinggemma-2-GGUF", "031f0d4b35536f69ab3509d4893c923264fcf253")
_RR = ("ggml-org/Qwen3-Reranker-0.6B-Q8_0-GGUF", "a02f48bb4f057028298c21fa033da2b30d7742d5")
_VL = ("Qwen/Qwen3-VL-4B-Instruct-GGUF", "1cd86afb9a95c410a6038ab3b40d8b578c892266")
_TTS = ("Serveurperso/Qwen3-TTS-GGUF", "b7ee2e8c7459c3bea99da23e3d178125a7d1713c")
_WHISPER = ("openai/whisper-large-v3-turbo", "41f01f3fe87f28c78e2fbf8b568835947dd65ed9")
_ACE = ("Serveurperso/ACE-Step-1.5-GGUF", "666ac70204440867d8c01ba4b119cc79c95b370a")
_FLASH = ("ACE-Music/ACE-Music-V1-Flash", "24af681c6be59f85cca8213a898de2e0b854ea04")
_LP = ("KlingTeam/LivePortrait", "82a4fa6735ca58432b6ce39301b4b9ee066dea47")
_GRANITE = ("ibm-granite/granite-4.0-h-350m", "3b17b717b8f2f5d305b0a92c1491e239aeda19c8")

# LFM3: je Mitglied ein Unterordner (gguflokal.familien); die Entscheider eine Ebene tiefer, sie chatten nicht
_LFM3_LIZENZ = f"{HF}/LiquidAI/LFM3-1.7B-GGUF/blob/bad5729bba61d076fff20d2548e62526665af215/LICENSE"
_LFM3_TEXT = ("LiquidAI/LFM3-1.7B-GGUF", "bad5729bba61d076fff20d2548e62526665af215")
_LFM3_VL = ("LiquidAI/LFM3-VL-2B-GGUF", "b36554cfd35854b06429900131730cd80f092cdb")
_LFM3_AUDIO = ("LiquidAI/LFM3-Audio-2B-GGUF", "02355c1a141e464a064f2ab2c276638dbcb7f38a")
_LFM3_OMNI = ("LiquidAI/LFM3-Omni-2B-GGUF", "3d29af2ad166f8299c2d820937e47dc0add20ffc")
_D1 = ("LiquidAI/d1-2B-GGUF", "e968f6575f0d4fad928312d7af15cad90fd365c0")
_D1_OMNI = ("LiquidAI/d1-Omni-2B-GGUF", "c53ae0b1f92b17065e9158d34019c9ca1ea5bcf8")
_LFM3_DATEIEN = (
    (*_LFM3_TEXT, "Text", "LFM3-1.7B-Q8_0.gguf", 1846238496,
     "8f6b24182258205e9e01e21f1f24a1f208c1e8115578825d202ce39976af20b6"),
    (*_LFM3_VL, "VL", "LFM3-VL-2B-Q8_0.gguf", 1846238496,
     "e138e54189a751d90ea8c0b236360490613ecd465d28d68fa6094d3db7fa6727"),
    (*_LFM3_VL, "VL", "mmproj-LFM3-VL-2B-BF16.gguf", 378996032,
     "8e75a88afc0e6a3bcd637becbe720447ea0794934b7b417a1f42d5cfe0d9c288"),
    (*_LFM3_AUDIO, "Audio", "LFM3-Audio-2B-Q8_0.gguf", 1846236704,
     "d4e36902ba8f0ee7b333596030a59d650f88ac76660b4d9ba5ff77c3c2258fc0"),
    (*_LFM3_AUDIO, "Audio", "mmproj-LFM3-Audio-2B-Q8_0.gguf", 303811840,
     "2b6648b1fd48af16aa0877b0592b144d15070783673e038a379fdbc51d40e365"),
    (*_LFM3_OMNI, "Omni", "LFM3-Omni-2B-Q8_0.gguf", 1846240768,
     "59118f661eaacb93d204723d76355b53347f0940b508c11412f6290fd49158d4"),
    (*_LFM3_OMNI, "Omni", "mmproj-LFM3-Omni-2B-Q8_0.gguf", 506842528,
     "8a25f9d1931244429de404fccacfb7fb933970a36aa5688d2f5069f29c6b27b1"),
    (*_D1, "Entscheider/d1", "d1-2B-Q8_0.gguf", 1846240576,
     "073313d92b53b0ac8193db6e906cb3c78a98183d244b15b7b8f5426115c6738c"),
    (*_D1, "Entscheider/d1", "mmproj-d1-2B-Q8_0.gguf", 203031584,
     "62cc6d74fd1e5b1d6b48518566bf4c0cfd2468079a0c096ea323b74eed01e0d1"),
    (*_D1_OMNI, "Entscheider/d1-Omni", "d1-Omni-2B-Q8_0.gguf", 1846241184,
     "aedf1a7c341b4281979423dbc39e9c3d3ad1da8834156c8e75af5399ca3b0861"),
    (*_D1_OMNI, "Entscheider/d1-Omni", "mmproj-d1-Omni-2B-Q8_0.gguf", 326104096,
     "31778160ac0ec70f9b59f296aa1c8e70cbd1eb7e3a3ff873d695aaa4c7b8d674"),
)

KATALOG: tuple[Teil, ...] = (
    Teil("gedaechtnis", "💾 Gedächtnis", "Suche nach Bedeutung in Chats, Notizen, Wissen und Bildern "
         "(EmbeddingGemma 2, Text 310 MB + Bild-Teil)", *_APACHE,
         ziel=lambda: _ziel("suche", _INSTALL / "Models" / "embeddings") / "EmbeddingGemma2Q8_0", da=_gedaechtnis_da,
         dateien=(Datei(*_EMB, "embeddinggemma-2-Q8_0.gguf", 309855520,
                        "6f1bd4ac6c5df7444f9cca7ca36cafe6cfa34cd6f49fefb1e0b4be8143aed8bc"),
                  Datei(*_EMB, "mmproj-BF16.gguf", 982074880,
                        "995aaa56e88b9b631f651861d659b728a625ccc02a238be37cff56cf11dc0032"))),
    Teil("reranker", "🎯 Reranker", "sortiert Gedächtnis-Treffer nach Relevanz", *_APACHE,
         ziel=lambda: _ziel("sortieren", _INSTALL / "Models" / "reranker") / "Qwen3-Reranker-0.6B", da=_reranker_da,
         dateien=(Datei(*_RR, "qwen3-reranker-0.6b-q8_0.gguf", 639153184,
                        "22c9979ce4fbcdc5acdc310c6641c32797eff1aa980b8f7a2db8a8ea23429a48"),)),
    Teil("sehen", "👁 Bildbeschreiber", "beschreibt Bilder für Modelle, die selbst nicht sehen", *_APACHE,
         ziel=lambda: _ziel("sehen", _INSTALL / "Vision") / "Qwen3-VL-4B", da=_sehen_da,
         dateien=(Datei(*_VL, "Qwen3VL-4B-Instruct-Q4_K_M.gguf", 2497281664,
                        "66358cb18bb6b3b1b6675aa412c7a88ef01d228f481184d13668e5201c730a0a"),
                  Datei(*_VL, "mmproj-Qwen3VL-4B-Instruct-F16.gguf", 836180256,
                        "256f3a43bd4205ffef48d6b92715e1e70b5b0e9aef06522584967513a9985331"))),
    Teil("stimme", "🔊 Stimme", "liest vor, eigene Stimme je Persönlichkeit", *_APACHE,
         ziel=lambda: _ziel("stimme", _INSTALL / "Vision") / "Qwen3-TTS", da=_stimme_da,
         dateien=(Datei(*_TTS, "qwen-talker-1.7b-voicedesign-Q8_0.gguf", 2042833824,
                        "575610ab1ddcca4dca6bd9a64bcd859d93bbad8764f9cab24e1dbc0c51f62276"),
                  Datei(*_TTS, "qwen-tokenizer-12hz-Q8_0.gguf", 291150624,
                        "1883beeed99348fc35e23dd225e9082f93f6f8c109330a33d935baa8acdbfd94"))),
    Teil("hoeren", "🎤 Zuhören", "reden statt tippen mit /voice call; rechnet nur auf diesem PC "
         "(Whisper large-v3-turbo)", *_MIT,
         ziel=lambda: _ziel("hoeren", _INSTALL / "KI-Modelle" / "KI-Stimme" / "Hoermodell") / "whisper-large-v3-turbo",
         da=_hoeren_da,
         dateien=tuple(Datei(*_WHISPER, n, g, h) for n, g, h in (
             ("config.json", 1256, "c5b526b3e3cd64cd8940dabb45e8ba726629e22d8ed389c29b552f9140daf04a"),
             ("generation_config.json", 3772, "cce11bfe3aaa6ae9e072ea2637caaec8795e68d9b67e655a5af16ee509681a4c"),
             ("preprocessor_config.json", 340, "7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711"),
             ("special_tokens_map.json", 2186, "baea4ea09372eb4fca86b4e4346139fd73cb807d5087e9de0948e971739c3e74"),
             ("added_tokens.json", 34648, "3c51f66c4c21f9e126970078f11ae77a78c74aee8df606ee9daba86e467108e0"),
             ("normalizer.json", 52666, "bf1c507dc8724ca9cf9903640dacfb69dae2f00edee4f21ceba106a7392f26dd"),
             ("merges.txt", 493869, "2df2990a395e35e8dfbc7511e08c12d56018d8d04691e0133e5d63b21e154dc6"),
             ("vocab.json", 1036558, "e2aa043ef015641d363d8288e7c241c85e36a5c761fb303598e0710233344387"),
             ("tokenizer_config.json", 282843, "844b642c73a91359722f47b35705f7174686df33d252695d8572cf9ac03a6389"),
             ("tokenizer.json", 2710337, "297b13372ac43916285644fb9687add3cc62ee2a1adb60da3dc25cc94c1871fd"),
             ("model.safetensors", 1617824864, "542566a422ae4f3fd23f1ba11add198fca01bbf82e66e6a2857b3f608b1eb9d1")))),
    Teil("musik", "🎵 Musik", "komponiert Lieder mit Gesang (ACE-Step 1.5 Turbo)", *_MIT,
         ziel=lambda: _ziel("musik", _INSTALL / "Models" / "Music") / "ACE-Step-1.5", da=_musik_da,
         dateien=(Datei(*_ACE, "acestep-v15-turbo-Q8_0.gguf", 2549528000,
                        "288f708a61cfc241013a98a62f98ba331f83fe34d0d3559acdd9b0f6a2f7cd6b"),
                  Datei(*_ACE, "Qwen3-Embedding-0.6B-Q8_0.gguf", 784144960,
                        "972f23255e46adfe744a0eb9a0039f3c63988f65753b0968d776e8b27168c321"),
                  Datei(*_ACE, "vae-BF16.gguf", 337420928,
                        "0599862ac5d15cd308e1d2e368373aea6c02e25ebd1737ad4a4562a0901b0ef8"),
                  Datei(*_ACE, "acestep-5Hz-lm-1.7B-Q8_0.gguf", 1975837568,
                        "726f99a82f050b32ebc5c5e36acaa9d7acd06bfe5e579a62b00e0d0d6d0b7ec6"))),
    Teil("musikflash", "🎵 Musik lang", "komponiert Lieder bis 10 Minuten (ACE Music V1 Flash)",
         "ACE Music v1 Flash Community License", f"{HF}/ACE-Music/ACE-Music-V1-Flash/blob/main/LICENSE",
         ziel=lambda: _ziel("musik", _INSTALL / "Models" / "Music") / "ACE-Music-V1-Flash", da=_flash_da,
         dateien=(Datei(*_FLASH, "decoder/config.json", 144,
                        "f1a440488800691f618fa7a8141dab9802a286f539e0a1ab6be0c885f36fd080", "decoder"),
                  Datei(*_FLASH, "decoder/weights.safetensors", 724341928,
                        "e36eb8810b8eb80ab82de01996c911a3633eeb4b7ddb0c54c7ca469219790d77", "decoder"),
                  Datei(*_FLASH, "dit/config.json", 2580,
                        "4a99c114858753c95bc1a11f5a5abcb3b5d3373dd9adbc8c4575ba08682979b4", "dit"),
                  Datei(*_FLASH, "dit/tokenizer/tokenizer.json", 12807982,
                        "5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42", "dit/tokenizer"),
                  Datei(*_FLASH, "dit/weights.safetensors", 5875962576,
                        "338b34787ac0dd4b35310de62f6025bd0a1fd4a33e89daf0aa602cc2f1252db9", "dit"),
                  Datei(*_FLASH, "lm/config.json", 2671,
                        "fc4de93e15cbfeda620e3bc1d9d149005fab6d785988f68235aa57f03a7c9a45", "lm"),
                  Datei(*_FLASH, "lm/loop/config.json", 105,
                        "f29204824559f53becbb0ac54f29e12ffcc2ea61339c6b63314dbffe9e66a4cf", "lm/loop"),
                  Datei(*_FLASH, "lm/loop/weights.safetensors", 8397032,
                        "c89242cc2f040dc5c845f7c200cc2eb699a5158362968727b1d09ee0beb42c75", "lm/loop"),
                  Datei(*_FLASH, "lm/model.safetensors", 3896914424,
                        "f0349b60748138c2fb4cfade8c14ef9bfb6cb42336664b50470fef64fd213f88", "lm"),
                  Datei(*_FLASH, "lm/tokenizer.json", 26084173,
                        "180dc437638af067d84fa6fc44cc14a0073785b6451684dd2a0c25115b4814e9", "lm"))),
    Teil("portraet", "🎭 Porträt", "bewegte, sprechende Porträts (LivePortrait)", *_MIT,
         ziel=lambda: (_neu("portraet", _MO.PORTRAET) if _MO else [_INSTALL / "Models" / "LivePortrait"])[0],
         da=_portraet_da,
         dateien=tuple(Datei(*_LP, f"liveportrait/{p}", g, s) for p, g, s in (
             ("base_models/appearance_feature_extractor.pth", 3387959,
              "5279bb8654293dbdf327030b397f107237dd9212fb11dd75b83dfb635211ceb5"),
             ("base_models/motion_extractor.pth", 112545506,
              "251e6a94ad667a1d0c69526d292677165110ef7f0cf0f6d199f0e414e8aa0ca5"),
             ("base_models/spade_generator.pth", 221813590,
              "4780afc7909a9f84e24c01d73b31a555ef651521a1fe3b2429bd04534d992aee"),
             ("base_models/warping_module.pth", 182180086,
              "2f61a6f265fe344f14132364859a78bdbbc2068577170693da57fb96d636e282"),
             ("retargeting_models/stitching_retargeting_module.pth", 2393098,
              "3652d5a3f95099141a56986aaddec92fadf0a73c87a20fac9a2c07c32b28b611"),
             ("landmark.onnx", 114666491, "31d22a5041326c31f19b78886939a634a5aedcaa5ab8b9b951a1167595d147db")))),
    Teil("lfm3", "🧬 LFM3-Familie", "Team aus kleinen Modellen (Liquid AI, je um 2 B, Ausnahme von der 4B-Grenze): "
         "Text chattet, VL sieht, Audio und Omni warten auf Hören und Sprechen, d1 auf Entscheidungen; geladen "
         "wird nur, wer gebraucht wird. Danach /model → Lokal → LFM3Familie",
         "LFM Open License v1.0 (privat frei, gewerblich bis 10 Mio. $ Jahresumsatz)", _LFM3_LIZENZ,
         ziel=lambda: _ziel("chat", _CHAT_ERSATZ) / "LFM3Familie", da=_lfm3_da,
         dateien=tuple(Datei(repo, rev, pfad, g, s, unter) for repo, rev, unter, pfad, g, s in _LFM3_DATEIEN)),
    Teil("vorpruefer", "🛡 Wache-Vorprüfer", "sieht Alarme der Wache vor dem Weckruf: schließt einfache Fehlalarme "
         "selbst, schreibt der Cloud-KI zu allen anderen einen Brief (IBM Granite 4.0 H 350M, 690 MB)", *_APACHE,
         ziel=_vorpruefer_ordner, da=_vorpruefer_da,
         dateien=tuple(Datei(*_GRANITE, n, g, h) for n, g, h in (
             ("config.json", 1715, "c11be93f2e5f83096042b19c3df3b0d982819b63c5378e0b6a82c4fdbe017fac"),
             ("generation_config.json", 147, "7c04cb9d2ba771f7528fba5a7104999cdaf7566d02b5fbd58472829f62716177"),
             ("special_tokens_map.json", 579, "c08676c49fd7969a3130f72be6d4bf34da66aa484a6e21dffe359893a1bd5f2e"),
             ("tokenizer_config.json", 17659, "a5ec5daab12ba090a90f3dd169c8f9c275557013a87b9c1258dc7cb497a35c86"),
             ("tokenizer.json", 7153421, "e2bad66439538cb4d5a7580680932432ed9ece9d3b8577e675512bdf11599253"),
             ("model.safetensors", 680704864, "5e8e1b9957216467f080a186b13ef8886f23a6da273f55b8287f41de54faafc7")))),
    Teil("krea", "🎨 Krea 2 (Bilder malen)", "Diffusionsmodell im ComfyUI-Format, NVFP4 oder bf16, dazu "
         "text_encoders/ (Qwen3-VL-4B), vae/ und tokenizer/", "eigene Lizenz von Krea – vor dem Laden lesen",
         f"{HF}/krea/Krea-2-Turbo", ziel=_krea_ordner, da=_krea_da, link=f"{HF}/krea/Krea-2-Turbo"),
)


# Grundmodelle des Installations-Assistenten (einrichtungshelfer/gemmahelfer.py): eigener Ordner, damit sie nicht
# als Chat-Modell erscheinen. Immer Q4_K_M von unsloth.
_E2B = ("unsloth/gemma-4-E2B-it-GGUF", "0314792d7f1f7e229411f620751375812bb9faf2")
_E4B = ("unsloth/gemma-4-E4B-it-GGUF", "bfc15c382204943c3a8fff0c750b94ae2364d7a3")
_GEMMA_LIZENZ = ("Apache 2.0", "https://ai.google.dev/gemma/docs/gemma_4_license")


def _helfer_da(name: str) -> Callable[[], bool]:
    return lambda: any(_ggufs(w / name) for w in (*_neu("helfer"), _INSTALL / "Models" / "helfer"))


def _helfer_ziel(name: str) -> Callable[[], Path]:
    return lambda: _ziel("helfer", _INSTALL / "Models" / "helfer") / name


HELFER: dict[str, Teil] = {
    "gemma4-e2b": Teil("gemma4-e2b", "✨ Gemma 4 E2B", "Installations-Assistent für kleinere Grafikkarten", *_GEMMA_LIZENZ,
                       ziel=_helfer_ziel("gemma4-e2b"), da=_helfer_da("gemma4-e2b"),
                       dateien=(Datei(*_E2B, "gemma-4-E2B-it-Q4_K_M.gguf", 3106738272,
                                      "740185b21d22ceb83a11c3aa62ad5842ef32c70f6096d756bbee85a1e4ec34b8"),)),
    "gemma4-e4b": Teil("gemma4-e4b", "✨ Gemma 4 E4B", "Installations-Assistent ab etwa 8 GB Grafikspeicher", *_GEMMA_LIZENZ,
                       ziel=_helfer_ziel("gemma4-e4b"), da=_helfer_da("gemma4-e4b"),
                       dateien=(Datei(*_E4B, "gemma-4-E4B-it-Q4_K_M.gguf", 4977171584,
                                      "85a896a047553e842f25297ee5b031d64ff30147d9c4af17b1e4b394cd1fab87"),)),
}


def teil(id_: str) -> Teil | None:
    return next((t for t in KATALOG if t.id == id_), None) or HELFER.get(id_)


# Empfohlenes Paket: was jeder PC tragen kann, dazu ab EMPFOHLEN_GPU_MB Grafikspeicher Sehen und Stimme.
# Große Wunsch-Motoren (Musik, Porträt, LFM3, Krea) bleiben eine eigene Wahl.
EMPFOHLEN_IMMER = ("gedaechtnis", "reranker", "vorpruefer")
EMPFOHLEN_GPU = ("sehen", "stimme")
EMPFOHLEN_GPU_MB = 6000


def empfohlen(vram_mb: int | None) -> list[Teil]:
    """Die empfohlenen Teile für einen PC mit `vram_mb` Grafikspeicher (None/0 = keine Grafikkarte)."""
    ids = EMPFOHLEN_IMMER + (EMPFOHLEN_GPU if (vram_mb or 0) >= EMPFOHLEN_GPU_MB else ())
    return [t for i in ids if (t := teil(i)) is not None and t.ladbar]


def stand() -> list[tuple[Teil, bool]]:
    """(Teil, eingerichtet?) für alle Einträge."""
    aus = []
    for t in KATALOG:
        try:
            da = bool(t.da())
        except Exception:
            da = False
        aus.append((t, da))
    return aus


def quelle(d: Datei) -> str:
    return f"{HF}/{d.repo}/blob/{d.revision}/{d.pfad}"


def ziel_ordner(t: Teil, d: Datei) -> Path:
    o = t.ziel()
    return o / d.unter if d.unter else o


def als_hf_datei(d: Datei):
    """Für hfladen.laden: Pfad, Größe und SHA-256 aus dem Katalog – nicht aus dem aktuellen Repo."""
    import hfladen
    return hfladen.Datei(pfad=d.pfad, groesse=d.groesse, sha256=d.sha256)
