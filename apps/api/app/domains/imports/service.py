"""Staging a file, applying it all at once, or setting it aside."""

import hashlib
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.catalog.service import CatalogConflict, CatalogNotFound, CatalogService
from app.domains.imports.checks import COLUMNS, RowCheck, check_rows
from app.domains.imports.models import (
    ImportBatch,
    ImportKind,
    ImportRow,
    ImportStatus,
    OpeningReceivable,
)
from app.domains.imports.reading import read_file
from app.domains.inventory.models import Batch
from app.domains.inventory.schemas import StockReceiptCreate
from app.domains.inventory.service import InventoryConflict, InventoryNotFound, InventoryService
from app.domains.pharmacies.service import PharmacyConflict, PharmacyService
from app.domains.tenants.models import Tenant
from app.services.audit import AuditService


class ImportNotFound(Exception):
    """No such import in this tenant."""


class ImportConflict(Exception):
    """The import cannot take this step in its current state."""


@dataclass(frozen=True, slots=True)
class ImportReport:
    batch: ImportBatch
    #: Every problem found, row by row, in file order.
    errors: list[dict]


def _raw_rows(rows: list[ImportRow]) -> list[tuple[int, dict[str, str], bool]]:
    return [
        (row.row_number, dict(row.raw.get("cells", {})), bool(row.raw.get("overflow")))
        for row in rows
    ]


