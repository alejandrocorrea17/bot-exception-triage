"""The same tool-calling agent as app/agent.py, expressed as a LangGraph state graph.

Same LLM client, tools, prompts, limits and final structured call, so the evaluation compares only the
orchestration. Graph: model -> (tools -> model)* -> finalize.
"""

import time
from collections.abc import Callable
from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from app.agent import TOOLS, ToolLoopAgent, _parse_args
from app.context import ContextDoc, ContextProvider
from app.llm import LLMClient, complete_structured
from app.prompts import build_messages, format_context
from app.schemas import ExceptionIn, LLMTriageOutput
from app.triage import Proposal


class AgentState(TypedDict, total=False):
    exc: ExceptionIn
    masked_message: str
    messages: list[dict[str, Any]]
    pending: list[dict[str, Any]]  # tool calls requested in the last model reply
    gathered: dict[str, ContextDoc]
    steps: list[dict[str, Any]]
    rounds: int
    deadline: float
    stop_reason: str
    result: Any


class LangGraphAgent:
    name = "langgraph"

    def __init__(
        self, llm: LLMClient, context: ContextProvider, prompt_version: str, *,
        max_steps: int = 3, max_seconds: float = 120.0, clock: Callable[[], float] = time.monotonic,
    ):
        self.llm = llm
        self.prompt_version = prompt_version
        self.max_steps = max_steps
        self.max_seconds = max_seconds
        self._clock = clock
        # Reuse the hand-written agent's prompt and tool implementations
        self._tools = ToolLoopAgent(llm, context, prompt_version, max_steps=max_steps, max_seconds=max_seconds)
        self.graph = self._build()

    def _build(self):
        graph = StateGraph(AgentState)
        graph.add_node("model", self._model)
        graph.add_node("tools", self._run_tools)
        graph.add_node("finalize", self._finalize)
        graph.set_entry_point("model")
        graph.add_conditional_edges("model", lambda s: "tools" if s["pending"] else "finalize")
        graph.add_conditional_edges("tools", lambda s: "finalize" if s.get("stop_reason") else "model")
        graph.add_edge("finalize", END)
        return graph.compile()

    def _model(self, state: AgentState) -> AgentState:
        if self._clock() >= state["deadline"]:
            return {"pending": [], "stop_reason": "time_limit"}
        reply = self.llm.chat(state["messages"], tools=TOOLS)
        if not reply.tool_calls:
            return {"pending": [], "stop_reason": "model_finished"}
        assistant = {"role": "assistant", "content": reply.content, "tool_calls": reply.tool_calls}
        return {"pending": reply.tool_calls, "messages": [*state["messages"], assistant],
                "rounds": state["rounds"] + 1}

    def _run_tools(self, state: AgentState) -> AgentState:
        messages, gathered, steps = list(state["messages"]), dict(state["gathered"]), list(state["steps"])
        for call in state["pending"]:
            fn = call.get("function", {})
            name, args = fn.get("name", ""), fn.get("arguments") or {}
            if isinstance(args, str):
                args = _parse_args(args)
            start = self._clock()
            try:
                found = self._tools.run_tool(name, args, state["exc"].robot_name)
                new = [d for d in found if d.id not in gathered]
                result = format_context(new) if new else "No new documents beyond those already shown."
                gathered.update({d.id: d for d in new})
                steps.append({"tool": name, "arguments": args, "result_ids": [d.id for d in found],
                              "elapsed_ms": int((self._clock() - start) * 1000)})
            except KeyError:
                result = f"Unknown tool {name!r}. Available: search_runbooks, get_robot_history."
                steps.append({"tool": name, "arguments": args, "error": "unknown_tool"})
            messages.append({"role": "tool", "tool_name": name, "content": result})
        update: AgentState = {"messages": messages, "gathered": gathered, "steps": steps, "pending": []}
        if state["rounds"] >= self.max_steps:
            update["stop_reason"] = "step_limit"
        return update

    def _finalize(self, state: AgentState) -> AgentState:
        exc = state["exc"]
        docs = list(state["gathered"].values())
        messages = build_messages(
            self.prompt_version, message=state["masked_message"], robot_name=exc.robot_name,
            process_name=exc.process_name, exception_type=exc.exception_type, context=docs,
        )
        final = complete_structured(self.llm, messages, LLMTriageOutput)
        steps = [*state["steps"], {"stop_reason": state["stop_reason"]}]
        return {"result": Proposal(final.parsed, final.raw, docs, steps)}

    def propose(self, exc: ExceptionIn, masked_message: str) -> Proposal:
        state: AgentState = {
            "exc": exc, "masked_message": masked_message,
            "messages": self._tools.initial_messages(exc, masked_message),
            "pending": [], "gathered": {}, "steps": [], "rounds": 0,
            "deadline": self._clock() + self.max_seconds,
        }
        # recursion_limit is LangGraph's own guard against a graph that never reaches END
        final_state = self.graph.invoke(state, config={"recursion_limit": 2 * self.max_steps + 4})
        return final_state["result"]
