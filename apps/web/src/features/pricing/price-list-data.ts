/**
 * The company's pricing rules and the price list that reads them.
 *
 * Rates travel as decimal strings ("0.22") and are typed as percentages
 * ("22"). Every rule starts empty on purpose: nobody has told the company
 * whether its rate is a markup on cost or a margin on the selling price, or
 * what the regulated bands are, so the screen asks rather than assumes.
 */

export type Basis = 'cost_markup' | 'sale_margin';

export type ApiBand = { up_to: string | null; rate: string };

export type ApiPricingPolicy = {
  basis: Basis | null;
  local_rate: string | null;
  imported_rate: string | null;
  bands: ApiBand[];
  missing: string[];
};

export type ApiProductPricing = {
  product_id: string;
  product_code: string;
  product_name: string;
  category: string;
  origin: 'local' | 'imported' | null;
  regulated: boolean;
  cost: string | null;
  cost_source: 'purchase' | 'typed' | null;
  typed_cost: string | null;
  currency_code: string;
  price: { id: string; unit_price: string; effective_from: string } | null;
  suggested_price: string | null;
  no_suggestion_because: 'basis' | 'origin' | 'rate' | 'cost' | null;
  ceiling_rate: string | null;
  ceiling_price: string | null;
  over_ceiling: boolean;
};

export type BandDraft = { upTo: string; rate: string };

export type PolicyDraft = {
  basis: Basis | '';
  localRate: string;
  importedRate: string;
  bands: BandDraft[];
};

const PERCENT = /^\d{1,2}(\.\d{1,2})?$/;
const AMOUNT = /^\d{1,16}(\.\d{1,2})?$/;

/** "0.2200" to "22"; null to "". */
export function rateToPercent(rate: string | null): string {
  if (rate === null || rate === '') return '';
  const scaled = Math.round(Number(rate) * 10000) / 100;
  return Number.isFinite(scaled) ? String(scaled) : '';
}

/** "22" to "0.22"; "" to null. Below 100% with at most two decimals. */
export function percentToRate(text: string): string | null {
  const value = text.trim().replace(',', '.');
  if (value === '') return null;
  if (!PERCENT.test(value)) throw new Error('rate');
  return (Math.round(Number(value) * 100) / 10000).toFixed(4);
}

export function percentInvalid(text: string): boolean {
  const value = text.trim().replace(',', '.');
  return value !== '' && !PERCENT.test(value);
}

export function amountInvalid(text: string): boolean {
  const value = text.trim().replace(',', '.');
  return value !== '' && !AMOUNT.test(value);
}

export function amount(text: string): string | null {
  const value = text.trim().replace(',', '.');
  return value === '' ? null : value;
}

export function policyDraft(policy: ApiPricingPolicy): PolicyDraft {
  return {
    basis: policy.basis ?? '',
    localRate: rateToPercent(policy.local_rate),
    importedRate: rateToPercent(policy.imported_rate),
    bands: policy.bands.map((band) => ({
      upTo: band.up_to === null ? '' : String(Number(band.up_to)),
      rate: rateToPercent(band.rate),
    })),
  };
}

/** What is wrong with the bands, as a key, or null when they can be saved. */
export function bandsProblem(bands: BandDraft[]): string | null {
  let previous: number | null = null;
  for (const [index, band] of bands.entries()) {
    const last = index === bands.length - 1;
    if (band.rate.trim() === '' || percentInvalid(band.rate)) return 'band_rate';
    if (band.upTo.trim() === '') {
      if (!last) return 'band_open';
      continue;
    }
    if (amountInvalid(band.upTo) || Number(amount(band.upTo)) <= 0) return 'band_amount';
    const upTo = Number(amount(band.upTo));
    if (previous !== null && upTo <= previous) return 'band_order';
    previous = upTo;
  }
  return null;
}

export function draftProblem(draft: PolicyDraft): string | null {
  if (percentInvalid(draft.localRate) || percentInvalid(draft.importedRate)) return 'rate_wrong';
  return bandsProblem(draft.bands);
}

export function policyBody(draft: PolicyDraft) {
  return {
    basis: draft.basis === '' ? null : draft.basis,
    local_rate: percentToRate(draft.localRate),
    imported_rate: percentToRate(draft.importedRate),
    bands: draft.bands.map((band) => ({
      up_to: amount(band.upTo),
      rate: percentToRate(band.rate),
    })),
  };
}

export function sameDraft(a: PolicyDraft, b: PolicyDraft): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}

/** The body for one product: only what changed, so an untouched cost stays put. */
export function productBody(
  row: ApiProductPricing,
  price: string,
  typedCost: string,
): { unit_price?: string; typed_cost?: string | null } | null {
  const body: { unit_price?: string; typed_cost?: string | null } = {};
  const newPrice = amount(price);
  if (newPrice !== null && Number(newPrice) !== Number(row.price?.unit_price ?? NaN)) {
    body.unit_price = newPrice;
  }
  const newCost = amount(typedCost);
  const oldCost = row.typed_cost === null ? null : Number(row.typed_cost);
  if ((newCost === null ? null : Number(newCost)) !== oldCost) body.typed_cost = newCost;
  return Object.keys(body).length === 0 ? null : body;
}
