"""Task file locks: path normalisation and rejection in scripts/tasks.py (DEF-011, T-010, T-011, T-015).

`overlaps()` is called in-process. The CLI commands run as a subprocess of a copy of tasks.py committed
into a throw-away checkout under tmp_path. tasks.py anchors its register to the checkout holding the script
(not to the cwd), so running the copy is what keeps the real agents/tasks/register.json from ever being read
or written by a test: `_cli` refuses to run anything but that copy.
"""

import importlib.util
import json
import os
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


def _git(cwd: Path, *args: str) -> None:
    """Run git in a throw-away repo, ignoring any GIT_* variable (GIT_DIR, GIT_WORK_TREE, ...) inherited from
    the environment, e.g. when the suite runs inside a git hook; they would redirect git to another repo."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *args],
        cwd=cwd, env=env, capture_output=True, text=True, timeout=60, check=True,
    )  # fmt: skip


def _make_checkout(root: Path) -> Path:
    """A minimal checkout of the tooling: tasks.py, its models, the agent-name stub and an empty register."""
    (root / "scripts").mkdir(parents=True)
    (root / "agents/contracts").mkdir(parents=True)
    (root / "scripts/tasks.py").write_text(TASKS.read_text())
    for name in ("__init__.py", "models.py"):
        (root / "agents/contracts" / name).write_text((ROOT / "agents/contracts" / name).read_text())
    (root / ".claude/agents").mkdir(parents=True)
    (root / ".claude/agents/qa-architect.md").write_text("stub: models.py derives the agent names from this folder\n")
    (root / "agents/tasks").mkdir(parents=True)
    (root / "agents/tasks/register.json").write_text(json.dumps({"tasks": []}))
    return root


@pytest.fixture
def register(tmp_path: Path) -> Path:
    """Register of a throw-away checkout (a git repo, so absolute paths can be mapped); parents[2] is its root."""
    root = _make_checkout(tmp_path.resolve() / "repo")
    _git(root, "init", "-q")
    return root / "agents/tasks/register.json"


def _cli(root: Path, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Run the checkout's own tasks.py copy (never the real one), from `cwd` (default: the checkout root)."""
    script = root / "scripts/tasks.py"
    assert script.is_file(), f"{script} is not a throw-away checkout: refusing to run tasks.py against the real repo"
    assert script != TASKS
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=cwd or root,
        env={**os.environ, "PYTHONUTF8": "1"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )


