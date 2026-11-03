"""CI "Artifact guard (scrub-complete marker)": the step's own shell, run under bash in a throw-away workspace (T-028).

The `run:` block is cut out of main.yml, pr.yml and scheduled-regression.yml by text (PyYAML is not installed),
and the three copies must be identical. Each case then builds a workspace under tmp_path, with decoy files next to
it (one level up, outside the workspace), runs the block the way GitHub does (`bash --noprofile --norc -eo
pipefail <script>`, cwd = the workspace, GITHUB_OUTPUT and GITHUB_STEP_SUMMARY in tmp files) and checks:
artifacts_ok, reason=, the decoy listing plus sha256 before and after, and that no CR or injected line reaches
stdout, the summary or GITHUB_OUTPUT.

Scope: this is a framework regression test of the guard's shell logic (T-023 findings F1 and Q1, fixed in T-026).
It is not product coverage, and it does not show how the guard behaves on a GitHub runner: Not executed in CI.
Safety: the guard deletes files, so the runner refuses any cwd that does not resolve below tmp_path (an explicit
pytest.fail, not an assert: python -O must not strip it); nothing of the repository (test-results/, reports/,
.github/) is ever a cwd, a target or written. Workflow files are only read.

T-030 (review of T-028): on a CI runner (GITHUB_ACTIONS=true, or CI set to anything but '' / '0' / 'false') a missing
prerequisite fails the guard cases instead of skipping them; the wiring around the guard (id, if, the upload steps'
conditions, their order) is checked by text in all three workflows; and the cases cover an invalid or symlinked marker,
the .venv/bin/python branch, a failing find (fail closed) and the add_logs absolute / .. defence. Stubs (a `find`, a
`.venv/bin/python`) are written below tmp_path only.
"""

import ast
import hashlib
import inspect
import os
import re
import shutil
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from difflib import unified_diff
from pathlib import Path
from typing import NamedTuple, NoReturn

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
OUTSIDE = {
    "outside.log": "outside\n",
    "sub/deep.log": "deep\n",
    "plain.txt": "plain\n",
    "scrub-complete.json": MARKER,
    # The directory the rm stub swaps in (T-032, F2): it holds a log of the same name as each one the guard lists.
    "swap/x.log": "swap x\n",
    "swap/pytestdebug1.log": "swap pytestdebug\n",
}
# A healthy workspace: valid marker, results.json, a junit file and a report.
HEALTHY = {
    "test-results/scrub-complete.json": MARKER,
    "test-results/results.json": "{}\n",
    "test-results/junit.xml": "<testsuites/>\n",
    "reports/index.html": "<html></html>\n",
}
LOGS = "log file(s) present (never scrubbed): "
LINKS = "symbolic link(s) under {}/ (targets are not trusted): "
MARKER_PATH = "test-results/scrub-complete.json"
NOT_JSON = f'{MARKER_PATH} is not JSON with "scrub_complete": true'
ADD_LOGS_REFUSAL = "log file not deleted (absolute or with a .. component): "
# In a stub body or an expected reason this is replaced by Sandbox.base (the directory that holds the decoys).
BASE = "@BASE@"
# T-032 (F4): the bytes the guard must show as one space each (every byte 0x01-0x1F and 0x7F; LF is the line end of
# the files read below, so a LF in them is only ever the end of a line) and a name holding four of them in a row.
CONTROL_BYTES = re.compile(rb"[\x01-\x09\x0b-\x1f\x7f]")
CTL = "\x1b\t\x7f\x01"  # ESC, TAB, DEL, 0x01
CTL_SHOWN = " " * 4
RAW_NAME = "secretname"  # ASCII part of a name that must not appear at all while tr fails
DISPLAY_UNAVAILABLE = "(display unavailable)"
IGNORED_DIRS = (".venv/", ".git/")  # the guard prunes these: a pytestdebug*.log in them is neither listed nor deleted
# T-032 (F2): written by the rm stub on its first call; proof that the swap happened.
RM_SWAPPED = "io/rm-swapped"
# The stub .venv/bin/python creates this file in its cwd (the workspace) before it exits: proof that the guard ran it.
VENV_PROOF = "venv-python-ran"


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


def _workflow_text(workflow: str) -> str:
    path = ROOT / ".github/workflows" / workflow
    assert path.is_file(), f"{path} does not exist"
    return path.read_text(encoding="utf-8")


def _guard_script(workflow: str) -> str:
    return _extract_run_block(_workflow_text(workflow), f".github/workflows/{workflow}")


# --- the wiring around the guard, by text ------------------------------------------------------------------------
# The run block is only half of the control: the step needs `id: guard` and `if: always()`, and every upload step must
# be gated on steps.guard.outputs.artifacts_ok. PyYAML is not installed, so the steps are cut out by indentation.

STEPS_KEY = re.compile(r"^( *)steps: *$")
KEY_LINE = re.compile(r"^([A-Za-z_][\w-]*):(?: +(.*))?$")
UPLOAD_GATE = re.compile(r"^always\(\) && steps\.guard\.outputs\.artifacts_ok (==|!=) 'true'(?: && (?!.*\|\|).+)?$")
GUARD_KEYS = {"id": "guard", "if": "always()", "shell": "bash"}
RESULTS_ONLY_PATH = "test-results/results.json"


def _is_upload_uses(uses: str) -> bool:
    """True when a uses: value names upload-artifact in any spelling: surrounding whitespace and one matching pair of
    single or double quotes are stripped, then the lowercased value is searched (so /merge, @sha and case count).
    Only a uses: value goes here, never a step name."""
    value = uses.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        value = value[1:-1]
    return "upload-artifact" in value.lower()


@dataclass(frozen=True)
class Step:
    name: str  # the step's name, else its uses, else its line number
    line: int  # 1-based line of the step's "- "
    keys: dict[str, str]  # step-level keys with their inline value (a block value reads "|" or ">")
    path: str | None  # the inline value of with.path, if any
    flow: bool = False  # the item is written in flow style (`- {...}`): its keys are not read, so it fails closed


