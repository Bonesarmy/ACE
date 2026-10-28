# Execution Report — 2026-10-28 (DEMO)
> Demo app only (`demo_app/`, local Flask on a random port). Not target-system evidence.

**Environment:** Linux box, Python 3.13.5, Playwright 1.64.1, pytest 9.2.0, pytest-xdist 3.8.0. Chromium 156.0.8078.4, Firefox 157.0 (headless).

## Canonical run
`pytest -n 2 --browser chromium --browser firefox` — 2026-10-28 03:05 GMT, 2 workers, wall time 19.7s.

| Collected | Executed | Passed | Failed | Error | Skipped | xfail |
|---|---|---|---|---|---|---|
| 124 | 124 | 124 | 0 | 0 | 0 | 0 |

Per browser: chromium 46 passed, firefox 46 passed, browser-independent API 32 passed.

## Other real runs (same day)
| Command | Result |
|---|---|
| `pytest -m smoke` (chromium) | 4 passed, 74 deselected |
| `pytest -m regression` (chromium) | 73 passed, 5 deselected |
| `pytest -m api` | 31 passed, 47 deselected |
| `pytest --browser webkit -m smoke -x` | **1 error** — BrowserType.launch: host system is missing dependencies (ENV-001) |
| First full chromium run (before fixes) | 72 passed, 4 failed, 2 skipped (visual, no baseline yet) → DEF-001, DEF-002 |
| Evidence probe (temporary deliberately failing test, then removed) | screenshot, trace.zip, console errors and env captured |

Note: `-m api` reports 31 while the per-run "browser-independent" count is 32: one browser-independent test is not marked `api` (security redaction unit test).

## Performance observations (not a load test)
Navigation timing, single run: chromium `/` load 9.3 ms, `/catalogue` 9.4 ms; firefox `/` 22 ms, `/catalogue` 45 ms. All well below the provisional 2s budget — localhost, no network, not representative.

## Reports
- HTML: `reports/report.html` (pytest-html, self-contained)
- JUnit: `test-results/junit.xml`; machine summary: `test-results/results.json`
- Allure: raw results in `test-results/allure-results/` (1325 files). **Allure HTML was not generated** — the allure CLI and Java are not installed on this host. Run `make allure` where they are available.

## Quality checks
ruff check / ruff format --check: pass. mypy --strict: no issues (60 files). `scripts/review_tests.py`: 0 findings. `scripts/tasks.py validate`: register valid. actionlint on 3 workflows: pass.

## Not tested
WebKit/Safari; real mobile devices; HTTPS Secure cookie (REQ-NFR-SEC-06); load/stress; manual accessibility with assistive tech; penetration testing; exploratory testing; CI workflows on GitHub runners; any real target system.
