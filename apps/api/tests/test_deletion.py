from http import HTTPStatus
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest

from app.api.dependencies import get_current_actor, get_deletion_service
from app.api.v1.admin._helpers import raise_deletion_error
from app.core.errors import ApplicationError
from app.core.middleware import REQUEST_ID_HEADER
from app.domains.audit.actions import AuditActionCode
from app.domains.catalog.models import Product
from app.domains.rbac.permissions import PermissionCode
from app.main import create_app
from app.services.authorization import CurrentActor
from app.services.deletion import DeletionBlocked, DeletionNotFound, DeletionService


class FakeResult:
    def __init__(self, record) -> None:
        self.record = record

    def scalar_one_or_none(self):
        return self.record


class FakeSession:
    def __init__(self, record, references=()) -> None:
        self.record = record
        self.references = list(references)
        self.deleted = []
        self.added = []
        self.execute = AsyncMock(return_value=FakeResult(record))

    async def scalar(self, _statement):
        return self.references.pop(0) if self.references else False

    def add(self, value) -> None:
        self.added.append(value)

    async def delete(self, value) -> None:
        self.deleted.append(value)

    async def flush(self) -> None:
        return None


def actor_for(tenant_id, *permissions: str) -> CurrentActor:
    return CurrentActor(user_id=uuid4(), tenant_id=tenant_id, permissions=frozenset(permissions))


async def request(app, method: str, path: str, **kwargs) -> httpx.Response:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.request(method, path, **kwargs)


@pytest.mark.anyio
async def test_unreferenced_vehicle_is_deleted_and_audited() -> None:
    tenant_id = uuid4()
    vehicle_id = uuid4()
    session = FakeSession(SimpleNamespace(id=vehicle_id))
    service = DeletionService(session, actor_user_id=uuid4(), request_id="request-1")

    await service.delete_vehicle(tenant_id, vehicle_id)

    assert session.deleted == [session.record]
    assert len(session.added) == 1
    assert session.added[0].action_code == AuditActionCode.VEHICLE_DELETED.value
    assert session.added[0].target_id == vehicle_id


@pytest.mark.anyio
async def test_unreferenced_warehouse_uses_audit_code() -> None:
    warehouse_id = uuid4()
    session = FakeSession(SimpleNamespace(id=warehouse_id))
    service = DeletionService(session, actor_user_id=uuid4(), request_id="request-warehouse")

    await service.delete_warehouse(uuid4(), warehouse_id)

    assert session.deleted == [session.record]
    assert session.added[0].action_code == AuditActionCode.WAREHOUSE_DELETED.value


@pytest.mark.anyio
async def test_referenced_product_is_blocked_before_delete_or_audit() -> None:
    session = FakeSession(SimpleNamespace(id=uuid4()), references=(True,))
    service = DeletionService(session, actor_user_id=uuid4(), request_id="request-2")

    with pytest.raises(DeletionBlocked, match="referenced by business history"):
        await service.delete_product(uuid4(), uuid4())

    assert session.deleted == []
    assert session.added == []


@pytest.mark.anyio
async def test_cross_tenant_record_is_not_found() -> None:
    session = FakeSession(None)
    service = DeletionService(session)

    with pytest.raises(DeletionNotFound):
        await service.delete_vehicle(uuid4(), uuid4())


def test_delete_errors_are_safe_application_errors() -> None:
    with pytest.raises(ApplicationError) as blocked:
        raise_deletion_error(DeletionBlocked("internal reference details"))
    assert blocked.value.code == "delete_blocked"
    assert "internal reference details" in blocked.value.message

    with pytest.raises(ApplicationError) as missing:
        raise_deletion_error(DeletionNotFound())
    assert missing.value.code == "not_found"
    assert missing.value.message == "Resource not found"


@pytest.mark.anyio
async def test_delete_route_requires_explicit_permission_and_returns_safe_block() -> None:
    app = create_app()
    tenant_id = uuid4()
    deletion = SimpleNamespace(
        session=SimpleNamespace(commit=AsyncMock()),
        delete_product=AsyncMock(
            side_effect=DeletionBlocked(
                "This record cannot be permanently deleted because it is referenced by "
                "business history. You can deactivate/archive it instead."
            )
        ),
    )
    app.dependency_overrides[get_deletion_service] = lambda: deletion
    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        tenant_id, PermissionCode.PRODUCTS_DELETE
    )

    response = await request(app, "DELETE", f"/api/v1/products/{uuid4()}")

    assert response.status_code == HTTPStatus.CONFLICT
    assert response.json()["error"]["code"] == "delete_blocked"
    assert "internal" not in response.text
    assert response.headers[REQUEST_ID_HEADER]
    assert deletion.delete_product.await_args.args[0] == tenant_id
    assert len(deletion.delete_product.await_args.args) == 2

    app.dependency_overrides[get_current_actor] = lambda: actor_for(tenant_id)
    denied = await request(app, "DELETE", f"/api/v1/products/{uuid4()}")
    assert denied.status_code == HTTPStatus.FORBIDDEN
    app.dependency_overrides.clear()


def test_delete_models_keep_historical_foreign_keys_restrictive() -> None:
    foreign_keys = list(Product.__table__.foreign_keys)
    assert foreign_keys
    assert all(foreign_key.ondelete == "RESTRICT" for foreign_key in foreign_keys)
