"""The company's pricing rules, and a cost typed by hand on a product.

The margin engine has always accepted both readings of "a 22% margin" and a
table of regulated ceilings, but nothing stored which reading the company
means or what its rates are: the only numbers were defaults in code, taken
from a single paper. These columns hold the company's own answers. All of
them start empty, so no price is suggested until someone fills them in.

A typed cost is for stock that has no purchase behind it in the system,
such as an opening balance; a received purchase cost takes precedence.

Revision ID: 0017_pricing_policy
Revises: 0016_import_pharmacies_suppliers
Create Date: 2026-12-11 22:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0017_pricing_policy"
down_revision: str | Sequence[str] | None = "0016_import_pharmacies_suppliers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("tenants", sa.Column("pricing_basis", sa.String(length=16), nullable=True))
    op.add_column("tenants", sa.Column("pricing_local_rate", sa.Numeric(6, 4), nullable=True))
    op.add_column("tenants", sa.Column("pricing_imported_rate", sa.Numeric(6, 4), nullable=True))
    op.add_column(
        "tenants",
        sa.Column(
            "pricing_bands",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.create_check_constraint(
        "ck_tenants_pricing_basis",
        "tenants",
        "pricing_basis is null or pricing_basis in ('cost_markup', 'sale_margin')",
    )
    op.create_check_constraint(
        "ck_tenants_pricing_rates",
        "tenants",
        "(pricing_local_rate is null or (pricing_local_rate >= 0 and pricing_local_rate < 1))"
        " and (pricing_imported_rate is null or "
        "(pricing_imported_rate >= 0 and pricing_imported_rate < 1))",
    )
    op.add_column("products", sa.Column("typed_cost", sa.Numeric(18, 2), nullable=True))
    op.create_check_constraint(
        "ck_products_typed_cost_nonnegative", "products", "typed_cost is null or typed_cost >= 0"
    )


def downgrade() -> None:
    op.drop_constraint("ck_products_typed_cost_nonnegative", "products", type_="check")
    op.drop_column("products", "typed_cost")
    op.drop_constraint("ck_tenants_pricing_rates", "tenants", type_="check")
    op.drop_constraint("ck_tenants_pricing_basis", "tenants", type_="check")
    op.drop_column("tenants", "pricing_bands")
    op.drop_column("tenants", "pricing_imported_rate")
    op.drop_column("tenants", "pricing_local_rate")
    op.drop_column("tenants", "pricing_basis")
