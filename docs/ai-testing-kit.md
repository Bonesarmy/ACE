**The Trustworthy AI Testing Kit**

**Claude Edition**

Copy-paste prompts, a review checklist and an evidence template for QA engineers who use Claude and other LLMs — and need to show their work can be trusted.

***AI drafts. You verify.***

By Craig Brown · QA/Test Engineer · UK

Version 1.0 (DRAFT) · \[MONTH YEAR\]

# What's inside

1\. How to use this kit

2\. The prompt library (38 prompts in 10 sections)

3\. AI Output Review Checklist (15 checks)

4\. Evidence Template

5\. Worked examples

6\. Never paste confidential data: the short rules

7\. Licence and disclaimer

**Prompt library sections**

- 2.1 Test case generation from requirements and user stories (4 prompts)

- 2.2 Edge cases and negative testing (4 prompts)

- 2.3 Bug report writing (4 prompts)

- 2.4 Risk analysis and test strategy (4 prompts)

- 2.5 Exploratory testing charters (4 prompts)

- 2.6 Test data generation (4 prompts)

- 2.7 Automation help (Playwright / Cypress) (4 prompts)

- 2.8 Regression test selection (3 prompts)

- 2.9 Accessibility checks (WCAG 2.2) (4 prompts)

- 2.10 Release sign-off summaries (3 prompts)

# 1. How to use this kit

Claude is genuinely useful for testing work. It is quick at turning a user story into a first set of test cases, good at suggesting edge cases you might not have thought of, and tireless at tidying up a bug report. It is also capable of inventing requirements, assuming behaviour that doesn't exist, and producing tests that look thorough but check nothing important.

This kit exists for the gap between those two facts. It gives you prompts that produce better first drafts, a checklist for reviewing what comes back, and a simple way to record how you verified it — so that when a manager, auditor or client asks “how do we know this is right?”, you have an answer.

## The principle: AI drafts, you verify

- **The AI is a drafting assistant, not an oracle.** Treat every output as a junior colleague's first attempt: often useful, never signed off without review.

- **You own the result.** If a test case is wrong or a risk is missed, “the AI wrote it” is not a defence. Your name goes on the work.

- **Verification is the job.** The time you save drafting should be partly reinvested in checking. A prompt that saves 40 minutes and a review that takes 10 is still a good trade.

- **Evidence beats assurance.** Recording what you changed and how you checked it turns “trust me” into something reviewable.

## A simple workflow

1.  **Prepare.** Remove or replace anything confidential (see Section 6). Gather the requirement, story or context you want to work from.

2.  **Prompt.** Pick a prompt from Section 2, fill in the \[PLACEHOLDERS\], and paste it into Claude.

3.  **Review.** Read the ‘What to check’ note for that prompt, then run the output through the AI Output Review Checklist (Section 3).

4.  **Correct.** Edit, delete or add. Ask follow-up questions where the output is vague. Re-prompt if it has gone badly wrong rather than patching endlessly.

5.  **Record.** Fill in a row of the Evidence Template (Section 4) for anything that matters: test plans, sign-off summaries, anything going to stakeholders.

## Tips for better results

- Placeholders are in \[SQUARE BRACKETS\]. Replace all of them; leaving one in is a common cause of vague output.

- Give the AI the actual acceptance criteria, not your summary of them. Summaries lose the detail that tests depend on.

- Tell it what it doesn't know. Most prompts include an instruction to list assumptions and open questions — keep that line in.

- Ask for tables when you want to review quickly. Ask for prose when you want reasoning you can challenge.

- Work in one conversation per task, so earlier context doesn't leak into unrelated work.

- These prompts were written with Claude in mind but work with most capable LLMs. Adjust wording to suit your tool and your team's conventions.

# 2. The prompt library

Each prompt has a title, the text to copy, and a one-line note on what to check before you use the output. Replace every \[PLACEHOLDER\] before sending.

## 2.1 Test case generation from requirements and user stories

### Prompt 1: Test cases from a user story

```text
You are helping a QA engineer write test cases. Here is a user story and its acceptance criteria:

[PASTE USER STORY AND ACCEPTANCE CRITERIA]

Write test cases that cover every acceptance criterion. Use a table with columns: ID, Title, Preconditions, Steps, Expected Result, Acceptance Criterion Covered.

Only test behaviour stated in the story. If something is unclear or missing, do not invent it — list it separately under "Open questions for the product owner".
```

> **✔ What to check:** Every test maps to a real acceptance criterion, and nothing in the Expected Result column has been invented.


### Prompt 2: Requirements traceability check

