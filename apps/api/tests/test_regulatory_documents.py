"""Licences and cahiers des charges: recorded, renewed, and warned on time."""

from datetime import date, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.domains.actions.models import Action
from app.domains.actions.service import ActionService
from app.domains.actions.sweeps import run_detection_sweeps
from app.domains.actions.triggers import ActionTrigger
from app.domains.compliance.models import RegulatoryDocumentStatus, RegulatoryDocumentType
from app.domains.compliance.schemas import RegulatoryDocumentCreate, RegulatoryDocumentUpdate
from app.domains.compliance.service import (
    ComplianceService,
    DocumentConflict,
    DocumentNotFound,
    list_documents,
)
from app.main import create_app
from app.services.document_storage import DocumentStorageError, LocalDevelopmentStorage
from tests import test_order_pipeline as pipeline
from tests.test_order_pipeline import POSTGRES, Depot

session = pipeline.session
tenant = pipeline.tenant
actor = pipeline.actor
depot = pipeline.depot

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(not POSTGRES, reason="requires a live PostgreSQL"),
]

TODAY = date.today()


def _paper(**overrides) -> RegulatoryDocumentCreate:
    fields = {
        "document_type": RegulatoryDocumentType.LICENCE,
        "title": "Agrément de test",
        "reference": "TEST-000",
        "expires_on": TODAY + timedelta(days=400),
        "notice_days": 90,
    }
    fields.update(overrides)
    return RegulatoryDocumentCreate(**fields)


def _service(depot: Depot) -> ComplianceService:
    return ComplianceService(depot.session, actor_user_id=depot.actor)


async def _sweep(depot: Depot) -> int:
    counts = await run_detection_sweeps(
        depot.session, depot.tenant, ActionService(depot.session), TODAY
    )
    return counts.documents_expiring


async def _raised(depot: Depot) -> list[Action]:
    return list(
        await depot.session.scalars(
            select(Action).where(
                Action.tenant_id == depot.tenant,
                Action.trigger_code == ActionTrigger.REGULATORY_DOCUMENT_EXPIRING.value,
            )
        )
    )


async def test_a_paper_outside_its_warning_period_is_quiet(depot) -> None:
    document = await _service(depot).record(depot.tenant, _paper())
    assert await _sweep(depot) == 0
    [row] = await list_documents(depot.session, depot.tenant, TODAY, document_id=document.id)
    assert row.standing == "ok"
    assert row.days_left == 400


async def test_inside_the_warning_period_one_action_is_raised(depot) -> None:
    document = await _service(depot).record(
        depot.tenant,
        _paper(
            document_type=RegulatoryDocumentType.CAHIER_DES_CHARGES,
            warehouse_id=depot.warehouse.id,
            expires_on=TODAY + timedelta(days=30),
            notice_days=45,
        ),
    )
    assert await _sweep(depot) == 1
    assert await _sweep(depot) == 0
    [action] = await _raised(depot)
    assert action.source_id == document.id
    assert action.title.startswith("Cahier des charges Agrément de test")
    assert depot.warehouse.warehouse_code in action.title
    assert "dans 30 jour(s)" in action.title


async def test_an_expired_paper_says_so(depot) -> None:
    document = await _service(depot).record(
        depot.tenant, _paper(expires_on=TODAY - timedelta(days=2), notice_days=30)
    )
    [row] = await list_documents(depot.session, depot.tenant, TODAY, document_id=document.id)
    assert row.standing == "expired"
    assert row.days_left == -2
    assert await _sweep(depot) == 1
    [action] = await _raised(depot)
    assert "a expiré le" in action.description


async def test_a_renewal_keeps_the_old_paper_and_ends_the_warning(depot) -> None:
    service = _service(depot)
    old = await service.record(
        depot.tenant, _paper(expires_on=TODAY + timedelta(days=10), notice_days=60)
    )
    renewed = await service.record(
        depot.tenant,
        _paper(expires_on=TODAY + timedelta(days=740), notice_days=60, replaces_id=old.id),
    )
    assert old.status == RegulatoryDocumentStatus.SUPERSEDED
    assert old.superseded_by_id == renewed.id
    assert await _sweep(depot) == 0

    with pytest.raises(DocumentConflict):
        await service.record(depot.tenant, _paper(replaces_id=old.id))
    with pytest.raises(DocumentConflict):
        await service.update(
            depot.tenant,
            old.id,
            RegulatoryDocumentUpdate(**_paper().model_dump(exclude={"replaces_id"})),
        )
    rows = await list_documents(depot.session, depot.tenant, TODAY)
    assert {row.id for row in rows} >= {old.id, renewed.id}
    assert next(row for row in rows if row.id == old.id).standing is None


