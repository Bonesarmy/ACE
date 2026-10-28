# agentic-playwright-qa (ACE)
A Playwright + pytest QA framework run by a Claude Code organisation of 19 agents, with an auditable task lifecycle, multi-browser execution, rich reporting, CI/CD quality gates and a release-assessment process.

> **No target URL has been supplied yet.** Everything runs against the bundled **DEMO** app in `demo_app/`. Demo coverage is not coverage of any real product.

## Purpose
Give a team a ready-made, evidence-first test capability: agents plan, build, run and review tests; every result is traceable to requirements (`req`), risks (`risk`) and defects (`defect`) markers; nothing is reported green unless it actually ran.

## The 19 agents (`.claude/agents/`)
`test-lead` (orchestrates, sole approver) · `requirements-analyst` · `risk-strategy` · `qa-architect` · `data-environment` · `ui-engineer` · `api-engineer` · `integration-engineer` · `cross-browser-engineer` · `accessibility-engineer` · `security-engineer` · `performance-engineer` · `visual-regression` · `exploratory-tester` · `cicd-engineer` · `defect-analyst` · `reporting-agent` · `quality-reviewer` · `release-assurance`.

Note: in this build the agents' work was carried out in one session following their contracts; they have not been launched as 19 independent agents.

### Task lifecycle (`scripts/tasks.py`, `agents/`)
`new | move | handoff | list | validate | schema`. States: BACKLOG → ASSIGNED → IN_PROGRESS → REVIEW → APPROVED → COMPLETE, plus BLOCKED and REJECTED. Only `test-lead` approves; BLOCKED/REJECTED need a reason; REVIEW needs a handoff record (`agents/handoffs/`, validated by Pydantic/JSON schemas in `agents/contracts/`). Register: `agents/tasks/register.json`. T-001…T-004 COMPLETE, T-005 (cross-browser) REVIEW, T-006 (release assessment) awaiting human approval.

## Framework structure
| Path | Purpose |
|---|---|
| `framework/config` | settings from env (`BASE_URL`, credentials; demo defaults only when `BASE_URL` is empty). `BASE_URL` without all four credentials stops the session before any test runs (pytest usage error, exit 4). Passwords are hidden from `repr(Settings)` |
| `framework/core` | starts the demo server on a random port when `BASE_URL` is unset |
| `framework/fixtures` | browser/page/API fixtures, xdist-safe data, evidence hooks, `test-results/results.json` writer (see Reporting) |
| `framework/pages`, `components` | page objects (login, dashboard, contact, catalogue) and nav component |
| `framework/api` | `ItemsApi` client on Playwright `APIRequestContext` + Pydantic response models |
| `framework/data` | seeded Faker factories, unique per worker |
| `framework/reporting` | failure evidence (screenshot, trace, console, environment) |
| `framework/utils` | secret redaction, visual diff (`VISUAL_BASELINE_DIR`) |
| `scripts/` | lifecycle, summary, quality gate, failure analysis, static test review, coverage, visual approval, Allure install |
| `docs/` | strategy, plan, requirements, coverage, risks, defects, exploratory sessions, execution report, release assessment |

## Test suites (`tests/`)
| Suite | Checks |
|---|---|
| smoke | home, login, dashboard, API health — business-critical, every PR |
| ui | auth (valid/invalid/locked, logout, admin vs standard role), contact form validation |
| api | items CRUD, schema, pagination, validation errors, authN/authZ, OpenAPI contract |
| integration | items created/deleted via API appear/disappear in the UI catalogue |
| e2e | full user journeys (login → contact support → logout) |
| accessibility | axe-core scans + keyboard checks (automated only, not certification) |
| security | headers (CSP, nosniff, frame), cookie flags, HTML escaping, authZ, redaction |
| responsive | device/viewport emulation (not physical devices) |
| visual | screenshot baselines per browser; dev-box set `tests/visual/baselines`, CI set `tests/visual/baselines-ci` |
| regression | navigation-timing observations (not load testing) + regressions for exploratory defects DEF-003…006 |

## Browsers
Chromium, Firefox and WebKit, locally and in CI. Mobile coverage is emulation only.

