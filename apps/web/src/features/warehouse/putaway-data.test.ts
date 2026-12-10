import { describe, expect, it } from 'vitest';

import {
  type Location,
  type ScannedBatch,
  evaluate,
  needsSecure,
  rankLocations,
  requiredTemperature,
} from './putaway-data';

/**
 * Suitability is the server's answer, arriving as a set of location ids.
 * These fixtures state that answer explicitly rather than deriving it, so
 * the tests check what this file is actually responsible for: reading the
 * verdict, explaining a refusal, and ordering the list.
 */

const AISLE: Location = {
  id: 'aisle',
  code: 'A-03',
  name: 'Allée A-03',
  purpose: 'storage',
  temperature: 'ambient',
  secure: false,
};
const COLD: Location = {
  id: 'cold',
  code: 'CF-2',
  name: 'Chambre froide 2',
  purpose: 'cold_room',
  temperature: 'refrigerated',
  secure: false,
};
const CUPBOARD: Location = {
  id: 'cupboard',
  code: 'SEC-01',
  name: 'Armoire sécurisée',
  purpose: 'storage',
  temperature: 'ambient',
  secure: true,
};
const BAY: Location = {
  id: 'bay',
  code: 'QUAR-01',
  name: 'Zone de quarantaine',
  purpose: 'quarantine',
  temperature: 'ambient',
  secure: false,
};
const DOCK: Location = {
  id: 'dock',
  code: 'REC-01',
  name: 'Quai de réception',
  purpose: 'staging',
  temperature: 'ambient',
  secure: false,
};

const ALL = [AISLE, COLD, CUPBOARD, BAY, DOCK];

const batch = (over: Partial<ScannedBatch> = {}): ScannedBatch => ({
  batchId: 'b1',
  batchNumber: 'AMX-4471',
  productName: 'Amoxicilline 500 mg',
  productCode: 'SAI-AMX-500',
  storageClass: 'ambient',
  quantity: 240,
  expiryDate: '2028-06-30',
  released: true,
  fromLocation: DOCK,
  suitableLocationIds: [AISLE.id, CUPBOARD.id],
  ...over,
});

describe('reading the server verdict', () => {
  it('matches the server: controlled is a lock question, not a cold one', () => {
    expect(requiredTemperature('controlled')).toBe('ambient');
    expect(needsSecure('controlled')).toBe(true);
    expect(needsSecure('refrigerated')).toBe(false);
  });

  it('accepts a location the server listed', () => {
    const verdict = evaluate(batch(), AISLE);
    expect(verdict.suitable).toBe(true);
    expect(verdict.failures).toEqual([]);
    expect(verdict.sellableAfter).toBe(true);
  });

  it('refuses a location the server did not list, whatever we think of it', () => {
    // The point of taking the verdict from the server: if the two ever
    // disagree, the server wins, and the stock does not move.
    const verdict = evaluate(batch({ suitableLocationIds: [] }), AISLE);
    expect(verdict.suitable).toBe(false);
    expect(verdict.sellableAfter).toBe(false);
  });
});

describe('explaining a refusal', () => {
  it('names the cold chain when a dry aisle was refused for cold stock', () => {
    const cold = batch({ storageClass: 'refrigerated', suitableLocationIds: [COLD.id] });
    expect(evaluate(cold, AISLE).failures).toContain('wrong_temperature');
  });

  it('names the lock when an open shelf was refused for a controlled substance', () => {
    const controlled = batch({ storageClass: 'controlled', suitableLocationIds: [CUPBOARD.id] });
    expect(evaluate(controlled, AISLE).failures).toContain('not_secure');
  });

  it('names the purpose when a quarantine bay was refused as a pick face', () => {
    expect(evaluate(batch(), BAY).failures).toContain('not_pickable_location');
  });
});

describe('an unreleased lot', () => {
  it('is reported but does not make the location itself wrong', () => {
    const verdict = evaluate(batch({ released: false }), AISLE);
    expect(verdict.suitable).toBe(true);
    expect(verdict.failures).toContain('not_released');
    // Quality release is not the storeman's gate to clear, but the stock
    // still does not go on sale.
    expect(verdict.sellableAfter).toBe(false);
  });
});

describe('ranking', () => {
  it('puts suitable locations first', () => {
    const cold = batch({ storageClass: 'refrigerated', suitableLocationIds: [COLD.id] });
    expect(rankLocations(cold, ALL)[0].code).toBe('CF-2');
  });

  it('offers the locked store first for a controlled substance', () => {
    const controlled = batch({ storageClass: 'controlled', suitableLocationIds: [CUPBOARD.id] });
    expect(rankLocations(controlled, ALL)[0].code).toBe('SEC-01');
  });

  it('keeps unsuitable locations in the list rather than hiding them', () => {
    // The carton has to go somewhere, and a quarantine bay is sometimes
    // the right answer.
    const ranked = rankLocations(batch(), ALL);
    expect(ranked).toHaveLength(ALL.length);
    expect(ranked.map((item) => item.code)).toContain('QUAR-01');
  });

  it('orders the suitable ones predictably, so the list does not shuffle', () => {
    const ranked = rankLocations(batch({ suitableLocationIds: [CUPBOARD.id, AISLE.id] }), ALL);
    expect(ranked.slice(0, 2).map((item) => item.code)).toEqual(['A-03', 'SEC-01']);
  });
});
