"""add portal invitation email length constraint"""

from collections.abc import Sequence

from alembic import op

revision: str = "0018_portal_invitation_email_constraint"
down_revision: str | None = "0017_create_pharmacy_portal_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_portal_invitations_email",
        "portal_invitations",
        "length(email) between 3 and 320",
    )


def downgrade() -> None:
    op.drop_constraint("ck_portal_invitations_email", "portal_invitations", type_="check")
