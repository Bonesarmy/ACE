# Exploratory Sessions (DEMO)
> Demo app only (`demo_app/`). Not evidence about any real target system.

## EXP-001 — 2026-10-28, ~03:50–03:55 GMT, time-box 30 min, tester: exploratory-tester agent (Grok Bot)
Environment: demo app started locally (`create_app().run(port=5055)`, then a fresh instance on 5056 to isolate one finding); probes with curl (API) and Playwright sync scripts on WebKit 27.2 and Chromium (UI).

### Charters
1. **API input boundaries** — explore `POST /api/items` with non-finite, signed-zero, padded, max-length, emoji, sub-cent and malformed bodies to discover validation gaps.
2. **Catalogue display of odd data** — explore how items created in charter 1 render in `/catalogue` and search, including at 320px.
3. **Keyboard and form flow** — explore tab order on `/login`, focus after an invalid `/contact` submit, back-button after a successful submit, and padded usernames, on WebKit and Chromium.

### Observations (what was actually done and seen)
| # | Probe | Result |
|---|---|---|
| 1 | `{"price": NaN}` | **201**, response body contains `"price":NaN` (not valid JSON); catalogue shows `nan` → **DEF-003** |
| 2 | `{"price": Infinity}` | 422 (correctly rejected) |
| 3 | `{"price": -0.0}` | 201; catalogue renders `-0.00` → **DEF-004** |
| 4 | name `"   x   "` | 201, stored trimmed as `x` (OK) |
| 5 | 100 × `a` + 2 trailing spaces | 201 (length checked after trim — acceptable) |
| 6 | emoji name, price 0.005 | 201; catalogue shows `0.01` (no currency precision rule — observation, not raised) |
| 7 | price 1e6 | 201 (boundary inclusive, matches spec) |
| 8 | body `[]` / `garbage` | 400 `invalid_json` (OK) |
| 9 | `/catalogue?q=NAN` | input re-rendered as `nan` (query lower-cased) → **DEF-005** |
| 10 | `page_size=0` / huge `page` | 400 / 200 empty list (OK) |
| 11 | DELETE seed item as standard user / bogus token | 403 / 401 (OK) |
| 12 | 320px viewport, `/catalogue` with the 100-char item | horizontal overflow; same pages on a fresh app (no long item) had none → **DEF-006** |
| 13 | Login tab order (WebKit, Chromium) | Home → Contact → Log in (nav) → username → password → submit (logical) |
| 14 | Invalid `/contact` submit | focus lands on `BODY`; error summary is `role="alert"` but focus is not moved → **DEF-007** (fixed later same day) |
| 15 | Back after successful contact submit | returns to form with values retained (browser cache; no duplicate submit observed) |
| 16 | Username `" standard_user "` | logs in (server trims username — acceptable) |
| 17 | `GET /logout` | 302; logout is a GET (cross-site logout possible) — security observation, not raised for demo |

### Outcomes
- Defects raised: DEF-003 … DEF-007 (see `docs/defect-register.md`). DEF-003/004/005/006 fixed in `demo_app/app.py` and covered by `tests/regression/test_exploratory_findings.py` (verified: 4 of those tests fail against the pre-fix app, all pass after). DEF-007 fixed afterwards (autofocus on first invalid field) with regression test `test_focus_moves_to_first_invalid_field_after_failed_submit` in tests/accessibility/test_a11y.py (failed pre-fix, passes after).
- Not explored: concurrency/race on delete, session fixation, file uploads (none exist), real screen readers.
