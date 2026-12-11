"""Loading a catalogue, opening stock and opening balances from a file."""

from datetime import date
from http import HTTPStatus
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, File, Request, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    get_current_actor,
    require_authenticated_actor,
    require_csrf_token,
    require_permission,
)
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id
from app.core.errors import ApplicationError
from app.db.session import get_db_session
from app.domains.credit_control.service import aging_state
from app.domains.imports.checks import COLUMNS
from app.domains.imports.models import ImportKind, OpeningReceivable
from app.domains.imports.reading import MAX_BYTES
from app.domains.imports.schemas import (
    ImportRead,
    ImportReportRead,
    ImportTemplateRead,
    OpeningReceivableRead,
)
from app.domains.imports.service import (
    ImportConflict,
    ImportNotFound,
    ImportReport,
    ImportService,
)
from app.domains.pharmacies.models import Pharmacy
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor

router = APIRouter(tags=["Imports"])

#: Who may load each kind of file, and who may read about it: the same
#: permissions that guard creating products, booking stock and invoicing.
WRITE = {
    ImportKind.CATALOGUE: PermissionCode.PRODUCTS_MANAGE,
    ImportKind.OPENING_STOCK: PermissionCode.INVENTORY_ADJUST,
    ImportKind.OPENING_RECEIVABLES: PermissionCode.INVOICES_MANAGE,
    ImportKind.PHARMACIES: PermissionCode.PHARMACIES_MANAGE,
    ImportKind.SUPPLIERS: PermissionCode.SUPPLIERS_MANAGE,
}
READ = {
    ImportKind.CATALOGUE: PermissionCode.PRODUCTS_READ,
    ImportKind.OPENING_STOCK: PermissionCode.INVENTORY_READ,
    ImportKind.OPENING_RECEIVABLES: PermissionCode.INVOICES_READ,
    ImportKind.PHARMACIES: PermissionCode.PHARMACIES_READ,
    ImportKind.SUPPLIERS: PermissionCode.SUPPLIERS_READ,
}


def get_import_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    request: Request,
    actor: Annotated[CurrentActor, Depends(get_current_actor)],
) -> ImportService:
    return ImportService(session, actor_user_id=actor.user_id, request_id=request.state.request_id)


def _forbidden() -> ApplicationError:
    return ApplicationError(
        code="forbidden", message="Access denied", status_code=HTTPStatus.FORBIDDEN
    )


def _allowed(actor: CurrentActor, kind: ImportKind, table: dict) -> None:
    if table[kind].value not in actor.permissions:
        raise _forbidden()


def _raise(exc: Exception) -> NoReturn:
    if isinstance(exc, ImportConflict):
        raise ApplicationError(
            code="conflict", message=str(exc), status_code=HTTPStatus.CONFLICT
        ) from exc
    raise ApplicationError(
        code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
    ) from exc


def _report(report: ImportReport) -> ImportReportRead:
    return ImportReportRead.model_validate(
        {**ImportRead.model_validate(report.batch).model_dump(), "errors": report.errors}
    )


async def _kind(service: ImportService, actor: CurrentActor, import_id: UUID, table: dict):
    try:
        kind = await service.kind_of(current_tenant_id(actor), import_id)
    except ImportNotFound as exc:
        _raise(exc)
    _allowed(actor, kind, table)
    return kind


@router.get("/imports/templates/{kind}", response_model=ImportTemplateRead)
async def import_template(
    kind: ImportKind,
    actor: Annotated[CurrentActor, Depends(require_authenticated_actor)],
) -> ImportTemplateRead:
    _allowed(actor, kind, READ)
    required, optional = COLUMNS[kind]
    return ImportTemplateRead(
        kind=kind, required_columns=list(required), optional_columns=list(optional)
    )


@router.get("/imports", response_model=list[ImportRead])
async def list_imports(
    actor: Annotated[CurrentActor, Depends(require_authenticated_actor)],
    service: Annotated[ImportService, Depends(get_import_service)],
) -> list[ImportRead]:
    kinds = {kind for kind, code in READ.items() if code.value in actor.permissions}
    if not kinds:
        raise _forbidden()
    batches = await service.list_imports(current_tenant_id(actor), kinds)
    return [ImportRead.model_validate(batch) for batch in batches]


