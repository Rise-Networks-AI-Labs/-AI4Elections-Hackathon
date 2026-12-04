"""Local multilingual sentence embeddings (ONNX, no PyTorch).

Model: sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 (Apache-2.0), its ONNX export, pinned to
one revision. `download()` fetches it once into ERI_MODELS (default data/models, gitignored); after that
nothing goes over the network. Embeddings are mean-pooled over tokens and L2-normalised, as the model's
sentence-transformers config does.
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np

MODEL_REPO = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MODEL_REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
MODEL_FILES = ("onnx/model.onnx", "tokenizer.json")
MAX_TOKENS = 128


def model_dir() -> Path:
    return Path(os.getenv("ERI_MODELS", "data/models")) / MODEL_REPO.split("/")[-1]


def is_downloaded(path: Path | None = None) -> bool:
    path = path or model_dir()
    return all((path / f).is_file() for f in MODEL_FILES)


def download(path: Path | None = None) -> Path:
    """One-time download (about 470 MB). The only network call this package makes."""
    from huggingface_hub import hf_hub_download

    path = path or model_dir()
    for f in MODEL_FILES:
        hf_hub_download(MODEL_REPO, f, revision=MODEL_REVISION, local_dir=path)
    return path


class OnnxEmbedder:
    name = "paraphrase-multilingual-MiniLM-L12-v2 (ONNX)"

    def __init__(self, path: Path | None = None):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        path = path or model_dir()
        if not is_downloaded(path):
            raise FileNotFoundError(f"embedding model not found in {path} (run: python -m eri.claims download)")
        self.tok = Tokenizer.from_file(str(path / "tokenizer.json"))
        self.tok.enable_truncation(MAX_TOKENS)
        self.tok.enable_padding()
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        self.session = ort.InferenceSession(str(path / "onnx/model.onnx"), opts,
                                            providers=["CPUExecutionProvider"])
        self._inputs = {i.name for i in self.session.get_inputs()}

    def encode(self, texts: list[str], batch: int = 64) -> np.ndarray:
        out = []
        for i in range(0, len(texts), batch):
            enc = self.tok.encode_batch(texts[i:i + batch])
            ids = np.array([e.ids for e in enc], dtype=np.int64)
            mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
            feed = {"input_ids": ids, "attention_mask": mask}
            if "token_type_ids" in self._inputs:
                feed["token_type_ids"] = np.zeros_like(ids)
            tokens = self.session.run(None, feed)[0]                      # (batch, seq, dim)
            m = mask[..., None].astype(np.float32)
            pooled = (tokens * m).sum(1) / np.clip(m.sum(1), 1e-9, None)
            out.append(pooled)
        vecs = np.vstack(out) if out else np.zeros((0, 384), np.float32)
        return vecs / np.clip(np.linalg.norm(vecs, axis=1, keepdims=True), 1e-12, None)
