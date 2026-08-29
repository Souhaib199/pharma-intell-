from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from app.db.metadata import target_metadata
from app.domains.equipment.schemas import EquipmentRequestDetailRead
from app.domains.professional.models import (
    Encounter,
    Patient,
    Prescription,
    ProfessionalProfile,
    ProfessionalRole,
)
from app.domains.professional.service import (
    ProfessionalConflict,
    ProfessionalContext,
    ProfessionalService,
)


def _context(role: str) -> ProfessionalContext:
    return ProfessionalContext(
        user=SimpleNamespace(id=uuid4(), tenant_id=uuid4()),
        membership=SimpleNamespace(role=role),
        workspace=SimpleNamespace(id=uuid4()),
        practice=SimpleNamespace(),
        profile=None,
        session=SimpleNamespace(),
    )


def test_professional_tables_and_scope_keys_are_registered() -> None:
    expected = {
        "medical_practices",
        "professional_profiles",
        "professional_patients",
        "professional_encounters",
        "professional_patient_conditions",
        "professional_patient_allergies",
        "professional_medication_history",
        "professional_prescriptions",
        "professional_prescription_lines",
        "equipment_catalog_items",
        "equipment_inquiries",
        "equipment_quotations",
        "equipment_milestones",
        "equipment_assets",
        "professional_support_tickets",
    }
    assert expected.issubset(target_metadata.tables)
    assert {"tenant_id", "workspace_id", "id"}.issubset(
        {column.name for column in Patient.__table__.primary_key.columns}
        | {column.name for column in Patient.__table__.columns}
    )
    assert any(
        constraint.name == "uq_patients_scope_id" for constraint in Patient.__table__.constraints
    )
    assert any(
        constraint.name == "uq_professional_profiles_scope_id"
        for constraint in ProfessionalProfile.__table__.constraints
    )


def test_clinical_composite_foreign_keys_are_scope_bound() -> None:
    for table, target in (
        (Encounter.__table__, "professional_patients"),
        (Encounter.__table__, "professional_profiles"),
        (Prescription.__table__, "professional_patients"),
        (Prescription.__table__, "professional_profiles"),
        (Prescription.__table__, "professional_encounters"),
    ):
        assert any(
            target in {element.target_fullname.split(".")[0] for element in constraint.elements}
            and len(constraint.elements) == 3
            for constraint in table.foreign_key_constraints
        )


def test_clinical_query_requires_tenant_and_workspace_predicates() -> None:
    context = _context(ProfessionalRole.DOCTOR.value)
    statement = select(Patient).where(
        Patient.tenant_id == context.user.tenant_id,
        Patient.workspace_id == context.workspace.id,
        Patient.id == uuid4(),
    )
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "professional_patients.tenant_id" in sql
    assert "professional_patients.workspace_id" in sql


def test_assistant_cannot_issue_prescriptions() -> None:
    service = ProfessionalService(AsyncMock(), _context(ProfessionalRole.ASSISTANT.value))
    with pytest.raises(ProfessionalConflict, match="Access denied"):
        service.require("prescriptions.write")


@pytest.mark.anyio
async def test_issued_prescription_is_immutable() -> None:
    service = ProfessionalService(AsyncMock(), _context(ProfessionalRole.DOCTOR.value))
    prescription = SimpleNamespace(status="issued")
    service._prescription = AsyncMock(return_value=prescription)

    result = await service.issue_prescription(uuid4())

    assert result is prescription
    service.session.flush.assert_not_awaited()


@pytest.mark.anyio
async def test_patient_summary_returns_detailed_prescriptions() -> None:
    session = AsyncMock()
    session.scalars.side_effect = [
        SimpleNamespace(all=lambda: []),
        SimpleNamespace(all=lambda: []),
        SimpleNamespace(all=lambda: []),
        SimpleNamespace(all=lambda: []),
    ]
    context = _context(ProfessionalRole.DOCTOR.value)
    service = ProfessionalService(session, context)
    patient_id = uuid4()
    prescription_id = uuid4()
    now = datetime.now(UTC)
    service.get_patient = AsyncMock(return_value=SimpleNamespace(id=patient_id, created_at=now))
    service._prescriptions = AsyncMock(
        return_value=[SimpleNamespace(id=prescription_id, created_at=now)]
    )
    detail = {"id": prescription_id, "created_at": now, "lines": []}
    service.prescription_detail = AsyncMock(return_value=detail)

    result = await service.summary(patient_id)

    assert result["recent_prescriptions"] == [detail]
    service.prescription_detail.assert_awaited_once_with(prescription_id)


def test_equipment_request_detail_schema_is_customer_safe() -> None:
    fields = set(EquipmentRequestDetailRead.model_fields)
    assert fields == {
        "id",
        "equipment_id",
        "quantity",
        "delivery_address",
        "planned_delivery_date",
        "notes",
        "status",
        "created_at",
        "updated_at",
        "quotations",
        "milestones",
        "assets",
    }


@pytest.mark.anyio
async def test_pharmacy_locator_only_queries_opted_in_usable_stock() -> None:
    session = AsyncMock()
    session.execute.return_value = SimpleNamespace(all=lambda: [])
    service = ProfessionalService(session, _context(ProfessionalRole.DOCTOR.value))

    await service.medicine_availability(uuid4())

    sql = str(session.execute.await_args.args[0].compile(dialect=postgresql.dialect()))
    assert "market_visibility" in sql
    assert "expiry_date" in sql
    assert "disposed_at" in sql
    assert "pharmacy_products.active" in sql
