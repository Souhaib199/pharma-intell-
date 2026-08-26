from dataclasses import fields
from http import HTTPStatus
from typing import Annotated
from uuid import uuid4

import httpx
import pytest
from fastapi import Depends

from app.api.dependencies import get_current_actor, require_permission
from app.core.middleware import REQUEST_ID_HEADER
from app.domains.rbac.permissions import PermissionCode
from app.main import create_app
from app.services.authorization import CurrentActor


@pytest.fixture
def authorization_app():
    app = create_app()
    protected_dependency = require_permission(PermissionCode.USERS_READ)

    @app.get("/test/protected")
    async def protected(
        actor: Annotated[CurrentActor, Depends(protected_dependency)],
    ):
        return {"tenant_id": str(actor.tenant_id)}

    yield app
    app.dependency_overrides.clear()


async def _get(app, path: str, headers: dict[str, str] | None = None) -> httpx.Response:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.get(path, headers=headers)


def _actor(*, permissions: frozenset[str] = frozenset(), is_active: bool = True) -> CurrentActor:
    return CurrentActor(
        user_id=uuid4(),
        tenant_id=uuid4(),
        permissions=permissions,
        is_active=is_active,
    )


@pytest.mark.anyio
async def test_missing_actor_is_unauthenticated_with_request_id(authorization_app) -> None:
    response = await _get(authorization_app, "/test/protected")

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json()["error"] == {
        "code": "unauthenticated",
        "message": "Authentication required",
        "request_id": response.headers[REQUEST_ID_HEADER],
    }


@pytest.mark.anyio
async def test_actor_without_permission_is_forbidden_with_request_id(authorization_app) -> None:
    authorization_app.dependency_overrides[get_current_actor] = lambda: _actor()

    response = await _get(authorization_app, "/test/protected")

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json()["error"]["code"] == "forbidden"
    assert response.json()["error"]["request_id"] == response.headers[REQUEST_ID_HEADER]


@pytest.mark.anyio
async def test_actor_with_permission_reaches_protected_handler(authorization_app) -> None:
    actor = _actor(permissions=frozenset({PermissionCode.USERS_READ}))
    authorization_app.dependency_overrides[get_current_actor] = lambda: actor

    response = await _get(authorization_app, "/test/protected")

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"tenant_id": str(actor.tenant_id)}


@pytest.mark.anyio
async def test_inactive_actor_is_forbidden(authorization_app) -> None:
    authorization_app.dependency_overrides[get_current_actor] = lambda: _actor(
        permissions=frozenset({PermissionCode.USERS_READ}),
        is_active=False,
    )

    response = await _get(authorization_app, "/test/protected")

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json()["error"]["message"] == "Access denied"


@pytest.mark.anyio
async def test_missing_tenant_context_is_unauthenticated(authorization_app) -> None:
    actor = CurrentActor(user_id=uuid4(), tenant_id=None)
    authorization_app.dependency_overrides[get_current_actor] = lambda: actor

    response = await _get(authorization_app, "/test/protected")

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json()["error"]["code"] == "unauthenticated"


def test_permission_requirement_uses_registered_codes() -> None:
    require_permission(PermissionCode.USERS_MANAGE)

    with pytest.raises(ValueError, match="not registered"):
        require_permission("unknown.manage")


def test_current_actor_contains_only_authorization_context() -> None:
    actor_fields = {field.name for field in fields(CurrentActor)}

    assert actor_fields == {"user_id", "tenant_id", "permissions", "is_active"}
    assert "email" not in actor_fields
    assert "first_name" not in actor_fields
    assert "last_name" not in actor_fields


@pytest.mark.anyio
async def test_dependency_override_is_the_authentication_extension_point(authorization_app) -> None:
    actor = _actor(permissions=frozenset({PermissionCode.USERS_READ}))
    calls = 0

    async def override_actor() -> CurrentActor:
        nonlocal calls
        calls += 1
        return actor

    authorization_app.dependency_overrides[get_current_actor] = override_actor

    response = await _get(authorization_app, "/test/protected")

    assert response.status_code == HTTPStatus.OK
    assert calls == 1