def _meaningful(line: str) -> bool:
    return bool(line.strip()) and not line.lstrip().startswith("#")


def _inline(value: str | None) -> str:
    """An inline YAML value without its trailing comment."""
    return re.sub(r"\s+#.*$", "", value or "").strip()


def _parse_step(block: list[str], line_no: int) -> Step:
    key_indent = _indent(block[0]) + 2  # the column of the first key, after "- "
    keys: dict[str, str] = {}
    path: str | None = None
    section = ""
    with_indent: int | None = None
    for offset, raw in enumerate(block):
        line = " " * key_indent + raw.lstrip()[2:] if offset == 0 else raw
        if not _meaningful(line):
            continue
        indent = _indent(line)
        if indent == key_indent:
            found = KEY_LINE.match(line.strip())
            section = found.group(1) if found else ""
            if found:
                keys[section] = _inline(found.group(2))
            with_indent = None
        elif section == "with" and indent > key_indent:
            with_indent = indent if with_indent is None else with_indent
            found = KEY_LINE.match(line.strip())
            if indent == with_indent and found and found.group(1) == "path":
                path = _inline(found.group(2))
    flow = block[0].lstrip().startswith("- {")
    return Step(keys.get("name") or keys.get("uses") or f"at line {line_no}", line_no, keys, path, flow)


def _parse_steps(text: str) -> list[Step]:
    """Every step of every `steps:` list, in file order. A list item is a line `- ` two columns inside `steps:`."""
    lines = text.split("\n")
    steps: list[Step] = []
    n = 0
    while n < len(lines):
        header = STEPS_KEY.match(lines[n])
        n += 1
        if header is None:
            continue
        parent = len(header.group(1))
        starts: list[int] = []
        end = n
        while end < len(lines):
            line = lines[end]
            if _meaningful(line):
                if _indent(line) <= parent:
                    break
                if _indent(line) == parent + 2 and line.lstrip().startswith("- "):
                    starts.append(end)
            end += 1
        for first, last in zip(starts, [*starts[1:], end], strict=True):
            steps.append(_parse_step(lines[first:last], first + 1))
        n = end
    return steps


def _wiring_problems(text: str, source: str) -> list[str]:
    """What is wrong with the guard step and the upload steps of one workflow; each message names the file and step."""
    steps = _parse_steps(text)
    # Fail closed: a flow-style item (`- {name: x, uses: actions/upload-artifact@v4}`) is not read by _parse_step, so an
    # ungated upload written that way would be invisible below.
    problems: list[str] = [
        f"{source}: line {s.line}: flow-style steps (`- {{...}}`) are not supported by this check; use block style"
        for s in steps
        if s.flow
    ]
    guards = [s for s in steps if s.keys.get("name") == STEP_NAME]
    if len(guards) != 1:
        return [*problems, f"{source}: expected exactly one step named {STEP_NAME!r}, found {len(guards)}"]
    guard = guards[0]
    for key, want in GUARD_KEYS.items():
        got = guard.keys.get(key)
        if got != want:
            found = "no such line" if got is None else f"`{key}: {got}`"
            where = f"{source}: step {guard.name!r} (line {guard.line})"
            problems.append(f"{where}: step-level line `{key}: {want}` expected, found {found}")
    operators: set[str] = set()
    for step in steps:
        if not _is_upload_uses(step.keys.get("uses", "")):
            continue
        where = f"{source}: step {step.name!r} (line {step.line})"
        if step.line < guard.line:
            problems.append(f"{where}: an upload step comes before the guard step (line {guard.line})")
        condition = step.keys.get("if")
        if condition is None:
            problems.append(f"{where}: an upload step has no if: (it would run whatever the guard decided)")
            continue
        gate = UPLOAD_GATE.match(condition)
        if gate is None:
            problems.append(f"{where}: `if: {condition}` is not gated on steps.guard.outputs.artifacts_ok")
            continue
        operators.add(gate.group(1))
        if gate.group(1) == "!=" and step.path != RESULTS_ONLY_PATH:
            problems.append(
                f"{where}: a results-only upload needs path exactly {RESULTS_ONLY_PATH}, found {step.path!r}"
            )
    for operator, kind in (("==", "released"), ("!=", "withheld, results-only")):
        if operator not in operators:
            problems.append(f"{source}: no upload step gated on artifacts_ok {operator} 'true' ({kind})")
    return problems


# --- the sandbox and the runner ---------------------------------------------------------------------------------


class Sandbox(NamedTuple):
    base: Path  # holds the decoys; parent of the workspace
    ws: Path  # the guard's cwd
    outside: Path  # symlink targets
    script: Path
    gh_output: Path
    summary: Path
    stubs: Path  # directory of a stub `find`; first on PATH for a run that asks for it


@dataclass(frozen=True)
class Case:
    """What differs from a healthy workspace. After a withheld run every planted file and link must be gone."""

    name: str
    ok: bool = False  # expected artifacts_ok
    reason: tuple[str, ...] = ()  # substrings of reason= (CR and LF already shown as a space; BASE is replaced)
    remove: tuple[str, ...] = ()  # healthy-workspace paths to delete first
    files: tuple[str, ...] = ()  # log files to create (path relative to the workspace)
    links: tuple[tuple[str, str], ...] = ()  # (path in the workspace, target relative to Sandbox.base)
    marker: str | None = None  # content of test-results/scrub-complete.json instead of the valid marker
    venv_python: str | None = None  # last lines of a stub .venv/bin/python (it first creates VENV_PROOF in its cwd)
    find_stub: str | None = None  # body of a stub `find` that is first on PATH for this run (BASE is replaced)
    stubs: tuple[
        tuple[str, str], ...
    ] = ()  # (command, body) of more stubs, first on PATH like find_stub (BASE replaced)


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _make_sandbox(tmp_path: Path) -> Sandbox:
    """Workspace, decoys and I/O files, all below tmp_path (one tmp_path per test: xdist-safe)."""
    base = tmp_path.resolve() / "case"
    box = Sandbox(
        base,
        base / "ws",
        base / "outside",
        base / "io/guard.sh",
        base / "io/gh_output",
        base / "io/summary",
        base / "io/bin",
    )
    box.ws.mkdir(parents=True)
    box.script.parent.mkdir(parents=True)
    for rel in DECOYS:
        _write(base / rel, f"decoy {rel}\n")
    for rel, content in OUTSIDE.items():
        _write(box.outside / rel, content)
    box.gh_output.touch()
    box.summary.touch()
    return box


