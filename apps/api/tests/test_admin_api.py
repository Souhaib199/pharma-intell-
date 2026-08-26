from http import HTTPStatus
from uuid import UUID, uuid4

import httpx
import pytest

from app.api.dependencies import get_administration_service, get_current_actor
from app.core.middleware import REQUEST_ID_HEADER
from app.db.mixins import utc_now
from app.domains.rbac.permissions import PermissionCode
from app.domains.tenants.models import Tenant, TenantStatus
from app.domains.users.models import User, UserStatus
from app.main import create_app
from app.services.administration import AdministrationNotFound, AdministrationValidation
from app.services.authorization import CurrentActor


class CommitSession:
    async def commit(self) -> None:
        return None


def build_tenant(tenant_id: UUID) -> Tenant:
    now = utc_now()
    return Tenant(
        id=tenant_id,
        legal_name="Pharma Intelligence SARL",
        display_name="Pharma Intelligence",
        slug="pharma-intelligence",
        status=TenantStatus.ACTIVE.value,
        country_code="DZ",
        default_currency_code="DZD",
        default_timezone="Africa/Algiers",
        created_at=now,
        updated_at=now,
    )


def build_user(tenant_id: UUID) -> User:
    now = utc_now()
    return User(
        id=uuid4(),
        tenant_id=tenant_id,
        email="operator@example.com",
        normalized_email="operator@example.com",
        first_name="Tenant",
        last_name="Operator",
        status=UserStatus.ACTIVE.value,
        created_at=now,
        updated_at=now,
    )


class FakeAdministrationService:
    def __init__(self, tenant: Tenant, user: User) -> None:
        self.session = CommitSession()
        self.tenant = tenant
        self.user = user
        self.calls: list[tuple[str, tuple]] = []

    async def get_tenant(self, tenant_id: UUID) -> Tenant:
        self.calls.append(("get_tenant", (tenant_id,)))
        return self.tenant

    async def update_tenant(self, tenant_id: UUID, data):
        self.calls.append(("update_tenant", (tenant_id, data)))
        self.tenant.display_name = data.display_name or self.tenant.display_name
        return self.tenant

    async def get_user(self, tenant_id: UUID, user_id: UUID) -> User:
        self.calls.append(("get_user", (tenant_id, user_id)))
        if tenant_id != self.user.tenant_id or user_id != self.user.id:
            raise AdministrationNotFound
        return self.user

    async def list_users(self, tenant_id: UUID, **kwargs):
        self.calls.append(("list_users", (tenant_id, kwargs)))
        from app.services.administration import UserPageResult

        return UserPageResult([self.user], kwargs["page"], kwargs["page_size"], 1)

    async def create_user(self, tenant_id: UUID, data):
        self.calls.append(("create_user", (tenant_id, data)))
        return self.user

    async def list_permissions(self):
        from app.schemas.admin import AdminPermissionRead

        return [AdminPermissionRead(code="users.read", description="Read users")]

    async def assign_permission(self, tenant_id: UUID, role_id: UUID, permission_code: str):
        raise AdministrationValidation("Permission code is not registered.")


def actor_for(tenant_id: UUID, *permissions: str) -> CurrentActor:
    return CurrentActor(
        user_id=uuid4(),
        tenant_id=tenant_id,
        permissions=frozenset(permissions),
    )


async def request(app, method: str, path: str, **kwargs) -> httpx.Response:
    cookies = kwargs.pop("cookies", None)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        if cookies:
            client.cookies.update(cookies)
        return await client.request(method, path, **kwargs)


@pytest.fixture
def admin_app():
    app = create_app()
    tenant_id = uuid4()
    service = FakeAdministrationService(build_tenant(tenant_id), build_user(tenant_id))
    app.dependency_overrides[get_administration_service] = lambda: service
    yield app, service, tenant_id
    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_admin_tenant_scope_comes_from_current_actor(admin_app) -> None:
    app, service, tenant_id = admin_app
    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        tenant_id, PermissionCode.TENANT_READ
    )

    response = await request(app, "GET", "/api/v1/admin/tenant")

    assert response.status_code == HTTPStatus.OK
    assert response.json()["id"] == str(tenant_id)
    assert service.calls == [("get_tenant", (tenant_id,))]


