# vecleak audit report — Turkish NLI, label-only buckets (128) in Chroma

## Verdict: **LOW**

- [LOW] No tested attack exceeded the risk thresholds.
- [INFO] The server sees only labels: 6.9 bits per document (empirical entropy).

## What the server holds

- 10,000 documents; the server holds labels only (128 distinct)
- Information per document: **6.9 bits** (empirical entropy)
- Nearest neighbours sharing a label: 54%

## Known-plaintext attacks

The attacker knows the original embedding of *m* stored documents and attacks the others.

| known documents (m) | best method | cosine(estimate, true) | reconstruction gain | re-identification | topic leak@1 |
|---|---|---|---|---|---|
| 0 (no access, reference) | mean guess | 0.25 | 0.00 | 0% | 0% |
| 10 | label means | 0.27 | 0.02 | 0% | 0% |
| 50 | label means | 0.30 | 0.06 | 0% | 1% |
| 100 | label means | 0.35 | 0.13 | 0% | 1% |
| 500 | label means | 0.50 | 0.34 | 0% | 2% |
| 1,000 | label means | 0.56 | 0.41 | 1% | 3% |

## Ciphertext-only attack

Not run (needs a server view with vectors and `--public` embeddings).

![known-plaintext attack](known_plaintext.png)

## How to read this

- **cosine(estimate, true)**: how close the attacker's reconstruction is to the real embedding. Embedding inversion models (e.g. vec2text) turn close reconstructions back into text.
- **reconstruction gain**: the same, rescaled so that 0 = no better than guessing the average embedding and 1 = exact recovery. Use this to compare across corpora.
- **re-identification**: share of attacked documents the attacker can match to the exact document in a candidate set that contains it.
- **topic leak@1**: share of attacked documents whose closest public sentence the attacker finds, i.e. what the document is about.
- Every attack is run against the data as a black box, and the strongest result is reported.
- Verdict thresholds are heuristic. See the vecleak README.
