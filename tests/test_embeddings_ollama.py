import math

import pytest

from app.embeddings import EMBEDDING_DIM, embed_documents, embed_query

pytestmark = pytest.mark.ollama


def _cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def test_embeddings_have_expected_dimension():
    vectors = embed_documents(["Selector not found on login page", "Password expired for svc_bot"])
    assert len(vectors) == 2
    assert all(len(v) == EMBEDDING_DIM for v in vectors)


def test_related_texts_are_closer_than_unrelated():
    query = embed_query("robot cannot find the Submit button")
    selector, credentials = embed_documents(
        ["UI element not found for selector of the Submit button", "Service account password expired"]
    )
    assert _cosine(query, selector) > _cosine(query, credentials)
