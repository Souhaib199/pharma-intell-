/**
 * Ordering from a supplier, from draft to stock in quarantine.
 *
 * The server owns every rule that matters (who may approve, how much is
 * left to receive, which products a supplier sells). This file only shapes
 * the screen: which stage an order sits in, what the person may do next,
 * and turning what they typed into the bodies the server takes.
 *
 * Costs are what the supplier invoices per unit, before tax (HT). No tax is
 * worked out here: TVA waits on the accountant's rules.
 */

export type PurchaseStatus =
  'draft' | 'submitted' | 'approved' | 'partially_received' | 'received' | 'cancelled';

export type ApiPurchaseLine = {
  id: string;
  product_id: string;
  product_code: string;
  product_name: string;
  ordered_quantity: number;
  received_quantity: number;
  remaining_quantity: number;
  unit_cost: string;
  line_subtotal: string;
};

export type ApiPurchaseReceipt = {
  id: string;
  receipt_number: string;
  received_date: string;
  supplier_document_reference: string | null;
  created_at: string;
};

export type ApiPurchaseOrder = {
  id: string;
  po_number: string;
  supplier_id: string;
  supplier_code: string;
  supplier_name: string;
  status: PurchaseStatus;
  currency_code: string;
  subtotal: string;
  expected_delivery_date: string | null;
  supplier_reference: string | null;
  internal_note: string | null;
  created_by: string;
  approved_by: string | null;
  created_at: string;
  lines: ApiPurchaseLine[];
  receipts: ApiPurchaseReceipt[];
};

export type Stage = 'draft' | 'waiting' | 'to_receive' | 'done';

export const STAGES: Stage[] = ['draft', 'waiting', 'to_receive', 'done'];

export function stageOf(status: PurchaseStatus): Stage {
  if (status === 'draft') return 'draft';
  if (status === 'submitted') return 'waiting';
  if (status === 'approved' || status === 'partially_received') return 'to_receive';
  return 'done';
}

/* ------------------------------------------------------------ what next */

export type Abilities = {
  me: string;
  manage: boolean;
  approve: boolean;
  remove: boolean;
};

export type NextStep = 'edit' | 'submit' | 'approve' | 'receive' | 'cancel' | 'delete';

/**
 * What this person can do with this order now. Approval is offered only to
 * someone who did not raise it: the server refuses the raiser anyway, and a
 * button that always fails is worse than a line that says why it is absent.
 */
export function nextSteps(order: ApiPurchaseOrder, who: Abilities): NextStep[] {
  const steps: NextStep[] = [];
  if (order.status === 'draft' && who.manage) steps.push('edit', 'submit');
  if (order.status === 'submitted' && who.approve && order.created_by !== who.me) {
    steps.push('approve');
  }
  if ((order.status === 'approved' || order.status === 'partially_received') && who.manage) {
    steps.push('receive');
  }
  if (
    (order.status === 'draft' || order.status === 'submitted' || order.status === 'approved') &&
    order.receipts.length === 0 &&
    who.manage
  ) {
    steps.push('cancel');
  }
  if (order.status === 'draft' && who.remove) steps.push('delete');
  return steps;
}

/** The raiser looking at their own order waiting for approval. */
export function waitsOnSomeoneElse(order: ApiPurchaseOrder, me: string): boolean {
  return order.status === 'submitted' && order.created_by === me;
}

/* --------------------------------------------------------------- typing */

/** A whole number of units, or null. */
export function parseUnits(raw: string): number | null {
  const text = raw.replace(/\s/g, '');
  if (!/^\d{1,9}$/.test(text)) return null;
  const value = Number(text);
  return value > 0 ? value : null;
}

/** A unit cost as the supplier writes it ("1 250,50" or "1250.5"), or null. */
export function parseCost(raw: string): string | null {
  const text = raw.replace(/\s/g, '').replace(',', '.');
  if (!/^\d{1,16}(\.\d{1,2})?$/.test(text)) return null;
  const value = Number(text);
  if (!(value > 0)) return null;
  return value.toFixed(2);
}

export type DraftLine = {
  productId: string;
  productCode: string;
  productName: string;
  quantity: string;
  unitCost: string;
};

export type OrderDraft = {
  supplierId: string;
  expectedDate: string;
  supplierReference: string;
  note: string;
  lines: DraftLine[];
};

function centimes(cost: string): number {
  return Math.round(Number(cost) * 100);
}

/** The total of the lines that are filled in properly, as a string of DZD. */
export function draftTotal(lines: DraftLine[]): string {
  let sum = 0;
  for (const line of lines) {
    const units = parseUnits(line.quantity);
    const cost = parseCost(line.unitCost);
    if (units !== null && cost !== null) sum += units * centimes(cost);
  }
  return (sum / 100).toFixed(2);
}

export type DraftProblem = 'no_supplier' | 'no_lines' | 'bad_line';

