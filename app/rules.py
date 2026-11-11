import re
from typing import Literal

# Literal: the type only accepts these exact values; editors and type checkers enforce it
Category = Literal[
    "selector", "timeout", "credentials", "business_data", "system_down", "robot_infrastructure", "unknown"
]

# List of (category, keywords). Order matters: the first match wins
_RULES: list[tuple[Category, tuple[str, ...]]] = [
    ("credentials", ("password", "credential", "credentials", "login failed", "unauthorized", "401", "account locked")),
    # Problems on the robot's own machine or its link to Orchestrator, not in the target application
    ("robot_infrastructure", (
        "executor", "logon session", "interactive session", "rdp", "heartbeat",
        "disconnected from orchestrator", "robot license", "disk space", "not enough space",
        "out of memory", "outofmemoryexception",
    )),
    ("system_down", ("503", "service unavailable", "connection refused", "host unreachable", "no route to host")),
    ("timeout", ("timeout", "timed out", "took too long")),
    ("selector", ("selector", "ui element", "element not found")),
    ("business_data", ("invalid", "mandatory", "duplicate", "not valid", "format")),
]


def guess_category(message: str) -> Category:
    """Classify an exception by keywords. This is the baseline the LLM is measured against."""
    text = message.lower()  # case-insensitive comparison
    for category, keywords in _RULES:
       # \b requires a whole word: 401 matches "error 401" but not "BOT_401"
        if any(re.search(r"\b" + re.escape(keyword) + r"\b", text) for keyword in keywords):
            return category
    return "unknown"