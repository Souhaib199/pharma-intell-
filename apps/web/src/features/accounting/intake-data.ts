/**
 * Invoice extraction review, mirrored from
 * `app/domains/purchasing/intake.py`.
 *
 * Nothing here posts anything. An extraction is a draft, and the screen's
 * only job is to make the machine's doubts impossible to miss: a wrong
 * expiry date is a batch that sells past its date, and a wrong quantity is
 * an invoice dispute.
 */

export const REVIEW_THRESHOLD = 0.9;
export const TOTAL_TOLERANCE = 1;

export type FieldStatus = 'ok' | 'needs_review' | 'missing';

export type Extracted<T> = {
  value: T | null;
  confidence: number;
  /** What the machine actually read. "1l0" as 110 is obvious to a person. */
  rawText?: string;
};

export function fieldStatus(field: Extracted<unknown>): FieldStatus {
  if (field.value === null) return 'missing';
  return field.confidence >= REVIEW_THRESHOLD ? 'ok' : 'needs_review';
}

export function needsAttention(field: Extracted<unknown>): boolean {
  return fieldStatus(field) !== 'ok';
}

export type ExtractedLine = {
  productLabel: Extracted<string>;
  productCode: Extracted<string>;
  batchNumber: Extracted<string>;
  expiryDate: Extracted<string>;
  quantity: Extracted<number>;
  unitPrice: Extracted<number>;
};

export type ExtractedInvoice = {
  supplierName: Extracted<string>;
  invoiceNumber: Extracted<string>;
  invoiceDate: Extracted<string>;
  statedTotal: Extracted<number>;
  lines: ExtractedLine[];
  provider: string;
};

export function lineFields(line: ExtractedLine): Extracted<unknown>[] {
  return [
    line.productLabel,
    line.productCode,
    line.batchNumber,
    line.expiryDate,
    line.quantity,
    line.unitPrice,
  ];
}

export function lineTotal(line: ExtractedLine): number | null {
  if (line.quantity.value === null || line.unitPrice.value === null) return null;
  return Math.round(line.unitPrice.value * line.quantity.value * 100) / 100;
}

export function computedTotal(invoice: ExtractedInvoice): number {
  return invoice.lines.reduce((sum, line) => sum + (lineTotal(line) ?? 0), 0);
}

export function totalMismatch(invoice: ExtractedInvoice): number | null {
  if (invoice.statedTotal.value === null) return null;
  return Math.round((computedTotal(invoice) - invoice.statedTotal.value) * 100) / 100;
}

export type FlagCode =
  | 'no_lines'
  | 'supplier_unclear'
  | 'invoice_number_unclear'
  | 'invoice_date_unclear'
  | 'expiry_unreadable'
  | 'quantity_unreadable'
  | 'batch_unreadable'
  | 'product_unidentified'
  | 'total_mismatch';

export type Flag = { code: FlagCode; lineIndex: number | null };

/** The flags that must be edited rather than waved through. */
export const BLOCKING: FlagCode[] = [
  'expiry_unreadable',
  'quantity_unreadable',
  'total_mismatch',
  'no_lines',
];

export function review(invoice: ExtractedInvoice): Flag[] {
  const flags: Flag[] = [];
  if (invoice.lines.length === 0) flags.push({ code: 'no_lines', lineIndex: null });

  const headers: [Extracted<unknown>, FlagCode][] = [
    [invoice.supplierName, 'supplier_unclear'],
    [invoice.invoiceNumber, 'invoice_number_unclear'],
    [invoice.invoiceDate, 'invoice_date_unclear'],
  ];
  for (const [field, code] of headers) {
    if (needsAttention(field)) flags.push({ code, lineIndex: null });
  }

  invoice.lines.forEach((line, index) => {
    if (needsAttention(line.expiryDate)) {
      flags.push({ code: 'expiry_unreadable', lineIndex: index });
    }
    if (needsAttention(line.quantity)) {
      flags.push({ code: 'quantity_unreadable', lineIndex: index });
    }
    if (needsAttention(line.batchNumber)) {
      flags.push({ code: 'batch_unreadable', lineIndex: index });
    }
    // Either the code or the name is enough to match a catalogue entry, so
    // flagging on one alone sends the accountant chasing readable lines.
    if (needsAttention(line.productCode) && needsAttention(line.productLabel)) {
      flags.push({ code: 'product_unidentified', lineIndex: index });
    }
  });

  const mismatch = totalMismatch(invoice);
  if (mismatch !== null && Math.abs(mismatch) > TOTAL_TOLERANCE) {
    flags.push({ code: 'total_mismatch', lineIndex: null });
  }
  return flags;
}

export function blockingFlags(flags: Flag[]): Flag[] {
  return flags.filter((flag) => BLOCKING.includes(flag.code));
}

export function canConfirm(invoice: ExtractedInvoice): boolean {
  return blockingFlags(review(invoice)).length === 0;
}
