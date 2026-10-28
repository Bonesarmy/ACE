"""Safe, non-destructive security regression checks (authorised local DEMO app only)."""

import pytest
from faker import Faker
from playwright.sync_api import APIRequestContext, BrowserContext, Page, expect

from framework.api.client import ItemsApi
from framework.config.settings import Settings
from framework.pages.catalogue_page import CataloguePage
from framework.pages.login_page import LoginPage
from framework.utils.redact import redact

pytestmark = [pytest.mark.security, pytest.mark.regression]

EXPECTED_HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "same-origin",
}


@pytest.mark.api
@pytest.mark.req("REQ-NFR-SEC-01")
@pytest.mark.risk("RSK-09")
@pytest.mark.parametrize("path", ["/", "/login", "/api/health"])
def test_security_headers_present(api_request: APIRequestContext, path: str) -> None:
    headers = api_request.get(path).headers
    for name, value in EXPECTED_HEADERS.items():
        assert headers.get(name) == value, f"{name} on {path}"
    assert "default-src 'self'" in headers.get("content-security-policy", "")


@pytest.mark.ui
@pytest.mark.req("REQ-NFR-SEC-02")
@pytest.mark.risk("RSK-03")
def test_session_cookie_flags(login_page: LoginPage, context: BrowserContext, settings: Settings) -> None:
    login_page.open()
    login_page.login(settings.standard_user, settings.standard_password)
    expect(login_page.page.get_by_test_id("welcome")).to_be_visible()
    cookie = next(c for c in context.cookies() if c["name"] == "session")
    assert cookie["httpOnly"] is True
    assert cookie["sameSite"] == "Lax"
    # Secure flag intentionally not asserted: demo app runs over plain HTTP (documented gap RSK-09).


@pytest.mark.ui
@pytest.mark.req("REQ-NFR-SEC-03")
@pytest.mark.risk("RSK-10")
def test_item_name_is_html_escaped(
    page: Page, items_api: ItemsApi, user_token: str, fake: Faker, created_items: list[int]
) -> None:
    marker = f"xss{fake.uuid4()[:8]}"
    payload = {"name": f"<img src=x onerror=window.{marker}=1>", "price": 1}
    created_items.append(items_api.create_item(payload, user_token).id)
    cat = CataloguePage(page)
    cat.open()
    expect(cat.rows.filter(has_text="<img src=x")).to_have_count(1)
    assert page.evaluate(f"typeof window.{marker}") == "undefined"


@pytest.mark.ui
@pytest.mark.req("REQ-NFR-SEC-04")
def test_password_field_is_masked(login_page: LoginPage) -> None:
    login_page.open()
    expect(login_page.page.get_by_label("Password")).to_have_attribute("type", "password")


@pytest.mark.req("REQ-NFR-SEC-05")
@pytest.mark.risk("RSK-11")
def test_evidence_redaction_removes_secrets() -> None:
    raw = 'Authorization: Bearer abc.def-123 {"password": "hunter2"} token=xyz'
    out = redact(raw)
    assert "abc.def-123" not in out
    assert "hunter2" not in out
    assert "xyz" not in out
    assert out.count("[REDACTED]") == 3
