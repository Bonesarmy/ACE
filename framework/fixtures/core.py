"""Shared pytest fixtures (registered via conftest.py `pytest_plugins`)."""

from __future__ import annotations

import contextlib
import json
import os
import signal
import threading
from collections.abc import Generator, Iterator
from datetime import UTC, datetime
from pathlib import Path
from types import FrameType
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
    if not _is_controller():
        _stream_new_secrets(rep)
    return rep


def _stream_new_secrets(rep: pytest.TestReport) -> None:
    """xdist worker: attach the runtime secrets registered since the previous report to this report.

    xdist serialises the whole report __dict__, so the values reach the controller with every report (even
    when the run is later interrupted or the worker crashes). The controller pops the attribute in a tryfirst
    pytest_runtest_logreport, before junit/html/results.json/terminal see the report."""
    new = [v for v in runtime_secrets() if v not in _STREAMED]
    if new:
        setattr(rep, REPORT_SECRETS_ATTR, new)
        _STREAMED.update(new)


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
INTEGRITY_PREFIX = "EVIDENCE-INTEGRITY::"
SCRUB_RECORD_PREFIX = f"{INTEGRITY_PREFIX}trace-scrub-failed::"
WORKER_SECRETS_KEY = "t009_runtime_secrets"  # xdist workeroutput key (in-memory execnet channel, never on disk)
REPORT_SECRETS_ATTR = "_t009_runtime_secrets"  # per-report stream worker -> controller (popped on arrival)
_STREAMED: set[str] = set()  # worker: values already sent with an earlier report
_WORKERS_UP: set[str] = set()  # controller: xdist workers that started
_HANDED_OVER: set[str] = set()  # controller: workers whose final workeroutput hand-over arrived
_IN_PROGRESS: set[str] = set()  # controller: tests started (logstart) but not finished (logfinish)
_FINISHED: set[str] = set()  # controller: tests whose logfinish the controller processed
_INTEGRITY: list[tuple[str, str]] = []  # controller: (record name suffix, message) for other integrity issues
RESULTS_PATH = Path("test-results/results.json")
# Written last by the controller, only after every session-end scrub step succeeded and no EVIDENCE-INTEGRITY
# record exists. Deleted at the start of every run except --collect-only. Artifact consumers (CI upload) must
# treat its absence as "artifacts may hold unmasked secrets" (README: secret masking).
SCRUB_MARKER_PATH = Path("test-results/scrub-complete.json")
INCOMPLETE = "incomplete"  # no call-phase report seen (interrupted, crashed, setup-only): never "passed"


def _is_controller() -> bool:
    return not os.getenv("PYTEST_XDIST_WORKER")


def _executes_tests(config: pytest.Config) -> bool:
    """collect-only / setup-only / setup-plan never run test bodies."""
    opt = config.option
    return not (opt.collectonly or opt.setuponly or opt.setupplan)


_OPEN_SESSIONS = 0  # sessions of this process that started and have not ended (> 1: nested in-process session)
_OUTER_STATE = pytest.StashKey[dict[str, Any] | None]()  # per session: the enclosing session's state, if nested


def _snapshot_state() -> dict[str, Any]:
    return {
        "results": dict(_RESULTS),
        "scrub_failures": list(_SCRUB_FAILURES),
        "integrity": list(_INTEGRITY),
        "streamed": set(_STREAMED),
        "workers_up": set(_WORKERS_UP),
        "handed_over": set(_HANDED_OVER),
        "in_progress": set(_IN_PROGRESS),
        "finished": set(_FINISHED),
        "signals": (_SIGNAL_DEFERRED, _SIGNALS_SEEN, _SIGNALS_DEFERRED),
    }


def _restore_state(state: dict[str, Any]) -> None:
    global _SIGNAL_DEFERRED, _SIGNALS_SEEN, _SIGNALS_DEFERRED
    _reset_session_state()
    _RESULTS.update(state["results"])
    _SCRUB_FAILURES.extend(state["scrub_failures"])
    _INTEGRITY.extend(state["integrity"])
    _STREAMED.update(state["streamed"])
    _WORKERS_UP.update(state["workers_up"])
    _HANDED_OVER.update(state["handed_over"])
    _IN_PROGRESS.update(state["in_progress"])
    _FINISHED.update(state["finished"])
    _SIGNAL_DEFERRED, _SIGNALS_SEEN, _SIGNALS_DEFERRED = state["signals"]


