# vecleak audit report — Turkish NLI, rotate-and-perturb (β = 0.2) in Qdrant

## Verdict: **CRITICAL**

- [CRITICAL] Without any leaked document, an attacker reconstructs stored vectors (cosine 0.83, reconstruction gain 0.77).
- [CRITICAL] With only 50 known documents, 80% of other stored documents are re-identified.
- [HIGH] The server view preserves 90% of each document's 10 nearest neighbours.
- [MODERATE] With 50 known documents, the topic of 22% of other documents leaks.
- [MODERATE] With 50 known documents, other documents are approximately reconstructed (reconstruction gain 0.58): their topic area is exposed.

## What the server holds

- 10,000 documents; plaintext dim 384, server dim 384
- 10-NN overlap with plaintext: **90%** (share of each document's nearest neighbours the server can see)
- Distance rank correlation: **0.99** (1.00 = the server sees the full geometry)
- Server-side search utility: recall@10 = **0.90**

## Known-plaintext attacks

The attacker knows the original embedding of *m* stored documents and attacks the others.

| known documents (m) | best method | cosine(estimate, true) | reconstruction gain | re-identification | topic leak@1 |
|---|---|---|---|---|---|
| 0 (no access, reference) | mean guess | 0.25 | 0.00 | 0% | 0% |
| 10 | linear decoder | 0.32 | 0.09 | 0% | 0% |
| 50 | linear decoder | 0.69 | 0.58 | 80% | 22% |
| 100 | linear decoder | 0.83 | 0.77 | 100% | 52% |
| 500 | linear decoder | 0.97 | 0.96 | 100% | 85% |
| 1,000 | linear decoder | 0.98 | 0.97 | 100% | 88% |

## Ciphertext-only attack

The attacker knows **no** stored document, only unrelated public text embedded with the same model.

- Method: distribution alignment
- cosine(estimate, true): **0.83** (reconstruction gain 0.77)
- re-identification: 100%
- topic leak@1: 60%

![known-plaintext attack](known_plaintext.png)

## How to read this

- **cosine(estimate, true)**: how close the attacker's reconstruction is to the real embedding. Embedding inversion models (e.g. vec2text) turn close reconstructions back into text.
- **reconstruction gain**: the same, rescaled so that 0 = no better than guessing the average embedding and 1 = exact recovery. Use this to compare across corpora.
- **re-identification**: share of attacked documents the attacker can match to the exact document in a candidate set that contains it.
- **topic leak@1**: share of attacked documents whose closest public sentence the attacker finds, i.e. what the document is about.
- Every attack is run against the data as a black box, and the strongest result is reported.
- Verdict thresholds are heuristic. See the vecleak README.
