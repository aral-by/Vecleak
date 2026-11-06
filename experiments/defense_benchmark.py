"""Compare protection designs under the same attacker.

Attacker: honest-but-curious server operator who also knows the original embedding
of m = 1000 stored documents (known-plaintext) and holds a public corpus from the
same encoder. Leakage is measured on 2000 other stored documents.

Designs
  1. Distance-preserving cloak (Rotate-and-Perturb), server ranks and returns top-10
  2. Same cloak with heavy noise, server returns top-300 candidates, client decrypts
     AES-GCM payloads and reranks exactly (two-stage)
  3. Label-only buckets (vecleak.defense): server sees only an opaque bucket token
     and an AES-GCM blob, client picks buckets and reranks

Usage:  python experiments/defense_benchmark.py      (needs the Turkish cache from benchmark.py)
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

from benchmark import RESULTS, load_turkish  # noqa: E402

from vecleak import (  # noqa: E402
    ClusteredClient,
    InMemoryServer,
    VectorCloak,
    label_attack,
    mean_cosine,
    neighbor_leak_rate,
    procrustes_attack,
    reidentification_rate,
    top_k,
)

M_KNOWN = 1000
EVAL = 2000
BLOB_INT8 = 416  # bytes per AES-GCM record with int8 payload (dim 384)
RERANK_K = 300


def leakage(estimate, docs, target, public):
    return dict(
        attack_cosine=mean_cosine(estimate, docs[target]),
        topic_leak_at_1=neighbor_leak_rate(estimate, docs[target], public, k=1),
        reidentification=reidentification_rate(estimate, docs[target], docs),
    )


def recall(true10, found):
    return float(np.mean([len(set(t) & set(f)) / 10 for t, f in zip(true10, found)]))


def run():
    docs, public, queries = (a.astype(np.float64) for a in load_turkish(10000, 10000, 500, 7))
    dim = docs.shape[1]
    true10 = top_k(docs, queries, 10)
    rng = np.random.default_rng(8)
    target = rng.choice(len(docs), EVAL, replace=False)
    known = rng.choice(np.setdiff1d(np.arange(len(docs)), target), M_KNOWN, replace=False)
    key = VectorCloak.generate_key()
    rows = []

    # Reference: attacker with no access at all guesses the public-corpus mean.
    guess = np.repeat(public.mean(axis=0, keepdims=True), EVAL, axis=0)
    rows.append(dict(design="no access (reference)", setting="-", recall_at_10=float("nan"),
                     kb_per_query=0.0, **leakage(guess, docs, target, public)))

    for beta in [0.0, 0.1, 0.2, 0.3, 0.5, 0.8, 1.2]:
        cloak = VectorCloak(dim, key, noise=beta)
        c_docs, c_q = cloak.encrypt(docs), cloak.encrypt(queries)
        est = procrustes_attack(docs[known], c_docs[known]).decrypt(c_docs[target])
        rows.append(dict(design="distance-preserving cloak", setting=f"beta={beta}",
                         recall_at_10=recall(true10, top_k(c_docs, c_q, 10)),
                         kb_per_query=10 * BLOB_INT8 / 1024, **leakage(est, docs, target, public)))

    for beta in [0.3, 0.6, 1.0, 1.5, 2.0]:
        cloak = VectorCloak(dim, key, noise=beta)
        c_docs, c_q = cloak.encrypt(docs), cloak.encrypt(queries)
        est = procrustes_attack(docs[known], c_docs[known]).decrypt(c_docs[target])
        rows.append(dict(design="cloak + client rerank", setting=f"beta={beta},K={RERANK_K}",
                         recall_at_10=recall(true10, top_k(c_docs, c_q, RERANK_K)),
                         kb_per_query=RERANK_K * BLOB_INT8 / 1024, **leakage(est, docs, target, public)))

    ids = [f"doc-{i}" for i in range(len(docs))]
    for n_clusters in [16, 32, 64, 128, 256]:
        base = ClusteredClient(key, n_clusters=n_clusters).fit(docs)
        server = InMemoryServer()
        server.add(base.encode(ids, docs))
        labels = server.visible_labels(ids)
        est = label_attack([labels[i] for i in known], docs[known], [labels[i] for i in target],
                           fallback=public.mean(axis=0))
        leak = leakage(est, docs, target, public)
        for nprobe in [2, 4, 8, 16]:
            if nprobe >= n_clusters:
                continue
            base.nprobe = nprobe
            found, sizes = [], []
            for q in queries:
                top, n = base.search(server, q)
                found.append([int(t.split("-")[1]) for t in top])
                sizes.append(n)
            rows.append(dict(design="label-only buckets", setting=f"clusters={n_clusters},nprobe={nprobe}",
                             recall_at_10=recall(true10, found),
                             kb_per_query=float(np.mean(sizes)) * BLOB_INT8 / 1024, **leak))

    for r in rows:
        print(f"{r['design']:<26} {r['setting']:<24} recall@10={r['recall_at_10']:.3f}  "
              f"KB/query={r['kb_per_query']:7.0f}  cos={r['attack_cosine']:.3f}  "
              f"topic@1={r['topic_leak_at_1']:.3f}  re-id={r['reidentification']:.3f}")

    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / "defense_turkish.csv"
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
    print(f"wrote {out}")
    plot(rows)


def plot(rows):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    styles = {"distance-preserving cloak": ("o-", "#cf222e"),
              "cloak + client rerank": ("s-", "#bf8700"),
              "label-only buckets": ("D", "#1f6feb")}
    ref = next(r for r in rows if r["design"].startswith("no access"))
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8), sharey=True)
    for ax, metric, label in [(axes[0], "attack_cosine", "attacker reconstruction: cosine(estimate, true)"),
                              (axes[1], "topic_leak_at_1", "attacker topic leak@1")]:
        for design, (fmt, color) in styles.items():
            pts = [r for r in rows if r["design"] == design]
            ax.plot([r[metric] for r in pts], [r["recall_at_10"] for r in pts], fmt, color=color,
                    label=design, alpha=0.9, ms=6)
        ax.axvline(ref[metric], color="gray", ls=":", lw=1)
        ax.text(ref[metric], 0.02, " no-access\n baseline", color="gray", fontsize=8)
        ax.set_xlabel(f"{label}  (lower = more private)")
        ax.set_xlim(left=0)
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("search utility: recall@10")
    axes[0].set_ylim(0, 1.02)
    axes[0].legend(fontsize=8, loc="lower right")
    fig.suptitle("Privacy–utility frontier, attacker with 1,000 known documents (Turkish data). Up and left is better.")
    fig.tight_layout()
    out = RESULTS / "defense_frontier_turkish.png"
    fig.savefig(out, dpi=140)
    print(f"wrote {out}")

    fig, ax = plt.subplots(figsize=(6.8, 4.4))
    for n, color in zip([16, 32, 64, 128, 256], ["#0d1117", "#1f6feb", "#8250df", "#bf8700", "#cf222e"]):
        pts = [r for r in rows if r["setting"].startswith(f"clusters={n},")]
        ax.plot([r["kb_per_query"] for r in pts], [r["recall_at_10"] for r in pts], "o-", color=color,
                label=f"{n} buckets (≤ {np.log2(n):.0f} bits/doc)")
    ax.set_xscale("log")
    ax.set_xlabel("download per query (KB, int8 + AES-GCM)")
    ax.set_ylabel("recall@10")
    ax.grid(alpha=0.3, which="both")
    ax.legend(fontsize=8)
    ax.set_title("Label-only buckets: recall vs. bandwidth (10,000 docs)", fontsize=11)
    fig.tight_layout()
    out = RESULTS / "defense_bandwidth_turkish.png"
    fig.savefig(out, dpi=140)
    print(f"wrote {out}")


if __name__ == "__main__":
    run()
