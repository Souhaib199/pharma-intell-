import { describe, expect, it } from 'vitest';

import { DEMO_INVOICE } from './demo-invoice';
import {
  type ExtractedInvoice,
  blockingFlags,
  canConfirm,
  computedTotal,
  fieldStatus,
  lineTotal,
  review,
  totalMismatch,
} from './intake-data';

const sure = <T>(value: T) => ({ value, confidence: 0.98 });
const unsure = <T>(value: T) => ({ value, confidence: 0.6 });

const line = (over = {}) => ({
  productLabel: sure('Amoxicilline 500 mg'),
  productCode: sure('SAI-AMX-500'),
  batchNumber: sure('AMX-4471'),
  expiryDate: sure('2028-06-30'),
  quantity: sure(240),
  unitPrice: sure(1840),
  ...over,
});

const invoice = (over: Partial<ExtractedInvoice> = {}): ExtractedInvoice => ({
  supplierName: sure('SAIDAL'),
  invoiceNumber: sure('2026-3318'),
  invoiceDate: sure('2026-12-01'),
  statedTotal: sure(441600),
  lines: [line()],
  provider: 'test',
  ...over,
});

describe('field confidence', () => {
  it('separates "check this" from "type this"', () => {
    expect(fieldStatus(sure('SAIDAL'))).toBe('ok');
    expect(fieldStatus(unsure('SAIDAL'))).toBe('needs_review');
    expect(fieldStatus({ value: null, confidence: 0.99 })).toBe('missing');
  });
});

describe('arithmetic', () => {
  it('is the one check the reader cannot mark itself down on', () => {
    const draft = invoice({ statedTotal: sure(500000) });
    expect(totalMismatch(draft)).toBe(-58400);
    expect(review(draft).map((flag) => flag.code)).toContain('total_mismatch');
    expect(canConfirm(draft)).toBe(false);
  });

  it('tolerates rounding on a long invoice', () => {
    const draft = invoice({ statedTotal: sure(441599.5) });
    expect(review(draft).map((flag) => flag.code)).not.toContain('total_mismatch');
  });

  it('ignores lines it cannot price', () => {
    const draft = invoice({ lines: [line(), line({ unitPrice: { value: null, confidence: 1 } })] });
    expect(computedTotal(draft)).toBe(441600);
  });

  it('is not a mismatch when the total was never read', () => {
    const draft = invoice({ statedTotal: { value: null, confidence: 1 } });
    expect(totalMismatch(draft)).toBe(null);
  });

  it('prices a line from its own two fields', () => {
    expect(lineTotal(line())).toBe(441600);
  });
});

describe('what blocks a posting', () => {
  it('blocks an unreadable expiry date, because a wrong one sells past date', () => {
    const draft = invoice({ lines: [line({ expiryDate: unsure('2028-06-30') })] });
    expect(blockingFlags(review(draft)).map((flag) => flag.code)).toContain('expiry_unreadable');
  });

  it('blocks an unreadable quantity', () => {
    const draft = invoice({ lines: [line({ quantity: unsure(240) })] });
    expect(canConfirm(draft)).toBe(false);
  });

  it('flags an unreadable batch without blocking, but says why it matters', () => {
    const draft = invoice({ lines: [line({ batchNumber: unsure('AMX-4471') })] });
    expect(review(draft).map((flag) => flag.code)).toContain('batch_unreadable');
    expect(canConfirm(draft)).toBe(true);
  });

  it('needs both the code and the name to fail before calling a line unidentified', () => {
    const one = invoice({ lines: [line({ productCode: unsure('SAI-AMX-500') })] });
    expect(review(one).map((flag) => flag.code)).not.toContain('product_unidentified');

    const both = invoice({
      lines: [
        line({
          productCode: unsure('SAI-AMX-500'),
          productLabel: unsure('Amoxicilline 500 mg'),
        }),
      ],
    });
    expect(review(both).map((flag) => flag.code)).toContain('product_unidentified');
  });

  it('blocks a document with no lines', () => {
    expect(canConfirm(invoice({ lines: [] }))).toBe(false);
  });

  it('lets a header doubt through, because the supplier is known from the order', () => {
    const draft = invoice({ supplierName: unsure('SAIDAL') });
    expect(review(draft).map((flag) => flag.code)).toContain('supplier_unclear');
    expect(canConfirm(draft)).toBe(true);
  });

  it('points a flag at the line it came from', () => {
    const draft = invoice({ lines: [line(), line({ quantity: unsure(240) })] });
    const quantity = review(draft).filter((flag) => flag.code === 'quantity_unreadable');
    expect(quantity.map((flag) => flag.lineIndex)).toEqual([1]);
  });

  it('confirms a clean document', () => {
    expect(review(invoice())).toEqual([]);
    expect(canConfirm(invoice())).toBe(true);
  });
});

describe('the demo document', () => {
  it('carries both kinds of doubt the screen exists to show', () => {
    const codes = review(DEMO_INVOICE).map((flag) => flag.code);
    expect(codes).toContain('expiry_unreadable');
    expect(codes).toContain('quantity_unreadable');
    expect(canConfirm(DEMO_INVOICE)).toBe(false);
  });

  it('disagrees with its own total by an amount that names the bad digit', () => {
    // 1 083 760 less the first two lines leaves 378 480, which over 2 280
    // a unit is exactly 166 — so the arithmetic says the third quantity is
    // 166 and not the 170 the reader offered at 64%.
    expect(totalMismatch(DEMO_INVOICE)).toBe(9120);
    const third = DEMO_INVOICE.lines[2];
    const implied =
      (DEMO_INVOICE.statedTotal.value! - 240 * 1840 - 412 * 640) / third.unitPrice.value!;
    expect(implied).toBe(166);
  });
});
