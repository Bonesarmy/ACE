"""Handoff scope: `tasks.py handoff` rejects files_changed entries not covered by files_locked (DEF-011, T-024).

Every test runs a copy of tasks.py inside a throw-away checkout under tmp_path, with its own register copy, so
the real agents/tasks/register.json is never read or written (`_cli` refuses to run anything but that copy).
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [pytest.mark.regression, pytest.mark.defect("DEF-011")]

ROOT = Path(__file__).resolve().parents[2]
TASKS = ROOT / "scripts/tasks.py"
HANDOFF = "agents/handoffs/T-900-qa-architect.json"
LOCKED = ["scripts/tasks.py", "tests/ui"]


def _history(statuses: list[str]) -> list[dict[str, str]]:
    return [{"at": "2026-01-01T00:00:00+00:00", "status": s, "by": "test-lead"} for s in statuses]


def _task(tid: str, status: str, files: list[str], handoffs: list[str] | None = None) -> dict[str, object]:
    path = ["BACKLOG", "ASSIGNED", "IN_PROGRESS", "REVIEW", "APPROVED", "COMPLETE"]
    history = {"REJECTED": ["BACKLOG", "REJECTED"]}.get(status) or path[: path.index(status) + 1]
    return {
        "id": tid,
        "objective": "handoff scope fixture task",
        "agent": "qa-architect",
        "deliverables": ["x"],
        "acceptance_criteria": ["x"],
        "priority": "P3",
        "status": status,
        "files_locked": files,
        "handoffs": handoffs or [],
        "history": _history(history),
    }


def _handoff(task_id: str, files_changed: list[str]) -> dict[str, object]:
    return {
        "task_id": task_id,
        "agent": "qa-architect",
        "inputs_and_dependencies": ["x"],
        "files_changed": files_changed,
        "test_cases": ["x"],
        "requirement_ids": [],
        "execution_evidence": ["not executed"],
        "risks_and_issues": [],
        "completion_status": "REVIEW",
        "next_action": "x",
    }


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """A minimal checkout of the tooling with a register copy holding one IN_PROGRESS task, T-900."""
    root = tmp_path.resolve() / "repo"
    (root / "scripts").mkdir(parents=True)
    (root / "agents/contracts").mkdir(parents=True)
    (root / "agents/handoffs").mkdir(parents=True)
    (root / "agents/tasks").mkdir(parents=True)
    (root / ".claude/agents").mkdir(parents=True)
    (root / "scripts/tasks.py").write_text(TASKS.read_text())
    for name in ("__init__.py", "models.py"):
        (root / "agents/contracts" / name).write_text((ROOT / "agents/contracts" / name).read_text())
    (root / ".claude/agents/qa-architect.md").write_text("stub: models.py derives the agent names from this folder\n")
    _write_register(root, [_task("T-900", "IN_PROGRESS", LOCKED)])
    return root


def _write_register(root: Path, tasks: list[dict[str, object]]) -> None:
    (root / "agents/tasks/register.json").write_text(json.dumps({"tasks": tasks}))


def _write_handoff(root: Path, task_id: str, files_changed: list[str], name: str | None = None) -> str:
    rel = name or f"agents/handoffs/{task_id}-qa-architect.json"
    (root / rel).write_text(json.dumps(_handoff(task_id, files_changed)))
    return rel


def _cli(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run the checkout's own tasks.py copy (never the real one)."""
    script = root / "scripts/tasks.py"
    assert script.is_file(), f"{script} is not a throw-away checkout: refusing to run tasks.py against the real repo"
    assert script != TASKS
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=root,
        env={**os.environ, "PYTHONUTF8": "1"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )


def _status(root: Path, tid: str) -> str:
    tasks = json.loads((root / "agents/tasks/register.json").read_text())["tasks"]
    return str(next(t["status"] for t in tasks if t["id"] == tid))


# --- AC1: the handoff command ---


@pytest.mark.parametrize(
    "changed",
    [
        ["scripts/tasks.py"],  # locked file
        ["tests/ui/test_auth.py"],  # file under a locked directory
        ["tests/ui/sub/dir/deep.py"],  # deeper under a locked directory
        ["tests/ui"],  # the locked directory itself
        ["./scripts/../scripts/tasks.py"],  # another spelling of a locked file
        [HANDOFF],  # the handoff file itself is exempt
        ["agents/tasks/register.json"],  # the register is exempt
        [HANDOFF, "agents/tasks/register.json", "scripts/tasks.py", "tests/ui/a.py"],
        [],
    ],
    ids=["file", "under-dir", "deep", "dir", "other-spelling", "handoff-itself", "register", "all-mixed", "empty"],
)
def test_covered_or_exempt_files_are_accepted(checkout: Path, changed: list[str]) -> None:
    rel = _write_handoff(checkout, "T-900", changed)
    assert rel == HANDOFF
    res = _cli(checkout, "handoff", "T-900", rel)
    assert res.returncode == 0, res.stdout + res.stderr
    assert _status(checkout, "T-900") == "REVIEW"


