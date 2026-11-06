# vecleak

**How much does "encrypted" vector search actually leak?**

*vecleak* is an open-source attack lab for privacy-preserving
embedding storage. A popular way to protect a RAG vector database in an untrusted
cloud is to apply a secret, distance-preserving transform to every embedding
(rotation, scaling, a coordinate shuffle, and noise). The cloud can still run
nearest-neighbour search but supposedly cannot read the vectors.

vecleak does three things:

1. **`vecleak audit`.** Point it at *your* protected store (Qdrant, Chroma or
   exported files). It runs every attack against the store as a black box and
   returns a risk verdict with a report. See [Audit your store](#audit-your-store).
2. **Attack lab.** It implements the common protection schemes and the attacks
   against them, then measures **search utility vs. leakage** on real data.
3. **A design that survives the lab.** In *label-only buckets*, the server never sees
   a vector, a distance or a score, and the leakage has a provable bound of
   ≤ log₂(#buckets) bits per document.

All experiments use Turkish sentence embeddings.

> **Status:** the audit CLI, the attack lab and the bucket design are complete.
> Text-level inversion (phase 3) is next. `VectorCloak` is the *object under test*:
> do **not** use it to protect real data. `ClusteredClient` is a research prototype.
> Read [Limitations](#limitations) before relying on it.

---

## Audit your store

```bash
git clone <this repository> && cd <it>
pip install -e ".[qdrant,chroma,plots]"         # not on PyPI yet
vecleak demo                                    # 1 minute, synthetic data, no downloads
```

**What you provide**, all keyed by document id:

| Input | What it is | Required |
|---|---|---|
| `--plain` | the original embeddings of a sample of stored documents (you have these) | yes |
| `--server` / `--qdrant` / `--chroma` | what the untrusted store holds for those documents: vectors of any dimension, or a label field (`--label-field`) | yes |
| `--public` | embeddings of unrelated public text from the **same encoder** | recommended |
| `--queries-plain`, `--queries-server` | queries before and after your protection, to measure search utility | optional |

```bash
# vectors stored in Qdrant
vecleak audit --plain plain.npz --qdrant http://localhost:6333 --collection docs \
              --public public.npy --out audit/

# a label/bucket field stored in Chroma metadata
vecleak audit --plain plain.npz --chroma ./chroma_db --collection docs --label-field bucket \
              --public public.npy --out audit/

# CI gate: exit code 1 at HIGH or worse
vecleak audit --plain plain.npy --server server.npy --public public.npy --fail-on HIGH
```

File formats: `.npy` (row *i* is document `i`), `.npz` (`vectors` or `labels`, optional
`ids`), and `.jsonl` (`{"id": ..., "vector": [...]}` or `{"id": ..., "label": ...}`).

**What it runs.** It needs no knowledge of your scheme. For each budget, the strongest
applicable attack is reported:

| Check | Applies to | Method |
|---|---|---|
| Geometry exposure | vectors | 10-NN overlap and distance-rank correlation between plaintext and server view |
| Known-plaintext reconstruction | vectors | linear decoder (ridge, any linear map, any dimension) and orthogonal Procrustes |
| Known-plaintext reconstruction | labels | per-label mean of known documents |
| Ciphertext-only reconstruction | vectors, same dimension | distribution alignment against `--public` |
| Information content | labels | empirical entropy in bits per document |
| Search utility | vectors + queries | recall@10 of server-side search |

**Example reports** on the Turkish data, generated against real local Qdrant and
Chroma instances:
- [Rotate-and-perturb in Qdrant → **CRITICAL**](examples/turkish-qdrant-rotate-and-perturb/report.md).
  Even without any leaked document, the attacker reaches reconstruction gain 0.77.
  With 50 known documents, 80% of the others are re-identified.
- [Label-only buckets in Chroma → **LOW**](examples/turkish-chroma-label-buckets/report.md),
  at 6.9 bits per document.

**Verdict rules.** These are heuristic and deliberately simple.
*Reconstruction gain* = (cos − cos_no-access) / (1 − cos_no-access).

| Level | Triggered by |
|---|---|
| CRITICAL | ciphertext-only reconstruction gain ≥ 0.5, **or** ≥ 50% re-identification with ≤ 100 known documents |
| HIGH | ≥ 50% re-identification with more known documents, **or** ≥ 50% 10-NN overlap, **or** ciphertext-only topic leak ≥ 20% |
| MODERATE | known-plaintext topic leak ≥ 10% **or** reconstruction gain ≥ 0.5 |
| LOW | none of the above |

**What a LOW verdict does *not* mean.** The audit reports only what the implemented
attacks achieve.
- The ciphertext-only attack depends on the data distribution and needs a server view
  with the same dimension as the plaintext. If it fails, that is not proof of safety.
- Non-linear decoders and text-level inversion are not run yet (phase 3).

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

## A design that survives the lab: label-only buckets

The attacks work because the server can compute similarities, and anything that can
compute similarities can be aligned. So the server should not get geometry at all.

```
client (holds key + centroids)                  server (any vector DB / KV store)
──────────────────────────────                  ──────────────────────────────────
k-means → 32–256 centroids (kept secret)
per doc:  token = HMAC(key, bucket id)   ───►   stores (doc id, token, blob)
          blob  = AES-256-GCM(int8 vector)
query:    rank centroids locally
          fetch best `nprobe` tokens     ───►   "return all records with token t"
          decrypt + exact rerank         ◄───   encrypted blobs
```

Every store that supports a metadata filter (Qdrant, Chroma, pgvector, Elasticsearch)
can act as the server. **Per-document leakage is at most log₂(#buckets) bits**, e.g.
7 bits for 128 buckets. A distance-preserving cloak leaks the vector itself.

**Same attacker for every design:** honest-but-curious server operator plus
**1,000 known documents** plus a public Turkish corpus. Leakage is measured on 2,000
other stored documents.

| Design (setting) | recall@10 | download / query | attacker cosine | topic leak@1 | re-identification |
|---|---|---|---|---|---|
| No access at all (reference) | — | — | 0.25 | 0.1% | 0.0% |
| Distance-preserving cloak (β = 0.1) | 0.95 | 4 KB | 0.99 | 95% | 100% |
| Cloak + client rerank (β = 1.0, K = 300) | 0.99 | 122 KB | 0.65 | 56% | 100% |
| Cloak + client rerank (β = 1.5, K = 300) | 0.85 | 122 KB | 0.47 | 35% | 99.7% |
| **Label-only, 32 buckets, nprobe 8** | **0.96** | 1.0 MB | 0.52 | **0.9%** | **0.3%** |
| **Label-only, 128 buckets, nprobe 16** | **0.95** | 536 KB | 0.55 | **2.9%** | **0.6%** |

![Privacy–utility frontier](results/defense_frontier_turkish.png)

**What to read from the table and figure:**
- Label-only buckets reach the same search quality as the cloak, but cut topic
  leakage from 95% to 1–3% and re-identification from 100% to below 1%.
- Moving the cloak to a two-stage rerank lets it carry more noise, but it stays on
  the wrong side of the frontier.
- The attacker's cosine stays near 0.5 for buckets because the bucket mean is the
  best possible estimate. Part of that number is the direction shared by all
  embeddings: even an attacker with no access scores 0.25.

The price is bandwidth: the client downloads whole buckets. With int8 payloads a
record is 416 bytes. End-to-end search with real AES-GCM takes ~13 ms per query
for 10,000 documents (4 CPU cores).

![Bandwidth](results/defense_bandwidth_turkish.png)

Raw numbers: [`results/defense_turkish.csv`](results/defense_turkish.csv).

```python
from vecleak import ClusteredClient, InMemoryServer

client = ClusteredClient(key=secret_32_bytes, n_clusters=128, nprobe=16).fit(embeddings)
server = InMemoryServer()                      # or your vector DB with a metadata filter
server.add(client.encode(doc_ids, embeddings))
top_ids, downloaded = client.search(server, query_embedding, k=10)
```

## Limitations

Every searchable index has these limits. They are stated here, not hidden.

- **Documents the attacker already holds.** An attacker who holds a document can tell
  which bucket it falls in, so membership of *known* text is not hidden. Buckets bound
  what leaks about documents the attacker does *not* hold.
- **Query access pattern.** The server sees which buckets each query fetches, i.e.
  the topic of the query at the same ≤ log₂(#buckets)-bit granularity. Hiding this
  needs PIR or ORAM; see Compass and Pacmann in the [literature](docs/literature.md).
- **Bandwidth scales with corpus size.** At a fixed download per query, the number of
  buckets grows with N, and so does the bit bound (logarithmically). For corpora
  in the millions, cryptographic private search is the right tool.
- **Centroids are part of the secret.** They live on the client next to the key.
- **Evaluation scope.** Results cover one encoder and one Turkish dataset.
  The attacker model is known-plaintext plus a public corpus.
  Text-level inversion is phase 3.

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
python experiments/defense_benchmark.py            # a few minutes, reuses the Turkish cache
```

Data: the [`emrecan/all-nli-tr`](https://huggingface.co/datasets/emrecan/all-nli-tr)
`pair` split (Hugging Face user `emrecan`), a sentence-pair reformatting of
[NLI-TR](https://huggingface.co/datasets/boun-tabi/nli_tr). NLI-TR is the Turkish
translation of SNLI and MultiNLI (Budur, Özçelik, Güngör, Potts. *Data and
Representation for Turkish Natural Language Inference.* EMNLP 2020) and keeps their
licenses. We use only the `anchor` and `positive` sentences. Stored documents and
the attacker's public corpus are disjoint sets of anchor sentences, and queries are paraphrases of stored documents. Encoder:
[`paraphrase-multilingual-MiniLM-L12-v2`](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2).

## Roadmap

- [x] **Phase 1: attack lab.** Schemes, known-plaintext and ciphertext-only attacks,
      Turkish benchmark.
- [x] **Phase 2: defenses under the same attacker.**
  - Two-stage cloak with client rerank.
  - Label-only buckets with AES-GCM payloads and a log₂(#buckets) leakage bound.
- [ ] **Phase 3: end-to-end text recovery.** Feed recovered vectors to an embedding
      inverter (vec2text / GEIA-style) to translate "attacker cosine" into readable
      sentences, for both the cloak and the bucket design.
- [x] **Phase 4: `vecleak audit`.** A black-box CLI with Qdrant/Chroma/file inputs,
      Markdown/JSON reports and a CI exit code.
- [ ] **Next for the audit:**
  - non-linear (MLP) decoders
  - a ciphertext-only attack for non-isometric views
  - more encoders and languages, to calibrate the verdict thresholds

## Related work

See [`docs/literature.md`](docs/literature.md) for the verified survey: embedding
inversion, unsupervised alignment, distance-preserving encryption (ASPE, DCPE, RAP),
embedding-level DP, and cryptographic private nearest-neighbour search.

## Project layout

```
vecleak/core.py          VectorCloak: rotation / permutation + scale + ball noise
vecleak/attacks.py       Procrustes and alignment attacks, leakage metrics
vecleak/defense.py       label-only buckets: ClusteredClient, InMemoryServer, label_attack
vecleak/metrics.py       recall@k
vecleak/audit.py         black-box audit: attacks, metrics, verdict
vecleak/io.py            .npy/.npz/.jsonl, Qdrant and Chroma adapters
vecleak/report.py        Markdown/JSON/figure output
vecleak/cli.py           `vecleak audit`, `vecleak demo`
examples/                audit reports on the Turkish data
experiments/benchmark.py           attacks on distance-preserving cloaks
experiments/defense_benchmark.py   all designs under one attacker
tests/                   unit and integration tests (29)
results/                 CSV + figures from the Turkish benchmarks
docs/literature.md
```
