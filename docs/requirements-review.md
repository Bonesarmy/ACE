# Requirements review (DEMO scope)

> **DEMO scope.** Everything here is about the bundled demo app (`demo_app/app.py`) and the 33 requirements in `docs/requirements.json`, which were inferred from that source (assumption A-01, see the `_note` in the JSON). Nothing here is target-application coverage.
> **Not executed.** No test was run to produce this review. Test counts come from `test-markers.tsv` (pytest collection at commit 8c9a31e, 740 tests, chromium project only) and `coverage-report-8c9a31e.md` (output of `scripts/coverage_report.py`, all "not run"). Ratings come from reading test bodies, not from results.
> **AI-assisted.** Kit prompts used (docs/ai-testing-kit.md section 2.1): **Prompt 4** (ambiguity review), **Prompt 2** (traceability check), **Prompt 1** (test cases, adapted: applied to the requirement list rather than a user story). **Prompt 3 (Gherkin) was skipped**: see section 6. The output is a draft for human review, not a sign-off.

Source line numbers refer to `demo_app/app.py` at 8c9a31e.

## 1. Summary

| Item | Count |
|---|---|
| Requirements in `docs/requirements.json` | 33 |
| Ambiguity entries (section 2) | 33 (one per requirement, 1 to 6 questions each; 106 questions) |
| Traceability: Full / Partial / None | 16 / 16 / 1 |
| Tests whose `req` marker names an ID not in requirements.json | 0 |
| Tests with no `req` marker (defect-only framework tests) | 559 of 740 |
| Tests with a `req` marker | 181 of 740 |
| Proposed gap tests (section 4, not written, not run) | 33 (G-01 to G-33) |

Two structural observations:
- The requirements were reverse-engineered from the code, so a "Full" rating means "the test agrees with the app", not "the app does what a stakeholder wanted". Every requirement has status **assumed** (A-01); none is confirmed by a product owner.
- `docs/coverage-matrix.md` counts a requirement as covered when any test carries its marker. That is how REQ-CAT-02 shows 3 tests and "3 passed" while the test exercises no product behaviour (section 3).

## 2. Ambiguity review (kit Prompt 4)

Each question is for the product owner. No answers are proposed. "Why it matters" is the testing consequence. Lines are `demo_app/app.py`.

