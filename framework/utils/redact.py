"""Remove credentials and tokens from text before it is written to evidence.

What is masked (README "Reporting and evidence" lists the same rules):
- configured secrets (SECRET_ENV_VARS) that are safe to mask, in raw, JSON-escaped and URL/form-encoded forms;
- tokens registered at runtime (register_secret), e.g. API tokens obtained by fixtures;
- in Playwright traces, by header/field and regardless of the value: Authorization/Proxy-Authorization
  credentials, Cookie and Set-Cookie values, cookie arrays, sensitive form/JSON fields (password, token, ...)
  in request and response bodies, and fill/type values equal to a configured secret (even an unsafe one).
  Values found that way (>= MIN_TOKEN_LENGTH) are then masked wherever else they occur in the trace.

A configured secret shorter than MIN_SECRET_LENGTH, or a common word, is NOT substring-masked: replacing
e.g. "true" or "id" everywhere would corrupt Allure and trace JSON and hide unrelated text. unsafe_secrets()
names such variables so the run can warn about them.
"""

from __future__ import annotations

import json
import os
import re
import zipfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote, quote_plus

MASK = "[REDACTED]"
IMAGE_SUFFIXES = (".jpeg", ".jpg", ".png")
# Env vars whose literal values must never reach evidence, traces or reports.
SECRET_ENV_VARS = ("STANDARD_PASSWORD", "ADMIN_PASSWORD")
# A configured secret shorter than this is not substring-masked (it would match unrelated text).
MIN_SECRET_LENGTH = 8
# Values discovered at runtime (tokens, cookie values) are masked everywhere only from this length on.
MIN_TOKEN_LENGTH = 16
# Common words / well-known passwords: never substring-masked even when long enough (case-insensitive).
COMMON_WORDS = frozenset(
    {
        "true", "false", "null", "none", "undefined", "nan", "id", "name", "type", "value", "string",
        "object", "number", "boolean", "function", "document", "window", "error", "success", "status",
        "message", "password", "passw0rd", "password1", "username", "user", "admin", "administrator",
        "login", "logout", "secret", "token", "session", "cookie", "bearer", "redacted", "default",
        "changeme", "letmein", "welcome", "qwerty", "qwertyui", "12345678", "123456789", "1234567890",
        "abcdefgh", "abcd1234", "iloveyou", "sunshine", "football", "baseball", "princess", "superman",
        "trustno1", "anonymous", "localhost", "chromium", "firefox", "webkit", "playwright", "standard_user",
        "admin_user",
    }
)  # fmt: skip
SENSITIVE_HEADERS = frozenset(
    {"authorization", "proxy-authorization", "cookie", "set-cookie", "x-api-key", "x-auth-token", "api-key"}
)
# JSON keys / form fields whose value is a credential (access_token, csrf_token, client_secret, ...).
SENSITIVE_KEY = re.compile(
    r"^(?:.*[_\-.])?(?:password|passwd|pwd|passphrase|secret|token|apikey|api[_\-]key|session|session[_\-]?id"
    r"|credentials?)$",
    re.I,
)
# Trace actions whose typed text is recorded verbatim in params.value / params.text.
TYPING_METHODS = frozenset({"fill", "type", "pressSequentially", "insertText"})

_PATTERNS = [
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+"), r"\1[REDACTED]"),
    (
        re.compile(r'("?(?:password|token|secret|authorization)"?\s*[:=]\s*"?)(?!Bearer\b|\[REDACTED)[^",&\s]+', re.I),
        r"\1[REDACTED]",
    ),
]
_RUNTIME_SECRETS: set[str] = set()


def form_urlencode(value: str) -> str:
    """WHATWG application/x-www-form-urlencoded, i.e. what a browser POSTs for a <form>.

    Differs from quote/quote_plus: '*' stays literal, '~' becomes %7E, space becomes '+'."""
    return quote_plus(value, safe="*").replace("~", "%7E")


def _encoded_forms(value: str) -> set[str]:
    return {
        value,
        json.dumps(value)[1:-1],
        json.dumps(value, ensure_ascii=False)[1:-1],
        quote(value, safe=""),
        quote_plus(value),
        form_urlencode(value),  # browser form posts (trace resources, network log)
        quote(value, safe="!'()*"),  # JavaScript encodeURIComponent
    }


def unsafe_reason(value: str) -> str | None:
    """Why a configured secret cannot be substring-masked safely, or None when it can."""
    if len(value) < MIN_SECRET_LENGTH:
        return f"shorter than {MIN_SECRET_LENGTH} characters"
    if value.lower() in COMMON_WORDS:
        return "a common word"
    if len(set(value)) == 1:
        return "a single repeated character"
    return None


