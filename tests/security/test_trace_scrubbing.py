"""T-009: secret masking hardening (corrupt traces, tokens in trace network data, unsafe passwords, skip reasons).

Inner pytest runs execute in a subprocess inside tmp_path (credential/BASE_URL/PYTEST_*/GATE_* env stripped,
so they always use the local DEMO app); the real test-results/ and reports/ are never touched.
"""

import json
import os
import subprocess
import sys
import textwrap
import zipfile
from pathlib import Path
from uuid import uuid4

import pytest
from playwright.sync_api import Browser, expect

from framework.config.settings import CREDENTIAL_VARS, Settings
from framework.pages.login_page import LoginPage
from framework.utils.redact import scrub_trace

pytestmark = [pytest.mark.security, pytest.mark.regression]

ROOT = Path(__file__).resolve().parents[2]
MASK = "[REDACTED]"
IMAGES = (".jpeg", ".jpg", ".png")
SCRUB_RECORD = "EVIDENCE-INTEGRITY::trace-scrub-failed::"
# Same as the root conftest: our base_url (local DEMO app) must win over pytest-base-url's.
INNER_CONFTEST = (
    "from framework.fixtures.core import base_url, browser_context_args  # noqa: F401\n"
    'pytest_plugins = ["framework.fixtures.core"]\n'
)
INNER_INI = "[pytest]\nmarkers =\n    req(*ids): requirement\n    risk(*ids): risk\n    defect(*ids): defect\n"


def _env(**extra: str) -> dict[str, str]:
    drop = (*CREDENTIAL_VARS, "BASE_URL")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "GATE_")) and k not in drop}
    return {**env, "PYTHONPATH": str(ROOT), **extra}


@pytest.fixture
def inner_project(tmp_path: Path) -> Path:
    """An isolated pytest project that loads the framework plugin; tests are added per case."""
    (tmp_path / "pytest.ini").write_text(INNER_INI)
    (tmp_path / "conftest.py").write_text(INNER_CONFTEST)
    return tmp_path


def _write_tests(project: Path, source: str) -> None:
    (project / "test_inner.py").write_text(textwrap.dedent(source))


def _pytest(project: Path, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "--output", "out/pw", *args]
    return subprocess.run(cmd, cwd=project, env=_env(**env), capture_output=True, text=True, timeout=180, check=False)


def _gate(results: Path) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, "scripts/quality_gate.py", str(results)]
    return subprocess.run(cmd, cwd=ROOT, env=_env(), capture_output=True, text=True, timeout=60, check=False)


def _jsonl_lines(z: zipfile.ZipFile) -> list[str]:
    names = [n for n in z.namelist() if n.endswith((".trace", ".network", ".stacks"))]
    return [line for n in names for line in z.read(n).decode().split("\n") if line.strip()]


# --- AC1 / AC2: a corrupt trace zip never aborts the session and never survives as evidence -------------

