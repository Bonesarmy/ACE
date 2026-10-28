"""Remove credentials and tokens from text before it is written to evidence."""

from __future__ import annotations

import json
import os
import re
import zipfile
from pathlib import Path
from urllib.parse import quote, quote_plus

MASK = "[REDACTED]"
# Env vars whose literal values must never reach evidence, traces or reports.
SECRET_ENV_VARS = ("STANDARD_PASSWORD", "ADMIN_PASSWORD")

_PATTERNS = [
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+"), r"\1[REDACTED]"),
    (
        re.compile(r'("?(?:password|token|secret|authorization)"?\s*[:=]\s*"?)(?!Bearer\b|\[REDACTED)[^",&\s]+', re.I),
        r"\1[REDACTED]",
    ),
]


def secret_values() -> list[str]:
    """Configured secrets plus their JSON-escaped and URL-encoded forms, longest first."""
    forms: set[str] = set()
    for var in SECRET_ENV_VARS:
        value = os.getenv(var)
        if value:
            forms |= {value, json.dumps(value)[1:-1], quote(value, safe=""), quote_plus(value)}
    return sorted(forms, key=len, reverse=True)


def redact(text: str) -> str:
    for value in secret_values():
        text = text.replace(value, MASK)
    for pattern, repl in _PATTERNS:
        text = pattern.sub(repl, text)
    return text


def scrub_trace(path: Path) -> bool:
    """Rewrite a Playwright trace zip with configured secrets masked (fill values, form posts).

    Images are left untouched. Returns True when the archive was rewritten."""
    values = [v.encode() for v in secret_values()]
    if not values:
        return False
    with zipfile.ZipFile(path) as zin:
        entries = [(info, zin.read(info)) for info in zin.infolist()]
    changed = False
    scrubbed = []
    for info, data in entries:
        if not info.filename.endswith((".jpeg", ".jpg", ".png")):
            for v in values:
                if v in data:
                    data = data.replace(v, MASK.encode())
                    changed = True
        scrubbed.append((info, data))
    if changed:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zout:
            for info, data in scrubbed:
                zout.writestr(info, data)
    return changed


def scrub_traces(root: Path) -> int:
    """Scrub every trace under root; returns how many were rewritten."""
    return sum(scrub_trace(p) for p in root.rglob("*.zip")) if root.exists() else 0
