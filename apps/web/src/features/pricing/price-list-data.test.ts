import { describe, expect, it } from 'vitest';

import {
  type ApiProductPricing,
  bandsProblem,
  draftProblem,
  percentToRate,
  policyBody,
  policyDraft,
  productBody,
  rateToPercent,
} from './price-list-data';

const ROW = {
  price: { id: 'p', unit_price: '650.00', effective_from: '2026-12-01' },
  typed_cost: null,
} as unknown as ApiProductPricing;

describe('pricing rules', () => {
  it('round-trips percentages without float noise', () => {
    expect(percentToRate('22')).toBe('0.2200');
    expect(percentToRate('12,5')).toBe('0.1250');
    expect(percentToRate('')).toBeNull();
    expect(rateToPercent('0.2200')).toBe('22');
    expect(rateToPercent('0.0725')).toBe('7.25');
    expect(rateToPercent(null)).toBe('');
  });

  it('starts empty when the company has chosen nothing', () => {
    const draft = policyDraft({
      basis: null,
      local_rate: null,
      imported_rate: null,
      bands: [],
      missing: ['basis', 'local_rate', 'imported_rate', 'bands'],
    });
    expect(draft).toEqual({ basis: '', localRate: '', importedRate: '', bands: [] });
    expect(policyBody(draft)).toEqual({
      basis: null,
      local_rate: null,
      imported_rate: null,
      bands: [],
    });
  });

  it('refuses bands that do not climb or leave a gap open', () => {
    expect(
      bandsProblem([
        { upTo: '', rate: '20' },
        { upTo: '700', rate: '10' },
      ]),
    ).toBe('band_open');
    expect(
      bandsProblem([
        { upTo: '700', rate: '20' },
        { upTo: '500', rate: '10' },
      ]),
    ).toBe('band_order');
    expect(bandsProblem([{ upTo: '700', rate: '' }])).toBe('band_rate');
    expect(bandsProblem([{ upTo: '-1', rate: '5' }])).toBe('band_amount');
    expect(
      bandsProblem([
        { upTo: '700', rate: '20' },
        { upTo: '', rate: '10' },
      ]),
    ).toBeNull();
    expect(draftProblem({ basis: '', localRate: '100', importedRate: '', bands: [] })).toBe(
      'rate_wrong',
    );
  });
});

describe('one product', () => {
  it('sends only what changed', () => {
    expect(productBody(ROW, '650', '')).toBeNull();
    expect(productBody(ROW, '640', '')).toEqual({ unit_price: '640' });
    expect(productBody(ROW, '650', '480,5')).toEqual({ typed_cost: '480.5' });
    expect(productBody({ ...ROW, typed_cost: '480.50' }, '650', '')).toEqual({ typed_cost: null });
  });
});