def _begin_session_state(config: pytest.Config) -> None:
    """Every session starts clean: a later in-process session (pytest.main twice) inherits nothing, and a nested
    one (pytester inside a running test) gets its own state; the enclosing session's state is saved."""
    global _OPEN_SESSIONS
    config.stash[_OUTER_STATE] = _snapshot_state() if _OPEN_SESSIONS else None
    _OPEN_SESSIONS += 1
    _reset_session_state()


def _end_session_state(config: pytest.Config) -> None:
    """Session end: give an enclosing session its state back (idempotent; also called from unconfigure)."""
    global _OPEN_SESSIONS
    if _OUTER_STATE not in config.stash:
        return
    outer = config.stash[_OUTER_STATE]
    del config.stash[_OUTER_STATE]
    _OPEN_SESSIONS -= 1
    if outer is not None:
        _restore_state(outer)


def _reset_session_state() -> None:
    global _SIGNAL_DEFERRED, _SIGNALS_SEEN, _SIGNALS_DEFERRED
    _RESULTS.clear()
    _SCRUB_FAILURES.clear()
    _INTEGRITY.clear()
    _STREAMED.clear()
    _WORKERS_UP.clear()
    _HANDED_OVER.clear()
    _IN_PROGRESS.clear()
    _FINISHED.clear()
    _SIGNAL_DEFERRED = False
    _SIGNALS_SEEN = 0
    _SIGNALS_DEFERRED = 0


@pytest.hookimpl(tryfirst=True)
def pytest_sessionstart(session: pytest.Session) -> None:
    """Drop the previous run's results and scrub marker; refuse to start a real-target run without credentials.

    collect-only keeps the previous results and marker (coverage tooling reads them); any other run invalidates
    them, including setup-only/setup-plan, which then write nothing => the gate sees no records."""
    config = session.config
    _begin_session_state(config)
    if _is_controller() and not config.option.collectonly:
        RESULTS_PATH.unlink(missing_ok=True)
        SCRUB_MARKER_PATH.unlink(missing_ok=True)
        _refuse_unsafe_start(session)
    _install_signal_handlers(config)  # controller and xdist workers


def _refuse_unsafe_start(session: pytest.Session) -> None:
    config = session.config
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


# --- Interrupt signals (SIGINT, SIGTERM): an orderly interrupt, then no second abort until scrubbing is done ---
# CI cancel (GitHub Actions): SIGINT, SIGTERM 7.5 s later, SIGKILL 2.5 s after that.
# Semantics per session (README: secret masking):
#   1st SIGINT/SIGTERM: KeyboardInterrupt => orderly interrupt; session teardown, scrub, results.json, marker run.
#   2nd: deferred (a notice is printed) until the scrub, results.json and the marker decision are done; exit 2.
#   3rd: aborts at once (KeyboardInterrupt wherever the process is): artifacts may stay unscrubbed, no marker.
# A signal that first arrives while the session is already ending counts the same way, but is deferred.

ABORT_ON_SIGNAL = 3  # the third interrupt signal of a session aborts without waiting for the scrub
_DEFAULT_HANDLERS = {signal.SIGINT: signal.default_int_handler, signal.SIGTERM: signal.SIG_DFL}
_SIGNALS_INSTALLED = pytest.StashKey[dict[int, Any]]()  # per session: signal -> handler it replaced
_SIGNAL_DEFERRED = False  # an interrupt is being handled or the session is ending: record signals, do not raise
_SIGNALS_SEEN = 0  # interrupt signals received by our handler in this session
_SIGNALS_DEFERRED = 0  # of those, deferred


def _notify(text: str) -> None:
    """Straight to fd 2: the terminal reporter may be busy, and a signal handler must not block on it."""
    # no stderr (detached): the deferral still happens and is listed in the terminal summary
    with contextlib.suppress(OSError):
        os.write(2, text.encode("utf-8", "replace"))


