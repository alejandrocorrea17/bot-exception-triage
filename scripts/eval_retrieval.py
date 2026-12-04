"""Measure retrieval quality (recall@3, recall@5, MRR) per chunk strategy over the evaluation set.

Usage:
    uv run python -m scripts.eval_retrieval [--include-unreviewed] [--write]

Queries are the evaluation cases with a known category. A retrieved runbook is relevant when
its category matches the expected category ("category" relevance) or, stricter, when both its
category and its recommended action match ("category+action" relevance). Cases with no runbook
matching category+action are left out of that stricter metric.

Only cases with "reviewed": true are used unless --include-unreviewed is passed; results from
unreviewed labels are marked PRELIMINARY. Requires scripts.ingest to have been run.
"""

import argparse
import json
import statistics
import sys
import time
from math import comb
from pathlib import Path

from app.db import get_connection
from app.embeddings import EmbeddingError, embed_query
from app.retrieval import search
from scripts.ingest import DEFAULT_CHUNK_SIZES, RUNBOOKS_DIR, chunk_strategy_name, runbook_documents

EVAL_PATH = Path("data/eval_cases.jsonl")
RESULTS_PATH = Path("docs/results.md")
START_MARK, END_MARK = "<!-- retrieval:start -->", "<!-- retrieval:end -->"
KS = (3, 5)
CANDIDATES = 40  # chunks fetched before collapsing to distinct runbooks


def load_cases(include_unreviewed: bool) -> list[dict]:
    with EVAL_PATH.open(encoding="utf-8") as f:
        cases = [json.loads(line) for line in f if line.strip()]
    cases = [c for c in cases if c["expected_category"] != "unknown"]
    return cases if include_unreviewed else [c for c in cases if c["reviewed"]]


def first_relevant_rank(sources: list[str], relevant: set[str]) -> int | None:
    return next((i for i, s in enumerate(sources, start=1) if s in relevant), None)


def random_recall(n_docs: int, n_relevant: int, k: int) -> float:
    # Probability that k random distinct documents include at least one relevant one
    return 1 - comb(n_docs - n_relevant, k) / comb(n_docs, k)


def evaluate(cases: list[dict], query_vectors: dict[str, list[float]], strategy: str, runbook_labels: dict) -> dict:
    results: dict[str, dict] = {}
    with get_connection() as conn:
        for relevance in ("category", "category+action"):
            chunk_ranks, doc_ranks, baselines = [], [], {k: [] for k in KS}
            for case in cases:
                if relevance == "category":
                    relevant = {s for s, (cat, _) in runbook_labels.items() if cat == case["expected_category"]}
                else:
                    relevant = {s for s, lab in runbook_labels.items()
                                if lab == (case["expected_category"], case["expected_action"])}
                if not relevant:
                    continue
                hits = search(conn, query_vectors[case["id"]], CANDIDATES, doc_type="runbook", chunk_strategy=strategy)
                chunk_sources = [h.source for h in hits]
                doc_sources = list(dict.fromkeys(chunk_sources))  # distinct runbooks, best rank first
                chunk_ranks.append(first_relevant_rank(chunk_sources, relevant))
                doc_ranks.append(first_relevant_rank(doc_sources, relevant))
                for k in KS:
                    baselines[k].append(random_recall(len(runbook_labels), len(relevant), k))
            conn.rollback()

            def recall(ranks, k):
                return sum(r is not None and r <= k for r in ranks) / len(ranks)

            def mrr(ranks, k=5):
                return statistics.fmean(1 / r if r is not None and r <= k else 0 for r in ranks)

            results[relevance] = {
                "n": len(doc_ranks),
                "chunk": {**{f"recall@{k}": recall(chunk_ranks, k) for k in KS}, "mrr@5": mrr(chunk_ranks)},
                "doc": {**{f"recall@{k}": recall(doc_ranks, k) for k in KS}, "mrr@5": mrr(doc_ranks)},
                "random_doc": {f"recall@{k}": statistics.fmean(baselines[k]) for k in KS},
            }
    return results


