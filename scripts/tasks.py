r"""Auditable task register + lifecycle for the agent organisation.

BACKLOG -> ASSIGNED -> IN_PROGRESS -> REVIEW -> APPROVED -> COMPLETE (+ BLOCKED, REJECTED)

Usage:
  python scripts/tasks.py new --id T-001 --objective ... --agent ui-engineer \
      --deliverable ... --accept ... [--req ..] [--risk ..] [--files ..]
  python scripts/tasks.py move T-001 ASSIGNED [--by test-lead] [--reason ...]
  python scripts/tasks.py handoff T-001 agents/handoffs/T-001-ui-engineer.json
  python scripts/tasks.py list | validate | schema
"""

from __future__ import annotations

import argparse
import json
import os
import posixpath
import re
import subprocess
import sys
import unicodedata
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents.contracts.models import OPEN, TRANSITIONS, Handoff, HistoryEntry, Register, Status, Task

ROOT = Path(__file__).resolve().parents[1]  # repo root for absolute locked paths (symlinks in it resolved)
REGISTER = ROOT / "agents/tasks/register.json"  # anchored to the checkout holding this script, never to the cwd


def load() -> Register:
    return Register.model_validate_json(REGISTER.read_text()) if REGISTER.exists() else Register()


def save(reg: Register) -> None:
    REGISTER.parent.mkdir(parents=True, exist_ok=True)
    REGISTER.write_text(reg.model_dump_json(indent=2) + "\n")


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def find(reg: Register, tid: str) -> Task:
    for t in reg.tasks:
        if t.id == tid:
            return t
    raise SystemExit(f"no such task {tid}")


GLOB_CHARS = "*?["
WORKTREE_DIR = ".claude/worktrees"  # Claude Code worktrees live here; a lock may never be spelled through it
# Variables that point git at a different repository (set e.g. inside git hooks); never inherit them.
GIT_REDIRECT_VARS = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_COMMON_DIR",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_NAMESPACE",
    "GIT_PREFIX",
    "GIT_CEILING_DIRECTORIES",
)


class LockPathError(ValueError):
    """A locked path that cannot be compared safely (escapes the repo, glob pattern, empty)."""


def worktree_roots(root: Path = ROOT) -> list[str]:
    """POSIX paths of every checkout of this repo (main checkout and linked worktrees), plus `root`.

    Asked of git (`git worktree list --porcelain`, run in `root`), so the answer is the same from whichever
    checkout tasks.py runs in. Raises LockPathError when git cannot answer (fail closed).
    """
    env = {k: v for k, v in os.environ.items() if k not in GIT_REDIRECT_VARS}
    try:
        out = subprocess.run(
            ["git", "worktree", "list", "--porcelain"],
            cwd=root, env=env, capture_output=True, text=True, timeout=30, check=True,
        ).stdout  # fmt: skip
    except (OSError, subprocess.SubprocessError) as exc:
        raise LockPathError(f"cannot list git worktrees ({type(exc).__name__}); absolute paths are rejected") from exc
    roots = {root.as_posix()}
    block: list[str] = []
    for line in [*out.splitlines(), ""]:
        if line:
            block.append(line)
            continue
        if block and block[0].startswith("worktree ") and "bare" not in block:
            roots.add(posixpath.normpath(block[0][len("worktree ") :]))
        block = []
    return sorted(roots)


