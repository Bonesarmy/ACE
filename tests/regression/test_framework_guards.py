"""Framework guards: results.json lifecycle + gate (AC1), report redaction (B1), fail-fast, lock overlaps (AC4).

Inner pytest runs execute in a subprocess inside tmp_path, so the real test-results/ is never touched
and the outer run's state (including xdist) is not shared.
"""

import importlib.util
import json
import os
import subprocess
import sys
import textwrap
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import pytest

from framework.config.settings import CREDENTIAL_VARS

pytestmark = [pytest.mark.regression]

ROOT = Path(__file__).resolve().parents[2]


def _load_overlaps() -> Callable[[str, str], bool]:
    """scripts/ is not a package (CLI scripts), so load tasks.py by path."""
    spec = importlib.util.spec_from_file_location("tasks_cli", ROOT / "scripts/tasks.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    fn: Callable[[str, str], bool] = module.overlaps
    return fn


overlaps = _load_overlaps()
INNER_INI = "[pytest]\nmarkers =\n    req(*ids): requirement\n    risk(*ids): risk\n    defect(*ids): defect\n"
INNER_TESTS = """
    from pathlib import Path

    import pytest


    @pytest.mark.defect("DEF-010")
    @pytest.mark.parametrize("engine", ["chromium"])
    def test_ok(engine):
        assert engine == "chromium"


    @pytest.mark.defect("DEF-010")
    @pytest.mark.parametrize("engine", ["chromium"])
    def test_interrupted(engine):
        raise KeyboardInterrupt  # what pytest sees when the run gets SIGINT


    @pytest.mark.req("REQ-NFR-SEC-05")
    def test_uses_settings(settings):
        Path("body-ran").touch()
        assert settings.standard_password == "not-the-configured-password"
"""
# A previous "good" run that must never be gated again once a new run starts.
STALE_TEST = {"test": "t.py::t[chromium]", "outcome": "passed", "trace": "REQ-AUTH-01"}
STALE = {"meta": {"exitstatus": 0}, "tests": [STALE_TEST]}


def _env(**extra: str) -> dict[str, str]:
    drop = (*CREDENTIAL_VARS, "BASE_URL")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "GATE_")) and k not in drop}
    return {**env, "PYTHONPATH": str(ROOT), **extra}


def _project(tmp_path: Path, stale: bool = False) -> Path:
    (tmp_path / "pytest.ini").write_text(INNER_INI)
    (tmp_path / "conftest.py").write_text('pytest_plugins = ["framework.fixtures.core"]\n')
    (tmp_path / "test_inner.py").write_text(textwrap.dedent(INNER_TESTS))
    if stale:
        (tmp_path / "test-results").mkdir()
        (tmp_path / "test-results/results.json").write_text(json.dumps(STALE))
    return tmp_path


def _pytest(project: Path, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *args]
    return subprocess.run(cmd, cwd=project, env=_env(**env), capture_output=True, text=True, timeout=120, check=False)


def _gate(results: Path) -> subprocess.CompletedProcess[str]:
    cmd = [sys.executable, "scripts/quality_gate.py", str(results)]
    return subprocess.run(cmd, cwd=ROOT, env=_env(), capture_output=True, text=True, timeout=60, check=False)


def _assert_insufficient(results: Path) -> None:
    gate = _gate(results)
    assert gate.stdout.startswith(("QUALITY GATE RECOMMENDATION: INSUFFICIENT EVIDENCE", "INSUFFICIENT EVIDENCE")), (
        gate.stdout
    )
    assert gate.returncode == 3


# --- AC1: results.json lifecycle -> INSUFFICIENT EVIDENCE --------------------------------------------


@pytest.mark.defect("DEF-010")
def test_zero_selected_replaces_stale_results(tmp_path: Path) -> None:
    project = _project(tmp_path, stale=True)
    run = _pytest(project, "-k", "matches_nothing")
    assert run.returncode == 5, run.stdout
    data = json.loads((project / "test-results/results.json").read_text())
    assert data["tests"] == []
    _assert_insufficient(project / "test-results/results.json")


@pytest.mark.defect("DEF-010")
@pytest.mark.parametrize("flag", ["--setup-plan", "--setup-only"])
def test_run_without_test_bodies_leaves_no_results(tmp_path: Path, flag: str) -> None:
    project = _project(tmp_path, stale=True)
    run = _pytest(project, flag, "-k", "test_ok")
    assert run.returncode == 0, run.stdout
    assert not (project / "test-results/results.json").exists(), "stale or body-less results must not survive"
    _assert_insufficient(project / "test-results/results.json")