def _on_interrupt_signal(signum: int, frame: FrameType | None) -> None:
    """SIGINT/SIGTERM handler, see the semantics above."""
    global _SIGNAL_DEFERRED, _SIGNALS_SEEN, _SIGNALS_DEFERRED
    _SIGNALS_SEEN += 1
    name = signal.Signals(signum).name
    if _SIGNALS_SEEN >= ABORT_ON_SIGNAL:
        raise KeyboardInterrupt(
            f"{name} received (interrupt signal {_SIGNALS_SEEN}): aborting without waiting for artifact scrubbing; "
            "artifacts may hold unmasked secrets and no scrub-complete marker is written"
        )
    if _SIGNAL_DEFERRED:
        _SIGNALS_DEFERRED += 1
        left = ABORT_ON_SIGNAL - _SIGNALS_SEEN
        _notify(
            f"\n{name} received while the run is being interrupted or is ending: deferred until artifact "
            f"scrubbing, results.json and the scrub-complete marker decision are done. Send {left} more interrupt "
            "signal(s) to abort without scrubbing.\n"
        )
        return
    _SIGNAL_DEFERRED = True  # from now on, until the session has ended, further signals are deferred
    raise KeyboardInterrupt(f"{name} received: run interrupted; session-end artifact scrubbing still runs")


def _install_signal_handlers(config: pytest.Config) -> None:
    """Only over the default handler (SIGINT: Python's default_int_handler, SIGTERM: SIG_DFL), only in the main
    thread. A handler installed by someone else (CI wrapper, embedding tool, or an enclosing session of this
    process, which then also restores it) stays."""
    if threading.current_thread() is not threading.main_thread():
        return  # signal.signal only works in the main thread
    installed: dict[int, Any] = {}
    for signum, default in _DEFAULT_HANDLERS.items():
        if signal.getsignal(signum) is default:
            signal.signal(signum, _on_interrupt_signal)
            installed[signum] = default
    config.stash[_SIGNALS_INSTALLED] = installed


def _restore_signal_handlers(config: pytest.Config) -> None:
    """Put back the handlers this session replaced, unless someone replaced ours in the meantime."""
    installed = config.stash.get(_SIGNALS_INSTALLED, {})
    if not installed or threading.current_thread() is not threading.main_thread():
        return
    for signum, previous in installed.items():
        if signal.getsignal(signum) is _on_interrupt_signal:
            signal.signal(signum, previous)
    config.stash[_SIGNALS_INSTALLED] = {}


@pytest.hookimpl(tryfirst=True)
def pytest_keyboard_interrupt(excinfo: Any) -> None:
    """The interrupt is being handled (also one not raised by our handler): defer further signals."""
    global _SIGNAL_DEFERRED
    _SIGNAL_DEFERRED = True


@pytest.hookimpl(wrapper=True, tryfirst=True, specname="pytest_sessionfinish")
def pytest_sessionfinish_signal_guard(session: pytest.Session, exitstatus: int) -> Generator[None, None, None]:
    """Outermost wrapper: interrupt signals are deferred while session teardown, the xdist hand-over, the scrub,
    results.json and the marker decision run; the previous handlers are restored when the session has ended."""
    global _SIGNAL_DEFERRED
    _SIGNAL_DEFERRED = True
    try:
        return (yield)
    finally:
        _restore_signal_handlers(session.config)
        _end_session_state(session.config)


def pytest_unconfigure(config: pytest.Config) -> None:
    # also when the session never reached pytest_sessionfinish (e.g. a usage error in pytest_sessionstart)
    _restore_signal_handlers(config)
    _end_session_state(config)


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    """Aggregate per-test outcome on the controller (works with xdist).

    tryfirst: first take (and remove) the worker's streamed runtime secrets, so no report consumer sees them.
    A test is "passed" only after a passed call-phase report; without one it stays "incomplete"."""
    if not _is_controller():
        return
    for value in report.__dict__.pop(REPORT_SECRETS_ATTR, None) or []:
        register_secret(value)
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
    if _INTEGRITY:
        meta["evidence_integrity_issues"] = len(_INTEGRITY)
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    records = [
        *_RESULTS.values(),
        *(_scrub_record(f) for f in _SCRUB_FAILURES),
        *(_integrity_record(name, message) for name, message in _INTEGRITY),
    ]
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


def _integrity_record(name: str, message: str) -> dict[str, Any]:
    """Synthetic record like _scrub_record: outcome "incomplete" => the gate says INSUFFICIENT EVIDENCE."""
    return {
        "test": f"{INTEGRITY_PREFIX}{name}",
        "outcome": INCOMPLETE,
        "duration": 0.0,
        "trace": "",
        "markers": "",
        "synthetic": True,
        "message": message,
    }


