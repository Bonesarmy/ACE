from __future__ import annotations

from playwright.sync_api import Locator

from framework.pages.base import BasePage


class DashboardPage(BasePage):
    path = "/dashboard"

    @property
    def welcome(self) -> Locator:
        return self.page.get_by_test_id("welcome")
