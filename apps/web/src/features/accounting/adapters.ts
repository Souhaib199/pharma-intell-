import type { ExtractedInvoice } from './intake-data';

/**
 * The supplier-invoice draft, in the shape the server checks.
 *
 * Confidence is sent per field and only where it is below certainty: an
 * absent entry means the value was typed by somebody who read the
 * document, which is exactly what certainty means here. When an extractor
 * is plugged in behind the port it fills the same maps with real numbers.
 */

export type ReviewFlag = {
  code: string;
  message: string;
  line_index: number | null;
  blocking: boolean;
};

export type ReviewReport = {
  computed_total: string;
  stated_total: string | null;
  difference: string | null;
  line_totals: { line_index: number; line_total: string | null }[];
  flags: ReviewFlag[];
  blocking_count: number;
  can_confirm_without_edits: boolean;
  review_threshold: string;
};

/** Only certainties below 1 are worth sending; the rest is the default. */
function doubts(entries: [string, number][]): Record<string, number> {
  return Object.fromEntries(entries.filter(([, confidence]) => confidence < 1));
}

export function toDraftPayload(invoice: ExtractedInvoice) {
  return {
    supplier_name: invoice.supplierName.value,
    invoice_number: invoice.invoiceNumber.value,
    invoice_date: invoice.invoiceDate.value,
    stated_total: invoice.statedTotal.value,
    confidence: doubts([
      ['supplier_name', invoice.supplierName.confidence],
      ['invoice_number', invoice.invoiceNumber.confidence],
      ['invoice_date', invoice.invoiceDate.confidence],
      ['stated_total', invoice.statedTotal.confidence],
    ]),
    lines: invoice.lines.map((line) => ({
      product_label: line.productLabel.value,
      product_code: line.productCode.value,
      batch_number: line.batchNumber.value,
      expiry_date: line.expiryDate.value,
      quantity: line.quantity.value,
      unit_price: line.unitPrice.value,
      confidence: doubts([
        ['product_label', line.productLabel.confidence],
        ['product_code', line.productCode.confidence],
        ['batch_number', line.batchNumber.confidence],
        ['expiry_date', line.expiryDate.confidence],
        ['quantity', line.quantity.confidence],
        ['unit_price', line.unitPrice.confidence],
      ]),
    })),
    provider: invoice.provider,
  };
}