@pytest.mark.defect("DEF-010")
def test_interrupted_run_is_not_counted_as_passed(tmp_path: Path) -> None:
    project = _project(tmp_path)
    run = _pytest(project, "-k", "test_ok or test_interrupted")
    assert run.returncode == 2, run.stdout
    data = json.loads((project / "test-results/results.json").read_text())
    outcomes = {t["test"]: t["outcome"] for t in data["tests"]}
    assert data["meta"]["exitstatus"] == 2
    assert outcomes["test_inner.py::test_ok[chromium]"] == "passed"
    assert outcomes["test_inner.py::test_interrupted[chromium]"] != "passed"
    _assert_insufficient(project / "test-results/results.json")


@pytest.mark.defect("DEF-010")
@pytest.mark.parametrize("exitstatus", [2, 3, 4])
def test_gate_rejects_interrupted_errored_or_misused_runs(tmp_path: Path, exitstatus: int) -> None:
    results = tmp_path / "results.json"
    meta = {"exitstatus": exitstatus}
    results.write_text(json.dumps({"meta": meta, "tests": [STALE_TEST]}))
    _assert_insufficient(results)


@pytest.mark.defect("DEF-010")
def test_gate_rejects_tests_without_a_call_phase(tmp_path: Path) -> None:
    results = tmp_path / "results.json"
    tests = [STALE_TEST, {"test": "t.py::cut[chromium]", "outcome": "incomplete", "trace": ""}]
    results.write_text(json.dumps({"meta": {"exitstatus": 0}, "tests": tests}))
    _assert_insufficient(results)


# --- B1 / DEF-008: configured passwords never reach failure reports ---------------------------------


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.defect("DEF-008")
def test_failure_reports_do_not_contain_configured_password(tmp_path: Path) -> None:
    secret = f"B1-{uuid4().hex}"
    project = _project(tmp_path)
    reports = ["--junitxml", "out/junit.xml", "--html", "out/report.html", "--self-contained-html"]
    run = _pytest(project, "-k", "test_uses_settings", *reports, "--alluredir", "out/allure", STANDARD_PASSWORD=secret)
    assert run.returncode == 1, run.stdout  # the inner test really failed with a traceback
    assert "[REDACTED]" in (project / "out/junit.xml").read_text()
    leaks = [str(p) for p in project.rglob("*") if p.is_file() and secret.encode() in p.read_bytes()]
    assert leaks == []
    assert secret not in run.stdout + run.stderr


# --- N1: real target without credentials stops before any test runs ---------------------------------


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.parametrize("missing", ["unset", "empty"])
def test_real_target_without_credentials_stops_session(tmp_path: Path, missing: str) -> None:
    project = _project(tmp_path, stale=True)
    creds = {v: "" for v in CREDENTIAL_VARS} if missing == "empty" else {}
    run = _pytest(project, "-k", "test_uses_settings", BASE_URL="https://target.invalid", **creds)
    assert run.returncode == 4, run.stdout + run.stderr
    assert "BASE_URL is set but credentials are missing" in run.stderr
    assert not (project / "body-ran").exists()
    assert json.loads((project / "test-results/results.json").read_text())["meta"]["exitstatus"] == 4
    _assert_insufficient(project / "test-results/results.json")


# --- AC4: directory-aware file locks ---------------------------------------------------------------
# Traces to T-008 review finding 4 (provisional ID, pending Test Lead decision; no requirement covers locks).


@pytest.mark.defect("T-008-F4")
@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("tests/ui", "tests/ui/test_auth.py", True),
        ("tests/ui/test_auth.py", "tests/ui", True),
        ("tests/ui", "tests/uix", False),
        ("tests/uix/test_a.py", "tests/ui", False),
        ("framework/fixtures/core.py", "framework/fixtures/core.py", True),
        ("tests/ui/", "tests/ui", True),
        ("tests/ui/", "tests/ui/test_auth.py", True),
        ("tests/ui/", "tests/uix/", False),
        ("README.md", "README.mdx", False),
    ],
)
def test_lock_overlaps(a: str, b: str, expected: bool) -> None:
    assert overlaps(a, b) is expected