## Reporting and evidence
- pytest-html: `reports/report.html` (self-contained)
- JUnit: `test-results/junit.xml`; summary: `scripts/summarise_results.py`
- Allure: raw results in `test-results/allure-results`; HTML at `reports/allure/index.html` via `make allure` / `make allure-run` (needs Java + Allure CLI: `make allure-install`). Generated locally; the tree is gitignored and regenerable.
- Evidence on failure: screenshot, Playwright trace, console errors, environment info, secrets redacted.
- Configured secrets (`STANDARD_PASSWORD`, `ADMIN_PASSWORD`) are masked as `[REDACTED]`. This covers failure text and captured output in the terminal, JUnit, HTML and Allure, and the non-image entries of Playwright traces. Masking matches the raw, JSON-escaped and URL-encoded forms, including the browser's form encoding (`*` literal, `~` → `%7E`, space → `+`).
  Known limits (fixes deferred to T-009):
  - Skip and xfail reasons are not masked.
  - Masking is plain substring replacement. A very short or common configured password (e.g. `a`, `true`, `id`) is over-masked: unrelated text is replaced too, which can corrupt Allure result JSON and Playwright trace JSON.
- `test-results/results.json` (read by the gate) belongs to the run that wrote it. Every run except `--collect-only` deletes the previous file at start. `--setup-only` and `--setup-plan` write nothing. A test is recorded `passed` only after a passed call phase; otherwise it is `incomplete`. `meta.exitstatus` holds pytest's exit code.

## CI/CD (`.github/workflows/`)
- `pr.yml` — lint, format, mypy, static test review, task validation; then smoke + API in parallel, quality gate, artifacts.
- `main.yml` — on push to main / manual: quality, then full suite (including visual) on a chromium/firefox/webkit matrix, summary, gate, artifacts.
- `scheduled-regression.yml` — weekdays 02:00 UTC + manual, same matrix.
- `visual-baselines.yml` — manual; captures ubuntu-latest screenshot candidates for human review (never auto-approved).

Quality gate (`scripts/quality_gate.py`): every requirement needs a passing test on each required browser (`GATE_REQUIRED_BROWSERS`), critical failures block; outputs READY / READY WITH RISKS / NOT READY. It returns INSUFFICIENT EVIDENCE (exit 3) in these cases: no `results.json`; an interrupted, internal-error or usage-error run (`meta.exitstatus` 2/3/4); any `incomplete` test; fewer than `GATE_MIN_EXECUTED` executed tests; a required browser missing. Human approval is always required.

## Commands
```bash
make install browsers        # venv + pinned deps; Playwright browsers (+ OS deps)
make smoke | regression | api | ui | test
make cross-browser parallel  # chromium + firefox + webkit; xdist
make headed trace            # debugging
make report coverage analyse review gate
make allure-install allure allure-run
make lint typecheck quality tasks clean
```
To use a real target: copy `.env.example` to `.env`, set `BASE_URL` and credentials (CI secrets, never committed), then adapt `framework/pages/` and `docs/requirements.json`, and capture new CI baselines with the `Visual baseline candidates` workflow.

## Demo app (`demo_app/`)
Flask "Demo Shop": home, login (standard/admin/locked users), dashboard, admin, contact form, catalogue with search, JSON items API with bearer tokens, `/openapi.json`. Its credentials are public demo values only.

## Latest real result (demo, 2026-10-28)
- Local: chromium + firefox + webkit — **208/208 passed**, Allure HTML generated, quality gate **READY**.
- GitHub Actions run [40630900820](https://github.com/Bonesarmy/ACE/actions/runs/40630900820): **success** — each browser 96 passed (visual + HTTPS included); Allure HTML uploaded as artifacts.
- Defects DEF-001…007 fixed with regression tests. Release still needs human approval.

## Known limitations
- No real target system has been tested; everything runs against the bundled demo app.
- HTTPS checks use a self-signed certificate generated at test time, not real TLS/CDN config.
- Accessibility is automated (axe) plus keyboard and focus checks. No screen-reader or assistive-technology audit.
- No load, stress or penetration testing. The concurrency check is a demo smoke only.
- Mobile testing is emulation only (5 device profiles), not real devices.
- Visual baselines are tied to the OS image. Re-capture them if the runner image changes.
- The agents' work was simulated in one session, not run as separate agents.