def configured_secrets() -> dict[str, str]:
    """Configured secret env var -> value (non-empty only), safe or not."""
    return {var: value for var in SECRET_ENV_VARS if (value := os.getenv(var))}


def unsafe_secret_reasons() -> dict[str, str]:
    """Configured secret env var -> why it cannot be masked safely. Never contains the value."""
    return {var: why for var, value in configured_secrets().items() if (why := unsafe_reason(value))}


def unsafe_secrets() -> list[str]:
    """One warning per configured secret that is not substring-masked. Never contains the value."""
    return [
        f"{var} is {why}; it cannot be masked safely and is NOT masked in free text (failure messages, "
        f"captured output, skip/xfail reasons, Allure, trace text). Use at least {MIN_SECRET_LENGTH} characters "
        "that are not a common word."
        for var, why in unsafe_secret_reasons().items()
    ]


def register_secret(value: str | None) -> None:
    """Mask a value obtained during the run (API token, session cookie) in reports of this process.

    xdist workers also hand their values to the controller (runtime_secrets()), which scrubs allure-results
    and traces at the end of the session."""
    if value and len(value) >= MIN_TOKEN_LENGTH:
        _RUNTIME_SECRETS.add(value)


def runtime_secrets() -> list[str]:
    """Values registered with register_secret() in this process."""
    return sorted(_RUNTIME_SECRETS)


def secret_values(extra: Iterable[str] = ()) -> list[str]:
    """Safe configured secrets, runtime secrets and extra values, in every encoding, longest first."""
    forms: set[str] = set()
    for value in configured_secrets().values():
        if unsafe_reason(value) is None:
            forms |= _encoded_forms(value)
    for value in (*_RUNTIME_SECRETS, *extra):
        if len(value) >= MIN_TOKEN_LENGTH:
            forms |= _encoded_forms(value)
    return sorted(forms, key=len, reverse=True)


def _replace_all(text: str, values: list[str]) -> str:
    for value in values:
        text = text.replace(value, MASK)
    return text


def mask_secrets(text: str) -> str:
    """Mask only the configured/registered secret values (any encoding); leaves other text untouched."""
    return _replace_all(text, secret_values())


def redact(text: str) -> str:
    text = mask_secrets(text)
    for pattern, repl in _PATTERNS:
        text = pattern.sub(repl, text)
    return text


def _mask_bytes(data: bytes, values: list[bytes]) -> bytes:
    for v in values:
        data = data.replace(v, MASK.encode())
    return data


# --- structure-preserving masking -------------------------------------------------------------------


def _map_strings(obj: Any, fn: Callable[[str], str]) -> Any:
    if isinstance(obj, str):
        return fn(obj)
    if isinstance(obj, list):
        return [_map_strings(v, fn) for v in obj]
    if isinstance(obj, dict):
        return {k: _map_strings(v, fn) for k, v in obj.items()}
    return obj


def _mask_sensitive_keys(obj: Any) -> Any:
    """Mask scalar values of sensitive JSON keys (password, *_token, ...); keys and structure stay."""
    if isinstance(obj, list):
        return [_mask_sensitive_keys(v) for v in obj]
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            scalar = isinstance(v, (str, int, float)) and not isinstance(v, bool) and v != ""
            out[k] = MASK if scalar and isinstance(k, str) and SENSITIVE_KEY.match(k) else _mask_sensitive_keys(v)
        return out
    return obj


def _collect_sensitive_keys(obj: Any, found: set[str]) -> None:
    if isinstance(obj, list):
        for v in obj:
            _collect_sensitive_keys(v, found)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str) and SENSITIVE_KEY.match(k) and isinstance(v, str):
                found.add(v)
            else:
                _collect_sensitive_keys(v, found)


_FORM_FIELD = re.compile(r"(^|[&?])([^=&?#]+)=([^&#]*)")


def _mask_form(text: str) -> str:
    """Mask sensitive fields of a form body or URL query string (name=value&...)."""

    def repl(m: re.Match[str]) -> str:
        return f"{m.group(1)}{m.group(2)}={MASK}" if SENSITIVE_KEY.match(m.group(2)) and m.group(3) else m.group(0)

    return _FORM_FIELD.sub(repl, text)


def _cookie_pair_value(pair: str) -> str | None:
    _, eq, value = pair.partition("=")
    return value.strip() if eq else None


