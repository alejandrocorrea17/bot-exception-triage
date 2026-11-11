-- Retrieval corpus: runbook chunks and historical exceptions, with their embeddings
CREATE TABLE IF NOT EXISTS documents (
    id             BIGSERIAL PRIMARY KEY,
    -- Runbook file name or historical record id
    source         TEXT NOT NULL,
    doc_type       TEXT NOT NULL CHECK (doc_type IN ('historical', 'runbook')),
    -- How the source was split, e.g. 'whole' or 'chars-800'. Lets two chunk sizes coexist for evaluation
    chunk_strategy TEXT NOT NULL,
    chunk_index    INTEGER NOT NULL CHECK (chunk_index >= 0),
    content        TEXT NOT NULL,
    metadata       JSONB NOT NULL DEFAULT '{}'::jsonb,
    -- nomic-embed-text returns 768 dimensions
    embedding      vector(768) NOT NULL,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Natural key: re-running the ingestion updates rows instead of duplicating them
    CONSTRAINT documents_source_chunk_key UNIQUE (source, chunk_strategy, chunk_index)
);

-- Approximate nearest neighbour search by cosine distance (the <=> operator)
CREATE INDEX IF NOT EXISTS documents_embedding_hnsw
    ON documents USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS documents_type_strategy
    ON documents (doc_type, chunk_strategy);
