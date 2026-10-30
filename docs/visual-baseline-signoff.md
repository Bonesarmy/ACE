# Visual baseline sign-off

The human review required by CLAUDE.md before the visual baselines can be relied on. A sign-off covers only the exact bytes listed below. A changed image needs a new candidate run, `scripts/approve_visual.py`, and a new entry here.

## 2026-10-30: accepted, all 12

- **Signed off by:** the session user, in Claude Code session https://claude.ai/code/session_01C16rYKfFV9eMgx6aVe4Wjw.
- **How it was given:** in reply to a multiple-choice prompt, the user chose "Baselines: accept all 12". That option read: "You've looked at all 12. I record your sign-off (your account, today's date, accept for each file) in T-005's approval note."
- **Recorded by:** the orchestrator, at the branch head a0b55ae.
- **Scope:** this is the baseline sign-off owed for T-005. T-005 stays in REVIEW until there is a current-head CI run on all three browsers.

| File | Added in | sha256 | Decision |
|---|---|---|---|
| tests/visual/baselines-ci/chromium/home.png | 4a36c0e | d3194479d5b7dd94c458783e0b5b53f549911f20790e4517de74ee0699906d68 | accept |
| tests/visual/baselines-ci/chromium/login.png | 4a36c0e | 59a57e45dfe01627045062d0bce2169aabf0302d0ff8ccdc9bb75241258e58b7 | accept |
| tests/visual/baselines-ci/firefox/home.png | 4a36c0e | b3ddcf9e2274d7260524ffcb745439c2feaf3a4cf68bff0e59d86b5ccd0d978d | accept |
| tests/visual/baselines-ci/firefox/login.png | 4a36c0e | 5fde6acb7af3f1cba07d46768a40af6cd9295a8ac5ea1be4ac09e4edf495f2d5 | accept |
| tests/visual/baselines-ci/webkit/home.png | 4a36c0e | a1c1d9fcfed3b7f13206e1604e22fee018ae25c1cb39eba595c6678f5212ba57 | accept |
| tests/visual/baselines-ci/webkit/login.png | 4a36c0e | 6ac5d2607aed8cfc5df16bdd3dc6ec065f834fc3786c3d1c99c78ef5763eba26 | accept |
| tests/visual/baselines/webkit/home.png | 4a36c0e | 9316b63c853d22dbfb6825aa1b2c7d7a94d0a160a6e351339cdd395d699b0931 | accept |
| tests/visual/baselines/webkit/login.png | 4a36c0e | 8ec3ac90d6c220ca44d6844d95f241f48600f2a4510a363cfbb615a3d189fb7d | accept |
| tests/visual/baselines/chromium/home.png | bf6a77e | 9d17dd15b93c127cf194679f70814ba53b9fdb95afefa946783196876fa6a981 | accept |
| tests/visual/baselines/chromium/login.png | bf6a77e | b4a288df8e3d0ca8c2e7310ba0007b83260fed8bdebd8af9aca3ce67496e8583 | accept |
| tests/visual/baselines/firefox/home.png | bf6a77e | e887cbc2a94d77180ebcc53f5a73ec7d06e13e65062f8565cdb3a08c08f4dd2e | accept |
| tests/visual/baselines/firefox/login.png | bf6a77e | 91839b63a34dcf70689fe59e7b94d25ef959505d8b1e59bc0684e9ed3b0b738a | accept |

Check the images against this table with `sha256sum tests/visual/baselines-ci/*/*.png tests/visual/baselines/*/*.png`.

These baselines are DEMO-app images. Accepting them does not make them baselines for a real target.
