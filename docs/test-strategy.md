# Test Strategy (DEMO scope)
> **DEMO scope.** All results below are against the bundled local demo app (`demo_app/`), not a real target system. Demo coverage must not be reported as target coverage.
> Tightened with kit prompt 14 and challenged with prompt 16 (`docs/ai-testing-kit.md` section 2.4). Review by a human: **pending independent review**.

## 1. Scope
- **In:** the demo app UI (home, login, dashboard, admin, contact, catalogue), its REST API (`/api/...`), the test framework itself (redaction, evidence, gate, task contracts).
- **Out (not done):** load or stress testing, penetration testing, real-device testing, manual screen-reader audit, exploratory sessions (none recorded), a real target system. [TO CONFIRM: target URL, its user roles, its data rules and its release date; none exist yet (PRJ-01)].

## 2. Test levels and types
| Level / type | Where | Risk markers it serves |
|---|---|---|
| API contract and rules | `tests/api` | RSK-02, 04, 05 |
| Integration (API and UI agree; one labelled mocked route) | `tests/integration` | RSK-05, 07 |
| UI, smoke, e2e | `tests/ui`, `tests/smoke`, `tests/e2e` | RSK-01, 02, 03, 04, 06 |
| Security | `tests/security` | RSK-03, 09, 10, 11 |
| Accessibility (axe WCAG A/AA, keyboard, error focus) | `tests/accessibility` | RSK-08 |
| Responsive, visual | `tests/responsive`, `tests/visual` | RSK-12, 13 |
| Performance observation (provisional 2s, not a load test) | `tests/regression` | RSK-14 |
| Framework regression | `tests/regression` | RSK-11 and `defect` markers |

Risk ratings and the risk-to-test map live in `docs/risk-register.md`. All ratings there are guesses (no target, no incident data). Priority order for execution: the six High risks first (RSK-02, 03, 04, 09, 10, 11), then Medium (score 4), then Low.

## 3. Approach to automation
- Tests carry `req`/`risk` markers (product-facing) or `defect` only (framework regression). Collection fails if none is present (`framework/fixtures/core.py`).
- Rules (from `CLAUDE.md`): no sleeps, web-first `expect`, role/label/test-id locators, fixtures for data and cleanup, independent and xdist-safe tests.
- Visual baselines change only via `scripts/approve_visual.py` after human review.
- Failure evidence: screenshot, trace, console and page errors, failed requests, 5xx responses, environment and browser version, passed through `framework/utils/redact.py`.

## 4. Environments and data
- Local: Chromium only in the sandbox. CI (GitHub Actions, DEMO): chromium, firefox, webkit, on ubuntu-latest. PR pipeline: lint/type/review/tasks plus smoke and API on chromium. Main: full suite on all three browsers. Scheduled: same, weekday 02:00 UTC. Visual excluded in CI until baselines are captured on the CI image (per the previous plan; PRJ-04 says CI baselines are now captured, [TO CONFIRM: whether visual is now enabled in CI]).
- Data: Faker seeded per test (`FAKER_SEED`), unique per xdist worker, created items deleted in fixture teardown. Fictional data only.
- [TO CONFIRM: real-target environments, data refresh and who owns test accounts.]

## 5. Entry and exit criteria
Entry: app reachable at `BASE_URL`; dependencies installed; `make quality` passes.

Exit criteria for a **demo** release assessment (each is checkable against a file or run):
1. `test-results/results.json` from a full run has 0 failed and 0 errors, or each failure is listed in the assessment with its cause. Reference point: the local Chromium run at 534bd8c had 662 passed, 2 failed (visual, ENV-001/002) (DEMO).
2. CI full suite green on chromium, firefox and webkit. Reference: runs 41360585538 and 41646603559, 589 passed per browser, gate READY (DEMO).
3. Every High risk in the register has at least one passing test carrying its `risk` marker, or an accepted gap written in the register. Current status: all six High risks have at least one test (see register); this is a count of marker rows, not a statement about depth.
4. `scripts/quality_gate.py` recommendation recorded; Test Lead writes `docs/release-assessment.md`; a **human** approves.
5. Secrets: 0 password matches in CI logs (run 41646603559: 0, DEMO). Artefact grep pending with the user, so this criterion is **not yet met for artefacts**.

Not measurable yet, so not an exit criterion: code or branch coverage, defect-escape rate, performance target. [TO CONFIRM: any numeric thresholds for these.]

## 6. Risks and mitigations
See `docs/risk-register.md`. Open items: PRJ-01 (no real target), PRJ-06 (one session acting as many agents), RSK-10 thin coverage (action A-1), RSK-02 and RSK-03 untested rules (A-2, A-3), RSK-11 artefact check pending (A-4).

