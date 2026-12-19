"""Reranker im GGUF-Format (z. B. Qwen3-Reranker): Frage + Dokument -> Relevanz 0..1.

Ein Cross-Encoder: Frage und Dokument gehen zusammen durch das Modell (Vorlage aus
`tokenizer.chat_template.rerank`). Der Zustand des letzten Tokens nach der Schluss-Norm
läuft durch den Klassifikator-Kopf `cls.output` (Zeilen „yes“/„no“); die Relevanz ist
softmax(yes, no)[yes] – wie llama.cpp mit pooling_type 4 (rank).
"""
from __future__ import annotations

import contextlib
import re
from typing import List, Optional

import torch

from .gguf import GGUFError, GGUFFile
from .models import build_model
from .models.common import GPU_SPERRE, KV_GROWTH
from .qlinear import kernel_available
from .quant import dequantize
from .tokenizer import Tokenizer

POOLING_RANG = 4                   # llama.cpp: LLAMA_POOLING_TYPE_RANK
VORLAGE_STANDARD = ("<|im_start|>system\nJudge whether the Document meets the requirements based on the Query and "
                    "the Instruct provided. Note that the answer can only be \"yes\" or \"no\".<|im_end|>\n"
                    "<|im_start|>user\n<Instruct>: Given a web search query, retrieve relevant passages that answer "
                    "the query\n<Query>: {query}\n<Document>: {document}<|im_end|>\n<|im_start|>assistant\n"
                    "<think>\n\n</think>\n\n")
DOKUMENT_MAX = 1536                # Token je Dokument, der Rest wird abgeschnitten
DOKUMENT_MIN = 16                  # so viel Platz bleibt dem Dokument auch bei langer Frage


