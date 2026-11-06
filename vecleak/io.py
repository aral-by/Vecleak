"""Loading the plaintext sample and the server view.

Supported sources
  * .npy                 one array; row i ↔ document "i"
  * .npz                 arrays `vectors` or `labels`, optional `ids`
  * .jsonl               one object per line: {"id": ..., "vector": [...]} or {"id": ..., "label": ...}
  * Qdrant collection    vectors (or a payload field as label) fetched by id
  * Chroma collection    embeddings (or a metadata field as label) fetched by id

Everything is aligned by document id before auditing.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np


def load_table(path: str | Path) -> tuple[list[str], np.ndarray]:
    path = Path(path)
    if path.suffix == ".npy":
        data = np.load(path, allow_pickle=False)
        return [str(i) for i in range(len(data))], data
    if path.suffix == ".npz":
        z = np.load(path, allow_pickle=False)
        key = "vectors" if "vectors" in z else "labels" if "labels" in z else None
        if key is None:
            raise ValueError(f"{path}: expected an array named 'vectors' or 'labels'")
        data = z[key]
        ids = [str(i) for i in z["ids"]] if "ids" in z else [str(i) for i in range(len(data))]
        return ids, data
    if path.suffix == ".jsonl":
        ids, rows, kind = [], [], None
        with open(path, encoding="utf-8") as f:
            for line_no, line in enumerate(f, 1):
                if not line.strip():
                    continue
                obj = json.loads(line)
                this = "vector" if "vector" in obj else "label" if "label" in obj else None
                if this is None or "id" not in obj:
                    raise ValueError(f"{path}:{line_no}: need 'id' and 'vector' or 'label'")
                if kind not in (None, this):
                    raise ValueError(f"{path}:{line_no}: mixes vectors and labels")
                kind = this
                ids.append(str(obj["id"]))
                rows.append(obj[this])
        data = np.asarray(rows, dtype=np.float64) if kind == "vector" else np.asarray(rows, dtype=str)
        return ids, data
    raise ValueError(f"unsupported file type: {path.suffix} (use .npy, .npz or .jsonl)")


def align(plain_ids: list[str], plain: np.ndarray, server_ids: list[str], server: np.ndarray):
    """Keep documents present in both views, in plaintext order."""
    pos = {d: i for i, d in enumerate(server_ids)}
    keep = [i for i, d in enumerate(plain_ids) if d in pos]
    if not keep:
        raise ValueError("no document ids in common between the plaintext and the server view")
    return [plain_ids[i] for i in keep], plain[keep], server[[pos[plain_ids[i]] for i in keep]]


def _qdrant_id(doc_id: str):
    return int(doc_id) if doc_id.isdigit() else doc_id


def from_qdrant(location: str, collection: str, ids: list[str], vector_name: str | None = None,
                label_field: str | None = None, batch: int = 256, client=None) -> tuple[list[str], np.ndarray]:
    """Fetch what a Qdrant collection stores for `ids`.

    `location` is a URL (http://host:6333), a local path, or ":memory:".
    Pass `client` to reuse an existing QdrantClient.
    """
    if client is None:
        from qdrant_client import QdrantClient

        client = QdrantClient(url=location) if location.startswith("http") else QdrantClient(path=location) \
            if location != ":memory:" else QdrantClient(location=":memory:")
    out_ids, rows = [], []
    for start in range(0, len(ids), batch):
        chunk = [_qdrant_id(i) for i in ids[start:start + batch]]
        for rec in client.retrieve(collection, chunk, with_payload=label_field is not None,
                                   with_vectors=label_field is None):
            if label_field is not None:
                rows.append(str(rec.payload[label_field]))
            else:
                v = rec.vector[vector_name] if isinstance(rec.vector, dict) else rec.vector
                rows.append(v)
            out_ids.append(str(rec.id))
    data = np.asarray(rows, dtype=str) if label_field else np.asarray(rows, dtype=np.float64)
    return out_ids, data


def from_chroma(location: str, collection: str, ids: list[str], label_field: str | None = None,
                batch: int = 512, client=None) -> tuple[list[str], np.ndarray]:
    """Fetch what a Chroma collection stores for `ids`.

    `location` is a persistent directory or an http://host:port URL.
    Pass `client` to reuse an existing Chroma client.
    """
    if client is None:
        import chromadb

        if location.startswith("http"):
            from urllib.parse import urlparse

            u = urlparse(location)
            client = chromadb.HttpClient(host=u.hostname, port=u.port or 8000)
        else:
            client = chromadb.PersistentClient(path=location)
    col = client.get_collection(collection)
    out_ids, rows = [], []
    include = ["metadatas"] if label_field else ["embeddings"]
    for start in range(0, len(ids), batch):
        got = col.get(ids=ids[start:start + batch], include=include)
        out_ids.extend(got["ids"])
        if label_field:
            rows.extend(str(m[label_field]) for m in got["metadatas"])
        else:
            rows.extend(got["embeddings"])
    data = np.asarray(rows, dtype=str) if label_field else np.asarray(rows, dtype=np.float64)
    return out_ids, data
