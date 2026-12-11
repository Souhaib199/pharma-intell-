/**
 * The product catalogue: what the browser sends and how it shapes what it
 * shows. The rules (unique codes, barcode format, what may be deleted) live
 * on the server; these mirror only what lets a form say "not yet" early.
 */
import { parseScan } from '../../components/ui/ScannerInput';

export const CATEGORIES = [
  'medicine',
  'medical_device',
  'consumable',
  'para_pharmaceutical',
] as const;
export type Category = (typeof CATEGORIES)[number];

export const DOSAGE_FORMS = [
  'tablet',
  'capsule',
  'syrup',
  'solution',
  'injection',
  'cream',
  'ointment',
  'drops',
  'inhalation',
  'powder',
] as const;
export type DosageForm = (typeof DOSAGE_FORMS)[number];

export const STORAGE_CLASSES = ['ambient', 'refrigerated', 'frozen', 'controlled'] as const;
export type StorageClass = (typeof STORAGE_CLASSES)[number];

export const PRODUCT_STATUSES = ['active', 'inactive', 'discontinued'] as const;
export type ProductStatus = (typeof PRODUCT_STATUSES)[number];

export type ApiProduct = {
  id: string;
  product_code: string;
  commercial_name: string;
  generic_name: string | null;
  category: Category;
  strength: string | null;
  dosage_form: DosageForm | null;
  presentation: string | null;
  manufacturer_id: string | null;
  manufacturer_name?: string | null;
  country_of_manufacture: string | null;
  barcode_gtin: string | null;
  registration_reference: string | null;
  storage_class: StorageClass;
  status: ProductStatus;
  pharmacy_shelf_days?: number | null;
  supplier_count?: number;
  stock_units?: number;
  available_units?: number;
};

export type ApiManufacturer = { id: string; name: string; status: string };

export type ApiProductSupplier = {
  supplier_id: string;
  supplier_code: string;
  supplier_name: string;
  supplier_product_code: string | null;
  is_preferred: boolean;
};

/** One row of `/inventory`: a lot, in one location of one depot. */
export type ApiStockRow = {
  warehouse_id: string;
  warehouse_code: string;
  warehouse_name: string;
  batch_id: string;
  batch_number: string;
  expiry_date: string;
  quantity: number;
  available_quantity: number;
  quality_status: 'quarantined' | 'under_review' | 'released' | 'rejected';
  expiry_days: number;
};

export type ProductDraft = {
  code: string;
  name: string;
  generic: string;
  category: Category;
  strength: string;
  form: DosageForm | '';
  presentation: string;
  manufacturerId: string;
  country: string;
  gtin: string;
  registration: string;
  storage: StorageClass;
  status: ProductStatus;
  /** Empty means "use the company's shelf time". */
  shelfDays: string;
};

export const EMPTY_PRODUCT: ProductDraft = {
  code: '',
  name: '',
  generic: '',
  category: 'medicine',
  strength: '',
  form: '',
  presentation: '',
  manufacturerId: '',
  country: '',
  gtin: '',
  registration: '',
  storage: 'ambient',
  status: 'active',
  shelfDays: '',
};

/** The server's product code: 3 to 64 letters, digits or hyphens. */
export function productCodeValid(code: string): boolean {
  const value = code.trim();
  return value.length >= 3 && value.length <= 64 && /^[\p{L}\p{N}-]+$/u.test(value);
}

/** A GTIN is 8 to 14 digits. Empty is allowed: not every product has one. */
export function gtinValid(gtin: string): boolean {
  const value = gtin.trim();
  return value === '' || /^[0-9]{8,14}$/.test(value);
}

export function countryValid(country: string): boolean {
  const value = country.trim();
  return value === '' || /^[A-Za-z]{2}$/.test(value);
}

export function shelfDaysValid(days: string): boolean {
  const value = days.trim();
  return value === '' || (/^[0-9]{1,4}$/.test(value) && Number(value) <= 3650);
}

/** Why the form cannot be sent yet, as a translation key, or null when it can. */
export function draftProblem(draft: ProductDraft, withCode: boolean): string | null {
  if (withCode && !productCodeValid(draft.code)) return 'products.code_wrong';
  if (!draft.name.trim()) return 'products.name_needed';
  if (!gtinValid(draft.gtin)) return 'products.gtin_wrong';
  if (!countryValid(draft.country)) return 'products.country_wrong';
  if (!shelfDaysValid(draft.shelfDays)) return 'products.shelf_days_wrong';
  return null;
}

const optional = (value: string): string | null => (value.trim() === '' ? null : value.trim());

