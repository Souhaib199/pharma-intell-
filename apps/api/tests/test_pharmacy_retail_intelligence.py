from datetime import UTC, date
from decimal import Decimal

import pytest
from sqlalchemy import UniqueConstraint

from app.db.metadata import target_metadata
from app.domains.pharmacy_intelligence.service import (
    PharmacyIntelligenceService,
    PharmacyIntelligenceValidation,
    _bounds,
)
from app.domains.pharmacy_inventory.models import (
    PharmacyStockCount,
    PharmacyStockCountLine,
    PharmacyStockMovement,
)
from app.domains.pharmacy_pos.models import (
    RetailReturn,
    RetailReturnLine,
    RetailReturnRestock,
    RetailSale,
    RetailSaleLine,
)
from app.main import create_app


def test_phase45_tables_and_links_are_registered() -> None:
    expected = {
        PharmacyStockCount.__tablename__,
        PharmacyStockCountLine.__tablename__,
        RetailReturn.__tablename__,
        RetailReturnLine.__tablename__,
        RetailReturnRestock.__tablename__,
    }
    assert expected <= set(target_metadata.tables)
    assert "marketplace_reservation_id" in RetailSale.__table__.columns
    assert "retail_return_id" in PharmacyStockMovement.__table__.columns


def test_return_line_scope_is_a_valid_composite_foreign_key_target() -> None:
    unique_columns = {
        tuple(constraint.columns.keys())
        for constraint in RetailReturnLine.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    assert ("tenant_id", "pharmacy_id", "id") in unique_columns


def test_stock_count_line_scope_is_a_valid_composite_foreign_key_target() -> None:
    unique_columns = {
        tuple(constraint.columns.keys())
        for constraint in PharmacyStockCountLine.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    assert ("tenant_id", "pharmacy_id", "id") in unique_columns


def test_private_retail_operation_routes_are_registered() -> None:
    paths = set(create_app().openapi()["paths"])
    assert "/api/v1/portal/manage/intelligence" in paths
    assert "/api/v1/portal/manage/returns" in paths
    assert "/api/v1/portal/manage/counts/{count_id}/complete" in paths


def test_intelligence_date_bounds_are_utc_and_bounded() -> None:
    start, end = _bounds(date(2026, 1, 1), date(2026, 1, 31))
    assert start.tzinfo is UTC
    assert end.tzinfo is UTC
    assert (end - start).days == 31
    with pytest.raises(PharmacyIntelligenceValidation):
        _bounds(date(2026, 2, 1), date(2026, 1, 31))
    with pytest.raises(PharmacyIntelligenceValidation):
        _bounds(date(2025, 1, 1), date(2026, 1, 3))


def test_cost_and_return_fields_preserve_unknown_cost_as_incomplete() -> None:
    sale_line = RetailSaleLine.__table__.columns
    return_line = RetailReturnLine.__table__.columns
    assert sale_line.cost_complete.type.python_type is bool
    assert return_line.cost_total_snapshot.type.python_type is Decimal
    assert return_line.cost_complete.nullable is False
    assert RetailSale.__table__.c.marketplace_reservation_id.nullable is True


def test_intelligence_service_does_not_require_a_database_at_construction() -> None:
    service = PharmacyIntelligenceService(None)  # type: ignore[arg-type]
    assert service.session is None
