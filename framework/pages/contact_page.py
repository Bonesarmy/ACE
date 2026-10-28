from __future__ import annotations

from playwright.sync_api import Locator

from framework.data.factories import ContactMessage
from framework.pages.base import BasePage


class ContactPage(BasePage):
    path = "/contact"

    def field(self, label: str) -> Locator:
        return self.page.get_by_label(label, exact=True)

    def fill(self, msg: ContactMessage) -> None:
        self.field("Name").fill(msg.name)
        self.field("Email").fill(msg.email)
        self.field("Topic").select_option(msg.topic)
        self.field("Message").fill(msg.message)

    def submit(self) -> None:
        self.page.get_by_role("button", name="Send").click()

    @property
    def confirmation(self) -> Locator:
        return self.page.get_by_role("status")

    @property
    def reference(self) -> Locator:
        return self.page.get_by_test_id("ref")
