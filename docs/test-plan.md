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

Schedule/resourcing: executed by one automated session on 2026-10-28; no human tester time was used.
