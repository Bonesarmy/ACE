# Risk Register (DEMO scope)
> **DEMO scope.** Every rating, residual and test mapping below is for the bundled demo app (`demo_app/`), not a real target. Do not report it as target coverage.
> Prepared with kit prompts 13 and 15 (`docs/ai-testing-kit.md` section 2.4). Reviewed by a human: **pending independent review**.

Product risks are defined in `docs/requirements.json` (RSK-01..RSK-14). Requirement coverage is in `coverage-matrix.md`.

## How to read the ratings
- Scale: H=3, M=2, L=1. Score = Likelihood x Impact. **High = score 6 or more** (this threshold is a judgement call, [TO CONFIRM: team's definition of "High"]).
- **(G) = guess.** There is no real target, no incident history and no user or traffic data (PRJ-01), so every Likelihood and Impact below is a guess unless it says otherwise. The ratings for RSK-02, 04, 08, 10 and 14 were in the previous register and had no stated basis, so they are also marked (G). Ratings for RSK-01, 03, 05, 06, 07, 09, 11, 12 and 13 were missing and were added in this review (G).
- Re-rate every (G) with the real system's owners before using the score to prioritise.

## Product risks (DEMO)
| ID | Category | Risk | L | I | Score | Rating basis | Mitigation (existing) | Residual |
|---|---|---|---|---|---|---|---|---|
| RSK-01 | Functional | Storefront fails to render | L (G) | H (G) | 3 | guess | `tests/smoke` home page | Low (demo) |
| RSK-02 | Security / functional | Authentication bypass or lock-out | M (G) | H (G) | **6 High** | guess (carried over) | UI + API auth tests, locked user | Low (demo). No test of repeated failed logins or rate limiting was found in the marker export; [TO CONFIRM: whether the target has lock-out or throttling rules] |
| RSK-03 | Security | Session not terminated | M (G) | H (G) | **6 High** | guess | logout, dashboard-requires-login, cookie flags | Low (demo). No test of session expiry or timeout; [TO CONFIRM: session lifetime rule] |
| RSK-04 | Security | Authorisation boundary failure | M (G) | H (G) | **6 High** | guess (carried over) | admin 403, delete owner/admin only, bearer token required | Low (demo) |
| RSK-05 | Integration | API unavailable or contract drift | M (G) | M (G) | 4 | guess | health, pagination schema, OpenAPI endpoint list; one mocked route | Medium. The outage test mocks the route (REQ-CAT-02), so a real outage is not exercised |
| RSK-06 | Functional / data | Customer contact lost | M (G) | M (G) | 4 | guess | valid submission returns a reference; e2e journey | Medium. Tests prove a reference is returned; none was found that proves the message is stored or delivered |
| RSK-07 | Integration / data | API/UI data inconsistency | M (G) | M (G) | 4 | guess | API create/delete reflected in catalogue UI | Low (demo) |
| RSK-08 | Accessibility | Inaccessible to AT users | M (G) | M (G) | 4 | guess (carried over) | axe scan + keyboard + focus-on-error (DEF-007 fixed) | Medium: axe on 4 pages + keyboard + focus-on-error; no manual AT audit (accepted: needs screen-reader audit) |
| RSK-09 | Security | Missing transport/header hardening | M (G) | H (G) | **6 High** | guess | header checks over HTTP and local self-signed HTTPS; cookie Secure and HSTS | Closed for demo (local HTTPS, `tests/security/test_https.py`). Not proven for a real TLS endpoint |
| RSK-10 | Security | Stored XSS | M (G) | H (G) | **6 High** | guess (carried over) | one escape test | Medium: limited payloads; no pen test (accepted: needs professional pen test on real target). See the evidence note below |
| RSK-11 | Security (framework) | Secrets leaked in test artefacts | M (G) | H (G) | **6 High** | guess | redaction unit and trace-scrubbing tests, CI artefact guard | Medium. CI full logs of run 41646603559 had 0 password matches (DEMO); the artefact grep is still pending with the user, so artefact cleanliness is not confirmed |
| RSK-12 | Usability / functional | Broken mobile layout | M (G) | M (G) | 4 | guess | viewport and device-emulation tests | Medium. Emulation, not real devices (out of scope) |
| RSK-13 | Usability | Unreviewed visual regression | L (G) | M (G) | 2 | guess | pixel baselines, human approval via `scripts/approve_visual.py` | Low. The 2 visual failures in the local run are sandbox rendering (ENV-001/002) |
| RSK-14 | Performance | Slow page loads | L (G) | M (G) | 2 | guess (carried over) | observation vs provisional 2s; demo smoke (200 req/20 threads, p95<2s) | Medium: no load test (accepted: needs k6/Locust on prod-like env). The 2s budget is itself provisional, [TO CONFIRM: real performance target] |

**RSK-10 evidence note.** The previous register said "escape tests on catalogue/dashboard". The marker export shows one test carrying RSK-10: `tests/security/test_security.py::test_item_name_is_html_escaped[chromium]`, which creates an item through the API with an `<img onerror>` name and checks it. I found no test that targets the dashboard. `tests/regression/test_exploratory_findings.py::test_catalogue_search_echoes_query_as_typed[chromium]` touches the search echo but carries no `risk` marker. The mitigation text has been narrowed to match.

**RSK-09 note.** Secure/HttpOnly/SameSite cookie and HSTS are verified over local HTTPS (`tests/security/test_https.py`). Closed for demo only.

## Category review (kit prompt 13)
| Category | Register risks | Gap or comment |
|---|---|---|
| Functional | RSK-01, 02, 06, 12 | Covered. Contact storage and delivery not shown (RSK-06) |
| Data | RSK-06, 07 | No register risk names item data validation (name 1-100, price). Tests exist for it (REQ-API-04) but carry a `req` marker only, so no risk traces to them. Proposal P-1 |
| Integration | RSK-05, 07 | Real API outage untested; only a mocked route |
| Performance | RSK-14 | Observation only; no load test (accepted) |
| Security | RSK-02, 03, 04, 09, 10, 11 | Six High risks, all with tests; depth varies (see below) |
| Accessibility | RSK-08 | 4 pages by axe; no manual AT audit (accepted) |
| Usability | RSK-12, 13 | Only layout and visual. No risk for error-message clarity, form flow or content. Exploratory sessions: none recorded in this repo. Proposal P-2 |

## Risk-to-test mapping (kit prompt 15)
Source: `test-markers.tsv`, pytest collection of 740 tests at commit 8c9a31e (orchestrator export). "n" is the count of collected rows carrying that risk marker, which includes browser and parameter variants (chromium only in the export). A test counts as covering a risk if it carries that `risk` marker; I did not re-read each test body unless stated. Latest full local Chromium run (DEMO, `results-534bd8c.json`): 662 passed, 2 failed. The 2 failures are `tests/visual/test_visual.py::test_page_matches_baseline[chromium-/]` and `[chromium-/login]`, both the known sandbox rendering issue (ENV-001/002). CI evidence (DEMO): run 41360585538 (head 553041f) 589 passed on each of chromium, firefox and webkit, gate READY; run 41646603559 589 passed on each, READY. Those CI counts are from the runs cited, not recomputed here.

| Risk | Score | n | Covering tests (file::name) | Uncovered? |
|---|---|---|---|---|
| RSK-02 | 6 High | 8 | `tests/smoke/test_smoke.py::test_valid_login_reaches_dashboard`; `tests/ui/test_auth.py::test_invalid_credentials_rejected` (3 params); `tests/ui/test_auth.py::test_locked_account_cannot_log_in`; `tests/api/test_items_api.py::test_token_rejected_for_bad_credentials` (bad-pw, locked); `tests/e2e/test_journeys.py::test_login_contact_support_logout` | no |
| RSK-03 | 6 High | 4 | `tests/ui/test_auth.py::test_logout_ends_session`; `tests/ui/test_auth.py::test_dashboard_requires_login`; `tests/security/test_security.py::test_session_cookie_flags`; `tests/security/test_https.py::test_session_cookie_secure_httponly_samesite_over_https` | no |
| RSK-04 | 6 High | 9 | `tests/ui/test_auth.py::test_standard_user_forbidden_from_admin`; `::test_admin_can_open_admin_panel`; `tests/api/test_items_api.py::test_create_and_read_back_item`; `::test_create_requires_valid_token` (missing, invalid); `::test_delete_requires_valid_token` (2 params); `::test_user_cannot_delete_another_users_item`; `::test_admin_can_delete_any_users_item` | no |
| RSK-09 | 6 High | 7 | `tests/security/test_security.py::test_security_headers_present` (/, /login, /api/health); `tests/security/test_https.py::test_https_security_headers` (3 params); `tests/security/test_https.py::test_session_cookie_secure_httponly_samesite_over_https` | no |
| RSK-10 | 6 High | 1 | `tests/security/test_security.py::test_item_name_is_html_escaped[chromium]` | no (one test, one payload, one sink) |
| RSK-11 | 6 High | 86 | for example `tests/security/test_trace_scrubbing.py::test_real_trace_bearer_token_and_session_cookie_masked`; `tests/security/test_security.py::test_real_trace_scrubbed_of_browser_form_encoded_password` (DEF-009); `tests/regression/test_framework_guards.py::test_failure_reports_do_not_contain_configured_password` (DEF-008); `tests/regression/test_gate_reporting.py::test_gate_names_integrity_records_with_message` (DEF-017). Remaining rows are in the export | no |
| RSK-01 | 3 | 1 | `tests/smoke/test_smoke.py::test_home_lists_products` | no |
| RSK-05 | 4 | 3 | `tests/api/test_items_api.py::test_list_items_schema_and_headers`; `::test_page_beyond_last_returns_empty_list`; `tests/smoke/test_smoke.py::test_api_health` | no |
| RSK-06 | 4 | 2 | `tests/ui/test_contact_form.py::test_valid_submission_returns_reference`; `tests/e2e/test_journeys.py::test_login_contact_support_logout` | no |
| RSK-07 | 4 | 2 | `tests/integration/test_api_ui_consistency.py::test_item_created_via_api_is_searchable_in_ui`; `::test_item_deleted_via_api_disappears_from_ui` | no |
| RSK-08 | 4 | 6 | `tests/accessibility/test_a11y.py::test_no_axe_violations` (/, /login, /contact, /catalogue); `::test_form_errors_are_announced_and_linked`; `::test_focus_moves_to_first_invalid_field_after_failed_submit` (DEF-007) | no |
| RSK-12 | 4 | 8 | `tests/responsive/test_responsive.py::test_product_grid_adapts` (3 viewports); `::test_login_works_on_emulated_device` (5 devices) | no |
| RSK-13 | 2 | 2 | `tests/visual/test_visual.py::test_page_matches_baseline` (/, /login). Both failed in the local sandbox run (ENV-001/002) | no (failing locally; see PRJ-04 for CI) |
| RSK-14 | 2 | 3 | `tests/regression/test_performance_observations.py::test_page_load_within_budget` (/, /catalogue); `::test_concurrent_api_demo_smoke` | no |

Sum check: 8+4+9+7+1+86+1+3+2+2+6+8+2+3 = 142 marker rows; the export has two multi-risk rows (e2e journey carries RSK-02 and RSK-06; the HTTPS cookie test carries RSK-09 and RSK-03), so the unique tests are 140. This was added by hand from the table above and is not a tool count. About 600 of the 740 collected rows have an empty risk column (grep count); many are framework regression tests marked with `defect` only, but some are product-facing (see the Challenge section in `docs/test-strategy.md`).

## High risks with no covering test
**none.** All six High risks (RSK-02, 03, 04, 09, 10, 11) have at least one automated test that carries their `risk` marker.

"Covered" is not "adequately covered". Actions below are proposals only; this task writes no test code. Each needs Test Lead approval and its own task.
| # | High risk | Thin spot | Proposed action |
|---|---|---|---|
| A-1 | RSK-10 | One test, one payload, item-name sink only. Dashboard, contact message and search echo not marked or not tested | Add escape checks for the other user-controlled sinks and mark the search-echo test with RSK-10. [TO CONFIRM: which fields the target renders back] |
| A-2 | RSK-02 | No repeated-failure, throttling or lock-after-N test found | [TO CONFIRM: does the demo or target lock or throttle?] If yes, add a test; if not, record as accepted gap |
| A-3 | RSK-03 | No session expiry or reuse-after-logout test found | Add reuse-after-logout check; [TO CONFIRM: session lifetime] |
| A-4 | RSK-11 | CI artefact grep pending with the user | Record the result when the user has it; until then the artefact claim is "not confirmed" |

## Proposed new risks (not yet in `docs/requirements.json`; not added to the IDs above)
- P-1 Data: invalid or extreme item data accepted (name length, price edge values). Existing REQ-API-04 tests (13 plus exploratory price tests) have no `risk` marker. Suggest a risk entry and marker.
- P-2 Usability: unclear errors or broken form flow for ordinary users. No test or session found. [TO CONFIRM: usability criteria and users]

## Project / quality risks
| ID | Risk | Status |
|---|---|---|
| PRJ-01 | No real target URL — all coverage is demo-only | Open |
| PRJ-02 | WebKit not executable on this host | Mitigated 2026-10-28: deps installed via cdn-aws mirror; webkit green locally and in CI |
| PRJ-03 | CI workflows validated with actionlint but never run on GitHub | Resolved: Main validation runs green on GitHub (40630900820 at commit 4ccad92, historical; 41360585538 at head 553041f, DEMO) |
| PRJ-04 | Visual baselines captured on dev box; will differ on CI fonts/rendering | Resolved: CI baselines captured on ubuntu-latest; visual runs in CI |
| PRJ-05 | Allure HTML not generated — allure CLI/Java not available | Resolved: Allure HTML built in CI and uploaded as `allure-report-regression-<browser>` artifacts |
| PRJ-06 | Agent organisation exercised by one session acting through the contracts, not by 19 independent Claude Code sub-agents | Open |
