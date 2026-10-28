# Release Assessment — Test Lead (DEMO)
> Applies to the **demo app only**. It is not a release recommendation for any real product.

**Automated gate (`scripts/quality_gate.py`, GATE_REQUIRED_BROWSERS=chromium,firefox,webkit):** READY WITH RISKS — REQ-NFR-SEC-06 has no passing test.

**Test Lead recommendation: READY WITH RISKS (demo scope).** A human must give the final release approval.

### Basis (updated 2026-10-28 ~03:55 GMT)
- 179/179 tests passed locally on chromium + firefox + webkit, including visual and EXP-001 regression tests; Allure HTML generated.
- GitHub Actions main validation green on all three browsers (run 40629007883); see execution report for the visual-enabled run.
- Defects: DEF-001…006 fixed and retested; **DEF-007 (a11y focus after invalid contact submit) open, Medium.**
- Exploratory session EXP-001 performed with recorded evidence.

### Risks accepted / open
1. DEF-007 open (keyboard/screen-reader users not moved to errors).
2. Secure cookie flag not verified (HTTP only).
3. Accessibility is automated + one exploratory keyboard pass; no assistive-tech testing.
4. Performance figures are localhost observations only.
5. Visual baselines: dev-box (`tests/visual/baselines`) and CI (`tests/visual/baselines-ci`) are separate sets; a runner image change may require re-capture via the `Visual baseline candidates` workflow.
6. Logout is a GET (cross-site logout) — observation only.

### Conditions before a real-target release
Set `BASE_URL` and credentials, replace demo requirements and page objects, capture CI baselines for the real target, fix DEF-007-type a11y issues, then re-run the gate.
