import type { ExtractedInvoice } from './intake-data';

const sure = <T>(value: T, raw?: string) => ({ value, confidence: 0.98, rawText: raw });
const unsure = <T>(value: T, confidence: number, raw?: string) => ({
  value,
  confidence,
  rawText: raw,
});

/**
 * A photographed SAIDAL invoice as a reader might come back from it.
 *
 * It carries all three kinds of doubt on purpose, because together they
 * show how the screen is meant to be used:
 *
 *   - a smudged expiry date, read "30/11/2O27" at 71%
 *   - a batch number with an O where a zero should be, at 58%
 *   - a quantity read "17O" as 170, at 64%
 *
 * And the stated total disagrees with the lines by 9 120 DZD. That is the
 * useful part: 1 083 760 minus the first two lines leaves 378 480, which
 * over 2 280 a unit is exactly 166 — so the arithmetic does not merely say
 * something is wrong, it says the third quantity is 166 and not 170. That
 * is how an accountant actually catches an OCR error, and it is why the
 * total check cannot be left out.
 */
export const DEMO_INVOICE: ExtractedInvoice = {
  supplierName: sure('SAIDAL'),
  invoiceNumber: sure('2026-3318'),
  invoiceDate: sure('2026-12-01'),
  statedTotal: sure(1083760),
  provider: 'vision-1',
  lines: [
    {
      productLabel: sure('Amoxicilline 500 mg, boîte de 12 gélules'),
      productCode: sure('SAI-AMX-500'),
      batchNumber: sure('AMX-4471'),
      expiryDate: sure('2028-06-30'),
      quantity: sure(240),
      unitPrice: sure(1840),
    },
    {
      productLabel: sure('Paracétamol 1000 mg, boîte de 8'),
      productCode: sure('SAI-PAR-1000'),
      batchNumber: unsure('DOL-1OO2', 0.58, 'DOL-1OO2'),
      expiryDate: unsure('2027-11-30', 0.71, '30/11/2O27'),
      quantity: sure(412),
      unitPrice: sure(640),
    },
    {
      productLabel: sure('Insuline Lantus SoloStar 100 UI/ml'),
      productCode: sure('SAN-LAN-100'),
      batchNumber: sure('LAN-8812'),
      expiryDate: sure('2027-04-30'),
      quantity: unsure(170, 0.64, '17O'),
      unitPrice: sure(2280),
    },
  ],
};
