"""Items API tests via Playwright APIRequestContext (DEMO APP, contract at /openapi.json)."""

from typing import Any

import pytest
from faker import Faker

from framework.api.client import ItemsApi
from framework.api.models import ErrorResponse, Item, ItemPage
from framework.config.settings import Settings
from framework.data.factories import item_payload

pytestmark = [pytest.mark.api, pytest.mark.regression]


@pytest.mark.req("REQ-API-07")
def test_openapi_contract_lists_used_endpoints(items_api: ItemsApi) -> None:
    resp = items_api.request.get("/openapi.json")
    assert resp.status == 200
    paths = resp.json()["paths"]
    assert {"/api/items", "/api/items/{id}", "/api/auth/token", "/api/health"} <= set(paths)


@pytest.mark.req("REQ-API-02")
@pytest.mark.risk("RSK-05")
def test_list_items_schema_and_headers(items_api: ItemsApi) -> None:
    resp = items_api.list()
    assert resp.status == 200
    assert resp.headers["content-type"].startswith("application/json")
    body = ItemPage.model_validate(resp.json())
    assert body.page == 1
    assert body.page_size == 10
    assert body.total >= len(body.items)


@pytest.mark.req("REQ-API-02")
def test_pagination_pages_do_not_overlap(items_api: ItemsApi) -> None:
    p1 = ItemPage.model_validate(items_api.list(page=1, page_size=2).json())
    p2 = ItemPage.model_validate(items_api.list(page=2, page_size=2).json())
    assert len(p1.items) == 2
    assert {i.id for i in p1.items}.isdisjoint({i.id for i in p2.items})


@pytest.mark.req("REQ-API-02")
@pytest.mark.parametrize("params", [{"page": 0}, {"page_size": 0}, {"page_size": 101}, {"page": "abc"}])
def test_invalid_pagination_rejected(items_api: ItemsApi, params: dict[str, Any]) -> None:
    resp = items_api.list(**params)
    assert resp.status == 400
    assert ErrorResponse.model_validate(resp.json()).error == "invalid_pagination"


@pytest.mark.req("REQ-API-02")
def test_page_size_upper_boundary_accepted(items_api: ItemsApi) -> None:
    assert items_api.list(page_size=100).status == 200


@pytest.mark.req("REQ-API-03")
@pytest.mark.risk("RSK-04")
@pytest.mark.critical
def test_create_and_read_back_item(items_api: ItemsApi, user_token: str, fake: Faker, created_items: list[int]) -> None:
    payload = item_payload(fake)
    resp = items_api.create(payload.as_json(), user_token)
    assert resp.status == 201
    item = Item.model_validate(resp.json())
    created_items.append(item.id)
    assert resp.headers["location"] == f"/api/items/{item.id}"
    fetched = Item.model_validate(items_api.get(item.id).json())
    assert fetched == item
    assert (fetched.name, fetched.price) == (payload.name, payload.price)


@pytest.mark.req("REQ-API-03")
@pytest.mark.risk("RSK-04")
@pytest.mark.security
@pytest.mark.parametrize("token", [None, "not-a-real-token"], ids=["missing", "invalid"])
def test_create_requires_valid_token(items_api: ItemsApi, fake: Faker, token: str | None) -> None:
    resp = items_api.create(item_payload(fake).as_json(), token)
    assert resp.status == 401
    assert resp.json() == {"error": "unauthorized"}


@pytest.mark.req("REQ-API-04")
@pytest.mark.parametrize(
    "payload",
    [
        {"name": "", "price": 1},
        {"name": "x" * 101, "price": 1},
        {"name": "ok", "price": -0.01},
        {"name": "ok", "price": 1_000_000.01},
        {"name": "ok", "price": "1"},
        {"name": "ok", "price": True},
        {"price": 1},
    ],
    ids=["empty-name", "name-101", "negative-price", "price-over-max", "price-string", "price-bool", "no-name"],
)
def test_create_validation_errors(items_api: ItemsApi, user_token: str, payload: dict[str, Any]) -> None:
    resp = items_api.create(payload, user_token)
    assert resp.status == 422
    assert ErrorResponse.model_validate(resp.json()).error == "validation_error"


