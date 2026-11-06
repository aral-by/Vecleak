# Related work

How each line of work relates to the scheme under test,
`c = s·Qx + s·β·u` (secret orthogonal `Q`, secret scale `s`, ball noise `β·u`).

## 1. Embedding inversion: why stored embeddings are sensitive

| Work | What it shows | Relevance |
|---|---|---|
| Morris, Kuleshov, Shmatikov, Rush. *Text Embeddings Reveal (Almost) As Much As Text.* EMNLP 2023. [arXiv:2310.06816](https://arxiv.org/abs/2310.06816) | vec2text recovers 92% of 32-token inputs exactly through iterative correction | Final step of an end-to-end attack: once the vectors are recovered, the text follows |
| Li, Xu, Song. *Sentence Embedding Leaks More Information than You Expect* (GEIA). Findings of ACL 2023. [ACL Anthology](https://aclanthology.org/2023.findings-acl.881) | One-shot generative inversion of whole sentences | Cheap baseline inverter |
| Song, Raghunathan. *Information Leakage in Embedding Models.* CCS 2020. [arXiv:2004.00053](https://arxiv.org/abs/2004.00053) | Inversion, attribute inference and membership inference | Attribute inference works on any geometry-preserving ciphertext |
| Huang et al. *Transferable Embedding Inversion Attack.* ACL 2024. [ACL Anthology](https://aclanthology.org/2024.acl-long.230) | Inversion without querying the victim encoder | |
| Chen, Xu, Bjerva. *ALGEN: Few-shot Inversion Attacks via Cross-Model Alignment.* ACL 2025. [ACL Anthology](https://aclanthology.org/2025.acl-long.1185) | A single linear map aligns spaces from very few leaked pairs | Generalises our known-plaintext result to non-orthogonal secret maps |
| Zhang, Morris, Shmatikov. *Universal Zero-shot Embedding Inversion.* 2025. [arXiv:2504.00147](https://arxiv.org/abs/2504.00147) | Encoder-agnostic inversion, robust to moderate noise | |
| Chen, Lent, Bjerva. *Text Embedding Inversion Security for Multilingual Language Models.* ACL 2024. [ACL Anthology](https://aclanthology.org/2024.acl-long.422) | Multilingual embeddings are invertible too; English-only defenses can fail | Motivates evaluating on Turkish |

## 2. Unsupervised alignment: the ciphertext-only attack family

| Work | Relevance |
|---|---|
| Conneau, Lample, Ranzato, Denoyer, Jégou. *Word Translation Without Parallel Data* (MUSE). ICLR 2018. [arXiv:1710.04087](https://arxiv.org/abs/1710.04087) | Recovers an orthogonal map between two *unpaired* point clouds, which is exactly our ciphertext-only setting |
| Artetxe, Labaka, Agirre. *A robust self-learning method for fully unsupervised cross-lingual mappings.* ACL 2018. [ACL Anthology](https://aclanthology.org/P18-1073) | Structural seed plus self-learning Procrustes; our attack follows this template |
| Alvarez-Melis, Jaakkola. *Gromov-Wasserstein Alignment of Word Embedding Spaces.* EMNLP 2018. [arXiv:1809.00013](https://arxiv.org/abs/1809.00013) | Matches intra-set distance matrices, which every isometry preserves by construction |
| Jha, Zhang, Shmatikov, Morris. *Harnessing the Universal Geometry of Embeddings* (vec2vec). NeurIPS 2025. [arXiv:2505.12540](https://arxiv.org/abs/2505.12540) | Unpaired translation between *different* encoders; a secret rotation of the *same* encoder is strictly easier |

## 3. Distance-preserving encryption for vectors: the scheme family under test

| Work | Relevance |
|---|---|
| Wong, Cheung, Kao, Mamoulis. *Secure kNN Computation on Encrypted Databases* (ASPE). SIGMOD 2009. [DOI](https://doi.org/10.1145/1559845.1559862) | Secret linear map that preserves scalar products |
| Yao, Li, Xiao. *Secure Nearest Neighbor Revisited.* ICDE 2013. [DOI](https://doi.org/10.1109/ICDE.2013.6544870) | Breaks ASPE with linear algebra, the same lesson as here |
| Fuchsbauer, Ghosal, Hauke, O'Neill. *Approximate Distance-Comparison-Preserving Symmetric Encryption* (DCPE / Scale-and-Perturb). SCN 2022. [ePrint 2021/1666](https://eprint.iacr.org/2021/1666) | Origin of the `s·x + ball noise` construction; our scheme adds a rotation |
| Fuchsbauer, Luck, O'Neill, Rapko. *Membership Inference in Privacy-Preserving Vector Search.* IACR ePrint 2026/2570 (preprint). [ePrint](https://eprint.iacr.org/2026/2570) | Breaks SAP for membership inference without known plaintexts; analyses Rotate-and-Perturb (RAP); proves privacy **only for data uniform on the sphere**. Real embeddings are strongly anisotropic, which is the gap our experiments probe |
| Ye, Guo, Liu, Lam. *Efficient Privacy-Preserving RAG with Distance-Preserving Encryption.* 2026 (preprint). [arXiv:2601.12331](https://arxiv.org/abs/2601.12331) | Competing distance-preserving design for RAG |
| IronCore Labs, *Cloaked AI*: [how it works](https://ironcorelabs.com/docs/cloaked-ai/how-it-works/) (vendor documentation) | Documented as secret scale, keyed ball perturbation and secret coordinate shuffle, i.e. our `permutation` mode. We test our re-implementation of the documented construction, not the product |

## 4. Defenses on the embedding itself

- Feyisetan, Balle, Drake, Diethe. *Privacy- and Utility-Preserving Textual Analysis via Calibrated Multivariate Perturbations.* WSDM 2020. [arXiv:1910.08902](https://arxiv.org/abs/1910.08902). Metric differential privacy noise, a principled version of β.
- Du, Yue, Chow, Sun. *Sanitizing Sentence Embeddings (and Labels) for Local Differential Privacy.* WWW 2023. [DOI](https://doi.org/10.1145/3543507.3583512)
- Blocki, Blum, Datta, Sheffet. *The Johnson-Lindenstrauss Transform Itself Preserves Differential Privacy.* FOCS 2012. [arXiv:1204.2136](https://arxiv.org/abs/1204.2136). Covers aggregate releases only, not per-record hiding.
- Liu, Yao et al. *Eguard: Defending LLM Embeddings Against Inversion Attacks via Text Mutual Information Optimization.* [arXiv:2411.05034](https://arxiv.org/abs/2411.05034). An empirical learned projection that was not evaluated against alignment attackers.

## 5. Cryptographic private nearest-neighbour search: strong-guarantee baselines

- Henzinger, Dauterman, Corrigan-Gibbs, Zeldovich. *Private Web Search with Tiptoe.* SOSP 2023. [ePrint 2023/1438](https://eprint.iacr.org/2023/1438). Hides queries.
- Asi et al. (Apple). *Scalable Private Search with Wally.* 2024. [arXiv:2406.06761](https://arxiv.org/abs/2406.06761). Homomorphic encryption plus differentially private fake queries.
- Zhu, Patel, Zaharia, Popa. *Compass: Encrypted Semantic Search with High Accuracy.* OSDI 2025. [ePrint 2024/1255](https://eprint.iacr.org/2024/1255). HNSW over ORAM; hides both corpus and queries.
- Zhou, Shi, Fanti. *Pacmann: Efficient Private Approximate Nearest Neighbor Search.* ICLR 2025. [ePrint 2024/1600](https://eprint.iacr.org/2024/1600). Client-side graph search via PIR.

---

*References were checked against their arXiv, ACL Anthology, IACR ePrint or publisher pages in November 2026.*
