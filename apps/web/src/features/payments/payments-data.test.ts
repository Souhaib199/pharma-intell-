import { describe, expect, it } from 'vitest';

import {
  type ApiOpenInvoice,
  allocationProblem,
  fillOldestFirst,
  leftOver,
  openInvoices,
  parseAmount,
  paymentBody,
} from './payments-data';

function invoice(id: string, due: string, outstanding: string, status = 'issued'): ApiOpenInvoice {
  return {
    id,
    invoice_number: `FAC-${id}`,
    order_number: `ORD-${id}`,
    status,
    currency_code: 'DZD',
    grand_total: outstanding,
    outstanding,
    overdue: false,
    issue_date: due,
    due_date: due,
  };
}

describe('payments', () => {
  it('reads amounts as people type them, and refuses the rest', () => {
    expect(parseAmount('12 500,50')).toBe(1250050);
    expect(parseAmount('12500.5')).toBe(1250050);
    expect(parseAmount('1.234')).toBeNull();
    expect(parseAmount('0')).toBeNull();
    expect(parseAmount('abc')).toBeNull();
  });

  it('lists only invoices that can take money, the one due first on top', () => {
    const list = openInvoices([
      invoice('b', '2027-02-01', '100.00'),
      invoice('a', '2027-01-01', '50.00', 'partially_paid'),
      invoice('c', '2026-12-01', '10.00', 'paid'),
      invoice('d', '2026-12-01', '10.00', 'draft'),
    ]);
    expect(list.map((item) => item.id)).toEqual(['a', 'b']);
  });

  it('spreads a payment oldest first and keeps what is left as credit', () => {
    const list = [invoice('a', '2027-01-01', '50.00'), invoice('b', '2027-02-01', '100.00')];
    expect(fillOldestFirst(7000, list)).toEqual({ a: 5000, b: 2000 });
    const all = fillOldestFirst(20000, list);
    expect(all).toEqual({ a: 5000, b: 10000 });
    expect(leftOver(20000, all)).toBe(5000);
  });

  it('says when the split no longer fits the payment or an invoice', () => {
    const list = [invoice('a', '2027-01-01', '50.00')];
    expect(allocationProblem(4000, { a: 5000 }, list)).toBe('over_payment');
    expect(allocationProblem(9000, { a: 6000 }, list)).toBe('over_invoice');
    expect(allocationProblem(5000, { a: 5000 }, list)).toBeNull();
  });

  it('sends the split with the payment, leaving out empty rows', () => {
    expect(
      paymentBody({
        pharmacyId: 'p',
        currency: 'DZD',
        amount: 7000,
        method: 'cheque',
        date: '2026-12-12',
        reference: ' 0001 ',
        note: '',
        split: { a: 5000, b: 0 },
      }),
    ).toEqual({
      pharmacy_id: 'p',
      amount: '70.00',
      currency_code: 'DZD',
      payment_method: 'cheque',
      payment_date: '2026-12-12',
      external_reference: '0001',
      note: null,
      allocations: [{ invoice_id: 'a', amount: '50.00' }],
    });
  });
});
