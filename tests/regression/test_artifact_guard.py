"""CI "Artifact guard (scrub-complete marker)": the step's own shell, run under bash in a throw-away workspace (T-028).

The `run:` block is cut out of main.yml, pr.yml and scheduled-regression.yml by text (PyYAML is not installed),
and the three copies must be identical. Each case then builds a workspace under tmp_path, with decoy files next to
it (one level up, outside the workspace), runs the block the way GitHub does (`bash --noprofile --norc -eo
pipefail <script>`, cwd = the workspace, GITHUB_OUTPUT and GITHUB_STEP_SUMMARY in tmp files) and checks:
artifacts_ok, reason=, the decoy listing plus sha256 before and after, and that no CR or injected line reaches
stdout, the summary or GITHUB_OUTPUT.

Scope: this is a framework regression test of the guard's shell logic (T-023 findings F1 and Q1, fixed in T-026).
It is not product coverage, and it does not show how the guard behaves on a GitHub runner: Not executed in CI.
Safety: the guard deletes files, so the runner refuses any cwd that does not resolve below tmp_path; nothing of the
repository (test-results/, reports/, .github/) is ever a cwd, a target or written. Workflow files are only read.
"""

import hashlib
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from difflib import unified_diff
from pathlib import Path
from typing import NamedTuple

import pytest

pytestmark = [pytest.mark.regression, pytest.mark.defect("DEF-019")]

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ("main.yml", "pr.yml", "scheduled-regression.yml")
STEP_NAME = "Artifact guard (scrub-complete marker)"
STEP_HEADER = re.compile(rf"^( *)- name: {re.escape(STEP_NAME)} *$")
RUN_KEY = re.compile(r"^( *)run: *\|[-+]? *$")

LF, CR = "\n", "\r"
MARKER = '{"scrub_complete": true}'
# What the guard deletes if it ever mis-parses a name; named as the guard would target them (x.log,
# pytestdebug1.log), `b` is a non-log file. They live in the workspace's parent directory.
DECOYS = ("zzz/x.log", "zzz/pytestdebug1.log", "b", "x.log", "pytestdebug1.log", "c.log")
# Symlink targets, also outside the workspace. outside/scrub-complete.json lets a symlinked test-results/ pass
# the marker check, so the symlink is the only withhold reason.
OUTSIDE = {"outside.log": "outside\n", "sub/deep.log": "deep\n", "plain.txt": "plain\n", "scrub-complete.json": MARKER}
# A healthy workspace: valid marker, results.json, a junit file and a report.
HEALTHY = {
    "test-results/scrub-complete.json": MARKER,
    "test-results/results.json": "{}\n",
    "test-results/junit.xml": "<testsuites/>\n",
    "reports/index.html": "<html></html>\n",
}
LOGS = "log file(s) present (never scrubbed): "
LINKS = "symbolic link(s) under {}/ (targets are not trusted): "


# --- extracting the run block by text -------------------------------------------------------------------------


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _extract_run_block(text: str, source: str) -> str:
    """The `run: |` block of the step STEP_NAME, dedented the way YAML does it. Fails with a message naming
    `source` when the step, its run key or its block is missing (or the step is there twice)."""
    lines = text.split("\n")
    headers = [n for n, line in enumerate(lines) if STEP_HEADER.match(line)]
    assert len(headers) == 1, f"{source}: expected exactly one step named {STEP_NAME!r}, found {len(headers)}"
    step_indent = _indent(lines[headers[0]])  # column of the "-"; the step's keys are two columns further in
    key_indent = step_indent + 2
    run_at: int | None = None
    for n in range(headers[0] + 1, len(lines)):
        line = lines[n]
        if not line.strip():
            continue
        if _indent(line) <= step_indent:
            break  # the next step starts: this one has no run key
        if _indent(line) == key_indent and RUN_KEY.match(line):
            run_at = n
            break
    assert run_at is not None, f"{source}: step {STEP_NAME!r} has no 'run: |' block"
    body: list[str] = []
    for line in lines[run_at + 1 :]:
        if line.strip() and _indent(line) <= key_indent:
            break
        body.append(line)
    while body and not body[-1].strip():
        body.pop()
    assert body, f"{source}: the run block of step {STEP_NAME!r} is empty"
    indent = _indent(next(line for line in body if line.strip()))
    dedented: list[str] = []
    for line in body:
        if line.strip():
            assert _indent(line) >= indent, (
                f"{source}: a line of the run block is indented less than its first: {line!r}"
            )
            dedented.append(line[indent:])
        else:
            dedented.append("")
    return "\n".join(dedented) + "\n"


