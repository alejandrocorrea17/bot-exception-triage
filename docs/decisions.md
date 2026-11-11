# Technical decisions

Each entry: decision, alternatives considered, reason, and cost.

## D1. Connect to Postgres and Ollama through 127.0.0.1, not localhost

- **Decision:** `DATABASE_URL` and `OLLAMA_URL` use `127.0.0.1`. Postgres also gets a 5 s `connect_timeout`.
- **Alternatives:** bind the Postgres port on every interface (`5432:5432`); keep `localhost` and accept the delay.
- **Reason:** the compose file binds Postgres to `127.0.0.1` only, so the database is not exposed on the network. On Windows `localhost` resolves to `::1` first, and each connection waited for the IPv6 attempt to fail: 10.11 s with `localhost` against 0.04 s with `127.0.0.1` (measured during phase 0). Ollama also listens on IPv4 only.
- **Cost:** a machine with an IPv6-only loopback would need a different URL. That is unlikely for local development.

## D2. Send vectors as text with a `::vector` cast instead of adding the `pgvector` Python package

- **Decision:** `app/embeddings.to_pgvector` formats vectors as `'[x,y,...]'`. They are passed as normal query parameters and cast in SQL.
- **Alternatives:** the `pgvector` package with its psycopg adapter.
- **Reason:** that package pulls in `numpy`, a native binary that Smart App Control may block on this machine. The text format is part of pgvector's documented input syntax and keeps the SQL fully parametrized.
- **Cost:** every vector is serialized as text (about 10 KB for 768 floats). That is negligible at this scale, but slower than the binary protocol for bulk loads.

## D3. Use nomic-embed-text task prefixes

- **Decision:** documents are embedded with the `search_document: ` prefix and queries with `search_query: `.
- **Alternatives:** no prefixes.
- **Reason:** nomic-embed-text was trained with these task prefixes, and its model card asks for them in retrieval.
- **Cost:** queries and documents must always be embedded through `app/embeddings.py`; a raw `/api/embed` call would produce vectors that do not match. Not yet measured with and without prefixes.

## D4. One `documents` table, with the chunk strategy as part of the natural key

- **Decision:** runbook chunks and historical exceptions live in one table, with unique key `(source, chunk_strategy, chunk_index)`.
- **Alternatives:** one table per document type; one table per chunk size; truncate and reload on every ingestion.
- **Reason:** one HNSW index serves every search, filters by `doc_type` and `chunk_strategy` select the subset, and two chunk sizes can coexist for evaluation. The natural key makes ingestion idempotent with `ON CONFLICT DO UPDATE`.
- **Cost:** a filtered HNSW scan can return fewer than k rows, so `app/retrieval.py` sets `hnsw.iterative_scan = strict_order` (pgvector 0.8+). The table also holds the unused chunk strategy until it is removed.

## D5. Ingestion skips unchanged chunks by comparing content

- **Decision:** `scripts/ingest.py` reads the stored content per key and only re-embeds chunks whose text changed. It then deletes keys that no longer exist for each (type, strategy) group it processed.
- **Alternatives:** re-embed everything on each run; compare content hashes.
- **Reason:** embedding is the slow step on this CPU-only machine (287 chunks took 48.6 s). The second run took 0.0 s with 0 embeddings, and the corpus is small enough to compare full text.
- **Cost:** changing the embedding model does not trigger a re-embed. Delete the rows, or add the model name to the key, if the model changes.

## D6. Runbook chunk size: 1200 characters (in practice, one chunk per runbook)

- **Decision:** use `chars-1200` for triage. Retrieval compared it with `chars-300` in `scripts/eval_retrieval.py`.
- **Alternatives:** `chars-300` (71 chunks, 3 to 5 per runbook).
- **Reason:** `chars-1200` was better or equal on every metric. Chunk-level recall@3: 0.92 against 0.83 (category relevance) and 0.89 against 0.78 (category+action). Runbooks are 700 to 1117 characters, so a whole runbook fits and keeps symptom, cause and action together. Source: `docs/results.md`, retrieval section.
- **Cost:** each hit sends about 1000 characters to the LLM instead of 300, which means more tokens and more latency on a CPU-only model. Results are **preliminary**: the evaluation labels are not reviewed yet. Revisit after the review, and if runbooks grow beyond a screen.

## D7. Define retrieval relevance by category, and by category plus action

- **Decision:** a runbook counts as relevant for a query when its category matches the expected category. A stricter metric also requires the recommended action to match. A random baseline (hypergeometric) is reported next to each metric.
- **Alternatives:** label one correct runbook per query by hand.
- **Reason:** relevance comes from the same human-reviewed labels used for triage, with no second set of labels to maintain. The random baseline shows how much of the recall comes from having only 16 runbooks.
- **Cost:** category relevance is coarse: with two or three runbooks per category, random recall@5 is already 0.65. The category+action metric is closer to "the right document" but leaves out 3 cases that have no matching runbook.

## D8. The historical generator maps each category to exactly one action

- **Decision:** `scripts/generate_dataset.py` assigns a fixed action per category.
- **Alternatives:** sample actions per category with weights.
- **Reason:** historical records are retrieval context, not evaluation data. A fixed mapping keeps them consistent with the default runbooks. The runbooks and the evaluation set carry the cases where the category does not decide the action.
- **Cost:** retrieved historical cases never show the non-default actions, so the LLM can only learn those from the runbooks.

## D9. Tests that need Ollama skip themselves when it is not reachable

- **Decision:** the `ollama` pytest marker, plus a `conftest.py` hook that pings `/api/tags` and skips those tests with a visible reason.
- **Alternatives:** always run them (red when Ollama is down); skip only with `-m "not ollama"`.
- **Reason:** "pytest green before every commit" should not depend on a local server that has stopped twice during development. CI will run without Ollama.
- **Cost:** a skipped test can hide a real regression. The `-rs` flag shows skips, and the summary of each phase reports them.
