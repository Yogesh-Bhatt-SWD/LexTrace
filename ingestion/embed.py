"""Local, free embeddings — BGE-small-en-v1.5 first, MiniLM fallback.

Runs on CPU (FastEmbed / ONNX), no API key, no paid service, documents
never leave the machine. If the model cannot be downloaded (offline),
embed() returns None and search falls back to BM25-only — see search.py.
Set EMBEDDING_OFFLINE=1 to force that fallback.
"""
from __future__ import annotations

import os

import numpy as np

MODEL = os.environ.get("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
FALLBACK_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
DIM = 384

_model = None
_model_name = None
_failed = False


def model_name() -> str:
    return _model_name or MODEL


def available() -> bool:
    return not _failed and os.environ.get("EMBEDDING_OFFLINE", "0") != "1"


def _load():
    global _model, _model_name, _failed
    if _model is not None or _failed:
        return _model
    if os.environ.get("EMBEDDING_OFFLINE", "0") == "1":
        _failed = True
        return None
    # Sandbox proxy quirk: NO_PROXY contains bracketed IPv6 entries
    # ("[::1]", "[fd8b:...]") which httpx (used by huggingface_hub) cannot
    # parse as URL patterns ("Invalid port: ':1]'"). Strip those entries
    # before importing FastEmbed; the egress proxy itself works fine.
    for key in ("NO_PROXY", "no_proxy"):
        val = os.environ.get(key)
        if val:
            kept = [p for p in val.split(",") if "[" not in p]
            os.environ[key] = ",".join(kept) or "localhost,127.0.0.1"
    try:
        from fastembed import TextEmbedding
        for name in (MODEL, FALLBACK_MODEL):
            try:
                # Use all CPU cores — embedding a large PDF (600+ pages)
                # is the slowest part of upload on a laptop.
                _model = TextEmbedding(model_name=name,
                                       threads=os.cpu_count() or 4)
                _model_name = name
                return _model
            except Exception as e:  # noqa: BLE001 - try the fallback model
                print(f"[embed] model {name} failed: {e}")
        _failed = True
    except Exception as e:  # noqa: BLE001
        print(f"[embed] FastEmbed unavailable: {e}")
        _failed = True
    return None


def embed(texts: list[str]) -> np.ndarray | None:
    """Return float32 array of shape (len(texts), dim), or None."""
    if not texts:
        return None
    model = _load()
    if model is None:
        return None
    vecs = list(model.embed(texts))
    arr = np.asarray(vecs, dtype=np.float32)
    # Normalise for cosine similarity.
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return arr / norms
