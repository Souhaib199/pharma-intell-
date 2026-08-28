"""Institution-scoped governance, clinical coordination, stock, and procurement records."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import IDMixin, TimestampMixin


class DepartmentType(StrEnum):
    CLINICAL = "clinical"
    ADMINISTRATIVE = "administrative"
    SUPPORT = "support"


class EpisodeType(StrEnum):
    OUTPATIENT = "outpatient"
    INPATIENT = "inpatient"
    EMERGENCY = "emergency"


class EpisodeStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"
    CANCELLED = "cancelled"


class ReferralStatus(StrEnum):
    DRAFT = "draft"
    SENT = "sent"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    CLOSED = "closed"


class ProcurementStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    ORDERING = "ordering"
    FULFILLED = "fulfilled"
    CANCELLED = "cancelled"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class InventoryMovementType(StrEnum):
    RECEIPT = "receipt"
    TRANSFER_OUT = "transfer_out"
    TRANSFER_IN = "transfer_in"
    CONSUMPTION = "consumption"
    ADJUSTMENT_IN = "adjustment_in"
    ADJUSTMENT_OUT = "adjustment_out"
    DAMAGE = "damage"
    EXPIRY = "expiry"
    RETURN = "return"


class InstitutionDepartment(IDMixin, TimestampMixin, Base):
    __tablename__ = "institution_departments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_institution_departments_workspace",
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "tenant_id", "workspace_id", "id", name="uq_institution_departments_scope_id"
        ),
        UniqueConstraint(
            "tenant_id", "workspace_id", "code", name="uq_institution_departments_code"
        ),
        CheckConstraint(
            "department_type in ('clinical', 'administrative', 'support')",
            name="ck_institution_departments_type",
        ),
        Index("ix_institution_departments_workspace_active", "tenant_id", "workspace_id", "active"),
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    department_type: Mapped[str] = mapped_column(
        String(24), nullable=False, default=DepartmentType.CLINICAL.value, server_default="clinical"
    )
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class InstitutionDepartmentMembership(IDMixin, TimestampMixin, Base):
    __tablename__ = "institution_department_memberships"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "department_id"],
            [
                "institution_departments.tenant_id",
                "institution_departments.workspace_id",
                "institution_departments.id",
            ],
            name="fk_institution_department_memberships_department",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "portal_user_id"],
            [
                "workspace_memberships.tenant_id",
                "workspace_memberships.workspace_id",
                "workspace_memberships.portal_user_id",
            ],
            name="fk_institution_department_memberships_member",
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "tenant_id",
            "workspace_id",
            "department_id",
            "portal_user_id",
            name="uq_institution_department_membership",
        ),
        Index(
            "ix_institution_department_memberships_member",
            "tenant_id",
            "workspace_id",
            "portal_user_id",
            "active",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    department_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    portal_user_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class PatientCareAssignment(IDMixin, TimestampMixin, Base):
    __tablename__ = "institution_patient_care_assignments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "patient_id"],
            [
                "professional_patients.tenant_id",
                "professional_patients.workspace_id",
                "professional_patients.id",
            ],
            name="fk_institution_care_assignments_patient",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "department_id"],
            [
                "institution_departments.tenant_id",
                "institution_departments.workspace_id",
                "institution_departments.id",
            ],
            name="fk_institution_care_assignments_department",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "portal_user_id"],
            [
                "workspace_memberships.tenant_id",
                "workspace_memberships.workspace_id",
                "workspace_memberships.portal_user_id",
            ],
            name="fk_institution_care_assignments_member",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_institution_care_assignments_scope_patient",
            "tenant_id",
            "workspace_id",
            "patient_id",
            "active",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    patient_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    department_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    portal_user_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class CareEpisode(IDMixin, TimestampMixin, Base):
    __tablename__ = "institution_care_episodes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "patient_id"],
            [
                "professional_patients.tenant_id",
                "professional_patients.workspace_id",
                "professional_patients.id",
            ],
            name="fk_institution_episodes_patient",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "department_id"],
            [
                "institution_departments.tenant_id",
                "institution_departments.workspace_id",
                "institution_departments.id",
            ],
            name="fk_institution_episodes_department",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "attending_portal_user_id"],
            [
                "workspace_memberships.tenant_id",
                "workspace_memberships.workspace_id",
                "workspace_memberships.portal_user_id",
            ],
            name="fk_institution_episodes_attending",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "episode_type in ('outpatient', 'inpatient', 'emergency')",
            name="ck_institution_episodes_type",
        ),
        CheckConstraint(
            "status in ('open', 'closed', 'cancelled')", name="ck_institution_episodes_status"
        ),
        Index(
            "ix_institution_episodes_scope_status",
            "tenant_id",
            "workspace_id",
            "status",
            "started_at",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    patient_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    department_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    attending_portal_user_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    episode_type: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=EpisodeStatus.OPEN.value, server_default="open"
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)


class InstitutionalReferral(IDMixin, TimestampMixin, Base):
    __tablename__ = "institution_referrals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "source_workspace_id", "patient_id"],
            [
                "professional_patients.tenant_id",
                "professional_patients.workspace_id",
                "professional_patients.id",
            ],
            name="fk_institution_referrals_patient",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "source_workspace_id", "source_department_id"],
            [
                "institution_departments.tenant_id",
                "institution_departments.workspace_id",
                "institution_departments.id",
            ],
            name="fk_institution_referrals_source_department",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "source_workspace_id", "referring_portal_user_id"],
            [
                "workspace_memberships.tenant_id",
                "workspace_memberships.workspace_id",
                "workspace_memberships.portal_user_id",
            ],
            name="fk_institution_referrals_referrer",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status in ('draft', 'sent', 'accepted', 'declined', 'closed')",
            name="ck_institution_referrals_status",
        ),
        Index(
            "ix_institution_referrals_source_status",
            "tenant_id",
            "source_workspace_id",
            "status",
            "created_at",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    patient_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_department_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    referring_portal_user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    target_workspace_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    target_department_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    priority: Mapped[str] = mapped_column(
        String(16), nullable=False, default="routine", server_default="routine"
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ReferralStatus.DRAFT.value, server_default="draft"
    )
    safe_summary: Mapped[str | None] = mapped_column(Text, nullable=True)


class InstitutionInventoryItem(IDMixin, TimestampMixin, Base):
    __tablename__ = "institution_inventory_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_institution_inventory_items_workspace",
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "tenant_id", "workspace_id", "id", name="uq_institution_inventory_items_scope_id"
        ),
        UniqueConstraint(
            "tenant_id", "workspace_id", "code", name="uq_institution_inventory_items_code"
        ),
        Index("ix_institution_inventory_items_scope_active", "tenant_id", "workspace_id", "active"),
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    product_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    reorder_level: Mapped[Decimal] = mapped_column(
        Numeric(18, 3), nullable=False, default=0, server_default="0"
    )
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class InstitutionInventoryLocation(IDMixin, TimestampMixin, Base):
    __tablename__ = "institution_inventory_locations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_institution_inventory_locations_workspace",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "department_id"],
            [
                "institution_departments.tenant_id",
                "institution_departments.workspace_id",
                "institution_departments.id",
            ],
            name="fk_institution_inventory_locations_department",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id", "workspace_id", "id", name="uq_institution_inventory_locations_scope_id"
        ),
        UniqueConstraint(
            "tenant_id", "workspace_id", "code", name="uq_institution_inventory_locations_code"
        ),
        Index(
            "ix_institution_inventory_locations_scope_active", "tenant_id", "workspace_id", "active"
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    department_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class InstitutionInventoryBatch(IDMixin, TimestampMixin, Base):
    __tablename__ = "institution_inventory_batches"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "item_id"],
            [
                "institution_inventory_items.tenant_id",
                "institution_inventory_items.workspace_id",
                "institution_inventory_items.id",
            ],
            name="fk_institution_inventory_batches_item",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id", "workspace_id", "id", name="uq_institution_inventory_batches_scope_id"
        ),
        UniqueConstraint(
            "tenant_id",
            "workspace_id",
            "item_id",
            "lot_number",
            name="uq_institution_inventory_batches_lot",
        ),
        Index(
            "ix_institution_inventory_batches_expiry", "tenant_id", "workspace_id", "expiry_date"
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    item_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    lot_number: Mapped[str] = mapped_column(String(120), nullable=False)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    received_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="usable", server_default="usable"
    )
    source_reference: Mapped[str | None] = mapped_column(String(160), nullable=True)


class InstitutionInventoryBalance(IDMixin, TimestampMixin, Base):
    __tablename__ = "institution_inventory_balances"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "location_id"],
            [
                "institution_inventory_locations.tenant_id",
                "institution_inventory_locations.workspace_id",
                "institution_inventory_locations.id",
            ],
            name="fk_institution_inventory_balances_location",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "batch_id"],
            [
                "institution_inventory_batches.tenant_id",
                "institution_inventory_batches.workspace_id",
                "institution_inventory_batches.id",
            ],
            name="fk_institution_inventory_balances_batch",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id",
            "workspace_id",
            "location_id",
            "batch_id",
            name="uq_institution_inventory_balances_position",
        ),
        CheckConstraint("quantity >= 0", name="ck_institution_inventory_balances_quantity"),
    )
    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    location_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    batch_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(
        Numeric(18, 3), nullable=False, default=0, server_default="0"
    )


class InstitutionInventoryMovement(IDMixin, TimestampMixin, Base):
    __tablename__ = "institution_inventory_movements"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "item_id"],
            [
                "institution_inventory_items.tenant_id",
                "institution_inventory_items.workspace_id",
                "institution_inventory_items.id",
            ],
            name="fk_institution_inventory_movements_item",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "batch_id"],
            [
                "institution_inventory_batches.tenant_id",
                "institution_inventory_batches.workspace_id",
                "institution_inventory_batches.id",
            ],
            name="fk_institution_inventory_movements_batch",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "from_location_id"],
            [
                "institution_inventory_locations.tenant_id",
                "institution_inventory_locations.workspace_id",
                "institution_inventory_locations.id",
            ],
            name="fk_institution_inventory_movements_from",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "to_location_id"],
            [
                "institution_inventory_locations.tenant_id",
                "institution_inventory_locations.workspace_id",
                "institution_inventory_locations.id",
            ],
            name="fk_institution_inventory_movements_to",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "actor_portal_user_id"],
            [
                "workspace_memberships.tenant_id",
                "workspace_memberships.workspace_id",
                "workspace_memberships.portal_user_id",
            ],
            name="fk_institution_inventory_movements_actor",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "movement_type in ('receipt', 'transfer_out', 'transfer_in', 'consumption', "
            "'adjustment_in', 'adjustment_out', 'damage', 'expiry', 'return')",
            name="ck_institution_inventory_movements_type",
        ),
        CheckConstraint("quantity > 0", name="ck_institution_inventory_movements_quantity"),
        Index(
            "ix_institution_inventory_movements_scope_created",
            "tenant_id",
            "workspace_id",
            "created_at",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    item_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    batch_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    from_location_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    to_location_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    actor_portal_user_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    movement_type: Mapped[str] = mapped_column(String(24), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(160), nullable=True)


class InstitutionReorderPolicy(IDMixin, TimestampMixin, Base):
    __tablename__ = "institution_reorder_policies"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "item_id"],
            [
                "institution_inventory_items.tenant_id",
                "institution_inventory_items.workspace_id",
                "institution_inventory_items.id",
            ],
            name="fk_institution_reorder_policies_item",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "location_id"],
            [
                "institution_inventory_locations.tenant_id",
                "institution_inventory_locations.workspace_id",
                "institution_inventory_locations.id",
            ],
            name="fk_institution_reorder_policies_location",
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "tenant_id",
            "workspace_id",
            "item_id",
            "location_id",
            name="uq_institution_reorder_policy",
        ),
        CheckConstraint(
            "minimum_quantity >= 0 and reorder_quantity > 0",
            name="ck_institution_reorder_policy_quantities",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    item_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    location_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    minimum_quantity: Mapped[Decimal] = mapped_column(
        Numeric(18, 3), nullable=False, default=0, server_default="0"
    )
    reorder_quantity: Mapped[Decimal] = mapped_column(
        Numeric(18, 3), nullable=False, default=1, server_default="1"
    )
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class InstitutionProcurementRequest(IDMixin, TimestampMixin, Base):
    __tablename__ = "institution_procurement_requests"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "department_id"],
            [
                "institution_departments.tenant_id",
                "institution_departments.workspace_id",
                "institution_departments.id",
            ],
            name="fk_institution_procurement_requests_department",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "requested_by_portal_user_id"],
            [
                "workspace_memberships.tenant_id",
                "workspace_memberships.workspace_id",
                "workspace_memberships.portal_user_id",
            ],
            name="fk_institution_procurement_requests_requester",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id", "workspace_id", "id", name="uq_institution_procurement_requests_scope_id"
        ),
        CheckConstraint(
            "status in ('draft', 'submitted', 'under_review', 'approved', "
            "'rejected', 'ordering', 'fulfilled', 'cancelled')",
            name="ck_institution_procurement_requests_status",
        ),
        Index(
            "ix_institution_procurement_requests_scope_status",
            "tenant_id",
            "workspace_id",
            "status",
            "created_at",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    department_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    requested_by_portal_user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ProcurementStatus.DRAFT.value, server_default="draft"
    )
    priority: Mapped[str] = mapped_column(
        String(16), nullable=False, default="normal", server_default="normal"
    )
    needed_by: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class InstitutionProcurementLine(IDMixin, TimestampMixin, Base):
    __tablename__ = "institution_procurement_lines"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "request_id"],
            [
                "institution_procurement_requests.tenant_id",
                "institution_procurement_requests.workspace_id",
                "institution_procurement_requests.id",
            ],
            name="fk_institution_procurement_lines_request",
            ondelete="CASCADE",
        ),
        CheckConstraint("quantity > 0", name="ck_institution_procurement_lines_quantity"),
    )
    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    request_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    item_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    item_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)


class InstitutionProcurementApproval(IDMixin, TimestampMixin, Base):
    __tablename__ = "institution_procurement_approvals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "request_id"],
            [
                "institution_procurement_requests.tenant_id",
                "institution_procurement_requests.workspace_id",
                "institution_procurement_requests.id",
            ],
            name="fk_institution_procurement_approvals_request",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "approver_portal_user_id"],
            [
                "workspace_memberships.tenant_id",
                "workspace_memberships.workspace_id",
                "workspace_memberships.portal_user_id",
            ],
            name="fk_institution_procurement_approvals_approver",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id",
            "workspace_id",
            "request_id",
            "stage",
            name="uq_institution_procurement_approval_stage",
        ),
        CheckConstraint(
            "stage in ('department', 'procurement')",
            name="ck_institution_procurement_approval_stage",
        ),
        CheckConstraint(
            "status in ('pending', 'approved', 'rejected')",
            name="ck_institution_procurement_approval_status",
        ),
    )
    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    request_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    stage: Mapped[str] = mapped_column(String(16), nullable=False)
    approver_portal_user_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ApprovalStatus.PENDING.value, server_default="pending"
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
