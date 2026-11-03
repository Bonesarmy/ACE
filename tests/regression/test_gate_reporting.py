"""Gate and summary reporting over fixture results.json files (T-012, T-017).

Both scripts run as subprocesses with the fixture path as argument. The gate reads docs/requirements.json relative
to the working directory, so every run uses the repository root as cwd. Fixtures live under tmp_path; the real
test-results/ is never read or written.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

pytestmark = [pytest.mark.regression]

ROOT = Path(__file__).resolve().parents[2]
REQUIREMENTS = sorted(json.loads((ROOT / "docs/requirements.json").read_text())["requirements"])
PREFIX = "EVIDENCE-INTEGRITY::"
SCRUB = f"{PREFIX}trace-scrub-failed::test-results/traces/x.zip"
SCRUB_MSG = "trace could not be scrubbed of secrets (bad zip); file deleted; this run is not clean evidence"
HANDOVER = f"{PREFIX}worker-handover-missing::gw0"
HANDOVER_MSG = "worker gw0 ended without handing over its secrets"
REMOVED = f"{PREFIX}allure-results-removed::allure-results"
REMOVED_MSG = "allure-results removed because a test was still running"


def _rec(name: str, outcome: str = "passed", trace: str = "", **extra: Any) -> dict[str, Any]:
    return {"test": name, "outcome": outcome, "duration": 1.5, "trace": trace, "markers": "", **extra}


def _synthetic(name: str, message: str) -> dict[str, Any]:
    return _rec(name, "incomplete", duration=0.0, synthetic=True, message=message)


def _clean_tests() -> list[dict[str, Any]]:
    """Two passing chromium tests that between them cover every requirement."""
    half = len(REQUIREMENTS) // 2
    return [
        _rec("tests/a.py::test_a[chromium]", trace=",".join(REQUIREMENTS[:half])),
        _rec("tests/a.py::test_b[chromium]", trace=",".join(REQUIREMENTS[half:])),
    ]


def _write(tmp_path: Path, tests: list[dict[str, Any]], exitstatus: int = 0) -> Path:
    path = tmp_path / "results.json"
    meta = {"args": ["--browser", "chromium"], "workers": 1, "exitstatus": exitstatus}
    path.write_text(json.dumps({"meta": meta, "tests": tests}))
    return path


def _run(script: str, path: Path, **env: str) -> subprocess.CompletedProcess[str]:
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GATE_")}
    clean.update(env)
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / script), str(path)],
        cwd=ROOT,
        env=clean,
        capture_output=True,
        text=True,
        timeout=60,
    )


def _gate(path: Path, **env: str) -> subprocess.CompletedProcess[str]:
    return _run("quality_gate.py", path, **env)


def _summary(path: Path) -> subprocess.CompletedProcess[str]:
    return _run("summarise_results.py", path)


# ---- verdicts and exit codes without synthetic records (unchanged behaviour; guards of the DEF-017 change) ----


@pytest.mark.defect("DEF-017")
def test_gate_ready(tmp_path: Path) -> None:
    r = _gate(_write(tmp_path, _clean_tests()))
    assert r.returncode == 0, r.stdout
    assert "RECOMMENDATION: READY\n" in r.stdout


@pytest.mark.defect("DEF-017")
def test_gate_ready_with_risks_uncovered_requirement(tmp_path: Path) -> None:
    tests = _clean_tests()
    tests[0]["trace"] = ""
    r = _gate(_write(tmp_path, tests))
    assert r.returncode == 0, r.stdout
    assert "RECOMMENDATION: READY WITH RISKS" in r.stdout
    assert "requirements without a passing test" in r.stdout


@pytest.mark.defect("DEF-017")
def test_gate_ready_with_risks_skip_ratio(tmp_path: Path) -> None:
    tests = [*_clean_tests(), _rec("tests/a.py::test_c[chromium]", "skipped")]
    r = _gate(_write(tmp_path, tests))
    assert r.returncode == 0, r.stdout
    assert "READY WITH RISKS" in r.stdout
    assert "skip ratio 1/3" in r.stdout


@pytest.mark.defect("DEF-017")
def test_gate_not_ready_on_failure(tmp_path: Path) -> None:
    r = _gate(_write(tmp_path, [*_clean_tests(), _rec("tests/a.py::test_f[chromium]", "failed")], exitstatus=1))
    assert r.returncode == 1, r.stdout
    assert "NOT READY" in r.stdout
    assert "failure: tests/a.py::test_f[chromium]" in r.stdout


@pytest.mark.defect("DEF-017")
def test_gate_not_ready_names_critical_failure(tmp_path: Path) -> None:
    crit = _rec("tests/a.py::test_f[chromium]", "error", markers="critical")
    r = _gate(_write(tmp_path, [*_clean_tests(), crit], exitstatus=1))
    assert r.returncode == 1, r.stdout
    assert "CRITICAL failure: tests/a.py::test_f[chromium]" in r.stdout


@pytest.mark.defect("DEF-017")
@pytest.mark.defect("DEF-010")
def test_gate_insufficient_when_no_file(tmp_path: Path) -> None:
    r = _gate(tmp_path / "missing.json")
    assert r.returncode == 3
    assert "INSUFFICIENT EVIDENCE: no execution records found" in r.stdout


@pytest.mark.defect("DEF-017")
def test_gate_insufficient_when_too_few_executed(tmp_path: Path) -> None:
    r = _gate(_write(tmp_path, _clean_tests()), GATE_MIN_EXECUTED="5")
    assert r.returncode == 3, r.stdout
    assert "only 2 tests executed (< 5)" in r.stdout


@pytest.mark.defect("DEF-017")
def test_gate_insufficient_when_required_browser_missing(tmp_path: Path) -> None:
    r = _gate(_write(tmp_path, _clean_tests()), GATE_REQUIRED_BROWSERS="chromium,firefox")
    assert r.returncode == 3, r.stdout
    assert "required browsers not executed: ['firefox']" in r.stdout


# ---- DEF-010 triggers: runs without test bodies and real incomplete tests ----


@pytest.mark.defect("DEF-010")
@pytest.mark.parametrize(("status", "label"), [(2, "interrupted"), (3, "internal error"), (4, "usage error")])
def test_gate_insufficient_on_aborted_exit_status(tmp_path: Path, status: int, label: str) -> None:
    r = _gate(_write(tmp_path, _clean_tests(), exitstatus=status))
    assert r.returncode == 3, r.stdout
    assert f"exit status {status} ({label})" in r.stdout


@pytest.mark.defect("DEF-010")
def test_gate_insufficient_on_incomplete_real_test(tmp_path: Path) -> None:
    tests = [*_clean_tests(), _rec("tests/a.py::test_i[chromium]", "incomplete")]
    r = _gate(_write(tmp_path, tests))
    assert r.returncode == 3, r.stdout
    assert "1 test(s) never reached the call phase" in r.stdout
    assert "tests/a.py::test_i[chromium]" in r.stdout


# ---- the gate names synthetic evidence-integrity records ----


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.defect("DEF-017")
@pytest.mark.parametrize(
    "records",
    [
        [(SCRUB, SCRUB_MSG)],
        [(HANDOVER, HANDOVER_MSG), (REMOVED, REMOVED_MSG)],
    ],
    ids=["trace-scrub-failed", "handover-and-removal"],
)
def test_gate_names_integrity_records_with_message(tmp_path: Path, records: list[tuple[str, str]]) -> None:
    tests = [*_clean_tests(), *(_synthetic(n, m) for n, m in records)]
    r = _gate(_write(tmp_path, tests))
    assert r.returncode == 3, r.stdout
    assert "RECOMMENDATION: INSUFFICIENT EVIDENCE" in r.stdout
    assert f"{len(records)} evidence-integrity record(s)" in r.stdout
    for name, message in records:
        assert f"{name}: {message}" in r.stdout
    # the generic reason is reserved for genuinely incomplete real tests
    assert "never reached the call phase" not in r.stdout


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_gate_keeps_generic_reason_for_real_incomplete_next_to_integrity_record(tmp_path: Path) -> None:
    tests = [*_clean_tests(), _rec("tests/a.py::test_i[chromium]", "incomplete"), _synthetic(SCRUB, SCRUB_MSG)]
    r = _gate(_write(tmp_path, tests))
    assert r.returncode == 3, r.stdout
    assert "1 test(s) never reached the call phase: ['tests/a.py::test_i[chromium]']" in r.stdout
    assert f"{SCRUB}: {SCRUB_MSG}" in r.stdout


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_gate_synthetic_record_overrides_otherwise_ready_and_not_ready(tmp_path: Path) -> None:
    ready = _gate(_write(tmp_path, [*_clean_tests(), _synthetic(SCRUB, SCRUB_MSG)]))
    assert ready.returncode == 3, ready.stdout
    failing = [*_clean_tests(), _rec("tests/a.py::test_f[chromium]", "failed"), _synthetic(SCRUB, SCRUB_MSG)]
    r = _gate(_write(tmp_path, failing, exitstatus=1))
    assert r.returncode == 3, r.stdout
    assert "failure: tests/a.py::test_f[chromium]" in r.stdout  # still reported


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_gate_synthetic_record_is_not_a_test_or_a_browser_run(tmp_path: Path) -> None:
    # A synthetic record named like a chromium test must not satisfy the browser requirement.
    fake = _synthetic("EVIDENCE-INTEGRITY::x[chromium]", "m")
    r = _gate(_write(tmp_path, [_rec("tests/a.py::test_a[firefox]"), fake]))
    assert r.returncode == 3, r.stdout
    assert "required browsers not executed: ['chromium']" in r.stdout


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_gate_falls_back_to_prefix_when_synthetic_field_missing(tmp_path: Path) -> None:
    legacy = _rec(SCRUB, "incomplete", message=SCRUB_MSG)
    r = _gate(_write(tmp_path, [*_clean_tests(), legacy]))
    assert r.returncode == 3, r.stdout
    assert f"{SCRUB}: {SCRUB_MSG}" in r.stdout
    assert "never reached the call phase" not in r.stdout


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_gate_explicit_false_synthetic_is_a_real_test(tmp_path: Path) -> None:
    real = _rec("tests/a.py::test_i[chromium]", "incomplete", synthetic=False)
    r = _gate(_write(tmp_path, [*_clean_tests(), real]))
    assert r.returncode == 3, r.stdout
    assert "never reached the call phase" in r.stdout
    assert "evidence-integrity" not in r.stdout


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_gate_synthetic_false_with_integrity_name_is_a_real_failure(tmp_path: Path) -> None:
    real = _rec(f"{PREFIX}looks-synthetic[chromium]", "failed", synthetic=False)
    r = _gate(_write(tmp_path, [*_clean_tests(), real], exitstatus=1))
    assert r.returncode == 1, r.stdout
    assert "NOT READY" in r.stdout
    assert f"failure: {PREFIX}looks-synthetic[chromium]" in r.stdout
    assert "evidence-integrity" not in r.stdout


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_gate_synthetic_record_without_message(tmp_path: Path) -> None:
    rec = _synthetic(SCRUB, "x")
    del rec["message"]
    r = _gate(_write(tmp_path, [*_clean_tests(), rec]))
    assert r.returncode == 3, r.stdout
    assert f" - {SCRUB}: (no message)\n" in r.stdout


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.parametrize(("status", "label"), [(2, "interrupted"), (3, "internal error"), (4, "usage error")])
def test_gate_exit_status_with_synthetic_records_lists_both(tmp_path: Path, status: int, label: str) -> None:
    tests = [*_clean_tests(), _synthetic(HANDOVER, HANDOVER_MSG)]
    r = _gate(_write(tmp_path, tests, exitstatus=status))
    assert r.returncode == 3, r.stdout
    assert f"pytest run ended with exit status {status} ({label})" in r.stdout
    assert f"{HANDOVER}: {HANDOVER_MSG}" in r.stdout
    assert "never reached the call phase" not in r.stdout


# ---- Markdown safety of record names and messages ----

NASTY = "bad | pipe\nsecond `tick` line\r\n\tthird"
NASTY_ONE_LINE = "bad \\| pipe second \\`tick\\` line third"
NASTY_NAME = f"{PREFIX}n|a\nme"
NASTY_NAME_ONE_LINE = f"{PREFIX}n\\|a me"


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_summary_record_text_is_one_markdown_safe_line(tmp_path: Path) -> None:
    r = _summary(_write(tmp_path, [*_clean_tests(), _synthetic(NASTY_NAME, NASTY)]))
    lines = r.stdout.splitlines()
    heading = lines.index("## EVIDENCE INTEGRITY: this run is not clean evidence")
    # intro line plus exactly one bullet: nothing was split onto extra lines
    assert len(lines[heading + 1 :]) == 2
    assert lines[-1] == f"- {NASTY_NAME_ONE_LINE}: {NASTY_ONE_LINE}"


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_gate_record_text_is_one_markdown_safe_line(tmp_path: Path) -> None:
    r = _gate(_write(tmp_path, [*_clean_tests(), _synthetic(NASTY_NAME, NASTY)]))
    assert r.returncode == 3, r.stdout
    lines = [line for line in r.stdout.splitlines() if line.startswith(f" - {PREFIX}")]
    assert lines == [f" - {NASTY_NAME_ONE_LINE}: {NASTY_ONE_LINE}"]


# ---- the summary ----


@pytest.mark.defect("DEF-017")
@pytest.mark.defect("DEF-010")
def test_summary_no_file_says_no_tests_run(tmp_path: Path) -> None:
    r = _summary(tmp_path / "missing.json")
    assert r.returncode == 2
    assert "NO TESTS HAVE BEEN RUN" in r.stdout


@pytest.mark.defect("DEF-017")
def test_summary_counts_clean_run_without_integrity_section(tmp_path: Path) -> None:
    tests = [
        *_clean_tests(),
        _rec("tests/a.py::test_f[chromium]", "failed"),
        _rec("tests/a.py::test_s[chromium]", "skipped"),
    ]
    r = _summary(_write(tmp_path, tests, exitstatus=1))
    assert r.returncode == 0, r.stderr
    assert "Executed: 4  passed: 2  failed: 1  error: 0  skipped: 1  xfailed: 0" in r.stdout
    assert "Total duration (sum of test time): 6.0s" in r.stdout
    assert "  chromium    failed=1  passed=2  skipped=1\n" in r.stdout
    assert "FAILED: tests/a.py::test_f[chromium]" in r.stdout
    assert "EVIDENCE INTEGRITY" not in r.stdout


@pytest.mark.defect("DEF-017")
@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_summary_excludes_synthetic_records_and_lists_them(tmp_path: Path) -> None:
    synth = [_synthetic(SCRUB, SCRUB_MSG), _synthetic(HANDOVER, HANDOVER_MSG), _synthetic(REMOVED, REMOVED_MSG)]
    # a bracketed name would land in a browser row if the record were counted
    synth.append(_synthetic("EVIDENCE-INTEGRITY::x[firefox]", "m"))
    r = _summary(_write(tmp_path, [*_clean_tests(), *synth]))
    assert r.returncode == 0, r.stderr
    counts, _, section = r.stdout.partition("## EVIDENCE INTEGRITY")
    assert "Executed: 2  passed: 2  failed: 0  error: 0  skipped: 0  xfailed: 0" in counts
    assert "Total duration (sum of test time): 3.0s" in counts
    assert "incomplete" not in counts
    assert "firefox" not in counts
    assert "no-browser" not in counts
    assert "not clean evidence" in section
    for name, message in [(SCRUB, SCRUB_MSG), (HANDOVER, HANDOVER_MSG), (REMOVED, REMOVED_MSG)]:
        assert f"- {name}: {message}" in section


@pytest.mark.defect("DEF-017")
@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_summary_run_with_only_integrity_records_reports_zero_executed(tmp_path: Path) -> None:
    r = _summary(_write(tmp_path, [_synthetic(HANDOVER, HANDOVER_MSG)], exitstatus=2))
    assert r.returncode == 0, r.stderr
    assert "Executed: 0  passed: 0" in r.stdout
    assert f"- {HANDOVER}: {HANDOVER_MSG}" in r.stdout


@pytest.mark.defect("DEF-017")
@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_summary_falls_back_to_prefix_when_synthetic_field_missing(tmp_path: Path) -> None:
    legacy = _rec(SCRUB, "incomplete", message=SCRUB_MSG)
    r = _summary(_write(tmp_path, [*_clean_tests(), legacy]))
    assert "Executed: 2  " in r.stdout
    assert f"- {SCRUB}: {SCRUB_MSG}" in r.stdout


@pytest.mark.defect("DEF-017")
@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_summary_synthetic_record_without_message(tmp_path: Path) -> None:
    rec = _synthetic(SCRUB, "x")
    del rec["message"]
    r = _summary(_write(tmp_path, [*_clean_tests(), rec]))
    assert "Executed: 2  " in r.stdout
    assert f"- {SCRUB}: (no message)\n" in r.stdout


@pytest.mark.defect("DEF-017")
@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_summary_synthetic_false_with_integrity_name_is_a_real_test(tmp_path: Path) -> None:
    real = _rec(f"{PREFIX}looks-synthetic[chromium]", "failed", synthetic=False)
    r = _summary(_write(tmp_path, [*_clean_tests(), real], exitstatus=1))
    assert "Executed: 3  passed: 2  failed: 1" in r.stdout
    assert f"FAILED: {PREFIX}looks-synthetic[chromium]" in r.stdout
    assert "EVIDENCE INTEGRITY" not in r.stdout


@pytest.mark.defect("DEF-017")
@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
@pytest.mark.parametrize("status", [2, 3, 4])
def test_summary_exit_status_with_synthetic_records_still_excludes_them(tmp_path: Path, status: int) -> None:
    tests = [*_clean_tests(), _synthetic(HANDOVER, HANDOVER_MSG)]
    r = _summary(_write(tmp_path, tests, exitstatus=status))
    assert r.returncode == 0, r.stderr
    assert "Executed: 2  passed: 2" in r.stdout
    assert f"- {HANDOVER}: {HANDOVER_MSG}" in r.stdout
