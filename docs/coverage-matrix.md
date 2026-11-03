# Coverage Matrix (DEMO)
> **DEMO SCOPE.** All results below are against the bundled local demo app (`demo_app/`), not a real target system. Demo coverage must not be reported as target coverage.
> The per-requirement counts below are HISTORICAL: from the local 3-browser run of 2026-10-28 (208/208 passed), generated via `scripts/coverage_report.py`; not regenerated for the current head. Current CI (DEMO): run 41360585538 (head 553041f) and run 41646603559, 589 passed per browser. Demo app only.

| ID | Description | Tests | Passed in latest run |
|---|---|---|---|
| REQ-HOME-01 | Home page shows heading and the first 3 products | 3 | 3 |
| REQ-AUTH-01 | Valid credentials log the user in and show the dashboard | 6 | 6 |
| REQ-AUTH-02 | Invalid credentials are rejected with a generic error | 9 | 9 |
| REQ-AUTH-03 | Username and password are required | 9 | 9 |
| REQ-AUTH-04 | Locked accounts cannot log in | 3 | 3 |
| REQ-AUTH-05 | Logout ends the session | 6 | 6 |
| REQ-AUTH-06 | Dashboard requires authentication | 3 | 3 |
| REQ-AUTHZ-01 | Admin panel is restricted to admin role | 6 | 6 |
| REQ-CONTACT-01 | Valid contact submission returns a reference | 6 | 6 |
| REQ-CONTACT-02 | Invalid contact input shows field errors and preserves input | 15 | 15 |
| REQ-CONTACT-03 | Name max 50 chars; message min 10 chars | 15 | 15 |
| REQ-CAT-01 | Catalogue reflects API item data and supports search | 9 | 9 |
| REQ-CAT-02 | Client handles API outage (mocked contract only) | 3 | 3 |
| REQ-API-01 | Health endpoint reports ok | 1 | 1 |
| REQ-API-02 | Items list is paginated and validates pagination params | 8 | 8 |
| REQ-API-03 | Item creation requires a valid bearer token | 5 | 5 |
| REQ-API-04 | Item creation validates name and price | 13 | 13 |
| REQ-API-05 | Only owner or admin can delete an item | 3 | 3 |
| REQ-API-06 | Unknown item returns 404 | 1 | 1 |
| REQ-API-07 | OpenAPI document lists the endpoints in use | 1 | 1 |
| REQ-API-08 | Token endpoint rejects bad/locked credentials | 3 | 3 |
| REQ-NFR-A11Y-01 | Pages have no automated WCAG A/AA violations; errors announced | 18 | 18 |
| REQ-NFR-A11Y-02 | Login is keyboard operable | 3 | 3 |
| REQ-NFR-SEC-01 | Security headers present | 12 | 12 |
| REQ-NFR-SEC-02 | Session cookie is HttpOnly and SameSite | 6 | 6 |
| REQ-NFR-SEC-03 | User content is HTML-escaped | 3 | 3 |
| REQ-NFR-SEC-04 | Password input is masked | 3 | 3 |
| REQ-NFR-SEC-05 | Test evidence redacts secrets | 1 | 1 |
| REQ-NFR-RESP-01 | Layout adapts to mobile/tablet/desktop without horizontal scroll | 12 | 12 |
| REQ-NFR-RESP-02 | Login works on emulated mobile devices | 15 | 15 |
| REQ-NFR-VIS-01 | Key pages match approved visual baselines | 6 | 6 |
| REQ-NFR-PERF-01 | Pages load within provisional 2s budget (observation only) | 6 | 6 |
| REQ-NFR-SEC-06 | Session cookie Secure flag and HSTS over HTTPS (local self-signed TLS) | 12 | 12 |
| RSK-01 | Storefront fails to render | 3 | 3 |
| RSK-02 | Authentication bypass or lock-out | 20 | 20 |
| RSK-03 | Session not terminated | 12 | 12 |
| RSK-04 | Authorisation boundary failure | 13 | 13 |
| RSK-05 | API unavailable or contract drift | 2 | 2 |
| RSK-06 | Customer contact lost | 6 | 6 |
| RSK-07 | API/UI data inconsistency | 6 | 6 |
| RSK-08 | Inaccessible to assistive tech users | 18 | 18 |
| RSK-09 | Missing transport/header hardening | 15 | 15 |
| RSK-10 | Stored XSS | 3 | 3 |
| RSK-11 | Secrets leaked in test artefacts | 1 | 1 |
| RSK-12 | Broken mobile layout | 24 | 24 |
| RSK-13 | Unreviewed visual regression | 6 | 6 |
| RSK-14 | Slow page loads | 7 | 7 |

## Browser matrix
| Browser | Status |
|---|---|
| Chromium | CI run 41360585538 (head 553041f, DEMO): 589 passed, 0 failed. Run 41646603559 (DEMO): 589 passed. Historical: CI run 40630900820 (commit 4ccad92) 96 passed |
| Firefox | CI run 41360585538 (head 553041f, DEMO): 589 passed, 0 failed. Run 41646603559 (DEMO): 589 passed. Historical: CI run 40630900820 (commit 4ccad92) 96 passed |
| WebKit | CI run 41360585538 (head 553041f, DEMO): 589 passed, 0 failed. Run 41646603559 (DEMO): 589 passed. Historical: CI run 40630900820 (commit 4ccad92) 96 passed |
| Browser-independent (API) | Run once per session — all passed |
| Mobile emulation | iPhone 13, iPhone SE, Pixel 7, Galaxy S9+, iPad Mini profiles on all 3 engines; emulation only, not real devices |

## Gaps (accepted residual risk)
- No real target system (PRJ-01) — closes when BASE_URL/credentials for a real environment are supplied.
- No real-device testing — closes with a device farm (BrowserStack/Sauce) or physical devices.
- No manual assistive-technology audit (RSK-08) — closes with a screen-reader (NVDA/VoiceOver) audit by an a11y specialist.
- No penetration testing (RSK-09/10) — closes with a professional pen test of the real target.
- No load/stress testing (RSK-14) — only a demo concurrency smoke; closes with k6/Locust against a production-like environment with agreed NFRs.
- HTTPS is a local self-signed cert, not the real TLS/CDN configuration.
- REQ-CAT-02 is covered only by a mocked `page.route` contract test.
