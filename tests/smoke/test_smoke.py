"""Smoke suite (DEMO APP). Critical journeys that gate every PR."""

import re

import pytest
from playwright.sync_api import APIRequestContext, Page, expect

from framework.config.settings import Settings
from framework.pages.login_page import LoginPage

pytestmark = [pytest.mark.smoke, pytest.mark.critical]


@pytest.mark.ui
@pytest.mark.req("REQ-HOME-01")
@pytest.mark.risk("RSK-01")
def test_home_lists_products(page: Page) -> None:
    page.goto("/")
    expect(page.get_by_role("heading", level=1)).to_have_text("Welcome to Demo Shop")
    expect(page.get_by_test_id("product-card")).to_have_count(3)


@pytest.mark.ui
@pytest.mark.req("REQ-AUTH-01")
@pytest.mark.risk("RSK-02")
def test_valid_login_reaches_dashboard(login_page: LoginPage, settings: Settings) -> None:
    login_page.open()
    login_page.login(settings.standard_user, settings.standard_password)
    expect(login_page.page).to_have_url(re.compile(r"/dashboard$"))
    expect(login_page.page.get_by_test_id("welcome")).to_have_text(f"Welcome, {settings.standard_user}")


@pytest.mark.api
@pytest.mark.req("REQ-API-01")
@pytest.mark.risk("RSK-05")
def test_api_health(api_request: APIRequestContext) -> None:
    resp = api_request.get("/api/health")
    assert resp.status == 200
    assert resp.json() == {"status": "ok"}
