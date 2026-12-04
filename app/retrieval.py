from collections.abc import Sequence
from dataclasses import dataclass

import psycopg

from app.embeddings import embed_query, to_pgvector


@dataclass(frozen=True)
class SearchResult:
    source: str
    doc_type: str
    chunk_strategy: str
    chunk_index: int
    content: str
    metadata: dict
    similarity: float  # cosine similarity: 1 = same direction, 0 = unrelated


def search(
    conn: psycopg.Connection,
    query_embedding: Sequence[float],
    k: int = 5,
    *,
    doc_type: str | None = None,
    chunk_strategy: str | None = None,
) -> list[SearchResult]:
    """Top-k documents by cosine similarity, optionally filtered by type and chunk strategy."""
    if k < 1:
        raise ValueError("k must be at least 1")
    # With a WHERE filter, a plain HNSW scan can return fewer than k rows; iterative scan keeps going
    conn.execute("SET LOCAL hnsw.iterative_scan = strict_order")
    rows = conn.execute(
        """
        SELECT source, doc_type, chunk_strategy, chunk_index, content, metadata,
               1 - (embedding <=> %(q)s::vector) AS similarity
        FROM documents
        WHERE (%(doc_type)s::text IS NULL OR doc_type = %(doc_type)s)
          AND (%(strategy)s::text IS NULL OR chunk_strategy = %(strategy)s)
        ORDER BY embedding <=> %(q)s::vector
        LIMIT %(k)s
        """,
        {"q": to_pgvector(query_embedding), "doc_type": doc_type, "strategy": chunk_strategy, "k": k},
    ).fetchall()
    return [SearchResult(**row) for row in rows]


def search_text(
    conn: psycopg.Connection,
    text: str,
    k: int = 5,
    *,
    doc_type: str | None = None,
    chunk_strategy: str | None = None,
) -> list[SearchResult]:
    return search(conn, embed_query(text), k, doc_type=doc_type, chunk_strategy=chunk_strategy)
