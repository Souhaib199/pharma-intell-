"""Recording the house's licences and cahiers des charges, and warning on time."""

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.actions.service import ActionService
from app.domains.actions.triggers import ActionTrigger
from app.domains.audit.actions import AuditActionCode
from app.domains.compliance.models import (
    RegulatoryDocument,
    RegulatoryDocumentStatus,
    RegulatoryDocumentType,
)
from app.domains.compliance.schemas import RegulatoryDocumentCreate, RegulatoryDocumentFields
from app.domains.inventory.models import Warehouse
from app.services.audit import AuditService
from app.services.document_storage import StoredDocument

TYPE_LABELS = {
    RegulatoryDocumentType.LICENCE.value: "Licence",
    RegulatoryDocumentType.CAHIER_DES_CHARGES.value: "Cahier des charges",
    RegulatoryDocumentType.OTHER.value: "Document",
}


class DocumentNotFound(Exception):
    """The paper or its depot does not exist in this tenant."""


class DocumentConflict(Exception):
    """The step is not allowed in the paper's current state."""


@dataclass(frozen=True, slots=True)
class DocumentRow:
    id: UUID
    warehouse_id: UUID | None
    warehouse_code: str | None
    document_type: str
    title: str
    reference: str | None
    issued_on: date | None
    expires_on: date
    notice_days: int
    notes: str | None
    status: str
    superseded_by_id: UUID | None
    withdrawn_reason: str | None
    days_left: int
    standing: str | None
    has_file: bool
    original_filename: str | None
    created_at: datetime
    updated_at: datetime


def standing(document: RegulatoryDocument, today: date) -> str | None:
    if document.status != RegulatoryDocumentStatus.CURRENT:
        return None
    days_left = (document.expires_on - today).days
    if days_left < 0:
        return "expired"
    if days_left <= document.notice_days:
        return "due"
    return "ok"


async def list_documents(
    session: AsyncSession,
    tenant_id: UUID,
    today: date,
    *,
    status: str | None = None,
    document_id: UUID | None = None,
) -> list[DocumentRow]:
    query = (
        select(RegulatoryDocument, Warehouse.warehouse_code)
        .outerjoin(
            Warehouse,
            (Warehouse.tenant_id == RegulatoryDocument.tenant_id)
            & (Warehouse.id == RegulatoryDocument.warehouse_id),
        )
        .where(RegulatoryDocument.tenant_id == tenant_id)
        .order_by(RegulatoryDocument.expires_on, RegulatoryDocument.id)
    )
    if status is not None:
        query = query.where(RegulatoryDocument.status == status)
    if document_id is not None:
        query = query.where(RegulatoryDocument.id == document_id)
    return [
        DocumentRow(
            id=document.id,
            warehouse_id=document.warehouse_id,
            warehouse_code=code,
            document_type=document.document_type,
            title=document.title,
            reference=document.reference,
            issued_on=document.issued_on,
            expires_on=document.expires_on,
            notice_days=document.notice_days,
            notes=document.notes,
            status=document.status,
            superseded_by_id=document.superseded_by_id,
            withdrawn_reason=document.withdrawn_reason,
            days_left=(document.expires_on - today).days,
            standing=standing(document, today),
            has_file=document.storage_id is not None,
            original_filename=document.original_filename,
            created_at=document.created_at,
            updated_at=document.updated_at,
        )
        for document, code in (await session.execute(query)).all()
    ]


async def raise_document_actions(
    session: AsyncSession, tenant_id: UUID, actions: ActionService, today: date
) -> int:
    """One Action per current paper inside its warning period or past its date.

    The dedupe key carries the expiry date, so recording a renewal (a new
    paper with a later date) or correcting the date starts afresh instead of
    reopening the old Action.
    """
    raised = 0
    for row in await list_documents(
        session, tenant_id, today, status=RegulatoryDocumentStatus.CURRENT.value
    ):
        if row.standing not in ("due", "expired"):
            continue
        label = TYPE_LABELS[row.document_type]
        where = f" ({row.warehouse_code})" if row.warehouse_code else ""
        when = (
            f"a expiré le {row.expires_on.isoformat()}"
            if row.standing == "expired"
            else f"expire le {row.expires_on.isoformat()}, dans {row.days_left} jour(s)"
        )
        reference = f" Référence : {row.reference}." if row.reference else ""
        result = await actions.raise_action(
            tenant_id=tenant_id,
            trigger=ActionTrigger.REGULATORY_DOCUMENT_EXPIRING,
            dedupe_key=f"document:{row.id}:{row.expires_on.isoformat()}",
            title=f"{label} {row.title}{where} {when}"[:200],
            description=(
                f"{label} « {row.title} »{where} {when}.{reference} "
                "Enregistrez le document renouvelé pour clore cette action."
            ),
            source_type="regulatory_document",
            source_id=row.id,
        )
        raised += int(result.created)
    return raised


