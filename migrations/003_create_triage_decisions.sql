-- One row per triage: what the model saw, what it answered, what was validated and what a human decided
CREATE TABLE IF NOT EXISTS triage_decisions (
    id                      BIGSERIAL PRIMARY KEY,
    exception_id            BIGINT NOT NULL REFERENCES bot_exceptions (id),
    -- Sent by the caller in the Idempotency-Key header; the same key returns the stored decision
    idempotency_key         TEXT UNIQUE CHECK (length(idempotency_key) BETWEEN 1 AND 200),
    -- SHA-256 of the request body: detects a reused key with a different payload
    request_hash            TEXT NOT NULL,
    -- Message after masking emails, account-like ids and user paths: this is what the LLM received
    masked_message          TEXT NOT NULL,
    retrieved_context       JSONB NOT NULL DEFAULT '[]'::jsonb,
    -- Tool calls made by agent strategies (empty for the fixed pipeline)
    agent_steps             JSONB NOT NULL DEFAULT '[]'::jsonb,
    strategy                TEXT NOT NULL,
    prompt_version          TEXT NOT NULL,
    model                   TEXT NOT NULL,
    raw_response            TEXT NOT NULL,
    -- Validated decision after the safety rules in code, with the approval reasons
    decision                JSONB NOT NULL,
    category                TEXT NOT NULL,
    action                  TEXT,
    confidence              REAL NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    requires_human_approval BOOLEAN NOT NULL,
    latency_ms              INTEGER NOT NULL CHECK (latency_ms >= 0),
    -- Filled by POST /triage/{id}/feedback after the Action Center task is completed
    human_decision          JSONB,
    human_decided_at        TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS triage_decisions_exception ON triage_decisions (exception_id);
