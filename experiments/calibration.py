"""Does the audit generalise beyond one encoder and one language?

Runs `vecleak.audit.run_audit` for 2 languages × 3 encoders × 4 protection schemes
and records the verdict and the metrics that drive it.

Usage:  python experiments/calibration.py
"""

from __future__ import annotations

import csv
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vecleak import ClusteredClient, VectorCloak  # noqa: E402
from vecleak.audit import run_audit  # noqa: E402

CACHE = ROOT / ".cache"
RESULTS = ROOT / "results"

DATASETS = {
    "Turkish": ("emrecan/all-nli-tr", "pair"),
    "English": ("sentence-transformers/all-nli", "pair"),
}
ENCODERS = {
    "Turkish": [
        ("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", ""),
        ("intfloat/multilingual-e5-small", "query: "),
        ("sentence-transformers/distiluse-base-multilingual-cased-v2", ""),
    ],
    "English": [
        ("sentence-transformers/all-MiniLM-L6-v2", ""),
        ("intfloat/multilingual-e5-small", "query: "),
        ("sentence-transformers/gtr-t5-base", ""),
    ],
}
N_DOCS = N_PUBLIC = 10000


def sentences(language: str, seed: int = 7) -> list[str]:
    from datasets import load_dataset

    ds = load_dataset(*DATASETS[language], split="train")
    order = np.random.default_rng(seed).permutation(len(ds))
    out, seen = [], set()
    for i in order:
        a = ds[int(i)]["anchor"].strip()
        if a in seen:
            continue
        seen.add(a)
        out.append(a)
        if len(out) == N_DOCS + N_PUBLIC:
            return out
    return out


def embeddings(language: str, model: str, prefix: str):
    cache = CACHE / f"calib_{language}_{model.split('/')[-1]}.npz"
    if cache.exists():
        d = np.load(cache)
        return d["docs"], d["public"]
    from sentence_transformers import SentenceTransformer

    texts = [prefix + t for t in sentences(language)]
    enc = SentenceTransformer(model, device="cpu")
    v = enc.encode(texts, batch_size=128, normalize_embeddings=True, show_progress_bar=False)
    CACHE.mkdir(exist_ok=True)
    np.savez_compressed(cache, docs=v[:N_DOCS], public=v[N_DOCS:])
    return v[:N_DOCS], v[N_DOCS:]


def main():
    rows = []
    for language, encoders in ENCODERS.items():
        for model, prefix in encoders:
            t = time.time()
            docs, public = (a.astype(np.float64) for a in embeddings(language, model, prefix))
            dim = docs.shape[1]
            key = VectorCloak.generate_key()
            buckets = ClusteredClient(key, n_clusters=128).fit(docs)
            schemes = {
                "rotate-and-perturb β=0.2": VectorCloak(dim, key, noise=0.2).encrypt(docs),
                "shuffle-and-perturb β=0.5": VectorCloak(dim, key, noise=0.5, mixing="permutation").encrypt(docs),
                "label-only buckets (128)": np.array([buckets.token(b) for b in buckets.assign(docs)]),
            }
            for scheme, server in schemes.items():
                r = run_audit(docs, server, public=public, known_counts=(50, 100, 1000))
                kp = {a.known_pairs: a for a in r.known_plaintext}
                co = r.ciphertext_only or {}
                rows.append(dict(
                    language=language, encoder=model.split("/")[-1], dim=dim, scheme=scheme,
                    verdict=r.verdict["level"],
                    coa_gain=round(co["reconstruction_gain"], 3) if co.get("cosine") is not None else "",
                    coa_topic_leak=round(co["topic_leak_at_1"], 3) if co.get("cosine") is not None else "",
                    kpa50_reid=round(kp[50].reidentification, 3),
                    kpa100_reid=round(kp[100].reidentification, 3),
                    kpa1000_gain=round(kp[1000].reconstruction_gain, 3),
                    kpa1000_topic_leak=round(kp[1000].topic_leak_at_1, 3),
                    knn_overlap=round(r.geometry.get("knn_overlap_at_10", float("nan")), 3),
                    label_bits=round(r.geometry.get("label_entropy_bits", float("nan")), 2),
                ))
                print({k: v for k, v in rows[-1].items() if k not in ("language", "dim")}, flush=True)
            print(f"  {language} / {model}: {time.time() - t:.0f}s", flush=True)

    RESULTS.mkdir(exist_ok=True)
    with open(RESULTS / "calibration.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {RESULTS / 'calibration.csv'}")


if __name__ == "__main__":
    main()
