"""Thin wrapper over Playwright's APIRequestContext for the Demo API."""

from __future__ import annotations

from typing import Any

from playwright.sync_api import APIRequestContext, APIResponse

from framework.api.models import Item, TokenResponse
from framework.utils.redact import register_secret


def _register_issued_token(resp: APIResponse) -> None:
    """Every token the API issues is a runtime secret: masked in reports, Allure and traces (T-009)."""
    if not resp.ok:
        return
    try:
        body = resp.json()
    except ValueError:  # not JSON: nothing issued
        return
    if isinstance(body, dict) and isinstance(body.get("token"), str):
        register_secret(body["token"])


class ItemsApi:
    def __init__(self, request: APIRequestContext) -> None:
        self.request = request

    def token(self, username: str, password: str) -> APIResponse:
        resp = self.request.post("/api/auth/token", data={"username": username, "password": password})
        _register_issued_token(resp)
        return resp

    def login(self, username: str, password: str) -> str:
        resp = self.token(username, password)
        assert resp.status == 200, f"token request failed: {resp.status}"
        return TokenResponse.model_validate(resp.json()).token

    @staticmethod
    def _auth(token: str | None) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"} if token else {}

    def list(self, **params: Any) -> APIResponse:
        return self.request.get("/api/items", params=params or None)

    def get(self, item_id: int) -> APIResponse:
        return self.request.get(f"/api/items/{item_id}")

    def create(self, payload: Any, token: str | None) -> APIResponse:
        return self.request.post("/api/items", data=payload, headers=self._auth(token))

    def delete(self, item_id: int, token: str | None) -> APIResponse:
        return self.request.delete(f"/api/items/{item_id}", headers=self._auth(token))

    def create_item(self, payload: dict[str, Any], token: str) -> Item:
        resp = self.create(payload, token)
        assert resp.status == 201, f"create failed: {resp.status} {resp.text()}"
        return Item.model_validate(resp.json())
