"""Human- and machine-readable audit reports."""

from __future__ import annotations

import json
from pathlib import Path

from .audit import AuditReport


def _pct(v):
    return "—" if v is None else f"{v:.0%}"


def _num(v):
    return "—" if v is None else f"{v:.2f}"


def to_markdown(r: AuditReport, title: str = "vecleak audit report", figure: str | None = None) -> str:
    lines = [f"# {title}", "", f"## Verdict: **{r.verdict['level']}**", ""]
    lines += [f"- {reason}" for reason in r.verdict["reasons"]]
    lines += ["", "## What the server holds", ""]
    if r.server_kind == "vectors":
        lines += [f"- {r.n_docs:,} documents; plaintext dim {r.plain_dim}, server dim {r.server_dim}",
                  f"- 10-NN overlap with plaintext: **{_pct(r.geometry['knn_overlap_at_10'])}** "
                  "(share of each document's nearest neighbours the server can see)",
                  f"- Distance rank correlation: **{_num(r.geometry['distance_rank_correlation'])}** "
                  "(1.00 = the server sees the full geometry)"]
    else:
        g = r.geometry
        lines += [f"- {r.n_docs:,} documents; the server holds labels only ({g['n_labels']} distinct)",
                  f"- Information per document: **{g['label_entropy_bits']:.1f} bits** (empirical entropy)",
                  f"- Nearest neighbours sharing a label: {_pct(g['neighbours_sharing_label'])}"]
    if r.utility:
        lines.append(f"- Server-side search utility: recall@10 = **{_num(r.utility['recall_at_10'])}**")

    lines += ["", "## Known-plaintext attacks", "",
              "The attacker knows the original embedding of *m* stored documents and attacks the others.", "",
              "| known documents (m) | best method | cosine(estimate, true) | reconstruction gain | re-identification | topic leak@1 |",
              "|---|---|---|---|---|---|",
              f"| 0 (no access, reference) | mean guess | {_num(r.baseline['cosine'])} | 0.00 | "
              f"{_pct(r.baseline['reidentification'])} | {_pct(r.baseline['topic_leak_at_1'])} |"]
    for a in r.known_plaintext:
        lines.append(f"| {a.known_pairs:,} | {a.method} | {_num(a.cosine)} | {_num(a.reconstruction_gain)} | "
                     f"{_pct(a.reidentification)} | {_pct(a.topic_leak_at_1)} |")

    lines += ["", "## Ciphertext-only attack", ""]
    co = r.ciphertext_only
    if co is None:
        lines.append("Not run (needs a server view with vectors and `--public` embeddings).")
    elif co.get("cosine") is None:
        lines.append(co["method"])
    else:
        lines += ["The attacker knows **no** stored document, only unrelated public text embedded with the same model.", "",
                  f"- Method: {co['method']}",
                  f"- cosine(estimate, true): **{_num(co['cosine'])}** "
                  f"(reconstruction gain {_num(co['reconstruction_gain'])})",
                  f"- re-identification: {_pct(co['reidentification'])}",
                  f"- topic leak@1: {_pct(co['topic_leak_at_1'])}"]

    if figure:
        lines += ["", f"![known-plaintext attack]({figure})"]
    lines += ["", "## How to read this", "",
              "- **cosine(estimate, true)**: how close the attacker's reconstruction is to the real embedding. "
              "Embedding inversion models (e.g. vec2text) turn close reconstructions back into text.",
              "- **reconstruction gain**: the same, rescaled so that 0 = no better than guessing the average "
              "embedding and 1 = exact recovery. Use this to compare across corpora.",
              "- **re-identification**: share of attacked documents the attacker can match to the exact document "
              "in a candidate set that contains it.",
              "- **topic leak@1**: share of attacked documents whose closest public sentence the attacker finds, "
              "i.e. what the document is about.",
              "- Every attack is run against the data as a black box, and the strongest result is reported.",
              "- Verdict thresholds are heuristic. See the vecleak README.", ""]
    return "\n".join(lines)


def plot(r: AuditReport, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ms = [a.known_pairs for a in r.known_plaintext]
    fig, ax = plt.subplots(figsize=(6.6, 4.2))
    ax.plot(ms, [a.reidentification for a in r.known_plaintext], "o-", color="#cf222e", label="re-identification")
    ax.plot(ms, [a.reconstruction_gain for a in r.known_plaintext], "s-", color="#8250df", label="reconstruction gain")
    if r.known_plaintext and r.known_plaintext[0].topic_leak_at_1 is not None:
        ax.plot(ms, [a.topic_leak_at_1 for a in r.known_plaintext], "^-", color="#bf8700", label="topic leak@1")
    ax.set_xscale("log")
    ax.set_ylim(-0.02, 1.02)
    ax.set_xlabel("known documents (m)")
    ax.set_ylabel("rate / similarity")
    ax.grid(alpha=0.3, which="both")
    ax.legend(fontsize=8)
    ax.set_title(f"Known-plaintext attacks — verdict {r.verdict['level']}", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def write(r: AuditReport, out_dir: str | Path, title: str = "vecleak audit report") -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(r.to_dict(), indent=2))
    figure = None
    try:
        plot(r, out / "known_plaintext.png")
        figure = "known_plaintext.png"
    except ImportError:
        pass
    (out / "report.md").write_text(to_markdown(r, title, figure))
    return out / "report.md"
