"""Hand-written tool-calling agent: the model decides which context to fetch, within step and time limits."""

import json
import time
from collections.abc import Callable
from typing import Any

from app.context import ContextDoc, ContextProvider
from app.llm import LLMClient, complete_structured
from app.prompts import PROMPTS, build_messages, format_context
from app.schemas import ExceptionIn, LLMTriageOutput
from app.triage import Proposal

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_runbooks",
            "description": "Search the L2 support runbooks by symptom. Returns the closest runbooks with their "
                           "category and recommended action.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Symptom or error text"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_robot_history",
            "description": "Past exceptions of the robot that raised this exception, each with the category and "
                           "action it was resolved with.",
            # No arguments: the robot comes from the request, so the model cannot query other robots
            # (and cannot get the argument name wrong, which llama3.2:3b did with "robot_id")
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

AGENT_INSTRUCTIONS = """
You can call tools before answering: search_runbooks to find the runbook that matches the symptom, and
get_robot_history to see how past exceptions of the same robot were resolved. Call only the tools you need.
When you have enough evidence, stop calling tools."""



class ToolLoopAgent:
    """Loop: ask the model, run the tools it requests, feed the results back; then ask for the final JSON."""

    name = "agent"

    def __init__(
        self, llm: LLMClient, context: ContextProvider, prompt_version: str, *,
        max_steps: int = 3, max_seconds: float = 120.0, runbooks_per_search: int = 3, history_limit: int = 5,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.llm = llm
        self.context = context
        self.prompt_version = prompt_version
        self.max_steps = max_steps
        self.max_seconds = max_seconds
        self.runbooks_per_search = runbooks_per_search
        self.history_limit = history_limit
        self._clock = clock

    def initial_messages(self, exc: ExceptionIn, masked_message: str) -> list[dict[str, Any]]:
        message = masked_message.replace("<exception>", "(exception)").replace("</exception>", "(/exception)")
        return [
            {"role": "system", "content": PROMPTS[self.prompt_version] + AGENT_INSTRUCTIONS},
            {"role": "user", "content": (
                f"Robot: {exc.robot_name}\nProcess: {exc.process_name}\n"
                f"Exception type: {exc.exception_type or '-'}\n<exception>\n{message}\n</exception>")},
        ]

    def run_tool(self, name: str, arguments: dict[str, Any], robot_name: str) -> list[ContextDoc]:
        if name == "search_runbooks":
            return self.context.similar(str(arguments.get("query", "")), runbooks=self.runbooks_per_search,
                                        historical=0)
        if name == "get_robot_history":
            return self.context.robot_history(robot_name, self.history_limit)
        raise KeyError(name)

    def propose(self, exc: ExceptionIn, masked_message: str) -> Proposal:
        messages = self.initial_messages(exc, masked_message)
        gathered: dict[str, ContextDoc] = {}
        steps: list[dict[str, Any]] = []
        deadline = self._clock() + self.max_seconds
        stop_reason = "model_finished"

        for _ in range(self.max_steps):
            if self._clock() >= deadline:
                stop_reason = "time_limit"
                break
            step_start = self._clock()
            reply = self.llm.chat(messages, tools=TOOLS)
            if not reply.tool_calls:
                break
            messages.append({"role": "assistant", "content": reply.content, "tool_calls": reply.tool_calls})
            for call in reply.tool_calls:
                fn = call.get("function", {})
                name, args = fn.get("name", ""), fn.get("arguments") or {}
                if isinstance(args, str):  # some models send the arguments as a JSON string
                    args = _parse_args(args)
                try:
                    found = self.run_tool(name, args, exc.robot_name)
                    # Documents already shown are not repeated: the conversation is re-sent on every call
                    new = [d for d in found if d.id not in gathered]
                    result = format_context(new) if new else "No new documents beyond those already shown."
                    gathered.update({d.id: d for d in new})
                    steps.append({"tool": name, "arguments": args, "result_ids": [d.id for d in found],
                                  "elapsed_ms": int((self._clock() - step_start) * 1000)})
                except KeyError:
                    result = f"Unknown tool {name!r}. Available: search_runbooks, get_robot_history."
                    steps.append({"tool": name, "arguments": args, "error": "unknown_tool"})
                messages.append({"role": "tool", "tool_name": name, "content": result})
        else:
            stop_reason = "step_limit"

        steps.append({"stop_reason": stop_reason})
        # The final answer is a fresh, compact structured call with the gathered context, not the whole
        # conversation: on a CPU-only model the full history made this call exceed the 90 s timeout
        docs = list(gathered.values())
        final_messages = build_messages(
            self.prompt_version, message=masked_message, robot_name=exc.robot_name,
            process_name=exc.process_name, exception_type=exc.exception_type, context=docs,
        )
        final = complete_structured(self.llm, final_messages, LLMTriageOutput)
        return Proposal(final.parsed, final.raw, docs, steps)


def _parse_args(raw: str) -> dict[str, Any]:
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}
