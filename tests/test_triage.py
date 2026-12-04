import uuid

import pytest
from fastapi.testclient import TestClient

from app.context import ContextDoc
from app.main import app, get_context, get_llm
from app.schemas import LLMTriageOutput
from app.triage import apply_safety_rules
from tests.fakes import FakeLLMClient

RUNBOOK = ContextDoc("system-down-http-5xx.md", "runbook", "# HTTP 5xx", "system_down", "check_system_status", 0.8)
PAST = ContextDoc("HIST-0007", "historical", "SAP returned 503", "system_down", "check_system_status", 0.7)

EXCEPTION = {
    "robot_name": "BOT_INVOICES_01",
    "process_name": "InvoiceProcessing",
    "exception_type": "HttpRequestException",
    "message": "SAP returned 503 Service Unavailable while posting invoice for ana.gomez@contoso.com",
    "severity": "high",
    "occurred_at": "2026-12-04T10:00:00-05:00",
}

GOOD = {
    "category": "system_down",
    "probable_cause": "SAP is unavailable",
    "action": "check_system_status",
    "confidence": 0.9,
    "sources": ["system-down-http-5xx.md", "HIST-0007"],
}


class FakeContext:
    def __init__(self, docs=(RUNBOOK, PAST)):
        self.docs = list(docs)
        self.queries: list[str] = []

    def similar(self, text, *, runbooks, historical):
        self.queries.append(text)
        return self.docs

    def robot_history(self, robot_name, limit):
        return []


@pytest.fixture
def setup():
    """Client with a scripted LLM and a fixed context; returns (client, set_replies, fakes)."""
    state = {"llm": FakeLLMClient([]), "context": FakeContext()}
    app.dependency_overrides[get_llm] = lambda: state["llm"]
    app.dependency_overrides[get_context] = lambda: state["context"]

    def script(*replies):
        state["llm"] = FakeLLMClient(list(replies))
        return state["llm"]

    yield TestClient(app), script, state
    app.dependency_overrides.clear()


def _key() -> dict:
    return {"Idempotency-Key": f"test-{uuid.uuid4()}"}


# --- Safety rules in code ---------------------------------------------------------------------------


def _output(**overrides) -> LLMTriageOutput:
    return LLMTriageOutput(**{**GOOD, **overrides})


def test_confident_known_action_needs_no_approval():
    safe = apply_safety_rules(_output(), [RUNBOOK, PAST], threshold=0.7)
    assert not safe.requires_human_approval
    assert safe.approval_reasons == []


def test_low_confidence_forces_human_approval():
    safe = apply_safety_rules(_output(confidence=0.4), [RUNBOOK], threshold=0.7)
    assert safe.requires_human_approval
    assert "below threshold" in safe.approval_reasons[0]


def test_unknown_category_drops_the_action():
    safe = apply_safety_rules(_output(category="unknown", action="retry"), [RUNBOOK], threshold=0.7)
    assert safe.output.action is None
    assert safe.requires_human_approval


def test_known_category_without_action_needs_approval():
    safe = apply_safety_rules(_output(action=None), [RUNBOOK], threshold=0.7)
    assert safe.approval_reasons == ["no action proposed"]


def test_credential_reset_always_needs_approval():
    safe = apply_safety_rules(_output(category="credentials", action="reset_credentials", confidence=1.0),
                              [RUNBOOK], threshold=0.7)
    assert safe.requires_human_approval


def test_invented_sources_are_dropped():
    safe = apply_safety_rules(_output(sources=["HIST-0007", "SAP status page", "HIST-0007"]),
                              [RUNBOOK, PAST], threshold=0.7)
    assert safe.output.sources == ["HIST-0007"]


def test_actions_outside_the_closed_list_are_rejected_by_the_schema():
    with pytest.raises(ValueError):
        _output(action="delete_queue")


# --- POST /triage -----------------------------------------------------------------------------------


