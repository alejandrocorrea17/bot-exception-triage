"""Load runbooks and historical exceptions into the documents table with Ollama embeddings.

Usage:
    uv run python -m scripts.ingest [--chunk-size 300 --chunk-size 1200]

Idempotent: unchanged chunks are not re-embedded, changed chunks are updated in place,
and chunks that no longer exist (deleted runbook, fewer chunks) are removed.
"""

import argparse
import json
import re
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import psycopg

from app.chunking import chunk_markdown, split_title
from app.db import get_connection
from app.documents import Document, delete_stale, existing_contents, upsert_documents
from app.embeddings import EmbeddingError, embed_documents

RUNBOOKS_DIR = Path("data/runbooks")
HISTORICAL_PATH = Path("data/historical_exceptions.jsonl")
DEFAULT_CHUNK_SIZES = (300, 1200)
HISTORICAL_STRATEGY = "whole"  # one exception message is already a small unit

EmbedFn = Callable[[Sequence[str]], list[list[float]]]


@dataclass
class IngestStats:
    total: int = 0
    embedded: int = 0
    unchanged: int = 0
    deleted: int = 0


def chunk_strategy_name(max_chars: int) -> str:
    return f"chars-{max_chars}"


def _field(markdown: str, name: str) -> str:
    match = re.search(rf"\*\*{name}:\*\*\s*(\w+)", markdown)
    if not match:
        raise ValueError(f"Runbook is missing the '{name}' line")
    return match.group(1)


def runbook_documents(runbooks_dir: Path, chunk_sizes: Sequence[int]) -> list[Document]:
    documents: list[Document] = []
    for path in sorted(runbooks_dir.glob("*.md")):
        markdown = path.read_text(encoding="utf-8")
        metadata = {
            "title": split_title(markdown)[0].removeprefix("# "),
            "category": _field(markdown, "Category"),
            "action": _field(markdown, "Recommended action"),
        }
        for size in chunk_sizes:
            for index, chunk in enumerate(chunk_markdown(markdown, size)):
                documents.append(
                    Document(path.name, "runbook", chunk_strategy_name(size), index, chunk, metadata)
                )
    return documents


def historical_documents(path: Path) -> list[Document]:
    documents: list[Document] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            content = f"{r['exception_type']}: {r['message']}" if r.get("exception_type") else r["message"]
            metadata = {k: r[k] for k in ("category", "action", "robot_name", "process_name", "exception_type")}
            documents.append(Document(r["id"], "historical", HISTORICAL_STRATEGY, 0, content, metadata))
    return documents


def ingest(
    conn: psycopg.Connection,
    documents: Sequence[Document],
    embed_fn: EmbedFn,
    batch_size: int = 32,
    log: Callable[[str], None] = lambda _: None,
) -> IngestStats:
    stats = IngestStats(total=len(documents))
    keys = [d.key for d in documents]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate (source, chunk_strategy, chunk_index) in input documents")

    existing = existing_contents(conn, {d.chunk_strategy for d in documents})
    pending = [d for d in documents if existing.get(d.key) != d.content]
    stats.unchanged = len(documents) - len(pending)

    for start in range(0, len(pending), batch_size):
        batch = pending[start:start + batch_size]
        upsert_documents(conn, batch, embed_fn([d.content for d in batch]))
        conn.commit()  # commit per batch: a failure later keeps the work already done
        stats.embedded += len(batch)
        log(f"  embedded {stats.embedded}/{len(pending)}")

    groups: dict[tuple[str, str], list] = {}
    for d in documents:
        groups.setdefault((d.doc_type, d.chunk_strategy), []).append(d.key)
    for (doc_type, strategy), group_keys in groups.items():
        stats.deleted += delete_stale(conn, doc_type, strategy, group_keys)
    conn.commit()
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--chunk-size", type=int, action="append", dest="chunk_sizes",
                        help=f"runbook chunk size in characters, repeatable (default: {DEFAULT_CHUNK_SIZES})")
    parser.add_argument("--batch-size", type=int, default=32)
    args = parser.parse_args(argv)
    chunk_sizes = args.chunk_sizes or list(DEFAULT_CHUNK_SIZES)

    documents = runbook_documents(RUNBOOKS_DIR, chunk_sizes) + historical_documents(HISTORICAL_PATH)
    start = time.perf_counter()
    try:
        with get_connection() as conn:
            stats = ingest(conn, documents, embed_documents, args.batch_size, log=print)
    except EmbeddingError as exc:
        print(f"Embedding failed: {exc}. Is Ollama running with the embedding model pulled?")
        return 1
    elapsed = time.perf_counter() - start

    print(f"Documents: {stats.total} | embedded: {stats.embedded} | unchanged: {stats.unchanged} "
          f"| deleted: {stats.deleted} | {elapsed:.1f} s")
    for size in chunk_sizes:
        n = sum(d.chunk_strategy == chunk_strategy_name(size) for d in documents)
        print(f"  runbooks {chunk_strategy_name(size)}: {n} chunks")
    print(f"  historical: {sum(d.doc_type == 'historical' for d in documents)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