async def test_a_corrected_date_counts_from_the_new_date(depot) -> None:
    service = _service(depot)
    document = await service.record(depot.tenant, _paper())
    await service.update(
        depot.tenant,
        document.id,
        RegulatoryDocumentUpdate(
            document_type=RegulatoryDocumentType.LICENCE,
            title="Agrément de test",
            expires_on=TODAY + timedelta(days=20),
            notice_days=30,
        ),
    )
    assert document.reference is None
    assert await _sweep(depot) == 1


async def test_a_withdrawn_paper_is_kept_and_no_longer_watched(depot) -> None:
    service = _service(depot)
    document = await service.record(
        depot.tenant, _paper(expires_on=TODAY + timedelta(days=5), notice_days=30)
    )
    await service.withdraw(depot.tenant, document.id, "Dépôt fermé")
    assert document.status == RegulatoryDocumentStatus.WITHDRAWN
    assert await _sweep(depot) == 0
    with pytest.raises(DocumentConflict):
        await service.withdraw(depot.tenant, document.id, "Encore")


async def test_an_unknown_depot_or_paper_is_not_found(depot) -> None:
    service = _service(depot)
    with pytest.raises(DocumentNotFound):
        await service.record(depot.tenant, _paper(warehouse_id=uuid4()))
    with pytest.raises(DocumentNotFound):
        await service.withdraw(depot.tenant, uuid4(), "Inconnu")


def test_the_paper_must_make_sense() -> None:
    with pytest.raises(ValidationError):
        _paper(issued_on=TODAY + timedelta(days=500))
    with pytest.raises(ValidationError):
        _paper(notice_days=0)
    with pytest.raises(ValidationError):
        _paper(title="   ")
    with pytest.raises(ValidationError):
        RegulatoryDocumentCreate(document_type="licence", title="Sans date", notice_days=30)


def test_the_routes_are_served() -> None:
    paths = set(create_app().openapi()["paths"])
    assert "/api/v1/compliance/documents" in paths
    assert "/api/v1/compliance/documents/{document_id}" in paths
    assert "/api/v1/compliance/documents/{document_id}/withdraw" in paths
    assert "/api/v1/compliance/documents/{document_id}/file" in paths


PDF = b"%PDF-1.4\n% a scanned licence\n"


async def test_the_scan_is_kept_with_the_paper(depot, tmp_path) -> None:
    storage = LocalDevelopmentStorage(tmp_path, 1024)
    service = _service(depot)
    document = await service.record(depot.tenant, _paper())
    [before] = await list_documents(depot.session, depot.tenant, TODAY, document_id=document.id)
    assert before.has_file is False
    assert before.original_filename is None

    stored = await storage.store(depot.tenant, "agrément.pdf", "application/pdf", PDF)
    await service.attach_file(depot.tenant, document.id, stored)

    [after] = await list_documents(depot.session, depot.tenant, TODAY, document_id=document.id)
    assert after.has_file is True
    assert after.original_filename == "agr_ment.pdf"
    kept = await service.get(depot.tenant, document.id)
    assert await storage.read(depot.tenant, kept.storage_id, kept.content_type) == PDF


async def test_a_scan_must_be_a_real_pdf_or_picture(tmp_path) -> None:
    storage = LocalDevelopmentStorage(tmp_path, 1024)
    with pytest.raises(DocumentStorageError):
        await storage.store(uuid4(), "licence.pdf", "application/pdf", b"not a pdf")
    with pytest.raises(DocumentStorageError):
        await storage.store(uuid4(), "licence.txt", "text/plain", b"%PDF-1.4")


async def test_a_replaced_or_withdrawn_paper_keeps_the_scan_it_had(depot, tmp_path) -> None:
    storage = LocalDevelopmentStorage(tmp_path, 1024)
    service = _service(depot)
    document = await service.record(depot.tenant, _paper())
    await service.withdraw(depot.tenant, document.id, "Dépôt fermé")
    stored = await storage.store(depot.tenant, "licence.pdf", "application/pdf", PDF)
    with pytest.raises(DocumentConflict):
        await service.attach_file(depot.tenant, document.id, stored)
    with pytest.raises(DocumentNotFound):
        await service.attach_file(depot.tenant, uuid4(), stored)