def _guard_script(workflow: str) -> str:
    path = ROOT / ".github/workflows" / workflow
    assert path.is_file(), f"{path} does not exist"
    return _extract_run_block(path.read_text(encoding="utf-8"), f".github/workflows/{workflow}")


# --- the sandbox and the runner ---------------------------------------------------------------------------------


class Sandbox(NamedTuple):
    base: Path  # holds the decoys; parent of the workspace
    ws: Path  # the guard's cwd
    outside: Path  # symlink targets
    script: Path
    gh_output: Path
    summary: Path


@dataclass(frozen=True)
class Case:
    """What differs from a healthy workspace. After a withheld run every planted file and link must be gone."""

    name: str
    ok: bool = False  # expected artifacts_ok
    reason: tuple[str, ...] = ()  # substrings of reason= (CR and LF already shown as a space)
    remove: tuple[str, ...] = ()  # healthy-workspace paths to delete first
    files: tuple[str, ...] = ()  # log files to create (path relative to the workspace)
    links: tuple[tuple[str, str], ...] = ()  # (path in the workspace, target relative to Sandbox.base)


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _make_sandbox(tmp_path: Path) -> Sandbox:
    """Workspace, decoys and I/O files, all below tmp_path (one tmp_path per test: xdist-safe)."""
    base = tmp_path.resolve() / "case"
    box = Sandbox(base, base / "ws", base / "outside", base / "io/guard.sh", base / "io/gh_output", base / "io/summary")
    box.ws.mkdir(parents=True)
    box.script.parent.mkdir(parents=True)
    for rel in DECOYS:
        _write(base / rel, f"decoy {rel}\n")
    for rel, content in OUTSIDE.items():
        _write(box.outside / rel, content)
    box.gh_output.touch()
    box.summary.touch()
    return box


def _build(box: Sandbox, case: Case) -> None:
    for rel, content in HEALTHY.items():
        _write(box.ws / rel, content)
    for rel in case.remove:
        victim = box.ws / rel
        if victim.is_dir() and not victim.is_symlink():
            shutil.rmtree(victim)
        else:
            victim.unlink()
    for rel in case.files:
        _write(box.ws / rel, "log line\n")
    for rel, link_target in case.links:
        link = box.ws / rel
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(box.base / link_target)


def _snapshot(root: Path, skip: tuple[str, ...] = ()) -> dict[str, str]:
    """Every entry below root (symlinks are listed, never followed): relative path -> sha256, link target or dir.
    `skip` names top-level entries of root to leave out."""
    snap: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        here = Path(dirpath)
        if here == root:
            dirnames[:] = [d for d in dirnames if d not in skip]
            filenames = [f for f in filenames if f not in skip]
        for name in [*dirnames, *filenames]:
            entry = here / name
            key = str(entry.relative_to(root))
            if entry.is_symlink():
                snap[key] = f"link -> {os.readlink(entry)}"
            elif entry.is_dir():
                snap[key] = "dir"
            else:
                snap[key] = hashlib.sha256(entry.read_bytes()).hexdigest()
    return snap


def _run_guard(bash: str, script: str, box: Sandbox, tmp_path: Path) -> subprocess.CompletedProcess[bytes]:
    """Run `script` as GitHub runs a bash step. Refuses before anything is written or run if the workspace does
    not resolve to a directory below tmp_path."""
    cwd = box.ws.resolve()
    root = tmp_path.resolve()
    assert cwd != root, f"refusing to run the guard in {cwd}: that is tmp_path itself"
    assert cwd.is_relative_to(root), f"refusing to run the guard in {cwd}: it is not below {root}"
    box.script.write_text(script, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in ("BASH_ENV", "ENV")}
    env |= {"GITHUB_OUTPUT": str(box.gh_output), "GITHUB_STEP_SUMMARY": str(box.summary)}
    return subprocess.run(
        [bash, "--noprofile", "--norc", "-eo", "pipefail", str(box.script)],
        cwd=cwd, env=env, capture_output=True, timeout=120, check=False,
    )  # fmt: skip


