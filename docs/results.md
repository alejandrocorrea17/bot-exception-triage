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

<!-- triage:start -->
## Triage: rules against LLM

> **PRELIMINARY.** Computed on draft labels: 0 of 50 cases are reviewed. Re-run after the author reviews `data/eval_cases.jsonl`.

Produced by `uv run python -m scripts.eval_triage --include-unreviewed --write`. LLM predictions are cached in `eval_runs/`.

- Cases: 50. LLM: `llama3.2:3b` on Ollama, CPU only, temperature 0. Confidence threshold: 0.7.
- **rules**: keyword baseline (`app/rules.py`); its action is the default action of the category.
- **pipeline**: one retrieval (3 runbooks, 5 past cases) and one LLM call. v1 and v2 are prompt versions (`app/prompts.py`).
- **agent** / **langgraph**: tool-calling agent, hand-written and in LangGraph, prompt v2, at most 3 tool rounds.
- Every LLM answer goes through the safety rules of `POST /triage`. A failed call counts as wrong.
- **Auto & wrong**: decisions that would run without human approval and with the wrong action.
- **Cost**: the model runs locally, so there is no per-call API cost (Gemini dropped, D10).

| Variant | Category acc. | Action acc. | Category+action | Unknown | Errors | To human | Auto & wrong | Latency mean | Latency p95 |
|---|---|---|---|---|---|---|---|---|---|
| rules | 18% | 20% | 18% | 82% | 0% | 82% | 1 of 9 | 0.0 s | 0.0 s |
| pipeline-v1 | 64% | 66% | 60% | 0% | 0% | 16% | 15 of 42 | 43.9 s | 57.5 s |
| pipeline-v2 | 72% | 70% | 64% | 0% | 0% | 20% | 12 of 40 | 42.0 s | 53.9 s |
| agent-v2 | 66% | 64% | 58% | 0% | 0% | 14% | 17 of 43 | 78.8 s | 92.5 s |
| langgraph-v2 | 66% | 64% | 58% | 0% | 0% | 14% | 17 of 43 | 78.1 s | 90.8 s |

### Category accuracy by expected category

| Category | n | rules | pipeline-v1 | pipeline-v2 | agent-v2 | langgraph-v2 |
|---|---|---|---|---|---|---|
| selector | 8 | 1/8 | 7/8 | 7/8 | 7/8 | 7/8 |
| timeout | 7 | 0/7 | 4/7 | 4/7 | 3/7 | 3/7 |
| credentials | 8 | 2/8 | 5/8 | 7/8 | 5/8 | 5/8 |
| business_data | 9 | 1/9 | 6/9 | 6/9 | 6/9 | 6/9 |
| system_down | 8 | 1/8 | 3/8 | 5/8 | 5/8 | 5/8 |
| robot_infrastructure | 8 | 2/8 | 7/8 | 7/8 | 7/8 | 7/8 |
| unknown | 2 | 2/2 | 0/2 | 0/2 | 0/2 | 0/2 |

<details><summary>Confusion matrix: rules (rows expected, columns predicted)</summary>

| expected \ predicted | selector | credentials | business_data | system_down | robot_infrastructure | unknown |
|---|---|---|---|---|---|---|
| selector | 1 |  |  |  |  | 7 |
| timeout |  |  |  |  |  | 7 |
| credentials |  | 2 | 1 |  |  | 5 |
| business_data |  |  | 1 |  |  | 8 |
| system_down |  |  |  | 1 |  | 7 |
| robot_infrastructure |  | 1 |  |  | 2 | 5 |
| unknown |  |  |  |  |  | 2 |

</details>

<details><summary>Confusion matrix: pipeline-v1 (rows expected, columns predicted)</summary>

| expected \ predicted | selector | timeout | credentials | business_data | system_down | robot_infrastructure |
|---|---|---|---|---|---|---|
| selector | 7 |  |  |  | 1 |  |
| timeout | 2 | 4 |  |  |  | 1 |
| credentials | 1 |  | 5 |  |  | 2 |
| business_data | 2 |  | 1 | 6 |  |  |
| system_down | 4 | 1 |  |  | 3 |  |
| robot_infrastructure |  |  | 1 |  |  | 7 |
| unknown | 1 |  |  |  |  | 1 |

</details>

<details><summary>Confusion matrix: pipeline-v2 (rows expected, columns predicted)</summary>

| expected \ predicted | selector | timeout | credentials | business_data | system_down | robot_infrastructure |
|---|---|---|---|---|---|---|
| selector | 7 |  |  |  | 1 |  |
| timeout | 2 | 4 |  |  |  | 1 |
| credentials | 1 |  | 7 |  |  |  |
| business_data | 2 |  | 1 | 6 |  |  |
| system_down | 2 | 1 |  |  | 5 |  |
| robot_infrastructure |  |  | 1 |  |  | 7 |
| unknown | 1 |  |  |  |  | 1 |

</details>

<details><summary>Confusion matrix: agent-v2 (rows expected, columns predicted)</summary>

| expected \ predicted | selector | timeout | credentials | business_data | system_down | robot_infrastructure |
|---|---|---|---|---|---|---|
| selector | 7 |  |  |  | 1 |  |
| timeout | 3 | 3 |  |  |  | 1 |
| credentials | 1 |  | 5 |  |  | 2 |
| business_data | 3 |  |  | 6 |  |  |
| system_down |  | 2 |  | 1 | 5 |  |
| robot_infrastructure |  |  | 1 |  |  | 7 |
| unknown | 1 |  |  |  |  | 1 |

</details>

<details><summary>Confusion matrix: langgraph-v2 (rows expected, columns predicted)</summary>

| expected \ predicted | selector | timeout | credentials | business_data | system_down | robot_infrastructure |
|---|---|---|---|---|---|---|
| selector | 7 |  |  |  | 1 |  |
| timeout | 3 | 3 |  |  |  | 1 |
| credentials | 1 |  | 5 |  |  | 2 |
| business_data | 3 |  |  | 6 |  |  |
| system_down |  | 2 |  | 1 | 5 |  |
| robot_infrastructure |  |  | 1 |  |  | 7 |
| unknown | 1 |  |  |  |  | 1 |

</details>

<!-- triage:end -->
