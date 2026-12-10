"""who the seller and the buyer legally are

A printed invoice in Algeria is not a receipt, it is a tax document.
Décret exécutif 05-468 requires both parties to be identified by name,
address, legal form, commercial register number (RC), statistical
identification number (NIS) and tax identification number (NIF). Law 04-02
article 33 treats a missing or wrong NIF on either side as a billing
default, fined at 80% of the amount that should have been invoiced. On a
1,000,000 DA invoice that is 800,000 DA, which is the most expensive thing
this schema was missing.

None of it was anywhere: the seller had a legal name and nothing else, the
buyer had an address, and the invoice snapshotted the buyer's code, name
and address but none of the identifiers the fine attaches to.

Everything is nullable. A depot that has not finished typing its customers'
papers in still works, and the printed document shows the gap rather than
inventing a number. The invoice snapshots the buyer's identifiers the same
way it already snapshots the name, because a pharmacy that corrects its NIF
next year must not change what last year's invoice said.

No format constraints. An Algerian RC reads like 16/00-1234567B19 and a NIF
is fifteen digits, but a constraint written from a guess rejects the real
paper on someone's desk, which is worse than accepting a typo.

Revision ID: 0007_identity
Revises: 0006_proofs
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_identity"
down_revision: str | Sequence[str] | None = "0006_proofs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# The seller: everything décret 05-468 asks about the party issuing the
# document, plus where to pay and what the document says about tax.
SELLER_COLUMNS: tuple[tuple[str, sa.types.TypeEngine], ...] = (
    ("legal_form", sa.String(length=80)),
    ("activity_nature", sa.String(length=160)),
    ("share_capital", sa.Numeric(18, 2)),
    ("register_number", sa.String(length=40)),
    ("tax_id", sa.String(length=32)),
    ("statistical_id", sa.String(length=32)),
    ("taxation_article", sa.String(length=40)),
    ("postal_address", sa.String(length=500)),
    ("business_phone", sa.String(length=32)),
    ("business_fax", sa.String(length=32)),
    ("business_email", sa.String(length=320)),
    ("bank_name", sa.String(length=160)),
    ("bank_account_number", sa.String(length=40)),
    # Printed verbatim in the tax block. MedixOS does not decide what the
    # TVA treatment of a medicine is; the accountant writes the sentence
    # once and every invoice carries it.
    ("invoice_tax_mention", sa.String(length=240)),
)

# The buyer: the same identifiers, plus the one an invoice for medicines
# needs that an invoice for anything else does not.
BUYER_COLUMNS: tuple[tuple[str, sa.types.TypeEngine], ...] = (
    ("legal_form", sa.String(length=80)),
    ("register_number", sa.String(length=40)),
    ("tax_id", sa.String(length=32)),
    ("statistical_id", sa.String(length=32)),
    ("taxation_article", sa.String(length=40)),
    ("pharmacist_licence_number", sa.String(length=40)),
)

# What the invoice freezes at issue, alongside the code, name and address
# it already froze.
INVOICE_SNAPSHOTS: tuple[tuple[str, sa.types.TypeEngine], ...] = (
    ("pharmacy_register_number_snapshot", sa.String(length=40)),
    ("pharmacy_tax_id_snapshot", sa.String(length=32)),
    ("pharmacy_statistical_id_snapshot", sa.String(length=32)),
    ("pharmacy_taxation_article_snapshot", sa.String(length=40)),
)

TABLES: tuple[tuple[str, tuple[tuple[str, sa.types.TypeEngine], ...]], ...] = (
    ("tenants", SELLER_COLUMNS),
    ("pharmacies", BUYER_COLUMNS),
    ("invoices", INVOICE_SNAPSHOTS),
)


def upgrade() -> None:
    for table, columns in TABLES:
        for name, column_type in columns:
            op.add_column(table, sa.Column(name, column_type, nullable=True))


def downgrade() -> None:
    for table, columns in reversed(TABLES):
        for name, _ in columns:
            op.drop_column(table, name)
