from http import HTTPStatus
from uuid import uuid4

import httpx
import pytest

from app.api.dependencies import get_current_actor, get_order_service
from app.core.middleware import REQUEST_ID_HEADER
from app.domains.rbac.permissions import PermissionCode
from app.main import create_app
from app.services.authorization import CurrentActor


async def request(app, method: str, path: str, **kwargs) -> httpx.Response:
    cookies = kwargs.pop("cookies", None)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        if cookies:
            client.cookies.update(cookies)
        return await client.request(method, path, **kwargs)


def actor_for(*permissions: str) -> CurrentActor:
    return CurrentActor(user_id=uuid4(), tenant_id=uuid4(), permissions=frozenset(permissions))


def test_ordering_routes_are_registered() -> None:
    paths = set(create_app().openapi()["paths"])

    assert "/api/v1/pricing" in paths
    assert "/api/v1/orders" in paths
    assert "/api/v1/orders/{order_id}/allocate" in paths
    assert "/api/v1/orders/availability" in paths
    assert "/api/v1/orders/credit" in paths


@pytest.mark.anyio
async def test_order_list_requires_permission_and_returns_request_id() -> None:
    app = create_app()
    app.dependency_overrides[get_current_actor] = lambda: actor_for()
    response = await request(app, "GET", "/api/v1/orders")
    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.headers[REQUEST_ID_HEADER]

    app.dependency_overrides[get_current_actor] = lambda: actor_for(PermissionCode.ORDERS_READ)
    response = await request(app, "GET", "/api/v1/orders")
    assert response.status_code != HTTPStatus.FORBIDDEN
    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_order_mutation_requires_csrf_with_cookie_auth() -> None:
    app = create_app()
    app.dependency_overrides[get_current_actor] = lambda: actor_for(PermissionCode.ORDERS_MANAGE)
    app.dependency_overrides[get_order_service] = lambda: object()
    response = await request(
        app,
        "POST",
        "/api/v1/orders",
        cookies={"pharma_session": "session-present"},
        json={"pharmacy_id": str(uuid4()), "lines": [{"product_id": str(uuid4()), "quantity": 1}]},
    )
    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json()["error"]["code"] == "csrf_failed"
    app.dependency_overrides.clear()
