/**
 * Demo catalogue for the portal until it reads from /api/v1/portal/catalog.
 *
 * Real products sold in Algeria, with the attributes a pharmacist actually
 * filters on: therapeutic class, laboratory, form, whether it is a generic,
 * whether it is reimbursable, and whether it needs the cold chain.
 */

export type Therapeutic = 'antibio' | 'cardio' | 'pain' | 'gastro' | 'diabeto' | 'respi';
export type Form = 'tablet' | 'capsule' | 'syrup' | 'injectable' | 'inhaler' | 'cream';
export type Stock = 'in' | 'low' | 'out';

export interface CatalogueProduct {
  code: string;
  name: string;
  strength: string;
  maker: string;
  price: number;
  stock: Stock;
  therapeutic: Therapeutic;
  form: Form;
  generic: boolean;
  reimbursable: boolean;
  coldChain: boolean;
  /** percentage off, applied for near-expiry stock under the destocking policy */
  promo?: number;
  accent: string;
}

export const CATALOGUE: CatalogueProduct[] = [
  {
    code: 'TACHI1G',
    name: 'Tachipirine',
    strength: '1000 mg · 16 comprimés',
    maker: 'Sanofi',
    price: 850,
    stock: 'in',
    therapeutic: 'pain',
    form: 'tablet',
    generic: false,
    reimbursable: true,
    coldChain: false,
    accent: '#dbe7fe',
  },
  {
    code: 'DOLI500',
    name: 'Doliprane',
    strength: '500 mg · 16 comprimés',
    maker: 'Sanofi',
    price: 720,
    stock: 'in',
    therapeutic: 'pain',
    form: 'tablet',
    generic: false,
    reimbursable: true,
    coldChain: false,
    accent: '#fde9c8',
  },
  {
    code: 'PARA1G',
    name: 'Paracétamol Saidal',
    strength: '1 g · 20 comprimés',
    maker: 'Saidal',
    price: 310,
    stock: 'in',
    therapeutic: 'pain',
    form: 'tablet',
    generic: true,
    reimbursable: true,
    coldChain: false,
    accent: '#d9e8f2',
  },
  {
    code: 'AMOX1G',
    name: 'Amoxicilline EG',
    strength: '1 g · 12 gélules',
    maker: 'EG Labo',
    price: 1250,
    stock: 'low',
    therapeutic: 'antibio',
    form: 'capsule',
    generic: true,
    reimbursable: true,
    coldChain: false,
    accent: '#d9f2e4',
  },
  {
    code: 'AUGMEN1',
    name: 'Augmentin',
    strength: '1 g · 16 comprimés',
    maker: 'GSK',
    price: 1980,
    stock: 'in',
    therapeutic: 'antibio',
    form: 'tablet',
    generic: false,
    reimbursable: true,
    coldChain: false,
    accent: '#e2f0d9',
  },
  {
    code: 'AZITHRO',
    name: 'Azithromycine Biopharm',
    strength: '500 mg · 3 comprimés',
    maker: 'Biopharm',
    price: 640,
    stock: 'in',
    therapeutic: 'antibio',
    form: 'tablet',
    generic: true,
    reimbursable: true,
    coldChain: false,
    promo: 15,
    accent: '#cfe9dd',
  },
  {
    code: 'ESOME40',
    name: 'Esoméprazole',
    strength: '40 mg · 14 gélules',
    maker: 'Arrow',
    price: 1480,
    stock: 'in',
    therapeutic: 'gastro',
    form: 'capsule',
    generic: true,
    reimbursable: true,
    coldChain: false,
    accent: '#e5dcf7',
  },
  {
    code: 'OMEPR20',
    name: 'Oméprazole Saidal',
    strength: '20 mg · 14 gélules',
    maker: 'Saidal',
    price: 430,
    stock: 'in',
    therapeutic: 'gastro',
    form: 'capsule',
    generic: true,
    reimbursable: true,
    coldChain: false,
    accent: '#efe4f7',
  },
  {
    code: 'INSUGLA',
    name: 'Insuline glargine',
    strength: '100 UI/ml · stylo',
    maker: 'Sanofi',
    price: 3250,
    stock: 'low',
    therapeutic: 'diabeto',
    form: 'injectable',
    generic: false,
    reimbursable: true,
    coldChain: true,
    accent: '#dbeafe',
  },
  {
    code: 'METFOR8',
    name: 'Metformine Saidal',
    strength: '850 mg · 30 comprimés',
    maker: 'Saidal',
    price: 290,
    stock: 'in',
    therapeutic: 'diabeto',
    form: 'tablet',
    generic: true,
    reimbursable: true,
    coldChain: false,
    accent: '#dcecf7',
  },
  {
    code: 'VENTOL1',
    name: 'Ventoline',
    strength: '100 µg · aérosol',
    maker: 'GSK',
    price: 540,
    stock: 'in',
    therapeutic: 'respi',
    form: 'inhaler',
    generic: false,
    reimbursable: true,
    coldChain: false,
    accent: '#d6eef5',
  },
  {
    code: 'AMLOD5',
    name: 'Amlodipine EG',
    strength: '5 mg · 30 comprimés',
    maker: 'EG Labo',
    price: 380,
    stock: 'in',
    therapeutic: 'cardio',
    form: 'tablet',
    generic: true,
    reimbursable: true,
    coldChain: false,
    accent: '#fde2e2',
  },
  {
    code: 'ATORVA2',
    name: 'Atorvastatine Biopharm',
    strength: '20 mg · 30 comprimés',
    maker: 'Biopharm',
    price: 980,
    stock: 'in',
    therapeutic: 'cardio',
    form: 'tablet',
    generic: true,
    reimbursable: true,
    coldChain: false,
    promo: 10,
    accent: '#fce7e7',
  },
  {
    code: 'SIROTOU',
    name: 'Sirop antitussif',
    strength: '125 ml',
    maker: 'Saidal',
    price: 260,
    stock: 'in',
    therapeutic: 'respi',
    form: 'syrup',
    generic: true,
    reimbursable: false,
    coldChain: false,
    accent: '#e9f2d9',
  },
  {
    code: 'BETAMET',
    name: 'Bétaméthasone crème',
    strength: '0,05 % · 30 g',
    maker: 'Arrow',
    price: 340,
    stock: 'out',
    therapeutic: 'pain',
    form: 'cream',
    generic: true,
    reimbursable: false,
    coldChain: false,
    accent: '#f7eedc',
  },
];