class ComplianceService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        actor_user_id: UUID,
        request_id: str | None = None,
    ) -> None:
        self.session = session
        self.actor_user_id = actor_user_id
        self.request_id = request_id
        self.audit = AuditService(session)

    async def record(self, tenant_id: UUID, data: RegulatoryDocumentCreate) -> RegulatoryDocument:
        await self._check_warehouse(tenant_id, data.warehouse_id)
        replaced = None
        if data.replaces_id is not None:
            replaced = await self._lock(tenant_id, data.replaces_id)
            if replaced.status != RegulatoryDocumentStatus.CURRENT:
                raise DocumentConflict("Only a current document can be replaced.")
        document = RegulatoryDocument(
            tenant_id=tenant_id,
            **self._fields(data),
            status=RegulatoryDocumentStatus.CURRENT.value,
            created_by=self.actor_user_id,
            updated_by=self.actor_user_id,
        )
        self.session.add(document)
        await self.session.flush()
        if replaced is not None:
            replaced.status = RegulatoryDocumentStatus.SUPERSEDED.value
            replaced.superseded_by_id = document.id
            replaced.updated_by = self.actor_user_id
            await self.session.flush()
            await self._record(tenant_id, AuditActionCode.COMPLIANCE_DOCUMENT_UPDATED, replaced.id)
        await self._record(tenant_id, AuditActionCode.COMPLIANCE_DOCUMENT_RECORDED, document.id)
        return document

    async def update(
        self, tenant_id: UUID, document_id: UUID, data: RegulatoryDocumentFields
    ) -> RegulatoryDocument:
        """Correct what was typed. A renewal is a new document, not an edit."""
        document = await self._lock(tenant_id, document_id)
        if document.status != RegulatoryDocumentStatus.CURRENT:
            raise DocumentConflict("Only a current document can be corrected.")
        await self._check_warehouse(tenant_id, data.warehouse_id)
        for name, value in self._fields(data).items():
            setattr(document, name, value)
        document.updated_by = self.actor_user_id
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.COMPLIANCE_DOCUMENT_UPDATED, document.id)
        return document

    async def withdraw(self, tenant_id: UUID, document_id: UUID, reason: str) -> RegulatoryDocument:
        document = await self._lock(tenant_id, document_id)
        if document.status != RegulatoryDocumentStatus.CURRENT:
            raise DocumentConflict("Only a current document can be withdrawn.")
        document.status = RegulatoryDocumentStatus.WITHDRAWN.value
        document.withdrawn_reason = reason.strip()
        document.updated_by = self.actor_user_id
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.COMPLIANCE_DOCUMENT_WITHDRAWN, document.id)
        return document

    async def attach_file(
        self, tenant_id: UUID, document_id: UUID, stored: StoredDocument
    ) -> RegulatoryDocument:
        """Keep the scan of the paper with its record, replacing any earlier one.

        A replaced or withdrawn paper keeps the scan it had: it is the record
        of what the depot traded under at the time, and is not edited after.
        """
        document = await self._lock(tenant_id, document_id)
        if document.status != RegulatoryDocumentStatus.CURRENT:
            raise DocumentConflict("A scan can only be attached to a current document.")
        document.original_filename = stored.original_filename
        document.storage_id = stored.storage_id
        document.content_type = stored.content_type
        document.size_bytes = stored.size_bytes
        document.updated_by = self.actor_user_id
        await self.session.flush()
        await self._record(
            tenant_id, AuditActionCode.COMPLIANCE_DOCUMENT_FILE_ATTACHED, document.id
        )
        return document

    async def get(self, tenant_id: UUID, document_id: UUID) -> RegulatoryDocument:
        document = await self.session.scalar(
            select(RegulatoryDocument).where(
                RegulatoryDocument.tenant_id == tenant_id, RegulatoryDocument.id == document_id
            )
        )
        if document is None:
            raise DocumentNotFound
        return document

    @staticmethod
    def _fields(data: RegulatoryDocumentFields) -> dict:
        return {
            "warehouse_id": data.warehouse_id,
            "document_type": data.document_type.value,
            "title": data.title.strip(),
            "reference": (data.reference.strip() or None) if data.reference else None,
            "issued_on": data.issued_on,
            "expires_on": data.expires_on,
            "notice_days": data.notice_days,
            "notes": (data.notes.strip() or None) if data.notes else None,
        }

    async def _check_warehouse(self, tenant_id: UUID, warehouse_id: UUID | None) -> None:
        if warehouse_id is None:
            return
        found = await self.session.scalar(
            select(Warehouse.id).where(
                Warehouse.tenant_id == tenant_id, Warehouse.id == warehouse_id
            )
        )
        if found is None:
            raise DocumentNotFound

    async def _lock(self, tenant_id: UUID, document_id: UUID) -> RegulatoryDocument:
        document = await self.session.scalar(
            select(RegulatoryDocument)
            .where(RegulatoryDocument.tenant_id == tenant_id, RegulatoryDocument.id == document_id)
            .with_for_update()
        )
        if document is None:
            raise DocumentNotFound
        return document

    async def _record(self, tenant_id: UUID, action: AuditActionCode, target_id: UUID) -> None:
        if not self.request_id:
            return
        await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=action,
            target_type="regulatory_document",
            target_id=target_id,
            request_id=self.request_id,
        )
