from decimal import Decimal
from uuid import uuid4

from app.db.metadata import target_metadata
from app.domains.audit.actions import AuditActionCode
from app.domains.pharmacy_pos.models import RetailSale, RetailSaleLine
from app.domains.pharmacy_pos.schemas import RetailSaleCreate
from app.domains.pharmacy_pos.service import money
from app.domains.portal.service import PORTAL_CAPABILITIES


def test_pos_models_are_registered_with_scoped_identity() -> None:
    assert target_metadata.tables[RetailSale.__tablename__] is RetailSale.__table__
    assert "tenant_id" in RetailSale.__table__.columns
    assert "pharmacy_id" in RetailSaleLine.__table__.columns


def test_pos_uses_decimal_money_and_rejects_invalid_payment_method() -> None:
    assert money(Decimal("12.345")) == Decimal("12.35")
    try:
        RetailSaleCreate(lines=[{"product_id": uuid4(), "quantity": 1}], payment_method="cashx")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid payment method should be rejected")


def test_pos_admin_and_cashier_capabilities_are_separated() -> None:
    admin = PORTAL_CAPABILITIES["pharmacy_admin"]
    cashier = PORTAL_CAPABILITIES["cashier"]
    assert {"pos.read", "pos.sell", "pos.void", "pos.close"} <= admin
    assert {
        "pos.read",
        "pos.sell",
        "pos.returns.read",
        "pos.returns.manage",
        "inventory.count.read",
    } <= cashier
    assert "pos.settings" not in cashier


def test_pos_audit_codes_are_machine_readable() -> None:
    assert AuditActionCode.POS_SALE_COMPLETED.value == "pos.sale_completed"
    assert AuditActionCode.POS_SALE_VOIDED.value == "pos.sale_voided"