def _mask_cookie_pair(pair: str) -> str:
    name, eq, value = pair.partition("=")
    return f"{name}={MASK}" if eq and value.strip() else pair


def mask_header_value(name: str, value: str) -> str:
    """Header-aware masking: keeps the auth scheme, cookie names and Set-Cookie attributes."""
    lower = name.lower()
    if lower in ("authorization", "proxy-authorization"):
        scheme, sep, cred = value.partition(" ")
        return f"{scheme} {MASK}" if sep and cred.strip() else MASK
    if lower == "cookie":
        return ";".join(_mask_cookie_pair(p) for p in value.split(";"))
    if lower == "set-cookie":  # several cookies may be joined with newlines
        lines = []
        for line in value.split("\n"):
            first, sep, attrs = line.partition(";")
            lines.append(_mask_cookie_pair(first) + sep + attrs)
        return "\n".join(lines)
    return MASK


def _header_secrets(name: str, value: str) -> list[str]:
    lower = name.lower()
    if lower in ("authorization", "proxy-authorization"):
        _, sep, cred = value.partition(" ")
        return [cred.strip() if sep else value]
    if lower == "cookie":
        return [v for p in value.split(";") if (v := _cookie_pair_value(p))]
    if lower == "set-cookie":
        return [v for line in value.split("\n") if (v := _cookie_pair_value(line.partition(";")[0]))]
    return [value]


def _parse_json(text: str) -> tuple[bool, Any]:
    if not text.lstrip().startswith(("{", "[")):
        return False, None
    try:
        return True, json.loads(text)
    except ValueError:
        return False, None


def _dump(obj: Any) -> str:
    """ensure_ascii=True: a lone UTF-16 surrogate (legal as a JSON \\udXXX escape, not encodable as UTF-8)
    is written back as an escape instead of raising UnicodeEncodeError; the JSON stays equivalent."""
    return json.dumps(obj, ensure_ascii=True, separators=(",", ":"))


# --- Playwright trace archives ------------------------------------------------------------------------


@dataclass
class _TraceInfo:
    """What the network log says about a trace: discovered secrets and body types of resource files."""

    found: set[str] = field(default_factory=set)
    kinds: dict[str, str] = field(default_factory=dict)  # resource file -> "json" | "form"


def _kind(mime: str) -> str | None:
    mime = (mime or "").lower()
    if "json" in mime:
        return "json"
    if "x-www-form-urlencoded" in mime:
        return "form"
    return None


def _inspect_network_event(ev: dict[str, Any], info: _TraceInfo) -> None:
    snap = ev.get("snapshot") if isinstance(ev, dict) else None
    if not isinstance(snap, dict):
        return
    for part in ("request", "response"):
        msg = snap.get(part)
        if not isinstance(msg, dict):
            continue
        for h in msg.get("headers") or []:
            if isinstance(h, dict) and str(h.get("name", "")).lower() in SENSITIVE_HEADERS:
                info.found.update(_header_secrets(str(h["name"]), str(h.get("value", ""))))
        for c in msg.get("cookies") or []:
            if isinstance(c, dict) and c.get("value"):
                info.found.add(str(c["value"]))
        for q in msg.get("queryString") or []:
            if isinstance(q, dict) and SENSITIVE_KEY.match(str(q.get("name", ""))) and q.get("value"):
                info.found.add(str(q["value"]))
        for body in (msg.get("postData"), msg.get("content")):
            if not isinstance(body, dict):
                continue
            kind = _kind(str(body.get("mimeType", "")))
            if body.get("_file") and kind:
                info.kinds[str(body["_file"])] = kind
            for p in body.get("params") or []:
                if isinstance(p, dict) and SENSITIVE_KEY.match(str(p.get("name", ""))) and p.get("value"):
                    info.found.add(str(p["value"]))
            if isinstance(body.get("text"), str):
                ok, parsed = _parse_json(body["text"])
                if ok:
                    _collect_sensitive_keys(parsed, info.found)


