"""Mask sensitive data in exception messages before they reach the LLM or the triage log."""

import re
from dataclasses import dataclass, field

# Order matters: emails first, so a digit run inside an address is not masked twice
_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("email", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"), "<EMAIL>"),
    # Windows profile paths: keep the drive and the rest of the path, hide the user name
    ("user_path", re.compile(r"(?i)\b([a-z]:\\users\\)[^\\\s\"']+"), r"\1<USER>"),
    ("user_path", re.compile(r"(/home/|/Users/)[^/\s\"']+"), r"\1<USER>"),
    # IBAN: two letters, two check digits, 11 to 30 alphanumerics
    ("account_id", re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b"), "<ACCOUNT_ID>"),
]

# Account, card or document numbers: groups of 3+ digits joined by - or a space, 8+ digits in total.
# Shorter numbers (error codes, timeouts in ms, INV-2207) and dates (2026-10-06) stay readable.
_DIGIT_RUN = re.compile(r"(?<![\w.:-])\d{3,}(?:[ -]\d{3,})*(?![\w.:-])")
_MIN_ACCOUNT_DIGITS = 8


def _mask_account_numbers(text: str) -> tuple[str, int]:
    count = 0

    def replace(match: re.Match[str]) -> str:
        nonlocal count
        if sum(c.isdigit() for c in match.group()) < _MIN_ACCOUNT_DIGITS:
            return match.group()
        count += 1
        return "<ACCOUNT_ID>"

    return _DIGIT_RUN.sub(replace, text), count


@dataclass(frozen=True)
class MaskResult:
    text: str
    counts: dict[str, int] = field(default_factory=dict)


def mask(text: str) -> MaskResult:
    counts: dict[str, int] = {}
    for kind, pattern, replacement in _PATTERNS:
        text, n = pattern.subn(replacement, text)
        if n:
            counts[kind] = counts.get(kind, 0) + n
    text, n = _mask_account_numbers(text)
    if n:
        counts["account_id"] = counts.get("account_id", 0) + n
    return MaskResult(text, counts)
