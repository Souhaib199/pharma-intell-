from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.dependencies import (
    get_deletion_service,
    get_delivery_proof_service,
    get_logistics_service,
    require_csrf_token,
    require_permission,
)
from app.api.v1.admin._helpers import commit_or_raise, current_tenant_id, raise_deletion_error
from app.core.errors import ApplicationError
from app.domains.fulfillment.schemas import (
    DeliveryCreate,
    DeliveryPage,
    DeliveryProofCreate,
    DeliveryProofLineRead,
    DeliveryProofRead,
    DeliveryRead,
    DeliveryUpdate,
    VehicleCreate,
    VehiclePage,
    VehicleRead,
    VehicleUpdate,
)
from app.domains.logistics.models import DeliveryStatus, VehicleStatus
from app.domains.logistics.proof_service import (
    CountedLine,
    DeliveryProofService,
    ProofConflict,
    ProofNotFound,
    ProofRecord,
)
from app.domains.logistics.service import (
    DeliveryRecord,
    LogisticsConflict,
    LogisticsNotFound,
    LogisticsService,
)
from app.domains.rbac.permissions import PermissionCode
from app.services.authorization import CurrentActor
from app.services.deletion import DeletionBlocked, DeletionNotFound, DeletionService

router = APIRouter(tags=["logistics"])


def _raise_logistics_error(exc: Exception) -> None:
    if isinstance(exc, LogisticsNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
        ) from exc
    if isinstance(exc, LogisticsConflict):
        raise ApplicationError(
            code="conflict", message=str(exc), status_code=HTTPStatus.CONFLICT
        ) from exc
    if isinstance(exc, ValueError):
        raise ApplicationError(
            code="validation_error", message=str(exc), status_code=HTTPStatus.UNPROCESSABLE_ENTITY
        ) from exc
    raise exc


def _vehicle_read(vehicle) -> VehicleRead:
    return VehicleRead.model_validate(vehicle)


def _delivery_read(record: DeliveryRecord) -> DeliveryRead:
    delivery = record.delivery
    return DeliveryRead(
        id=delivery.id,
        tenant_id=delivery.tenant_id,
        delivery_number=delivery.delivery_number,
        fulfillment_id=delivery.fulfillment_id,
        order_id=delivery.order_id,
        order_number=record.order.order_number,
        pharmacy_id=delivery.pharmacy_id,
        pharmacy_code=record.pharmacy.customer_code,
        pharmacy_name=record.pharmacy.trade_name or record.pharmacy.legal_name,
        vehicle_id=delivery.vehicle_id,
        vehicle_code=record.vehicle.vehicle_code if record.vehicle else None,
        status=delivery.status,
        planned_date=delivery.planned_date,
        assigned_at=delivery.assigned_at,
        dispatched_at=delivery.dispatched_at,
        delivered_at=delivery.delivered_at,
        delivery_notes=delivery.delivery_notes,
        created_by=delivery.created_by,
        delivered_by=delivery.delivered_by,
        created_at=delivery.created_at,
        updated_at=delivery.updated_at,
    )