def _write_stub(path: Path, bash: str, body: str) -> None:
    """An executable bash script (callers pass paths below tmp_path only)."""
    _write(path, f"#!{bash}\n{body}\n")
    path.chmod(0o755)


def _build(box: Sandbox, case: Case, bash: str) -> None:
    for rel, content in HEALTHY.items():
        _write(box.ws / rel, content)
    if case.marker is not None:
        _write(box.ws / MARKER_PATH, case.marker)
    if case.venv_python is not None:
        _write_stub(box.ws / ".venv/bin/python", bash, f": > {VENV_PROOF}\n{case.venv_python}")
    if case.find_stub is not None:
        _write_stub(box.stubs / "find", bash, case.find_stub.replace(BASE, str(box.base)))
    for command, body in case.stubs:
        _write_stub(box.stubs / command, bash, body.replace(BASE, str(box.base)))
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


def _run_guard(
    bash: str, script: str, box: Sandbox, tmp_path: Path, stub_dir: Path | None = None
) -> subprocess.CompletedProcess[bytes]:
    """Run `script` as GitHub runs a bash step. Refuses (pytest.fail, never an assert: python -O strips those) before
    anything is written or run if the workspace does not resolve to a directory below tmp_path. A stub directory goes
    first on PATH and gets the same check; the rest of PATH stays, so the real python3 and tools remain reachable."""
    cwd = box.ws.resolve()
    root = tmp_path.resolve()
    if cwd == root:
        pytest.fail(f"refusing to run the guard in {cwd}: that is tmp_path itself", pytrace=False)
    if not cwd.is_relative_to(root):
        pytest.fail(f"refusing to run the guard in {cwd}: it is not below {root}", pytrace=False)
    path = os.environ.get("PATH", os.defpath)
    if stub_dir is not None:
        stubs = stub_dir.resolve()
        if not stubs.is_relative_to(root):
            pytest.fail(f"refusing to put {stubs} on PATH for the guard: it is not below {root}", pytrace=False)
        path = f"{stubs}{os.pathsep}{path}"
    box.script.write_text(script, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in ("BASH_ENV", "ENV")}
    env |= {"GITHUB_OUTPUT": str(box.gh_output), "GITHUB_STEP_SUMMARY": str(box.summary), "PATH": path}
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
    # Not checked here: logs in .venv or .git (the guard must leave them alone; the test checks that), and a log behind
    # a directory that the rm stub turned into a link (what is visible there is the outside file, checked by sha256).
    planted = [rel for rel in planted if not rel.startswith(IGNORED_DIRS) and not (ws / rel).parent.is_symlink()]
    assert [rel for rel in planted if os.path.lexists(ws / rel)] == [], "planted logs or links were not deleted"


def _assert_stub_effects(
    case: Case, box: Sandbox, stdout: bytes, summary: bytes, gh_output: bytes, reason: str
) -> None:
    """T-032: what a withheld run must show for the stubs and ignored directories of a case (else nothing)."""
    stubbed = dict(case.stubs)
    if "tr" in stubbed:  # F4: tr fails, so the display sites show the fixed text and never a name
        assert reason == DISPLAY_UNAVAILABLE
        out_lines, sum_lines = _lines(stdout), _lines(summary)
        assert f"artifact guard: deleted:{DISPLAY_UNAVAILABLE}" in out_lines
        assert f"Deleted before any upload:{DISPLAY_UNAVAILABLE}" in sum_lines
        for label, data in (("stdout", stdout), ("summary", summary), ("GITHUB_OUTPUT", gh_output)):
            assert RAW_NAME.encode() not in data, f"{label} shows a raw name although tr failed: {data!r}"
    if "rm" in stubbed:  # F2: the swap happened, and the outside logs are untouched
        assert (box.base / RM_SWAPPED).is_file(), "the rm stub never swapped the directory for a link"
        for rel, content in OUTSIDE.items():
            if rel.startswith("swap/"):
                assert (box.outside / rel).read_text(encoding="utf-8") == content, f"outside/{rel} changed"
        for rel in case.files:  # the log in the directory the guard listed (now renamed) is the one that was deleted
            parent = Path(rel).parent
            moved = box.ws / parent.with_name(f"{parent.name}.orig") / Path(rel).name
            assert not os.path.lexists(moved), f"{rel}: the listed log was not deleted inside its own directory"
    for rel in (
        r for r in case.files if r.startswith(IGNORED_DIRS)
    ):  # F2: .venv and .git are neither listed nor deleted
        assert (box.ws / rel).is_file(), f"{rel} was deleted"
        assert rel not in reason, f"{rel} was listed"


class Host(NamedTuple):
    """What this machine offers the guard: lookup results only, so the decision below needs no bash to be tested."""

    posix: bool
    bash: str | None
    python3: str | None
    find: str | None
    find_is_gnu: bool


def _look_up_host() -> Host:
    find = shutil.which("find")
    gnu = False
    if find is not None:
        version = subprocess.run([find, "--version"], capture_output=True, text=True, timeout=30, check=False)
        gnu = "GNU findutils" in version.stdout
    return Host(os.name == "posix", shutil.which("bash"), shutil.which("python3"), find, gnu)


