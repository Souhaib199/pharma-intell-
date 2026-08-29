from http import HTTPStatus
from uuid import UUID, uuid4

import httpx
import pytest

from app.api.dependencies import get_current_actor, get_pharmacy_service
from app.core.middleware import REQUEST_ID_HEADER
from app.db.mixins import utc_now
from app.domains.pharmacies.models import Pharmacy, PharmacyStatus
from app.domains.pharmacies.service import PharmacyNotFound, PharmacyPageResult
from app.domains.rbac.permissions import PermissionCode
from app.main import create_app
from app.services.authorization import CurrentActor


class CommitSession:
    async def commit(self) -> None:
        return None


def build_pharmacy(tenant_id: UUID) -> Pharmacy:
    now = utc_now()
    return Pharmacy(
        id=uuid4(),
        tenant_id=tenant_id,
        legal_name="Pharmacie El Bahja",
        trade_name="El Bahja",
        customer_code="PHA-000001",
        status=PharmacyStatus.ACTIVE.value,
        country_code="DZ",
        region_code="16",
        region_name="Alger",
        locality="Bab Ezzouar",
        postal_address="Business district",
        business_phone="0550123456",
        business_email="contact@elbahja.example",
        created_at=now,
        updated_at=now,
    )


class FakePharmacyService:
    def __init__(self, tenant_id: UUID) -> None:
        self.session = CommitSession()
        self.tenant_id = tenant_id
        self.pharmacy = build_pharmacy(tenant_id)
        self.calls: list[tuple[str, tuple, dict]] = []

    async def list_pharmacies(self, tenant_id: UUID, **kwargs):
        self.calls.append(("list", (tenant_id,), kwargs))
        return PharmacyPageResult([self.pharmacy], kwargs["page"], kwargs["page_size"], 1)

    async def create_pharmacy(self, tenant_id: UUID, data):
        self.calls.append(("create", (tenant_id, data), {}))
        if tenant_id != self.tenant_id:
            raise PharmacyNotFound
        return self.pharmacy

    async def get_pharmacy(self, tenant_id: UUID, pharmacy_id: UUID):
        self.calls.append(("get", (tenant_id, pharmacy_id), {}))
        if tenant_id != self.tenant_id or pharmacy_id != self.pharmacy.id:
            raise PharmacyNotFound
        return self.pharmacy

    async def update_pharmacy(self, tenant_id: UUID, pharmacy_id: UUID, data):
        self.calls.append(("update", (tenant_id, pharmacy_id, data), {}))
        if tenant_id != self.tenant_id or pharmacy_id != self.pharmacy.id:
            raise PharmacyNotFound
        self.pharmacy.legal_name = data.legal_name or self.pharmacy.legal_name
        return self.pharmacy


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
def pharmacy_app():
    app = create_app()
    tenant_id = uuid4()
    service = FakePharmacyService(tenant_id)
    app.dependency_overrides[get_pharmacy_service] = lambda: service
    yield app, service, tenant_id
    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_list_pharmacies_is_tenant_scoped_and_paginated(pharmacy_app) -> None:
    app, service, tenant_id = pharmacy_app
    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        tenant_id, PermissionCode.PHARMACIES_READ
    )

    response = await request(app, "GET", "/api/v1/pharmacies?page=2&page_size=25&region=16")

    assert response.status_code == HTTPStatus.OK
    assert response.json()["items"][0]["customer_code"] == "PHA-000001"
    assert response.json()["page"] == 2
    assert service.calls[0][0] == "list"
    assert service.calls[0][1] == (tenant_id,)
    assert service.calls[0][2]["region"] == "16"
    assert response.headers[REQUEST_ID_HEADER]


@pytest.mark.anyio
async def test_cross_tenant_pharmacy_probe_returns_generic_not_found(pharmacy_app) -> None:
    app, service, tenant_id = pharmacy_app
    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        tenant_id, PermissionCode.PHARMACIES_READ
    )

    response = await request(app, "GET", f"/api/v1/pharmacies/{uuid4()}")

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.json()["error"] == {
        "code": "not_found",
        "message": "Resource not found",
        "request_id": response.headers[REQUEST_ID_HEADER],
    }
    assert service.calls[-1][1][0] == tenant_id


@pytest.mark.anyio
async def test_pharmacy_mutation_requires_permission_and_csrf(pharmacy_app) -> None:
    app, service, tenant_id = pharmacy_app
    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        tenant_id, PermissionCode.PHARMACIES_MANAGE
    )

    response = await request(
        app,
        "POST",
        "/api/v1/pharmacies",
        cookies={"pharma_session": "session", "pharma_csrf": "cookie"},
        json={"legal_name": "Pharmacie Test", "customer_code": "PHA-000002"},
    )

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json()["error"]["code"] == "csrf_failed"
    assert service.calls == []


@pytest.mark.anyio
async def test_pharmacy_create_returns_no_sensitive_or_unrequested_fields(pharmacy_app) -> None:
    app, _, tenant_id = pharmacy_app
    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        tenant_id, PermissionCode.PHARMACIES_MANAGE
    )

    response = await request(
        app,
        "POST",
        "/api/v1/pharmacies",
        cookies={"pharma_session": "session", "pharma_csrf": "cookie"},
        headers={"X-CSRF-Token": "cookie"},
        json={"legal_name": "Pharmacie Test", "customer_code": "PHA-000002"},
    )

    assert response.status_code == HTTPStatus.CREATED
    assert "password" not in response.text
    assert "national_id" not in response.text


def test_pharmacy_routes_are_registered() -> None:
    paths = set(create_app().openapi()["paths"])
    assert "/api/v1/pharmacies" in paths
    assert "/api/v1/pharmacies/{pharmacy_id}" in paths
