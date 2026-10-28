# agentic-playwright-qa
A Playwright + pytest QA framework with a Claude Code agent organisation (19 agents) and an auditable task lifecycle.

> **No target URL was supplied.** Tests run against the bundled **DEMO** app in `demo_app/`. Demo coverage is not target coverage.

## Quick start
```bash
python3.13 -m venv .venv && .venv/bin/pip install -r requirements.lock
.venv/bin/playwright install --with-deps chromium firefox webkit
make smoke                # starts the demo app automatically when BASE_URL is unset
make cross-browser        # chromium + firefox + webkit
make parallel report gate
```
To use a real target, copy `.env.example` to `.env` and set `BASE_URL` plus credentials (use CI secrets, never commit them). Then adapt `framework/pages/` and `docs/requirements.json`.

## Layout
| Path | Purpose |
|---|---|
| `.claude/agents/` | 19 Claude Code sub-agent definitions (Test Lead orchestrates) |
| `agents/` | contracts (Pydantic + JSON schema), `tasks/register.json`, `handoffs/` |
| `framework/` | config, fixtures, page objects, components, API client and models, Faker data, evidence, redaction, visual diff |
| `tests/` | smoke, ui, api, integration, e2e, accessibility, security, responsive, visual, regression/perf |
| `scripts/` | tasks lifecycle, results summary, quality gate, failure analysis, static test review, coverage, visual approval |
| `docs/` | strategy, plan, coverage, risks, defects, execution report, release assessment |
| `.github/workflows/` | PR, main, and scheduled regression |

## Commands
Make targets: `test smoke regression api ui cross-browser parallel headed trace report allure coverage analyse review gate lint typecheck quality tasks clean`.

Task lifecycle: `python scripts/tasks.py new|move|handoff|list|validate|schema`. The states are BACKLOG → ASSIGNED → IN_PROGRESS → REVIEW → APPROVED → COMPLETE, plus BLOCKED and REJECTED. Only `test-lead` can approve. BLOCKED and REJECTED need a reason, and REVIEW needs a handoff.

## Latest real result (demo)
124/124 passed on chromium 156 and firefox 157 (2026-10-28). WebKit is blocked by missing host libraries. See `docs/execution-report.md`.

## Known limitations
WebKit not executed here. Allure HTML needs the allure CLI (not installed). The CI workflows have not yet run on GitHub. Visual tests are excluded in CI until they are re-baselined there. No exploratory testing has been done.
