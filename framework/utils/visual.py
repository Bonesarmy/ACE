"""Screenshot baseline comparison. New/changed images are NEVER auto-accepted."""

from __future__ import annotations

import os
from pathlib import Path

from PIL import Image, ImageChops

# Rendering differs by OS/fonts: dev-box baselines live in tests/visual/baselines,
# GitHub ubuntu-latest baselines in tests/visual/baselines-ci (set via VISUAL_BASELINE_DIR).
BASELINE_DIR = Path(os.getenv("VISUAL_BASELINE_DIR") or "tests/visual/baselines")
OUTPUT_DIR = Path("test-results/visual")


def compare(name: str, browser: str, actual_png: bytes, max_diff_ratio: float = 0.001) -> tuple[str, float]:
    """Return (status, diff_ratio); status in {'match','mismatch','missing-baseline'}."""
    baseline = BASELINE_DIR / browser / f"{name}.png"
    out = OUTPUT_DIR / browser
    out.mkdir(parents=True, exist_ok=True)
    actual_path = out / f"{name}.actual.png"
    actual_path.write_bytes(actual_png)
    if not baseline.exists():
        return "missing-baseline", 1.0
    a = Image.open(baseline).convert("RGB")
    b = Image.open(actual_path).convert("RGB")
    if a.size != b.size:
        return "mismatch", 1.0
    diff = ImageChops.difference(a, b)
    bbox = diff.getbbox()
    if bbox is None:
        return "match", 0.0
    mask = diff.convert("L").point(lambda v: 255 if v else 0)
    changed = int(mask.histogram()[255])
    ratio = changed / (a.size[0] * a.size[1])
    diff.save(out / f"{name}.diff.png")
    return ("match" if ratio <= max_diff_ratio else "mismatch"), ratio