def render(all_results: dict, n_cases: int, n_reviewed: int, preliminary: bool, embed_ms: float) -> str:
    lines = [START_MARK, "## Retrieval", ""]
    if preliminary:
        lines += [
            f"> **PRELIMINARY.** Computed on draft labels: {n_reviewed} of {n_cases} cases are reviewed. "
            "Re-run after the author reviews `data/eval_cases.jsonl`.",
            "",
        ]
    lines += [
        "Produced by `uv run python -m scripts.eval_retrieval"
        + (" --include-unreviewed" if preliminary else "") + " --write` "
        "after `uv run python -m scripts.ingest`.",
        "",
        "- Queries: evaluation cases with a known category (unknown cases excluded).",
        "- **chunk**: top-k chunks as the LLM would receive them. **doc**: top-k distinct runbooks.",
        "- **random**: expected doc-level recall when picking k runbooks at random.",
        f"- Mean query embedding time: {embed_ms:.0f} ms.",
        "",
    ]
    for relevance in ("category", "category+action"):
        any_result = next(iter(all_results.values()))[relevance]
        lines += [
            f"### Relevance: {relevance} (n = {any_result['n']})",
            "",
            "| Strategy | Level | recall@3 | recall@5 | MRR@5 |",
            "|---|---|---|---|---|",
        ]
        for strategy, res in all_results.items():
            r = res[relevance]
            for level in ("chunk", "doc"):
                m = r[level]
                lines.append(f"| {strategy} | {level} | {m['recall@3']:.2f} | {m['recall@5']:.2f} | {m['mrr@5']:.2f} |")
        rnd = any_result["random_doc"]
        lines += [f"| random | doc | {rnd['recall@3']:.2f} | {rnd['recall@5']:.2f} | - |", ""]
    lines.append(END_MARK)
    return "\n".join(lines)


def write_section(section: str) -> None:
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    text = RESULTS_PATH.read_text(encoding="utf-8") if RESULTS_PATH.exists() else "# Results\n"
    if START_MARK in text and END_MARK in text:
        before, rest = text.split(START_MARK, 1)
        after = rest.split(END_MARK, 1)[1]
        text = before + section + after
    else:
        text = text.rstrip() + "\n\n" + section + "\n"
    RESULTS_PATH.write_text(text, encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--include-unreviewed", action="store_true")
    parser.add_argument("--write", action="store_true", help=f"update the retrieval section of {RESULTS_PATH}")
    parser.add_argument("--chunk-size", type=int, action="append", dest="chunk_sizes")
    args = parser.parse_args(argv)

    with EVAL_PATH.open(encoding="utf-8") as f:
        all_cases = [json.loads(line) for line in f if line.strip()]
    n_reviewed = sum(c["reviewed"] for c in all_cases)
    cases = load_cases(args.include_unreviewed)
    if not cases:
        print("No reviewed cases yet. Review data/eval_cases.jsonl or pass --include-unreviewed.")
        return 1

    chunk_sizes = args.chunk_sizes or list(DEFAULT_CHUNK_SIZES)
    runbook_labels = {
        d.source: (d.metadata["category"], d.metadata["action"])
        for d in runbook_documents(RUNBOOKS_DIR, chunk_sizes[:1])
    }

    try:
        timings, vectors = [], {}
        for case in cases:
            start = time.perf_counter()
            vectors[case["id"]] = embed_query(case["message"])
            timings.append((time.perf_counter() - start) * 1000)
    except EmbeddingError as exc:
        print(f"Embedding failed: {exc}")
        return 1

    all_results = {
        chunk_strategy_name(size): evaluate(cases, vectors, chunk_strategy_name(size), runbook_labels)
        for size in chunk_sizes
    }
    # Preliminary only when unreviewed labels were actually used; reviewed-only runs are final for their n
    preliminary = args.include_unreviewed and n_reviewed < len(all_cases)
    section = render(all_results, len(all_cases), n_reviewed, preliminary, statistics.fmean(timings))
    print(section)
    if args.write:
        write_section(section)
        print(f"\nWrote retrieval section to {RESULTS_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
