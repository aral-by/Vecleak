"""Black-box leakage audit for protected embedding stores.

The auditor supplies, for the same documents:
  * `plain`  – the original embeddings (the data owner always has these)
  * `server` – exactly what the untrusted store holds for each document:
               a vector of any dimension (transformed, noised, projected, ...)
               or a categorical label (bucket id, token, cluster name)
Optionally:
  * `public`         – embeddings of unrelated public text from the same encoder
                       (enables topic-leak and ciphertext-only measurements)
  * `queries_plain` / `queries_server` – to measure search utility on the server

The protection scheme itself is NOT needed: every attack treats it as a black box,
and reports the strongest result among the methods that apply. That is a
deliberately conservative choice: an audit should assume the best attacker.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np

from .attacks import (
    alignment_attack,
    mean_cosine,
    neighbor_leak_rate,
    procrustes_attack,
    reidentification_rate,
)
from .metrics import recall_at_k, top_k


def _normalize(a: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(a, axis=1, keepdims=True)
    return a / np.where(n == 0, 1, n)


# --------------------------------------------------------------------------- #
# Result containers
# --------------------------------------------------------------------------- #
@dataclass
class AttackResult:
    known_pairs: int
    method: str
    cosine: float
    reconstruction_gain: float
    reidentification: float
    topic_leak_at_1: float | None


@dataclass
class AuditReport:
    n_docs: int
    plain_dim: int
    server_kind: str  # "vectors" | "labels"
    server_dim: int | None
    geometry: dict = field(default_factory=dict)
    known_plaintext: list[AttackResult] = field(default_factory=list)
    ciphertext_only: dict | None = None
    utility: dict | None = None
    baseline: dict = field(default_factory=dict)
    verdict: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------- #
# Attacks that work on any server view
# --------------------------------------------------------------------------- #
def ridge_decoder(s_known: np.ndarray, x_known: np.ndarray, lam: float | None = None):
    """Generic linear decoder x ≈ [s, 1]·W, fitted on known pairs (ALGEN-style).

    Works for any linear protection: rotation, permutation, non-orthogonal maps,
    dimensionality reduction. `lam` is chosen on a held-out split when not given.
    """
    a = np.c_[s_known, np.ones(len(s_known))]

    def fit(a_, x_, l):
        reg = l * np.eye(a_.shape[1])
        reg[-1, -1] = 0
        return np.linalg.solve(a_.T @ a_ + reg, a_.T @ x_)

    if lam is None:
        if len(a) < 20:
            lam = 1.0
        else:
            cut = int(len(a) * 0.8)
            scale = float(np.mean(np.sum(s_known**2, axis=1)))
            grid = [scale * g for g in (1e-4, 1e-3, 1e-2, 1e-1, 1.0, 10.0)]
            lam = max(grid, key=lambda l: mean_cosine(a[cut:] @ fit(a[:cut], x_known[:cut], l), x_known[cut:]))
    w = fit(a, x_known, lam)
    return lambda s: np.c_[s, np.ones(len(s))] @ w


def label_means(labels_known, x_known, labels_target, fallback):
    sums: dict = {}
    counts: dict = {}
    for lab, v in zip(labels_known, x_known):
        sums[lab] = sums.get(lab, 0) + v
        counts[lab] = counts.get(lab, 0) + 1
    return np.stack([sums[lab] / counts[lab] if lab in sums else fallback for lab in labels_target])


def knn_overlap(plain: np.ndarray, server: np.ndarray, k: int = 10, sample: int = 1000, seed: int = 0) -> float:
    """Fraction of each document's k nearest neighbours that the server view preserves.

    1.0 = the server sees the full similarity graph. Random ≈ k / n.
    The best of cosine and Euclidean neighbourhoods is reported.
    """
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(plain), min(sample, len(plain)), replace=False)

    def knn_cos(m):
        s = _normalize(m[idx]) @ _normalize(m).T
        s[np.arange(len(idx)), idx] = -np.inf
        return np.argpartition(-s, k, axis=1)[:, :k]

    def knn_l2(m):
        d = np.sum(m[idx] ** 2, 1)[:, None] - 2 * m[idx] @ m.T + np.sum(m**2, 1)[None]
        d[np.arange(len(idx)), idx] = np.inf
        return np.argpartition(d, k, axis=1)[:, :k]

    truth = knn_cos(plain)
    best = 0.0
    for fn in (knn_cos, knn_l2):
        found = fn(server)
        best = max(best, recall_at_k(truth, found))
    return best


def distance_rank_correlation(plain: np.ndarray, server: np.ndarray, pairs: int = 20000, seed: int = 0) -> float:
    """Spearman correlation between plaintext cosine distances and server distances
    over random document pairs (best of cosine and Euclidean on the server side)."""
    rng = np.random.default_rng(seed)
    i, j = rng.integers(0, len(plain), pairs), rng.integers(0, len(plain), pairs)
    keep = i != j
    i, j = i[keep], j[keep]
    truth = 1 - np.sum(_normalize(plain[i]) * _normalize(plain[j]), axis=1)

    def rank(v):
        r = np.empty(len(v))
        r[np.argsort(v)] = np.arange(len(v))
        return r

    cands = [1 - np.sum(_normalize(server[i]) * _normalize(server[j]), axis=1),
             np.linalg.norm(server[i] - server[j], axis=1)]
    return float(max(np.corrcoef(rank(truth), rank(c))[0, 1] for c in cands))


def label_entropy_bits(labels) -> float:
    _, counts = np.unique(np.asarray(labels, dtype=object).astype(str), return_counts=True)
    p = counts / counts.sum()
    return float(-(p * np.log2(p)).sum())


# --------------------------------------------------------------------------- #
# Verdict
# --------------------------------------------------------------------------- #
RISK_LEVELS = ["LOW", "MODERATE", "HIGH", "CRITICAL"]


def _verdict(report: AuditReport) -> dict:
    """Heuristic risk grading. Thresholds are documented in README and deliberately simple.

    Reconstruction is graded by the *gain* over a no-access guess,
    (cos − cos_base) / (1 − cos_base), so corpora whose embeddings share a strong
    common direction are not flagged just for that.
    """
    level, reasons = 0, []

    def raise_to(lvl, why):
        nonlocal level
        level = max(level, lvl)
        reasons.append(f"[{RISK_LEVELS[lvl]}] {why}")

    co = report.ciphertext_only
    if co and co.get("cosine") is not None:
        if co["reconstruction_gain"] >= 0.5:
            raise_to(3, f"Without any leaked document, an attacker reconstructs stored vectors "
                        f"(cosine {co['cosine']:.2f}, reconstruction gain {co['reconstruction_gain']:.2f}).")
        elif co.get("topic_leak_at_1") is not None and co["topic_leak_at_1"] >= 0.2:
            raise_to(2, f"Without any leaked document, topic leakage is {co['topic_leak_at_1']:.0%}.")

    first_reid = next((r for r in report.known_plaintext if r.reidentification >= 0.5), None)
    if first_reid is not None:
        lvl = 3 if first_reid.known_pairs <= 100 else 2
        raise_to(lvl, f"With only {first_reid.known_pairs} known documents, "
                      f"{first_reid.reidentification:.0%} of other stored documents are re-identified.")
    for r in report.known_plaintext:
        if r.topic_leak_at_1 is not None and r.topic_leak_at_1 >= 0.1:
            raise_to(1, f"With {r.known_pairs} known documents, the topic of {r.topic_leak_at_1:.0%} of other documents leaks.")
            break
    for r in report.known_plaintext:
        if r.reconstruction_gain >= 0.5:
            raise_to(1, f"With {r.known_pairs} known documents, other documents are approximately reconstructed "
                        f"(reconstruction gain {r.reconstruction_gain:.2f}): their topic area is exposed.")
            break

    g = report.geometry
    if g.get("knn_overlap_at_10", 0) >= 0.5:
        raise_to(2, f"The server view preserves {g['knn_overlap_at_10']:.0%} of each document's 10 nearest neighbours.")
    reasons.sort(key=lambda r: -RISK_LEVELS.index(r[1:r.index("]")]))
    if report.server_kind == "labels":
        reasons.append(f"[INFO] The server sees only labels: {g['label_entropy_bits']:.1f} bits per document (empirical entropy).")
    if level == 0:
        reasons.insert(0, "[LOW] No tested attack exceeded the risk thresholds.")
    return {"level": RISK_LEVELS[level], "reasons": reasons}


# --------------------------------------------------------------------------- #
# Main entry point
# --------------------------------------------------------------------------- #
def run_audit(
    plain: np.ndarray,
    server,
    public: np.ndarray | None = None,
    queries_plain: np.ndarray | None = None,
    queries_server: np.ndarray | None = None,
    known_counts: tuple[int, ...] = (10, 50, 100, 500, 1000),
    eval_size: int = 2000,
    max_candidates: int = 20000,
    ciphertext_only: bool = True,
    seed: int = 0,
    progress=lambda msg: None,
) -> AuditReport:
    plain = np.asarray(plain, dtype=np.float64)
    n = len(plain)
    rng = np.random.default_rng(seed)

    server_arr = np.asarray(server)
    is_vectors = server_arr.ndim == 2 and np.issubdtype(server_arr.dtype, np.number)
    if is_vectors:
        server_arr = server_arr.astype(np.float64)
    elif server_arr.ndim != 1:
        raise ValueError("server must be a 2-D numeric array (vectors) or a 1-D sequence of labels")
    if len(server_arr) != n:
        raise ValueError(f"plain has {n} rows but server has {len(server_arr)}")

    report = AuditReport(n_docs=n, plain_dim=plain.shape[1],
                         server_kind="vectors" if is_vectors else "labels",
                         server_dim=int(server_arr.shape[1]) if is_vectors else None)

    eval_size = min(eval_size, n // 2)
    target = rng.choice(n, eval_size, replace=False)
    pool = np.setdiff1d(np.arange(n), target)
    candidates = np.union1d(target, rng.choice(pool, min(len(pool), max_candidates - eval_size), replace=False))
    fallback = public.mean(axis=0) if public is not None else plain[pool].mean(axis=0)

    base_cos = mean_cosine(np.repeat(fallback[None], eval_size, axis=0), plain[target])

    def score(estimate):
        cos = mean_cosine(estimate, plain[target])
        return dict(
            cosine=cos,
            reconstruction_gain=float((cos - base_cos) / (1 - base_cos)) if base_cos < 1 else 0.0,
            reidentification=reidentification_rate(estimate, plain[target], plain[candidates]),
            topic_leak_at_1=(neighbor_leak_rate(estimate, plain[target], public) if public is not None else None),
        )

    # Reference: an attacker with no access guesses the mean embedding.
    report.baseline = score(np.repeat(fallback[None], eval_size, axis=0))

    # 1. Geometry visible to the server
    progress("geometry")
    if is_vectors:
        report.geometry = {
            "knn_overlap_at_10": knn_overlap(plain, server_arr, seed=seed),
            "distance_rank_correlation": distance_rank_correlation(plain, server_arr, seed=seed),
        }
    else:
        labels = server_arr.astype(str)
        idx = rng.choice(n, min(1000, n), replace=False)
        nn = top_k(plain, plain[idx], 11)
        same = np.mean([np.mean(labels[row[row != i]] == labels[i]) for i, row in zip(idx, nn)])
        report.geometry = {"label_entropy_bits": label_entropy_bits(labels),
                           "n_labels": int(len(np.unique(labels))),
                           "neighbours_sharing_label": float(same)}

    # 2. Known-plaintext attacks, best method per budget
    for m in known_counts:
        if m > len(pool):
            continue
        progress(f"known-plaintext m={m}")
        known = rng.choice(pool, m, replace=False)
        results = []
        if is_vectors:
            dec = ridge_decoder(server_arr[known], plain[known])
            results.append(("linear decoder", score(dec(server_arr[target]))))
            if server_arr.shape[1] == plain.shape[1]:
                g = procrustes_attack(plain[known], server_arr[known])
                results.append(("orthogonal Procrustes", score(g.decrypt(server_arr[target]))))
        else:
            labels = server_arr.astype(str)
            est = label_means(labels[known], plain[known], labels[target], fallback)
            results.append(("label means", score(est)))
        method, best = max(results, key=lambda r: r[1]["cosine"])
        report.known_plaintext.append(AttackResult(known_pairs=m, method=method, **best))

    # 3. Ciphertext-only attack (needs a public corpus; applies to isometric views)
    if ciphertext_only and is_vectors and public is not None:
        if server_arr.shape[1] == plain.shape[1]:
            progress("ciphertext-only alignment")
            guess = alignment_attack(server_arr, public)
            report.ciphertext_only = {"method": "distribution alignment", **score(guess.decrypt(server_arr[target]))}
        else:
            report.ciphertext_only = {"method": "skipped: server dimension differs from plaintext", "cosine": None}

    # 4. Utility of server-side search
    if queries_plain is not None and queries_server is not None and is_vectors:
        progress("utility")
        truth = top_k(plain, queries_plain, 10)
        report.utility = {"recall_at_10": recall_at_k(truth, top_k(server_arr, np.asarray(queries_server, float), 10))}

    report.verdict = _verdict(report)
    return report
