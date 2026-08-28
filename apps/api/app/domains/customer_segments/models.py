from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import IDMixin, TimestampMixin


class WorkspaceType(StrEnum):
    PHARMACY = "pharmacy"
    MEDICAL_PRACTICE = "medical_practice"
    CLINIC = "clinic"
    HOSPITAL = "hospital"


class WorkspaceStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"


class EntitlementState(StrEnum):
    LOCKED = "locked"
    UNLOCKED = "unlocked"


class EntitlementSource(StrEnum):
    MANUAL = "manual"
    AUTOMATIC = "automatic"


class UnlockMetric(StrEnum):
    FULFILLED_ORDER_COUNT = "fulfilled_order_count"
    FULFILLED_ORDER_VALUE = "fulfilled_order_value"
    MANUAL = "manual"


PHARMACY_FEATURE_CODES = (
    "pharmacy.management",
    "pharmacy.inventory",
    "pharmacy.reorder",
)

INSTITUTION_FEATURE_CODES = (
    "institution.clinical",
    "institution.departments",
    "institution.inventory",
    "institution.procurement",
    "institution.assets",
    "institution.referrals",
)


class CustomerWorkspace(IDMixin, TimestampMixin, Base):
    __tablename__ = "customer_workspaces"
    __table_args__ = (
        CheckConstraint(
            "workspace_type in ('pharmacy', 'medical_practice', 'clinic', 'hospital')",
            name="ck_customer_workspaces_type",
        ),
        CheckConstraint(
            "status in ('active', 'inactive', 'suspended')",
            name="ck_customer_workspaces_status",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_customer_workspaces_tenant_pharmacy",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_customer_workspaces_tenant_id_id"),
        UniqueConstraint("tenant_id", "pharmacy_id", name="uq_customer_workspaces_pharmacy"),
        Index("ix_customer_workspaces_tenant_type_status", "tenant_id", "workspace_type", "status"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    pharmacy_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    workspace_type: Mapped[str] = mapped_column(String(32), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    legal_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=WorkspaceStatus.ACTIVE.value, server_default="active"
    )


class WorkspaceMembership(IDMixin, TimestampMixin, Base):
    __tablename__ = "workspace_memberships"
    __table_args__ = (
        CheckConstraint(
            "status in ('active', 'invited', 'disabled')", name="ck_workspace_memberships_status"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_workspace_memberships_workspace",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "portal_user_id"],
            ["portal_users.tenant_id", "portal_users.id"],
            name="fk_workspace_memberships_portal_user",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id", "workspace_id", "portal_user_id", name="uq_workspace_memberships_member"
        ),
        Index(
            "ix_workspace_memberships_tenant_workspace_status",
            "tenant_id",
            "workspace_id",
            "status",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    portal_user_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    role: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="active", server_default="active"
    )


class EntitlementRule(IDMixin, TimestampMixin, Base):
    __tablename__ = "entitlement_rules"
    __table_args__ = (
        CheckConstraint(
            "metric in ('fulfilled_order_count', 'fulfilled_order_value', 'manual')",
            name="ck_entitlement_rules_metric",
        ),
        CheckConstraint(
            "threshold_value is null or threshold_value >= 0", name="ck_entitlement_rules_threshold"
        ),
        UniqueConstraint(
            "tenant_id", "workspace_type", "feature_code", name="uq_entitlement_rules_feature"
        ),
        Index("ix_entitlement_rules_tenant_type", "tenant_id", "workspace_type"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    workspace_type: Mapped[str] = mapped_column(String(32), nullable=False)
    feature_code: Mapped[str] = mapped_column(String(120), nullable=False)
    metric: Mapped[str] = mapped_column(String(32), nullable=False)
    threshold_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    created_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)


class WorkspaceEntitlement(IDMixin, TimestampMixin, Base):
    __tablename__ = "workspace_entitlements"
    __table_args__ = (
        CheckConstraint("state in ('locked', 'unlocked')", name="ck_workspace_entitlements_state"),
        CheckConstraint(
            "source in ('manual', 'automatic')", name="ck_workspace_entitlements_source"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_workspace_entitlements_workspace",
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "tenant_id", "workspace_id", "feature_code", name="uq_workspace_entitlements_feature"
        ),
        Index("ix_workspace_entitlements_tenant_state", "tenant_id", "state"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    feature_code: Mapped[str] = mapped_column(String(120), nullable=False)
    state: Mapped[str] = mapped_column(
        String(16), nullable=False, default=EntitlementState.LOCKED.value, server_default="locked"
    )
    source: Mapped[str] = mapped_column(
        String(16), nullable=False, default=EntitlementSource.MANUAL.value, server_default="manual"
    )
    granted_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
