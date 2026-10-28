# Defect Register (DEMO)
| ID | Title | Severity | Found by | Status | Evidence |
|---|---|---|---|---|---|
| DEF-001 | `/catalogue` returned HTTP 500 (`UnboundLocalError`: local `from markupsafe import escape` shadowed module import) | High (page unusable) | tests/integration + tests/security catalogue tests, first full chromium run | Fixed in demo_app/app.py; retested — passing | First run: 72 passed, 4 failed (3 catalogue + 1 below) |
| DEF-002 | Redaction helper also replaced the word "Bearer" itself (4 replacements vs 3 expected) | Low (framework) | tests/security redaction test | Fixed in framework/utils/redact.py (lookahead); test expectation unchanged | same run |

## Environment issues (not product defects)
| ID | Issue | Status |
|---|---|---|
| ENV-001 | WebKit fails to launch: "Host system is missing dependencies" (libevent-2.1, libgstgl, libavif16, libmanette, libenchant-2 …) | Open |
| ENV-002 | `playwright install --with-deps` / apt-get fails: package mirror HTTP 500 | Open |
| DEF-003 | `POST /api/items` accepted `price: NaN` (201) and returned invalid JSON (`NaN`); catalogue showed `nan` | Medium | Exploratory EXP-001 | Fixed (`math.isfinite` check); regression `test_non_finite_price_rejected` | curl probe 2026-10-28 03:52 GMT |
| DEF-004 | `price: -0.0` stored and rendered as `-0.00` | Low | EXP-001 | Fixed (normalised to 0.0); `test_negative_zero_price_normalised` | same session |
| DEF-005 | Catalogue search box re-rendered the query lower-cased | Low | EXP-001 | Fixed (echo raw query); `test_catalogue_search_echoes_query_as_typed` | same session |
| DEF-006 | Long unbroken item name caused horizontal scroll at 320px on `/catalogue` | Low | EXP-001 | Fixed (`td{overflow-wrap:anywhere}`); `test_long_item_name_does_not_overflow_320px` | Playwright probe, WebKit + Chromium |
| DEF-007 | After an invalid contact submit, keyboard focus stays on `<body>` instead of the error summary/first invalid field | Medium (a11y) | EXP-001 | **Fixed & retested 2026-10-28** — first invalid field gets `autofocus` (no JS, CSP-safe); regression `test_focus_moves_to_first_invalid_field_after_failed_submit` failed before fix, passes on 3 browsers | Playwright probe, WebKit + Chromium |
| DEF-008 | Failure tracebacks printed the `Settings` dataclass repr (fixture argument), so `STANDARD_PASSWORD`/`ADMIN_PASSWORD` reached junit.xml, report.html and allure-results | High (framework, secret leak) | T-008 review | Fixed: password fields `field(repr=False)`, configured secrets masked in failure reports + allure-results; regression `test_settings_repr_hides_configured_passwords`, `test_failure_reports_do_not_contain_configured_password` (fail on 103a3f1, pass after fix) | T-008 handoff |
| DEF-009 | Secret scrubbing missed the browser form encoding (`*` literal, `~`→`%7E`, space→`+`, `/`→`%2F`), so passwords such as `Zq9*star(x)` survived in trace resources and `redact()` | High (framework, secret leak) | T-008 review | Fixed: `form_urlencode()` + encodeURIComponent form in `secret_values()`; regression `test_redact_masks_browser_form_encoded_password`, `test_real_trace_scrubbed_of_browser_form_encoded_password` (real chromium trace) | T-008 handoff |
| DEF-010 | Runs that executed no test bodies were recorded as passed: `--setup-plan` stored 3 "passed" and an interrupted (SIGINT) run stored the interrupted test as passed; the gate said READY WITH RISKS | High (framework, false green) | T-008 review | Fixed: passed only after a passed call report (`incomplete` otherwise), no results.json for setup-only/plan, gate INSUFFICIENT EVIDENCE on exitstatus 2/3/4 or incomplete tests; regression tests in `tests/regression/test_framework_guards.py` | T-008 handoff |
