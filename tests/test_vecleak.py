import numpy as np
import pytest

from vecleak import (
    VectorCloak,
    alignment_attack,
    mean_cosine,
    procrustes_attack,
    recall_at_k,
    top_k,
)

KEY = b"0123456789abcdef0123456789abcdef"


def _data(n=500, d=64, seed=0):
    x = np.random.default_rng(seed).standard_normal((n, d))
    return x / np.linalg.norm(x, axis=1, keepdims=True)


def _anisotropic(n, d, seed):
    """Embedding-like data: decaying spectrum, non-zero mean, unit norm."""
    rng = np.random.default_rng(seed)
    stds = 1.0 / np.arange(1, d + 1) ** 0.8
    mean = np.zeros(d)
    mean[:5] = [0.6, -0.4, 0.3, 0.2, -0.2]
    x = mean + rng.standard_normal((n, d)) * stds + 0.3 * rng.standard_normal((n, d)) ** 3 * stds
    return x / np.linalg.norm(x, axis=1, keepdims=True)


@pytest.mark.parametrize("mixing", ["rotation", "permutation"])
def test_mixing_matrix_is_orthogonal(mixing):
    q = VectorCloak(32, KEY, mixing=mixing)._q
    assert np.allclose(q.T @ q, np.eye(32))


def test_noiseless_preserves_cosine_and_ranking():
    x = _data()
    c = VectorCloak(64, KEY).encrypt(x)
    cn = c / np.linalg.norm(c, axis=1, keepdims=True)
    assert np.allclose(x[:10] @ x.T, cn[:10] @ cn.T)
    assert recall_at_k(top_k(x, x[:50], 10), top_k(c, c[:50], 10)) == 1.0


def test_roundtrip_without_noise():
    x = _data()
    cloak = VectorCloak(64, KEY)
    assert np.allclose(cloak.decrypt(cloak.encrypt(x)), x)


def test_noise_is_bounded():
    x = _data()
    cloak = VectorCloak(64, KEY, noise=0.1)
    err = np.linalg.norm(cloak.decrypt(cloak.encrypt(x)) - x, axis=1)
    assert err.max() <= 0.1 + 1e-9


def test_key_determinism():
    a, b = VectorCloak(16, KEY), VectorCloak(16, KEY)
    c = VectorCloak(16, b"another-key-that-is-long-enough")
    assert np.allclose(a._q, b._q)
    assert not np.allclose(a._q, c._q)


def test_invalid_arguments():
    with pytest.raises(ValueError):
        VectorCloak(16, b"short")
    with pytest.raises(ValueError):
        VectorCloak(16, KEY, mixing="xor")


def test_procrustes_breaks_noiseless_rotation():
    x = _data(n=200, d=64)
    cloak = VectorCloak(64, KEY)
    c = cloak.encrypt(x)
    guess = procrustes_attack(x[:64], c[:64])
    assert mean_cosine(guess.decrypt(c[64:]), x[64:]) > 0.999


def test_noise_degrades_known_plaintext_attack():
    x = _data(n=400, d=64)
    clean = VectorCloak(64, KEY).encrypt(x)
    noisy = VectorCloak(64, KEY, noise=1.0).encrypt(x)
    g_clean = procrustes_attack(x[:64], clean[:64])
    g_noisy = procrustes_attack(x[:64], noisy[:64])
    assert mean_cosine(g_noisy.decrypt(noisy[64:]), x[64:]) < mean_cosine(
        g_clean.decrypt(clean[64:]), x[64:]
    )


def test_alignment_attack_without_pairs():
    """Ciphertext-only: private and public sets share a distribution, no shared items."""
    d = 48
    private = _anisotropic(3000, d, seed=1)
    public = _anisotropic(3000, d, seed=2)
    c = VectorCloak(d, KEY).encrypt(private)
    guess = alignment_attack(c, public)
    attacked = mean_cosine(guess.decrypt(c), private)
    random_guess = mean_cosine(VectorCloak(d, b"some-unrelated-guessed-key-0000").decrypt(c), private)
    assert attacked > 0.7
    assert attacked > random_guess + 0.5