def _lines(data: bytes) -> list[str]:
    """Lines split on LF only. Read bytes, never text mode: universal newlines would turn a CR into a line end."""
    lines = data.decode("utf-8").split("\n")
    return lines[:-1] if lines[-1] == "" else lines


def _assert_scrubbed(ws: Path, case: Case) -> None:
    """After a withheld run: no reports/, test-results/ holds at most results.json, every planted path is gone."""
    assert not os.path.lexists(ws / "reports"), "reports/ was not deleted"
    results = ws / "test-results"
    assert not results.is_symlink(), "test-results/ is still a symbolic link"
    if results.exists():
        assert sorted(os.listdir(results)) in ([], ["results.json"]), "test-results/ was not scrubbed"
    planted = [*case.files, *(path for path, _ in case.links)]
    assert [rel for rel in planted if os.path.lexists(ws / rel)] == [], "planted logs or links were not deleted"


@pytest.fixture(scope="module")
def bash_path() -> str:
    """bash, once this machine can run the guard faithfully (otherwise the test is skipped)."""
    if os.name != "posix":
        pytest.skip("the guard is a bash step of a POSIX runner")
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash is not installed")
    if shutil.which("python3") is None:
        pytest.skip("python3 is not on PATH: the guard reads the marker with it")
    find = shutil.which("find")
    if find is None:
        pytest.skip("find is not installed")
    version = subprocess.run([find, "--version"], capture_output=True, text=True, timeout=30, check=False)
    if "GNU findutils" not in version.stdout:
        pytest.skip("GNU find is required: the guard uses -P, -prune and -print0")
    return bash


# --- the guard cases --------------------------------------------------------------------------------------------

