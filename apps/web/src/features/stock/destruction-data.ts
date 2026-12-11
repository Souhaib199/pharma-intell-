/**
 * Destruction requests, as the server returns them.
 *
 * A request moves requested → approved → destroyed, or is cancelled before
 * the stock leaves. Who may do each step is the server's rule; this file
 * only says which step comes next.
 */

export type DestructionStatus = 'requested' | 'approved' | 'destroyed' | 'cancelled';
export type DestructionReason = 'expired' | 'rejected' | 'damaged' | 'recalled' | 'other';

export const REASONS: readonly DestructionReason[] = [
  'expired',
  'rejected',
  'damaged',
  'recalled',
  'other',
];

export type Destruction = {
  id: string;
  status: DestructionStatus;
  reason: DestructionReason;
  notes: string | null;
  quantity: number;
  warehouseCode: string;
  locationCode: string;
  productName: string;
  batchNumber: string;
  expiryDate: string;
  requestedAt: string;
  destructionDate: string | null;
  certificateReference: string | null;
  carriedOutBy: string | null;
  writtenOffValue: number | null;
};

export type ApiDestruction = {
  id: string;
  status: DestructionStatus;
  reason: DestructionReason;
  notes: string | null;
  quantity: number;
  warehouse_code: string;
  location_code: string;
  product_name: string;
  batch_number: string;
  expiry_date: string;
  requested_at: string;
  destruction_date: string | null;
  certificate_reference: string | null;
  carried_out_by: string | null;
  written_off_value: string | number | null;
};

export function toDestruction(raw: ApiDestruction): Destruction {
  const value =
    raw.written_off_value === null ? null : Number.parseFloat(String(raw.written_off_value));
  return {
    id: raw.id,
    status: raw.status,
    reason: raw.reason,
    notes: raw.notes,
    quantity: raw.quantity,
    warehouseCode: raw.warehouse_code,
    locationCode: raw.location_code,
    productName: raw.product_name,
    batchNumber: raw.batch_number,
    expiryDate: raw.expiry_date,
    requestedAt: raw.requested_at,
    destructionDate: raw.destruction_date,
    certificateReference: raw.certificate_reference,
    carriedOutBy: raw.carried_out_by,
    writtenOffValue: value !== null && Number.isFinite(value) ? value : null,
  };
}

/** The step a request waits on, or null once it is closed. */
export function nextStep(status: DestructionStatus): 'approve' | 'record' | null {
  if (status === 'requested') return 'approve';
  if (status === 'approved') return 'record';
  return null;
}

/** Open requests first, oldest first: they are the ones holding stock. */
export function orderDestructions(items: readonly Destruction[]): Destruction[] {
  const open = (item: Destruction) => (nextStep(item.status) ? 0 : 1);
  return [...items].sort(
    (a, b) =>
      open(a) - open(b) ||
      (open(a) === 0
        ? a.requestedAt.localeCompare(b.requestedAt)
        : b.requestedAt.localeCompare(a.requestedAt)),
  );
}

/** Notes are required when the reason is "other": the server refuses it otherwise. */
export function requestReady(input: {
  stockPicked: boolean;
  quantity: number | null | 'invalid';
  reason: DestructionReason | '';
  notes: string;
}): boolean {
  if (!input.stockPicked || input.reason === '') return false;
  if (typeof input.quantity !== 'number' || input.quantity <= 0) return false;
  return input.reason !== 'other' || input.notes.trim() !== '';
}
