/**
 * Loading a house's existing data from files.
 *
 * Every upload is a dry run first: the server checks each row and applies
 * nothing. Only a clean file can be applied, all rows or none.
 */

export type ImportKind =
  'catalogue' | 'suppliers' | 'opening_stock' | 'pharmacies' | 'opening_receivables';
export type ImportStatus = 'validated' | 'invalid' | 'committed' | 'discarded';

/** In the order a house loads them: each file may need the ones before it. */
export const KINDS: readonly ImportKind[] = [
  'catalogue',
  'suppliers',
  'opening_stock',
  'pharmacies',
  'opening_receivables',
];

/** Mirrors the server's table: who may load each kind, and who may read about it. */
export const WRITE_PERMISSION: Record<ImportKind, string> = {
  catalogue: 'products.manage',
  opening_stock: 'inventory.adjust',
  opening_receivables: 'invoices.manage',
  pharmacies: 'pharmacies.manage',
  suppliers: 'suppliers.manage',
};

export const READ_PERMISSION: Record<ImportKind, string> = {
  catalogue: 'products.read',
  opening_stock: 'inventory.read',
  opening_receivables: 'invoices.read',
  pharmacies: 'pharmacies.read',
  suppliers: 'suppliers.read',
};

export type RowError = { row: number; field: string | null; message: string };

export type ImportReport = {
  id: string;
  kind: ImportKind;
  status: ImportStatus;
  filename: string;
  rowCount: number;
  errorCount: number;
  fileErrors: string[];
  createdAt: string;
  errors: RowError[];
};

export type ApiImport = {
  id: string;
  kind: ImportKind;
  status: ImportStatus;
  filename: string;
  row_count: number;
  error_count: number;
  file_errors: string[];
  created_at: string;
  errors?: { row_number: number; field: string | null; message: string }[];
};

export function toReport(raw: ApiImport): ImportReport {
  return {
    id: raw.id,
    kind: raw.kind,
    status: raw.status,
    filename: raw.filename,
    rowCount: raw.row_count,
    errorCount: raw.error_count,
    fileErrors: raw.file_errors,
    createdAt: raw.created_at,
    errors: (raw.errors ?? [])
      .map((error) => ({ row: error.row_number, field: error.field, message: error.message }))
      .sort((a, b) => a.row - b.row || (a.field ?? '').localeCompare(b.field ?? '')),
  };
}

/**
 * A blank file with the right header, so nobody has to type column names.
 * Semicolons, because that is what Excel writes in a French or Arabic
 * locale, and the byte-order mark so Excel opens it as UTF-8.
 */
export function templateCsv(required: readonly string[], optional: readonly string[]): string {
  return `\uFEFF${[...required, ...optional].join(';')}\r\n`;
}

export type OpeningBalance = {
  id: string;
  pharmacyCode: string;
  pharmacyName: string;
  documentNumber: string;
  dueDate: string;
  amount: number;
  currency: string;
  state: string;
  daysOverdue: number;
  bucket: string;
};

export type ApiOpeningBalance = {
  id: string;
  pharmacy_code: string;
  pharmacy_name: string;
  document_number: string;
  due_date: string;
  amount: string | number;
  currency_code: string;
  state: string;
  days_overdue: number;
  aging_bucket: string;
};

export function toBalance(raw: ApiOpeningBalance): OpeningBalance {
  const amount = Number.parseFloat(String(raw.amount));
  return {
    id: raw.id,
    pharmacyCode: raw.pharmacy_code,
    pharmacyName: raw.pharmacy_name,
    documentNumber: raw.document_number,
    dueDate: raw.due_date,
    amount: Number.isFinite(amount) ? amount : 0,
    currency: raw.currency_code,
    state: raw.state,
    daysOverdue: raw.days_overdue,
    bucket: raw.aging_bucket,
  };
}

export const BUCKETS = ['current', '1_30', '31_60', '61_90', '90_plus'] as const;

/** Totals per ageing bucket, in the order an accountant reads them. */
export function totalsByBucket(items: readonly OpeningBalance[]): Record<string, number> {
  const totals: Record<string, number> = Object.fromEntries(BUCKETS.map((b) => [b, 0]));
  for (const item of items) totals[item.bucket] = (totals[item.bucket] ?? 0) + item.amount;
  return totals;
}
