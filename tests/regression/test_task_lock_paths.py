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
    script = cwd / "scripts/tasks.py"  # the worktree tests commit their own copy; ROOT is then that checkout
    return subprocess.run(
        [sys.executable, str(script if script.exists() else TASKS), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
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


@pytest.mark.parametrize("bad", ESCAPING + GLOBS + [ROOT.as_posix() + "/.." * len(ROOT.parts) + "/outside", ""])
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


# --- T-011: whitespace, backslash and control characters are rejected, not normalised ---------------

WHITESPACE = [" scripts/tasks.py", "scripts/tasks.py ", "\tscripts/tasks.py", "scripts/tasks.py\n", " "]
BACKSLASH = ["scripts\\tasks.py", "tests\\ui\\", "\\scripts"]
CONTROL = ["scripts/ta\tsks.py", "scripts/ta\x01sks.py", "scripts/ta\x1fsks.py", "scripts/ta\x7fsks.py", "a\x0bb"]
MALFORMED = [(p, "whitespace") for p in WHITESPACE] + [(p, "backslash") for p in BACKSLASH]
MALFORMED += [(p, "control character") for p in CONTROL]
NUL = ("scripts/ta\x00sks.py", "control character")  # cannot be passed in argv, so not used with `new`


@pytest.mark.defect("DEF-011")
@pytest.mark.parametrize(("bad", "why"), [*MALFORMED, NUL])
def test_overlaps_rejects_malformed_path(bad: str, why: str) -> None:
    with pytest.raises(ValueError, match="invalid locked path") as exc:
        overlaps(bad, "scripts/tasks.py")
    assert why in str(exc.value)
    with pytest.raises(ValueError, match="invalid locked path"):
        overlaps("scripts/tasks.py", bad)


@pytest.mark.defect("DEF-011")
@pytest.mark.parametrize(("bad", "why"), MALFORMED)
def test_new_rejects_malformed_path(register: Path, bad: str, why: str) -> None:
    before = register.read_text()
    proc = _new(register.parents[2], "T-900", "tests/ok.py", bad)
    assert proc.returncode != 0
    assert "rejected --files" in proc.stderr
    assert why in proc.stderr
    assert register.read_text() == before  # no task created


@pytest.mark.defect("DEF-011")
@pytest.mark.parametrize(("bad", "why"), [*MALFORMED, NUL])
def test_validate_reports_malformed_path(register: Path, bad: str, why: str) -> None:
    register.write_text(json.dumps({"tasks": [_task("T-900", "BACKLOG", ["tests/ok.py", bad])]}))
    proc = _cli(register.parents[2], "validate")
    assert proc.returncode == 1
    assert f"T-900: invalid locked path {bad!r}" in proc.stdout
    assert why in proc.stdout


# --- T-011: absolute paths into git worktrees map to the repo-relative path --------------------------
# Each test builds its own git repo under tmp_path (never the real checkout): a main checkout, a worktree
# nested under it (.claude/worktrees/nested, like Claude Code) and a sibling worktree outside it. tasks.py is
# committed into the repo, so it runs from any of the three with ROOT = that checkout.

CHECKOUTS = ["main", "nested", "sibling"]


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *args],
        cwd=cwd, capture_output=True, text=True, timeout=60, check=True,
    )  # fmt: skip


@pytest.fixture
def checkouts(tmp_path: Path) -> dict[str, Path]:
    main = tmp_path.resolve() / "main"
    (main / "scripts").mkdir(parents=True)
    (main / "agents/contracts").mkdir(parents=True)
    (main / "scripts/tasks.py").write_text(TASKS.read_text())
    for name in ("__init__.py", "models.py"):
        (main / "agents/contracts" / name).write_text((ROOT / "agents/contracts" / name).read_text())
    (main / ".claude/agents").mkdir(parents=True)
    (main / ".claude/agents/qa-architect.md").write_text("stub: models.py derives the agent names from this folder\n")
    _git(main, "init", "-q")
    _git(main, "add", "-A")
    _git(main, "commit", "-q", "-m", "init")
    nested, sibling = main / ".claude/worktrees/nested", main.parent / "sibling"
    _git(main, "worktree", "add", "-q", "-b", "nested", str(nested))
    _git(main, "worktree", "add", "-q", "-b", "sibling", str(sibling))
    return {"main": main, "nested": nested, "sibling": sibling}


def _seed(cwd: Path, *tasks: dict[str, object]) -> Path:
    path = cwd / "agents/tasks/register.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"tasks": list(tasks)}))
    return path


