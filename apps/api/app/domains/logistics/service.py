"""Tenant-scoped delivery planning and vehicle operations."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.audit.models import AuditEvent
from app.domains.fulfillment.models import Fulfillment, FulfillmentStatus
from app.domains.fulfillment.schemas import (
    DeliveryCreate,
    DeliveryUpdate,
    VehicleCreate,
    VehicleUpdate,
)
from app.domains.logistics.models import (
    Delivery,
    DeliveryNumberCounter,
    DeliveryStatus,
    MaintenanceState,
    Vehicle,
    VehicleStatus,
)
from app.domains.notifications.models import NotificationSeverity
from app.domains.notifications.service import NotificationService
from app.domains.orders.models import SalesOrder
from app.domains.orders.progress import refresh_order_status
from app.domains.pharmacies.models import Pharmacy
from app.services.audit import AuditService

PAGE_SIZE_MAX = 100
ACTIVE_DELIVERY_STATUSES = (
    DeliveryStatus.PLANNED.value,
    DeliveryStatus.READY.value,
    DeliveryStatus.DISPATCHED.value,
)


class LogisticsNotFound(Exception):
    """A logistics resource is absent or outside the current tenant."""


class LogisticsConflict(Exception):
    """A logistics operation conflicts with current state."""


@dataclass(frozen=True, slots=True)
class DeliveryRecord:
    delivery: Delivery
    fulfillment: Fulfillment
    order: SalesOrder
    pharmacy: Pharmacy
    vehicle: Vehicle | None


@dataclass(frozen=True, slots=True)
class DeliveryPageResult:
    items: list[DeliveryRecord]
    page: int
    page_size: int
    total: int


@dataclass(frozen=True, slots=True)
class VehiclePageResult:
    items: list[Vehicle]
    page: int
    page_size: int
    total: int


class LogisticsService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        actor_user_id: UUID | None = None,
        request_id: str | None = None,
    ) -> None:
        self.session = session
        self.actor_user_id = actor_user_id
        self.request_id = request_id
        self.audit = AuditService(session)
        self.notifications = NotificationService(session, actor_user_id) if actor_user_id else None

    async def create_vehicle(self, tenant_id: UUID, data: VehicleCreate) -> Vehicle:
        vehicle = Vehicle(
            tenant_id=tenant_id,
            vehicle_code=data.vehicle_code.upper(),
            registration_plate=data.registration_plate.upper(),
            vehicle_type=data.vehicle_type,
            capacity_notes=data.capacity_notes,
        )
        self.session.add(vehicle)
        try:
            await self.session.flush()
            await self.session.refresh(vehicle)
        except IntegrityError as exc:
            await self.session.rollback()
            raise LogisticsConflict(
                "A vehicle with that code or registration already exists."
            ) from exc
        await self._record(tenant_id, AuditActionCode.VEHICLE_CREATED, vehicle.id)
        return vehicle

    async def get_vehicle(self, tenant_id: UUID, vehicle_id: UUID) -> Vehicle:
        vehicle = await self.session.scalar(
            select(Vehicle).where(Vehicle.tenant_id == tenant_id, Vehicle.id == vehicle_id)
        )
        if vehicle is None:
            raise LogisticsNotFound
        return vehicle

    async def list_vehicles(
        self, tenant_id: UUID, *, page: int, page_size: int, status: VehicleStatus | None = None
    ) -> VehiclePageResult:
        self._validate_pagination(page, page_size)
        statement = select(Vehicle).where(Vehicle.tenant_id == tenant_id)
        if status is not None:
            statement = statement.where(Vehicle.status == status.value)
        total = int(
            await self.session.scalar(
                select(func.count()).select_from(statement.order_by(None).subquery())
            )
            or 0
        )
        result = await self.session.execute(
            statement.order_by(Vehicle.vehicle_code, Vehicle.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return VehiclePageResult(list(result.scalars().all()), page, page_size, total)

    async def update_vehicle(
        self, tenant_id: UUID, vehicle_id: UUID, data: VehicleUpdate
    ) -> Vehicle:
        vehicle = await self.get_vehicle(tenant_id, vehicle_id)
        values = data.model_dump(exclude_unset=True)
        if "status" in values:
            if values["status"] not in {item.value for item in VehicleStatus}:
                raise ValueError("The vehicle status is invalid.")
            if values["status"] == VehicleStatus.ON_MISSION.value:
                raise LogisticsConflict("Vehicle mission status is managed by delivery dispatch.")
            if values["status"] in {
                VehicleStatus.MAINTENANCE.value,
                VehicleStatus.UNAVAILABLE.value,
            }:
                active = await self.session.scalar(
                    select(Delivery.id).where(
                        Delivery.tenant_id == tenant_id,
                        Delivery.vehicle_id == vehicle_id,
                        Delivery.status.in_(ACTIVE_DELIVERY_STATUSES),
                    )
                )
                if active is not None:
                    raise LogisticsConflict("An assigned vehicle cannot be made unavailable.")
        if "maintenance_state" in values and values["maintenance_state"] not in {
            item.value for item in MaintenanceState
        }:
            raise ValueError("The maintenance state is invalid.")
        if "registration_plate" in values and values["registration_plate"]:
            values["registration_plate"] = values["registration_plate"].upper()
        for field, value in values.items():
            setattr(vehicle, field, value)
        previous_status = vehicle.status
        try:
            await self.session.flush()
            await self.session.refresh(vehicle)
        except IntegrityError as exc:
            await self.session.rollback()
            raise LogisticsConflict("A vehicle with that registration already exists.") from exc
        if previous_status != vehicle.status:
            await self._record(tenant_id, AuditActionCode.VEHICLE_STATUS_CHANGED, vehicle.id)
        if set(data.model_fields_set) - {"status"}:
            await self._record(tenant_id, AuditActionCode.VEHICLE_UPDATED, vehicle.id)
        return vehicle

    async def create_delivery(self, tenant_id: UUID, data: DeliveryCreate) -> DeliveryRecord:
        fulfillment = await self.session.scalar(
            select(Fulfillment).where(
                Fulfillment.tenant_id == tenant_id, Fulfillment.id == data.fulfillment_id
            )
        )
        if fulfillment is None:
            raise LogisticsNotFound
        if fulfillment.status != FulfillmentStatus.PREPARED.value:
            raise LogisticsConflict("Only prepared fulfillments can be scheduled for delivery.")
        if await self.session.scalar(
            select(Delivery).where(
                Delivery.tenant_id == tenant_id, Delivery.fulfillment_id == fulfillment.id
            )
        ):
            raise LogisticsConflict("This fulfillment already has a delivery.")
        order_result = await self.session.execute(
            select(SalesOrder, Pharmacy)
            .join(
                Pharmacy,
                and_(
                    Pharmacy.tenant_id == SalesOrder.tenant_id,
                    Pharmacy.id == SalesOrder.pharmacy_id,
                ),
            )
            .where(SalesOrder.tenant_id == tenant_id, SalesOrder.id == fulfillment.order_id)
        )
        order_row = order_result.first()
        if order_row is None:
            raise LogisticsNotFound
        if self.actor_user_id is None:
            raise LogisticsConflict("An authenticated actor is required for delivery planning.")
        delivery = Delivery(
            tenant_id=tenant_id,
            delivery_number=await self._next_delivery_number(tenant_id),
            fulfillment_id=fulfillment.id,
            order_id=order_row[0].id,
            pharmacy_id=order_row[1].id,
            planned_date=data.planned_date,
            delivery_notes=data.delivery_notes,
            created_by=self.actor_user_id,
        )
        self.session.add(delivery)
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.DELIVERY_CREATED, delivery.id)
        return await self.get_delivery(tenant_id, delivery.id)

    async def get_delivery(self, tenant_id: UUID, delivery_id: UUID) -> DeliveryRecord:
        result = await self.session.execute(
            select(Delivery, Fulfillment, SalesOrder, Pharmacy, Vehicle)
            .join(
                Fulfillment,
                and_(
                    Fulfillment.tenant_id == Delivery.tenant_id,
                    Fulfillment.id == Delivery.fulfillment_id,
                ),
            )
            .join(
                SalesOrder,
                and_(
                    SalesOrder.tenant_id == Delivery.tenant_id, SalesOrder.id == Delivery.order_id
                ),
            )
            .join(
                Pharmacy,
                and_(Pharmacy.tenant_id == Delivery.tenant_id, Pharmacy.id == Delivery.pharmacy_id),
            )
            .outerjoin(
                Vehicle,
                and_(Vehicle.tenant_id == Delivery.tenant_id, Vehicle.id == Delivery.vehicle_id),
            )
            .where(Delivery.tenant_id == tenant_id, Delivery.id == delivery_id)
        )
        row = result.first()
        if row is None:
            raise LogisticsNotFound
        return DeliveryRecord(row[0], row[1], row[2], row[3], row[4])

    async def list_deliveries(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        status: DeliveryStatus | None = None,
        search: str | None = None,
    ) -> DeliveryPageResult:
        self._validate_pagination(page, page_size)
        statement = (
            select(Delivery)
            .join(
                SalesOrder,
                and_(
                    SalesOrder.tenant_id == Delivery.tenant_id, SalesOrder.id == Delivery.order_id
                ),
            )
            .join(
                Pharmacy,
                and_(Pharmacy.tenant_id == Delivery.tenant_id, Pharmacy.id == Delivery.pharmacy_id),
            )
            .where(Delivery.tenant_id == tenant_id)
        )
        if status is not None:
            statement = statement.where(Delivery.status == status.value)
        if search and (term := search.strip()):
            pattern = f"%{term}%"
            statement = statement.where(
                or_(
                    Delivery.delivery_number.ilike(pattern),
                    SalesOrder.order_number.ilike(pattern),
                    Pharmacy.customer_code.ilike(pattern),
                    Pharmacy.legal_name.ilike(pattern),
                )
            )
        total = int(
            await self.session.scalar(
                select(func.count()).select_from(statement.order_by(None).subquery())
            )
            or 0
        )
        result = await self.session.execute(
            statement.order_by(Delivery.created_at.desc(), Delivery.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        records = [await self.get_delivery(tenant_id, item.id) for item in result.scalars().all()]
        return DeliveryPageResult(records, page, page_size, total)

    async def update_delivery(
        self, tenant_id: UUID, delivery_id: UUID, data: DeliveryUpdate
    ) -> DeliveryRecord:
        delivery = await self._lock_delivery(tenant_id, delivery_id)
        if delivery.status not in {DeliveryStatus.PLANNED.value, DeliveryStatus.READY.value}:
            raise LogisticsConflict("Only planned or ready deliveries can be edited.")
        values = data.model_dump(exclude_unset=True)
        if "vehicle_id" in values:
            vehicle_id = values["vehicle_id"]
            if vehicle_id is not None:
                vehicle = await self.session.scalar(
                    select(Vehicle)
                    .where(Vehicle.tenant_id == tenant_id, Vehicle.id == vehicle_id)
                    .with_for_update()
                )
                if vehicle is None:
                    raise LogisticsNotFound
                if vehicle.status != VehicleStatus.AVAILABLE.value:
                    raise LogisticsConflict("Only available vehicles can be assigned.")
                conflict = await self.session.scalar(
                    select(Delivery.id).where(
                        Delivery.tenant_id == tenant_id,
                        Delivery.vehicle_id == vehicle_id,
                        Delivery.status.in_(ACTIVE_DELIVERY_STATUSES),
                        Delivery.id != delivery_id,
                    )
                )
                if conflict is not None:
                    raise LogisticsConflict("The vehicle already has an active delivery.")
                delivery.assigned_at = utc_now()
                await self._record(tenant_id, AuditActionCode.DELIVERY_ASSIGNED, delivery.id)
            else:
                delivery.assigned_at = None
            delivery.vehicle_id = vehicle_id
            values.pop("vehicle_id")
        for field, value in values.items():
            setattr(delivery, field, value)
        await self.session.flush()
        return await self.get_delivery(tenant_id, delivery_id)

    async def ready_delivery(self, tenant_id: UUID, delivery_id: UUID) -> DeliveryRecord:
        delivery = await self._lock_delivery(tenant_id, delivery_id)
        if delivery.status != DeliveryStatus.PLANNED.value:
            raise LogisticsConflict("Only planned deliveries can be marked ready.")
        delivery.status = DeliveryStatus.READY.value
        await self.session.flush()
        await self._notify_portal(
            tenant_id,
            delivery.pharmacy_id,
            "delivery_ready",
            delivery.id,
            "Delivery ready",
            "Your order is ready for delivery.",
            NotificationSeverity.INFO,
        )
        await refresh_order_status(self.session, tenant_id, delivery.order_id)
        return await self.get_delivery(tenant_id, delivery_id)

    async def dispatch_delivery(self, tenant_id: UUID, delivery_id: UUID) -> DeliveryRecord:
        delivery = await self._lock_delivery(tenant_id, delivery_id)
        if delivery.status != DeliveryStatus.READY.value:
            raise LogisticsConflict("Only ready deliveries can be dispatched.")
        if delivery.vehicle_id is None:
            raise LogisticsConflict("A vehicle must be assigned before dispatch.")
        vehicle = await self.session.scalar(
            select(Vehicle)
            .where(Vehicle.tenant_id == tenant_id, Vehicle.id == delivery.vehicle_id)
            .with_for_update()
        )
        if vehicle is None:
            raise LogisticsNotFound
        if vehicle.status != VehicleStatus.AVAILABLE.value:
            raise LogisticsConflict("The assigned vehicle is not available.")
        fulfillment = await self.session.scalar(
            select(Fulfillment)
            .where(Fulfillment.tenant_id == tenant_id, Fulfillment.id == delivery.fulfillment_id)
            .with_for_update()
        )
        if fulfillment is None:
            raise LogisticsNotFound
        if fulfillment.status != FulfillmentStatus.PREPARED.value:
            raise LogisticsConflict("Only prepared fulfillments can be dispatched.")
        now = utc_now()
        delivery.status = DeliveryStatus.DISPATCHED.value
        delivery.dispatched_at = now
        vehicle.status = VehicleStatus.ON_MISSION.value
        fulfillment.status = FulfillmentStatus.DISPATCHED.value
        fulfillment.dispatched_at = now
        await self.session.flush()
        await refresh_order_status(self.session, tenant_id, delivery.order_id)
        await self._record(tenant_id, AuditActionCode.DELIVERY_DISPATCHED, delivery.id)
        await self._notify_portal(
            tenant_id,
            delivery.pharmacy_id,
            "delivery_dispatched",
            delivery.id,
            "Delivery dispatched",
            "Your order has been dispatched.",
            NotificationSeverity.INFO,
        )
        return await self.get_delivery(tenant_id, delivery_id)

    async def deliver_delivery(self, tenant_id: UUID, delivery_id: UUID) -> DeliveryRecord:
        if self.actor_user_id is None:
            raise LogisticsConflict("An authenticated actor is required for delivery confirmation.")
        delivery = await self._lock_delivery(tenant_id, delivery_id)
        if delivery.status != DeliveryStatus.DISPATCHED.value:
            raise LogisticsConflict("Only dispatched deliveries can be delivered.")
        vehicle = None
        if delivery.vehicle_id is not None:
            vehicle = await self.session.scalar(
                select(Vehicle)
                .where(Vehicle.tenant_id == tenant_id, Vehicle.id == delivery.vehicle_id)
                .with_for_update()
            )
            if vehicle is None:
                raise LogisticsNotFound
        fulfillment = await self.session.scalar(
            select(Fulfillment)
            .where(Fulfillment.tenant_id == tenant_id, Fulfillment.id == delivery.fulfillment_id)
            .with_for_update()
        )
        if fulfillment is None:
            raise LogisticsNotFound
        now = utc_now()
        delivery.status = DeliveryStatus.DELIVERED.value
        delivery.delivered_at = now
        delivery.delivered_by = self.actor_user_id
        if vehicle is not None:
            vehicle.status = VehicleStatus.AVAILABLE.value
        fulfillment.status = FulfillmentStatus.DELIVERED.value
        fulfillment.delivered_at = now
        await self.session.flush()
        await refresh_order_status(self.session, tenant_id, delivery.order_id)
        await self._record(tenant_id, AuditActionCode.DELIVERY_DELIVERED, delivery.id)
        await self._notify_portal(
            tenant_id,
            delivery.pharmacy_id,
            "delivery_delivered",
            delivery.id,
            "Delivery completed",
            "Your order was marked as delivered.",
            NotificationSeverity.SUCCESS,
        )
        return await self.get_delivery(tenant_id, delivery_id)

    async def cancel_delivery(self, tenant_id: UUID, delivery_id: UUID) -> DeliveryRecord:
        delivery = await self._lock_delivery(tenant_id, delivery_id)
        if delivery.status not in {DeliveryStatus.PLANNED.value, DeliveryStatus.READY.value}:
            raise LogisticsConflict("Only planned or ready deliveries can be cancelled.")
        delivery.status = DeliveryStatus.CANCELLED.value
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.DELIVERY_CANCELLED, delivery.id)
        return await self.get_delivery(tenant_id, delivery_id)

    async def _lock_delivery(self, tenant_id: UUID, delivery_id: UUID) -> Delivery:
        delivery = await self.session.scalar(
            select(Delivery)
            .where(Delivery.tenant_id == tenant_id, Delivery.id == delivery_id)
            .with_for_update()
        )
        if delivery is None:
            raise LogisticsNotFound
        return delivery

    async def _next_delivery_number(self, tenant_id: UUID) -> str:
        year = datetime.now(UTC).year
        statement = (
            insert(DeliveryNumberCounter)
            .values(tenant_id=tenant_id, counter_year=year, next_value=1)
            .on_conflict_do_update(
                index_elements=[
                    DeliveryNumberCounter.tenant_id,
                    DeliveryNumberCounter.counter_year,
                ],
                set_={"next_value": DeliveryNumberCounter.next_value + 1},
            )
            .returning(DeliveryNumberCounter.next_value)
        )
        result = await self.session.execute(statement)
        return f"DEL-{year}-{int(result.scalar_one()):06d}"

    async def _record(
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

    async def _notify_portal(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        notification_type: str,
        entity_id: UUID,
        title: str,
        message: str,
        severity: NotificationSeverity,
    ) -> None:
        if self.notifications is None or not self.request_id:
            return
        await self.notifications.emit_portal_for_pharmacy(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            event_type=notification_type,
            aggregate_type="delivery",
            aggregate_id=entity_id,
            notification_type=notification_type,
            title=title,
            message=message,
            severity=severity,
            entity_type="delivery",
            entity_id=entity_id,
        )

    @staticmethod
    def _validate_pagination(page: int, page_size: int) -> None:
        if page < 1 or page_size < 1 or page_size > PAGE_SIZE_MAX:
            raise ValueError("Invalid pagination parameters.")
