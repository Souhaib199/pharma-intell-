"""Provider-neutral portal invitation delivery boundary.

Manual invitation sharing remains the default. A future SMTP or transactional email
adapter can implement this protocol without changing portal or domain services.
"""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class PortalDeliveryMessage:
    recipient: str
    subject: str
    activation_url: str
    expires_at: str


class PortalInvitationDelivery(Protocol):
    async def send_invitation(self, message: PortalDeliveryMessage) -> None:
        """Deliver a portal invitation through a configured provider."""


class DisabledPortalInvitationDelivery:
    """Explicit no-op adapter used when the operator prefers manual sharing."""

    async def send_invitation(self, message: PortalDeliveryMessage) -> None:
        return None
