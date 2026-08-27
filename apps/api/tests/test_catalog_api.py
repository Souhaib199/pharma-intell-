from http import HTTPStatus
from uuid import UUID, uuid4

import httpx
import pytest

from app.api.dependencies import get_catalog_service, get_current_actor
from app.core.middleware import REQUEST_ID_HEADER
from app.db.mixins import utc_now
from app.domains.catalog.models import Product, ProductCategory, ProductStatus, StorageClass
from app.domains.catalog.service import CatalogNotFound, ProductPageResult, ProductRecord
from app.domains.rbac.permissions import PermissionCode
from app.main import create_app
from app.services.authorization import CurrentActor


class CommitSession:
    async def commit(self) -> None:
        return None


def actor_for(tenant_id: UUID, *permissions: str) -> CurrentActor:
    return CurrentActor(user_id=uuid4(), tenant_id=tenant_id, permissions=frozenset(permissions))


def build_product(tenant_id: UUID) -> Product:
    now = utc_now()
    return Product(
        id=uuid4(),
        tenant_id=tenant_id,
        product_code="MED-AMOX-500",
        commercial_name="Amoxicillin 500 mg",
        generic_name="Amoxicillin",
        category=ProductCategory.MEDICINE.value,
        strength="500 mg",
        dosage_form="capsule",
        presentation="Box of 20",
        country_of_manufacture="DZ",
        storage_class=StorageClass.AMBIENT.value,
        status=ProductStatus.ACTIVE.value,
        created_at=now,
        updated_at=now,
    )


class FakeCatalogService:
    def __init__(self, tenant_id: UUID) -> None:
        self.session = CommitSession()
        self.tenant_id = tenant_id
        self.product = build_product(tenant_id)
        self.calls: list[tuple[str, tuple, dict]] = []

    async def list_products(self, tenant_id: UUID, **kwargs):
        self.calls.append(("list_products", (tenant_id,), kwargs))
        return ProductPageResult(
            [ProductRecord(self.product, "Atlas Pharma", 1)], kwargs["page"], kwargs["page_size"], 1
        )

    async def get_product(self, tenant_id: UUID, product_id: UUID):
        self.calls.append(("get_product", (tenant_id, product_id), {}))
        if tenant_id != self.tenant_id or product_id != self.product.id:
            raise CatalogNotFound
        return ProductRecord(self.product, "Atlas Pharma", 1)


async def request(app, method: str, path: str, **kwargs) -> httpx.Response:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.request(method, path, **kwargs)


@pytest.fixture
def catalog_app():
    app = create_app()
    tenant_id = uuid4()
    service = FakeCatalogService(tenant_id)
    app.dependency_overrides[get_catalog_service] = lambda: service
    yield app, service, tenant_id
    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_product_list_is_tenant_scoped_and_returns_typed_identity(catalog_app) -> None:
    app, service, tenant_id = catalog_app
    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        tenant_id, PermissionCode.PRODUCTS_READ
    )

    response = await request(app, "GET", "/api/v1/products?page=2&category=medicine")

    assert response.status_code == HTTPStatus.OK
    assert response.json()["items"][0]["product_code"] == "MED-AMOX-500"
    assert response.json()["items"][0]["manufacturer_name"] == "Atlas Pharma"
    assert service.calls[0][1] == (tenant_id,)
    assert service.calls[0][2]["category"] == ProductCategory.MEDICINE
    assert response.headers[REQUEST_ID_HEADER]


@pytest.mark.anyio
async def test_cross_tenant_product_probe_returns_generic_not_found(catalog_app) -> None:
    app, service, tenant_id = catalog_app
    app.dependency_overrides[get_current_actor] = lambda: actor_for(
        tenant_id, PermissionCode.PRODUCTS_READ
    )

    response = await request(app, "GET", f"/api/v1/products/{uuid4()}")

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.json()["error"]["code"] == "not_found"
    assert response.json()["error"]["message"] == "Resource not found"
    assert service.calls[-1][1][0] == tenant_id


def test_catalog_routes_are_registered() -> None:
    paths = set(create_app().openapi()["paths"])

    assert "/api/v1/products" in paths
    assert "/api/v1/products/{product_id}" in paths
    assert "/api/v1/suppliers" in paths
    assert "/api/v1/products/{product_id}/suppliers/{supplier_id}" in paths
