from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.db.base import Base
from app.db.metadata import target_metadata
from app.db.mixins import new_uuid, utc_now
from app.domains.tenants.models import Tenant, TenantStatus
from app.domains.tenants.schemas import TenantCreate, TenantRead, TenantUpdate
from app.domains.tenants.service import TenantService


def test_tenant_model_uses_shared_id_and_timestamp_conventions() -> None:
    tenant = Tenant(
        id=new_uuid(),
        legal_name="Pharma Intelligence SARL",
        display_name="Pharma Intelligence",
        slug="pharma-intelligence",
        created_at=utc_now(),
        updated_at=utc_now(),
    )

    assert isinstance(tenant.id, UUID)
    assert isinstance(tenant.created_at, datetime)
    assert isinstance(tenant.updated_at, datetime)
    assert tenant.created_at.tzinfo is UTC
    assert tenant.updated_at.tzinfo is UTC


def test_tenant_table_is_registered_in_metadata() -> None:
    assert target_metadata is Base.metadata
    assert "tenants" in target_metadata.tables


def test_tenant_table_constraints_and_indexes_are_registered() -> None:
    table = Tenant.__table__
    constraint_names = {constraint.name for constraint in table.constraints}
    index_names = {index.name for index in table.indexes}

    assert "ck_tenants_slug_format" in constraint_names
    assert "ck_tenants_status" in constraint_names
    assert "ck_tenants_country_code_format" in constraint_names
    assert "ck_tenants_currency_code_format" in constraint_names
    assert "ix_tenants_slug" in index_names
    assert "ix_tenants_status" in index_names


def test_tenant_create_schema_normalizes_standard_codes() -> None:
    tenant = TenantCreate(
        legal_name="  Legal Company  ",
        display_name="  Display Company  ",
        slug="display-company",
        country_code="dz",
        default_currency_code="dzd",
        default_timezone="Africa/Algiers",
    )

    assert tenant.legal_name == "Legal Company"
    assert tenant.display_name == "Display Company"
    assert tenant.country_code == "DZ"
    assert tenant.default_currency_code == "DZD"


@pytest.mark.parametrize(
    "slug",
    [
        "Uppercase",
        "has space",
        "-starts-with-hyphen",
        "ends-with-hyphen-",
        "double--hyphen",
    ],
)
def test_tenant_create_rejects_invalid_slugs(slug: str) -> None:
    with pytest.raises(ValidationError):
        TenantCreate(
            legal_name="Legal Company",
            display_name="Display Company",
            slug=slug,
        )


@pytest.mark.parametrize("country_code", ["DZA", "1Z", "D"])
def test_tenant_create_rejects_invalid_country_codes(country_code: str) -> None:
    with pytest.raises(ValidationError):
        TenantCreate(
            legal_name="Legal Company",
            display_name="Display Company",
            slug="display-company",
            country_code=country_code,
        )


@pytest.mark.parametrize("currency_code", ["DZ", "12D", "DZDD"])
def test_tenant_create_rejects_invalid_currency_codes(currency_code: str) -> None:
    with pytest.raises(ValidationError):
        TenantCreate(
            legal_name="Legal Company",
            display_name="Display Company",
            slug="display-company",
            default_currency_code=currency_code,
        )


def test_tenant_create_rejects_invalid_timezone() -> None:
    with pytest.raises(ValidationError):
        TenantCreate(
            legal_name="Legal Company",
            display_name="Display Company",
            slug="display-company",
            default_timezone="Africa/Not-A-Timezone",
        )


def test_tenant_update_requires_at_least_one_field() -> None:
    with pytest.raises(ValidationError):
        TenantUpdate()

    with pytest.raises(ValidationError):
        TenantUpdate(legal_name=None)


def test_tenant_read_schema_maps_model_attributes() -> None:
    tenant = Tenant(
        id=new_uuid(),
        legal_name="Legal Company",
        display_name="Display Company",
        slug="display-company",
        status=TenantStatus.ACTIVE.value,
        country_code="DZ",
        default_currency_code="DZD",
        default_timezone="Africa/Algiers",
        created_at=utc_now(),
        updated_at=utc_now(),
    )

    read_model = TenantRead.model_validate(tenant)

    assert read_model.id == tenant.id
    assert read_model.status == TenantStatus.ACTIVE
    assert read_model.default_timezone == "Africa/Algiers"


def test_tenant_service_exposes_expected_persistence_operations() -> None:
    assert hasattr(TenantService, "create_tenant")
    assert hasattr(TenantService, "get_tenant")
    assert hasattr(TenantService, "get_tenant_by_slug")
    assert hasattr(TenantService, "update_tenant")


@pytest.mark.anyio
async def test_tenant_service_create_sets_active_status_without_committing() -> None:
    session = Mock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    service = TenantService(session)
    data = TenantCreate(
        legal_name="Legal Company",
        display_name="Display Company",
        slug="display-company",
    )

    tenant = await service.create_tenant(data)

    assert tenant.status == TenantStatus.ACTIVE.value
    session.add.assert_called_once_with(tenant)
    session.flush.assert_awaited_once()
    session.refresh.assert_awaited_once_with(tenant)


@pytest.mark.anyio
async def test_tenant_service_update_converts_status_and_ignores_null_fields() -> None:
    session = Mock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    service = TenantService(session)
    tenant = Tenant(
        id=new_uuid(),
        legal_name="Old Legal",
        display_name="Old Display",
        slug="old-display",
        status=TenantStatus.ACTIVE.value,
        country_code="DZ",
        default_currency_code="DZD",
        default_timezone="Africa/Algiers",
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    update = TenantUpdate(status=TenantStatus.INACTIVE, display_name=None)

    updated_tenant = await service.update_tenant(tenant, update)

    assert updated_tenant.status == TenantStatus.INACTIVE.value
    assert updated_tenant.display_name == "Old Display"
    session.flush.assert_awaited_once()
    session.refresh.assert_awaited_once_with(tenant)
