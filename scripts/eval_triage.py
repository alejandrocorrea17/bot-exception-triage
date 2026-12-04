"""Compare the rule baseline against the LLM strategies on the evaluation set.

Usage:
    uv run python -m scripts.eval_triage [--include-unreviewed] [--variant NAME ...] [--fresh] [--write]

Variants: rules, pipeline-v1, pipeline-v2, agent-v2, langgraph-v2 (all by default).
pipeline-v1 against pipeline-v2 compares the two prompt versions. The agents use prompt v2.

Each LLM prediction is cached in eval_runs/<variant>.jsonl as soon as it is made, so an interrupted run
resumes where it stopped. Pass --fresh to discard the cache of the selected variants. The cache is keyed
by case id and message: an edited message is predicted again.

Every prediction goes through the same masking and safety rules as POST /triage, without writing to
triage_decisions. Only cases with "reviewed": true are used unless --include-unreviewed is passed;
results from unreviewed labels are marked PRELIMINARY. Requires scripts.ingest and a running Ollama.
"""

import argparse
import json
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

from app.config import settings
from app.context import DbContextProvider
from app.db import get_connection
from app.embeddings import EmbeddingError
from app.llm import LLMError, OllamaClient
from app.masking import mask
from app.rules import guess_category
from app.schemas import ExceptionIn
from app.strategies import build_strategy
from app.triage import apply_safety_rules

EVAL_PATH = Path("data/eval_cases.jsonl")
RESULTS_PATH = Path("docs/results.md")
RUNS_DIR = Path("eval_runs")
START_MARK, END_MARK = "<!-- triage:start -->", "<!-- triage:end -->"

# variant -> (strategy, prompt version); "rules" is handled apart
LLM_VARIANTS = {
    "pipeline-v1": ("pipeline", "v1"),
    "pipeline-v2": ("pipeline", "v2"),
    "agent-v2": ("agent", "v2"),
    "langgraph-v2": ("langgraph", "v2"),
}
VARIANTS = ("rules", *LLM_VARIANTS)
CATEGORIES = ("selector", "timeout", "credentials", "business_data", "system_down", "robot_infrastructure", "unknown")
# The rule baseline only predicts a category; its action is the default runbook action for that category (D8)
DEFAULT_ACTION = {
    "selector": "fix_selector", "timeout": "retry", "credentials": "reset_credentials",
    "business_data": "escalate_to_business", "system_down": "check_system_status",
    "robot_infrastructure": "restart_session", "unknown": None,
}


def load_cases(include_unreviewed: bool) -> tuple[list[dict], int, int]:
    with EVAL_PATH.open(encoding="utf-8") as f:
        cases = [json.loads(line) for line in f if line.strip()]
    n_reviewed = sum(c["reviewed"] for c in cases)
    selected = cases if include_unreviewed else [c for c in cases if c["reviewed"]]
    return selected, len(cases), n_reviewed


def _exception(case: dict) -> ExceptionIn:
    return ExceptionIn(robot_name=case["robot_name"], process_name=case["process_name"], exception_type=None,
                       message=case["message"], severity="medium", occurred_at="2026-12-01T00:00:00Z")


def predict_rules(case: dict) -> dict:
    start = time.perf_counter()
    category = guess_category(case["message"])
    latency_ms = (time.perf_counter() - start) * 1000
    return {"category": category, "action": DEFAULT_ACTION[category], "confidence": None,
            "requires_human_approval": category == "unknown", "latency_ms": latency_ms, "error": None}


def predict_llm(case: dict, strategy) -> dict:
    exc = _exception(case)
    masked = mask(exc.message).text
    start = time.perf_counter()
    try:
        proposal = strategy.propose(exc, masked)
    except (LLMError, EmbeddingError) as err:
        # A failed call counts as a wrong answer that goes to a human, as it would in the API (502)
        return {"category": None, "action": None, "confidence": None, "requires_human_approval": True,
                "latency_ms": (time.perf_counter() - start) * 1000, "error": str(err)[:300]}
    latency_ms = (time.perf_counter() - start) * 1000
    safe = apply_safety_rules(proposal.output, proposal.context, settings.triage_confidence_threshold,
                              message=exc.message)
    return {
        "category": safe.output.category, "action": safe.output.action, "confidence": safe.output.confidence,
        "requires_human_approval": safe.requires_human_approval, "approval_reasons": safe.approval_reasons,
        "sources": safe.output.sources, "tool_steps": sum("tool" in s for s in proposal.steps),
        "latency_ms": latency_ms, "error": None,
    }