```text
Below are a set of requirements and a set of existing test cases.

Requirements:

[PASTE REQUIREMENTS WITH IDs]

Test cases:

[PASTE TEST CASES WITH IDs]

Produce a traceability table: Requirement ID, Covered by (test IDs), Coverage (Full / Partial / None), Notes. Then list any test cases that do not trace to a requirement. Do not assume coverage where a test only loosely relates.
```

> **✔ What to check:** Spot-check three ‘Full’ ratings yourself; the AI tends to be generous about coverage.


### Prompt 3: Gherkin scenarios from acceptance criteria

```text
Convert these acceptance criteria into Gherkin (Given/When/Then) scenarios for [FEATURE NAME]:

[PASTE ACCEPTANCE CRITERIA]

Rules: one behaviour per scenario; use Scenario Outline with Examples where only data changes; keep steps declarative (what, not how — no CSS selectors or button colours). Our domain terms are: [LIST KEY TERMS]. Flag any criterion that cannot be expressed as an observable outcome.
```

> **✔ What to check:** Steps use your team's domain language and each Then is something you can actually observe.


### Prompt 4: Ambiguity review before testing

```text
Act as a sceptical tester reviewing this requirement before any tests are written:

[PASTE REQUIREMENT OR STORY]

List every ambiguity, missing detail, contradiction or untestable phrase (e.g. "fast", "user-friendly", "where appropriate"). For each, explain why it matters for testing and suggest a precise question to ask the product owner. Do not propose answers.
```

> **✔ What to check:** Questions are specific enough to get a yes/no or a number back, not more vague wording.


## 2.2 Edge cases and negative testing

### Prompt 5: Boundary value analysis

```text
For the field or rule below, apply boundary value analysis and equivalence partitioning.

Field/rule: [e.g. "Quantity must be a whole number from 1 to 99"]

Data type and format: [TYPE/FORMAT]

Known constraints: [ANY OTHER CONSTRAINTS]

Produce a table: Partition, Representative Value, Boundary (Yes/No), Expected Result. Include values just below, on and just above each boundary. State any assumption you make about how the system rounds, trims or validates.
```

> **✔ What to check:** Boundaries match the real rule (inclusive vs exclusive) — this is where the AI most often slips by one.


### Prompt 6: Negative test ideas for a feature

```text
Here is a feature description:

[PASTE FEATURE DESCRIPTION]

List negative test ideas — ways a user, integration or environment could cause it to fail. Group them under: invalid input, wrong sequence of actions, permissions and roles, interruptions (network loss, timeout, refresh, back button), concurrency, and data state (empty, very large, duplicated). For each, give the expected safe behaviour, marking clearly where that behaviour is not defined in the description.
```

> **✔ What to check:** Expected behaviours marked ‘not defined’ go to the product owner, not straight into tests.


### Prompt 7: Input validation attack list

```text
Generate a list of test inputs for the field [FIELD NAME], which accepts [DESCRIBE EXPECTED INPUT].

Include: empty and whitespace-only values, maximum length and length+1, leading/trailing spaces, Unicode and emoji, right-to-left text, accented names (e.g. Siobhán, Zoë), apostrophes and hyphens (e.g. O'Neill, Smith-Jones), HTML and script-like strings, SQL-like strings, and very long strings. Present as a table: Input, Category, Why it is interesting. Do not include anything that would be harmful outside a test environment.
```

> **✔ What to check:** Remove any inputs your test environment or policy doesn't allow, and confirm the max length from the actual spec.


### Prompt 8: State and timing edge cases

```text
The feature below has these states: [LIST STATES, e.g. Draft, Submitted, Approved, Rejected].

Allowed transitions: [LIST TRANSITIONS]

[PASTE BRIEF FEATURE DESCRIPTION]

Identify edge cases around state changes and timing: invalid transitions, two users acting at once, session expiry mid-action, actions at midnight/month-end/BST changes, and retries after failure. For each, say what should happen if it is defined, or "undefined — needs decision".
```

> **✔ What to check:** Each invalid transition really is invalid per the state model you supplied, not one the AI assumed.


## 2.3 Bug report writing

### Prompt 9: Turn rough notes into a bug report

```text
Turn my rough notes into a clear bug report.

Notes: [PASTE YOUR NOTES]

Environment: [BUILD/VERSION, BROWSER/DEVICE, ENVIRONMENT NAME]

Use this structure: Title (under 80 characters, describes the symptom), Summary, Steps to Reproduce (numbered), Expected Result, Actual Result, Frequency, Environment, Attachments needed. Do not add steps, error messages or details that are not in my notes — if something is missing, write [MISSING: what is needed].
```

> **✔ What to check:** No invented error messages or extra steps have crept in; every [MISSING] gap is filled from your own evidence.


### Prompt 10: Severity and priority suggestion

