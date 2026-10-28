from __future__ import annotations

from playwright.sync_api import Locator

from framework.pages.base import BasePage


class CataloguePage(BasePage):
    path = "/catalogue"

    def search(self, term: str) -> None:
        self.page.get_by_label("Search items").fill(term)
        self.page.get_by_role("button", name="Search").click()

    @property
    def rows(self) -> Locator:
        return self.page.get_by_role("table", name="Items").locator("tbody tr")

    @property
    def count(self) -> Locator:
        return self.page.get_by_test_id("count")