| REQ | Ambiguous or untestable phrase | Why it matters for testing | Questions for the product owner | app.py |
|---|---|---|---|---|
| REQ-HOME-01 | "the first 3 products" | "First" has no ordering; fewer-than-3 is undefined | (1) By which ordering is a product "first" (creation order, id, name, price, a featured flag)? (2) If fewer than 3 products exist, must the page show 0, 1 or 2 cards, or a message? (3) May a product shown on the home page be deleted? | 85 (slice of dict order), 68, 264 |
| REQ-AUTH-01 | "show the dashboard" | Which dashboard content is required is not stated | (1) What content must the dashboard show for a standard user and for an admin (welcome text, admin link, anything else)? | 126 |
| REQ-AUTH-02 | "a generic error" | "Generic" is undefined; the locked message differs from the invalid message | (1) Must the unknown-user and wrong-password messages be identical? (2) Is it acceptable that a user who supplies the correct password for a locked account is told "This account is locked."? (3) Must the UI and API wording match? | 100-103, 197-198 |
| REQ-AUTH-03 | "required" | Whitespace handling differs between the two fields | (1) Is a username of only spaces "missing"? (2) Is a password of only spaces "missing"? (3) Is there a maximum length for username or password? | 95-99 |
| REQ-AUTH-04 | "Locked accounts cannot log in" | No lock or unlock mechanism exists; scope of "cannot log in" is open | (1) How does an account become locked, and how is it unlocked? (2) Must a lock also end an existing session? (3) Must a lock also invalidate bearer tokens already issued? (4) Must the locked state be visible to the user (current message) or hidden? | 21, 102-103, 199-201 |
| REQ-AUTH-05 | "Logout ends the session" | "Session" may or may not include API tokens; logout is a GET | (1) Must logout also revoke bearer tokens issued to the same user? (2) Is logout by plain GET link acceptable, or must it be a POST? (3) Is there an idle or absolute session timeout? If so, what values? | 116-119, 199-201 |
| REQ-AUTH-06 | "Dashboard requires authentication" | Redirect target and other protected pages are unstated | (1) Where must an unauthenticated visitor land (login page, 401, other)? (2) Must the original URL be restored after login? (3) Which other pages besides dashboard and admin require authentication? | 123-124, 130-131 |
| REQ-AUTHZ-01 | "restricted to admin role" | Anonymous and non-admin users get different outcomes; "restricted" scope is open | (1) What must an anonymous user get on the admin panel (redirect to login, or 403)? (2) What must a signed-in non-admin get (403 page text)? (3) Do admin-only API actions (delete any item) belong to this requirement? | 128-134, 261 |
| REQ-CONTACT-01 | "Valid contact submission returns a reference" | "Valid" and the reference's purpose are undefined; the message is not stored anywhere in the app | (1) What exactly makes a submission valid? (2) Where must the message be delivered or stored, and how is the reference used to find it? (3) Must references be unique and in what format? | 151-156 |
| REQ-CONTACT-02 | "field errors", "preserves input" | Which fields are preserved, and whether trimmed, is unstated | (1) Which fields must be preserved after a failed submit (name, email, topic, message)? (2) Must preserved values be exactly as typed or trimmed? (3) Is the exact error wording part of the requirement? (4) Must focus move to the first invalid field? | 139, 141-150, 161-167, 170, 175-178 |
| REQ-CONTACT-03 | "Name max 50 chars; message min 10 chars" | Counting rules and the missing maxima are not stated | (1) Are characters counted before or after trimming spaces? (2) Is a "character" a Unicode code point, a UTF-16 unit or a visible glyph? (3) Is there a maximum message length? (4) Is there a maximum email length? | 139, 143, 147 |
| REQ-CAT-01 | "reflects API item data", "supports search" | The page reads the store directly, not the API; search semantics are unstated | (1) Must the catalogue be fed by the API, or is reading the same data store enough? (2) Is search case-insensitive and by substring, and on name only? (3) Must an empty query list everything? (4) Is a limit or pagination expected on the catalogue (the API has one)? (5) What must be shown for zero matches? | 270-276, 281 |
| REQ-CAT-02 | "Client handles API outage" | "Client" and "handles" are undefined; the app has no client-side API call | (1) Which client is meant (browser page, framework `ItemsApi`, another consumer)? (2) What is the required behaviour on outage (message, retry, cached data, error code)? (3) Is the mocked-only status acceptable as final, or is a live outage test required? | 25-47 (no script), 267-282 (server-rendered) |
| REQ-API-01 | "reports ok" | Body shape and meaning of "ok" unstated | (1) Is the exact body `{"status":"ok"}` required? (2) Must health reflect any dependency, or only that the process answers? | 189-191 |
| REQ-API-02 | "paginated", "validates pagination params" | Defaults, limits and out-of-range behaviour are implementation facts, not stated requirements | (1) What are the required default page and page size? (2) What is the maximum page size? (3) What must a page past the last return (empty list or error)? (4) What ordering is required? (5) What must `total` mean? | 203-215 |
| REQ-API-03 | "valid bearer token" | Validity rules (expiry, scheme case) unstated; scope of operations unclear | (1) Do tokens expire and after how long? (2) Is the scheme word case-sensitive ("Bearer" vs "bearer")? (3) Does the requirement cover delete as well as create? | 183-187, 199-201, 238-240, 257 |
| REQ-API-04 | "validates name and price" | Trimming, whitespace-only names, precision and bounds are not stated | (1) Is a name of only spaces invalid? (2) Must leading and trailing spaces be trimmed? (3) Are duplicate names allowed? (4) What decimal precision is allowed for price? (5) Are 0 and 1,000,000 inclusive bounds? (6) Must malformed JSON be 400 and failed validation 422? | 222-234, 241-249 |
| REQ-API-05 | "Only owner or admin can delete" | Seed items have owner "seed"; order of 404 versus 403 leaks existence | (1) Who owns seed items and may a non-admin delete them? (2) For an item that exists but belongs to another user, is 403 the required outcome, and may a signed-in user learn existence from 404 versus 403? (3) Is the success code 204 or may it be 200? | 68, 258-262, 265 |
| REQ-API-06 | "Unknown item returns 404" | Methods and malformed ids not stated | (1) Does this apply to GET only, or to delete as well? (2) What must `/api/items/abc` (non-integer id) return, and in what body format? (3) Must the 404 body be JSON `{"error":"not_found"}`? | 217-220, 258-260 |
| REQ-API-07 | "lists the endpoints in use" | "In use" by whom; depth of the document unstated | (1) Must entries list HTTP methods, parameters, request and response schemas, or only paths? (2) Which consumers define "in use"? (3) Must the document validate against OpenAPI 3.0.3? | 284-295 |
| REQ-API-08 | "bad/locked credentials" | "Bad" is undefined; status codes for malformed input unstated | (1) Does "bad" include unknown user, missing fields and non-JSON body? (2) Is 401 required for all of them, or 400 for malformed input? (3) Must locked and wrong-password responses be indistinguishable? (4) Is there rate limiting or lockout after N failures? | 193-201 |
| REQ-NFR-A11Y-01 | "no automated WCAG A/AA violations", "errors announced", "Pages" | Version, pages, tool and meaning of "announced" are open | (1) Which WCAG version applies (the tests include 2.2 AA tags)? (2) Does "Pages" mean every page including dashboard, admin and error states? (3) Which tool and version defines "automated"? (4) Does "announced" mean a role=alert element, a live region, or focus movement? | 109, 133, 159-173 |
| REQ-NFR-A11Y-02 | "keyboard operable" | Only login is named | (1) Is keyboard operability required for pages other than login (contact, catalogue, navigation)? (2) Is a visible focus indicator required? | 110-113 |
| REQ-NFR-SEC-01 | "Security headers present" | The set of headers and values is not listed | (1) Which headers are required and with which exact values? (2) On which responses (all, including redirects, 403 and 404)? (3) Is `style-src 'unsafe-inline'` in the CSP acceptable? | 71-79 |
| REQ-NFR-SEC-02 | "HttpOnly and SameSite" | SameSite value and lifetime unstated | (1) Is `Lax` the required SameSite value, or is `Strict` expected? (2) What must the cookie lifetime be? | 65 |
| REQ-NFR-SEC-03 | "User content is HTML-escaped" | "User content" and contexts are open | (1) Which inputs count as user content? (2) In which output contexts (page body, attribute, URL) must escaping hold? (3) Is the unescaped dashboard username (fixed users only) in scope? | 84, 126, 175-178, 273, 279 |
| REQ-NFR-SEC-04 | "Password input is masked" | Scope of "masked" | (1) Does it cover only the login field, or also any later password field and the test evidence (see SEC-05)? | 112 |
| REQ-NFR-SEC-05 | "Test evidence redacts secrets" | "Evidence" and "secrets" are not enumerated; it is a framework property, not an app behaviour | (1) Which artefacts are evidence (traces, screenshots, videos, junit, Allure, logs)? (2) What counts as a secret (configured passwords, tokens, cookies, anything else)? (3) Is it acceptable that images inside traces are left unscrubbed? (4) Should this live in a framework requirement list rather than the demo-app list? | none (framework; see `tests/security/test_security.py:106`) |
| REQ-NFR-RESP-01 | "adapts", "without horizontal scroll" | Viewports and pages unstated | (1) Which viewport widths and pages must meet the rule (the CSS has one breakpoint at 600px)? (2) Is 320px the minimum width? (3) Beyond no horizontal scroll, what does "adapts" require? | 37-38 |
| REQ-NFR-RESP-02 | "Login works on emulated mobile devices" | Device list and "works" unstated | (1) Which devices must be supported? (2) Is emulation sufficient or are real devices required? (3) Is "works" only login success, or the whole journey? | 91-114 |
| REQ-NFR-VIS-01 | "Key pages", "approved visual baselines" | "Key" and tolerance are open | (1) Which pages are key? (2) What difference tolerance is acceptable (the framework uses 0.1% of pixels)? (3) Must a missing baseline fail, or is skip acceptable? | n/a (`framework/utils/visual.py:16`) |
| REQ-NFR-PERF-01 | "provisional 2s budget (observation only)" | "Observation only" conflicts with a hard assertion in the test; metric undefined | (1) Is a breach a failure or only recorded? (2) Which metric (load event, DOM content loaded, a paint metric) and which percentile? (3) Under what network and CPU conditions? (4) Is a cap of 10 requests per page part of this requirement? | n/a (`tests/regression/test_performance_observations.py:28-29`) |
| REQ-NFR-SEC-06 | "Secure flag and HSTS over HTTPS" | HSTS parameters unstated; self-signed TLS is a stand-in | (1) What HSTS max-age, includeSubDomains and preload values are required? (2) Must HTTP responses omit HSTS? (3) What is the real target's TLS configuration? | 65, 77-78 |