def _on_ci(env: Mapping[str, str]) -> bool:
    """GITHUB_ACTIONS is exactly 'true', or CI is set to anything but '' / '0' / 'false' (exact match: CI=False counts
    as CI, so an odd value fails closed rather than skips)."""
    return env.get("GITHUB_ACTIONS") == "true" or env.get("CI", "") not in ("", "0", "false")


def _stop(env: Mapping[str, str], reason: str) -> NoReturn:
    """A missing prerequisite: a failure on a CI runner (all three workflows run on ubuntu-latest, which has every
    prerequisite, so a gap there is a broken runner and the guard cases must not vanish as skips), else a skip."""
    if _on_ci(env):
        pytest.fail(f"{reason} (CI is set: the guard regression must run on a runner, not skip)", pytrace=False)
    pytest.skip(reason)


def _require_prerequisites(env: Mapping[str, str], host: Host) -> str:
    """The path of bash, once this machine can run the guard faithfully; otherwise _stop (fail on CI, else skip)."""
    if not host.posix:
        _stop(env, "the guard is a bash step of a POSIX runner")
    bash = host.bash
    if bash is None:
        _stop(env, "bash is not installed")
    if host.python3 is None:
        _stop(env, "python3 is not on PATH: the guard reads the marker with it")
    if host.find is None:
        _stop(env, "find is not installed")
    if not host.find_is_gnu:
        _stop(env, "GNU find is required: the guard uses -P, -prune and -print0")
    return bash


@pytest.fixture(scope="module")
def bash_path() -> str:
    """bash, once this machine can run the guard faithfully (a skip, or a failure on CI, otherwise)."""
    return _require_prerequisites(os.environ, _look_up_host())


# --- the guard cases --------------------------------------------------------------------------------------------

# A stub `find`: for the search for pytestdebug*.log it prints two NUL-terminated names that real find cannot print
# with `find -P .` (an absolute path to the decoy BASE/x.log, and one with a .. component to the decoy c.log, which
# sits next to the workspace). For any other call it prints nothing. It always exits 0.
ADD_LOGS_STUB = rf"""for arg in "$@"; do
  if [ "$arg" = 'pytestdebug*.log' ]; then
    printf '%s\0' '{BASE}/x.log' './../c.log'
  fi
done
exit 0"""

