"""Promote reviewed visual candidates to baselines. Run ONLY after a human has reviewed them."""

import os
import shutil
import sys
from pathlib import Path

src = Path("test-results/visual")
dst = Path(os.getenv("VISUAL_BASELINE_DIR") or "tests/visual/baselines")
names = sys.argv[1:]
count = 0
for actual in src.glob("*/*.actual.png"):
    name = actual.name.removesuffix(".actual.png")
    if names and name not in names:
        continue
    target = dst / actual.parent.name / f"{name}.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(actual, target)
    print(f"approved {actual} -> {target}")
    count += 1
print(f"{count} baseline(s) approved. Commit them for Test Lead review.")
