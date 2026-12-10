/**
 * What the owner's dashboard is actually able to say.
 *
 * Every figure here comes from the intelligence overview or the action
 * summary. Nothing is estimated and nothing is filled in: a dashboard that
 * invents a revenue figure is worse than an empty one, because the owner
 * will act on it.
 */

export type Overview = {
  currency: string;
  rangeStart: string;
  rangeEnd: string;

  /** Orders confirmed in the range, and what they were worth. */
  confirmedOrders: number;
  confirmedValue: number;
  fulfilledValue: number;
  averageOrderValue: number;

  /** The three gates, in units. The gap between the first two is the point. */
  physicalUnits: number;
  sellableUnits: number;
  reservedUnits: number;
  quarantinedUnits: number;
  rejectedUnits: number;

  outstandingReceivables: number;
  overdueReceivables: number;

  orderingPharmacies: number;
  activePharmacies: number;

  quarantinedBatches: number;
  underReviewBatches: number;
  releasedBatches: number;
};

type ApiOverview = {
  currency_code: string;
  date_range: { start: string; end: string };
  orders: Record<string, number>;
  commercial: Record<string, string | number>;
  customers: Record<string, number>;
  inventory: Record<string, number>;
  quality: Record<string, number>;
  finance: {
    outstanding_receivables: string | number;
    overdue_receivables: string | number;
  };
};

function num(value: string | number | null | undefined): number {
  if (value === null || value === undefined) return 0;
  const parsed = typeof value === 'number' ? value : Number.parseFloat(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

export function toOverview(raw: ApiOverview): Overview {
  return {
    currency: raw.currency_code,
    rangeStart: raw.date_range.start,
    rangeEnd: raw.date_range.end,
    confirmedOrders: raw.orders.confirmed ?? 0,
    confirmedValue: num(raw.commercial.confirmed_order_value),
    fulfilledValue: num(raw.commercial.fulfilled_value),
    averageOrderValue: num(raw.commercial.average_order_value),
    physicalUnits: raw.inventory.physical_units ?? 0,
    sellableUnits: raw.inventory.sellable_units ?? 0,
    reservedUnits: raw.inventory.reserved_units ?? 0,
    quarantinedUnits: raw.inventory.quarantined_units ?? 0,
    rejectedUnits: raw.inventory.rejected_units ?? 0,
    outstandingReceivables: num(raw.finance.outstanding_receivables),
    overdueReceivables: num(raw.finance.overdue_receivables),
    orderingPharmacies: raw.customers.ordering_pharmacies ?? 0,
    activePharmacies: raw.customers.active_pharmacies ?? 0,
    quarantinedBatches: raw.quality.quarantined ?? 0,
    underReviewBatches: raw.quality.under_review ?? 0,
    releasedBatches: raw.quality.released ?? 0,
  };
}

export type ProductRow = {
  id: string;
  code: string;
  name: string;
  ordered: number;
  fulfilled: number;
  value: number;
  pharmacies: number;
};

type ApiProduct = {
  product_id: string;
  product_code: string;
  product_name: string;
  quantity_ordered: number;
  quantity_fulfilled: number;
  confirmed_order_value: string | number;
  ordering_pharmacies: number;
};

export function toProductRow(raw: ApiProduct): ProductRow {
  return {
    id: raw.product_id,
    code: raw.product_code,
    name: raw.product_name,
    ordered: raw.quantity_ordered,
    fulfilled: raw.quantity_fulfilled,
    value: num(raw.confirmed_order_value),
    pharmacies: raw.ordering_pharmacies,
  };
}

/**
 * The share of stock on hand that can actually be sold.
 *
 * The owner's single most useful number, and the one the three gates are
 * for: units in the building are not units for sale, and the difference is
 * capital standing still.
 */
export function sellableShare(overview: Overview): number {
  return overview.physicalUnits > 0 ? overview.sellableUnits / overview.physicalUnits : 0;
}

/** Units on hand that no order can touch, whatever the reason. */
export function heldUnits(overview: Overview): number {
  return Math.max(0, overview.physicalUnits - overview.sellableUnits);
}
