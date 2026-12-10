/**
 * What the pharmacy sees of their order.
 *
 * The five downstream statuses existed in the backend and were never
 * written, so this screen could not have been built honestly before: it
 * would have shown "confirmed" for every order from ordering until long
 * after delivery. Now the order moves, and the pharmacy can see it.
 *
 * The statuses shown are the ones the customer cares about, not the ones
 * the warehouse uses. `partially_fulfilled` and `ready` both mean "being
 * prepared" to a pharmacist; what they actually want to know is whether it
 * has left, and whether all of it arrived.
 */

export type OrderStatus =
  | 'submitted'
  | 'confirmed'
  | 'preparing'
  | 'partially_fulfilled'
  | 'ready'
  | 'dispatched'
  | 'delivered'
  | 'cancelled';

/** The four stages a pharmacist actually tracks. */
export type Stage = 'placed' | 'preparing' | 'on_the_way' | 'delivered';

export const STAGES: Stage[] = ['placed', 'preparing', 'on_the_way', 'delivered'];

const STAGE_OF: Record<OrderStatus, Stage | null> = {
  submitted: 'placed',
  confirmed: 'placed',
  preparing: 'preparing',
  partially_fulfilled: 'preparing',
  ready: 'preparing',
  dispatched: 'on_the_way',
  delivered: 'delivered',
  cancelled: null,
};

export function stageOf(status: OrderStatus): Stage | null {
  return STAGE_OF[status];
}

export function stageIndex(status: OrderStatus): number {
  const stage = stageOf(status);
  return stage ? STAGES.indexOf(stage) : -1;
}

export type OrderLine = {
  productName: string;
  ordered: number;
  /** Null until the order is picked; the pharmacy sees it change. */
  shipped: number | null;
  /** Null until a proof of delivery is recorded at the door. */
  received: number | null;
  unitPrice: number;
};

export type PortalOrder = {
  id: string;
  orderNumber: string;
  placedAt: string;
  status: OrderStatus;
  lines: OrderLine[];
  deliveryNumber: string | null;
  plannedDate: string | null;
  /** Set once the pharmacy or the driver records who signed. */
  receivedBy: string | null;
};

export function orderTotal(order: PortalOrder): number {
  return order.lines.reduce((sum, line) => {
    const billable = line.received ?? line.shipped ?? line.ordered;
    return sum + billable * line.unitPrice;
  }, 0);
}

/**
 * Units ordered but not shipped, and units shipped but not received.
 *
 * Kept apart on purpose: the first is the depot's problem and the second
 * is the delivery's, and a pharmacist chasing one does not want to be told
 * about the other.
 */
export function shortfall(order: PortalOrder): { notShipped: number; notReceived: number } {
  let notShipped = 0;
  let notReceived = 0;
  for (const line of order.lines) {
    if (line.shipped !== null) notShipped += Math.max(line.ordered - line.shipped, 0);
    if (line.received !== null && line.shipped !== null) {
      notReceived += Math.max(line.shipped - line.received, 0);
    }
  }
  return { notShipped, notReceived };
}

export function needsReceiptConfirmation(order: PortalOrder): boolean {
  return order.status === 'dispatched' && order.receivedBy === null;
}
