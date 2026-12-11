import { describe, expect, it } from 'vitest';

import {
  type ApiOpeningBalance,
  templateCsv,
  toBalance,
  toReport,
  totalsByBucket,
} from './import-data';

describe('an import report', () => {
  it('lists row problems by line, then by column', () => {
    const report = toReport({
      id: 'i',
      kind: 'catalogue',
      status: 'invalid',
      filename: 'catalogue.csv',
      row_count: 3,
      error_count: 3,
      file_errors: [],
      created_at: '2026-12-11T10:00:00Z',
      errors: [
        { row_number: 4, field: 'product_code', message: 'missing' },
        { row_number: 2, field: 'unit', message: 'unknown unit' },
        { row_number: 2, field: 'commercial_name', message: 'missing' },
      ],
    });
    expect(report.errors.map((e) => `${e.row}:${e.field}`)).toEqual([
      '2:commercial_name',
      '2:unit',
      '4:product_code',
    ]);
  });

  it('reads a list entry, which carries no row problems', () => {
    const report = toReport({
      id: 'i',
      kind: 'opening_stock',
      status: 'committed',
      filename: 'stock.csv',
      row_count: 10,
      error_count: 0,
      file_errors: [],
      created_at: '2026-12-11T10:00:00Z',
    });
    expect(report.errors).toEqual([]);
  });
});

describe('a blank file', () => {
  it('opens in Excel as UTF-8 with the columns in their own cells', () => {
    const csv = templateCsv(['product_code', 'commercial_name'], ['barcode']);
    expect(csv.startsWith('﻿')).toBe(true);
    expect(csv.slice(1)).toBe('product_code;commercial_name;barcode\r\n');
  });
});

describe('opening balances', () => {
  const balance = (bucket: string, amount: string): ApiOpeningBalance => ({
    id: bucket + amount,
    pharmacy_code: 'PH-1',
    pharmacy_name: 'Pharmacie',
    document_number: 'F-1',
    due_date: '2026-10-01',
    amount,
    currency_code: 'DZD',
    state: 'overdue',
    days_overdue: 10,
    aging_bucket: bucket,
  });

  it('adds each balance to its ageing bucket, and every bucket shows', () => {
    const totals = totalsByBucket(
      [balance('1_30', '1000.50'), balance('1_30', '200'), balance('90_plus', '75')].map(toBalance),
    );
    expect(totals).toEqual({ current: 0, '1_30': 1200.5, '31_60': 0, '61_90': 0, '90_plus': 75 });
  });
});
