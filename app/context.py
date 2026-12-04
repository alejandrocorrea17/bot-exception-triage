"""Context the triage gets from the database: similar runbooks, similar past cases, robot history."""

from dataclasses import asdict, dataclass
from typing import Protocol

import psycopg

from app.embeddings import embed_query
from app.retrieval import SearchResult, search

# D6: whole runbooks (chars-1200) beat 300-character chunks in retrieval
RUNBOOK_STRATEGY = "chars-1200"
HISTORICAL_STRATEGY = "whole"


@dataclass(frozen=True)
class ContextDoc:
    id: str  # runbook file name or historical record id; the LLM cites these in `sources`
    doc_type: str
    content: str
    category: str | None
    action: str | None
    similarity: float | None = None

    def to_dict(self) -> dict:
        return asdict(self)


class ContextProvider(Protocol):
    def similar(self, text: str, *, runbooks: int, historical: int) -> list[ContextDoc]: ...

    def robot_history(self, robot_name: str, limit: int) -> list[ContextDoc]: ...


def _from_result(r: SearchResult) -> ContextDoc:
    return ContextDoc(
        id=r.source, doc_type=r.doc_type, content=r.content,
        category=r.metadata.get("category"), action=r.metadata.get("action"),
        similarity=round(r.similarity, 4),
    )


class DbContextProvider:
    def __init__(self, conn: psycopg.Connection):
        self._conn = conn

    def similar(self, text: str, *, runbooks: int = 3, historical: int = 5) -> list[ContextDoc]:
        query = embed_query(text)  # one embedding, two filtered searches
        docs: list[ContextDoc] = []
        if runbooks:
            docs += [_from_result(r) for r in search(
                self._conn, query, runbooks, doc_type="runbook", chunk_strategy=RUNBOOK_STRATEGY)]
        if historical:
            docs += [_from_result(r) for r in search(
                self._conn, query, historical, doc_type="historical", chunk_strategy=HISTORICAL_STRATEGY)]
        return docs

    def robot_history(self, robot_name: str, limit: int = 5) -> list[ContextDoc]:
        # Labeled past exceptions of the same robot, newest first
        rows = self._conn.execute(
            """
            SELECT source, doc_type, content, metadata
            FROM documents
            WHERE doc_type = 'historical' AND metadata->>'robot_name' = %s
            ORDER BY source DESC
            LIMIT %s
            """,
            (robot_name, limit),
        ).fetchall()
        return [
            ContextDoc(r["source"], r["doc_type"], r["content"],
                       r["metadata"].get("category"), r["metadata"].get("action"))
            for r in rows
        ]
