import hashlib
from pathlib import Path

import pytest

from app.db import get_connection
from app.documents import Document
from app.embeddings import EMBEDDING_DIM
from app.retrieval import search
from scripts.ingest import ingest, runbook_documents

TEST_STRATEGIES = ("test-ingest", "test-retrieval")


def fake_embed(texts):
    # Deterministic pseudo-embedding: same text, same vector; no Ollama needed
    vectors = []
    for text in texts:
        seed = hashlib.sha256(text.encode()).digest()
        vectors.append([seed[i % len(seed)] / 255 + 0.01 for i in range(EMBEDDING_DIM)])
    return vectors


def one_hot(i: int) -> list[float]:
    v = [0.0] * EMBEDDING_DIM
    v[i] = 1.0
    return v


@pytest.fixture
def conn():
    with get_connection() as c:
        c.execute("DELETE FROM documents WHERE chunk_strategy = ANY(%s)", (list(TEST_STRATEGIES),))
        c.commit()
        yield c
        c.rollback()
        c.execute("DELETE FROM documents WHERE chunk_strategy = ANY(%s)", (list(TEST_STRATEGIES),))
        c.commit()


def _docs(contents: dict[str, str]) -> list[Document]:
    return [Document(src, "runbook", "test-ingest", 0, text, {"category": "selector"}) for src, text in contents.items()]


def _count(conn) -> int:
    return conn.execute(
        "SELECT count(*) AS n FROM documents WHERE chunk_strategy = 'test-ingest'"
    ).fetchone()["n"]


def test_ingest_is_idempotent(conn):
    docs = _docs({"test::a.md": "alpha", "test::b.md": "bravo", "test::c.md": "charlie"})

    first = ingest(conn, docs, fake_embed, batch_size=2)
    assert (first.embedded, first.unchanged, first.deleted) == (3, 0, 0)

    second = ingest(conn, docs, fake_embed)
    assert (second.embedded, second.unchanged, second.deleted) == (0, 3, 0)
    assert _count(conn) == 3


def test_ingest_updates_changed_and_removes_missing(conn):
    ingest(conn, _docs({"test::a.md": "alpha", "test::b.md": "bravo"}), fake_embed)

    stats = ingest(conn, _docs({"test::a.md": "alpha v2"}), fake_embed)

    assert (stats.embedded, stats.unchanged, stats.deleted) == (1, 0, 1)
    row = conn.execute(
        "SELECT content FROM documents WHERE source = 'test::a.md' AND chunk_strategy = 'test-ingest'"
    ).fetchone()
    assert row["content"] == "alpha v2"


def test_search_returns_nearest_first_and_respects_filters(conn):
    docs = [
        Document("test::near", "runbook", "test-retrieval", 0, "near", {"category": "timeout"}),
        Document("test::mid", "runbook", "test-retrieval", 0, "mid", {"category": "selector"}),
        Document("test::far", "historical", "test-retrieval", 0, "far", {"category": "credentials"}),
    ]
    vectors = {"near": one_hot(0), "mid": [0.7, 0.7] + [0.0] * (EMBEDDING_DIM - 2), "far": one_hot(5)}
    ingest(conn, docs, lambda texts: [vectors[t] for t in texts])

    results = search(conn, one_hot(0), k=3, chunk_strategy="test-retrieval")
    assert [r.source for r in results] == ["test::near", "test::mid", "test::far"]
    assert results[0].similarity == pytest.approx(1.0)
    assert results[0].metadata == {"category": "timeout"}

    only_historical = search(conn, one_hot(0), k=3, doc_type="historical", chunk_strategy="test-retrieval")
    assert [r.source for r in only_historical] == ["test::far"]


def test_real_runbooks_produce_unique_keys():
    docs = runbook_documents(Path("data/runbooks"), [300, 1200])
    assert len({d.key for d in docs}) == len(docs)
    assert {d.metadata["category"] for d in docs} == {
        "selector", "timeout", "credentials", "business_data", "system_down", "robot_infrastructure",
    }


def test_search_rejects_non_positive_k(conn):
    with pytest.raises(ValueError):
        search(conn, one_hot(0), k=0)
