from decimal import Decimal
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from app.db.base import Base
from app.db.metadata import target_metadata
from app.db.mixins import utc_now
from app.domains.pharmacies.models import Pharmacy, PharmacyStatus
from app.domains.pharmacies.schemas import PharmacyCreate, PharmacyUpdate
from app.domains.pharmacies.service import PharmacyService


def test_pharmacy_model_is_registered_with_tenant_safe_constraints() -> None:
    assert target_metadata is Base.metadata
    assert "pharmacies" in target_metadata.tables
    table = Pharmacy.__table__
    assert table.c.tenant_id.nullable is False
    assert table.c.created_at.type.timezone is True
    assert table.c.updated_at.type.timezone is True
    assert {index.name for index in table.indexes} >= {
        "ix_pharmacies_tenant_id_status",
        "ix_pharmacies_tenant_id_region",
        "ix_pharmacies_tenant_id_locality",
    }
    assert "uq_pharmacies_tenant_id_customer_code" in {
        constraint.name for constraint in table.constraints
    }


def test_pharmacy_create_normalizes_business_values_without_personal_fields() -> None:
    pharmacy = PharmacyCreate(
        legal_name="  Pharmacie El Bahja  ",
        trade_name="  El Bahja  ",
        customer_code="pha-000001",
        country_code="dz",
        region_code="16",
        region_name="Alger",
        locality="Bab Ezzouar",
        business_phone=" 0550 12 34 56 ",
        business_email="CONTACT@EXAMPLE.COM",
    )

    assert pharmacy.legal_name == "Pharmacie El Bahja"
    assert pharmacy.trade_name == "El Bahja"
    assert pharmacy.customer_code == "PHA-000001"
    assert pharmacy.country_code == "DZ"
    assert pharmacy.business_phone == "0550 12 34 56"
    assert pharmacy.business_email == "contact@example.com"


def test_pharmacy_coordinates_must_be_a_pair() -> None:
    with pytest.raises(ValueError, match="provided together"):
        PharmacyCreate(
            legal_name="Pharmacie El Bahja",
            customer_code="PHA-000001",
            latitude=Decimal("36.75"),
        )


def test_pharmacy_update_does_not_accept_customer_code_changes() -> None:
    PharmacyUpdate(legal_name="Updated name")
    assert "customer_code" not in PharmacyUpdate.model_fields


@pytest.mark.anyio
async def test_pharmacy_list_statement_is_tenant_scoped_and_bounded() -> None:
    session = Mock()
    session.scalar = AsyncMock(return_value=0)
    session.execute = AsyncMock(return_value=Mock(scalars=lambda: Mock(all=lambda: [])))

    result = await PharmacyService(session).list_pharmacies(
        uuid4(),
        page=2,
        page_size=25,
        search="Bahja",
        status=PharmacyStatus.ACTIVE,
    )

    assert result.items == []
    statement = session.execute.await_args.args[0]
    rendered = str(statement)
    assert "pharmacies.tenant_id" in rendered
    assert "LIMIT" in rendered.upper()
    assert "OFFSET" in rendered.upper()


def test_pharmacy_read_shape_uses_timezone_aware_timestamps() -> None:
    pharmacy = Pharmacy(
        id=uuid4(),
        tenant_id=uuid4(),
        legal_name="Pharmacie El Bahja",
        customer_code="PHA-000001",
        status=PharmacyStatus.ACTIVE.value,
        country_code="DZ",
        created_at=utc_now(),
        updated_at=utc_now(),
    )

    assert pharmacy.created_at.tzinfo is not None
    assert pharmacy.updated_at.tzinfo is not None


def test_pharmacy_legal_identifiers_are_kept_as_typed_and_blank_clears_them() -> None:
    """The NIF, RC and NIS print on every invoice to this pharmacy. They are
    stored as typed, trimmed: guessing their official shape would refuse a
    real number. The values here are obvious zeros on purpose."""
    created = PharmacyCreate(
        legal_name="Pharmacie Test",
        customer_code="test-001",
        legal_form="  Officine ",
        register_number=" 00/00-0000000X00 ",
        tax_id="000000000000000",
        statistical_id="000000000000000",
        taxation_article="00000000000",
        pharmacist_licence_number="  ",
    )
    assert created.legal_form == "Officine"
    assert created.register_number == "00/00-0000000X00"
    assert created.pharmacist_licence_number is None

    cleared = PharmacyUpdate(tax_id="")
    assert "tax_id" in cleared.model_fields_set
    assert cleared.tax_id is None

    with pytest.raises(ValueError):
        PharmacyCreate(legal_name="Pharmacie Test", customer_code="TEST-001", tax_id="0" * 33)