def normalise(path: str, root: Path = ROOT) -> str:
    """Repo-relative POSIX form of a locked path, or LockPathError.

    Rejected: empty, leading/trailing whitespace, backslashes (never normalised to '/'), control characters
    (U+0000-U+001F, U+007F), any non-ASCII character (Unicode rule: this covers non-NFC text, format
    characters such as ZWSP and U+202E, U+2028/U+2029, C1 controls and look-alikes such as U+FF0F), glob
    characters, paths that escape the repository, and any path under .claude/worktrees/ after mapping.
    Purely lexical otherwise: collapses '.', '..', repeated and trailing slashes. An absolute path must lie
    inside a checkout of this repo (main checkout or any git worktree, see worktree_roots()); it is mapped to
    its path relative to the innermost such checkout, so `<worktree>/x` and `x` conflict, whichever checkout
    runs this. If git cannot list the worktrees, absolute paths are rejected. The path itself is never
    resolved against the filesystem (symlinks are not followed), so an absolute path spelled through a
    symlinked alias of a checkout is rejected as outside. The repo root itself normalises to '.', which
    overlaps every path.

    Absolute entries therefore depend on live git state: whether `<dir>/x` is accepted, and what it maps to,
    follows `git worktree list` at the time of the check, so a register entry can become invalid when a
    worktree is removed (it is then just a directory under .claude/worktrees/). Prefer repo-relative entries.
    """
    if not path:
        raise LockPathError(f"invalid locked path {path!r}: empty")
    if path != path.strip():
        raise LockPathError(f"invalid locked path {path!r}: leading or trailing whitespace not allowed")
    if "\\" in path:
        raise LockPathError(f"invalid locked path {path!r}: backslash not allowed; use '/' separators")
    if any(ord(c) < 0x20 or ord(c) == 0x7F for c in path):
        raise LockPathError(f"invalid locked path {path!r}: control character not allowed")
    if non_ascii := sorted({c for c in path if ord(c) > 0x7F}):
        shown = ", ".join(f"U+{ord(c):04X} ({unicodedata.category(c)})" for c in non_ascii)
        raise LockPathError(
            f"invalid locked path {path!r}: non-ASCII character(s) {shown} not allowed (Unicode rule: locked paths "
            "are ASCII-only, so non-NFC text, format characters such as ZWSP or U+202E, U+2028/U+2029, "
            "C1 controls and look-alikes such as U+FF0F are all rejected)"
        )
    if found := sorted({c for c in path if c in GLOB_CHARS}):
        raise LockPathError(
            f"invalid locked path {path!r}: glob character(s) {''.join(found)!r} not allowed; lock literal paths"
        )
    if path.startswith("/"):
        norm = posixpath.normpath("/" + path.lstrip("/"))  # '//x' is the same file as '/x'
        inside = [r for r in worktree_roots(root) if norm == r or norm.startswith(r.rstrip("/") + "/")]
        if not inside:
            raise LockPathError(
                f"invalid locked path {path!r}: absolute path outside the repository {root.as_posix()}"
                " and its worktrees"
            )
        base = max(inside, key=len)  # innermost checkout (worktrees may nest under the main checkout)
        rel = "." if norm == base else norm[len(base.rstrip("/")) + 1 :]
    else:
        rel = posixpath.normpath(path)
        if rel == ".." or rel.startswith("../"):
            raise LockPathError(f"invalid locked path {path!r}: escapes the repository (normalises to {rel!r})")
    if (rel + "/").casefold().startswith(WORKTREE_DIR + "/"):
        raise LockPathError(
            f"invalid locked path {path!r}: under {WORKTREE_DIR}/ (normalises to {rel!r}); a worktree's files are "
            "locked by their repo-relative path, which a path spelled through the worktree directory would bypass"
        )
    return rel


def path_errors(paths: list[str]) -> list[str]:
    errors = []
    for p in paths:
        try:
            normalise(p)
        except LockPathError as exc:
            errors.append(str(exc))
    return errors


def overlaps(a: str, b: str) -> bool:
    """True when two locked paths are the same or one is a directory containing the other.

    Both paths are normalised first; an invalid path raises LockPathError instead of being compared.
    """
    pa, pb = PurePosixPath(normalise(a)).parts, PurePosixPath(normalise(b)).parts
    n = min(len(pa), len(pb))
    return pa[:n] == pb[:n]


SCOPE_EXEMPT = ("agents/tasks/register.json",)  # written by tasks.py itself, never locked


def covers(locked: str, changed: str) -> bool:
    """True when `locked` is `changed` or a directory containing it (unlike overlaps, not symmetric)."""
    pl, pc = PurePosixPath(normalise(locked)).parts, PurePosixPath(normalise(changed)).parts
    return pc[: len(pl)] == pl


