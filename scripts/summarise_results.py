"""Summarise REAL results from test-results/results.json (+ junit.xml). Never invents numbers."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

src = Path(sys.argv[1] if len(sys.argv) > 1 else "test-results/results.json")
if not src.exists():
    print(f"NO TESTS HAVE BEEN RUN: {src} not found.")
    raise SystemExit(2)
data = json.loads(src.read_text())
tests = data["tests"]
c = Counter(t["outcome"] for t in tests)
by_browser: dict[str, Counter[str]] = {}
for t in tests:
    b = t["test"].rsplit("[", 1)[-1].split("-")[0].rstrip("]") if "[" in t["test"] else "no-browser"
    if b not in ("chromium", "firefox", "webkit"):
        b = "no-browser"
    by_browser.setdefault(b, Counter())[t["outcome"]] += 1
print(f"Source: {src}  args: {' '.join(data['meta']['args'])}  workers: {data['meta']['workers']}")
print(
    f"Executed: {len(tests)}  "
    + "  ".join(f"{k}: {c.get(k, 0)}" for k in ("passed", "failed", "error", "skipped", "xfailed"))
)
print(f"Total duration (sum of test time): {sum(t['duration'] for t in tests):.1f}s")
for b, bc in sorted(by_browser.items()):
    print(f"  {b:<11} " + "  ".join(f"{k}={v}" for k, v in sorted(bc.items())))
for t in tests:
    if t["outcome"] in ("failed", "error"):
        print(f"  {t['outcome'].upper()}: {t['test']}  [{t.get('trace', '')}]")