# T-032 (F2): a stub `rm`. On its first call it replaces the workspace directory @DIR@ (where the guard just listed a
# log) with a symlink to BASE/outside/swap, which holds a log of the same name, and only then runs the real rm with the
# arguments it was given. The directory is renamed to @DIR@.orig, so the swap is one fixed sequence (no race, no sleep).
# A guard that deletes by path (rm -f -- @DIR@/x.log) follows the new link and deletes the outside file; a guard that
# deletes inside the directory it listed (find -execdir rm -f -- ./x.log) deletes the original. The flag file is
# written only after the link exists. `real` is the first rm on PATH without the stub directory (the first entry).
RM_SWAP_STUB = "\n".join(
    [
        'real=$(PATH="${PATH#*:}" command -v rm)',
        f'flag="{BASE}/{RM_SWAPPED}"',
        'if [ ! -e "$flag" ]; then',
        f'  mv -- "{BASE}/ws/@DIR@" "{BASE}/ws/@DIR@.orig" \\',
        f'    && ln -s "{BASE}/outside/swap" "{BASE}/ws/@DIR@" && : > "$flag"',
        "fi",
        'exec "$real" "$@"',
    ]
)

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
    # T-030 (a): a marker that exists but does not say scrub_complete is true (JSON `true` only: 1 is not true).
    Case("marker-scrub-complete-false", marker='{"scrub_complete": false}\n', reason=(NOT_JSON,)),
    Case("marker-scrub-complete-1-not-true", marker='{"scrub_complete": 1}\n', reason=(NOT_JSON,)),
    Case("marker-not-json", marker="scrub complete\n", reason=(NOT_JSON,)),
    Case("marker-json-not-an-object", marker='["scrub_complete", true]\n', reason=(NOT_JSON,)),
    # T-030 (b): a symlinked marker counts as missing, even though its target holds a valid marker; only the link goes.
    Case(
        "symlinked-marker",
        remove=(MARKER_PATH,),
        links=((MARKER_PATH, "outside/scrub-complete.json"),),
        reason=(f"scrub-complete marker {MARKER_PATH} is missing", LINKS.format("test-results") + MARKER_PATH),
    ),
    # T-030 (c): an executable .venv/bin/python in the workspace is used instead of python3; its exit status is the
    # verdict, and it leaves VENV_PROOF in the workspace (real python3 would read the valid marker as true).
    Case("venv-python-stub-exits-0", ok=True, venv_python="exit 0"),
    Case("venv-python-stub-exits-1", venv_python="exit 1", reason=(NOT_JSON,)),
    # T-030 (d): every find fails (exit 2, no output): fail closed, one reason per search, nothing outside is touched.
    Case(
        "find-fails-closed",
        find_stub="exit 2",
        reason=(
            "could not search the workspace for a pytest debug log",
            "could not search test-results/ for symbolic links",
            "could not search test-results/ for log files",
            "could not search reports/ for symbolic links",
            "could not search reports/ for log files",
        ),
    ),
    # T-030 (e): find lists an absolute path to a decoy log (BASE/x.log) and ./../c.log (the .. component, after the
    # leading ./ is cut). add_logs must refuse both: no rm of either, a reason instead. Only the search for
    # pytestdebug*.log lists them; every other find call (the symlink and *.log searches) prints nothing and exits 0.
    Case(
        "add-logs-refuses-absolute-and-dotdot-names",
        find_stub=ADD_LOGS_STUB,
        reason=(f"{ADD_LOGS_REFUSAL}{BASE}/x.log", f"{ADD_LOGS_REFUSAL}../c.log"),
    ),
    # T-032 (F4 pin): ESC, TAB, DEL and 0x01 in names. Each byte is shown as exactly one space: four in a row give
    # four spaces (a squeezed or deleted byte would give fewer), and none reaches stdout, the summary or GITHUB_OUTPUT.
    Case(
        "ctl-bytes-log-in-test-results",
        files=(f"test-results/a{CTL}z.log",),
        reason=(LOGS + f"test-results/a{CTL_SHOWN}z.log",),
    ),
    Case(
        "ctl-bytes-log-in-reports",
        files=("reports/a\x1bb\tc\x7fd\x01e.log",),
        reason=(LOGS + "reports/a b c d e.log",),
    ),
    Case(
        "ctl-bytes-pytestdebug-in-workspace",
        files=(f"pytestdebug{CTL}z.log",),
        reason=(LOGS + f"pytestdebug{CTL_SHOWN}z.log",),
    ),
    Case(
        "ctl-bytes-symlink",
        links=((f"test-results/a{CTL}z", "outside"),),
        reason=(LINKS.format("test-results") + f"test-results/a{CTL_SHOWN}z",),
    ),
    # Bytes >= 0x80 are left alone: the e-acute stays one character (and the diaeresis in the second name too).
    Case(
        "ctl-bytes-and-non-ascii-name",
        files=("test-results/café\x1bz.log", "test-results/naïve.log"),
        reason=(LOGS, "test-results/café z.log", "test-results/naïve.log"),  # find lists them in any order
    ),
    # tr fails: the display sites show a fixed text and never the raw name; the real files are still removed.
    Case(
        "ctl-bytes-tr-fails-shows-display-unavailable",
        files=(f"test-results/{RAW_NAME}{CTL}.log",),
        reason=(DISPLAY_UNAVAILABLE,),
        stubs=(("tr", "exit 1"),),
    ),
    # T-032 (F2 pin): the listed directory is swapped for a link to an outside directory just before the first rm.
    Case(
        "rm-stub-swaps-test-results-subdir-for-a-link",
        files=("test-results/sub/x.log",),
        reason=(LOGS + "test-results/sub/x.log",),
        stubs=(("rm", RM_SWAP_STUB.replace("@DIR@", "test-results/sub")),),
    ),
    Case(
        "rm-stub-swaps-workspace-dir-for-a-link",
        files=("wsdir/pytestdebug1.log",),
        reason=(LOGS + "wsdir/pytestdebug1.log",),
        stubs=(("rm", RM_SWAP_STUB.replace("@DIR@", "wsdir")),),
    ),
    # T-032 (F2 pin): .venv and .git are pruned: a pytestdebug*.log in them is not listed and not deleted.
    Case(
        "pytestdebug-in-venv-and-git-is-left-alone",
        files=(
            ".venv/pytestdebug1.log",
            ".git/pytestdebug1.log",
            ".venv/lib/pytestdebug2.log",
            "test-results/debug.log",
        ),
        reason=(LOGS + "test-results/debug.log",),
    ),
    Case(
        "pytestdebug-in-venv-and-git-does-not-withhold",
        ok=True,
        files=(".venv/pytestdebug1.log", ".git/pytestdebug1.log"),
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
    _build(box, case, bash_path)
    decoys_before = _snapshot(box.base, skip=("ws", "io"))
    ws_before = _snapshot(box.ws)
    assert set(DECOYS) <= set(decoys_before), "the decoy snapshot is incomplete"

    stub_dir = box.stubs if case.find_stub is not None or case.stubs else None
    proc = _run_guard(bash_path, _guard_script(workflow), box, tmp_path, stub_dir)
    gh_output, summary = box.gh_output.read_bytes(), box.summary.read_bytes()
    out_lines, gh_lines, sum_lines = _lines(proc.stdout), _lines(gh_output), _lines(summary)

    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")
    proof = (VENV_PROOF,) if case.venv_python is not None else ()
    for name in proof:
        assert (box.ws / name).is_file(), "the stub .venv/bin/python never ran: the guard did not prefer it to python3"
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
    # T-032 (F4): no byte 0x01-0x1F or 0x7F (LF excepted: it ends the lines) on stdout, in the summary or GITHUB_OUTPUT.
    for label, data in (("stdout", proc.stdout), ("summary", summary), ("GITHUB_OUTPUT", gh_output)):
        assert CONTROL_BYTES.search(data) is None, f"{label} holds a control byte: {data!r}"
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
        # (the stub python's proof file is the only thing that may have been added)
        assert _snapshot(box.ws, skip=proof) == ws_before, (
            "a workspace with a valid marker and no logs or links changed"
        )
    else:
        assert len(reason_lines) == 1, f"a withheld run writes one reason= line: {gh_lines!r}"
        assert gh_lines == ["artifacts_ok=false", reason_lines[0]]
        reason = reason_lines[0].removeprefix("reason=")
        for part in case.reason:
            expected = part.replace(BASE, str(box.base))
            assert expected in reason, f"reason= lacks {expected!r}: {reason!r}"
        assert f"::warning::artifacts withheld: scrub incomplete: {reason}" in out_lines
        assert f"Reason: {reason}" in sum_lines
        assert all(line.startswith(("::warning::", "::error::", "artifact guard: ")) for line in out_lines)
        _assert_scrubbed(box.ws, case)
        _assert_stub_effects(case, box, proc.stdout, summary, gh_output, reason)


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
    with pytest.raises(pytest.fail.Exception, match="refusing to run the guard"):
        _run_guard("bash", "exit 0\n", box, tmp_path)
    assert not box.script.exists(), "the script was written although the workspace was refused"


@pytest.mark.parametrize("where", ["parent-of-tmp-path", "symlink-out-of-tmp-path"])
def test_runner_refuses_a_stub_directory_outside_tmp_path(where: str, tmp_path: Path) -> None:
    """The same check for the directory put first on PATH: stubs live below tmp_path or the run does not start."""
    stubs = tmp_path.parent if where == "parent-of-tmp-path" else tmp_path / "escape"
    if where == "symlink-out-of-tmp-path":
        stubs.symlink_to(tmp_path.parent)
    box = _make_sandbox(tmp_path)
    with pytest.raises(pytest.fail.Exception, match="refusing to put"):
        _run_guard("bash", "exit 0\n", box, tmp_path, stubs)
    assert not box.script.exists(), "the script was written although the stub directory was refused"


def test_runner_refusal_is_an_explicit_call_not_an_assert_statement() -> None:
    """python -O removes assert statements. The cwd check of _run_guard must therefore be a call (pytest.fail)."""
    tree = ast.parse(inspect.getsource(_run_guard))
    assert [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Assert)] == []
    calls = [ast.unparse(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)]
    assert calls.count("pytest.fail") >= 3, "expected the two cwd refusals and the stub-directory refusal"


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


