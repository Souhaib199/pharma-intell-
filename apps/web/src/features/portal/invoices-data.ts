/**
 * What the pharmacy sees of what it owes.
 *
 * The server already sends each invoice with what was paid and what is left,
 * and leaves drafts out. This file only decides the two things the screen
 * needs that the server does not send: whether an invoice is late, and which
 * of the four words a pharmacist sees for its status.
 *
 * No tax here. Invoices carry no TVA until the accountant gives the rules,
 * and the total the server sends is the total the pharmacy owes.
 */

export type ApiPortalInvoiceLine = {
  product_code: string;
  product_name: string;
  quantity: number;
  unit_price: string;
  line_total: string;
};

export type ApiPortalInvoicePayment = {
  payment_number: string;
  amount: string;
  created_at: string;
};

export type ApiPortalInvoice = {
  id: string;
  invoice_number: string;
  order_number: string;
  status: string;
  currency_code: string;
  grand_total: string;
  amount_paid: string;
  outstanding: string;
  issue_date: string | null;
  due_date: string;
  lines: ApiPortalInvoiceLine[];
  payments: ApiPortalInvoicePayment[];
};

export type ApiPortalInvoicePage = {
  items: ApiPortalInvoice[];
  page: number;
  page_size: number;
  total: number;
};

export type ApiPortalFinance = {
  currency_code: string;
  outstanding: string;
  overdue: string;
  unpaid_invoice_count: number;
  overdue_invoice_count: number;
};

/** What the pharmacist reads on the badge. */
export type InvoiceState = 'to_pay' | 'part_paid' | 'paid' | 'overdue' | 'cancelled';

/** Today as the pharmacy's own calendar day, not UTC's. */
export function localDay(now: Date = new Date()): string {
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function owes(invoice: ApiPortalInvoice): boolean {
  return Number(invoice.outstanding) > 0;
}

/**
 * Late means money is still owed and the due day has passed. The due day
 * itself is not late: the server counts it the same way.
 */
export function isOverdue(invoice: ApiPortalInvoice, today: string): boolean {
  if (invoice.status !== 'issued' && invoice.status !== 'partially_paid') return false;
  return owes(invoice) && invoice.due_date.slice(0, 10) < today;
}

export function invoiceState(invoice: ApiPortalInvoice, today: string): InvoiceState {
  if (invoice.status === 'void') return 'cancelled';
  if (invoice.status === 'paid' || !owes(invoice)) return 'paid';
  if (isOverdue(invoice, today)) return 'overdue';
  return invoice.status === 'partially_paid' ? 'part_paid' : 'to_pay';
}

/**
 * Unpaid first, the most urgent at the top: late ones by due day, then the
 * rest by due day, then everything settled, newest first.
 */
export function sortForPharmacy(invoices: ApiPortalInvoice[], today: string): ApiPortalInvoice[] {
  const rank = (invoice: ApiPortalInvoice) => {
    const state = invoiceState(invoice, today);
    return state === 'overdue' ? 0 : state === 'to_pay' || state === 'part_paid' ? 1 : 2;
  };
  return [...invoices].sort((a, b) => {
    const byRank = rank(a) - rank(b);
    if (byRank !== 0) return byRank;
    if (rank(a) < 2) return a.due_date.localeCompare(b.due_date);
    return (b.issue_date ?? '').localeCompare(a.issue_date ?? '');
  });
}
