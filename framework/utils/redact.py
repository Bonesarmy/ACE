"""Remove credentials and tokens from text before it is written to evidence."""

from __future__ import annotations

import re

_PATTERNS = [
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+"), r"\1[REDACTED]"),
    (
        re.compile(r'("?(?:password|token|secret|authorization)"?\s*[:=]\s*"?)(?!Bearer\b|\[REDACTED)[^",&\s]+', re.I),
        r"\1[REDACTED]",
    ),
]


def redact(text: str) -> str:
    for pattern, repl in _PATTERNS:
        text = pattern.sub(repl, text)
    return text
