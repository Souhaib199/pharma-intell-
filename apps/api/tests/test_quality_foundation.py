from datetime import UTC, date, datetime
from unittest.mock import AsyncMock, Mock
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from app.api.v1.quality import _certificate_read
from app.db.base import Base
from app.db.mixins import IDMixin, new_uuid, utc_now
from app.domains.inventory.models import Batch, BatchQualityStatus
from app.domains.orders.service import OrderService
from app.domains.quality.models import InspectionStatus, QualityCertificate, QualityInspection
from app.domains.quality.schemas import InspectionComplete
from app.domains.quality.service import QualityConflict, QualityService
from app.services.document_storage import DocumentStorageError, LocalDevelopmentStorage


def test_quality_models_and_conventions_are_registered() -> None:
    assert "batches" in Base.metadata.tables
    assert "quality_inspections" in Base.metadata.tables
    assert "quality_certificates" in Base.metadata.tables
    assert Batch.__table__.c.quality_status.default.arg == BatchQualityStatus.QUARANTINED.value
    assert QualityInspection.__table__.c.created_at.type.timezone is True


def test_ids_are_uuid_and_unique() -> None:
    first = new_uuid()
    second = new_uuid()
    assert isinstance(first, UUID)
    assert first != second
    assert IDMixin.__annotations__["id"]


def test_utc_timestamp_is_timezone_aware() -> None:
    timestamp = utc_now()
    assert timestamp.tzinfo == UTC
    assert datetime.now(UTC) >= timestamp


def test_failed_inspection_requires_a_result_summary() -> None:
    with pytest.raises(ValidationError):
        InspectionComplete(status=InspectionStatus.FAILED)


def test_quality_state_transitions_reject_invalid_state() -> None:
    batch = Batch(quality_status=BatchQualityStatus.RELEASED.value)
    with pytest.raises(QualityConflict):
        QualityService._require_state(batch, BatchQualityStatus.QUARANTINED, "start quality review")


@pytest.mark.anyio
async def test_local_document_storage_validates_signature_and_tenant_path(tmp_path) -> None:
    tenant_id = uuid4()
    storage = LocalDevelopmentStorage(tmp_path, 1024)
    stored = await storage.store(tenant_id, "certificate.pdf", "application/pdf", b"%PDF-1.7\n")
    assert stored.storage_id
    assert stored.original_filename == "certificate.pdf"
    assert (tmp_path / str(tenant_id) / f"{stored.storage_id}.pdf").exists()
    with pytest.raises(DocumentStorageError):
        await storage.store(tenant_id, "bad.pdf", "application/pdf", b"not a pdf")
    with pytest.raises(DocumentStorageError):
        await storage.path_for(tenant_id, "../outside", "application/pdf")


def test_certificate_mapper_handles_orm_metadata_without_document_field() -> None:
    certificate = QualityCertificate(
        id=uuid4(),
        tenant_id=uuid4(),
        batch_id=uuid4(),
        product_id=uuid4(),
        inspection_id=None,
        certificate_type="certificate_of_analysis",
        certificate_number=None,
        issuing_entity="Quality lab",
        issue_date=date.today(),
        expiry_date=None,
        original_filename="analysis.pdf",
        storage_id=None,
        content_type="application/pdf",
        size_bytes=9,
        uploaded_by=uuid4(),
    )
    certificate.created_at = utc_now()
    certificate.updated_at = utc_now()
    result = _certificate_read(certificate)
    assert result.has_document is False
    assert result.original_filename == "analysis.pdf"


@pytest.mark.anyio
async def test_availability_separates_physical_quarantine_and_sellable_units() -> None:
    session = Mock()
    session.scalar = AsyncMock(side_effect=[100, 100, 0, 0])
    service = OrderService(session)
    service._active_product = AsyncMock()

    availability = await service.get_product_availability(uuid4(), uuid4())

    assert availability.on_hand == 100
    assert availability.quarantined == 100
    assert availability.released_usable == 0
    assert availability.available == 0
