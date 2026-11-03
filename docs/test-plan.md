# Test Plan (DEMO)
> Demo app only. Replace `docs/requirements.json` and page objects when a real target is provided.

| Suite | Path | Markers | Command |
|---|---|---|---|
| Smoke | tests/smoke | smoke, critical | `make smoke` |
| UI | tests/ui | ui, regression | `make ui` |
| API | tests/api | api | `make api` |
| Integration | tests/integration | integration | `pytest -m integration` |
| E2E | tests/e2e | e2e | `pytest -m e2e` |
| Accessibility | tests/accessibility | accessibility | `pytest -m accessibility` |
| Security | tests/security | security | `pytest -m security` |
| Responsive | tests/responsive | responsive | `pytest -m responsive` |
| Visual | tests/visual | visual | `pytest -m visual` (baselines in tests/visual/baselines/<browser>) |
| Performance observations | tests/regression | performance | `pytest -m performance` |

Pipelines: PR = lint/type/review/tasks + smoke & API (chromium); main = full suite × chromium/firefox/webkit (visual excluded in CI until baselines are captured on the CI image); scheduled = same on weekday 02:00 UTC cron.

Test data: Faker seeded per test (`FAKER_SEED`), unique suffix per xdist worker; created API items are deleted in fixture teardown.

## Execution priority (DEMO scope, kit prompt 15)
Order comes from the register scores in `docs/risk-register.md` (all ratings are guesses). No time-box or duration figure is given because none was supplied: [TO CONFIRM: time available per run].
1. High (score 6): RSK-02, RSK-03, RSK-04 (`tests/smoke`, `tests/ui/test_auth.py`, `tests/api`), RSK-09, RSK-10, RSK-11 (`tests/security`, and the RSK-11 tests in `tests/regression`).
2. Medium (score 4): RSK-05, 06, 07, 08, 12 (`tests/integration`, `tests/e2e`, `tests/accessibility`, `tests/responsive`).
3. Low (score 2 to 3): RSK-01, 13, 14 (`tests/smoke`, `tests/visual`, performance observations).
The register lists the covering tests by file::name. High risks with no covering test: none. Proposed gap actions A-1 to A-4 are in the register and are not scheduled.
Challenge points (ten, ranked) are in `docs/test-strategy.md` section 8.

Schedule/resourcing: executed by one automated session on 2026-10-28; no human tester time was used.
