"""Transport security on the DEMO app served over local HTTPS (self-signed cert made at test time).

ignore_https_errors is enabled ONLY for the context in this module."""

from collections.abc import Iterator

import pytest
from playwright.sync_api import Browser, expect

from framework.config.settings import Settings
from framework.core.server import demo_server_https

pytestmark = [pytest.mark.security, pytest.mark.regression, pytest.mark.ui]


@pytest.fixture(scope="module")
def https_base_url(settings: Settings) -> Iterator[str]:
    if not settings.use_demo_app:
        pytest.skip("HTTPS fixture only applies to the local demo app")
    with demo_server_https() as url:
        yield url


@pytest.mark.req("REQ-NFR-SEC-06", "REQ-NFR-SEC-02")
@pytest.mark.risk("RSK-09", "RSK-03")
def test_session_cookie_secure_httponly_samesite_over_https(
    browser: Browser, https_base_url: str, settings: Settings
) -> None:
    ctx = browser.new_context(base_url=https_base_url, ignore_https_errors=True)
    try:
        page = ctx.new_page()
        page.goto("/login")
        page.get_by_label("Username").fill(settings.standard_user)
        page.get_by_label("Password").fill(settings.standard_password)
        page.get_by_role("button", name="Log in").click()
        expect(page.get_by_test_id("welcome")).to_be_visible()
        cookie = next(c for c in ctx.cookies() if c["name"] == "session")
        assert cookie["secure"] is True
        assert cookie["httpOnly"] is True
        assert cookie["sameSite"] == "Lax"
    finally:
        ctx.close()


@pytest.mark.req("REQ-NFR-SEC-06", "REQ-NFR-SEC-01")
@pytest.mark.risk("RSK-09")
@pytest.mark.parametrize("path", ["/", "/login", "/api/health"])
def test_https_security_headers(browser: Browser, https_base_url: str, path: str) -> None:
    ctx = browser.new_context(base_url=https_base_url, ignore_https_errors=True)
    try:
        resp = ctx.request.get(path)
        assert resp.ok
        h = resp.headers
        assert h.get("strict-transport-security", "").startswith("max-age=31536000")
        assert h.get("x-content-type-options") == "nosniff"
        assert h.get("x-frame-options") == "DENY"
        assert "default-src 'self'" in h.get("content-security-policy", "")
    finally:
        ctx.close()
