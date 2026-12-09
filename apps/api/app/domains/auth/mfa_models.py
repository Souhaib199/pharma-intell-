"""Second-factor enrolment for internal users.

Kept out of `auth/models.py` so the secret material has an obvious home.

The TOTP secret is encrypted at rest with Fernet. A database backup that
leaks should not hand over everyone's second factor, which is exactly what
storing the shared secret in plaintext would do. Recovery codes are hashed
with the same Argon2 hasher as passwords and are single-use.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import IDMixin, TimestampMixin


class UserMfaSecret(TimestampMixin, Base):
    """One TOTP secret per user. Present but unconfirmed means mid-enrolment."""

    __tablename__ = "user_mfa_secrets"

    user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    #: Fernet ciphertext, never the raw base32 secret.
    secret_encrypted: Mapped[str] = mapped_column(String(512), nullable=False)
    #: Null until the user proves possession by entering a valid code.
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    #: Replay guard: the last time step already spent on this secret.
    last_used_step: Mapped[int | None] = mapped_column(nullable=True)


class UserMfaRecoveryCode(IDMixin, TimestampMixin, Base):
    """Single-use codes for a lost authenticator."""

    __tablename__ = "user_mfa_recovery_codes"
    __table_args__ = (
        UniqueConstraint("user_id", "code_hash", name="uq_mfa_recovery_user_code"),
        Index("ix_mfa_recovery_user", "user_id"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    code_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
