"""Two more kinds of file for the importer: pharmacies and suppliers.

A wholesaler starting on the platform brings its customer and supplier lists
from another system. Typed in one by one they are where mistakes in a NIF or
a customer code creep in, and the opening balances file needs every pharmacy
to exist first.

Revision ID: 0016_import_pharmacies_suppliers
Revises: 0015_regulatory_document_scans
Create Date: 2026-12-11 22:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0016_import_pharmacies_suppliers"
down_revision: str | Sequence[str] | None = "0015_regulatory_document_scans"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "kind in ('catalogue', 'opening_stock', 'opening_receivables')"
NEW = "kind in ('catalogue', 'opening_stock', 'opening_receivables', 'pharmacies', 'suppliers')"


def upgrade() -> None:
    op.drop_constraint("ck_import_batches_kind", "import_batches", type_="check")
    op.create_check_constraint("ck_import_batches_kind", "import_batches", NEW)


def downgrade() -> None:
    # Files of the new kinds cannot be described by the old rule; their rows
    # go with them. The pharmacies and suppliers they created stay.
    op.execute(
        "delete from import_rows where import_id in "
        "(select id from import_batches where kind in ('pharmacies', 'suppliers'))"
    )
    op.execute("delete from import_batches where kind in ('pharmacies', 'suppliers')")
    op.drop_constraint("ck_import_batches_kind", "import_batches", type_="check")
    op.create_check_constraint("ck_import_batches_kind", "import_batches", OLD)
