"""storage conditions on a location

`location_type` was carrying two unrelated facts: what a location is *for*
(picking, quarantine, staging, returns) and what it can *do* (hold 2-8 °C).
Conflating them made a cold quarantine inexpressible, and a batch that
fails inspection still has to be held at 2-8 °C while it waits to go back
to the supplier.

Existing `cold_room` locations are backfilled to refrigerated, so the
column means the same thing after the migration as the type did before it.

`secure` is separate again: psychotropes and stupéfiants are stored at room
temperature in a locked store, so the lock is not a temperature.

Revision ID: 0005_storage
Revises: 0004_actions
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_storage"
down_revision: str | Sequence[str] | None = "0004_actions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "stock_locations",
        sa.Column(
            "temperature_class",
            sa.String(length=16),
            nullable=False,
            server_default="ambient",
        ),
    )
    op.add_column(
        "stock_locations",
        sa.Column("secure", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    # Keep the meaning that was previously encoded in the type.
    op.execute(
        "UPDATE stock_locations SET temperature_class = 'refrigerated' "
        "WHERE location_type = 'cold_room'"
    )
    op.create_check_constraint(
        "ck_stock_locations_temperature_class",
        "stock_locations",
        "temperature_class in ('ambient', 'refrigerated', 'frozen')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_stock_locations_temperature_class", "stock_locations")
    op.drop_column("stock_locations", "secure")
    op.drop_column("stock_locations", "temperature_class")
