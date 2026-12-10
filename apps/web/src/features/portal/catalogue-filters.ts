/**
 * What a pharmacy can narrow the catalogue by.
 *
 * Every filter here maps to a column the depot actually holds and to a
 * query parameter the server applies. The previous set offered therapeutic
 * class, reimbursable and generic, none of which exist on a product — so
 * they could only ever have been decoration, and a filter that returns the
 * same list it was given teaches people to stop using the panel.
 */

export type CatalogueFilters = {
  category: string | null;
  dosageForm: string | null;
  manufacturer: string | null;
  coldChain: boolean;
  inStockOnly: boolean;
  priceMin: number | null;
  priceMax: number | null;
};

export const NO_FILTERS: CatalogueFilters = {
  category: null,
  dosageForm: null,
  manufacturer: null,
  coldChain: false,
  inStockOnly: false,
  priceMin: null,
  priceMax: null,
};

export function countActive(filters: CatalogueFilters): number {
  return (
    (filters.category ? 1 : 0) +
    (filters.dosageForm ? 1 : 0) +
    (filters.manufacturer ? 1 : 0) +
    (filters.coldChain ? 1 : 0) +
    (filters.inStockOnly ? 1 : 0) +
    (filters.priceMin !== null || filters.priceMax !== null ? 1 : 0)
  );
}

/** The query the server is asked. Empty values are left off entirely. */
export function toQuery(
  filters: CatalogueFilters,
  search: string,
): Record<string, string | number | boolean | undefined> {
  return {
    search: search.trim() || undefined,
    category: filters.category ?? undefined,
    dosage_form: filters.dosageForm ?? undefined,
    manufacturer: filters.manufacturer ?? undefined,
    cold_chain: filters.coldChain || undefined,
    in_stock_only: filters.inStockOnly || undefined,
    price_min: filters.priceMin ?? undefined,
    price_max: filters.priceMax ?? undefined,
  };
}

export type CatalogueItem = {
  id: string;
  code: string;
  name: string;
  genericName: string | null;
  category: string;
  strength: string | null;
  dosageForm: string | null;
  presentation: string | null;
  maker: string | null;
  currency: string;
  price: number | null;
  available: number;
  coldChain: boolean;
  origin: string | null;
};

export type CatalogueFacets = {
  categories: Record<string, number>;
  dosageForms: Record<string, number>;
  manufacturers: Record<string, number>;
  coldChain: number;
  inStock: number;
};

type ApiItem = {
  id: string;
  product_code: string;
  commercial_name: string;
  generic_name: string | null;
  category: string;
  strength: string | null;
  dosage_form: string | null;
  presentation: string | null;
  manufacturer_name: string | null;
  currency_code: string;
  unit_price: string | number | null;
  availability: number;
  storage_class: string;
  country_of_manufacture: string | null;
};

export type ApiCataloguePage = {
  items: ApiItem[];
  page: number;
  page_size: number;
  total: number;
  facets: {
    categories: Record<string, number>;
    dosage_forms: Record<string, number>;
    manufacturers: Record<string, number>;
    cold_chain: number;
    in_stock: number;
  } | null;
};

export function toItem(raw: ApiItem): CatalogueItem {
  return {
    id: raw.id,
    code: raw.product_code,
    name: raw.commercial_name,
    genericName: raw.generic_name,
    category: raw.category,
    strength: raw.strength,
    dosageForm: raw.dosage_form,
    presentation: raw.presentation,
    maker: raw.manufacturer_name,
    currency: raw.currency_code,
    price: raw.unit_price === null ? null : Number(raw.unit_price),
    available: raw.availability,
    coldChain: raw.storage_class === 'refrigerated',
    origin: raw.country_of_manufacture,
  };
}

export function toFacets(raw: ApiCataloguePage['facets']): CatalogueFacets {
  return {
    categories: raw?.categories ?? {},
    dosageForms: raw?.dosage_forms ?? {},
    manufacturers: raw?.manufacturers ?? {},
    coldChain: raw?.cold_chain ?? 0,
    inStock: raw?.in_stock ?? 0,
  };
}

/**
 * How much of a line a pharmacy may actually order.
 *
 * The number is the depot's gated availability: stock that has been
 * received, released and put away somewhere that suits it. Anything short
 * of all three reads zero, and a zero is shown as out of stock rather than
 * hidden — a pharmacist who cannot see a line assumes it is not carried.
 */
export type StockBand = 'in' | 'low' | 'out';

export function stockBand(item: CatalogueItem): StockBand {
  if (item.available <= 0) return 'out';
  return item.available < 50 ? 'low' : 'in';
}

export function canOrder(item: CatalogueItem): boolean {
  return item.available > 0 && item.price !== null;
}
