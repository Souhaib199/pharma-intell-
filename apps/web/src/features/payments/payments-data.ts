/**
 * Money a pharmacy pays in, and the invoices it settles.
 *
 * Amounts are worked in whole centimes: a cheque split across six invoices
 * must add up to the cheque, not to the cheque give or take a float. The
 * server checks every allocation again; this only keeps the form honest
 * before anything is sent.
 */

export type ApiCustomerBalance = {
  pharmacy_id: string;
  pharmacy_code: string;
  pharmacy_name: string;
  currency_code: string;
  total_invoiced: string;
  total_paid: string;
  outstanding: string;
  overdue: string;
  open_invoice_count: number;
};

export type ApiReceivablesSummary = {
  currency_code: string;
  outstanding: string;
  overdue: string;
  customers_with_balance: number;
  overdue_invoice_count: number;
};

export type ApiOpenInvoice = {
  id: string;
  invoice_number: string;
  order_number: string;
  status: string;
  currency_code: string;
  grand_total: string;
  outstanding: string;
  overdue: boolean;
  issue_date: string | null;
  due_date: string;
};

export type ApiPayment = {
  id: string;
  payment_number: string;
  amount: string;
  amount_unallocated: string;
  payment_method: PaymentMethod;
  payment_date: string;
  external_reference: string | null;
  allocations: { invoice_id: string; invoice_number: string; amount: string }[];
};

/** Driver collection is left out on purpose until it is agreed how it works. */
export const PAYMENT_METHODS = ['cash', 'cheque', 'bank_transfer'] as const;
export type PaymentMethod = (typeof PAYMENT_METHODS)[number] | 'other';

export function centimes(amount: string): number {
  return Math.round(Number(amount) * 100);
}

export function fromCentimes(value: number): string {
  return (value / 100).toFixed(2);
}

/**
 * What the accountant typed, in centimes, or null when it is not an amount.
 * Accepts "12 500,50" as written in Algeria and "12500.50" as typed on a
 * keypad; refuses anything with more than two decimals.
 */
export function parseAmount(text: string): number | null {
  const cleaned = text.replace(/[\s\u00a0\u202f]/g, '').replace(',', '.');
  if (!/^\d+(\.\d{1,2})?$/.test(cleaned)) return null;
  const value = Math.round(Number(cleaned) * 100);
  return value > 0 ? value : null;
}

/** Invoices that can still take money, the one due first at the top. */
export function openInvoices(invoices: readonly ApiOpenInvoice[]): ApiOpenInvoice[] {
  return invoices
    .filter(
      (item) =>
        (item.status === 'issued' || item.status === 'partially_paid') &&
        centimes(item.outstanding) > 0,
    )
    .sort(
      (a, b) =>
        a.due_date.localeCompare(b.due_date) ||
        (a.issue_date ?? '').localeCompare(b.issue_date ?? '') ||
        a.invoice_number.localeCompare(b.invoice_number),
    );
}

/** The payment spread over the invoices, oldest first, as far as it goes. */
export function fillOldestFirst(
  amount: number,
  invoices: readonly ApiOpenInvoice[],
): Record<string, number> {
  const split: Record<string, number> = {};
  let left = amount;
  for (const invoice of invoices) {
    if (left <= 0) break;
    const take = Math.min(left, centimes(invoice.outstanding));
    if (take > 0) split[invoice.id] = take;
    left -= take;
  }
  return split;
}

export type AllocationProblem = 'over_payment' | 'over_invoice' | null;

export function allocationProblem(
  amount: number,
  split: Record<string, number>,
  invoices: readonly ApiOpenInvoice[],
): AllocationProblem {
  const total = Object.values(split).reduce((sum, value) => sum + value, 0);
  if (total > amount) return 'over_payment';
  if (invoices.some((item) => (split[item.id] ?? 0) > centimes(item.outstanding))) {
    return 'over_invoice';
  }
  return null;
}

/** What stays on the pharmacy's account as credit once the split is saved. */
export function leftOver(amount: number, split: Record<string, number>): number {
  return amount - Object.values(split).reduce((sum, value) => sum + value, 0);
}

export function paymentBody(input: {
  pharmacyId: string;
  currency: string;
  amount: number;
  method: PaymentMethod;
  date: string;
  reference: string;
  note: string;
  split: Record<string, number>;
}) {
  return {
    pharmacy_id: input.pharmacyId,
    amount: fromCentimes(input.amount),
    currency_code: input.currency,
    payment_method: input.method,
    payment_date: input.date,
    external_reference: input.reference.trim() || null,
    note: input.note.trim() || null,
    allocations: Object.entries(input.split)
      .filter(([, value]) => value > 0)
      .map(([invoiceId, value]) => ({ invoice_id: invoiceId, amount: fromCentimes(value) })),
  };
}
