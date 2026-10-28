# Risk Register (DEMO)
Product risks are defined in `docs/requirements.json` (RSK-01..RSK-14) and their coverage is in `coverage-matrix.md`.

| ID | Risk | Likelihood | Impact | Mitigation | Residual |
|---|---|---|---|---|---|
| RSK-02 | Authentication bypass or lock-out | M | H | UI + API auth tests, locked user | Low (demo) |
| RSK-04 | Authorisation boundary failure | M | H | admin 403, delete owner/admin only | Low (demo) |
| RSK-10 | Stored XSS | M | H | escape tests on catalogue/dashboard | Medium — limited payloads |
| RSK-08 | Inaccessible to AT users | M | M | axe scan + keyboard | Medium — automated axe finds ~30-40% of issues; no manual AT audit |
| RSK-14 | Slow page loads | L | M | observation vs provisional 2s | Medium — no load test |

## Project / quality risks
| ID | Risk | Status |
|---|---|---|
| PRJ-01 | No real target URL — all coverage is demo-only | Open |
| PRJ-02 | WebKit not executable on this host | Mitigated 2026-10-28: deps installed via cdn-aws mirror; webkit green locally and in CI (T-005 REVIEW) |
| PRJ-03 | CI workflows validated with actionlint but never run on GitHub | Open |
| PRJ-04 | Visual baselines captured on dev box; will differ on CI fonts/rendering | Mitigated: visual excluded in CI until re-baselined |
| PRJ-05 | Allure HTML not generated — allure CLI/Java not available | Open (raw allure-results produced) |
| PRJ-06 | Agent organisation exercised by one session acting through the contracts, not by 19 independent Claude Code sub-agents | Open |
