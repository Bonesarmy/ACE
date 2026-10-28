# Test Strategy
> **DEMO SCOPE.** All results below are against the bundled local demo app (`demo_app/`), not a real target system. Demo coverage must not be reported as target coverage.

## Objectives
Prove a reusable, risk-based Playwright + pytest framework and agent operating model, using a demo app until a real `BASE_URL` is supplied.

## Approach
- **Risk-based**: each test carries `@pytest.mark.req` and/or `@pytest.mark.risk`; collection fails if a test has no trace (see `framework/fixtures/core.py`).
- **Layers**: API (fast, contract via Pydantic) > integration (API/UI consistency, one clearly labelled mocked route) > UI > E2E journeys.
- **Non-functional**: axe-core WCAG A/AA scan + keyboard checks; security headers/cookies/XSS/redaction; responsive viewports + device emulation; Pillow visual baselines (human-approved, never auto-accepted); performance *observations* against a provisional 2s budget (not a load test).
- **Reliability rules**: no sleeps, web-first `expect` assertions, role/label locators, per-test isolated contexts, xdist-safe unique data, cleanup fixtures.
- **Evidence**: on failure — screenshot, Playwright trace, console/page errors, failed requests, ≥500 responses, environment + browser version, with secrets redacted.

## Environments and browsers
Chromium and Firefox are executed. WebKit is configured but **blocked** on this host (missing system libs; apt mirror unavailable). CI workflows install with `--with-deps` and include WebKit in the matrix — not yet proven in CI.

## Entry / exit
Entry: app reachable, deps installed. Exit: `scripts/quality_gate.py` recommendation + Test Lead assessment + **human** release approval.

## Out of scope / not done
Load/stress testing, penetration testing, real-device testing, HTTPS-only checks (REQ-NFR-SEC-06), exploratory sessions (none performed).
