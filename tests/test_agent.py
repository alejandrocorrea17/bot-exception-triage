import pytest

from app.agent import ToolLoopAgent
from app.agent_langgraph import LangGraphAgent
from app.llm import ChatReply
from app.schemas import ExceptionIn
from tests.fakes import FakeLLMClient
from tests.test_triage import GOOD, PAST, RUNBOOK

EXC = ExceptionIn(robot_name="BOT_INVOICES_01", process_name="InvoiceProcessing", exception_type=None,
                  message="SAP returned 503", severity="high", occurred_at="2026-12-04T10:00:00-05:00")


class RecordingContext:
    def __init__(self):
        self.calls = []

    def similar(self, text, *, runbooks, historical):
        self.calls.append(("similar", text, runbooks, historical))
        return [RUNBOOK]

    def robot_history(self, robot_name, limit):
        self.calls.append(("history", robot_name, limit))
        return [PAST]


# Both agents must behave the same: the evaluation compares only their orchestration
AGENTS = pytest.mark.parametrize("agent_cls", [ToolLoopAgent, LangGraphAgent], ids=["manual", "langgraph"])


def _call(tool, **arguments) -> dict:
    return {"function": {"name": tool, "arguments": arguments}}


@AGENTS
def test_runs_requested_tools_then_asks_for_final_json(agent_cls):
    llm = FakeLLMClient([
        ChatReply("", [_call("search_runbooks", query="503 service unavailable")]),
        ChatReply("", [_call("get_robot_history", robot_name="BOT_OTHER_99")]),
        ChatReply("I have enough evidence."),
        GOOD,
    ])
    context = RecordingContext()
    proposal = agent_cls(llm, context, "v2", max_steps=5).propose(EXC, EXC.message)

    assert proposal.output.category == "system_down"
    assert [d.id for d in proposal.context] == [RUNBOOK.id, PAST.id]
    # The history is always that of the robot in the request, whatever the model asks for
    assert context.calls == [("similar", "503 service unavailable", 3, 0), ("history", "BOT_INVOICES_01", 5)]
    assert [s.get("tool") for s in proposal.steps[:2]] == ["search_runbooks", "get_robot_history"]
    assert proposal.steps[-1] == {"stop_reason": "model_finished"}
    # Tool results go back to the model, and the final call uses the JSON Schema without tools
    tool_message = llm.calls[1]["messages"][-1]
    assert tool_message["role"] == "tool" and RUNBOOK.id in tool_message["content"]
    assert llm.calls[-1]["schema"] is not None and llm.calls[-1]["tools"] is None


@AGENTS
def test_stops_at_the_step_limit(agent_cls):
    looping = [ChatReply("", [_call("search_runbooks", query="again")]) for _ in range(2)]
    llm = FakeLLMClient([*looping, GOOD])
    proposal = agent_cls(llm, RecordingContext(), "v2", max_steps=2).propose(EXC, EXC.message)
    assert proposal.steps[-1] == {"stop_reason": "step_limit"}
    assert len(llm.calls) == 3  # two tool rounds and the final answer


@AGENTS
def test_stops_at_the_time_limit(agent_cls):
    # Each tool round takes 100 s of fake time; the second round would start past the 120 s budget
    now = {"t": 0.0}

    class SlowContext(RecordingContext):
        def similar(self, *args, **kwargs):
            now["t"] += 130
            return super().similar(*args, **kwargs)

    llm = FakeLLMClient([ChatReply("", [_call("search_runbooks", query="x")]), GOOD])
    agent = agent_cls(llm, SlowContext(), "v2", max_steps=5, max_seconds=120, clock=lambda: now["t"])
    proposal = agent.propose(EXC, EXC.message)
    assert proposal.steps[-1] == {"stop_reason": "time_limit"}
    assert len(llm.calls) == 2  # one tool round, then straight to the final answer


@AGENTS
def test_documents_already_shown_are_not_repeated(agent_cls):
    llm = FakeLLMClient([ChatReply("", [_call("search_runbooks", query="a")]),
                         ChatReply("", [_call("search_runbooks", query="b")]), ChatReply("done"), GOOD])
    proposal = agent_cls(llm, RecordingContext(), "v2").propose(EXC, EXC.message)
    assert "No new documents" in llm.calls[2]["messages"][-1]["content"]
    assert [d.id for d in proposal.context] == [RUNBOOK.id]


@AGENTS
def test_unknown_tool_is_reported_to_the_model_not_raised(agent_cls):
    llm = FakeLLMClient([ChatReply("", [_call("delete_queue", name="Invoices")]), ChatReply("ok"), GOOD])
    proposal = agent_cls(llm, RecordingContext(), "v2").propose(EXC, EXC.message)
    assert proposal.steps[0]["error"] == "unknown_tool"
    assert "Unknown tool" in llm.calls[1]["messages"][-1]["content"]


@AGENTS
def test_string_arguments_are_parsed(agent_cls):
    llm = FakeLLMClient([ChatReply("", [{"function": {"name": "search_runbooks", "arguments": '{"query": "q"}'}}]),
                         ChatReply("done"), GOOD])
    context = RecordingContext()
    agent_cls(llm, context, "v2").propose(EXC, EXC.message)
    assert context.calls[0][1] == "q"


@pytest.mark.parametrize("name", ["pipeline", "agent", "langgraph"])
def test_strategies_are_built_by_name(name):
    from app.strategies import build_strategy

    assert build_strategy(name, FakeLLMClient([]), RecordingContext(), "v2").name == name
