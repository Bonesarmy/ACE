from __future__ import annotations

from framework.pages.base import BasePage


class LoginPage(BasePage):
    path = "/login"

    def login(self, username: str, password: str) -> None:
        self.page.get_by_label("Username").fill(username)
        self.page.get_by_label("Password").fill(password)
        self.page.get_by_role("button", name="Log in").click()
