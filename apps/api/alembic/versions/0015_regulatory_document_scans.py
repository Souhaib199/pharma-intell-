"""A scan of each licence or cahier des charges, kept with its record.

The paper itself is what an inspector asks to see, so the record carries a
pointer into the same document store the quality certificates use. All four
columns stay empty until a scan is attached.

Revision ID: 0015_regulatory_document_scans
Revises: 0014_imports
Create Date: 2026-12-11 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0015_regulatory_document_scans"
down_revision: str | Sequence[str] | None = "0014_imports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "regulatory_documents", sa.Column("original_filename", sa.String(length=255), nullable=True)
    )
    op.add_column(
        "regulatory_documents", sa.Column("storage_id", sa.String(length=64), nullable=True)
    )
    op.add_column(
        "regulatory_documents", sa.Column("content_type", sa.String(length=80), nullable=True)
    )
    op.add_column("regulatory_documents", sa.Column("size_bytes", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("regulatory_documents", "size_bytes")
    op.drop_column("regulatory_documents", "content_type")
    op.drop_column("regulatory_documents", "storage_id")
    op.drop_column("regulatory_documents", "original_filename")
