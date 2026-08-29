"""Controlled, plain-text transactional email templates."""

from urllib.parse import quote

from app.core.config import Settings
from app.services.email import EmailMessage


def _required(payload: dict[str, str], name: str) -> str:
    value = payload.get(name, "").strip()
    if not value:
        raise ValueError("Email template payload is incomplete.")
    return value


def render_email(template_key: str, payload: dict[str, str], settings: Settings) -> EmailMessage:
    recipient = _required(payload, "recipient")
    token = quote(_required(payload, "token"), safe="")
    base_url = settings.frontend_public_base_url.rstrip("/")
    links = {
        "consumer_email_verification": (
            "Verify your Pharma Intelligence account",
            f"{base_url}/market/verify?token={token}",
            "Verify your email address to activate marketplace access.",
        ),
        "portal_password_reset": (
            "Reset your Pharma Intelligence password",
            f"{base_url}/portal/reset?token={token}",
            "Use this one-time link to reset your password.",
        ),
        "portal_invitation": (
            "Your Pharma Intelligence portal invitation",
            f"{base_url}/portal/activate?token={token}",
            "Use this one-time link to activate your pharmacy portal access.",
        ),
        "professional_invitation": (
            "Your Pharma Intelligence workspace invitation",
            f"{base_url}/professional/activate?token={token}",
            "Use this one-time link to activate your professional workspace access.",
        ),
    }
    try:
        subject, link, instruction = links[template_key]
    except KeyError as exc:
        raise ValueError("Email template is not supported.") from exc
    return EmailMessage(
        recipient=recipient,
        subject=subject,
        text_body=(
            f"{instruction}\n\n{link}\n\n"
            "This link is single-use and expires according to your organization's policy. "
            "If you did not request this, you can ignore this message."
        ),
    )
