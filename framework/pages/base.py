from __future__ import annotations

from playwright.sync_api import Locator, Page

from framework.components.nav import MainNav


class BasePage:
    path = "/"

    def __init__(self, page: Page) -> None:
        self.page = page
        self.nav = MainNav(page)

    def open(self) -> None:
        self.page.goto(self.path)

    @property
    def heading(self) -> Locator:
        return self.page.get_by_role("heading", level=1)

    @property
    def alert(self) -> Locator:
        return self.page.get_by_role("alert")
