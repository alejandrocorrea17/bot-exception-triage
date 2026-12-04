from pathlib import Path

import pytest

from app.chunking import chunk_markdown, split_title

RUNBOOKS = sorted(Path("data/runbooks").glob("*.md"))

DOC = """# Sample runbook

- **Category:** timeout

## Symptom
First paragraph with some words.

## Steps
1. One.
2. Two.
"""


def test_split_title():
    assert split_title(DOC)[0] == "# Sample runbook"
    assert split_title("no title here") == ("", "no title here")


def test_large_size_keeps_one_chunk():
    chunks = chunk_markdown(DOC, 2000)
    assert len(chunks) == 1
    assert chunks[0].startswith("# Sample runbook")


def test_small_size_splits_and_repeats_title():
    chunks = chunk_markdown(DOC, 80)
    assert len(chunks) > 1
    assert all(c.startswith("# Sample runbook\n\n") for c in chunks)
    assert all(len(c) <= 80 for c in chunks)


def test_too_small_size_is_rejected():
    with pytest.raises(ValueError):
        chunk_markdown(DOC, 40)


@pytest.mark.parametrize("size", [300, 1200])
@pytest.mark.parametrize("path", RUNBOOKS, ids=lambda p: p.name)
def test_runbook_chunks_respect_size_and_keep_all_text(path: Path, size: int):
    text = path.read_text(encoding="utf-8")
    chunks = chunk_markdown(text, size)
    assert all(len(c) <= size for c in chunks)
    # Nothing is lost: every word of the original appears in some chunk
    joined = " ".join(chunks)
    assert all(word in joined for word in text.split())
