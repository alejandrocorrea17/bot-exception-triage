import json

import pytest

from scripts.generate_dataset import CATEGORY_ACTIONS, generate, write_jsonl


def test_same_seed_gives_identical_records():
    assert generate(200, 42) == generate(200, 42)


def test_different_seed_gives_different_records():
    assert generate(200, 42) != generate(200, 7)


def test_count_and_balanced_categories():
    records = generate(200, 42)
    assert len(records) == 200
    counts = {c: sum(r["category"] == c for r in records) for c in CATEGORY_ACTIONS}
    # Every category is present and counts differ by at most one
    assert set(counts) == set(CATEGORY_ACTIONS)
    assert max(counts.values()) - min(counts.values()) <= 1


def test_each_record_has_matching_action_and_unique_id():
    records = generate(200, 42)
    assert len({r["id"] for r in records}) == len(records)
    for r in records:
        assert r["action"] == CATEGORY_ACTIONS[r["category"]]
        assert r["message"].strip()
        assert r["severity"] in {"low", "medium", "high"}


def test_too_small_count_is_rejected():
    with pytest.raises(ValueError):
        generate(3, 42)


def test_written_file_is_byte_identical(tmp_path):
    first, second = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    write_jsonl(generate(50, 42), first)
    write_jsonl(generate(50, 42), second)
    assert first.read_bytes() == second.read_bytes()
    lines = first.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 50
    assert all(json.loads(line)["id"].startswith("HIST-") for line in lines)
