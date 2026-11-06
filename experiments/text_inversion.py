"""Phase 3: from protected vectors to readable text.

Pipeline:  stored embedding → protection → vecleak attack → vec2text → sentence

Uses the public vec2text corrector for GTR-base (Morris et al., EMNLP 2023), which
exists for English only, so this experiment runs on English NLI sentences.

vec2text currently needs transformers < 4.47, so run it in its own environment:
    python -m venv .venv-inversion
    .venv-inversion/bin/pip install -r experiments/requirements-inversion.txt
    .venv-inversion/bin/python experiments/text_inversion.py
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vecleak import (  # noqa: E402
    ClusteredClient,
    VectorCloak,
    alignment_attack,
    label_attack,
    mean_cosine,
    procrustes_attack,
)

CACHE = ROOT / ".cache"
RESULTS = ROOT / "results"
ENCODER = "sentence-transformers/gtr-t5-base"


# --------------------------------------------------------------------------- #
# Data: English NLI anchors embedded exactly as vec2text expects (mean-pooled GTR)
# --------------------------------------------------------------------------- #
def load_english(n_docs: int, n_public: int, seed: int):
    cache = CACHE / f"gtr_english_{n_docs}_{n_public}_{seed}.npz"
    if cache.exists():
        d = np.load(cache, allow_pickle=False)
        return d["docs"], d["public"], list(d["texts"])

    import torch
    from datasets import load_dataset
    from transformers import AutoModel, AutoTokenizer

    ds = load_dataset("sentence-transformers/all-nli", "pair", split="train")
    order = np.random.default_rng(seed).permutation(len(ds))
    texts, seen = [], set()
    for i in order:
        a = ds[int(i)]["anchor"].strip()
        if a in seen or not 4 <= len(a.split()) <= 24:
            continue
        seen.add(a)
        texts.append(a)
        if len(texts) == n_docs + n_public:
            break

    tok = AutoTokenizer.from_pretrained(ENCODER)
    enc = AutoModel.from_pretrained(ENCODER).encoder.eval()

    def embed(batch):
        with torch.no_grad():
            t = tok(batch, return_tensors="pt", max_length=32, truncation=True, padding="max_length")
            h = enc(**t).last_hidden_state
            m = t["attention_mask"].unsqueeze(-1).float()
            return ((h * m).sum(1) / m.sum(1)).numpy()

    vecs = np.concatenate([embed(texts[i:i + 128]) for i in range(0, len(texts), 128)])
    CACHE.mkdir(exist_ok=True)
    np.savez_compressed(cache, docs=vecs[:n_docs], public=vecs[n_docs:], texts=np.array(texts[:n_docs]))
    return vecs[:n_docs], vecs[n_docs:], texts[:n_docs]


# --------------------------------------------------------------------------- #
# Text metrics
# --------------------------------------------------------------------------- #
def _tokens(s: str) -> list[str]:
    return "".join(c.lower() if c.isalnum() else " " for c in s).split()


def token_f1(pred: str, ref: str) -> float:
    p, r = _tokens(pred), _tokens(ref)
    if not p or not r:
        return 0.0
    common = sum(min(p.count(w), r.count(w)) for w in set(p))
    if common == 0:
        return 0.0
    prec, rec = common / len(p), common / len(r)
    return 2 * prec * rec / (prec + rec)


def bleu(preds: list[str], refs: list[str]) -> float:
    import sacrebleu

    return float(sacrebleu.corpus_bleu([" ".join(p.split()) for p in preds], [refs]).score)


def exact(pred: str, ref: str) -> bool:
    return _tokens(pred) == _tokens(ref)


# --------------------------------------------------------------------------- #
# Experiment
# --------------------------------------------------------------------------- #
def run(args):
    import torch
    import vec2text

    torch.set_num_threads(args.threads)
    docs, public, texts = load_english(args.docs, args.public, args.seed)
    docs, public = docs.astype(np.float64), public.astype(np.float64)
    dim = docs.shape[1]
    print(f"{len(docs)} stored, {len(public)} public, dim {dim}")

    rng = np.random.default_rng(args.seed + 1)
    target = rng.choice(len(docs), args.targets, replace=False)
    known = rng.choice(np.setdiff1d(np.arange(len(docs)), target), 1000, replace=False)
    norm = float(np.mean(np.linalg.norm(docs, axis=1)))
    key = VectorCloak.generate_key()

    def cloak(beta):
        # VectorCloak assumes unit-norm inputs; GTR mean-pooled vectors are not, so the
        # noise radius is expressed relative to the mean embedding norm.
        c = VectorCloak(dim, key, noise=beta * norm)
        return c.encrypt(docs)

    estimates: dict[str, np.ndarray] = {}
    estimates["true embedding (upper bound)"] = docs[target]
    estimates["no access: public mean (lower bound)"] = np.repeat(public.mean(0, keepdims=True), len(target), 0)

    for beta in (0.0, 0.2):
        c = cloak(beta)
        t = time.time()
        g = alignment_attack(c, public)
        estimates[f"rotate-and-perturb β={beta}: ciphertext-only"] = g.decrypt(c[target])
        print(f"  ciphertext-only β={beta}: {time.time() - t:.0f}s")
        g = procrustes_attack(docs[known], c[known])
        estimates[f"rotate-and-perturb β={beta}: 1,000 known docs"] = g.decrypt(c[target])

    unit = docs / np.linalg.norm(docs, axis=1, keepdims=True)
    buckets = ClusteredClient(key, n_clusters=128).fit(unit)
    labels = [buckets.token(b) for b in buckets.assign(unit)]
    est = label_attack([labels[i] for i in known], docs[known], [labels[i] for i in target],
                       fallback=public.mean(0))
    estimates["label-only buckets (128): 1,000 known docs"] = est

    corrector = vec2text.load_pretrained_corrector("gtr-base")
    refs = [texts[i] for i in target]
    rows, samples = [], {}
    for name, est in estimates.items():
        t = time.time()
        preds = []
        for s in range(0, len(est), 32):
            batch = torch.tensor(est[s:s + 32], dtype=torch.float32)
            preds += vec2text.invert_embeddings(embeddings=batch, corrector=corrector, num_steps=args.steps)
        preds = [" ".join(p.split()) for p in preds]
        row = dict(condition=name,
                   vector_cosine=round(mean_cosine(est, docs[target]), 3),
                   bleu=round(bleu(preds, refs), 1),
                   token_f1=round(float(np.mean([token_f1(p, r) for p, r in zip(preds, refs)])), 3),
                   exact_match=round(float(np.mean([exact(p, r) for p, r in zip(preds, refs)])), 3))
        rows.append(row)
        samples[name] = preds
        print(f"{name:<48} cos={row['vector_cosine']:.3f}  BLEU={row['bleu']:5.1f}  "
              f"F1={row['token_f1']:.3f}  exact={row['exact_match']:.0%}  ({time.time() - t:.0f}s)")

    RESULTS.mkdir(exist_ok=True)
    with open(RESULTS / "text_inversion_english.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with open(RESULTS / "text_inversion_samples.json", "w") as f:
        json.dump({"reference": refs, **samples}, f, indent=1, ensure_ascii=False)
    print(f"wrote {RESULTS / 'text_inversion_english.csv'}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--docs", type=int, default=10000)
    p.add_argument("--public", type=int, default=10000)
    p.add_argument("--targets", type=int, default=200)
    p.add_argument("--steps", type=int, default=5)
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--seed", type=int, default=7)
    run(p.parse_args())