def _scrub_warning(failure: ScrubFailure) -> str:
    fate = "deleted" if failure.removed else "COULD NOT BE DELETED (remove it before sharing artifacts)"
    return (
        f"WARNING: trace could not be scrubbed of secrets: {failure.path} ({failure.reason}); {fate}. "
        "results.json flags this run as incomplete evidence."
    )


def _debug_warnings(config: pytest.Config) -> list[str]:
    """--debug (value or not, command line, addopts or PYTEST_ADDOPTS) or PYTEST_DEBUG together with --alluredir.

    pytest's internal trace includes xdist's log of serialised worker reports, and with them the runtime secrets
    streamed to the controller (attribute REPORT_SECRETS_ATTR), unmasked. Neither the debug log nor stderr is
    scrubbed or covered by the scrub-complete marker."""
    if not config.getoption("allure_report_dir", None):
        return []
    warnings = []
    debug = getattr(config.option, "debug", None)
    if debug:
        warnings.append(
            f"--debug is active together with --alluredir: the debug log '{debug}' records xdist's serialised test "
            "reports, including runtime secrets streamed from workers, UNMASKED. It is not scrubbed and not covered "
            "by the scrub-complete marker: delete it, never keep or upload it (README: secret masking)."
        )
    if os.getenv("PYTEST_DEBUG"):
        warnings.append(
            "PYTEST_DEBUG is set together with --alluredir: pytest's internal trace on stderr records xdist's "
            "serialised test reports, including runtime secrets streamed from workers, UNMASKED. Never keep or "
            "upload this terminal output or CI log (README: secret masking)."
        )
    return warnings


def pytest_report_header(config: pytest.Config) -> list[str]:
    return [f"WARNING: {w}" for w in [*unsafe_secrets(), *_debug_warnings(config)]]


def pytest_terminal_summary(terminalreporter: Any, exitstatus: int, config: pytest.Config) -> None:
    """Repeat masking warnings at the end of the run, where they are seen."""
    lines = [f"WARNING: {w}" for w in unsafe_secrets()] + [_scrub_warning(f) for f in _SCRUB_FAILURES]
    lines += [f"WARNING: {INTEGRITY_PREFIX}{name}: {message}" for name, message in _INTEGRITY]
    lines += [f"WARNING: {w}" for w in _debug_warnings(config)]
    if _SIGNALS_DEFERRED:
        lines.append(
            f"WARNING: {_SIGNALS_DEFERRED} interrupt signal(s) were deferred so that artifact scrubbing, "
            "results.json and the scrub-complete marker decision could finish; the run is reported as interrupted."
        )
    if lines and _is_controller():
        terminalreporter.section("secret masking", sep="=", yellow=True, bold=True)
        for line in lines:
            terminalreporter.write_line(line, yellow=True, bold=True)


def _node_id(node: Any) -> str:
    return str(getattr(getattr(node, "gateway", None), "id", None) or node)


@pytest.hookimpl(optionalhook=True)
def pytest_testnodeready(node: Any) -> None:
    _WORKERS_UP.add(_node_id(node))


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node: Any, error: Any) -> None:
    """xdist controller: the worker's final hand-over (second channel after the per-report stream).

    A crashed or interrupted worker never sends it; pytest_sessionfinish flags that."""
    output = getattr(node, "workeroutput", None) or {}
    if WORKER_SECRETS_KEY in output:
        _HANDED_OVER.add(_node_id(node))
        for value in output[WORKER_SECRETS_KEY]:
            register_secret(value)


def pytest_runtest_logstart(nodeid: str, location: Any) -> None:
    if _is_controller():
        _IN_PROGRESS.add(nodeid)


def pytest_runtest_logfinish(nodeid: str, location: Any) -> None:
    if _is_controller():
        _IN_PROGRESS.discard(nodeid)
        _FINISHED.add(nodeid)


