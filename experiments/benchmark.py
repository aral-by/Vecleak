"""Privacy–utility benchmark for cloaked embedding stores.

For every scheme (rotation = RAP, permutation = scale-and-perturb + shuffle) and
noise level β it measures:

  utility           recall@10 of search over cloaked vectors (1.0 = same as plaintext)
  known-plaintext   Procrustes attack with m known (plaintext, ciphertext) pairs →
                    re-identification rate of the remaining stored documents
  ciphertext-only   alignment attack using only a disjoint public corpus →
                    cosine of recovered vs. true vectors, and topic leakage@1

Usage:
    python experiments/benchmark.py --data turkish     # real Turkish sentences
    python experiments/benchmark.py --data synthetic   # no downloads
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vecleak import (  # noqa: E402
    VectorCloak,
    alignment_attack,
    mean_cosine,
    neighbor_leak_rate,
    procrustes_attack,
    recall_at_k,
    reidentification_rate,
    top_k,
)

MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DATASET = ("emrecan/all-nli-tr", "pair")
CACHE = ROOT / ".cache"
RESULTS = ROOT / "results"

NOISES = [0.0, 0.05, 0.1, 0.2, 0.3, 0.5, 0.8, 1.2]
SCHEMES = ["rotation", "permutation"]
KPA_PAIRS = [5, 10, 20, 50, 100, 200, 384, 1000]
EVAL = 2000  # stored documents attacked per measurement


# --------------------------------------------------------------------------- #
# Data
# --------------------------------------------------------------------------- #
def load_turkish(n_docs: int, n_public: int, n_queries: int, seed: int):
    """Private store, disjoint public corpus and queries from Turkish NLI pairs."""
    cache_file = CACHE / f"turkish_{n_docs}_{n_public}_{n_queries}_{seed}.npz"
    if cache_file.exists():
        d = np.load(cache_file)
        return d["docs"], d["public"], d["queries"]

    from datasets import load_dataset
    from sentence_transformers import SentenceTransformer

    ds = load_dataset(*DATASET, split="train")
    order = np.random.default_rng(seed).permutation(len(ds))
    anchors, positives, seen = [], [], set()
    for i in order:
        row = ds[int(i)]
        if row["anchor"] in seen:
            continue
        seen.add(row["anchor"])
        anchors.append(row["anchor"])
        positives.append(row["positive"])
        if len(anchors) == n_docs + n_public:
            break

    model = SentenceTransformer(MODEL, device="cpu")
    enc = lambda t: model.encode(t, batch_size=128, normalize_embeddings=True, show_progress_bar=True)  # noqa: E731
    docs = enc(anchors[:n_docs])
    public = enc(anchors[n_docs:])
    queries = enc(positives[:n_queries])  # paraphrases of stored documents

    CACHE.mkdir(exist_ok=True)
    np.savez_compressed(cache_file, docs=docs, public=public, queries=queries)
    return docs, public, queries


def load_synthetic(n_docs: int, n_public: int, n_queries: int, seed: int, dim: int = 384):
    """Embedding-like synthetic data: decaying spectrum, topic clusters, non-zero mean."""
    rng = np.random.default_rng(seed)
    stds = 1.0 / np.arange(1, dim + 1) ** 0.7
    centers = rng.standard_normal((200, dim)) * stds * 2
    mean = rng.standard_normal(dim) * stds * 3

    def sample(n):
        x = mean + centers[rng.integers(0, 200, n)] + rng.standard_normal((n, dim)) * stds
        return x / np.linalg.norm(x, axis=1, keepdims=True)

    docs, public = sample(n_docs), sample(n_public)
    queries = docs[:n_queries] + 0.05 * rng.standard_normal((n_queries, dim)) * stds
    return docs, public, queries / np.linalg.norm(queries, axis=1, keepdims=True)


# --------------------------------------------------------------------------- #
# Experiment
# --------------------------------------------------------------------------- #
def run(args):
    loader = load_turkish if args.data == "turkish" else load_synthetic
    docs, public, queries = (a.astype(np.float64) for a in loader(args.docs, args.public, args.queries, args.seed))
    dim = docs.shape[1]
    print(f"{len(docs)} stored docs, {len(public)} public docs, {len(queries)} queries, dim {dim}")

    true_top = top_k(docs, queries, 10)
    key = VectorCloak.generate_key()
    rng = np.random.default_rng(args.seed + 1)
    target = rng.choice(len(docs), EVAL, replace=False)
    pool = np.setdiff1d(np.arange(len(docs)), target)

    rows = []
    for scheme in SCHEMES:
        for beta in NOISES:
            cloak = VectorCloak(dim, key, noise=beta, mixing=scheme)
            c_docs, c_queries = cloak.encrypt(docs), cloak.encrypt(queries)
            base = dict(
                scheme=scheme,
                noise=beta,
                recall_at_10=recall_at_k(true_top, top_k(c_docs, c_queries, 10)),
                owner_cosine=mean_cosine(cloak.decrypt(c_docs[target]), docs[target]),
            )

            t = time.time()
            guess = alignment_attack(c_docs, public)
            rec = guess.decrypt(c_docs[target])
            base["coa_cosine"] = mean_cosine(rec, docs[target])
            base["coa_topic_leak_at_1"] = neighbor_leak_rate(rec, docs[target], public, k=1)
            base["coa_topic_leak_at_10"] = neighbor_leak_rate(rec, docs[target], public, k=10)

            for m in KPA_PAIRS:
                known = rng.choice(pool, m, replace=False)
                g = procrustes_attack(docs[known], c_docs[known])
                rec = g.decrypt(c_docs[target])
                rows.append(
                    {**base, "known_pairs": m,
                     "kpa_cosine": mean_cosine(rec, docs[target]),
                     "kpa_reidentification": reidentification_rate(rec, docs[target], docs)}
                )
            r100 = next(r for r in rows[-len(KPA_PAIRS):] if r["known_pairs"] == 100)
            print(f"{scheme:<11} β={beta:<4}  recall@10={base['recall_at_10']:.3f}  "
                  f"COA cos={base['coa_cosine']:.3f} leak@1={base['coa_topic_leak_at_1']:.3f}  "
                  f"KPA(m=100) re-id={r100['kpa_reidentification']:.3f}  ({time.time() - t:.0f}s)")

    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"results_{args.data}.csv"
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
    print(f"wrote {out}")
    plot(rows, args.data, len(docs), dim)


# --------------------------------------------------------------------------- #
# Figures
# --------------------------------------------------------------------------- #
def plot(rows, name, n_docs, dim):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    def series(scheme, field, m=100):
        return [next(r[field] for r in rows if r["scheme"] == scheme and r["noise"] == b and r["known_pairs"] == m)
                for b in NOISES]

    titles = {"rotation": "Rotate-and-Perturb (random rotation)",
              "permutation": "Scale-and-Perturb + coordinate shuffle"}
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.6), sharey=True)
    for ax, scheme in zip(axes, SCHEMES):
        ax.plot(NOISES, series(scheme, "recall_at_10"), "o-", color="#1f6feb", lw=2.5, label="Search utility: recall@10")
        ax.plot(NOISES, series(scheme, "kpa_reidentification"), "s--", color="#cf222e",
                label="Known-plaintext (100 pairs): re-identification")
        ax.plot(NOISES, series(scheme, "coa_cosine"), "^--", color="#8250df",
                label="Ciphertext-only: cosine(recovered, true)")
        ax.plot(NOISES, series(scheme, "coa_topic_leak_at_1"), "v--", color="#bf8700",
                label="Ciphertext-only: topic leak@1")
        ax.set_title(titles[scheme], fontsize=11)
        ax.set_xlabel("noise level β")
        ax.set_ylim(-0.02, 1.02)
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("rate / similarity")
    axes[0].legend(fontsize=8, loc="lower left")
    fig.suptitle(f"Utility vs. leakage — {name} data ({n_docs:,} stored docs, dim {dim})")
    fig.tight_layout()
    out = RESULTS / f"tradeoff_{name}.png"
    fig.savefig(out, dpi=140)
    print(f"wrote {out}")

    fig, ax = plt.subplots(figsize=(6.8, 4.4))
    for beta, color in zip([0.0, 0.2, 0.5, 0.8, 1.2], ["#0d1117", "#1f6feb", "#8250df", "#bf8700", "#cf222e"]):
        ys = [next(r["kpa_reidentification"] for r in rows
                   if r["scheme"] == "rotation" and r["noise"] == beta and r["known_pairs"] == m) for m in KPA_PAIRS]
        recall = next(r["recall_at_10"] for r in rows if r["scheme"] == "rotation" and r["noise"] == beta)
        ax.plot(KPA_PAIRS, ys, "o-", color=color, label=f"β={beta}  (recall@10={recall:.2f})")
    ax.axvline(dim, color="gray", ls=":", lw=1)
    ax.text(dim * 1.05, 0.05, f"dim = {dim}", color="gray", fontsize=8)
    ax.set_xscale("log")
    ax.set_xlabel("known (plaintext, ciphertext) pairs")
    ax.set_ylabel("re-identification of other stored docs")
    ax.set_ylim(-0.02, 1.02)
    ax.grid(alpha=0.3, which="both")
    ax.legend(fontsize=8)
    ax.set_title(f"Known-plaintext Procrustes attack — {name} data", fontsize=11)
    fig.tight_layout()
    out = RESULTS / f"known_plaintext_{name}.png"
    fig.savefig(out, dpi=140)
    print(f"wrote {out}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--data", choices=["turkish", "synthetic"], default="synthetic")
    p.add_argument("--docs", type=int, default=10000)
    p.add_argument("--public", type=int, default=10000)
    p.add_argument("--queries", type=int, default=500)
    p.add_argument("--seed", type=int, default=7)
    run(p.parse_args())
