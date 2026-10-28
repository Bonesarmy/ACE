"""Regression tests for defects found in exploratory session EXP-001 (DEMO APP)."""

import json

import pytest
from playwright.sync_api import Page, expect

from framework.api.client import ItemsApi

pytestmark = [pytest.mark.regression]


@pytest.mark.api
@pytest.mark.req("REQ-API-04")
@pytest.mark.parametrize("raw_price", ["NaN", "-Infinity"])
def test_non_finite_price_rejected(items_api: ItemsApi, user_token: str, raw_price: str) -> None:
    """DEF-003: price NaN was accepted (201) and echoed as invalid JSON."""
    body = '{"name": "exp-nan", "price": ' + raw_price + "}"
    resp = items_api.request.post(
        "/api/items",
        data=body.encode(),
        headers={"Authorization": f"Bearer {user_token}", "Content-Type": "application/json"},
    )
    assert resp.status == 422
    assert json.loads(resp.text())["error"] == "validation_error"


@pytest.mark.api
@pytest.mark.req("REQ-API-04")
def test_negative_zero_price_normalised(items_api: ItemsApi, user_token: str, created_items: list[int]) -> None:
    """DEF-004: -0.0 was stored and rendered as '-0.00'."""
    resp = items_api.create({"name": "exp-neg-zero", "price": -0.0}, user_token)
    assert resp.status == 201
    created_items.append(resp.json()["id"])
    assert '"price":-0.0' not in resp.text().replace(" ", "")


@pytest.mark.ui
@pytest.mark.req("REQ-CAT-01")
def test_catalogue_search_echoes_query_as_typed(page: Page) -> None:
    """DEF-005: the search box re-rendered the query lower-cased."""
    page.goto("/catalogue?q=WiDGet")
    expect(page.get_by_label("Search items")).to_have_value("WiDGet")


@pytest.mark.ui
@pytest.mark.req("REQ-NFR-RESP-01")
def test_long_item_name_does_not_overflow_320px(
    page: Page, items_api: ItemsApi, user_token: str, created_items: list[int]
) -> None:
    """DEF-006: a 100-char unbroken name caused horizontal scrolling at 320px."""
    item = items_api.create_item({"name": "x" * 100, "price": 1}, user_token)
    created_items.append(item.id)
    page.set_viewport_size({"width": 320, "height": 640})
    page.goto("/catalogue")
    assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
