"""Optional communications outbox worker.

The worker is deliberately separate from API startup. Claim transactions are short;
SMTP I/O happens only after the claim commit and never inside a database transaction.
"""

import argparse
import asyncio
import logging
import smtplib

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.db import metadata as _metadata  # noqa: F401
from app.db.session import get_async_session_factory
from app.domains.communications.service import (
    CommunicationService,
    CommunicationValidation,
    decrypt_payload,
)
from app.services.communication_templates import render_email
from app.services.email import EmailProvider, get_email_provider

logger = logging.getLogger(__name__)


def classify_delivery_error(exc: Exception) -> str:
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
        return "timeout"
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return "authentication_failure"
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return "provider_rejected"
    if isinstance(exc, smtplib.SMTPException):
        return "provider_failure"
    if isinstance(exc, (ConnectionError, OSError)):
        return "connection_failure"
    if isinstance(exc, CommunicationValidation):
        return "payload_invalid"
    return "provider_failure"


class CommunicationsWorker:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        provider: EmailProvider | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.settings = settings
        self.provider = provider or get_email_provider(settings)
        self.last_loop_at = None
        self.last_success_at = None
        self.failure_count = 0

    async def process_once(self) -> int:
        self.last_loop_at = asyncio.get_running_loop().time()
        async with self.session_factory() as session:
            service = CommunicationService(session, self.settings)
            deliveries = await service.claim(
                self.settings.communication_worker_batch_size,
                self.settings.communication_processing_lease_seconds,
            )
            processed = 0
            for delivery in deliveries:
                try:
                    if not self.provider.configured:
                        raise CommunicationValidation("Email provider is not configured.")
                    payload = decrypt_payload(
                        delivery.encrypted_payload,
                        self.settings.communication_payload_encryption_key,
                    )
                    message = render_email(delivery.template_key, payload, self.settings)
                    message_id = await self.provider.send(message)
                except Exception as exc:
                    self.failure_count += 1
                    error_code = (
                        "email_not_configured"
                        if not self.provider.configured
                        else classify_delivery_error(exc)
                    )
                    await service.mark_failed(
                        delivery,
                        error_code,
                        max_attempts=self.settings.communication_max_attempts,
                        base_seconds=self.settings.communication_retry_base_seconds,
                        max_seconds=self.settings.communication_retry_max_seconds,
                    )
                    logger.warning(
                        "communication_delivery_failed",
                        extra={
                            "delivery_id": str(delivery.id),
                            "error_code": error_code,
                            "attempt_count": delivery.attempt_count,
                        },
                    )
                else:
                    await service.mark_sent(delivery, message_id)
                    self.last_success_at = asyncio.get_running_loop().time()
                await session.commit()
                processed += 1
            return processed

    async def run(self, once: bool = False) -> None:
        while True:
            await self.process_once()
            if once:
                return
            await asyncio.sleep(self.settings.communication_worker_interval_seconds)


async def run_worker(once: bool = False) -> None:
    settings = get_settings()
    worker = CommunicationsWorker(get_async_session_factory(), settings)
    await worker.run(once=once)


def main() -> None:
    parser = argparse.ArgumentParser(description="Process Pharma Intelligence email outbox")
    parser.add_argument("--once", action="store_true", help="Process one batch and exit")
    args = parser.parse_args()
    logging.basicConfig(level=get_settings().log_level)
    asyncio.run(run_worker(once=args.once))


if __name__ == "__main__":
    main()