class ImportService:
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

    async def stage(
        self, tenant_id: UUID, kind: ImportKind, filename: str, content: bytes, today: date
    ) -> ImportReport:
        """The dry run. Reads and checks the file; changes nothing but the staging rows."""
        required, optional = COLUMNS[kind]
        read = read_file(content, required=required, optional=optional)
        checks = (
            await check_rows(self.session, tenant_id, kind, read.rows, today)
            if not read.errors
            else []
        )
        error_count = sum(1 for check in checks if check.errors)
        batch = ImportBatch(
            tenant_id=tenant_id,
            kind=kind.value,
            status=(
                ImportStatus.INVALID.value
                if read.errors or error_count
                else ImportStatus.VALIDATED.value
            ),
            filename=(filename or "import.csv")[:255],
            file_sha256=hashlib.sha256(content).hexdigest(),
            row_count=len(read.rows) if not read.errors else 0,
            error_count=error_count,
            file_errors=read.errors,
            created_by=self.actor_user_id,
        )
        self.session.add(batch)
        await self.session.flush()
        if not read.errors:
            for (line, cells, overflow), check in zip(read.rows, checks, strict=True):
                self.session.add(
                    ImportRow(
                        tenant_id=tenant_id,
                        import_id=batch.id,
                        row_number=line,
                        raw={"cells": cells, "overflow": overflow},
                        errors=check.errors,
                    )
                )
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.IMPORT_STAGED, batch.id)
        return await self.report(tenant_id, batch.id)

    async def report(self, tenant_id: UUID, import_id: UUID) -> ImportReport:
        batch = await self.session.scalar(
            select(ImportBatch).where(
                ImportBatch.tenant_id == tenant_id, ImportBatch.id == import_id
            )
        )
        if batch is None:
            raise ImportNotFound
        rows = await self._rows(tenant_id, import_id)
        errors = [{"row_number": row.row_number, **error} for row in rows for error in row.errors]
        return ImportReport(batch=batch, errors=errors)

    async def commit(self, tenant_id: UUID, import_id: UUID, today: date) -> ImportReport:
        """Apply a clean file, all rows or none.

        The rows are checked again first, because the catalogue, the stock
        or the balances may have changed since the dry run. If anything now
        fails, nothing is applied and the import is marked invalid with the
        new problems, so the report always matches what was last checked.
        """
        batch = await self._lock(tenant_id, import_id)
        if batch.status != ImportStatus.VALIDATED:
            raise ImportConflict("Only an import that passed its checks can be applied.")
        kind = ImportKind(batch.kind)
        rows = await self._rows(tenant_id, import_id)
        checks = await check_rows(self.session, tenant_id, kind, _raw_rows(rows), today)
        if any(check.errors for check in checks):
            for row, check in zip(rows, checks, strict=True):
                row.errors = check.errors
            batch.status = ImportStatus.INVALID.value
            batch.error_count = sum(1 for check in checks if check.errors)
            await self.session.flush()
            return await self.report(tenant_id, import_id)

        currency = await self.session.scalar(
            select(Tenant.default_currency_code).where(Tenant.id == tenant_id)
        )
        if currency is None:
            raise ImportNotFound
        reference = f"IMPORT-{batch.id.hex[:8].upper()}"
        for row, check in zip(rows, checks, strict=True):
            try:
                row.target_id = await self._apply(
                    tenant_id, kind, check, batch.id, reference, currency
                )
            except (
                CatalogConflict,
                CatalogNotFound,
                InventoryConflict,
                InventoryNotFound,
                PharmacyConflict,
            ) as exc:
                raise ImportConflict(f"Row {row.row_number}: {exc}") from exc
        batch.status = ImportStatus.COMMITTED.value
        batch.committed_by = self.actor_user_id
        batch.committed_at = utc_now()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.IMPORT_COMMITTED, batch.id)
        return await self.report(tenant_id, import_id)

    async def discard(self, tenant_id: UUID, import_id: UUID) -> ImportReport:
        batch = await self._lock(tenant_id, import_id)
        if batch.status not in (ImportStatus.VALIDATED, ImportStatus.INVALID):
            raise ImportConflict("Only an import that has not been applied can be set aside.")
        batch.status = ImportStatus.DISCARDED.value
        batch.discarded_at = utc_now()
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.IMPORT_DISCARDED, batch.id)
        return await self.report(tenant_id, import_id)

    async def list_imports(self, tenant_id: UUID, kinds: set[ImportKind]) -> list[ImportBatch]:
        return list(
            await self.session.scalars(
                select(ImportBatch)
                .where(
                    ImportBatch.tenant_id == tenant_id,
                    ImportBatch.kind.in_({kind.value for kind in kinds}),
                )
                .order_by(ImportBatch.created_at.desc(), ImportBatch.id.desc())
                .limit(200)
            )
        )

    async def kind_of(self, tenant_id: UUID, import_id: UUID) -> ImportKind:
        kind = await self.session.scalar(
            select(ImportBatch.kind).where(
                ImportBatch.tenant_id == tenant_id, ImportBatch.id == import_id
            )
        )
        if kind is None:
            raise ImportNotFound
        return ImportKind(kind)

    async def _apply(
        self,
        tenant_id: UUID,
        kind: ImportKind,
        check: RowCheck,
        import_id: UUID,
        reference: str,
        currency: str,
    ) -> UUID:
        values = check.values
        if kind == ImportKind.CATALOGUE:
            catalog = CatalogService(
                self.session, actor_user_id=self.actor_user_id, request_id=self.request_id
            )
            product = await catalog.create_product(tenant_id, values["product"])
            return product.id
        if kind == ImportKind.PHARMACIES:
            pharmacies = PharmacyService(
                self.session, actor_user_id=self.actor_user_id, request_id=self.request_id
            )
            pharmacy = await pharmacies.create_pharmacy(tenant_id, values["record"])
            return pharmacy.id
        if kind == ImportKind.SUPPLIERS:
            catalog = CatalogService(
                self.session, actor_user_id=self.actor_user_id, request_id=self.request_id
            )
            supplier = await catalog.create_supplier(tenant_id, values["record"])
            return supplier.id
        if kind == ImportKind.OPENING_STOCK:
            # An earlier row of this file may have created the lot already.
            batch = values["batch"] or await self.session.scalar(
                select(Batch).where(
                    Batch.tenant_id == tenant_id,
                    Batch.product_id == values["product"].id,
                    Batch.batch_number == values["batch_number"],
                )
            )
            inventory = InventoryService(
                self.session, actor_user_id=self.actor_user_id, request_id=self.request_id
            )
            result = await inventory.receive_stock(
                tenant_id,
                StockReceiptCreate(
                    warehouse_id=values["warehouse"].id,
                    location_id=values["location"].id,
                    product_id=values["product"].id,
                    batch_id=batch.id if batch else None,
                    batch_number=None if batch else values["batch_number"],
                    expiry_date=None if batch else values["expiry_date"],
                    manufacture_date=None if batch else values["manufacture_date"],
                    quantity=values["quantity"],
                    reference=reference,
                ),
            )
            return result.movements[0].id
        balance = OpeningReceivable(
            tenant_id=tenant_id,
            pharmacy_id=values["pharmacy"].id,
            document_number=values["document_number"],
            document_date=values["document_date"],
            due_date=values["due_date"],
            amount=values["amount"],
            currency_code=currency,
            import_id=import_id,
        )
        self.session.add(balance)
        await self.session.flush()
        return balance.id

    async def _rows(self, tenant_id: UUID, import_id: UUID) -> list[ImportRow]:
        return list(
            await self.session.scalars(
                select(ImportRow)
                .where(ImportRow.tenant_id == tenant_id, ImportRow.import_id == import_id)
                .order_by(ImportRow.row_number)
            )
        )

    async def _lock(self, tenant_id: UUID, import_id: UUID) -> ImportBatch:
        batch = await self.session.scalar(
            select(ImportBatch)
            .where(ImportBatch.tenant_id == tenant_id, ImportBatch.id == import_id)
            .with_for_update()
        )
        if batch is None:
            raise ImportNotFound
        return batch

    async def _record(self, tenant_id: UUID, action: AuditActionCode, target_id: UUID) -> None:
        if not self.request_id:
            return
        await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=action,
            target_type="import",
            target_id=target_id,
            request_id=self.request_id,
        )