def _mask_network_event(ev: dict[str, Any]) -> dict[str, Any]:
    snap = ev.get("snapshot")
    if not isinstance(snap, dict):
        return ev
    for part in ("request", "response"):
        msg = snap.get(part)
        if not isinstance(msg, dict):
            continue
        if isinstance(msg.get("url"), str):
            msg["url"] = _mask_form(msg["url"])
        for h in msg.get("headers") or []:
            if isinstance(h, dict) and str(h.get("name", "")).lower() in SENSITIVE_HEADERS and h.get("value"):
                h["value"] = mask_header_value(str(h["name"]), str(h["value"]))
        for c in msg.get("cookies") or []:
            if isinstance(c, dict) and c.get("value"):
                c["value"] = MASK
        for q in msg.get("queryString") or []:
            if isinstance(q, dict) and SENSITIVE_KEY.match(str(q.get("name", ""))) and q.get("value"):
                q["value"] = MASK
        for body in (msg.get("postData"), msg.get("content")):
            if not isinstance(body, dict):
                continue
            for p in body.get("params") or []:
                if isinstance(p, dict) and SENSITIVE_KEY.match(str(p.get("name", ""))) and p.get("value"):
                    p["value"] = MASK
            if isinstance(body.get("text"), str) and body["text"]:
                ok, parsed = _parse_json(body["text"])
                body["text"] = _dump(_mask_sensitive_keys(parsed)) if ok else _mask_form(body["text"])
    return ev


_TYPING_LOG = re.compile(r'^(\s*(?:fill|type|pressSequentially|insertText)\()(".*")(\)\s*)$')
SNAPSHOT_VALUE = "__playwright_value_"  # where Playwright DOM snapshots keep an input's current value


def _mask_snapshot_inputs(obj: Any) -> Any:
    """In DOM snapshots, mask the value of password inputs and of inputs with a sensitive name."""
    if isinstance(obj, list):
        for v in obj:
            _mask_snapshot_inputs(v)
    elif isinstance(obj, dict):
        is_password = str(obj.get("type", "")).lower() == "password"
        if is_password or SENSITIVE_KEY.match(str(obj.get("name", ""))):
            for key in (SNAPSHOT_VALUE, "value") if is_password else (SNAPSHOT_VALUE,):
                if isinstance(obj.get(key), str) and obj[key]:
                    obj[key] = MASK
        for v in obj.values():
            _mask_snapshot_inputs(v)
    return obj


def _json_string(text: str) -> str | None:
    try:
        value = json.loads(text)
    except ValueError:
        return None
    return value if isinstance(value, str) else None


def _mask_trace_event(ev: Any, typed: set[str]) -> Any:
    """Field-based masking of trace events; typed text equal to a configured secret is masked even when the
    secret is unsafe to substring-mask."""
    if not isinstance(ev, dict):
        return ev
    if ev.get("type") == "before" and ev.get("method") in TYPING_METHODS:
        params = ev.get("params")
        if isinstance(params, dict):
            for key in ("value", "text"):
                if params.get(key) in typed:
                    params[key] = MASK
    elif ev.get("type") == "log" and isinstance(ev.get("message"), str):
        m = _TYPING_LOG.match(ev["message"])
        if m and _json_string(m.group(2)) in typed:
            ev["message"] = f"{m.group(1)}{json.dumps(MASK)}{m.group(3)}"
    elif ev.get("type") == "frame-snapshot":
        _mask_snapshot_inputs(ev.get("snapshot"))
    return ev


def _is_jsonl_entry(name: str) -> bool:
    return name.endswith((".trace", ".network", ".stacks"))


def _scrub_jsonl(text: str, values: list[str], line_fn: Callable[[Any], Any]) -> str:
    out = []
    for line in text.split("\n"):
        ok, ev = _parse_json(line)
        if ok:
            masked = _map_strings(line_fn(ev), lambda s: _replace_all(s, values))
            out.append(_dump(masked) if masked != json.loads(line) else line)
        else:  # not JSON (or blank): plain replacement cannot make it less valid
            out.append(_replace_all(line, values))
    return "\n".join(out)


def _scrub_entry(name: str, data: bytes, values: list[str], info: _TraceInfo, typed: set[str]) -> bytes:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:  # binary resource (font, wasm, ...): byte replacement only
        return _mask_bytes(data, [v.encode() for v in values])
    if name.endswith(".network"):
        text = _scrub_jsonl(text, values, _mask_network_event)
    elif _is_jsonl_entry(name):
        text = _scrub_jsonl(text, values, lambda ev: _mask_trace_event(ev, typed))
    else:
        kind = info.kinds.get(name) or info.kinds.get(name.rsplit("/", 1)[-1])
        ok, parsed = _parse_json(text) if kind in ("json", None) else (False, None)
        if ok:
            masked = _map_strings(_mask_sensitive_keys(parsed), lambda s: _replace_all(s, values))
            text = _dump(masked) if masked != parsed else text
        else:
            text = _replace_all(_mask_form(text) if kind == "form" else text, values)
    return text.encode("utf-8")


def inspect_trace(path: Path) -> set[str]:
    """Credential values found by header/field in a trace's network log and JSON bodies."""
    return _inspect(path).found


