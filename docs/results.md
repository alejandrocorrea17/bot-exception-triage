# Results

<!-- retrieval:start -->
## Retrieval

> **PRELIMINARY.** Computed on draft labels: 0 of 50 cases are reviewed. Re-run after the author reviews `data/eval_cases.jsonl`.

Produced by `uv run python -m scripts.eval_retrieval --include-unreviewed --write` after `uv run python -m scripts.ingest`.

- Queries: evaluation cases with a known category (unknown cases excluded).
- **chunk**: top-k chunks as the LLM would receive them. **doc**: top-k distinct runbooks.
- **random**: expected doc-level recall when picking k runbooks at random.
- Mean query embedding time: 2381 ms.

### Relevance: category (n = 48)

| Strategy | Level | recall@3 | recall@5 | MRR@5 |
|---|---|---|---|---|
| chars-300 | chunk | 0.83 | 0.92 | 0.81 |
| chars-300 | doc | 0.88 | 0.96 | 0.82 |
| chars-1200 | chunk | 0.92 | 0.98 | 0.84 |
| chars-1200 | doc | 0.92 | 0.98 | 0.84 |
| random | doc | 0.44 | 0.65 | - |

### Relevance: category+action (n = 45)

| Strategy | Level | recall@3 | recall@5 | MRR@5 |
|---|---|---|---|---|
| chars-300 | chunk | 0.78 | 0.87 | 0.75 |
| chars-300 | doc | 0.87 | 0.96 | 0.78 |
| chars-1200 | chunk | 0.89 | 0.96 | 0.80 |
| chars-1200 | doc | 0.89 | 0.96 | 0.80 |
| random | doc | 0.39 | 0.58 | - |

<!-- retrieval:end -->
