"""LLM client for Ollama: chat with optional JSON Schema output and tool calling."""

import json
import time
from dataclasses import dataclass, field
from typing import Any, Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.config import settings

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """The model could not be reached or did not return a valid answer. `raw` keeps the last reply."""

    def __init__(self, message: str, raw: str = ""):
        super().__init__(message)
        self.raw = raw


@dataclass
class ChatReply:
    content: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


class LLMClient(Protocol):
    model: str

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        schema: dict[str, Any] | None = None,
        tools: list[dict[str, Any]] | None = None,
    ) -> ChatReply: ...


class OllamaClient:
    def __init__(
        self,
        model: str | None = None,
        base_url: str | None = None,
        timeout_seconds: float | None = None,
        http: httpx.Client | None = None,
    ):
        self.model = model or settings.ollama_model
        self._url = f"{base_url or settings.ollama_url}/api/chat"
        self._timeout = timeout_seconds or settings.llm_timeout_seconds
        self._http = http or httpx.Client()

    def chat(self, messages, *, schema=None, tools=None) -> ChatReply:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            # Deterministic output: the same exception should get the same triage
            "options": {"temperature": 0},
        }
        if schema is not None:
            # Ollama constrains generation to this JSON Schema (structured outputs)
            body["format"] = schema
        if tools:
            body["tools"] = tools
        try:
            response = self._http.post(self._url, json=body, timeout=self._timeout)
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise LLMError(f"Ollama did not answer within {self._timeout} s") from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"Ollama request failed: {exc!r}") from exc
        message = response.json().get("message", {})
        return ChatReply(message.get("content", ""), message.get("tool_calls") or [])


@dataclass
class StructuredResult:
    parsed: BaseModel
    raw: str
    attempts: int
    latency_ms: int


def complete_structured(
    client: LLMClient, messages: list[dict[str, Any]], output_model: type[T], *, retries: int = 1
) -> StructuredResult:
    """Ask for JSON matching `output_model`; on invalid output, retry once with the error, then fail."""
    schema = output_model.model_json_schema()
    history = list(messages)
    raw = ""
    start = time.perf_counter()
    for attempt in range(1, retries + 2):
        raw = client.chat(history, schema=schema).content
        try:
            parsed = output_model.model_validate(json.loads(raw))
        except (json.JSONDecodeError, ValidationError) as exc:
            # Show the model its own answer and what was wrong with it
            history = [
                *messages,
                {"role": "assistant", "content": raw},
                {"role": "user", "content": f"That answer is invalid: {_short_error(exc)}. Reply again with valid JSON only."},
            ]
            continue
        latency_ms = int((time.perf_counter() - start) * 1000)
        return StructuredResult(parsed, raw, attempt, latency_ms)
    raise LLMError(f"Invalid structured output after {retries + 1} attempts", raw=raw)


def _short_error(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:5])
    return str(exc)[:200]
