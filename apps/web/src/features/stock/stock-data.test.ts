import { describe, expect, it } from 'vitest';

import {
  type ApiNearExpiryReport,
  parseWholeNumber,
  toNearExpiryReport,
  toReorderRows,
  totalProvision,
} from './stock-data';

/**
 * The browser's share of the near-expiry and reorder screens: reading the
 * server's figures and ordering them. The figures themselves are worked out
 * and tested on the server.
 */

const settings = {
  near_expiry_review_days: 90,
  pharmacy_shelf_days: 30,
  demand_lookback_days: 60,
  missing: [],
};

function item(overrides: Partial<ApiNearExpiryReport['items'][number]>) {
  return {
    batch_id: 'b',
    batch_number: 'LOT-1',
    product_name: 'Produit',
    warehouse_code: 'DEP-1',
    expiry_date: '2027-01-31',
    days_to_expiry: 50,
    on_hand: 100,
    forecast: 40,
    at_risk: 60,
    after_transfers: 60,
    transfers: [],
    targets: [],
    discount: null,
    discount_unavailable: 'no_price',
    provision_value: null,
    ...overrides,
  };
}

describe('the at-risk list', () => {
  it('puts the soonest expiry first, then the larger exposure', () => {
    const report = toNearExpiryReport({
      configured: true,
      evaluated_on: '2026-12-11',
      currency_code: 'DZD',
      settings,
      items: [
        item({ batch_id: 'late', days_to_expiry: 80, at_risk: 500 }),
        item({ batch_id: 'small', days_to_expiry: 20, at_risk: 5 }),
        item({ batch_id: 'big', days_to_expiry: 20, at_risk: 50 }),
      ],
    });
    expect(report.items.map((row) => row.batchId)).toEqual(['big', 'small', 'late']);
  });

  it('reads the discount, the transfers and the pharmacies to offer it to', () => {
    const [row] = toNearExpiryReport({
      configured: true,
      evaluated_on: '2026-12-11',
      currency_code: 'DZD',
      settings,
      items: [
        item({
          discount: { price: '120.50', discount_rate: '0.15', floored: true },
          discount_unavailable: null,
          transfers: [{ warehouse_code: 'DEP-2', quantity: 12 }],
          targets: [{ name: 'Pharmacie A' }],
          provision_value: '900.00',
        }),
      ],
    }).items;
    expect(row.discountPrice).toBe(120.5);
    expect(row.discountRate).toBe(0.15);
    expect(row.discountFloored).toBe(true);
    expect(row.transfers).toEqual([{ warehouseCode: 'DEP-2', quantity: 12 }]);
    expect(row.targets).toEqual(['Pharmacie A']);
    expect(row.provisionValue).toBe(900);
  });

  it('leaves the value at risk unknown when no lot has a cost', () => {
    const report = toNearExpiryReport({
      configured: true,
      evaluated_on: '2026-12-11',
      currency_code: 'DZD',
      settings,
      items: [item({}), item({ provision_value: '250.25' }), item({ provision_value: '100' })],
    });
    expect(totalProvision(report.items)).toBeCloseTo(350.25);
    expect(
      totalProvision(report.items.slice(0, 1).filter((r) => r.provisionValue === null)),
    ).toBeNull();
  });
});

describe('reorder points', () => {
  const row = (id: string, name: string, breached: boolean) => ({
    id,
    product_id: id,
    product_code: id,
    product_name: name,
    warehouse_id: 'w',
    warehouse_code: 'DEP-1',
    reorder_point: 10,
    reorder_quantity: null,
    available: breached ? 3 : 30,
    on_order: 0,
    breached,
  });

  it('shows what has fallen below its point first', () => {
    const rows = toReorderRows([row('a', 'Alpha', false), row('z', 'Zeta', true)]);
    expect(rows.map((r) => r.id)).toEqual(['z', 'a']);
  });
});

describe('a figure typed into a setting', () => {
  it('treats blank as not decided, rather than as zero', () => {
    expect(parseWholeNumber('  ')).toBeNull();
    expect(parseWholeNumber('30')).toBe(30);
    expect(parseWholeNumber('2.5')).toBe('invalid');
    expect(parseWholeNumber('-1')).toBe('invalid');
  });
});
