"""Tenant-scoped warehouse inventory operations backed by an immutable ledger."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.mixins import utc_now
from app.domains.actions.service import ActionService
from app.domains.actions.triggers import ActionTrigger
from app.domains.audit.actions import AuditActionCode
from app.domains.audit.models import AuditEvent
from app.domains.catalog.models import Product, ProductStatus, Supplier
from app.domains.inventory.gates import (
    FAILURE_TRIGGERS,
    PICKABLE_PURPOSES,
    BatchCondition,
    LocationConditions,
    evaluate,
    gated_availability,
    location_failures,
    rejected_on_sale_shelf,
)
from app.domains.inventory.models import (
    Batch,
    BatchQualityStatus,
    BatchStatus,
    InventoryBalance,
    LocationStatus,
    MovementType,
    StockLocation,
    StockMovement,
    Warehouse,
    WarehouseStatus,
)
from app.domains.inventory.schemas import (
    AdjustmentDirection,
    BatchCreate,
    ExpiryBucket,
    InventoryStatus,
    LocationCreate,
    LocationUpdate,
    StockAdjustmentCreate,
    StockReceiptCreate,
    StockTransferCreate,
    WarehouseCreate,
    WarehouseUpdate,
)
from app.domains.inventory.schemas import (
    BatchStatus as BatchStatusSchema,
)
from app.domains.notifications.models import NotificationSeverity
from app.domains.notifications.service import NotificationService
from app.services.audit import AuditService

PAGE_SIZE_MAX = 100
EXPIRY_NEAR_DAYS = 30


class InventoryNotFound(Exception):
    """An inventory resource is absent or outside the current tenant."""


class InventoryConflict(Exception):
    """An inventory operation conflicts with current warehouse state."""


@dataclass(frozen=True, slots=True)
class WarehouseRecord:
    warehouse: Warehouse
    location_count: int


@dataclass(frozen=True, slots=True)
class BatchRecord:
    batch: Batch
    product: Product
    supplier_name: str | None
    quantity: int


@dataclass(frozen=True, slots=True)
class InventoryRecord:
    balance: InventoryBalance
    location: StockLocation
    warehouse: Warehouse
    product: Product
    batch: Batch


@dataclass(frozen=True, slots=True)
class InventoryPageResult:
    items: list[InventoryRecord]
    page: int
    page_size: int
    total: int


@dataclass(frozen=True, slots=True)
class BatchPageResult:
    items: list[BatchRecord]
    page: int
    page_size: int
    total: int


@dataclass(frozen=True, slots=True)
class WarehousePageResult:
    items: list[WarehouseRecord]
    page: int
    page_size: int
    total: int


@dataclass(frozen=True, slots=True)
class LocationPageResult:
    items: list[StockLocation]
    page: int
    page_size: int
    total: int


@dataclass(frozen=True, slots=True)
class MovementPageResult:
    items: list[StockMovement]
    page: int
    page_size: int
    total: int


@dataclass(frozen=True, slots=True)
class InventoryOperationResult:
    balances: list[InventoryRecord]
    movements: list[StockMovement]


class AvailabilityService:
    """Recomputes `available_quantity` from the gates.

    Kept apart from InventoryService so the quality domain can call it when
    a batch is released or rejected without pulling in stock receipts,
    transfers and adjustments. Both ends need the same rule applied the
    same way; the bug this replaces was release changing a status column
    and nothing else.
    """

    def __init__(self, session: AsyncSession, actions: ActionService | None = None) -> None:
        self.session = session
        self.actions = actions

    async def admit(self, tenant_id: UUID, batch_id: UUID, location_id: UUID, quantity: int) -> int:
        """How much of a quantity arriving at a location may be sellable.

        Asked by whoever is adding the stock, because only the caller knows
        the delta. `recompute_batch` deliberately cannot work this out: a
        destination row that already holds sellable stock of the same batch
        would clamp the new arrival to the old figure.
        """
        row = (
            await self.session.execute(
                select(Batch, StockLocation, Product)
                .join(
                    StockLocation,
                    and_(
                        StockLocation.tenant_id == Batch.tenant_id,
                        StockLocation.id == location_id,
                    ),
                )
                .join(
                    Product,
                    and_(Product.tenant_id == Batch.tenant_id, Product.id == Batch.product_id),
                )
                .where(Batch.tenant_id == tenant_id, Batch.id == batch_id)
            )
        ).first()
        if row is None:
            return 0
        batch, location, product = row
        verdict = evaluate(
            BatchCondition(
                quality_status=batch.quality_status,
                status=batch.status,
                expiry_date=batch.expiry_date,
            ),
            LocationConditions(
                purpose=location.location_type,
                status=location.status,
                temperature_class=location.temperature_class,
                secure=location.secure,
            ),
            product.storage_class,
            _today(),
        )
        return quantity if verdict.sellable else 0

    async def recompute_batch(
        self, tenant_id: UUID, batch_id: UUID, *, releasing: bool = False
    ) -> int:
        """Re-derive availability for every place this batch is held.

        Returns the number of balance rows whose availability changed, so a
        caller can tell "released and 240 boxes went on sale" from
        "released, and nothing moved because it is still in quarantine".
        """
        rows = (
            await self.session.execute(
                select(InventoryBalance, StockLocation, Batch, Product)
                .join(
                    StockLocation,
                    and_(
                        StockLocation.tenant_id == InventoryBalance.tenant_id,
                        StockLocation.id == InventoryBalance.location_id,
                    ),
                )
                .join(
                    Batch,
                    and_(
                        Batch.tenant_id == InventoryBalance.tenant_id,
                        Batch.id == InventoryBalance.batch_id,
                    ),
                )
                .join(
                    Product,
                    and_(
                        Product.tenant_id == InventoryBalance.tenant_id,
                        Product.id == InventoryBalance.product_id,
                    ),
                )
                .where(
                    InventoryBalance.tenant_id == tenant_id,
                    InventoryBalance.batch_id == batch_id,
                )
                .with_for_update(of=InventoryBalance)
            )
        ).all()

        today = _today()
        changed = 0
        for balance, location, batch, product in rows:
            wanted = gated_availability(
                on_hand=balance.quantity,
                current_available=balance.available_quantity,
                releasing=releasing,
                batch=BatchCondition(
                    quality_status=batch.quality_status,
                    status=batch.status,
                    expiry_date=batch.expiry_date,
                ),
                location=LocationConditions(
                    purpose=location.location_type,
                    status=location.status,
                    temperature_class=location.temperature_class,
                    secure=location.secure,
                ),
                storage_class=product.storage_class,
                today=today,
            )
            if balance.available_quantity != wanted:
                balance.available_quantity = wanted
                changed += 1
            await self._raise_gate_action(tenant_id, balance, location, batch, product, today)
        await self.session.flush()
        return changed

    async def _raise_gate_action(
        self,
        tenant_id: UUID,
        balance: InventoryBalance,
        location: StockLocation,
        batch: Batch,
        product: Product,
        today: date,
    ) -> None:
        """Stock blocked by a gate is somebody's job, not just a zero.

        Without this the warehouse sees availability it cannot explain and
        the owner sees capital tied up with no name against it.
        """
        if self.actions is None or balance.quantity <= 0:
            return
        verdict = evaluate(
            BatchCondition(
                quality_status=batch.quality_status,
                status=batch.status,
                expiry_date=batch.expiry_date,
            ),
            LocationConditions(
                purpose=location.location_type,
                status=location.status,
                temperature_class=location.temperature_class,
                secure=location.secure,
            ),
            product.storage_class,
            today,
        )
        if rejected_on_sale_shelf(verdict, location.location_type):
            # Checked before the ordinary mapping because the gate reports
            # the batch's own state first, and the batch's state on its own
            # is no one's job: a rejected lot in the returns bay is exactly
            # where it should be. What makes it urgent is the shelf.
            await self.actions.raise_action(
                tenant_id=tenant_id,
                trigger=ActionTrigger.BATCH_UNRELEASED_IN_SELLABLE_LOCATION,
                dedupe_key=f"rejected-on-shelf:{batch.id}:{location.id}",
                title=(
                    f"{product.commercial_name}: lot refusé {batch.batch_number} "
                    f"en zone de préparation {location.location_code}"
                ),
                description=(
                    f"{balance.quantity} unités d'un lot refusé par le pharmacien se trouvent "
                    f"sur un emplacement d'où l'on prépare les commandes. La vente est "
                    f"bloquée, mais une préparation manuelle ne l'est pas."
                ),
                source_type="batch",
                source_id=batch.id,
            )
            return
        trigger_code = FAILURE_TRIGGERS.get(verdict.reason) if verdict.reason else None
        if trigger_code is None:
            return
        await self.actions.raise_action(
            tenant_id=tenant_id,
            trigger=ActionTrigger(trigger_code),
            dedupe_key=f"gate:{verdict.reason}:{batch.id}:{location.id}",
            title=(
                f"{product.commercial_name}: {balance.quantity} unités bloquées "
                f"en {location.location_code}"
            ),
            description=(
                f"Lot {batch.batch_number}. Motif: {verdict.reason}. "
                f"Le stock reste sur les livres et ne peut pas être vendu."
            ),
            source_type="batch",
            source_id=batch.id,
        )


@dataclass(frozen=True, slots=True)
class PutAwayCandidateRecord:
    """A lot standing somewhere it cannot be sold from, and where it may go.

    The destinations are worked out here rather than in the browser. The
    storeman's screen used to mirror the gate rule in TypeScript, which
    meant two copies of a regulation that decides whether insulin ends up
    in a dry aisle. One of them would eventually be the wrong one.
    """

    balance: InventoryBalance
    batch: Batch
    product: Product
    location: StockLocation
    suitable_location_ids: tuple[UUID, ...]


@dataclass(frozen=True, slots=True)
class PutAwayQueueResult:
    items: list[PutAwayCandidateRecord]
    #: Every active location, so the client can name a destination without
    #: a second call and cannot be offered an id it has no row for.
    locations: list[StockLocation]


class InventoryService:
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
        self.notifications = NotificationService(session, actor_user_id) if actor_user_id else None
        self.availability = AvailabilityService(
            session,
            actions=ActionService(
                session,
                actor_user_id,
                notifications=self.notifications,
            ),
        )

    async def create_warehouse(self, tenant_id: UUID, data: WarehouseCreate) -> Warehouse:
        warehouse = Warehouse(tenant_id=tenant_id, **data.model_dump())
        self.session.add(warehouse)
        try:
            await self.session.flush()
            await self.session.refresh(warehouse)
        except IntegrityError as exc:
            await self.session.rollback()
            raise InventoryConflict("A warehouse with that code already exists.") from exc
        await self._record(tenant_id, AuditActionCode.WAREHOUSE_CREATED, warehouse.id)
        return warehouse

    async def get_warehouse(self, tenant_id: UUID, warehouse_id: UUID) -> WarehouseRecord:
        location_count = (
            select(func.count(StockLocation.id))
            .where(
                StockLocation.tenant_id == tenant_id,
                StockLocation.warehouse_id == Warehouse.id,
            )
            .correlate(Warehouse)
            .scalar_subquery()
        )
        row = await self.session.execute(
            select(Warehouse, location_count).where(
                Warehouse.tenant_id == tenant_id,
                Warehouse.id == warehouse_id,
            )
        )
        value = row.first()
        if value is None:
            raise InventoryNotFound
        return WarehouseRecord(value[0], int(value[1]))

    async def list_warehouses(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        status: WarehouseStatus | None = None,
    ) -> WarehousePageResult:
        self._validate_pagination(page, page_size)
        location_count = func.count(StockLocation.id)
        statement = (
            select(Warehouse, location_count)
            .outerjoin(
                StockLocation,
                and_(
                    StockLocation.tenant_id == Warehouse.tenant_id,
                    StockLocation.warehouse_id == Warehouse.id,
                ),
            )
            .where(Warehouse.tenant_id == tenant_id)
            .group_by(Warehouse)
        )
        if status is not None:
            statement = statement.where(Warehouse.status == status.value)
        if search and (term := search.strip()):
            pattern = f"%{term}%"
            statement = statement.where(
                or_(
                    Warehouse.warehouse_code.ilike(pattern.upper()),
                    Warehouse.name.ilike(pattern),
                    Warehouse.region_code.ilike(pattern),
                    Warehouse.city.ilike(pattern),
                )
            )
        total = int(
            await self.session.scalar(
                select(func.count()).select_from(
                    select(Warehouse.id).where(Warehouse.tenant_id == tenant_id).subquery()
                )
            )
            or 0
        )
        result = await self.session.execute(
            statement.order_by(Warehouse.name, Warehouse.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return WarehousePageResult(
            [WarehouseRecord(warehouse, int(count)) for warehouse, count in result.all()],
            page,
            page_size,
            total,
        )

    async def update_warehouse(
        self, tenant_id: UUID, warehouse_id: UUID, data: WarehouseUpdate
    ) -> Warehouse:
        record = await self.get_warehouse(tenant_id, warehouse_id)
        warehouse = record.warehouse
        previous_status = warehouse.status
        values = data.model_dump(exclude_unset=True, exclude_none=False)
        if values.get("status") is not None:
            values["status"] = values["status"].value
        for field, value in values.items():
            setattr(warehouse, field, value)
        await self.session.flush()
        await self.session.refresh(warehouse)
        if previous_status != warehouse.status:
            action = (
                AuditActionCode.WAREHOUSE_ACTIVATED
                if warehouse.status == WarehouseStatus.ACTIVE.value
                else AuditActionCode.WAREHOUSE_DEACTIVATED
            )
            await self._record(tenant_id, action, warehouse.id)
        if set(data.model_fields_set) - {"status"}:
            await self._record(tenant_id, AuditActionCode.WAREHOUSE_UPDATED, warehouse.id)
        return warehouse

    async def create_location(
        self, tenant_id: UUID, warehouse_id: UUID, data: LocationCreate
    ) -> StockLocation:
        warehouse = await self._get_warehouse(tenant_id, warehouse_id)
        if warehouse.status != WarehouseStatus.ACTIVE.value:
            raise InventoryConflict("Locations cannot be added to an inactive warehouse.")
        location = StockLocation(
            tenant_id=tenant_id,
            warehouse_id=warehouse_id,
            **data.model_dump(),
        )
        self.session.add(location)
        try:
            await self.session.flush()
            await self.session.refresh(location)
        except IntegrityError as exc:
            await self.session.rollback()
            raise InventoryConflict(
                "A location with that code already exists in the warehouse."
            ) from exc
        await self._record(tenant_id, AuditActionCode.LOCATION_CREATED, location.id)
        return location

    async def get_location(self, tenant_id: UUID, location_id: UUID) -> StockLocation:
        result = await self.session.scalar(
            select(StockLocation).where(
                StockLocation.tenant_id == tenant_id,
                StockLocation.id == location_id,
            )
        )
        if result is None:
            raise InventoryNotFound
        return result

    async def list_locations(
        self,
        tenant_id: UUID,
        warehouse_id: UUID,
        *,
        page: int,
        page_size: int,
    ) -> LocationPageResult:
        await self._get_warehouse(tenant_id, warehouse_id)
        self._validate_pagination(page, page_size)
        statement = select(StockLocation).where(
            StockLocation.tenant_id == tenant_id,
            StockLocation.warehouse_id == warehouse_id,
        )
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        result = await self.session.execute(
            statement.order_by(StockLocation.name, StockLocation.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return LocationPageResult(list(result.scalars().all()), page, page_size, total)

    async def update_location(
        self, tenant_id: UUID, location_id: UUID, data: LocationUpdate
    ) -> StockLocation:
        location = await self.get_location(tenant_id, location_id)
        previous_status = location.status
        values = data.model_dump(exclude_unset=True, exclude_none=False)
        for field in ("location_type", "status"):
            if values.get(field) is not None:
                values[field] = values[field].value
        for field, value in values.items():
            setattr(location, field, value)
        await self.session.flush()
        await self.session.refresh(location)
        if previous_status != location.status:
            action = (
                AuditActionCode.LOCATION_ACTIVATED
                if location.status == LocationStatus.ACTIVE.value
                else AuditActionCode.LOCATION_DEACTIVATED
            )
            await self._record(tenant_id, action, location.id)
        if set(data.model_fields_set) - {"status"}:
            await self._record(tenant_id, AuditActionCode.LOCATION_UPDATED, location.id)
        return location

    async def create_batch(self, tenant_id: UUID, data: BatchCreate) -> Batch:
        await self._get_product(tenant_id, data.product_id)
        if data.supplier_id is not None:
            await self._get_supplier(tenant_id, data.supplier_id)
        batch = Batch(
            tenant_id=tenant_id,
            **data.model_dump(exclude={"status"}),
            status=data.status.value,
        )
        self.session.add(batch)
        try:
            await self.session.flush()
            await self.session.refresh(batch)
        except IntegrityError as exc:
            await self.session.rollback()
            raise InventoryConflict("That batch number already exists for this product.") from exc
        return batch

    async def get_batch(self, tenant_id: UUID, batch_id: UUID) -> BatchRecord:
        quantity = func.coalesce(func.sum(InventoryBalance.quantity), 0)
        statement = (
            select(Batch, Product, Supplier, quantity)
            .join(
                Product,
                and_(Product.tenant_id == Batch.tenant_id, Product.id == Batch.product_id),
            )
            .outerjoin(
                Supplier,
                and_(Supplier.tenant_id == Batch.tenant_id, Supplier.id == Batch.supplier_id),
            )
            .outerjoin(
                InventoryBalance,
                and_(
                    InventoryBalance.tenant_id == Batch.tenant_id,
                    InventoryBalance.product_id == Batch.product_id,
                    InventoryBalance.batch_id == Batch.id,
                ),
            )
            .where(Batch.tenant_id == tenant_id, Batch.id == batch_id)
            .group_by(Batch, Product, Supplier)
        )
        row = (await self.session.execute(statement)).first()
        if row is None:
            raise InventoryNotFound
        return BatchRecord(
            row[0],
            row[1],
            row[2].display_name or row[2].legal_name if row[2] else None,
            int(row[3]),
        )

    async def list_batches(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        product_id: UUID | None = None,
        status: BatchStatusSchema | None = None,
        expiry_bucket: ExpiryBucket | None = None,
    ) -> BatchPageResult:
        self._validate_pagination(page, page_size)
        today = _today()
        statement = (
            select(Batch, Product, Supplier, func.coalesce(func.sum(InventoryBalance.quantity), 0))
            .join(
                Product, and_(Product.tenant_id == Batch.tenant_id, Product.id == Batch.product_id)
            )
            .outerjoin(
                Supplier,
                and_(Supplier.tenant_id == Batch.tenant_id, Supplier.id == Batch.supplier_id),
            )
            .outerjoin(
                InventoryBalance,
                and_(
                    InventoryBalance.tenant_id == Batch.tenant_id,
                    InventoryBalance.product_id == Batch.product_id,
                    InventoryBalance.batch_id == Batch.id,
                ),
            )
            .where(Batch.tenant_id == tenant_id)
            .group_by(Batch, Product, Supplier)
        )
        count_statement = select(Batch).where(Batch.tenant_id == tenant_id)
        if product_id is not None:
            statement = statement.where(Batch.product_id == product_id)
            count_statement = count_statement.where(Batch.product_id == product_id)
        if status is not None:
            statement = statement.where(Batch.status == status.value)
            count_statement = count_statement.where(Batch.status == status.value)
        if expiry_bucket is not None:
            expiry_filter = _expiry_filter(Batch.expiry_date, expiry_bucket, today)
            statement = statement.where(expiry_filter)
            count_statement = count_statement.where(expiry_filter)
        if search and (term := search.strip()):
            pattern = f"%{term}%"
            search_filter = or_(
                Batch.batch_number.ilike(pattern),
                Product.product_code.ilike(pattern.upper()),
                Product.commercial_name.ilike(pattern),
            )
            statement = statement.where(search_filter)
            count_statement = count_statement.join(Product, Product.id == Batch.product_id).where(
                search_filter
            )
        total = int(
            await self.session.scalar(select(func.count()).select_from(count_statement.subquery()))
            or 0
        )
        result = await self.session.execute(
            statement.order_by(Batch.expiry_date, Batch.batch_number, Batch.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = [
            BatchRecord(
                batch,
                product,
                supplier.display_name or supplier.legal_name if supplier else None,
                int(quantity),
            )
            for batch, product, supplier, quantity in result.all()
        ]
        return BatchPageResult(items, page, page_size, total)

    async def list_inventory(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        product_id: UUID | None = None,
        warehouse_id: UUID | None = None,
        location_id: UUID | None = None,
        batch_id: UUID | None = None,
        status: InventoryStatus | None = None,
    ) -> InventoryPageResult:
        self._validate_pagination(page, page_size)
        statement = self._inventory_query(tenant_id)
        status_filter = _inventory_status_filter(status, _today()) if status else None
        if product_id is not None:
            statement = statement.where(InventoryBalance.product_id == product_id)
        if warehouse_id is not None:
            statement = statement.where(StockLocation.warehouse_id == warehouse_id)
        if location_id is not None:
            statement = statement.where(InventoryBalance.location_id == location_id)
        if batch_id is not None:
            statement = statement.where(InventoryBalance.batch_id == batch_id)
        if status_filter is not None:
            statement = statement.where(status_filter)
        if search and (term := search.strip()):
            pattern = f"%{term}%"
            statement = statement.where(
                or_(
                    Product.product_code.ilike(pattern.upper()),
                    Product.commercial_name.ilike(pattern),
                    Batch.batch_number.ilike(pattern),
                    Warehouse.name.ilike(pattern),
                    StockLocation.name.ilike(pattern),
                )
            )
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        result = await self.session.execute(
            statement.order_by(
                Batch.expiry_date, Product.commercial_name, InventoryBalance.location_id
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return InventoryPageResult(
            [
                InventoryRecord(balance, location, warehouse, product, batch)
                for balance, location, warehouse, product, batch in result.all()
            ],
            page,
            page_size,
            total,
        )

    async def get_inventory_item(
        self, tenant_id: UUID, location_id: UUID, product_id: UUID, batch_id: UUID
    ) -> InventoryRecord:
        row = await self.session.execute(
            self._inventory_query(tenant_id).where(
                InventoryBalance.location_id == location_id,
                InventoryBalance.product_id == product_id,
                InventoryBalance.batch_id == batch_id,
            )
        )
        value = row.first()
        if value is None:
            raise InventoryNotFound
        return InventoryRecord(*value)

    async def get_summary(self, tenant_id: UUID):
        today = _today()
        near_date = today + timedelta(days=EXPIRY_NEAR_DAYS)
        totals = await self.session.execute(
            select(
                func.count(func.distinct(InventoryBalance.product_id)).filter(
                    InventoryBalance.quantity > 0
                ),
                func.coalesce(func.sum(InventoryBalance.quantity), 0),
            ).where(InventoryBalance.tenant_id == tenant_id)
        )
        products, units = totals.one()
        expiry = await self.session.execute(
            select(
                func.count(func.distinct(Batch.id)).filter(
                    and_(InventoryBalance.quantity > 0, Batch.expiry_date < today)
                ),
                func.count(func.distinct(Batch.id)).filter(
                    and_(
                        InventoryBalance.quantity > 0,
                        Batch.expiry_date >= today,
                        Batch.expiry_date <= near_date,
                    )
                ),
            )
            .join(
                Batch,
                and_(
                    Batch.tenant_id == InventoryBalance.tenant_id,
                    Batch.product_id == InventoryBalance.product_id,
                    Batch.id == InventoryBalance.batch_id,
                ),
            )
            .where(InventoryBalance.tenant_id == tenant_id)
        )
        expired, near_expiry = expiry.one()
        warehouse_count = int(
            await self.session.scalar(
                select(func.count(Warehouse.id)).where(
                    Warehouse.tenant_id == tenant_id,
                    Warehouse.status == WarehouseStatus.ACTIVE.value,
                )
            )
            or 0
        )
        return (
            int(products or 0),
            int(units or 0),
            int(near_expiry or 0),
            int(expired or 0),
            warehouse_count,
        )

    async def list_movements(
        self,
        tenant_id: UUID,
        *,
        page: int,
        page_size: int,
        product_id: UUID | None = None,
        batch_id: UUID | None = None,
        location_id: UUID | None = None,
        movement_type: MovementType | None = None,
    ) -> MovementPageResult:
        self._validate_pagination(page, page_size)
        statement = select(StockMovement).where(StockMovement.tenant_id == tenant_id)
        if product_id is not None:
            statement = statement.where(StockMovement.product_id == product_id)
        if batch_id is not None:
            statement = statement.where(StockMovement.batch_id == batch_id)
        if location_id is not None:
            statement = statement.where(
                or_(
                    StockMovement.source_location_id == location_id,
                    StockMovement.destination_location_id == location_id,
                )
            )
        if movement_type is not None:
            statement = statement.where(StockMovement.movement_type == movement_type.value)
        total = int(
            await self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        result = await self.session.execute(
            statement.order_by(StockMovement.occurred_at.desc(), StockMovement.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return MovementPageResult(list(result.scalars().all()), page, page_size, total)

    async def receive_stock(
        self, tenant_id: UUID, data: StockReceiptCreate
    ) -> InventoryOperationResult:
        warehouse, location, product = await self._validate_stock_context(
            tenant_id, data.warehouse_id, data.location_id, data.product_id
        )
        if product.status != ProductStatus.ACTIVE.value:
            raise InventoryConflict("Stock can only be received for an active product.")
        if data.batch_id is not None:
            batch = await self._get_batch(tenant_id, data.batch_id, data.product_id)
            if data.supplier_id is not None and batch.supplier_id not in (None, data.supplier_id):
                raise InventoryConflict("The receipt supplier does not match the existing batch.")
        else:
            batch = await self.create_batch(
                tenant_id,
                BatchCreate(
                    product_id=data.product_id,
                    batch_number=data.batch_number or "",
                    manufacture_date=data.manufacture_date,
                    expiry_date=data.expiry_date,  # type: ignore[arg-type]
                    supplier_id=data.supplier_id,
                    received_date=data.received_date or _today(),
                ),
            )
        if batch.status != BatchStatus.ACTIVE.value:
            raise InventoryConflict("Stock cannot be received for a blocked batch.")
        if batch.quality_status == BatchQualityStatus.REJECTED.value:
            raise InventoryConflict("Stock cannot be received for a rejected batch.")
        if batch.expiry_date < _today():
            raise InventoryConflict("Expired batches cannot receive available stock.")
        # Booked in at zero available. Availability is never decided here:
        # the gates decide it, and the recompute below applies them. The
        # expression that used to sit in this argument was the only place
        # the rule existed, which is why releasing a batch never moved it.
        await self._increment_balance(
            tenant_id, location.id, product.id, batch.id, data.quantity, available_quantity=0
        )
        movement = self._movement(
            tenant_id,
            product.id,
            batch.id,
            quantity=data.quantity,
            movement_type=MovementType.RECEIPT,
            destination_location_id=location.id,
            reference=data.reference,
        )
        self.session.add(movement)
        await self.session.flush()
        await self.availability.recompute_batch(tenant_id, batch.id)
        await self._record(tenant_id, AuditActionCode.INVENTORY_RECEIVED, movement.id)
        if self.notifications is not None:
            await self.notifications.emit(
                tenant_id=tenant_id,
                event_type="quality.batch_received_quarantine",
                aggregate_type="batch",
                aggregate_id=batch.id,
                deduplication_key=f"batch:received:{movement.id}",
                notification_type="quality.batch_received_quarantine",
                title="Batch received into quarantine",
                message=f"Lot {batch.batch_number} was received and awaits quality review.",
                severity=NotificationSeverity.WARNING,
                required_permission="quality.read",
                entity_type="batch",
                entity_id=batch.id,
            )
        return InventoryOperationResult(
            [await self.get_inventory_item(tenant_id, location.id, product.id, batch.id)],
            [movement],
        )

    async def adjust_stock(
        self, tenant_id: UUID, data: StockAdjustmentCreate
    ) -> InventoryOperationResult:
        location = await self.get_location(tenant_id, data.location_id)
        product = await self._get_product(tenant_id, data.product_id)
        batch = await self._get_batch(tenant_id, data.batch_id, data.product_id)
        self._ensure_location_active(location)
        if product.status != ProductStatus.ACTIVE.value:
            raise InventoryConflict("Stock adjustments require an active product.")
        if batch.status != BatchStatus.ACTIVE.value:
            raise InventoryConflict("Stock adjustments require an active batch.")
        movement_type = (
            MovementType.ADJUSTMENT_IN
            if data.direction == AdjustmentDirection.IN
            else MovementType.ADJUSTMENT_OUT
        )
        if data.direction == AdjustmentDirection.IN:
            await self._increment_balance(
                tenant_id,
                location.id,
                product.id,
                batch.id,
                data.quantity,
                available_quantity=(
                    data.quantity
                    if batch.quality_status == BatchQualityStatus.RELEASED.value
                    else 0
                ),
            )
        else:
            await self._decrement_balance(
                tenant_id, location.id, product.id, batch.id, data.quantity
            )
        movement = self._movement(
            tenant_id,
            product.id,
            batch.id,
            quantity=data.quantity,
            movement_type=movement_type,
            source_location_id=location.id if data.direction == AdjustmentDirection.OUT else None,
            destination_location_id=location.id
            if data.direction == AdjustmentDirection.IN
            else None,
            reference=data.reference,
            reason=data.reason,
        )
        self.session.add(movement)
        await self.session.flush()
        await self._record(tenant_id, AuditActionCode.INVENTORY_ADJUSTED, movement.id)
        return InventoryOperationResult(
            [await self.get_inventory_item(tenant_id, location.id, product.id, batch.id)],
            [movement],
        )

    async def put_away_queue(
        self,
        tenant_id: UUID,
        *,
        warehouse_id: UUID | None = None,
    ) -> PutAwayQueueResult:
        """Everything standing where it cannot be sold from.

        That is the warehouse's whole working list: goods land on the dock
        or in a quarantine bay, and until somebody moves them to a pick face
        that suits them they are stock the depot owns and cannot sell. The
        suitable destinations come back with each line so the screen can
        rank them without re-implementing the gate.
        """
        locations = list(
            (
                await self.session.scalars(
                    select(StockLocation)
                    .where(
                        StockLocation.tenant_id == tenant_id,
                        StockLocation.status == LocationStatus.ACTIVE.value,
                        *(
                            [StockLocation.warehouse_id == warehouse_id]
                            if warehouse_id is not None
                            else []
                        ),
                    )
                    .order_by(StockLocation.location_code)
                )
            ).all()
        )

        waiting_from = [
            location.id for location in locations if location.location_type not in PICKABLE_PURPOSES
        ]
        if not waiting_from:
            return PutAwayQueueResult(items=[], locations=locations)

        rows = (
            await self.session.execute(
                select(InventoryBalance, Batch, Product, StockLocation)
                .join(
                    Batch,
                    and_(
                        Batch.tenant_id == InventoryBalance.tenant_id,
                        Batch.id == InventoryBalance.batch_id,
                    ),
                )
                .join(
                    Product,
                    and_(
                        Product.tenant_id == InventoryBalance.tenant_id,
                        Product.id == InventoryBalance.product_id,
                    ),
                )
                .join(
                    StockLocation,
                    and_(
                        StockLocation.tenant_id == InventoryBalance.tenant_id,
                        StockLocation.id == InventoryBalance.location_id,
                    ),
                )
                .where(
                    InventoryBalance.tenant_id == tenant_id,
                    InventoryBalance.quantity > 0,
                    InventoryBalance.location_id.in_(waiting_from),
                )
                .order_by(Batch.expiry_date, StockLocation.location_code)
            )
        ).all()

        # One verdict per storage class, not per line: a depot moving forty
        # cartons of the same ambient product asks the same question forty
        # times otherwise.
        suitable_by_class: dict[str, tuple[UUID, ...]] = {}

        def destinations(storage_class: str) -> tuple[UUID, ...]:
            if storage_class not in suitable_by_class:
                suitable_by_class[storage_class] = tuple(
                    location.id
                    for location in locations
                    if not location_failures(
                        LocationConditions(
                            purpose=location.location_type,
                            status=location.status,
                            temperature_class=location.temperature_class,
                            secure=location.secure,
                        ),
                        storage_class,
                    )
                )
            return suitable_by_class[storage_class]

        return PutAwayQueueResult(
            items=[
                PutAwayCandidateRecord(
                    balance=balance,
                    batch=batch,
                    product=product,
                    location=location,
                    suitable_location_ids=destinations(product.storage_class),
                )
                for balance, batch, product, location in rows
            ],
            locations=locations,
        )

    async def put_away(
        self,
        tenant_id: UUID,
        batch_id: UUID,
        from_location_id: UUID,
        to_location_id: UUID,
        quantity: int,
    ) -> InventoryOperationResult:
        """Gate three: move stock from where it landed to where it belongs.

        This is a transfer with a name. Receiving drops goods on the dock or
        in quarantine; put-away is the deliberate act of placing them on a
        pick face that suits them, and it is the step that finally lets the
        gates open. Naming it separately means the movement log can answer
        "when did this become sellable, and who made it so".
        """
        batch = await self.session.scalar(
            select(Batch).where(Batch.tenant_id == tenant_id, Batch.id == batch_id)
        )
        if batch is None:
            raise InventoryNotFound
        source = await self.get_location(tenant_id, from_location_id)
        destination = await self.get_location(tenant_id, to_location_id)
        self._ensure_location_active(destination)
        if source.id == destination.id:
            raise InventoryConflict("Put-away needs a different destination.")

        await self._decrement_balance(tenant_id, source.id, batch.product_id, batch.id, quantity)
        # Gate three opens here, for this quantity only: put-away is the
        # act that makes stock sellable, so the arriving boxes are admitted
        # if the destination suits them and held at zero if it does not.
        await self._increment_balance(
            tenant_id,
            destination.id,
            batch.product_id,
            batch.id,
            quantity,
            available_quantity=await self.availability.admit(
                tenant_id, batch.id, destination.id, quantity
            ),
        )
        # Two half-movements, as every transfer here is recorded: the
        # movement log reads as a ledger, so each row touches one location.
        outgoing = self._movement(
            tenant_id,
            batch.product_id,
            batch.id,
            quantity=quantity,
            movement_type=MovementType.TRANSFER_OUT,
            source_location_id=source.id,
            reference="put-away",
        )
        incoming = self._movement(
            tenant_id,
            batch.product_id,
            batch.id,
            quantity=quantity,
            movement_type=MovementType.TRANSFER_IN,
            destination_location_id=destination.id,
            reference="put-away",
        )
        self.session.add_all([outgoing, incoming])
        await self.session.flush()
        await self.availability.recompute_batch(tenant_id, batch.id)
        await self._record(tenant_id, AuditActionCode.INVENTORY_TRANSFERRED, incoming.id)
        return InventoryOperationResult(
            [await self.get_inventory_item(tenant_id, destination.id, batch.product_id, batch.id)],
            [outgoing, incoming],
        )

    async def transfer_stock(
        self, tenant_id: UUID, data: StockTransferCreate
    ) -> InventoryOperationResult:
        source = await self.get_location(tenant_id, data.source_location_id)
        destination = await self.get_location(tenant_id, data.destination_location_id)
        product = await self._get_product(tenant_id, data.product_id)
        batch = await self._get_batch(tenant_id, data.batch_id, data.product_id)
        self._ensure_location_active(source)
        self._ensure_location_active(destination)
        if product.status != ProductStatus.ACTIVE.value or batch.status != BatchStatus.ACTIVE.value:
            raise InventoryConflict("Transfers require active products and batches.")
        await self._ensure_balance_row(tenant_id, source.id, product.id, batch.id)
        await self._ensure_balance_row(tenant_id, destination.id, product.id, batch.id)
        rows = await self.session.execute(
            select(InventoryBalance)
            .where(
                InventoryBalance.tenant_id == tenant_id,
                InventoryBalance.product_id == product.id,
                InventoryBalance.batch_id == batch.id,
                InventoryBalance.location_id.in_([source.id, destination.id]),
            )
            .order_by(InventoryBalance.location_id)
            .with_for_update()
        )
        balances = {row.location_id: row for row in rows.scalars().all()}
        source_balance = balances[source.id]
        destination_balance = balances[destination.id]
        if source_balance.quantity < data.quantity:
            raise InventoryConflict("Insufficient stock for this transfer.")
        transferred_available = min(source_balance.available_quantity, data.quantity)
        source_balance.quantity -= data.quantity
        source_balance.available_quantity -= transferred_available
        destination_balance.quantity += data.quantity
        destination_balance.available_quantity += transferred_available
        group_id = uuid4()
        outgoing = self._movement(
            tenant_id,
            product.id,
            batch.id,
            quantity=data.quantity,
            movement_type=MovementType.TRANSFER_OUT,
            source_location_id=source.id,
            movement_group_id=group_id,
            reference=data.reference,
        )
        incoming = self._movement(
            tenant_id,
            product.id,
            batch.id,
            quantity=data.quantity,
            movement_type=MovementType.TRANSFER_IN,
            destination_location_id=destination.id,
            movement_group_id=group_id,
            reference=data.reference,
        )
        self.session.add_all([outgoing, incoming])
        await self.session.flush()
        # A transfer carried availability across with the boxes, whatever
        # the destination was: sellable stock moved into quarantine stayed
        # sellable, and cold-chain stock moved into a dry aisle raised
        # nothing. Put-away already re-runs the gate; a transfer is the same
        # physical act by another name.
        await self.availability.recompute_batch(tenant_id, batch.id)
        await self._record(tenant_id, AuditActionCode.INVENTORY_TRANSFERRED, group_id)
        return InventoryOperationResult(
            [
                await self.get_inventory_item(tenant_id, source.id, product.id, batch.id),
                await self.get_inventory_item(tenant_id, destination.id, product.id, batch.id),
            ],
            [outgoing, incoming],
        )

    async def _validate_stock_context(
        self, tenant_id: UUID, warehouse_id: UUID, location_id: UUID, product_id: UUID
    ) -> tuple[Warehouse, StockLocation, Product]:
        warehouse = await self._get_warehouse(tenant_id, warehouse_id)
        location = await self.get_location(tenant_id, location_id)
        product = await self._get_product(tenant_id, product_id)
        if location.warehouse_id != warehouse.id:
            raise InventoryNotFound
        if warehouse.status != WarehouseStatus.ACTIVE.value:
            raise InventoryConflict("Stock operations require an active warehouse.")
        self._ensure_location_active(location)
        return warehouse, location, product

    async def _get_warehouse(self, tenant_id: UUID, warehouse_id: UUID) -> Warehouse:
        warehouse = await self.session.scalar(
            select(Warehouse).where(Warehouse.tenant_id == tenant_id, Warehouse.id == warehouse_id)
        )
        if warehouse is None:
            raise InventoryNotFound
        return warehouse

    async def _get_product(self, tenant_id: UUID, product_id: UUID) -> Product:
        product = await self.session.scalar(
            select(Product).where(Product.tenant_id == tenant_id, Product.id == product_id)
        )
        if product is None:
            raise InventoryNotFound
        return product

    async def _get_supplier(self, tenant_id: UUID, supplier_id: UUID) -> Supplier:
        supplier = await self.session.scalar(
            select(Supplier).where(Supplier.tenant_id == tenant_id, Supplier.id == supplier_id)
        )
        if supplier is None:
            raise InventoryNotFound
        return supplier

    async def _get_batch(self, tenant_id: UUID, batch_id: UUID, product_id: UUID) -> Batch:
        batch = await self.session.scalar(
            select(Batch).where(
                Batch.tenant_id == tenant_id, Batch.id == batch_id, Batch.product_id == product_id
            )
        )
        if batch is None:
            raise InventoryNotFound
        return batch

    @staticmethod
    def _ensure_location_active(location: StockLocation) -> None:
        if location.status != LocationStatus.ACTIVE.value:
            raise InventoryConflict("Stock operations require an active location.")

    async def _increment_balance(
        self,
        tenant_id: UUID,
        location_id: UUID,
        product_id: UUID,
        batch_id: UUID,
        quantity: int,
        *,
        available_quantity: int = 0,
    ) -> None:
        statement = (
            insert(InventoryBalance)
            .values(
                tenant_id=tenant_id,
                location_id=location_id,
                product_id=product_id,
                batch_id=batch_id,
                quantity=quantity,
                available_quantity=available_quantity,
            )
            .on_conflict_do_update(
                index_elements=["tenant_id", "location_id", "product_id", "batch_id"],
                set_={
                    "quantity": InventoryBalance.quantity + quantity,
                    "available_quantity": InventoryBalance.available_quantity + available_quantity,
                    "updated_at": func.now(),
                },
            )
        )
        await self.session.execute(statement)

    async def _ensure_balance_row(
        self, tenant_id: UUID, location_id: UUID, product_id: UUID, batch_id: UUID
    ) -> None:
        statement = (
            insert(InventoryBalance)
            .values(
                tenant_id=tenant_id,
                location_id=location_id,
                product_id=product_id,
                batch_id=batch_id,
                quantity=0,
                available_quantity=0,
            )
            .on_conflict_do_nothing(
                index_elements=["tenant_id", "location_id", "product_id", "batch_id"]
            )
        )
        await self.session.execute(statement)

    async def _decrement_balance(
        self, tenant_id: UUID, location_id: UUID, product_id: UUID, batch_id: UUID, quantity: int
    ) -> None:
        result = await self.session.execute(
            update(InventoryBalance)
            .where(
                InventoryBalance.tenant_id == tenant_id,
                InventoryBalance.location_id == location_id,
                InventoryBalance.product_id == product_id,
                InventoryBalance.batch_id == batch_id,
                InventoryBalance.quantity >= quantity,
            )
            .values(
                quantity=InventoryBalance.quantity - quantity,
                available_quantity=func.greatest(InventoryBalance.available_quantity - quantity, 0),
                updated_at=func.now(),
            )
        )
        if result.rowcount != 1:
            raise InventoryConflict("Insufficient stock for this operation.")

    def _movement(
        self,
        tenant_id: UUID,
        product_id: UUID,
        batch_id: UUID,
        *,
        quantity: int,
        movement_type: MovementType,
        source_location_id: UUID | None = None,
        destination_location_id: UUID | None = None,
        movement_group_id: UUID | None = None,
        reference: str | None = None,
        reason: str | None = None,
    ) -> StockMovement:
        if self.actor_user_id is None:
            raise InventoryConflict("An authenticated actor is required for stock operations.")
        return StockMovement(
            tenant_id=tenant_id,
            product_id=product_id,
            batch_id=batch_id,
            source_location_id=source_location_id,
            destination_location_id=destination_location_id,
            quantity=quantity,
            movement_type=movement_type.value,
            movement_group_id=movement_group_id,
            reference=reference,
            reason=reason,
            actor_user_id=self.actor_user_id,
            occurred_at=utc_now(),
        )

    def _inventory_query(self, tenant_id: UUID):
        return (
            select(InventoryBalance, StockLocation, Warehouse, Product, Batch)
            .join(
                StockLocation,
                and_(
                    StockLocation.tenant_id == InventoryBalance.tenant_id,
                    StockLocation.id == InventoryBalance.location_id,
                ),
            )
            .join(
                Warehouse,
                and_(
                    Warehouse.tenant_id == StockLocation.tenant_id,
                    Warehouse.id == StockLocation.warehouse_id,
                ),
            )
            .join(
                Product,
                and_(
                    Product.tenant_id == InventoryBalance.tenant_id,
                    Product.id == InventoryBalance.product_id,
                ),
            )
            .join(
                Batch,
                and_(
                    Batch.tenant_id == InventoryBalance.tenant_id,
                    Batch.product_id == InventoryBalance.product_id,
                    Batch.id == InventoryBalance.batch_id,
                ),
            )
            .where(InventoryBalance.tenant_id == tenant_id)
        )

    async def _record(
        self, tenant_id: UUID, action_code: AuditActionCode, target_id: UUID
    ) -> AuditEvent | None:
        if self.actor_user_id is None or not self.request_id:
            return None
        return await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=action_code,
            target_type=action_code.value.split(".")[0],
            target_id=target_id,
            request_id=self.request_id,
        )

    @staticmethod
    def _validate_pagination(page: int, page_size: int) -> None:
        if page < 1 or page_size < 1 or page_size > PAGE_SIZE_MAX:
            raise ValueError("Invalid pagination parameters.")


def _today() -> date:
    return datetime.now(UTC).date()


def _expiry_filter(column, bucket: ExpiryBucket, today: date):
    if bucket == ExpiryBucket.EXPIRED:
        return column < today
    if bucket == ExpiryBucket.WITHIN_30_DAYS:
        return and_(column >= today, column <= today + timedelta(days=30))
    if bucket == ExpiryBucket.WITHIN_60_DAYS:
        return and_(column > today + timedelta(days=30), column <= today + timedelta(days=60))
    if bucket == ExpiryBucket.WITHIN_90_DAYS:
        return and_(column > today + timedelta(days=60), column <= today + timedelta(days=90))
    return column > today + timedelta(days=90)


def _inventory_status_filter(status: InventoryStatus, today: date):
    if status == InventoryStatus.OUT_OF_STOCK:
        return InventoryBalance.available_quantity == 0
    if status == InventoryStatus.EXPIRED:
        return and_(InventoryBalance.quantity > 0, Batch.expiry_date < today)
    if status == InventoryStatus.NEAR_EXPIRY:
        return and_(
            InventoryBalance.quantity > 0,
            Batch.expiry_date >= today,
            Batch.expiry_date <= today + timedelta(days=EXPIRY_NEAR_DAYS),
        )
    return and_(
        InventoryBalance.available_quantity > 0,
        Batch.status == BatchStatus.ACTIVE.value,
        Batch.expiry_date > today + timedelta(days=EXPIRY_NEAR_DAYS),
    )