@router.get("/vehicles", response_model=VehiclePage)
async def list_vehicles(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.VEHICLES_READ))],
    service: Annotated[LogisticsService, Depends(get_logistics_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    status: VehicleStatus | None = None,
) -> VehiclePage:
    try:
        result = await service.list_vehicles(
            current_tenant_id(actor), page=page, page_size=page_size, status=status
        )
    except Exception as exc:
        _raise_logistics_error(exc)
    return VehiclePage(
        items=[_vehicle_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.post("/vehicles", response_model=VehicleRead, status_code=201)
async def create_vehicle(
    data: VehicleCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.VEHICLES_MANAGE))],
    service: Annotated[LogisticsService, Depends(get_logistics_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> VehicleRead:
    try:
        vehicle = await service.create_vehicle(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_logistics_error(exc)
    return _vehicle_read(vehicle)


@router.get("/vehicles/{vehicle_id}", response_model=VehicleRead)
async def get_vehicle(
    vehicle_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.VEHICLES_READ))],
    service: Annotated[LogisticsService, Depends(get_logistics_service)],
) -> VehicleRead:
    try:
        vehicle = await service.get_vehicle(current_tenant_id(actor), vehicle_id)
    except Exception as exc:
        _raise_logistics_error(exc)
    return _vehicle_read(vehicle)


@router.patch("/vehicles/{vehicle_id}", response_model=VehicleRead)
async def update_vehicle(
    vehicle_id: UUID,
    data: VehicleUpdate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.VEHICLES_MANAGE))],
    service: Annotated[LogisticsService, Depends(get_logistics_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> VehicleRead:
    try:
        vehicle = await service.update_vehicle(current_tenant_id(actor), vehicle_id, data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_logistics_error(exc)
    return _vehicle_read(vehicle)


@router.delete("/vehicles/{vehicle_id}", status_code=204)
async def delete_vehicle(
    vehicle_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.VEHICLES_DELETE))],
    service: Annotated[DeletionService, Depends(get_deletion_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> Response:
    try:
        await service.delete_vehicle(current_tenant_id(actor), vehicle_id)
        await commit_or_raise(service.session)
    except (DeletionBlocked, DeletionNotFound) as exc:
        raise_deletion_error(exc)
    return Response(status_code=204)


@router.get("/deliveries", response_model=DeliveryPage)
async def list_deliveries(
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.DELIVERIES_READ))],
    service: Annotated[LogisticsService, Depends(get_logistics_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    status: DeliveryStatus | None = None,
    search: str | None = Query(default=None, max_length=100),
) -> DeliveryPage:
    try:
        result = await service.list_deliveries(
            current_tenant_id(actor), page=page, page_size=page_size, status=status, search=search
        )
    except Exception as exc:
        _raise_logistics_error(exc)
    return DeliveryPage(
        items=[_delivery_read(item) for item in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.post("/deliveries", response_model=DeliveryRead, status_code=201)
async def create_delivery(
    data: DeliveryCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.DELIVERIES_MANAGE))],
    service: Annotated[LogisticsService, Depends(get_logistics_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> DeliveryRead:
    try:
        result = await service.create_delivery(current_tenant_id(actor), data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_logistics_error(exc)
    return _delivery_read(result)


@router.get("/deliveries/{delivery_id}", response_model=DeliveryRead)
async def get_delivery(
    delivery_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.DELIVERIES_READ))],
    service: Annotated[LogisticsService, Depends(get_logistics_service)],
) -> DeliveryRead:
    try:
        result = await service.get_delivery(current_tenant_id(actor), delivery_id)
    except Exception as exc:
        _raise_logistics_error(exc)
    return _delivery_read(result)


@router.patch("/deliveries/{delivery_id}", response_model=DeliveryRead)
async def update_delivery(
    delivery_id: UUID,
    data: DeliveryUpdate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.DELIVERIES_MANAGE))],
    service: Annotated[LogisticsService, Depends(get_logistics_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> DeliveryRead:
    try:
        result = await service.update_delivery(current_tenant_id(actor), delivery_id, data)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_logistics_error(exc)
    return _delivery_read(result)


async def _transition(
    service: LogisticsService, tenant_id: UUID, delivery_id: UUID, action
) -> DeliveryRead:
    try:
        result = await action(tenant_id, delivery_id)
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_logistics_error(exc)
    return _delivery_read(result)


@router.post("/deliveries/{delivery_id}/ready", response_model=DeliveryRead)
async def ready_delivery(
    delivery_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.DELIVERIES_MANAGE))],
    service: Annotated[LogisticsService, Depends(get_logistics_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> DeliveryRead:
    return await _transition(service, current_tenant_id(actor), delivery_id, service.ready_delivery)


@router.post("/deliveries/{delivery_id}/dispatch", response_model=DeliveryRead)
async def dispatch_delivery(
    delivery_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.DELIVERIES_MANAGE))],
    service: Annotated[LogisticsService, Depends(get_logistics_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> DeliveryRead:
    return await _transition(
        service, current_tenant_id(actor), delivery_id, service.dispatch_delivery
    )


@router.post("/deliveries/{delivery_id}/deliver", response_model=DeliveryRead)
async def deliver_delivery(
    delivery_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.DELIVERIES_MANAGE))],
    service: Annotated[LogisticsService, Depends(get_logistics_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> DeliveryRead:
    return await _transition(
        service, current_tenant_id(actor), delivery_id, service.deliver_delivery
    )


@router.post("/deliveries/{delivery_id}/cancel", response_model=DeliveryRead)
async def cancel_delivery(
    delivery_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.DELIVERIES_MANAGE))],
    service: Annotated[LogisticsService, Depends(get_logistics_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> DeliveryRead:
    return await _transition(
        service, current_tenant_id(actor), delivery_id, service.cancel_delivery
    )


def _proof_read(record: ProofRecord) -> DeliveryProofRead:
    return DeliveryProofRead(
        id=record.proof.id,
        delivery_id=record.proof.delivery_id,
        source=record.proof.source,
        received_by_name=record.proof.received_by_name,
        received_by_capacity=record.proof.received_by_capacity,
        signature_document_id=record.proof.signature_document_id,
        received_at=record.proof.received_at,
        notes=record.proof.notes,
        accepted_in_full=record.accepted_in_full,
        shortfall=record.shortfall,
        lines=[
            DeliveryProofLineRead(
                product_id=line.product_id,
                batch_id=line.batch_id,
                expected_quantity=line.expected_quantity,
                received_quantity=line.received_quantity,
                shortfall=line.shortfall,
            )
            for line in record.lines
        ],
    )


def _raise_proof_error(exc: Exception) -> None:
    if isinstance(exc, ProofNotFound):
        raise ApplicationError(
            code="not_found", message="Resource not found", status_code=HTTPStatus.NOT_FOUND
        ) from exc
    if isinstance(exc, ProofConflict):
        raise ApplicationError(
            code="conflict", message=str(exc), status_code=HTTPStatus.CONFLICT
        ) from exc
    raise exc


@router.post(
    "/deliveries/{delivery_id}/proof",
    response_model=DeliveryProofRead,
    status_code=HTTPStatus.CREATED,
)
async def record_delivery_proof(
    delivery_id: UUID,
    payload: DeliveryProofCreate,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.DELIVERIES_MANAGE))],
    service: Annotated[DeliveryProofService, Depends(get_delivery_proof_service)],
    _: Annotated[None, Depends(require_csrf_token)],
) -> DeliveryProofRead:
    try:
        record = await service.record(
            current_tenant_id(actor),
            delivery_id,
            source=payload.source,
            received_by_name=payload.received_by_name,
            received_by_capacity=payload.received_by_capacity,
            counted=[
                CountedLine(batch_id=item.batch_id, received_quantity=item.received_quantity)
                for item in payload.counted
            ],
            signature_document_id=payload.signature_document_id,
            notes=payload.notes,
        )
        await commit_or_raise(service.session)
    except Exception as exc:
        _raise_proof_error(exc)
    return _proof_read(record)


@router.get("/deliveries/{delivery_id}/proof", response_model=DeliveryProofRead)
async def get_delivery_proof(
    delivery_id: UUID,
    actor: Annotated[CurrentActor, Depends(require_permission(PermissionCode.DELIVERIES_READ))],
    service: Annotated[DeliveryProofService, Depends(get_delivery_proof_service)],
) -> DeliveryProofRead:
    try:
        record = await service.get(current_tenant_id(actor), delivery_id)
    except Exception as exc:
        _raise_proof_error(exc)
    return _proof_read(record)