export function draftProblem(draft: OrderDraft): DraftProblem | null {
  if (!draft.supplierId) return 'no_supplier';
  if (draft.lines.length === 0) return 'no_lines';
  const bad = draft.lines.some(
    (line) => parseUnits(line.quantity) === null || parseCost(line.unitCost) === null,
  );
  return bad ? 'bad_line' : null;
}

/** The body for POST /purchase-orders, or PATCH without the supplier. */
export function orderBody(draft: OrderDraft) {
  return {
    supplier_id: draft.supplierId,
    expected_delivery_date: draft.expectedDate || null,
    supplier_reference: draft.supplierReference.trim() || null,
    internal_note: draft.note.trim() || null,
    lines: draft.lines.map((line) => ({
      product_id: line.productId,
      quantity: parseUnits(line.quantity),
      unit_cost: parseCost(line.unitCost),
    })),
  };
}

/** A draft keeps its supplier: changing supplier means a new order. */
export function updateBody(draft: OrderDraft) {
  const body = orderBody(draft);
  return {
    expected_delivery_date: body.expected_delivery_date,
    supplier_reference: body.supplier_reference,
    internal_note: body.internal_note,
    lines: body.lines,
  };
}

export function draftFromOrder(order: ApiPurchaseOrder): OrderDraft {
  return {
    supplierId: order.supplier_id,
    expectedDate: order.expected_delivery_date ?? '',
    supplierReference: order.supplier_reference ?? '',
    note: order.internal_note ?? '',
    lines: order.lines.map((line) => ({
      productId: line.product_id,
      productCode: line.product_code,
      productName: line.product_name,
      quantity: String(line.ordered_quantity),
      unitCost: Number(line.unit_cost).toFixed(2),
    })),
  };
}

/* -------------------------------------------------------------- receiving */

export type ArrivalLine = {
  lineId: string;
  /** Empty means this product did not come in this delivery. */
  quantity: string;
  batchNumber: string;
  expiryDate: string;
  manufactureDate: string;
};

export type Delivery = {
  warehouseId: string;
  locationId: string;
  receivedDate: string;
  documentReference: string;
  lines: ArrivalLine[];
};

/** One row per product still owed, filled with what is still owed. */
export function arrivalLines(order: ApiPurchaseOrder): ArrivalLine[] {
  return order.lines
    .filter((line) => line.remaining_quantity > 0)
    .map((line) => ({
      lineId: line.id,
      quantity: String(line.remaining_quantity),
      batchNumber: '',
      expiryDate: '',
      manufactureDate: '',
    }));
}

export type ArrivalProblem =
  | 'no_location'
  | 'nothing_arrived'
  | 'too_many'
  | 'bad_quantity'
  | 'no_batch'
  | 'no_expiry'
  | 'expired'
  | 'made_after_expiry';

/** The first thing wrong with one line, or null. Blank quantity is fine. */
export function arrivalLineProblem(
  line: ArrivalLine,
  remaining: number,
  today: string,
): ArrivalProblem | null {
  if (!line.quantity.trim()) return null;
  const units = parseUnits(line.quantity);
  if (units === null) return 'bad_quantity';
  if (units > remaining) return 'too_many';
  if (!line.batchNumber.trim()) return 'no_batch';
  if (!line.expiryDate) return 'no_expiry';
  if (line.expiryDate <= today) return 'expired';
  if (line.manufactureDate && line.manufactureDate > line.expiryDate) return 'made_after_expiry';
  return null;
}

export function deliveryProblem(
  delivery: Delivery,
  order: ApiPurchaseOrder,
  today: string,
): ArrivalProblem | null {
  if (!delivery.warehouseId || !delivery.locationId) return 'no_location';
  const remaining = new Map(order.lines.map((line) => [line.id, line.remaining_quantity]));
  let any = false;
  for (const line of delivery.lines) {
    const problem = arrivalLineProblem(line, remaining.get(line.lineId) ?? 0, today);
    if (problem) return problem;
    if (line.quantity.trim()) any = true;
  }
  return any ? null : 'nothing_arrived';
}

/** The body for POST /purchase-orders/{id}/deliveries. Blank lines are left out. */
export function deliveryBody(delivery: Delivery, key: string) {
  return {
    warehouse_id: delivery.warehouseId,
    location_id: delivery.locationId,
    received_date: delivery.receivedDate || null,
    supplier_document_reference: delivery.documentReference.trim() || null,
    idempotency_key: key,
    lines: delivery.lines
      .filter((line) => line.quantity.trim())
      .map((line) => ({
        purchase_order_line_id: line.lineId,
        quantity: parseUnits(line.quantity),
        batch_number: line.batchNumber.trim(),
        expiry_date: line.expiryDate,
        manufacture_date: line.manufactureDate || null,
      })),
  };
}
