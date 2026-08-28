"""Institutional commercial records layered onto shared distributor primitives."""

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
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import CreatedAtMixin, IDMixin, TimestampMixin


class CommercialAccountStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"


class InstitutionalReceiptStatus(StrEnum):
    RECEIVED = "received"
    DISCREPANCY = "discrepancy"


class InstitutionalCommercialAccount(IDMixin, TimestampMixin, Base):
    __tablename__ = "institutional_commercial_accounts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_institutional_commercial_accounts_workspace",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "status in ('active', 'suspended')", name="ck_institution_commercial_status"
        ),
        CheckConstraint("payment_terms_days >= 0", name="ck_institution_payment_terms_nonnegative"),
        CheckConstraint(
            "credit_limit is null or credit_limit >= 0", name="ck_institution_credit_nonnegative"
        ),
        UniqueConstraint(
            "tenant_id", "workspace_id", name="uq_institution_commercial_account_workspace"
        ),
        UniqueConstraint("tenant_id", "id", name="uq_institution_commercial_account_tenant_id"),
        UniqueConstraint(
            "tenant_id", "account_code", name="uq_institution_commercial_account_code"
        ),
        Index(
            "ix_institution_commercial_accounts_scope_status", "tenant_id", "workspace_id", "status"
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    account_code: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=CommercialAccountStatus.ACTIVE.value,
        server_default="active",
    )
    payment_terms_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    credit_limit: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    credit_hold: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    delivery_instructions: Mapped[str | None] = mapped_column(String(500), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)


class InstitutionalPriceList(IDMixin, TimestampMixin, Base):
    __tablename__ = "institutional_price_lists"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        CheckConstraint(
            "currency_code = upper(currency_code) and length(currency_code) = 3",
            name="ck_institution_price_list_currency",
        ),
        UniqueConstraint("tenant_id", "name", name="uq_institution_price_list_name"),
        UniqueConstraint("tenant_id", "id", name="uq_institution_price_lists_tenant_id"),
        Index("ix_institution_price_lists_tenant_active", "tenant_id", "active"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class InstitutionalPriceListAssignment(IDMixin, TimestampMixin, Base):
    __tablename__ = "institutional_price_list_assignments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "price_list_id"],
            ["institutional_price_lists.tenant_id", "institutional_price_lists.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "valid_until is null or valid_until >= valid_from",
            name="ck_institution_assignment_dates",
        ),
        Index(
            "ix_institution_price_assignments_scope_dates",
            "tenant_id",
            "workspace_id",
            "valid_from",
            "valid_until",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    price_list_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)


class InstitutionalPriceListItem(IDMixin, TimestampMixin, Base):
    __tablename__ = "institutional_price_list_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "price_list_id"],
            ["institutional_price_lists.tenant_id", "institutional_price_lists.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "product_id"], ["products.tenant_id", "products.id"], ondelete="RESTRICT"
        ),
        CheckConstraint("unit_price >= 0", name="ck_institution_price_list_item_nonnegative"),
        CheckConstraint(
            "valid_until is null or valid_until >= valid_from",
            name="ck_institution_price_item_dates",
        ),
        UniqueConstraint(
            "tenant_id",
            "price_list_id",
            "product_id",
            "valid_from",
            name="uq_institution_price_list_item_effective",
        ),
        Index(
            "ix_institution_price_list_items_product_dates",
            "tenant_id",
            "product_id",
            "valid_from",
            "valid_until",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    price_list_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)


class InstitutionalCustomerPrice(IDMixin, TimestampMixin, Base):
    __tablename__ = "institutional_customer_prices"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "product_id"], ["products.tenant_id", "products.id"], ondelete="RESTRICT"
        ),
        CheckConstraint("unit_price >= 0", name="ck_institution_customer_price_nonnegative"),
        CheckConstraint(
            "valid_until is null or valid_until >= valid_from",
            name="ck_institution_customer_price_dates",
        ),
        UniqueConstraint(
            "tenant_id",
            "workspace_id",
            "product_id",
            "valid_from",
            name="uq_institution_customer_price_effective",
        ),
        Index(
            "ix_institution_customer_prices_scope_product_dates",
            "tenant_id",
            "workspace_id",
            "product_id",
            "valid_from",
            "valid_until",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    contract_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)


class InstitutionalDeliveryDestination(IDMixin, TimestampMixin, Base):
    __tablename__ = "institutional_delivery_destinations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "tenant_id", "workspace_id", "code", name="uq_institution_delivery_destination_code"
        ),
        UniqueConstraint("tenant_id", "id", name="uq_institution_delivery_destination_tenant_id"),
        Index(
            "ix_institution_delivery_destinations_scope_active",
            "tenant_id",
            "workspace_id",
            "active",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class InstitutionalOrderLink(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "institutional_order_links"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["sales_orders.tenant_id", "sales_orders.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "procurement_request_id"],
            [
                "institution_procurement_requests.tenant_id",
                "institution_procurement_requests.workspace_id",
                "institution_procurement_requests.id",
            ],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "tenant_id", "procurement_request_id", name="uq_institutional_order_link_request"
        ),
        UniqueConstraint("tenant_id", "order_id", name="uq_institutional_order_link_order"),
        Index("ix_institutional_order_links_scope", "tenant_id", "workspace_id", "created_at"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    procurement_request_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    order_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)


class InstitutionalReceipt(IDMixin, TimestampMixin, Base):
    __tablename__ = "institutional_receipts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "fulfillment_line_id"],
            ["fulfillment_lines.tenant_id", "fulfillment_lines.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id", "inventory_location_id"],
            [
                "institution_inventory_locations.tenant_id",
                "institution_inventory_locations.workspace_id",
                "institution_inventory_locations.id",
            ],
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "expected_quantity > 0 and received_quantity > 0",
            name="ck_institution_receipt_quantities",
        ),
        CheckConstraint(
            "damaged_quantity >= 0 and damaged_quantity <= received_quantity",
            name="ck_institution_receipt_damage",
        ),
        UniqueConstraint(
            "tenant_id",
            "workspace_id",
            "idempotency_key",
            name="uq_institution_receipt_idempotency",
        ),
        Index(
            "ix_institution_receipts_fulfillment_line",
            "tenant_id",
            "workspace_id",
            "fulfillment_line_id",
        ),
        Index("ix_institution_receipts_scope_created", "tenant_id", "workspace_id", "created_at"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    fulfillment_line_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    inventory_location_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    expected_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    received_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    damaged_quantity: Mapped[Decimal] = mapped_column(
        Numeric(18, 3), nullable=False, default=0, server_default="0"
    )
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=InstitutionalReceiptStatus.RECEIVED.value,
        server_default="received",
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    received_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
