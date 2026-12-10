/**
 * Pricing, mirrored from `app/domains/pricing/margin.py` and `expiry.py`.
 *
 * The server is the authority. This exists so the owner can move a slider
 * and watch the price move, which is the only way a margin policy gets
 * understood before it is applied to ten thousand lines.
 */

export type MarginBasis = 'cost_markup' | 'sale_margin';
export type Origin = 'imported' | 'local';

export type MarginBand = { upTo: number | null; ceiling: number };

export type MarginPolicy = {
  basis: MarginBasis;
  importedRate: number;
  localRate: number;
  localRateMax: number;
  criterionRate: number;
  bands: MarginBand[];
  unregulated: string[];
  dormantAfterDays: number;
  dormantMultiplier: number;
};

export const DEFAULT_MARGIN_POLICY: MarginPolicy = {
  basis: 'cost_markup',
  importedRate: 0.1,
  localRate: 0.22,
  localRateMax: 0.3,
  criterionRate: 0.02,
  bands: [
    { upTo: 700, ceiling: 0.2 },
    { upTo: 1100, ceiling: 0.15 },
    { upTo: 1500, ceiling: 0.12 },
    { upTo: null, ceiling: 0.1 },
  ],
  unregulated: ['parapharmacy', 'supplement', 'cosmetic', 'medical_device'],
  dormantAfterDays: 60,
  dormantMultiplier: 0.5,
};

export type MarginInput = {
  purchasePrice: number;
  origin: Origin;
  category: string;
  criteriaMet: number;
  daysDormant: number | null;
};

export type MarginResult = {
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

const round2 = (value: number) => Math.round(value * 100) / 100;

export function priceFrom(cost: number, rate: number, basis: MarginBasis): number {
  if (basis === 'sale_margin') {
    if (rate >= 1) return Number.POSITIVE_INFINITY;
    return round2(cost / (1 - rate));
  }
  return round2(cost * (1 + rate));
}

export function ceilingFor(purchasePrice: number, policy: MarginPolicy): number | null {
  for (const band of policy.bands) {
    if (band.upTo === null || purchasePrice <= band.upTo) return band.ceiling;
  }
  return null;
}

export function computeMargin(
  input: MarginInput,
  policy: MarginPolicy = DEFAULT_MARGIN_POLICY,
): MarginResult {
  const base = input.origin === 'imported' ? policy.importedRate : policy.localRate;

  let rate = base;
  if (input.criteriaMet > 0 && input.origin === 'local') {
    rate = Math.min(base + policy.criterionRate * input.criteriaMet, policy.localRateMax);
  }
  const requested = rate;

  let reduced = false;
  if (
    input.daysDormant !== null &&
    input.daysDormant >= policy.dormantAfterDays &&
    policy.dormantMultiplier < 1
  ) {
    rate = rate * policy.dormantMultiplier;
    reduced = true;
  }

  const regulated = !policy.unregulated.includes(input.category);
  const ceiling = regulated ? ceilingFor(input.purchasePrice, policy) : null;
  let capped = false;
  if (ceiling !== null && rate > ceiling) {
    rate = ceiling;
    capped = true;
  }

  const price = priceFrom(input.purchasePrice, rate, policy.basis);
  const profit = round2(price - input.purchasePrice);
  return {
    purchasePrice: input.purchasePrice,
    sellingPrice: price,
    appliedRate: rate,
    requestedRate: requested,
    ceilingRate: ceiling,
    cappedByRegulation: capped,
    reducedForDormancy: reduced,
    grossProfit: profit,
    marginOnSale: price === 0 ? 0 : profit / price,
  };
}

/** The same line both ways, which is the whole point of the screen. */
export function compareBases(
  input: MarginInput,
  policy: MarginPolicy = DEFAULT_MARGIN_POLICY,
): { cost_markup: number; sale_margin: number; difference: number } {
  const markup = computeMargin(input, { ...policy, basis: 'cost_markup' }).sellingPrice;
  const onSale = computeMargin(input, { ...policy, basis: 'sale_margin' }).sellingPrice;
  return { cost_markup: markup, sale_margin: onSale, difference: round2(onSale - markup) };
}

/* ------------------------------------------------------------- expiry */

export type ExpiryPolicy = {
  windowDays: number;
  stepDays: number;
  stepRate: number;
  maxRate: number;
  floorMarginRate: number;
  allowBelowFloor: boolean;
};

export const DEFAULT_EXPIRY_POLICY: ExpiryPolicy = {
  windowDays: 90,
  stepDays: 14,
  stepRate: 0.15,
  maxRate: 0.6,
  floorMarginRate: 0.02,
  allowBelowFloor: false,
};

export type ExpiryRung = {
  daysRemaining: number;
  steps: number;
  ladderRate: number;
  discountRate: number;
  price: number;
  marginKept: number;
  floored: boolean;
};

export function stepsTaken(daysRemaining: number, policy: ExpiryPolicy): number {
  if (daysRemaining >= policy.windowDays) return 0;
  const inside = policy.windowDays - Math.max(daysRemaining, 0);
  return Math.floor(inside / policy.stepDays);
}

export function expiryRung(
  daysRemaining: number,
  listPrice: number,
  purchasePrice: number,
  policy: ExpiryPolicy = DEFAULT_EXPIRY_POLICY,
): ExpiryRung {
  const steps = stepsTaken(daysRemaining, policy);
  const ladder = Math.min(policy.stepRate * steps, policy.maxRate);
  const floor = round2(purchasePrice * (1 + policy.floorMarginRate));

  let price = round2(listPrice * (1 - ladder));
  let floored = false;
  if (price < floor && !policy.allowBelowFloor) {
    price = Math.min(floor, listPrice);
    floored = true;
  }
  const achieved = listPrice <= 0 ? 0 : (listPrice - price) / listPrice;
  return {
    daysRemaining,
    steps,
    ladderRate: ladder,
    discountRate: Math.max(achieved, 0),
    price,
    marginKept: round2(price - purchasePrice),
    floored,
  };
}

/** Every rung from today to expiry, which is what it takes to approve a policy. */
export function expiryLadder(
  daysRemaining: number,
  listPrice: number,
  purchasePrice: number,
  policy: ExpiryPolicy = DEFAULT_EXPIRY_POLICY,
): ExpiryRung[] {
  const rungs: ExpiryRung[] = [];
  let day = Math.max(Math.min(daysRemaining, policy.windowDays), 0);
  for (;;) {
    rungs.push(expiryRung(day, listPrice, purchasePrice, policy));
    if (day === 0) return rungs;
    day = Math.max(day - policy.stepDays, 0);
  }
}