def test_triage_returns_and_stores_the_decision(setup):
    client, script, state = setup
    llm = script(GOOD)
    r = client.post("/triage", json=EXCEPTION, headers=_key())
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["category"] == "system_down"
    assert body["action"] == "check_system_status"
    assert body["requires_human_approval"] is False
    assert body["model"] == "fake-llm"
    assert body["strategy"] == "pipeline"
    assert client.get(f"/triage/{body['triage_id']}").json()["category"] == "system_down"
    assert client.get(f"/exceptions/{body['exception_id']}").status_code == 200
    # Masking happens before retrieval and before the LLM
    prompt = llm.calls[0]["messages"][-1]["content"]
    assert "ana.gomez@contoso.com" not in prompt
    assert "<EMAIL>" in prompt
    assert "ana.gomez" not in state["context"].queries[0]


def test_same_idempotency_key_replays_without_calling_the_llm(setup):
    client, script, _ = setup
    llm = script(GOOD)
    headers = _key()
    first = client.post("/triage", json=EXCEPTION, headers=headers)
    second = client.post("/triage", json=EXCEPTION, headers=headers)
    assert (first.status_code, second.status_code) == (201, 200)
    assert second.json()["triage_id"] == first.json()["triage_id"]
    assert second.json()["replayed"] is True
    assert len(llm.calls) == 1


def test_same_key_with_another_body_is_rejected(setup):
    client, script, _ = setup
    script(GOOD)
    headers = _key()
    assert client.post("/triage", json=EXCEPTION, headers=headers).status_code == 201
    other = {**EXCEPTION, "message": "something else"}
    assert client.post("/triage", json=other, headers=headers).status_code == 422


def test_invalid_llm_output_twice_returns_502(setup):
    client, script, _ = setup
    llm = script({**GOOD, "action": "format_disk"}, "not json")
    r = client.post("/triage", json=EXCEPTION, headers=_key())
    assert r.status_code == 502
    assert len(llm.calls) == 2  # one retry, then a controlled error


def test_triage_works_without_idempotency_key(setup):
    client, script, _ = setup
    script(GOOD, GOOD)
    first = client.post("/triage", json=EXCEPTION)
    second = client.post("/triage", json=EXCEPTION)
    assert first.status_code == second.status_code == 201
    assert first.json()["triage_id"] != second.json()["triage_id"]


# --- POST /triage/{id}/feedback ---------------------------------------------------------------------


def _triaged(client, script) -> int:
    script({**GOOD, "confidence": 0.5})
    return client.post("/triage", json=EXCEPTION, headers=_key()).json()["triage_id"]


def test_approval_without_corrections_keeps_the_proposal(setup):
    client, script, _ = setup
    triage_id = _triaged(client, script)
    r = client.post(f"/triage/{triage_id}/feedback", json={"approved": True, "reviewer": "acorrea"})
    assert r.status_code == 200, r.text
    human = r.json()["human_decision"]
    assert (human["final_category"], human["final_action"]) == ("system_down", "check_system_status")


def test_rejection_with_correction_is_stored(setup):
    client, script, _ = setup
    triage_id = _triaged(client, script)
    payload = {"approved": False, "final_category": "robot_infrastructure", "final_action": "restart_session",
               "reviewer": "acorrea", "comment": "Only this VM failed"}
    human = client.post(f"/triage/{triage_id}/feedback", json=payload).json()["human_decision"]
    assert human["final_action"] == "restart_session"
    assert human["comment"] == "Only this VM failed"


def test_feedback_twice_conflicts_and_unknown_id_is_404(setup):
    client, script, _ = setup
    triage_id = _triaged(client, script)
    payload = {"approved": True, "reviewer": "acorrea"}
    assert client.post(f"/triage/{triage_id}/feedback", json=payload).status_code == 200
    assert client.post(f"/triage/{triage_id}/feedback", json=payload).status_code == 409
    assert client.post("/triage/999999999/feedback", json=payload).status_code == 404
