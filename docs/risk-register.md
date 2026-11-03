# Risk Register (DEMO)
Product risks are defined in `docs/requirements.json` (RSK-01..RSK-14) and their coverage is in `coverage-matrix.md`.

| ID | Risk | Likelihood | Impact | Mitigation | Residual |
|---|---|---|---|---|---|
| RSK-02 | Authentication bypass or lock-out | M | H | UI + API auth tests, locked user | Low (demo) |
| RSK-04 | Authorisation boundary failure | M | H | admin 403, delete owner/admin only | Low (demo) |
| RSK-10 | Stored XSS | M | H | escape tests on catalogue/dashboard | Medium — limited payloads; no pen test (accepted: needs professional pen test on real target) |
| RSK-08 | Inaccessible to AT users | M | M | axe scan + keyboard | Medium — axe on 4 pages + keyboard + focus-on-error (DEF-007 fixed); no manual AT audit (accepted: needs screen-reader audit) |
| RSK-14 | Slow page loads | L | M | observation vs provisional 2s | Medium — demo concurrency smoke (200 req/20 threads, p95<2s) only; no load test (accepted: needs k6/Locust on prod-like env) |

## Project / quality risks
| ID | Risk | Status |
|---|---|---|
| PRJ-01 | No real target URL — all coverage is demo-only | Open |
| PRJ-02 | WebKit not executable on this host | Mitigated 2026-10-28: deps installed via cdn-aws mirror; webkit green locally and in CI  |
| PRJ-03 | CI workflows validated with actionlint but never run on GitHub | Resolved: Main validation runs green on GitHub (40630900820 at commit 4ccad92, historical; 41360585538 at head 553041f, DEMO) |
| PRJ-04 | Visual baselines captured on dev box; will differ on CI fonts/rendering | Resolved: CI baselines captured on ubuntu-latest; visual runs in CI |
| PRJ-05 | Allure HTML not generated — allure CLI/Java not available | Resolved: Allure HTML built in CI and uploaded as `allure-report-regression-<browser>` artifacts |
| PRJ-06 | Agent organisation exercised by one session acting through the contracts, not by 19 independent Claude Code sub-agents | Open |

| RSK-09 note | Secure/HttpOnly/SameSite cookie + HSTS now verified over local HTTPS (`tests/security/test_https.py`) | Closed for demo |
