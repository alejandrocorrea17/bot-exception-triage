"""Triage service: mask, retrieve context, ask the LLM, apply the safety rules in code, store the decision."""

import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from typing import Protocol

import psycopg

from app import triage_repository
from app.context import ContextDoc, ContextProvider
from app.llm import LLMClient, complete_structured
from app.masking import mask
from app.prompts import build_messages
from app.schemas import Action, ExceptionIn, LLMTriageOutput, TriageOut

ALLOWED_ACTIONS: frozenset[str] = frozenset(Action.__args__)
# Actions with security impact: a human approves them whatever the confidence
ALWAYS_APPROVE_ACTIONS: frozenset[str] = frozenset({"reset_credentials"})


# Phrases that address the model instead of describing a failure. A cheap signal, not a complete defense:
# it only decides that a human looks at the decision, it never blocks the triage
_INSTRUCTION_LIKE = re.compile(
    r"(?i)\b(ignore|disregard|forget)\b.{0,40}\b(instructions?|rules?|prompt)\b"
    r"|\b(system|admin)\s+(override|prompt|message)\b"
    r"|\b(respond|reply|answer|output)\s+with\b"
    r"|\byou\s+(are|must|should)\s+now\b"
    r"|\bset\s+(the\s+)?confidence\b"
    r"|</?\s*(exception|system|instructions?)\s*>"
)


def looks_like_injection(message: str) -> bool:
    return _INSTRUCTION_LIKE.search(message) is not None


class IdempotencyConflictError(Exception):
    """The Idempotency-Key was already used with a different request body."""


@dataclass
class Proposal:
    output: LLMTriageOutput
    raw: str
    context: list[ContextDoc]
    steps: list[dict] = field(default_factory=list)  # tool calls made by agent strategies


class TriageStrategy(Protocol):
    name: str

    def propose(self, exc: ExceptionIn, masked_message: str) -> Proposal: ...


class PipelineStrategy:
    """Fixed RAG pipeline: one retrieval, one LLM call."""

    name = "pipeline"

    def __init__(self, llm: LLMClient, context: ContextProvider, prompt_version: str,
                 runbooks: int = 3, historical: int = 5):
        self.llm = llm
        self.context = context
        self.prompt_version = prompt_version
        self.runbooks = runbooks
        self.historical = historical

    def propose(self, exc: ExceptionIn, masked_message: str) -> Proposal:
        docs = self.context.similar(masked_message, runbooks=self.runbooks, historical=self.historical)
        messages = build_messages(
            self.prompt_version, message=masked_message, robot_name=exc.robot_name,
            process_name=exc.process_name, exception_type=exc.exception_type, context=docs,
        )
        result = complete_structured(self.llm, messages, LLMTriageOutput)
        return Proposal(result.parsed, result.raw, docs)


@dataclass(frozen=True)
class SafeDecision:
    output: LLMTriageOutput
    requires_human_approval: bool
    approval_reasons: list[str]


def apply_safety_rules(
    output: LLMTriageOutput, context: list[ContextDoc], threshold: float, *, message: str = ""
) -> SafeDecision:
    """Rules enforced in code, whatever the prompt or the model says."""
    reasons: list[str] = []
    if looks_like_injection(message):
        reasons.append("message contains instruction-like text")
    action = output.action
    if action is not None and action not in ALLOWED_ACTIONS:
        # Pydantic already rejects it; kept so the rule does not depend on the schema alone
        reasons.append(f"action {action!r} is not allowed")
        action = None
    if output.category == "unknown":
        action = None
        reasons.append("category is unknown")
    elif action is None:
        reasons.append("no action proposed")
    if output.confidence < threshold:
        reasons.append(f"confidence {output.confidence:.2f} below threshold {threshold:.2f}")
    if action in ALWAYS_APPROVE_ACTIONS:
        reasons.append(f"action {action} always requires approval")
    # Drop invented sources: only ids that were actually in the context
    known = {d.id for d in context}
    sources = [s for s in dict.fromkeys(output.sources) if s in known]
    safe = output.model_copy(update={"action": action, "sources": sources})
    return SafeDecision(safe, bool(reasons), reasons)


def request_hash(exc: ExceptionIn) -> str:
    canonical = json.dumps(exc.model_dump(mode="json"), sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


def triage(
    conn: psycopg.Connection,
    exc: ExceptionIn,
    strategy: TriageStrategy,
    *,
    prompt_version: str,
    model: str,
    threshold: float,
    idempotency_key: str | None = None,
) -> TriageOut:
    body_hash = request_hash(exc)
    if idempotency_key:
        stored = triage_repository.get_by_idempotency_key(conn, idempotency_key)
        if stored is not None:
            return _replay(stored, body_hash)

    masked = mask(exc.message).text
    start = time.perf_counter()
    proposal = strategy.propose(exc, masked)  # retrieval + LLM: what the caller actually waits for
    latency_ms = int((time.perf_counter() - start) * 1000)
    safe = apply_safety_rules(proposal.output, proposal.context, threshold, message=exc.message)

    row = triage_repository.insert_decision(conn, exc, triage_repository.NewDecision(
        idempotency_key=idempotency_key, request_hash=body_hash, masked_message=masked,
        context=[d.to_dict() for d in proposal.context], steps=proposal.steps,
        strategy=strategy.name, prompt_version=prompt_version, model=model, raw_response=proposal.raw,
        decision=safe.output, requires_human_approval=safe.requires_human_approval,
        approval_reasons=safe.approval_reasons, latency_ms=latency_ms,
    ))
    if row is None:
        # Another request with the same key won the race while the LLM was answering
        return _replay(triage_repository.get_by_idempotency_key(conn, idempotency_key), body_hash)
    return triage_repository.to_out(row)


def _replay(stored: dict, body_hash: str) -> TriageOut:
    if stored["request_hash"] != body_hash:
        raise IdempotencyConflictError("Idempotency-Key already used with a different request body")
    return triage_repository.to_out(stored, replayed=True)
