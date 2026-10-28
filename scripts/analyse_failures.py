"""First-pass failure classification from real results + evidence. Output is a triage aid for the defect-analyst."""

from __future__ import annotations

import json
from pathlib import Path

ENV_SIGNS = ("BrowserType.launch", "missing dependencies", "ECONNREFUSED", "net::ERR_", "Executable doesn't exist")
TEST_SIGNS = ("fixture '", "UsageError", "TypeError", "AttributeError", "NameError", "SyntaxError")

res = Path("test-results/results.json")
if not res.exists():
    raise SystemExit("No results: run tests first.")
tests = [t for t in json.loads(res.read_text())["tests"] if t["outcome"] in ("failed", "error")]
if not tests:
    print("No failed or errored tests in the latest run.")
for t in tests:
    msg = t.get("message", "")
    if t["outcome"] == "error" or any(s in msg for s in ENV_SIGNS):
        cls = "ENVIRONMENT (or fixture) - verify setup before raising a product defect"
    elif any(s in msg for s in TEST_SIGNS):
        cls = "TEST DEFECT (likely)"
    else:
        cls = "NEEDS TRIAGE - assertion failed: possible PRODUCT defect"
    ev = Path("test-results/evidence") / "".join(c if c.isalnum() or c in "_.-" else "_" for c in t["test"])[:150]
    print(f"- {t['test']}\n  class: {cls}\n  trace: {t.get('trace', '')}\n  evidence: {ev if ev.exists() else 'none'}")
    print("  " + (msg.strip().splitlines()[-1] if msg.strip() else "(no message)"))