```text
Here is a bug report:

[PASTE BUG REPORT]

Our severity scale is: [PASTE YOUR SCALE, e.g. S1 Critical – S4 Cosmetic, with definitions].

Suggest a severity using only our scale, with a two-sentence justification. Then list what extra information would change your suggestion (e.g. number of users affected, workaround available). Do not suggest a priority — that is a business decision.
```

> **✔ What to check:** The justification matches your team's definitions, and you've checked real user impact yourself.


### Prompt 11: Rewrite a bug report for clarity

```text
Rewrite this bug report so a developer unfamiliar with the feature can reproduce it first time. Keep all facts exactly as given; improve structure, wording and order only. Use British English. Highlight in a separate list anything that is ambiguous or that a developer is likely to ask about.

[PASTE BUG REPORT]
```

> **✔ What to check:** Compare against the original line by line — no fact has been changed, softened or dropped.


### Prompt 12: Duplicate bug check

```text
Here is a new bug report and a list of existing open bugs (ID and title/summary).

New bug:

[PASTE NEW BUG]

Existing bugs:

[PASTE LIST]

Identify any existing bugs that may be the same issue or the same root cause. For each, explain the similarity and the differences. Rate likelihood as High / Medium / Low. Do not merge or close anything — just advise.
```

> **✔ What to check:** Open each ‘High’ match and compare the steps yourself before linking or closing anything.


## 2.4 Risk analysis and test strategy

### Prompt 13: Product risk analysis

```text
Help me run a product risk analysis for [FEATURE/RELEASE NAME].

Context: [WHAT IS CHANGING, WHO USES IT, KEY INTEGRATIONS]

Known constraints: [DEADLINES, ENVIRONMENTS, TEAM SIZE]

List risks in a table: Risk, Likelihood (H/M/L), Impact (H/M/L), Why, Suggested test approach. Cover functional, data, integration, performance, security, accessibility and usability risks. Mark any likelihood or impact rating that is a guess because you lack information.
```

> **✔ What to check:** Ratings reflect what you know about your system and users — re-rate anything marked as a guess.


### Prompt 14: Draft a one-page test strategy

```text
Draft a concise one-page test strategy for [PROJECT/FEATURE].

Context: [PASTE SUMMARY: scope, tech stack, team, timeline, environments]

Sections: Scope (in/out), Test levels and types, Approach to automation, Environments and data, Entry and exit criteria, Risks and mitigations, Reporting. Keep it practical — no generic filler. Where you need information I haven't given, insert [TO CONFIRM: ...] rather than assuming.
```

> **✔ What to check:** Strip out boilerplate that doesn't apply, and make sure exit criteria are measurable.


### Prompt 15: Risk-based prioritisation of tests

```text
Here is a list of test cases and a list of identified risks.

Tests: [PASTE TEST IDs AND TITLES]

Risks: [PASTE RISKS WITH RATINGS]

Rank the tests in priority order for execution, given we have [TIME AVAILABLE]. For each, state which risk it mitigates. Identify any high risk with no covering test.
```

> **✔ What to check:** Uncovered high risks are real gaps — treat them as actions, not footnotes.


### Prompt 16: Challenge my test approach

```text
Here is my planned test approach for [FEATURE]:

[PASTE YOUR APPROACH]

Act as an experienced test lead reviewing it. Identify blind spots, over-testing, missing test types, and risky assumptions. Be direct and specific. Rank your points by importance and keep to the ten most important.
```

> **✔ What to check:** Decide which challenges are valid for your context; the AI doesn't know your constraints or history.


## 2.5 Exploratory testing charters

### Prompt 17: Generate exploratory charters

```text
Write exploratory testing charters for [FEATURE/AREA] using the format:

"Explore [target] with [resources/techniques] to discover [information]."

Context: [BRIEF DESCRIPTION, RECENT CHANGES, KNOWN PROBLEM AREAS]

Produce 6–8 charters, each with a suggested timebox (e.g. 45 or 90 minutes), and 3 test ideas to get started. Focus on areas where scripted tests are weak.
```

> **✔ What to check:** Charters target genuine risk areas for this release, not generic ones you'd write for any app.


### Prompt 18: Persona-based exploration

```text
Create 4 user personas relevant to [PRODUCT/FEATURE] — include at least one who uses assistive technology and one who is not confident with technology. For each persona, write one exploratory charter and list 5 behaviours they might show that could reveal problems (e.g. double-clicking, abandoning halfway, using keyboard only).

Product context: [BRIEF CONTEXT]
```

> **✔ What to check:** Personas reflect your real user base and avoid stereotypes.


### Prompt 19: Session notes to summary

