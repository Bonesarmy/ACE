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
- Handoff `files_changed` entries: each entry is one path, optionally followed by " (description)".
- The scope check reads the text before the first " (" when the entry ends with ")". Comma-joined path lists and "path: prose" entries are not accepted for open tasks.
- Known limit: a description can hide another path. For example, "a.py (also changed: b.py)" is checked as a.py only, so list every changed file as its own entry.
- Only open tasks are checked. COMPLETE and REJECTED handoffs are historical.

## AI-assisted work (Trustworthy AI Testing Kit)
- The kit is `docs/ai-testing-kit.md`: 38 prompts (section 2), the 15-check AI Output Review Checklist (section 3) and the Evidence Template (section 4).
- When AI helped produce a deliverable, the worker records which kit prompt it used (number, or the text with changes) and how it verified the result, in the optional `ai_evidence` block of its handoff.
- Block fields: `prompt_used`, `data_shared` and `verification_steps` are required once the block is present; `ai_output_summary`, `tester_changes` and `reviewer` are optional. Unknown keys are rejected. The block is optional on a handoff.
- `verification_steps` names real files or commands (for example `junit.xml`, `make quality`), or says "not executed". `data_shared` states what went into the prompt and that no secret or customer data did.
- Every review applies the checklist in `docs/ai-testing-kit.md` section 3 (see `.claude/agents/quality-reviewer.md`).
- The model is `AIEvidence` in `agents/contracts/models.py`; regenerate the schema with `scripts/tasks.py schema`, never by hand. Tests: `tests/regression/test_handoff_evidence.py`.

## Current register
Snapshot from `agents/tasks/register.json` (34 tasks, validated by `scripts/tasks.py validate`): 31 COMPLETE; T-006 and T-034 IN_PROGRESS; T-032 BACKLOG. The register is the source of truth; this line will drift and should be re-read from it.

Honest note: in this build, one automated session ran the lifecycle through these contracts. It was not 19 independently spawned Claude Code sub-agents.
