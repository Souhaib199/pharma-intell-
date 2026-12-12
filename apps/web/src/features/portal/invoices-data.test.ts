import { describe, expect, it } from 'vitest';

import {
  type ApiPortalInvoice,
  invoiceState,
  isOverdue,
  localDay,
  sortForPharmacy,
} from './invoices-data';

function invoice(over: Partial<ApiPortalInvoice>): ApiPortalInvoice {
  return {
    id: 'i',
    invoice_number: 'FAC-1',
    order_number: 'CMD-1',
    status: 'issued',
    currency_code: 'DZD',
    grand_total: '1000.00',
    amount_paid: '0.00',
    outstanding: '1000.00',
    issue_date: '2026-11-01',
    due_date: '2026-12-10',
    lines: [],
    payments: [],
    ...over,
  };
}

const TODAY = '2026-12-10';

describe('portal invoices', () => {
  it('is not late on its due day, only after it', () => {
    expect(isOverdue(invoice({}), TODAY)).toBe(false);
    expect(isOverdue(invoice({ due_date: '2026-12-09' }), TODAY)).toBe(true);
  });

  it('is never late once nothing is owed or it was cancelled', () => {
    const past = { due_date: '2026-11-01' };
    expect(isOverdue(invoice({ ...past, status: 'paid', outstanding: '0.00' }), TODAY)).toBe(false);
    expect(isOverdue(invoice({ ...past, status: 'void' }), TODAY)).toBe(false);
  });

  it('gives each invoice one of the words a pharmacist reads', () => {
    expect(invoiceState(invoice({}), TODAY)).toBe('to_pay');
    expect(invoiceState(invoice({ status: 'partially_paid', outstanding: '400.00' }), TODAY)).toBe(
      'part_paid',
    );
    expect(invoiceState(invoice({ status: 'partially_paid', due_date: '2026-12-01' }), TODAY)).toBe(
      'overdue',
    );
    expect(invoiceState(invoice({ status: 'paid', outstanding: '0.00' }), TODAY)).toBe('paid');
    expect(invoiceState(invoice({ status: 'void' }), TODAY)).toBe('cancelled');
  });

  it('puts late invoices first, then what is due, then what is settled', () => {
    const sorted = sortForPharmacy(
      [
        invoice({ id: 'paid-old', status: 'paid', outstanding: '0', issue_date: '2026-10-01' }),
        invoice({ id: 'due-later', due_date: '2026-12-30' }),
        invoice({ id: 'paid-new', status: 'paid', outstanding: '0', issue_date: '2026-11-20' }),
        invoice({ id: 'late', due_date: '2026-12-01' }),
        invoice({ id: 'due-soon', due_date: '2026-12-12' }),
      ],
      TODAY,
    );
    expect(sorted.map((item) => item.id)).toEqual([
      'late',
      'due-soon',
      'due-later',
      'paid-new',
      'paid-old',
    ]);
  });

  it('reads today from the local calendar', () => {
    expect(localDay(new Date(2026, 0, 5, 23, 30))).toBe('2026-01-05');
  });
});
