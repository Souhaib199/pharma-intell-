from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.domains.customer_segments.models import EntitlementState, UnlockMetric, WorkspaceType


class FeatureEntitlementRead(BaseModel):
    feature_code: str
    state: EntitlementState
    source: str
    metric: UnlockMetric | None
    threshold: Decimal | None
    progress: Decimal | None


class FeatureEntitlementPage(BaseModel):
    workspace_id: UUID
    workspace_type: WorkspaceType
    items: list[FeatureEntitlementRead]


class EntitlementRuleUpsert(BaseModel):
    feature_code: str = Field(min_length=3, max_length=120)
    metric: UnlockMetric
    threshold: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    enabled: bool = True


class EntitlementOverride(BaseModel):
    state: EntitlementState
    reason: str | None = Field(default=None, max_length=255)


class EntitlementRuleRead(BaseModel):
    feature_code: str
    workspace_type: WorkspaceType
    metric: UnlockMetric
    threshold: Decimal | None
    enabled: bool


class WorkspaceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    pharmacy_id: UUID | None
    workspace_type: WorkspaceType
    display_name: str
    legal_name: str | None
    status: str
