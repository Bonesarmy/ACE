"""Responsive layout via viewport/device EMULATION (not physical devices)."""

import pytest
from playwright.sync_api import Browser, Playwright, expect

from framework.config.settings import Settings

pytestmark = [pytest.mark.responsive, pytest.mark.regression, pytest.mark.ui]

VIEWPORTS = {"mobile-375": (375, 812), "tablet-768": (768, 1024), "desktop-1440": (1440, 900)}


@pytest.mark.req("REQ-NFR-RESP-01")
@pytest.mark.risk("RSK-12")
@pytest.mark.parametrize("name", list(VIEWPORTS))
def test_product_grid_adapts(browser: Browser, base_url: str, name: str) -> None:
    w, h = VIEWPORTS[name]
    ctx = browser.new_context(base_url=base_url, viewport={"width": w, "height": h})
    try:
        page = ctx.new_page()
        page.goto("/")
        cards = page.get_by_test_id("product-card")
        expect(cards).to_have_count(3)
        first, second = cards.nth(0).bounding_box(), cards.nth(1).bounding_box()
        assert first
        assert second
        stacked = second["y"] > first["y"] + first["height"] - 1
        assert stacked == (w <= 600), f"{name}: stacked={stacked}"
        no_h_scroll = page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert no_h_scroll, f"{name}: horizontal overflow"
    finally:
        ctx.close()


@pytest.mark.req("REQ-NFR-RESP-02")
@pytest.mark.risk("RSK-12")
@pytest.mark.parametrize("device", ["iPhone 13", "iPhone SE", "Pixel 7", "Galaxy S9+", "iPad Mini"])
def test_login_works_on_emulated_device(
    playwright: Playwright,
    browser: Browser,
    base_url: str,
    device: str,
    browser_name: str,
    settings: Settings,
) -> None:
    if not settings.use_demo_app:
        pytest.skip("logs in with the configured standard user; demo app only")
    desc = dict(playwright.devices[device])
    if browser_name == "firefox":
        desc.pop("is_mobile", None)  # Firefox does not support isMobile emulation
    ctx = browser.new_context(**desc, base_url=base_url)
    try:
        page = ctx.new_page()
        page.goto("/login")
        page.get_by_label("Username").fill(settings.standard_user)
        page.get_by_label("Password").fill(settings.standard_password)
        assert desc.get("has_touch"), "device descriptor should enable touch"
        page.get_by_role("button", name="Log in").tap()
        expect(page.get_by_test_id("welcome")).to_be_visible()
    finally:
        ctx.close()