```text
Here are my raw notes from an exploratory testing session:

Charter: [CHARTER]

Duration: [TIME]

Notes: [PASTE NOTES]

Summarise into: What was covered, Bugs found (with references), Questions/issues raised, Areas not covered, Suggested follow-up charters. Only use information in my notes.
```

> **✔ What to check:** Coverage claims match what you actually did; nothing has been upgraded from ‘looked at’ to ‘tested’.


### Prompt 20: Heuristic prompts for a screen

```text
Here is a description of a screen or page: [DESCRIBE SCREEN, FIELDS, ACTIONS]

Using common testing heuristics (e.g. CRUD, boundaries, interruptions, configurations, data types, consistency with similar screens), list specific test ideas for this screen. Group by heuristic and keep each idea to one line.
```

> **✔ What to check:** Ideas are specific to this screen and actually executable in your environment.


## 2.6 Test data generation

### Prompt 21: Synthetic test data set

```text
Generate [NUMBER] rows of synthetic test data as CSV with columns: [LIST COLUMNS AND FORMATS].

Rules: [e.g. UK postcodes in valid format, dates between X and Y, 10% of rows with missing optional fields]

Use obviously fictional names and the reserved/test ranges where they exist (e.g. example.com emails, Ofcom drama-range phone numbers such as 07700 900xxx). Do not generate anything resembling a real person's data.
```

> **✔ What to check:** Formats are valid for your system's validation, and nothing looks like a real person or account.


### Prompt 22: Data for each equivalence class

```text
For the following data rules, create a test data table with one row per equivalence class (valid and invalid), plus boundary values:

[PASTE DATA RULES, e.g. age 18–65, account type Basic/Premium, UK address required]

Columns: Row ID, Purpose, [FIELD COLUMNS], Expected Outcome.
```

> **✔ What to check:** Each row tests one thing; rows that change several variables at once hide which one caused a failure.


### Prompt 23: Realistic but fake UK data

```text
Create [NUMBER] fictional UK customer records for testing with: full name, date of birth, address with a correctly formatted postcode, email (use example.com or example.co.uk), and phone number (Ofcom drama ranges only). Include realistic variety: double-barrelled surnames, apostrophes, Welsh and Scottish place names, flats ("Flat 2, 14 ..."), and some long address lines. Return as a JSON array.
```

> **✔ What to check:** Run a sample through your system's validators — ‘correctly formatted’ isn't always what your system accepts.


### Prompt 24: SQL to seed test data

```text
Write [DATABASE, e.g. PostgreSQL] INSERT statements to seed test data for these tables:

[PASTE TABLE DEFINITIONS — anonymised, structure only]

Scenario needed: [e.g. one customer with three orders, one cancelled, one with a refund]

Respect foreign keys and constraints. Wrap in a transaction. Add a comment explaining each record's purpose.
```

> **✔ What to check:** Run it against a disposable test database only, and check constraints and IDs match your actual schema.


## 2.7 Automation help (Playwright / Cypress)

### Prompt 25: Manual test case to Playwright test

```text
Convert this manual test case into a Playwright test in [TypeScript/JavaScript].

[PASTE TEST CASE]

Conventions: use the Page Object pattern with [EXISTING PAGE OBJECT NAMES, if any]; prefer getByRole, getByLabel and getByTestId over CSS selectors; use web-first assertions (expect(...).toBeVisible() etc.); no fixed waits (no waitForTimeout). If you need a selector you don't know, use a clearly marked placeholder like 'TODO_SELECTOR'.
```

> **✔ What to check:** Every TODO_SELECTOR is replaced from the real DOM, and the test fails when the feature is broken.


### Prompt 26: Cypress test with intercepts

```text
Write a Cypress test for this scenario: [DESCRIBE SCENARIO].

Use cy.intercept to [stub/spy on] the API call [METHOD + ENDPOINT], returning [DESCRIBE RESPONSE OR FIXTURE]. Use data-cy attributes for selectors. Assert on both the UI result and the request payload. Avoid cy.wait with fixed times; wait on the aliased request instead.
```

> **✔ What to check:** Stubbed responses match the real API contract — a wrong stub gives you a passing test of nothing.


### Prompt 27: Diagnose a flaky test

```text
This [Playwright/Cypress] test is flaky — it fails roughly [X] in [Y] runs.

Test code:

[PASTE TEST CODE]

Failure output:

[PASTE ERROR/TRACE — remove any secrets or internal URLs]

List the most likely causes in order of probability, explain how to confirm each, and suggest a fix. Do not suggest adding retries or fixed waits as the primary fix.
```

> **✔ What to check:** Confirm the cause with evidence (trace, repeated runs) before applying any fix.


### Prompt 28: Review my automation code

