import json
import re
from pathlib import Path

import pytest

from scripts.generate_dataset import CATEGORY_ACTIONS, generate

EVAL_PATH = Path("data/eval_cases.jsonl")
FIELDS = {
    "id", "message", "robot_name", "process_name",
    "expected_category", "expected_action", "reviewed", "notes",
}
NGRAM = 5


@pytest.fixture(scope="module")
def cases() -> list[dict]:
    with EVAL_PATH.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _ngrams(text: str, n: int) -> set[tuple[str, ...]]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def test_schema(cases):
    assert len(cases) == 50
    assert len({c["id"] for c in cases}) == len(cases)
    for c in cases:
        assert set(c) == FIELDS, c["id"]
        assert isinstance(c["reviewed"], bool)
        assert c["message"].strip()
        if c["expected_category"] == "unknown":
            assert c["expected_action"] is None, c["id"]
        else:
            assert c["expected_category"] in CATEGORY_ACTIONS, c["id"]
            assert c["expected_action"] in CATEGORY_ACTIONS.values(), c["id"]


def test_every_category_is_covered(cases):
    assert set(CATEGORY_ACTIONS) <= {c["expected_category"] for c in cases}


def test_wording_differs_from_generator_templates(cases):
    # Evaluating on near-copies of the indexed data would measure memorization, not triage
    historical = set().union(*(_ngrams(r["message"], NGRAM) for r in generate(200, 42)))
    overlapping = [c["id"] for c in cases if _ngrams(c["message"], NGRAM) & historical]
    assert overlapping == []
