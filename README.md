# vecleak

**How much does "encrypted" vector search actually leak?**

*vecleak* is an open-source attack lab for privacy-preserving
embedding storage. A popular way to protect a RAG vector database in an untrusted
cloud is to apply a secret, distance-preserving transform to every embedding
(rotation, scaling, a coordinate shuffle, and noise). The cloud can still run
nearest-neighbour search but supposedly cannot read the vectors.

vecleak implements these schemes and the attacks against them, then measures
**search utility vs. leakage** on real data. All experiments here use Turkish
sentence embeddings.

> **Status:** phase 1 of 4 (attack lab). `VectorCloak` in this repository is the
> *object under test*. Do **not** use it to protect real data.

---

## Key findings (Turkish NLI sentences, 10,000 stored documents, 384-dim multilingual encoder)

1. **Ciphertext-only attack (no leaked documents).** The attacker only sees the
   cloaked vectors and embeds 10,000 *different* public Turkish sentences with the
   same public model.
   - Distribution alignment recovers the stored vectors with a mean **cosine of 0.85**.
   - For **63%** of documents, it identifies the closest public sentence, which means the topic.
   - At β = 0.2 (recall@10 = 0.91), recovery is still 0.82 cosine / 61% topic leak.
2. **Known-plaintext attack.**
   - With **100 known documents** (fewer than the 384 dimensions), orthogonal
     Procrustes re-identifies **99.7%** of all other stored documents.
   - At β = 0.8, re-identification is still **94%**. At that noise level search
     quality has already collapsed to recall@10 = 0.63.
3. **Coordinate shuffle does not help.** Scale-and-perturb + shuffle (the construction
   documented for some commercial products) behaves the same as a full random
   rotation (right panel below). A permutation is just a special orthogonal matrix.
4. **Noise cannot fix it.** Every noise level that meaningfully slows the attacks
   destroys search quality first.

![Utility vs. leakage](results/tradeoff_turkish.png)

![Known-plaintext attack](results/known_plaintext_turkish.png)

Raw numbers: [`results/results_turkish.csv`](results/results_turkish.csv).

## Why it breaks: the math in four lines

The scheme stores `c = s·Qx + s·β·u` with a secret orthogonal `Q`, secret scale `s`,
and fresh noise `u` uniform in the unit ball.

1. **Isometry leaks geometry.** `‖Qx − Qy‖ = ‖x − y‖`, so the server holds the full
   pairwise-distance structure of the corpus. That is all an alignment attack needs.
2. **Real embeddings are not uniform.** In this corpus, 90% of the variance lives in
   115 of 384 dimensions. That is why roughly 100 known pairs suffice instead of 384.
   It is also why formal guarantees proved for data uniform on the sphere
   ([ePrint 2026/2570](https://eprint.iacr.org/2026/2570)) do not transfer to practice.
3. **Isotropic noise does not move eigenvectors.**
   `Cov(c) = s²·Q·Cov(x)·Qᵀ + σ²I`. The principal axes of the ciphertexts are
   the rotated principal axes of any public corpus from the same encoder. This gives
   the ciphertext-only attack its starting point.
4. **Norms leak the scale.** Embeddings are unit-norm, so `s ≈ mean‖c‖`.

## Attacks implemented

| Attack | Attacker knowledge | Method | Code |
|---|---|---|---|
| Known-plaintext | m (plaintext, ciphertext) pairs | Orthogonal Procrustes, closed form via SVD | `vecleak.procrustes_attack` |
| Ciphertext-only | ciphertexts + unrelated public corpus | Spectral init → greedy sign search → progressive mutual-NN Procrustes (MUSE/VecMap-style) → restarts ranked by an unsupervised score | `vecleak.alignment_attack` |

The restart score (mean best cosine between decrypted ciphertexts and the public
corpus) needs no ground truth. On this data it correlates ≈ 1.0 with true recovery
quality, so the attacker always picks the best run.

Leakage metrics: cosine between recovered and true vectors, re-identification rate,
and topic leak@k (`vecleak.attacks`). Utility metric: recall@10 (`vecleak.metrics`).

## Reproduce

```bash
pip install -r requirements.txt
pytest -q                                          # unit tests (~15 s)
python experiments/benchmark.py --data synthetic   # no downloads
python experiments/benchmark.py --data turkish     # ~10 min on 4 CPU cores
```

Data: the [`emrecan/all-nli-tr`](https://huggingface.co/datasets/emrecan/all-nli-tr)
`pair` split (Hugging Face user `emrecan`), a sentence-pair reformatting of
[NLI-TR](https://huggingface.co/datasets/boun-tabi/nli_tr). NLI-TR is the Turkish
translation of SNLI and MultiNLI (Budur, Özçelik, Güngör, Potts. *Data and
Representation for Turkish Natural Language Inference.* EMNLP 2020) and keeps their
licenses. We use only the `anchor` and `positive` sentences. Stored documents and the attacker's public corpus are disjoint sets of
anchor sentences, and queries are paraphrases of stored documents. Encoder:
[`paraphrase-multilingual-MiniLM-L12-v2`](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2).

## Roadmap

- [x] **Phase 1: attack lab.** Schemes, known-plaintext and ciphertext-only attacks,
      Turkish benchmark.
- [ ] **Phase 2: end-to-end text recovery.** Feed recovered vectors to an embedding
      inverter (vec2text / GEIA-style) to show "ciphertext → readable sentence".
- [ ] **Phase 3: defenses that survive the lab.**
  - A two-stage design: a heavily-noised server-side index for coarse candidates,
    plus AES-GCM-encrypted exact vectors reranked on the client.
  - Metric-DP noise and secret dimensionality reduction.
  - Comparison against cryptographic private search (Compass, Pacmann).
- [ ] **Phase 4: `vecleak audit`.** A CLI that runs every attack against *your*
      protection scheme and vector store and reports the utility/leakage trade-off.

## Related work

See [`docs/literature.md`](docs/literature.md) for the verified survey: embedding
inversion, unsupervised alignment, distance-preserving encryption (ASPE, DCPE, RAP),
embedding-level DP, and cryptographic private nearest-neighbour search.

## Project layout

```
vecleak/core.py          VectorCloak: rotation / permutation + scale + ball noise
vecleak/attacks.py       Procrustes and alignment attacks, leakage metrics
vecleak/metrics.py       recall@k
experiments/benchmark.py
tests/test_vecleak.py
results/               CSV + figures from the Turkish benchmark
docs/literature.md
```
