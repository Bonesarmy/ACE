"""CI-hold procedure (d) probe: holds the pytest step open so a superseding push lands during pytest.

Throwaway branch ci-hold-pr only. Never merge. DEMO APP.
"""

import pytest
from playwright.sync_api import Page, expect

from framework.pages.contact_page import ContactPage


@pytest.mark.req("REQ-CONTACT-01")
@pytest.mark.risk("RSK-06")
@pytest.mark.smoke
def test_ci_hold_probe_waits_on_page_condition(contact_page: ContactPage, page: Page) -> None:
    contact_page.open()
    # A web-first wait on an element the demo app never renders: keeps pytest busy for up to 4 minutes.
    expect(page.get_by_test_id("ci-hold-probe-never-rendered")).to_be_visible(timeout=240_000)
