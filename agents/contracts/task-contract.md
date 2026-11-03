# Task contract

How a worker agent takes a task and hands it back. The enforced parts live in `agents/contracts/models.py` and `scripts/tasks.py`; `CLAUDE.md` holds the repo rules.

## Task
- A task is an entry in `agents/tasks/register.json` (id, objective, requirements, risks, inputs, dependencies, deliverables, acceptance criteria, priority, `files_locked`). Change the register only through `scripts/tasks.py`.
- Work only inside `files_locked`. Ask the Test Lead for more files.
- Move the task to IN_PROGRESS when you start: `python scripts/tasks.py move <ID> IN_PROGRESS --by <agent>`.

## Handoff
- Write `agents/handoffs/<TASK-ID>-<agent>.json` (schema: `agents/contracts/handoff.schema.json`), then run `python scripts/tasks.py handoff <ID> <file>`. That moves the task to REVIEW. Only the test-lead approves.
- `files_changed`: one path per entry, optionally followed by " (description)".
- `execution_evidence`: real artefact paths, or "not executed". Never report counts that did not come from a real run.

## AI-assisted work (docs/ai-testing-kit.md)
- If AI helped produce any deliverable, record which kit prompt you used (number, or the prompt text with your changes) and how you verified the result.
- Put both in the optional `ai_evidence` block of the handoff (Evidence Template, kit section 4):
  - required once the block is present: `prompt_used`, `data_shared` (what went into the prompt, and that it held no secret or customer data), `verification_steps` (the checks you ran, naming real files or commands, or "not executed");
  - optional: `ai_output_summary`, `tester_changes` (what you removed, corrected or added, and why), `reviewer`.
  - unknown keys are rejected.
- Before handoff, check your own output against the 15-check AI Output Review Checklist (kit section 3). The quality-reviewer repeats it independently.
- Do not paste confidential data into a prompt (kit section 6).

## Review
- The quality-reviewer applies the 15-check checklist in every review and reports, per check, applies or not and the result.