def run_variant(variant: str, cases: list[dict], fresh: bool) -> dict[str, dict]:
    """Predictions by case id, from the cache when available."""
    if variant == "rules":
        return {c["id"]: predict_rules(c) for c in cases}

    RUNS_DIR.mkdir(exist_ok=True)
    cache_path = RUNS_DIR / f"{variant}.jsonl"
    if fresh and cache_path.exists():
        cache_path.unlink()
    cached: dict[str, dict] = {}
    if cache_path.exists():
        with cache_path.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    row = json.loads(line)
                    cached[row["id"]] = row
    todo = [c for c in cases if cached.get(c["id"], {}).get("message") != c["message"]]
    if todo:
        strategy_name, prompt_version = LLM_VARIANTS[variant]
        llm = OllamaClient()
        print(f"{variant}: {len(cases) - len(todo)} cached, {len(todo)} to run with {llm.model}", flush=True)
        with get_connection() as conn, cache_path.open("a", encoding="utf-8") as out:
            strategy = build_strategy(strategy_name, llm, DbContextProvider(conn), prompt_version)
            for i, case in enumerate(todo, start=1):
                pred = predict_llm(case, strategy)
                conn.rollback()  # retrieval only reads; do not keep a transaction open between cases
                row = {"id": case["id"], "message": case["message"], "model": llm.model, **pred}
                out.write(json.dumps(row) + "\n")
                out.flush()
                cached[case["id"]] = row
                print(f"  [{i}/{len(todo)}] {case['id']} -> {pred['category']}/{pred['action']} "
                      f"({pred['latency_ms'] / 1000:.1f} s){' ERROR' if pred['error'] else ''}", flush=True)
    return {c["id"]: cached[c["id"]] for c in cases}


def p95(values: list[float]) -> float:
    if len(values) < 2:
        return values[0] if values else 0.0
    return statistics.quantiles(values, n=20, method="inclusive")[18]


def metrics(cases: list[dict], preds: dict[str, dict]) -> dict:
    n = len(cases)
    cat_ok = [preds[c["id"]]["category"] == c["expected_category"] for c in cases]
    act_ok = [preds[c["id"]]["action"] == c["expected_action"] for c in cases]
    per_category = {}
    for cat in CATEGORIES:
        idx = [i for i, c in enumerate(cases) if c["expected_category"] == cat]
        if idx:
            per_category[cat] = (sum(cat_ok[i] for i in idx), len(idx))
    confusion = Counter((c["expected_category"], preds[c["id"]]["category"] or "error") for c in cases)
    auto = [i for i, c in enumerate(cases) if not preds[c["id"]]["requires_human_approval"]]
    latencies = [preds[c["id"]]["latency_ms"] for c in cases]
    return {
        "n": n,
        "category_accuracy": sum(cat_ok) / n,
        "action_accuracy": sum(act_ok) / n,
        "exact_accuracy": sum(a and b for a, b in zip(cat_ok, act_ok)) / n,
        "per_category": per_category,
        "confusion": confusion,
        "unknown_rate": sum(preds[c["id"]]["category"] == "unknown" for c in cases) / n,
        "error_rate": sum(preds[c["id"]]["error"] is not None for c in cases) / n,
        "human_rate": 1 - len(auto) / n,
        # Decisions that would run without a human and with the wrong action: the costly mistakes
        "auto_wrong": sum(not act_ok[i] for i in auto),
        "auto_n": len(auto),
        "latency_mean_ms": statistics.fmean(latencies),
        "latency_p95_ms": p95(latencies),
    }


