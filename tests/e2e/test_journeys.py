"""End-to-end business journey (DEMO APP)."""

import re

import pytest
from faker import Faker
from playwright.sync_api import expect

from framework.config.settings import Settings
from framework.data.factories import contact_message
from framework.pages.contact_page import ContactPage
from framework.pages.login_page import LoginPage

pytestmark = [pytest.mark.e2e, pytest.mark.regression, pytest.mark.ui]


@pytest.mark.req("REQ-AUTH-01", "REQ-CONTACT-01", "REQ-AUTH-05")
@pytest.mark.risk("RSK-02", "RSK-06")
@pytest.mark.critical
def test_login_contact_support_logout(login_page: LoginPage, settings: Settings, fake: Faker) -> None:
    page = login_page.page
    login_page.open()
    login_page.login(settings.standard_user, settings.standard_password)
    expect(page.get_by_test_id("welcome")).to_be_visible()
    login_page.nav.go("Contact")
    contact = ContactPage(page)
    contact.fill(contact_message(fake))
    contact.submit()
    expect(contact.reference).to_have_text(re.compile(r"^REF-"))
    contact.nav.go("Log out")
    expect(login_page.heading).to_have_text("Log in")
