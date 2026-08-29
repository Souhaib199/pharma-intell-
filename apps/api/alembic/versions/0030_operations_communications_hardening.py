"""Add communication delivery, consumer verification, preferences, and fulfillment grouping."""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0030_operations_communications_hardening"
down_revision: str | None = "0029_consumer_marketplace_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _uuid(name: str, nullable: bool = False) -> sa.Column:
    return sa.Column(
        name,
        postgresql.UUID(as_uuid=True),
        nullable=nullable,
        server_default=sa.text("gen_random_uuid()") if name == "id" else None,
    )


def _timestamps() -> tuple[sa.Column, sa.Column]:
    return (
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )


def upgrade() -> None:
    op.create_table(
        "marketplace_consumer_email_verification_tokens",
        _uuid("id"),
        _uuid("consumer_id"),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["consumer_id"], ["marketplace_consumers.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("token_hash", name="uq_market_consumer_verification_token_hash"),
    )
    op.create_index(
        "ix_market_consumer_verification_consumer_expiry",
        "marketplace_consumer_email_verification_tokens",
        ["consumer_id", "expires_at"],
    )
    op.create_index(
        "ix_market_consumer_verification_expiry",
        "marketplace_consumer_email_verification_tokens",
        ["expires_at"],
    )

    op.create_table(
        "marketplace_consumer_notification_preferences",
        _uuid("id"),
        _uuid("consumer_id"),
        sa.Column("notification_type", sa.String(80), nullable=False),
        sa.Column("channel", sa.String(16), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["consumer_id"], ["marketplace_consumers.id"], ondelete="CASCADE"),
        sa.CheckConstraint("channel in ('in_app', 'email')", name="ck_market_pref_channel"),
        sa.UniqueConstraint(
            "consumer_id", "notification_type", "channel", name="uq_market_pref_channel"
        ),
    )
    op.create_index(
        "ix_market_pref_consumer",
        "marketplace_consumer_notification_preferences",
        ["consumer_id"],
    )

    op.create_table(
        "communication_deliveries",
        _uuid("id"),
        _uuid("tenant_id", nullable=True),
        sa.Column("recipient_type", sa.String(32), nullable=False),
        _uuid("recipient_id"),
        sa.Column("template_key", sa.String(80), nullable=False),
        sa.Column("deduplication_key", sa.String(180), nullable=False),
        sa.Column("channel", sa.String(16), nullable=False, server_default="email"),
        sa.Column("provider", sa.String(32), nullable=False, server_default="disabled"),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error_code", sa.String(80), nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "status in ('pending', 'sent', 'failed')", name="ck_communication_delivery_status"
        ),
        sa.CheckConstraint("channel in ('email')", name="ck_communication_delivery_channel"),
        sa.CheckConstraint("attempt_count >= 0", name="ck_communication_delivery_attempts"),
    )
    op.create_index(
        "ix_communication_deliveries_status_next",
        "communication_deliveries",
        ["status", "next_attempt_at"],
    )
    op.create_index(
        "ix_communication_deliveries_recipient",
        "communication_deliveries",
        ["recipient_type", "recipient_id", "created_at"],
    )
    op.create_index(
        "ix_communication_deliveries_deduplication",
        "communication_deliveries",
        ["deduplication_key"],
        unique=True,
    )

    op.add_column(
        "marketplace_reservations",
        sa.Column("fulfillment_operation_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index(
        "ix_market_reservations_fulfillment_operation",
        "marketplace_reservations",
        ["fulfillment_operation_id"],
    )

    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION prevent_audit_event_mutation() RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'audit events are append-only';
            END;
            $$ LANGUAGE plpgsql;
            CREATE TRIGGER audit_events_append_only
            BEFORE UPDATE OR DELETE ON audit_events
            FOR EACH ROW EXECUTE FUNCTION prevent_audit_event_mutation();
            """
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DROP TRIGGER IF EXISTS audit_events_append_only ON audit_events"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS prevent_audit_event_mutation()"))
    op.drop_index(
        "ix_market_reservations_fulfillment_operation", table_name="marketplace_reservations"
    )
    op.drop_column("marketplace_reservations", "fulfillment_operation_id")
    op.drop_index("ix_communication_deliveries_recipient", table_name="communication_deliveries")
    op.drop_index(
        "ix_communication_deliveries_deduplication", table_name="communication_deliveries"
    )
    op.drop_index("ix_communication_deliveries_status_next", table_name="communication_deliveries")
    op.drop_table("communication_deliveries")
    op.drop_index(
        "ix_market_pref_consumer", table_name="marketplace_consumer_notification_preferences"
    )
    op.drop_table("marketplace_consumer_notification_preferences")
    op.drop_index(
        "ix_market_consumer_verification_expiry",
        table_name="marketplace_consumer_email_verification_tokens",
    )
    op.drop_index(
        "ix_market_consumer_verification_consumer_expiry",
        table_name="marketplace_consumer_email_verification_tokens",
    )
    op.drop_table("marketplace_consumer_email_verification_tokens")
