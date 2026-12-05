"""Builds a triage strategy by name; used by the API and by scripts/eval_triage.py."""

from app.agent import ToolLoopAgent
from app.config import settings
from app.context import ContextProvider
from app.llm import LLMClient
from app.triage import PipelineStrategy, TriageStrategy

STRATEGIES = ("pipeline", "agent", "langgraph")


def build_strategy(name: str, llm: LLMClient, context: ContextProvider, prompt_version: str) -> TriageStrategy:
    if name == "pipeline":
        return PipelineStrategy(llm, context, prompt_version)
    if name == "agent":
        return ToolLoopAgent(llm, context, prompt_version,
                             max_steps=settings.agent_max_steps, max_seconds=settings.agent_max_seconds)
    if name == "langgraph":
        # Imported lazily: the API runs without LangGraph installed when another strategy is configured
        from app.agent_langgraph import LangGraphAgent

        return LangGraphAgent(llm, context, prompt_version,
                              max_steps=settings.agent_max_steps, max_seconds=settings.agent_max_seconds)
    raise ValueError(f"Unknown strategy {name!r}; available: {STRATEGIES}")
