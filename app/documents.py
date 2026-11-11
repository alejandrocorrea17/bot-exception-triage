from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

import psycopg
from psycopg.types.json import Jsonb

from app.embeddings import to_pgvector

DocKey = tuple[str, str, int]  # (source, chunk_strategy, chunk_index)


@dataclass(frozen=True)
class Document:
    source: str
    doc_type: str
    chunk_strategy: str
    chunk_index: int
    content: str
    metadata: dict = field(default_factory=dict)

    @property
    def key(self) -> DocKey:
        return (self.source, self.chunk_strategy, self.chunk_index)


def existing_contents(conn: psycopg.Connection, chunk_strategies: Iterable[str]) -> dict[DocKey, str]:
    rows = conn.execute(
        """
        SELECT source, chunk_strategy, chunk_index, content
        FROM documents
        WHERE chunk_strategy = ANY(%s)
        """,
        (list(chunk_strategies),),
    ).fetchall()
    return {(r["source"], r["chunk_strategy"], r["chunk_index"]): r["content"] for r in rows}


def upsert_documents(
    conn: psycopg.Connection, documents: Sequence[Document], embeddings: Sequence[Sequence[float]]
) -> None:
    if len(documents) != len(embeddings):
        raise ValueError("documents and embeddings must have the same length")
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO documents
                (source, doc_type, chunk_strategy, chunk_index, content, metadata, embedding)
            VALUES (%s, %s, %s, %s, %s, %s, %s::vector)
            ON CONFLICT ON CONSTRAINT documents_source_chunk_key DO UPDATE SET
                doc_type = EXCLUDED.doc_type,
                content = EXCLUDED.content,
                metadata = EXCLUDED.metadata,
                embedding = EXCLUDED.embedding,
                created_at = now()
            """,
            [
                (d.source, d.doc_type, d.chunk_strategy, d.chunk_index, d.content, Jsonb(d.metadata), to_pgvector(e))
                for d, e in zip(documents, embeddings)
            ],
        )


def delete_stale(conn: psycopg.Connection, doc_type: str, chunk_strategy: str, keep: Iterable[DocKey]) -> int:
    """Delete rows of this doc_type and strategy that are not in `keep` (removed sources or extra chunks)."""
    keep = list(keep)
    cur = conn.execute(
        """
        DELETE FROM documents
        WHERE doc_type = %s
          AND chunk_strategy = %s
          AND (source, chunk_index) NOT IN (SELECT * FROM unnest(%s::text[], %s::int[]))
        """,
        (doc_type, chunk_strategy, [k[0] for k in keep], [k[2] for k in keep]),
    )
    return cur.rowcount