@pytest.mark.parametrize(
    "changed",
    [
        ["README.md"],  # outside every lock
        ["tests/uix/a.py"],  # sibling whose name merely starts like a locked directory
        ["tests"],  # a parent of a locked directory is not covered by it
        ["scripts"],  # a parent of a locked file is not covered by it
        ["tests/ui/../api/a.py"],  # leaves the locked directory by '..'
        ["agents/tasks/register.json.bak"],  # not the exempt register
        ["agents/handoffs/T-900-other.json"],  # another handoff file is not the exempt one
    ],
    ids=[
        "outside",
        "sibling-prefix",
        "parent-dir",
        "parent-of-file",
        "dotdot-escape",
        "register-bak",
        "other-handoff",
    ],
)
def test_an_uncovered_file_rejects_the_handoff(checkout: Path, changed: list[str]) -> None:
    before = (checkout / "agents/tasks/register.json").read_text()
    rel = _write_handoff(checkout, "T-900", ["scripts/tasks.py", *changed])
    res = _cli(checkout, "handoff", "T-900", rel)
    assert res.returncode != 0
    assert "not covered by files_locked" in res.stderr + res.stdout
    assert repr(changed[0]) in res.stderr + res.stdout
    assert (checkout / "agents/tasks/register.json").read_text() == before, (
        "a rejected handoff must not change the register"
    )
    assert _status(checkout, "T-900") == "IN_PROGRESS"


def test_every_uncovered_entry_is_named(checkout: Path) -> None:
    rel = _write_handoff(checkout, "T-900", ["a/one.py", "tests/ui/ok.py", "b/two.py", "../escape.py", "c/three.py"])
    res = _cli(checkout, "handoff", "T-900", rel)
    out = res.stdout + res.stderr
    assert res.returncode != 0
    for bad in ("'a/one.py'", "'b/two.py'", "'c/three.py'", "../escape.py"):
        assert bad in out, out
    assert "tests/ui/ok.py" not in out


# --- REWORK: "path (description)" entries are read by their leading path token ---


@pytest.mark.parametrize(
    "entry",
    [
        "scripts/tasks.py (changed the handoff command)",  # prose form, covered file
        "tests/ui/a.py (new test; see DEF-011 (round 2))",  # nested parentheses in the description
        "scripts/tasks.py (a) (b)",  # the path ends at the FIRST ' ('
        "tests/ui (whole directory)",  # covered directory
        HANDOFF + " (this file)",  # exempt file in prose form
        "agents/tasks/register.json (status only)",
        "scripts/tasks.py",  # bare path
    ],
    ids=["prose", "nested-parens", "first-paren", "dir", "handoff-itself", "register", "bare"],
)
def test_prose_form_entry_is_accepted_when_covered(checkout: Path, entry: str) -> None:
    rel = _write_handoff(checkout, "T-900", [entry])
    res = _cli(checkout, "handoff", "T-900", rel)
    assert res.returncode == 0, res.stdout + res.stderr
    assert _status(checkout, "T-900") == "REVIEW"


def test_prose_form_entry_is_rejected_when_uncovered_naming_the_path(checkout: Path) -> None:
    before = (checkout / "agents/tasks/register.json").read_text()
    rel = _write_handoff(checkout, "T-900", ["README.md (typo fix)"])
    res = _cli(checkout, "handoff", "T-900", rel)
    out = res.stdout + res.stderr
    assert res.returncode != 0
    assert "not covered by files_locked" in out
    assert "'README.md'" in out, "the error names the path token"
    assert (checkout / "agents/tasks/register.json").read_text() == before
    assert _status(checkout, "T-900") == "IN_PROGRESS"


def test_a_covered_description_does_not_cover_an_uncovered_path(checkout: Path) -> None:
    """The description is never read as a path: naming a locked file in it does not cover the real path."""
    rel = _write_handoff(checkout, "T-900", ["README.md (scripts/tasks.py)"])
    res = _cli(checkout, "handoff", "T-900", rel)
    assert res.returncode != 0
    assert "'README.md'" in res.stdout + res.stderr


