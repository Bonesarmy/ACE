"""Static test-quality review (quality-reviewer agent tool). Exit 1 on findings."""

from __future__ import annotations

import re
from pathlib import Path

RULES = {
    r"time\.sleep\(|wait_for_timeout\(": "fixed sleep",
    r"xpath=|//\w+\[": "XPath selector",
    r"except\s*:|except Exception:\s*pass": "broad exception swallowing",
    r"assert True\b": "vacuous assertion",
    r"@pytest\.mark\.flaky|--reruns": "automatic retry",
}
findings = 0
for f in sorted(Path("tests").rglob("test_*.py")):
    src = f.read_text().splitlines()
    for n, line in enumerate(src, 1):
        for pat, why in RULES.items():
            if re.search(pat, line):
                print(f"{f}:{n}: {why}: {line.strip()}")
                findings += 1
    text = "\n".join(src)
    for m in re.finditer(r"\ndef (test_\w+)\([^)]*\)[^:]*:\n((?:    .*\n|\n)*)", text + "\n"):
        body = m.group(2)
        if "assert" not in body and "expect(" not in body:
            print(f"{f}: {m.group(1)}: no assertion")
            findings += 1
print(f"{findings} finding(s)")
raise SystemExit(1 if findings else 0)
