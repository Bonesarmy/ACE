# Security Policy

ACE (`agentic-playwright-qa`) is a test framework that handles credentials, session tokens and test evidence (traces, screenshots, reports). Reports about weaknesses in how it does that are very welcome.

## Supported versions

ACE is pre-1.0. Only the latest code on `main` gets security fixes.

| Version | Supported |
|---|---|
| `main` (0.1.x) | Yes |
| Older commits, forks | No |

## Reporting a vulnerability

**Please do not open a public issue, pull request or discussion for a security problem.**

Report it privately through GitHub:

1. Go to the repository's **Security** tab.
2. Click **Report a vulnerability**.
3. Fill in the advisory form.

Please include, as far as you can:

- what the issue is and which file, fixture, script or workflow it affects;
- steps to reproduce (a minimal test or command line is ideal);
- the impact: what an attacker could read, change or run;
- the versions involved (Python, Playwright, OS, CI runner) and whether xdist (`-n`) was used;
- any suggested fix.

Use dummy credentials in your report. Never send real secrets, tokens or unredacted evidence from a real system.

## What to expect

ACE is maintained by one person, so these are targets, not guarantees:

- **Acknowledgement:** within 5 working days.
- **Initial assessment:** within 10 working days, telling you whether the report is accepted and how severe it is.
- **Fix:** depends on severity and complexity. You will get progress updates at least every 14 days until it is resolved.
- **Disclosure:** coordinated with you. Once a fix is on `main`, a GitHub Security Advisory is published, crediting you unless you would rather stay anonymous.

If a report is declined, you will be told why.

## Scope

**In scope**

- Secret leakage through any artifact ACE produces: terminal output, JUnit, pytest-html, Allure results, `test-results/results.json`, Playwright traces, screenshots or console logs. That includes bypasses of `framework/utils/redact.py` and cases where `test-results/scrub-complete.json` is written although an artifact still holds an unmasked secret.
- Credential handling in `framework/config` (for example a password showing up in `repr(Settings)` or in logs).
- The GitHub Actions workflows in `.github/workflows/`: script injection, unsafe `pull_request_target` use, over-broad token permissions, secrets exposed to forks or uploaded in artifacts.
- The scripts in `scripts/` and the agent task tooling in `agents/`: path traversal, command injection, unsafe deserialisation.
- Dependency vulnerabilities that can actually be exploited through ACE as used.

**Out of scope**

- The bundled `demo_app/`. It is a local fixture for running the suites when no `BASE_URL` is set and must never be deployed or exposed to a network. Weaknesses in it are only in scope if they let a test run leak secrets or compromise the machine running the tests.
- Findings in the system under test (your own `BASE_URL` application). Report those to that application's owners.
- Limits that are already documented in the README's secret-masking section, such as untested xdist `--dist` modes or remote workers, or the absence of the scrub-complete marker after a `SIGKILL`. Reports that show real leakage in those areas are still welcome.
- Problems that need an already compromised machine, CI runner or GitHub account.
- Missing best-practice hardening with no demonstrable impact.

## Using ACE safely

- Keep credentials in environment variables or CI secrets, never in the repository. `.env.example` lists the variables; don't commit a real `.env`.
- In CI, upload test artifacts only when `test-results/scrub-complete.json` exists. Its absence means the artifacts may hold unmasked secrets.
- Point ACE at test or staging environments with dedicated test accounts, not production users.
- Keep dependencies pinned (`requirements.lock`) and update them regularly.

## Safe harbour

Good-faith research that follows this policy, avoids privacy violations and data destruction, and gives a reasonable time to fix before disclosure will not be pursued or reported. Test only against your own copy of ACE and systems you are authorised to test.