export const PRICE_MIN = 0;
/**
 * The top of the range means "no maximum", not 100 000 DZD. Real catalogue
 * prices run past 90 000 for some specialities, and the ceiling should never
 * quietly hide a product.
 */
export const PRICE_MAX = 100_000;

/**
 * Prices are not evenly spread: most of the catalogue sits under 2 000 DZD
 * while a handful of specialities run past 90 000. A linear slider puts
 * nearly everything in the first three percent of the track and is useless.
 *
 * The track is piecewise, so the dense region gets most of the travel:
 *   first  half of the track  ->      0 to  2 000 DZD
 *   next   30%                ->  2 000 to 10 000 DZD
 *   last   20%                -> 10 000 to 100 000 DZD (top = open)
 */
const BANDS: { at: number; price: number }[] = [
  { at: 0, price: 0 },
  { at: 0.5, price: 2_000 },
  { at: 0.8, price: 10_000 },
  { at: 1, price: PRICE_MAX },
];

export function sliderToPrice(position: number): number {
  const t = Math.min(Math.max(position, 0), 1);
  for (let i = 1; i < BANDS.length; i += 1) {
    const lo = BANDS[i - 1];
    const hi = BANDS[i];
    if (t <= hi.at) {
      const span = hi.at - lo.at;
      const ratio = span === 0 ? 0 : (t - lo.at) / span;
      const value = lo.price + ratio * (hi.price - lo.price);
      // round to something a person would type
      const step = value < 2_000 ? 10 : value < 10_000 ? 100 : 1_000;
      return Math.round(value / step) * step;
    }
  }
  return PRICE_MAX;
}