BAD_TRACE_TESTS = """
    import io
    import os
    import zipfile
    from pathlib import Path

    import pytest


    def _bad_zip(kind):
        if kind == "not-a-zip":
            return b"this is not a zip archive"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
            z.writestr("trace.trace", '{"type":"before","method":"goto"}\\n' * 200)
        data = bytearray(buf.getvalue())
        if kind == "truncated":
            return bytes(data[: len(data) // 2])
        data[100] ^= 0xFF  # bad-crc: archive opens, but the member fails its CRC check when read
        return bytes(data)


    @pytest.mark.req("REQ-NFR-SEC-05")
    @pytest.mark.parametrize("engine", ["chromium"])
    def test_leaves_a_trace(request, engine):
        kind = os.environ["BAD_TRACE"]
        if kind != "none":
            out = Path(request.config.getoption("--output")) / "bad-test"
            out.mkdir(parents=True, exist_ok=True)
            (out / "trace.zip").write_bytes(_bad_zip(kind))
        assert engine == "chromium"
"""
BAD_KINDS = ["not-a-zip", "truncated", "bad-crc"]
# With a configured secret every trace is opened for scrubbing (the T-008 code skipped zips without one).
BAD_ENV = {"STANDARD_PASSWORD": "Corrupt-Zip-Secret-9"}


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.parametrize("kind", BAD_KINDS)
def test_corrupt_trace_zip_does_not_abort_session_end(inner_project: Path, kind: str) -> None:
    _write_tests(inner_project, BAD_TRACE_TESTS)
    run = _pytest(inner_project, BAD_TRACE=kind, **BAD_ENV)
    output = run.stdout + run.stderr
    assert "INTERNALERROR" not in output
    assert "Traceback" not in output  # T-008: BadZipFile escaped pytest_sessionfinish
    assert (inner_project / "test-results/traceability.json").is_file()
    assert (inner_project / "test-results/results.json").is_file()
    assert run.returncode == 1, output  # tests passed, but the evidence is incomplete: never exit 0
    assert "WARNING: trace could not be scrubbed of secrets:" in run.stdout
    assert str(Path("out/pw/bad-test/trace.zip")) in run.stdout  # the warning names the file


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.parametrize("kind", BAD_KINDS)
def test_unscrubbable_trace_is_deleted_and_run_flagged(inner_project: Path, kind: str) -> None:
    _write_tests(inner_project, BAD_TRACE_TESTS)
    results = inner_project / "test-results/results.json"
    clean = _pytest(inner_project, BAD_TRACE="none", **BAD_ENV)  # control: same run without a bad trace gates as usual
    assert clean.returncode == 0, clean.stdout
    assert _gate(results).returncode == 0

    _pytest(inner_project, BAD_TRACE=kind, **BAD_ENV)
    leftovers = [p for p in inner_project.rglob("*") if p.is_file() and ".zip" in p.name]
    assert leftovers == []  # deleted, not left (or copied) anywhere under the project
    data = json.loads(results.read_text())
    flagged = [t for t in data["tests"] if t["test"].startswith(SCRUB_RECORD)]
    assert [t["outcome"] for t in flagged] == ["incomplete"]
    assert flagged[0]["test"].endswith(str(Path("out/pw/bad-test/trace.zip")))
    assert "could not be scrubbed" in flagged[0]["message"]
    assert data["meta"]["exitstatus"] == 1
    gate = _gate(results)
    assert gate.stdout.startswith("QUALITY GATE RECOMMENDATION: INSUFFICIENT EVIDENCE"), gate.stdout
    assert SCRUB_RECORD in gate.stdout
    assert gate.returncode == 3


# --- AC3: bearer tokens, session cookies and API tokens in trace network data --------------------------

FETCH_TOKEN = """async ([username, password]) => {
  const r = await fetch('/api/auth/token', {method: 'POST', headers: {'Content-Type': 'application/json'},
                                            body: JSON.stringify({username, password})});
  return (await r.json()).token;
}"""


def _text_entries(trace: Path) -> bytes:
    with zipfile.ZipFile(trace) as z:
        return b"\n".join(z.read(n) for n in z.namelist() if not n.endswith(IMAGES))


def _network_headers(trace: Path) -> list[dict[str, str]]:
    with zipfile.ZipFile(trace) as z:
        events = [json.loads(line) for line in z.read("trace.network").decode().split("\n") if line.strip()]
    return [h for ev in events for part in ("request", "response") for h in ev["snapshot"][part]["headers"]]


