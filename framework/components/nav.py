from __future__ import annotations

from playwright.sync_api import Locator, Page


class MainNav:
    """Shared header navigation component."""

    def __init__(self, page: Page) -> None:
        self.root = page.get_by_role("navigation", name="Main")

    def link(self, name: str) -> Locator:
        return self.root.get_by_role("link", name=name, exact=True)

    def go(self, name: str) -> None:
        self.link(name).click()
