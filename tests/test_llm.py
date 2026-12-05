import json

import httpx
import pytest
from pydantic import BaseModel, Field

from app.llm import LLMError, OllamaClient, complete_structured
from tests.fakes import FakeLLMClient


class Answer(BaseModel):
    label: str
    score: float = Field(ge=0, le=1)


MESSAGES = [{"role": "user", "content": "classify"}]


def test_valid_answer_on_first_attempt():
    fake = FakeLLMClient([{"label": "a", "score": 0.9}])
    result = complete_structured(fake, MESSAGES, Answer)
    assert result.parsed == Answer(label="a", score=0.9)
    assert result.attempts == 1
    # The JSON Schema is sent to the model
    assert fake.calls[0]["schema"]["properties"]["score"]["maximum"] == 1


def test_retries_once_with_the_validation_error():
    fake = FakeLLMClient(["not json", {"label": "a", "score": 0.5}])
    result = complete_structured(fake, MESSAGES, Answer)
    assert result.attempts == 2
    retry_messages = fake.calls[1]["messages"]
    assert retry_messages[-2] == {"role": "assistant", "content": "not json"}
    assert "invalid" in retry_messages[-1]["content"]


def test_fails_after_the_retry_keeping_the_raw_reply():
    fake = FakeLLMClient([{"label": "a", "score": 3}, {"label": "a", "score": 2}])
    with pytest.raises(LLMError) as err:
        complete_structured(fake, MESSAGES, Answer)
    assert json.loads(err.value.raw)["score"] == 2
    assert len(fake.calls) == 2


def _client(handler) -> OllamaClient:
    return OllamaClient(model="m", base_url="http://ollama", timeout_seconds=5,
                        http=httpx.Client(transport=httpx.MockTransport(handler)))


def test_ollama_client_sends_format_and_parses_tool_calls():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": "", "tool_calls": [
            {"function": {"name": "search_runbooks", "arguments": {"query": "x"}}}]}})

    reply = _client(handler).chat(MESSAGES, schema={"type": "object"}, tools=[{"type": "function"}])
    assert seen["format"] == {"type": "object"}
    assert seen["options"]["temperature"] == 0
    assert seen["stream"] is False
    assert reply.tool_calls[0]["function"]["name"] == "search_runbooks"


def test_ollama_client_wraps_timeouts_and_http_errors():
    def timeout(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(LLMError, match="within 5"):
        _client(timeout).chat(MESSAGES)
    with pytest.raises(LLMError, match="failed"):
        _client(lambda r: httpx.Response(500)).chat(MESSAGES)
