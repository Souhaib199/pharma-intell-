from http import HTTPStatus
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import httpx
import pytest

from app.api.dependencies import get_current_actor, get_inventory_service
from app.core.middleware import REQUEST_ID_HEADER
from app.db.mixins import utc_now
from app.domains.inventory.models import Warehouse
from app.domains.inventory.service import WarehousePageResult
from app.domains.rbac.permissions import PermissionCode
from app.main import create_app
from app.services.authorization import CurrentActor


class CommitSession:
    async def commit(self) -> None:
        return None


def actor_for(tenant_id: UUID, *permissions: str) -> CurrentActor:
    return CurrentActor(user_id=uuid4(), tenant_id=tenant_id, permissions=frozenset(permissions))


def build_warehouse(tenant_id: UUID) -> Warehouse:
    now = utc_now()
    return Warehouse(
        id=uuid4(),
        tenant_id=tenant_id,
        warehouse_code="WH-001",
        name="Main warehouse",
        country_code="DZ",
        status="active",
        created_at=now,
        updated_at=now,
    )


async def request(app, method: str, path: str, **kwargs) -> httpx.Response:
    cookies = kwargs.pop("cookies", None)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        if cookies:
            client.cookies.update(cookies)
        return await client.request(method, path, **kwargs)


@pytest.fixture
def inventory_app():
    app = create_app()
    tenant_id = uuid4()
    warehouse = build_warehouse(tenant_id)
    service = type("FakeInventoryService", (), {})()
    service.list_warehouses = AsyncMock(
        return_value=WarehousePageResult(
            [type("WarehouseRecord", (), {"warehouse": warehouse, "location_count": 2})()],
            1,
            25,
            1,
        )
    )
    service.session = CommitSession()
    app.dependency_overrides[get_inventory_service] = lambda: service
    yield app, service, tenant_id
    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_inventory_list_is_tenant_scoped_and_returns_request_id(inventory_app) -> None:
    app, service, tenant_id = inventory_app
    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        tenant_id, PermissionCode.INVENTORY_READ
    )

    response = await request(app, "GET", "/api/v1/warehouses?page=1")

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.headers[REQUEST_ID_HEADER]

    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        tenant_id, PermissionCode.WAREHOUSES_READ
    )
    response = await request(app, "GET", "/api/v1/warehouses?page=1")

    assert response.status_code == HTTPStatus.OK
    assert response.json()["items"][0]["warehouse_code"] == "WH-001"
    assert service.list_warehouses.await_args.args[0] == tenant_id
    assert response.headers[REQUEST_ID_HEADER]


@pytest.mark.anyio
async def test_inventory_mutation_requires_csrf_for_cookie_auth(inventory_app) -> None:
    app, _, tenant_id = inventory_app
    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        tenant_id, PermissionCode.WAREHOUSES_MANAGE
    )

    response = await request(
        app,
        "POST",
        "/api/v1/warehouses",
        cookies={"pharma_session": "session-present"},
        json={"warehouse_code": "WH-002", "name": "Second warehouse"},
    )

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json()["error"]["code"] == "csrf_failed"


def test_inventory_routes_are_registered() -> None:
    paths = set(create_app().openapi()["paths"])

    assert "/api/v1/inventory" in paths
    assert "/api/v1/inventory/receipts" in paths
    assert "/api/v1/inventory/batches/{batch_id}" in paths
    assert "/api/v1/warehouses/{warehouse_id}/locations" in paths
