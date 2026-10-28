"""Task file locks: path normalisation and rejection in scripts/tasks.py (DEF-011, T-010).

`overlaps()` is called in-process. The `new` and `validate` CLI commands run as a subprocess with
cwd=tmp_path: tasks.py reads `agents/tasks/register.json` relative to the working directory, so each
test gets its own synthetic register and the real agents/tasks/register.json is never read or written.
"""

import importlib.util
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

pytestmark = [pytest.mark.regression, pytest.mark.defect("DEF-011")]

ROOT = Path(__file__).resolve().parents[2]
TASKS = ROOT / "scripts/tasks.py"
ESCAPING = ["../x", "/etc/passwd", "a/../../b", ".."]
GLOBS = ["tests/*", "tests/ui/test_?.py", "tests/[ab]", "**"]


def _load_overlaps() -> Callable[[str, str], bool]:
    """scripts/ is not a package (CLI scripts), so load tasks.py by path."""
    spec = importlib.util.spec_from_file_location("tasks_cli_lock_paths", TASKS)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    fn: Callable[[str, str], bool] = module.overlaps
    return fn


overlaps = _load_overlaps()


def _task(tid: str, status: str, files: list[str]) -> dict[str, object]:
    statuses = ["BACKLOG", "ASSIGNED", "IN_PROGRESS"]
    history = statuses[: statuses.index(status) + 1]
    return {
        "id": tid,
        "objective": "lock path fixture task",
        "agent": "qa-architect",
        "deliverables": ["x"],
        "acceptance_criteria": ["x"],
        "priority": "P3",
        "status": status,
        "files_locked": files,
        "history": [{"at": "2026-01-01T00:00:00+00:00", "status": s, "by": "test-lead"} for s in history],
    }


@pytest.fixture
def register(tmp_path: Path) -> Path:
    """Empty register in tmp_path; tasks.py resolves it relative to cwd."""
    path = tmp_path / "agents/tasks/register.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"tasks": []}))
    return path


def _cli(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(TASKS), *args], cwd=cwd, capture_output=True, text=True, timeout=60, check=False
    )


def _new(cwd: Path, tid: str, *files: str) -> subprocess.CompletedProcess[str]:
    return _cli(
        cwd, "new", "--id", tid, "--objective", "lock path test", "--agent", "qa-architect",
        "--deliverable", "x", "--accept", "x", "--files", *files,
    )  # fmt: skip


# --- existing behaviour (b4feb67): directory vs file, identical paths, prefix is not containment ---


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("tests/ui", "tests/ui/test_auth.py", True),
        ("framework/fixtures/core.py", "framework/fixtures/core.py", True),
        ("tests/ui", "tests/uix", False),
        ("tests/ui/", "tests/uix/", False),
    ],
)
def test_existing_overlap_cases(a: str, b: str, expected: bool) -> None:
    assert overlaps(a, b) is expected
    assert overlaps(b, a) is expected


# --- AC1: two spellings of the same path conflict ---


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("./tests/ui", "tests/ui"),  # leading ./
        ("tests/./ui", "tests/ui/test_auth.py"),  # inner ./
        ("tests//ui", "tests/ui"),  # repeated slash
        ("tests/ui//", "tests/ui"),  # repeated trailing slash
        ("tests/ui/.", "tests/ui"),  # trailing /.
        ("tests/x/../ui", "tests/ui"),  # .. inside the repo
        ("tests/ui/../api/test_a.py", "tests/api"),  # .. out of one directory into another
        ("framework/../scripts/tasks.py", "scripts/tasks.py"),
        (f"{ROOT.as_posix()}/scripts/tasks.py", "scripts/tasks.py"),  # absolute inside the repo
        (f"{ROOT.as_posix()}/tests/ui/", "tests/ui/test_auth.py"),
        (f"/{ROOT.as_posix()}//tests/./ui", "tests/ui"),  # absolute with // and ./
        (ROOT.as_posix(), "tests/ui"),  # the repo root contains everything
    ],
)
def test_normalised_spellings_overlap(a: str, b: str) -> None:
    assert overlaps(a, b) is True
    assert overlaps(b, a) is True


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("tests/x/../uix", "tests/ui"),
        (f"{ROOT.as_posix()}/tests/uix", "tests/ui"),
        ("./tests//ui/", "tests/uix/test_a.py"),
    ],
)
def test_normalised_siblings_do_not_overlap(a: str, b: str) -> None:
    assert overlaps(a, b) is False
    assert overlaps(b, a) is False


