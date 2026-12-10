/**
 * Pricing answers, as the server computes them.
 *
 * The regulated ceilings of décret exécutif 98-44, the handling criteria and
 * the near-expiry floor are policy, not presentation. They had a second
 * implementation in TypeScript, which is one implementation too many for a
 * rule that decides what the depot may legally charge.
 */

export type MarginQuote = {
  purchasePrice: number;
  sellingPrice: number;
  appliedRate: number;
  requestedRate: number;
  ceilingRate: number | null;
  cappedByRegulation: boolean;
  reducedForDormancy: boolean;
  grossProfit: number;
  marginOnSale: number;
};

export type BasisComparison = {
  cost: number;
  sale: number;
  difference: number;
};

export type Rung = {
  daysRemaining: number;
  steps: number;
  ladderRate: number;
  discountRate: number;
  price: number;
  marginKept: number;
  floored: boolean;
  sellable: boolean;
};

type ApiMarginQuote = {
  purchase_price: string | number;
  selling_price: string | number;
  applied_rate: string | number;
  requested_rate: string | number;
  ceiling_rate: string | number | null;
  capped_by_regulation: boolean;
  reduced_for_dormancy: boolean;
  gross_profit: string | number;
  margin_on_sale: string | number;
};

type ApiComparison = {
  purchase_price: string | number;
  cost_markup: string | number;
  sale_margin: string | number;
  difference: string | number;
};

type ApiRung = {
  days_remaining: number;
  steps: number;
  ladder_rate: string | number;
  discount_rate: string | number;
  price: string | number;
  margin_kept: string | number;
  floored: boolean;
  sellable: boolean;
};

export type ApiExpiryQuote = { today: ApiRung; ladder: ApiRung[] };

/**
 * Decimals cross the wire as strings so they do not lose precision on the
 * way. Money is rounded by the server; this only parses.
 */
function num(value: string | number | null | undefined): number {
  if (value === null || value === undefined) return 0;
  const parsed = typeof value === 'number' ? value : Number.parseFloat(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

export function toMarginQuote(raw: ApiMarginQuote): MarginQuote {
  return {
    purchasePrice: num(raw.purchase_price),
    sellingPrice: num(raw.selling_price),
    appliedRate: num(raw.applied_rate),
    requestedRate: num(raw.requested_rate),
    ceilingRate: raw.ceiling_rate === null ? null : num(raw.ceiling_rate),
    cappedByRegulation: raw.capped_by_regulation,
    reducedForDormancy: raw.reduced_for_dormancy,
    grossProfit: num(raw.gross_profit),
    marginOnSale: num(raw.margin_on_sale),
  };
}

export function toComparison(raw: ApiComparison): BasisComparison {
  return {
    cost: num(raw.cost_markup),
    sale: num(raw.sale_margin),
    difference: num(raw.difference),
  };
}

export function toRung(raw: ApiRung): Rung {
  return {
    daysRemaining: raw.days_remaining,
    steps: raw.steps,
    ladderRate: num(raw.ladder_rate),
    discountRate: num(raw.discount_rate),
    price: num(raw.price),
    marginKept: num(raw.margin_kept),
    floored: raw.floored,
    sellable: raw.sellable,
  };
}

/** The expiry endpoint takes a date; the screen thinks in days remaining. */
export function dateInDays(days: number): string {
  const when = new Date();
  when.setDate(when.getDate() + days);
  return when.toISOString().slice(0, 10);
}