CASES = (
    Case("valid-marker-no-logs-no-links", ok=True),
    Case(
        "missing-marker",
        remove=("test-results/scrub-complete.json",),
        reason=("scrub-complete marker test-results/scrub-complete.json is missing",),
    ),
    Case("log-in-test-results", files=("test-results/debug.log",), reason=(LOGS + "test-results/debug.log",)),
    # F1 (a): the LF-named directory `q<LF>..` holds zzz/x.log; split at the LF it read as ../zzz/x.log.
    Case(
        "f1a-lf-dir-in-test-results",
        files=(f"test-results/q{LF}../zzz/x.log",),
        reason=(LOGS + "test-results/q ../zzz/x.log",),
    ),
    Case("f1a-lf-dir-in-reports", files=(f"reports/q{LF}../zzz/x.log",), reason=(LOGS + "reports/q ../zzz/x.log",)),
    # F1 (b): pytestdebug1.log in `d<LF>..` elsewhere in the workspace.
    Case(
        "f1b-lf-dir-pytestdebug", files=(f"d{LF}../zzz/pytestdebug1.log",), reason=(LOGS + "d ../zzz/pytestdebug1.log",)
    ),
    # Deeper escape a<LF>../b<LF>../ : split it read as ../b (the non-log decoy) and ../zzz/...
    Case(
        "deeper-escape-in-test-results",
        files=(f"test-results/a{LF}../b{LF}../zzz/x.log",),
        reason=(LOGS + "test-results/a ../b ../zzz/x.log",),
    ),
    Case(
        "deeper-escape-pytestdebug",
        files=(f"a{LF}../b{LF}../zzz/pytestdebug1.log",),
        reason=(LOGS + "a ../b ../zzz/pytestdebug1.log",),
    ),
    # CR-, LF- and CRLF-named logs (CRLF is shown as two spaces) and symlinks. ZZINJECT must never start a line.
    Case("cr-log", files=(f"test-results/a{CR}ZZINJECT.log",), reason=(LOGS + "test-results/a ZZINJECT.log",)),
    Case("lf-log", files=(f"test-results/a{LF}ZZINJECT.log",), reason=(LOGS + "test-results/a ZZINJECT.log",)),
    Case("crlf-log", files=(f"test-results/a{CR}{LF}ZZINJECT.log",), reason=(LOGS + "test-results/a  ZZINJECT.log",)),
    Case("crlf-log-in-reports", files=(f"reports/a{CR}{LF}ZZINJECT.log",), reason=(LOGS + "reports/a  ZZINJECT.log",)),
    Case(
        "crlf-pytestdebug-in-workspace",
        files=(f"pytestdebug{CR}{LF}ZZINJECT.log",),
        reason=(LOGS + "pytestdebug  ZZINJECT.log",),
    ),
    Case(
        "cr-symlink",
        links=((f"test-results/a{CR}ZZINJECT", "outside"),),
        reason=(LINKS.format("test-results") + "test-results/a ZZINJECT",),
    ),
    Case(
        "lf-symlink",
        links=((f"test-results/a{LF}ZZINJECT", "outside"),),
        reason=(LINKS.format("test-results") + "test-results/a ZZINJECT",),
    ),
    Case(
        "crlf-symlink",
        links=((f"test-results/a{CR}{LF}ZZINJECT", "outside"),),
        reason=(LINKS.format("test-results") + "test-results/a  ZZINJECT",),
    ),
    Case(
        "crlf-symlink-in-reports",
        links=((f"reports/a{CR}{LF}ZZINJECT", "outside"),),
        reason=(LINKS.format("reports") + "reports/a  ZZINJECT",),
    ),
    Case(
        "lf-symlink-named-log",
        links=((f"test-results/a{LF}ZZINJECT.log", "outside/outside.log"),),
        reason=(LINKS.format("test-results") + "test-results/a ZZINJECT.log", LOGS + "test-results/a ZZINJECT.log"),
    ),
    # Symlinks to outside the workspace: only the link is removed, never the target.
    Case(
        "symlink-to-outside-dir",
        links=(("test-results/ext", "outside"),),
        reason=(LINKS.format("test-results") + "test-results/ext",),
    ),
    Case(
        "symlinked-test-results",
        remove=("test-results",),
        links=(("test-results", "outside"),),
        reason=("test-results/ is a symbolic link (its target is not trusted)",),
    ),
    Case(
        "symlinked-reports",
        remove=("reports",),
        links=(("reports", "outside"),),
        reason=("reports/ is a symbolic link (its target is not trusted)",),
    ),
)


@pytest.mark.parametrize("workflow", WORKFLOWS)
def test_guard_step_and_run_block_are_found(workflow: str) -> None:
    script = _guard_script(workflow)
    assert "artifacts_ok=true" in script
    assert "artifacts_ok=false" in script
    assert "${{" not in script, "a GitHub expression in the block would not be expanded by this test"


@pytest.mark.parametrize("workflow", WORKFLOWS[1:])
def test_guard_run_blocks_are_identical(workflow: str) -> None:
    reference, block = _guard_script(WORKFLOWS[0]), _guard_script(workflow)
    diff = "\n".join(unified_diff(reference.split("\n"), block.split("\n"), WORKFLOWS[0], workflow, lineterm=""))
    assert block == reference, f"{workflow}: the guard run block differs from {WORKFLOWS[0]}:\n{diff}"