@pytest.mark.defect("DEF-011")
@pytest.mark.parametrize("target", CHECKOUTS)
@pytest.mark.parametrize("runner", CHECKOUTS)
def test_worktree_absolute_path_conflicts_with_repo_relative_lock(
    checkouts: dict[str, Path], runner: str, target: str
) -> None:
    """Same answer from every checkout, for an absolute path into any checkout."""
    cwd = checkouts[runner]
    abs_path = f"{checkouts[target].as_posix()}/scripts/tasks.py"
    _seed(cwd, _task("T-900", "IN_PROGRESS", ["scripts/tasks.py"]), _task("T-901", "BACKLOG", [abs_path]))
    proc = _cli(cwd, "move", "T-901", "ASSIGNED")
    assert proc.returncode != 0, proc.stdout
    assert "file lock conflict" in proc.stderr
    assert "scripts/tasks.py (held by T-900)" in proc.stderr


@pytest.mark.defect("DEF-011")
@pytest.mark.parametrize("target", CHECKOUTS)
@pytest.mark.parametrize("runner", CHECKOUTS)
def test_worktree_absolute_path_is_stored_repo_relative(checkouts: dict[str, Path], runner: str, target: str) -> None:
    cwd = checkouts[runner]
    path = _seed(cwd)
    proc = _new(cwd, "T-900", f"{checkouts[target].as_posix()}/scripts/tasks.py", checkouts[target].as_posix() + "/")
    assert proc.returncode == 0, proc.stderr
    (task,) = json.loads(path.read_text())["tasks"]
    assert task["files_locked"] == ["scripts/tasks.py", "."]


@pytest.mark.defect("DEF-011")
def test_nested_worktree_path_is_not_mapped_through_main_checkout(checkouts: dict[str, Path]) -> None:
    """From main, <main>/.claude/worktrees/nested/x is x in the nested checkout, not a '.claude/...' path."""
    cwd = checkouts["main"]
    path = _seed(cwd)
    proc = _new(cwd, "T-900", f"{checkouts['nested'].as_posix()}/tests/ui")
    assert proc.returncode == 0, proc.stderr
    assert json.loads(path.read_text())["tasks"][0]["files_locked"] == ["tests/ui"]


@pytest.mark.defect("DEF-011")
@pytest.mark.parametrize("runner", CHECKOUTS)
def test_absolute_path_outside_every_worktree_is_rejected(checkouts: dict[str, Path], runner: str) -> None:
    cwd = checkouts[runner]
    path = _seed(cwd)
    before = path.read_text()
    outside = f"{checkouts['main'].parent.as_posix()}/elsewhere/scripts/tasks.py"
    for bad in (outside, "/etc/passwd"):
        proc = _new(cwd, "T-900", bad)
        assert proc.returncode != 0
        assert "outside the repository" in proc.stderr
    assert path.read_text() == before


@pytest.mark.defect("DEF-011")
def test_absolute_path_is_rejected_when_git_is_unavailable(checkouts: dict[str, Path], tmp_path: Path) -> None:
    """Fail closed: without git the worktrees are unknown, so no absolute path is accepted."""
    cwd = checkouts["main"]
    path = _seed(cwd)
    no_git = tmp_path / "empty-bin"
    no_git.mkdir()
    base = [sys.executable, str(cwd / "scripts/tasks.py")]
    args = [
        "new",
        "--id",
        "T-900",
        "--objective",
        "git-less probe",
        "--agent",
        "qa-architect",
        "--deliverable",
        "x",
        "--accept",
        "x",
    ]

    def run(file: str) -> subprocess.CompletedProcess[str]:
        cmd = [*base, *args, "--files", file]
        return subprocess.run(cmd, cwd=cwd, env={"PATH": str(no_git)}, capture_output=True, text=True, check=False)

    bad = run(f"{cwd.as_posix()}/scripts/tasks.py")
    assert bad.returncode != 0
    assert "cannot list git worktrees" in bad.stderr
    assert json.loads(path.read_text())["tasks"] == []
    ok = run("scripts/tasks.py")
    assert ok.returncode == 0, ok.stderr  # relative paths do not need git


# --- T-011 keeps the T-010 rules: '.' locks the whole repo, invalid entries fail closed ---------------


@pytest.mark.defect("DEF-011")
def test_dot_still_locks_the_whole_repo() -> None:
    assert overlaps(".", "tests/ui/test_a.py") is True
    assert overlaps("scripts/tasks.py", ".") is True


@pytest.mark.defect("DEF-011")
def test_invalid_register_entry_still_fails_mutating_commands(register: Path) -> None:
    tasks = [_task("T-900", "BACKLOG", ["scripts\\tasks.py"]), _task("T-901", "BACKLOG", [])]
    register.write_text(json.dumps({"tasks": tasks}))
    before = register.read_text()
    proc = _cli(register.parents[2], "move", "T-901", "ASSIGNED", "--by", "test-lead")
    assert proc.returncode != 0
    assert "register invalid after change" in proc.stderr
    assert register.read_text() == before
