"""Attack lab: measures how much a cloaked embedding store actually leaks.

Two threat models are implemented:

* Known-plaintext  — the attacker knows the original embedding of some stored
  documents (e.g. a company's public brochures) and sees their ciphertexts.
* Ciphertext-only  — the attacker knows NO pairs. They only see ciphertexts and
  embed an unrelated public corpus with the same (public) embedding model.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class RecoveredKey:
    rotation: np.ndarray
    scale: float

    def decrypt(self, c: np.ndarray) -> np.ndarray:
        return (np.atleast_2d(c) @ self.rotation) / self.scale


def _normalize(a: np.ndarray) -> np.ndarray:
    return a / np.linalg.norm(a, axis=1, keepdims=True)


# --------------------------------------------------------------------------- #
# Known-plaintext attack
# --------------------------------------------------------------------------- #
def procrustes_attack(x_known: np.ndarray, c_known: np.ndarray) -> RecoveredKey:
    """Known-plaintext key recovery via orthogonal Procrustes.

    Solves  min_{Q orthogonal, s>0} ‖C − s·X·Qᵀ‖_F  in closed form:
        Cᵀ X = U Σ Vᵀ   →   Q̂ = U Vᵀ,   ŝ = tr(Σ) / ‖X‖²_F
    """
    u, sigma, vt = np.linalg.svd(c_known.T @ x_known)
    rotation = u @ vt
    scale = float(sigma.sum() / np.sum(x_known**2))
    return RecoveredKey(rotation=rotation, scale=scale)


# --------------------------------------------------------------------------- #
# Ciphertext-only attack
# --------------------------------------------------------------------------- #
def _mutual_nn_pairs(a: np.ndarray, b: np.ndarray, max_pairs: int) -> tuple[np.ndarray, np.ndarray]:
    """Mutual nearest-neighbour pairs between a and b, most similar first."""
    sims = _normalize(a) @ _normalize(b).T
    ab = np.argmax(sims, axis=1)
    ba = np.argmax(sims, axis=0)
    i = np.where(ba[ab] == np.arange(len(a)))[0]
    j = ab[i]
    order = np.argsort(-sims[i, j])[:max_pairs]
    return i[order], j[order]


def alignment_attack(
    c: np.ndarray,
    public: np.ndarray,
    restarts: tuple[tuple[int, int], ...] = ((0, 10), (0, 20), (1, 10), (1, 20), (2, 30), (3, 30)),
    **kwargs,
) -> RecoveredKey:
    """Ciphertext-only key recovery with restarts (see `_align_once`).

    Each restart is a (subsample seed, init_dims) pair. The winner is chosen by an
    *unsupervised* score the attacker can compute: the mean best cosine between
    decrypted ciphertexts and the public corpus. On Turkish sentence embeddings
    this score correlates ~1.0 with true recovery quality, so selection is free.
    """
    rng = np.random.default_rng(12345)
    c_eval = c[rng.choice(len(c), min(2000, len(c)), replace=False)]
    p_eval = _normalize(public[rng.choice(len(public), min(3000, len(public)), replace=False)])
    best, best_score = None, -np.inf
    for seed, init_dims in restarts:
        guess = _align_once(c, public, init_dims=init_dims, seed=seed, **kwargs)
        score = float(np.mean(np.max(_normalize(guess.decrypt(c_eval)) @ p_eval.T, axis=1)))
        if score > best_score:
            best, best_score = guess, score
    return best


def _align_once(
    c: np.ndarray,
    public: np.ndarray,
    init_dims: int = 20,
    stages: tuple[int, ...] = (20, 40, 80, 160, 0),
    iters_per_stage: int = 5,
    max_pairs: int = 4000,
    sample: int = 3000,
    seed: int = 0,
) -> RecoveredKey:
    """One run of ciphertext-only key recovery by distribution alignment.

    Inputs: the cloaked vectors `c` and a `public` corpus of *different* texts
    embedded with the same model. No plaintext/ciphertext pairs are used.

    1) Spectral initialisation. Cov(c) = s²·Q·Cov(x)·Qᵀ + isotropic noise, and
       isotropic noise does not change eigenvectors. The leading eigenvectors of
       two corpora embedded by the same model nearly coincide, so the top
       `init_dims` components match up to sign:  R̂ = V_c · diag(ε) · V_pᵀ.
    2) Sign search. ε is initialised from the projection of the mean vector, then
       each sign is flipped greedily if it increases the overlap of the two
       point clouds (mean nearest-neighbour similarity in the top subspace).
    3) Progressive refinement. Mutual nearest neighbours between decrypted vectors
       and the public corpus, measured in the top-k principal subspace, are used
       as pseudo-pairs for Procrustes; k grows stage by stage (0 = full space).
       This adapts MUSE / VecMap-style iterative Procrustes to sentence embeddings.
    """
    rng = np.random.default_rng(seed)
    if len(c) > sample:
        c = c[rng.choice(len(c), sample, replace=False)]
    if len(public) > sample:
        public = public[rng.choice(len(public), sample, replace=False)]

    # Embeddings are unit-norm, so the ciphertext norm reveals the secret scale.
    scale = float(np.mean(np.linalg.norm(c, axis=1)) / np.mean(np.linalg.norm(public, axis=1)))
    cn = c / scale
    mu_c, mu_p = cn.mean(axis=0), public.mean(axis=0)

    def principal(m, mu):
        centered = m - mu
        _, vecs = np.linalg.eigh(centered.T @ centered / len(m))
        return vecs[:, ::-1]

    v_c, v_p = principal(cn, mu_c), principal(public, mu_p)
    k0 = init_dims
    proj_c = (cn - mu_c) @ v_c[:, :k0]
    proj_p = _normalize((public - mu_p) @ v_p[:, :k0])
    signs = np.sign(mu_c @ v_c[:, :k0]) * np.sign(mu_p @ v_p[:, :k0])
    signs[signs == 0] = 1.0

    def overlap(sg):
        return float(np.mean(np.max(_normalize(proj_c[:1500] * sg) @ proj_p.T, axis=1)))

    best = overlap(signs)
    for _ in range(3):
        for i in range(k0):
            signs[i] *= -1
            score = overlap(signs)
            if score > best:
                best = score
            else:
                signs[i] *= -1

    rotation = v_c[:, :k0] @ np.diag(signs) @ v_p[:, :k0].T
    for k in stages:
        basis = v_p if k == 0 else v_p[:, :k]
        pub_proj = (public - mu_p) @ basis
        for _ in range(iters_per_stage):
            recovered = cn @ rotation
            i, j = _mutual_nn_pairs((recovered - mu_p) @ basis, pub_proj, max_pairs)
            if len(i) < 10:
                break
            rotation = procrustes_attack(public[j], cn[i]).rotation

    return RecoveredKey(rotation=rotation, scale=scale)


# --------------------------------------------------------------------------- #
# Leakage metrics
# --------------------------------------------------------------------------- #
def mean_cosine(a: np.ndarray, b: np.ndarray) -> float:
    """Mean row-wise cosine similarity."""
    return float(np.mean(np.sum(_normalize(a) * _normalize(b), axis=1)))


def reidentification_rate(recovered: np.ndarray, true: np.ndarray, candidates: np.ndarray) -> float:
    """Fraction of recovered vectors whose nearest candidate is their true original.

    `true[i]` must be contained in `candidates`. Models an attacker holding a
    candidate set (e.g. a crawl) that contains the stored documents.
    """
    cn = _normalize(candidates).T
    best = np.argmax(_normalize(recovered) @ cn, axis=1)
    true_idx = np.argmax(_normalize(true) @ cn, axis=1)
    return float(np.mean(best == true_idx))


def neighbor_leak_rate(recovered: np.ndarray, true: np.ndarray, public: np.ndarray, k: int = 1) -> float:
    """Topic leakage: overlap of the top-k public-corpus neighbours of the
    recovered vector and of the true vector. Measures how often the attacker
    learns *what a stored document is about* without holding the document."""
    pn = _normalize(public).T
    r = np.argsort(-(_normalize(recovered) @ pn), axis=1)[:, :k]
    t = np.argsort(-(_normalize(true) @ pn), axis=1)[:, :k]
    return float(np.mean([len(set(a) & set(b)) / k for a, b in zip(r, t)]))
