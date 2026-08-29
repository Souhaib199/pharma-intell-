"""Read-only pharmacy-private intelligence over authoritative operational tables."""

from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal
from uuid import UUID

from sqlalchemy import and_, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.pharmacy_intelligence.schemas import (
    IntelligenceRead,
    OverviewRead,
    PaymentMixRead,
    ProductSalesRead,
    ReorderSuggestionRead,
    SalesAnalyticsRead,
    SalesTrendRead,
    StockAnalyticsRead,
    StockProductRead,
)
from app.domains.pharmacy_inventory.models import (
    PharmacyInventoryBalance,
    PharmacyInventoryBatch,
    PharmacyInventorySettings,
    PharmacyProduct,
    PharmacyReorderPolicy,
    PharmacyStockCount,
    PharmacyStockMovement,
    PharmacyStockMovementType,
    StockCountStatus,
)
from app.domains.pharmacy_pos.models import (
    RetailReturn,
    RetailReturnLine,
    RetailReturnStatus,
    RetailSale,
    RetailSaleLine,
    RetailSalePayment,
    RetailSaleStatus,
)

CENT = Decimal("0.01")


class PharmacyIntelligenceValidation(Exception):
    pass


def _money(value: Decimal | None) -> Decimal:
    return Decimal(value or 0).quantize(CENT, rounding=ROUND_HALF_UP)


def _bounds(from_date: date, to_date: date) -> tuple[datetime, datetime]:
    if to_date < from_date or (to_date - from_date).days > 366:
        raise PharmacyIntelligenceValidation("The date range must be valid and at most one year.")
    return datetime.combine(from_date, time.min, tzinfo=UTC), datetime.combine(
        to_date + timedelta(days=1), time.min, tzinfo=UTC
    )