PROSE_ENTRY = re.compile(r"^(?P<path>.+?) \(.*\)$", re.DOTALL)


def entry_path(entry: str) -> str:
    """The path of a files_changed entry: its leading path token.

    Existing handoffs write "path (description)". The path is everything before the FIRST " (" (a space then an
    opening parenthesis), provided the entry ends with ")"; that trailing " (...)" is the description and is
    dropped. An entry without that shape is taken whole, so a bare path may contain spaces or parentheses
    ("my dir/a.py", "dir(1)/a.py"). A path that itself contains " (" cannot be written in the prose form (it
    would be cut there); give it as a bare path.
    """
    m = PROSE_ENTRY.match(entry)
    return m.group("path") if m else entry


def scope_errors(task: Task, ho: Handoff, handoff_path: str) -> list[str]:
    """One message per files_changed entry of `ho` that task.files_locked does not cover.

    Each entry is first reduced to its path by entry_path ("path (description)" -> "path"). The handoff file itself
    (`handoff_path`, repo-relative) and the register are exempt. A path that is not valid is reported as uncovered,
    with the reason. Invalid locked paths are skipped (path_errors reports them).
    """
    locked = [p for p in task.files_locked if not path_errors([p])]
    exempt = {normalise(handoff_path), *SCOPE_EXEMPT}
    errors = []
    for entry in ho.files_changed:
        path = entry_path(entry)
        try:
            if normalise(path) in exempt or any(covers(lk, path) for lk in locked):
                continue
            errors.append(f"{task.id}: files_changed entry not covered by files_locked: {path!r}")
        except LockPathError as exc:
            errors.append(f"{task.id}: files_changed entry not covered by files_locked: {exc}")
    return errors


def lock_conflicts(reg: Register, task: Task) -> list[str]:
    """Overlaps with other open tasks. Invalid paths are skipped here; path_errors() reports them."""

    def valid(paths: list[str]) -> list[str]:
        return [p for p in paths if not path_errors([p])]

    mine = valid(task.files_locked)
    return [
        f"{f} (held by {t.id})"
        for t in reg.tasks
        if t.id != task.id and t.status in OPEN
        for f in valid(t.files_locked)
        if any(overlaps(f, m) for m in mine)
    ]


def transition(reg: Register, task: Task, new: Status, by: str, note: str = "") -> None:
    if new not in TRANSITIONS[task.status]:
        raise SystemExit(f"illegal transition {task.id}: {task.status} -> {new}")
    if new in (Status.BLOCKED, Status.REJECTED) and not note:
        raise SystemExit(f"{new} requires --reason")
    if new == Status.ASSIGNED and (c := lock_conflicts(reg, task)):
        raise SystemExit(f"file lock conflict: {', '.join(c)}")
    if new == Status.IN_PROGRESS:
        for dep in task.dependencies:
            if find(reg, dep).status != Status.COMPLETE:
                raise SystemExit(f"dependency {dep} not COMPLETE")
    if new == Status.APPROVED and by != "test-lead":
        raise SystemExit("only test-lead may approve")
    if new == Status.REVIEW and not task.handoffs:
        raise SystemExit("REVIEW requires a handoff record (use `handoff`)")
    task.status = new
    task.history.append(HistoryEntry(at=now(), status=new, by=by, note=note))


