"""Configurable release quality gate over REAL results. Outputs a recommendation, not an authorisation.

Gates (env-configurable):
  run interrupted / internal error / usage error (meta.exitstatus 2, 3, 4) => INSUFFICIENT EVIDENCE
  any test without a call phase (outcome "incomplete")                     => INSUFFICIENT EVIDENCE
  any synthetic EVIDENCE-INTEGRITY record (synthetic: true)                => INSUFFICIENT EVIDENCE
    (named with its message; not counted as a test, an executed test or a browser run)
  GATE_MIN_EXECUTED (default 1)         - fewer executed tests => INSUFFICIENT EVIDENCE
  GATE_REQUIRED_BROWSERS (chromium)     - comma list; any missing => INSUFFICIENT EVIDENCE
  GATE_MAX_SKIP_RATIO (0.10)            - above => READY WITH RISKS
  any failed/error test marked critical  => NOT READY
  any other failure/error               => NOT READY
  requirements without a passing test   => READY WITH RISKS (listed)
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

res_path = Path(sys.argv[1] if len(sys.argv) > 1 else "test-results/results.json")
if not res_path.exists():
    print("INSUFFICIENT EVIDENCE: no execution records found")
    raise SystemExit(3)
data = json.loads(res_path.read_text())
INTEGRITY_PREFIX = "EVIDENCE-INTEGRITY::"


def is_synthetic(t: dict[str, Any]) -> bool:
    """Framework integrity record: `synthetic` is True (name prefix is a fallback if the field is absent)."""
    if "synthetic" in t:
        return t["synthetic"] is True
    return str(t.get("test", "")).startswith(INTEGRITY_PREFIX)


def one_line(value: object) -> str:
    """One safe line for Markdown or plain text: collapse whitespace, escape `|` and backticks."""
    return " ".join(str(value).split()).replace("|", "\\|").replace("`", "\\`")


synthetic = [t for t in data["tests"] if is_synthetic(t)]
tests = [t for t in data["tests"] if not is_synthetic(t)]
exitstatus = data.get("meta", {}).get("exitstatus")
reqs = json.loads(Path("docs/requirements.json").read_text())["requirements"]
min_exec = int(os.getenv("GATE_MIN_EXECUTED", "1"))
required = [b for b in os.getenv("GATE_REQUIRED_BROWSERS", "chromium").split(",") if b]
max_skip = float(os.getenv("GATE_MAX_SKIP_RATIO", "0.10"))

# pytest ExitCode: 2 INTERRUPTED, 3 INTERNAL_ERROR, 4 USAGE_ERROR -> the run did not complete as requested.
ABORTED = {2: "interrupted", 3: "internal error", 4: "usage error"}
reasons: list[str] = []
incomplete = [t for t in tests if t["outcome"] == "incomplete"]
executed = [t for t in tests if t["outcome"] != "incomplete"]
bad = [t for t in tests if t["outcome"] in ("failed", "error")]
crit = [t for t in bad if "critical" in t.get("markers", "")]
skipped = [t for t in tests if t["outcome"] == "skipped"]
ran_browsers = {t["test"].rsplit("[", 1)[-1].split("-")[0].rstrip("]") for t in tests if "[" in t["test"]}
passed_trace = {i for t in tests if t["outcome"] == "passed" for i in t.get("trace", "").split(",") if i}
uncovered = sorted(r for r in reqs if r not in passed_trace)

if exitstatus in ABORTED:
    verdict = "INSUFFICIENT EVIDENCE"
    reasons.append(f"pytest run ended with exit status {exitstatus} ({ABORTED[exitstatus]})")
elif incomplete:
    verdict = "INSUFFICIENT EVIDENCE"
    reasons.append(f"{len(incomplete)} test(s) never reached the call phase: {[t['test'] for t in incomplete][:5]}")
elif len(executed) < min_exec:
    verdict = "INSUFFICIENT EVIDENCE"
    reasons.append(f"only {len(executed)} tests executed (< {min_exec})")
elif missing := [b for b in required if b not in ran_browsers]:
    verdict = "INSUFFICIENT EVIDENCE"
    reasons.append(f"required browsers not executed: {missing}")
elif crit or bad:
    verdict = "NOT READY"
    reasons += [f"CRITICAL failure: {t['test']}" for t in crit]
    reasons += [f"failure: {t['test']}" for t in bad if t not in crit]
else:
    verdict = "READY"
    if tests and len(skipped) / len(tests) > max_skip:
        verdict = "READY WITH RISKS"
        reasons.append(f"skip ratio {len(skipped)}/{len(tests)} > {max_skip:.0%}")
    if uncovered:
        verdict = "READY WITH RISKS"
        reasons.append(f"requirements without a passing test: {uncovered}")
if synthetic:
    verdict = "INSUFFICIENT EVIDENCE"
    reasons.append(f"{len(synthetic)} evidence-integrity record(s): this run is not clean evidence")
    reasons += [f"{one_line(t['test'])}: {one_line(t.get('message', '(no message)'))}" for t in synthetic]
print(f"QUALITY GATE RECOMMENDATION: {verdict}")
for r in reasons:
    print(f" - {r}")
print("NOTE: automated recommendation only; Test Lead review and human release approval required.")
raise SystemExit({"READY": 0, "READY WITH RISKS": 0, "NOT READY": 1, "INSUFFICIENT EVIDENCE": 3}[verdict])