class PharmacyIntelligenceService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _sale_filter(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        from_dt: datetime,
        to_dt: datetime,
        source: str,
    ):
        conditions = [
            RetailSale.tenant_id == tenant_id,
            RetailSale.pharmacy_id == pharmacy_id,
            RetailSale.status.in_(
                [RetailSaleStatus.COMPLETED.value, RetailSaleStatus.VOIDED.value]
            ),
            RetailSale.created_at >= from_dt,
            RetailSale.created_at < to_dt,
        ]
        if source != "all":
            conditions.append(RetailSale.source == source)
        return conditions

    async def sales(
        self,
        tenant_id: UUID,
        pharmacy_id: UUID,
        from_date: date,
        to_date: date,
        source: Literal["all", "walk_in", "marketplace"] = "all",
    ) -> SalesAnalyticsRead:
        from_dt, to_dt = _bounds(from_date, to_date)
        filters = self._sale_filter(tenant_id, pharmacy_id, from_dt, to_dt, source)
        status_rows = await self.session.execute(
            select(
                RetailSale.status,
                func.count(RetailSale.id),
                func.coalesce(func.sum(RetailSale.total), 0),
            )
            .where(*filters)
            .group_by(RetailSale.status)
        )
        totals = {row[0]: (int(row[1]), _money(row[2])) for row in status_rows.all()}
        completed_value = totals.get(RetailSaleStatus.COMPLETED.value, (0, Decimal("0")))[1]
        voids = totals.get(RetailSaleStatus.VOIDED.value, (0, Decimal("0")))[1]
        line_filters = [
            RetailSaleLine.tenant_id == tenant_id,
            RetailSaleLine.pharmacy_id == pharmacy_id,
            RetailSale.created_at >= from_dt,
            RetailSale.created_at < to_dt,
            RetailSale.status == RetailSaleStatus.COMPLETED.value,
        ]
        if source != "all":
            line_filters.append(RetailSale.source == source)
        cost_row = await self.session.execute(
            select(
                func.coalesce(
                    func.sum(
                        case(
                            (
                                RetailSaleLine.cost_complete.is_(True),
                                RetailSaleLine.cost_total_snapshot,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (RetailSaleLine.cost_complete.is_(True), RetailSaleLine.line_total),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(func.sum(RetailSaleLine.line_total), 0),
            )
            .join(RetailSale, RetailSale.id == RetailSaleLine.sale_id)
            .where(*line_filters)
        )
        cogs_value, covered_revenue, line_revenue = cost_row.one()
        return_filters = [
            RetailReturn.tenant_id == tenant_id,
            RetailReturn.pharmacy_id == pharmacy_id,
            RetailReturn.created_at >= from_dt,
            RetailReturn.created_at < to_dt,
            RetailReturn.status != RetailReturnStatus.REJECTED.value,
        ]
        if source != "all":
            return_filters.append(RetailSale.source == source)
        return_value = await self.session.scalar(
            select(func.coalesce(func.sum(RetailReturnLine.refund_amount), 0))
            .join(RetailReturn, RetailReturn.id == RetailReturnLine.return_id)
            .join(RetailSale, RetailSale.id == RetailReturn.sale_id)
            .where(*return_filters)
        )
        return_cost_row = await self.session.execute(
            select(
                func.coalesce(
                    func.sum(
                        case(
                            (
                                RetailReturnLine.cost_complete.is_(True),
                                RetailReturnLine.cost_total_snapshot,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.bool_and(RetailReturnLine.cost_complete),
            )
            .join(RetailReturn, RetailReturn.id == RetailReturnLine.return_id)
            .join(RetailSale, RetailSale.id == RetailReturn.sale_id)
            .where(*return_filters)
        )
        return_cost, returns_cost_complete = return_cost_row.one()
        returns = _money(return_value)
        net_sales = _money(completed_value - returns)
        costs_complete = Decimal(covered_revenue or 0) == Decimal(line_revenue or 0) and (
            not return_value or bool(returns_cost_complete)
        )
        cogs = (
            _money(Decimal(cogs_value or 0) - Decimal(return_cost or 0)) if costs_complete else None
        )
        gross_profit = _money(net_sales - cogs) if cogs is not None else None
        coverage = (
            Decimal("0")
            if not line_revenue
            else (Decimal(covered_revenue or 0) * Decimal("100") / Decimal(line_revenue)).quantize(
                CENT, rounding=ROUND_HALF_UP
            )
        )
        payments = await self.session.execute(
            select(RetailSalePayment.method, func.coalesce(func.sum(RetailSalePayment.amount), 0))
            .join(RetailSale, RetailSale.id == RetailSalePayment.sale_id)
            .where(
                RetailSale.tenant_id == tenant_id,
                RetailSale.pharmacy_id == pharmacy_id,
                RetailSale.status == RetailSaleStatus.COMPLETED.value,
                RetailSale.created_at >= from_dt,
                RetailSale.created_at < to_dt,
                *([RetailSale.source == source] if source != "all" else []),
            )
            .group_by(RetailSalePayment.method)
        )
        trend = await self.session.execute(
            select(
                func.date(RetailSale.created_at),
                func.sum(RetailSaleLine.quantity),
                func.sum(RetailSaleLine.line_total),
            )
            .join(RetailSaleLine, RetailSaleLine.sale_id == RetailSale.id)
            .where(*line_filters)
            .group_by(func.date(RetailSale.created_at))
            .order_by(func.date(RetailSale.created_at))
        )
        best = await self.session.execute(
            select(
                RetailSaleLine.pharmacy_product_id,
                RetailSaleLine.product_name_snapshot,
                func.sum(RetailSaleLine.quantity),
                func.sum(RetailSaleLine.line_total),
                func.sum(
                    case(
                        (
                            RetailSaleLine.cost_complete.is_(True),
                            RetailSaleLine.cost_total_snapshot,
                        ),
                        else_=0,
                    )
                ),
                func.bool_and(RetailSaleLine.cost_complete),
            )
            .join(RetailSale, RetailSale.id == RetailSaleLine.sale_id)
            .where(*line_filters)
            .group_by(RetailSaleLine.pharmacy_product_id, RetailSaleLine.product_name_snapshot)
            .order_by(func.sum(RetailSaleLine.quantity).desc())
            .limit(20)
        )
        return SalesAnalyticsRead(
            from_date=from_date,
            to_date=to_date,
            source=source,
            completed_sales=totals.get(RetailSaleStatus.COMPLETED.value, (0, Decimal("0")))[0],
            gross_sales=_money(completed_value + voids),
            voids=voids,
            returns=returns,
            net_sales=net_sales,
            cogs=cogs,
            gross_profit=gross_profit,
            gross_margin_percent=(
                (gross_profit * Decimal("100") / net_sales).quantize(CENT, rounding=ROUND_HALF_UP)
                if gross_profit is not None and net_sales
                else None
            ),
            cost_coverage_percent=coverage,
            payment_mix=[
                PaymentMixRead(method=row[0], amount=_money(row[1])) for row in payments.all()
            ],
            trend=[
                SalesTrendRead(day=row[0], quantity=int(row[1] or 0), revenue=_money(row[2]))
                for row in trend.all()
            ],
            best_sellers=[
                ProductSalesRead(
                    product_id=row[0],
                    product_name=row[1],
                    quantity=int(row[2] or 0),
                    revenue=_money(row[3]),
                    cogs=_money(row[4]) if row[5] else None,
                    cost_complete=bool(row[5]),
                )
                for row in best.all()
            ],
        )

    async def stock(self, tenant_id: UUID, pharmacy_id: UUID) -> StockAnalyticsRead:
        settings = await self.session.scalar(
            select(PharmacyInventorySettings).where(
                PharmacyInventorySettings.tenant_id == tenant_id,
                PharmacyInventorySettings.pharmacy_id == pharmacy_id,
            )
        )
        warning_days = settings.expiry_warning_days if settings else 30
        today = date.today()
        warning = today + timedelta(days=warning_days)
        rows = await self.session.execute(
            select(
                PharmacyProduct.id,
                PharmacyProduct.name,
                PharmacyProduct.catalog_product_id,
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    PharmacyInventoryBatch.expiry_date >= today,
                                    PharmacyInventoryBatch.disposed_at.is_(None),
                                ),
                                PharmacyInventoryBalance.quantity,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    PharmacyInventoryBatch.expiry_date < today,
                                    PharmacyInventoryBatch.disposed_at.is_(None),
                                ),
                                PharmacyInventoryBalance.quantity,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    PharmacyInventoryBatch.expiry_date >= today,
                                    PharmacyInventoryBatch.unit_cost.is_not(None),
                                ),
                                PharmacyInventoryBalance.quantity
                                * PharmacyInventoryBatch.unit_cost,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                and_(
                                    PharmacyInventoryBatch.expiry_date < today,
                                    PharmacyInventoryBatch.unit_cost.is_not(None),
                                ),
                                PharmacyInventoryBalance.quantity
                                * PharmacyInventoryBatch.unit_cost,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                PharmacyInventoryBatch.unit_cost.is_(None),
                                PharmacyInventoryBalance.quantity,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.max(
                    case(
                        (
                            and_(
                                PharmacyInventoryBatch.expiry_date >= today,
                                PharmacyInventoryBatch.expiry_date <= warning,
                            ),
                            1,
                        ),
                        else_=0,
                    )
                ),
                PharmacyReorderPolicy.reorder_point,
                PharmacyReorderPolicy.target_stock,
            )
            .join(
                PharmacyInventoryBalance,
                PharmacyInventoryBalance.pharmacy_product_id == PharmacyProduct.id,
            )
            .join(
                PharmacyInventoryBatch,
                PharmacyInventoryBatch.id == PharmacyInventoryBalance.batch_id,
            )
            .outerjoin(
                PharmacyReorderPolicy,
                and_(
                    PharmacyReorderPolicy.pharmacy_product_id == PharmacyProduct.id,
                    PharmacyReorderPolicy.tenant_id == tenant_id,
                    PharmacyReorderPolicy.pharmacy_id == pharmacy_id,
                ),
            )
            .where(
                PharmacyProduct.tenant_id == tenant_id,
                PharmacyProduct.pharmacy_id == pharmacy_id,
                PharmacyProduct.active.is_(True),
                PharmacyInventoryBalance.tenant_id == tenant_id,
                PharmacyInventoryBalance.pharmacy_id == pharmacy_id,
            )
            .group_by(
                PharmacyProduct.id,
                PharmacyProduct.name,
                PharmacyReorderPolicy.reorder_point,
                PharmacyReorderPolicy.target_stock,
            )
            .order_by(PharmacyProduct.name)
        )
        lookback_start = datetime.combine(today - timedelta(days=30), time.min, tzinfo=UTC)
        last_sales = await self.session.execute(
            select(
                RetailSaleLine.pharmacy_product_id,
                func.max(RetailSale.created_at),
                func.sum(
                    case(
                        (RetailSale.created_at >= lookback_start, RetailSaleLine.quantity),
                        else_=0,
                    )
                ),
            )
            .join(RetailSale, RetailSale.id == RetailSaleLine.sale_id)
            .where(
                RetailSale.tenant_id == tenant_id,
                RetailSale.pharmacy_id == pharmacy_id,
                RetailSale.status == RetailSaleStatus.COMPLETED.value,
            )
            .group_by(RetailSaleLine.pharmacy_product_id)
        )
        sales_by_product = {row[0]: (row[1], int(row[2] or 0)) for row in last_sales.all()}
        last_receipts = await self.session.execute(
            select(
                PharmacyStockMovement.pharmacy_product_id,
                func.max(PharmacyStockMovement.occurred_at),
            )
            .where(
                PharmacyStockMovement.tenant_id == tenant_id,
                PharmacyStockMovement.pharmacy_id == pharmacy_id,
                PharmacyStockMovement.direction == "in",
                PharmacyStockMovement.movement_type.in_(
                    [
                        PharmacyStockMovementType.RECEIPT.value,
                        PharmacyStockMovementType.OPENING_BALANCE.value,
                        PharmacyStockMovementType.DELIVERY_IMPORT.value,
                    ]
                ),
            )
            .group_by(PharmacyStockMovement.pharmacy_product_id)
        )
        received_by_product = {row[0]: row[1] for row in last_receipts.all()}
        slow_days = settings.slow_moving_days if settings else 30
        dead_days = settings.dead_stock_days if settings else 90
        data = []
        near = low = out = 0
        for row in rows.all():
            usable, expired = int(row[3] or 0), int(row[4] or 0)
            if row[8]:
                near += 1
            if row[9] is not None and usable <= int(row[9]):
                low += 1
            if usable == 0:
                out += 1
            last_sold_at, sold_units = sales_by_product.get(row[0], (None, 0))
            last_received_at = received_by_product.get(row[0])
            receipt_age = (datetime.now(UTC) - last_received_at).days if last_received_at else 0
            sale_age = (datetime.now(UTC) - last_sold_at).days if last_sold_at else receipt_age
            average_daily_sales = Decimal(sold_units) / Decimal(30)
            data.append(
                StockProductRead(
                    product_id=row[0],
                    product_name=row[1],
                    usable_quantity=usable,
                    catalog_product_id=row[2],
                    expired_quantity=expired,
                    known_stock_value=_money(row[5]),
                    expired_cost_exposure=_money(row[6]),
                    unknown_cost_units=int(row[7] or 0),
                    reorder_point=row[9],
                    target_stock=row[10],
                    last_sold_at=last_sold_at,
                    last_received_at=last_received_at,
                    units_sold_lookback=sold_units,
                    average_daily_sales=average_daily_sales.quantize(CENT),
                    estimated_days_cover=(
                        (Decimal(usable) / average_daily_sales).quantize(CENT)
                        if average_daily_sales
                        else None
                    ),
                    slow_moving=usable > 0 and receipt_age >= slow_days and sale_age >= slow_days,
                    dead_stock=usable > 0 and receipt_age >= dead_days and sale_age >= dead_days,
                )
            )
        loss_rows = await self.session.execute(
            select(
                PharmacyStockMovement.movement_type,
                func.coalesce(
                    func.sum(
                        case(
                            (
                                PharmacyInventoryBatch.unit_cost.is_not(None),
                                PharmacyStockMovement.quantity * PharmacyInventoryBatch.unit_cost,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                PharmacyInventoryBatch.unit_cost.is_(None),
                                PharmacyStockMovement.quantity,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ),
            )
            .join(
                PharmacyInventoryBatch,
                and_(
                    PharmacyInventoryBatch.tenant_id == PharmacyStockMovement.tenant_id,
                    PharmacyInventoryBatch.pharmacy_id == PharmacyStockMovement.pharmacy_id,
                    PharmacyInventoryBatch.pharmacy_product_id
                    == PharmacyStockMovement.pharmacy_product_id,
                    PharmacyInventoryBatch.id == PharmacyStockMovement.batch_id,
                ),
            )
            .where(
                PharmacyStockMovement.tenant_id == tenant_id,
                PharmacyStockMovement.pharmacy_id == pharmacy_id,
                PharmacyStockMovement.direction == "out",
                PharmacyStockMovement.movement_type.in_(
                    [
                        PharmacyStockMovementType.EXPIRED.value,
                        PharmacyStockMovementType.DAMAGED.value,
                    ]
                ),
            )
            .group_by(PharmacyStockMovement.movement_type)
        )
        losses = {row[0]: (_money(row[1]), int(row[2] or 0)) for row in loss_rows.all()}
        expiry_value, expiry_unknown = losses.get(
            PharmacyStockMovementType.EXPIRED.value, (Decimal("0.00"), 0)
        )
        damaged_value, damaged_unknown = losses.get(
            PharmacyStockMovementType.DAMAGED.value, (Decimal("0.00"), 0)
        )
        return StockAnalyticsRead(
            usable_stock_value=_money(sum(item.known_stock_value for item in data)),
            expired_cost_exposure=_money(sum(item.expired_cost_exposure for item in data)),
            expiry_loss=None if expiry_unknown else expiry_value,
            damaged_loss=None if damaged_unknown else damaged_value,
            unknown_cost_units=sum(item.unknown_cost_units for item in data),
            near_expiry_products=near,
            low_stock_products=low,
            out_of_stock_products=out,
            products=data,
        )

    async def reorder(self, tenant_id: UUID, pharmacy_id: UUID) -> list[ReorderSuggestionRead]:
        stock = await self.stock(tenant_id, pharmacy_id)
        settings = await self.session.scalar(
            select(PharmacyInventorySettings).where(
                PharmacyInventorySettings.tenant_id == tenant_id,
                PharmacyInventorySettings.pharmacy_id == pharmacy_id,
            )
        )
        lookback = 30
        replenishment = settings.replenishment_days if settings else 14
        start = datetime.combine(date.today() - timedelta(days=lookback), time.min, tzinfo=UTC)
        quantities = await self.session.execute(
            select(RetailSaleLine.pharmacy_product_id, func.sum(RetailSaleLine.quantity))
            .join(RetailSale, RetailSale.id == RetailSaleLine.sale_id)
            .where(
                RetailSale.tenant_id == tenant_id,
                RetailSale.pharmacy_id == pharmacy_id,
                RetailSale.status == RetailSaleStatus.COMPLETED.value,
                RetailSale.created_at >= start,
            )
            .group_by(RetailSaleLine.pharmacy_product_id)
        )
        velocity = {row[0]: Decimal(row[1] or 0) / Decimal(lookback) for row in quantities.all()}
        result = []
        for item in stock.products:
            if item.reorder_point is None or item.target_stock is None:
                continue
            daily = velocity.get(item.product_id, Decimal("0"))
            expected = int((daily * replenishment).to_integral_value(rounding=ROUND_HALF_UP))
            suggested = max(
                item.target_stock - item.usable_quantity, expected - item.usable_quantity, 0
            )
            if item.usable_quantity > item.reorder_point and suggested == 0:
                continue
            cover = (
                (Decimal(item.usable_quantity) / daily).quantize(CENT, rounding=ROUND_HALF_UP)
                if daily
                else None
            )
            reason = (
                f"Current stock: {item.usable_quantity}; reorder point: {item.reorder_point}; "
                f"target: {item.target_stock}; suggested: {suggested}."
            )
            if daily:
                reason += (
                    f" Average daily sales: {daily.quantize(CENT)}; estimated cover: {cover} days."
                )
            else:
                reason += " No recent sales."
            result.append(
                ReorderSuggestionRead(
                    product_id=item.product_id,
                    product_name=item.product_name,
                    current_stock=item.usable_quantity,
                    reorder_point=item.reorder_point,
                    target_stock=item.target_stock,
                    average_daily_sales=daily.quantize(CENT),
                    estimated_days_cover=cover,
                    suggested_quantity=suggested,
                    reason=reason,
                    can_add_to_distributor_cart=item.catalog_product_id is not None,
                )
            )
        return result

    async def overview(self, tenant_id: UUID, pharmacy_id: UUID) -> OverviewRead:
        today = date.today()
        sales = await self.sales(tenant_id, pharmacy_id, today, today)
        stock = await self.stock(tenant_id, pharmacy_id)
        open_counts = await self.session.scalar(
            select(func.count(PharmacyStockCount.id)).where(
                PharmacyStockCount.tenant_id == tenant_id,
                PharmacyStockCount.pharmacy_id == pharmacy_id,
                PharmacyStockCount.status != StockCountStatus.COMPLETED.value,
                PharmacyStockCount.status != StockCountStatus.CANCELLED.value,
            )
        )
        return OverviewRead(
            today_sales=sales.completed_sales,
            today_revenue=sales.net_sales,
            gross_profit=sales.gross_profit,
            usable_stock_value=stock.usable_stock_value,
            low_stock_products=stock.low_stock_products,
            out_of_stock_products=stock.out_of_stock_products,
            near_expiry_products=stock.near_expiry_products,
            open_stock_count_discrepancies=int(open_counts or 0),
        )

    async def intelligence(
        self, tenant_id: UUID, pharmacy_id: UUID, from_date: date, to_date: date
    ) -> IntelligenceRead:
        return IntelligenceRead(
            overview=await self.overview(tenant_id, pharmacy_id),
            sales=await self.sales(tenant_id, pharmacy_id, from_date, to_date),
            stock=await self.stock(tenant_id, pharmacy_id),
            reorder=await self.reorder(tenant_id, pharmacy_id),
        )
