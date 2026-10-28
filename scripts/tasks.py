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
import posixpath
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents.contracts.models import OPEN, TRANSITIONS, Handoff, HistoryEntry, Register, Status, Task

REGISTER = Path("agents/tasks/register.json")
ROOT = Path(__file__).resolve().parents[1]  # repo root for absolute locked paths (symlinks in it resolved)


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


class LockPathError(ValueError):
    """A locked path that cannot be compared safely (escapes the repo, glob pattern, empty)."""


def worktree_roots(root: Path = ROOT) -> list[str]:
    """POSIX paths of every checkout of this repo (main checkout and linked worktrees), plus `root`.

    Asked of git (`git worktree list --porcelain`, run in `root`), so the answer is the same from whichever
    checkout tasks.py runs in. Raises LockPathError when git cannot answer (fail closed).
    """
    try:
        out = subprocess.run(
            ["git", "worktree", "list", "--porcelain"],
            cwd=root, capture_output=True, text=True, timeout=30, check=True,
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
    (U+0000-U+001F, U+007F), glob characters, and paths that escape the repository.
    Purely lexical otherwise: collapses '.', '..', repeated and trailing slashes. An absolute path must lie
    inside a checkout of this repo (main checkout or any git worktree, see worktree_roots()); it is mapped to
    its path relative to the innermost such checkout, so `<worktree>/x` and `x` conflict, whichever checkout
    runs this. If git cannot list the worktrees, absolute paths are rejected. The path itself is never
    resolved against the filesystem (symlinks are not followed), so an absolute path spelled through a
    symlinked alias of a checkout is rejected as outside. The repo root itself normalises to '.', which
    overlaps every path.
    """
    if not path:
        raise LockPathError(f"invalid locked path {path!r}: empty")
    if path != path.strip():
        raise LockPathError(f"invalid locked path {path!r}: leading or trailing whitespace not allowed")
    if "\\" in path:
        raise LockPathError(f"invalid locked path {path!r}: backslash not allowed; use '/' separators")
    if any(ord(c) < 0x20 or ord(c) == 0x7F for c in path):
        raise LockPathError(f"invalid locked path {path!r}: control character not allowed")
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
        return "." if norm == base else norm[len(base.rstrip("/")) + 1 :]
    norm = posixpath.normpath(path)
    if norm == ".." or norm.startswith("../"):
        raise LockPathError(f"invalid locked path {path!r}: escapes the repository (normalises to {norm!r})")
    return norm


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
                Handoff.model_validate_json(Path(hp).read_text())
            except Exception as exc:  # report every invalid handoff, do not hide it
                errors.append(f"{t.id}: invalid handoff {hp}: {exc}")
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
        ho = Handoff.model_validate_json(Path(a.path).read_text())
        if ho.task_id != t.id or ho.agent != t.agent:
            raise SystemExit("handoff task_id/agent does not match task")
        t.handoffs.append(a.path)
        transition(reg, t, Status.REVIEW, t.agent, f"handoff {a.path}")
    elif a.cmd == "list":
        for t in reg.tasks:
            print(f"{t.id} {t.status:<11} {t.priority} {t.agent:<24} {t.objective}")
        return
    elif a.cmd == "schema":
        out = Path("agents/contracts")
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
