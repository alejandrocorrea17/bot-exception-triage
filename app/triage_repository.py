"""Persistence of triage decisions. SQL is always parametrized."""

from dataclasses import dataclass
from datetime import datetime

import psycopg
from psycopg.types.json import Jsonb

from app.schemas import ExceptionIn, LLMTriageOutput, TriageOut

_COLUMNS = """
    id, exception_id, idempotency_key, request_hash, strategy, prompt_version, model,
    decision, requires_human_approval, latency_ms, human_decision, human_decided_at, created_at
"""


class TriageNotFoundError(Exception):
    def __init__(self, triage_id: int):
        super().__init__(f"Triage decision {triage_id} not found")
        self.triage_id = triage_id


class FeedbackAlreadyRecordedError(Exception):
    def __init__(self, triage_id: int):
        super().__init__(f"Triage decision {triage_id} already has a human decision")
        self.triage_id = triage_id


@dataclass(frozen=True)
class NewDecision:
    idempotency_key: str | None
    request_hash: str
    masked_message: str
    context: list[dict]
    steps: list[dict]
    strategy: str
    prompt_version: str
    model: str
    raw_response: str
    decision: LLMTriageOutput
    requires_human_approval: bool
    approval_reasons: list[str]
    latency_ms: int


class _DuplicateKey(Exception):
    """Internal signal: leaving the transaction block with it rolls back the exception row too."""


def get_by_idempotency_key(conn: psycopg.Connection, key: str) -> dict | None:
    return conn.execute(
        f"SELECT {_COLUMNS} FROM triage_decisions WHERE idempotency_key = %s", (key,)
    ).fetchone()


def insert_decision(conn: psycopg.Connection, exc: ExceptionIn, new: NewDecision) -> dict | None:
    """Store the exception and its decision atomically. None if the idempotency key already exists."""
    try:
        with conn.transaction():
            exception_id = conn.execute(
                """
                INSERT INTO bot_exceptions
                    (robot_name, process_name, exception_type, message, severity, occurred_at)
                VALUES
                    (%(robot_name)s, %(process_name)s, %(exception_type)s, %(message)s, %(severity)s,
                     %(occurred_at)s)
                RETURNING id
                """,
                exc.model_dump(),
            ).fetchone()["id"]
            d = new.decision
            row = conn.execute(
                f"""
                INSERT INTO triage_decisions
                    (exception_id, idempotency_key, request_hash, masked_message, retrieved_context, agent_steps,
                     strategy, prompt_version, model, raw_response, decision, category, action, confidence,
                     requires_human_approval, latency_ms)
                VALUES
                    (%(exception_id)s, %(key)s, %(hash)s, %(masked)s, %(context)s, %(steps)s,
                     %(strategy)s, %(prompt_version)s, %(model)s, %(raw)s, %(decision)s, %(category)s,
                     %(action)s, %(confidence)s, %(approval)s, %(latency)s)
                ON CONFLICT (idempotency_key) DO NOTHING
                RETURNING {_COLUMNS}
                """,
                {
                    "exception_id": exception_id, "key": new.idempotency_key, "hash": new.request_hash,
                    "masked": new.masked_message, "context": Jsonb(new.context), "steps": Jsonb(new.steps),
                    "strategy": new.strategy, "prompt_version": new.prompt_version, "model": new.model,
                    "raw": new.raw_response,
                    "decision": Jsonb({**d.model_dump(), "approval_reasons": new.approval_reasons}),
                    "category": d.category, "action": d.action, "confidence": d.confidence,
                    "approval": new.requires_human_approval, "latency": new.latency_ms,
                },
            ).fetchone()
            if row is None:
                raise _DuplicateKey
    except _DuplicateKey:
        row = None
    # With autocommit off, transaction() is a savepoint inside an already open transaction: commit it
    conn.commit()
    return row


def record_feedback(conn: psycopg.Connection, triage_id: int, human_decision: dict) -> tuple[dict, datetime]:
    row = conn.execute(
        """
        UPDATE triage_decisions
        SET human_decision = %s, human_decided_at = now()
        WHERE id = %s AND human_decision IS NULL
        RETURNING human_decision, human_decided_at
        """,
        (Jsonb(human_decision), triage_id),
    ).fetchone()
    conn.commit()
    if row is not None:
        return row["human_decision"], row["human_decided_at"]
    get_decision(conn, triage_id)  # raises TriageNotFoundError when the id does not exist
    raise FeedbackAlreadyRecordedError(triage_id)


def get_decision(conn: psycopg.Connection, triage_id: int) -> dict:
    row = conn.execute(f"SELECT {_COLUMNS} FROM triage_decisions WHERE id = %s", (triage_id,)).fetchone()
    if row is None:
        raise TriageNotFoundError(triage_id)
    return row


def to_out(row: dict, *, replayed: bool = False) -> TriageOut:
    d = row["decision"]
    return TriageOut(
        triage_id=row["id"], exception_id=row["exception_id"],
        category=d["category"], probable_cause=d["probable_cause"], action=d["action"],
        confidence=d["confidence"], sources=d["sources"],
        requires_human_approval=row["requires_human_approval"], approval_reasons=d["approval_reasons"],
        strategy=row["strategy"], prompt_version=row["prompt_version"], model=row["model"],
        latency_ms=row["latency_ms"], created_at=row["created_at"], replayed=replayed,
    )
