from collections.abc import Sequence

import httpx

from app.config import settings

EMBEDDING_DIM = 768  # must match vector(768) in migrations/002_create_documents.sql

# nomic-embed-text was trained with task prefixes; documents and queries use different ones
DOCUMENT_PREFIX = "search_document: "
QUERY_PREFIX = "search_query: "


class EmbeddingError(Exception):
    """Raised when Ollama cannot produce valid embeddings."""


def embed(texts: Sequence[str], *, prefix: str, timeout_seconds: float = 120.0) -> list[list[float]]:
    if not texts:
        return []
    try:
        response = httpx.post(
            f"{settings.ollama_url}/api/embed",
            json={"model": settings.ollama_embed_model, "input": [prefix + t for t in texts]},
            timeout=timeout_seconds,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise EmbeddingError(f"Ollama embedding request failed: {exc!r}") from exc

    vectors = response.json().get("embeddings", [])
    if len(vectors) != len(texts) or any(len(v) != EMBEDDING_DIM for v in vectors):
        raise EmbeddingError(
            f"Expected {len(texts)} vectors of {EMBEDDING_DIM} dimensions from {settings.ollama_embed_model}"
        )
    return vectors


def embed_documents(texts: Sequence[str]) -> list[list[float]]:
    return embed(texts, prefix=DOCUMENT_PREFIX)


def embed_query(text: str) -> list[float]:
    return embed([text], prefix=QUERY_PREFIX)[0]


def to_pgvector(vector: Sequence[float]) -> str:
    # pgvector text format '[x,y,...]', sent as a query parameter and cast with ::vector
    return "[" + ",".join(repr(float(x)) for x in vector) + "]"
