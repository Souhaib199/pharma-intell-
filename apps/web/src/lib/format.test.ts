import { describe, expect, it } from 'vitest';

import { dateTime, duration, pct } from './format';

describe('duration', () => {
  it('reads in minutes under an hour and never rounds to zero', () => {
    expect(duration(90_000)).toBe('2 min');
    expect(duration(1_000)).toBe('1 min');
    expect(duration(0)).toBe('1 min');
  });

  it('reads in hours up to two days', () => {
    expect(duration(3_600_000)).toBe('1 h');
    expect(duration(3_600_000 * 2 + 1_500_000)).toBe('2 h');
    expect(duration(3_600_000 * 2 + 1_900_000)).toBe('3 h');
    expect(duration(3_600_000 * 47)).toBe('47 h');
  });

  it('reads in days past that', () => {
    expect(duration(3_600_000 * 48)).toBe('2 d');
    expect(duration(3_600_000 * 52)).toBe('2 d 4 h');
  });

  it('takes its units from the reader, so no French abbreviation lands in an Arabic sentence', () => {
    const arabic = { min: 'د', hour: 'سا', day: 'يوم' };
    expect(duration(3_600_000 * 52, arabic)).toBe('2 يوم 4 سا');
    expect(duration(90_000, arabic)).toBe('2 د');
  });

  it('is sign-blind, because the caller decides late from early', () => {
    expect(duration(-3_600_000)).toBe(duration(3_600_000));
  });
});

describe('dateTime', () => {
  const stamp = '2026-03-01T20:52:00Z';

  it('is one unambiguous shape, not a locale pattern', () => {
    expect(dateTime(stamp)).toMatch(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/);
  });

  it('carries no strong right-to-left character that bidi would split on', () => {
    // U+060C is the Arabic comma the ar-DZ pattern used, and it is exactly
    // what tore "2026/12/09, 17:23" into "0917:23 ,2026/12/".
    expect(dateTime(stamp)).not.toMatch(/[\u0600-\u06FF\u200F]/);
  });

  it('drops seconds and the 12-hour clock', () => {
    expect(dateTime(stamp)).not.toMatch(/:\d\d:\d\d/);
    expect(dateTime(stamp)).not.toMatch(/AM|PM/i);
  });
});

describe('pct', () => {
  it('drops a trailing zero so whole percentages read as whole', () => {
    expect(pct(0.22)).toBe('22%');
    expect(pct(0.1)).toBe('10%');
  });

  it('keeps one decimal where the business decision differs', () => {
    expect(pct(0.115)).toBe('11.5%');
  });

  it('does not show noise from a multiplication', () => {
    expect(pct(0.11000000000000001)).toBe('11%');
  });

  it('handles zero and one', () => {
    expect(pct(0)).toBe('0%');
    expect(pct(1)).toBe('100%');
  });
});
