# Agent organisation
- Definitions: `.claude/agents/*.md` (19 agents).
- Contracts: `agents/contracts/models.py`, which exports `task.schema.json` and `handoff.schema.json`.
- Register: `agents/tasks/register.json`, which keeps an append-only history per task.
- Handoffs: `agents/handoffs/<task>-<agent>.json`.

Current register: T-001 to T-004 COMPLETE, T-005 REVIEW (WebKit now executed locally and in CI; awaiting Test Lead approval), T-006 IN_PROGRESS (release assessment awaiting human approval). T-007 REVIEW (risk-gap closure: DEF-007, HTTPS cookie/HSTS, API auth, device matrix, Allure in CI; awaiting Test Lead approval).

Honest note: in this build, one automated session ran the lifecycle through these contracts. It was not 19 independently spawned Claude Code sub-agents.
