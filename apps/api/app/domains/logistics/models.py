from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import IDMixin, TimestampMixin


class VehicleStatus(StrEnum):
    AVAILABLE = "available"
    ON_MISSION = "on_mission"
    MAINTENANCE = "maintenance"
    UNAVAILABLE = "unavailable"


class MaintenanceState(StrEnum):
    CURRENT = "current"
    DUE = "due"
    OVERDUE = "overdue"


class DeliveryStatus(StrEnum):
    PLANNED = "planned"
    READY = "ready"
    DISPATCHED = "dispatched"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class DeliveryNumberCounter(Base):
    __tablename__ = "delivery_number_counters"

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    counter_year: Mapped[int] = mapped_column(Integer, primary_key=True)
    next_value: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


class Vehicle(IDMixin, TimestampMixin, Base):
    __tablename__ = "vehicles"
    __table_args__ = (
        CheckConstraint(
            "vehicle_code = upper(vehicle_code) and vehicle_code ~ '^[A-Z0-9][A-Z0-9-]{2,31}$'",
            name="ck_vehicles_code_format",
        ),
        CheckConstraint(
            "status in ('available', 'on_mission', 'maintenance', 'unavailable')",
            name="ck_vehicles_status",
        ),
        CheckConstraint(
            "maintenance_state in ('current', 'due', 'overdue')",
            name="ck_vehicles_maintenance_state",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_vehicles_tenant_id_id"),
        UniqueConstraint("tenant_id", "vehicle_code", name="uq_vehicles_tenant_code"),
        UniqueConstraint("tenant_id", "registration_plate", name="uq_vehicles_tenant_plate"),
        Index("ix_vehicles_tenant_status", "tenant_id", "status"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    vehicle_code: Mapped[str] = mapped_column(String(32), nullable=False)
    registration_plate: Mapped[str] = mapped_column(String(32), nullable=False)
    vehicle_type: Mapped[str] = mapped_column(String(80), nullable=False)
    capacity_notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=VehicleStatus.AVAILABLE.value,
        server_default="available",
    )
    maintenance_state: Mapped[str] = mapped_column(
        String(16), nullable=False, default=MaintenanceState.CURRENT.value, server_default="current"
    )


class Delivery(IDMixin, TimestampMixin, Base):
    __tablename__ = "deliveries"
    __table_args__ = (
        CheckConstraint(
            "status in ('planned', 'ready', 'dispatched', 'delivered', 'cancelled')",
            name="ck_deliveries_status",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "fulfillment_id"],
            ["fulfillments.tenant_id", "fulfillments.id"],
            name="fk_deliveries_tenant_fulfillment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["sales_orders.tenant_id", "sales_orders.id"],
            name="fk_deliveries_tenant_order",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_deliveries_tenant_pharmacy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "customer_workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_deliveries_tenant_workspace",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(pharmacy_id is not null and customer_workspace_id is null) or "
            "(pharmacy_id is null and customer_workspace_id is not null)",
            name="ck_deliveries_single_customer_owner",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "vehicle_id"],
            ["vehicles.tenant_id", "vehicles.id"],
            name="fk_deliveries_tenant_vehicle",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "delivery_destination_id"],
            [
                "institutional_delivery_destinations.tenant_id",
                "institutional_delivery_destinations.id",
            ],
            name="fk_deliveries_tenant_institution_destination",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_deliveries_tenant_id_id"),
        UniqueConstraint("tenant_id", "fulfillment_id", name="uq_deliveries_tenant_fulfillment"),
        Index("ix_deliveries_tenant_status", "tenant_id", "status"),
        Index("ix_deliveries_tenant_planned", "tenant_id", "planned_date"),
        Index(
            "uq_deliveries_tenant_active_vehicle",
            "tenant_id",
            "vehicle_id",
            unique=True,
            postgresql_where=text(
                "vehicle_id is not null and status in ('planned', 'ready', 'dispatched')"
            ),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    delivery_number: Mapped[str] = mapped_column(String(32), nullable=False)
    fulfillment_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    order_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    customer_workspace_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    delivery_destination_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    vehicle_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=DeliveryStatus.PLANNED.value, server_default="planned"
    )
    planned_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivery_notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    delivered_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
