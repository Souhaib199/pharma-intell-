import { describe, expect, it } from 'vitest';

import {
  CATALOGUE,
  PRICE_MAX,
  applyFilters,
  emptyFilters,
  isOpenMax,
  priceToSlider,
  sliderToPrice,
} from './catalogue-data';

describe('price scale', () => {
  it('gives the crowded low end half of the track', () => {
    // Most of the catalogue sits under 2 000 DZD, so it gets half the travel.
    expect(sliderToPrice(0)).toBe(0);
    expect(sliderToPrice(0.5)).toBe(2_000);
    expect(sliderToPrice(0.8)).toBe(10_000);
    expect(sliderToPrice(1)).toBe(PRICE_MAX);
  });

  it('does not bunch ordinary prices into the first sliver of the track', () => {
    // A linear 0..100 000 scale would put 1 000 DZD at 1% of the track.
    expect(priceToSlider(1_000)).toBeCloseTo(0.25, 2);
    expect(priceToSlider(2_000)).toBeCloseTo(0.5, 2);
  });

  it('round-trips a price to within one snap step', () => {
    // sliderToPrice snaps to values a person would type: 10 DZD below 2 000,
    // 100 below 10 000, 1 000 above. A round trip lands inside that step.
    const step = (price: number) => (price < 2_000 ? 10 : price < 10_000 ? 100 : 1_000);
    for (const price of [0, 300, 850, 1_480, 3_250, 9_000, 42_000, PRICE_MAX]) {
      const back = sliderToPrice(priceToSlider(price));
      expect(Math.abs(back - price)).toBeLessThanOrEqual(step(price));
    }
  });

  it('treats the top of the range as open, not as a cap', () => {
    expect(isOpenMax(PRICE_MAX)).toBe(true);
    expect(isOpenMax(99_000)).toBe(false);
  });

  it('never hides an expensive product when the maximum is open', () => {
    const filters = { ...emptyFilters(), priceMin: 0, priceMax: PRICE_MAX };
    expect(applyFilters(CATALOGUE, filters)).toHaveLength(CATALOGUE.length);
  });
});

describe('applyFilters', () => {
  it('combines groups with AND and options within a group with OR', () => {
    const filters = emptyFilters();
    filters.therapeutic.add('antibio');
    filters.generic = true;
    const result = applyFilters(CATALOGUE, filters);
    expect(result.every((p) => p.therapeutic === 'antibio' && p.generic)).toBe(true);
    // Augmentin is an antibiotic but a brand, so it must be excluded.
    expect(result.find((p) => p.code === 'AUGMEN1')).toBeUndefined();
  });

  it('searches name, strength, laboratory and code', () => {
    expect(applyFilters(CATALOGUE, emptyFilters(), 'saidal').length).toBeGreaterThan(0);
    expect(applyFilters(CATALOGUE, emptyFilters(), 'INSUGLA')).toHaveLength(1);
  });

  it('excludes out-of-stock products once an availability filter is set', () => {
    const filters = emptyFilters();
    filters.availability.add('in');
    expect(applyFilters(CATALOGUE, filters).every((p) => p.stock === 'in')).toBe(true);
  });

  it('filters on the discounted price, not the list price', () => {
    // Azithromycine is 640 with 15% off, so 544. A ceiling of 600 keeps it.
    const filters = { ...emptyFilters(), priceMin: 0, priceMax: 600 };
    const codes = applyFilters(CATALOGUE, filters).map((p) => p.code);
    expect(codes).toContain('AZITHRO');
  });
});