```text
Review this test automation code as a senior SDET:

[PASTE CODE]

Check for: brittle selectors, missing or weak assertions, hidden dependencies between tests, hard-coded data or credentials, poor naming, duplication, and anything that would make failures hard to diagnose. Give specific line-level suggestions, most important first.
```

> **✔ What to check:** Apply suggestions one at a time and re-run; check the tests still fail for the right reasons.


## 2.8 Regression test selection

### Prompt 29: Select regression tests for a change

```text
We are releasing this change:

[PASTE CHANGE SUMMARY / RELEASE NOTES / LIST OF CHANGED AREAS]

Here is our regression suite (ID, title, area):

[PASTE SUITE LIST]

Recommend which tests to run, grouped into: Must run (directly affected), Should run (indirectly affected or shared components), Can skip (unrelated). Give a one-line reason for each "Must" and "Should". State assumptions about dependencies between areas.
```

> **✔ What to check:** Dependency assumptions match your actual architecture; ask a developer if unsure.


### Prompt 30: Impact analysis from a code diff summary

```text
Here is a summary of files/modules changed in this release (no proprietary code, names only):

[PASTE CHANGED MODULE NAMES AND BRIEF DESCRIPTION]

Describe which user-facing features are likely affected and which regression areas to focus on. Rate each area's risk as H/M/L and explain why. Clearly separate what you can infer from what you are guessing.
```

> **✔ What to check:** Validate the guessed impacts with the developer who made the change.


### Prompt 31: Trim a bloated regression suite

```text
Here is our regression suite (ID, title, steps summary, last failure date if known):

[PASTE SUITE]

Identify: duplicate or overlapping tests, tests that could be merged, tests better suited to automation at a lower level (unit/API), and tests that may be obsolete. Present as a table with your recommendation and reason. Do not recommend deleting anything that covers a unique risk.
```

> **✔ What to check:** Never retire a test on the AI's say-so alone — confirm with the owners of that area.


## 2.9 Accessibility checks (WCAG 2.2)

### Prompt 32: WCAG 2.2 checklist for a component

```text
Create a WCAG 2.2 AA manual test checklist for this component: [e.g. date picker, modal dialog, multi-step form].

Component description: [DESCRIBE BEHAVIOUR AND CONTENT]

For each check, give: the success criterion number and name, what to test, how to test it (keyboard, screen reader, zoom, etc.), and pass/fail criteria. Include the criteria new in 2.2 where relevant (e.g. 2.4.11 Focus Not Obscured (Minimum), 2.5.7 Dragging Movements, 2.5.8 Target Size (Minimum), 3.3.7 Redundant Entry, 3.3.8 Accessible Authentication (Minimum)).
```

> **✔ What to check:** Check every criterion number and name against the official W3C WCAG 2.2 text — the AI can mislabel them.


### Prompt 33: Keyboard and screen reader test script

```text
Write a step-by-step manual test script to check [PAGE/FEATURE] with keyboard only and with [NVDA/JAWS/VoiceOver] on [BROWSER].

Page content and controls: [DESCRIBE]

Cover: tab order, visible focus, focus traps and escape, skip links, announced names/roles/states, error messages, and dynamic content updates. For each step state what the tester should hear or see if it passes.
```

> **✔ What to check:** Exact screen reader announcements vary by reader and browser — treat them as a guide, not an oracle.


### Prompt 34: Review HTML for accessibility issues

```text
Review this HTML snippet for likely accessibility issues against WCAG 2.2 AA:

[PASTE HTML — remove any real content or data]

For each issue: describe it, cite the relevant success criterion, rate impact (High/Medium/Low), and suggest a fix. Note anything that can only be confirmed by testing in a browser with assistive technology.
```

> **✔ What to check:** Confirm issues in a real browser; static review misses context and can raise false alarms.


### Prompt 35: Write an accessibility bug report

```text
Write an accessibility bug report from these notes:

[PASTE NOTES: what you did, what assistive tech, what happened]

Include: Title, WCAG 2.2 success criterion affected, User impact (who is affected and how), Steps to reproduce (including assistive technology and browser versions), Expected vs actual, Suggested fix. Keep facts exactly as in my notes.
```

> **✔ What to check:** The user impact statement is accurate and not exaggerated or understated.


## 2.10 Release sign-off summaries

### Prompt 36: Test summary report

```text
Write a test summary report for [RELEASE NAME/VERSION] for [AUDIENCE, e.g. product owner and delivery manager].

Data:

- Scope tested: [SUMMARY]

- Tests run/passed/failed/blocked: [NUMBERS]

- Open defects by severity: [LIST]

- Known risks and untested areas: [LIST]

- Environment and dates: [DETAILS]

Structure: Summary (3 sentences), Results, Open issues, Risks and untested areas, Recommendation [GO / GO WITH CONDITIONS / NO GO — I will decide; draft wording for: OPTION]. Use only the numbers given.
```

