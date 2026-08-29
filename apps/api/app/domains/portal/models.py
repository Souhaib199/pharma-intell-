from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import CreatedAtMixin, IDMixin, TimestampMixin


class PortalUserStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"


class PortalMembershipRole(StrEnum):
    PHARMACY_ADMIN = "pharmacy_admin"
    CASHIER = "cashier"
    BUYER = "buyer"
    VIEWER = "viewer"


class PortalMembershipStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"


class PortalUser(IDMixin, TimestampMixin, Base):
    __tablename__ = "portal_users"
    __table_args__ = (
        CheckConstraint("status in ('active', 'inactive')", name="ck_portal_users_status"),
        CheckConstraint(
            "normalized_email = lower(normalized_email)", name="ck_portal_users_email_lowercase"
        ),
        UniqueConstraint("tenant_id", "id", name="uq_portal_users_tenant_id_id"),
        Index("ix_portal_users_email", "normalized_email", unique=True),
        Index("ix_portal_users_tenant_status", "tenant_id", "status"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    normalized_email: Mapped[str] = mapped_column(String(320), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=PortalUserStatus.ACTIVE.value, server_default="active"
    )


class PharmacyMembership(IDMixin, TimestampMixin, Base):
    __tablename__ = "pharmacy_memberships"
    __table_args__ = (
        CheckConstraint(
            "role in ('pharmacy_admin', 'cashier', 'buyer', 'viewer')",
            name="ck_pharmacy_memberships_role",
        ),
        CheckConstraint("status in ('active', 'disabled')", name="ck_pharmacy_memberships_status"),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_pharmacy_memberships_tenant_pharmacy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "portal_user_id"],
            ["portal_users.tenant_id", "portal_users.id"],
            name="fk_pharmacy_memberships_tenant_portal_user",
            ondelete="CASCADE",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_pharmacy_memberships_tenant_id_id"),
        UniqueConstraint("tenant_id", "portal_user_id", name="uq_pharmacy_memberships_user"),
        UniqueConstraint(
            "tenant_id",
            "pharmacy_id",
            "portal_user_id",
            name="uq_pharmacy_memberships_pharmacy_user",
        ),
        Index(
            "ix_pharmacy_memberships_tenant_pharmacy_status", "tenant_id", "pharmacy_id", "status"
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    portal_user_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=PortalMembershipStatus.ACTIVE.value,
        server_default="active",
    )
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PortalInvitation(IDMixin, TimestampMixin, Base):
    __tablename__ = "portal_invitations"
    __table_args__ = (
        CheckConstraint("length(email) between 3 and 320", name="ck_portal_invitations_email"),
        CheckConstraint(
            "role in ('pharmacy_admin', 'cashier', 'buyer', 'viewer')",
            name="ck_portal_invitations_role",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_portal_invitations_tenant_pharmacy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["users.tenant_id", "users.id"],
            name="fk_portal_invitations_tenant_creator",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("token_hash", name="uq_portal_invitations_token_hash"),
        Index("ix_portal_invitations_tenant_pharmacy", "tenant_id", "pharmacy_id", "created_at"),
        Index("ix_portal_invitations_email", "normalized_email", "expires_at"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    normalized_email: Mapped[str] = mapped_column(String(320), nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PortalSession(IDMixin, TimestampMixin, Base):
    __tablename__ = "portal_sessions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "portal_user_id"],
            ["portal_users.tenant_id", "portal_users.id"],
            name="fk_portal_sessions_tenant_user",
            ondelete="CASCADE",
        ),
        Index("ix_portal_sessions_token_hash", "token_hash", unique=True),
        Index("ix_portal_sessions_user_revoked", "portal_user_id", "revoked_at"),
        Index("ix_portal_sessions_expires_at", "expires_at"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    portal_user_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PortalOrderIdempotency(IDMixin, TimestampMixin, Base):
    __tablename__ = "portal_order_idempotency"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "portal_user_id"],
            ["portal_users.tenant_id", "portal_users.id"],
            name="fk_portal_idempotency_tenant_user",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_portal_idempotency_tenant_pharmacy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["sales_orders.tenant_id", "sales_orders.id"],
            name="fk_portal_idempotency_tenant_order",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id",
            "pharmacy_id",
            "portal_user_id",
            "idempotency_key",
            name="uq_portal_order_idempotency_scope_key",
        ),
        Index("ix_portal_order_idempotency_expiry", "expires_at"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    portal_user_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    order_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PortalPasswordResetToken(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "portal_password_reset_tokens"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "portal_user_id"],
            ["portal_users.tenant_id", "portal_users.id"],
            name="fk_portal_password_reset_tenant_user",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_portal_password_reset_tenant_pharmacy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["users.tenant_id", "users.id"],
            name="fk_portal_password_reset_tenant_creator",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("token_hash", name="uq_portal_password_reset_token_hash"),
        Index("ix_portal_password_reset_user_expiry", "tenant_id", "portal_user_id", "expires_at"),
        Index(
            "ix_portal_password_reset_pharmacy_created", "tenant_id", "pharmacy_id", "created_at"
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    portal_user_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
