from datetime import date, datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domains.compliance.models import RegulatoryDocumentStatus, RegulatoryDocumentType


def _strip_required(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("This field cannot be blank.")
    return value


class RegulatoryDocumentFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    warehouse_id: UUID | None = None
    document_type: RegulatoryDocumentType
    title: str = Field(min_length=1, max_length=200)
    reference: str | None = Field(default=None, max_length=120)
    issued_on: date | None = None
    expires_on: date
    notice_days: int = Field(gt=0, le=3650)
    notes: str | None = Field(default=None, max_length=4000)

    _title = field_validator("title")(_strip_required)

    @model_validator(mode="after")
    def _dates(self) -> Self:
        if self.issued_on is not None and self.issued_on > self.expires_on:
            raise ValueError("The issue date cannot be after the expiry date.")
        return self


class RegulatoryDocumentCreate(RegulatoryDocumentFields):
    #: The paper this one renews. It is kept, marked as replaced.
    replaces_id: UUID | None = None


class RegulatoryDocumentUpdate(RegulatoryDocumentFields):
    pass


class RegulatoryDocumentWithdraw(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=255)

    _reason = field_validator("reason")(_strip_required)


class RegulatoryDocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    warehouse_id: UUID | None
    warehouse_code: str | None
    document_type: RegulatoryDocumentType
    title: str
    reference: str | None
    issued_on: date | None
    expires_on: date
    notice_days: int
    notes: str | None
    status: RegulatoryDocumentStatus
    superseded_by_id: UUID | None
    withdrawn_reason: str | None
    #: Days from today to the expiry date; negative once it has passed.
    days_left: int
    #: `ok`, `due` (inside the warning period) or `expired`. Only for a
    #: current paper; a replaced or withdrawn one has no standing.
    standing: str | None
    #: Whether a scan of the paper is attached, and the name it was sent under.
    has_file: bool
    original_filename: str | None
    created_at: datetime
    updated_at: datetime