def _pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def render(results: dict[str, dict], n_total: int, n_reviewed: int, preliminary: bool, model: str) -> str:
    variants = list(results)
    lines = [START_MARK, "## Triage: rules against LLM", ""]
    if preliminary:
        lines += [f"> **PRELIMINARY.** Computed on draft labels: {n_reviewed} of {n_total} cases are reviewed. "
                  "Re-run after the author reviews `data/eval_cases.jsonl`.", ""]
    n = next(iter(results.values()))["n"]
    lines += [
        "Produced by `uv run python -m scripts.eval_triage" + (" --include-unreviewed" if preliminary else "")
        + " --write`. LLM predictions are cached in `eval_runs/`.",
        "",
        f"- Cases: {n}. LLM: `{model}` on Ollama, CPU only, temperature 0. "
        f"Confidence threshold: {settings.triage_confidence_threshold}.",
        "- **rules**: keyword baseline (`app/rules.py`); its action is the default action of the category.",
        "- **pipeline**: one retrieval (3 runbooks, 5 past cases) and one LLM call. v1 and v2 are prompt versions "
        "(`app/prompts.py`).",
        "- **agent** / **langgraph**: tool-calling agent, hand-written and in LangGraph, prompt v2, at most "
        f"{settings.agent_max_steps} tool rounds.",
        "- Every LLM answer goes through the safety rules of `POST /triage`. A failed call counts as wrong.",
        "- **Auto & wrong**: decisions that would run without human approval and with the wrong action.",
        "- **Cost**: the model runs locally, so there is no per-call API cost (Gemini dropped, D10).",
        "",
        "| Variant | Category acc. | Action acc. | Category+action | Unknown | Errors | To human | "
        "Auto & wrong | Latency mean | Latency p95 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for v, m in results.items():
        lines.append(
            f"| {v} | {_pct(m['category_accuracy'])} | {_pct(m['action_accuracy'])} | {_pct(m['exact_accuracy'])} "
            f"| {_pct(m['unknown_rate'])} | {_pct(m['error_rate'])} | {_pct(m['human_rate'])} "
            f"| {m['auto_wrong']} of {m['auto_n']} | {m['latency_mean_ms'] / 1000:.1f} s "
            f"| {m['latency_p95_ms'] / 1000:.1f} s |")
    lines += ["", "### Category accuracy by expected category", "",
              "| Category | n | " + " | ".join(variants) + " |", "|---|---|" + "---|" * len(variants)]
    for cat in CATEGORIES:
        counts = [results[v]["per_category"].get(cat) for v in variants]
        if counts[0] is None:
            continue
        lines.append(f"| {cat} | {counts[0][1]} | " + " | ".join(f"{ok}/{tot}" for ok, tot in counts) + " |")
    lines.append("")
    for v, m in results.items():
        predicted = [c for c in (*CATEGORIES, "error") if any(k[1] == c for k in m["confusion"])]
        lines += [f"<details><summary>Confusion matrix: {v} (rows expected, columns predicted)</summary>", "",
                  "| expected \\ predicted | " + " | ".join(predicted) + " |", "|---|" + "---|" * len(predicted)]
        for exp in CATEGORIES:
            if not any(k[0] == exp for k in m["confusion"]):
                continue
            lines.append(f"| {exp} | " + " | ".join(str(m["confusion"].get((exp, p), "")) for p in predicted) + " |")
        lines += ["", "</details>", ""]
    lines.append(END_MARK)
    return "\n".join(lines)


def write_section(section: str) -> None:
    text = RESULTS_PATH.read_text(encoding="utf-8") if RESULTS_PATH.exists() else "# Results\n"
    if START_MARK in text and END_MARK in text:
        before, rest = text.split(START_MARK, 1)
        text = before + section + rest.split(END_MARK, 1)[1]
    else:
        text = text.rstrip() + "\n\n" + section + "\n"
    RESULTS_PATH.write_text(text, encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--include-unreviewed", action="store_true")
    parser.add_argument("--variant", action="append", choices=VARIANTS, dest="variants")
    parser.add_argument("--fresh", action="store_true", help="ignore cached predictions of the selected variants")
    parser.add_argument("--write", action="store_true", help=f"update the triage section of {RESULTS_PATH}")
    args = parser.parse_args(argv)

    cases, n_total, n_reviewed = load_cases(args.include_unreviewed)
    if not cases:
        print("No reviewed cases yet. Review data/eval_cases.jsonl or pass --include-unreviewed.")
        return 1
    variants = args.variants or list(VARIANTS)
    results = {v: metrics(cases, run_variant(v, cases, args.fresh)) for v in variants}
    preliminary = args.include_unreviewed and n_reviewed < n_total
    section = render(results, n_total, n_reviewed, preliminary, settings.ollama_model)
    print(section)
    if args.write:
        write_section(section)
        print(f"\nWrote triage section to {RESULTS_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