@router.post("/imports/{kind}", response_model=ImportReportRead, status_code=201)
async def stage_import(
    kind: ImportKind,
    actor: Annotated[CurrentActor, Depends(require_authenticated_actor)],
    service: Annotated[ImportService, Depends(get_import_service)],
    _: Annotated[None, Depends(require_csrf_token)],
    file: Annotated[UploadFile, File(...)],
) -> ImportReportRead:
    """The dry run: read and check the file. Nothing is applied."""
    _allowed(actor, kind, WRITE)
    content = await file.read(MAX_BYTES + 1)
    report = await service.stage(
        current_tenant_id(actor), kind, file.filename or "import.csv", content, date.today()
    )
    await commit_or_raise(service.session)
    return _report(report)


@router.get("/imports/{import_id}", response_model=ImportReportRead)
async def get_import(
    import_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_authenticated_actor)],
    service: Annotated[ImportService, Depends(get_import_service)],
) -> ImportReportRead:
    await _kind(service, actor, import_id, READ)
    return _report(await service.report(current_tenant_id(actor), import_id))


@router.post("/imports/{import_id}/commit", response_model=ImportReportRead)
async def commit_import(
    import_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_authenticated_actor)],
    service: Annotated[ImportService, Depends(get_import_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ImportReportRead:
    """Apply every row or none. Check `status`: a file that no longer passes
    is returned as `invalid` with the new problems and nothing applied."""
    await _kind(service, actor, import_id, WRITE)
    try:
        report = await service.commit(current_tenant_id(actor), import_id, date.today())
    except (ImportConflict, ImportNotFound) as exc:
        await service.session.rollback()
        _raise(exc)
    await commit_or_raise(service.session)
    return _report(report)


@router.post("/imports/{import_id}/discard", response_model=ImportReportRead)
async def discard_import(
    import_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_authenticated_actor)],
    service: Annotated[ImportService, Depends(get_import_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> ImportReportRead:
    await _kind(service, actor, import_id, WRITE)
    try:
        report = await service.discard(current_tenant_id(actor), import_id)
    except (ImportConflict, ImportNotFound) as exc:
        _raise(exc)
    await commit_or_raise(service.session)
    return _report(report)


@router.get("/receivables/opening-balances", response_model=list[OpeningReceivableRead])
async def list_opening_balances(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.INVOICES_READ))],
    service: Annotated[ImportService, Depends(get_import_service)],
    pharmacy_id: UUID | None = None,
) -> list[OpeningReceivableRead]:
    tenant_id = current_tenant_id(actor)
    query = (
        select(OpeningReceivable, Pharmacy.customer_code, Pharmacy.legal_name)
        .join(
            Pharmacy,
            (Pharmacy.tenant_id == OpeningReceivable.tenant_id)
            & (Pharmacy.id == OpeningReceivable.pharmacy_id),
        )
        .where(OpeningReceivable.tenant_id == tenant_id)
        .order_by(OpeningReceivable.due_date, OpeningReceivable.id)
    )
    if pharmacy_id is not None:
        query = query.where(OpeningReceivable.pharmacy_id == pharmacy_id)
    today = date.today()
    result = []
    for balance, code, name in (await service.session.execute(query)).all():
        state, days, bucket = aging_state(balance.due_date, balance.amount, today)
        result.append(
            OpeningReceivableRead(
                id=balance.id,
                pharmacy_id=balance.pharmacy_id,
                pharmacy_code=code,
                pharmacy_name=name,
                document_number=balance.document_number,
                document_date=balance.document_date,
                due_date=balance.due_date,
                amount=balance.amount,
                currency_code=balance.currency_code,
                state=state,
                days_overdue=days,
                aging_bucket=bucket,
                import_id=balance.import_id,
            )
        )
    return result
