"""Automated accessibility checks (axe-core + keyboard). NOT a WCAG certification."""

import pytest
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import Page, expect

from framework.pages.contact_page import ContactPage

pytestmark = [pytest.mark.accessibility, pytest.mark.regression, pytest.mark.ui]
AXE = Axe()
WCAG_TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]


@pytest.mark.req("REQ-NFR-A11Y-01")
@pytest.mark.risk("RSK-08")
@pytest.mark.parametrize("path", ["/", "/login", "/contact", "/catalogue"])
def test_no_axe_violations(page: Page, path: str) -> None:
    page.goto(path)
    results = AXE.run(page, options={"runOnly": {"type": "tag", "values": WCAG_TAGS}})
    violations = results.response["violations"]
    assert violations == [], results.generate_report()


@pytest.mark.req("REQ-NFR-A11Y-01")
@pytest.mark.risk("RSK-08")
def test_form_errors_are_announced_and_linked(page: Page) -> None:
    contact = ContactPage(page)
    contact.open()
    contact.submit()
    expect(page.get_by_role("alert")).to_be_visible()
    expect(contact.field("Name")).to_have_attribute("aria-describedby", "name-error")
    expect(contact.field("Name")).to_have_accessible_description("Name is required.")


@pytest.mark.req("REQ-NFR-A11Y-02")
def test_login_operable_by_keyboard_only(page: Page) -> None:
    page.goto("/login")
    page.get_by_label("Username").focus()
    page.keyboard.type("standard_user")
    page.keyboard.press("Tab")
    expect(page.get_by_label("Password")).to_be_focused()
    page.keyboard.type("Demo-Pass-123")
    page.keyboard.press("Tab")
    expect(page.get_by_role("button", name="Log in")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.get_by_test_id("welcome")).to_be_visible()


@pytest.mark.req("REQ-NFR-A11Y-01")
@pytest.mark.risk("RSK-08")
@pytest.mark.defect("DEF-007")
def test_focus_moves_to_first_invalid_field_after_failed_submit(page: Page) -> None:
    contact = ContactPage(page)
    contact.open()
    contact.field("Name").fill("Craig")
    contact.submit()
    expect(page.get_by_role("alert")).to_be_visible()
    expect(contact.field("Email")).to_be_focused()
