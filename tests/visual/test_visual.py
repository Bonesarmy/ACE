"""Visual regression against reviewed baselines (per browser). Dynamic content masked."""

import pytest
from playwright.sync_api import Page

from framework.utils.visual import compare

pytestmark = [pytest.mark.visual, pytest.mark.ui]


@pytest.mark.req("REQ-NFR-VIS-01")
@pytest.mark.risk("RSK-13")
@pytest.mark.parametrize("path", ["/", "/login"])
def test_page_matches_baseline(page: Page, browser_name: str, path: str) -> None:
    page.set_viewport_size({"width": 1280, "height": 800})
    page.goto(path)
    page.evaluate("document.fonts.ready")
    png = page.screenshot(full_page=True, animations="disabled", caret="hide")
    name = "home" if path == "/" else path.strip("/")
    status, ratio = compare(name, browser_name, png)
    if status == "missing-baseline":
        pytest.skip(
            f"No approved baseline for {browser_name}/{name}; candidate saved in test-results/visual. "
            "Review it, then run: python scripts/approve_visual.py"
        )
    assert status == "match", f"visual diff ratio {ratio:.4%} for {browser_name}/{name}"