@pytest.mark.ui
@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_real_trace_bearer_token_and_session_cookie_masked(
    browser: Browser, base_url: str, settings: Settings, tmp_path: Path
) -> None:
    """A real chromium trace of a UI login, an API token request and a Bearer call; no token may survive."""
    if not settings.use_demo_app:
        pytest.skip("logs in with configured credentials and records them in a trace; demo app only")
    trace = tmp_path / "trace.zip"
    context = browser.new_context(base_url=base_url)
    try:
        context.tracing.start(screenshots=True, snapshots=True)
        login = LoginPage(context.new_page())
        login.open()
        login.login(settings.standard_user, settings.standard_password)
        expect(login.page.get_by_test_id("welcome")).to_be_visible()
        token = login.page.evaluate(FETCH_TOKEN, [settings.admin_user, settings.admin_password])
        context.set_extra_http_headers({"Authorization": f"Bearer {token}"})
        response = login.page.goto("/api/items?page_size=1")
        assert response is not None
        assert response.status == 200
        cookie = next(c["value"] for c in context.cookies() if c["name"] == "session")
        context.tracing.stop(path=trace)
    finally:
        context.close()

    # Control: the unscrubbed trace really carries the token and the session cookie.
    raw = _text_entries(trace)
    assert token.encode() in raw
    assert cookie.encode() in raw
    assert scrub_trace(trace) is True
    scrubbed = _text_entries(trace)
    assert token.encode() not in scrubbed
    assert cookie.encode() not in scrubbed
    headers = _network_headers(trace)  # every trace.network line still parses as JSON
    names = {h["name"].lower() for h in headers}
    assert {"authorization", "cookie"} <= names  # header names kept
    assert {"name": "Authorization", "value": f"Bearer {MASK}"} in headers
    assert all(h["value"] == f"session={MASK}" for h in headers if h["name"] == "Cookie")
    # Chromium attaches the redirect's Set-Cookie only when its extra-info event arrives in time; when it is
    # recorded, the value must be masked and the attributes kept.
    set_cookies = [h["value"] for h in headers if h["name"] == "Set-Cookie"]
    assert all(v.startswith(f"session={MASK}; HttpOnly;") for v in set_cookies), set_cookies


