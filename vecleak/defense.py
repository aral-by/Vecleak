"""Label-only private search: the server never sees geometry.

Design
------
Client (holds the key and the centroids):
  * spherical k-means over the corpus → `n_clusters` centroids, kept client-side
  * each document is stored as
        token = HMAC(key, "cluster" ‖ label)      (opaque bucket id)
        blob  = AES-256-GCM(key, quantised exact embedding, aad = doc id)
  * query: rank centroids locally, fetch the `nprobe` best buckets, decrypt the
    blobs, rerank exactly, return top-k.

Server (any vector DB or KV store with a metadata filter):
  * stores (doc id, token, blob) and answers "give me every record with token t".

What the server learns
----------------------
  * per document: which bucket it is in → at most log2(n_clusters) bits
  * per query: which `nprobe` buckets were fetched (access pattern)
  * bucket sizes and co-membership
It never sees a vector, a distance or a similarity score. Compare this with
distance-preserving cloaking (`vecleak.core`), which reveals the whole geometry.

Inherent limit (true for *any* searchable index): an attacker who already holds a
document can tell which bucket it would fall in. Bucketing bounds what is leaked
about documents the attacker does *not* hold.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from collections import defaultdict
from dataclasses import dataclass

import numpy as np
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def _subkey(key: bytes, label: bytes) -> bytes:
    return hmac.new(key, b"vecleak/defense/v1/" + label, hashlib.sha256).digest()


def spherical_kmeans(x: np.ndarray, n_clusters: int, iters: int = 25, seed: int = 0) -> np.ndarray:
    """Centroids (unit norm) maximising cosine similarity. k-means++-style seeding."""
    rng = np.random.default_rng(seed)
    x = x / np.linalg.norm(x, axis=1, keepdims=True)
    centroids = [x[rng.integers(len(x))]]
    best = x @ centroids[0]
    for _ in range(1, n_clusters):
        dist = np.clip(1.0 - best, 1e-12, None)
        centroids.append(x[rng.choice(len(x), p=dist / dist.sum())])
        best = np.maximum(best, x @ centroids[-1])
    c = np.array(centroids)
    for _ in range(iters):
        labels = np.argmax(x @ c.T, axis=1)
        for j in range(n_clusters):
            members = x[labels == j]
            if len(members):
                m = members.sum(axis=0)
                c[j] = m / np.linalg.norm(m)
    return c


@dataclass(frozen=True)
class ServerRecord:
    doc_id: str
    token: str
    blob: bytes


class InMemoryServer:
    """Stand-in for a vector DB used purely as a filtered key-value store."""

    def __init__(self):
        self._buckets: dict[str, list[ServerRecord]] = defaultdict(list)
        self.fetch_log: list[list[str]] = []  # what an honest-but-curious server can log

    def add(self, records: list[ServerRecord]) -> None:
        for r in records:
            self._buckets[r.token].append(r)

    def fetch(self, tokens: list[str]) -> list[ServerRecord]:
        self.fetch_log.append(list(tokens))
        return [r for t in tokens for r in self._buckets.get(t, [])]

    def visible_labels(self, doc_ids: list[str]) -> list[str]:
        """Everything the server knows about each document: its bucket token."""
        index = {r.doc_id: r.token for rs in self._buckets.values() for r in rs}
        return [index[d] for d in doc_ids]


class ClusteredClient:
    """Client side of label-only private search.

    Parameters
    ----------
    key        : 32-byte secret
    n_clusters : number of buckets; per-document leakage ≤ log2(n_clusters) bits
    nprobe     : buckets fetched per query (recall vs. bandwidth)
    quantize   : store int8 embeddings (4× less bandwidth) instead of float32
    """

    def __init__(self, key: bytes, n_clusters: int = 32, nprobe: int = 8, quantize: bool = True):
        if len(key) < 16:
            raise ValueError("key must be at least 16 bytes")
        self.n_clusters = n_clusters
        self.nprobe = nprobe
        self.quantize = quantize
        self._aead = AESGCM(_subkey(key, b"aead"))
        self._token_key = _subkey(key, b"token")
        self.centroids: np.ndarray | None = None
        self.dim: int | None = None

    # -- setup -------------------------------------------------------------- #
    def fit(self, x: np.ndarray, seed: int = 0) -> "ClusteredClient":
        self.centroids = spherical_kmeans(x, self.n_clusters, seed=seed)
        self.dim = x.shape[1]
        return self

    def token(self, label: int) -> str:
        return hmac.new(self._token_key, str(int(label)).encode(), hashlib.sha256).hexdigest()[:32]

    def assign(self, x: np.ndarray) -> np.ndarray:
        return np.argmax(np.atleast_2d(x) @ self.centroids.T, axis=1)

    # -- (de)serialisation ---------------------------------------------------- #
    def _pack(self, v: np.ndarray) -> bytes:
        if self.quantize:
            scale = float(np.max(np.abs(v))) or 1.0
            q = np.round(v / scale * 127).astype(np.int8)
            return np.float32(scale).tobytes() + q.tobytes()
        return v.astype(np.float32).tobytes()

    def _unpack(self, b: bytes) -> np.ndarray:
        if self.quantize:
            scale = np.frombuffer(b[:4], dtype=np.float32)[0]
            return np.frombuffer(b[4:], dtype=np.int8).astype(np.float32) * scale / 127
        return np.frombuffer(b, dtype=np.float32)

    def encode(self, doc_ids: list[str], x: np.ndarray) -> list[ServerRecord]:
        if self.centroids is None:
            raise RuntimeError("call fit() first")
        labels = self.assign(x)
        records = []
        for doc_id, v, lab in zip(doc_ids, x, labels):
            nonce = os.urandom(12)
            blob = nonce + self._aead.encrypt(nonce, self._pack(v), doc_id.encode())
            records.append(ServerRecord(doc_id, self.token(lab), blob))
        return records

    def decrypt(self, record: ServerRecord) -> np.ndarray:
        nonce, ct = record.blob[:12], record.blob[12:]
        return self._unpack(self._aead.decrypt(nonce, ct, record.doc_id.encode()))

    # -- search --------------------------------------------------------------- #
    def probe_tokens(self, q: np.ndarray) -> list[str]:
        order = np.argsort(-(q @ self.centroids.T))[: self.nprobe]
        return [self.token(lab) for lab in order]

    def search(self, server: InMemoryServer, q: np.ndarray, k: int = 10) -> tuple[list[str], int]:
        """Returns (top-k doc ids, number of records downloaded)."""
        records = server.fetch(self.probe_tokens(q))
        if not records:
            return [], 0
        vecs = np.stack([self.decrypt(r) for r in records])
        sims = vecs @ q / np.linalg.norm(vecs, axis=1)
        top = np.argsort(-sims)[:k]
        return [records[i].doc_id for i in top], len(records)


def label_attack(labels_known: list[str], x_known: np.ndarray, labels_target: list[str],
                 fallback: np.ndarray) -> np.ndarray:
    """Known-plaintext attack on label-only storage.

    The best the attacker can do for a document they do not hold is the mean of the
    known documents in the same bucket (an estimate of the secret centroid). Buckets
    with no known document fall back to `fallback` (e.g. a public-corpus mean).
    """
    sums: dict[str, np.ndarray] = {}
    counts: dict[str, int] = {}
    for lab, v in zip(labels_known, x_known):
        sums[lab] = sums.get(lab, 0) + v
        counts[lab] = counts.get(lab, 0) + 1
    return np.stack([sums[lab] / counts[lab] if lab in sums else fallback for lab in labels_target])