@pytest.mark.parametrize(
    ("locked", "entry", "ok"),
    [
        ("docs/my dir", "docs/my dir/a.py", True),  # bare path with a space
        ("docs/my dir", "docs/my dir/a.py (edited)", True),  # path with a space, prose form
        ("docs/my dir", "docs/other dir/a.py (edited)", False),
        ("docs/dir(1)", "docs/dir(1)/a.py", True),  # parentheses without a space before them
        ("docs/dir(1)", "docs/dir(1)/a.py (edited)", True),
        ("docs/dir(1)", "docs/dir(2)/a.py", False),
        ("docs/a", "docs/a (1)/b.py", False),  # ' (' ends the path token: this is read as 'docs/a'
    ],
    ids=[
        "space-bare",
        "space-prose",
        "space-uncovered",
        "parens-bare",
        "parens-prose",
        "parens-uncovered",
        "space-paren-cut",
    ],
)
def test_paths_with_spaces_or_parentheses(checkout: Path, locked: str, entry: str, ok: bool) -> None:
    """Rule: the path is everything before the first ' (' when the entry ends with ')'; else the whole entry."""
    _write_register(checkout, [_task("T-900", "IN_PROGRESS", [locked])])
    rel = _write_handoff(checkout, "T-900", [entry])
    res = _cli(checkout, "handoff", "T-900", rel)
    assert (res.returncode == 0) is ok, res.stdout + res.stderr
    if ok:
        assert _status(checkout, "T-900") == "REVIEW"


def test_validate_accepts_a_prose_form_handoff_of_an_open_task(checkout: Path) -> None:
    rel = _write_handoff(checkout, "T-900", ["scripts/tasks.py (the scope check)", "tests/ui/a.py (tests)"])
    _write_register(checkout, [_task("T-900", "REVIEW", LOCKED, [rel])])
    res = _cli(checkout, "validate")
    assert res.returncode == 0, res.stdout + res.stderr


def test_a_task_without_locks_covers_nothing_but_the_exempt_files(checkout: Path) -> None:
    _write_register(checkout, [_task("T-900", "IN_PROGRESS", [])])
    rel = _write_handoff(checkout, "T-900", ["scripts/tasks.py"])
    res = _cli(checkout, "handoff", "T-900", rel)
    assert res.returncode != 0
    assert "'scripts/tasks.py'" in res.stdout + res.stderr


# --- AC2: validate checks open tasks only ---


def test_validate_flags_an_open_task_whose_stored_handoff_is_out_of_scope(checkout: Path) -> None:
    rel = _write_handoff(checkout, "T-900", ["README.md"])
    _write_register(checkout, [_task("T-900", "REVIEW", LOCKED, [rel])])
    res = _cli(checkout, "validate")
    assert res.returncode == 1
    assert "T-900" in res.stdout
    assert "'README.md'" in res.stdout


@pytest.mark.parametrize("status", ["IN_PROGRESS", "REVIEW"])
def test_validate_checks_every_open_status(checkout: Path, status: str) -> None:
    rel = _write_handoff(checkout, "T-900", ["README.md"])
    _write_register(checkout, [_task("T-900", status, LOCKED, [rel])])
    assert _cli(checkout, "validate").returncode == 1


@pytest.mark.parametrize("status", ["COMPLETE", "REJECTED"])
def test_validate_does_not_recheck_historical_tasks(checkout: Path, status: str) -> None:
    rel = _write_handoff(checkout, "T-900", ["README.md", "free text, not a path"])
    _write_register(checkout, [_task("T-900", status, LOCKED, [rel])])
    res = _cli(checkout, "validate")
    assert res.returncode == 0, res.stdout + res.stderr
    assert "register valid" in res.stdout


def test_validate_accepts_an_open_task_in_scope_with_exempt_files(checkout: Path) -> None:
    rel = _write_handoff(checkout, "T-900", [HANDOFF, "agents/tasks/register.json", "tests/ui/a.py"])
    _write_register(checkout, [_task("T-900", "REVIEW", LOCKED, [rel])])
    res = _cli(checkout, "validate")
    assert res.returncode == 0, res.stdout + res.stderr


def test_validate_exempts_only_the_tasks_own_handoff(checkout: Path) -> None:
    other = _write_handoff(checkout, "T-900", [], "agents/handoffs/T-900-other.json")
    mine = _write_handoff(checkout, "T-900", ["agents/handoffs/T-900-other.json"])
    _write_register(checkout, [_task("T-900", "REVIEW", LOCKED, [mine, other])])
    res = _cli(checkout, "validate")
    assert res.returncode == 1
    assert "'agents/handoffs/T-900-other.json'" in res.stdout
