from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.domains.audit.actions import AuditActionCode


class AuditEventRead(BaseModel):
    id: UUID
    tenant_id: UUID
    actor_user_id: UUID
    action_code: AuditActionCode
    target_type: str
    target_id: UUID | None
    request_id: str
    occurred_at: datetime
    metadata: dict[str, str] = Field(default_factory=dict)

    model_config = ConfigDict(from_attributes=True)


class AuditEventPage(BaseModel):
    items: list[AuditEventRead]
    page: int
    page_size: int
    total: int
