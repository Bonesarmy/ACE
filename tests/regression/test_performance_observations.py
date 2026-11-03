"""Browser timing OBSERVATIONS with a provisional budget. This is NOT load testing."""

import json
from pathlib import Path

import pytest
from playwright.sync_api import Page

from framework.config.settings import Settings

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


@pytest.mark.performance
@pytest.mark.req("REQ-NFR-PERF-01")
@pytest.mark.risk("RSK-14")
def test_concurrent_api_demo_smoke(base_url: str, settings: Settings) -> None:
    """DEMO concurrency smoke: 200 GETs over 20 threads against the local demo app. NOT a load test."""
    if not settings.use_demo_app:
        pytest.skip("concurrency smoke only runs against the local demo app, never a real target")
    import time
    import urllib.request
    from concurrent.futures import ThreadPoolExecutor

    def hit(_: int) -> tuple[int, float]:
        t = time.perf_counter()
        with urllib.request.urlopen(f"{base_url}/api/items?page_size=10", timeout=10) as r:
            return r.status, time.perf_counter() - t

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(hit, range(200)))
    assert all(s == 200 for s, _ in results)
    p95 = sorted(d for _, d in results)[int(len(results) * 0.95)]
    assert p95 < 2.0, f"p95 {p95:.3f}s"
