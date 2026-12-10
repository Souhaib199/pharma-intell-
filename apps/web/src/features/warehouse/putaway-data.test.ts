import { describe, expect, it } from 'vitest';

import { LOCATIONS, SCANNED } from './demo-putaway';
import {
  type Location,
  type ScannedBatch,
  evaluate,
  needsSecure,
  rankLocations,
  requiredTemperature,
} from './putaway-data';

const batch = (over: Partial<ScannedBatch> = {}): ScannedBatch => ({
  batchNumber: 'AMX-4471',
  productName: 'Amoxicilline 500 mg',
  productCode: 'SAI-AMX-500',
  storageClass: 'ambient',
  quantity: 240,
  expiryDate: '2028-06-30',
  released: true,
  fromLocation: LOCATIONS[4],
  ...over,
});

const place = (over: Partial<Location> = {}): Location => ({
  id: 'x',
  code: 'A-03',
  name: 'Allée A-03',
  purpose: 'storage',
  temperature: 'ambient',
  secure: false,
  freeSlots: 10,
  ...over,
});

describe('what a location has to offer', () => {
  it('matches the server: controlled is a lock question, not a cold one', () => {
    expect(requiredTemperature('controlled')).toBe('ambient');
    expect(needsSecure('controlled')).toBe(true);
    expect(needsSecure('refrigerated')).toBe(false);
  });

  it('accepts a suitable pick face', () => {
    const verdict = evaluate(batch(), place());
    expect(verdict.suitable).toBe(true);
    expect(verdict.sellableAfter).toBe(true);
  });

  it('refuses a dry aisle for cold-chain stock', () => {
    const verdict = evaluate(batch({ storageClass: 'refrigerated' }), place());
    expect(verdict.failures).toContain('wrong_temperature');
    expect(verdict.sellableAfter).toBe(false);
  });

  it('refuses an open shelf for a controlled substance', () => {
    const verdict = evaluate(batch({ storageClass: 'controlled' }), place({ secure: false }));
    expect(verdict.failures).toContain('not_secure');
  });

  it('accepts the locked store for a controlled substance', () => {
    expect(evaluate(batch({ storageClass: 'controlled' }), place({ secure: true })).suitable).toBe(
      true,
    );
  });

  it('refuses a quarantine bay as a pick face', () => {
    expect(evaluate(batch(), place({ purpose: 'quarantine' })).failures).toContain(
      'not_pickable_location',
    );
  });

  it('refuses a full location', () => {
    expect(evaluate(batch(), place({ freeSlots: 0 })).failures).toContain('no_space');
  });
});

describe('an unreleased lot', () => {
  it('is reported but does not make the location itself wrong', () => {
    const verdict = evaluate(batch({ released: false }), place());
    expect(verdict.suitable).toBe(true);
    expect(verdict.failures).toContain('not_released');
    // Quality release is not the storeman's gate to clear, but the stock
    // still does not go on sale.
    expect(verdict.sellableAfter).toBe(false);
  });
});

describe('ranking', () => {
  it('puts suitable locations first, then the emptiest', () => {
    const ranked = rankLocations(batch({ storageClass: 'refrigerated' }), LOCATIONS);
    expect(ranked[0].code).toBe('CF-2');
  });

  it('keeps unsuitable locations in the list rather than hiding them', () => {
    // The carton has to go somewhere, and a quarantine bay is sometimes
    // the right answer.
    const ranked = rankLocations(batch(), LOCATIONS);
    expect(ranked).toHaveLength(LOCATIONS.length);
    expect(ranked.map((item) => item.code)).toContain('Q-01');
  });

  it('offers the locked store first for a controlled substance', () => {
    const ranked = rankLocations(batch({ storageClass: 'controlled' }), LOCATIONS);
    expect(ranked[0].code).toBe('S-01');
  });
});

describe('the demo dock', () => {
  it('holds one carton for each decision the screen has to show', () => {
    const classes = SCANNED.map((item) => item.storageClass);
    expect(new Set(classes)).toEqual(new Set(['refrigerated', 'ambient', 'controlled']));
    expect(SCANNED.some((item) => !item.released)).toBe(true);
  });
});
