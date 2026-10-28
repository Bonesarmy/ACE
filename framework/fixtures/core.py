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
from framework.utils.redact import mask_secrets, scrub_text_files, scrub_traces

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
    return items_api.login(settings.standard_user, settings.standard_password)


@pytest.fixture
def admin_token(items_api: ItemsApi, settings: Settings) -> str:
    return items_api.login(settings.admin_user, settings.admin_password)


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
    _mask_report(rep)
    return rep


def _mask_report(rep: pytest.TestReport) -> None:
    """Mask configured secrets in failure text and captured output (asserts and tracebacks can echo them)."""
    if rep.longrepr is not None and not isinstance(rep.longrepr, tuple):
        text = str(rep.longrepr)
        if (masked := mask_secrets(text)) != text:
            rep.longrepr = masked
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
    try:
        get_settings()
    except ConfigError as err:  # fail fast: no test may run (or send demo credentials) against a real target
        if _executes_tests(config):
            _write_results(session, int(pytest.ExitCode.USAGE_ERROR))
        raise pytest.UsageError(str(err)) from err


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
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps({"meta": meta, "tests": list(_RESULTS.values())}, indent=2, default=str))


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Write a traceability map (test -> req/risk IDs) for the coverage tooling."""
    if not _is_controller():
        return
    # Traces record typed values (passwords) and form posts; mask them before they become artifacts.
    scrub_traces(Path(session.config.getoption("--output", "test-results/playwright")))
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
        _write_results(session, int(exitstatus))