## 3. Traceability check (kit Prompt 2)

Rules: **Full** means the assertions of the listed tests cover the whole requirement as written. **Partial** means some part is untested or only loosely asserted. **None** means no test exercises the required behaviour, even if a marker exists. "Tests" are file::function with parametrisation counted in brackets, chromium collection. Counts match `coverage-report-8c9a31e.md`.

| REQ | Covered by | Coverage | Notes |
|---|---|---|---|
| REQ-HOME-01 | smoke `test_home_lists_products` (1) | Partial | Asserts h1 text and 3 `product-card` elements. Does not check which products, their order, or prices (app.py:84-85). "First 3" is only checked as a count. |
| REQ-AUTH-01 | smoke `test_valid_login_reaches_dashboard`; e2e `test_login_contact_support_logout` (2) | Full | URL ends `/dashboard` and welcome text equals `Welcome, <user>` (app.py:126). Admin login is exercised in the admin test. |
| REQ-AUTH-02 | ui `test_invalid_credentials_rejected` (3: wrong password, unknown user, case-changed username) | Full | Exact text "Invalid username or password." for all three, URL stays `/login` (app.py:100-101). Locked account with wrong password not tested (see G-05). |
| REQ-AUTH-03 | ui `test_required_fields` (3: both empty, password empty, username empty) | Full | Exact text asserted (app.py:98-99). Whitespace-only username is untested, but the requirement does not define whitespace (question in section 2). |
| REQ-AUTH-04 | ui `test_locked_account_cannot_log_in` (1) | Partial | Asserts only the alert text. Does not assert that the user stays logged out (no URL or `/dashboard` check). Locked user with wrong password untested. |
| REQ-AUTH-05 | ui `test_logout_ends_session` (+ e2e journey) | Full | Spot-checked: logs out, URL is `/login`, then `goto('/dashboard')` redirects to `/login` (app.py:116-119, 123-124). The e2e journey only checks the login heading and is not counted toward Full. |
| REQ-AUTH-06 | ui `test_dashboard_requires_login` (1) | Full | Anonymous `/dashboard` lands on `/login` with heading "Log in" (app.py:123-124). |
| REQ-AUTHZ-01 | ui `test_standard_user_forbidden_from_admin`, `test_admin_can_open_admin_panel` (2) | Partial | Covers non-admin (403 and alert text, no link) and admin (heading). Anonymous access to `/admin` (redirect, app.py:130-131) is untested. |
| REQ-CONTACT-01 | ui `test_valid_submission_returns_reference`; e2e (2) | Full | Confirmation text and reference matching `^REF-[0-9A-F]{8}$` (app.py:152). The e2e check is weaker (`^REF-`). Persistence is not testable: the app stores nothing. |
| REQ-CONTACT-02 | ui `test_empty_submission_shows_all_errors` (1), `test_invalid_email_rejected_and_input_preserved` (4) | Partial | Empty submit checks all four error texts and `aria-invalid`. Preservation is asserted for name and message only; email and topic preservation (app.py:170, 176) are not. The invalid-email test checks the error is visible, not its text. |
| REQ-CONTACT-03 | ui `test_name_length_boundary` (1, 50, 51), `test_message_min_length_boundary` (9, 10) (5) | Full | Spot-checked: boundaries on, below and above for name (app.py:143) and message (app.py:147). Accepted cases check the confirmation or absence of the error. Trimming effect (app.py:139) is a question, not a gap in the stated numbers. |
| REQ-CAT-01 | integration `test_item_created_via_api_is_searchable_in_ui`, `test_item_deleted_via_api_disappears_from_ui`; regression `test_catalogue_search_echoes_query_as_typed` (3) | Partial | Created item is found with id, name and price; deleted item disappears. Not tested: case-insensitive match (app.py:271, 275), empty query, partial-name match, zero-result count. The echo test checks the search box only. |
| REQ-CAT-02 | integration `test_route_mocked_api_contract_is_labelled_mock` (1) | None | The test stubs `/api/health` with `page.route` and asserts that its own `fetch` sees 503. No ACE or demo code runs; the app has no client-side API call (no script in app.py:25-47) and the catalogue is rendered server-side (app.py:267-282). The framework `ItemsApi` has no outage handling (`framework/api/client.py` asserts on status). The marker makes the matrix show 3 "covered" tests. |
| REQ-API-01 | smoke `test_api_health` (1) | Full | Status 200 and body equals `{"status":"ok"}` (app.py:191). |
| REQ-API-02 | api `test_list_items_schema_and_headers`, `test_pagination_pages_do_not_overlap`, `test_invalid_pagination_rejected` (4), `test_page_size_upper_boundary_accepted`, `test_page_beyond_last_returns_empty_list` (8) | Full | Defaults 1 and 10, no overlap, rejects page 0, size 0, size 101 and "abc", accepts 100, empty page past the end (app.py:206-215). Lower accepted boundary (size 1) is not asserted; judged within the stated requirement. |
| REQ-API-03 | api `test_create_and_read_back_item`, `test_create_requires_valid_token` (2), `test_delete_requires_valid_token` (2) (5) | Full | Spot-checked: missing and invalid token give 401 `{"error":"unauthorized"}` (app.py:239-240); valid token creates (201). Wrong-scheme header is not tested (open question on scheme case). |
| REQ-API-04 | api `test_create_validation_errors` (7), `test_create_boundary_values_accepted` (2), `test_create_rejects_non_json_body`; regression `test_non_finite_price_rejected` (2), `test_negative_zero_price_normalised` (13) | Partial | Not tested: whitespace-only name (app.py:224 strips before the length check), non-string name, positive `Infinity`, missing price, JSON array body (app.py:242), and trimming of the stored name (app.py:249). |
| REQ-API-05 | api `test_user_cannot_delete_another_users_item`, `test_owner_can_delete_own_item`, `test_admin_can_delete_any_users_item` (3) | Full | Non-owner 403 and item still present; owner 204 then 404; admin deletes another user's item (app.py:261-265). The admin test allows 200 or 204 (the app returns 204). |
| REQ-API-06 | api `test_get_missing_item_returns_404` (1) | Partial | GET only. Delete of an unknown id (app.py:258-260) and a non-integer id (route `<int:item_id>`, app.py:217) are untested. |
| REQ-API-07 | api `test_openapi_contract_lists_used_endpoints` (1) | Partial | Checks that four path keys exist. Does not check HTTP methods (app.py:290-293 lists them) or content, so a dropped `delete` entry would pass. |
| REQ-API-08 | api `test_token_rejected_for_bad_credentials` (2: wrong password, locked), `test_token_issued_for_valid_credentials` (3) | Partial | Rejection asserts 401 and no `token` key. Unknown user, missing or non-JSON body (app.py:195-198) and the error code `invalid_credentials` are untested. |
| REQ-NFR-A11Y-01 | a11y `test_no_axe_violations` (4: `/`, `/login`, `/contact`, `/catalogue`), `test_form_errors_are_announced_and_linked`, `test_focus_moves_to_first_invalid_field_after_failed_submit` (6) | Partial | Axe runs on four pages in their initial state only. `/dashboard`, `/admin` and error states are not scanned. "Announced" is checked for the contact form only; the login error alert (app.py:109) is not. |
| REQ-NFR-A11Y-02 | a11y `test_login_operable_by_keyboard_only` (1) | Full | Tab order username, password, button, Enter reaches the dashboard. The test starts with a scripted `focus()` on the username field. |
| REQ-NFR-SEC-01 | security `test_security_headers_present` (3), https `test_https_security_headers` (3) (6) | Partial | Four headers checked on `/`, `/login`, `/api/health` (app.py:73-76); CSP only by substring `default-src 'self'`. Authenticated, redirect, 403 and 404 responses are untested. |
| REQ-NFR-SEC-02 | security `test_session_cookie_flags`, https `test_session_cookie_secure_httponly_samesite_over_https` (2) | Full | `httpOnly` true and `sameSite` equals Lax, over HTTP and HTTPS (app.py:65). |
| REQ-NFR-SEC-03 | security `test_item_name_is_html_escaped` (1) | Partial | Only the catalogue name sink is tested (app.py:273). Contact fields (175-178), search box echo (279) and home cards (84) are untested. |
| REQ-NFR-SEC-04 | security `test_password_field_is_masked` (1) | Full | `type="password"` on the only password field (app.py:112). |
| REQ-NFR-SEC-05 | 86 tests: `tests/security/` 61 (redaction, trace scrubbing, signal safety, including 3 real-browser trace tests), `test_framework_guards.py` 3, `test_gate_reporting.py` 22 | Partial | Strong on redaction of configured values, bearer tokens and cookies in traces. Images in traces are deliberately left untouched (`test_security.py:106`), so "evidence redacts secrets" is not shown for all evidence. 22 gate-reporting and 3 framework-guard tests carry this marker but check how integrity records are reported or that the session stops, not redaction itself (loose trace). |
| REQ-NFR-RESP-01 | responsive `test_product_grid_adapts` (3: 375, 768, 1440); regression `test_long_item_name_does_not_overflow_320px` (4) | Partial | Home page at three widths plus the catalogue at 320px with one long name. Login, contact, dashboard and the catalogue at other widths are untested. |
| REQ-NFR-RESP-02 | responsive `test_login_works_on_emulated_device` (5 devices) | Full | Tap login and welcome visible on iPhone 13, iPhone SE, Pixel 7, Galaxy S9+, iPad Mini (emulation). Skips if not the demo app. |
| REQ-NFR-VIS-01 | visual `test_page_matches_baseline` (2: `/`, `/login`) | Partial | Two pages; baselines exist for chromium, firefox and webkit under `tests/visual/baselines/`. A missing baseline skips the test rather than failing it. "Key pages" is undefined. |
| REQ-NFR-PERF-01 | performance `test_page_load_within_budget` (2: `/`, `/catalogue`), `test_concurrent_api_demo_smoke` (3) | Partial | Home and catalogue only. The page test asserts load under 2000 ms and at most 10 requests as hard failures, contradicting "observation only", and the request cap is not in the requirement. The smoke test measures API p95, not page load. |
| REQ-NFR-SEC-06 | https `test_session_cookie_secure_httponly_samesite_over_https`, `test_https_security_headers` (3) (4) | Full | `secure` true; HSTS starts with `max-age=31536000` on three paths (app.py:65, 77-78). `includeSubDomains` is not asserted; HSTS is not required to be absent over HTTP. |

