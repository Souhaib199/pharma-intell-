"""Quality review, inspection, and lot release use cases."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.mixins import utc_now
from app.domains.actions.service import ActionService
from app.domains.actions.triggers import ActionTrigger
from app.domains.audit.actions import AuditActionCode
from app.domains.audit.models import AuditEvent
from app.domains.catalog.models import Product, Supplier
from app.domains.inventory.gates import (
    BatchCondition,
    GateFailure,
    LocationConditions,
    evaluate,
)
from app.domains.inventory.models import (
    Batch,
    BatchQualityStatus,
    InventoryBalance,
    StockLocation,
)
from app.domains.inventory.service import AvailabilityService
from app.domains.notifications.models import NotificationSeverity
from app.domains.notifications.service import NotificationService
from app.domains.quality.models import InspectionStatus, QualityCertificate, QualityInspection
from app.domains.quality.schemas import InspectionComplete, InspectionCreate
from app.services.audit import AuditService
from app.services.document_storage import (
    DocumentStorage,
    DocumentStorageUnavailable,
    StoredDocument,
    get_document_storage,
)


class QualityNotFound(Exception):
    """A quality resource is absent or outside the current tenant."""


class QualityConflict(Exception):
    """A quality operation conflicts with the current lifecycle state."""


class QualityStorageUnavailable(Exception):
    """Certificate storage is not configured for this environment."""


@dataclass(frozen=True, slots=True)
class QualityBatchRecord:
    batch: Batch
    product: Product
    supplier_name: str | None
    quantity: int
    inspection_status: str
    inspection_count: int
    certificate_count: int


@dataclass(frozen=True, slots=True)
class BatchPlacementRecord:
    """Where one lot physically sits, and what release would do to it there.

    Release is gate 2 of three. A lot signed off while it stands in the
    quarantine bay stays unsellable until somebody puts it away, and a
    pharmacist who signs expecting stock to appear and finds none stops
    trusting the screen. So the verdict is computed here, by the same
    function that decides availability, rather than guessed at by the client
    from a location code.
    """

    location_id: UUID
    location_code: str
    location_name: str
    quantity: int
    available_quantity: int
    sellable_after_release: bool
    failures: tuple[GateFailure, ...]


@dataclass(frozen=True, slots=True)
class QualityBatchDetailRecord:
    summary: QualityBatchRecord
    inspections: list[QualityInspection]
    certificates: list[QualityCertificate]
    placements: list[BatchPlacementRecord]

    @property
    def units_sellable_after_release(self) -> int:
        return sum(p.quantity for p in self.placements if p.sellable_after_release)

    @property
    def units_held_after_release(self) -> int:
        return sum(p.quantity for p in self.placements if not p.sellable_after_release)


@dataclass(frozen=True, slots=True)
class QualityBatchPageResult:
    items: list[QualityBatchRecord]
    page: int
    page_size: int
    total: int


class QualityService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        actor_user_id: UUID | None = None,
        request_id: str | None = None,
        settings: Settings,
    ) -> None:
        self.session = session
        self.actor_user_id = actor_user_id
        self.request_id = request_id
        self.audit = AuditService(session)
        self.notifications = NotificationService(session, actor_user_id) if actor_user_id else None
        self.storage: DocumentStorage = get_document_storage(settings)
        self.actions = ActionService(session, actor_user_id, notifications=self.notifications)
        self.availability = AvailabilityService(session, actions=self.actions)

    async def list_batches(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        quality_status: BatchQualityStatus | None = None,
        search: str | None = None,
    ) -> QualityBatchPageResult:
        self._validate_pagination(page, page_size)
        statement = self._batch_statement(tenant_id)
        count_statement = (
            select(Batch.id)
            .join(
                Product, and_(Product.tenant_id == Batch.tenant_id, Product.id == Batch.product_id)
            )
            .where(Batch.tenant_id == tenant_id)
        )
        if quality_status is not None:
            statement = statement.where(Batch.quality_status == quality_status.value)
            count_statement = count_statement.where(Batch.quality_status == quality_status.value)
        if search and (term := search.strip()):
            pattern = f"%{term}%"
            search_filter = and_(
                Product.product_code.ilike(pattern.upper())
                | Product.commercial_name.ilike(pattern)
                | Batch.batch_number.ilike(pattern)
            )
            statement = statement.where(search_filter)
            count_statement = count_statement.where(search_filter)
        total = int(
            await self.session.scalar(select(func.count()).select_from(count_statement.subquery()))
            or 0
        )
        result = await self.session.execute(
            statement.order_by(
                case(
                    (Batch.quality_status == BatchQualityStatus.QUARANTINED.value, 0),
                    (Batch.quality_status == BatchQualityStatus.UNDER_REVIEW.value, 1),
                    (Batch.quality_status == BatchQualityStatus.RELEASED.value, 2),
                    else_=3,
                ),
                Batch.expiry_date,
                Batch.batch_number,
                Batch.id,
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return QualityBatchPageResult(
            [self._batch_record(row) for row in result.all()], page, page_size, total
        )

    async def get_batch(self, tenant_id: UUID, batch_id: UUID) -> QualityBatchDetailRecord:
        result = await self.session.execute(
            self._batch_statement(tenant_id).where(Batch.id == batch_id)
        )
        row = result.first()
        if row is None:
            raise QualityNotFound
        inspections = list(
            (
                await self.session.scalars(
                    select(QualityInspection)
                    .where(
                        QualityInspection.tenant_id == tenant_id,
                        QualityInspection.batch_id == batch_id,
                    )
                    .order_by(QualityInspection.created_at.desc(), QualityInspection.id.desc())
                )
            ).all()
        )
        certificates = list(
            (
                await self.session.scalars(
                    select(QualityCertificate)
                    .where(
                        QualityCertificate.tenant_id == tenant_id,
                        QualityCertificate.batch_id == batch_id,
                    )
                    .order_by(QualityCertificate.created_at.desc(), QualityCertificate.id.desc())
                )
            ).all()
        )
        record = self._batch_record(row)
        placements = await self._placements(tenant_id, record)
        return QualityBatchDetailRecord(record, inspections, certificates, placements)

    async def _placements(
        self,
        tenant_id: UUID,
        record: QualityBatchRecord,
    ) -> list[BatchPlacementRecord]:
        """Where this lot stands, and whether releasing it would free it.

        The verdict asks a hypothetical question — "released, would this be
        sellable?" — so the batch's own quality status is set to released
        before evaluating. Everything else is read as it actually is: an
        expired lot in a cold room still fails, and saying so before the
        signature is the point.
        """
        rows = (
            await self.session.execute(
                select(InventoryBalance, StockLocation)
                .join(
                    StockLocation,
                    and_(
                        StockLocation.tenant_id == InventoryBalance.tenant_id,
                        StockLocation.id == InventoryBalance.location_id,
                    ),
                )
                .where(
                    InventoryBalance.tenant_id == tenant_id,
                    InventoryBalance.batch_id == record.batch.id,
                    InventoryBalance.quantity > 0,
                )
                .order_by(StockLocation.location_code)
            )
        ).all()

        today = utc_now().date()
        placements: list[BatchPlacementRecord] = []
        for balance, location in rows:
            verdict = evaluate(
                BatchCondition(
                    quality_status=BatchQualityStatus.RELEASED.value,
                    status=record.batch.status,
                    expiry_date=record.batch.expiry_date,
                ),
                LocationConditions(
                    purpose=location.location_type,
                    status=location.status,
                    temperature_class=location.temperature_class,
                    secure=location.secure,
                ),
                record.product.storage_class,
                today,
            )
            placements.append(
                BatchPlacementRecord(
                    location_id=location.id,
                    location_code=location.location_code,
                    location_name=location.name,
                    quantity=int(balance.quantity),
                    available_quantity=int(balance.available_quantity),
                    sellable_after_release=verdict.sellable,
                    failures=verdict.failures,
                )
            )
        return placements

    async def summary(self, tenant_id: UUID) -> tuple[int, int, int, int, bool]:
        rows = await self.session.execute(
            select(Batch.quality_status, func.count(Batch.id))
            .where(Batch.tenant_id == tenant_id)
            .group_by(Batch.quality_status)
        )
        counts = {str(status): int(count) for status, count in rows.all()}
        return (
            counts.get(BatchQualityStatus.QUARANTINED.value, 0),
            counts.get(BatchQualityStatus.UNDER_REVIEW.value, 0),
            counts.get(BatchQualityStatus.RELEASED.value, 0),
            counts.get(BatchQualityStatus.REJECTED.value, 0),
            self.storage.configured,
        )

    async def start_review(self, tenant_id: UUID, batch_id: UUID) -> QualityBatchDetailRecord:
        batch = await self._lock_batch(tenant_id, batch_id)
        self._require_state(batch, BatchQualityStatus.QUARANTINED, "start quality review")
        batch.quality_status = BatchQualityStatus.UNDER_REVIEW.value
        await self.session.flush()
        await self._audit(tenant_id, AuditActionCode.BATCH_QUALITY_REVIEW_STARTED, batch.id)
        await self._notify(
            tenant_id,
            "quality.batch_ready_for_review",
            batch.id,
            "Batch ready for quality review",
            f"Lot {batch.batch_number} is awaiting quality review.",
            NotificationSeverity.WARNING,
            "quality.read",
            "batch:review:" + str(batch.id),
        )
        return await self.get_batch(tenant_id, batch.id)

    async def create_inspection(
        self, tenant_id: UUID, batch_id: UUID, data: InspectionCreate
    ) -> QualityInspection:
        batch = await self._lock_batch(tenant_id, batch_id)
        self._require_state(batch, BatchQualityStatus.UNDER_REVIEW, "create an inspection")
        inspection = QualityInspection(
            tenant_id=tenant_id,
            batch_id=batch.id,
            product_id=batch.product_id,
            created_by=self._require_actor(),
            **data.model_dump(),
        )
        self.session.add(inspection)
        await self.session.flush()
        await self._audit(tenant_id, AuditActionCode.QUALITY_INSPECTION_CREATED, inspection.id)
        return inspection

    async def complete_inspection(
        self, tenant_id: UUID, inspection_id: UUID, data: InspectionComplete
    ) -> QualityInspection:
        inspection = await self.session.scalar(
            select(QualityInspection)
            .where(
                QualityInspection.tenant_id == tenant_id,
                QualityInspection.id == inspection_id,
            )
            .with_for_update()
        )
        if inspection is None:
            raise QualityNotFound
        if inspection.status != InspectionStatus.PENDING.value:
            raise QualityConflict("Only pending inspections can be completed.")
        inspection.status = data.status.value
        inspection.result_summary = data.result_summary
        inspection.reviewed_by = self._require_actor()
        inspection.reviewed_at = utc_now()
        await self.session.flush()
        await self._audit(tenant_id, AuditActionCode.QUALITY_INSPECTION_COMPLETED, inspection.id)
        return inspection

    async def release_batch(self, tenant_id: UUID, batch_id: UUID) -> QualityBatchDetailRecord:
        batch = await self._lock_batch(tenant_id, batch_id)
        self._require_state(batch, BatchQualityStatus.UNDER_REVIEW, "release this batch")
        passed = await self.session.scalar(
            select(func.count(QualityInspection.id)).where(
                QualityInspection.tenant_id == tenant_id,
                QualityInspection.batch_id == batch.id,
                QualityInspection.status == InspectionStatus.PASSED.value,
            )
        )
        if not passed:
            raise QualityConflict(
                "A passed inspection is required before this batch can be released."
            )
        batch.quality_status = BatchQualityStatus.RELEASED.value
        await self.session.flush()
        # Release is not a status change, it is a stock movement in all but
        # name. Before this line the batch was marked released, a
        # notification said the lot was sellable, and every box stayed at
        # zero available because nothing recomputed the balance.
        moved = await self.availability.recompute_batch(tenant_id, batch.id, releasing=True)
        await self._audit(tenant_id, AuditActionCode.BATCH_RELEASED, batch.id)
        await self._raise_if_no_certificate(tenant_id, batch)
        await self._notify(
            tenant_id,
            "quality.batch_released",
            batch.id,
            "Batch released for sale",
            (
                f"Lot {batch.batch_number} passed review and is now sellable."
                if moved
                else (
                    f"Lot {batch.batch_number} passed review. It is not yet sellable: "
                    f"the stock is still waiting to be put away."
                )
            ),
            NotificationSeverity.SUCCESS if moved else NotificationSeverity.WARNING,
            "inventory.read",
            "batch:released:" + str(batch.id),
        )
        return await self.get_batch(tenant_id, batch.id)

    async def reject_batch(self, tenant_id: UUID, batch_id: UUID) -> QualityBatchDetailRecord:
        batch = await self._lock_batch(tenant_id, batch_id)
        if batch.quality_status not in {
            BatchQualityStatus.QUARANTINED.value,
            BatchQualityStatus.UNDER_REVIEW.value,
        }:
            raise QualityConflict("Only quarantined or under-review batches can be rejected.")
        batch.quality_status = BatchQualityStatus.REJECTED.value
        await self.session.flush()
        # A complaint can arrive after release. Without this, rejection
        # changed a column while the boxes stayed pickable and shipped.
        await self.availability.recompute_batch(tenant_id, batch.id)
        await self._audit(tenant_id, AuditActionCode.BATCH_REJECTED, batch.id)
        await self._notify(
            tenant_id,
            "quality.batch_rejected",
            batch.id,
            "Batch rejected",
            f"Lot {batch.batch_number} was rejected and remains unavailable for sale.",
            NotificationSeverity.WARNING,
            "inventory.read",
            "batch:rejected:" + str(batch.id),
        )
        return await self.get_batch(tenant_id, batch.id)

    async def _raise_if_no_certificate(self, tenant_id: UUID, batch: Batch) -> None:
        """A lot released with nothing on file to show why it was safe to.

        Release only demands a passed inspection, and that stays the rule:
        whether a certificate must exist before release is a question for the
        pharmacist responsible, not for this code. What can be said without
        deciding it is that an inspector will ask for the paper, and today
        nobody would notice it was never uploaded.
        """
        held = await self.session.scalar(
            select(func.count(QualityCertificate.id)).where(
                QualityCertificate.tenant_id == tenant_id,
                QualityCertificate.batch_id == batch.id,
            )
        )
        if held:
            return
        await self.actions.raise_action(
            tenant_id=tenant_id,
            trigger=ActionTrigger.CERTIFICATE_MISSING,
            dedupe_key=f"certificate-missing:{batch.id}",
            title=f"Lot {batch.batch_number} libéré sans certificat au dossier",
            description=(
                "Le lot a été libéré sur la base d'une inspection, mais aucun certificat "
                "n'a été téléversé. Joindre le certificat du fabricant ou du laboratoire."
            ),
            source_type="batch",
            source_id=batch.id,
        )

    async def _notify(
        self,
        tenant_id: UUID,
        event_type: str,
        entity_id: UUID,
        title: str,
        message: str,
        severity: NotificationSeverity,
        permission: str,
        deduplication_key: str,
    ) -> None:
        if self.notifications is None:
            return
        await self.notifications.emit(
            tenant_id=tenant_id,
            event_type=event_type,
            aggregate_type="batch",
            aggregate_id=entity_id,
            deduplication_key=deduplication_key,
            notification_type=event_type,
            title=title,
            message=message,
            severity=severity,
            required_permission=permission,
            entity_type="batch",
            entity_id=entity_id,
        )

    async def create_certificate(
        self,
        tenant_id: UUID,
        batch_id: UUID,
        *,
        certificate_type: str,
        certificate_number: str | None,
        issuing_entity: str,
        issue_date: date,
        expiry_date: date | None,
        document: StoredDocument,
    ) -> QualityCertificate:
        batch = await self._lock_batch(tenant_id, batch_id)
        certificate = QualityCertificate(
            tenant_id=tenant_id,
            batch_id=batch.id,
            product_id=batch.product_id,
            certificate_type=certificate_type,
            certificate_number=certificate_number,
            issuing_entity=issuing_entity,
            issue_date=issue_date,
            expiry_date=expiry_date,
            original_filename=document.original_filename,
            storage_id=document.storage_id,
            content_type=document.content_type,
            size_bytes=document.size_bytes,
            uploaded_by=self._require_actor(),
        )
        self.session.add(certificate)
        await self.session.flush()
        await self._audit(tenant_id, AuditActionCode.QUALITY_CERTIFICATE_UPLOADED, certificate.id)
        return certificate

    async def store_document(
        self, tenant_id: UUID, filename: str | None, content_type: str | None, data: bytes
    ) -> StoredDocument:
        try:
            return await self.storage.store(tenant_id, filename, content_type, data)
        except DocumentStorageUnavailable as exc:
            raise QualityStorageUnavailable(str(exc)) from exc

    async def document_content(self, tenant_id: UUID, certificate: QualityCertificate) -> bytes:
        if not certificate.storage_id or not certificate.content_type:
            raise QualityStorageUnavailable("This certificate has no stored document.")
        try:
            return await self.storage.read(
                tenant_id, certificate.storage_id, certificate.content_type
            )
        except DocumentStorageUnavailable as exc:
            raise QualityStorageUnavailable(str(exc)) from exc

    async def get_certificate(self, tenant_id: UUID, certificate_id: UUID) -> QualityCertificate:
        certificate = await self.session.scalar(
            select(QualityCertificate).where(
                QualityCertificate.tenant_id == tenant_id,
                QualityCertificate.id == certificate_id,
            )
        )
        if certificate is None:
            raise QualityNotFound
        return certificate

    def _batch_statement(self, tenant_id: UUID):
        quantity = (
            select(func.coalesce(func.sum(InventoryBalance.quantity), 0))
            .where(
                InventoryBalance.tenant_id == Batch.tenant_id,
                InventoryBalance.batch_id == Batch.id,
                InventoryBalance.product_id == Batch.product_id,
            )
            .correlate(Batch)
            .scalar_subquery()
        )
        inspection_count = (
            select(func.count(QualityInspection.id))
            .where(
                QualityInspection.tenant_id == Batch.tenant_id,
                QualityInspection.batch_id == Batch.id,
            )
            .correlate(Batch)
            .scalar_subquery()
        )
        latest_inspection = (
            select(QualityInspection.status)
            .where(
                QualityInspection.tenant_id == Batch.tenant_id,
                QualityInspection.batch_id == Batch.id,
            )
            .order_by(QualityInspection.created_at.desc(), QualityInspection.id.desc())
            .limit(1)
            .correlate(Batch)
            .scalar_subquery()
        )
        certificate_count = (
            select(func.count(QualityCertificate.id))
            .where(
                QualityCertificate.tenant_id == Batch.tenant_id,
                QualityCertificate.batch_id == Batch.id,
            )
            .correlate(Batch)
            .scalar_subquery()
        )
        return (
            select(
                Batch,
                Product,
                Supplier,
                quantity,
                func.coalesce(latest_inspection, "not_started"),
                inspection_count,
                certificate_count,
            )
            .join(
                Product, and_(Product.tenant_id == Batch.tenant_id, Product.id == Batch.product_id)
            )
            .outerjoin(
                Supplier,
                and_(Supplier.tenant_id == Batch.tenant_id, Supplier.id == Batch.supplier_id),
            )
            .where(Batch.tenant_id == tenant_id)
        )

    async def _lock_batch(self, tenant_id: UUID, batch_id: UUID) -> Batch:
        batch = await self.session.scalar(
            select(Batch)
            .where(Batch.tenant_id == tenant_id, Batch.id == batch_id)
            .with_for_update()
        )
        if batch is None:
            raise QualityNotFound
        return batch

    @staticmethod
    def _require_state(batch: Batch, expected: BatchQualityStatus, action: str) -> None:
        if batch.quality_status != expected.value:
            raise QualityConflict(f"Only {expected.value.replace('_', ' ')} batches can {action}.")

    def _require_actor(self) -> UUID:
        if self.actor_user_id is None:
            raise QualityConflict("An authenticated actor is required for quality operations.")
        return self.actor_user_id

    async def _audit(
        self, tenant_id: UUID, action_code: AuditActionCode, target_id: UUID
    ) -> AuditEvent | None:
        if self.actor_user_id is None or not self.request_id:
            return None
        return await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=action_code,
            target_type=action_code.value.split(".")[0],
            target_id=target_id,
            request_id=self.request_id,
        )

    @staticmethod
    def _batch_record(row) -> QualityBatchRecord:
        return QualityBatchRecord(
            batch=row[0],
            product=row[1],
            supplier_name=row[2].display_name or row[2].legal_name if row[2] else None,
            quantity=int(row[3] or 0),
            inspection_status=str(row[4]),
            inspection_count=int(row[5] or 0),
            certificate_count=int(row[6] or 0),
        )

    @staticmethod
    def _validate_pagination(page: int, page_size: int) -> None:
        if page < 1 or page_size < 1 or page_size > 100:
            raise QualityConflict("Invalid pagination parameters.")
