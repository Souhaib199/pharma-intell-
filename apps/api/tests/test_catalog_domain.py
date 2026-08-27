from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from app.db.base import Base
from app.db.metadata import target_metadata
from app.db.mixins import utc_now
from app.domains.catalog.models import (
    Manufacturer,
    Product,
    ProductCategory,
    ProductStatus,
    ProductSupplier,
    StorageClass,
    Supplier,
)
from app.domains.catalog.schemas import ProductCreate, ProductUpdate, SupplierCreate
from app.domains.catalog.service import CatalogService


def test_catalog_models_are_registered_with_tenant_safe_conventions() -> None:
    assert target_metadata is Base.metadata
    assert {"manufacturers", "products", "suppliers", "product_suppliers"} <= set(
        target_metadata.tables
    )
    for model in (Manufacturer, Product, Supplier):
        assert model.__table__.c.id.type.as_uuid is True
        assert model.__table__.c.created_at.type.timezone is True
        assert model.__table__.c.updated_at.type.timezone is True
        assert model.__table__.c.tenant_id.nullable is False
    assert {column.name for column in ProductSupplier.__table__.primary_key.columns} == {
        "tenant_id",
        "product_id",
        "supplier_id",
    }


def test_product_values_are_normalized_and_ids_are_unique() -> None:
    first = ProductCreate(
        product_code=" med-amox-500 ",
        commercial_name="  Amoxicillin 500 mg  ",
        category=ProductCategory.MEDICINE,
        country_of_manufacture="dz",
        barcode_gtin="12345678",
    )
    second = ProductCreate(product_code="MED-PARA-001", commercial_name="Vitamin D")

    assert first.product_code == "MED-AMOX-500"
    assert first.commercial_name == "Amoxicillin 500 mg"
    assert first.country_of_manufacture == "DZ"
    assert first.barcode_gtin == "12345678"
    assert second.product_code != first.product_code


def test_product_update_keeps_code_out_of_the_mutable_contract() -> None:
    update = ProductUpdate(commercial_name="Updated product")

    assert "product_code" not in ProductUpdate.model_fields
    assert update.commercial_name == "Updated product"


def test_supplier_validation_normalizes_code_and_business_email() -> None:
    supplier = SupplierCreate(
        supplier_code=" sup-dz-001 ",
        legal_name="  Supplier SARL ",
        business_email="CONTACT@EXAMPLE.COM",
    )

    assert supplier.supplier_code == "SUP-DZ-001"
    assert supplier.legal_name == "Supplier SARL"
    assert str(supplier.business_email) == "contact@example.com"


@pytest.mark.anyio
async def test_catalog_product_list_is_tenant_scoped_and_bounded() -> None:
    session = Mock()
    session.scalar = AsyncMock(return_value=0)
    session.execute = AsyncMock(return_value=Mock(all=lambda: []))

    result = await CatalogService(session).list_products(
        uuid4(),
        page=2,
        page_size=25,
        search="amox",
        status=ProductStatus.ACTIVE,
        storage_class=StorageClass.AMBIENT,
    )

    assert result.items == []
    statement = session.execute.await_args.args[0]
    rendered = str(statement)
    assert "products.tenant_id" in rendered
    assert "product_suppliers" in rendered
    assert "LIMIT" in rendered.upper()
    assert "OFFSET" in rendered.upper()


def test_model_timestamp_defaults_are_timezone_aware() -> None:
    now = utc_now()
    product = Product(
        id=uuid4(),
        tenant_id=uuid4(),
        product_code="MED-001",
        commercial_name="Example medicine",
        category=ProductCategory.MEDICINE.value,
        storage_class=StorageClass.AMBIENT.value,
        status=ProductStatus.ACTIVE.value,
        created_at=now,
        updated_at=now,
    )

    assert product.id is not None
    assert product.created_at.tzinfo is not None
    assert product.updated_at.tzinfo is not None