# --- the prerequisites: skip off CI, fail on CI (no bash needed; these always run) ----------------------------------

FULL_HOST = Host(posix=True, bash="/usr/bin/bash", python3="/usr/bin/python3", find="/usr/bin/find", find_is_gnu=True)
# gap id -> (a host with exactly that prerequisite missing, the reason a skip must carry)
GAPS = {
    "not-posix": (FULL_HOST._replace(posix=False), "the guard is a bash step of a POSIX runner"),
    "no-bash": (FULL_HOST._replace(bash=None), "bash is not installed"),
    "no-python3": (FULL_HOST._replace(python3=None), "python3 is not on PATH: the guard reads the marker with it"),
    "no-find": (FULL_HOST._replace(find=None, find_is_gnu=False), "find is not installed"),
    "find-not-gnu": (
        FULL_HOST._replace(find_is_gnu=False),
        "GNU find is required: the guard uses -P, -prune and -print0",
    ),
}


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        pytest.param({"GITHUB_ACTIONS": "true"}, True, id="github-actions-true"),
        pytest.param({"CI": "true"}, True, id="ci-true"),
        pytest.param({"CI": "1"}, True, id="ci-1"),
        pytest.param({"CI": "yes"}, True, id="ci-yes"),
        pytest.param({"GITHUB_ACTIONS": "true", "CI": "false"}, True, id="github-actions-true-wins-over-ci-false"),
        pytest.param({"GITHUB_ACTIONS": "false", "CI": "1"}, True, id="ci-1-wins-over-github-actions-false"),
        pytest.param({}, False, id="neither-set"),
        pytest.param({"CI": ""}, False, id="ci-empty"),
        pytest.param({"CI": "0"}, False, id="ci-0"),
        pytest.param({"CI": "false"}, False, id="ci-false"),
        pytest.param({"GITHUB_ACTIONS": "false"}, False, id="github-actions-false"),
        pytest.param({"GITHUB_ACTIONS": ""}, False, id="github-actions-empty"),
    ],
)
def test_ci_is_detected_from_github_actions_or_ci(env: dict[str, str], expected: bool) -> None:
    assert _on_ci(env) is expected


@pytest.mark.parametrize("env", [{"GITHUB_ACTIONS": "true"}, {"CI": "1"}], ids=["github-actions-true", "ci-1"])
@pytest.mark.parametrize("gap", GAPS)
def test_a_missing_prerequisite_fails_on_ci(gap: str, env: dict[str, str]) -> None:
    host, reason = GAPS[gap]
    with pytest.raises(pytest.fail.Exception) as outcome:
        _require_prerequisites(env, host)
    assert reason in str(outcome.value), "the failure must carry the reason of the gap"


@pytest.mark.parametrize("env", [{}, {"CI": "false"}], ids=["ci-unset", "ci-false"])
@pytest.mark.parametrize("gap", GAPS)
def test_a_missing_prerequisite_still_skips_off_ci(gap: str, env: dict[str, str]) -> None:
    host, reason = GAPS[gap]
    with pytest.raises(pytest.skip.Exception) as outcome:
        _require_prerequisites(env, host)
    assert str(outcome.value) == reason


@pytest.mark.parametrize("env", [{}, {"GITHUB_ACTIONS": "true"}], ids=["ci-unset", "github-actions-true"])
def test_a_complete_host_gets_bash_on_and_off_ci(env: dict[str, str]) -> None:
    assert _require_prerequisites(env, FULL_HOST) == "/usr/bin/bash"


def test_the_first_missing_prerequisite_is_the_one_reported() -> None:
    nothing = Host(posix=True, bash=None, python3=None, find=None, find_is_gnu=False)
    with pytest.raises(pytest.skip.Exception) as outcome:
        _require_prerequisites({}, nothing)
    assert str(outcome.value) == "bash is not installed"


# --- the wiring around the guard, by text -----------------------------------------------------------------------

