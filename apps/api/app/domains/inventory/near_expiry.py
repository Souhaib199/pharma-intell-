"""Which short-dated lots will not sell in time, and what could still be done.

The expiry ladder in pricing/expiry.py answers "what price today". It does
not answer the question that comes first: does this lot need a discount at
all? A lot with ninety days left in a depot that ships its whole quantity
in a fortnight is fine at full price, and discounting it gives margin away.
A lot with ninety days left that sells two boxes a month is in trouble long
before the ladder's first step.

For each released lot on a pick face that is inside the review window:

    sellable_days = days_to_expiry - pharmacy_shelf_days
    forecast      = what this depot ships of the product in that time,
                    after the lots that expire earlier have taken their share
    at_risk       = on_hand - reserved - forecast

and if anything is at risk, the options in the order the Build Plan gives
them, each with its numbers: move it to a depot that sells more, send it
back to the supplier, offer it to the pharmacies that already buy it,
discount it, or provision for the loss. A person picks. Nothing here moves
stock, changes a price or writes anything off.

Two departures from the Build Plan's sketch, both on purpose:

* Demand is shared out first-expiry-first among lots of the same product in
  the same depot. Taken lot by lot, two lots of one product would each count
  the same month of sales as theirs, and the second would look safe when it
  is the one that will expire on the shelf.
* The discount option shows the existing ladder's price for today, with the
  floor it already applies. "The smallest discount that clears the risk"
  needs to know how much more a lower price sells, which nothing here
  measures. The rule rejecting a discount below a regulated price is not
  applied either: which products are price-regulated is an open question
  (Build Plan Part 8), and the check will not invent the answer.

Every figure that a person has to choose (shelf time, look-back, review
window) is a setting with no default. Until all three are set, the check
reports that it is not configured and raises nothing.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.actions.service import ActionService
from app.domains.actions.triggers import ActionTrigger
from app.domains.audit.actions import AuditActionCode
from app.domains.catalog.models import Product
from app.domains.inventory.gates import PICKABLE_PURPOSES
from app.domains.inventory.models import (
    Batch,
    BatchQualityStatus,
    BatchStatus,
    InventoryBalance,
    MovementType,
    StockLocation,
    StockMovement,
    Warehouse,
    WarehouseStatus,
)
from app.domains.orders.models import (
    InventoryReservation,
    OrderStatus,
    ProductPrice,
    ReservationStatus,
    SalesOrder,
    SalesOrderLine,
)
from app.domains.pharmacies.models import Pharmacy
from app.domains.pricing.expiry import quote
from app.domains.purchasing.models import PurchaseOrderLine, PurchaseReceiptLine
from app.domains.tenants.models import Tenant
from app.services.audit import AuditService

DINAR = Decimal("0.01")
#: How many customers to name per lot. The rest are a query away; an Action
#: that lists forty pharmacies is not read.
TARGETS_SHOWN = 5
NOT_ORDERS = (OrderStatus.DRAFT.value, OrderStatus.CANCELLED.value)
SETTING_NAMES = ("near_expiry_review_days", "pharmacy_shelf_days", "demand_lookback_days")


class NearExpiryNotFound(Exception):
    pass


@dataclass(frozen=True, slots=True)
class NearExpirySettings:
    near_expiry_review_days: int | None
    pharmacy_shelf_days: int | None
    demand_lookback_days: int | None

    @property
    def missing(self) -> list[str]:
        return [name for name in SETTING_NAMES if getattr(self, name) is None]


@dataclass(frozen=True, slots=True)
class TransferOption:
    warehouse_id: UUID
    warehouse_code: str
    quantity: int
    #: What that depot ships of the product per day over the look-back.
    demand_per_day: Decimal
    #: How much more it could sell before the pharmacy deadline than it holds.
    room: int


@dataclass(frozen=True, slots=True)
class TargetCustomer:
    pharmacy_id: UUID
    name: str
    #: Units of this product ordered over the look-back.
    quantity_ordered: int


@dataclass(frozen=True, slots=True)
class DiscountOption:
    list_price: Decimal
    unit_cost: Decimal
    discount_rate: Decimal
    price: Decimal
    floored: bool


@dataclass(slots=True)
class NearExpiryEvaluation:
    batch_id: UUID
    batch_number: str
    product_id: UUID
    product_name: str
    warehouse_id: UUID
    warehouse_code: str
    expiry_date: date
    days_to_expiry: int
    pharmacy_shelf_days: int
    sellable_days: int
    demand_per_day: Decimal
    #: What the depot would ship before the deadline if it had only this product.
    demand_before_deadline: int
    #: Of that, what lots expiring sooner will take first.
    claimed_by_earlier_lots: int
    forecast: int
    on_hand: int
    reserved: int
    at_risk: int
    transfers: list[TransferOption] = field(default_factory=list)
    after_transfers: int = 0
    supplier_id: UUID | None = None
    targets: list[TargetCustomer] = field(default_factory=list)
    discount: DiscountOption | None = None
    discount_unavailable: str | None = None
    unit_cost: Decimal | None = None
    provision_units: int = 0
    provision_value: Decimal | None = None


@dataclass(slots=True)
class NearExpiryReport:
    evaluated_on: date
    settings: NearExpirySettings
    currency_code: str
    #: Only lots with something at risk. A lot that will sell is not news.
    items: list[NearExpiryEvaluation]

    @property
    def configured(self) -> bool:
        return not self.settings.missing


def _settings(tenant: Tenant) -> NearExpirySettings:
    return NearExpirySettings(
        near_expiry_review_days=tenant.near_expiry_review_days,
        pharmacy_shelf_days=tenant.pharmacy_shelf_days,
        demand_lookback_days=tenant.demand_lookback_days,
    )


async def evaluate(session: AsyncSession, tenant_id: UUID, today: date) -> NearExpiryReport:
    tenant = await session.scalar(select(Tenant).where(Tenant.id == tenant_id))
    if tenant is None:
        raise NearExpiryNotFound
    settings = _settings(tenant)
    report = NearExpiryReport(
        evaluated_on=today,
        settings=settings,
        currency_code=tenant.default_currency_code,
        items=[],
    )
    if settings.missing:
        return report
    review_days = settings.near_expiry_review_days
    tenant_shelf = settings.pharmacy_shelf_days
    lookback = settings.demand_lookback_days
    assert review_days is not None and tenant_shelf is not None and lookback is not None

    # Pick faces in active depots: the only stock an order can be served from.
    location_rows = (
        await session.execute(
            select(StockLocation.id, Warehouse.id, Warehouse.warehouse_code)
            .join(
                Warehouse,
                (Warehouse.tenant_id == StockLocation.tenant_id)
                & (Warehouse.id == StockLocation.warehouse_id),
            )
            .where(
                StockLocation.tenant_id == tenant_id,
                StockLocation.location_type.in_(PICKABLE_PURPOSES),
                Warehouse.status == WarehouseStatus.ACTIVE.value,
            )
        )
    ).all()
    depot_of = {location_id: warehouse_id for location_id, warehouse_id, _ in location_rows}
    depot_code = {warehouse_id: code for _, warehouse_id, code in location_rows}
    if not depot_of:
        return report

    # Released, active lots on a pick face, per depot.
    balance_rows = (
        await session.execute(
            select(InventoryBalance.location_id, InventoryBalance.quantity, Batch)
            .join(
                Batch,
                (Batch.tenant_id == InventoryBalance.tenant_id)
                & (Batch.id == InventoryBalance.batch_id),
            )
            .where(
                InventoryBalance.tenant_id == tenant_id,
                InventoryBalance.location_id.in_(depot_of),
                InventoryBalance.quantity > 0,
                Batch.status == BatchStatus.ACTIVE.value,
                Batch.quality_status == BatchQualityStatus.RELEASED.value,
                Batch.expiry_date >= today,
            )
        )
    ).all()
    on_hand: dict[tuple[UUID, UUID], int] = defaultdict(int)
    batches: dict[UUID, Batch] = {}
    for location_id, quantity, batch in balance_rows:
        on_hand[(depot_of[location_id], batch.id)] += quantity
        batches[batch.id] = batch

    horizon = today + timedelta(days=review_days)
    products = {batch.product_id for batch in batches.values() if batch.expiry_date < horizon}
    if not products:
        return report

    reservation_rows = (
        await session.execute(
            select(
                InventoryReservation.location_id,
                InventoryReservation.batch_id,
                func.sum(InventoryReservation.quantity),
            )
            .where(
                InventoryReservation.tenant_id == tenant_id,
                InventoryReservation.status == ReservationStatus.ACTIVE.value,
                InventoryReservation.product_id.in_(products),
            )
            .group_by(InventoryReservation.location_id, InventoryReservation.batch_id)
        )
    ).all()
    reserved: dict[tuple[UUID, UUID], int] = defaultdict(int)
    for location_id, batch_id, quantity in reservation_rows:
        if location_id in depot_of:
            reserved[(depot_of[location_id], batch_id)] += int(quantity)

    since = datetime.combine(today - timedelta(days=lookback), time.min, tzinfo=UTC)
    shipped_rows = (
        await session.execute(
            select(
                StockMovement.source_location_id,
                StockMovement.product_id,
                func.sum(func.abs(StockMovement.quantity)),
            )
            .where(
                StockMovement.tenant_id == tenant_id,
                StockMovement.movement_type == MovementType.ORDER_FULFILLMENT.value,
                StockMovement.product_id.in_(products),
                StockMovement.occurred_at >= since,
            )
            .group_by(StockMovement.source_location_id, StockMovement.product_id)
        )
    ).all()
    shipped: dict[tuple[UUID, UUID], int] = defaultdict(int)
    for location_id, product_id, quantity in shipped_rows:
        if location_id in depot_of:
            shipped[(depot_of[location_id], product_id)] += int(quantity)

    product_rows = (
        await session.execute(
            select(Product).where(Product.tenant_id == tenant_id, Product.id.in_(products))
        )
    ).scalars()
    product_by_id = {product.id: product for product in product_rows}

    # Unreserved stock per depot and product, every released lot: what a
    # receiving depot already has to sell before a transferred lot.
    free_stock: dict[tuple[UUID, UUID], int] = defaultdict(int)
    for (warehouse_id, batch_id), quantity in on_hand.items():
        batch = batches[batch_id]
        if batch.product_id in products:
            free = max(quantity - reserved.get((warehouse_id, batch_id), 0), 0)
            free_stock[(warehouse_id, batch.product_id)] += free

    prices = await _list_prices(session, tenant_id, products, tenant.default_currency_code, today)
    costs = await _unit_costs(session, tenant_id, [b.id for b in batches.values()])
    targets = await _targets(session, tenant_id, products, since)

    # First expiry first within each depot and product, so demand is claimed
    # by the lot that will actually be picked.
    by_depot_product: dict[tuple[UUID, UUID], list[UUID]] = defaultdict(list)
    for warehouse_id, batch_id in on_hand:
        batch = batches[batch_id]
        if batch.product_id in products:
            by_depot_product[(warehouse_id, batch.product_id)].append(batch_id)

    room_taken: dict[tuple[UUID, UUID], int] = defaultdict(int)
    evaluations: list[NearExpiryEvaluation] = []
    for (warehouse_id, product_id), batch_ids in sorted(
        by_depot_product.items(), key=lambda item: (str(item[0][0]), str(item[0][1]))
    ):
        product = product_by_id[product_id]
        shelf = (
            product.pharmacy_shelf_days if product.pharmacy_shelf_days is not None else tenant_shelf
        )
        total_shipped = shipped.get((warehouse_id, product_id), 0)
        claimed = 0
        for batch_id in sorted(batch_ids, key=lambda b: (batches[b].expiry_date, str(b))):
            batch = batches[batch_id]
            days_left = (batch.expiry_date - today).days
            sellable = max(days_left - shelf, 0)
            before_deadline = total_shipped * sellable // lookback
            held = on_hand[(warehouse_id, batch_id)]
            held_reserved = reserved.get((warehouse_id, batch_id), 0)
            free = max(held - held_reserved, 0)
            forecast = min(free, max(before_deadline - claimed, 0))
            claimed_before = min(claimed, before_deadline)
            claimed += forecast
            at_risk = free - forecast
            if batch.expiry_date >= horizon or at_risk <= 0:
                continue
            evaluation = NearExpiryEvaluation(
                batch_id=batch_id,
                batch_number=batch.batch_number,
                product_id=product_id,
                product_name=product.commercial_name,
                warehouse_id=warehouse_id,
                warehouse_code=depot_code[warehouse_id],
                expiry_date=batch.expiry_date,
                days_to_expiry=days_left,
                pharmacy_shelf_days=shelf,
                sellable_days=sellable,
                demand_per_day=(Decimal(total_shipped) / lookback).quantize(DINAR),
                demand_before_deadline=before_deadline,
                claimed_by_earlier_lots=claimed_before,
                forecast=forecast,
                on_hand=held,
                reserved=held_reserved,
                at_risk=at_risk,
                supplier_id=batch.supplier_id,
                targets=targets.get(product_id, []),
                unit_cost=costs.get(batch_id),
            )
            _propose_transfers(
                evaluation,
                depot_code=depot_code,
                shipped=shipped,
                free_stock=free_stock,
                room_taken=room_taken,
                lookback=lookback,
            )
            _propose_discount(evaluation, prices.get(product_id), today)
            evaluation.provision_units = evaluation.after_transfers
            if evaluation.unit_cost is not None:
                evaluation.provision_value = (
                    evaluation.unit_cost * evaluation.provision_units
                ).quantize(DINAR)
            evaluations.append(evaluation)

    report.items = sorted(evaluations, key=lambda item: (item.expiry_date, -item.at_risk))
    return report


def _propose_transfers(
    evaluation: NearExpiryEvaluation,
    *,
    depot_code: dict[UUID, str],
    shipped: dict[tuple[UUID, UUID], int],
    free_stock: dict[tuple[UUID, UUID], int],
    room_taken: dict[tuple[UUID, UUID], int],
    lookback: int,
) -> None:
    """Depots that would sell more of this before the deadline than they hold.

    Room taken by one lot is not offered again to the next, so two lots are
    not both sent to fill the same gap. Transit time is not subtracted: the
    platform does not record it.
    """
    options: list[tuple[int, UUID]] = []
    for warehouse_id in depot_code:
        if warehouse_id == evaluation.warehouse_id:
            continue
        key = (warehouse_id, evaluation.product_id)
        sold = shipped.get(key, 0)
        if sold <= 0:
            continue
        room = sold * evaluation.sellable_days // lookback - free_stock.get(key, 0)
        room -= room_taken[key]
        if room > 0:
            options.append((room, warehouse_id))
    remaining = evaluation.at_risk
    for room, warehouse_id in sorted(options, key=lambda item: (-item[0], str(item[1]))):
        if remaining <= 0:
            break
        quantity = min(room, remaining)
        key = (warehouse_id, evaluation.product_id)
        room_taken[key] += quantity
        remaining -= quantity
        evaluation.transfers.append(
            TransferOption(
                warehouse_id=warehouse_id,
                warehouse_code=depot_code[warehouse_id],
                quantity=quantity,
                demand_per_day=(Decimal(shipped[key]) / lookback).quantize(DINAR),
                room=room,
            )
        )
    evaluation.after_transfers = remaining


def _propose_discount(
    evaluation: NearExpiryEvaluation, list_price: Decimal | None, today: date
) -> None:
    if list_price is None and evaluation.unit_cost is None:
        evaluation.discount_unavailable = "no_price_no_cost"
        return
    if list_price is None:
        evaluation.discount_unavailable = "no_price"
        return
    if evaluation.unit_cost is None:
        evaluation.discount_unavailable = "no_cost"
        return
    result = quote(
        list_price=list_price,
        purchase_price=evaluation.unit_cost,
        expiry_date=evaluation.expiry_date,
        today=today,
    )
    evaluation.discount = DiscountOption(
        list_price=result.list_price,
        unit_cost=result.purchase_price,
        discount_rate=result.discount_rate,
        price=result.price,
        floored=result.floored,
    )


async def _list_prices(
    session: AsyncSession, tenant_id: UUID, products: set[UUID], currency: str, today: date
) -> dict[UUID, Decimal]:
    rows = (
        await session.execute(
            select(ProductPrice)
            .where(
                ProductPrice.tenant_id == tenant_id,
                ProductPrice.product_id.in_(products),
                ProductPrice.currency_code == currency,
                ProductPrice.active.is_(True),
                ProductPrice.effective_from <= today,
                (ProductPrice.effective_to.is_(None)) | (ProductPrice.effective_to >= today),
            )
            .order_by(ProductPrice.effective_from.desc(), ProductPrice.id.desc())
        )
    ).scalars()
    prices: dict[UUID, Decimal] = {}
    for price in rows:
        prices.setdefault(price.product_id, price.unit_price)
    return prices


async def _unit_costs(
    session: AsyncSession, tenant_id: UUID, batch_ids: list[UUID]
) -> dict[UUID, Decimal]:
    """What the house paid for each lot, from the purchase order it came in on.

    A lot received against more than one order line takes the latest
    receipt's cost. Lots that arrived without a purchase order (opening
    stock, returns) have no cost, and the report says so instead of using
    a list price as one.
    """
    if not batch_ids:
        return {}
    rows = (
        await session.execute(
            select(PurchaseReceiptLine.batch_id, PurchaseOrderLine.unit_cost)
            .join(
                PurchaseOrderLine,
                (PurchaseOrderLine.tenant_id == PurchaseReceiptLine.tenant_id)
                & (PurchaseOrderLine.id == PurchaseReceiptLine.purchase_order_line_id),
            )
            .where(
                PurchaseReceiptLine.tenant_id == tenant_id,
                PurchaseReceiptLine.batch_id.in_(batch_ids),
            )
            .order_by(PurchaseReceiptLine.created_at.desc(), PurchaseReceiptLine.id.desc())
        )
    ).all()
    costs: dict[UUID, Decimal] = {}
    for batch_id, unit_cost in rows:
        costs.setdefault(batch_id, unit_cost)
    return costs


async def _targets(
    session: AsyncSession, tenant_id: UUID, products: set[UUID], since: datetime
) -> dict[UUID, list[TargetCustomer]]:
    rows = (
        await session.execute(
            select(
                SalesOrderLine.product_id,
                Pharmacy.id,
                Pharmacy.legal_name,
                func.sum(SalesOrderLine.requested_quantity).label("ordered"),
            )
            .join(
                SalesOrder,
                (SalesOrder.tenant_id == SalesOrderLine.tenant_id)
                & (SalesOrder.id == SalesOrderLine.order_id),
            )
            .join(
                Pharmacy,
                (Pharmacy.tenant_id == SalesOrder.tenant_id)
                & (Pharmacy.id == SalesOrder.pharmacy_id),
            )
            .where(
                SalesOrderLine.tenant_id == tenant_id,
                SalesOrderLine.product_id.in_(products),
                SalesOrder.status.not_in(NOT_ORDERS),
                SalesOrder.submitted_at >= since,
            )
            .group_by(SalesOrderLine.product_id, Pharmacy.id, Pharmacy.legal_name)
            .order_by(SalesOrderLine.product_id, func.sum(SalesOrderLine.requested_quantity).desc())
        )
    ).all()
    targets: dict[UUID, list[TargetCustomer]] = defaultdict(list)
    for product_id, pharmacy_id, name, ordered in rows:
        if len(targets[product_id]) < TARGETS_SHOWN:
            targets[product_id].append(
                TargetCustomer(pharmacy_id=pharmacy_id, name=name, quantity_ordered=int(ordered))
            )
    return targets


async def raise_near_expiry_actions(
    session: AsyncSession, tenant_id: UUID, actions: ActionService, today: date
) -> int:
    """One Action per lot and depot with stock that will not sell in time.

    Silent when the settings are missing: an Action that says "configure
    this" every night would teach people to ignore the Action Center. The
    read endpoint says it plainly instead.
    """
    report = await evaluate(session, tenant_id, today)
    raised = 0
    for item in report.items:
        title = (
            f"Lot {item.batch_number} ({item.product_name}) à {item.warehouse_code} : "
            f"{item.at_risk} unités risquent d'expirer"
        )
        result = await actions.raise_action(
            tenant_id=tenant_id,
            trigger=ActionTrigger.NEAR_EXPIRY_AT_RISK,
            dedupe_key=f"near-expiry:{item.batch_id}:{item.warehouse_id}",
            title=title[:200],
            description=describe(item, report.currency_code, report.settings),
            source_type="batch",
            source_id=item.batch_id,
        )
        raised += int(result.created)
    return raised


def describe(item: NearExpiryEvaluation, currency: str, settings: NearExpirySettings) -> str:
    """The numbers behind the Action, so whoever opens it can check the call."""
    lines = [
        f"Expire le {item.expiry_date.isoformat()} (dans {item.days_to_expiry} jours). "
        f"Délai de vente en officine : {item.pharmacy_shelf_days} jours, "
        f"il reste donc {item.sellable_days} jours pour le vendre d'ici.",
        f"Demande à {item.warehouse_code} : {item.demand_per_day} par jour "
        f"sur les {settings.demand_lookback_days} derniers jours, soit "
        f"{item.demand_before_deadline} unités avant l'échéance, dont "
        f"{item.claimed_by_earlier_lots} prises par des lots qui expirent avant. "
        f"Prévision pour ce lot : {item.forecast}.",
        f"En stock {item.on_hand}, réservé {item.reserved}, à risque {item.at_risk}.",
    ]
    if item.transfers:
        moves = ", ".join(
            f"{option.quantity} vers {option.warehouse_code} ({option.demand_per_day} par jour)"
            for option in item.transfers
        )
        lines.append(f"1. Transfert : {moves}. Reste {item.after_transfers}.")
    else:
        lines.append("1. Transfert : aucun autre dépôt ne vendrait plus de ce produit à temps.")
    lines.append(
        "2. Retour fournisseur : les conditions de retour ne sont pas enregistrées, "
        "vérifier le contrat."
    )
    if item.targets:
        names = ", ".join(f"{t.name} ({t.quantity_ordered})" for t in item.targets)
        lines.append(f"3. Clients qui l'achètent déjà : {names}.")
    else:
        lines.append(
            f"3. Clients : aucune commande de ce produit sur {settings.demand_lookback_days} jours."
        )
    if item.discount is not None:
        floor_note = ", plancher atteint" if item.discount.floored else ""
        lines.append(
            f"4. Remise (barème d'expiration) : {item.discount.discount_rate * 100:.0f} % → "
            f"{item.discount.price} {currency} au lieu de {item.discount.list_price}"
            f"{floor_note}. La règle des prix réglementés n'est pas appliquée."
        )
    else:
        missing = {
            "no_price": "pas de prix de vente actif",
            "no_cost": "coût d'achat inconnu pour ce lot",
            "no_price_no_cost": "ni prix de vente actif ni coût d'achat",
        }[item.discount_unavailable or "no_price_no_cost"]
        lines.append(f"4. Remise : impossible à chiffrer, {missing}.")
    if item.provision_value is not None:
        lines.append(
            f"5. Provision si rien ne marche : {item.provision_units} unités, "
            f"{item.provision_value} {currency} au coût d'achat."
        )
    else:
        lines.append(
            f"5. Provision si rien ne marche : {item.provision_units} unités, "
            "valeur inconnue (coût d'achat non enregistré)."
        )
    return "\n".join(lines)


class NearExpiryService:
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

    async def report(self, tenant_id: UUID, today: date) -> NearExpiryReport:
        return await evaluate(self.session, tenant_id, today)

    async def settings(self, tenant_id: UUID) -> NearExpirySettings:
        tenant = await self.session.scalar(select(Tenant).where(Tenant.id == tenant_id))
        if tenant is None:
            raise NearExpiryNotFound
        return _settings(tenant)

    async def update_settings(self, tenant_id: UUID, changes: dict) -> NearExpirySettings:
        """Set or clear the tenant's figures. Only the keys sent are touched."""
        tenant = await self.session.scalar(
            select(Tenant).where(Tenant.id == tenant_id).with_for_update()
        )
        if tenant is None:
            raise NearExpiryNotFound
        changed = False
        for name in SETTING_NAMES:
            if name in changes and getattr(tenant, name) != changes[name]:
                setattr(tenant, name, changes[name])
                changed = True
        if changed:
            await self.session.flush()
            await self._record(tenant_id, "tenant", tenant_id)
        return _settings(tenant)

    async def set_product_shelf_days(
        self, tenant_id: UUID, product_id: UUID, value: int | None
    ) -> int | None:
        product = await self.session.scalar(
            select(Product)
            .where(Product.tenant_id == tenant_id, Product.id == product_id)
            .with_for_update()
        )
        if product is None:
            raise NearExpiryNotFound
        if product.pharmacy_shelf_days != value:
            product.pharmacy_shelf_days = value
            await self.session.flush()
            await self._record(tenant_id, "product", product_id)
        return product.pharmacy_shelf_days

    async def _record(self, tenant_id: UUID, target_type: str, target_id: UUID) -> None:
        # Same rule as the rest of inventory: a change made outside a request
        # (a test, a maintenance script) has no request to attribute it to.
        if self.actor_user_id is None or not self.request_id:
            return
        await self.audit.record_event(
            tenant_id=tenant_id,
            actor_user_id=self.actor_user_id,
            action_code=AuditActionCode.INVENTORY_NEAR_EXPIRY_SETTINGS_CHANGED,
            target_type=target_type,
            target_id=target_id,
            request_id=self.request_id,
        )