@pytest.mark.parametrize("workflow", WORKFLOWS)
@pytest.mark.parametrize("case", CASES, ids=[c.name for c in CASES])
def test_guard_case(case: Case, workflow: str, bash_path: str, tmp_path: Path) -> None:
    box = _make_sandbox(tmp_path)
    _build(box, case)
    decoys_before = _snapshot(box.base, skip=("ws", "io"))
    ws_before = _snapshot(box.ws)
    assert set(DECOYS) <= set(decoys_before), "the decoy snapshot is incomplete"

    proc = _run_guard(bash_path, _guard_script(workflow), box, tmp_path)
    gh_output, summary = box.gh_output.read_bytes(), box.summary.read_bytes()
    out_lines, gh_lines, sum_lines = _lines(proc.stdout), _lines(gh_output), _lines(summary)

    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")
    # Same listing and sha256 (or link target) for everything outside the workspace: no decoy, no symlink
    # target was deleted or changed.
    assert _snapshot(box.base, skip=("ws", "io")) == decoys_before
    # No CR on stdout, stderr, the summary or GITHUB_OUTPUT (grep -c with a CR is 0), and no line that starts
    # with the text after the CR or LF of a name.
    for label, data in (
        ("stdout", proc.stdout),
        ("stderr", proc.stderr),
        ("summary", summary),
        ("GITHUB_OUTPUT", gh_output),
    ):
        assert b"\r" not in data, f"{label} holds a CR: {data!r}"
    assert [line for line in out_lines + sum_lines + gh_lines if line.startswith("ZZINJECT")] == []
    # Exactly one artifacts_ok line and at most one reason= line.
    verdict = [line for line in gh_lines if line.startswith("artifacts_ok")]
    reason_lines = [line for line in gh_lines if line.startswith("reason=")]
    assert verdict == [f"artifacts_ok={str(case.ok).lower()}"]
    assert len(reason_lines) <= 1

    if case.ok:
        assert gh_lines == ["artifacts_ok=true"]
        assert out_lines == ["artifact guard: scrub-complete marker valid, no log files: artifacts may be uploaded"]
        assert summary == b""
        assert _snapshot(box.ws) == ws_before, "a workspace with a valid marker and no logs or links lost something"
    else:
        assert len(reason_lines) == 1, f"a withheld run writes one reason= line: {gh_lines!r}"
        assert gh_lines == ["artifacts_ok=false", reason_lines[0]]
        reason = reason_lines[0].removeprefix("reason=")
        for part in case.reason:
            assert part in reason, f"reason= lacks {part!r}: {reason!r}"
        assert f"::warning::artifacts withheld: scrub incomplete: {reason}" in out_lines
        assert f"Reason: {reason}" in sum_lines
        assert all(line.startswith(("::warning::", "::error::", "artifact guard: ")) for line in out_lines)
        _assert_scrubbed(box.ws, case)


@pytest.mark.parametrize("where", ["parent-of-tmp-path", "symlink-out-of-tmp-path", "tmp-path-itself"])
def test_runner_refuses_a_workspace_outside_tmp_path(where: str, tmp_path: Path) -> None:
    """The safety check itself, with a script that does nothing: it must fire before anything is run."""
    cwd = {
        "parent-of-tmp-path": tmp_path.parent,
        "symlink-out-of-tmp-path": tmp_path / "escape",
        "tmp-path-itself": tmp_path,
    }[where]
    if where == "symlink-out-of-tmp-path":
        cwd.symlink_to(tmp_path.parent)
    box = _make_sandbox(tmp_path)._replace(ws=cwd)
    with pytest.raises(AssertionError, match="refusing to run the guard"):
        _run_guard("bash", "exit 0\n", box, tmp_path)
    assert not box.script.exists(), "the script was written although the workspace was refused"


# --- the extractor itself ---------------------------------------------------------------------------------------

OTHER_STEP = "      - name: Other\n        run: echo other\n"
GUARD_HEAD = f"      - name: {STEP_NAME}\n        id: guard\n"
AFTER_STEP = "      - name: After\n        run: |\n          echo after\n"
GUARD_STEP = GUARD_HEAD + "        run: |\n          # first\n\n          echo a\n            indented\n"


def test_extractor_dedents_and_stops_at_the_next_step() -> None:
    block = _extract_run_block(OTHER_STEP + GUARD_STEP + AFTER_STEP, "synthetic")
    assert block == "# first\n\necho a\n  indented\n"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        pytest.param(OTHER_STEP + AFTER_STEP, "found 0", id="step-missing"),
        pytest.param(GUARD_STEP + OTHER_STEP + GUARD_STEP, "found 2", id="step-twice"),
        pytest.param(OTHER_STEP + GUARD_HEAD + AFTER_STEP, "has no 'run", id="no-run-key-and-next-step-has-one"),
        pytest.param(OTHER_STEP + GUARD_HEAD + "        run: |\n" + AFTER_STEP, "is empty", id="empty-run-block"),
    ],
)
def test_extractor_fails_with_a_clear_message(text: str, message: str) -> None:
    with pytest.raises(AssertionError, match=message) as failure:
        _extract_run_block(text, "synthetic.yml")
    assert "synthetic.yml" in str(failure.value)