### Spot-check of three Full ratings (kit "What to check" for Prompt 2)

I re-read the test body and the app code for three Full ratings:
- **REQ-AUTH-05**: confirmed. The assertion after logout is a fresh navigation to `/dashboard`, so it proves the session is gone, not just that a redirect happened. The e2e journey does not prove this and is excluded.
- **REQ-CONTACT-03**: confirmed for the numbers in the requirement. The 1, 50, 51 and 9, 10 values sit on and either side of both limits. Counting after trimming (app.py:139) is an open question, not a test gap.
- **REQ-API-03**: confirmed for missing and invalid tokens, with a positive case. Wrong-scheme header is a gap I chose not to count because the requirement does not define the scheme rules. A stricter reviewer could rate it Partial.

During the read I moved two ratings down from my first impression: HOME-01 (a count of 3 is not "the first 3 products") and AUTH-04 (an alert text alone does not show the user stayed logged out).

### Untraced tests

1. **`req` marker naming an ID not in requirements.json: 0.** All 181 marker values in `test-markers.tsv` are among the 33 IDs.
2. **Tests with no `req` marker: 559 of 740.** All carry only a `defect` marker (permitted for framework regression tests by CLAUDE.md). They have no requirement because requirements.json holds demo-app requirements only; the framework behaviours they protect have no REQ IDs.

