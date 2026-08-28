"""Tenant-scoped customer workspaces and server-evaluated entitlements."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.audit.actions import AuditActionCode
from app.domains.audit.models import AuditEvent
from app.domains.customer_segments.models import (
    PHARMACY_FEATURE_CODES,
    CustomerWorkspace,
    EntitlementRule,
    EntitlementSource,
    EntitlementState,
    UnlockMetric,
    WorkspaceEntitlement,
    WorkspaceType,
)
from app.domains.customer_segments.schemas import (
    EntitlementOverride,
    EntitlementRuleRead,
    EntitlementRuleUpsert,
    FeatureEntitlementPage,
    FeatureEntitlementRead,
    WorkspaceRead,
)
from app.domains.fulfillment.models import Fulfillment, FulfillmentStatus
from app.domains.orders.models import SalesOrder
from app.domains.pharmacies.models import Pharmacy
from app.services.audit import AuditService


class CustomerSegmentNotFound(Exception):
    """A workspace or entitlement is outside the current tenant."""


class CustomerSegmentConflict(Exception):
    """A workspace or entitlement action conflicts with current state."""


class CustomerSegmentValidation(Exception):
    """A workspace or entitlement request is invalid."""


class CustomerSegmentService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        actor_user_id: UUID | None = None,
        request_id: str | None = None,
    ) -> None:
        self.session = session
        self.actor_user_id = actor_user_id
        self.request_id = request_id
        self.audit = AuditService(session)

    async def get_or_create_pharmacy_workspace(
        self, tenant_id: UUID, pharmacy_id: UUID
    ) -> CustomerWorkspace:
        pharmacy = await self.session.scalar(
            select(Pharmacy).where(Pharmacy.tenant_id == tenant_id, Pharmacy.id == pharmacy_id)
        )
        if pharmacy is None:
            raise CustomerSegmentNotFound
        workspace = await self.session.scalar(
            select(CustomerWorkspace).where(
                CustomerWorkspace.tenant_id == tenant_id,
                CustomerWorkspace.pharmacy_id == pharmacy_id,
            )
        )
        if workspace is not None:
            return workspace
        workspace = CustomerWorkspace(
            tenant_id=tenant_id,
            pharmacy_id=pharmacy_id,
            workspace_type=WorkspaceType.PHARMACY.value,
            display_name=pharmacy.trade_name or pharmacy.legal_name,
            legal_name=pharmacy.legal_name,
            status=pharmacy.status,
        )
        self.session.add(workspace)
        await self.session.flush()
        return workspace

    async def pharmacy_features(self, tenant_id: UUID, pharmacy_id: UUID) -> FeatureEntitlementPage:
        workspace = await self.get_or_create_pharmacy_workspace(tenant_id, pharmacy_id)
        fulfilled_count = await self._fulfilled_order_count(tenant_id, pharmacy_id)
        fulfilled_value = await self._fulfilled_order_value(tenant_id, pharmacy_id)
        rules = {
            rule.feature_code: rule
            for rule in (
                await self.session.scalars(
                    select(EntitlementRule).where(
                        EntitlementRule.tenant_id == tenant_id,
                        EntitlementRule.workspace_type == workspace.workspace_type,
                        EntitlementRule.feature_code.in_(PHARMACY_FEATURE_CODES),
                    )
                )
            ).all()
        }
        overrides = {
            item.feature_code: item
            for item in (
                await self.session.scalars(
                    select(WorkspaceEntitlement).where(
                        WorkspaceEntitlement.tenant_id == tenant_id,
                        WorkspaceEntitlement.workspace_id == workspace.id,
                        WorkspaceEntitlement.feature_code.in_(PHARMACY_FEATURE_CODES),
                    )
                )
            ).all()
        }
        items: list[FeatureEntitlementRead] = []
        for feature_code in PHARMACY_FEATURE_CODES:
            rule = rules.get(feature_code)
            override = overrides.get(feature_code)
            progress = None
            if rule is not None:
                progress = {
                    UnlockMetric.FULFILLED_ORDER_COUNT.value: Decimal(fulfilled_count),
                    UnlockMetric.FULFILLED_ORDER_VALUE.value: fulfilled_value,
                }.get(rule.metric)
            state = EntitlementState.UNLOCKED if rule is None else EntitlementState.LOCKED
            source = EntitlementSource.MANUAL.value
            if override is not None:
                state = EntitlementState(override.state)
                source = override.source
            elif (
                rule is not None
                and rule.enabled
                and rule.metric != UnlockMetric.MANUAL.value
                and rule.threshold_value is not None
                and progress is not None
                and progress >= Decimal(rule.threshold_value)
            ):
                state = EntitlementState.UNLOCKED
                source = EntitlementSource.AUTOMATIC.value
                entitlement = WorkspaceEntitlement(
                    tenant_id=tenant_id,
                    workspace_id=workspace.id,
                    feature_code=feature_code,
                    state=EntitlementState.UNLOCKED.value,
                    source=EntitlementSource.AUTOMATIC.value,
                    granted_at=utc_now(),
                    reason="Threshold reached",
                )
                self.session.add(entitlement)
                await self.session.flush()
                await self._record(
                    tenant_id, AuditActionCode.FEATURE_ENTITLEMENT_AUTO_UNLOCKED, entitlement.id
                )
            items.append(
                FeatureEntitlementRead(
                    feature_code=feature_code,
                    state=state,
                    source=source,
                    metric=UnlockMetric(rule.metric) if rule is not None else None,
                    threshold=Decimal(rule.threshold_value)
                    if rule and rule.threshold_value is not None
                    else None,
                    progress=progress,
                )
            )
        return FeatureEntitlementPage(
            workspace_id=workspace.id,
            workspace_type=WorkspaceType(workspace.workspace_type),
            items=items,
        )

    async def require_pharmacy_feature(
        self, tenant_id: UUID, pharmacy_id: UUID, feature_code: str
    ) -> None:
        if feature_code not in PHARMACY_FEATURE_CODES:
            raise CustomerSegmentValidation(
                "This feature is not configurable in the pharmacy workspace."
            )
        page = await self.pharmacy_features(tenant_id, pharmacy_id)
        item = next(item for item in page.items if item.feature_code == feature_code)
        if item.state != EntitlementState.UNLOCKED:
            raise CustomerSegmentConflict("This feature is not enabled for the pharmacy workspace.")

    async def upsert_rule(
        self, tenant_id: UUID, pharmacy_id: UUID, data: EntitlementRuleUpsert
    ) -> EntitlementRuleRead:
        if data.feature_code not in PHARMACY_FEATURE_CODES:
            raise CustomerSegmentValidation(
                "This feature is not configurable in the pharmacy workspace."
            )
        if data.metric == UnlockMetric.MANUAL and data.threshold is not None:
            raise CustomerSegmentValidation("Manual entitlements cannot have a threshold.")
        if data.metric != UnlockMetric.MANUAL and (data.threshold is None or data.threshold <= 0):
            raise CustomerSegmentValidation("Automatic unlocks require a positive threshold.")
        await self.get_or_create_pharmacy_workspace(tenant_id, pharmacy_id)
        rule = await self.session.scalar(
            select(EntitlementRule)
            .where(
                EntitlementRule.tenant_id == tenant_id,
                EntitlementRule.workspace_type == WorkspaceType.PHARMACY.value,
                EntitlementRule.feature_code == data.feature_code,
            )
            .with_for_update()
        )
        if rule is None:
            rule = EntitlementRule(
                tenant_id=tenant_id,
                workspace_type=WorkspaceType.PHARMACY.value,
                feature_code=data.feature_code,
                metric=data.metric.value,
                threshold_value=data.threshold,
                enabled=data.enabled,
                created_by=self._actor(),
            )
            self.session.add(rule)
        else:
            rule.metric = data.metric.value
            rule.threshold_value = data.threshold
            rule.enabled = data.enabled
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.FEATURE_ENTITLEMENT_RULE_UPDATED, rule.id)
        return EntitlementRuleRead(
            feature_code=rule.feature_code,
            workspace_type=WorkspaceType(rule.workspace_type),
            metric=UnlockMetric(rule.metric),
            threshold=Decimal(rule.threshold_value) if rule.threshold_value is not None else None,
            enabled=rule.enabled,
        )

    async def override(
        self, tenant_id: UUID, pharmacy_id: UUID, feature_code: str, data: EntitlementOverride
    ) -> FeatureEntitlementPage:
        if feature_code not in PHARMACY_FEATURE_CODES:
            raise CustomerSegmentNotFound
        workspace = await self.get_or_create_pharmacy_workspace(tenant_id, pharmacy_id)
        entitlement = await self.session.scalar(
            select(WorkspaceEntitlement)
            .where(
                WorkspaceEntitlement.tenant_id == tenant_id,
                WorkspaceEntitlement.workspace_id == workspace.id,
                WorkspaceEntitlement.feature_code == feature_code,
            )
            .with_for_update()
        )
        now = utc_now()
        if entitlement is None:
            entitlement = WorkspaceEntitlement(
                tenant_id=tenant_id,
                workspace_id=workspace.id,
                feature_code=feature_code,
                state=data.state.value,
                source=EntitlementSource.MANUAL.value,
                granted_by=self._actor() if data.state == EntitlementState.UNLOCKED else None,
                granted_at=now if data.state == EntitlementState.UNLOCKED else None,
                reason=data.reason,
            )
            self.session.add(entitlement)
        else:
            entitlement.state = data.state.value
            entitlement.source = EntitlementSource.MANUAL.value
            entitlement.granted_by = (
                self._actor() if data.state == EntitlementState.UNLOCKED else None
            )
            entitlement.granted_at = (
                now if data.state == EntitlementState.UNLOCKED else entitlement.granted_at
            )
            entitlement.revoked_at = now if data.state == EntitlementState.LOCKED else None
            entitlement.reason = data.reason
        await self.session.flush()
        action = (
            AuditActionCode.FEATURE_ENTITLEMENT_GRANTED
            if data.state == EntitlementState.UNLOCKED
            else AuditActionCode.FEATURE_ENTITLEMENT_REVOKED
        )
        await self._record(tenant_id, action, entitlement.id)
        return await self.pharmacy_features(tenant_id, pharmacy_id)

    async def workspace_read(self, tenant_id: UUID, pharmacy_id: UUID) -> WorkspaceRead:
        workspace = await self.get_or_create_pharmacy_workspace(tenant_id, pharmacy_id)
        return WorkspaceRead.model_validate(workspace)

    async def _fulfilled_order_count(self, tenant_id: UUID, pharmacy_id: UUID) -> int:
        result = await self.session.scalar(
            select(func.count(func.distinct(SalesOrder.id)))
            .join(
                Fulfillment,
                and_(
                    Fulfillment.tenant_id == SalesOrder.tenant_id,
                    Fulfillment.order_id == SalesOrder.id,
                ),
            )
            .where(
                SalesOrder.tenant_id == tenant_id,
                SalesOrder.pharmacy_id == pharmacy_id,
                Fulfillment.status.in_(
                    (
                        FulfillmentStatus.PREPARED.value,
                        FulfillmentStatus.DISPATCHED.value,
                        FulfillmentStatus.DELIVERED.value,
                    )
                ),
            )
        )
        return int(result or 0)

    async def _fulfilled_order_value(self, tenant_id: UUID, pharmacy_id: UUID) -> Decimal:
        result = await self.session.scalar(
            select(func.coalesce(func.sum(SalesOrder.grand_total), Decimal("0")))
            .join(
                Fulfillment,
                and_(
                    Fulfillment.tenant_id == SalesOrder.tenant_id,
                    Fulfillment.order_id == SalesOrder.id,
                ),
            )
            .where(
                SalesOrder.tenant_id == tenant_id,
                SalesOrder.pharmacy_id == pharmacy_id,
                Fulfillment.status.in_(
                    (
                        FulfillmentStatus.PREPARED.value,
                        FulfillmentStatus.DISPATCHED.value,
                        FulfillmentStatus.DELIVERED.value,
                    )
                ),
            )
        )
        return Decimal(result or 0)

    def _actor(self) -> UUID:
        if self.actor_user_id is None:
            raise CustomerSegmentConflict("An authenticated internal actor is required.")
        return self.actor_user_id

    async def _record(
        self, tenant_id: UUID, action: AuditActionCode, target_id: UUID
    ) -> AuditEvent | None:
        if self.actor_user_id is None or not self.request_id:
            return None
        return await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=action,
            target_type="feature.entitlement",
            target_id=target_id,
            request_id=self.request_id,
        )
