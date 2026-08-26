"""Privacy-minimal authorization context shared by application dependencies."""

from dataclasses import dataclass, field
from typing import Protocol
from uuid import UUID

from app.domains.rbac.schemas import validate_permission_code


@dataclass(frozen=True, slots=True)
class CurrentActor:
    """Minimal trusted context produced by a future authentication adapter."""

    user_id: UUID
    tenant_id: UUID | None
    permissions: frozenset[str] = field(default_factory=frozenset)
    is_active: bool = True

    def __post_init__(self) -> None:
        normalized_permissions = frozenset(
            validate_permission_code(permission) for permission in self.permissions
        )
        object.__setattr__(self, "permissions", normalized_permissions)


class CurrentActorProvider(Protocol):
    async def __call__(self) -> CurrentActor:
        """Return the actor established by the configured authentication mechanism."""
