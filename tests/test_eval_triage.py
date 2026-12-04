from scripts import eval_triage
from scripts.eval_triage import metrics, p95, predict_rules, render

CASES = [
    {"id": "A", "message": "SAP returned 503", "expected_category": "system_down", "expected_action": "check_system_status"},
    {"id": "B", "message": "selector not found", "expected_category": "selector", "expected_action": "fix_selector"},
    {"id": "C", "message": "??", "expected_category": "unknown", "expected_action": None},
]


def _pred(category, action, human=False, latency=1000.0, error=None):
    return {"category": category, "action": action, "requires_human_approval": human,
            "latency_ms": latency, "error": error}


def test_metrics_count_auto_wrong_and_errors():
    preds = {
        "A": _pred("system_down", "check_system_status", latency=1000),
        "B": _pred("timeout", "retry", latency=3000),  # wrong and would run without a human
        "C": _pred(None, None, human=True, latency=2000, error="timeout"),
    }
    m = metrics(CASES, preds)
    assert m["category_accuracy"] == 1 / 3
    assert m["error_rate"] == 1 / 3
    assert (m["auto_wrong"], m["auto_n"]) == (1, 2)
    assert m["per_category"]["selector"] == (0, 1)
    assert m["confusion"][("unknown", "error")] == 1
    assert m["latency_mean_ms"] == 2000


def test_rules_use_the_default_action_of_the_category():
    pred = predict_rules({"message": "SAP returned 503 Service Unavailable"})
    assert (pred["category"], pred["action"]) == ("system_down", "check_system_status")
    assert predict_rules({"message": "something odd"})["requires_human_approval"] is True


def test_p95_handles_small_samples():
    assert p95([]) == 0.0
    assert p95([5.0]) == 5.0
    assert 90 <= p95([float(x) for x in range(1, 101)]) <= 100


def test_render_marks_preliminary_results():
    preds = {c["id"]: _pred(c["expected_category"], c["expected_action"]) for c in CASES}
    section = render({"rules": metrics(CASES, preds)}, n_total=3, n_reviewed=0, preliminary=True, model="m")
    assert section.startswith(eval_triage.START_MARK) and section.endswith(eval_triage.END_MARK)
    assert "PRELIMINARY" in section
    assert "| rules | 100% |" in section
