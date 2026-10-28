"""Authentication & authorisation UI tests (DEMO APP)."""

import re

import pytest
from playwright.sync_api import expect

from framework.config.settings import Settings
from framework.pages.dashboard_page import DashboardPage
from framework.pages.login_page import LoginPage

pytestmark = [pytest.mark.ui, pytest.mark.regression]


@pytest.mark.req("REQ-AUTH-02")
@pytest.mark.risk("RSK-02")
@pytest.mark.parametrize(
    ("username", "password"),
    [("standard_user", "wrong-password"), ("no_such_user", "Demo-Pass-123"), ("STANDARD_USER", "Demo-Pass-123")],
    ids=["wrong-password", "unknown-user", "username-case-sensitive"],
)
def test_invalid_credentials_rejected(login_page: LoginPage, username: str, password: str) -> None:
    login_page.open()
    login_page.login(username, password)
    expect(login_page.alert).to_have_text("Invalid username or password.")
    expect(login_page.page).to_have_url(re.compile(r"/login$"))


@pytest.mark.req("REQ-AUTH-03")
@pytest.mark.parametrize(("username", "password"), [("", ""), ("standard_user", ""), ("", "x")])
def test_required_fields(login_page: LoginPage, username: str, password: str) -> None:
    login_page.open()
    login_page.login(username, password)
    expect(login_page.alert).to_have_text("Username and password are required.")


@pytest.mark.req("REQ-AUTH-04")
@pytest.mark.risk("RSK-02")
def test_locked_account_cannot_log_in(login_page: LoginPage, settings: Settings) -> None:
    login_page.open()
    login_page.login("locked_user", settings.standard_password)
    expect(login_page.alert).to_have_text("This account is locked.")


@pytest.mark.req("REQ-AUTH-05")
@pytest.mark.risk("RSK-03")
def test_logout_ends_session(logged_in_dashboard: DashboardPage) -> None:
    page = logged_in_dashboard.page
    expect(logged_in_dashboard.welcome).to_be_visible()
    logged_in_dashboard.nav.go("Log out")
    expect(page).to_have_url(re.compile(r"/login$"))
    page.goto("/dashboard")
    expect(page).to_have_url(re.compile(r"/login$"))


@pytest.mark.req("REQ-AUTH-06")
@pytest.mark.risk("RSK-03")
def test_dashboard_requires_login(login_page: LoginPage) -> None:
    login_page.page.goto("/dashboard")
    expect(login_page.page).to_have_url(re.compile(r"/login$"))
    expect(login_page.heading).to_have_text("Log in")


@pytest.mark.req("REQ-AUTHZ-01")
@pytest.mark.risk("RSK-04")
@pytest.mark.security
def test_standard_user_forbidden_from_admin(logged_in_dashboard: DashboardPage) -> None:
    page = logged_in_dashboard.page
    expect(page.get_by_role("link", name="Admin panel")).to_have_count(0)
    resp = page.goto("/admin")
    assert resp is not None
    assert resp.status == 403
    expect(page.get_by_role("alert")).to_have_text("You do not have access.")


@pytest.mark.req("REQ-AUTHZ-01")
@pytest.mark.risk("RSK-04")
def test_admin_can_open_admin_panel(login_page: LoginPage, settings: Settings) -> None:
    login_page.open()
    login_page.login(settings.admin_user, settings.admin_password)
    login_page.page.get_by_role("link", name="Admin panel").click()
    expect(login_page.heading).to_have_text("Admin panel")
