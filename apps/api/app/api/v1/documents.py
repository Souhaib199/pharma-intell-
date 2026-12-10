"""Everything the depot prints, as data.

These return JSON rather than a rendered PDF. The browser already shapes
Arabic correctly, hyphenates, paginates and embeds its own fonts, and it
is on every machine in the depot; a server-side renderer would be a second
layout engine to keep in step with the first, and one more thing to install
on a machine in Algiers. The print stylesheet lives with the screens.
"""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_document_service, require_permission
from app.api.v1.admin._helpers import current_tenant_id
from app.core.errors import ApplicationError
from app.domains.documents.schemas import (
    BatchLabelSheet,
    DeliveryDocument,
    InvoiceDocument,
)
from app.domains.documents.service import DocumentNotFound, DocumentService
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor

router = APIRouter(tags=["Documents"])

# One sheet of labels at a time. A warehouse prints the lots it just put
# away, not the whole catalogue, and an unbounded id list is an unbounded
# query.
MAX_LABELS = 60


def _not_found(exc: DocumentNotFound) -> ApplicationError:
    return ApplicationError(
        code="not_found",
        message="Resource not found",
        status_code=HTTPStatus.NOT_FOUND,
    )


@router.get("/invoices/{invoice_id}/document", response_model=InvoiceDocument)
async def invoice_document(
    invoice_id: UUID,
    service: Annotated[DocumentService, Depends(get_document_service)],
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVOICES_READ))],
) -> InvoiceDocument:
    try:
        return await service.invoice_document(current_tenant_id(actor), invoice_id)
    except DocumentNotFound as exc:
        raise _not_found(exc) from exc


@router.get("/deliveries/{delivery_id}/document", response_model=DeliveryDocument)
async def delivery_document(
    delivery_id: UUID,
    service: Annotated[DocumentService, Depends(get_document_service)],
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.DELIVERIES_READ))],
) -> DeliveryDocument:
    try:
        return await service.delivery_document(current_tenant_id(actor), delivery_id)
    except DocumentNotFound as exc:
        raise _not_found(exc) from exc


@router.get("/inventory/batch-labels", response_model=BatchLabelSheet)
async def batch_labels(
    service: Annotated[DocumentService, Depends(get_document_service)],
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVENTORY_READ))],
    batch_id: Annotated[list[UUID], Query(min_length=1, max_length=MAX_LABELS)],
) -> BatchLabelSheet:
    try:
        return await service.batch_labels(current_tenant_id(actor), batch_id)
    except DocumentNotFound as exc:
        raise _not_found(exc) from exc
