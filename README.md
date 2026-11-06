# vecleak

**How much does "encrypted" vector search actually leak?**

A popular way to protect a RAG vector database in an untrusted cloud is to apply a
secret, distance-preserving transform to every embedding (rotation, scaling, a
coordinate shuffle, and noise). The cloud can still run nearest-neighbour search,
but supposedly cannot read the vectors. vecleak measures whether that holds.

vecleak does three things:

1. **`vecleak audit`.** Point it at *your* protected store (Qdrant, Chroma or
   exported files). It runs every attack against the store as a black box and
   returns a risk verdict with a report. See [Audit your store](#audit-your-store).
2. **Attack lab.** It implements the common protection schemes and the attacks
   against them, then measures **search utility vs. leakage** and recovered **text**.
   Evaluated on 6 encoder/language combinations (Turkish and English).
3. **A design that survives the lab.** In *label-only buckets*, the server never sees
   a vector, a distance or a score, and the leakage has a provable bound of
   ≤ log₂(#buckets) bits per document.

> `VectorCloak` is the *object under test*: do **not** use it to protect real data.
> `ClusteredClient` is a research prototype; read [Limitations](#limitations) first.

## Results at a glance

| Question | Answer | Evidence |
|---|---|---|
| Do rotate/shuffle-and-perturb schemes protect stored embeddings? | **No.** With 100 known documents, rotate-and-perturb (β = 0.2) loses 94–100% of the other documents to re-identification on 6 of 6 encoder/language setups. Shuffle-and-perturb (β = 0.5): 78–99% on 4 of 6, and 21–45% on e5-small, where that noise level already destroys most of the nearest-neighbour structure | [calibration](#does-it-generalise) |
| Can the attacker read the text back? | **Yes.** With 1,000 known documents and no noise, vec2text recovers text as well as from the unprotected embedding (token F1 0.88, 36% exact). With noise β = 0.2: F1 0.48 | [text recovery](#from-protected-vectors-to-text) |
| Does the attacker even need known documents? | **Sometimes not.** Ciphertext-only alignment works on 3 of 6 encoders (reconstruction gain 0.42–0.77) and fails on e5-small and GTR | [calibration](#does-it-generalise) |
| Is there a better design for a standard vector DB? | **Label-only buckets:** same recall (0.95), topic leak 1–4% instead of 60–95%, re-identification < 1% on every setup. The cost is bandwidth | [defense](#a-design-that-survives-the-lab-label-only-buckets) |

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
*Reconstruction gain* = (cos − cos_no-access) / (1 − cos_no-access), where 0 is
no better than guessing the average embedding and 1 is exact recovery.

| Level | Triggered by |
|---|---|
| CRITICAL | ciphertext-only reconstruction gain ≥ 0.5, **or** ≥ 50% re-identification with ≤ 100 known documents |
| HIGH | ≥ 50% re-identification with more known documents, **or** ≥ 50% 10-NN overlap, **or** ciphertext-only topic leak ≥ 20% |
| MODERATE | known-plaintext topic leak ≥ 10% **or** reconstruction gain ≥ 0.5 |
| LOW | none of the above |

On all 6 calibration setups, the verdicts separate the schemes consistently:
- rotate-and-perturb is always CRITICAL;
- shuffle-and-perturb is CRITICAL or HIGH;
- label-only buckets are always LOW.

**What a LOW verdict does *not* mean.** The audit reports only what the implemented
attacks achieve.
- The ciphertext-only attack is encoder-dependent. It needs a server view with the
  same dimension as the plaintext. If it fails, that is not proof of safety.
- Non-linear decoders are not run yet.

---

## Attack lab: distance-preserving cloaks

Setup:
- Turkish NLI sentences (10,000 stored documents, plus 10,000 *different* public
  sentences for the attacker).
- Encoder: `paraphrase-multilingual-MiniLM-L12-v2` (384 dimensions).

Findings:

1. **Known-plaintext attack.** With **100 known documents** (fewer than the 384
   dimensions), orthogonal Procrustes re-identifies **99.7%** of all other stored
   documents. At β = 0.8 it still re-identifies **94%**, although search quality has
   already dropped to recall@10 = 0.63.
2. **Ciphertext-only attack (no leaked documents).** Distribution alignment against
   the public corpus recovers the stored vectors at **cosine 0.85**. It finds the
   topic (the closest public sentence) for **63%** of documents.
3. **Coordinate shuffle does not help.** Scale-and-perturb plus a secret shuffle (the
   construction documented for some commercial products) behaves like a full random
   rotation. A permutation is a special orthogonal matrix.
4. **Noise cannot fix it.** Every noise level that meaningfully slows the attacks
   destroys search quality first.

![Utility vs. leakage](results/tradeoff_turkish.png)

![Known-plaintext attack](results/known_plaintext_turkish.png)

Raw numbers: [`results/results_turkish.csv`](results/results_turkish.csv).

### Does it generalise?

The same audit was run on 2 languages × 3 encoders, with 10,000 stored and 10,000
public sentences each ([`experiments/calibration.py`](experiments/calibration.py)).

| Language | Encoder | Scheme | Verdict | Ciphertext-only gain | Re-id, 50 known | Re-id, 100 known | Topic leak, 1,000 known |
|---|---|---|---|---|---|---|---|
| Turkish | paraphrase-multilingual-MiniLM | rotate β=0.2 | CRITICAL | **0.77** | 84% | 100% | 89% |
| Turkish | multilingual-e5-small | rotate β=0.2 | CRITICAL | fails | 33% | 94% | 59% |
| Turkish | distiluse-multilingual | rotate β=0.2 | CRITICAL | 0.42 | 37% | 96% | 91% |
| English | all-MiniLM-L6-v2 | rotate β=0.2 | CRITICAL | 0.49 | 63% | 99% | 89% |
| English | multilingual-e5-small | rotate β=0.2 | CRITICAL | fails | 43% | 96% | 67% |
| English | gtr-t5-base | rotate β=0.2 | CRITICAL | fails | 29% | 98% | 82% |
| all 6 | — | label-only buckets (128) | LOW | n/a | 0% | 0% | 2–4% |

Shuffle-and-perturb (β = 0.5) rows, and the raw metrics behind them, are in
[`results/calibration.csv`](results/calibration.csv).

**Reading:**
- The known-plaintext result is robust: around 100 leaked documents are enough on
  every encoder.
- The ciphertext-only attack is **encoder-dependent**. It is strong on
  paraphrase-multilingual-MiniLM, moderate on distiluse and all-MiniLM, and fails
  on e5-small and GTR. "Fails" means the reconstruction gain is ≤ 0.06, and the
  attack's own unsupervised restart score did not detect the failure.
- Label-only buckets carry 6.7–6.9 bits per document on every setup.

### From protected vectors to text

Recovered vectors are only dangerous if they can be read back. This experiment runs
the full pipeline on English NLI sentences, because a public vec2text inverter exists
only for GTR-base:

> stored GTR-base embedding → protection → vecleak attack → vec2text (5 correction
> steps) → sentence

([`experiments/text_inversion.py`](experiments/text_inversion.py), 200 sentences).

| Condition | Vector cosine | BLEU | Token F1 | Exact match |
|---|---|---|---|---|
| Unprotected embedding (upper bound) | 1.00 | 58.3 | 0.88 | 36% |
| Rotate-and-perturb β=0, **1,000 known docs** | 1.00 | 58.3 | 0.88 | 36% |
| Rotate-and-perturb β=0.2, **1,000 known docs** | 0.96 | 10.6 | 0.48 | 1% |
| Rotate-and-perturb β=0, ciphertext-only | 0.48 | 1.2 | 0.20 | 0% |
| Label-only buckets (128), 1,000 known docs | 0.55 | 2.1 | 0.23 | 0% |
| No access: average embedding (lower bound) | 0.46 | 0.9 | 0.16 | 0% |

Samples ([all 200](results/text_inversion_samples.json)):

| Original | Rotate β=0.2, 1,000 known docs | Label-only buckets |
|---|---|---|
| A person has dental work done at the hands of a man and a woman. | a person had a tooth damaged, and they work with the hands of a man and a woman, respectively, who have dental surgery. | A man and a woman sitting with a couple in front of a table at a catering hall. |
| Two people on a boat looking at the sunset. | Two people sitting on a boat looking at the sunset, accompanied by a photographer, on a sunset-breathing boat | A group of people sitting on a beach sitting on a bak with an elder. |
| Boys huddle during a soccer game. | Boys keep huddleing together when they play a soccer game for Girls' Soccer League. … | Two children in uniforms, playing soccer on the field |

**Reading:**
- Without noise, a cloak plus 1,000 leaked documents is *exactly* as readable as no
  protection.
- With noise, the content of each sentence still comes through.
- Buckets leak the broad topic of a bucket, not the sentence.
- On GTR the ciphertext-only attack fails, consistent with the calibration table, so
  its text output is close to the no-access baseline.

---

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

The idea itself is not new: it is bucketization from the encrypted-database
literature, and it resembles the clustering step in Tiptoe. What vecleak adds is a
working implementation for standard vector stores, measured against the same
attacker as the cloaks.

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
- **Evaluation scope.**
  - 6 encoders and 2 languages on NLI-style sentences; long documents and
    domain-specific corpora are untested.
  - The attacker model is known-plaintext plus a public corpus.
  - Text recovery was measured only for GTR-base.
  - The verdict thresholds are heuristics, not guarantees.
- **No independent security review yet.**

## Why it breaks: the math in four lines

The scheme stores `c = s·Qx + s·β·u` with a secret orthogonal `Q`, secret scale `s`,
and fresh noise `u` uniform in the unit ball.

1. **Isometry leaks geometry.** `‖Qx − Qy‖ = ‖x − y‖`, so the server holds the full
   pairwise-distance structure of the corpus. That is all an alignment attack needs.
2. **Real embeddings are not uniform.** In the Turkish corpus, 90% of the variance
   lives in 115 of 384 dimensions. That is why roughly 100 known pairs suffice instead
   of 384. It is also why formal guarantees proved for data uniform on the sphere
   ([ePrint 2026/2570](https://eprint.iacr.org/2026/2570)) do not transfer to practice.
3. **Isotropic noise does not move eigenvectors.**
   `Cov(c) = s²·Q·Cov(x)·Qᵀ + σ²I`. The principal axes of the ciphertexts are
   the rotated principal axes of any public corpus from the same encoder. This gives
   the ciphertext-only attack its starting point. Whether the axes can be told
   apart depends on the encoder's spectrum, which is why the attack is encoder-dependent.
4. **Norms leak the scale.** Embeddings are unit-norm, so `s ≈ mean‖c‖`.

## Attacks implemented

| Attack | Attacker knowledge | Method | Code |
|---|---|---|---|
| Known-plaintext | m (plaintext, ciphertext) pairs | Orthogonal Procrustes, closed form via SVD | `vecleak.procrustes_attack` |
| Known-plaintext, any linear scheme | m pairs, any server dimension | Ridge decoder with held-out regularisation (ALGEN-style) | `vecleak.audit.ridge_decoder` |
| Known-plaintext on labels | m pairs | Per-bucket mean | `vecleak.label_attack` |
| Ciphertext-only | ciphertexts + unrelated public corpus | Spectral init → greedy sign search → progressive mutual-NN Procrustes (MUSE/VecMap-style) → restarts ranked by an unsupervised score | `vecleak.alignment_attack` |
| Text recovery | a recovered vector | vec2text corrector (GTR-base) | `experiments/text_inversion.py` |

## Reproduce

```bash
pip install -r requirements.txt
pytest -q                                          # 29 tests, ~1–2 min
python experiments/benchmark.py --data synthetic   # no downloads
python experiments/benchmark.py --data turkish     # ~10 min on 4 CPU cores
python experiments/defense_benchmark.py            # a few minutes, reuses the Turkish cache
python experiments/calibration.py                  # ~40 min, 6 encoders

# text recovery needs its own environment (vec2text requires transformers < 4.47)
python -m venv .venv-inversion
.venv-inversion/bin/pip install -r experiments/requirements-inversion.txt
.venv-inversion/bin/python experiments/text_inversion.py   # ~20 min on CPU
```

**Data.**
- Turkish: the [`emrecan/all-nli-tr`](https://huggingface.co/datasets/emrecan/all-nli-tr)
  `pair` split (Hugging Face user `emrecan`), a sentence-pair reformatting of
  [NLI-TR](https://huggingface.co/datasets/boun-tabi/nli_tr). NLI-TR is the Turkish
  translation of SNLI and MultiNLI (Budur, Özçelik, Güngör, Potts. *Data and
  Representation for Turkish Natural Language Inference.* EMNLP 2020) and keeps their
  licenses.
- English: [`sentence-transformers/all-nli`](https://huggingface.co/datasets/sentence-transformers/all-nli).
- Only `anchor` (and, for queries, `positive`) sentences are used. Stored documents
  and the attacker's public corpus are disjoint.

## Roadmap

- [x] **Phase 1: attack lab.** Schemes, known-plaintext and ciphertext-only attacks.
- [x] **Phase 2: defenses under the same attacker.** Two-stage cloak, label-only buckets.
- [x] **Phase 3: text recovery.** vec2text on recovered vectors (English, GTR-base).
- [x] **Phase 4: `vecleak audit`.** Black-box CLI, Qdrant/Chroma/file inputs,
      Markdown/JSON reports, CI exit code, calibrated on 6 encoders.
- [ ] **Open:**
  - non-linear (MLP) decoders in the audit
  - a ciphertext-only attack for non-isometric views and for encoders where
    alignment currently fails
  - a Turkish text inverter
  - hiding the query access pattern for buckets (PIR)
  - a PyPI release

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
experiments/calibration.py         6 encoders × 2 languages
experiments/text_inversion.py      protected vector → text (vec2text)
tests/                   unit and integration tests (29)
results/                 CSV + figures
docs/literature.md
```

## License

MIT. See [LICENSE](LICENSE).