function shared(draft: ProductDraft) {
  return {
    commercial_name: draft.name.trim(),
    generic_name: optional(draft.generic),
    category: draft.category,
    strength: optional(draft.strength),
    dosage_form: draft.form === '' ? null : draft.form,
    presentation: optional(draft.presentation),
    manufacturer_id: draft.manufacturerId === '' ? null : draft.manufacturerId,
    country_of_manufacture: optional(draft.country)?.toUpperCase() ?? null,
    barcode_gtin: optional(draft.gtin),
    registration_reference: optional(draft.registration),
    storage_class: draft.storage,
  };
}

export function productCreateBody(draft: ProductDraft) {
  if (draftProblem(draft, true)) return null;
  return { product_code: draft.code.trim().toUpperCase(), ...shared(draft) };
}

export function productDraft(product: ApiProduct): ProductDraft {
  return {
    code: product.product_code,
    name: product.commercial_name,
    generic: product.generic_name ?? '',
    category: product.category,
    strength: product.strength ?? '',
    form: product.dosage_form ?? '',
    presentation: product.presentation ?? '',
    manufacturerId: product.manufacturer_id ?? '',
    country: product.country_of_manufacture ?? '',
    gtin: product.barcode_gtin ?? '',
    registration: product.registration_reference ?? '',
    storage: product.storage_class,
    status: product.status,
    shelfDays: product.pharmacy_shelf_days == null ? '' : String(product.pharmacy_shelf_days),
  };
}

/**
 * Only the fields that changed, or null when nothing did. The code is not
 * among them: the server keeps it fixed once a product exists, because
 * orders, lots and imports refer to it.
 */
export function productPatch(product: ApiProduct, draft: ProductDraft) {
  if (draftProblem(draft, false)) return null;
  const before = { ...shared(productDraft(product)), status: product.status };
  const after = { ...shared(draft), status: draft.status };
  const changed = Object.fromEntries(
    Object.entries(after).filter(([key, value]) => before[key as keyof typeof before] !== value),
  );
  return Object.keys(changed).length > 0 ? changed : null;
}

/** The shelf-time override to send, or undefined when it did not change. */
export function shelfDaysChange(
  product: ApiProduct,
  draft: ProductDraft,
): number | null | undefined {
  if (!shelfDaysValid(draft.shelfDays)) return undefined;
  const next = draft.shelfDays.trim() === '' ? null : Number(draft.shelfDays.trim());
  return next === (product.pharmacy_shelf_days ?? null) ? undefined : next;
}

/**
 * What to search for. A scanner wedge types a GS1 code into the box as if it
 * were text; the product's barcode is the GTIN inside it, not the whole code
 * with its lot and expiry. GTIN-14 from a pack often carries a leading zero
 * that the catalogue's GTIN-13 does not, so that zero is dropped.
 */
export function searchTerm(raw: string): string {
  const value = raw.trim();
  const scan = parseScan(value);
  if (scan.structured && scan.gtin) return scan.gtin.replace(/^0(?=\d{13}$)/, '');
  return value;
}

export type LotStock = {
  batchId: string;
  batchNumber: string;
  expiryDate: string;
  expiryDays: number;
  quality: ApiStockRow['quality_status'];
  quantity: number;
  available: number;
};

export type DepotStock = {
  warehouseId: string;
  code: string;
  name: string;
  quantity: number;
  available: number;
  lots: LotStock[];
};

/**
 * Stock rows come one per lot per location. A person asks two questions of
 * them: how much is in each depot, and which lots, soonest to expire first.
 */
export function stockByDepot(rows: readonly ApiStockRow[]): DepotStock[] {
  const depots = new Map<string, DepotStock>();
  for (const row of rows) {
    let depot = depots.get(row.warehouse_id);
    if (!depot) {
      depot = {
        warehouseId: row.warehouse_id,
        code: row.warehouse_code,
        name: row.warehouse_name,
        quantity: 0,
        available: 0,
        lots: [],
      };
      depots.set(row.warehouse_id, depot);
    }
    depot.quantity += row.quantity;
    depot.available += row.available_quantity;
    const lot = depot.lots.find((item) => item.batchId === row.batch_id);
    if (lot) {
      lot.quantity += row.quantity;
      lot.available += row.available_quantity;
    } else {
      depot.lots.push({
        batchId: row.batch_id,
        batchNumber: row.batch_number,
        expiryDate: row.expiry_date,
        expiryDays: row.expiry_days,
        quality: row.quality_status,
        quantity: row.quantity,
        available: row.available_quantity,
      });
    }
  }
  const result = [...depots.values()].filter((depot) => depot.quantity > 0);
  for (const depot of result) {
    depot.lots = depot.lots
      .filter((lot) => lot.quantity > 0)
      .sort((a, b) => a.expiryDate.localeCompare(b.expiryDate));
  }
  return result.sort((a, b) => a.code.localeCompare(b.code));
}

/** "Amoxicilline 500 mg · gélule": what a person reads as the product. */
export function productLine(
  product: Pick<ApiProduct, 'strength'>,
  formLabel: string | null,
): string {
  return [product.strength, formLabel].filter(Boolean).join(' · ');
}
