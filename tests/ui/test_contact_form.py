"""Contact form UI tests: positive, negative, boundary (DEMO APP)."""

import re

import pytest
from faker import Faker
from playwright.sync_api import expect

from framework.data.factories import contact_message
from framework.pages.contact_page import ContactPage

pytestmark = [pytest.mark.ui, pytest.mark.regression]


@pytest.mark.req("REQ-CONTACT-01")
@pytest.mark.risk("RSK-06")
@pytest.mark.smoke
def test_valid_submission_returns_reference(contact_page: ContactPage, fake: Faker) -> None:
    contact_page.open()
    contact_page.fill(contact_message(fake))
    contact_page.submit()
    expect(contact_page.confirmation).to_contain_text("Message received")
    expect(contact_page.reference).to_have_text(re.compile(r"^REF-[0-9A-F]{8}$"))


@pytest.mark.req("REQ-CONTACT-02")
def test_empty_submission_shows_all_errors(contact_page: ContactPage) -> None:
    contact_page.open()
    contact_page.submit()
    expect(contact_page.alert).to_have_text("Please fix the errors below.")
    expect(contact_page.page.locator("#name-error")).to_have_text("Name is required.")
    expect(contact_page.page.locator("#email-error")).to_have_text("Enter a valid email address.")
    expect(contact_page.page.locator("#topic-error")).to_have_text("Choose a topic.")
    expect(contact_page.page.locator("#message-error")).to_have_text("Message must be at least 10 characters.")
    expect(contact_page.field("Email")).to_have_attribute("aria-invalid", "true")


@pytest.mark.req("REQ-CONTACT-02")
@pytest.mark.parametrize(
    "email",
    ["plainaddress", "a@b", "a b@c.com", "@example.com", "!@!.", "!@!." + "!." * 1000],
)
def test_invalid_email_rejected_and_input_preserved(contact_page: ContactPage, fake: Faker, email: str) -> None:
    msg = contact_message(fake)
    contact_page.open()
    contact_page.fill(msg)
    contact_page.field("Email").fill(email)
    contact_page.submit()
    expect(contact_page.page.locator("#email-error")).to_be_visible()
    expect(contact_page.field("Name")).to_have_value(msg.name)
    expect(contact_page.field("Message")).to_have_value(msg.message)


@pytest.mark.req("REQ-CONTACT-03")
@pytest.mark.parametrize(("length", "accepted"), [(1, True), (50, True), (51, False)])
def test_name_length_boundary(contact_page: ContactPage, fake: Faker, length: int, accepted: bool) -> None:
    contact_page.open()
    contact_page.fill(contact_message(fake))
    contact_page.field("Name").fill("x" * length)
    contact_page.submit()
    if accepted:
        expect(contact_page.confirmation).to_be_visible()
    else:
        expect(contact_page.page.locator("#name-error")).to_have_text("Name must be 50 characters or fewer.")


@pytest.mark.req("REQ-CONTACT-03")
@pytest.mark.parametrize(("length", "accepted"), [(9, False), (10, True)])
def test_message_min_length_boundary(contact_page: ContactPage, fake: Faker, length: int, accepted: bool) -> None:
    contact_page.open()
    contact_page.fill(contact_message(fake))
    contact_page.field("Message").fill("m" * length)
    contact_page.submit()
    expect(contact_page.page.locator("#message-error")).to_have_count(0 if accepted else 1)
