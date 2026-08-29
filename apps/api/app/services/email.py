"""Small provider-neutral email boundary with an explicit disabled mode."""

import asyncio
import smtplib
from dataclasses import dataclass, field
from email.message import EmailMessage as SMTPMessage
from typing import Protocol

from app.core.config import Settings


@dataclass(frozen=True, slots=True)
class EmailMessage:
    recipient: str
    subject: str
    text_body: str


class EmailProvider(Protocol):
    name: str
    configured: bool

    async def send(self, message: EmailMessage) -> None: ...


class DisabledEmailProvider:
    name = "disabled"
    configured = False

    async def send(self, message: EmailMessage) -> None:
        return None


@dataclass(slots=True)
class InMemoryEmailProvider:
    """Test-only provider; never selected automatically in production."""

    name: str = "test"
    configured: bool = True
    sent: list[EmailMessage] = field(default_factory=list)

    async def send(self, message: EmailMessage) -> None:
        self.sent.append(message)


class SMTPEmailProvider:
    name = "smtp"
    configured = True

    def __init__(self, settings: Settings) -> None:
        if not settings.email_smtp_host or not settings.email_from_address:
            raise ValueError("SMTP email requires host and from address configuration.")
        self.settings = settings

    async def send(self, message: EmailMessage) -> None:
        await asyncio.to_thread(self._send_sync, message)

    def _send_sync(self, message: EmailMessage) -> None:
        payload = SMTPMessage()
        payload["From"] = self.settings.email_from_address
        payload["To"] = message.recipient
        payload["Subject"] = message.subject
        payload.set_content(message.text_body)
        with smtplib.SMTP(self.settings.email_smtp_host, self.settings.email_smtp_port) as client:
            if self.settings.email_smtp_starttls:
                client.starttls()
            if self.settings.email_smtp_username:
                client.login(
                    self.settings.email_smtp_username, self.settings.email_smtp_password or ""
                )
            client.send_message(payload)


def get_email_provider(settings: Settings) -> EmailProvider:
    if settings.email_provider == "smtp":
        return SMTPEmailProvider(settings)
    if settings.email_provider == "test" and settings.app_env.lower() not in {"prod", "production"}:
        return InMemoryEmailProvider()
    return DisabledEmailProvider()
