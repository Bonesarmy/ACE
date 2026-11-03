# Agent organisation
- Definitions: `.claude/agents/*.md` (19 agent files).
- Contracts: `agents/contracts/models.py`, which exports `task.schema.json` and `handoff.schema.json`.
- Register: `agents/tasks/register.json`, which holds all tasks with an append-only `history` per task. Change it only through `scripts/tasks.py`.
- Handoffs: `agents/handoffs/<TASK-ID>-<agent>.json`, validated against `agents/contracts/handoff.schema.json`.

## Task process (scripts/tasks.py)
- `new` creates a task with an id, objective, agent, requirement and risk IDs, dependencies, deliverables, acceptance criteria, priority and `--files` (the lock).
- `move <ID> <STATUS> --by <agent>` changes a task's status and appends to its history.
- `handoff <ID> <file>` records the agent's handoff JSON and moves the task to REVIEW.
- `list` and `validate` show and check the register. `validate` also reports lock conflicts between open tasks.
- Two open tasks may not hold overlapping `files` locks (directory locks conflict with the files inside them).
- Only the test-lead agent approves REVIEW. No other agent approves its own or another agent's work.

## Current register
Snapshot from `agents/tasks/register.json` (33 tasks, validated by `scripts/tasks.py validate`): 29 COMPLETE; T-006 and T-025 IN_PROGRESS; T-024 ASSIGNED; T-032 BACKLOG. The register is the source of truth; this line will drift and should be re-read from it.

Honest note: in this build, one automated session ran the lifecycle through these contracts. It was not 19 independently spawned Claude Code sub-agents.
