"""Test doubles shared by the test modules."""

import json
from typing import Any

from app.llm import ChatReply


class FakeLLMClient:
    """Returns scripted replies in order and records every request."""

    model = "fake-llm"

    def __init__(self, replies: list[ChatReply | dict | str]):
        self._replies = list(replies)
        self.calls: list[dict[str, Any]] = []

    def chat(self, messages, *, schema=None, tools=None) -> ChatReply:
        self.calls.append({"messages": list(messages), "schema": schema, "tools": tools})
        if not self._replies:
            raise AssertionError("FakeLLMClient ran out of scripted replies")
        reply = self._replies.pop(0)
        if isinstance(reply, ChatReply):
            return reply
        return ChatReply(reply if isinstance(reply, str) else json.dumps(reply))