def _check_worker_handover(alluredir: Path | None, collected: int) -> None:
    """Flag workers that ended without their final hand-over; remove allure-results if a secret may be unknown.

    Every secret registered inside a test reaches the controller with that test's next report, but only once
    the controller has processed that report. A test that was still running when its worker died or was
    interrupted, or one whose events were still queued, unprocessed, when the controller was interrupted (its
    worker may already have written its Allure result), can hold secrets the controller never received.
    allure-results store raw exception text that cannot be masked without knowing the value (a pattern sweep
    would over-mask), so in that case they are removed, not scrubbed: whenever a hand-over is missing and the
    controller has not processed the end of every collected test. Traces are kept: their credentials are
    masked by header/field, independent of the registry."""
    missing = sorted(_WORKERS_UP - _HANDED_OVER)
    for worker in missing:
        _INTEGRITY.append(
            (
                f"worker-handover-missing::{worker}",
                f"xdist worker {worker} ended without its final hand-over (crashed or interrupted); its streamed "
                "runtime secrets were used for masking, but this run is not clean evidence",
            )
        )
    unprocessed = max(collected - len(_FINISHED), 0)  # never started, still running, or events still queued
    if not missing or not (_IN_PROGRESS or unprocessed) or alluredir is None or not alluredir.exists():
        return
    removed = 0
    for path in sorted(alluredir.rglob("*"), reverse=True):
        if path.is_file():
            path.unlink()
            removed += 1
    running = ", ".join(sorted(_IN_PROGRESS)[:5]) or "none seen"
    _INTEGRITY.append(
        (
            f"allure-results-removed::{alluredir}",
            f"{removed} allure-results file(s) removed: {unprocessed} collected test(s) never reported their end "
            f"to the controller (still running: {running}); they may hold runtime secrets it never received",
        )
    )


def _scrub_allure_results(alluredir: Path) -> None:
    """Mask secrets in allure-results; if that fails, empty the directory and flag the run."""
    try:
        scrub_text_files(alluredir)
    except Exception as err:  # the files may still hold raw secrets: they must not become artifacts
        removed = 0
        for path in sorted(alluredir.rglob("*"), reverse=True):
            if path.is_file():
                path.unlink(missing_ok=True)
                removed += 1
        reason = f"{type(err).__name__}: {mask_secrets(str(err))}"[:300]
        _INTEGRITY.append(
            (
                f"allure-scrub-failed::{alluredir}",
                f"allure-results could not be scrubbed of secrets ({reason}); {removed} file(s) removed",
            )
        )


def _write_scrub_marker(session: pytest.Session, traces: Path, alluredir: Path | None) -> None:
    """Last step of the run. Holds paths and the exit status only, never a secret value."""
    marker = {
        "scrub_complete": True,
        "exitstatus": int(session.exitstatus),
        "results": str(RESULTS_PATH),
        "scrubbed": {"traces": str(traces), "allure_results": str(alluredir) if alluredir else None},
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    SCRUB_MARKER_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = SCRUB_MARKER_PATH.with_name(f".{SCRUB_MARKER_PATH.name}.tmp")
    tmp.write_text(json.dumps(marker, indent=2))
    os.replace(tmp, SCRUB_MARKER_PATH)  # atomic: a consumer never sees a half-written marker


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Scrub artifacts, then write the traceability map, results.json and, last, the scrub-complete marker.

    trylast: runs after pytest's own session teardown (session fixtures, allure containers, browser close)."""
    if not _is_controller():
        if hasattr(session.config, "workeroutput"):  # handed to the controller after this hook returns
            session.config.workeroutput[WORKER_SECRETS_KEY] = runtime_secrets()
        return
    alluredir_opt = session.config.getoption("allure_report_dir", None)
    alluredir = Path(alluredir_opt) if alluredir_opt else None
    _check_worker_handover(alluredir, int(session.testscollected or 0))
    # Traces record typed values (passwords), form posts, auth headers and cookies; mask them before they
    # become artifacts. An unreadable/unscrubbable zip is deleted and flagged; it never aborts the session.
    traces = Path(session.config.getoption("--output", "test-results/playwright"))
    scrub = scrub_trace_dir(traces)
    _SCRUB_FAILURES[:] = scrub.failures
    # Allure stores the raw exception message (not the masked report), so scrub its files too.
    if alluredir is not None:
        _scrub_allure_results(alluredir)
    if (scrub.failures or _INTEGRITY) and session.exitstatus == pytest.ExitCode.OK:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED  # evidence is incomplete: never exit 0
    if _SIGNALS_DEFERRED and session.exitstatus in (pytest.ExitCode.OK, pytest.ExitCode.TESTS_FAILED):
        session.exitstatus = pytest.ExitCode.INTERRUPTED  # interrupt signal during session end: run was cancelled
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
        # Marker rule: every scrub step above returned, no trace failed to scrub and there is no
        # EVIDENCE-INTEGRITY record (each kind means an artifact may hold a secret the controller never learnt).
        if not _SCRUB_FAILURES and not _INTEGRITY:
            _write_scrub_marker(session, traces, alluredir)
