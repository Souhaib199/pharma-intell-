"""seed internal institutional commercial administration permissions"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0028_institutional_commercial_permissions"
down_revision: str | None = "0027_institutional_returns_credit_notes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PERMISSIONS = {
    "commercial.accounts.read": "Read institutional commercial accounts.",
    "commercial.accounts.manage": "Manage institutional commercial accounts.",
    "commercial.pricing.read": "Read institutional pricing assignments.",
    "commercial.pricing.manage": "Manage institutional pricing assignments.",
    "commercial.credit.read": "Read institutional credit exposure.",
    "commercial.credit.manage": "Manage institutional credit controls.",
    "commercial.orders.manage": "Manage institutional commercial orders.",
    "commercial.returns.read": "Read institutional commercial returns.",
    "commercial.returns.manage": "Manage institutional commercial returns.",
    "commercial.credit_notes.read": "Read institutional credit notes.",
    "commercial.credit_notes.manage": "Manage institutional credit notes.",
}


def upgrade() -> None:
    op.drop_constraint("ck_permissions_code_format", "permissions", type_="check")
    op.create_check_constraint(
        "ck_permissions_code_format",
        "permissions",
        "code ~ '^[a-z]+(\\.[a-z][a-z0-9_]*)+$'",
    )
    for code, description in PERMISSIONS.items():
        op.execute(
            sa.text(
                "INSERT INTO permissions (id, code, description) "
                "VALUES (gen_random_uuid(), :code, :description) "
                "ON CONFLICT (code) DO UPDATE SET description = EXCLUDED.description"
            ).bindparams(code=code, description=description)
        )
        op.execute(
            sa.text(
                "INSERT INTO role_permissions (role_id, permission_id) "
                "SELECT roles.id, permissions.id FROM roles CROSS JOIN permissions "
                "WHERE roles.key = 'tenant_admin' AND permissions.code = :code "
                "ON CONFLICT (role_id, permission_id) DO NOTHING"
            ).bindparams(code=code)
        )


def downgrade() -> None:
    for code in PERMISSIONS:
        op.execute(
            sa.text(
                "DELETE FROM role_permissions WHERE permission_id IN "
                "(SELECT id FROM permissions WHERE code = :code)"
            ).bindparams(code=code)
        )
        op.execute(sa.text("DELETE FROM permissions WHERE code = :code").bindparams(code=code))
    op.drop_constraint("ck_permissions_code_format", "permissions", type_="check")
    op.create_check_constraint(
        "ck_permissions_code_format",
        "permissions",
        "code ~ '^[a-z]+(\\.[a-z]+)+$'",
    )
