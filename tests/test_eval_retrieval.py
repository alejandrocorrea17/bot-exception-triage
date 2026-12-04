import pytest

import scripts.eval_retrieval as ev


def test_first_relevant_rank():
    assert ev.first_relevant_rank(["a", "b", "c"], {"c"}) == 3
    assert ev.first_relevant_rank(["a", "b"], {"z"}) is None


def test_random_recall():
    assert ev.random_recall(16, 16, 3) == pytest.approx(1.0)
    assert ev.random_recall(16, 1, 1) == pytest.approx(1 / 16)
    # 2 relevant among 16, pick 3: 1 - C(14,3)/C(16,3) = 1 - 364/560
    assert ev.random_recall(16, 2, 3) == pytest.approx(1 - 364 / 560)


def test_write_section_replaces_only_its_block(tmp_path, monkeypatch):
    path = tmp_path / "results.md"
    path.write_text(f"# Results\n\nintro\n\n{ev.START_MARK}\nold\n{ev.END_MARK}\n\n## Triage\nkeep\n", encoding="utf-8")
    monkeypatch.setattr(ev, "RESULTS_PATH", path)

    ev.write_section(f"{ev.START_MARK}\nnew\n{ev.END_MARK}")

    text = path.read_text(encoding="utf-8")
    assert "new" in text and "old" not in text
    assert text.startswith("# Results\n\nintro") and text.endswith("## Triage\nkeep\n")