> **✔ What to check:** Every number matches your test management tool exactly; the recommendation is yours, not the AI's.


### Prompt 37: Plain-English summary for non-technical stakeholders

```text
Rewrite this technical test summary for a non-technical audience (e.g. business owner, client). Keep it under 200 words, avoid jargon, and make the risks and their business impact clear. Do not soften or remove any risk or open defect.

[PASTE TECHNICAL SUMMARY]
```

> **✔ What to check:** Nothing has been softened — compare the risk list against the original.


### Prompt 38: Known issues for release notes

```text
Turn these open defects into a 'Known issues' section for customer-facing release notes. For each: a plain description of the symptom, who is affected, and any workaround. Do not include internal IDs, component names, or anything implying blame.

[PASTE DEFECT LIST — titles, impact, workarounds]
```

> **✔ What to check:** Workarounds have been tried and actually work; wording is approved by whoever owns release comms.


# 3. AI Output Review Checklist

Run through this list before you use, share or sign off any AI-generated testing output. Not every check applies to every output; tick, cross or mark N/A. Print it, or copy it into your test management tool.

| **\#** | **Check**                               | **What to look for**                                                                                                                             | **✓ / ✗ / N/A** |
|--------|-----------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------|-----------------|
| **1**  | Hallucinated requirements               | Does the output test or describe behaviour that isn't in the source requirement? Trace every expected result back to something real.             |                 |
| **2**  | Wrong assumptions                       | Has it assumed things about the system, users, data or environment? Look for confident statements you didn't give it.                            |                 |
| **3**  | Missing negative cases                  | Is it all happy path? Check for invalid input, error handling, permissions and interruptions.                                                    |                 |
| **4**  | Missing boundaries                      | Are limits tested on, just below and just above? Are inclusive/exclusive rules correct?                                                          |                 |
| **5**  | Duplicated tests                        | Are several tests checking the same thing with different wording? Merge or remove them.                                                          |                 |
| **6**  | Untestable steps                        | Can each step actually be performed, and each expected result actually be observed? Watch for “verify the system works correctly”.               |                 |
| **7**  | Vague expected results                  | Is every expected result specific — a message, a value, a state — rather than “should be handled appropriately”?                                 |                 |
| **8**  | Coverage gaps                           | Is every acceptance criterion, risk or requirement covered by at least one test? Use a traceability check (Prompt 2).                            |                 |
| **9**  | Invented facts and details              | Has it made up error messages, field names, API endpoints, version numbers or standards references? Check them against the source.               |                 |
| **10** | Incorrect numbers                       | Do counts, totals, percentages and dates match your source data exactly?                                                                         |                 |
| **11** | Wrong domain or regional context        | Does it fit UK conventions where relevant — date formats, postcodes, currency, VAT, legislation — and your domain's terminology?                 |                 |
| **12** | Security and privacy of what you pasted | Did the prompt contain anything confidential, personal or proprietary? If so, stop and follow your organisation's incident or reporting process. |                 |
| **13** | Safe test data                          | Is generated data clearly fictional, with no real names, emails, card numbers or account details?                                                |                 |
| **14** | Code quality (automation outputs)       | Does the code run? Does it fail when the feature is broken? No hard-coded secrets, fixed waits or invented selectors left in?                    |                 |
| **15** | Ownership and sign-off                  | Have you, a human, reviewed the whole output — not skimmed — and would you put your name to it?                                                  |                 |

*Tip: if an output fails three or more checks, it is usually quicker to improve the prompt (add context, constraints or examples) and regenerate than to fix it by hand.*

# 4. Evidence Template

Use this to record how AI-assisted work was verified. It is designed to be shown to a test lead, manager, auditor or client. Keep one log per project or release; one row per significant task. Short entries are fine — the point is that a reviewer can follow what happened.

## Log details

| **Field**                                | **Entry**                                   |
|------------------------------------------|---------------------------------------------|
| Project / release                        |                                             |
| Tester                                   |                                             |
| AI tool and version                      | e.g. Claude \[MODEL/PLAN\]                  |
| Organisation's AI usage policy followed? | Yes / No / N/A — reference: \[POLICY NAME\] |
| Date range                               |                                             |

## Verification record

