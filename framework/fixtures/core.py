"""Shared pytest fixtures (registered via conftest.py `pytest_plugins`)."""

from __future__ import annotations

import json
import os
from collections.abc import Generator, Iterator
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import APIRequestContext, Browser, Page, Playwright

from framework.api.client import ItemsApi
from framework.config.settings import ConfigError, Settings, get_settings
from framework.core.server import demo_server
from framework.data.factories import faker_for
from framework.pages.contact_page import ContactPage
from framework.pages.dashboard_page import DashboardPage
from framework.pages.login_page import LoginPage
from framework.reporting.evidence import PageEvidence, environment_info, write_failure_evidence
from framework.utils.redact import (
    MIN_SECRET_LENGTH,
    ScrubFailure,
    mask_secrets,
    register_secret,
    runtime_secrets,
    scrub_text_files,
    scrub_trace_dir,
    unsafe_secret_reasons,
    unsafe_secrets,
)

TRACE_MARKERS = ("req", "risk", "defect")


@pytest.fixture(scope="session")
def settings() -> Settings:
    return get_settings()


@pytest.fixture(scope="session")
def base_url(settings: Settings) -> Iterator[str]:
    """Target URL from BASE_URL, otherwise a freshly started local DEMO app."""
    if settings.base_url:
        yield settings.base_url.rstrip("/")
        return
    with demo_server() as url:
        yield url


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args: dict[str, Any]) -> dict[str, Any]:
    return {**browser_context_args, "locale": "en-GB", "timezone_id": "Europe/London"}


@pytest.fixture
def api_request(playwright: Playwright, base_url: str) -> Generator[APIRequestContext, None, None]:
    ctx = playwright.request.new_context(base_url=base_url)
    yield ctx
    ctx.dispose()


@pytest.fixture
def items_api(api_request: APIRequestContext) -> ItemsApi:
    return ItemsApi(api_request)


@pytest.fixture
def user_token(items_api: ItemsApi, settings: Settings) -> str:
    token = items_api.login(settings.standard_user, settings.standard_password)
    register_secret(token)  # masked in failure reports of this process
    return token


@pytest.fixture
def admin_token(items_api: ItemsApi, settings: Settings) -> str:
    token = items_api.login(settings.admin_user, settings.admin_password)
    register_secret(token)
    return token


@pytest.fixture
def created_items(items_api: ItemsApi, admin_token: str) -> Generator[list[int], None, None]:
    """Register item IDs here; they are deleted after the test (cleanup)."""
    ids: list[int] = []
    yield ids
    for iid in ids:
        items_api.delete(iid, admin_token)


@pytest.fixture
def fake(request: pytest.FixtureRequest) -> Any:
    return faker_for(request.node.nodeid)


@pytest.fixture
def login_page(page: Page) -> LoginPage:
    return LoginPage(page)


@pytest.fixture
def contact_page(page: Page) -> ContactPage:
    return ContactPage(page)


@pytest.fixture
def logged_in_dashboard(login_page: LoginPage, settings: Settings) -> DashboardPage:
    login_page.open()
    login_page.login(settings.standard_user, settings.standard_password)
    dash = DashboardPage(login_page.page)
    return dash


@pytest.fixture(autouse=True)
def _failure_evidence(request: pytest.FixtureRequest) -> Generator[None, None, None]:
    page: Page | None = None
    evidence: PageEvidence | None = None
    if "page" in request.fixturenames:
        page = request.getfixturevalue("page")
        evidence = PageEvidence()
        evidence.attach(page)
        request.node.stash[EVIDENCE_KEY] = evidence
    yield
    rep = getattr(request.node, "rep_call", None)
    if rep is not None and rep.failed:
        browser: Browser | None = None
        if "browser" in request.fixturenames:
            browser = request.getfixturevalue("browser")
        env = environment_info(browser.browser_type.name if browser else None, browser.version if browser else None)
        write_failure_evidence(request.node.nodeid, page, evidence, env, str(rep.longrepr))


EVIDENCE_KEY = pytest.StashKey[PageEvidence]()


@pytest.hookimpl(wrapper=True, trylast=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[None]) -> Any:
    """trylast = innermost wrapper, so junit/html/allure/terminal all read the redacted report."""
    rep = yield
    setattr(item, f"rep_{rep.when}", rep)
    ev = item.stash.get(EVIDENCE_KEY, None)
    if rep.when == "call" and rep.failed and ev is not None:
        rep.sections.append(("console errors", "\n".join(ev.console_errors) or "none"))
        rep.sections.append(("network failures", "\n".join(ev.network_failures) or "none"))
    if rep.when in ("setup", "call"):
        _register_browser_cookies(item)
    _mask_report(rep)
    return rep


def _register_browser_cookies(item: pytest.Item) -> None:
    """Session cookies the browser obtained are runtime secrets too: mask them in this test's report and,
    via the xdist hand-off, in allure-results and traces."""
    funcargs = getattr(item, "funcargs", {})
    context = funcargs.get("context") or getattr(funcargs.get("page"), "context", None)
    if context is None:
        return
    try:
        cookies = context.cookies()
    except Exception:  # context already closed or browser gone: nothing left to read
        return
    for cookie in cookies:
        register_secret(cookie.get("value"))