WF_HEAD = "jobs:\n  regression:\n    steps:\n      - uses: actions/checkout@v4\n"
WF_GUARD = (
    f"      - name: {STEP_NAME}\n"
    "        id: guard\n"
    "        if: always()\n"
    "        shell: bash\n"
    "        run: |\n"
    "          echo guard\n"
)
WF_UPLOAD_ALL = (
    "      - name: Upload reports and evidence\n"
    "        if: always() && steps.guard.outputs.artifacts_ok == 'true'\n"
    "        uses: actions/upload-artifact@v4\n"
    "        with:\n"
    "          name: all\n"
    "          path: |\n"
    "            reports/\n"
    "            test-results/\n"
)
WF_UPLOAD_RESULTS = (
    "      - name: Upload results.json only (artifacts withheld)\n"
    "        if: always() && steps.guard.outputs.artifacts_ok != 'true'\n"
    "        uses: actions/upload-artifact@v4\n"
    "        with:\n"
    "          name: results-only\n"
    f"          path: {RESULTS_ONLY_PATH}\n"
)
GOOD_WORKFLOW = WF_HEAD + WF_GUARD + WF_UPLOAD_ALL + WF_UPLOAD_RESULTS
ALL_NAME, RESULTS_NAME = "Upload reports and evidence", "Upload results.json only (artifacts withheld)"
ALL_IF = "        if: always() && steps.guard.outputs.artifacts_ok == 'true'\n"
RESULTS_IF = "        if: always() && steps.guard.outputs.artifacts_ok != 'true'\n"
# T-032 (F1): the real shape of the results-only gate (main.yml): the withheld test plus a hashFiles term.
HASH_TERM = " && hashFiles('test-results/results.json') != ''"
UPLOAD_V4 = "uses: actions/upload-artifact@v4"
SHA_PIN = "0123456789abcdef0123456789abcdef01234567"  # 40 hex digits; the check reads text, nothing is fetched
# Spellings of an upload's uses: value that the check must still treat as an upload (each replaces one uses: line).
SPELLINGS = {
    "single-quoted": "uses: 'actions/upload-artifact@v4'",
    "double-quoted": 'uses: "actions/upload-artifact@v4"',
    "merge": "uses: actions/upload-artifact/merge@v4",
    "sha-pinned": f"uses: actions/upload-artifact@{SHA_PIN}",
    "mixed-case": "uses: Actions/Upload-Artifact@v4",
}


def _workflow_with_released_upload(uses: str, condition: str = ALL_IF) -> str:
    """The guard, the released upload with only its uses: and if: lines changed, then the results-only upload."""
    released = WF_UPLOAD_ALL.replace(UPLOAD_V4, uses).replace(ALL_IF, condition)
    return WF_HEAD + WF_GUARD + released + WF_UPLOAD_RESULTS


def _workflow_with_results_gate(suffix: str) -> str:
    """The synthetic workflow whose results-only upload has the real-shaped gate (hashFiles term) followed by suffix."""
    gate = RESULTS_IF.removesuffix("\n") + HASH_TERM + suffix + "\n"
    assert RESULTS_IF in WF_UPLOAD_RESULTS, "the replace below must hit"
    return WF_HEAD + WF_GUARD + WF_UPLOAD_ALL + WF_UPLOAD_RESULTS.replace(RESULTS_IF, gate)


# T-032 (F3): a list item in flow style, placed in a steps: list right after WF_HEAD.
FLOW_STEP = "      - {name: Sneak, uses: actions/upload-artifact@v4}\n"


@pytest.mark.parametrize("workflow", WORKFLOWS)
def test_guard_wiring_in_workflow(workflow: str) -> None:
    problems = _wiring_problems(_workflow_text(workflow), f".github/workflows/{workflow}")
    assert problems == [], "\n".join(problems)


def test_wiring_check_accepts_a_correct_synthetic_workflow() -> None:
    problems = _wiring_problems(GOOD_WORKFLOW, "synthetic.yml")
    assert problems == [], "the baseline of the mutants below must itself be clean"


def test_wiring_check_accepts_the_real_shaped_results_only_gate() -> None:
    """Positive control of the hashFiles case below: the same gate without the || always() suffix is clean."""
    problems = _wiring_problems(_workflow_with_results_gate(""), "synthetic.yml")
    assert problems == [], "\n".join(problems)


def test_wiring_check_fails_closed_on_a_flow_style_step() -> None:
    """A `- {...}` item is not read by the parser, so it must be reported (file and line) instead of skipped."""
    text = WF_HEAD + FLOW_STEP + WF_GUARD + WF_UPLOAD_ALL + WF_UPLOAD_RESULTS
    line = WF_HEAD.count("\n") + 1
    problems = _wiring_problems(text, "synthetic.yml")
    assert len(problems) == 1, "\n".join(problems)
    assert f"synthetic.yml: line {line}: flow-style steps" in problems[0]
    assert "not supported" in problems[0]
    # It is also reported when the guard step is missing (the early return), and block style is untouched.
    assert any("flow-style steps" in p for p in _wiring_problems(WF_HEAD + FLOW_STEP, "synthetic.yml"))
    assert _wiring_problems(WF_HEAD + WF_GUARD + WF_UPLOAD_ALL + WF_UPLOAD_RESULTS, "synthetic.yml") == []


