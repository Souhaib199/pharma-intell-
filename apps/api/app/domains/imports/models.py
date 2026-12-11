"""Loading a house's existing data: staged, checked, then applied in one go.

A wholesaler moving onto the platform arrives with its catalogue, the stock
on its shelves and what its pharmacies already owe, usually as spreadsheets
exported from the old system. Typing that in is weeks of work and a source
of errors nobody will find until an invoice is wrong.

Every file is first staged: each row is kept as it was read, with the
problems found in it, and nothing else in the database changes. That is the
dry run. Only a file with no problems can be applied, and applying it is all
or nothing, so a failure halfway leaves the house exactly as it was.
"""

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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import CreatedAtMixin, IDMixin, TimestampMixin


class ImportKind(StrEnum):
    CATALOGUE = "catalogue"
    OPENING_STOCK = "opening_stock"
    OPENING_RECEIVABLES = "opening_receivables"
    PHARMACIES = "pharmacies"
    SUPPLIERS = "suppliers"


class ImportStatus(StrEnum):
    #: Read and checked with no problems; can be applied.
    VALIDATED = "validated"
    #: Read and checked, with problems; has to be fixed and uploaded again.
    INVALID = "invalid"
    COMMITTED = "committed"
    DISCARDED = "discarded"


class ImportBatch(IDMixin, TimestampMixin, Base):
    __tablename__ = "import_batches"
    __table_args__ = (
        CheckConstraint(
            "kind in ('catalogue', 'opening_stock', 'opening_receivables', "
            "'pharmacies', 'suppliers')",
            name="ck_import_batches_kind",
        ),
        CheckConstraint(
            "status in ('validated', 'invalid', 'committed', 'discarded')",
            name="ck_import_batches_status",
        ),
        CheckConstraint(
            "row_count >= 0 and error_count >= 0", name="ck_import_batches_counts_nonnegative"
        ),
        CheckConstraint(
            "(status = 'committed') = (committed_by is not null and committed_at is not null)",
            name="ck_import_batches_committed",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by"],
            ["users.tenant_id", "users.id"],
            name="fk_import_batches_creator",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "committed_by"],
            ["users.tenant_id", "users.id"],
            name="fk_import_batches_committer",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_import_batches_tenant_id_id"),
        Index("ix_import_batches_tenant_created", "tenant_id", "created_at"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    #: So the same file can be recognised if it is uploaded twice.
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    #: Problems with the file as a whole: unreadable, missing columns.
    file_errors: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_by: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    committed_by: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    discarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ImportRow(IDMixin, CreatedAtMixin, Base):
    """One line of the file, as read, with what was wrong with it."""

    __tablename__ = "import_rows"
    __table_args__ = (
        CheckConstraint("row_number > 0", name="ck_import_rows_row_number_positive"),
        ForeignKeyConstraint(
            ["tenant_id", "import_id"],
            ["import_batches.tenant_id", "import_batches.id"],
            name="fk_import_rows_tenant_import",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "import_id", "row_number", name="uq_import_rows_number"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    import_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    #: The line in the file, counting the header as line 1, as a spreadsheet shows it.
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    raw: Mapped[dict] = mapped_column(JSONB, nullable=False)
    errors: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    #: What the row became once applied: the product, the stock movement or
    #: the opening balance.
    target_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=True)


class OpeningReceivable(IDMixin, TimestampMixin, Base):
    """What a pharmacy already owed on the day the house moved over.

    Kept apart from invoices on purpose. An invoice here is issued from a
    sales order, with lines and the buyer's legal details frozen on it; an
    old system's balance has none of that, and making up an order to hang it
    on would put invented documents in the ledger. How these balances should
    count against credit limits and dunning is a question for the house's
    accountant, so this table only records them.
    """

    __tablename__ = "opening_receivables"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_opening_receivables_amount_positive"),
        CheckConstraint(
            "currency_code = upper(currency_code) and length(currency_code) = 3",
            name="ck_opening_receivables_currency_code_format",
        ),
        CheckConstraint(
            "document_date is null or document_date <= due_date",
            name="ck_opening_receivables_dates",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "pharmacy_id"],
            ["pharmacies.tenant_id", "pharmacies.id"],
            name="fk_opening_receivables_tenant_pharmacy",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "import_id"],
            ["import_batches.tenant_id", "import_batches.id"],
            name="fk_opening_receivables_tenant_import",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("tenant_id", "id", name="uq_opening_receivables_tenant_id_id"),
        UniqueConstraint(
            "tenant_id",
            "pharmacy_id",
            "document_number",
            name="uq_opening_receivables_pharmacy_document",
        ),
        Index("ix_opening_receivables_tenant_pharmacy", "tenant_id", "pharmacy_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False
    )
    pharmacy_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    #: The invoice number in the old system, as typed.
    document_number: Mapped[str] = mapped_column(String(64), nullable=False)
    document_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    import_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
