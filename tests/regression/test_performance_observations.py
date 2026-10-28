"""Browser timing OBSERVATIONS with a provisional budget. This is NOT load testing."""

import json
from pathlib import Path

import pytest
from playwright.sync_api import Page

pytestmark = [pytest.mark.performance, pytest.mark.regression, pytest.mark.ui]
BUDGET_MS = 2000  # provisional - no real NFR supplied (assumption A-04)


@pytest.mark.req("REQ-NFR-PERF-01")
@pytest.mark.risk("RSK-14")
@pytest.mark.parametrize("path", ["/", "/catalogue"])
def test_page_load_within_budget(page: Page, browser_name: str, path: str) -> None:
    page.goto(path)
    nav = page.evaluate(
        "() => { const n = performance.getEntriesByType('navigation')[0];"
        " return {load: n.loadEventEnd - n.startTime, dcl: n.domContentLoadedEventEnd - n.startTime,"
        " requests: performance.getEntriesByType('resource').length + 1}; }"
    )
    out = Path("test-results/perf")
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{browser_name}{path.replace('/', '_') or '_root'}.json").write_text(json.dumps(nav))
    assert nav["load"] < BUDGET_MS, nav
    assert nav["requests"] <= 10, nav
