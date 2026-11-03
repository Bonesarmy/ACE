"""T-013: SIGTERM becomes an orderly interrupt (session-end scrubbing still runs) and the scrub-complete marker.

Every inner pytest run is a subprocess in tmp_path, started in its own session (process group), with the
credential/BASE_URL/PYTEST_*/GATE_* env stripped, so it always uses the local DEMO app and a signal it sends
to itself or to its own process group can never reach the outer run. Signals are sent by the inner run to
its own process at a fixed point (a test body or a hook): no timers, no sleeps, no delayed external kill.
"""

import json
import os
import subprocess
import sys
import textwrap
import zipfile
from pathlib import Path
from typing import Any

import pytest

from framework.config.settings import CREDENTIAL_VARS
from framework.fixtures.core import SCRUB_MARKER_PATH

pytestmark = [pytest.mark.security, pytest.mark.regression]

ROOT = Path(__file__).resolve().parents[2]
INTEGRITY = "EVIDENCE-INTEGRITY::"
REPORTS = ["-ra", "--junitxml", "out/junit.xml", "--html", "out/report.html", "--self-contained-html"]
ARTIFACTS = [*REPORTS, "--alluredir", "out/allure", "--tracing", "on"]
INNER_CONFTEST = (
    "from framework.fixtures.core import base_url, browser_context_args  # noqa: F401\n"
    'pytest_plugins = ["framework.fixtures.core"]\n'
)
INNER_INI = "[pytest]\nmarkers =\n    req(*ids): requirement\n    risk(*ids): risk\n    defect(*ids): defect\n"
SINGLE_TEST = """
    import pytest


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_x():
        pass
"""
MARKER_KEYS = {"scrub_complete", "exitstatus", "results", "scrubbed", "finished_at"}


def _env(**extra: str) -> dict[str, str]:
    drop = (*CREDENTIAL_VARS, "BASE_URL")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "GATE_")) and k not in drop}
    return {**env, "PYTHONPATH": str(ROOT), **extra}


def _run(project: Path, cmd: list[str], **env: str) -> subprocess.CompletedProcess[str]:
    # start_new_session: the inner run leads its own process group, isolated from the outer run's signals.
    return subprocess.run(
        cmd,
        cwd=project,
        env=_env(**env),
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
        start_new_session=True,
    )


def _pytest(project: Path, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
    return _run(project, [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "--output", "out/pw", *args], **env)


def _gate(results: Path) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, "scripts/quality_gate.py", str(results)]
    return subprocess.run(cmd, cwd=ROOT, env=_env(), capture_output=True, text=True, timeout=60, check=False)


@pytest.fixture
def inner_project(tmp_path: Path) -> Path:
    (tmp_path / "pytest.ini").write_text(INNER_INI)
    (tmp_path / "conftest.py").write_text(INNER_CONFTEST)
    return tmp_path


def _setup(project: Path, tests: str, conftest: str = "") -> None:
    (project / "test_inner.py").write_text(textwrap.dedent(tests))
    (project / "conftest.py").write_text(INNER_CONFTEST + textwrap.dedent(conftest))


def _values(project: Path) -> dict[str, str]:
    return {p.stem: p.read_text() for p in (project / "handoff").glob("*.txt")}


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


