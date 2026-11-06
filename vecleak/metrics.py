"""Retrieval-quality metrics."""

from __future__ import annotations

import numpy as np


def _normalize(a: np.ndarray) -> np.ndarray:
    return a / np.linalg.norm(a, axis=1, keepdims=True)


def top_k(docs: np.ndarray, queries: np.ndarray, k: int) -> np.ndarray:
    """Indices of the k most cosine-similar documents for each query (unordered)."""
    sims = _normalize(queries) @ _normalize(docs).T
    return np.argpartition(-sims, k, axis=1)[:, :k]


def recall_at_k(true_idx: np.ndarray, found_idx: np.ndarray) -> float:
    """Mean fraction of the true top-k neighbours that the cloaked search also returns."""
    k = true_idx.shape[1]
    return float(np.mean([len(set(t) & set(f)) / k for t, f in zip(true_idx, found_idx)]))