@pytest.hookimpl(wrapper=True, tryfirst=True, specname="pytest_runtest_makereport")
def pytest_runtest_makereport_mask_outermost(item: pytest.Item, call: pytest.CallInfo[None]) -> Any:
    """Outermost wrapper: pytest's skipping plugin sets wasxfail (xfail marker reason) after the innermost
    wrapper ran, so mask once more before any report consumer sees it (masking is idempotent)."""
    rep = yield
    _mask_report(rep)
    return rep


def _mask_report(rep: pytest.TestReport) -> None:
    """Mask secrets in failure text, skip/xfail reasons and captured output (any of them can echo a secret).

    Skips carry longrepr = (path, lineno, reason); xfails carry the reason in rep.wasxfail. junit, html,
    the -ra summary and results.json all read these fields."""
    if isinstance(rep.longrepr, tuple) and len(rep.longrepr) == 3:
        path, lineno, reason = rep.longrepr
        rep.longrepr = (path, lineno, mask_secrets(str(reason)))
    elif rep.longrepr is not None:
        text = str(rep.longrepr)
        if (masked := mask_secrets(text)) != text:
            rep.longrepr = masked
    if isinstance(getattr(rep, "wasxfail", None), str):
        rep.wasxfail = mask_secrets(rep.wasxfail)
    rep.sections = [(title, mask_secrets(content)) for title, content in rep.sections]


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Standard 7.5: every test must be traceable to a requirement, risk or defect."""
    untraced = [i.nodeid for i in items if not any(i.get_closest_marker(m) for m in TRACE_MARKERS)]
    if untraced:
        raise pytest.UsageError("Tests without req/risk/defect marker:\n" + "\n".join(untraced))
    for i in items:
        ids = [str(a) for m in TRACE_MARKERS for mk in i.iter_markers(m) for a in mk.args]
        i.user_properties.append(("trace", ",".join(sorted(set(ids)))))
        i.user_properties.append(("markers", ",".join(sorted({m.name for m in i.iter_markers()}))))


_RESULTS: dict[str, dict[str, Any]] = {}
_SCRUB_FAILURES: list[ScrubFailure] = []
SCRUB_RECORD_PREFIX = "EVIDENCE-INTEGRITY::trace-scrub-failed::"
WORKER_SECRETS_KEY = "t009_runtime_secrets"  # xdist workeroutput key (in-memory execnet channel, never on disk)
RESULTS_PATH = Path("test-results/results.json")
INCOMPLETE = "incomplete"  # no call-phase report seen (interrupted, crashed, setup-only): never "passed"


def _is_controller() -> bool:
    return not os.getenv("PYTEST_XDIST_WORKER")


def _executes_tests(config: pytest.Config) -> bool:
    """collect-only / setup-only / setup-plan never run test bodies."""
    opt = config.option
    return not (opt.collectonly or opt.setuponly or opt.setupplan)


@pytest.hookimpl(tryfirst=True)
def pytest_sessionstart(session: pytest.Session) -> None:
    """Drop the previous run's results and refuse to start a real-target run without credentials.

    collect-only keeps the previous results (coverage tooling reads them); any other run invalidates them,
    including setup-only/setup-plan, which then write nothing => the gate sees no records."""
    config = session.config
    if not _is_controller() or config.option.collectonly:
        return
    RESULTS_PATH.unlink(missing_ok=True)
    _SCRUB_FAILURES.clear()
    try:
        get_settings()
    except ConfigError as err:  # fail fast: no test may run (or send demo credentials) against a real target
        if _executes_tests(config):
            _write_results(session, int(pytest.ExitCode.USAGE_ERROR))
        raise pytest.UsageError(str(err)) from err
    if os.getenv("BASE_URL") and (unsafe := unsafe_secret_reasons()):
        # A real password that cannot be masked safely would reach reports and CI artifacts: stop (demo: warn).
        if _executes_tests(config):
            _write_results(session, int(pytest.ExitCode.USAGE_ERROR))
        raise pytest.UsageError(
            "BASE_URL is set but "
            + "; ".join(f"{var} is {why}" for var, why in unsafe.items())
            + f". Such a password cannot be masked safely in reports, traces and Allure results. Use at least "
            f"{MIN_SECRET_LENGTH} characters that are not a common word (README: secret masking)."
        )


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """Aggregate per-test outcome on the controller (works with xdist).

    A test is "passed" only after a passed call-phase report; without one it stays "incomplete"."""
    if not _is_controller():
        return
    props = dict(report.user_properties)
    rec = _RESULTS.setdefault(
        report.nodeid,
        {"test": report.nodeid, "outcome": INCOMPLETE, "duration": 0.0, **props},
    )
    rec["duration"] = round(rec["duration"] + report.duration, 3)
    if report.failed and report.when == "call":
        rec["outcome"] = "failed"
        rec["message"] = str(report.longrepr)[-600:]
    elif report.failed and rec["outcome"] in (INCOMPLETE, "passed"):  # setup/teardown/worker crash
        rec["outcome"] = "error"
    elif report.skipped and report.when in ("setup", "call"):
        rec["outcome"] = "xfailed" if hasattr(report, "wasxfail") else "skipped"
        if hasattr(report, "wasxfail"):  # masked in _mask_report, like the skip tuple below
            rec["reason"] = str(report.wasxfail)
        else:
            rec["reason"] = str(report.longrepr[-1]) if isinstance(report.longrepr, tuple) else ""
    elif report.passed and report.when == "call":
        rec["outcome"] = "passed"


def _write_results(session: pytest.Session, exitstatus: int) -> None:
    browsers = sorted(
        {r["test"].rsplit("[", 1)[-1].split("-")[0].rstrip("]") for r in _RESULTS.values() if "[" in r["test"]}
    )
    meta = {
        "collected": session.testscollected,
        "selected": len(_RESULTS),
        "exitstatus": exitstatus,
        "args": session.config.invocation_params.args,
        "browsers_param": [b for b in browsers if b in ("chromium", "firefox", "webkit")],
        "workers": str(getattr(session.config.option, "numprocesses", None) or 1),
    }
    if _SCRUB_FAILURES:
        meta["scrub_failures"] = len(_SCRUB_FAILURES)
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    records = [*_RESULTS.values(), *(_scrub_record(f) for f in _SCRUB_FAILURES)]
    RESULTS_PATH.write_text(json.dumps({"meta": meta, "tests": records}, indent=2, default=str))


def _scrub_record(failure: ScrubFailure) -> dict[str, Any]:
    """Synthetic, clearly labelled record: outcome "incomplete" => the gate says INSUFFICIENT EVIDENCE."""
    fate = "deleted" if failure.removed else "NOT deleted - remove it by hand before sharing artifacts"
    return {
        "test": f"{SCRUB_RECORD_PREFIX}{failure.path}",
        "outcome": INCOMPLETE,
        "duration": 0.0,
        "trace": "",
        "markers": "",
        "synthetic": True,
        "message": f"trace could not be scrubbed of secrets ({failure.reason}); file {fate}; "
        "this run is not clean evidence",
    }


def _scrub_warning(failure: ScrubFailure) -> str:
    fate = "deleted" if failure.removed else "COULD NOT BE DELETED (remove it before sharing artifacts)"
    return (
        f"WARNING: trace could not be scrubbed of secrets: {failure.path} ({failure.reason}); {fate}. "
        "results.json flags this run as incomplete evidence."
    )


def pytest_report_header(config: pytest.Config) -> list[str]:
    return [f"WARNING: {w}" for w in unsafe_secrets()]


def pytest_terminal_summary(terminalreporter: Any, exitstatus: int, config: pytest.Config) -> None:
    """Repeat masking warnings at the end of the run, where they are seen."""
    lines = [f"WARNING: {w}" for w in unsafe_secrets()] + [_scrub_warning(f) for f in _SCRUB_FAILURES]
    if lines and _is_controller():
        terminalreporter.section("secret masking", sep="=", yellow=True, bold=True)
        for line in lines:
            terminalreporter.write_line(line, yellow=True, bold=True)


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node: Any, error: Any) -> None:
    """xdist controller: take over the runtime secrets (tokens, cookies) a worker obtained, so the final
    allure-results/trace scrub masks them. A crashed worker sends nothing (README: known limits)."""
    for value in getattr(node, "workeroutput", {}).get(WORKER_SECRETS_KEY, []):
        register_secret(value)


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Scrub artifacts, then write the traceability map and results.json.

    trylast: runs after pytest's own session teardown (session fixtures, allure containers, browser close)."""
    if not _is_controller():
        if hasattr(session.config, "workeroutput"):  # handed to the controller after this hook returns
            session.config.workeroutput[WORKER_SECRETS_KEY] = runtime_secrets()
        return
    # Traces record typed values (passwords), form posts, auth headers and cookies; mask them before they
    # become artifacts. An unreadable/unscrubbable zip is deleted and flagged; it never aborts the session.
    scrub = scrub_trace_dir(Path(session.config.getoption("--output", "test-results/playwright")))
    _SCRUB_FAILURES[:] = scrub.failures
    if scrub.failures and session.exitstatus == pytest.ExitCode.OK:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED  # evidence is incomplete: never exit 0
    # Allure stores the raw exception message (not the masked report), so scrub its files too.
    if alluredir := session.config.getoption("allure_report_dir", None):
        scrub_text_files(Path(alluredir))
    rows = []
    for item in getattr(session, "items", []):
        ids = [str(a) for m in TRACE_MARKERS for mk in item.iter_markers(m) for a in mk.args]
        rows.append({"test": item.nodeid, "trace": ids, "markers": sorted({m.name for m in item.iter_markers()})})
    out = Path("test-results/traceability.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    if rows:  # the xdist controller has no items; keep the map from a collect-only run
        out.write_text(json.dumps(rows, indent=2))
    if _executes_tests(session.config):  # written even when nothing ran: 0 tests => INSUFFICIENT EVIDENCE
        _write_results(session, int(session.exitstatus))
