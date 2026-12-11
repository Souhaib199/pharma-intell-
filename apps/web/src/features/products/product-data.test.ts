import { describe, expect, it } from 'vitest';

import {
  type ApiProduct,
  type ApiStockRow,
  EMPTY_PRODUCT,
  draftProblem,
  productCreateBody,
  productDraft,
  productPatch,
  searchTerm,
  shelfDaysChange,
  stockByDepot,
} from './product-data';

const PRODUCT: ApiProduct = {
  id: 'p1',
  product_code: 'AMOX-500',
  commercial_name: 'Amoxil',
  generic_name: 'Amoxicilline',
  category: 'medicine',
  strength: '500 mg',
  dosage_form: 'capsule',
  presentation: 'Boîte de 12',
  manufacturer_id: null,
  country_of_manufacture: 'DZ',
  barcode_gtin: '6130000000001',
  registration_reference: null,
  storage_class: 'ambient',
  status: 'active',
  pharmacy_shelf_days: null,
};

const row = (over: Partial<ApiStockRow>): ApiStockRow => ({
  warehouse_id: 'w1',
  warehouse_code: 'ALG-01',
  warehouse_name: 'Alger',
  batch_id: 'b1',
  batch_number: 'L1',
  expiry_date: '2027-06-30',
  quantity: 10,
  available_quantity: 10,
  quality_status: 'released',
  expiry_days: 200,
  ...over,
});

describe('product drafts', () => {
  it('says why a new product cannot be sent yet', () => {
    expect(draftProblem(EMPTY_PRODUCT, true)).toBe('products.code_wrong');
    expect(draftProblem({ ...EMPTY_PRODUCT, code: 'AB-1' }, true)).toBe('products.name_needed');
    expect(draftProblem({ ...EMPTY_PRODUCT, code: 'AB-1', name: 'X', gtin: '12a' }, true)).toBe(
      'products.gtin_wrong',
    );
    expect(draftProblem({ ...EMPTY_PRODUCT, code: 'AB-1', name: 'X' }, true)).toBeNull();
  });

  it('sends empty fields as null and the code in capitals', () => {
    const body = productCreateBody({ ...EMPTY_PRODUCT, code: ' amox-1 ', name: ' Amoxil ' });
    expect(body).toMatchObject({
      product_code: 'AMOX-1',
      commercial_name: 'Amoxil',
      generic_name: null,
      dosage_form: null,
      manufacturer_id: null,
      barcode_gtin: null,
    });
  });

  it('sends only what changed, and nothing when nothing did', () => {
    expect(productPatch(PRODUCT, productDraft(PRODUCT))).toBeNull();
    const draft = { ...productDraft(PRODUCT), status: 'discontinued' as const, strength: '' };
    expect(productPatch(PRODUCT, draft)).toEqual({ status: 'discontinued', strength: null });
  });

  it('treats an empty shelf time as the company default', () => {
    const draft = productDraft(PRODUCT);
    expect(shelfDaysChange(PRODUCT, draft)).toBeUndefined();
    expect(shelfDaysChange(PRODUCT, { ...draft, shelfDays: '45' })).toBe(45);
    const set = { ...PRODUCT, pharmacy_shelf_days: 45 };
    expect(shelfDaysChange(set, { ...productDraft(set), shelfDays: '' })).toBeNull();
  });
});

describe('searching', () => {
  it('searches a scanned GS1 code by the GTIN inside it', () => {
    expect(searchTerm('0106130000000001172706301012345')).toBe('6130000000001');
    expect(searchTerm('  amox ')).toBe('amox');
  });
});

describe('stock by depot', () => {
  it('adds up locations, keeps lots apart and lists the soonest expiry first', () => {
    const depots = stockByDepot([
      row({
        batch_id: 'b2',
        batch_number: 'L2',
        expiry_date: '2028-01-31',
        quantity: 5,
        available_quantity: 5,
      }),
      row({ quantity: 7, available_quantity: 0, quality_status: 'quarantined' }),
      row({}),
      row({ warehouse_id: 'w2', warehouse_code: 'ORN-01', warehouse_name: 'Oran', quantity: 0 }),
    ]);
    expect(depots).toHaveLength(1);
    expect(depots[0]).toMatchObject({ code: 'ALG-01', quantity: 22, available: 15 });
    expect(depots[0].lots.map((lot) => [lot.batchNumber, lot.quantity])).toEqual([
      ['L1', 17],
      ['L2', 5],
    ]);
  });
});
