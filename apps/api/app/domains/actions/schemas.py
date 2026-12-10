from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.domains.actions.triggers import ActionTrigger


class ActionTransitionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sequence: int
    from_status: str | None
    to_status: str
    actor_id: UUID | None
    reason: str | None
    occurred_at: datetime


class ActionEvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID | None
    note: str | None
    submitted_by: UUID | None
    created_at: datetime


class ActionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    reference: str
    trigger_code: str
    severity: str
    title: str
    description: str | None
    source_type: str | None
    source_id: UUID | None
    assigned_role: str
    assigned_user_id: UUID | None
    status: str
    due_at: datetime | None
    acknowledged_at: datetime | None
    started_at: datetime | None
    submitted_at: datetime | None
    closed_at: datetime | None
    requires_evidence: bool
    reviewer_id: UUID | None
    closure_note: str | None
    reopened_count: int
    excused_minutes: int
    created_at: datetime

    #: Computed, never stored: an action can be in progress and late at once.
    is_overdue: bool = False


class ActionDetail(ActionRead):
    transitions: list[ActionTransitionRead] = Field(default_factory=list)
    evidence: list[ActionEvidenceRead] = Field(default_factory=list)


class ActionPage(BaseModel):
    items: list[ActionRead]
    page: int
    page_size: int
    total: int
    overdue_count: int


class ActionCreate(BaseModel):
    """Raised by a person rather than detected.

    The trigger is constrained to the catalogue so a hand-raised Action gets
    the same owner, SLA and evidence rule as a detected one.
    """

    trigger: ActionTrigger
    title: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    source_type: str | None = Field(default=None, max_length=60)
    source_id: UUID | None = None
    dedupe_key: str | None = Field(default=None, max_length=200)
    assigned_user_id: UUID | None = None


class ActionAssign(BaseModel):
    assigned_user_id: UUID


class ActionClose(BaseModel):
    note: str | None = Field(default=None, max_length=4000)


class ActionReason(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


class ActionExcuse(BaseModel):
    minutes: int = Field(ge=1, le=60 * 24 * 30)
    reason: str = Field(min_length=3, max_length=1000)


class ActionEvidenceCreate(BaseModel):
    document_id: UUID | None = None
    note: str | None = Field(default=None, max_length=4000)
