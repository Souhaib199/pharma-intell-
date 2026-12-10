from datetime import date, datetime
from decimal import Decimal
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
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import CreatedAtMixin, IDMixin, TimestampMixin


class InvoiceStatus(StrEnum):
    DRAFT = "draft"
    ISSUED = "issued"
    PARTIALLY_PAID = "partially_paid"
    PAID = "paid"
    VOID = "void"


class PaymentMethod(StrEnum):
    CASH = "cash"
    BANK_TRANSFER = "bank_transfer"
    CHEQUE = "cheque"
    OTHER = "other"


class PaymentStatus(StrEnum):
    RECORDED = "recorded"
    VOID = "void"


class CreditNoteStatus(StrEnum):
    DRAFT = "draft"
    ISSUED = "issued"
    VOID = "void"


class DocumentNumberCounter(Base):
    __tablename__ = "document_number_counters"

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    counter_year: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_type: Mapped[str] = mapped_column(String(16), primary_key=True)
    next_value: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


class Invoice(IDMixin, TimestampMixin, Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint(
            "status in ('draft', 'issued', 'partially_paid', 'paid', 'void')",
            name="ck_invoices_status",
        ),
        CheckConstraint(
            "currency_code = upper(currency_code) and length(currency_code) = 3",
            name="ck_invoices_currency_code_format",
        ),
        CheckConstraint(
            "subtotal >= 0 and grand_total >= 0 and grand_total = subtotal",
            name="ck_invoices_totals_nonnegative",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "order_id"],
            ["sales_orders.tenant_id", "sales_orders.id"],
            name="fk_invoices_tenant_order",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_invoices_tenant_pharmacy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "customer_workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_invoices_tenant_workspace",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(pharmacy_id is not null and customer_workspace_id is null) or "
            "(pharmacy_id is null and customer_workspace_id is not null)",
            name="ck_invoices_single_customer_owner",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_invoices_tenant_id_id"),
        UniqueConstraint("tenant_id", "invoice_number", name="uq_invoices_tenant_number"),
        UniqueConstraint("tenant_id", "order_id", name="uq_invoices_tenant_order"),
        Index("ix_invoices_tenant_status", "tenant_id", "status"),
        Index("ix_invoices_tenant_pharmacy", "tenant_id", "pharmacy_id"),
        Index("ix_invoices_tenant_due_date", "tenant_id", "due_date"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    invoice_number: Mapped[str] = mapped_column(String(32), nullable=False)
    order_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    pharmacy_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    customer_workspace_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    pharmacy_code_snapshot: Mapped[str] = mapped_column(String(32), nullable=False)
    pharmacy_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    pharmacy_address_snapshot: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Frozen with the name and address above: a pharmacy that corrects its
    # NIF next year must not change what last year's invoice said.
    pharmacy_register_number_snapshot: Mapped[str | None] = mapped_column(String(40), nullable=True)
    pharmacy_tax_id_snapshot: Mapped[str | None] = mapped_column(String(32), nullable=True)
    pharmacy_statistical_id_snapshot: Mapped[str | None] = mapped_column(String(32), nullable=True)
    pharmacy_taxation_article_snapshot: Mapped[str | None] = mapped_column(
        String(40), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=InvoiceStatus.DRAFT.value, server_default="draft"
    )
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    grand_total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    issue_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    payment_term_days_snapshot: Mapped[int | None] = mapped_column(Integer, nullable=True)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)


class InvoiceLine(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "invoice_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_invoice_lines_quantity_positive"),
        CheckConstraint(
            "unit_price >= 0 and line_total >= 0", name="ck_invoice_lines_totals_nonnegative"
        ),
        CheckConstraint(
            "line_total = quantity * unit_price", name="ck_invoice_lines_total_matches_quantity"
        ),
        ForeignKeyConstraint(
            ["tenant_id", "invoice_id"],
            ["invoices.tenant_id", "invoices.id"],
            name="fk_invoice_lines_tenant_invoice",
            ondelete="CASCADE",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_invoice_lines_tenant_id_id"),
        Index("ix_invoice_lines_tenant_invoice", "tenant_id", "invoice_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    invoice_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    product_code_snapshot: Mapped[str] = mapped_column(String(64), nullable=False)
    product_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    strength_snapshot: Mapped[str | None] = mapped_column(String(120), nullable=True)
    presentation_snapshot: Mapped[str | None] = mapped_column(String(255), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)


class CreditNote(IDMixin, TimestampMixin, Base):
    __tablename__ = "credit_notes"
    __table_args__ = (
        CheckConstraint("status in ('draft', 'issued', 'void')", name="ck_credit_notes_status"),
        CheckConstraint(
            "subtotal >= 0 and total >= 0 and total = subtotal",
            name="ck_credit_notes_totals_nonnegative",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_credit_notes_workspace",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "invoice_id"],
            ["invoices.tenant_id", "invoices.id"],
            name="fk_credit_notes_invoice",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "return_id"],
            ["customer_returns.tenant_id", "customer_returns.id"],
            name="fk_credit_notes_return",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_credit_notes_tenant_id_id"),
        UniqueConstraint("tenant_id", "credit_note_number", name="uq_credit_notes_number"),
        UniqueConstraint("tenant_id", "return_id", name="uq_credit_notes_return"),
        Index("ix_credit_notes_tenant_workspace_status", "tenant_id", "workspace_id", "status"),
        Index("ix_credit_notes_tenant_invoice", "tenant_id", "invoice_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    workspace_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    invoice_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    return_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    credit_note_number: Mapped[str] = mapped_column(String(32), nullable=False)
    issue_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=CreditNoteStatus.DRAFT.value, server_default="draft"
    )
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    created_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CreditNoteLine(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "credit_note_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_credit_note_lines_quantity_positive"),
        CheckConstraint(
            "unit_price >= 0 and amount >= 0 and amount = quantity * unit_price",
            name="ck_credit_note_lines_amounts",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "credit_note_id"],
            ["credit_notes.tenant_id", "credit_notes.id"],
            name="fk_credit_note_lines_note",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "invoice_line_id"],
            ["invoice_lines.tenant_id", "invoice_lines.id"],
            name="fk_credit_note_lines_invoice_line",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "return_line_id"],
            ["return_lines.tenant_id", "return_lines.id"],
            name="fk_credit_note_lines_return_line",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_credit_note_lines_tenant_id_id"),
        Index("ix_credit_note_lines_tenant_note", "tenant_id", "credit_note_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    credit_note_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    invoice_line_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    return_line_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    product_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)


class Payment(IDMixin, TimestampMixin, Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint(
            "payment_method in ('cash', 'bank_transfer', 'cheque', 'other')",
            name="ck_payments_method",
        ),
        CheckConstraint("status in ('recorded', 'void')", name="ck_payments_status"),
        CheckConstraint(
            "currency_code = upper(currency_code) and length(currency_code) = 3",
            name="ck_payments_currency_code_format",
        ),
        CheckConstraint("amount > 0", name="ck_payments_amount_positive"),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_payments_tenant_pharmacy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "customer_workspace_id"],
            ["customer_workspaces.tenant_id", "customer_workspaces.id"],
            name="fk_payments_tenant_workspace",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(pharmacy_id is not null and customer_workspace_id is null) or "
            "(pharmacy_id is null and customer_workspace_id is not null)",
            name="ck_payments_single_customer_owner",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_payments_tenant_id_id"),
        UniqueConstraint("tenant_id", "payment_number", name="uq_payments_tenant_number"),
        Index("ix_payments_tenant_pharmacy", "tenant_id", "pharmacy_id"),
        Index("ix_payments_tenant_date", "tenant_id", "payment_date"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    payment_number: Mapped[str] = mapped_column(String(32), nullable=False)
    pharmacy_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    customer_workspace_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(20), nullable=False)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    external_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    note: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    received_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=PaymentStatus.RECORDED.value, server_default="recorded"
    )


class PaymentAllocation(IDMixin, CreatedAtMixin, Base):
    __tablename__ = "payment_allocations"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payment_allocations_amount_positive"),
        ForeignKeyConstraint(
            ["tenant_id", "payment_id"],
            ["payments.tenant_id", "payments.id"],
            name="fk_payment_allocations_tenant_payment",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "invoice_id"],
            ["invoices.tenant_id", "invoices.id"],
            name="fk_payment_allocations_tenant_invoice",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_payment_allocations_tenant_id_id"),
        UniqueConstraint(
            "tenant_id", "payment_id", "invoice_id", name="uq_payment_allocations_payment_invoice"
        ),
        Index("ix_payment_allocations_tenant_payment", "tenant_id", "payment_id"),
        Index("ix_payment_allocations_tenant_invoice", "tenant_id", "invoice_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    payment_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    invoice_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    created_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
