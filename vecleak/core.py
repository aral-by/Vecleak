"""vecleak: a keyed, distance-preserving cloak for embedding vectors.

Transform (the rotation variant of DCPE "scale-and-perturb"):

    c = s · Q x + s · β · u

    Q : secret orthogonal matrix derived from the key (QᵀQ = I)
    s : secret scale derived from the key
    β : noise level (the privacy–utility knob)
    u : fresh per-encryption vector, uniform in the unit ball

With β = 0, inner products, distances and cosine similarity are preserved exactly.
With β > 0, nearest-neighbour order is preserved approximately.

This module is the *object under test* of the project, not a recommendation:
see README.md for the attacks that break it.
"""

from __future__ import annotations

import hashlib
import secrets

import numpy as np

_DOMAIN = b"vecleak/v1/"


def _derive_seed(key: bytes, label: bytes) -> int:
    return int.from_bytes(hashlib.sha256(_DOMAIN + label + b"/" + key).digest(), "big")


def random_orthogonal(dim: int, rng: np.random.Generator) -> np.ndarray:
    """Haar-uniform random orthogonal matrix (QR of a Gaussian matrix, sign-corrected)."""
    a = rng.standard_normal((dim, dim))
    q, r = np.linalg.qr(a)
    return q * np.sign(np.diag(r))


def sample_unit_ball(n: int, dim: int, rng: np.random.Generator) -> np.ndarray:
    """n points uniform in the dim-dimensional unit ball."""
    g = rng.standard_normal((n, dim))
    g /= np.linalg.norm(g, axis=1, keepdims=True)
    radius = rng.random(n) ** (1.0 / dim)
    return g * radius[:, None]


class VectorCloak:
    """Cloaks vectors before they are sent to an untrusted vector database.

    Parameters
    ----------
    dim    : embedding dimension
    key    : secret key (at least 16 bytes)
    noise  : β, noise level. For unit-norm embeddings, 0–1.5 is the useful range.
    mixing : "rotation"    → Haar-random orthogonal matrix (Rotate-and-Perturb, RAP)
             "permutation" → secret coordinate shuffle (scale-and-perturb + shuffle,
                             the construction documented by some commercial products).
                             A permutation matrix is orthogonal, so this is a special
                             case of rotation.
    """

    def __init__(self, dim: int, key: bytes, noise: float = 0.0, mixing: str = "rotation"):
        if len(key) < 16:
            raise ValueError("key must be at least 16 bytes")
        if noise < 0:
            raise ValueError("noise must be non-negative")
        self.dim = dim
        self.noise = float(noise)
        self.mixing = mixing
        rng = np.random.default_rng(_derive_seed(key, mixing.encode()))
        if mixing == "rotation":
            self._q = random_orthogonal(dim, rng)
        elif mixing == "permutation":
            self._q = np.eye(dim)[rng.permutation(dim)]
        else:
            raise ValueError("mixing must be 'rotation' or 'permutation'")
        # Scale in [1, 100): hides absolute magnitudes, provides no security on its own.
        self._scale = 1.0 + 99.0 * (_derive_seed(key, b"scale") % 10**9) / 10**9
        self._noise_rng = np.random.default_rng(secrets.randbits(128))

    @staticmethod
    def generate_key() -> bytes:
        return secrets.token_bytes(32)

    def encrypt(self, x: np.ndarray) -> np.ndarray:
        x = np.atleast_2d(np.asarray(x, dtype=np.float64))
        if x.shape[1] != self.dim:
            raise ValueError(f"expected dimension {self.dim}, got {x.shape[1]}")
        c = self._scale * (x @ self._q.T)
        if self.noise > 0:
            c += self._scale * self.noise * sample_unit_ball(len(x), self.dim, self._noise_rng)
        return c

    def decrypt(self, c: np.ndarray) -> np.ndarray:
        """Approximate inverse: with noise, an error of at most β per vector remains."""
        c = np.atleast_2d(np.asarray(c, dtype=np.float64))
        return (c @ self._q) / self._scale
