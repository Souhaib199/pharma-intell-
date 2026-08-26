"""Central password policy for newly provisioned credentials."""

from app.core.config import Settings


def validate_new_password(password: str, settings: Settings) -> None:
    if not password:
        raise ValueError("Password must not be empty.")

    if len(password) < settings.password_min_length:
        raise ValueError(
            f"Password must be at least {settings.password_min_length} characters long."
        )

    if len(password) > settings.password_max_length:
        raise ValueError(f"Password must not exceed {settings.password_max_length} characters.")
