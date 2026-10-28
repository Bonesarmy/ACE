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