def _inspect(path: Path) -> _TraceInfo:
    info = _TraceInfo()
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        for name in names:
            if name.endswith(".network"):
                for line in z.read(name).decode("utf-8").split("\n"):
                    ok, ev = _parse_json(line)
                    if ok:
                        _inspect_network_event(ev, info)
        for name in names:
            short = name.rsplit("/", 1)[-1]
            if info.kinds.get(name) == "json" or info.kinds.get(short) == "json":
                ok, parsed = _parse_json(z.read(name).decode("utf-8", errors="replace"))
                if ok:
                    _collect_sensitive_keys(parsed, info.found)
    info.found = {v for v in info.found if len(v) >= MIN_TOKEN_LENGTH}
    return info


def scrub_trace(path: Path, extra: Iterable[str] = ()) -> bool:
    """Rewrite a Playwright trace zip with secrets masked; images are left untouched.

    Masks configured/registered secrets, values in `extra`, and every credential found by header or field.
    Returns True when the archive was rewritten. Raises (zipfile.BadZipFile, OSError, ...) when the archive
    cannot be read or rewritten; the original file is then left as it was (callers must deal with it)."""
    info = _inspect(path)
    values = secret_values([*extra, *info.found])
    typed = set(configured_secrets().values())
    with zipfile.ZipFile(path) as zin:
        entries = [(i, zin.read(i)) for i in zin.infolist()]
    changed = False
    scrubbed = []
    for zi, data in entries:
        if not zi.filename.endswith(IMAGE_SUFFIXES):
            masked = _scrub_entry(zi.filename, data, values, info, typed)
            changed |= masked != data
            data = masked
        scrubbed.append((zi, data))
    if changed:
        tmp = path.with_name(path.name + ".scrub-tmp")
        try:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
                for zi, data in scrubbed:
                    zout.writestr(zi, data)
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
    return changed


@dataclass
class ScrubFailure:
    path: Path
    reason: str
    removed: bool


@dataclass
class ScrubResult:
    rewritten: int = 0
    failures: list[ScrubFailure] = field(default_factory=list)


def scrub_trace_dir(root: Path) -> ScrubResult:
    """Scrub every *.zip under root. A zip that cannot be scrubbed is DELETED (never left unscrubbed).

    Credentials found in any trace are masked in all traces of the run."""
    result = ScrubResult()
    if not root.exists():
        return result
    paths = sorted(p for p in root.rglob("*.zip") if p.is_file())
    found: set[str] = set()
    readable = []
    for p in paths:
        try:
            found |= inspect_trace(p)
            readable.append(p)
        except Exception as err:  # any unreadable archive is removed; it must not abort the session
            result.failures.append(_remove(p, err))
    for p in readable:
        try:
            result.rewritten += scrub_trace(p, found)
        except Exception as err:  # e.g. a member that fails CRC on rewrite
            result.failures.append(_remove(p, err))
    return result


def _remove(path: Path, err: BaseException) -> ScrubFailure:
    reason = f"{type(err).__name__}: {mask_secrets(str(err))}"[:300]
    try:
        path.unlink()
    except OSError as rm_err:
        return ScrubFailure(path, f"{reason}; could not delete it ({type(rm_err).__name__})", removed=False)
    return ScrubFailure(path, reason, removed=True)


def scrub_traces(root: Path) -> int:
    """Scrub every trace under root; returns how many were rewritten (unscrubbable ones are deleted)."""
    return scrub_trace_dir(root).rewritten


def scrub_text_files(root: Path) -> int:
    """Mask secrets in every non-image file under root (e.g. allure-results); returns files changed.

    JSON files are masked value by value, so they stay parseable."""
    values = secret_values()
    if not values or not root.exists():
        return 0
    changed = 0
    for path in root.rglob("*"):
        if not path.is_file() or path.name.endswith(IMAGE_SUFFIXES):
            continue
        data = path.read_bytes()
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            masked = _mask_bytes(data, [v.encode() for v in values])
        else:
            ok, parsed = _parse_json(text) if path.suffix == ".json" else (False, None)
            if ok:
                new = _map_strings(parsed, lambda s: _replace_all(s, values))
                masked = _dump(new).encode("utf-8") if new != parsed else data
            else:
                masked = _replace_all(text, values).encode("utf-8")
        if masked != data:
            tmp = path.with_name(f".{path.name}.scrub-tmp")
            tmp.write_bytes(masked)
            os.replace(tmp, path)  # atomic: a reader never sees a half-written result file
            changed += 1
    return changed
