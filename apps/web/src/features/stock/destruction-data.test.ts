import { describe, expect, it } from 'vitest';

import {
  type ApiDestruction,
  nextStep,
  orderDestructions,
  requestReady,
  toDestruction,
} from './destruction-data';

function raw(overrides: Partial<ApiDestruction>): ApiDestruction {
  return {
    id: 'd',
    status: 'requested',
    reason: 'expired',
    notes: null,
    quantity: 12,
    warehouse_code: 'DEP-1',
    location_code: 'A-01',
    product_name: 'Produit',
    batch_number: 'LOT-1',
    expiry_date: '2026-11-30',
    requested_at: '2026-12-01T09:00:00Z',
    destruction_date: null,
    certificate_reference: null,
    carried_out_by: null,
    written_off_value: null,
    ...overrides,
  };
}

describe('a destruction request', () => {
  it('moves from approval to the record of destruction, then stops', () => {
    expect(nextStep('requested')).toBe('approve');
    expect(nextStep('approved')).toBe('record');
    expect(nextStep('destroyed')).toBeNull();
    expect(nextStep('cancelled')).toBeNull();
  });

  it('reads the value written off as a number, and leaves it empty when unknown', () => {
    expect(toDestruction(raw({ written_off_value: '1500.75' })).writtenOffValue).toBe(1500.75);
    expect(toDestruction(raw({})).writtenOffValue).toBeNull();
  });

  it('lists open requests first, oldest first, then closed ones newest first', () => {
    const items = [
      raw({ id: 'done-old', status: 'destroyed', requested_at: '2026-10-01T00:00:00Z' }),
      raw({ id: 'open-new', status: 'approved', requested_at: '2026-12-05T00:00:00Z' }),
      raw({ id: 'done-new', status: 'cancelled', requested_at: '2026-11-01T00:00:00Z' }),
      raw({ id: 'open-old', status: 'requested', requested_at: '2026-12-01T00:00:00Z' }),
    ].map(toDestruction);
    expect(orderDestructions(items).map((item) => item.id)).toEqual([
      'open-old',
      'open-new',
      'done-new',
      'done-old',
    ]);
  });

  it('asks for notes only when the reason is "other"', () => {
    const base = { stockPicked: true, quantity: 3, reason: 'damaged' as const, notes: '' };
    expect(requestReady(base)).toBe(true);
    expect(requestReady({ ...base, reason: 'other' })).toBe(false);
    expect(requestReady({ ...base, reason: 'other', notes: 'Carton écrasé' })).toBe(true);
    expect(requestReady({ ...base, quantity: 0 })).toBe(false);
    expect(requestReady({ ...base, quantity: 'invalid' })).toBe(false);
    expect(requestReady({ ...base, stockPicked: false })).toBe(false);
  });
});