class Nachsortierer:
    def __init__(self, pfad: str, device: Optional[str] = None, max_tokens: int = 2048):
        if device is None:
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = torch.device(device)
        self.max_tokens = max(64, min(int(max_tokens), KV_GROWTH - 8))
        self.gg = GGUFFile(pfad)
        try:
            a = self.gg.architecture
            if self.gg.get(f"{a}.pooling_type") != POOLING_RANG:
                raise GGUFError("pooling_type is not rank – not a reranker")
            labels = [str(x).strip().lower() for x in (self.gg.get(f"{a}.classifier.output_labels") or [])]
            ti = self.gg.tensors.get("cls.output.weight")
            dim = int(self.gg.require(f"{a}.embedding_length"))
            if ti is None or ti.shape != (2, dim):
                raise GGUFError("cls.output.weight (2 x embedding_length) missing – an incomplete reranker conversion")
            self.ja = labels.index("yes") if "yes" in labels else 0
            roh = torch.frombuffer(bytearray(self.gg.tensor_bytes(ti)), dtype=torch.uint8)
            self.kopf = dequantize(roh, ti.ggml_type, ti.n_elements).reshape(ti.shape).to(self.device)
            self.vorlage = str(self.gg.get("tokenizer.chat_template.rerank") or VORLAGE_STANDARD)
            if "{query}" not in self.vorlage or "{document}" not in self.vorlage:
                raise GGUFError("rerank template without {query}/{document}")
            self.tok = Tokenizer(self.gg)
            self._vorlage_vorbereiten()
            dtype = torch.bfloat16 if self.device.type == "cuda" else torch.float32
            with GPU_SPERRE:                        # nicht neben dem Bau einer Engine (KV_GPU_SLOTS, SCHICHTEN_RAM)
                self.model = build_model(self.gg, self.device, dtype, self.max_tokens + 2,
                                         quant=kernel_available(self.device))
            if not hasattr(self.model, "einbetten"):
                raise GGUFError(f"architecture {a!r} cannot be used as a reranker")
            self.model.graph = None
            self.arch = a
            self.name = str(self.gg.get("general.basename", "") or self.gg.get("general.name", "") or "")
        except BaseException:
            self.close()
            raise

    def _vorlage_vorbereiten(self) -> None:
        """Sondermarken und Gerüst der Vorlage einmal beim Laden zerlegen statt je Dokument."""
        marken_liste = sorted((m for m in self.tok.special if m and m in self.vorlage), key=len, reverse=True)
        self._marken = frozenset(marken_liste)
        self._muster = re.compile("(" + "|".join(map(re.escape, marken_liste)) + ")") if marken_liste else None
        self._vorn, _, self._rest = self.vorlage.partition("{document}")
        self._hinten_ids = self._mit_marken(self._rest)
        self._geruest = len(self._mit_marken(self._vorn)) + len(self._hinten_ids)

    def _mit_marken(self, text: str, frage_ids: List[int] = ()) -> List[int]:
        """Vorlagen-Text: Sondermarken der Vorlage (<|im_start|>, <think> …) als ihre eigenen Token,
        der Rest als gewöhnlicher Text; für {query} kommen `frage_ids` (die Frage, ebenfalls als Text)."""
        if not hasattr(self, "_muster"):
            self._vorlage_vorbereiten()
        ids: List[int] = []
        for i, teil in enumerate(text.split("{query}")):
            if i:
                ids += list(frage_ids)
            for stueck in (self._muster.split(teil) if self._muster else [teil]):
                if stueck in self._marken:
                    ids.append(self.tok.special_id(stueck))
                elif stueck:
                    ids += self.tok.encode(stueck)
        return ids

    def _vorn_fuer(self, frage: str) -> List[int]:
        if not hasattr(self, "_geruest"):               # ohne __init__ gebaut (Tests): jetzt zerlegen
            self._vorlage_vorbereiten()
        frage_ids = self.tok.encode(frage)[:max(0, self.max_tokens - self._geruest - DOKUMENT_MIN)]
        return self._mit_marken(self._vorn, frage_ids)

    def tokens(self, frage: str, dokument: str, _vorn_ids: Optional[List[int]] = None) -> List[int]:
        """Vorlage mit Frage und Dokument; zu lange Fragen und Dokumente werden hinten gekürzt, die Vorlage
        bleibt ganz – sonst schnitte das Kürzen ihren Anfang ab."""
        vorn_ids = self._vorn_fuer(frage) if _vorn_ids is None else _vorn_ids
        platz = max(DOKUMENT_MIN, min(DOKUMENT_MAX, self.max_tokens - len(vorn_ids) - len(self._hinten_ids)))
        dok_ids = self.tok.encode(dokument)[:platz]
        return (vorn_ids + dok_ids + self._hinten_ids)[-self.max_tokens:]

    @torch.inference_mode()
    def bewerten(self, frage: str, dokumente: List[str], sperre=None) -> List[float]:
        """Relevanz 0..1 je Dokument (in derselben Reihenfolge). Kurze Paare laufen gepackt in einem
        Durchgang (bis `stapel_platz` Token), sodass die Gewichte nur einmal je Gruppe gelesen werden."""
        if not dokumente:
            return []
        vorn_ids = self._vorn_fuer(frage)
        folgen = [self.tokens(frage, d, _vorn_ids=vorn_ids) for d in dokumente]
        platz = self.model.stapel_platz() if hasattr(self.model, "stapel_platz") else 0
        packen: List[List[int]] = []
        belegt = 0
        for i, f in enumerate(folgen):
            if packen and belegt + len(f) <= platz:
                packen[-1].append(i)
                belegt += len(f)
            else:
                packen.append([i])
                belegt = len(f)
        raus: List[float] = [0.0] * len(folgen)
        kopf_t = self.kopf.float().t()
        for gruppe in packen:
            with (sperre() if sperre else contextlib.nullcontext()):
                if len(gruppe) == 1:
                    vecs = [self.model.einbetten(folgen[gruppe[0]], "last")]
                else:
                    vecs = self.model.einbetten_stapel([folgen[i] for i in gruppe], "last")
            h = torch.stack([v.float() for v in vecs])
            werte = torch.softmax(h @ kopf_t, dim=-1)[:, self.ja].tolist()
            for i, w in zip(gruppe, werte):
                raus[i] = float(w)
        return raus

    def close(self):
        self.model = None
        self.kopf = None
        try:
            import gc
            gc.collect()
            self.gg.close()
        except Exception:
            pass