def _new(root: Path, tid: str, *files: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return _cli(
        root, "new", "--id", tid, "--objective", "lock path test", "--agent", "qa-architect",
        "--deliverable", "x", "--accept", "x", "--files", *files, cwd=cwd,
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
    root = register.parents[2]
    proc = _new(root, "T-900", "./tests//ui/", "framework/x/../core.py", f"{root.as_posix()}/README.md")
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


@pytest.fixture
def checkouts(tmp_path: Path) -> dict[str, Path]:
    main = _make_checkout(tmp_path.resolve() / "main")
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


# --- T-015: nothing may be locked through .claude/worktrees/ ------------------------------------------
# A relative '.claude/worktrees/w1/scripts/tasks.py' names the same file as 'scripts/tasks.py' in worktree w1
# but compares as a different path, so it used to be ASSIGNED while 'scripts/tasks.py' was locked.

WORKTREE_PATHS = [
    ".claude/worktrees/w1/scripts/tasks.py",
    ".claude/worktrees/w1",
    ".claude/worktrees",
    ".claude/worktrees/",
    "./.claude/worktrees/w1/x",
    ".claude//worktrees/w1/x",
    "scripts/../.claude/worktrees/w1/x",
    ".Claude/Worktrees/w1/x",  # case-insensitive filesystems
]
UNDER_WORKTREES = "under .claude/worktrees/"


@pytest.mark.defect("DEF-011")
@pytest.mark.parametrize("bad", WORKTREE_PATHS)
def test_overlaps_rejects_path_under_worktrees_dir(bad: str) -> None:
    with pytest.raises(ValueError, match="invalid locked path") as exc:
        overlaps(bad, "scripts/tasks.py")
    assert UNDER_WORKTREES in str(exc.value)
    with pytest.raises(ValueError, match="invalid locked path"):
        overlaps("scripts/tasks.py", bad)


@pytest.mark.defect("DEF-011")
@pytest.mark.parametrize(
    "ok", [".claude", ".claude/agents/qa-architect.md", ".claude/worktrees-old/x", ".claude/worktreesx"]
)
def test_neighbours_of_worktrees_dir_stay_valid(ok: str) -> None:
    assert overlaps(ok, "scripts/tasks.py") is False


@pytest.mark.defect("DEF-011")
@pytest.mark.parametrize("bad", WORKTREE_PATHS)
def test_new_rejects_path_under_worktrees_dir(register: Path, bad: str) -> None:
    before = register.read_text()
    proc = _new(register.parents[2], "T-900", "tests/ok.py", bad)
    assert proc.returncode != 0
    assert "rejected --files" in proc.stderr
    assert UNDER_WORKTREES in proc.stderr
    assert register.read_text() == before  # no task created


@pytest.mark.defect("DEF-011")
@pytest.mark.parametrize("bad", WORKTREE_PATHS)
def test_validate_reports_path_under_worktrees_dir(register: Path, bad: str) -> None:
    register.write_text(json.dumps({"tasks": [_task("T-900", "BACKLOG", ["tests/ok.py", bad])]}))
    proc = _cli(register.parents[2], "validate")
    assert proc.returncode == 1
    assert f"T-900: invalid locked path {bad!r}" in proc.stdout
    assert UNDER_WORKTREES in proc.stdout


@pytest.mark.defect("DEF-011")
def test_relative_worktree_spelling_cannot_be_assigned_beside_the_repo_relative_lock(register: Path) -> None:
    """The review finding: this `move` used to succeed while T-900 held scripts/tasks.py."""
    spelled = _task("T-901", "BACKLOG", [".claude/worktrees/w1/scripts/tasks.py"])
    register.write_text(json.dumps({"tasks": [_task("T-900", "IN_PROGRESS", ["scripts/tasks.py"]), spelled]}))
    before = register.read_text()
    proc = _cli(register.parents[2], "move", "T-901", "ASSIGNED")
    assert proc.returncode != 0, proc.stdout
    assert UNDER_WORKTREES in proc.stderr
    assert register.read_text() == before


@pytest.mark.defect("DEF-011")
@pytest.mark.parametrize("runner", CHECKOUTS)
def test_absolute_path_into_unregistered_worktrees_subdir_is_rejected(checkouts: dict[str, Path], runner: str) -> None:
    """<main>/.claude/worktrees/plain is not a git worktree, so it would map to '.claude/worktrees/plain/...'."""
    plain = checkouts["main"] / ".claude/worktrees/plain"
    plain.mkdir(parents=True)
    cwd = checkouts[runner]
    path = _seed(cwd)
    before = path.read_text()
    proc = _new(cwd, "T-900", f"{plain.as_posix()}/scripts/tasks.py")
    assert proc.returncode != 0
    assert UNDER_WORKTREES in proc.stderr
    assert path.read_text() == before


# --- T-015: Unicode rule (ASCII-only paths) ---------------------------------------------------------------

# Named escapes on purpose: these characters are invisible or look like ASCII, so they must not be typed raw.
UNICODE_PATHS = [
    ("scripts/ta\N{ZERO WIDTH SPACE}sks.py", "U+200B"),  # Cf
    ("scripts/tasks.py\N{RIGHT-TO-LEFT OVERRIDE}", "U+202E"),  # Cf
    ("scripts/\N{RIGHT-TO-LEFT OVERRIDE}tasks.py", "U+202E"),
    ("scripts\N{FULLWIDTH SOLIDUS}tasks.py", "U+FF0F"),  # look-alike of '/'
    ("scripts/tasks\N{FULLWIDTH FULL STOP}py", "U+FF0E"),  # look-alike of '.'
    ("scripts/cafe\N{COMBINING ACUTE ACCENT}.py", "U+0301"),  # NFD
    ("scripts/caf\N{LATIN SMALL LETTER E WITH ACUTE}.py", "U+00E9"),  # NFC, but still not ASCII
    ("scripts/a\N{LINE SEPARATOR}b", "U+2028"),
    ("scripts/a\N{PARAGRAPH SEPARATOR}b", "U+2029"),
    ("scripts/a\N{NEXT LINE}b", "U+0085"),  # C1 control
    ("scripts/a\N{APPLICATION PROGRAM COMMAND}b", "U+009F"),  # C1 control
    ("scripts/a\N{NO-BREAK SPACE}b", "U+00A0"),
    ("scripts/a\N{SOFT HYPHEN}b", "U+00AD"),  # Cf
    ("scripts/\N{ZERO WIDTH NO-BREAK SPACE}tasks.py", "U+FEFF"),  # Cf (byte order mark)
    ("scripts/t\N{CYRILLIC SMALL LETTER A}sks.py", "U+0430"),  # look-alike of Latin a
]
FULLWIDTH_SOLIDUS_PATH = "scripts\N{FULLWIDTH SOLIDUS}tasks.py"
UNICODE_RULE = "Unicode rule"


@pytest.mark.defect("DEF-011")
@pytest.mark.parametrize(("bad", "code"), UNICODE_PATHS)
def test_overlaps_rejects_non_ascii_path(bad: str, code: str) -> None:
    with pytest.raises(ValueError, match="invalid locked path") as exc:
        overlaps(bad, "scripts/tasks.py")
    assert UNICODE_RULE in str(exc.value)
    assert code in str(exc.value)
    with pytest.raises(ValueError, match="invalid locked path"):
        overlaps("scripts/tasks.py", bad)


@pytest.mark.defect("DEF-011")
@pytest.mark.parametrize(("bad", "code"), UNICODE_PATHS)
def test_new_rejects_non_ascii_path(register: Path, bad: str, code: str) -> None:
    before = register.read_text()
    proc = _new(register.parents[2], "T-900", "tests/ok.py", bad)
    assert proc.returncode != 0
    assert "rejected --files" in proc.stderr
    assert UNICODE_RULE in proc.stderr
    assert code in proc.stderr
    assert register.read_text() == before  # no task created


@pytest.mark.defect("DEF-011")
@pytest.mark.parametrize(("bad", "code"), UNICODE_PATHS)
def test_validate_reports_non_ascii_path(register: Path, bad: str, code: str) -> None:
    register.write_text(json.dumps({"tasks": [_task("T-900", "BACKLOG", ["tests/ok.py", bad])]}))
    proc = _cli(register.parents[2], "validate")
    assert proc.returncode == 1
    assert "T-900: invalid locked path" in proc.stdout
    assert UNICODE_RULE in proc.stdout
    assert code in proc.stdout


@pytest.mark.defect("DEF-011")
def test_fullwidth_solidus_lookalike_does_not_pass_as_a_separator(register: Path) -> None:
    """The look-alike must not become a distinct, accepted lock for what reads as scripts/tasks.py."""
    tasks = [_task("T-900", "IN_PROGRESS", ["scripts/tasks.py"]), _task("T-901", "BACKLOG", [FULLWIDTH_SOLIDUS_PATH])]
    register.write_text(json.dumps({"tasks": tasks}))
    before = register.read_text()
    proc = _cli(register.parents[2], "move", "T-901", "ASSIGNED")
    assert proc.returncode != 0
    assert UNICODE_RULE in proc.stderr
    assert register.read_text() == before


# --- T-015: the register is anchored to the checkout, not to the cwd --------------------------------------

HANDOFF = {
    "task_id": "T-900",
    "agent": "qa-architect",
    "inputs_and_dependencies": ["x"],
    "files_changed": ["x"],
    "test_cases": ["x"],
    "requirement_ids": [],
    "execution_evidence": ["not executed"],
    "risks_and_issues": [],
    "completion_status": "REVIEW",
    "next_action": "x",
}


def _write_handoff(root: Path) -> None:
    path = root / "agents/handoffs/T-900-qa-architect.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(HANDOFF))


@pytest.mark.defect("DEF-011")
def test_validate_gives_the_same_result_from_any_cwd(register: Path, tmp_path: Path) -> None:
    root = register.parents[2]
    _write_handoff(root)
    with_handoff = {
        **_task("T-900", "IN_PROGRESS", ["tests/ui", "x"]),
        "handoffs": ["agents/handoffs/T-900-qa-architect.json"],
    }
    register.write_text(json.dumps({"tasks": [with_handoff, _task("T-901", "ASSIGNED", ["README.md"])]}))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    for cwd in (root, root / "scripts", root / "agents/tasks", root / "agents", elsewhere):
        proc = _cli(root, "validate", cwd=cwd)
        assert (proc.returncode, proc.stdout.strip()) == (0, "register valid (2 tasks)"), f"cwd={cwd}: {proc.stdout}"


@pytest.mark.defect("DEF-011")
def test_validate_from_subdirectory_still_reports_errors(register: Path) -> None:
    root = register.parents[2]
    register.write_text(json.dumps({"tasks": [_task("T-900", "BACKLOG", ["scripts\\tasks.py"])]}))
    proc = _cli(root, "validate", cwd=root / "scripts")
    assert proc.returncode == 1
    assert "T-900: invalid locked path" in proc.stdout


@pytest.mark.defect("DEF-011")
@pytest.mark.parametrize("sub", ["scripts", "agents/tasks", "elsewhere"])
def test_new_from_any_cwd_writes_only_the_root_register(register: Path, tmp_path: Path, sub: str) -> None:
    root = register.parents[2]
    cwd = tmp_path / "elsewhere" if sub == "elsewhere" else root / sub
    cwd.mkdir(parents=True, exist_ok=True)
    proc = _new(root, "T-900", "tests/ok.py", cwd=cwd)
    assert proc.returncode == 0, proc.stderr
    (task,) = json.loads(register.read_text())["tasks"]
    assert task["id"] == "T-900"
    assert list(tmp_path.rglob("register.json")) == [register]  # no stray register anywhere
    assert not (cwd / "agents").exists()  # old behaviour: <cwd>/agents/tasks/register.json


@pytest.mark.defect("DEF-011")
def test_handoff_from_subdirectory_is_stored_repo_relative(register: Path) -> None:
    root = register.parents[2]
    _write_handoff(root)
    register.write_text(json.dumps({"tasks": [_task("T-900", "IN_PROGRESS", ["tests/ok.py", "x"])]}))
    proc = _cli(root, "handoff", "T-900", "../agents/handoffs/T-900-qa-architect.json", cwd=root / "scripts")
    assert proc.returncode == 0, proc.stderr
    (task,) = json.loads(register.read_text())["tasks"]
    assert task["handoffs"] == ["agents/handoffs/T-900-qa-architect.json"]
    assert task["status"] == "REVIEW"
    assert _cli(root, "validate", cwd=root / "agents").stdout.strip() == "register valid (1 tasks)"


@pytest.mark.defect("DEF-011")
def test_handoff_outside_the_checkout_is_rejected(register: Path, tmp_path: Path) -> None:
    root = register.parents[2]
    register.write_text(json.dumps({"tasks": [_task("T-900", "IN_PROGRESS", ["tests/ok.py"])]}))
    before = register.read_text()
    outside = tmp_path / "T-900-qa-architect.json"
    outside.write_text(json.dumps(HANDOFF))
    proc = _cli(root, "handoff", "T-900", str(outside))
    assert proc.returncode != 0
    assert "outside the repository" in proc.stderr
    assert register.read_text() == before


# --- T-015: git variables inherited from the environment must not redirect git ---------------------------


@pytest.fixture
def hostile_git_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Point GIT_DIR/GIT_WORK_TREE/GIT_INDEX_FILE at a decoy repo, as a git hook does for its own repo."""
    decoy = tmp_path.resolve() / "decoy"
    decoy.mkdir()
    _git(decoy, "init", "-q")
    monkeypatch.setenv("GIT_DIR", str(decoy / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(decoy))
    monkeypatch.setenv("GIT_INDEX_FILE", str(decoy / ".git/index"))
    return decoy


@pytest.mark.defect("DEF-011")
def test_inherited_git_variables_do_not_redirect_the_test_helper_or_tasks_py(
    hostile_git_env: Path, checkouts: dict[str, Path]
) -> None:
    cwd = checkouts["main"]
    path = _seed(cwd, _task("T-900", "IN_PROGRESS", ["tests/ui"]))
    proc = _new(cwd, "T-901", f"{checkouts['nested'].as_posix()}/tests/ui")  # maps via `git worktree list`
    assert proc.returncode == 0, proc.stderr
    assert json.loads(path.read_text())["tasks"][1]["files_locked"] == ["tests/ui"]
    assert not list(hostile_git_env.glob("*.py"))  # the decoy repo was never used as a checkout
