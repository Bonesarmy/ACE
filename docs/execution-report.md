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
- Allure: HTML at `reports/allure/index.html` (generated locally, see update below; gitignored, regenerate with `make allure-run`).

## Quality checks
ruff check / ruff format --check: pass. mypy --strict: no issues (60 files). `scripts/review_tests.py`: 0 findings. `scripts/tasks.py validate`: register valid. actionlint on 3 workflows: pass.

## Update — 2026-10-28 ~03:55 GMT (gap closure)
**WebKit (ENV-001/002 resolved):** `deb.debian.org` still returned HTTP 500 over http and failed TLS via apt over https; switching the box apt source to `http://cdn-aws.deb.debian.org` let `playwright install-deps webkit` succeed. WebKit 27.2 now launches.

**Canonical run (supersedes the one above):** `make allure-run` = `pytest -n 2 --browser chromium --browser firefox --browser webkit` — 179 collected, **179 passed**, 0 failed, 0 skipped, 30.7s. Includes 6 visual tests (dev-box baselines, WebKit baselines newly approved after review) and 9 new regression tests from EXP-001.
Earlier same session: webkit-only run 76 passed, 2 skipped (no webkit baseline yet).

**Allure HTML:** OpenJDK 21.0.13 + official Allure CLI 2.46.1 installed (`scripts/install_allure.sh`, `make allure-install`). `reports/allure/index.html` generated from the run above; Allure summary: 179 passed / 179. The report tree is regenerable and gitignored; run `make allure-run` (or `make allure` on existing results).

**GitHub Actions (real runs, Bonesarmy/ACE):**
| Run | Commit | Result |
|---|---|---|
| [40628450133](https://github.com/Bonesarmy/ACE/actions/runs/40628450133) (push) | 3dd1e31 | **failure** — quality passed; all 3 regression legs failed: empty `STANDARD_USER`/… secrets overrode demo defaults → 401 on login/token (framework bug) |
| [40628798501](https://github.com/Bonesarmy/ACE/actions/runs/40628798501) (dispatch) | 3dd1e31 | failure (same cause) |
| [40629007883](https://github.com/Bonesarmy/ACE/actions/runs/40629007883) (push) | fb33d3c | **success** — quality ✓; regression chromium 76 passed, firefox 76 passed, webkit 76 passed (visual excluded at that commit) |
| [40629018118](https://github.com/Bonesarmy/ACE/actions/runs/40629018118) (dispatch, visual-baselines.yml) | fb33d3c | success — captured ubuntu-latest candidates for 3 browsers; reviewed and committed to `tests/visual/baselines-ci/` |
Later runs with visual enabled: see the final section of this report.

**Exploratory:** EXP-001 performed (see `docs/exploratory-sessions.md`): 5 defects (DEF-003…007), 4 fixed with regression tests, DEF-007 open.

Quality checks after changes: ruff, ruff format, mypy (61 files), review_tests (0 findings), tasks validate — all pass. Gate with `GATE_REQUIRED_BROWSERS=chromium,firefox,webkit`: READY WITH RISKS (REQ-NFR-SEC-06 only).

## Not tested
Real mobile devices; HTTPS Secure cookie (REQ-NFR-SEC-06); load/stress; manual accessibility with assistive tech; penetration testing; any real target system. Allure HTML is not generated in CI (local only).

## Final CI run (visual enabled)
[40629495492](https://github.com/Bonesarmy/ACE/actions/runs/40629495492) (push, 4a36c0e): **success** — quality ✓; regression chromium 83 passed, firefox 83 passed, webkit 83 passed (each includes 2 visual tests against `tests/visual/baselines-ci` and the EXP-001 regression tests). 0 failed, 0 skipped.

## Update — risk-gap closure (commit 4ccad92)
- Historical (recorded in the report section for 4ccad92): local 3-browser run **208/208 passed**; gate **READY**. Not re-run for the current head.
- Historical (commit 4ccad92): CI [Main validation 40630900820](https://github.com/Bonesarmy/ACE/actions/runs/40630900820) — success, chromium/firefox/webkit each **96 passed**, gate READY; Allure HTML artifacts `allure-report-regression-{chromium,firefox,webkit}`.
- Current CI (DEMO): [41360585538](https://github.com/Bonesarmy/ACE/actions/runs/41360585538) (head 553041f) — chromium, firefox and webkit each **589 passed, 0 failed**; [41646603559](https://github.com/Bonesarmy/ACE/actions/runs/41646603559) — **589 passed** per browser.
- New tests: `test_focus_moves_to_first_invalid_field_after_failed_submit` (DEF-007; verified failing before fix), `test_session_cookie_secure_httponly_samesite_over_https`, `test_https_security_headers` ×3, `test_page_beyond_last_returns_empty_list`, `test_delete_requires_valid_token` ×2, `test_admin_can_delete_any_users_item`, `test_concurrent_api_demo_smoke` (demo smoke, NOT a load test), device matrix extended to 5 profiles.