# --- AC2: escaping and glob paths are rejected, never compared ---


@pytest.mark.parametrize("bad", ESCAPING + GLOBS + [f"{ROOT.as_posix()}/../outside", ""])
def test_overlaps_rejects_invalid_path(bad: str) -> None:
    with pytest.raises(ValueError, match="invalid locked path") as exc:
        overlaps(bad, "tests/ui")
    assert repr(bad) in str(exc.value)
    with pytest.raises(ValueError, match="invalid locked path"):
        overlaps("tests/ui", bad)


def test_absolute_path_through_symlinked_repo_alias_is_rejected(tmp_path: Path) -> None:
    """Paths are not resolved (lexical only), so an alias of the repo is outside it, not silently different."""
    alias = tmp_path / "repo-alias"
    alias.symlink_to(ROOT, target_is_directory=True)
    assert (alias / "scripts/tasks.py").exists()
    with pytest.raises(ValueError, match="outside the repository"):
        overlaps(f"{alias.as_posix()}/scripts/tasks.py", "scripts/tasks.py")


NEW_REJECTIONS = [(p, "escapes the repository") for p in ["../x", "a/../../b", ".."]]
NEW_REJECTIONS += [("/etc/passwd", "outside the repository")] + [(p, "glob character") for p in GLOBS]


@pytest.mark.parametrize(("bad", "why"), NEW_REJECTIONS)
def test_new_rejects_invalid_path(register: Path, bad: str, why: str) -> None:
    before = register.read_text()
    proc = _new(register.parents[2], "T-900", "tests/ok.py", bad)
    assert proc.returncode != 0
    assert "rejected --files" in proc.stderr
    assert why in proc.stderr
    assert repr(bad) in proc.stderr
    assert register.read_text() == before  # no task created


def test_new_stores_normalised_paths(register: Path) -> None:
    proc = _new(register.parents[2], "T-900", "./tests//ui/", "framework/x/../core.py", f"{ROOT.as_posix()}/README.md")
    assert proc.returncode == 0, proc.stderr
    (task,) = json.loads(register.read_text())["tasks"]
    assert task["files_locked"] == ["tests/ui", "framework/core.py", "README.md"]


@pytest.mark.parametrize("bad", ["../x", "/etc/passwd", "a/../../b", "tests/*", "tests/ui/test_?.py", "tests/[ab]"])
def test_validate_reports_invalid_path(register: Path, bad: str) -> None:
    # a BACKLOG task holds no lock, yet its paths must still be validated
    register.write_text(json.dumps({"tasks": [_task("T-900", "BACKLOG", ["tests/ok.py", bad])]}))
    proc = _cli(register.parents[2], "validate")
    assert proc.returncode == 1
    assert f"T-900: invalid locked path {bad!r}" in proc.stdout


def test_validate_detects_conflict_between_spellings(register: Path) -> None:
    tasks = [_task("T-900", "ASSIGNED", ["./tests//ui/"]), _task("T-901", "IN_PROGRESS", ["tests/x/../ui/test_a.py"])]
    register.write_text(json.dumps({"tasks": tasks}))
    proc = _cli(register.parents[2], "validate")
    assert proc.returncode == 1
    assert "T-900: lock conflict" in proc.stdout
    assert "T-901: lock conflict" in proc.stdout


def test_validate_accepts_valid_register(register: Path) -> None:
    tasks = [_task("T-900", "ASSIGNED", ["tests/ui"]), _task("T-901", "IN_PROGRESS", ["tests/uix", "README.md"])]
    register.write_text(json.dumps({"tasks": tasks}))
    proc = _cli(register.parents[2], "validate")
    assert proc.returncode == 0, proc.stdout
    assert proc.stdout.strip() == "register valid (2 tasks)"
