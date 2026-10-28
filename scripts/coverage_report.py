"""Requirement/risk coverage from the real traceability map and latest results."""

from __future__ import annotations

import json
from pathlib import Path

doc = json.loads(Path("docs/requirements.json").read_text())
res_p = Path("test-results/results.json")
results = {t["test"]: t for t in json.loads(res_p.read_text())["tests"]} if res_p.exists() else {}
trace_p = Path("test-results/traceability.json")
if not trace_p.exists():
    raise SystemExit("Run `pytest --collect-only -q` first to build test-results/traceability.json")
rows = json.loads(trace_p.read_text())
if results:  # executed tests (incl. per-browser params) are the authoritative trace source
    rows = [{"test": t, "trace": r.get("trace", "").split(",")} for t, r in results.items()]
print("| ID | Description | Tests | Passed in latest run |\n|---|---|---|---|")
for kind in ("requirements", "risks"):
    for rid, desc in doc[kind].items():
        tests = [r["test"] for r in rows if rid in r["trace"]]
        passed = sum(1 for t in tests if results.get(t, {}).get("outcome") == "passed")
        print(f"| {rid} | {desc} | {len(tests)} | {passed if results else 'not run'} |")