## 7. Reporting
Counts come only from `test-results/results.json` produced by a real run, plus cited CI runs. Allure HTML is built in CI as `allure-report-regression-<browser>`. Demo results are labelled DEMO. Release: `scripts/quality_gate.py` recommends, the Test Lead assesses, a human approves.

## 8. Challenge: ten most important blind spots (kit prompt 16)
Written as an experienced test lead reviewing this approach. Ranked by importance. These are judgements from repo evidence; the AI does not know the team's constraints or history, so the Test Lead decides which are valid. None has been actioned.

1. **Everything is demo; green does not mean safe.** 589 passed per browser in CI and 662 local passes say nothing about a real system. Risk ratings are all guesses. Risk: the number gets quoted as target coverage. Keep the DEMO labels and fill the [TO CONFIRM] items before any real use.
2. **Self-written app, self-written tests.** The same session and team shaped the demo app and its tests (PRJ-06: one session acting through contracts, not independent agents). Passing tests may mirror the author's assumptions. Needs an independent reviewer and real requirements from a stakeholder.
3. **Risk traceability understates coverage.** About 600 of 740 collected rows have an empty risk column. Product-facing tests such as the login required-fields test, the contact validation boundaries and the item validation tests carry `req` only. The risk-to-test map therefore undercounts, and a risk can look thinner or thicker than it is. Add `risk` markers or a requirement-to-risk table.
4. **Stored XSS (High) rests on one test.** One payload, one field, one browser path. The register once claimed dashboard coverage that the markers do not show. The sinks the target really has are unknown. Action A-1.
5. **Auth and session rules are assumed, not specified.** No test for repeated failures, throttling, session expiry or token expiry. Whether the target has these rules is unknown. Actions A-2, A-3.
6. **Secrets-in-artefacts (High) is verified by 86 tests of the redaction code, not by the artefacts.** Log grep is clean (0 matches) but the artefact grep is pending. The mitigation tests the tool that does the redacting; the claim about shipped artefacts remains unconfirmed. Action A-4.
7. **Possible over-testing of the framework, under-testing of the product.** Of the 740 rows, 140 carry a risk marker (the register's unique-test sum; it agrees with 740 minus the roughly 600 empty-risk rows). 86 of those 140 are the redaction family (RSK-11), leaving 54 for all the other risks, and many untagged regression tests guard the task, handoff and gate scripts. Reasonable for a framework demo; poor balance if this becomes a product test suite. Judgement call.
8. **Non-functional tests give false comfort.** Performance is observation against a provisional 2s budget plus a 200-request smoke on a local server: not a load test, and the budget has no source. Accessibility is axe on 4 pages: automated tools find only part of WCAG issues, and there is no manual AT check. Responsive uses emulation, not devices. Accepted gaps, but they must stay visible in any assessment.
9. **Data and integration risks are thin.** No register risk for item data validity (P-1), no real API outage (the outage test is a mocked route), no check that a contact message is stored or delivered (only that a reference is shown), no usability risk or exploratory session (P-2).
10. **Cross-browser and visual evidence is uneven.** The local runs execute Chromium only; Firefox and WebKit evidence comes from CI. Local visual tests fail in this sandbox for rendering reasons (ENV-001/002) while CI baselines were captured on the CI image, so visual baselines are only meaningful on that image. A visual pass in CI is a pass against a baseline the same pipeline created. Human baseline approval is the real control.

Over-testing note: point 7 is the only over-testing candidate I found; I did not find duplicated product tests, but I did not run the kit's duplicate check (checklist item 5) across the 740 rows.

## 9. Checks applied to this output (kit section 3)
| # | Check | Result | Note |
|---|---|---|---|
| 1 | Hallucinated requirements | pass | No new requirements. Risk IDs, REQ IDs and test names come from `docs/requirements.json`, `coverage-report-8c9a31e.md` and `test-markers.tsv`. P-1 and P-2 are marked as proposals |
| 2 | Wrong assumptions | pass with caveats | Every rating is labelled (G). Unknowns are [TO CONFIRM]. The High threshold (score 6 or more) is my choice |
| 9 | Invented facts | pass with caveats | Test names come from the marker export; I did not open every test body, and I did not verify that CI run numbers resolve (cited from the brief) |
| 10 | Incorrect numbers | pass with caveats | 740 collected, 662 passed and 2 failed (local, from `results-534bd8c.json` as briefed), 589 per browser in CI (cited runs). The 142 and 140 marker-row sums were added by hand. "About 600" is a grep count of empty-risk rows (599 to 600 depending on the pattern) and 140 and 54 are hand arithmetic, not tool counts. The 740 collected and 664 executed locally differ; I did not reconcile this |

Checks 3 to 8 and 11 to 15 were not applied by me. Check 15: a human has not yet reviewed this; sign-off is pending.
