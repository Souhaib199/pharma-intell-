/**
 * Stock at risk: lots that will not sell before they expire, and products
 * that have fallen under the level someone set for them.
 *
 * The figures come from the server, which owns the forecast and the
 * discount floor. This file only parses them and orders them for the eye.
 */

export type Transfer = { warehouseCode: string; quantity: number };

export type NearExpiryItem = {
  batchId: string;
  batchNumber: string;
  productName: string;
  warehouseCode: string;
  expiryDate: string;
  daysToExpiry: number;
  onHand: number;
  forecast: number;
  atRisk: number;
  afterTransfers: number;
  transfers: Transfer[];
  targets: string[];
  discountPrice: number | null;
  discountRate: number | null;
  discountFloored: boolean;
  discountUnavailable: string | null;
  provisionValue: number | null;
};

export type NearExpirySettings = {
  reviewDays: number | null;
  shelfDays: number | null;
  lookbackDays: number | null;
  missing: string[];
};

export type NearExpiryReport = {
  configured: boolean;
  evaluatedOn: string;
  currency: string;
  settings: NearExpirySettings;
  items: NearExpiryItem[];
};

export type ReorderRow = {
  id: string;
  productId: string;
  productCode: string;
  productName: string;
  warehouseId: string;
  warehouseCode: string;
  reorderPoint: number;
  reorderQuantity: number | null;
  available: number;
  onOrder: number;
  breached: boolean;
};

type Num = string | number | null | undefined;

export function num(value: Num): number {
  if (value === null || value === undefined) return 0;
  const parsed = typeof value === 'number' ? value : Number.parseFloat(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

function numOrNull(value: Num): number | null {
  return value === null || value === undefined ? null : num(value);
}

type ApiSettings = {
  near_expiry_review_days: number | null;
  pharmacy_shelf_days: number | null;
  demand_lookback_days: number | null;
  missing: string[];
};

export function toSettings(raw: ApiSettings): NearExpirySettings {
  return {
    reviewDays: raw.near_expiry_review_days,
    shelfDays: raw.pharmacy_shelf_days,
    lookbackDays: raw.demand_lookback_days,
    missing: raw.missing,
  };
}

type ApiItem = {
  batch_id: string;
  batch_number: string;
  product_name: string;
  warehouse_code: string;
  expiry_date: string;
  days_to_expiry: number;
  on_hand: number;
  forecast: number;
  at_risk: number;
  after_transfers: number;
  transfers: { warehouse_code: string; quantity: number }[];
  targets: { name: string }[];
  discount: { price: Num; discount_rate: Num; floored: boolean } | null;
  discount_unavailable: string | null;
  provision_value: Num;
};

export type ApiNearExpiryReport = {
  configured: boolean;
  evaluated_on: string;
  currency_code: string;
  settings: ApiSettings;
  items: ApiItem[];
};

export function toNearExpiryReport(raw: ApiNearExpiryReport): NearExpiryReport {
  return {
    configured: raw.configured,
    evaluatedOn: raw.evaluated_on,
    currency: raw.currency_code,
    settings: toSettings(raw.settings),
    // Soonest first, then the biggest exposure: the lot that expires
    // tomorrow matters more than a larger one with a quarter to go.
    items: raw.items
      .map((item) => ({
        batchId: item.batch_id,
        batchNumber: item.batch_number,
        productName: item.product_name,
        warehouseCode: item.warehouse_code,
        expiryDate: item.expiry_date,
        daysToExpiry: item.days_to_expiry,
        onHand: item.on_hand,
        forecast: item.forecast,
        atRisk: item.at_risk,
        afterTransfers: item.after_transfers,
        transfers: item.transfers.map((transfer) => ({
          warehouseCode: transfer.warehouse_code,
          quantity: transfer.quantity,
        })),
        targets: item.targets.map((target) => target.name),
        discountPrice: item.discount ? num(item.discount.price) : null,
        discountRate: item.discount ? num(item.discount.discount_rate) : null,
        discountFloored: item.discount?.floored ?? false,
        discountUnavailable: item.discount_unavailable,
        provisionValue: numOrNull(item.provision_value),
      }))
      .sort((a, b) => a.daysToExpiry - b.daysToExpiry || b.atRisk - a.atRisk),
  };
}

/** What the at-risk stock would cost if none of it moved. */
export function totalProvision(items: readonly NearExpiryItem[]): number | null {
  const known = items.filter((item) => item.provisionValue !== null);
  if (known.length === 0) return null;
  return known.reduce((sum, item) => sum + (item.provisionValue ?? 0), 0);
}

type ApiReorder = {
  id: string;
  product_id: string;
  product_code: string;
  product_name: string;
  warehouse_id: string;
  warehouse_code: string;
  reorder_point: number;
  reorder_quantity: number | null;
  available: number;
  on_order: number;
  breached: boolean;
};

export function toReorderRows(raw: readonly ApiReorder[]): ReorderRow[] {
  return raw
    .map((row) => ({
      id: row.id,
      productId: row.product_id,
      productCode: row.product_code,
      productName: row.product_name,
      warehouseId: row.warehouse_id,
      warehouseCode: row.warehouse_code,
      reorderPoint: row.reorder_point,
      reorderQuantity: row.reorder_quantity,
      available: row.available,
      onOrder: row.on_order,
      breached: row.breached,
    }))
    .sort(
      (a, b) =>
        Number(b.breached) - Number(a.breached) ||
        a.productName.localeCompare(b.productName) ||
        a.warehouseCode.localeCompare(b.warehouseCode),
    );
}

/**
 * A whole number typed into a settings field, or null when left blank.
 *
 * Blank is a real answer here: it means "not decided", and the server keeps
 * the check switched off rather than assuming a figure.
 */
export function parseWholeNumber(text: string): number | null | 'invalid' {
  const trimmed = text.trim();
  if (trimmed === '') return null;
  if (!/^\d+$/.test(trimmed)) return 'invalid';
  return Number.parseInt(trimmed, 10);
}