| File (tests/regression/) | Tests | Defect marker |
|---|---|---|
| `test_artifact_guard.py` | 211 | DEF-019 |
| `test_task_lock_paths.py` | 199 | DEF-011 |
| `test_handoff_evidence.py` | 76 | T-035 (a task id, not a DEF) |
| `test_handoff_scope.py` | 42 | DEF-011 |
| `test_framework_guards.py` | 17 | DEF-010 (8), DEF-011 (9) |
| `test_gate_reporting.py` | 14 | DEF-017 / DEF-010 |

3. **Loosely traced (marker present, relation weak): 25 tests** under REQ-NFR-SEC-05 (22 in `test_gate_reporting.py`, 3 in `test_framework_guards.py`), see the SEC-05 row. They are not orphans, but the marker inflates the SEC-05 count (86).
4. **Suggestion for the Test Lead, not applied:** add framework requirement IDs (for example task-lock, artifact-guard, gate-reporting) so those 559 tests can trace to a stated purpose, and review whether the 25 loosely traced markers should stay.

## 4. Proposed gap tests (kit Prompt 1)

**Proposals only. No test code was written and none was run.** Columns follow the kit prompt. Expected results come from the requirement text or from demo-app behaviour with the app.py lines shown. Where the expected result rests only on current app behaviour (the requirement is silent), the row says **ASSUMPTION** and depends on the section 2 question. Test data would use fixtures that create and remove items, and unique names to stay xdist-safe.