| **Field**                   | **What to record**                                            | **Example**                                                                                                                   |
|-----------------------------|---------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------|
| **Task**                    | What you were trying to do.                                   | Generate test cases for STORY-142 (password reset).                                                                           |
| **Prompt used**             | Kit prompt number or the prompt text; note any changes.       | Prompt 1, plus our test case template.                                                                                        |
| **Data shared**             | What went into the prompt, and confirmation it was sanitised. | Story text only; no customer data, internal URLs or code.                                                                     |
| **AI output**               | Summary or link to the raw output (keep the original).        | 14 test cases. Raw output saved at \[LINK\].                                                                                  |
| **What the tester changed** | What you removed, corrected or added, and why.                | Removed 2 tests for an SMS reset that isn't in scope. Fixed link expiry from 24h to 30 min (per AC3). Added 3 negative cases. |
| **Verification steps**      | How you checked the output was correct.                       | Traced every test to an AC; reviewed with the PO; ran 5 tests on the staging build.                                           |
| **Outcome**                 | Final result and where it lives.                              | 15 approved tests in the test management tool, suite PR-RESET-v1.                                                             |
| **Reviewer / date**         | Who else checked it, if anyone.                               | \[NAME\], test lead, \[DATE\].                                                                                                |

## Running log (one row per task)

| **Date** | **Task** | **Prompt** | **AI output (summary/link)** | **Tester changes** | **Verification** | **Outcome** |
|----------|----------|------------|------------------------------|--------------------|------------------|-------------|
|          |          |            |                              |                    |                  |             |
|          |          |            |                              |                    |                  |             |
|          |          |            |                              |                    |                  |             |
|          |          |            |                              |                    |                  |             |
|          |          |            |                              |                    |                  |             |
|          |          |            |                              |                    |                  |             |
|          |          |            |                              |                    |                  |             |
|          |          |            |                              |                    |                  |             |
|          |          |            |                              |                    |                  |             |
|          |          |            |                              |                    |                  |             |
|          |          |            |                              |                    |                  |             |
|          |          |            |                              |                    |                  |             |

# 5. Worked examples

Two short examples showing what realistic AI mistakes look like and how a tester catches them. Both are fictional.

## Example 1: Test cases from a user story

**The prompt (Prompt 1, filled in)**

```text
You are helping a QA engineer write test cases. Here is a user story and its acceptance criteria:

As a registered customer, I want to reset my password by email so that I can regain access to my account.

AC1: The 'Forgot password' link is shown on the sign-in page.

AC2: Entering a registered email sends a reset link to that address.

AC3: The reset link expires after 30 minutes.

AC4: The new password must be at least 12 characters.

AC5: The same confirmation message is shown whether or not the email is registered.

Write test cases that cover every acceptance criterion... [rest of Prompt 1]
```


**Extract of the AI output (flawed)**

| **ID**   | **Title**                           | **Expected result**                                                        | **AC** |
|----------|-------------------------------------|----------------------------------------------------------------------------|--------|
| **TC01** | Reset link sent to registered email | Reset email received within 60 seconds.                                    | AC2    |
| **TC02** | Reset link expires                  | Link shows 'expired' after 24 hours.                                       | AC3    |
| **TC03** | Password strength                   | Password under 12 characters, or without a number and symbol, is rejected. | AC4    |
| **TC04** | Unregistered email                  | Error 'No account found with that email' is shown.                         | AC5    |
| **TC05** | Reset via SMS                       | Customer receives a code by SMS.                                           | AC2    |
| **TC06** | Reset link sent to correct address  | Email arrives in the customer's inbox.                                     | AC2    |

**The tester's review and corrections**

| **Problem**                                                                                          | **Checklist item**                     | **Correction**                                                                                                            |
|------------------------------------------------------------------------------------------------------|----------------------------------------|---------------------------------------------------------------------------------------------------------------------------|
| **TC01 adds a 60-second timing that isn't in the story.**                                            | Hallucinated requirement               | Removed the timing. Raised a question with the PO: is there a delivery target?                                            |
| **TC02 uses 24 hours; AC3 says 30 minutes.**                                                         | Incorrect numbers                      | Changed to: link works at 29 minutes; shows expired at 31 minutes (boundary test).                                        |
| **TC03 invents number and symbol rules.**                                                            | Wrong assumption                       | Limited to length only: 11 characters rejected, 12 accepted.                                                              |
| **TC04 contradicts AC5. It would also reveal whether an account exists, which is a security issue.** | Hallucinated requirement / security    | Rewritten: unregistered email shows the same confirmation message as a registered one, and no email is sent.              |
| **TC05 tests SMS, which is out of scope.**                                                           | Hallucinated requirement               | Deleted.                                                                                                                  |
| **TC06 duplicates TC01.**                                                                            | Duplicated tests                       | Merged into TC01.                                                                                                         |
| **No negative cases: used link, invalid token, AC1 not covered at all.**                             | Missing negative cases / coverage gaps | Added: link can't be used twice; tampered token is rejected; 'Forgot password' link is visible on the sign-in page (AC1). |