def _results(project: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((project / "test-results/results.json").read_text())
    return data


def _records(project: Path) -> list[str]:
    return sorted(t["test"] for t in _results(project)["tests"] if t["test"].startswith(INTEGRITY))


def _marker(project: Path) -> Path:
    return project / SCRUB_MARKER_PATH


def _assert_marker_clean(project: Path, values: dict[str, str]) -> dict[str, Any]:
    text = _marker(project).read_text()
    data: dict[str, Any] = json.loads(text)
    assert set(data) == MARKER_KEYS
    assert data["scrub_complete"] is True
    for name, value in values.items():
        assert value not in text, name  # the marker holds paths and the exit status only
    return data


def _assert_scrubbed_interrupt(project: Path, run: subprocess.CompletedProcess[str], expected: set[str]) -> None:
    """AC1: orderly interrupt => exit 2, 0 runtime tokens anywhere, results.json, gate INSUFFICIENT EVIDENCE."""
    output = run.stdout + run.stderr
    assert run.returncode == 2, output  # not -15 (killed by SIGTERM before any session-end processing)
    values = _values(project)
    assert expected <= set(values), sorted(values)
    for name, value in values.items():
        assert len(value) >= 16, name
        assert _leaks(project, value) == [], name  # allure-results, junit, html, results.json, traces
        assert value not in output, name
    assert _results(project)["meta"]["exitstatus"] == 2
    gate = _gate(project / "test-results/results.json")
    assert gate.returncode == 3, gate.stdout
    assert "INSUFFICIENT EVIDENCE" in gate.stdout
    # Marker rule: written only when no EVIDENCE-INTEGRITY record exists (and every scrub step succeeded).
    assert _marker(project).exists() == (_records(project) == []), _records(project)
    if _marker(project).exists():
        assert _assert_marker_clean(project, values)["exitstatus"] == 2


# --- AC1: SIGTERM is turned into an orderly interrupt ----------------------------------------------------

ECHO_TESTS = """
    import os
    import signal
    from pathlib import Path

    import pytest
    from playwright.sync_api import expect

    from framework.pages.login_page import LoginPage


    def keep(name, value):
        Path("handoff").mkdir(exist_ok=True)
        Path(f"handoff/{name}.txt").write_text(value)  # outside every report path


    @pytest.mark.req("REQ-NFR-SEC-05")
    @pytest.mark.parametrize("i", range(3))
    def test_a_echo_user_token(user_token, i):
        keep(f"user-token-{i}", user_token)
        assert user_token == "never issued", f"token was {user_token}"


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_b_echo_direct_token(items_api, settings):
        token = items_api.token(settings.standard_user, settings.standard_password).json()["token"]
        keep("direct-token", token)
        assert token == "never issued", f"direct token was {token}"


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_c_echo_session_cookie(page, settings):
        login = LoginPage(page)
        login.open()
        login.login(settings.standard_user, settings.standard_password)
        expect(page.get_by_test_id("welcome")).to_be_visible()
        cookie = next(c["value"] for c in page.context.cookies() if c["name"] == "session")
        keep("cookie", cookie)
        assert cookie == "never set", f"cookie was {cookie}"


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_z_trigger(items_api, settings):
        token = items_api.login(settings.standard_user, settings.standard_password)
        keep("in-flight-token", token)
        if os.environ.get("INNER_MODE") == "sigterm-own-test-process":
            os.kill(os.getpid(), signal.SIGTERM)  # serial: the controller; -n: the worker running this test
        assert token == "never issued", f"in-flight token was {token}"


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_zz_release_controller():
        if os.environ.get("INNER_MODE", "").startswith("queued-"):
            # test_z has fully finished in this worker (Allure result written); release the blocked controller
            with open("sync.fifo", "w") as fifo:
                fifo.write("test_z finished")
        assert Path("handoff").is_dir()


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_zzz_tail():
        assert Path("handoff").is_dir()  # an xdist worker only runs a test once it holds the next one
"""
ECHOED = {"user-token-0", "user-token-1", "user-token-2", "direct-token", "cookie"}
# Controller-side triggers: fixed points in the controller's own hooks (deterministic, no timing).
SIGNAL_CONFTEST = """
    import os
    import signal

    import pytest

    MODE = os.environ.get("INNER_MODE", "")
    ECHO_TESTS = 5
    _finished = []


    def pytest_runtest_logfinish(nodeid, location):
        if os.environ.get("PYTEST_XDIST_WORKER") or "echo" not in nodeid:
            return
        _finished.append(nodeid)
        if len(_finished) < ECHO_TESTS:
            return
        # every echo test has reported to the controller; the trigger test may still be running
        if MODE == "sigterm-controller":
            os.kill(os.getpid(), signal.SIGTERM)
        elif MODE.startswith("queued-"):
            # -n 1: block until the worker has finished test_z, so its events wait unprocessed in the queue
            with open("sync.fifo") as fifo:
                fifo.read()
            os.kill(os.getpid(), signal.SIGTERM if MODE == "queued-sigterm" else signal.SIGINT)
        elif MODE == "sigterm-group":
            if os.getpgrp() != os.getpid():
                raise RuntimeError("inner run is not its own process group leader: refusing killpg")
            os.killpg(os.getpgrp(), signal.SIGTERM)  # controller and all xdist workers


    @pytest.hookimpl(tryfirst=True)
    def pytest_sessionfinish(session):
        if MODE == "sigterm-in-sessionfinish" and not os.environ.get("PYTEST_XDIST_WORKER"):
            os.kill(os.getpid(), signal.SIGTERM)  # CI cancel: SIGTERM arrives while the session is ending
"""


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_sigterm_handler_installed_only_over_default_and_restored(inner_project: Path) -> None:
    """In-process sessions: our handler only replaces the default, raises KeyboardInterrupt, and is restored."""
    _setup(inner_project, SINGLE_TEST)
    script = textwrap.dedent(
        """
        import json
        import signal

        import pytest

        seen = {}


        class Probe:
            def __init__(self, key):
                self.key = key

            def pytest_runtest_call(self, item):
                handler = signal.getsignal(signal.SIGTERM)
                row = {"default": handler is signal.SIG_DFL, "custom": handler is custom, "raises": None}
                if callable(handler) and handler is not custom:
                    try:
                        handler(signal.SIGTERM, None)  # call the installed handler directly
                    except KeyboardInterrupt as err:
                        row["raises"] = str(err)
                seen[self.key] = row


        def custom(signum, frame):
            seen["custom-called"] = True


        args = ["-p", "no:cacheprovider", "-q", "test_inner.py"]
        seen["start-default"] = signal.getsignal(signal.SIGTERM) is signal.SIG_DFL
        seen["rc-default"] = int(pytest.main(args, plugins=[Probe("default-run")]))
        seen["after-default-run"] = signal.getsignal(signal.SIGTERM) is signal.SIG_DFL
        signal.signal(signal.SIGTERM, custom)
        seen["rc-custom"] = int(pytest.main(args, plugins=[Probe("custom-run")]))
        seen["after-custom-run"] = signal.getsignal(signal.SIGTERM) is custom
        seen["sigint-untouched"] = signal.getsignal(signal.SIGINT) is signal.default_int_handler
        print("SEEN=" + json.dumps(seen))
        """
    )
    (inner_project / "drive.py").write_text(script)
    run = _run(inner_project, [sys.executable, "drive.py"])
    line = next((x for x in run.stdout.splitlines() if x.startswith("SEEN=")), None)
    assert line is not None, run.stdout + run.stderr
    seen = json.loads(line.removeprefix("SEEN="))
    assert seen["start-default"] is True
    assert (seen["rc-default"], seen["rc-custom"]) == (0, 0)
    assert seen["default-run"]["default"] is False  # installed over the default disposition
    assert "SIGTERM received" in (seen["default-run"]["raises"] or "")  # SIGTERM => KeyboardInterrupt
    assert seen["after-default-run"] is True  # restored at session end
    assert seen["custom-run"] == {"default": False, "custom": True, "raises": None}  # someone else's: kept
    assert seen["after-custom-run"] is True
    assert seen["sigint-untouched"] is True


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.defect("DEF-018")
def test_sigterm_serial_run_is_scrubbed(inner_project: Path) -> None:
    """Serial: the running test SIGTERMs its own (controller) process after obtaining a token."""
    _setup(inner_project, ECHO_TESTS, SIGNAL_CONFTEST)
    run = _pytest(inner_project, *ARTIFACTS, INNER_MODE="sigterm-own-test-process")
    _assert_scrubbed_interrupt(inner_project, run, ECHOED | {"in-flight-token"})
    assert _records(inner_project) == []  # in-process secrets are all known: scrubbed, marker written
    assert _marker(inner_project).is_file()
    allure_text = "".join(p.read_text() for p in (inner_project / "out/allure").glob("*-result.json"))
    assert "token was [REDACTED]" in allure_text  # Allure scrubbed, not removed
    assert list((inner_project / "out/pw").rglob("trace.zip"))  # traces were written and scanned


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.defect("DEF-018")
@pytest.mark.parametrize("workers", ["2", "4"])
def test_sigterm_to_xdist_controller_is_scrubbed(inner_project: Path, workers: str) -> None:
    """-n 2 / -n 4: the controller SIGTERMs itself once every echo test has reported (CI cancel)."""
    _setup(inner_project, ECHO_TESTS, SIGNAL_CONFTEST)
    run = _pytest(inner_project, "-n", workers, *ARTIFACTS, INNER_MODE="sigterm-controller")
    _assert_scrubbed_interrupt(inner_project, run, ECHOED)


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.defect("DEF-016")
@pytest.mark.parametrize("signame", ["sigterm", "sigint"])
def test_interrupt_with_unprocessed_worker_events_removes_allure(inner_project: Path, signame: str) -> None:
    """The controller is interrupted while a finished test's events (and its streamed token) are still queued.

    The worker already wrote that test's Allure result with the raw token, which the controller never learns,
    so allure-results must be removed, not scrubbed. A FIFO orders the two processes: no timing involved.
    --dist loadfile hands the whole file to gw0 at once (load scheduling would wait for the blocked controller)."""
    _setup(inner_project, ECHO_TESTS, SIGNAL_CONFTEST)
    os.mkfifo(inner_project / "sync.fifo")
    run = _pytest(inner_project, "-n", "1", "--dist", "loadfile", *ARTIFACTS, INNER_MODE=f"queued-{signame}")
    _assert_scrubbed_interrupt(inner_project, run, ECHOED | {"in-flight-token"})
    assert f"{INTEGRITY}allure-results-removed::out/allure" in _records(inner_project)
    assert [p for p in (inner_project / "out/allure").rglob("*") if p.is_file()] == []


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.defect("DEF-018")
def test_sigterm_to_process_group_is_scrubbed(inner_project: Path) -> None:
    """-n 2: SIGTERM to the whole process group (controller and workers at once)."""
    _setup(inner_project, ECHO_TESTS, SIGNAL_CONFTEST)
    run = _pytest(inner_project, "-n", "2", *ARTIFACTS, INNER_MODE="sigterm-group")
    _assert_scrubbed_interrupt(inner_project, run, ECHOED)


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.defect("DEF-018")
def test_sigterm_to_worker_is_orderly(inner_project: Path) -> None:
    """-n 1: the worker SIGTERMs itself mid-test; it must end like Ctrl-C (hand-over sent), not crash."""
    _setup(inner_project, ECHO_TESTS, SIGNAL_CONFTEST)
    run = _pytest(inner_project, "-n", "1", *ARTIFACTS, INNER_MODE="sigterm-own-test-process")
    _assert_scrubbed_interrupt(inner_project, run, ECHOED | {"in-flight-token"})
    assert f"{INTEGRITY}worker-handover-missing::gw0" not in _records(inner_project)  # worker sessionfinish ran


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.defect("DEF-018")
def test_sigterm_during_session_end_does_not_abort_scrub(inner_project: Path) -> None:
    """SIGTERM while the session is ending (CI: 7.5 s after SIGINT) is deferred: the scrub completes."""
    _setup(inner_project, ECHO_TESTS, SIGNAL_CONFTEST)
    run = _pytest(inner_project, *ARTIFACTS, INNER_MODE="sigterm-in-sessionfinish")
    _assert_scrubbed_interrupt(inner_project, run, ECHOED | {"in-flight-token"})
    assert _marker(inner_project).is_file()


# --- AC2: the scrub-complete marker ------------------------------------------------------------------------

MARKER_TESTS = """
    import io
    import os
    import signal
    import zipfile
    from pathlib import Path

    import pytest


    def keep(name, value):
        Path("handoff").mkdir(exist_ok=True)
        Path(f"handoff/{name}.txt").write_text(value)


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_passes_with_token(user_token):
        keep("token", user_token)
        assert len(user_token) >= 16


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_ordinary_failure():
        assert os.environ.get("INNER_MODE") != "fail", "an ordinary assertion failure"


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_side_effects(request):
        mode = os.environ.get("INNER_MODE")
        if mode == "corrupt-trace":
            out = Path(request.config.getoption("--output")) / "bad"
            out.mkdir(parents=True, exist_ok=True)
            (out / "trace.zip").write_bytes(b"this is not a zip archive")
        if mode == "sigkill-controller":
            os.kill(os.getpid(), signal.SIGKILL)  # serial: this is the controller; nothing runs after this
        assert mode != "sigkill-controller"
"""
MARKER_CONFTEST = """
    import os

    import pytest

    import framework.fixtures.core as core

    MODE = os.environ.get("INNER_MODE", "")


    def _broken_scrub(root):
        raise OSError("simulated allure-results scrub failure")


    if MODE == "allure-scrub-fails":
        core.scrub_text_files = _broken_scrub


    @pytest.hookimpl(tryfirst=True)
    def pytest_sessionfinish(session):
        if MODE == "crash-before-scrub" and not os.environ.get("PYTEST_XDIST_WORKER"):
            os._exit(1)  # the controller dies before the framework's (trylast) scrub
"""


def _marker_run(project: Path, mode: str, *extra: str) -> subprocess.CompletedProcess[str]:
    return _pytest(project, *REPORTS, "--alluredir", "out/allure", *extra, INNER_MODE=mode)


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.parametrize(("mode", "rc"), [("clean", 0), ("fail", 1)])
def test_marker_written_after_clean_run_and_ordinary_failure(inner_project: Path, mode: str, rc: int) -> None:
    _setup(inner_project, MARKER_TESTS, MARKER_CONFTEST)
    run = _marker_run(inner_project, mode)
    assert run.returncode == rc, run.stdout + run.stderr
    assert _records(inner_project) == []
    data = _assert_marker_clean(inner_project, _values(inner_project))
    assert data["exitstatus"] == rc
    assert data["scrubbed"] == {"traces": "out/pw", "allure_results": "out/allure"}


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.parametrize(
    ("mode", "record"),
    [("corrupt-trace", "trace-scrub-failed::"), ("allure-scrub-fails", "allure-scrub-failed::out/allure")],
)
def test_marker_absent_after_scrub_failure(inner_project: Path, mode: str, record: str) -> None:
    _setup(inner_project, MARKER_TESTS, MARKER_CONFTEST)
    assert _marker_run(inner_project, "clean").returncode == 0
    assert _marker(inner_project).is_file()  # control: the previous run left a marker
    run = _marker_run(inner_project, mode)
    assert run.returncode == 1, run.stdout + run.stderr
    assert not _marker(inner_project).exists()  # deleted at session start, not written after the failure
    assert any(r.startswith(f"{INTEGRITY}{record}") for r in _records(inner_project)), _records(inner_project)
    assert _gate(inner_project / "test-results/results.json").returncode == 3
    if mode == "allure-scrub-fails":
        assert [p for p in (inner_project / "out/allure").rglob("*") if p.is_file()] == []  # never left raw


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.parametrize("mode", ["crash-before-scrub", "sigkill-controller"])
def test_marker_absent_when_controller_dies_before_scrub(inner_project: Path, mode: str) -> None:
    """Serial runs: no xdist workers or browsers are left behind by the dying controller."""
    _setup(inner_project, MARKER_TESTS, MARKER_CONFTEST)
    assert _marker_run(inner_project, "clean").returncode == 0
    assert _marker(inner_project).is_file()  # control: the previous run left a marker
    run = _marker_run(inner_project, mode, "-k", "side_effects or ordinary")
    assert run.returncode == (1 if mode == "crash-before-scrub" else -9), run.stdout + run.stderr
    assert not _marker(inner_project).exists()


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.parametrize("option", ["--collect-only", "--setup-only", "--setup-plan"])
def test_marker_not_written_without_test_execution(inner_project: Path, option: str) -> None:
    _setup(inner_project, MARKER_TESTS, MARKER_CONFTEST)
    assert _marker_run(inner_project, "clean").returncode == 0
    previous = _marker(inner_project).read_text()  # control: a real run writes it
    run = _marker_run(inner_project, "clean", option)
    assert run.returncode == 0, run.stdout + run.stderr
    if option == "--collect-only":
        assert _marker(inner_project).read_text() == previous  # untouched, like results.json
        _marker(inner_project).unlink()
        assert _marker_run(inner_project, "clean", option).returncode == 0
    assert not _marker(inner_project).exists()  # setup-only/plan invalidate it; none of them writes it


# --- AC3: worker-tracking state does not leak into the next in-process session ------------------------------


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_in_process_session_does_not_inherit_worker_state(inner_project: Path) -> None:
    """Leftovers of an earlier session (a worker that never handed over, a test still marked running, a
    result row) must not reach the next session's results.json or block its marker."""
    _setup(inner_project, SINGLE_TEST)
    script = textwrap.dedent(
        """
        import pytest

        import framework.fixtures.core as core

        core._WORKERS_UP.add("gw9")
        core._IN_PROGRESS.add("test_ghost.py::test_running")
        core._RESULTS["test_ghost.py::test_ghost"] = {"test": "test_ghost.py::test_ghost", "outcome": "failed"}
        core._STREAMED.add("streamed-by-an-earlier-session")
        raise SystemExit(int(pytest.main(["-p", "no:cacheprovider", "-q", "test_inner.py"])))
        """
    )
    (inner_project / "drive.py").write_text(script)
    run = _run(inner_project, [sys.executable, "drive.py"])
    assert run.returncode == 0, run.stdout + run.stderr
    assert [t["test"] for t in _results(inner_project)["tests"]] == ["test_inner.py::test_x"]
    assert _marker(inner_project).is_file()


NESTED_TESTS = """
    import signal
    from pathlib import Path

    import pytest


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_a_ordinary_failure():
        assert 1 == 2, "an ordinary failure before the nested session"


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_b_runs_nested_session(monkeypatch):
        monkeypatch.chdir(Path("nested").resolve())
        # pytest-playwright soft assertions do not support a nested session; the nested test needs no browser
        assert pytest.main(["-p", "no:cacheprovider", "-p", "no:playwright", "-q", "test_nested.py"]) == 0
        handler = signal.getsignal(signal.SIGTERM)  # the outer session's handler: still active, not deferred
        with pytest.raises(KeyboardInterrupt):
            handler(signal.SIGTERM, None)


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_c_after():
        assert Path("nested/test-results/results.json").is_file()
"""


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_nested_in_process_session_keeps_outer_state(inner_project: Path) -> None:
    """A session nested in a running test (pytester style) gets its own state and gives the outer one back."""
    _setup(inner_project, NESTED_TESTS)
    nested = inner_project / "nested"
    nested.mkdir()
    (nested / "pytest.ini").write_text(INNER_INI)
    (nested / "conftest.py").write_text(INNER_CONFTEST)
    (nested / "test_nested.py").write_text(textwrap.dedent(SINGLE_TEST))
    run = _pytest(inner_project, "test_inner.py")
    assert run.returncode == 1, run.stdout + run.stderr
    outcomes = {t["test"]: t["outcome"] for t in _results(inner_project)["tests"]}
    assert outcomes == {
        "test_inner.py::test_a_ordinary_failure": "failed",  # not wiped by the nested session
        "test_inner.py::test_b_runs_nested_session": "passed",
        "test_inner.py::test_c_after": "passed",  # and no nested test leaked in
    }
    assert _marker(inner_project).is_file()
    assert [t["test"] for t in _results(nested)["tests"]] == ["test_nested.py::test_x"]


# --- T-018: a second interrupt signal is deferred until scrubbing is done; the third aborts --------------------

# The first SIGINT comes from the controller's own logfinish hook once every echo test has reported (serial or
# -n 2); the later ones from the controller's own tryfirst pytest_sessionfinish, i.e. during session end before
# xdist's worker teardown and the scrub. Fixed points in the controller process: no timing.
REPEAT_CONFTEST = """
    import os
    import signal

    import pytest

    _finished = []


    def pytest_runtest_logfinish(nodeid, location):
        if os.environ.get("PYTEST_XDIST_WORKER") or "echo" not in nodeid:
            return
        _finished.append(nodeid)
        if len(_finished) == 5:
            os.kill(os.getpid(), signal.SIGINT)  # first Ctrl-C


    @pytest.hookimpl(tryfirst=True)
    def pytest_sessionfinish(session):
        if os.environ.get("PYTEST_XDIST_WORKER"):
            return
        for _ in range(int(os.environ["LATE_SIGINTS"])):
            os.kill(os.getpid(), signal.SIGINT)  # Ctrl-C pressed again while the run is ending
"""
DEFERRED_NOTICE = "SIGINT received while the run is being interrupted or is ending: deferred"


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.parametrize("workers", ["0", "2"])
def test_second_sigint_during_session_end_is_deferred(inner_project: Path, workers: str) -> None:
    """Ctrl-C twice: the second press must not abort the scrub, results.json or the marker decision."""
    _setup(inner_project, ECHO_TESTS, REPEAT_CONFTEST)
    run = _pytest(inner_project, "-n", workers, *ARTIFACTS, LATE_SIGINTS="1")
    _assert_scrubbed_interrupt(inner_project, run, ECHOED)  # exit 2, 0 tokens, results.json, gate 3, marker rule
    assert DEFERRED_NOTICE in run.stderr
    assert "1 interrupt signal(s) were deferred" in run.stdout
    if workers == "0":
        assert _marker(inner_project).is_file()  # serial: every secret known in-process, scrub completed


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_third_interrupt_signal_aborts_without_marker(inner_project: Path) -> None:
    """Ctrl-C three times: the second is deferred (with a notice), the third aborts at once; no marker."""
    _setup(inner_project, ECHO_TESTS, REPEAT_CONFTEST)
    run = _pytest(inner_project, *ARTIFACTS, LATE_SIGINTS="2")
    output = run.stdout + run.stderr
    assert run.returncode != 0, output
    assert run.stderr.count(DEFERRED_NOTICE) == 1, output  # the second signal, deferred
    assert "Send 1 more interrupt signal(s) to abort without scrubbing." in run.stderr
    assert "SIGINT received (interrupt signal 3): aborting" in output  # the third
    assert not _marker(inner_project).exists()  # aborted before the scrub: never marked clean
    assert not (inner_project / "test-results/results.json").exists()


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_sigint_handler_installed_only_over_default_and_restored(inner_project: Path) -> None:
    """SIGINT gets the same handler rules as SIGTERM: default only, main thread only, restored afterwards."""
    _setup(inner_project, SINGLE_TEST)
    script = textwrap.dedent(
        """
        import json
        import signal
        import threading

        import pytest

        seen = {}


        def custom(signum, frame):
            seen["custom-called"] = True


        def describe(handler):
            if handler is signal.default_int_handler:
                return "python-default"
            if handler is signal.SIG_DFL:
                return "SIG_DFL"
            if handler is custom:
                return "custom"
            return "framework" if getattr(handler, "__module__", "") == "framework.fixtures.core" else repr(handler)


        class Probe:
            def __init__(self, key, calls=0):
                self.key = key
                self.calls = calls

            def pytest_runtest_call(self, item):
                row = {"int": describe(signal.getsignal(signal.SIGINT))}
                row["term"] = describe(signal.getsignal(signal.SIGTERM))
                handler = signal.getsignal(signal.SIGINT)
                outcomes = []
                for _ in range(self.calls):  # call the installed handler directly: 1st raises, 2nd defers, 3rd raises
                    try:
                        handler(signal.SIGINT, None)
                        outcomes.append("deferred")
                    except KeyboardInterrupt:
                        outcomes.append("KeyboardInterrupt")
                row["outcomes"] = outcomes
                seen[self.key] = row


        args = ["-p", "no:cacheprovider", "-q", "test_inner.py"]
        seen["rc-default"] = int(pytest.main(args, plugins=[Probe("default-run")]))
        seen["after-default"] = describe(signal.getsignal(signal.SIGINT))
        seen["rc-calls"] = int(pytest.main(args, plugins=[Probe("calls-run", calls=3)]))
        seen["after-calls"] = describe(signal.getsignal(signal.SIGINT))
        signal.signal(signal.SIGINT, custom)
        seen["rc-custom"] = int(pytest.main(args, plugins=[Probe("custom-run")]))
        seen["after-custom"] = describe(signal.getsignal(signal.SIGINT))
        signal.signal(signal.SIGINT, signal.default_int_handler)
        result = {}
        def run_in_thread():
            result["rc"] = int(pytest.main(args, plugins=[Probe("thread-run")]))


        worker = threading.Thread(target=run_in_thread)
        worker.start()
        worker.join()
        seen["rc-thread"] = result["rc"]
        seen["after-thread"] = describe(signal.getsignal(signal.SIGINT))
        print("SEEN=" + json.dumps(seen))
        """
    )
    (inner_project / "drive.py").write_text(script)
    run = _run(inner_project, [sys.executable, "drive.py"])
    line = next((x for x in run.stdout.splitlines() if x.startswith("SEEN=")), None)
    assert line is not None, run.stdout + run.stderr
    seen = json.loads(line.removeprefix("SEEN="))
    assert seen["default-run"] == {"int": "framework", "term": "framework", "outcomes": []}
    assert (seen["rc-default"], seen["after-default"]) == (0, "python-default")  # restored at session end
    assert seen["calls-run"]["outcomes"] == ["KeyboardInterrupt", "deferred", "KeyboardInterrupt"]
    assert seen["rc-calls"] == 2  # a deferred signal => the run is reported as interrupted
    assert seen["after-calls"] == "python-default"
    assert seen["custom-run"] == {"int": "custom", "term": "framework", "outcomes": []}  # someone else's: kept
    assert (seen["rc-custom"], seen["after-custom"]) == (0, "custom")
    assert seen["thread-run"] == {"int": "python-default", "term": "SIG_DFL", "outcomes": []}  # not main thread
    assert (seen["rc-thread"], seen["after-thread"]) == (0, "python-default")


# --- T-018: --debug / PYTEST_DEBUG together with --alluredir prints a visible warning ------------------------

DEBUG_WARNING = "--debug is active together with --alluredir"
PYTEST_DEBUG_WARNING = "PYTEST_DEBUG is set together with --alluredir"


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.parametrize("source", ["cli-flag", "cli-file", "ini-addopts", "env-pytest-debug"])
def test_debug_with_alluredir_warns(inner_project: Path, source: str) -> None:
    """The debug trace holds xdist's serialised reports with streamed secrets; warn whenever Allure is kept too."""
    _setup(inner_project, SINGLE_TEST)
    args: list[str] = []
    env: dict[str, str] = {}
    expected = DEBUG_WARNING
    if source == "cli-flag":
        args = ["--debug"]
    elif source == "cli-file":
        args = ["--debug=custom-debug.log"]
    elif source == "ini-addopts":
        (inner_project / "pytest.ini").write_text(INNER_INI + "addopts = --debug=ini-debug.log\n")
    else:
        env = {"PYTEST_DEBUG": "1"}
        expected = PYTEST_DEBUG_WARNING
    run = _pytest(inner_project, *args, "--alluredir", "out/allure", **env)
    assert run.returncode == 0, run.stdout[-2000:] + run.stderr[-2000:]
    summary = run.stdout.split("secret masking", 1)
    assert len(summary) == 2, run.stdout[-2000:]  # the warning section of the terminal summary
    assert f"WARNING: {expected}" in summary[1]
    assert "UNMASKED" in summary[1]
    if source == "cli-file":
        assert "'custom-debug.log'" in summary[1]  # names the file to delete
    control = _pytest(inner_project, *args, **env)  # same debug setting without --alluredir: no warning
    assert control.returncode == 0, control.stdout[-2000:]
    assert "together with --alluredir" not in control.stdout + control.stderr
    for log in inner_project.glob("*debug*.log"):
        log.unlink()  # unscrubbed debug logs never outlive the test (tmp_path anyway)