@pytest.mark.anyio
async def test_admin_route_requires_permission(admin_app) -> None:
    app, _, tenant_id = admin_app
    app.dependency_overrides[get_current_actor] = lambda: actor_for(tenant_id)

    response = await request(app, "GET", "/api/v1/admin/tenant")

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json()["error"]["code"] == "forbidden"


@pytest.mark.anyio
async def test_admin_route_requires_authentication(admin_app) -> None:
    response = await request(admin_app[0], "GET", "/api/v1/admin/tenant")

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json()["error"]["code"] == "unauthenticated"


@pytest.mark.anyio
async def test_admin_mutation_requires_csrf_for_cookie_auth(admin_app) -> None:
    app, _, tenant_id = admin_app
    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        tenant_id, PermissionCode.TENANT_MANAGE
    )

    response = await request(
        app,
        "PATCH",
        "/api/v1/admin/tenant",
        cookies={"pharma_session": "session-token", "pharma_csrf": "cookie-token"},
        json={"display_name": "Updated"},
    )

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json()["error"]["code"] == "csrf_failed"


@pytest.mark.anyio
async def test_admin_user_create_never_returns_initial_password(admin_app) -> None:
    app, service, tenant_id = admin_app
    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        tenant_id, PermissionCode.USERS_MANAGE
    )

    response = await request(
        app,
        "POST",
        "/api/v1/admin/users",
        cookies={"pharma_session": "session-token", "pharma_csrf": "cookie-token"},
        headers={"X-CSRF-Token": "cookie-token"},
        json={
            "email": "new-user@example.com",
            "first_name": "New",
            "last_name": "User",
            "password": "correct horse battery staple",
        },
    )

    assert response.status_code == HTTPStatus.CREATED
    assert "password" not in response.json()
    assert "correct horse battery staple" not in response.text
    assert service.calls[-1][0] == "create_user"
    assert service.calls[-1][1][0] == tenant_id


@pytest.mark.anyio
async def test_cross_tenant_user_id_returns_generic_not_found(admin_app) -> None:
    app, service, tenant_id = admin_app
    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        tenant_id, PermissionCode.USERS_READ
    )

    response = await request(app, "GET", f"/api/v1/admin/users/{uuid4()}")

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.json()["error"]["message"] == "Resource not found"
    assert str(service.user.tenant_id) not in response.text


@pytest.mark.anyio
async def test_invalid_permission_code_is_a_client_error(admin_app) -> None:
    app, service, tenant_id = admin_app
    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        tenant_id, PermissionCode.ROLES_MANAGE
    )

    response = await request(
        app,
        "POST",
        f"/api/v1/admin/roles/{uuid4()}/permissions/inventory.manage",
        cookies={"pharma_session": "session-token", "pharma_csrf": "cookie-token"},
        headers={"X-CSRF-Token": "cookie-token"},
    )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert response.json()["error"]["code"] == "validation_error"
    assert service.calls == []


@pytest.mark.anyio
async def test_pagination_is_bounded_and_permission_catalog_is_protected(admin_app) -> None:
    app, _, tenant_id = admin_app
    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        tenant_id, PermissionCode.USERS_READ
    )

    too_large = await request(app, "GET", "/api/v1/admin/users?page_size=101")
    assert too_large.status_code == HTTPStatus.UNPROCESSABLE_ENTITY

    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        tenant_id, PermissionCode.ROLES_READ
    )
    permissions = await request(app, "GET", "/api/v1/admin/permissions")

    assert permissions.status_code == HTTPStatus.OK
    assert permissions.json() == [{"code": "users.read", "description": "Read users"}]


def test_admin_routes_are_registered() -> None:
    app = create_app()
    paths = set(app.openapi()["paths"])

    assert "/api/v1/admin/tenant" in paths
    assert "/api/v1/admin/users" in paths
    assert "/api/v1/admin/roles" in paths
    assert "/api/v1/admin/permissions" in paths
    assert "/api/v1/admin/users/{user_id}/roles" in paths
    assert REQUEST_ID_HEADER == "X-Request-ID"
