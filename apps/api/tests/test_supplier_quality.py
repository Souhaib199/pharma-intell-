from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.api.v1.supplier_quality import router
from app.db.metadata import target_metadata
from app.domains.inventory.models import InventoryBalance, MovementType
from app.domains.rbac.permissions import PermissionCode
from app.domains.supplier_quality.models import (
    ClaimResolution,
    RejectionReason,
    SupplierClaim,
    SupplierClaimStatus,
    SupplierQualityDisposition,
    SupplierQualityReturn,
    SupplierQualityReturnShipment,
    SupplierQualityReturnShipmentLine,
    SupplierReturnStatus,
)
from app.domains.supplier_quality.schemas import ClaimResolve, DispositionCreate
from app.domains.supplier_quality.service import SupplierQualityConflict, SupplierQualityService


def test_supplier_quality_metadata_and_route_surface_are_registered() -> None:
    assert {
        "supplier_quality_dispositions",
        "supplier_quality_returns",
        "supplier_quality_return_lines",
        "supplier_quality_return_shipments",
        "supplier_quality_return_shipment_lines",
        "supplier_claims",
    } <= set(target_metadata.tables)
    paths = {route.path for route in router.routes}
    assert "/quality/supplier-returns" in paths
    assert "/quality/supplier-returns/{return_id}/dispatch" in paths
    assert "/quality/supplier-claims/{claim_id}/replacement-receipt" in paths
    assert MovementType.SUPPLIER_QUALITY_RETURN.value == "supplier_quality_return"
    assert "available_quantity" in InventoryBalance.__table__.columns
    assert "ck_inventory_balances_available_quantity_valid" in {
        constraint.name for constraint in InventoryBalance.__table__.constraints
    }


def test_partial_quality_disposition_reconciles_and_requires_structured_reason() -> None:
    disposition = DispositionCreate(
        receipt_line_id=uuid4(),
        accepted_quantity=90,
        rejected_quantity=10,
        rejection_reason=RejectionReason.TRANSPORT_DAMAGE,
    )
    assert disposition.accepted_quantity + disposition.rejected_quantity == 100
    assert disposition.rejection_reason == RejectionReason.TRANSPORT_DAMAGE
    with pytest.raises(ValidationError):
        DispositionCreate(receipt_line_id=uuid4(), accepted_quantity=90, rejected_quantity=10)
    with pytest.raises(ValidationError):
        DispositionCreate(
            receipt_line_id=uuid4(),
            accepted_quantity=90,
            rejected_quantity=10,
            rejection_reason=RejectionReason.OTHER,
        )


def test_claim_resolution_requires_replacement_quantity() -> None:
    with pytest.raises(ValidationError):
        ClaimResolve(resolution_type=ClaimResolution.REPLACEMENT, idempotency_key="replacement-1")
    resolution = ClaimResolve(
        resolution_type=ClaimResolution.PARTIAL_REPLACEMENT,
        replacement_expected_quantity=10,
        idempotency_key="replacement-1",
    )
    assert resolution.replacement_expected_quantity == 10


def test_return_state_machine_requires_review_before_approval() -> None:
    record = SupplierQualityReturn(status=SupplierReturnStatus.DRAFT.value)
    with pytest.raises(SupplierQualityConflict):
        SupplierQualityService._transition(
            record, SupplierReturnStatus.UNDER_REVIEW, SupplierReturnStatus.APPROVED
        )
    SupplierQualityService._transition(
        record, SupplierReturnStatus.DRAFT, SupplierReturnStatus.UNDER_REVIEW
    )
    SupplierQualityService._transition(
        record, SupplierReturnStatus.UNDER_REVIEW, SupplierReturnStatus.APPROVED
    )
    assert record.status == SupplierReturnStatus.APPROVED.value


def test_claim_status_and_resolution_conventions_are_bounded() -> None:
    assert SupplierClaimStatus.OPEN.value == "open"
    assert ClaimResolution.CREDIT_NOTE.value == "credit_note"
    assert PermissionCode.SUPPLIER_RETURN_APPROVE.value == "quality.supplier_return.approve"
    assert PermissionCode.SUPPLIER_CLAIM_RESOLVE.value == "quality.supplier_claim.resolve"
    assert SupplierQualityDisposition.__tablename__ == "supplier_quality_dispositions"
    assert SupplierQualityReturnShipment.__tablename__ == "supplier_quality_return_shipments"
    assert (
        SupplierQualityReturnShipmentLine.__tablename__ == "supplier_quality_return_shipment_lines"
    )
    assert SupplierClaim.__tablename__ == "supplier_claims"