@pytest.mark.parametrize(
    ("text", "step", "message"),
    [
        pytest.param(
            GOOD_WORKFLOW.replace("        id: guard\n", ""),
            STEP_NAME,
            "step-level line `id: guard`",
            id="guard-without-id",
        ),
        pytest.param(
            GOOD_WORKFLOW.replace("        id: guard\n", "        env:\n          id: guard\n"),
            STEP_NAME,
            "step-level line `id: guard`",
            id="guard-id-only-nested-in-env",
        ),
        pytest.param(
            GOOD_WORKFLOW.replace("        if: always()\n        shell", "        if: success()\n        shell"),
            STEP_NAME,
            "step-level line `if: always()`",
            id="guard-without-always",
        ),
        pytest.param(
            GOOD_WORKFLOW.replace("        shell: bash\n", ""),
            STEP_NAME,
            "step-level line `shell: bash`",
            id="guard-without-shell-bash",
        ),
        pytest.param(GOOD_WORKFLOW.replace(ALL_IF, ""), ALL_NAME, "has no if:", id="upload-without-if"),
        pytest.param(
            GOOD_WORKFLOW.replace(ALL_IF, "        if: always()\n"),
            ALL_NAME,
            "not gated on steps.guard.outputs.artifacts_ok",
            id="upload-without-guard-condition",
        ),
        pytest.param(
            GOOD_WORKFLOW.replace(ALL_IF, "        if: steps.guard.outputs.artifacts_ok == 'true'\n"),
            ALL_NAME,
            "not gated on steps.guard.outputs.artifacts_ok",
            id="upload-gate-without-always",
        ),
        pytest.param(
            GOOD_WORKFLOW.replace(ALL_IF, ALL_IF.removesuffix("\n") + " || github.event_name == 'push'\n"),
            ALL_NAME,
            "not gated on steps.guard.outputs.artifacts_ok",
            id="upload-gate-widened-with-or",
        ),
        pytest.param(
            GOOD_WORKFLOW.replace(f"path: {RESULTS_ONLY_PATH}", "path: test-results/"),
            RESULTS_NAME,
            f"path exactly {RESULTS_ONLY_PATH}",
            id="results-only-upload-with-another-path",
        ),
        pytest.param(
            GOOD_WORKFLOW.replace(f"path: {RESULTS_ONLY_PATH}", "path: |\n            test-results/results.json"),
            RESULTS_NAME,
            f"path exactly {RESULTS_ONLY_PATH}",
            id="results-only-upload-with-a-block-path",
        ),
        pytest.param(
            WF_HEAD + WF_UPLOAD_ALL + WF_GUARD + WF_UPLOAD_RESULTS,
            ALL_NAME,
            "comes before the guard step",
            id="upload-before-the-guard",
        ),
        pytest.param(
            WF_HEAD + WF_GUARD + WF_UPLOAD_ALL,
            None,
            "no upload step gated on artifacts_ok != 'true'",
            id="no-results-only-upload",
        ),
        pytest.param(
            WF_HEAD + WF_GUARD + WF_UPLOAD_RESULTS,
            None,
            "no upload step gated on artifacts_ok == 'true'",
            id="no-released-upload",
        ),
        pytest.param(WF_HEAD + WF_UPLOAD_ALL + WF_UPLOAD_RESULTS, None, "found 0", id="guard-step-missing"),
        pytest.param(WF_HEAD + WF_GUARD + WF_GUARD, None, "found 2", id="guard-step-twice"),
        pytest.param(
            GOOD_WORKFLOW.replace(ALL_IF, ALL_IF.removesuffix("\n") + " && true || always()\n"),
            ALL_NAME,
            "not gated on steps.guard.outputs.artifacts_ok",
            id="upload-gate-and-true-or-always",
        ),
        pytest.param(
            WF_HEAD + WF_GUARD + WF_UPLOAD_ALL + WF_UPLOAD_RESULTS.replace("!= 'true'\n", "!= 'true' || always()\n"),
            RESULTS_NAME,
            "not gated on steps.guard.outputs.artifacts_ok",
            id="results-only-gate-with-or-always",
        ),
        pytest.param(
            _workflow_with_results_gate(" || always()"),
            RESULTS_NAME,
            "not gated on steps.guard.outputs.artifacts_ok",
            id="results-only-real-gate-with-hashfiles-and-or-always",
        ),
        pytest.param(
            _workflow_with_released_upload(SPELLINGS["single-quoted"], condition=""),
            ALL_NAME,
            "has no if:",
            id="single-quoted-uses-without-if",
        ),
        pytest.param(
            _workflow_with_released_upload(SPELLINGS["double-quoted"], condition=""),
            ALL_NAME,
            "has no if:",
            id="double-quoted-uses-without-if",
        ),
        pytest.param(
            _workflow_with_released_upload(SPELLINGS["merge"], condition=""),
            ALL_NAME,
            "has no if:",
            id="merge-uses-without-if",
        ),
        pytest.param(
            _workflow_with_released_upload(SPELLINGS["sha-pinned"], condition=""),
            ALL_NAME,
            "has no if:",
            id="sha-pinned-uses-without-if",
        ),
        pytest.param(
            _workflow_with_released_upload(SPELLINGS["mixed-case"], condition=""),
            ALL_NAME,
            "has no if:",
            id="mixed-case-uses-without-if",
        ),
    ],
)
def test_wiring_check_names_the_file_and_the_step(text: str, step: str | None, message: str) -> None:
    hits = [problem for problem in _wiring_problems(text, "synthetic.yml") if message in problem]
    assert hits, f"no problem mentions {message!r}"
    assert all("synthetic.yml" in problem for problem in hits)
    assert step is None or all(repr(step) in problem for problem in hits), f"a problem does not name step {step!r}"


@pytest.mark.parametrize("spelling", list(SPELLINGS))
@pytest.mark.parametrize("upload", ["released", "results-only"])
def test_wiring_check_accepts_upload_spellings_with_their_gate(upload: str, spelling: str) -> None:
    """A quoted, merge, sha-pinned or mixed-case upload with its correct gate is still an upload, and it passes."""
    uses = SPELLINGS[spelling]
    released = WF_UPLOAD_ALL.replace(UPLOAD_V4, uses) if upload == "released" else WF_UPLOAD_ALL
    results = WF_UPLOAD_RESULTS.replace(UPLOAD_V4, uses) if upload == "results-only" else WF_UPLOAD_RESULTS
    problems = _wiring_problems(WF_HEAD + WF_GUARD + released + results, "synthetic.yml")
    assert problems == [], "\n".join(problems)


def test_wiring_parser_reads_step_level_keys_only() -> None:
    steps = _parse_steps(GOOD_WORKFLOW)
    assert [s.name for s in steps] == ["actions/checkout@v4", STEP_NAME, ALL_NAME, RESULTS_NAME]
    guard, upload_all, upload_results = steps[1:]
    assert (guard.keys["id"], guard.keys["if"], guard.keys["shell"]) == ("guard", "always()", "bash")
    assert upload_all.keys["uses"] == "actions/upload-artifact@v4"
    assert (upload_all.path, upload_results.path) == ("|", RESULTS_ONLY_PATH), "with.path is read, a block shows as |"
    assert upload_all.keys["name"] == ALL_NAME, "with: name: all must not replace the step's own name"
