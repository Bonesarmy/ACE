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
| `framework/config` | settings from env (`BASE_URL`, credentials; demo defaults only when `BASE_URL` is empty). `BASE_URL` without all four credentials, or with a password that cannot be masked safely (see secret masking), stops the session before any test runs (pytest usage error, exit 4). Passwords are hidden from `repr(Settings)` |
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
- Secret masking (`framework/utils/redact.py`). Masked values are replaced by `[REDACTED]`.
  **Masked:**
  - Configured secrets (`STANDARD_PASSWORD`, `ADMIN_PASSWORD`) that are safe to mask. They are matched in raw, JSON-escaped and URL-encoded forms, including the browser's form encoding (`*` literal, `~` → `%7E`, space → `+`). They are masked in:
    - failure text and captured output (terminal, `-ra` summary, JUnit, HTML, Allure, `results.json` `message`);
    - skip and xfail reasons, from `pytest.skip`/`pytest.xfail` or the `skip`/`xfail` markers (`-ra` summary, JUnit, HTML, Allure, `results.json` `reason`);
    - every non-image entry of Playwright traces.
  - Runtime secrets (16 characters or more): every token issued through `ItemsApi.token()`/`ItemsApi.login()` (so also the `user_token`/`admin_token` fixtures), and the browser's cookie values (read from the test's `page`/`context` when its setup and call reports are made). They are masked everywhere configured secrets are: terminal, `-ra`, JUnit, HTML, `results.json`, Allure and every non-image trace entry.
    Under xdist, each worker attaches the runtime secrets it registered since its previous report to every test report, as an internal attribute. The controller takes and removes that attribute first thing in `pytest_runtest_logreport`, so JUnit, HTML, `results.json` and the terminal never see it. The worker's final `workeroutput` hand-over at shutdown is a second channel. The controller scrubs `allure-results` and all traces once, after the workers are gone, so no two processes rewrite the same files; Allure files are rewritten atomically (temp file + rename).
    If a worker ends without its final hand-over (crash, `os._exit`, SIGINT or SIGTERM to the controller or the process group), the run gets an `EVIDENCE-INTEGRITY::worker-handover-missing::<gwN>` record (outcome `incomplete` => gate INSUFFICIENT EVIDENCE; exit 0 becomes 1). If, in addition, the controller has not processed the end (`logfinish`) of every collected test, a test may have held secrets that never reached the controller: it was still running, or it had finished in the worker (which already wrote its Allure result) while its reports were still queued, unprocessed, when the controller was interrupted. Then the whole `allure-results` directory is **emptied** rather than scrubbed (record `EVIDENCE-INTEGRITY::allure-results-removed::<dir>`). Allure stores raw exception text, which cannot be masked without knowing the value, and a pattern sweep would over-mask. Traces are kept: their credentials are masked by header/field.
    **Interrupt signals (Ctrl-C / SIGINT and SIGTERM).** In the controller and in every xdist worker, `pytest_sessionstart` installs one handler for both signals. It replaces only the default handler (SIGINT: Python's `default_int_handler`; SIGTERM: `SIG_DFL`); a handler installed by someone else is left alone, so that signal keeps its own behaviour. Nothing is installed outside the main thread. The previous handlers are restored when the session ends, after the marker decision. SIGINT and SIGTERM count together, per session:
    - **First signal:** `KeyboardInterrupt`, i.e. an orderly interrupt. Session teardown, the xdist hand-over, the scrub, `results.json` and the marker decision still run (exit 2, gate INSUFFICIENT EVIDENCE).
    - **Second signal** (after the first, or any signal that arrives while the session is already ending): **deferred**. The run prints `<SIGNAL> received while the run is being interrupted or is ending: deferred until artifact scrubbing, results.json and the scrub-complete marker decision are done. Send 1 more interrupt signal(s) to abort without scrubbing.` and keeps going; the terminal summary repeats it in the `secret masking` section; an exit status of 0 or 1 becomes 2.
    - **Third signal:** aborts at once (`KeyboardInterrupt ... aborting without waiting for artifact scrubbing`), wherever the process is. Artifacts may then hold unmasked secrets, `results.json` may be missing, and there is **no scrub-complete marker**, so consumers that check the marker stay safe. A serial run aborted this way exits by SIGINT (shell exit status 130, `-2` from Python's `subprocess`).
    - GitHub Actions' cancel sequence (SIGINT, SIGTERM 7.5 s later, SIGKILL 2.5 s after that) therefore reaches at most the deferred second signal; only its SIGKILL can stop the scrub.
    Verified scope (DEMO app, `--alluredir`, tokens from the fixtures and from the API client and the browser session cookie each echoed in a failure message): uninterrupted; SIGTERM to the controller (serial, `-n 2`, `-n 4`); SIGINT to the controller (`-n 1`, `-n 2`); SIGINT or SIGTERM to the process group (`-n 2`); SIGTERM to a worker (`-n 1`); SIGTERM during session end (serial); a second SIGINT during session end (serial and `-n 2`); Ctrl-C twice, and Ctrl-C then SIGTERM, to the controller with `-n 2` (real signals 1 s apart); the GitHub Actions cancel sequence (SIGINT, SIGTERM 7.5 s later, SIGKILL 2.5 s after that) to the controller or the process group with `-n 2`; a worker `os._exit` mid-test and after its last test. In every case there were 0 occurrences in allure-results, JUnit, HTML, `results.json`, the terminal and the decompressed traces. Other xdist modes (`--dist` variants other than the default `load` and, in one test, `loadfile`) and remote workers were not tested.
  - **Scrub-complete marker: `test-results/scrub-complete.json`** (`SCRUB_MARKER_PATH` in `framework/fixtures/core.py`). Artifact consumers (e.g. a CI upload step) must check it and treat its absence as "the artifacts may hold unmasked secrets".
    - Deleted by the controller at the start of every run except `--collect-only` (which leaves it and `results.json` as they are). `--setup-only` and `--setup-plan` delete it and never write it. A run rejected while parsing its arguments (exit 4 before any session) touches nothing.
    - Written by the controller as the **last** step of the run, after the trace scrub, the `allure-results` scrub, `traceability.json` and `results.json`, if and only if the run executed tests, no trace failed to scrub, and there is no `EVIDENCE-INTEGRITY::` record of any kind (`trace-scrub-failed`, `worker-handover-missing`, `allure-results-removed`, `allure-scrub-failed`). Each of those kinds means an artifact may hold a secret the controller never learnt or could not mask.
    - Present after a clean run and after a run with ordinary test failures, and after an interrupt of a serial run, whose secrets are all known in-process (verified for SIGTERM). Absent after an interrupted or crashed xdist run (a worker hand-over is missing), after `SIGKILL` of the controller, after a crash before the scrub, and after any scrub failure. If the `allure-results` scrub itself raises, the directory is emptied and an `EVIDENCE-INTEGRITY::allure-scrub-failed::<dir>` record is added.
    - Contents: `scrub_complete`, `exitstatus`, the `results.json` path, the scrubbed directories (`traces`, `allure_results`) and `finished_at` (UTC). No secret values. It says nothing about whether the run is releasable; that is the gate's job.
  - In Playwright traces (`trace.network`, `trace.trace`, `resources/*`), these are masked by header or field, whatever the value. This covers browser traffic and the `api_request` APIRequestContext calls that pytest-playwright also traces:
    - `Authorization`/`Proxy-Authorization` credentials (scheme kept: `Bearer [REDACTED]`);
    - every cookie value in `Cookie` and `Set-Cookie` (cookie names and `Set-Cookie` attributes kept) and in the cookie arrays;
    - `X-API-Key`/`X-Auth-Token`/`Api-Key` values;
    - sensitive fields (`password`, `passwd`, `pwd`, `secret`, `*token`, `api_key`, `session`, `session_id`, `credentials`, ...) in form posts, JSON request/response bodies and URL query strings;
    - the value of password inputs (and inputs with a sensitive name) in DOM snapshots;
    - `fill`/`type` values and their log lines when they equal a configured secret. This applies even to secrets that are unsafe to mask.

    Any credential value found this way (16 characters or more) is then masked wherever else it occurs in any trace of the run, e.g. a token in an `evaluate` result. Header names, JSON keys and the JSON structure are kept, and JSON files stay valid: JSON trace lines and Allure `*.json` files are masked value by value, then re-serialised with ASCII escapes (`ensure_ascii`), so a lone UTF-16 surrogate such as `\ud83d` is kept as an escape instead of failing the scrub.
  - A trace zip that cannot be read or scrubbed (not a zip, truncated, CRC error) is **deleted**, never left as an artifact. The run warns `WARNING: trace could not be scrubbed of secrets: <path> (<reason>); deleted.` and adds a synthetic record `EVIDENCE-INTEGRITY::trace-scrub-failed::<path>` with outcome `incomplete` to `results.json`. The gate then reports INSUFFICIENT EVIDENCE (exit 3). pytest's exit code becomes 1 if it was 0, and `traceability.json` and `results.json` are still written.

  **Minimum length rule:** a configured secret is substring-masked only if it has at least **8 characters**, is not one of the common words in `COMMON_WORDS` (e.g. `true`, `null`, `id`, `password`, `admin`, `changeme`, `12345678`), and is not a single repeated character. Otherwise it is **not** substring-masked: masking `id` or `true` everywhere would corrupt Allure and trace JSON and hide unrelated text. On the DEMO app the run then prints `WARNING: <VAR> is <reason>; it cannot be masked safely ...` in the header and in a `secret masking` section of the terminal summary. With `-q` the header is not shown, so the warning appears once. **With `BASE_URL` set (a real target) the session stops with a usage error (exit 4) before any test runs:** `ERROR: BASE_URL is set but <VAR> is <reason>. Such a password cannot be masked safely ...`. Use a password of at least 8 characters that is not a common word.

  **Not masked (known limits):**
  - A short or common configured password (see the rule above) in free text: failure messages, captured output, skip/xfail reasons, Allure text and trace text. Field-based trace masking still applies.
  - The DEMO default passwords when `STANDARD_PASSWORD`/`ADMIN_PASSWORD` are unset. They are public; field-based trace masking still hides them in form posts, password inputs and JSON `password` fields.
  - A runtime secret registered outside any test (for example in a session-scoped fixture's teardown after the last test) by a worker that then dies before its final hand-over is not streamed and does not trigger the allure-results removal. The framework registers secrets only inside tests and fixtures.
  - `SIGKILL` of the controller: no session-end processing runs at all. allure-results and traces keep raw tokens, no `results.json` is written and there is **no scrub-complete marker**. That is why consumers must check the marker (verified: `-n 2`, 12 raw-token occurrences in allure-results and 12 in traces). The same applies when the process is killed before the scrub has finished, e.g. GitHub Actions' SIGKILL 10 s after its SIGINT: with a test that does not react to the interrupt, xdist waits up to 10 s for its workers before the scrub runs. In the controller-only cancel probe (`-n 2`, one test blocked) pytest exited with code 2 before the SIGKILL was due (session time 8.7 s and 9.3 s in two runs); the margin was not measured and is not guaranteed.
  - A third interrupt signal aborts session-end processing on purpose (see the Ctrl-C semantics above): the scrub may not complete and the marker is not written.
  - A signal whose handler was installed by someone else before the session (e.g. a wrapper that ignores or handles SIGINT) keeps that handler's behaviour; no deferral applies to it.
  - **Never use `--debug` or `PYTEST_DEBUG` where artifacts are kept or uploaded.** Both enable pytest's internal trace, and under xdist that trace records the serialised worker reports, including the runtime secrets streamed with them: `--debug` writes it to the debug log (`pytestdebug.log` by default), `PYTEST_DEBUG` to stderr, i.e. the terminal or CI log. In `-n 2` probes, 6 of 7 runtime tokens appeared raw in the debug log, and all 7 appeared raw on stderr with `PYTEST_DEBUG=1`. Neither is scrubbed or covered by the marker. When either is active together with `--alluredir` (from the command line, `addopts` or `PYTEST_ADDOPTS`), the run prints `WARNING: --debug is active together with --alluredir: the debug log '<file>' records xdist's serialised test reports, including runtime secrets streamed from workers, UNMASKED. ...` or `WARNING: PYTEST_DEBUG is set together with --alluredir: ...` in the header and again in the `secret masking` section of the terminal summary. It is a warning only: the run, the scrub and the marker are unchanged.
  - `--report-log`: pytest-reportlog is not installed or pinned, so the option is rejected (usage error, exit 4). If it is added, its file is **not** scrubbed at session end and is not covered by the marker.
  - Tokens obtained without `ItemsApi` (raw HTTP calls) and cookies of the `api_request` APIRequestContext. They are masked in traces only where they appear in a credential header or field, and not in report text. Neither are other secrets that are not configured.
  - Screenshots, screencast frames and other images are never scanned or altered.
  - Masked trace resources keep their original `resources/<sha1>` file names, so the name no longer matches the content hash. The trace viewer does not check it.
  - Evidence files (`test-results/evidence/*`) use `redact()`, which masks configured secrets plus `Bearer`/`password=`/`token=` text patterns.
- `test-results/results.json` (read by the gate) belongs to the run that wrote it. Every run except `--collect-only` deletes the previous file (and `test-results/scrub-complete.json`) at start. `--setup-only` and `--setup-plan` write nothing. A test is recorded `passed` only after a passed call phase; otherwise it is `incomplete`. `meta.exitstatus` holds pytest's exit code.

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

## Latest results (demo)
- Historical (2026-10-28, not re-run for the current head): local chromium + firefox + webkit — 208/208 passed, Allure HTML generated, quality gate READY, recorded in the report section for 4ccad92.
- Historical (2026-10-28, commit 4ccad92): GitHub Actions run [40630900820](https://github.com/Bonesarmy/ACE/actions/runs/40630900820) — success, each browser 96 passed (visual + HTTPS included); Allure HTML uploaded as artifacts.
- Current CI (DEMO): run [41360585538](https://github.com/Bonesarmy/ACE/actions/runs/41360585538) (head 553041f) — chromium, firefox and webkit each 589 passed, 0 failed; run [41646603559](https://github.com/Bonesarmy/ACE/actions/runs/41646603559) — 589 passed per browser.
- Defects DEF-001…007 fixed with regression tests. Release still needs human approval.

## Known limitations
- No real target system has been tested; everything runs against the bundled demo app.
- HTTPS checks use a self-signed certificate generated at test time, not real TLS/CDN config.
- Accessibility is automated (axe) plus keyboard and focus checks. No screen-reader or assistive-technology audit.
- No load, stress or penetration testing. The concurrency check is a demo smoke only.
- Mobile testing is emulation only (5 device profiles), not real devices.
- Visual baselines are tied to the OS image. Re-capture them if the runner image changes.
- The agents' work was simulated in one session, not run as separate agents.
