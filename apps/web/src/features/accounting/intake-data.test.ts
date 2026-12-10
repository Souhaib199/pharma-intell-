import { describe, expect, it } from 'vitest';

import { DEMO_INVOICE } from './demo-invoice';
import { toDraftPayload } from './adapters';
import { fieldStatus, lineTotal, needsAttention } from './intake-data';

/**
 * What the browser is still responsible for: deciding how a cell is drawn,
 * and sending the draft in a shape the server can check.
 *
 * Which flags a draft earns and whether it may be confirmed is the
 * server's answer now, and is tested against the endpoint in
 * tests/test_supplier_invoice_review.py.
 */

const sure = <T>(value: T) => ({ value, confidence: 0.98 });
const unsure = <T>(value: T) => ({ value, confidence: 0.6 });

describe('how a cell is drawn', () => {
  it('separates "check this" from "type this"', () => {
    expect(fieldStatus(sure('SAIDAL'))).toBe('ok');
    expect(fieldStatus(unsure('SAIDAL'))).toBe('needs_review');
    expect(fieldStatus({ value: null, confidence: 0.99 })).toBe('missing');
  });

  it('treats a doubtful value and a missing one as both wanting attention', () => {
    expect(needsAttention(sure('SAIDAL'))).toBe(false);
    expect(needsAttention(unsure('SAIDAL'))).toBe(true);
    expect(needsAttention({ value: null, confidence: 1 })).toBe(true);
  });
});

describe('a line total', () => {
  it('multiplies what is there', () => {
    expect(lineTotal({ ...DEMO_INVOICE.lines[0], quantity: sure(10), unitPrice: sure(620) })).toBe(
      6200,
    );
  });

  it('is unknown rather than zero when a figure is missing', () => {
    expect(
      lineTotal({
        ...DEMO_INVOICE.lines[0],
        quantity: { value: null, confidence: 0.4 },
      }),
    ).toBeNull();
  });
});

describe('the draft sent for checking', () => {
  it('sends a confidence only where there is a doubt', () => {
    // A person typing has read the document. Sending 1.0 for every field
    // would be noise, and sending nothing would make a scan look certain.
    const payload = toDraftPayload({
      supplierName: { value: 'SAIDAL', confidence: 1 },
      invoiceNumber: { value: '2026-3318', confidence: 1 },
      invoiceDate: { value: '2026-12-01', confidence: 1 },
      statedTotal: { value: 74400, confidence: 1 },
      lines: [
        {
          productLabel: { value: 'Amoxicilline 500 mg', confidence: 1 },
          productCode: { value: 'SAI-AMX-500', confidence: 1 },
          batchNumber: { value: 'AMX-4471', confidence: 0.52 },
          expiryDate: { value: '2028-06-30', confidence: 1 },
          quantity: { value: 120, confidence: 1 },
          unitPrice: { value: 620, confidence: 1 },
        },
      ],
      provider: 'manual',
    });

    expect(payload.confidence).toEqual({});
    expect(payload.lines[0].confidence).toEqual({ batch_number: 0.52 });
  });

  it('carries every field the server checks', () => {
    const payload = toDraftPayload(DEMO_INVOICE);
    expect(payload.supplier_name).toBe(DEMO_INVOICE.supplierName.value);
    expect(payload.stated_total).toBe(DEMO_INVOICE.statedTotal.value);
    expect(payload.lines).toHaveLength(DEMO_INVOICE.lines.length);
    expect(payload.lines[0]).toHaveProperty('expiry_date');
    expect(payload.lines[0]).toHaveProperty('unit_price');
  });
});
