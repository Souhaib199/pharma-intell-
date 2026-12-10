/**
 * The shapes a supplier-invoice draft takes on screen, and the helpers
 * that decide how a cell is drawn.
 *
 * The checking itself — the arithmetic, which doubts block a draft, what
 * counts as read with confidence — is in
 * `app/domains/purchasing/intake.py` and reached through
 * POST /supplier-invoices/review. It was mirrored here, and a second
 * implementation of the rule that decides whether a wrong expiry date
 * reaches a shelf is not a mirror worth keeping.
 *
 * Nothing here posts anything. A draft is a draft, and the screen's only
 * job is to make the doubts impossible to miss.
 */

/** Matches the server's REVIEW_THRESHOLD; the review response restates it. */
export const REVIEW_THRESHOLD = 0.9;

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

/**
 * Flag codes, as the server emits them. Listed here only so the screen can
 * map one to a label and a column; what raises them is server-side, in
 * `app/domains/purchasing/intake.py`.
 */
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