*Result: 6 AI tests became 8 verified tests. Every one now traces to an AC, and one security-relevant error was caught before it reached the test suite. Recorded in the Evidence Template.*

## Example 2: Release sign-off summary

**The prompt (Prompt 36, filled in)**

```text
Write a test summary report for Release 4.2 for the product owner and delivery manager.

Data:

- Scope tested: new checkout flow, saved cards, order history

- Tests run/passed/failed/blocked: 212 / 198 / 9 / 5

- Open defects by severity: S2 x1 (saved card not shown after app restart, iOS only), S3 x4, S4 x6

- Known risks and untested areas: payment provider sandbox down for 2 days, 3DS challenge not tested

- Environment and dates: UAT, 19–23 October

Structure: ... Recommendation [I will decide; draft wording for: GO WITH CONDITIONS]. Use only the numbers given.
```


**Extract of the AI output (flawed)**

```text
Summary: Release 4.2 testing is complete with a 95% pass rate. All critical

functionality has been verified and the release is low risk.

Results: 212 tests run, 198 passed, 9 failed, 5 blocked.

Open issues: 1 minor issue with saved cards on iOS, plus 10 low-priority defects.

Recommendation: GO. The team is confident the release is ready for production.
```


**The tester's review and corrections**

| **Problem**                                                                                              | **Checklist item**                 | **Correction**                                                                                                                                    |
|----------------------------------------------------------------------------------------------------------|------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------|
| **'95% pass rate' — 198/212 is 93.4%.**                                                                  | Incorrect numbers                  | Corrected to 93.4% (198 of 212), and noted that 5 blocked tests weren't executed.                                                                 |
| **'All critical functionality has been verified' — 3DS wasn't tested and the payment sandbox was down.** | Hallucinated claim / coverage gaps | Removed. Added a 'Not tested' section naming 3DS challenge and the sandbox outage.                                                                |
| **The S2 defect is described as 'minor'.**                                                               | Wrong assumption                   | Described as severity 2: saved cards not shown after app restart on iOS.                                                                          |
| **'10 low-priority defects' merges severity with priority and miscounts (4 + 6).**                       | Incorrect numbers / vague          | Listed as 4 × S3 and 6 × S4 (severity, not priority).                                                                                             |
| **Recommends GO when asked for GO WITH CONDITIONS wording; 'the team is confident' is invented.**        | Ownership and sign-off             | Rewritten: Go with conditions — fix or accept the S2 issue, and complete 3DS testing before go-live. Final decision rests with the product owner. |

*Result: the corrected summary gives an honest picture of the risk. The AI version would have put the tester's name on claims that weren't true.*

# 6. Never paste confidential data: the short rules

The quickest way to turn a productivity tool into a disciplinary matter is to paste something you shouldn't. These rules are deliberately cautious.

- **Your employer's policy comes first.** If your organisation has an AI usage policy or an approved tool list, follow it. If it doesn't, ask before using AI on work material. This kit doesn't override either.

- **No personal data.** Never paste real customer, patient, employee or user data: names, emails, addresses, account numbers, card details, health information or anything else that identifies a person. UK GDPR applies whether or not you meant to share it.

- **No secrets.** No passwords, API keys, tokens, connection strings, private certificates or internal URLs. Strip them out of logs and stack traces before pasting.

- **No proprietary code or designs without approval.** Source code, architecture diagrams, unreleased product details and commercially sensitive documents need explicit permission.

- **Sanitise, then paste.** Replace real values with placeholders (CUSTOMER_A, example.com, 07700 900123). Describe structure rather than pasting content where you can.

- **Know your tool's settings.** Find out whether your AI tool stores conversations or uses them for training, and whether your organisation has a business or enterprise agreement with different terms. Use the approved account, not a personal one, for work.

- **If in doubt, leave it out.** If you'd hesitate to email it to someone outside the company, don't paste it into an AI tool.

- **If it goes wrong, report it.** If you paste something you shouldn't, tell your manager or data protection contact straight away. Early reporting limits the damage; hiding it makes it worse.

*Record in the Evidence Template what data you shared. It shows you thought about it.*

## Licence and disclaimer

\[EDIT BEFORE PUBLISHING\] This kit is licensed for individual use by the purchaser. You may use and adapt the prompts and templates in your own work, including at your employer. Please don't resell or redistribute the kit itself.

This kit is guidance, not professional, legal or compliance advice. AI outputs can be wrong, and you are responsible for checking anything you use. WCAG references are to WCAG 2.2; always check the official W3C documentation. Claude is a product of Anthropic. This kit is independent and is not affiliated with or endorsed by Anthropic.

Feedback and suggestions: \[CONTACT EMAIL / GUMROAD PAGE\]