def validate(reg: Register) -> list[str]:
    errors: list[str] = []
    ids = [t.id for t in reg.tasks]
    if len(ids) != len(set(ids)):
        errors.append("duplicate task ids")
    for t in reg.tasks:
        for d in t.dependencies:
            if d not in ids:
                errors.append(f"{t.id}: unknown dependency {d}")
        prev = Status.BACKLOG
        for h in t.history[1:]:
            if h.status not in TRANSITIONS[prev]:
                errors.append(f"{t.id}: illegal history {prev}->{h.status}")
            prev = h.status
        if t.history and t.history[-1].status != t.status:
            errors.append(f"{t.id}: status does not match history")
        for hp in t.handoffs:
            try:
                ho = Handoff.model_validate_json((ROOT / hp).read_text())  # ROOT / absolute path is that absolute path
            except Exception as exc:  # report every invalid handoff, do not hide it
                errors.append(f"{t.id}: invalid handoff {hp}: {exc}")
                continue
            if t.status in OPEN:  # COMPLETE and REJECTED tasks are historical: their scope is not re-checked
                errors.extend(scope_errors(t, ho, hp))
        errors.extend(f"{t.id}: {e}" for e in path_errors(t.files_locked))
        if t.status in OPEN and (c := lock_conflicts(reg, t)):
            errors.append(f"{t.id}: lock conflict {c}")
    return errors


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new")
    n.add_argument("--id", required=True)
    n.add_argument("--objective", required=True)
    n.add_argument("--agent", required=True)
    n.add_argument("--req", nargs="*", default=[])
    n.add_argument("--risk", nargs="*", default=[])
    n.add_argument("--input", nargs="*", default=[])
    n.add_argument("--depends", nargs="*", default=[])
    n.add_argument("--deliverable", nargs="+", required=True)
    n.add_argument("--accept", nargs="+", required=True)
    n.add_argument("--priority", default="P2")
    n.add_argument("--files", nargs="*", default=[])
    m = sub.add_parser("move")
    m.add_argument("id")
    m.add_argument("status", type=Status)
    m.add_argument("--by", default="test-lead")
    m.add_argument("--reason", default="")
    h = sub.add_parser("handoff")
    h.add_argument("id")
    h.add_argument("path")
    sub.add_parser("list")
    sub.add_parser("validate")
    sub.add_parser("schema")
    a = ap.parse_args()
    reg = load()
    if a.cmd == "new":
        if any(t.id == a.id for t in reg.tasks):
            raise SystemExit(f"{a.id} exists")
        if bad := path_errors(a.files):
            raise SystemExit("rejected --files:\n" + "\n".join(bad))
        t = Task(
            id=a.id,
            objective=a.objective,
            agent=a.agent,
            requirements=a.req,
            risks=a.risk,
            inputs=a.input,
            dependencies=a.depends,
            deliverables=a.deliverable,
            acceptance_criteria=a.accept,
            priority=a.priority,
            files_locked=[normalise(f) for f in a.files],
            history=[HistoryEntry(at=now(), status=Status.BACKLOG, by="test-lead")],
        )
        reg.tasks.append(t)
    elif a.cmd == "move":
        transition(reg, find(reg, a.id), a.status, a.by, a.reason)
    elif a.cmd == "handoff":
        t = find(reg, a.id)
        src = Path(a.path)  # relative to the cwd as typed; stored repo-relative so validate works from any cwd
        try:
            stored = src.resolve().relative_to(ROOT).as_posix()
        except ValueError:
            raise SystemExit(f"handoff {a.path} is outside the repository {ROOT}") from None
        ho = Handoff.model_validate_json(src.read_text())
        if ho.task_id != t.id or ho.agent != t.agent:
            raise SystemExit("handoff task_id/agent does not match task")
        if bad := scope_errors(t, ho, stored):
            raise SystemExit("handoff rejected:\n" + "\n".join(bad))
        t.handoffs.append(stored)
        transition(reg, t, Status.REVIEW, t.agent, f"handoff {stored}")
    elif a.cmd == "list":
        for t in reg.tasks:
            print(f"{t.id} {t.status:<11} {t.priority} {t.agent:<24} {t.objective}")
        return
    elif a.cmd == "schema":
        out = ROOT / "agents/contracts"
        (out / "task.schema.json").write_text(json.dumps(Task.model_json_schema(), indent=2) + "\n")
        (out / "handoff.schema.json").write_text(json.dumps(Handoff.model_json_schema(), indent=2) + "\n")
        print("schemas written")
        return
    elif a.cmd == "validate":
        errs = validate(reg)
        print("\n".join(errs) or f"register valid ({len(reg.tasks)} tasks)")
        raise SystemExit(1 if errs else 0)
    errs = validate(reg)
    if errs:
        raise SystemExit("register invalid after change:\n" + "\n".join(errs))
    save(reg)
    print(f"ok: {a.cmd}")


if __name__ == "__main__":
    main()
