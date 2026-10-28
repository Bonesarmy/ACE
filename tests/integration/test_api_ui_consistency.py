"""API -> UI data consistency across the server boundary (DEMO APP, live, not mocked)."""

import pytest
from faker import Faker
from playwright.sync_api import Page, expect

from framework.api.client import ItemsApi
from framework.data.factories import item_payload
from framework.pages.catalogue_page import CataloguePage

pytestmark = [pytest.mark.integration, pytest.mark.regression, pytest.mark.ui]


@pytest.mark.req("REQ-CAT-01")
@pytest.mark.risk("RSK-07")
def test_item_created_via_api_is_searchable_in_ui(
    page: Page, items_api: ItemsApi, user_token: str, fake: Faker, created_items: list[int]
) -> None:
    payload = item_payload(fake)
    item = items_api.create_item(payload.as_json(), user_token)
    created_items.append(item.id)
    cat = CataloguePage(page)
    cat.open()
    cat.search(payload.name)
    expect(cat.rows).to_have_count(1)
    expect(cat.rows.first.get_by_role("cell")).to_have_text([str(item.id), payload.name, f"{payload.price:.2f}"])
    expect(cat.count).to_have_text("1 result(s)")


@pytest.mark.req("REQ-CAT-01")
@pytest.mark.risk("RSK-07")
def test_item_deleted_via_api_disappears_from_ui(page: Page, items_api: ItemsApi, user_token: str, fake: Faker) -> None:
    payload = item_payload(fake)
    item = items_api.create_item(payload.as_json(), user_token)
    assert items_api.delete(item.id, user_token).status == 204
    cat = CataloguePage(page)
    cat.open()
    cat.search(payload.name)
    expect(cat.rows).to_have_count(0)


@pytest.mark.req("REQ-CAT-02")
def test_route_mocked_api_contract_is_labelled_mock(page: Page) -> None:
    """MOCKED contract test (page.route) - proves stubbing works; NOT live integration evidence."""
    page.route("**/api/health", lambda route: route.fulfill(status=503, json={"status": "down"}))
    page.goto("/")
    status = page.evaluate("fetch('/api/health').then(r => r.status)")
    assert status == 503