export function priceToSlider(price: number): number {
  const value = Math.min(Math.max(price, 0), PRICE_MAX);
  for (let i = 1; i < BANDS.length; i += 1) {
    const lo = BANDS[i - 1];
    const hi = BANDS[i];
    if (value <= hi.price) {
      const span = hi.price - lo.price;
      const ratio = span === 0 ? 0 : (value - lo.price) / span;
      return lo.at + ratio * (hi.at - lo.at);
    }
  }
  return 1;
}

/** At the top of the range the filter is open-ended, not capped. */
export function isOpenMax(price: number): boolean {
  return price >= PRICE_MAX;
}

export interface Filters {
  therapeutic: Set<Therapeutic>;
  maker: Set<string>;
  form: Set<Form>;
  availability: Set<'in' | 'low'>;
  generic: boolean;
  reimbursable: boolean;
  coldChain: boolean;
  promo: boolean;
  priceMin: number;
  priceMax: number;
}

export function emptyFilters(): Filters {
  return {
    therapeutic: new Set(),
    maker: new Set(),
    form: new Set(),
    availability: new Set(),
    generic: false,
    reimbursable: false,
    coldChain: false,
    promo: false,
    priceMin: PRICE_MIN,
    priceMax: PRICE_MAX,
  };
}

export function countActive(filters: Filters): number {
  return (
    filters.therapeutic.size +
    filters.maker.size +
    filters.form.size +
    filters.availability.size +
    Number(filters.generic) +
    Number(filters.reimbursable) +
    Number(filters.coldChain) +
    Number(filters.promo) +
    Number(filters.priceMin !== PRICE_MIN || filters.priceMax !== PRICE_MAX)
  );
}

export function effectivePrice(product: CatalogueProduct): number {
  return product.promo ? Math.round(product.price * (1 - product.promo / 100)) : product.price;
}

export function applyFilters(
  products: CatalogueProduct[],
  filters: Filters,
  query = '',
): CatalogueProduct[] {
  const needle = query.trim().toLowerCase();
  return products.filter((product) => {
    if (needle) {
      const haystack =
        `${product.name} ${product.strength} ${product.maker} ${product.code}`.toLowerCase();
      if (!haystack.includes(needle)) return false;
    }
    if (filters.therapeutic.size && !filters.therapeutic.has(product.therapeutic)) return false;
    if (filters.maker.size && !filters.maker.has(product.maker)) return false;
    if (filters.form.size && !filters.form.has(product.form)) return false;
    if (filters.availability.size) {
      if (product.stock === 'out') return false;
      if (!filters.availability.has(product.stock)) return false;
    }
    if (filters.generic && !product.generic) return false;
    if (filters.reimbursable && !product.reimbursable) return false;
    if (filters.coldChain && !product.coldChain) return false;
    if (filters.promo && !product.promo) return false;
    const price = effectivePrice(product);
    if (price < filters.priceMin || price > filters.priceMax) return false;
    return true;
  });
}

/**
 * How many results an option would yield, with that option applied but the
 * rest of its own group ignored. This is what lets the panel show a count
 * beside every checkbox, so a pharmacist knows before tapping.
 */
export function facetCount<K extends keyof Filters>(
  products: CatalogueProduct[],
  filters: Filters,
  group: K,
  predicate: (product: CatalogueProduct) => boolean,
  query = '',
): number {
  const withoutGroup = { ...filters, [group]: emptyFilters()[group] } as Filters;
  return applyFilters(products, withoutGroup, query).filter(predicate).length;
}
