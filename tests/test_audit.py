import json

import numpy as np
import pytest

from vecleak import ClusteredClient, VectorCloak
from vecleak.audit import knn_overlap, label_entropy_bits, ridge_decoder, run_audit
from vecleak.cli import main
from vecleak.io import align, from_chroma, from_qdrant, load_table

KEY = b"0123456789abcdef0123456789abcdef"


def _embeddings(n, d=48, seed=0):
    rng = np.random.default_rng(seed)
    stds = 1.0 / np.arange(1, d + 1) ** 0.8
    centers = rng.standard_normal((40, d)) * stds * 2
    x = centers[rng.integers(0, 40, n)] + rng.standard_normal((n, d)) * stds
    return x / np.linalg.norm(x, axis=1, keepdims=True)


@pytest.fixture(scope="module")
def data():
    return _embeddings(1500), _embeddings(1500, seed=1)


def test_ridge_decoder_inverts_any_linear_map():
    x = _embeddings(400)
    a = np.random.default_rng(3).standard_normal((48, 30))  # non-orthogonal, lower dimension
    dec = ridge_decoder(x[:300] @ a, x[:300])
    rec = dec(x[300:] @ a)
    cos = np.sum(rec * x[300:], 1) / np.linalg.norm(rec, axis=1)
    assert cos.mean() > 0.8


def test_knn_overlap_bounds():
    x = _embeddings(500)
    assert knn_overlap(x, x) == 1.0
    assert knn_overlap(x, np.random.default_rng(0).standard_normal(x.shape)) < 0.2


def test_label_entropy():
    assert label_entropy_bits(["a", "b", "c", "d"] * 10) == pytest.approx(2.0)


def test_unprotected_store_is_critical(data):
    docs, public = data
    r = run_audit(docs, docs, public=public, known_counts=(10, 100), ciphertext_only=False)
    assert r.verdict["level"] == "CRITICAL"
    assert r.geometry["knn_overlap_at_10"] == 1.0


def _anisotropic(n, d, seed):
    """Embedding-like: decaying spectrum, non-zero mean (same generator as test_vecleak)."""
    rng = np.random.default_rng(seed)
    stds = 1.0 / np.arange(1, d + 1) ** 0.8
    mean = np.zeros(d)
    mean[:5] = [0.6, -0.4, 0.3, 0.2, -0.2]
    x = mean + rng.standard_normal((n, d)) * stds + 0.3 * rng.standard_normal((n, d)) ** 3 * stds
    return x / np.linalg.norm(x, axis=1, keepdims=True)


def test_rotation_is_flagged_by_ciphertext_only_attack():
    # The ciphertext-only attack depends on the data distribution: use a corpus where
    # it is known to work. Its failure on other data is not evidence of safety.
    # noise=0 keeps the test deterministic (cloak noise comes from the OS CSPRNG);
    # noisy settings are covered by the benchmarks.
    docs, public = _anisotropic(3000, 48, 1), _anisotropic(3000, 48, 2)
    server = VectorCloak(48, KEY, noise=0.0).encrypt(docs)
    r = run_audit(docs, server, public=public, known_counts=(100,))
    assert r.ciphertext_only["reconstruction_gain"] > 0.5
    assert r.verdict["level"] == "CRITICAL"


def test_labels_are_audited_as_labels(data):
    docs, public = data
    client = ClusteredClient(KEY, n_clusters=16).fit(docs)
    labels = np.array([client.token(b) for b in client.assign(docs)])
    r = run_audit(docs, labels, public=public, known_counts=(10, 100))
    assert r.server_kind == "labels"
    assert r.geometry["label_entropy_bits"] <= 4.0 + 1e-9
    assert all(a.reidentification < 0.1 for a in r.known_plaintext)


def test_mismatched_lengths_raise():
    with pytest.raises(ValueError):
        run_audit(np.ones((10, 4)), np.ones((9, 4)))


def test_jsonl_and_align(tmp_path):
    p = tmp_path / "a.jsonl"
    p.write_text('{"id": "x", "vector": [1, 0]}\n{"id": "y", "vector": [0, 1]}\n')
    q = tmp_path / "b.jsonl"
    q.write_text('{"id": "y", "label": "B"}\n{"id": "z", "label": "C"}\n{"id": "x", "label": "A"}\n')
    ids, plain = load_table(p)
    sids, server = load_table(q)
    ids, plain, server = align(ids, plain, sids, server)
    assert ids == ["x", "y"] and list(server) == ["A", "B"]


def test_qdrant_adapter(data):
    qdrant_client = pytest.importorskip("qdrant_client")
    from qdrant_client.models import Distance, PointStruct, VectorParams

    docs, _ = data
    client = qdrant_client.QdrantClient(location=":memory:")
    client.create_collection("docs", vectors_config=VectorParams(size=48, distance=Distance.COSINE))
    client.upsert("docs", [PointStruct(id=i, vector=docs[i].tolist(), payload={"bucket": f"b{i % 7}"})
                           for i in range(200)])
    ids = [str(i) for i in range(200)]
    got_ids, vecs = from_qdrant(":memory:", "docs", ids, client=client)
    _, plain, server = align(ids, docs[:200], got_ids, vecs)
    assert np.allclose(plain, server, atol=1e-5)
    got_ids, labels = from_qdrant(":memory:", "docs", ids, label_field="bucket", client=client)
    assert set(labels) == {f"b{i}" for i in range(7)}


def test_chroma_adapter(data):
    chromadb = pytest.importorskip("chromadb")
    docs, _ = data
    client = chromadb.EphemeralClient()
    col = client.get_or_create_collection("vecleak-test")
    ids = [f"doc-{i}" for i in range(200)]
    col.add(ids=ids, embeddings=docs[:200].tolist(), metadatas=[{"bucket": f"b{i % 5}"} for i in range(200)])
    got_ids, vecs = from_chroma("", "vecleak-test", ids, client=client)
    _, plain, server = align(ids, docs[:200], got_ids, vecs)
    assert np.allclose(plain, server, atol=1e-5)
    _, labels = from_chroma("", "vecleak-test", ids, label_field="bucket", client=client)
    assert set(labels) == {f"b{i}" for i in range(5)}


def test_cli_end_to_end(tmp_path, data):
    docs, public = data
    np.save(tmp_path / "plain.npy", docs)
    np.save(tmp_path / "server.npy", VectorCloak(48, KEY, noise=0.1).encrypt(docs))
    np.save(tmp_path / "public.npy", public)
    out = tmp_path / "audit"
    code = main(["audit", "--plain", str(tmp_path / "plain.npy"), "--server", str(tmp_path / "server.npy"),
                 "--public", str(tmp_path / "public.npy"), "--known", "50,200", "--out", str(out),
                 "--fail-on", "HIGH"])
    assert code == 1  # CRITICAL ≥ HIGH → CI failure
    report = json.loads((out / "report.json").read_text())
    assert report["verdict"]["level"] == "CRITICAL"
    assert "Verdict" in (out / "report.md").read_text()
