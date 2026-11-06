import numpy as np
import pytest
from cryptography.exceptions import InvalidTag

from vecleak import ClusteredClient, InMemoryServer, ServerRecord, label_attack, spherical_kmeans, top_k

KEY = b"0123456789abcdef0123456789abcdef"


def _data(n=600, d=32, seed=0):
    x = np.random.default_rng(seed).standard_normal((n, d))
    return x / np.linalg.norm(x, axis=1, keepdims=True)


def _setup(quantize=False, n_clusters=8, nprobe=2):
    x = _data()
    client = ClusteredClient(KEY, n_clusters=n_clusters, nprobe=nprobe, quantize=quantize).fit(x)
    ids = [f"d{i}" for i in range(len(x))]
    server = InMemoryServer()
    records = client.encode(ids, x)
    server.add(records)
    return x, client, server, records


def test_kmeans_centroids_unit_norm():
    c = spherical_kmeans(_data(), 8)
    assert c.shape == (8, 32)
    assert np.allclose(np.linalg.norm(c, axis=1), 1.0)


@pytest.mark.parametrize("quantize,tol", [(False, 1e-6), (True, 0.02)])
def test_roundtrip(quantize, tol):
    x, client, _, records = _setup(quantize=quantize)
    for r, v in zip(records[:20], x[:20]):
        assert np.max(np.abs(client.decrypt(r) - v)) < tol


def test_tampering_is_detected():
    _, client, _, records = _setup()
    r = records[0]
    flipped = bytearray(r.blob)
    flipped[-1] ^= 1
    with pytest.raises(InvalidTag):
        client.decrypt(ServerRecord(r.doc_id, r.token, bytes(flipped)))
    with pytest.raises(InvalidTag):  # blob moved to another document id
        client.decrypt(ServerRecord(records[1].doc_id, r.token, r.blob))


def test_server_sees_only_opaque_tokens():
    x, client, server, records = _setup(n_clusters=8)
    tokens = {r.token for r in records}
    assert len(tokens) <= 8
    other = ClusteredClient(b"another-key-that-is-long-enough!", n_clusters=8)
    assert client.token(3) != other.token(3)
    assert all(len(r.blob) == 12 + 32 * 4 + 16 for r in records)  # nonce + f32 payload + tag


def test_full_probe_equals_exact_search():
    x, client, server, _ = _setup(n_clusters=8, nprobe=8)
    q = _data(n=20, seed=1)
    exact = top_k(x, q, 5)
    for qi, qv in enumerate(q):
        ids, n = client.search(server, qv, k=5)
        assert n == len(x)
        assert {int(i[1:]) for i in ids} == set(exact[qi])


def test_partial_probe_downloads_less():
    x, client, server, _ = _setup(n_clusters=8, nprobe=2)
    _, n = client.search(server, _data(n=1, seed=2)[0])
    assert 0 < n < len(x)
    assert len(server.fetch_log[-1]) == 2


def test_label_attack_returns_bucket_means():
    x = _data(n=4, d=3)
    est = label_attack(["a", "a", "b"], x[:3], ["a", "b", "c"], fallback=np.zeros(3))
    assert np.allclose(est[0], (x[0] + x[1]) / 2)
    assert np.allclose(est[1], x[2])
    assert np.allclose(est[2], 0)
