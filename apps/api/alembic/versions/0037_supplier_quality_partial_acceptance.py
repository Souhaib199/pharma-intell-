"""track usable inventory separately from physical on-hand quantity"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0037_supplier_quality_partial_acceptance"
down_revision: str | None = "0036_supplier_quality_returns_claims"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "inventory_balances",
        sa.Column("available_quantity", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_check_constraint(
        "ck_inventory_balances_available_quantity_valid",
        "inventory_balances",
        "available_quantity >= 0 and available_quantity <= quantity",
    )
    op.execute(
        sa.text(
            "UPDATE inventory_balances AS balance "
            "SET available_quantity = balance.quantity "
            "FROM batches AS batch "
            "WHERE batch.tenant_id = balance.tenant_id "
            "AND batch.product_id = balance.product_id "
            "AND batch.id = balance.batch_id "
            "AND batch.quality_status = 'released'"
        )
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_inventory_balances_available_quantity_valid", "inventory_balances", type_="check"
    )
    op.drop_column("inventory_balances", "available_quantity")