@pytest.mark.req("REQ-API-04")
@pytest.mark.parametrize("payload", [{"name": "x" * 100, "price": 0}, {"name": "y", "price": 1_000_000}])
def test_create_boundary_values_accepted(
    items_api: ItemsApi, user_token: str, payload: dict[str, Any], created_items: list[int]
) -> None:
    resp = items_api.create(payload, user_token)
    assert resp.status == 201
    created_items.append(resp.json()["id"])


@pytest.mark.req("REQ-API-04")
def test_create_rejects_non_json_body(items_api: ItemsApi, user_token: str) -> None:
    resp = items_api.request.post(
        "/api/items", data="not json", headers={"Authorization": f"Bearer {user_token}", "Content-Type": "text/plain"}
    )
    assert resp.status == 400


@pytest.mark.req("REQ-API-06")
def test_get_missing_item_returns_404(items_api: ItemsApi) -> None:
    resp = items_api.get(999_999)
    assert resp.status == 404
    assert resp.json() == {"error": "not_found"}


@pytest.mark.req("REQ-API-05")
@pytest.mark.risk("RSK-04")
@pytest.mark.security
def test_user_cannot_delete_another_users_item(
    items_api: ItemsApi, admin_token: str, user_token: str, fake: Faker, created_items: list[int]
) -> None:
    item = items_api.create_item(item_payload(fake).as_json(), admin_token)
    created_items.append(item.id)
    assert items_api.delete(item.id, user_token).status == 403
    assert items_api.get(item.id).status == 200


@pytest.mark.req("REQ-API-05")
def test_owner_can_delete_own_item(items_api: ItemsApi, user_token: str, fake: Faker) -> None:
    item = items_api.create_item(item_payload(fake).as_json(), user_token)
    assert items_api.delete(item.id, user_token).status == 204
    assert items_api.get(item.id).status == 404


@pytest.mark.req("REQ-API-08")
@pytest.mark.risk("RSK-02")
@pytest.mark.parametrize(
    ("username", "password"), [("standard_user", "bad"), ("locked_user", "Demo-Pass-123")], ids=["bad-pw", "locked"]
)
def test_token_rejected_for_bad_credentials(items_api: ItemsApi, username: str, password: str) -> None:
    resp = items_api.token(username, password)
    assert resp.status == 401
    assert "token" not in resp.json()


@pytest.mark.req("REQ-API-08")
def test_token_issued_for_valid_credentials(items_api: ItemsApi, settings: Settings) -> None:
    resp = items_api.token(settings.standard_user, settings.standard_password)
    assert resp.status == 200
    assert resp.json()["token_type"] == "Bearer"


@pytest.mark.req("REQ-API-02")
@pytest.mark.risk("RSK-05")
def test_page_beyond_last_returns_empty_list(items_api: ItemsApi) -> None:
    first = ItemPage.model_validate(items_api.list(page=1, page_size=100).json())
    beyond = ItemPage.model_validate(items_api.list(page=first.total // 100 + 2, page_size=100).json())
    assert beyond.items == []
    assert beyond.total == first.total


@pytest.mark.req("REQ-API-03")
@pytest.mark.risk("RSK-04")
@pytest.mark.security
@pytest.mark.parametrize("token", [None, "not-a-real-token"])
def test_delete_requires_valid_token(
    items_api: ItemsApi, user_token: str, fake: Faker, created_items: list[int], token: str | None
) -> None:
    item = items_api.create_item(item_payload(fake).as_json(), user_token)
    created_items.append(item.id)
    assert items_api.delete(item.id, token).status == 401
    assert items_api.get(item.id).status == 200


@pytest.mark.req("REQ-API-05")
@pytest.mark.risk("RSK-04")
def test_admin_can_delete_any_users_item(items_api: ItemsApi, admin_token: str, user_token: str, fake: Faker) -> None:
    item = items_api.create_item(item_payload(fake).as_json(), user_token)
    assert items_api.delete(item.id, admin_token).status in (200, 204)
    assert items_api.get(item.id).status == 404
