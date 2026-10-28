"""Remove credentials and tokens from text before it is written to evidence."""

from __future__ import annotations

import json
import os
import re
import zipfile
from pathlib import Path
from urllib.parse import quote, quote_plus

MASK = "[REDACTED]"
IMAGE_SUFFIXES = (".jpeg", ".jpg", ".png")
# Env vars whose literal values must never reach evidence, traces or reports.
SECRET_ENV_VARS = ("STANDARD_PASSWORD", "ADMIN_PASSWORD")

_PATTERNS = [
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+"), r"\1[REDACTED]"),
    (
        re.compile(r'("?(?:password|token|secret|authorization)"?\s*[:=]\s*"?)(?!Bearer\b|\[REDACTED)[^",&\s]+', re.I),
        r"\1[REDACTED]",
    ),
]


def form_urlencode(value: str) -> str:
    """WHATWG application/x-www-form-urlencoded, i.e. what a browser POSTs for a <form>.

    Differs from quote/quote_plus: '*' stays literal, '~' becomes %7E, space becomes '+'."""
    return quote_plus(value, safe="*").replace("~", "%7E")


def secret_values() -> list[str]:
    """Configured secrets plus their JSON-escaped and URL/form-encoded forms, longest first."""
    forms: set[str] = set()
    for var in SECRET_ENV_VARS:
        value = os.getenv(var)
        if value:
            forms |= {
                value,
                json.dumps(value)[1:-1],
                json.dumps(value, ensure_ascii=False)[1:-1],
                quote(value, safe=""),
                quote_plus(value),
                form_urlencode(value),  # browser form posts (trace resources, network log)
                quote(value, safe="!'()*"),  # JavaScript encodeURIComponent
            }
    return sorted(forms, key=len, reverse=True)


def mask_secrets(text: str) -> str:
    """Mask only the configured secret values (any encoding); leaves other text untouched."""
    for value in secret_values():
        text = text.replace(value, MASK)
    return text


def redact(text: str) -> str:
    text = mask_secrets(text)
    for pattern, repl in _PATTERNS:
        text = pattern.sub(repl, text)
    return text


def _mask_bytes(data: bytes, values: list[bytes]) -> bytes:
    for v in values:
        data = data.replace(v, MASK.encode())
    return data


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
        if not info.filename.endswith(IMAGE_SUFFIXES):
            masked = _mask_bytes(data, values)
            changed |= masked != data
            data = masked
        scrubbed.append((info, data))
    if changed:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zout:
            for info, data in scrubbed:
                zout.writestr(info, data)
    return changed


def scrub_traces(root: Path) -> int:
    """Scrub every trace under root; returns how many were rewritten."""
    return sum(scrub_trace(p) for p in root.rglob("*.zip")) if root.exists() else 0


def scrub_text_files(root: Path) -> int:
    """Mask configured secrets in every non-image file under root (e.g. allure-results); returns files changed."""
    values = [v.encode() for v in secret_values()]
    if not values or not root.exists():
        return 0
    changed = 0
    for path in root.rglob("*"):
        if path.is_file() and not path.name.endswith(IMAGE_SUFFIXES):
            data = path.read_bytes()
            if (masked := _mask_bytes(data, values)) != data:
                path.write_bytes(masked)
                changed += 1
    return changed