NETWORK_EVENT = {
    "type": "resource-snapshot",
    "snapshot": {
        "request": {
            "method": "POST",
            "url": "http://app.test/api/login?api_key=QK-unregistered-query-value-0001&page=2",
            "headers": [
                {"name": "Authorization", "value": "Bearer tok-unregistered-bearer-value-0001"},
                {"name": "Cookie", "value": "session=ck-unregistered-cookie-value-0001; theme=dark"},
                {"name": "Accept", "value": "application/json"},
            ],
            "cookies": [{"name": "session", "value": "ck-unregistered-cookie-value-0001"}],
            "queryString": [{"name": "api_key", "value": "QK-unregistered-query-value-0001"}],
            "postData": {"mimeType": "application/json", "text": '{"user":"u","password":"pw-unregistered-0001"}'},
        },
        "response": {
            "status": 200,
            "headers": [{"name": "Set-Cookie", "value": "session=ck-unregistered-cookie-value-0002; HttpOnly; Path=/"}],
            "cookies": [{"name": "session", "value": "ck-unregistered-cookie-value-0002"}],
            "content": {"mimeType": "application/json", "_file": "resources/body.json"},
        },
    },
}
UNREGISTERED = [
    "tok-unregistered-bearer-value-0001",
    "ck-unregistered-cookie-value-0001",
    "ck-unregistered-cookie-value-0002",
    "QK-unregistered-query-value-0001",
    "pw-unregistered-0001",
    "at-unregistered-access-token-0001",
]


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_trace_network_credentials_masked_by_field_not_by_known_value(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """None of these values is configured anywhere: they must be found by header/field name."""
    for var in CREDENTIAL_VARS:
        monkeypatch.delenv(var, raising=False)
    trace = tmp_path / "trace.zip"
    body = {"access_token": "at-unregistered-access-token-0001", "token_type": "Bearer", "expires_in": 3600}
    after = {"type": "after", "callId": "c1", "result": {"value": "at-unregistered-access-token-0001"}}
    with zipfile.ZipFile(trace, "w") as z:
        z.writestr("trace.network", json.dumps(NETWORK_EVENT) + "\n")
        z.writestr("resources/body.json", json.dumps(body))
        z.writestr("trace.trace", json.dumps(after) + "\n")
    assert scrub_trace(trace) is True
    scrubbed = _text_entries(trace)
    assert [v for v in UNREGISTERED if v.encode() in scrubbed] == []
    with zipfile.ZipFile(trace) as z:
        event = json.loads(z.read("trace.network"))
        masked_body = json.loads(z.read("resources/body.json"))
    request = event["snapshot"]["request"]
    assert [h["name"] for h in request["headers"]] == ["Authorization", "Cookie", "Accept"]
    assert request["headers"][1]["value"] == f"session={MASK}; theme={MASK}"
    assert request["headers"][2]["value"] == "application/json"  # non-credential headers untouched
    assert event["snapshot"]["response"]["headers"][0]["value"] == f"session={MASK}; HttpOnly; Path=/"
    assert json.loads(request["postData"]["text"]) == {"user": "u", "password": MASK}
    assert masked_body == {"access_token": MASK, "token_type": "Bearer", "expires_in": 3600}
    assert request["url"].endswith(f"api_key={MASK}&page=2")


TOKEN_TESTS = """
    from pathlib import Path

    import pytest


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_echoes_token(user_token):
        Path("token.txt").write_text(user_token)  # handed to the outer test; outside every report path
        print(f"token in captured output: {user_token}")
        assert user_token == "a token the demo app never issues", f"got {user_token}"
"""


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_api_token_obtained_by_fixture_masked_in_reports(inner_project: Path) -> None:
    _write_tests(inner_project, TOKEN_TESTS)
    reports = ["-ra", "--junitxml", "out/junit.xml", "--html", "out/report.html", "--self-contained-html"]
    run = _pytest(inner_project, *reports, "--alluredir", "out/allure")
    assert run.returncode == 1, run.stdout  # the inner test really failed and printed the token
    token = (inner_project / "token.txt").read_text()
    assert len(token) >= 16
    assert MASK in (inner_project / "out/junit.xml").read_text()
    leaks = [str(p) for p in inner_project.rglob("*") if p.is_file() and p.name != "token.txt"]
    leaks = [p for p in leaks if token.encode() in Path(p).read_bytes()]
    assert leaks == []
    assert token not in run.stdout + run.stderr


# --- AC4: short or common configured passwords are not blindly substring-masked -------------------------

UNSAFE_TESTS = """
    import json
    import os
    import zipfile
    from pathlib import Path

    import pytest


    @pytest.mark.req("REQ-NFR-SEC-05")
    @pytest.mark.parametrize("engine", ["chromium"])
    def test_records_a_trace(request, engine):
        pw = os.environ["STANDARD_PASSWORD"]
        out = Path(request.config.getoption("--output")) / "t"
        out.mkdir(parents=True, exist_ok=True)
        events = [
            {"type": "before", "callId": "call@1", "method": "fill",
             "params": {"selector": "#password", "value": pw, "strict": True}},
            {"type": "log", "callId": "call@1", "message": "  fill(" + json.dumps(pw) + ")"},
            {"type": "after", "callId": "call@1", "result": {"valid": True, "id": 7}},
        ]
        with zipfile.ZipFile(out / "trace.zip", "w") as z:
            z.writestr("trace.trace", "\\n".join(json.dumps(e, separators=(",", ":")) for e in events) + "\\n")
        assert engine == "chromium"
"""


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.parametrize("password", ["id", "true"])
def test_short_or_common_password_warns_and_keeps_json_valid(inner_project: Path, password: str) -> None:
    _write_tests(inner_project, UNSAFE_TESTS)
    run = _pytest(inner_project, "--alluredir", "out/allure", STANDARD_PASSWORD=password)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "WARNING: STANDARD_PASSWORD is" in run.stdout
    assert "cannot be masked safely" in run.stdout
    allure = sorted((inner_project / "out/allure").glob("*.json"))
    assert allure
    for path in allure:
        json.loads(path.read_text())  # raises if over-masking corrupted the file
    with zipfile.ZipFile(inner_project / "out/pw/t/trace.zip") as z:
        events = [json.loads(line) for line in _jsonl_lines(z)]
    assert events[0]["params"] == {"selector": "#password", "value": MASK, "strict": True}  # typed value masked
    assert events[1]["message"] == f"  fill({json.dumps(MASK)})"
    assert events[2] == {"type": "after", "callId": "call@1", "result": {"valid": True, "id": 7}}  # unrelated


# --- AC5: configured secrets in skip and xfail reasons -------------------------------------------------

SKIP_TESTS = """
    import os

    import pytest

    SECRET = os.environ["STANDARD_PASSWORD"]


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_skip_in_body():
        pytest.skip(f"needs an account; password {SECRET}")


    @pytest.mark.req("REQ-NFR-SEC-05")
    @pytest.mark.skip(reason=f"marker skip; password {SECRET}")
    def test_skip_marker():
        assert False


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_xfail_in_body():
        pytest.xfail(f"known issue; password {SECRET}")


    @pytest.mark.req("REQ-NFR-SEC-05")
    @pytest.mark.xfail(reason=f"xfail marker; password {SECRET}", strict=True)
    def test_xfail_marker():
        assert False
"""


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_skip_and_xfail_reasons_masked_in_every_report(inner_project: Path) -> None:
    secret = f"Skip-{uuid4().hex}"
    _write_tests(inner_project, SKIP_TESTS)
    reports = ["-ra", "--junitxml", "out/junit.xml", "--html", "out/report.html", "--self-contained-html"]
    run = _pytest(inner_project, *reports, "--alluredir", "out/allure", STANDARD_PASSWORD=secret)
    assert run.returncode == 0, run.stdout + run.stderr
    assert secret not in run.stdout + run.stderr
    assert f"needs an account; password {MASK}" in run.stdout  # -ra summary shows the masked reason
    leaks = [str(p) for p in inner_project.rglob("*") if p.is_file() and secret.encode() in p.read_bytes()]
    assert leaks == []
    data = json.loads((inner_project / "test-results/results.json").read_text())
    reasons = {t["test"].split("::")[-1]: (t["outcome"], t.get("reason", "")) for t in data["tests"]}
    assert set(reasons) == {"test_skip_in_body", "test_skip_marker", "test_xfail_in_body", "test_xfail_marker"}
    assert all(MASK in reason for _, reason in reasons.values()), reasons


# --- T-009 round 2: worker secrets under xdist, lone surrogates, unsafe password on a real target ---------

XDIST_TESTS = """
    from pathlib import Path

    import pytest
    from playwright.sync_api import expect

    from framework.pages.login_page import LoginPage


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_echoes_api_token(user_token):
        Path("handoff").mkdir(exist_ok=True)
        Path("handoff/token.txt").write_text(user_token)  # outside every report path
        assert user_token == "a token the demo app never issues", f"token was {user_token}"


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_echoes_session_cookie(page, settings):
        login = LoginPage(page)
        login.open()
        login.login(settings.standard_user, settings.standard_password)
        expect(page.get_by_test_id("welcome")).to_be_visible()
        cookie = next(c["value"] for c in page.context.cookies() if c["name"] == "session")
        Path("handoff").mkdir(exist_ok=True)
        Path("handoff/cookie.txt").write_text(cookie)
        assert cookie == "a cookie the demo app never sets", f"cookie was {cookie}"
"""


def _leaks(project: Path, value: str) -> list[str]:
    """Files under project (excluding handoff/) holding value; zip entries are read decompressed."""
    hits = []
    for path in project.rglob("*"):
        if not path.is_file() or "handoff" in path.parts:
            continue
        if path.suffix == ".zip":
            with zipfile.ZipFile(path) as z:
                hits += [f"{path}!{n}" for n in z.namelist() if value.encode() in z.read(n)]
        elif value.encode() in path.read_bytes():
            hits.append(str(path))
    return hits


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_worker_token_and_cookie_masked_under_xdist(inner_project: Path) -> None:
    """The CI configuration (-n 2 --alluredir): values obtained in workers must not reach any artifact."""
    _write_tests(inner_project, XDIST_TESTS)
    reports = ["-ra", "--junitxml", "out/junit.xml", "--html", "out/report.html", "--self-contained-html"]
    run = _pytest(inner_project, "-n", "2", *reports, "--alluredir", "out/allure", "--tracing", "on")
    assert run.returncode == 1, run.stdout + run.stderr  # both inner tests really failed, echoing the value
    token = (inner_project / "handoff/token.txt").read_text()
    cookie = (inner_project / "handoff/cookie.txt").read_text()
    assert min(len(token), len(cookie)) >= 16
    assert _leaks(inner_project, token) == []
    assert _leaks(inner_project, cookie) == []
    assert token not in run.stdout + run.stderr
    assert cookie not in run.stdout + run.stderr
    allure_text = "".join(p.read_text() for p in (inner_project / "out/allure").glob("*-result.json"))
    assert "token was [REDACTED]" in allure_text  # the echoed messages reached Allure, masked
    assert "cookie was [REDACTED]" in allure_text
    assert list((inner_project / "out/pw").rglob("trace.zip"))  # traces were written and scanned too


SURROGATE_TESTS = """
    import json
    import os
    import zipfile
    from pathlib import Path

    import pytest


    @pytest.mark.req("REQ-NFR-SEC-05")
    @pytest.mark.parametrize("engine", ["chromium"])
    def test_records_a_trace(request, engine):
        out = Path(request.config.getoption("--output")) / "t"
        out.mkdir(parents=True, exist_ok=True)
        event = {"type": "before", "callId": "call@1", "method": "fill",
                 "params": {"value": os.environ["STANDARD_PASSWORD"], "note": "half an emoji \\ud83d"}}
        with zipfile.ZipFile(out / "trace.zip", "w") as z:
            z.writestr("trace.trace", json.dumps(event) + "\\n")  # json.dumps escapes the lone surrogate
        assert engine == "chromium"
"""


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_lone_surrogate_trace_line_is_scrubbed_not_deleted(inner_project: Path) -> None:
    _write_tests(inner_project, SURROGATE_TESTS)
    run = _pytest(inner_project, STANDARD_PASSWORD="Surrogate-Secret-7")
    assert run.returncode == 0, run.stdout + run.stderr
    assert "could not be scrubbed" not in run.stdout
    trace = inner_project / "out/pw/t/trace.zip"
    assert trace.is_file()  # scrubbed in place, not deleted
    with zipfile.ZipFile(trace) as z:
        events = [json.loads(line) for line in _jsonl_lines(z)]
    assert events[0]["params"] == {"value": MASK, "note": "half an emoji \ud83d"}  # masked; surrogate intact
    results = inner_project / "test-results/results.json"
    assert not [t for t in json.loads(results.read_text())["tests"] if t["test"].startswith(SCRUB_RECORD)]
    gate = _gate(results)
    assert gate.returncode == 0, gate.stdout  # a clean run is not INSUFFICIENT EVIDENCE


REAL_TARGET_TESTS = """
    from pathlib import Path

    import pytest


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_body(settings):
        Path("body-ran").touch()
        assert settings.base_url
"""


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.parametrize("password", ["id", "true", "aaaaaaaaaa", "changeme"])
def test_unsafe_password_on_real_target_stops_session(inner_project: Path, password: str) -> None:
    """No test may run (nothing is sent to target.invalid): exit 4 before the first test."""
    _write_tests(inner_project, REAL_TARGET_TESTS)
    creds = {"STANDARD_USER": "qa-user", "ADMIN_USER": "qa-admin", "ADMIN_PASSWORD": "Adm1n-Long-Enough"}
    run = _pytest(inner_project, BASE_URL="https://target.invalid", STANDARD_PASSWORD=password, **creds)
    assert run.returncode == 4, run.stdout + run.stderr
    assert "BASE_URL is set but STANDARD_PASSWORD is" in run.stderr
    assert "cannot be masked safely" in run.stderr
    assert not (inner_project / "body-ran").exists()
    results = inner_project / "test-results/results.json"
    assert json.loads(results.read_text())["meta"]["exitstatus"] == 4
    assert _gate(results).returncode == 3


# --- T-009 round 3: secrets streamed per report; lost worker hand-over; tokens from the API client ---------

STREAM_TESTS = """
    import os
    from pathlib import Path

    import pytest


    def _keep(name, value):
        Path("handoff").mkdir(exist_ok=True)
        Path(f"handoff/{name}.txt").write_text(value)  # outside every report path


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_a_echo_fixture_token(user_token):
        _keep("fixture-token", user_token)
        assert user_token == "never issued", f"token was {user_token}"


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_b_echo_direct_token(items_api, settings):
        token = items_api.token(settings.standard_user, settings.standard_password).json()["token"]
        _keep("direct-token", token)
        assert token == "never issued", f"direct token was {token}"


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_c_echo_login_token(items_api, settings):
        token = items_api.login(settings.admin_user, settings.admin_password)
        _keep("login-token", token)
        assert token == "never issued", f"login token was {token}"


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_d_crash_mid_test(items_api, settings):
        if os.environ.get("INNER_MODE") == "crash-mid-test":
            _keep("in-flight-token", items_api.login(settings.standard_user, settings.standard_password))
            os._exit(1)  # the worker dies inside this test: no report, no final hand-over


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_e_last():
        assert Path("handoff").is_dir()  # the echo tests ran first (same worker, file order)
"""
# Inner conftest additions; they trigger the lost hand-over deterministically (no signals, no timing).
STREAM_CONFTEST = """
import os

import pytest

MODE = os.environ.get("INNER_MODE", "")


@pytest.hookimpl(tryfirst=True)
def pytest_sessionfinish(session):
    if MODE == "crash-after-tests" and os.environ.get("PYTEST_XDIST_WORKER") == "gw0":
        os._exit(1)  # all tests finished; gw0 dies before its final workeroutput hand-over (xdist may replace it)


def pytest_runtest_logstart(nodeid, location):
    if MODE == "interrupt-controller" and not os.environ.get("PYTEST_XDIST_WORKER") and nodeid.endswith("test_e_last"):
        raise KeyboardInterrupt  # what the controller sees on Ctrl-C / CI cancel while test_e_last runs
"""
INTEGRITY = "EVIDENCE-INTEGRITY::"


def _stream_run(project: Path, mode: str, *extra: str) -> tuple[subprocess.CompletedProcess[str], dict[str, str]]:
    _write_tests(project, STREAM_TESTS)
    (project / "conftest.py").write_text(INNER_CONFTEST + STREAM_CONFTEST)
    reports = ["-ra", "--junitxml", "out/junit.xml", "--html", "out/report.html", "--self-contained-html"]
    run = _pytest(project, "-n", "1", *reports, "--alluredir", "out/allure", "--tracing", "on", *extra, INNER_MODE=mode)
    values = {p.stem: p.read_text() for p in (project / "handoff").glob("*.txt")}
    return run, values


def _assert_no_value_anywhere(project: Path, run: subprocess.CompletedProcess[str], values: dict[str, str]) -> None:
    assert {"fixture-token", "direct-token", "login-token"} <= set(values)
    for name in sorted(values, key=lambda n: n != "fixture-token"):  # the fixture token (streamed) first
        value = values[name]
        assert len(value) >= 16, name
        assert _leaks(project, value) == [], name  # every file, trace zip entries decompressed
        assert value not in run.stdout + run.stderr, name
    for report in ("out/junit.xml", "out/report.html", "test-results/results.json"):
        assert "_t009_runtime_secrets" not in (project / report).read_text()  # the stream attribute never leaks


def _integrity_records(project: Path) -> list[str]:
    tests = json.loads((project / "test-results/results.json").read_text())["tests"]
    return sorted(t["test"] for t in tests if t["test"].startswith(INTEGRITY) and t["outcome"] == "incomplete")


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_worker_secrets_streamed_when_final_handover_is_lost(inner_project: Path) -> None:
    """The worker dies after all tests, before workeroutput: the per-report stream alone must mask Allure."""
    run, values = _stream_run(inner_project, "crash-after-tests")
    assert run.returncode != 0, run.stdout
    _assert_no_value_anywhere(inner_project, run, values)
    allure_text = "".join(p.read_text() for p in (inner_project / "out/allure").glob("*-result.json"))
    assert "token was [REDACTED]" in allure_text  # scrubbed with streamed values, not removed
    assert _integrity_records(inner_project) == [f"{INTEGRITY}worker-handover-missing::gw0"]
    assert _gate(inner_project / "test-results/results.json").returncode == 3


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_worker_crash_mid_test_removes_allure_results(inner_project: Path) -> None:
    """A token obtained by the test that was running when its worker died can be unknown: Allure is removed."""
    run, values = _stream_run(inner_project, "crash-mid-test")
    assert "in-flight-token" in values
    assert run.returncode != 0, run.stdout
    _assert_no_value_anywhere(inner_project, run, values)
    assert [p for p in (inner_project / "out/allure").rglob("*") if p.is_file()] == []
    records = _integrity_records(inner_project)
    assert f"{INTEGRITY}worker-handover-missing::gw0" in records
    assert f"{INTEGRITY}allure-results-removed::out/allure" in records
    assert _gate(inner_project / "test-results/results.json").returncode == 3


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_interrupted_controller_leaves_no_runtime_secret(inner_project: Path) -> None:
    """KeyboardInterrupt in the controller (Ctrl-C, CI cancel): workers never hand over; nothing may leak."""
    run, values = _stream_run(inner_project, "interrupt-controller")
    assert run.returncode == 2, run.stdout + run.stderr
    _assert_no_value_anywhere(inner_project, run, values)
    records = _integrity_records(inner_project)
    assert f"{INTEGRITY}worker-handover-missing::gw0" in records
    assert json.loads((inner_project / "test-results/results.json").read_text())["meta"]["exitstatus"] == 2
    assert _gate(inner_project / "test-results/results.json").returncode == 3


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.parametrize("workers", ["0", "2"])
def test_api_client_tokens_masked_in_reports(inner_project: Path, workers: str) -> None:
    """N2: tokens from ItemsApi.token()/login() (not only the fixtures) are runtime secrets, serial and xdist."""
    _write_tests(inner_project, STREAM_TESTS)
    reports = ["-ra", "--junitxml", "out/junit.xml", "--html", "out/report.html", "--self-contained-html"]
    run = _pytest(inner_project, "-n", workers, "-k", "direct or login", *reports, "--alluredir", "out/allure")
    assert run.returncode == 1, run.stdout + run.stderr
    values = {p.stem: p.read_text() for p in (inner_project / "handoff").glob("*.txt")}
    assert set(values) == {"direct-token", "login-token"}
    for name, value in values.items():
        assert _leaks(inner_project, value) == [], name
        assert value not in run.stdout + run.stderr, name
    assert "direct token was [REDACTED]" in (inner_project / "out/junit.xml").read_text()
