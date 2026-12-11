/**
 * An order taken by the desk, usually on the telephone.
 *
 * Money is added up in whole centimes, because the price arrives as a
 * decimal string and a float sum of forty lines is not a total anyone signs.
 * The server prices the order again on its own; this total is what the
 * person on the phone reads out before placing it.
 */

export type EntryLine = {
  productId: string;
  code: string;
  name: string;
  /** Today's selling price, as the server sent it. */
  price: string;
  quantity: number;
};

export type ApiCreditPosition = {
  pharmacy_id: string;
  credit_limit: string | null;
  exposure: string;
  on_hold: boolean;
};

function centimes(amount: string): number {
  return Math.round(Number(amount) * 100);
}

function fromCentimes(value: number): string {
  return (value / 100).toFixed(2);
}

export function lineTotal(line: EntryLine): string {
  return fromCentimes(centimes(line.price) * line.quantity);
}

export function orderTotal(lines: readonly EntryLine[]): string {
  return fromCentimes(lines.reduce((sum, line) => sum + centimes(line.price) * line.quantity, 0));
}

/** A whole number of boxes from what was typed, or null. */
export function parseQuantity(text: string): number | null {
  const value = text.trim();
  if (!/^\d{1,7}$/.test(value)) return null;
  const n = Number(value);
  return n > 0 && n <= 1_000_000 ? n : null;
}

/** Adding a product already on the order raises its quantity instead of a second line. */
export function addLine(lines: readonly EntryLine[], line: EntryLine): EntryLine[] {
  const existing = lines.find((item) => item.productId === line.productId);
  if (!existing) return [...lines, line];
  return lines.map((item) =>
    item.productId === line.productId ? { ...item, quantity: item.quantity + line.quantity } : item,
  );
}

export type CreditView = {
  limit: string | null;
  owed: string;
  after: string;
  /** How far past the limit this order would take the pharmacy; null when within it. */
  overBy: string | null;
  onHold: boolean;
};

/** What is owed, plus this order, against the limit. It warns; it never blocks. */
export function creditView(position: ApiCreditPosition, total: string): CreditView {
  const after = centimes(position.exposure) + centimes(total);
  const limit = position.credit_limit === null ? null : centimes(position.credit_limit);
  return {
    limit: position.credit_limit,
    owed: fromCentimes(centimes(position.exposure)),
    after: fromCentimes(after),
    overBy: limit !== null && after > limit ? fromCentimes(after - limit) : null,
    onHold: position.on_hold,
  };
}

export function orderBody(pharmacyId: string, lines: readonly EntryLine[], reference: string) {
  const ref = reference.trim();
  return {
    pharmacy_id: pharmacyId,
    customer_reference: ref === '' ? null : ref,
    lines: lines.map((line) => ({ product_id: line.productId, quantity: line.quantity })),
  };
}
