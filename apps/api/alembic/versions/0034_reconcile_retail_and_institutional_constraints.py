"""Reconcile constraints declared by institutional and retail models."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0034_reconcile_model_constraints"
down_revision: str | None = "0033_pharmacy_retail_intelligence"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    account_constraints = {
        item["name"]
        for item in inspector.get_unique_constraints("institutional_commercial_accounts")
    }
    canonical_name = "uq_institution_commercial_account_tenant_id"
    legacy_name = "uq_institutional_commercial_account_tenant_id"
    if canonical_name not in account_constraints:
        if legacy_name in account_constraints:
            rename_sql = (
                "ALTER TABLE institutional_commercial_accounts RENAME CONSTRAINT "
                f'"{legacy_name}" TO "{canonical_name}"'
            )
            op.execute(sa.text(rename_sql))
        else:
            op.create_unique_constraint(
                canonical_name,
                "institutional_commercial_accounts",
                ["tenant_id", "id"],
            )

    closing_foreign_keys = inspector.get_foreign_keys("pharmacy_retail_closings")
    has_tenant_foreign_key = any(
        item["constrained_columns"] == ["tenant_id"]
        and item["referred_table"] == "tenants"
        and item["referred_columns"] == ["id"]
        for item in closing_foreign_keys
    )
    if not has_tenant_foreign_key:
        op.create_foreign_key(
            "fk_pharmacy_retail_closings_tenant",
            "pharmacy_retail_closings",
            "tenants",
            ["tenant_id"],
            ["id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    op.drop_constraint(
        "fk_pharmacy_retail_closings_tenant",
        "pharmacy_retail_closings",
        type_="foreignkey",
    )
    op.drop_constraint(
        "uq_institution_commercial_account_tenant_id",
        "institutional_commercial_accounts",
        type_="unique",
    )