| ID | Title | Preconditions | Steps | Expected Result | Acceptance Criterion Covered |
|---|---|---|---|---|---|
| G-01 | Home cards show the seeded products in order | Fresh demo app; seed items intact | Open `/` | Three cards: Widget 9.99, Gadget 24.50, Gizmo 3.00 in that order, price shown with pound sign and 2 decimals (app.py:67-69, 84). ASSUMPTION: "first" means creation order. | REQ-HOME-01 |
| G-02 | Home shows only 3 cards when more items exist | A fourth item created through the API (fixture, removed after) | Open `/` | Exactly 3 cards; the new item's name is not shown (app.py:85). | REQ-HOME-01 |
| G-03 | Locked user stays logged out | None | Log in as `locked_user` with the correct password; then open `/dashboard` | Login page returned with alert "This account is locked."; opening `/dashboard` redirects to `/login` (app.py:102-103, 123-124). | REQ-AUTH-04 |
| G-04 | Locked user via the API gets no token (cross-check) | None | POST `/api/auth/token` as locked user with correct password | 401 and no `token` in body (app.py:197-198). Already covered by API-08; listed to confirm the UI and API agree. | REQ-AUTH-04 |
| G-05 | Locked user with wrong password sees the generic message | None | Log in as `locked_user` with a wrong password | Alert "Invalid username or password." and not the locked text (app.py:100 is evaluated before 102). ASSUMPTION from AUTH-02 question 2. | REQ-AUTH-04, REQ-AUTH-02 |
| G-06 | Anonymous user cannot open the admin panel | Not logged in | Open `/admin` | Redirected to `/login` (app.py:130-131). ASSUMPTION: redirect, not 403, pending the AUTHZ-01 question. | REQ-AUTHZ-01 |
| G-07 | Admin panel closed after the admin logs out | Logged in as admin, then logged out | Open `/admin` | Redirected to `/login` (app.py:117-119, 130-131). ASSUMPTION: redirect, as in G-06. | REQ-AUTHZ-01, REQ-AUTH-05 |
| G-08 | Email and topic survive a failed submit | Valid name and email, topic "support", message of 9 characters | Submit contact form | `#message-error` reads "Message must be at least 10 characters."; Name, Email and Message keep their values; Topic still shows "Support" (app.py:148, 170, 175-178). | REQ-CONTACT-02 |
| G-09 | Invalid email error text | Otherwise valid form; email `plainaddress` | Submit | `#email-error` reads "Enter a valid email address." (app.py:145-146). | REQ-CONTACT-02 |
| G-10 | Only the invalid field is flagged | Valid form except empty name | Submit | `#name-error` "Name is required." is present; no error element for email, topic or message; the summary alert "Please fix the errors below." is shown (app.py:141-142, 159, 173). | REQ-CONTACT-02 |
| G-11 | Search ignores case | An item with a unique name created through the API | Search the catalogue for the name in upper case | One row with the item (app.py:271, 275). ASSUMPTION: case-insensitive pending CAT-01 question 2. | REQ-CAT-01 |
| G-12 | Empty search lists all items | API total read first | Open `/catalogue` with no `q` | Row count equals the API `total`; count text "<n> result(s)" (app.py:275, 281). Use the API total with page size 100 only if total is 100 or less, otherwise compare the count text to `total`. | REQ-CAT-01 |
| G-13 | Search with no match | None | Search for a unique string that matches nothing | Zero rows and count text "0 result(s)" (app.py:281). | REQ-CAT-01 |
| G-14 | Whitespace-only item name rejected | Valid user token | POST `/api/items` with name of three spaces, price 1 | 422 with error `validation_error` (app.py:224, 244-245). | REQ-API-04 |
| G-15 | Name is trimmed on create | Valid user token | POST name `  padded  `, price 1 | 201 and the returned name is `padded` (app.py:249). ASSUMPTION pending API-04 question 2. | REQ-API-04 |
| G-16 | Non-string name rejected | Valid user token | POST name `123`, price 1 | 422 `validation_error` (app.py:224). | REQ-API-04 |
| G-17 | Missing price rejected | Valid user token | POST `{"name":"ok"}` | 422 `validation_error` (app.py:226-233). | REQ-API-04 |
| G-18 | Positive Infinity price rejected | Valid user token | POST raw body with price `Infinity` | 422 `validation_error` (app.py:229). | REQ-API-04 |
| G-19 | JSON array body rejected | Valid user token | POST `[1,2]` as JSON | 400 `invalid_json` (app.py:242-243). | REQ-API-04 |
| G-20 | Delete of unknown item | Valid user token | DELETE `/api/items/999999` | 404 `{"error":"not_found"}` (app.py:258-260). | REQ-API-06 |
| G-21 | Non-integer item id | None | GET `/api/items/abc` | Status 404 (route converter at app.py:217). Body format not asserted: the requirement does not define it. | REQ-API-06 |
| G-22 | OpenAPI lists methods | None | GET `/openapi.json` | `/api/items` has get and post; `/api/items/{id}` has get and delete; `/api/auth/token` has post; `/api/health` has get (app.py:290-293). | REQ-API-07 |
| G-23 | Token endpoint, unknown user | None | POST `/api/auth/token` with a user that does not exist | 401 `{"error":"invalid_credentials"}` and no token (app.py:196-198). | REQ-API-08 |
| G-24 | Token endpoint, empty or non-JSON body | None | POST `/api/auth/token` with a text body | 401 `invalid_credentials` (app.py:195-198). ASSUMPTION: 401, not 400, pending the API-08 question. | REQ-API-08 |
| G-25 | Locked and wrong-password API responses are the same | None | POST token for `locked_user` (correct password) and for `standard_user` (wrong password) | Identical status and body (app.py:197-198). ASSUMPTION pending API-08 question 3. | REQ-API-08 |
| G-26 | Axe scan of authenticated pages | Logged in as standard user, then as admin | Run the existing axe options on `/dashboard`; as admin also on `/admin` | No violations for the WCAG tags used (app.py:121-134). Expected from the requirement ("Pages have no ... violations"). | REQ-NFR-A11Y-01 |
| G-27 | Login error is announced | None | Submit the login form with a wrong password | An element with role alert is visible with "Invalid username or password." (app.py:109). | REQ-NFR-A11Y-01 |
| G-28 | Axe scan of the contact page in error state | None | Submit an empty contact form; run axe | No violations in the error state (app.py:158-180). | REQ-NFR-A11Y-01 |
| G-29 | Security headers on non-200 and authenticated responses | Logged in as standard user | Request `/dashboard` (redirect when anonymous), `/admin` (403) and `/api/items/999999` (404) | Each response has the four headers with the values asserted for `/` today (app.py:71-76, applied to every response). | REQ-NFR-SEC-01 |
| G-30 | Contact form echo is escaped | None | Submit name `"><img src=x>` with a 9-character message | No `img` element is added to the page; the Name field's value equals the typed text (app.py:175). | REQ-NFR-SEC-03 |
| G-31 | Catalogue search echo is escaped | None | Open `/catalogue?q="><img src=x>` | No injected `img` element; the search box value equals the typed text (app.py:279). | REQ-NFR-SEC-03 |
| G-32 | No horizontal scroll on other pages and widths | None | At 375, 768 and 1440 px, open `/login`, `/contact` and `/catalogue`; also `/dashboard` when logged in | `scrollWidth <= innerWidth` on each. Expected from the requirement text. At 375 px the navigation list stacks vertically (app.py:38). | REQ-NFR-RESP-01 |
| G-33 | Page-load budget on other pages | None | Load `/login` and `/contact`; read navigation timing | Load time below 2000 ms (the requirement's provisional budget). Not a request cap: that is not in the requirement. Blocked on the PERF-01 question (failure or observation). | REQ-NFR-PERF-01 |

Not proposed, with reasons:
- **REQ-CAT-02 (None):** no behaviour is defined, no client code in the app handles outages, so any expected result would be invented. Blocked on the CAT-02 questions. Until then the marker on the stub test should be treated as mock-mechanics evidence only.
- **REQ-NFR-SEC-05:** the gap (unscrubbed images) is a scope decision, not a missing test; blocked on question 3.
- **REQ-NFR-VIS-01:** extra baselines for `/contact` and `/catalogue` need the "key pages" answer and human review through `scripts/approve_visual.py` (CLAUDE.md); the skip-on-missing-baseline behaviour is a policy question.
- **Home card escaping (app.py:84):** the home page only shows the first three items, so a test would need to remove seed items; not proposed.
- **Dashboard username (app.py:126):** shown unescaped, but usernames come only from the fixed user table (app.py:18-22); recorded as an observation, no test.

### Open questions for the product owner (kit Prompt 1 wording)

The section 2 questions are the open questions. The ones that block the most proposals: HOME-01 ordering, AUTH-04 lock scope, AUTHZ-01 anonymous behaviour, API-04 trimming, API-08 malformed input, CAT-01 search semantics, CAT-02 meaning of "client", PERF-01 failure versus observation.

## 5. Kit section 3 checks applied to this document

| # | Check | Result | Basis |
|---|---|---|---|
| 1 | Hallucinated requirements | Pass, with ASSUMPTION flags | Every expected result cites a requirement or an app.py line. Rows that rest on current app behaviour only are marked ASSUMPTION (G-01, G-05, G-06, G-07, G-11, G-15, G-24, G-25). |
| 2 | Wrong assumptions | Pass with caveat | I did not run the app. Behaviours were read from source. The assumption that all REQ markers sit in `test-markers.tsv` relies on the orchestrator export, chromium only. |
| 3 | Missing negative cases | N/A | Review document; the proposals include negatives (G-03, G-05, G-14 to G-19, G-23 to G-25). |
| 4 | Missing boundaries | Partial | Existing boundaries judged in section 3; new boundary proposals are limited to what the app defines. Price decimals and name length with trimming are open questions, not tests. |
| 5 | Duplicated tests | One known overlap | G-04 repeats API-08 coverage on purpose (marked in the row); remove if the reviewer prefers. |
| 6 | Untestable steps | Pass | Steps use existing UI and API surfaces. G-12 notes the 100-item limit. |
| 7 | Vague expected results | Pass | Each row gives a status, text or element. G-21 deliberately asserts status only. |
| 8 | Coverage gaps | Applied | Every one of the 33 requirements has a rating. Gaps for 17 requirements are listed; 3 (CAT-02, SEC-05, VIS-01) have no proposed test and the reasons are stated. |
| 9 | Invented facts | Applied | Messages, field names, endpoints, status codes and numbers were compared with app.py (read in this session) and with the test files. Line numbers were checked against the file view. |
| 10 | Incorrect numbers | Applied | 740, 559, 181, 86 and per-file counts were derived from `test-markers.tsv` row ranges (211+199+76+42+17+14 = 559; 559+181 = 740; SEC-05 = 3+3+14+8+58 = 86) and agree with `coverage-report-8c9a31e.md`. Not re-collected by running pytest. |
| 11 | Regional context | N/A | Price shown with pound sign per app.py:84; no regional data produced. |
| 12 | Security and privacy of the prompt | Pass | Only repository files and the orchestrator's marker export were used; no secrets or personal data. |
| 13 | Safe test data | Pass | Proposals use fixture-created items, `locked_user`, `standard_user` and strings such as `padded`; no real personal data. |
| 14 | Code quality | N/A | No code written. |
| 15 | Ownership and sign-off | Pending | Needs an independent human review; the independent reviewer applies all 15 checks. |

## 6. Prompt 3 (Gherkin): skipped

Not used. The requirements are one-line statements with no acceptance criteria, and 33 of 33 have open questions (section 2). Writing Given/When/Then would force invented preconditions and outcomes, the failure the kit warns about. It becomes useful once the product owner answers the questions and acceptance criteria exist. The proposed gap tests in section 4 stand in for scenarios in the meantime.

## 7. Files and edits

- New: `docs/requirements-review.md` (this file).
- `docs/requirements.json` and `docs/coverage-matrix.md` were **not** changed. The matrix is stated as historical in its own header; I found no factual error provable from the code that needed a fix. The REQ-CAT-02 count (3 "covered") is misleading but is a rating issue, recorded here instead.
