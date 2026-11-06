"""Command-line interface.

    vecleak audit --plain plain.jsonl --server server.jsonl --public public.npy --out audit/
    vecleak audit --plain plain.jsonl --qdrant http://localhost:6333 --collection docs --public public.npy
    vecleak audit --plain plain.jsonl --chroma ./chroma_db --collection docs --label-field bucket
    vecleak demo --out demo/
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

from .audit import RISK_LEVELS, run_audit
from .io import align, from_chroma, from_qdrant, load_table
from .report import write


def _load_array(path):
    return None if path is None else load_table(path)[1].astype(np.float64)


def _audit(args) -> int:
    plain_ids, plain = load_table(args.plain)
    plain = plain.astype(np.float64)
    if args.max_docs and len(plain_ids) > args.max_docs:
        keep = np.sort(np.random.default_rng(0).choice(len(plain_ids), args.max_docs, replace=False))
        plain_ids, plain = [plain_ids[i] for i in keep], plain[keep]

    sources = [s for s in (args.server, args.qdrant, args.chroma) if s]
    if len(sources) != 1:
        print("error: give exactly one of --server, --qdrant, --chroma", file=sys.stderr)
        return 2
    if args.server:
        server_ids, server = load_table(args.server)
    elif args.qdrant:
        server_ids, server = from_qdrant(args.qdrant, args.collection, plain_ids, args.vector_name, args.label_field)
    else:
        server_ids, server = from_chroma(args.chroma, args.collection, plain_ids, args.label_field)

    ids, plain, server = align(plain_ids, plain, server_ids, server)
    print(f"auditing {len(ids):,} documents (plaintext dim {plain.shape[1]}, "
          f"server view: {'labels' if server.ndim == 1 else f'vectors, dim {server.shape[1]}'})")

    report = run_audit(
        plain, server,
        public=_load_array(args.public),
        queries_plain=_load_array(args.queries_plain),
        queries_server=_load_array(args.queries_server),
        known_counts=tuple(int(x) for x in args.known.split(",")),
        ciphertext_only=not args.no_ciphertext_only,
        progress=lambda msg: print(f"  · {msg}", flush=True),
    )
    path = write(report, args.out)
    print(f"\nverdict: {report.verdict['level']}")
    for reason in report.verdict["reasons"]:
        print(f"  {reason}")
    print(f"\nreport: {path}")
    if args.fail_on and RISK_LEVELS.index(report.verdict["level"]) >= RISK_LEVELS.index(args.fail_on):
        return 1
    return 0


def _demo(args) -> int:
    """Audit four protection schemes on synthetic embedding-like data, no downloads."""
    from .core import VectorCloak
    from .defense import ClusteredClient

    rng = np.random.default_rng(0)
    dim = 128
    stds = 1.0 / np.arange(1, dim + 1) ** 0.7
    centers = rng.standard_normal((100, dim)) * stds * 2
    mean = rng.standard_normal(dim) * stds

    def sample(n):
        x = mean + centers[rng.integers(0, 100, n)] + rng.standard_normal((n, dim)) * stds
        return x / np.linalg.norm(x, axis=1, keepdims=True)

    docs, public = sample(5000), sample(5000)
    key = VectorCloak.generate_key()
    buckets = ClusteredClient(key, n_clusters=64).fit(docs)
    schemes = {
        "no-protection": docs,
        "rotate-and-perturb": VectorCloak(dim, key, noise=0.2).encrypt(docs),
        "shuffle-and-perturb": VectorCloak(dim, key, noise=0.2, mixing="permutation").encrypt(docs),
        "label-only-buckets": np.array([buckets.token(b) for b in buckets.assign(docs)]),
    }
    out = Path(args.out)
    print(f"{'scheme':<22} verdict")
    for name, server in schemes.items():
        report = run_audit(docs, server, public=public, known_counts=(10, 50, 100, 500))
        write(report, out / name, title=f"vecleak demo: {name}")
        print(f"{name:<22} {report.verdict['level']}")
    print(f"\nreports in {out}/<scheme>/report.md")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="vecleak", description="Audit how much a protected embedding store leaks.")
    sub = p.add_subparsers(dest="command", required=True)

    a = sub.add_parser("audit", help="audit a protected embedding store")
    a.add_argument("--plain", required=True, help="original embeddings (.npy/.npz/.jsonl)")
    a.add_argument("--server", help="what the server stores for the same ids (.npy/.npz/.jsonl)")
    a.add_argument("--qdrant", help="Qdrant URL, local path or :memory:")
    a.add_argument("--chroma", help="Chroma persistent directory or http://host:port")
    a.add_argument("--collection", help="collection name (Qdrant/Chroma)")
    a.add_argument("--vector-name", help="named vector in Qdrant")
    a.add_argument("--label-field", help="audit this payload/metadata field as the server view instead of vectors")
    a.add_argument("--public", help="embeddings of unrelated public text from the same encoder")
    a.add_argument("--queries-plain", help="query embeddings (plaintext) to measure server-side utility")
    a.add_argument("--queries-server", help="the same queries as the server receives them")
    a.add_argument("--known", default="10,50,100,500,1000", help="known-document budgets to test")
    a.add_argument("--max-docs", type=int, default=20000, help="subsample larger corpora (default 20000)")
    a.add_argument("--no-ciphertext-only", action="store_true", help="skip the ciphertext-only attack")
    a.add_argument("--fail-on", choices=RISK_LEVELS, help="exit with code 1 at or above this risk level (for CI)")
    a.add_argument("--out", default="vecleak-audit", help="output directory")
    a.set_defaults(func=_audit)

    d = sub.add_parser("demo", help="audit built-in schemes on synthetic data")
    d.add_argument("--out", default="vecleak-demo")
    d.set_defaults(func=_demo)

    args = p.parse_args(argv)
    if args.command == "audit" and (args.qdrant or args.chroma) and not args.collection:
        p.error("--collection is required with --qdrant/--chroma")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
