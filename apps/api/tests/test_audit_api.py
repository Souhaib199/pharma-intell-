from http import HTTPStatus
from uuid import UUID, uuid4

import httpx
import pytest

from app.api.dependencies import get_audit_service, get_current_actor
from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.audit.models import AuditEvent
from app.domains.rbac.permissions import PermissionCode
from app.main import create_app
from app.services.audit import AuditNotFound, AuditPageResult
from app.services.authorization import CurrentActor


def actor_for(tenant_id: UUID, *permissions: str) -> CurrentActor:
    return CurrentActor(
        user_id=uuid4(),
        tenant_id=tenant_id,
        permissions=frozenset(permissions),
    )


def build_event(tenant_id: UUID, actor_user_id: UUID) -> AuditEvent:
    return AuditEvent(
        id=uuid4(),
        tenant_id=tenant_id,
        actor_user_id=actor_user_id,
        action_code=AuditActionCode.USER_CREATED.value,
        target_type="user",
        target_id=uuid4(),
        request_id=str(uuid4()),
        occurred_at=utc_now(),
        event_metadata={},
    )


class FakeAuditService:
    def __init__(self, event: AuditEvent) -> None:
        self.event = event
        self.calls: list[tuple[str, UUID]] = []

    async def list_tenant_events(self, tenant_id: UUID, **kwargs):
        self.calls.append(("list", tenant_id))
        return AuditPageResult([self.event], kwargs["page"], kwargs["page_size"], 1)

    async def get_tenant_event(self, tenant_id: UUID, event_id: UUID):
        self.calls.append(("get", tenant_id))
        if tenant_id != self.event.tenant_id or event_id != self.event.id:
            raise AuditNotFound
        return self.event


async def request(app, method: str, path: str) -> httpx.Response:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.request(method, path)


@pytest.fixture
def audit_app():
    app = create_app()
    tenant_id = uuid4()
    event = build_event(tenant_id, uuid4())
    service = FakeAuditService(event)
    app.dependency_overrides[get_audit_service] = lambda: service
    yield app, service, tenant_id, event
    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_audit_read_requires_authentication(audit_app) -> None:
    response = await request(audit_app[0], "GET", "/api/v1/admin/audit-events")

    assert response.status_code == HTTPStatus.UNAUTHORIZED


@pytest.mark.anyio
async def test_audit_read_requires_audit_permission(audit_app) -> None:
    app, _, tenant_id, _ = audit_app
    app.dependency_overrides[get_current_actor] = lambda: actor_for(tenant_id)

    response = await request(app, "GET", "/api/v1/admin/audit-events")

    assert response.status_code == HTTPStatus.FORBIDDEN


@pytest.mark.anyio
async def test_audit_read_is_tenant_scoped_and_paginated(audit_app) -> None:
    app, service, tenant_id, event = audit_app
    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        tenant_id, PermissionCode.AUDIT_READ
    )

    response = await request(app, "GET", "/api/v1/admin/audit-events?page=2&page_size=10")

    assert response.status_code == HTTPStatus.OK
    assert response.json()["page"] == 2
    assert response.json()["items"][0]["action_code"] == "user.created"
    assert response.json()["items"][0]["metadata"] == {}
    assert service.calls == [("list", tenant_id)]
    assert str(event.actor_user_id) in response.text


@pytest.mark.anyio
async def test_cross_tenant_audit_event_returns_generic_not_found(audit_app) -> None:
    app, service, _, event = audit_app
    other_tenant_id = uuid4()
    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        other_tenant_id, PermissionCode.AUDIT_READ
    )

    response = await request(app, "GET", f"/api/v1/admin/audit-events/{event.id}")

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.json()["error"]["message"] == "Resource not found"
    assert str(event.tenant_id) not in response.text
    assert service.calls == [("get", other_tenant_id)]


def test_audit_api_is_read_only() -> None:
    app = create_app()
    methods_by_path = {
        path: set(operation)
        for path, operation in (
            (path, app.openapi()["paths"][path]) for path in app.openapi()["paths"]
        )
        if path.startswith("/api/v1/admin/audit-events")
    }

    assert methods_by_path["/api/v1/admin/audit-events"] == {"get"}
    assert methods_by_path["/api/v1/admin/audit-events/{event_id}"] == {"get"}
